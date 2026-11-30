# 020-guardrail-notice-code · 护栏终止说明与步骤失败原因带稳定代号（build 87 S7）

**场景**（FakeEngine 驱动真实 TurnRunner 录制，seq / ts / call_id 已重编号）：

1. 第一轮：`rag_search` 失败（检索未完成），主循环在 `max_total_iterations = 1` 处熔断。
   `turn_ended.response` 末条助手消息的 `content` 照旧是中文全文（终止说明 + `\n\n` + 检索附注，
   与改动前逐字节相同），另带 additive 字段
   `notice: [{"code":"abort.max_iterations","args":{"max":1}}, {"code":"note.retrieval_incomplete","args":{}}]`。
2. 第二轮：计划步「读完全部日志」在 `react_max_steps = 4` 次迭代内没完成，发
   `step_failed {title, reason, code:"step.iteration_budget", args:{max:4}}`；`reason` 是按同一代号表渲染的中文
   「本步在 4 次迭代内未完成」。流在 `step_failed` 之后截断（轮次仍在 running——收尾会撤下预览，
   失败步就不在终态里了，断言会落空，与 018 同理）。

代号表的唯一出处：`backend/framework/agents/notice_codes.py`；`content` / `reason` 都由它渲染。

## 断言意图（守卫夹具，与 007/008/018 同型）

- **`notice` 随消息原样进 transcript**：两端归约器对 `turn_ended.response` 都是原样并入，所以期望态的
  transcript 里**明确带着** `notice`（不是被吞，也不是被改写）；`content` 不变。按界面语言重渲染只发生在原生端
  展示层（`ChatMessage.from(turn:)` → `StepText.notice`），不在归约器里。
- **`step_failed` 的 `code`/`args` 不进公共形状**：失败步仍是 `{kind:"plan", label, detail, status:"failed"}`，
  `detail` 是后端 `reason` 原文；Swift 归约器把代号存进内部簿记 `NormalizedStep.progress`（夹具比对时剥除），
  展示层 `StepText.detail` 据此按界面语言渲染，不认识就回退 `reason`。
- 第二轮步骤列表里的 `update_plan` 停在 `pending`：计划工具不走 `tool_started`，两端现状如此，与本夹具无关。

它会红的场景：任一端把 `turn_ended.response` 的消息解成严格结构而丢掉 `notice`、把 `step_failed` 解成
严格结构（未知键即失败）、或让 `code`/`args` 进入步骤的公共形状。

展示层的回退矩阵（未知代号 / 缺参 / 列表里有一项不认识 → 显示 `content` / `reason`）由
`apple-app/Tests/guardrail_message_test.swift` 与 `apple-app/Tests/step_text_test.swift` 守；
中文与代号表同源、发送点 args 填满模板、`notice` 不进 prompt 由 `backend/tests/test_notice_codes.py` 守。
