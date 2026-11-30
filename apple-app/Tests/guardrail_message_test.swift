import Foundation

// build 85 A3：写给模型看的护栏消息（role=system、以 `[System guardrail]` 开头）不出气泡、不进会话内搜索；
// 其余 system 消息照常显示。build 87 S7：熔断说明的 notice 按界面语言重渲染与回退矩阵（⑤）。编译：backend/tests/test_native_guardrail_message.py（真 Models / ChatMessage / L10n）。

var failures = 0
func check(_ ok: Bool, _ message: String) {
    if !ok { failures += 1; print("FAIL: \(message)") }
}

func turn(_ status: String, _ response: [[String: Any]], prompt: String = "查营收") -> Turn {
    let obj: [String: Any] = ["status": status, "prompt": prompt, "response": response]
    let raw = try! JSONSerialization.data(withJSONObject: obj)
    return try! JSONDecoder().decode(Turn.self, from: raw)
}

func withLanguage(_ lang: AppLanguage, _ body: () -> Void) {
    let saved = L10n.current
    L10n.current = lang
    body()
    L10n.current = saved
}

let guardrail = "[System guardrail] You have made several tool calls without a plan or a conclusion."
let breaker = "子调研生成已达预算上限（80 次），任务终止。"
let userFacing = "The suspended task expired (session frozen or server shutdown) and was not continued."

@main
struct GuardrailMessageTest {
    static func main() {
        // ① 现场形状（build 84 事故轮 + A1）：工具行 → 护栏提醒 → 熔断说明落成助手消息
        let t = turn("warning", [
            ["role": "assistant", "tool_calls": [["name": "web_research", "arguments": ["query": "q"]]]],
            ["role": "tool", "tool_responses": [["name": "web_research", "response": "0 results"]]],
            ["role": "system", "content": guardrail],
            ["role": "assistant", "content": breaker],
        ])
        let msgs = ChatMessage.from(turn: t)
        check(!msgs.contains { $0.text.hasPrefix(ModelFacingMessage.guardrailPrefix) },
              "guardrail system message must not become a bubble: \(msgs.map { $0.text })")
        check(!msgs.contains { $0.kind == .system }, "no system row expected in a warning turn: \(msgs.map { $0.kind })")
        check(msgs.last?.kind == .assistant && msgs.last?.text == breaker,
              "breaker explanation must be the final assistant bubble: \(String(describing: msgs.last?.text))")

        // ② 其它 system 消息照常出气泡；前缀不在开头 / 非 system 角色都不算护栏
        let t2 = turn("warning", [
            ["role": "system", "content": userFacing],
            ["role": "system", "content": "note: [System guardrail] quoted"],
            ["role": "assistant", "content": "[System guardrail] assistant text stays"],
        ])
        let msgs2 = ChatMessage.from(turn: t2)
        let systems = msgs2.filter { $0.kind == .system }.map { $0.text }
        check(systems == [userFacing, "note: [System guardrail] quoted"],
              "non-guardrail system messages must render: \(systems)")
        check(msgs2.contains { $0.kind == .assistant && $0.text == "[System guardrail] assistant text stays" },
              "assistant role is never filtered")

        // ③ 判据本体
        check(ModelFacingMessage.guardrailPrefix == "[System guardrail]", "prefix literal")
        check(ModelFacingMessage.isHidden(t.response![2]), "guardrail system message is hidden")
        check(!ModelFacingMessage.isHidden(t2.response![0]), "user-facing system message is not hidden")
        check(!ModelFacingMessage.isHidden(t2.response![2]), "assistant with prefix is not hidden")

        // ④ 会话内搜索候选：排除护栏消息，保留用户输入 / 助手正文 / 其它 system 正文
        let texts = ModelFacingMessage.searchableTexts(of: t)
        check(texts == ["查营收", breaker], "searchable texts: \(texts)")
        let texts2 = ModelFacingMessage.searchableTexts(of: t2)
        check(texts2.contains(userFacing) && texts2.count == 4, "searchable texts 2: \(texts2)")
        check(!ModelFacingMessage.searchableTexts(of: t).contains { $0.contains("several tool calls") },
              "guardrail text must not be searchable")

        // ⑤ build 87 S7：熔断说明带 notice → 按界面语言重渲染；任一项不认识 / 缺参 → 显示 content 原文
        let maxIter = "任务在 3 次主循环迭代内未能收敛，已终止。可以试试：①把任务拆成几个更小的目标分别发起；②缩小范围（只处理一部分）；③告诉我可以跳过哪些环节。"
        let retrievalNote = "知识库检索尚未完成，未取得所需资料的有效证据，因此暂时无法根据你的资料回答。请稍后重试或检查知识库与计算端连接；本轮未用模拟数据补答。"
        let content = maxIter + "\n\n" + retrievalNote
        func abortTurn(_ notice: Any?) -> Turn {
            var msg: [String: Any] = ["role": "assistant", "content": content, "thoughts": "t"]
            if let notice { msg["notice"] = notice }
            return turn("warning", [
                ["role": "assistant", "tool_calls": [["name": "rag_search", "arguments": ["query": "q"]]]],
                ["role": "tool", "tool_responses": [["name": "rag_search", "response": "System Error: read timeout"]]],
                msg,
            ])
        }
        func bubble(_ t: Turn) -> ChatMessage? { ChatMessage.from(turn: t).last { $0.kind == .assistant } }
        let good: [[String: Any]] = [["code": "abort.max_iterations", "args": ["max": 3]],
                                     ["code": "note.retrieval_incomplete", "args": [:]]]
        let noticed = abortTurn(good)
        check(noticed.response?.last?.notice?.map { $0.code } == ["abort.max_iterations", "note.retrieval_incomplete"],
              "notice decodes in order")
        withLanguage(.zh) {
            check(bubble(noticed)?.text == content, "zh render equals backend content: \(String(describing: bubble(noticed)?.text))")
        }
        withLanguage(.ja) {
            let text = bubble(noticed)?.text ?? ""
            check(text.hasPrefix("タスクが 3 回のメインループ反復で収束しなかったため") && text.contains("\n\nナレッジベースの検索が完了しておらず"),
                  "ja notice rendered in order with the backend joiner: \(text)")
            check(bubble(noticed)?.thoughts == "t", "thoughts kept alongside notice")
        }
        withLanguage(.en) {
            let text = bubble(noticed)?.text ?? ""
            check(text.hasPrefix("The task did not converge within 3 main-loop iterations") && text.contains("\n\nThe knowledge base search has not finished"),
                  "en notice rendered in order with the backend joiner: \(text)")
        }
        // 回退矩阵：一律显示 content 原文（不混拼半本地化文本），消息其余字段照常
        let noticeFallbacks: [(String, Any?)] = [
            ("old backend (no notice)", nil),
            ("unknown code in the list", [good[0], ["code": "note.teleport", "args": [:]]]),
            ("missing arg", [["code": "abort.max_iterations", "args": [:]], good[1]]),
            ("wrong arg type (bool)", [["code": "abort.max_iterations", "args": ["max": true]], good[1]]),
            ("empty list", [Any]()),
            ("notice not a list", ["code": "abort.max_iterations", "args": ["max": 3]]),
            ("item without code", [["args": ["max": 3]], good[1]]),
        ]
        for (name, notice) in noticeFallbacks {
            let t = abortTurn(notice)
            for lang in [AppLanguage.zh, .ja, .en] {
                withLanguage(lang) {
                    check(bubble(t)?.text == content, "notice fallback \(name) [\(lang)]: \(String(describing: bubble(t)?.text))")
                    check(bubble(t)?.thoughts == "t", "notice fallback \(name) keeps other fields [\(lang)]")
                }
            }
        }
        // 会话内搜索仍按后端 content（中文原文）
        withLanguage(.ja) { check(ModelFacingMessage.searchableTexts(of: noticed).contains(content), "search uses backend content") }

        if failures == 0 { print("OK guardrail_message") } else { exit(1) }
    }
}
