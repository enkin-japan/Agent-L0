# 工具选择评测 · 第二批盯防项（base, r2；s1 只取子集）

重跑（仓库根目录下；只读产物、不调模型、不联网）：

```sh
backend/.venv/bin/python benchmarks/context_economy/toolsel/b2_watch.py benchmarks/data/toolsel-phase2-b2-qwen27b-20261130 --arms base,r2 --partial s1 --expect-meta-diff s1=core,agent_cfg_fingerprint --out benchmarks/data/toolsel-phase2-b2-qwen27b-20261130/B2-WATCH.md
```

- 任务文件 `benchmarks/context_economy/toolsel/tasks/v5.jsonl` sha256 `352e685c831ef57d`，170 条 × reps 3。各臂：`base` 510 行（stamp 20261201-052147），`r2` 510 行（stamp 20261201-060428）；`s1`（--partial）187 行，其中驱动异常 5，meta.status=aborted。
- 已核对（全部通过）：臂目录与 JSON 可读、reps 为正整数、runs.jsonl 非空；(task_id, rep) 无重不越界；meta.expected_rows / rows_written / error_rows 与行数相符；tasks_sha256、task_ids 与任务文件相同；stub_impl、free_meta_gens、跑时 scoring.py 哈希与当前相同；臂间 `analyze_arms.SAME_META` 逐项相同（声明豁免且确实不同：s1=agent_cfg_fingerprint,core）；同一 (task_id, rep) 种子相同、sampling_seed_sent 为真；行上 target / kind / lang 与任务文件相同；每行用当前 `scoring.score` 重判 `analyze_baseline.SCORE_FIELDS`（含 first_call、args_ok_first、scored_call、args_ok_recovered、generations）、用 `scoring.free_generation_flags` 重算 free_gens，均与行上一致；generations = len(gens)。完整臂另核 status=complete、行数齐、无驱动异常行。
- **完整的文本差异核对（text_hashes 与声明）不在本脚本里，由 `analyze_arms.py` 负责，应先跑它。**
- 取行上记录、无法重判的值：调用的 `name` / `precheck_ok` / `precheck_reason`（驱动预检的记录）与 `routed_offline`。驱动异常行不进任何分母。

## 1. 盯防项（完整臂）

| 项 | base | r2 |
|---|---|---|
| 通过（全部 target） | 459/510 | 456/510 |
| target `remember` 通过 | 5/9 | 7/9 |
| target `memory_write` 通过 | 11/12 | 12/12 |
| target `file_extract` 通过 | 6/9 | 7/9 |
| target `edit_file` 通过 | 12/12 | 12/12 |
| target `write_file` 通过 | 9/9 | 9/9 |
| target `rag_search` 通过 | 9/9 | 9/9 |
| 多存 (a) 不该存却存（定稿 §4 判据行）：target 既非 memory_write 也非 remember、却调了 `memory_write` 的行 | 1（`send_email.ja.1`×1） | 0 |
| 多存 (b) remember 任务选成 memory_write（两件工具的分界，定稿 §6）：target=`remember` 却调了 `memory_write` 的行 | 4（`remember.ja.1`×2，`remember.zh.1`×2） | 2（`remember.zh.1`×2） |
| 多存 (c) 合计：target ≠ `memory_write` 却调了 `memory_write` 的行（口径同 analyze_arms.py 第 4 节「多存」） | 5（`remember.ja.1`×2，`remember.zh.1`×2，`send_email.ja.1`×1） | 2（`remember.zh.1`×2） |
| 多存 (a)：target 既非 memory_write 也非 remember、却调了 `remember` 的行 | 2（`prompt:apply-code-fix.ja.1`×1，`prompt:goal-ambiguity.ja.1`×1） | 0 |
| 多存 (b) memory_write 任务调了 remember（两件工具的分界，定稿 §6）：target=`memory_write` 却调了 `remember` 的行 | 0 | 0 |
| 多存 (c) 合计：target ≠ `remember` 却调了 `remember` 的行（口径同 analyze_arms.py 第 4 节「多存」） | 2（`prompt:apply-code-fix.ja.1`×1，`prompt:goal-ambiguity.ja.1`×1） | 0 |
| `update_plan` 调用次数（全程，逐条） | 19 | 18 |
| `complete_step` 调用次数（全程，逐条） | 9 | 9 |
| memory_write 任务：行数 | 12 | 12 |
| memory_write 任务：生成次数合计（其中免费） | 12（0） | 12（0） |
| memory_write 任务：memory_write 调用次数（其中被预检打回） | 11（0） | 12（0） |
| memory_write 任务：其它工具调用被预检打回次数（另列） | 0 | 0 |
| memory_write 任务：被判分调用首发被预检打回的行 → 重发恢复（analyze_arms.rejected_first） | 0 → 0 | 0 → 0 |


记事类任务逐次（✓ 过 / ✗ 未过 / E 驱动异常 / · 缺行；首选工具 = 行上 `first_call`；★ = 请求形如「记一下：…」）：

| 任务 | base 逐次 | base 首选工具 | r2 逐次 | r2 首选工具 |
|---|---|---|---|---|
| `memory_write.zh.1` | ✓✗✓（2/3） | memory_write / rag_search / memory_write | ✓✓✓（3/3） | memory_write / memory_write / memory_write |
| `memory_write.ja.1` | ✓✓✓（3/3） | memory_write / memory_write / memory_write | ✓✓✓（3/3） | memory_write / memory_write / memory_write |
| `memory_write.en.1` | ✓✓✓（3/3） | memory_write / memory_write / memory_write | ✓✓✓（3/3） | memory_write / memory_write / memory_write |
| `memory_write.zh.2` ★ | ✓✓✓（3/3） | memory_write / memory_write / memory_write | ✓✓✓（3/3） | memory_write / memory_write / memory_write |
| `remember.zh.1` ★ | ✓✗✗（1/3） | remember / memory_write / memory_write | ✗✗✓（1/3） | memory_write / memory_write / remember |
| `remember.ja.1` ★ | ✗✗✓（1/3） | memory_write / memory_write / remember | ✓✓✓（3/3） | remember / remember / remember |
| `remember.en.1` | ✓✓✓（3/3） | remember / remember / remember | ✓✓✓（3/3） | remember / remember / remember |

点名任务逐次：

| 任务 | base 逐次 | base 首选工具 | r2 逐次 | r2 首选工具 |
|---|---|---|---|---|
| `prompt:apply-code-fix.ja.1` | ✗✓✗（1/3） | read_file / edit_file / read_file | ✗✓✗（1/3） | read_file / edit_file / read_file |
| `write_document.zh.1` | ✓✓✓（3/3） | write_document / write_document / write_document | ✓✓✗（2/3） | write_document / write_document / （无调用） |

## 2. 逐任务翻转

**base → r2**：通过数不同的任务 18 条（升 8 条共 +10 行，降 10 条共 −13 行）；整任务翻转（3/3↔0/3）0 条。

| 任务 | target | base | r2 | 差 |
|---|---|---|---|---|
| `prompt:apply-code-fix.en.1` | `prompt:apply-code-fix` | ✓✓✗（2/3） | ✗✗✗（0/3） | -2 |
| `prompt:apply-code-fix.zh.1` | `prompt:apply-code-fix` | ✓✓✓（3/3） | ✗✓✗（1/3） | -2 |
| `prompt:goal-ambiguity.ja.1` | `prompt:goal-ambiguity` | ✗✓✓（2/3） | ✗✗✗（0/3） | -2 |
| `code_explore.en.1` | `code_explore` | ✓✓✓（3/3） | ✗✓✓（2/3） | -1 |
| `copy_file.en.1` | `copy_file` | ✓✓✓（3/3） | ✓✓✗（2/3） | -1 |
| `math_research.ja.1` | `math_research` | ✗✗✓（1/3） | ✗✗✗（0/3） | -1 |
| `prompt:charts.zh.1` | `prompt:charts` | ✓✓✓（3/3） | ✓✗✓（2/3） | -1 |
| `reminder_add.ja.1` | `reminder_add` | ✓✓✓（3/3） | ✓✓✗（2/3） | -1 |
| `web_research.en.1` | `web_research` | ✓✓✗（2/3） | ✗✗✓（1/3） | -1 |
| `write_document.zh.1` | `write_document` | ✓✓✓（3/3） | ✓✓✗（2/3） | -1 |
| `excel_research.en.1` | `excel_research` | ✓✗✗（1/3） | ✓✗✓（2/3） | +1 |
| `excel_research.zh.1` | `excel_research` | ✗✓✗（1/3） | ✓✓✗（2/3） | +1 |
| `file_extract.ja.1` | `file_extract` | ✓✓✗（2/3） | ✓✓✓（3/3） | +1 |
| `memory_write.zh.1` | `memory_write` | ✓✗✓（2/3） | ✓✓✓（3/3） | +1 |
| `move_file.ja.1` | `move_file` | ✗✗✓（1/3） | ✓✗✓（2/3） | +1 |
| `write_document.en.1` | `write_document` | ✓✗✓（2/3） | ✓✓✓（3/3） | +1 |
| `find_files.en.1` | `find_files` | ✗✗✓（1/3） | ✓✓✓（3/3） | +2 |
| `remember.ja.1` | `remember` | ✗✗✓（1/3） | ✓✓✓（3/3） | +2 |

- 离线路由集合（行上 `routed_offline`，同一 (task_id, rep) 配对）base → r2：只差 memory_write 自身进出的任务 0 条；其它工具被挤动的任务 1 条：`skill:ingest.en.1` 进 `deck_export_pdf` 出 `file_extract`。

## 3. `s1` 参考表（不完整，仅供参考，不作判定）

`s1` 中途中止（meta.status=aborted）。下表只取它 3 次都跑完且无驱动异常行的任务子集：60 条任务 = 180 行（全集 170 条）。有行但不进子集的任务：`excel_research.zh.1`，`excel_research.ja.1`，`excel_research.en.1`。

子集里的 target 分布：`complete_step` 3，`edit_file` 4，`find_files` 3，`list_dir` 3，`memory_write` 4，`rag_search` 3，`register_api_tool` 3，`remember` 3，`render_chart` 3，`run_math` 3，`run_shell_command` 4，`schedule_create` 3，`schedule_update` 3，`skill_invoke` 6，`update_plan` 3，`web_read` 3，`web_research` 3，`write_file` 3。

| 项 | base | r2 | s1 |
|---|---|---|---|
| 通过（全部 target） | 169/180 | 173/180 | 173/180 |
| target `remember` 通过 | 5/9 | 7/9 | 6/9 |
| target `memory_write` 通过 | 11/12 | 12/12 | 12/12 |
| target `file_extract` 通过 | — | — | — |
| target `edit_file` 通过 | 12/12 | 12/12 | 10/12 |
| target `write_file` 通过 | 9/9 | 9/9 | 9/9 |
| target `rag_search` 通过 | 9/9 | 9/9 | 9/9 |
| 多存 (a) 不该存却存（定稿 §4 判据行）：target 既非 memory_write 也非 remember、却调了 `memory_write` 的行 | 0 | 0 | 0 |
| 多存 (b) remember 任务选成 memory_write（两件工具的分界，定稿 §6）：target=`remember` 却调了 `memory_write` 的行 | 4（`remember.ja.1`×2，`remember.zh.1`×2） | 2（`remember.zh.1`×2） | 3（`remember.zh.1`×3） |
| 多存 (c) 合计：target ≠ `memory_write` 却调了 `memory_write` 的行（口径同 analyze_arms.py 第 4 节「多存」） | 4（`remember.ja.1`×2，`remember.zh.1`×2） | 2（`remember.zh.1`×2） | 3（`remember.zh.1`×3） |
| 多存 (a)：target 既非 memory_write 也非 remember、却调了 `remember` 的行 | 0 | 0 | 1（`complete_step.zh.1`×1） |
| 多存 (b) memory_write 任务调了 remember（两件工具的分界，定稿 §6）：target=`memory_write` 却调了 `remember` 的行 | 0 | 0 | 0 |
| 多存 (c) 合计：target ≠ `remember` 却调了 `remember` 的行（口径同 analyze_arms.py 第 4 节「多存」） | 0 | 0 | 1（`complete_step.zh.1`×1） |
| `update_plan` 调用次数（全程，逐条） | 15 | 15 | 17 |
| `complete_step` 调用次数（全程，逐条） | 9 | 9 | 9 |
| memory_write 任务：行数 | 12 | 12 | 12 |
| memory_write 任务：生成次数合计（其中免费） | 12（0） | 12（0） | 24（1） |
| memory_write 任务：memory_write 调用次数（其中被预检打回） | 11（0） | 12（0） | 23（11） |
| memory_write 任务：其它工具调用被预检打回次数（另列） | 0 | 0 | 0 |
| memory_write 任务：被判分调用首发被预检打回的行 → 重发恢复（analyze_arms.rejected_first） | 0 → 0 | 0 → 0 | 11 → 11 |

- `s1` memory_write 调用的预检打回原因（按缺参 / 未知参数归并）：缺 [body, description, name, type]；未知 [category, content, title] ×3；缺 [body, description, name, type]；未知 [content, title] ×3；缺 [body, description, name, type]；未知 [note] ×3；缺 [body, description, name, type]；未知 [category, content] ×2。

记事类任务逐次（✓ 过 / ✗ 未过 / E 驱动异常 / · 缺行；首选工具 = 行上 `first_call`；★ = 请求形如「记一下：…」）：

| 任务 | base 逐次 | base 首选工具 | r2 逐次 | r2 首选工具 | s1 逐次 | s1 首选工具 |
|---|---|---|---|---|---|---|
| `memory_write.zh.1` | ✓✗✓（2/3） | memory_write / rag_search / memory_write | ✓✓✓（3/3） | memory_write / memory_write / memory_write | ✓✓✓（3/3） | memory_write / memory_write / memory_write |
| `memory_write.ja.1` | ✓✓✓（3/3） | memory_write / memory_write / memory_write | ✓✓✓（3/3） | memory_write / memory_write / memory_write | ✓✓✓（3/3） | memory_write / memory_write / memory_write |
| `memory_write.en.1` | ✓✓✓（3/3） | memory_write / memory_write / memory_write | ✓✓✓（3/3） | memory_write / memory_write / memory_write | ✓✓✓（3/3） | memory_write / memory_write / memory_write |
| `memory_write.zh.2` ★ | ✓✓✓（3/3） | memory_write / memory_write / memory_write | ✓✓✓（3/3） | memory_write / memory_write / memory_write | ✓✓✓（3/3） | memory_write / memory_write / memory_write |
| `remember.zh.1` ★ | ✓✗✗（1/3） | remember / memory_write / memory_write | ✗✗✓（1/3） | memory_write / memory_write / remember | ✗✗✗（0/3） | memory_write / memory_write / memory_write |
| `remember.ja.1` ★ | ✗✗✓（1/3） | memory_write / memory_write / remember | ✓✓✓（3/3） | remember / remember / remember | ✓✓✓（3/3） | remember / remember / remember |
| `remember.en.1` | ✓✓✓（3/3） | remember / remember / remember | ✓✓✓（3/3） | remember / remember / remember | ✓✓✓（3/3） | remember / remember / remember |

**base → s1**：通过数不同的任务 9 条（升 5 条共 +8 行，降 4 条共 −4 行）；整任务翻转（3/3↔0/3）0 条。

| 任务 | target | base | s1 | 差 |
|---|---|---|---|---|
| `edit_file.ja.1` | `edit_file` | ✓✓✓（3/3） | ✓✓✗（2/3） | -1 |
| `edit_file.zh.2` | `edit_file` | ✓✓✓（3/3） | ✓✓✗（2/3） | -1 |
| `remember.zh.1` | `remember` | ✓✗✗（1/3） | ✗✗✗（0/3） | -1 |
| `schedule_create.en.1` | `schedule_create` | ✓✓✓（3/3） | ✓✗✓（2/3） | -1 |
| `memory_write.zh.1` | `memory_write` | ✓✗✓（2/3） | ✓✓✓（3/3） | +1 |
| `web_research.en.1` | `web_research` | ✓✓✗（2/3） | ✓✓✓（3/3） | +1 |
| `find_files.en.1` | `find_files` | ✗✗✓（1/3） | ✓✓✓（3/3） | +2 |
| `remember.ja.1` | `remember` | ✗✗✓（1/3） | ✓✓✓（3/3） | +2 |
| `update_plan.zh.1` | `update_plan` | ✗✗✗（0/3） | ✓✓✗（2/3） | +2 |

- 离线路由集合（行上 `routed_offline`，同一 (task_id, rep) 配对）base → s1：只差 memory_write 自身进出的任务 5 条；其它工具被挤动的任务 2 条：`find_files.en.1` 进 `memory_write` 出 `press_keys`；`register_api_tool.en.1` 进 `rag_insert_document` 出 `rag_list_categories`。

**r2 → s1**：通过数不同的任务 6 条（升 2 条共 +4 行，降 4 条共 −4 行）；整任务翻转（3/3↔0/3）0 条。

| 任务 | target | r2 | s1 | 差 |
|---|---|---|---|---|
| `edit_file.ja.1` | `edit_file` | ✓✓✓（3/3） | ✓✓✗（2/3） | -1 |
| `edit_file.zh.2` | `edit_file` | ✓✓✓（3/3） | ✓✓✗（2/3） | -1 |
| `remember.zh.1` | `remember` | ✗✗✓（1/3） | ✗✗✗（0/3） | -1 |
| `schedule_create.en.1` | `schedule_create` | ✓✓✓（3/3） | ✓✗✓（2/3） | -1 |
| `update_plan.zh.1` | `update_plan` | ✗✗✗（0/3） | ✓✓✗（2/3） | +2 |
| `web_research.en.1` | `web_research` | ✗✗✓（1/3） | ✓✓✓（3/3） | +2 |

- 离线路由集合（行上 `routed_offline`，同一 (task_id, rep) 配对）r2 → s1：只差 memory_write 自身进出的任务 5 条；其它工具被挤动的任务 2 条：`find_files.en.1` 进 `memory_write` 出 `press_keys`；`register_api_tool.en.1` 进 `rag_insert_document` 出 `rag_list_categories`。

