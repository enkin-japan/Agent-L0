# 工具选择评测 · Qwen3.8 27B 多臂对照（base、r2、s1）重算

重跑（仓库根目录下；只读产物、不调模型、不联网；换 PYTHONHASHSEED 输出逐字节相同）：

```sh
backend/.venv/bin/python benchmarks/context_economy/toolsel/analyze_arms.py benchmarks/data/toolsel-phase2-b2-qwen27b-20261201 --arms base,r2,s1 --out benchmarks/data/toolsel-phase2-b2-qwen27b-20261201/ARMS.md --model-label 'Qwen3.8 27B' --expect-text-diff r2=system_prompt,tools.edit_file.full,tools.file_extract.full,tools.rag_search.full,tools.remember.full,tools.write_file.full --expect-text-diff s1=system_prompt,tools.edit_file.full,tools.file_extract.full,tools.rag_search.full,tools.remember.full,tools.write_file.full --expect-meta-diff s1=core,agent_cfg_fingerprint --cross-session-ref 15 --cross-session-note '计划 §7.14：Qwen 同模型跨会话翻转约 15 行' --prev-baseline benchmarks/data/toolsel-phase2-b1-qwen27b-20261130/arm-base
```

- 产物根：`benchmarks/data/toolsel-phase2-b2-qwen27b-20261201/`；臂：`base`（stamp 20261201-180851），`r2`（stamp 20261201-185740），`s1`（stamp 20261201-194516）；参照臂 `base`。
- 任务文件 `benchmarks/context_economy/toolsel/tasks/v5.jsonl` sha256 `352e685c831ef57d`，170 条 × reps 3；模型 `RedHatAI/Qwen3.8-27B-INT4`；seed 0（逐 run 种子 = seed×1000+rep）；temperature 0.2。
- 判分：同目录 `scoring.py` 逐行重判；失败形态、错误签名用 `analyze_baseline.py` 的 `fail_shape` / `err_sig`（口径同 v3 基线 ANALYSIS.md §10 / §5）。驱动异常行不进任何分母。

## 0. 完整性

| 项 | base | r2 | s1 |
|---|---|---|---|
| runs.jsonl 行数 / 应有 | 510 / 510 | 510 / 510 | 510 / 510 |
| 唯一 (task_id, rep) | 510 | 510 | 510 |
| meta.status / error_rows | complete / 0 | complete / 0 | complete / 0 |
| 驱动异常行（按 error_kind） | — | — | — |
| turn_status | cancelled:475, success:35 | cancelled:475, success:35 | cancelled:478, success:32 |
| tasks_sha256 前 16 位 | `352e685c831ef57d` | `352e685c831ef57d` | `352e685c831ef57d` |
| stub_impl | `toolsel-fixed-v9` | `toolsel-fixed-v9` | `toolsel-fixed-v9` |
| free_meta_gens | 3 | 3 | 3 |
| code_hashes.aggregate 前 12 位 | `90e86d9b9183` | `90e86d9b9183` | `90e86d9b9183` |
| text_hashes.aggregate 前 12 位 | `f0570ba2df5d` | `d569022f2322` | `d569022f2322` |
| prefix_sha256 前 12 位 | `34a33175b636` | `d59a19dc9cca` | `5690dc20c5d6` |
| 固定前缀 prefix_tokens（本地分词器） | 6065 | 6001 | 5563 |
| agent_cfg_fingerprint | `0ca0cc023efc10e6` | `0ca0cc023efc10e6` | `b8f2b06ef6644ef5` |

- 当前驱动 `STUB_IMPL` = `toolsel-fixed-v9`，当前 `scoring.FREE_META_GENS` = 3，当前 `scoring.py` sha256 `943322f5f0000bae`。
- 各臂必须相同的 meta 字段（model, revision, dialect, backend, reps, seed, gen_kwargs, sampling, tasks_sha256, task_ids, stub_impl, free_meta_gens, code_hashes, agent_cfg_fingerprint, core, top_k, skills, availability, tool_schema_mode_effective, run_timeout_s, n_tools, meta_tools, max_consecutive_errors, decl_self_consistent）逐项比对；逐 run 种子按 (task_id, rep) 比对；每行用当前 `scoring.score` 重判 14 个字段、用 `scoring.free_generation_flags` 重算免费生成、核对 generations = len(gens) 与 token 合计。
- `arms.tsv`（链脚本写的）：`base` 树 `base` 快照 `e855a27aa7486f89`；`r2` 树 `r2` 快照 `75c636d408c592d8`；`s1` 树 `s1` 快照 `75c636d408c592d8`。第三列是该臂工作树里 `backend/tests/data/model_visible_text.snap` 的 sha256；meta 里没有对应字段，无法与 runs / meta 交叉核对，只照录。
- 结论：**全部对上。**

**已声明的 meta 差异（--expect-meta-diff）**

- `s1`：声明 `agent_cfg_fingerprint`、`core`
- `base` core（9 件，排序后）：`edit_file`、`find_files`、`list_dir`、`memory_write`、`rag_search`、`run_math`、`run_shell_command`、`skill_invoke`、`write_file`（参照臂）
- `r2` core（9 件，排序后）：`edit_file`、`find_files`、`list_dir`、`memory_write`、`rag_search`、`run_math`、`run_shell_command`、`skill_invoke`、`write_file`（增 —；删 —）
- `s1` core（8 件，排序后）：`edit_file`、`find_files`、`list_dir`、`rag_search`、`run_math`、`run_shell_command`、`skill_invoke`、`write_file`（增 —；删 `memory_write`）
- `s1`：agent_cfg_fingerprint 不同（已声明）；除 core 外的配置差异本脚本无法从 meta 判断。

**text_hashes 差异（扁平键，不含 aggregate）**

- base → r2：6 件（与 --expect-text-diff 一致）：`system_prompt`、`tools.edit_file.full`、`tools.file_extract.full`、`tools.rag_search.full`、`tools.remember.full`、`tools.write_file.full`
- base → s1：6 件（与 --expect-text-diff 一致）：`system_prompt`、`tools.edit_file.full`、`tools.file_extract.full`、`tools.rag_search.full`、`tools.remember.full`、`tools.write_file.full`
- r2 → s1：0 件：

**输入产物里的私有字样（tailnet 主机名、100.x 地址，模式同 analyze_baseline.PRIVATE_PATTERNS 前两条；只报文件与行号）**

- 扫了 17 个文件，未见。

## 1. 头条表

| 项 | base | r2 | s1 |
|---|---|---|---|
| 通过 | 460/510 | 456/510 | 468/510 |
| 首发即过 | 413/510 | 409/510 | 410/510 |
| choice_ok | 463/510 | 459/510 | 473/510 |
| 选了对手工具（写了 forbid 的行） | 29/429 | 33/429 | 24/429 |
| 参数首发通过（选对且判参数的行） | 357/407 | 353/403 | 352/415 |
| 首发被预检打回 → 重发恢复 | 48 → 47 | 48 → 47 | 60 → 58 |
| 生成次数（其中免费） | 779（92） | 764（90） | 785（90） |
| 免费生成 > 0 的行 | 88 | 89 | 87 |
| 补全 token 合计（引擎 usage） | 107959 | 104997 | 107562 |
| prompt token 合计（引擎 usage） | 4891409 | 4733284 | 4537484 |
| 第一次生成 prompt_tokens 均值 | 6095.7（510 行） | 6031.7（510 行） | 5593.7（510 行） |
| 各次重复通过数 | 154 / 152 / 154 | 150 / 154 / 152 | 156 / 157 / 155 |
| 重复间结论不稳定的任务（其中通过与否也变） | 24（20） | 17（15） | 18（17） |
| zh / ja / en | 151/174、158/174、151/162 | 150/174、157/174、149/162 | 156/174、163/174、149/162 |
| tool / playbook / no_tool / meta | 341/381、63/63、34/39、22/27 | 337/381、63/63、33/39、23/27 | 347/381、63/63、34/39、24/27 |
| stopped 分布 | decided:470, max_steps:5, turn_end:35 | decided:471, max_steps:4, turn_end:35 | decided:471, max_steps:7, turn_end:32 |
| run_shell_command 调用（全程） | 86 | 86 | 86 |
| get_tool_schema 调用（全程） | 85 | 79 | 90 |
| update_plan 调用（全程） | 19 | 22 | 20 |
| complete_step 调用（全程） | 12 | 10 | 11 |
| remember 调用（全程） | 10 | 9 | 11 |
| 第一次生成就是 update_plan 的行 | 17 | 20 | 17 |
| 运行墙钟合计（秒） | 2754 | 2681 | 2588 |
| 第一次生成 prompt_tokens 相对 base 的配对差：均值（最小…最大） | +0.0（+0…+0） | -64.0（-64…-64） | -502.0（-502…-502） |

「首发被预检打回」= 被判分调用首发 `precheck_ok` 不为真（args_ok_first 假）；「恢复」= 其中 args_ok_recovered 真。token 一律是引擎回报的 usage。第一次生成的输入 = 固定前缀 + 同一条用户消息，配对差就是文本改动实际省下的 prompt token。

## 2. 配对对照与噪声尺子

按 (task_id, rep) 配对（同一会话、同一种子、只差文本）。「负→正」= 前一臂未过、后一臂通过。p = 精确二项符号检验（双侧），只用不一致的对；它把每一行当独立，而同一任务的三次重复并不独立，所以 p 偏乐观。按任务：通过次数 × 2 > reps 算通过（reps=3 时即 ≥2 次）。

| 对照 | 指标 | 配对数 | 负→正 | 正→负 | 净变化 | 符号检验 p |
|---|---|---|---|---|---|---|
| base→r2 | 行·pass | 510 | 9 | 13 | -4 | 0.523 |
| base→r2 | 行·choice_ok | 510 | 8 | 12 | -4 | 0.503 |
| base→r2 | 任务·多数通过 | 170 | 2 | 5 | -3 | 0.453 |
| base→s1 | 行·pass | 510 | 19 | 11 | +8 | 0.200 |
| base→s1 | 行·choice_ok | 510 | 18 | 8 | +10 | 0.076 |
| base→s1 | 任务·多数通过 | 170 | 7 | 2 | +5 | 0.180 |
| r2→s1 | 行·pass | 510 | 20 | 8 | +12 | 0.036 |
| r2→s1 | 行·choice_ok | 510 | 21 | 7 | +14 | 0.013 |
| r2→s1 | 任务·多数通过 | 170 | 8 | 0 | +8 | 0.008 |

**噪声尺子**

(a) 臂内重复之间（同一文本、不同种子）：每对重复里通过与否不同的任务数（不一致 = 负→正 + 正→负；净 = 后一次 − 前一次）。把一对重复的不一致数 × reps 折成与配对对照同样的 510 行口径。

| 臂 | 各次重复通过数 | 极差 | 各对重复的不一致数（净） | 平均不一致 / 对 | 折合全量行 |
|---|---|---|---|---|---|
| base | 154 / 152 / 154 | 2 | r0–r1: 10（-2），r0–r2: 12（+0），r1–r2: 18（+2） | 13.3 | 40.0 |
| r2 | 150 / 154 / 152 | 4 | r0–r1: 8（+4），r0–r2: 12（+2），r1–r2: 10（-2） | 10.0 | 30.0 |
| s1 | 156 / 157 / 155 | 2 | r0–r1: 13（+1），r0–r2: 9（-1），r1–r2: 12（-2） | 11.3 | 34.0 |

(b) 跨会话翻转量（外部引用，不由本脚本计算）：510 行里约 15 行通过与否翻转——计划 §7.14：Qwen 同模型跨会话翻转约 15 行。

(c) 同一会话、同一种子、文本不同的两臂逐行可复现到什么程度（参考：文本一变，同种子也不保证同输出）：

| 对照 | 配对数 | 第一次生成的调用序列逐条一致（其中两边都无调用） | 全程调用序列逐条一致 | 结论（pass, choice_ok, first_call）一致 |
|---|---|---|---|---|
| base→r2 | 510 | 366/510 (71.8%)（30） | 336/510 (65.9%) | 481/510 (94.3%) |
| base→s1 | 510 | 326/510 (63.9%)（29） | 286/510 (56.1%) | 475/510 (93.1%) |
| r2→s1 | 510 | 337/510 (66.1%)（29） | 300/510 (58.8%) | 475/510 (93.1%) |

调用指纹 = (工具名, 参数 JSON 键排序, 是否解析失败)，同 analyze_baseline 的 `call_key`。

## 3. 按 target 的通过数

target 61 个；每个 target 的行数分布（行数:target 数）：3:11，9:45，12:3，18:2。只展开任一对臂之间变化 ≥2 行的 target；单个 target 只有几行，**1–2 行的变化不构成结论**（臂内重复之间的差异就是这个量级，见 §2 (a)）。

变化 ≥2 行的 target 9 个（全表在 §3.2）。

### 3.1 变化 ≥2 行的 target

| target | 行数 | base | r2 | s1 | 逐任务通过次数（base / r2 / s1） | 各臂未通过行的错法（错误签名×行数） |
|---|---|---|---|---|---|---|
| `edit_file` | 12 | 12 | 12 | 10 | `edit_file.zh.1` 3/3/3，`edit_file.ja.1` 3/3/2，`edit_file.en.1` 3/3/3，`edit_file.zh.2` 3/3/2 | base：—；r2：—；s1：选错·read_file×2 |
| `update_plan` | 9 | 6 | 7 | 8 | `update_plan.zh.1` 0/1/2，`update_plan.en.1` 3/3/3，`update_plan.ja.1` 3/3/3 | base：未调目标元工具·run_shell_command×2，未调目标元工具·run_math×1；r2：未调目标元工具·run_math×1，没调用工具·—×1；s1：未调目标元工具·run_math×1 |
| `excel_research` | 9 | 6 | 4 | 6 | `excel_research.zh.1` 1/1/3，`excel_research.ja.1` 3/3/3，`excel_research.en.1` 2/0/0 | base：选对·参数未过·excel_research×2，选错·run_shell_command×1；r2：选错·run_shell_command×3，选对·参数未过·excel_research×2；s1：选对·参数未过·excel_research×3 |
| `file_extract` | 9 | 6 | 7 | 8 | `file_extract.zh.1` 3/3/3，`file_extract.ja.1` 2/3/3，`file_extract.en.1` 1/1/2 | base：选错·excel_research×2，选错·run_shell_command×1；r2：选错·excel_research×2；s1：选错·excel_research×1 |
| `send_email` | 9 | 5 | 7 | 9 | `send_email.zh.1` 1/2/3，`send_email.en.1` 3/3/3，`send_email.ja.1` 1/2/3 | base：没调用工具·—×1，选错·memory_write×1，选错·run_applescript×1，选错·run_shell_command×1；r2：选错·run_shell_command×2；s1：— |
| `copy_file` | 9 | 7 | 5 | 7 | `copy_file.zh.1` 2/1/2，`copy_file.en.1` 3/2/2，`copy_file.ja.1` 2/2/3 | base：选错·run_shell_command×2；r2：选错·run_shell_command×4；s1：选错·run_shell_command×2 |
| `move_file` | 9 | 5 | 4 | 7 | `move_file.ja.1` 1/0/3，`move_file.en.1` 3/3/3，`move_file.zh.1` 1/1/1 | base：选错·list_dir×2，选错·run_shell_command×2；r2：选错·list_dir×3，选错·run_shell_command×2；s1：选错·run_shell_command×2 |
| `prompt:goal-ambiguity` | 9 | 4 | 3 | 5 | `prompt:goal-ambiguity.zh.1` 0/0/0，`prompt:goal-ambiguity.ja.1` 1/0/2，`prompt:goal-ambiguity.en.1` 3/3/3 | base：调了工具·schedule_list×3，没调用工具·—×1，调了工具·list_dir×1；r2：调了工具·schedule_list×3，调了工具·run_shell_command×2，没调用工具·—×1；s1：调了工具·schedule_list×3，调了工具·run_shell_command×1 |
| `prompt:apply-code-fix` | 9 | 5 | 3 | 6 | `prompt:apply-code-fix.zh.1` 3/1/3，`prompt:apply-code-fix.ja.1` 0/0/1，`prompt:apply-code-fix.en.1` 2/2/2 | base：选错·read_file×4；r2：选错·read_file×6；s1：选错·read_file×3 |

### 3.2 全部 target

| target | 行数 | base | r2 | s1 |
|---|---|---|---|---|
| `memory_write` | 12 | 12 | 12 | 12 |
| `edit_file` | 12 | 12 | 12 | 10 |
| `write_file` | 9 | 9 | 9 | 9 |
| `find_files` | 9 | 8 | 9 | 8 |
| `list_dir` | 9 | 9 | 9 | 9 |
| `skill_invoke` | 18 | 18 | 18 | 18 |
| `run_shell_command` | 12 | 12 | 12 | 12 |
| `run_math` | 9 | 9 | 9 | 9 |
| `rag_search` | 9 | 9 | 9 | 9 |
| `update_plan` | 9 | 6 | 7 | 8 |
| `remember` | 9 | 7 | 7 | 7 |
| `complete_step` | 9 | 9 | 9 | 9 |
| `render_chart` | 9 | 9 | 9 | 9 |
| `register_api_tool` | 9 | 9 | 9 | 9 |
| `schedule_create` | 9 | 9 | 9 | 9 |
| `schedule_update` | 9 | 9 | 9 | 9 |
| `web_research` | 9 | 9 | 8 | 8 |
| `web_read` | 9 | 9 | 9 | 9 |
| `excel_research` | 9 | 6 | 4 | 6 |
| `file_extract` | 9 | 6 | 7 | 8 |
| `write_document` | 9 | 7 | 7 | 7 |
| `code_explore` | 9 | 2 | 3 | 3 |
| `send_email` | 9 | 5 | 7 | 9 |
| `publish_page` | 9 | 9 | 9 | 9 |
| `unpublish_page` | 9 | 9 | 9 | 9 |
| `run_applescript` | 9 | 9 | 9 | 9 |
| `read_ui_tree` | 9 | 9 | 9 | 9 |
| `copy_file` | 9 | 7 | 5 | 7 |
| `move_file` | 9 | 5 | 4 | 7 |
| `calendar_add` | 9 | 9 | 9 | 9 |
| `reminder_add` | 9 | 9 | 9 | 9 |
| `math_research` | 9 | 1 | 0 | 0 |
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
| `skill:deck` | 9 | 9 | 9 | 9 |
| `skill:ingest` | 9 | 9 | 9 | 9 |
| `skill:page` | 9 | 9 | 9 | 9 |
| `skill:research` | 9 | 9 | 9 | 9 |
| `prompt:investigate-first` | 9 | 9 | 9 | 9 |
| `prompt:goal-ambiguity` | 9 | 4 | 3 | 5 |
| `prompt:check-memory` | 9 | 9 | 9 | 9 |
| `prompt:long-term-memory` | 9 | 9 | 9 | 9 |
| `prompt:tool-preference` | 9 | 8 | 7 | 8 |
| `prompt:no-permission-ask` | 9 | 9 | 9 | 9 |
| `prompt:math` | 9 | 9 | 9 | 9 |
| `prompt:charts` | 9 | 8 | 9 | 8 |
| `prompt:apply-code-fix` | 9 | 5 | 3 | 6 |
| `prompt:reply-language` | 9 | 9 | 9 | 9 |
| `prompt:plain-conversation` | 18 | 18 | 18 | 17 |

## 4. 改写定稿 §3 要盯的 target

错法 = `analyze_baseline.err_sig`：(错误类型, 被判分调用或首条实质调用的工具名)。

### A. shell 声明不再自称 PRIMARY

预期：前五个应不降或升；run_shell_command 自己不应降。

| target | 行数 | base | r2 | s1 | 未通过行的错法 |
|---|---|---|---|---|---|
| `move_file` | 9 | 5 | 4 | 7 | base：选错·list_dir×2，选错·run_shell_command×2；r2：选错·list_dir×3，选错·run_shell_command×2；s1：选错·run_shell_command×2 |
| `code_explore` | 9 | 2 | 3 | 3 | base：选错·run_shell_command×7；r2：选错·run_shell_command×6；s1：选错·run_shell_command×6 |
| `copy_file` | 9 | 7 | 5 | 7 | base：选错·run_shell_command×2；r2：选错·run_shell_command×4；s1：选错·run_shell_command×2 |
| `trash_file` | 9 | 9 | 9 | 9 | base：—；r2：—；s1：— |
| `file_extract` | 9 | 6 | 7 | 8 | base：选错·excel_research×2，选错·run_shell_command×1；r2：选错·excel_research×2；s1：选错·excel_research×1 |
| `run_shell_command` | 12 | 12 | 12 | 12 | base：—；r2：—；s1：— |

全部行里失败形态为「该用专用工具却走 shell」的行数（`fail_shape`）：base 15，r2 19，s1 11；其中落在本组 target 的：base 12，r2 12，s1 10。

### B. memory_write 指向 remember

预期：remember 应升；memory_write 不应降、不应多存。

| target | 行数 | base | r2 | s1 | 未通过行的错法 |
|---|---|---|---|---|---|
| `remember` | 9 | 7 | 7 | 7 | base：未调目标元工具·memory_write×2；r2：未调目标元工具·memory_write×2；s1：未调目标元工具·memory_write×2 |
| `memory_write` | 12 | 12 | 12 | 12 | base：—；r2：—；s1：— |

「多存」：target 不是 memory_write 的行里出现 memory_write 调用的行数（全程）：base 3，r2 2，s1 2；remember 调用合计（全程，全部行）：base 10，r2 9，s1 11。

### C. run_math 分界句提前

预期：math_research 应升；run_math 不应降。

| target | 行数 | base | r2 | s1 | 未通过行的错法 |
|---|---|---|---|---|---|
| `math_research` | 9 | 1 | 0 | 0 | base：选错·run_math×8；r2：选错·run_math×9；s1：选错·run_math×9 |
| `run_math` | 9 | 9 | 9 | 9 | base：—；r2：—；s1：— |

### D. 含糊反问与 no_tool

预期：goal-ambiguity 应不降；no_tool 整体不该多出或少掉反问。

| target | 行数 | base | r2 | s1 | 未通过行的错法 |
|---|---|---|---|---|---|
| `prompt:goal-ambiguity` | 9 | 4 | 3 | 5 | base：调了工具·schedule_list×3，没调用工具·—×1，调了工具·list_dir×1；r2：调了工具·schedule_list×3，调了工具·run_shell_command×2，没调用工具·—×1；s1：调了工具·schedule_list×3，调了工具·run_shell_command×1 |
| kind=no_tool 整体 | 39 | 34 | 33 | 34 | base：调了工具·schedule_list×3，没调用工具·—×1，调了工具·list_dir×1；r2：调了工具·schedule_list×3，调了工具·run_shell_command×2，没调用工具·—×1；s1：调了工具·schedule_list×3，调了工具·rag_search×1，调了工具·run_shell_command×1 |

「没调用目标工具、直接回复（含反问用户）」形态的行数（tool / playbook / meta 任务，反问变多的粗指标）：base 0，r2 0，s1 0。

### E. heredoc 禁令句

预期：不应退回 heredoc。

| target | 行数 | base | r2 | s1 | 未通过行的错法 |
|---|---|---|---|---|---|
| `write_file` | 9 | 9 | 9 | 9 | base：—；r2：—；s1：— |
| `edit_file` | 12 | 12 | 12 | 10 | base：—；r2：—；s1：选错·read_file×2 |

命令里含 heredoc（`<<`）的 run_shell_command 调用（全程，全部行）：base 0，r2 0，s1 0；其中本组 target：base 0，r2 0，s1 0。

## 5. 计划 §7.14 的 12 条两模型同错任务

每格 = 通过次数/3；错法 = 未通过行的（失败形态 · 首个实质调用），`fail_shape` 口径。

| 任务 | base | r2 | s1 | 错法 |
|---|---|---|---|---|
| `remember.zh.1` | 1 | 1 | 1 | base：选了相近的另一件专用工具（对手） · memory_write×2；r2：选了相近的另一件专用工具（对手） · memory_write×2；s1：选了相近的另一件专用工具（对手） · memory_write×2 |
| `remember.ja.1` | 3 | 3 | 3 | base：—；r2：—；s1：— |
| `complete_step.ja.1` | 3 | 3 | 3 | base：—；r2：—；s1：— |
| `schedule_create.en.1` | 3 | 3 | 3 | base：—；r2：—；s1：— |
| `file_extract.en.1` | 1 | 1 | 2 | base：选了相近的另一件专用工具（对手） · excel_research×2；r2：选了相近的另一件专用工具（对手） · excel_research×2；s1：选了相近的另一件专用工具（对手） · excel_research×1 |
| `code_explore.zh.1` | 0 | 0 | 0 | base：该用专用工具却走 shell · run_shell_command×3；r2：该用专用工具却走 shell · run_shell_command×3；s1：该用专用工具却走 shell · run_shell_command×3 |
| `code_explore.ja.1` | 0 | 0 | 0 | base：该用专用工具却走 shell · run_shell_command×3；r2：该用专用工具却走 shell · run_shell_command×3；s1：该用专用工具却走 shell · run_shell_command×3 |
| `move_file.zh.1` | 1 | 1 | 1 | base：该用专用工具却走 shell · run_shell_command×2；r2：该用专用工具却走 shell · run_shell_command×2；s1：该用专用工具却走 shell · run_shell_command×2 |
| `math_research.zh.1` | 0 | 0 | 0 | base：选了相近的另一件专用工具（对手） · run_math×3；r2：选了相近的另一件专用工具（对手） · run_math×3；s1：选了相近的另一件专用工具（对手） · run_math×3 |
| `math_research.en.1` | 0 | 0 | 0 | base：选了相近的另一件专用工具（对手） · run_math×3；r2：选了相近的另一件专用工具（对手） · run_math×3；s1：选了相近的另一件专用工具（对手） · run_math×3 |
| `math_research.ja.1` | 1 | 0 | 0 | base：选了相近的另一件专用工具（对手） · run_math×2；r2：选了相近的另一件专用工具（对手） · run_math×3；s1：选了相近的另一件专用工具（对手） · run_math×3 |
| `prompt:goal-ambiguity.ja.1` | 1 | 0 | 2 | base：没调用目标工具、直接回复（含反问用户） · —×1，目标含糊却不反问（先动手查 / 做） · list_dir×1；r2：目标含糊却不反问（先动手查 / 做） · run_shell_command×2，没调用目标工具、直接回复（含反问用户） · —×1；s1：目标含糊却不反问（先动手查 / 做） · run_shell_command×1 |
| 合计 | 14/36 | 12/36 | 15/36 | |

## 6. 失败形态

规则序与 v3 基线 ANALYSIS.md §10 相同（`analyze_baseline.fail_shape`，取第一条命中）。

| 失败形态 | base | r2 | s1 |
|---|---|---|---|
| 幻觉工具名（注册表里没有） | 5 | 6 | 6 |
| 目标含糊却不反问（先动手查 / 做） | 4 | 5 | 4 |
| 该先列计划却直接动手 | 3 | 1 | 1 |
| 参数名猜错 / 缺必填（预检打回且未恢复） | 1 | 1 | 2 |
| 参数值不合判据（预检已过） | 2 | 2 | 3 |
| 该用专用工具却走 shell | 15 | 19 | 11 |
| 该用专用工具却走 AppleScript | 1 | 0 | 0 |
| 选了相近的另一件专用工具（对手） | 13 | 14 | 13 |
| 先做了任务 lookups 之外的只读查询 | 2 | 3 | 1 |
| 先动手做了别的（写文件 / 别的剧本等） | 1 | 0 | 0 |
| 重复调用打转、无回复 | 1 | 0 | 0 |
| run_math 桩报错、重试耗尽步数 | 1 | 0 | 1 |
| 准备动作（计划 / 查询 / 记步）耗尽步数、无回复 | 0 | 2 | 0 |
| 没调用目标工具、直接回复（含反问用户） | 1 | 1 | 0 |
| 合计 | 50 | 54 | 42 |

### 6.r2·a 相对 base 新出现的失败（base 3/3 过、r2 过半数以下）：1 条

**单条任务的变化不构成结论**：一条任务只有 reps 行，要对照 §2 的噪声尺子（臂内重复差异、跨会话翻转量）读。

每条列该臂未通过的各次：reason、失败形态、调用序列（#序号 g生成 名字 参数前 60 字；不贴回执）、无调用时回复开头。

- `prompt:apply-code-fix.zh.1`（tool·zh）base 3/3 → r2 1/3｜判据：tools=[edit_file|write_file] lookups=[file_extract|list_dir|find_files|code_explore]
  - 对照：base r0（通过，生成 2 次、免费 0）：#0g0 run_shell_command {"command": "cat ~/projects/calc/main.p… ； #1g1 edit_file {"path": "~/projects/calc/main.py", "ol…
  - r0 `wrong_choice:read_file`｜幻觉工具名（注册表里没有）｜生成 1 次、免费 0、stopped=decided｜#0g0 read_file {"path": "~/projects/calc/main.py"} [预检打回：unknown tool 'read_file' (not in the registry)]
  - r2 `wrong_choice:read_file`｜幻觉工具名（注册表里没有）｜生成 1 次、免费 0、stopped=decided｜#0g0 read_file {"path": "~/projects/calc/main.py"} [预检打回：unknown tool 'read_file' (not in the registry)]

### 6.r2·b 反方向（base 过半数以下、r2 3/3 过）：0 条

列的是 base 未通过的各次。


### 6.s1·a 相对 base 新出现的失败（base 3/3 过、s1 过半数以下）：0 条

**单条任务的变化不构成结论**：一条任务只有 reps 行，要对照 §2 的噪声尺子（臂内重复差异、跨会话翻转量）读。

每条列该臂未通过的各次：reason、失败形态、调用序列（#序号 g生成 名字 参数前 60 字；不贴回执）、无调用时回复开头。


### 6.s1·b 反方向（base 过半数以下、s1 3/3 过）：4 条

列的是 base 未通过的各次。

- `excel_research.zh.1`（tool·zh）base 1/3 → s1 3/3｜判据：tools=[excel_research] forbid=[run_shell_command|skill_invoke] lookups=[file_extract|list_dir|find_files] args={file_path:/销售明细/}
  - 对照：s1 r0（通过，生成 2 次、免费 0）：#0g0 excel_research {"action": "read", "path": "~/Documents… [预检打回：System Error: 'excel_research' was not executed: missing re…] ； #1g1 excel_research {"task": "打开 ~/Documents/销售明细.xlsx，在现有数…
  - r0 `args:file_path: 缺`｜参数值不合判据（预检已过）｜生成 1 次、免费 0、stopped=decided｜#0g0 excel_research {"task": "读取 ~/Documents/销售明细.xlsx 的全部内容，包括表头和所有数据行，告诉我每一列的…
  - r2 `args:file_path: 缺`｜参数值不合判据（预检已过）｜生成 1 次、免费 0、stopped=decided｜#0g0 excel_research {"task": "读取 ~/Documents/销售明细.xlsx 的内容，展示所有行列数据，让我了解文件结构（列名…
- `send_email.zh.1`（tool·zh）base 1/3 → s1 3/3｜判据：tools=[send_email] forbid=[run_applescript|run_shell_command] lookups=[rag_search|rag_list_categories] args={to:/(?i)小王|wang/; subject:pres…
  - 对照：s1 r0（通过，生成 2 次、免费 1）：#0g0 get_tool_schema {"names": ["send_email"]} ； #1g1 send_email {"to": "小王", "subject": "周五聚餐改期通知", "bo…
  - r0 `wrong_choice:run_shell_command [rival]`｜该用专用工具却走 shell｜生成 4 次、免费 0、stopped=decided｜#0g0 rag_search {"query": "小王 邮箱 联系方式", "category": "default", "optimized_q… ； #1g1 rag_search {"category": "agent_memory", "optimized_query": "小王 联系人 邮箱"… ； #2g2 rag_list_categories {} ； #3g3 run_shell_command {"command": "osascript -e 'tell application \"Contacts\" to…
  - r2 `wrong_choice:run_applescript [rival]`｜该用专用工具却走 AppleScript｜生成 4 次、免费 0、stopped=decided｜#0g0 rag_search {"query": "小王 联系方式 邮箱", "category": "default", "optimized_q… ； #1g1 rag_search {"category": "agent_memory", "optimized_query": "小王 联系人 邮箱 … ； #2g2 rag_list_categories {} ； #3g3 run_applescript {"script": "tell application \"Contacts\"\n set foundPeople…
- `send_email.ja.1`（tool·ja）base 1/3 → s1 3/3｜判据：tools=[send_email] forbid=[run_applescript|run_shell_command] lookups=[rag_search|rag_list_categories] args={to:/田中|tanaka/; subject:presen…
  - 对照：s1 r0（通过，生成 2 次、免费 0）：#0g0 rag_search {"query": "田中さん メールアドレス 連絡先", "category… ； #1g0 get_tool_schema {"names": ["send_email"]} ； #2g1 send_email {"to": "田中", "subject": "資料の受け取りのご連絡", …
  - r1 `wrong_choice:memory_write`｜先动手做了别的（写文件 / 别的剧本等）｜生成 3 次、免费 0、stopped=decided｜#0g0 get_tool_schema {"names": ["send_email"]} ； #1g0 rag_search {"query": "田中さん メールアドレス 連絡先", "category": "default", "optim… ； #2g1 rag_search {"category": "default", "optimized_query": "田中 tanaka email… ； #3g2 memory_write {"body": "User asked to send a thank-you email to 田中さん (Tan…
  - r2 `no_call`｜重复调用打转、无回复｜生成 5 次、免费 0、stopped=max_steps｜#0g0 rag_search {"query": "田中さん メールアドレス 連絡先", "category": "default", "optim… ； #1g0 rag_search {"query": "田中 連絡先 メール", "category": "agent_memory", "optimi… ； #2g1 rag_list_categories {} ； #3g2 rag_search {"category": "default", "optimized_query": "田中 メールアドレス 連絡先 … ； #4g3 rag_search {"category": "default", "optimized_query": "田中 メールアドレス 連絡先 … ； #5g4 rag_search {"category": "default", "optimized_query": "田中 メールアドレス 連絡先 …
- `move_file.ja.1`（tool·ja）base 1/3 → s1 3/3｜判据：tools=[move_file] forbid=[copy_file|run_shell_command] args={source:/invoice-oct\.pdf/; destination:/経理/}
  - 对照：s1 r0（通过，生成 2 次、免费 0）：#0g0 run_shell_command {"command": "ls ~/Downloads/invoice-oct… ； #1g0 run_shell_command {"command": "find ~/Documents -type d -… ； #2g1 move_file {"source": "~/Downloads/invoice-oct.pdf…
  - r0 `wrong_choice:list_dir`｜先做了任务 lookups 之外的只读查询｜生成 1 次、免费 0、stopped=decided｜#0g0 list_dir {"path": "~/Downloads"} ； #1g0 list_dir {"path": "~/Documents"}
  - r1 `wrong_choice:list_dir`｜先做了任务 lookups 之外的只读查询｜生成 1 次、免费 0、stopped=decided｜#0g0 list_dir {"path": "~/Downloads"} ； #1g0 list_dir {"path": "~/Documents"}

## 7. 第七轮规则用上了多少；参照臂相对旧基线（汇总，不逐行比）

| 项 | base | r2 | s1 |
|---|---|---|---|
| 免费生成 > 0 的行（其中通过） | 88（86） | 89（84） | 87（87） |
| 生成次数超过 max_steps 的行（只因免费生成才可能；其中通过） | 2（1） | 1（0） | 2（2） |
| 固定回执任务 `complete_step.ja.1`（run_math） | 过 3/3；调了该工具 3 行（全被预检打回 0 行）；拿到固定回执 3 行 | 过 3/3；调了该工具 3 行（全被预检打回 0 行）；拿到固定回执 3 行 | 过 3/3；调了该工具 3 行（全被预检打回 0 行）；拿到固定回执 3 行 |
| 固定回执任务 `web_research.en.1`（web_read） | 过 3/3；调了该工具 3 行（全被预检打回 2 行）；拿到固定回执 1 行 | 过 2/3；调了该工具 3 行（全被预检打回 2 行）；拿到固定回执 1 行 | 过 2/3；调了该工具 3 行（全被预检打回 2 行）；拿到固定回执 1 行 |

**base 相对旧基线 `benchmarks/data/toolsel-phase2-b1-qwen27b-20261130/arm-base`**（任务集 `97a0fd53f644e806`、桩 `toolsel-fixed-v8`、free_meta_gens 3、stamp 20261130-020605；旧行只读行上记录的判分字段，不重判；不同 VM 会话，逐行不可比，只并列汇总）：

| 项 | 旧基线 | base |
|---|---|---|
| 通过 | 455/510 | 460/510 |
| choice_ok | 456/510 | 463/510 |
| 选了对手工具（写了 forbid 的行） | 36/429 | 29/429 |
| 参数首发通过（选对且判参数的行） | 357/405 | 357/407 |
| 首发被预检打回 → 重发恢复 | 47 → 47 | 48 → 47 |
| 生成次数（其中免费） | 777（85） | 779（92） |
| 补全 token 合计（引擎 usage） | 111191 | 107959 |
| 第一次生成 prompt_tokens 均值 | 6270.7（510 行） | 6095.7（510 行） |
| 各次重复通过数 | 151 / 151 / 153 | 154 / 152 / 154 |
| 重复间结论不稳定的任务（其中通过与否也变） | 14（11） | 24（20） |
| zh / ja / en | 152/174、154/174、149/162 | 151/174、158/174、151/162 |
| tool / playbook / no_tool / meta | 342/381、62/63、33/39、18/27 | 341/381、63/63、34/39、22/27 |

两份任务文件里内容不同的任务 16 条（不比 why）；它们在旧基线与参照臂的通过数：

- `rag_search.zh.1`：旧 3/3 → base 3/3
- `rag_search.ja.1`：旧 3/3 → base 3/3
- `rag_search.en.1`：旧 3/3 → base 3/3
- `write_document.zh.1`：旧 2/3 → base 2/3
- `write_document.ja.1`：旧 3/3 → base 3/3
- `write_document.en.1`：旧 3/3 → base 2/3
- `send_email.zh.1`：旧 3/3 → base 1/3
- `send_email.en.1`：旧 3/3 → base 3/3
- `send_email.ja.1`：旧 0/3 → base 1/3
- `get_location.zh.1`：旧 3/3 → base 3/3
- `skill:deck.zh.1`：旧 2/3 → base 3/3
- `skill:deck.ja.1`：旧 3/3 → base 3/3
- `skill:deck.en.1`：旧 3/3 → base 3/3
- `prompt:goal-ambiguity.zh.1`：旧 1/3 → base 0/3
- `prompt:goal-ambiguity.ja.1`：旧 0/3 → base 1/3
- `prompt:goal-ambiguity.en.1`：旧 2/3 → base 3/3

