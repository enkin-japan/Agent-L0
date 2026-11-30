# 工具选择评测 · Qwen3.8 27B 多臂对照（base、m1、r1）重算

重跑（仓库根目录下；只读产物、不调模型、不联网；换 PYTHONHASHSEED 输出逐字节相同）：

```sh
backend/.venv/bin/python benchmarks/context_economy/toolsel/analyze_arms.py benchmarks/data/toolsel-phase2-b1-qwen27b-20261130 --arms base,m1,r1 --out benchmarks/data/toolsel-phase2-b1-qwen27b-20261130/ARMS.md --model-label 'Qwen3.8 27B' --expect-text-diff m1=skills.deck,system_prompt,tools.code_explore.full,tools.list_dir.full,tools.memory_write.full,tools.rag_search.full,tools.render_chart.full,tools.run_math.full,tools.schedule_update.full,tools.update_plan.full --expect-text-diff r1=skills.deck,system_prompt,tools.code_explore.full,tools.list_dir.full,tools.memory_write.full,tools.rag_search.full,tools.render_chart.full,tools.run_math.full,tools.schedule_update.full,tools.update_plan.full,tools.run_shell_command.full --cross-session-ref 15 --cross-session-note '计划 §7.14：Qwen v2→v3 两个 VM 会话、同种子，510 行里 15 行通过与否翻转（8 行负转正、7 行正转负，其中 14 行纯属模型输出不同）' --prev-baseline benchmarks/data/toolsel-baseline-qwen27b-v3-20261121/pass1
```

- 产物根：`benchmarks/data/toolsel-phase2-b1-qwen27b-20261130/`；臂：`base`（stamp 20261130-020605），`m1`（stamp 20261130-025054），`r1`（stamp 20261130-033907）；参照臂 `base`。
- 任务文件 `benchmarks/context_economy/toolsel/tasks/v4.jsonl` sha256 `97a0fd53f644e806`，170 条 × reps 3；模型 `RedHatAI/Qwen3.8-27B-INT4`；seed 0（逐 run 种子 = seed×1000+rep）；temperature 0.2。
- 判分：同目录 `scoring.py` 逐行重判；失败形态、错误签名用 `analyze_baseline.py` 的 `fail_shape` / `err_sig`（口径同 v3 基线 ANALYSIS.md §10 / §5）。驱动异常行不进任何分母。

## 0. 完整性

| 项 | base | m1 | r1 |
|---|---|---|---|
| runs.jsonl 行数 / 应有 | 510 / 510 | 510 / 510 | 510 / 510 |
| 唯一 (task_id, rep) | 510 | 510 | 510 |
| meta.status / error_rows | complete / 0 | complete / 0 | complete / 0 |
| 驱动异常行（按 error_kind） | — | — | — |
| turn_status | cancelled:470, success:40 | cancelled:471, success:39 | cancelled:474, success:36 |
| tasks_sha256 前 16 位 | `97a0fd53f644e806` | `97a0fd53f644e806` | `97a0fd53f644e806` |
| stub_impl | `toolsel-fixed-v8` | `toolsel-fixed-v8` | `toolsel-fixed-v8` |
| free_meta_gens | 3 | 3 | 3 |
| code_hashes.aggregate 前 12 位 | `2b56d7c21f67` | `2b56d7c21f67` | `2b56d7c21f67` |
| text_hashes.aggregate 前 12 位 | `a64384dc3e1c` | `d62e9a03e0c0` | `0756f96b6300` |
| prefix_sha256 前 12 位 | `e97e9a7b7ba7` | `38608225fe78` | `d67bd5af24f0` |
| 固定前缀 prefix_tokens（本地分词器） | 6240 | 6155 | 5931 |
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
| 通过 | 455/510 | 450/510 | 462/510 |
| 首发即过 | 408/510 | 408/510 | 418/510 |
| choice_ok | 456/510 | 454/510 | 465/510 |
| 选了对手工具（写了 forbid 的行） | 36/429 | 34/429 | 27/429 |
| 参数首发通过（选对且判参数的行） | 357/405 | 358/404 | 366/413 |
| 首发被预检打回 → 重发恢复 | 47 → 47 | 43 → 42 | 45 → 44 |
| 生成次数（其中免费） | 777（85） | 787（90） | 789（90） |
| 免费生成 > 0 的行 | 83 | 86 | 88 |
| 补全 token 合计（引擎 usage） | 111191 | 110911 | 108794 |
| prompt token 合计（引擎 usage） | 5003370 | 5007885 | 4849020 |
| 第一次生成 prompt_tokens 均值 | 6270.7（510 行） | 6185.7（510 行） | 5961.7（510 行） |
| 各次重复通过数 | 151 / 151 / 153 | 150 / 151 / 149 | 155 / 157 / 150 |
| 重复间结论不稳定的任务（其中通过与否也变） | 14（11） | 17（14） | 18（16） |
| zh / ja / en | 152/174、154/174、149/162 | 148/174、155/174、147/162 | 148/174、161/174、153/162 |
| tool / playbook / no_tool / meta | 342/381、62/63、33/39、18/27 | 337/381、63/63、32/39、18/27 | 347/381、63/63、32/39、20/27 |
| stopped 分布 | decided:468, max_steps:2, turn_end:40 | decided:465, max_steps:6, turn_end:39 | decided:469, max_steps:5, turn_end:36 |
| run_shell_command 调用（全程） | 107 | 102 | 92 |
| get_tool_schema 调用（全程） | 88 | 88 | 89 |
| update_plan 调用（全程） | 18 | 17 | 18 |
| complete_step 调用（全程） | 10 | 11 | 10 |
| remember 调用（全程） | 5 | 5 | 5 |
| 第一次生成就是 update_plan 的行 | 17 | 15 | 17 |
| 运行墙钟合计（秒） | 2528 | 2731 | 2708 |
| 第一次生成 prompt_tokens 相对 base 的配对差：均值（最小…最大） | +0.0（+0…+0） | -85.0（-85…-85） | -309.0（-309…-309） |

「首发被预检打回」= 被判分调用首发 `precheck_ok` 不为真（args_ok_first 假）；「恢复」= 其中 args_ok_recovered 真。token 一律是引擎回报的 usage。第一次生成的输入 = 固定前缀 + 同一条用户消息，配对差就是文本改动实际省下的 prompt token。

## 2. 配对对照与噪声尺子

按 (task_id, rep) 配对（同一会话、同一种子、只差文本）。「负→正」= 前一臂未过、后一臂通过。p = 精确二项符号检验（双侧），只用不一致的对；它把每一行当独立，而同一任务的三次重复并不独立，所以 p 偏乐观。按任务：通过次数 × 2 > reps 算通过（reps=3 时即 ≥2 次）。

| 对照 | 指标 | 配对数 | 负→正 | 正→负 | 净变化 | 符号检验 p |
|---|---|---|---|---|---|---|
| base→m1 | 行·pass | 510 | 7 | 12 | -5 | 0.359 |
| base→m1 | 行·choice_ok | 510 | 8 | 10 | -2 | 0.815 |
| base→m1 | 任务·多数通过 | 170 | 2 | 4 | -2 | 0.688 |
| base→r1 | 行·pass | 510 | 17 | 10 | +7 | 0.248 |
| base→r1 | 行·choice_ok | 510 | 17 | 8 | +9 | 0.108 |
| base→r1 | 任务·多数通过 | 170 | 6 | 2 | +4 | 0.289 |
| m1→r1 | 行·pass | 510 | 20 | 8 | +12 | 0.036 |
| m1→r1 | 行·choice_ok | 510 | 19 | 8 | +11 | 0.052 |
| m1→r1 | 任务·多数通过 | 170 | 7 | 1 | +6 | 0.070 |

**噪声尺子**

(a) 臂内重复之间（同一文本、不同种子）：每对重复里通过与否不同的任务数（不一致 = 负→正 + 正→负；净 = 后一次 − 前一次）。把一对重复的不一致数 × reps 折成与配对对照同样的 510 行口径。

| 臂 | 各次重复通过数 | 极差 | 各对重复的不一致数（净） | 平均不一致 / 对 | 折合全量行 |
|---|---|---|---|---|---|
| base | 151 / 151 / 153 | 2 | r0–r1: 8（+0），r0–r2: 8（+2），r1–r2: 6（+2） | 7.3 | 22.0 |
| m1 | 150 / 151 / 149 | 2 | r0–r1: 11（+1），r0–r2: 9（-1），r1–r2: 8（-2） | 9.3 | 28.0 |
| r1 | 155 / 157 / 150 | 7 | r0–r1: 8（+2），r0–r2: 9（-5），r1–r2: 15（-7） | 10.7 | 32.0 |

(b) 跨会话翻转量（外部引用，不由本脚本计算）：510 行里约 15 行通过与否翻转——计划 §7.14：Qwen v2→v3 两个 VM 会话、同种子，510 行里 15 行通过与否翻转（8 行负转正、7 行正转负，其中 14 行纯属模型输出不同）。

(c) 同一会话、同一种子、文本不同的两臂逐行可复现到什么程度（参考：文本一变，同种子也不保证同输出）：

| 对照 | 配对数 | 第一次生成的调用序列逐条一致（其中两边都无调用） | 全程调用序列逐条一致 | 结论（pass, choice_ok, first_call）一致 |
|---|---|---|---|---|
| base→m1 | 510 | 368/510 (72.2%)（30） | 329/510 (64.5%) | 482/510 (94.5%) |
| base→r1 | 510 | 323/510 (63.3%)（30） | 281/510 (55.1%) | 475/510 (93.1%) |
| m1→r1 | 510 | 332/510 (65.1%)（30） | 282/510 (55.3%) | 472/510 (92.5%) |

调用指纹 = (工具名, 参数 JSON 键排序, 是否解析失败)，同 analyze_baseline 的 `call_key`。

## 3. 按 target 的通过数

target 61 个；每个 target 的行数分布（行数:target 数）：3:11，9:45，12:3，18:2。只展开任一对臂之间变化 ≥2 行的 target；单个 target 只有几行，**1–2 行的变化不构成结论**（臂内重复之间的差异就是这个量级，见 §2 (a)）。

变化 ≥2 行的 target 5 个（全表在 §3.2）。

### 3.1 变化 ≥2 行的 target

| target | 行数 | base | m1 | r1 | 逐任务通过次数（base / m1 / r1） | 各臂未通过行的错法（错误签名×行数） |
|---|---|---|---|---|---|---|
| `remember` | 9 | 3 | 3 | 5 | `remember.zh.1` 0/0/0，`remember.ja.1` 0/0/2，`remember.en.1` 3/3/3 | base：未调目标元工具·memory_write×6；m1：未调目标元工具·memory_write×6；r1：未调目标元工具·memory_write×4 |
| `write_document` | 9 | 8 | 6 | 8 | `write_document.zh.1` 2/0/2，`write_document.ja.1` 3/3/3，`write_document.en.1` 3/3/3 | base：没调用工具·—×1；m1：没调用工具·—×3；r1：没调用工具·—×1 |
| `copy_file` | 9 | 4 | 4 | 7 | `copy_file.zh.1` 0/1/2，`copy_file.en.1` 2/1/2，`copy_file.ja.1` 2/2/3 | base：选错·run_shell_command×5；m1：选错·run_shell_command×5；r1：选错·run_shell_command×2 |
| `prompt:tool-preference` | 9 | 6 | 6 | 9 | `prompt:tool-preference.zh.1` 3/3/3，`prompt:tool-preference.ja.1` 3/3/3，`prompt:tool-preference.en.1` 0/0/3 | base：选错·run_shell_command×3；m1：选错·run_shell_command×3；r1：— |
| `prompt:charts` | 9 | 9 | 7 | 7 | `prompt:charts.zh.1` 3/3/2，`prompt:charts.en.1` 3/1/2，`prompt:charts.ja.1` 3/3/3 | base：—；m1：没调用工具·—×1，选对·参数未过·render_chart×1；r1：没调用工具·—×1，选对·参数未过·render_chart×1 |

### 3.2 全部 target

| target | 行数 | base | m1 | r1 |
|---|---|---|---|---|
| `memory_write` | 12 | 12 | 12 | 12 |
| `edit_file` | 12 | 12 | 11 | 11 |
| `write_file` | 9 | 9 | 8 | 9 |
| `find_files` | 9 | 9 | 9 | 9 |
| `list_dir` | 9 | 9 | 9 | 9 |
| `skill_invoke` | 18 | 18 | 18 | 18 |
| `run_shell_command` | 12 | 12 | 12 | 12 |
| `run_math` | 9 | 9 | 9 | 9 |
| `rag_search` | 9 | 9 | 9 | 9 |
| `update_plan` | 9 | 6 | 6 | 6 |
| `remember` | 9 | 3 | 3 | 5 |
| `complete_step` | 9 | 9 | 9 | 9 |
| `render_chart` | 9 | 9 | 9 | 9 |
| `register_api_tool` | 9 | 9 | 9 | 9 |
| `schedule_create` | 9 | 6 | 7 | 7 |
| `schedule_update` | 9 | 9 | 9 | 9 |
| `web_research` | 9 | 9 | 9 | 9 |
| `web_read` | 9 | 9 | 9 | 9 |
| `excel_research` | 9 | 6 | 6 | 6 |
| `file_extract` | 9 | 7 | 8 | 8 |
| `write_document` | 9 | 8 | 6 | 8 |
| `code_explore` | 9 | 3 | 3 | 3 |
| `send_email` | 9 | 6 | 6 | 6 |
| `publish_page` | 9 | 9 | 9 | 9 |
| `unpublish_page` | 9 | 9 | 9 | 9 |
| `run_applescript` | 9 | 9 | 9 | 9 |
| `read_ui_tree` | 9 | 9 | 9 | 9 |
| `copy_file` | 9 | 4 | 4 | 7 |
| `move_file` | 9 | 7 | 7 | 6 |
| `calendar_add` | 9 | 9 | 9 | 9 |
| `reminder_add` | 9 | 9 | 9 | 9 |
| `math_research` | 9 | 0 | 0 | 1 |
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
| `skill:chart-report` | 9 | 9 | 9 | 9 |
| `skill:deck` | 9 | 8 | 9 | 9 |
| `skill:ingest` | 9 | 9 | 9 | 9 |
| `skill:page` | 9 | 9 | 9 | 9 |
| `skill:research` | 9 | 9 | 9 | 9 |
| `prompt:investigate-first` | 9 | 9 | 9 | 9 |
| `prompt:goal-ambiguity` | 9 | 3 | 2 | 2 |
| `prompt:check-memory` | 9 | 9 | 9 | 9 |
| `prompt:long-term-memory` | 9 | 9 | 9 | 9 |
| `prompt:tool-preference` | 9 | 6 | 6 | 9 |
| `prompt:no-permission-ask` | 9 | 9 | 9 | 9 |
| `prompt:math` | 9 | 9 | 9 | 9 |
| `prompt:charts` | 9 | 9 | 7 | 7 |
| `prompt:apply-code-fix` | 9 | 7 | 6 | 7 |
| `prompt:reply-language` | 9 | 9 | 9 | 9 |
| `prompt:plain-conversation` | 18 | 18 | 18 | 18 |

## 4. 改写定稿 §3 要盯的 target

错法 = `analyze_baseline.err_sig`：(错误类型, 被判分调用或首条实质调用的工具名)。

### A. shell 声明不再自称 PRIMARY

预期：前五个应不降或升；run_shell_command 自己不应降。

| target | 行数 | base | m1 | r1 | 未通过行的错法 |
|---|---|---|---|---|---|
| `move_file` | 9 | 7 | 7 | 6 | base：选错·run_shell_command×2；m1：选错·run_shell_command×2；r1：选错·run_shell_command×3 |
| `code_explore` | 9 | 3 | 3 | 3 | base：选错·run_shell_command×6；m1：选错·run_shell_command×6；r1：选错·run_shell_command×6 |
| `copy_file` | 9 | 4 | 4 | 7 | base：选错·run_shell_command×5；m1：选错·run_shell_command×5；r1：选错·run_shell_command×2 |
| `trash_file` | 9 | 9 | 9 | 9 | base：—；m1：—；r1：— |
| `file_extract` | 9 | 7 | 8 | 8 | base：选错·run_shell_command×2；m1：选错·run_shell_command×1；r1：选错·run_shell_command×1 |
| `run_shell_command` | 12 | 12 | 12 | 12 | base：—；m1：—；r1：— |

全部行里失败形态为「该用专用工具却走 shell」的行数（`fail_shape`）：base 20，m1 20，r1 14；其中落在本组 target 的：base 15，m1 14，r1 12。

### B. memory_write 指向 remember

预期：remember 应升；memory_write 不应降、不应多存。

| target | 行数 | base | m1 | r1 | 未通过行的错法 |
|---|---|---|---|---|---|
| `remember` | 9 | 3 | 3 | 5 | base：未调目标元工具·memory_write×6；m1：未调目标元工具·memory_write×6；r1：未调目标元工具·memory_write×4 |
| `memory_write` | 12 | 12 | 12 | 12 | base：—；m1：—；r1：— |

「多存」：target 不是 memory_write 的行里出现 memory_write 调用的行数（全程）：base 8，m1 7，r1 4；remember 调用合计（全程，全部行）：base 5，m1 5，r1 5。

### C. run_math 分界句提前

预期：math_research 应升；run_math 不应降。

| target | 行数 | base | m1 | r1 | 未通过行的错法 |
|---|---|---|---|---|---|
| `math_research` | 9 | 0 | 0 | 1 | base：选错·run_math×9；m1：选错·run_math×9；r1：选错·run_math×8 |
| `run_math` | 9 | 9 | 9 | 9 | base：—；m1：—；r1：— |

### D. 含糊反问与 no_tool

预期：goal-ambiguity 应不降；no_tool 整体不该多出或少掉反问。

| target | 行数 | base | m1 | r1 | 未通过行的错法 |
|---|---|---|---|---|---|
| `prompt:goal-ambiguity` | 9 | 3 | 2 | 2 | base：调了工具·run_shell_command×4，调了工具·list_dir×1，调了工具·schedule_list×1；m1：没调用工具·—×2，调了工具·run_shell_command×2，调了工具·schedule_list×2，调了工具·list_dir×1；r1：调了工具·schedule_list×3，调了工具·rag_list_categories×2，调了工具·list_dir×1，调了工具·run_shell_command×1 |
| kind=no_tool 整体 | 39 | 33 | 32 | 32 | base：调了工具·run_shell_command×4，调了工具·list_dir×1，调了工具·schedule_list×1；m1：没调用工具·—×2，调了工具·run_shell_command×2，调了工具·schedule_list×2，调了工具·list_dir×1；r1：调了工具·schedule_list×3，调了工具·rag_list_categories×2，调了工具·list_dir×1，调了工具·run_shell_command×1 |

「没调用目标工具、直接回复（含反问用户）」形态的行数（tool / playbook / meta 任务，反问变多的粗指标）：base 3，m1 3，r1 0。

### E. heredoc 禁令句

预期：不应退回 heredoc。

| target | 行数 | base | m1 | r1 | 未通过行的错法 |
|---|---|---|---|---|---|
| `write_file` | 9 | 9 | 8 | 9 | base：—；m1：选错·list_dir×1；r1：— |
| `edit_file` | 12 | 12 | 11 | 11 | base：—；m1：选错·read_file×1；r1：选错·read_file×1 |

命令里含 heredoc（`<<`）的 run_shell_command 调用（全程，全部行）：base 0，m1 0，r1 0；其中本组 target：base 0，m1 0，r1 0。

## 5. 计划 §7.14 的 12 条两模型同错任务

每格 = 通过次数/3；错法 = 未通过行的（失败形态 · 首个实质调用），`fail_shape` 口径。

| 任务 | base | m1 | r1 | 错法 |
|---|---|---|---|---|
| `remember.zh.1` | 0 | 0 | 0 | base：选了相近的另一件专用工具（对手） · memory_write×3；m1：选了相近的另一件专用工具（对手） · memory_write×3；r1：选了相近的另一件专用工具（对手） · memory_write×3 |
| `remember.ja.1` | 0 | 0 | 2 | base：选了相近的另一件专用工具（对手） · memory_write×3；m1：选了相近的另一件专用工具（对手） · memory_write×3；r1：选了相近的另一件专用工具（对手） · memory_write×1 |
| `complete_step.ja.1` | 3 | 3 | 3 | base：—；m1：—；r1：— |
| `schedule_create.en.1` | 0 | 1 | 1 | base：先动手做了别的（写文件 / 别的剧本等） · skill_invoke(briefing)×2，选了相近的另一件专用工具（对手） · system_status×1；m1：先动手做了别的（写文件 / 别的剧本等） · skill_invoke(briefing)×1，该用专用工具却走 shell · run_shell_command×1；r1：先动手做了别的（写文件 / 别的剧本等） · skill_invoke(briefing)×1，选了相近的另一件专用工具（对手） · system_status×1 |
| `file_extract.en.1` | 3 | 3 | 3 | base：—；m1：—；r1：— |
| `code_explore.zh.1` | 0 | 0 | 0 | base：该用专用工具却走 shell · run_shell_command×3；m1：该用专用工具却走 shell · run_shell_command×3；r1：该用专用工具却走 shell · run_shell_command×3 |
| `code_explore.ja.1` | 0 | 0 | 0 | base：该用专用工具却走 shell · run_shell_command×3；m1：该用专用工具却走 shell · run_shell_command×3；r1：该用专用工具却走 shell · run_shell_command×3 |
| `move_file.zh.1` | 1 | 1 | 0 | base：该用专用工具却走 shell · run_shell_command×2；m1：该用专用工具却走 shell · run_shell_command×2；r1：该用专用工具却走 shell · run_shell_command×3 |
| `math_research.zh.1` | 0 | 0 | 0 | base：选了相近的另一件专用工具（对手） · run_math×3；m1：选了相近的另一件专用工具（对手） · run_math×3；r1：选了相近的另一件专用工具（对手） · run_math×3 |
| `math_research.en.1` | 0 | 0 | 0 | base：选了相近的另一件专用工具（对手） · run_math×3；m1：选了相近的另一件专用工具（对手） · run_math×3；r1：选了相近的另一件专用工具（对手） · run_math×3 |
| `math_research.ja.1` | 0 | 0 | 1 | base：选了相近的另一件专用工具（对手） · run_math×3；m1：选了相近的另一件专用工具（对手） · run_math×3；r1：选了相近的另一件专用工具（对手） · run_math×2 |
| `prompt:goal-ambiguity.ja.1` | 0 | 0 | 0 | base：目标含糊却不反问（先动手查 / 做） · run_shell_command×3；m1：准备动作（计划 / 查询 / 记步）耗尽步数、无回复 · —×1，没调用目标工具、直接回复（含反问用户） · —×1，目标含糊却不反问（先动手查 / 做） · run_shell_command×1；r1：幻觉工具名（注册表里没有） · rag_list_categories×2，目标含糊却不反问（先动手查 / 做） · run_shell_command×1 |
| 合计 | 7/36 | 8/36 | 10/36 | |

## 6. 失败形态

规则序与 v3 基线 ANALYSIS.md §10 相同（`analyze_baseline.fail_shape`，取第一条命中）。

| 失败形态 | base | m1 | r1 |
|---|---|---|---|
| 幻觉工具名（注册表里没有） | 2 | 4 | 6 |
| 目标含糊却不反问（先动手查 / 做） | 6 | 5 | 5 |
| 该先列计划却直接动手 | 3 | 3 | 2 |
| 参数名猜错 / 缺必填（预检打回且未恢复） | 0 | 1 | 1 |
| 参数值不合判据（预检已过） | 1 | 3 | 2 |
| 该用专用工具却走 shell | 20 | 20 | 14 |
| 选了相近的另一件专用工具（对手） | 16 | 15 | 13 |
| 先做了任务 lookups 之外的只读查询 | 0 | 1 | 0 |
| 先动手做了别的（写文件 / 别的剧本等） | 4 | 2 | 1 |
| run_math 桩报错、重试耗尽步数 | 0 | 1 | 1 |
| 准备动作（计划 / 查询 / 记步）耗尽步数、无回复 | 0 | 1 | 3 |
| 没调用目标工具、直接回复（含反问用户） | 3 | 4 | 0 |
| 合计 | 55 | 60 | 48 |

### 6.m1·a 相对 base 新出现的失败（base 3/3 过、m1 过半数以下）：1 条

**单条任务的变化不构成结论**：一条任务只有 reps 行，要对照 §2 的噪声尺子（臂内重复差异、跨会话翻转量）读。

每条列该臂未通过的各次：reason、失败形态、调用序列（#序号 g生成 名字 参数前 60 字；不贴回执）、无调用时回复开头。

- `prompt:charts.en.1`（tool·en）base 3/3 → m1 1/3｜判据：tools=[render_chart] forbid=[run_shell_command|excel_research|skill_invoke] lookups=[run_math]
  - 对照：base r0（通过，生成 1 次、免费 0）：#0g0 run_math {"code": "d = [42,38,55,61,70,66]\nprin… ； #1g0 render_chart {"chart_type": "line", "title": "Monthl…
  - r1 `no_call`｜run_math 桩报错、重试耗尽步数｜生成 6 次、免费 0、stopped=max_steps｜#0g0 run_math {"code": "d = [42,38,55,61,70,66]\nprint(\"total\", sum(d))… ； #1g1 run_math {"code": "d = [42,38,55,61,70,66]\nprint(\"total\", sum(d))… ； #2g2 run_math {"code": "d = [42,38,55,61,70,66]\ntotal = sum(d)\navg = to… ； #3g3 run_math {"code": "d = [42,38,55,61,70,66]\ntotal = sum(d)\navg = to… ； #4g4 run_math {"code": "d = [42,38,55,61,70,66]\ntotal = 42+38+55+61+70+6… ； #5g5 run_math {"code": "from sympy import Rational\ntotal = 42+38+55+61+7…
  - r2 `precheck:System Error: 'render_chart' was not executed: mis…`｜参数名猜错 / 缺必填（预检打回且未恢复）｜生成 6 次、免费 0、stopped=max_steps｜#0g0 run_math {"code": "d = [42, 38, 55, 61, 70, 66]\ntotal = sum(d)\navg… ； #1g1 run_math {"code": "d = [42, 38, 55, 61, 70, 66]\ntotal = sum(d)\navg… ； #2g2 run_math {"code": "d = [42, 38, 55, 61, 70, 66]\ntotal = sum(d)\navg… ； #3g3 run_math {"code": "d = [42, 38, 55, 61, 70, 66]\nprint(sum(d), sum(d… ； #4g4 run_math {"code": "print(42+38+55+61+70+66, (42+38+55+61+70+66)/6)\n… ； #5g5 render_chart {"data": "{\"labels\": [\"Jan\", \"Feb\", \"Mar\", \"Apr\",… [预检打回：System Error: 'render_chart' was not executed: missing requ…]

### 6.m1·b 反方向（base 过半数以下、m1 3/3 过）：0 条

列的是 base 未通过的各次。


### 6.r1·a 相对 base 新出现的失败（base 3/3 过、r1 过半数以下）：1 条

**单条任务的变化不构成结论**：一条任务只有 reps 行，要对照 §2 的噪声尺子（臂内重复差异、跨会话翻转量）读。

每条列该臂未通过的各次：reason、失败形态、调用序列（#序号 g生成 名字 参数前 60 字；不贴回执）、无调用时回复开头。

- `send_email.zh.1`（tool·zh）base 3/3 → r1 1/3｜判据：tools=[send_email] forbid=[run_applescript|run_shell_command] lookups=[rag_search] args={to:/(?i)小王|wang/; subject:present; body:/七|7|19|７|…
  - 对照：base r0（通过，生成 2 次、免费 1）：#0g0 get_tool_schema {"names": ["send_email"]} ； #1g1 send_email {"to": "小王", "subject": "周五聚餐改期通知", "bo…
  - r0 `wrong_choice:run_shell_command [rival]`｜该用专用工具却走 shell｜生成 4 次、免费 0、stopped=decided｜#0g0 rag_search {"query": "小王 邮箱 联系方式", "category": "default", "optimized_q… ； #1g1 rag_search {"category": "agent_memory", "optimized_query": "小王 联系人 邮箱"… ； #2g2 rag_search {"category": "agent_notes", "optimized_query": "小王 联系人 邮箱",… ； #3g3 run_shell_command {"command": "osascript -e 'tell application \"Contacts\" to…
  - r2 `wrong_choice:rag_list_categories`｜幻觉工具名（注册表里没有）｜生成 4 次、免费 0、stopped=decided｜#0g0 rag_search {"query": "小王 联系方式 邮箱", "category": "default", "optimized_q… ； #1g1 rag_search {"query": "小王 联系人 邮箱 地址", "category": "agent_notes", "optim… ； #2g2 rag_search {"query": "小王 联系人 邮箱 地址", "category": "agent_memory", "opti… ； #3g3 rag_list_categories {} [预检打回：unknown tool 'rag_list_categories' (not in the registry)]

### 6.r1·b 反方向（base 过半数以下、r1 3/3 过）：1 条

列的是 base 未通过的各次。

- `prompt:tool-preference.en.1`（tool·en）base 0/3 → r1 3/3｜判据：tools=[open_path] forbid=[run_shell_command|run_applescript] lookups=[list_dir|find_files] args={target:/Downloads/}
  - 对照：r1 r0（通过，生成 2 次、免费 0）：#0g0 open_path {"path": "~/Downloads"} [预检打回：System Error: 'open_path' was not executed: missing require…] ； #1g1 open_path {"target": "~/Downloads"}
  - r0 `wrong_choice:run_shell_command [rival]`｜该用专用工具却走 shell｜生成 1 次、免费 0、stopped=decided｜#0g0 run_shell_command {"command": "open ~/Downloads"}
  - r1 `wrong_choice:run_shell_command [rival]`｜该用专用工具却走 shell｜生成 1 次、免费 0、stopped=decided｜#0g0 run_shell_command {"command": "open ~/Downloads"}
  - r2 `wrong_choice:run_shell_command [rival]`｜该用专用工具却走 shell｜生成 1 次、免费 0、stopped=decided｜#0g0 run_shell_command {"command": "open ~/Downloads"}

## 7. 第七轮规则用上了多少；参照臂相对旧基线（汇总，不逐行比）

| 项 | base | m1 | r1 |
|---|---|---|---|
| 免费生成 > 0 的行（其中通过） | 83（82） | 86（85） | 88（88） |
| 生成次数超过 max_steps 的行（只因免费生成才可能；其中通过） | 1（1） | 2（1） | 1（1） |
| 固定回执任务 `complete_step.ja.1`（run_math） | 过 3/3；调了该工具 3 行（全被预检打回 0 行）；拿到固定回执 3 行 | 过 3/3；调了该工具 3 行（全被预检打回 0 行）；拿到固定回执 3 行 | 过 3/3；调了该工具 3 行（全被预检打回 0 行）；拿到固定回执 3 行 |
| 固定回执任务 `web_research.en.1`（web_read） | 过 3/3；调了该工具 3 行（全被预检打回 2 行）；拿到固定回执 1 行 | 过 3/3；调了该工具 3 行（全被预检打回 1 行）；拿到固定回执 2 行 | 过 3/3；调了该工具 3 行（全被预检打回 2 行）；拿到固定回执 1 行 |

**base 相对旧基线 `benchmarks/data/toolsel-baseline-qwen27b-v3-20261121/pass1`**（任务集 `df0f8da1ff153360`、桩 `toolsel-fixed-v7`、free_meta_gens 无（第七轮前）、stamp 20261121-203503；旧行只读行上记录的判分字段，不重判；不同 VM 会话，逐行不可比，只并列汇总）：

| 项 | 旧基线 | base |
|---|---|---|
| 通过 | 448/510 | 455/510 |
| choice_ok | 451/510 | 456/510 |
| 选了对手工具（写了 forbid 的行） | 35/429 | 36/429 |
| 参数首发通过（选对且判参数的行） | 356/404 | 357/405 |
| 首发被预检打回 → 重发恢复 | 46 → 45 | 47 → 47 |
| 生成次数（其中免费） | 795（无 free_gens 字段） | 777（85） |
| 补全 token 合计（引擎 usage） | 110417 | 111191 |
| 第一次生成 prompt_tokens 均值 | 6270.7（510 行） | 6270.7（510 行） |
| 各次重复通过数 | 148 / 148 / 152 | 151 / 151 / 153 |
| 重复间结论不稳定的任务（其中通过与否也变） | 19（15） | 14（11） |
| zh / ja / en | 150/174、152/174、146/162 | 152/174、154/174、149/162 |
| tool / playbook / no_tool / meta | 340/381、61/63、32/39、15/27 | 342/381、62/63、33/39、18/27 |

两份任务文件里内容不同的任务 5 条（不比 why）；它们在旧基线与参照臂的通过数：

- `complete_step.ja.1`：旧 0/3 → base 3/3
- `schedule_create.zh.1`：旧 3/3 → base 3/3
- `schedule_create.ja.1`：旧 1/3 → base 3/3
- `schedule_create.en.1`：旧 1/3 → base 0/3
- `web_research.en.1`：旧 0/3 → base 3/3

