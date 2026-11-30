# 夹具生成脚本（record_fixture.py 以外的第三条路）

`record_fixture.py`（见 `protocol/fixtures/README.md`）对着**跑起来的 HTTP 后端**录；这里的两个
脚本不启后端，直接用 FakeEngine + FakeRegistry 驱动真实 `TurnRunner`（`backend/tests/test_turn_runner.py`
的 `make_runner`/`submit`/`run`，或 `test_forced_answer.py` 的 `_runner`），用于 HTTP 录制器覆盖不到的
场景（批内直接调用 `accept_approval`/`run_approval`，或需要在两轮之间改运行器参数）。

- `gen_fixture_019.py` → `019-approval-preview-card-only.events.jsonl`：一批里混一个只认审批卡
  （`approval_card_only=True`）又带 `approval_preview` 钩子的 **FakeTool**（命名为 `send_email`，
  但不是真的发信工具，钩子是脚本里硬编码的假预览行）和一个普通审批工具，录批准后两项依次执行、
  `turn_ended success`，再在 `awaiting_approval` 之后截断。
- `gen_fixture_020.py` → `020-guardrail-notice-code.events.jsonl`：第一轮 `rag_search` 失败触发
  `max_total_iterations` 中止通知，第二轮 plan step 耗尽 `react_max_steps` 触发 `step_failed`，
  在 `step_failed` 后截断。

怎么跑：从仓库根目录执行，产出写到各自脚本头部注释给出的 `argv` 路径（019 还会写一份完整录制到
`argv[2]`，仅用于人审批准后路径确实走通，不入库）；两条脚本都自己起临时会话目录，不碰真实
`sessions/`。**不要为了核对改动就重跑它们**——重跑会重新生成 `.events.jsonl`，而期望值
（`.expected.json`）是跟当前已提交的归约器手工审过的终态，脚本输出改变后必须按
`protocol/fixtures/README.md` 的三步纪律（录 → 生成期望 → 人审 diff）走一遍，不能直接覆盖。
