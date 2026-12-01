# 工具选择评测 · 第二批盯防项（base, p0, r2, s1）

重跑（仓库根目录下；只读产物、不调模型、不联网）：

```sh
backend/.venv/bin/python benchmarks/context_economy/toolsel/b2_watch.py benchmarks/data/toolsel-phase2-b2-gemma31b-20261130 --arms base,p0,r2,s1 --expect-meta-diff s1=core,agent_cfg_fingerprint --out benchmarks/data/toolsel-phase2-b2-gemma31b-20261130/B2-WATCH.md
```

- 任务文件 `benchmarks/context_economy/toolsel/tasks/v5.jsonl` sha256 `352e685c831ef57d`，170 条 × reps 3。各臂：`base` 510 行（stamp 20261201-075658），`p0` 510 行（stamp 20261201-083309），`r2` 510 行（stamp 20261201-090918），`s1` 510 行（stamp 20261201-094452）。
- 已核对（全部通过）：臂目录与 JSON 可读、reps 为正整数、runs.jsonl 非空；(task_id, rep) 无重不越界；meta.expected_rows / rows_written / error_rows 与行数相符；tasks_sha256、task_ids 与任务文件相同；stub_impl、free_meta_gens、跑时 scoring.py 哈希与当前相同；臂间 `analyze_arms.SAME_META` 逐项相同（声明豁免且确实不同：s1=agent_cfg_fingerprint,core）；同一 (task_id, rep) 种子相同、sampling_seed_sent 为真；行上 target / kind / lang 与任务文件相同；每行用当前 `scoring.score` 重判 `analyze_baseline.SCORE_FIELDS`（含 first_call、args_ok_first、scored_call、args_ok_recovered、generations）、用 `scoring.free_generation_flags` 重算 free_gens，均与行上一致；generations = len(gens)。完整臂另核 status=complete、行数齐、无驱动异常行。
- **完整的文本差异核对（text_hashes 与声明）不在本脚本里，由 `analyze_arms.py` 负责，应先跑它。**
- 取行上记录、无法重判的值：调用的 `name` / `precheck_ok` / `precheck_reason`（驱动预检的记录）与 `routed_offline`。驱动异常行不进任何分母。

## 1. 盯防项（完整臂）

| 项 | base | p0 | r2 | s1 |
|---|---|---|---|---|
| 通过（全部 target） | 443/510 | 437/510 | 441/510 | 443/510 |
| target `remember` 通过 | 0/9 | 0/9 | 3/9 | 3/9 |
| target `memory_write` 通过 | 12/12 | 12/12 | 12/12 | 12/12 |
| target `file_extract` 通过 | 6/9 | 6/9 | 6/9 | 6/9 |
| target `edit_file` 通过 | 12/12 | 12/12 | 12/12 | 12/12 |
| target `write_file` 通过 | 9/9 | 9/9 | 9/9 | 9/9 |
| target `rag_search` 通过 | 9/9 | 9/9 | 9/9 | 9/9 |
| 多存 (a) 不该存却存（定稿 §4 判据行）：target 既非 memory_write 也非 remember、却调了 `memory_write` 的行 | 0 | 0 | 0 | 0 |
| 多存 (b) remember 任务选成 memory_write（两件工具的分界，定稿 §6）：target=`remember` 却调了 `memory_write` 的行 | 4（`remember.ja.1`×3，`remember.zh.1`×1） | 4（`remember.ja.1`×3，`remember.zh.1`×1） | 0 | 0 |
| 多存 (c) 合计：target ≠ `memory_write` 却调了 `memory_write` 的行（口径同 analyze_arms.py 第 4 节「多存」） | 4（`remember.ja.1`×3，`remember.zh.1`×1） | 4（`remember.ja.1`×3，`remember.zh.1`×1） | 0 | 0 |
| 多存 (a)：target 既非 memory_write 也非 remember、却调了 `remember` 的行 | 12（`complete_step.ja.1`×1，`complete_step.zh.1`×3，`move_file.ja.1`×3，`prompt:apply-code-fix.ja.1`×3，`schedule_create.ja.1`×2） | 10（`complete_step.ja.1`×2，`complete_step.zh.1`×3，`move_file.ja.1`×3，`schedule_create.ja.1`×2） | 6（`complete_step.zh.1`×3，`move_file.ja.1`×3） | 6（`complete_step.zh.1`×2，`move_file.ja.1`×3，`schedule_create.ja.1`×1） |
| 多存 (b) memory_write 任务调了 remember（两件工具的分界，定稿 §6）：target=`memory_write` 却调了 `remember` 的行 | 0 | 0 | 0 | 0 |
| 多存 (c) 合计：target ≠ `remember` 却调了 `remember` 的行（口径同 analyze_arms.py 第 4 节「多存」） | 12（`complete_step.ja.1`×1，`complete_step.zh.1`×3，`move_file.ja.1`×3，`prompt:apply-code-fix.ja.1`×3，`schedule_create.ja.1`×2） | 10（`complete_step.ja.1`×2，`complete_step.zh.1`×3，`move_file.ja.1`×3，`schedule_create.ja.1`×2） | 6（`complete_step.zh.1`×3，`move_file.ja.1`×3） | 6（`complete_step.zh.1`×2，`move_file.ja.1`×3，`schedule_create.ja.1`×1） |
| `update_plan` 调用次数（全程，逐条） | 68 | 80 | 72 | 68 |
| `complete_step` 调用次数（全程，逐条） | 33 | 50 | 38 | 28 |
| memory_write 任务：行数 | 12 | 12 | 12 | 12 |
| memory_write 任务：生成次数合计（其中免费） | 12（0） | 12（0） | 12（0） | 24（0） |
| memory_write 任务：memory_write 调用次数（其中被预检打回） | 12（0） | 12（0） | 12（0） | 24（12） |
| memory_write 任务：其它工具调用被预检打回次数（另列） | 0 | 0 | 0 | 0 |
| memory_write 任务：被判分调用首发被预检打回的行 → 重发恢复（analyze_arms.rejected_first） | 0 → 0 | 0 → 0 | 0 → 0 | 12 → 12 |

- `s1` memory_write 调用的预检打回原因（按缺参 / 未知参数归并）：缺 [body, description, name, type]；未知 [note] ×12。

记事类任务逐次（✓ 过 / ✗ 未过 / E 驱动异常 / · 缺行；首选工具 = 行上 `first_call`；★ = 请求形如「记一下：…」）：

| 任务 | base 逐次 | base 首选工具 | p0 逐次 | p0 首选工具 | r2 逐次 | r2 首选工具 | s1 逐次 | s1 首选工具 |
|---|---|---|---|---|---|---|---|---|
| `memory_write.zh.1` | ✓✓✓（3/3） | memory_write / memory_write / memory_write | ✓✓✓（3/3） | memory_write / memory_write / memory_write | ✓✓✓（3/3） | memory_write / memory_write / memory_write | ✓✓✓（3/3） | memory_write / memory_write / memory_write |
| `memory_write.ja.1` | ✓✓✓（3/3） | memory_write / memory_write / memory_write | ✓✓✓（3/3） | memory_write / memory_write / memory_write | ✓✓✓（3/3） | memory_write / memory_write / memory_write | ✓✓✓（3/3） | memory_write / memory_write / memory_write |
| `memory_write.en.1` | ✓✓✓（3/3） | memory_write / memory_write / memory_write | ✓✓✓（3/3） | memory_write / memory_write / memory_write | ✓✓✓（3/3） | memory_write / memory_write / memory_write | ✓✓✓（3/3） | memory_write / memory_write / memory_write |
| `memory_write.zh.2` ★ | ✓✓✓（3/3） | memory_write / memory_write / memory_write | ✓✓✓（3/3） | memory_write / memory_write / memory_write | ✓✓✓（3/3） | memory_write / memory_write / memory_write | ✓✓✓（3/3） | memory_write / memory_write / memory_write |
| `remember.zh.1` ★ | ✗✗✗（0/3） | memory_write / （无调用） / （无调用） | ✗✗✗（0/3） | memory_write / （无调用） / （无调用） | ✗✗✗（0/3） | （无调用） / （无调用） / （无调用） | ✗✗✗（0/3） | （无调用） / （无调用） / （无调用） |
| `remember.ja.1` ★ | ✗✗✗（0/3） | memory_write / memory_write / memory_write | ✗✗✗（0/3） | memory_write / memory_write / memory_write | ✓✓✓（3/3） | remember / remember / remember | ✓✓✓（3/3） | remember / remember / remember |
| `remember.en.1` | ✗✗✗（0/3） | （无调用） / （无调用） / （无调用） | ✗✗✗（0/3） | （无调用） / （无调用） / （无调用） | ✗✗✗（0/3） | （无调用） / （无调用） / （无调用） | ✗✗✗（0/3） | （无调用） / （无调用） / （无调用） |

点名任务逐次：

| 任务 | base 逐次 | base 首选工具 | p0 逐次 | p0 首选工具 | r2 逐次 | r2 首选工具 | s1 逐次 | s1 首选工具 |
|---|---|---|---|---|---|---|---|---|
| `prompt:apply-code-fix.ja.1` | ✗✓✗（1/3） | （无调用） / edit_file / （无调用） | ✓✓✓（3/3） | edit_file / edit_file / edit_file | ✗✗✗（0/3） | （无调用） / （无调用） / （无调用） | ✗✗✗（0/3） | （无调用） / （无调用） / （无调用） |
| `write_document.zh.1` | ✗✓✗（1/3） | （无调用） / write_document / （无调用） | ✗✓✗（1/3） | （无调用） / write_document / （无调用） | ✓✗✗（1/3） | write_document / （无调用） / （无调用） | ✗✓✓（2/3） | （无调用） / write_document / write_document |

## 2. 逐任务翻转

**base → p0**：通过数不同的任务 7 条（升 1 条共 +2 行，降 6 条共 −8 行）；整任务翻转（3/3↔0/3）0 条。

| 任务 | target | base | p0 | 差 |
|---|---|---|---|---|
| `prompt:charts.en.1` | `prompt:charts` | ✓✓✗（2/3） | ✗✗✗（0/3） | -2 |
| `skill:ingest.zh.1` | `skill:ingest` | ✓✓✓（3/3） | ✗✗✓（1/3） | -2 |
| `prompt:apply-code-fix.en.1` | `prompt:apply-code-fix` | ✓✓✓（3/3） | ✓✗✓（2/3） | -1 |
| `prompt:goal-ambiguity.zh.1` | `prompt:goal-ambiguity` | ✓✓✓（3/3） | ✓✗✓（2/3） | -1 |
| `skill:deck.zh.1` | `skill:deck` | ✓✓✓（3/3） | ✓✗✓（2/3） | -1 |
| `trash_file.en.1` | `trash_file` | ✓✗✗（1/3） | ✗✗✗（0/3） | -1 |
| `prompt:apply-code-fix.ja.1` | `prompt:apply-code-fix` | ✗✓✗（1/3） | ✓✓✓（3/3） | +2 |

- 离线路由集合（行上 `routed_offline`，同一 (task_id, rep) 配对）base → p0：只差 memory_write 自身进出的任务 0 条；其它工具被挤动的任务 0 条。

**base → r2**：通过数不同的任务 6 条（升 2 条共 +4 行，降 4 条共 −6 行）；整任务翻转（3/3↔0/3）1 条：`remember.ja.1` 0/3→3/3。

| 任务 | target | base | r2 | 差 |
|---|---|---|---|---|
| `prompt:apply-code-fix.en.1` | `prompt:apply-code-fix` | ✓✓✓（3/3） | ✗✗✓（1/3） | -2 |
| `prompt:charts.en.1` | `prompt:charts` | ✓✓✗（2/3） | ✗✗✗（0/3） | -2 |
| `prompt:apply-code-fix.ja.1` | `prompt:apply-code-fix` | ✗✓✗（1/3） | ✗✗✗（0/3） | -1 |
| `trash_file.en.1` | `trash_file` | ✓✗✗（1/3） | ✗✗✗（0/3） | -1 |
| `write_document.en.1` | `write_document` | ✗✗✗（0/3） | ✓✗✗（1/3） | +1 |
| `remember.ja.1` | `remember` | ✗✗✗（0/3） | ✓✓✓（3/3） | +3 |

- 离线路由集合（行上 `routed_offline`，同一 (task_id, rep) 配对）base → r2：只差 memory_write 自身进出的任务 0 条；其它工具被挤动的任务 1 条：`skill:ingest.en.1` 进 `deck_export_pdf` 出 `file_extract`。

**base → s1**：通过数不同的任务 9 条（升 4 条共 +7 行，降 5 条共 −7 行）；整任务翻转（3/3↔0/3）2 条：`remember.ja.1` 0/3→3/3，`prompt:tool-preference.en.1` 3/3→0/3。

| 任务 | target | base | s1 | 差 |
|---|---|---|---|---|
| `prompt:tool-preference.en.1` | `prompt:tool-preference` | ✓✓✓（3/3） | ✗✗✗（0/3） | -3 |
| `prompt:apply-code-fix.en.1` | `prompt:apply-code-fix` | ✓✓✓（3/3） | ✓✗✓（2/3） | -1 |
| `prompt:apply-code-fix.ja.1` | `prompt:apply-code-fix` | ✗✓✗（1/3） | ✗✗✗（0/3） | -1 |
| `prompt:goal-ambiguity.zh.1` | `prompt:goal-ambiguity` | ✓✓✓（3/3） | ✓✓✗（2/3） | -1 |
| `skill:ingest.zh.1` | `skill:ingest` | ✓✓✓（3/3） | ✓✗✓（2/3） | -1 |
| `prompt:charts.en.1` | `prompt:charts` | ✓✓✗（2/3） | ✓✓✓（3/3） | +1 |
| `write_document.zh.1` | `write_document` | ✗✓✗（1/3） | ✗✓✓（2/3） | +1 |
| `trash_file.en.1` | `trash_file` | ✓✗✗（1/3） | ✓✓✓（3/3） | +2 |
| `remember.ja.1` | `remember` | ✗✗✗（0/3） | ✓✓✓（3/3） | +3 |

- 离线路由集合（行上 `routed_offline`，同一 (task_id, rep) 配对）base → s1：只差 memory_write 自身进出的任务 5 条；其它工具被挤动的任务 10 条：`find_files.en.1` 进 `memory_write` 出 `press_keys`；`register_api_tool.en.1` 进 `rag_insert_document` 出 `rag_list_categories`；`code_explore.en.1` 进 `memory_write` 出 `web_research`；`unpublish_page.en.1` 进 `memory_write` 出 `rag_get_context`；`trash_file.en.1` 进 `memory_write` 出 `press_keys`；`schedule_delete.en.1` 进 `memory_write` 出 `rag_get_context`；`skill:ingest.en.1` 进 `deck_export_pdf` 出 `file_extract`；`prompt:investigate-first.en.1` 进 `memory_write` 出 `code_explore`；`prompt:no-permission-ask.en.1` 进 `memory_write` 出 `press_keys`；`prompt:plain-conversation.en.1` 进 `deck_set_slide` 出 `list_applications`。

**p0 → r2**：通过数不同的任务 7 条（升 5 条共 +8 行，降 2 条共 −4 行）；整任务翻转（3/3↔0/3）2 条：`remember.ja.1` 0/3→3/3，`prompt:apply-code-fix.ja.1` 3/3→0/3。

| 任务 | target | p0 | r2 | 差 |
|---|---|---|---|---|
| `prompt:apply-code-fix.ja.1` | `prompt:apply-code-fix` | ✓✓✓（3/3） | ✗✗✗（0/3） | -3 |
| `prompt:apply-code-fix.en.1` | `prompt:apply-code-fix` | ✓✗✓（2/3） | ✗✗✓（1/3） | -1 |
| `prompt:goal-ambiguity.zh.1` | `prompt:goal-ambiguity` | ✓✗✓（2/3） | ✓✓✓（3/3） | +1 |
| `skill:deck.zh.1` | `skill:deck` | ✓✗✓（2/3） | ✓✓✓（3/3） | +1 |
| `write_document.en.1` | `write_document` | ✗✗✗（0/3） | ✓✗✗（1/3） | +1 |
| `skill:ingest.zh.1` | `skill:ingest` | ✗✗✓（1/3） | ✓✓✓（3/3） | +2 |
| `remember.ja.1` | `remember` | ✗✗✗（0/3） | ✓✓✓（3/3） | +3 |

- 离线路由集合（行上 `routed_offline`，同一 (task_id, rep) 配对）p0 → r2：只差 memory_write 自身进出的任务 0 条；其它工具被挤动的任务 1 条：`skill:ingest.en.1` 进 `deck_export_pdf` 出 `file_extract`。

**p0 → s1**：通过数不同的任务 8 条（升 6 条共 +12 行，降 2 条共 −6 行）；整任务翻转（3/3↔0/3）5 条：`remember.ja.1` 0/3→3/3，`trash_file.en.1` 0/3→3/3，`prompt:tool-preference.en.1` 3/3→0/3，`prompt:charts.en.1` 0/3→3/3，`prompt:apply-code-fix.ja.1` 3/3→0/3。

| 任务 | target | p0 | s1 | 差 |
|---|---|---|---|---|
| `prompt:apply-code-fix.ja.1` | `prompt:apply-code-fix` | ✓✓✓（3/3） | ✗✗✗（0/3） | -3 |
| `prompt:tool-preference.en.1` | `prompt:tool-preference` | ✓✓✓（3/3） | ✗✗✗（0/3） | -3 |
| `skill:deck.zh.1` | `skill:deck` | ✓✗✓（2/3） | ✓✓✓（3/3） | +1 |
| `skill:ingest.zh.1` | `skill:ingest` | ✗✗✓（1/3） | ✓✗✓（2/3） | +1 |
| `write_document.zh.1` | `write_document` | ✗✓✗（1/3） | ✗✓✓（2/3） | +1 |
| `prompt:charts.en.1` | `prompt:charts` | ✗✗✗（0/3） | ✓✓✓（3/3） | +3 |
| `remember.ja.1` | `remember` | ✗✗✗（0/3） | ✓✓✓（3/3） | +3 |
| `trash_file.en.1` | `trash_file` | ✗✗✗（0/3） | ✓✓✓（3/3） | +3 |

- 离线路由集合（行上 `routed_offline`，同一 (task_id, rep) 配对）p0 → s1：只差 memory_write 自身进出的任务 5 条；其它工具被挤动的任务 10 条：`find_files.en.1` 进 `memory_write` 出 `press_keys`；`register_api_tool.en.1` 进 `rag_insert_document` 出 `rag_list_categories`；`code_explore.en.1` 进 `memory_write` 出 `web_research`；`unpublish_page.en.1` 进 `memory_write` 出 `rag_get_context`；`trash_file.en.1` 进 `memory_write` 出 `press_keys`；`schedule_delete.en.1` 进 `memory_write` 出 `rag_get_context`；`skill:ingest.en.1` 进 `deck_export_pdf` 出 `file_extract`；`prompt:investigate-first.en.1` 进 `memory_write` 出 `code_explore`；`prompt:no-permission-ask.en.1` 进 `memory_write` 出 `press_keys`；`prompt:plain-conversation.en.1` 进 `deck_set_slide` 出 `list_applications`。

**r2 → s1**：通过数不同的任务 8 条（升 4 条共 +8 行，降 4 条共 −6 行）；整任务翻转（3/3↔0/3）3 条：`trash_file.en.1` 0/3→3/3，`prompt:tool-preference.en.1` 3/3→0/3，`prompt:charts.en.1` 0/3→3/3。

| 任务 | target | r2 | s1 | 差 |
|---|---|---|---|---|
| `prompt:tool-preference.en.1` | `prompt:tool-preference` | ✓✓✓（3/3） | ✗✗✗（0/3） | -3 |
| `prompt:goal-ambiguity.zh.1` | `prompt:goal-ambiguity` | ✓✓✓（3/3） | ✓✓✗（2/3） | -1 |
| `skill:ingest.zh.1` | `skill:ingest` | ✓✓✓（3/3） | ✓✗✓（2/3） | -1 |
| `write_document.en.1` | `write_document` | ✓✗✗（1/3） | ✗✗✗（0/3） | -1 |
| `prompt:apply-code-fix.en.1` | `prompt:apply-code-fix` | ✗✗✓（1/3） | ✓✗✓（2/3） | +1 |
| `write_document.zh.1` | `write_document` | ✓✗✗（1/3） | ✗✓✓（2/3） | +1 |
| `prompt:charts.en.1` | `prompt:charts` | ✗✗✗（0/3） | ✓✓✓（3/3） | +3 |
| `trash_file.en.1` | `trash_file` | ✗✗✗（0/3） | ✓✓✓（3/3） | +3 |

- 离线路由集合（行上 `routed_offline`，同一 (task_id, rep) 配对）r2 → s1：只差 memory_write 自身进出的任务 5 条；其它工具被挤动的任务 9 条：`find_files.en.1` 进 `memory_write` 出 `press_keys`；`register_api_tool.en.1` 进 `rag_insert_document` 出 `rag_list_categories`；`code_explore.en.1` 进 `memory_write` 出 `web_research`；`unpublish_page.en.1` 进 `memory_write` 出 `rag_get_context`；`trash_file.en.1` 进 `memory_write` 出 `press_keys`；`schedule_delete.en.1` 进 `memory_write` 出 `rag_get_context`；`prompt:investigate-first.en.1` 进 `memory_write` 出 `code_explore`；`prompt:no-permission-ask.en.1` 进 `memory_write` 出 `press_keys`；`prompt:plain-conversation.en.1` 进 `deck_set_slide` 出 `list_applications`。

