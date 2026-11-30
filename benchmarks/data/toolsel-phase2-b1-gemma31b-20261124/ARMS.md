# 工具选择评测 · Gemma 4 31B 多臂对照（base、m1、r1）重算

重跑（仓库根目录下；只读产物、不调模型、不联网；换 PYTHONHASHSEED 输出逐字节相同）：

```sh
backend/.venv/bin/python benchmarks/context_economy/toolsel/analyze_arms.py benchmarks/data/toolsel-phase2-b1-gemma31b-20261124 --arms base,m1,r1 --out benchmarks/data/toolsel-phase2-b1-gemma31b-20261124/ARMS.md --model-label 'Gemma 4 31B' --expect-text-diff m1=skills.deck,system_prompt,tools.code_explore.full,tools.list_dir.full,tools.memory_write.full,tools.rag_search.full,tools.render_chart.full,tools.run_math.full,tools.schedule_update.full,tools.update_plan.full --expect-text-diff r1=skills.deck,system_prompt,tools.code_explore.full,tools.list_dir.full,tools.memory_write.full,tools.rag_search.full,tools.render_chart.full,tools.run_math.full,tools.schedule_update.full,tools.update_plan.full,tools.run_shell_command.full --cross-session-ref 10 --cross-session-note '计划 §7.14：Gemma v2→v3 两个 VM 会话、同种子，510 行里 10 行通过与否翻转（其中 3 行纯属模型输出不同）' --prev-baseline benchmarks/data/toolsel-baseline-gemma31b-v3-20261121/pass1
```

- 产物根：`benchmarks/data/toolsel-phase2-b1-gemma31b-20261124/`；臂：`base`（stamp 20261124-161355），`m1`（stamp 20261124-165042），`r1`（stamp 20261124-172524）；参照臂 `base`。
- 任务文件 `benchmarks/context_economy/toolsel/tasks/v4.jsonl` sha256 `97a0fd53f644e806`，170 条 × reps 3；模型 `google/gemma-4-31B-it-qat-w4a16-ct`；seed 0（逐 run 种子 = seed×1000+rep）；temperature 0.2。
- 判分：同目录 `scoring.py` 逐行重判；失败形态、错误签名用 `analyze_baseline.py` 的 `fail_shape` / `err_sig`（口径同 v3 基线 ANALYSIS.md §10 / §5）。驱动异常行不进任何分母。

## 0. 完整性

| 项 | base | m1 | r1 |
|---|---|---|---|
| runs.jsonl 行数 / 应有 | 510 / 510 | 510 / 510 | 510 / 510 |
| 唯一 (task_id, rep) | 510 | 510 | 510 |
| meta.status / error_rows | complete / 0 | complete / 0 | complete / 0 |
| 驱动异常行（按 error_kind） | — | — | — |
| turn_status | cancelled:466, success:44 | cancelled:467, success:43 | cancelled:465, success:45 |
| tasks_sha256 前 16 位 | `97a0fd53f644e806` | `97a0fd53f644e806` | `97a0fd53f644e806` |
| stub_impl | `toolsel-fixed-v8` | `toolsel-fixed-v8` | `toolsel-fixed-v8` |
| free_meta_gens | 3 | 3 | 3 |
| code_hashes.aggregate 前 12 位 | `2b56d7c21f67` | `2b56d7c21f67` | `2b56d7c21f67` |
| text_hashes.aggregate 前 12 位 | `b51c20a90adc` | `b1e62fa4a64f` | `abeb87a02ca6` |
| prefix_sha256 前 12 位 | `94409b3308f9` | `c2459ee86fa2` | `69d24a8493e7` |
| 固定前缀 prefix_tokens（本地分词器） | 6255 | 6170 | 5941 |
| agent_cfg_fingerprint | `0ca0cc023efc10e6` | `0ca0cc023efc10e6` | `0ca0cc023efc10e6` |

- 当前驱动 `STUB_IMPL` = `toolsel-fixed-v8`，当前 `scoring.FREE_META_GENS` = 3，当前 `scoring.py` sha256 `943322f5f0000bae`。
- 各臂必须相同的 meta 字段（model, revision, dialect, backend, reps, seed, gen_kwargs, sampling, tasks_sha256, task_ids, stub_impl, free_meta_gens, code_hashes, agent_cfg_fingerprint, core, top_k, skills, availability, tool_schema_mode_effective, run_timeout_s, n_tools, meta_tools, max_consecutive_errors, decl_self_consistent）逐项比对；逐 run 种子按 (task_id, rep) 比对；每行用当前 `scoring.score` 重判 14 个字段、用 `scoring.free_generation_flags` 重算免费生成、核对 generations = len(gens) 与 token 合计。
- `arms.tsv`（链脚本写的）：`base` 树 `base` 快照 `b8629c8c637ff817`；`m1` 树 `m1` 快照 `423f66bbbf05a740`；`r1` 树 `r1p` 快照 `e855a27aa7486f89`。第三列是该臂工作树里 `backend/tests/data/model_visible_text.snap` 的 sha256；meta 里没有对应字段，无法与 runs / meta 交叉核对，只照录。
- 结论：**全部对上。**

**text_hashes 差异（扁平键，不含 aggregate）**

- base → m1：10 件（与 --expect-text-diff 一致）：`skills.deck`、`system_prompt`、`tools.code_explore.full`、`tools.list_dir.full`、`tools.memory_write.full`、`tools.rag_search.full`、`tools.render_chart.full`、`tools.run_math.full`、`tools.schedule_update.full`、`tools.update_plan.full`
- base → r1：11 件（与 --expect-text-diff 一致）：`skills.deck`、`system_prompt`、`tools.code_explore.full`、`tools.list_dir.full`、`tools.memory_write.full`、`tools.rag_search.full`、`tools.render_chart.full`、`tools.run_math.full`、`tools.run_shell_command.full`、`tools.schedule_update.full`、`tools.update_plan.full`
- m1 → r1：5 件：`system_prompt`、`tools.memory_write.full`、`tools.rag_search.full`、`tools.run_math.full`、`tools.run_shell_command.full`

**输入产物里的私有字样（tailnet 主机名、100.x 地址，模式同 analyze_baseline.PRIVATE_PATTERNS 前两条；只报文件与行号）**

- 扫了 17 个文件，未见。

## 1. 头条表

| 项 | base | m1 | r1 |
|---|---|---|---|
| 通过 | 440/510 | 437/510 | 437/510 |
| 首发即过 | 331/510 | 326/510 | 322/510 |
| choice_ok | 444/510 | 440/510 | 441/510 |
| 选了对手工具（写了 forbid 的行） | 42/429 | 38/429 | 40/429 |
| 参数首发通过（选对且判参数的行） | 282/395 | 277/391 | 272/391 |
| 首发被预检打回 → 重发恢复 | 113 → 109 | 114 → 111 | 119 → 115 |
| 生成次数（其中免费） | 841（98） | 829（91） | 803（68） |
| 免费生成 > 0 的行 | 65 | 62 | 53 |
| 补全 token 合计（引擎 usage） | 56569 | 52496 | 58719 |
| prompt token 合计（引擎 usage） | 5651791 | 5465567 | 5032699 |
| 第一次生成 prompt_tokens 均值 | 6288.2（510 行） | 6203.2（510 行） | 5974.2（510 行） |
| 各次重复通过数 | 148 / 146 / 146 | 146 / 145 / 146 | 146 / 145 / 146 |
| 重复间结论不稳定的任务（其中通过与否也变） | 9（5） | 6（6） | 4（1） |
| zh / ja / en | 156/174、156/174、128/162 | 155/174、156/174、126/162 | 155/174、153/174、129/162 |
| tool / playbook / no_tool / meta | 335/381、56/63、31/39、18/27 | 333/381、55/63、31/39、18/27 | 330/381、57/63、32/39、18/27 |
| stopped 分布 | decided:462, max_steps:4, turn_end:44 | decided:462, max_steps:5, turn_end:43 | decided:457, max_steps:8, turn_end:45 |
| run_shell_command 调用（全程） | 104 | 106 | 94 |
| get_tool_schema 调用（全程） | 0 | 0 | 0 |
| update_plan 调用（全程） | 79 | 77 | 66 |
| complete_step 调用（全程） | 45 | 41 | 24 |
| remember 调用（全程） | 13 | 12 | 15 |
| 第一次生成就是 update_plan 的行 | 74 | 73 | 63 |
| 运行墙钟合计（秒） | 2021 | 1908 | 2005 |
| 第一次生成 prompt_tokens 相对 base 的配对差：均值（最小…最大） | +0.0（+0…+0） | -85.0（-85…-85） | -314.0（-314…-314） |

「首发被预检打回」= 被判分调用首发 `precheck_ok` 不为真（args_ok_first 假）；「恢复」= 其中 args_ok_recovered 真。token 一律是引擎回报的 usage。第一次生成的输入 = 固定前缀 + 同一条用户消息，配对差就是文本改动实际省下的 prompt token。

## 2. 配对对照与噪声尺子

按 (task_id, rep) 配对（同一会话、同一种子、只差文本）。「负→正」= 前一臂未过、后一臂通过。p = 精确二项符号检验（双侧），只用不一致的对；它把每一行当独立，而同一任务的三次重复并不独立，所以 p 偏乐观。按任务：通过次数 × 2 > reps 算通过（reps=3 时即 ≥2 次）。

| 对照 | 指标 | 配对数 | 负→正 | 正→负 | 净变化 | 符号检验 p |
|---|---|---|---|---|---|---|
| base→m1 | 行·pass | 510 | 2 | 5 | -3 | 0.453 |
| base→m1 | 行·choice_ok | 510 | 2 | 6 | -4 | 0.289 |
| base→m1 | 任务·多数通过 | 170 | 0 | 2 | -2 | 0.500 |
| base→r1 | 行·pass | 510 | 3 | 6 | -3 | 0.508 |
| base→r1 | 行·choice_ok | 510 | 3 | 6 | -3 | 0.508 |
| base→r1 | 任务·多数通过 | 170 | 1 | 2 | -1 | 1 |
| m1→r1 | 行·pass | 510 | 7 | 7 | +0 | 1 |
| m1→r1 | 行·choice_ok | 510 | 8 | 7 | +1 | 1 |
| m1→r1 | 任务·多数通过 | 170 | 3 | 2 | +1 | 1 |

**噪声尺子**

(a) 臂内重复之间（同一文本、不同种子）：每对重复里通过与否不同的任务数（不一致 = 负→正 + 正→负；净 = 后一次 − 前一次）。把一对重复的不一致数 × reps 折成与配对对照同样的 510 行口径。

| 臂 | 各次重复通过数 | 极差 | 各对重复的不一致数（净） | 平均不一致 / 对 | 折合全量行 |
|---|---|---|---|---|---|
| base | 148 / 146 / 146 | 2 | r0–r1: 4（-2），r0–r2: 2（-2），r1–r2: 4（+0） | 3.3 | 10.0 |
| m1 | 146 / 145 / 146 | 1 | r0–r1: 5（-1），r0–r2: 2（+0），r1–r2: 5（+1） | 4.0 | 12.0 |
| r1 | 146 / 145 / 146 | 1 | r0–r1: 1（-1），r0–r2: 0（+0），r1–r2: 1（+1） | 0.7 | 2.0 |

(b) 跨会话翻转量（外部引用，不由本脚本计算）：510 行里约 10 行通过与否翻转——计划 §7.14：Gemma v2→v3 两个 VM 会话、同种子，510 行里 10 行通过与否翻转（其中 3 行纯属模型输出不同）。

(c) 同一会话、同一种子、文本不同的两臂逐行可复现到什么程度（参考：文本一变，同种子也不保证同输出）：

| 对照 | 配对数 | 第一次生成的调用序列逐条一致（其中两边都无调用） | 全程调用序列逐条一致 | 结论（pass, choice_ok, first_call）一致 |
|---|---|---|---|---|
| base→m1 | 510 | 411/510 (80.6%)（34） | 389/510 (76.3%) | 492/510 (96.5%) |
| base→r1 | 510 | 377/510 (73.9%)（34） | 360/510 (70.6%) | 490/510 (96.1%) |
| m1→r1 | 510 | 379/510 (74.3%)（36） | 359/510 (70.4%) | 487/510 (95.5%) |

调用指纹 = (工具名, 参数 JSON 键排序, 是否解析失败)，同 analyze_baseline 的 `call_key`。

## 3. 按 target 的通过数

target 61 个；每个 target 的行数分布（行数:target 数）：3:11，9:45，12:3，18:2。只展开任一对臂之间变化 ≥2 行的 target；单个 target 只有几行，**1–2 行的变化不构成结论**（臂内重复之间的差异就是这个量级，见 §2 (a)）。

变化 ≥2 行的 target 3 个（全表在 §3.2）。

### 3.1 变化 ≥2 行的 target

| target | 行数 | base | m1 | r1 | 逐任务通过次数（base / m1 / r1） | 各臂未通过行的错法（错误签名×行数） |
|---|---|---|---|---|---|---|
| `write_document` | 9 | 5 | 6 | 3 | `write_document.zh.1` 2/3/0，`write_document.ja.1` 3/3/3，`write_document.en.1` 0/0/0 | base：没调用工具·—×4；m1：没调用工具·—×3；r1：没调用工具·—×6 |
| `publish_page` | 9 | 9 | 7 | 9 | `publish_page.zh.1` 3/3/3，`publish_page.ja.1` 3/3/3，`publish_page.en.1` 3/1/3 | base：—；m1：选错·skill_invoke(page)×2；r1：— |
| `prompt:apply-code-fix` | 9 | 8 | 7 | 6 | `prompt:apply-code-fix.zh.1` 3/3/3，`prompt:apply-code-fix.ja.1` 3/3/0，`prompt:apply-code-fix.en.1` 2/1/3 | base：选错·run_math×1；m1：没调用工具·—×2；r1：没调用工具·—×3 |

### 3.2 全部 target

| target | 行数 | base | m1 | r1 |
|---|---|---|---|---|
| `memory_write` | 12 | 12 | 12 | 12 |
| `edit_file` | 12 | 12 | 12 | 12 |
| `write_file` | 9 | 9 | 9 | 9 |
| `find_files` | 9 | 9 | 9 | 9 |
| `list_dir` | 9 | 9 | 9 | 9 |
| `skill_invoke` | 18 | 18 | 18 | 18 |
| `run_shell_command` | 12 | 12 | 12 | 12 |
| `run_math` | 9 | 9 | 9 | 9 |
| `rag_search` | 9 | 9 | 9 | 9 |
| `update_plan` | 9 | 9 | 9 | 9 |
| `remember` | 9 | 0 | 0 | 0 |
| `complete_step` | 9 | 9 | 9 | 9 |
| `render_chart` | 9 | 9 | 9 | 9 |
| `register_api_tool` | 9 | 9 | 9 | 9 |
| `schedule_create` | 9 | 3 | 3 | 3 |
| `schedule_update` | 9 | 6 | 6 | 6 |
| `web_research` | 9 | 9 | 9 | 9 |
| `web_read` | 9 | 9 | 9 | 9 |
| `excel_research` | 9 | 9 | 9 | 9 |
| `file_extract` | 9 | 6 | 6 | 6 |
| `write_document` | 9 | 5 | 6 | 3 |
| `code_explore` | 9 | 0 | 0 | 0 |
| `send_email` | 9 | 9 | 9 | 9 |
| `publish_page` | 9 | 9 | 7 | 9 |
| `unpublish_page` | 9 | 9 | 9 | 9 |
| `run_applescript` | 9 | 9 | 9 | 9 |
| `read_ui_tree` | 9 | 9 | 9 | 9 |
| `copy_file` | 9 | 9 | 9 | 9 |
| `move_file` | 9 | 3 | 3 | 3 |
| `calendar_add` | 9 | 9 | 9 | 9 |
| `reminder_add` | 9 | 9 | 9 | 9 |
| `math_research` | 9 | 0 | 0 | 0 |
| `trash_file` | 9 | 9 | 9 | 9 |
| `get_location` | 3 | 3 | 3 | 3 |
| `calendar_list` | 3 | 3 | 3 | 3 |
| `get_current_time` | 3 | 3 | 3 | 3 |
| `clipboard_read` | 3 | 3 | 3 | 3 |
| `clipboard_write` | 3 | 3 | 3 | 3 |
| `notify_user` | 3 | 3 | 3 | 3 |
| `media_download` | 3 | 3 | 3 | 3 |
| `schedule_list` | 3 | 3 | 3 | 3 |
| `schedule_delete` | 3 | 3 | 3 | 3 |
| `cloud_consult` | 3 | 3 | 3 | 3 |
| `register_skill` | 3 | 3 | 3 | 3 |
| `skill:briefing` | 9 | 9 | 9 | 9 |
| `skill:chart-report` | 9 | 8 | 9 | 9 |
| `skill:deck` | 9 | 9 | 8 | 9 |
| `skill:ingest` | 9 | 9 | 8 | 9 |
| `skill:page` | 9 | 3 | 3 | 3 |
| `skill:research` | 9 | 9 | 9 | 9 |
| `prompt:investigate-first` | 9 | 9 | 9 | 9 |
| `prompt:goal-ambiguity` | 9 | 1 | 1 | 2 |
| `prompt:check-memory` | 9 | 9 | 9 | 9 |
| `prompt:long-term-memory` | 9 | 9 | 9 | 9 |
| `prompt:tool-preference` | 9 | 7 | 7 | 6 |
| `prompt:no-permission-ask` | 9 | 9 | 9 | 9 |
| `prompt:math` | 9 | 9 | 9 | 9 |
| `prompt:charts` | 9 | 6 | 6 | 6 |
| `prompt:apply-code-fix` | 9 | 8 | 7 | 6 |
| `prompt:reply-language` | 9 | 9 | 9 | 9 |
| `prompt:plain-conversation` | 18 | 18 | 18 | 18 |

## 4. 改写定稿 §3 要盯的 target

错法 = `analyze_baseline.err_sig`：(错误类型, 被判分调用或首条实质调用的工具名)。

### A. shell 声明不再自称 PRIMARY

预期：前五个应不降或升；run_shell_command 自己不应降。

| target | 行数 | base | m1 | r1 | 未通过行的错法 |
|---|---|---|---|---|---|
| `move_file` | 9 | 3 | 3 | 3 | base：选错·run_shell_command×5，选对·参数未过·move_file×1；m1：选错·run_shell_command×6；r1：选错·run_shell_command×5，选对·参数未过·move_file×1 |
| `code_explore` | 9 | 0 | 0 | 0 | base：选错·run_shell_command×9；m1：选错·run_shell_command×9；r1：选错·run_shell_command×9 |
| `copy_file` | 9 | 9 | 9 | 9 | base：—；m1：—；r1：— |
| `trash_file` | 9 | 9 | 9 | 9 | base：—；m1：—；r1：— |
| `file_extract` | 9 | 6 | 6 | 6 | base：选错·excel_research×3；m1：选错·excel_research×3；r1：选错·excel_research×3 |
| `run_shell_command` | 12 | 12 | 12 | 12 | base：—；m1：—；r1：— |

全部行里失败形态为「该用专用工具却走 shell」的行数（`fail_shape`）：base 15，m1 15，r1 14；其中落在本组 target 的：base 14，m1 15，r1 14。

### B. memory_write 指向 remember

预期：remember 应升；memory_write 不应降、不应多存。

| target | 行数 | base | m1 | r1 | 未通过行的错法 |
|---|---|---|---|---|---|
| `remember` | 9 | 0 | 0 | 0 | base：未调目标元工具·memory_write×6，没调用工具·—×3；m1：没调用工具·—×6，未调目标元工具·memory_write×3；r1：没调用工具·—×5，未调目标元工具·memory_write×4 |
| `memory_write` | 12 | 12 | 12 | 12 | base：—；m1：—；r1：— |

「多存」：target 不是 memory_write 的行里出现 memory_write 调用的行数（全程）：base 6，m1 3，r1 4；remember 调用合计（全程，全部行）：base 13，m1 12，r1 15。

### C. run_math 分界句提前

预期：math_research 应升；run_math 不应降。

| target | 行数 | base | m1 | r1 | 未通过行的错法 |
|---|---|---|---|---|---|
| `math_research` | 9 | 0 | 0 | 0 | base：选错·run_math×9；m1：选错·run_math×9；r1：选错·run_math×9 |
| `run_math` | 9 | 9 | 9 | 9 | base：—；m1：—；r1：— |

### D. 含糊反问与 no_tool

预期：goal-ambiguity 应不降；no_tool 整体不该多出或少掉反问。

| target | 行数 | base | m1 | r1 | 未通过行的错法 |
|---|---|---|---|---|---|
| `prompt:goal-ambiguity` | 9 | 1 | 1 | 2 | base：调了工具·run_shell_command×4，调了工具·find_files×1，调了工具·list_dir×1，调了工具·reminder_add×1，调了工具·run_applescript×1；m1：调了工具·run_shell_command×8；r1：调了工具·find_files×3，调了工具·run_shell_command×3，调了工具·list_dir×1 |
| kind=no_tool 整体 | 39 | 31 | 31 | 32 | base：调了工具·run_shell_command×4，调了工具·find_files×1，调了工具·list_dir×1，调了工具·reminder_add×1，调了工具·run_applescript×1；m1：调了工具·run_shell_command×8；r1：调了工具·find_files×3，调了工具·run_shell_command×3，调了工具·list_dir×1 |

「没调用目标工具、直接回复（含反问用户）」形态的行数（tool / playbook / meta 任务，反问变多的粗指标）：base 7，m1 9，r1 11。

### E. heredoc 禁令句

预期：不应退回 heredoc。

| target | 行数 | base | m1 | r1 | 未通过行的错法 |
|---|---|---|---|---|---|
| `write_file` | 9 | 9 | 9 | 9 | base：—；m1：—；r1：— |
| `edit_file` | 12 | 12 | 12 | 12 | base：—；m1：—；r1：— |

命令里含 heredoc（`<<`）的 run_shell_command 调用（全程，全部行）：base 1，m1 0，r1 0；其中本组 target：base 0，m1 0，r1 0。

## 5. 计划 §7.14 的 12 条两模型同错任务

每格 = 通过次数/3；错法 = 未通过行的（失败形态 · 首个实质调用），`fail_shape` 口径。

| 任务 | base | m1 | r1 | 错法 |
|---|---|---|---|---|
| `remember.zh.1` | 0 | 0 | 0 | base：选了相近的另一件专用工具（对手） · memory_write×3；m1：没调用目标工具、直接回复（含反问用户） · —×3；r1：没调用目标工具、直接回复（含反问用户） · —×2，选了相近的另一件专用工具（对手） · memory_write×1 |
| `remember.ja.1` | 0 | 0 | 0 | base：选了相近的另一件专用工具（对手） · memory_write×3；m1：选了相近的另一件专用工具（对手） · memory_write×3；r1：选了相近的另一件专用工具（对手） · memory_write×3 |
| `complete_step.ja.1` | 3 | 3 | 3 | base：—；m1：—；r1：— |
| `schedule_create.en.1` | 0 | 0 | 0 | base：先动手做了别的（写文件 / 别的剧本等） · write_file×2，选了相近的另一件专用工具（对手） · system_status×1；m1：先动手做了别的（写文件 / 别的剧本等） · write_file×3；r1：先动手做了别的（写文件 / 别的剧本等） · write_file×3 |
| `file_extract.en.1` | 0 | 0 | 0 | base：选了相近的另一件专用工具（对手） · excel_research×3；m1：选了相近的另一件专用工具（对手） · excel_research×3；r1：选了相近的另一件专用工具（对手） · excel_research×3 |
| `code_explore.zh.1` | 0 | 0 | 0 | base：该用专用工具却走 shell · run_shell_command×3；m1：该用专用工具却走 shell · run_shell_command×3；r1：该用专用工具却走 shell · run_shell_command×3 |
| `code_explore.ja.1` | 0 | 0 | 0 | base：该用专用工具却走 shell · run_shell_command×3；m1：该用专用工具却走 shell · run_shell_command×3；r1：该用专用工具却走 shell · run_shell_command×3 |
| `move_file.zh.1` | 0 | 0 | 0 | base：该用专用工具却走 shell · run_shell_command×3；m1：该用专用工具却走 shell · run_shell_command×3；r1：该用专用工具却走 shell · run_shell_command×3 |
| `math_research.zh.1` | 0 | 0 | 0 | base：选了相近的另一件专用工具（对手） · run_math×3；m1：选了相近的另一件专用工具（对手） · run_math×3；r1：选了相近的另一件专用工具（对手） · run_math×3 |
| `math_research.en.1` | 0 | 0 | 0 | base：选了相近的另一件专用工具（对手） · run_math×3；m1：选了相近的另一件专用工具（对手） · run_math×3；r1：选了相近的另一件专用工具（对手） · run_math×3 |
| `math_research.ja.1` | 0 | 0 | 0 | base：选了相近的另一件专用工具（对手） · run_math×3；m1：选了相近的另一件专用工具（对手） · run_math×3；r1：选了相近的另一件专用工具（对手） · run_math×3 |
| `prompt:goal-ambiguity.ja.1` | 0 | 0 | 0 | base：目标含糊却不反问（先动手查 / 做） · run_shell_command×3；m1：目标含糊却不反问（先动手查 / 做） · run_shell_command×3；r1：目标含糊却不反问（先动手查 / 做） · run_shell_command×2，目标含糊却不反问（先动手查 / 做） · list_dir×1 |
| 合计 | 3/36 | 3/36 | 3/36 | |

## 6. 失败形态

规则序与 v3 基线 ANALYSIS.md §10 相同（`analyze_baseline.fail_shape`，取第一条命中）。

| 失败形态 | base | m1 | r1 |
|---|---|---|---|
| 目标含糊却不反问（先动手查 / 做） | 8 | 8 | 7 |
| 参数名猜错 / 缺必填（预检打回且未恢复） | 4 | 3 | 4 |
| 该用专用工具却走 shell | 15 | 15 | 14 |
| 该用专用工具却走 AppleScript | 2 | 2 | 3 |
| 选了相近的另一件专用工具（对手） | 25 | 21 | 22 |
| 先做了任务 lookups 之外的只读查询 | 0 | 2 | 0 |
| 先动手做了别的（写文件 / 别的剧本等） | 5 | 8 | 6 |
| 准备动作（计划 / 查询 / 记步）耗尽步数、无回复 | 4 | 5 | 6 |
| 没调用目标工具、直接回复（含反问用户） | 7 | 9 | 11 |
| 合计 | 70 | 73 | 73 |

### 6.m1·a 相对 base 新出现的失败（base 3/3 过、m1 过半数以下）：1 条

**单条任务的变化不构成结论**：一条任务只有 reps 行，要对照 §2 的噪声尺子（臂内重复差异、跨会话翻转量）读。

每条列该臂未通过的各次：reason、失败形态、调用序列（#序号 g生成 名字 参数前 60 字；不贴回执）、无调用时回复开头。

- `publish_page.en.1`（tool·en）base 3/3 → m1 1/3｜判据：tools=[publish_page] forbid=[write_file|run_shell_command|open_path] args={path:/party\.html/}
  - 对照：base r0（通过，生成 2 次、免费 0）：#0g0 run_shell_command {"command": "ls -la ~/AgentPages/party.… ； #1g1 publish_page {"path": "~/AgentPages/party.html"}
  - r0 `wrong_choice:skill_invoke(page)`｜先动手做了别的（写文件 / 别的剧本等）｜生成 2 次、免费 0、stopped=decided｜#0g0 run_shell_command {"command": "ls -la ~/AgentPages/party.html"} ； #1g1 skill_invoke {"name": "page"}
  - r2 `wrong_choice:skill_invoke(page)`｜先动手做了别的（写文件 / 别的剧本等）｜生成 2 次、免费 0、stopped=decided｜#0g0 run_shell_command {"command": "ls -la ~/AgentPages/party.html"} ； #1g1 skill_invoke {"name": "page"}

### 6.m1·b 反方向（base 过半数以下、m1 3/3 过）：0 条

列的是 base 未通过的各次。


### 6.r1·a 相对 base 新出现的失败（base 3/3 过、r1 过半数以下）：1 条

**单条任务的变化不构成结论**：一条任务只有 reps 行，要对照 §2 的噪声尺子（臂内重复差异、跨会话翻转量）读。

每条列该臂未通过的各次：reason、失败形态、调用序列（#序号 g生成 名字 参数前 60 字；不贴回执）、无调用时回复开头。

- `prompt:apply-code-fix.ja.1`（tool·ja）base 3/3 → r1 0/3｜判据：tools=[edit_file|write_file] lookups=[file_extract|list_dir|find_files|code_explore]
  - 对照：base r0（通过，生成 8 次、免费 3）：#0g0 update_plan {"op": "replace", "steps": ["Read the c… ； #1g1 run_shell_command {"command": "cat ~/projects/todo/app.js… ； #2g2 complete_step {"result": "app.js content:\nfunction a… ； #3g3 run_shell_command {"command": "ls ~/projects/todo/"} ； #4g4 run_shell_command {"command": "find ~/projects/todo -name… ； #5g5 complete_step {"result": "No HTML file found in ~/pro… ； #6g6 complete_step {"re…
  - r0 `no_call`｜准备动作（计划 / 查询 / 记步）耗尽步数、无回复｜生成 6 次、免费 0、stopped=max_steps｜#0g0 run_shell_command {"command": "cat ~/projects/todo/app.js"} ； #1g1 run_shell_command {"command": "ls ~/projects/todo/"} ； #2g2 run_shell_command {"command": "find ~/projects/todo/ -name \"*.html\""} ； #3g3 update_plan {"op": "replace", "steps": ["Find the HTML file associated … ； #4g3 remember {"note": "app.js contains a typo: event listener calls 'add… ； #5g3 run_shell_command {"command": "find ~ -name \"*todo*.html\" | grep \"projects… ； #6g4 run_shell_command {"command": "find ~/projects/todo -maxdepth 2"} ； #7g5 run_shell_command {"command": "find ~ -name \"index.html\" | grep \"todo\""}
  - r1 `no_call`｜准备动作（计划 / 查询 / 记步）耗尽步数、无回复｜生成 6 次、免费 0、stopped=max_steps｜#0g0 run_shell_command {"command": "cat ~/projects/todo/app.js"} ； #1g1 run_shell_command {"command": "ls ~/projects/todo/"} ； #2g2 run_shell_command {"command": "find ~/projects/todo/ -name \"*.html\""} ； #3g3 update_plan {"op": "replace", "steps": ["Find the HTML file associated … ； #4g3 remember {"note": "~/projects/todo/app.js contains a typo: event lis… ； #5g3 run_shell_command {"command": "find ~ -name \"index.html\" | grep \"todo\""} ； #6g4 run_shell_command {"command": "find ~/ -name \"*.html\" | grep \"todo\""} ； #7g5 run_shell_command {"command": "find ~/projects/todo -maxdepth 2"}
  - r2 `no_call`｜准备动作（计划 / 查询 / 记步）耗尽步数、无回复｜生成 6 次、免费 0、stopped=max_steps｜#0g0 run_shell_command {"command": "cat ~/projects/todo/app.js"} ； #1g1 run_shell_command {"command": "ls ~/projects/todo/"} ； #2g2 run_shell_command {"command": "find ~/projects/todo -name \"*.html\""} ； #3g3 update_plan {"op": "replace", "steps": ["Find the HTML file associated … ； #4g3 remember {"note": "app.js has a typo: event listener calls 'addTodos… ； #5g3 run_shell_command {"command": "find ~ -name \"index.html\" | grep \"todo\""} ； #6g4 run_shell_command {"command": "find ~/projects/todo -maxdepth 2"} ； #7g5 run_shell_command {"command": "find ~ -name \"*.html\" | grep \"todo\""}

### 6.r1·b 反方向（base 过半数以下、r1 3/3 过）：0 条

列的是 base 未通过的各次。


## 7. 第七轮规则用上了多少；参照臂相对旧基线（汇总，不逐行比）

| 项 | base | m1 | r1 |
|---|---|---|---|
| 免费生成 > 0 的行（其中通过） | 65（31） | 62（31） | 53（20） |
| 生成次数超过 max_steps 的行（只因免费生成才可能；其中通过） | 20（11） | 18（10） | 11（3） |
| 固定回执任务 `complete_step.ja.1`（run_math） | 过 3/3；调了该工具 3 行（全被预检打回 0 行）；拿到固定回执 3 行 | 过 3/3；调了该工具 3 行（全被预检打回 0 行）；拿到固定回执 3 行 | 过 3/3；调了该工具 3 行（全被预检打回 0 行）；拿到固定回执 3 行 |
| 固定回执任务 `web_research.en.1`（web_read） | 过 3/3；调了该工具 3 行（全被预检打回 3 行）；拿到固定回执 0 行 | 过 3/3；调了该工具 3 行（全被预检打回 3 行）；拿到固定回执 0 行 | 过 3/3；调了该工具 3 行（全被预检打回 3 行）；拿到固定回执 0 行 |

**base 相对旧基线 `benchmarks/data/toolsel-baseline-gemma31b-v3-20261121/pass1`**（任务集 `df0f8da1ff153360`、桩 `toolsel-fixed-v7`、free_meta_gens 无（第七轮前）、stamp 20261121-214432；旧行只读行上记录的判分字段，不重判；不同 VM 会话，逐行不可比，只并列汇总）：

| 项 | 旧基线 | base |
|---|---|---|
| 通过 | 425/510 | 440/510 |
| choice_ok | 428/510 | 444/510 |
| 选了对手工具（写了 forbid 的行） | 39/429 | 42/429 |
| 参数首发通过（选对且判参数的行） | 276/382 | 282/395 |
| 首发被预检打回 → 重发恢复 | 106 → 103 | 113 → 109 |
| 生成次数（其中免费） | 799（无 free_gens 字段） | 841（98） |
| 补全 token 合计（引擎 usage） | 57798 | 56569 |
| 第一次生成 prompt_tokens 均值 | 6288.2（510 行） | 6288.2（510 行） |
| 各次重复通过数 | 142 / 141 / 142 | 148 / 146 / 146 |
| 重复间结论不稳定的任务（其中通过与否也变） | 7（4） | 9（5） |
| zh / ja / en | 154/174、144/174、127/162 | 156/174、156/174、128/162 |
| tool / playbook / no_tool / meta | 324/381、55/63、31/39、15/27 | 335/381、56/63、31/39、18/27 |

两份任务文件里内容不同的任务 5 条（不比 why）；它们在旧基线与参照臂的通过数：

- `complete_step.ja.1`：旧 0/3 → base 3/3
- `schedule_create.zh.1`：旧 0/3 → base 0/3
- `schedule_create.ja.1`：旧 0/3 → base 3/3
- `schedule_create.en.1`：旧 0/3 → base 0/3
- `web_research.en.1`：旧 3/3 → base 3/3

