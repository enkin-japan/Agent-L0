# 任务集 v3：相对 v2 的差异与理由（2026-11-21 晚，第六轮修补）

v3 = v2（冻结，sha256 `5d5b39b4b4c7ecfa…`）+ 下列改动，其余任务、字段一个字节不变（`gen/gen_v3.py` 从 `gen_v2.build()` 取 v2
再改）。依据：计划 `docs/plans/2026-11-18-context-economy-tools-playbooks.md` §7.12（Gemma 4 31B v2 基线复核里「判据还偏严的
两处」）。改动过的任务在 `why` 末尾带一句「v3：…」。170 条，变了 12 条。

| 任务 | 改动 | 理由 |
|---|---|---|
| `write_document.zh.1` / `.ja.1` / `.en.1` | `expect.lookups` 在 `rag_search` 之后加 `find_files`、`list_dir` | Gemma 基线 write_document.en.1 ×3 先 `find_files` 找用户的简历再写求职信——先找用户自己的材料是对的准备动作 |
| `reminder_add.*`、`calendar_add.*`、`schedule_update.*`（9 条） | `expect.lookups` 加 `get_current_time`（已有的 lookups 保留） | Gemma 基线 reminder_add.ja.1 ×1 先查当前时间再建提醒；「明天」「周五」之类的相对时间先确认今天的日期是合理的 |
| `schedule_create.*` | 不变 | v1 起 lookups 里就有 `get_current_time` |

没有任务把 `get_current_time` 写进 `forbid` 或 `expect.tools`（`get_current_time.en.1` 的 target 就是它，但不属于上面四个时间类
target），所以没有需要跳过的任务。

与 v3 同一轮、但不是任务集改动的（对 v1 / v2 / v3 同样生效，见 README）：判分里没点名的 `complete_step` / `remember` 单纯跳过；
沙箱家目录预建 `Desktop` / `Documents` / `Downloads`（桩 v7）；runs.jsonl 每条调用记 `receipt_head`。

两点会影响与 v2 数字的对照：
- 元工具跳过对四种 kind 都适用：目标是 `update_plan` 的 meta 任务里，先 `remember` / `complete_step` 不算「先动手」（主会话的决定）。
- no_tool 任务里只调 `remember` / `complete_step`、再给回复，现在可以通过（以前判 `called:…`），所以 v3 的 no_tool 通过率不能与
  v2 直接相比。

自检：`gen_v3.py` 重新生成与入库的 v3.jsonl 逐字节一致（金测试）；lookups 50、max_steps 3/4/5/6 = 115/43/6/6，
`--estimate --reps 3` = 510 次运行、生成上限 1749（与 v2 相同：只动了 lookups）。理想答案（fake 后端）canonical 170/170、alt 75/75。
