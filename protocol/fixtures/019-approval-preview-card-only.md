# 019-approval-preview-card-only · 审批批次带预览行与「只认卡」标记（build 86 上线，build 87 S9 补守卫）

**场景**（FakeEngine 驱动真实 TurnRunner 录制，seq / ts / turn_id 已重编号；收件人、正文都是假值）：

同一轮里模型一次要两项需审批的调用，挂起成一个批次：

1. `send_email`：工具带 `approval_preview` 钩子与 `approval_card_only = True`，`pending_tools` 条目除
   `name` / `arguments` 外带 `preview: [{key:"to"…}, {key:"subject"…}, {key:"body"…}]`（正文含 `\n\n` 与 `\t`）
   与 `card_only: true`；
2. `write_file`：普通审批工具，条目只有 `name` / `arguments`（没有 `preview`，也没有 `card_only` 键）。

录制时这一轮随后经审批卡批准（`card_ack: true`）、两项调用依次执行、模型作答、`turn_ended success`
——录制脚本（`protocol/fixtures/gen/gen_fixture_019.py`）断言了这条完整路径。录制用的是固定钩子的
假工具（一个命名为 `send_email` 的 FakeTool，钩子里硬编码了假预览行），不是真的发信工具。
**夹具在 `awaiting_approval` 之后截断**：两端归约器在 `resumed` /
`turn_ended` 时都清空 `pending_tools`，以收尾为终态的夹具里根本没有 `preview` / `card_only`，归约器丢键
也照样全绿（与 005/006 建在 002 上、018/020 在关键事件后截断同理）。

## 断言意图（守卫夹具，同 007 / 018 / 020：实现前即绿）

- 两端归约器把 `pending_tools` 原样承载进终态：带预览的条目保留 `preview`（逐行 `key` / `value`、正文里的真实换行与
  制表符）与 `card_only: true`；不带的条目不凭空多出这两个键。
- 它会红的场景：任一端把 `pending_tools` 的条目解成只认 `name` / `arguments` 的严格结构（丢 `preview` 或
  `card_only`），或对正文做了转义 / 截断。

不在本夹具里、另有守护的：
- 原生端把条目解成 `PendingTool`（`preview` / `card_only` 的有 / 缺 / 形态不对）、审批卡的预览标签与正文换行规则、
  批次含只认卡调用时本地通知不挂「允许 / 拒绝」类别、通知按钮遇 409 `card_confirmation_required` 的说明文案：
  `apple-app/Tests/approval_preview_test.swift`（驱动 `backend/tests/test_native_approval_preview.py`）与
  `apple-app/Tests/approval_binding_test.swift` 的 `notify-card-only` 用例。
- web 端预览行的判定与 `card_ack`：`frontend/src/lib/approval-preview.ts` 及其测试。
- 后端发出 `preview` / `card_only`、无 `card_ack` 的批准 409：`backend/tests/test_send_email.py`。
