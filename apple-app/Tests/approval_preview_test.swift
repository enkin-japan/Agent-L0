import Foundation

// build 87 S9：build 86 上线的「审批卡预览 / 只认卡」的原生守卫（纯函数 + 解码，无 UI、无系统通知）。
// 编译：backend/tests/test_native_approval_preview.py——真 L10n.swift + 真 JSONValue / Models / ProtocolModels
// + 从生产源码原样切出的三段：ApprovalCard.swift 的 ApprovalArguments、previewLabel（包进同名 enum），
// PushManager.swift 文件尾的「审批通知的纯判定」extension（approvalCategoryId 那一行同样原样切来）。
// AgentStore 调用处 `cardOnly: item.hasCardOnlyTool()` 经真实全局 feed 的端到端用例在
// approval_binding_test.swift 的 notify-card-only。

var failures = 0
func check(_ ok: Bool, _ message: String) {
    if !ok { failures += 1; print("FAIL: \(message)") }
}

func withLanguage(_ lang: AppLanguage, _ body: () -> Void) {
    let saved = L10n.current
    L10n.current = lang
    body()
    L10n.current = saved
}

func tools(_ json: String) throws -> [PendingTool] {
    try JSONDecoder().decode([PendingTool].self, from: Data(json.utf8))
}

/// 与 store 收到 awaiting_approval 时同一条路径（AgentStore: env.decode([PendingTool].self, at: "pending_tools")）。
func storePath(_ pendingTools: String) -> [PendingTool]? {
    let raw = #"{"seq":6,"turn_id":"t1","ts":1.0,"type":"awaiting_approval","data":{"pending_tools":"# + pendingTools + "}}"
    let env = try! JSONDecoder().decode(EventEnvelope.self, from: Data(raw.utf8))
    return env.decode([PendingTool].self, at: "pending_tools")
}

func feed(_ data: String) -> FeedItem {
    let raw = #"{"feed_seq":1,"session_id":"s1","turn_id":"t1","type":"awaiting_approval","data":"# + data + "}"
    return try! JSONDecoder().decode(FeedItem.self, from: Data(raw.utf8))
}

@main
struct ApprovalPreviewTest {
    @MainActor static func main() {
        // ---- 1. 预览行标签：已知代号逐个按界面语言本地化，未知代号原样（过可见化过滤）----
        let known: [(key: String, zh: String, ja: String, en: String)] = [
            ("to", "收件人", "宛先", "To"),
            ("subject", "主题", "件名", "Subject"),
            ("body", "正文", "本文", "Body"),
            ("file", "页面文件", "ファイル", "File"),
            ("site", "发布到", "公開先", "Site"),
        ]
        for k in known {
            withLanguage(.zh) { check(ApprovalCard.previewLabel(k.key) == k.zh, "zh label for \(k.key): \(ApprovalCard.previewLabel(k.key))") }
            withLanguage(.ja) { check(ApprovalCard.previewLabel(k.key) == k.ja, "ja label for \(k.key): \(ApprovalCard.previewLabel(k.key))") }
            withLanguage(.en) { check(ApprovalCard.previewLabel(k.key) == k.en, "en label for \(k.key): \(ApprovalCard.previewLabel(k.key))") }
        }
        withLanguage(.en) {
            check(ApprovalCard.previewLabel("attachment") == "attachment", "unknown key falls back to the key itself")
            check(ApprovalCard.previewLabel("To") == "To" && ApprovalCard.previewLabel("TO") == "TO",
                  "codes match exactly (case-sensitive), anything else is shown as given")
            check(ApprovalCard.previewLabel("") == "", "empty key stays empty")
            // 未知代号与参数名同一条可见化：键不能伪造另一行，也不能被双向控制符重排
            check(ApprovalCard.previewLabel("to\nbody") == "to\\nbody", "unknown key cannot forge another row")
            check(ApprovalCard.previewLabel("x\u{202E}y") == "x\\u{202E}y", "unknown key cannot reorder the label")
            check(ApprovalCard.previewLabel("to\u{200B}") == "to\\u{200B}", "a zero-width suffix does not borrow a known label")
        }

        // ---- 2. 正文多行：真实换行与制表符保留，其余隐藏 / 重排字符照 singleLine 可见化 ----
        let mail = "各位好：\n\n第一段。\n\t缩进行\n——发件人"
        check(ApprovalArguments.multiLine(mail) == mail, "line breaks and tabs are kept as is")
        check(ApprovalArguments.multiLine("a\r\nb\r\n") == "a\nb\n", "CRLF reads as one line break")
        check(ApprovalArguments.multiLine("a\rb") == "a\\rb", "a bare CR is shown, not interpreted")
        check(ApprovalArguments.multiLine("a\u{7}b\u{1B}[31m") == "a\\u{0007}b\\u{001B}[31m", "other C0 controls are shown")
        check(ApprovalArguments.multiLine("a\u{85}b") == "a\\u{0085}b", "NEL (C1 control) is shown, not a second line break")
        check(ApprovalArguments.multiLine("a\u{2028}b\u{2029}c") == "a\\u{2028}b\\u{2029}c",
              "Unicode line / paragraph separators are shown, not extra lines")
        check(ApprovalArguments.multiLine("a\u{0B}b\u{0C}c") == "a\\u{000B}b\\u{000C}c", "vertical tab / form feed are shown")
        check(ApprovalArguments.multiLine("pay \u{202E}0001\u{202C} yen") == "pay \\u{202E}0001\\u{202C} yen",
              "bidi overrides cannot reorder the body")
        check(ApprovalArguments.multiLine("a\u{200B}b\u{2060}c\u{FEFF}d\u{00AD}e") == "a\\u{200B}b\\u{2060}c\\u{FEFF}d\\u{00AD}e",
              "zero-width characters cannot hide text in the body")
        let tagged = "ok" + String(String.UnicodeScalarView("; rm".unicodeScalars.map { Unicode.Scalar(0xE0000 + $0.value)! }))
        check(ApprovalArguments.multiLine(tagged) == "ok\\u{E003B}\\u{E0020}\\u{E0072}\\u{E006D}", "TAG-smuggled text is shown")
        check(ApprovalArguments.multiLine("写入 👨‍👩‍👧 Ünïcødé") == "写入 👨‍👩‍👧 Ünïcødé", "ordinary text and emoji sequences are untouched")
        // 现行规则：正文保留真实换行，所以反斜杠不需要转义（与 singleLine 不同）
        check(ApprovalArguments.multiLine("C:\\path\\n") == "C:\\path\\n", "backslashes in the body are kept as typed")
        check(ApprovalArguments.singleLine(mail).contains("\n") == false, "the other preview rows stay one line (control)")

        // ---- 3. PendingTool 解码（preview / card_only 有、缺、形态不对）----
        do {
            let both = try tools(#"""
            [{"name":"send_email","arguments":{"to":"recipient@example.com"},
              "preview":[{"key":"to","value":"收件人 <recipient@example.com>"},{"key":"body","value":"一\n二"}],
              "card_only":true},
             {"name":"write_file","arguments":{"path":"/tmp/x"}}]
            """#)
            check(both.count == 2, "both entries decode")
            check(both[0].preview == [ApprovalPreviewRow(key: "to", value: "收件人 <recipient@example.com>"),
                                      ApprovalPreviewRow(key: "body", value: "一\n二")],
                  "preview rows keep their order, keys and values (real line break included)")
            check(both[0].cardOnly == true, "card_only true decodes")
            check(both[1].preview == nil && both[1].cardOnly == nil, "an entry without the keys has neither (old backend / plain tool)")
            check(both[1].arguments?["path"] == .string("/tmp/x"), "arguments still decode next to the new keys")

            let explicit = try tools(#"[{"name":"a","card_only":false,"preview":[]},{"name":"b","card_only":null,"preview":null}]"#)
            check(explicit[0].cardOnly == false, "card_only false decodes as false, not nil")
            check(explicit[0].preview == [], "an empty preview array decodes as empty (the card falls back to raw arguments)")
            check(explicit[1].cardOnly == nil && explicit[1].preview == nil, "null reads as absent")
            check(explicit[0].arguments == nil, "arguments stay optional")

            let extra = try tools(#"[{"name":"a","preview":[{"key":"to","value":"x","note":"ignored"}],"future_key":1}]"#)
            check(extra[0].preview == [ApprovalPreviewRow(key: "to", value: "x")], "extra keys in a row or entry are ignored")
        } catch {
            check(false, "well-formed entries must decode: \(error)")
        }
        // 形态不对：合成解码器整条报错。现行结果——store 路径（env.decode）整批为 nil，
        // AgentStore 退成空批次（不出卡）；web 端则是单条回落原始参数。差异已写进 S9 报告，此处只锁现状。
        let malformed: [(String, String)] = [
            (#"[{"name":"a","preview":"to: x"}]"#, "preview is not an array"),
            (#"[{"name":"a","preview":[{"key":"to"}]}]"#, "a row misses value"),
            (#"[{"name":"a","preview":[{"value":"x"}]}]"#, "a row misses key"),
            (#"[{"name":"a","preview":[{"key":"to","value":3}]}]"#, "a row value is not a string"),
            (#"[{"name":"a","preview":["to"]}]"#, "a row is not an object"),
            (#"[{"name":"a","card_only":"true"}]"#, "card_only is a string"),
        ]
        for (json, why) in malformed {
            check((try? tools(json)) == nil, "strict decode rejects: \(why)")
            check(storePath(json) == nil, "store path yields no batch when \(why)")
        }
        let mixed = #"[{"name":"ok"},{"name":"bad","preview":"x"}]"#
        check(storePath(mixed) == nil, "one malformed entry drops the whole batch on the store path (current behaviour)")
        let good = #"[{"name":"send_email","preview":[{"key":"to","value":"x"}],"card_only":true}]"#
        check(storePath(good)?.first?.cardOnly == true && storePath(good)?.first?.preview?.first?.key == "to",
              "the store path carries preview and card_only")

        // ---- 4. 批次是否含只认卡调用（本地通知据此不挂可操作类别）----
        check(feed(#"{"pending_tools":[{"name":"send_email","card_only":true}]}"#).hasCardOnlyTool(), "a card-only entry is found")
        check(feed(#"{"pending_tools":[{"name":"write_file"},{"name":"send_email","card_only":true}]}"#).hasCardOnlyTool(),
              "one card-only entry anywhere in the batch is enough")
        let notCardOnly: [(String, String)] = [
            (#"{"pending_tools":[{"name":"write_file"}]}"#, "no card_only key"),
            (#"{"pending_tools":[{"name":"write_file","card_only":false}]}"#, "card_only false"),
            (#"{"pending_tools":[{"name":"write_file","card_only":"true"}]}"#, "card_only as a string"),
            (#"{"pending_tools":[{"name":"write_file","card_only":null}]}"#, "card_only null"),
            (#"{"pending_tools":[]}"#, "empty batch"),
            (#"{"pending_tools":{"card_only":true}}"#, "pending_tools is not an array"),
            (#"{"pending_tools":[true]}"#, "an entry is not an object"),
            (#"{}"#, "no pending_tools"),
        ]
        for (data, why) in notCardOnly {
            check(!feed(data).hasCardOnlyTool(), "not card-only when \(why)")
        }
        check(feed(#"{"pending_tools":[{"name":"write_file"},{"name":"send_email","card_only":true}]}"#).toolNames()
              == ["write_file", "send_email"], "tool names are unaffected by the new keys")

        // ---- 5. 推送类别与 409 文案（PushManager 文件尾的纯判定）----
        check(PushManager.approvalCategoryId == "APPROVAL", "registered approval category id (control)")
        check(PushManager.approvalCategory(cardOnly: false) == PushManager.approvalCategoryId,
              "an ordinary approval notification carries the allow / deny category")
        check(PushManager.approvalCategory(cardOnly: true) == nil, "a card-only batch gets no actionable category")
        let cardKey = "这项操作只能在 app 的审批卡上确认，请打开 app 查看后再决定。"
        let staleKey = "这条审批已过期或已被处理，未生效。"
        check(L10n.table[cardKey] != nil && L10n.table[staleKey] != nil, "both texts have ja / en entries")
        for lang in [AppLanguage.zh, .ja, .en] {
            withLanguage(lang) {
                check(PushManager.approvalConflictMessage(reason: "card_confirmation_required") == L(cardKey),
                      "\(lang): card_confirmation_required points to the app's card")
                for other in ["approval_target_mismatch", "conflict", "", "CARD_CONFIRMATION_REQUIRED", "card_confirmation_required "] {
                    check(PushManager.approvalConflictMessage(reason: other) == L(staleKey),
                          "\(lang): reason '\(other)' keeps the expired / handled text")
                }
            }
        }
        withLanguage(.en) {
            check(PushManager.approvalConflictMessage(reason: "card_confirmation_required").hasPrefix("This action can only be"),
                  "en text is the translated one: \(PushManager.approvalConflictMessage(reason: "card_confirmation_required"))")
        }

        if failures > 0 { print("\(failures) failure(s)"); exit(1) }
        print("OK approval_preview")
    }
}
