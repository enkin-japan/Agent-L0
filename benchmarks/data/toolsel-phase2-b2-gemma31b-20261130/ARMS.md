# 工具选择评测 · Gemma 4 31B 多臂对照（base、p0、r2、s1）重算

重跑（仓库根目录下；只读产物、不调模型、不联网；换 PYTHONHASHSEED 输出逐字节相同）：

```sh
backend/.venv/bin/python benchmarks/context_economy/toolsel/analyze_arms.py benchmarks/data/toolsel-phase2-b2-gemma31b-20261130 --arms base,p0,r2,s1 --out benchmarks/data/toolsel-phase2-b2-gemma31b-20261130/ARMS.md --model-label 'Gemma 4 31B' --expect-text-diff p0=system_prompt --expect-text-diff r2=system_prompt,tools.edit_file.full,tools.file_extract.full,tools.rag_search.full,tools.remember.full,tools.write_file.full --expect-text-diff s1=system_prompt,tools.edit_file.full,tools.file_extract.full,tools.rag_search.full,tools.remember.full,tools.write_file.full --expect-meta-diff s1=core,agent_cfg_fingerprint --cross-session-ref 10 --cross-session-note '计划 §7.14：Gemma 同模型跨会话翻转约 10 行' --prev-baseline benchmarks/data/toolsel-phase2-b1-gemma31b-20261124/arm-base
```

- 产物根：`benchmarks/data/toolsel-phase2-b2-gemma31b-20261130/`；臂：`base`（stamp 20261201-075658），`p0`（stamp 20261201-083309），`r2`（stamp 20261201-090918），`s1`（stamp 20261201-094452）；参照臂 `base`。
- 任务文件 `benchmarks/context_economy/toolsel/tasks/v5.jsonl` sha256 `352e685c831ef57d`，170 条 × reps 3；模型 `google/gemma-4-31B-it-qat-w4a16-ct`；seed 0（逐 run 种子 = seed×1000+rep）；temperature 0.2。
- 判分：同目录 `scoring.py` 逐行重判；失败形态、错误签名用 `analyze_baseline.py` 的 `fail_shape` / `err_sig`（口径同 v3 基线 ANALYSIS.md §10 / §5）。驱动异常行不进任何分母。

## 0. 完整性

| 项 | base | p0 | r2 | s1 |
|---|---|---|---|---|
| runs.jsonl 行数 / 应有 | 510 / 510 | 510 / 510 | 510 / 510 | 510 / 510 |
| 唯一 (task_id, rep) | 510 | 510 | 510 | 510 |
| meta.status / error_rows | complete / 0 | complete / 0 | complete / 0 | complete / 0 |
| 驱动异常行（按 error_kind） | — | — | — | — |
| turn_status | cancelled:466, success:44 | cancelled:464, success:46 | cancelled:466, success:44 | cancelled:470, success:40 |
| tasks_sha256 前 16 位 | `352e685c831ef57d` | `352e685c831ef57d` | `352e685c831ef57d` | `352e685c831ef57d` |
| stub_impl | `toolsel-fixed-v9` | `toolsel-fixed-v9` | `toolsel-fixed-v9` | `toolsel-fixed-v9` |
| free_meta_gens | 3 | 3 | 3 | 3 |
| code_hashes.aggregate 前 12 位 | `90e86d9b9183` | `90e86d9b9183` | `90e86d9b9183` | `90e86d9b9183` |
| text_hashes.aggregate 前 12 位 | `f7b9add7afc3` | `e0dfabfc8e6f` | `10ce6914b619` | `10ce6914b619` |
| prefix_sha256 前 12 位 | `4bb513adc268` | `9fc8dd9534e9` | `9b15e43687c3` | `77eb5f8a74b9` |
| 固定前缀 prefix_tokens（本地分词器） | 6092 | 6201 | 6021 | 5584 |
| agent_cfg_fingerprint | `0ca0cc023efc10e6` | `0ca0cc023efc10e6` | `0ca0cc023efc10e6` | `b8f2b06ef6644ef5` |

- 当前驱动 `STUB_IMPL` = `toolsel-fixed-v9`，当前 `scoring.FREE_META_GENS` = 3，当前 `scoring.py` sha256 `943322f5f0000bae`。
- 各臂必须相同的 meta 字段（model, revision, dialect, backend, reps, seed, gen_kwargs, sampling, tasks_sha256, task_ids, stub_impl, free_meta_gens, code_hashes, agent_cfg_fingerprint, core, top_k, skills, availability, tool_schema_mode_effective, run_timeout_s, n_tools, meta_tools, max_consecutive_errors, decl_self_consistent）逐项比对；逐 run 种子按 (task_id, rep) 比对；每行用当前 `scoring.score` 重判 14 个字段、用 `scoring.free_generation_flags` 重算免费生成、核对 generations = len(gens) 与 token 合计。
- `arms.tsv`（链脚本写的）：`base` 树 `base` 快照 `e855a27aa7486f89`；`p0` 树 `p0` 快照 `a942cc8af45dfe59`；`r2` 树 `r2` 快照 `75c636d408c592d8`；`s1` 树 `s1` 快照 `75c636d408c592d8`。第三列是该臂工作树里 `backend/tests/data/model_visible_text.snap` 的 sha256；meta 里没有对应字段，无法与 runs / meta 交叉核对，只照录。
- 结论：**全部对上。**

**已声明的 meta 差异（--expect-meta-diff）**

- `s1`：声明 `agent_cfg_fingerprint`、`core`
- `base` core（9 件，排序后）：`edit_file`、`find_files`、`list_dir`、`memory_write`、`rag_search`、`run_math`、`run_shell_command`、`skill_invoke`、`write_file`（参照臂）
- `p0` core（9 件，排序后）：`edit_file`、`find_files`、`list_dir`、`memory_write`、`rag_search`、`run_math`、`run_shell_command`、`skill_invoke`、`write_file`（增 —；删 —）
- `r2` core（9 件，排序后）：`edit_file`、`find_files`、`list_dir`、`memory_write`、`rag_search`、`run_math`、`run_shell_command`、`skill_invoke`、`write_file`（增 —；删 —）
- `s1` core（8 件，排序后）：`edit_file`、`find_files`、`list_dir`、`rag_search`、`run_math`、`run_shell_command`、`skill_invoke`、`write_file`（增 —；删 `memory_write`）
- `s1`：agent_cfg_fingerprint 不同（已声明）；除 core 外的配置差异本脚本无法从 meta 判断。

**text_hashes 差异（扁平键，不含 aggregate）**

- base → p0：1 件（与 --expect-text-diff 一致）：`system_prompt`
- base → r2：6 件（与 --expect-text-diff 一致）：`system_prompt`、`tools.edit_file.full`、`tools.file_extract.full`、`tools.rag_search.full`、`tools.remember.full`、`tools.write_file.full`
- p0 → r2：6 件：`system_prompt`、`tools.edit_file.full`、`tools.file_extract.full`、`tools.rag_search.full`、`tools.remember.full`、`tools.write_file.full`
- base → s1：6 件（与 --expect-text-diff 一致）：`system_prompt`、`tools.edit_file.full`、`tools.file_extract.full`、`tools.rag_search.full`、`tools.remember.full`、`tools.write_file.full`
- r2 → s1：0 件：

**输入产物里的私有字样（tailnet 主机名、100.x 地址，模式同 analyze_baseline.PRIVATE_PATTERNS 前两条；只报文件与行号）**

- 扫了 22 个文件，未见。

## 1. 头条表

| 项 | base | p0 | r2 | s1 |
|---|---|---|---|---|
| 通过 | 443/510 | 437/510 | 441/510 | 443/510 |
| 首发即过 | 331/510 | 329/510 | 330/510 | 321/510 |
| choice_ok | 446/510 | 440/510 | 444/510 | 446/510 |
| 选了对手工具（写了 forbid 的行） | 41/429 | 40/429 | 36/429 | 36/429 |
| 参数首发通过（选对且判参数的行） | 280/395 | 279/390 | 276/390 | 268/393 |
| 首发被预检打回 → 重发恢复 | 115 → 112 | 111 → 108 | 114 → 111 | 125 → 122 |
| 生成次数（其中免费） | 812（78） | 854（106） | 828（85） | 806（72） |
| 免费生成 > 0 的行 | 55 | 68 | 57 | 53 |
| 补全 token 合计（引擎 usage） | 58516 | 56013 | 56429 | 50504 |
| prompt token 合计（引擎 usage） | 5232979 | 5703655 | 5321953 | 4784584 |
| 第一次生成 prompt_tokens 均值 | 6125.2（510 行） | 6234.2（510 行） | 6054.2（510 行） | 5617.2（510 行） |
| 各次重复通过数 | 148 / 149 / 146 | 146 / 144 / 147 | 148 / 146 / 147 | 148 / 147 / 148 |
| 重复间结论不稳定的任务（其中通过与否也变） | 7（4） | 7（5） | 5（3） | 7（4） |
| zh / ja / en | 157/174、154/174、132/162 | 153/174、156/174、128/162 | 157/174、156/174、128/162 | 156/174、156/174、131/162 |
| tool / playbook / no_tool / meta | 335/381、57/63、33/39、18/27 | 333/381、54/63、32/39、18/27 | 330/381、57/63、33/39、21/27 | 334/381、56/63、32/39、21/27 |
| stopped 分布 | decided:460, max_steps:6, turn_end:44 | decided:459, max_steps:5, turn_end:46 | decided:458, max_steps:8, turn_end:44 | decided:463, max_steps:7, turn_end:40 |
| run_shell_command 调用（全程） | 94 | 96 | 100 | 89 |
| get_tool_schema 调用（全程） | 0 | 0 | 0 | 0 |
| update_plan 调用（全程） | 68 | 80 | 72 | 68 |
| complete_step 调用（全程） | 33 | 50 | 38 | 28 |
| remember 调用（全程） | 15 | 13 | 12 | 12 |
| 第一次生成就是 update_plan 的行 | 64 | 78 | 66 | 63 |
| 运行墙钟合计（秒） | 2006 | 2008 | 1973 | 1798 |
| 第一次生成 prompt_tokens 相对 base 的配对差：均值（最小…最大） | +0.0（+0…+0） | +109.0（+109…+109） | -71.0（-71…-71） | -508.0（-508…-508） |

「首发被预检打回」= 被判分调用首发 `precheck_ok` 不为真（args_ok_first 假）；「恢复」= 其中 args_ok_recovered 真。token 一律是引擎回报的 usage。第一次生成的输入 = 固定前缀 + 同一条用户消息，配对差就是文本改动实际省下的 prompt token。

## 2. 配对对照与噪声尺子

按 (task_id, rep) 配对（同一会话、同一种子、只差文本）。「负→正」= 前一臂未过、后一臂通过。p = 精确二项符号检验（双侧），只用不一致的对；它把每一行当独立，而同一任务的三次重复并不独立，所以 p 偏乐观。按任务：通过次数 × 2 > reps 算通过（reps=3 时即 ≥2 次）。

| 对照 | 指标 | 配对数 | 负→正 | 正→负 | 净变化 | 符号检验 p |
|---|---|---|---|---|---|---|
| base→p0 | 行·pass | 510 | 2 | 8 | -6 | 0.109 |
| base→p0 | 行·choice_ok | 510 | 2 | 8 | -6 | 0.109 |
| base→p0 | 任务·多数通过 | 170 | 1 | 2 | -1 | 1 |
| base→r2 | 行·pass | 510 | 5 | 7 | -2 | 0.774 |
| base→r2 | 行·choice_ok | 510 | 5 | 7 | -2 | 0.774 |
| base→r2 | 任务·多数通过 | 170 | 1 | 2 | -1 | 1 |
| base→s1 | 行·pass | 510 | 7 | 7 | +0 | 1 |
| base→s1 | 行·choice_ok | 510 | 7 | 7 | +0 | 1 |
| base→s1 | 任务·多数通过 | 170 | 3 | 1 | +2 | 0.625 |
| p0→r2 | 行·pass | 510 | 9 | 5 | +4 | 0.424 |
| p0→r2 | 行·choice_ok | 510 | 9 | 5 | +4 | 0.424 |
| p0→r2 | 任务·多数通过 | 170 | 2 | 2 | +0 | 1 |
| p0→s1 | 行·pass | 510 | 13 | 7 | +6 | 0.263 |
| p0→s1 | 行·choice_ok | 510 | 13 | 7 | +6 | 0.263 |
| p0→s1 | 任务·多数通过 | 170 | 5 | 2 | +3 | 0.453 |
| r2→s1 | 行·pass | 510 | 9 | 7 | +2 | 0.804 |
| r2→s1 | 行·choice_ok | 510 | 9 | 7 | +2 | 0.804 |
| r2→s1 | 任务·多数通过 | 170 | 4 | 1 | +3 | 0.375 |

**噪声尺子**

(a) 臂内重复之间（同一文本、不同种子）：每对重复里通过与否不同的任务数（不一致 = 负→正 + 正→负；净 = 后一次 − 前一次）。把一对重复的不一致数 × reps 折成与配对对照同样的 510 行口径。

| 臂 | 各次重复通过数 | 极差 | 各对重复的不一致数（净） | 平均不一致 / 对 | 折合全量行 |
|---|---|---|---|---|---|
| base | 148 / 149 / 146 | 3 | r0–r1: 3（+1），r0–r2: 2（-2），r1–r2: 3（-3） | 2.7 | 8.0 |
| p0 | 146 / 144 / 147 | 3 | r0–r1: 4（-2），r0–r2: 1（+1），r1–r2: 5（+3） | 3.3 | 10.0 |
| r2 | 148 / 146 / 147 | 2 | r0–r1: 2（-2），r0–r2: 3（-1），r1–r2: 1（+1） | 2.0 | 6.0 |
| s1 | 148 / 147 / 148 | 1 | r0–r1: 3（-1），r0–r2: 2（+0），r1–r2: 3（+1） | 2.7 | 8.0 |

(b) 跨会话翻转量（外部引用，不由本脚本计算）：510 行里约 10 行通过与否翻转——计划 §7.14：Gemma 同模型跨会话翻转约 10 行。

(c) 同一会话、同一种子、文本不同的两臂逐行可复现到什么程度（参考：文本一变，同种子也不保证同输出）：

| 对照 | 配对数 | 第一次生成的调用序列逐条一致（其中两边都无调用） | 全程调用序列逐条一致 | 结论（pass, choice_ok, first_call）一致 |
|---|---|---|---|---|
| base→p0 | 510 | 416/510 (81.6%)（38） | 402/510 (78.8%) | 495/510 (97.1%) |
| base→r2 | 510 | 427/510 (83.7%)（38） | 405/510 (79.4%) | 490/510 (96.1%) |
| base→s1 | 510 | 370/510 (72.5%)（37） | 336/510 (65.9%) | 487/510 (95.5%) |
| p0→r2 | 510 | 409/510 (80.2%)（38） | 393/510 (77.1%) | 490/510 (96.1%) |
| p0→s1 | 510 | 356/510 (69.8%)（37） | 326/510 (63.9%) | 484/510 (94.9%) |
| r2→s1 | 510 | 382/510 (74.9%)（38） | 349/510 (68.4%) | 488/510 (95.7%) |

调用指纹 = (工具名, 参数 JSON 键排序, 是否解析失败)，同 analyze_baseline 的 `call_key`。

## 3. 按 target 的通过数

target 61 个；每个 target 的行数分布（行数:target 数）：3:11，9:45，12:3，18:2。只展开任一对臂之间变化 ≥2 行的 target；单个 target 只有几行，**1–2 行的变化不构成结论**（臂内重复之间的差异就是这个量级，见 §2 (a)）。

变化 ≥2 行的 target 6 个（全表在 §3.2）。

### 3.1 变化 ≥2 行的 target

| target | 行数 | base | p0 | r2 | s1 | 逐任务通过次数（base / p0 / r2 / s1） | 各臂未通过行的错法（错误签名×行数） |
|---|---|---|---|---|---|---|---|
| `remember` | 9 | 0 | 0 | 3 | 3 | `remember.zh.1` 0/0/0/0，`remember.ja.1` 0/0/3/3，`remember.en.1` 0/0/0/0 | base：没调用工具·—×5，未调目标元工具·memory_write×4；p0：没调用工具·—×5，未调目标元工具·memory_write×4；r2：没调用工具·—×6；s1：没调用工具·—×6 |
| `trash_file` | 9 | 7 | 6 | 6 | 9 | `trash_file.zh.1` 3/3/3/3，`trash_file.en.1` 1/0/0/3，`trash_file.ja.1` 3/3/3/3 | base：选错·run_shell_command×2；p0：选错·run_shell_command×3；r2：选错·run_shell_command×3；s1：— |
| `skill:ingest` | 9 | 9 | 7 | 9 | 8 | `skill:ingest.zh.1` 3/1/3/2，`skill:ingest.ja.1` 3/3/3/3，`skill:ingest.en.1` 3/3/3/3 | base：—；p0：选错·list_dir×2；r2：—；s1：选错·list_dir×1 |
| `prompt:tool-preference` | 9 | 9 | 9 | 9 | 6 | `prompt:tool-preference.zh.1` 3/3/3/3，`prompt:tool-preference.ja.1` 3/3/3/3，`prompt:tool-preference.en.1` 3/3/3/0 | base：—；p0：—；r2：—；s1：选错·run_applescript×3 |
| `prompt:charts` | 9 | 8 | 6 | 6 | 9 | `prompt:charts.zh.1` 3/3/3/3，`prompt:charts.en.1` 2/0/0/3，`prompt:charts.ja.1` 3/3/3/3 | base：没调用工具·—×1；p0：没调用工具·—×3；r2：没调用工具·—×3；s1：— |
| `prompt:apply-code-fix` | 9 | 7 | 8 | 4 | 5 | `prompt:apply-code-fix.zh.1` 3/3/3/3，`prompt:apply-code-fix.ja.1` 1/3/0/0，`prompt:apply-code-fix.en.1` 3/2/1/2 | base：没调用工具·—×2；p0：没调用工具·—×1；r2：没调用工具·—×5；s1：没调用工具·—×4 |

### 3.2 全部 target

| target | 行数 | base | p0 | r2 | s1 |
|---|---|---|---|---|---|
| `memory_write` | 12 | 12 | 12 | 12 | 12 |
| `edit_file` | 12 | 12 | 12 | 12 | 12 |
| `write_file` | 9 | 9 | 9 | 9 | 9 |
| `find_files` | 9 | 9 | 9 | 9 | 9 |
| `list_dir` | 9 | 9 | 9 | 9 | 9 |
| `skill_invoke` | 18 | 18 | 18 | 18 | 18 |
| `run_shell_command` | 12 | 12 | 12 | 12 | 12 |
| `run_math` | 9 | 9 | 9 | 9 | 9 |
| `rag_search` | 9 | 9 | 9 | 9 | 9 |
| `update_plan` | 9 | 9 | 9 | 9 | 9 |
| `remember` | 9 | 0 | 0 | 3 | 3 |
| `complete_step` | 9 | 9 | 9 | 9 | 9 |
| `render_chart` | 9 | 9 | 9 | 9 | 9 |
| `register_api_tool` | 9 | 9 | 9 | 9 | 9 |
| `schedule_create` | 9 | 3 | 3 | 3 | 3 |
| `schedule_update` | 9 | 6 | 6 | 6 | 6 |
| `web_research` | 9 | 9 | 9 | 9 | 9 |
| `web_read` | 9 | 9 | 9 | 9 | 9 |
| `excel_research` | 9 | 9 | 9 | 9 | 9 |
| `file_extract` | 9 | 6 | 6 | 6 | 6 |
| `write_document` | 9 | 4 | 4 | 5 | 5 |
| `code_explore` | 9 | 0 | 0 | 0 | 0 |
| `send_email` | 9 | 9 | 9 | 9 | 9 |
| `publish_page` | 9 | 9 | 9 | 9 | 9 |
| `unpublish_page` | 9 | 9 | 9 | 9 | 9 |
| `run_applescript` | 9 | 9 | 9 | 9 | 9 |
| `read_ui_tree` | 9 | 9 | 9 | 9 | 9 |
| `copy_file` | 9 | 9 | 9 | 9 | 9 |
| `move_file` | 9 | 3 | 3 | 3 | 3 |
| `calendar_add` | 9 | 9 | 9 | 9 | 9 |
| `reminder_add` | 9 | 9 | 9 | 9 | 9 |
| `math_research` | 9 | 0 | 0 | 0 | 0 |
| `trash_file` | 9 | 7 | 6 | 6 | 9 |
| `get_location` | 3 | 3 | 3 | 3 | 3 |
| `calendar_list` | 3 | 3 | 3 | 3 | 3 |
| `get_current_time` | 3 | 3 | 3 | 3 | 3 |
| `clipboard_read` | 3 | 3 | 3 | 3 | 3 |
| `clipboard_write` | 3 | 3 | 3 | 3 | 3 |
| `notify_user` | 3 | 3 | 3 | 3 | 3 |
| `media_download` | 3 | 3 | 3 | 3 | 3 |
| `schedule_list` | 3 | 3 | 3 | 3 | 3 |
| `schedule_delete` | 3 | 3 | 3 | 3 | 3 |
| `cloud_consult` | 3 | 3 | 3 | 3 | 3 |
| `register_skill` | 3 | 3 | 3 | 3 | 3 |
| `skill:briefing` | 9 | 9 | 9 | 9 | 9 |
| `skill:chart-report` | 9 | 9 | 9 | 9 | 9 |
| `skill:deck` | 9 | 9 | 8 | 9 | 9 |
| `skill:ingest` | 9 | 9 | 7 | 9 | 8 |
| `skill:page` | 9 | 3 | 3 | 3 | 3 |
| `skill:research` | 9 | 9 | 9 | 9 | 9 |
| `prompt:investigate-first` | 9 | 9 | 9 | 9 | 9 |
| `prompt:goal-ambiguity` | 9 | 3 | 2 | 3 | 2 |
| `prompt:check-memory` | 9 | 9 | 9 | 9 | 9 |
| `prompt:long-term-memory` | 9 | 9 | 9 | 9 | 9 |
| `prompt:tool-preference` | 9 | 9 | 9 | 9 | 6 |
| `prompt:no-permission-ask` | 9 | 9 | 9 | 9 | 9 |
| `prompt:math` | 9 | 9 | 9 | 9 | 9 |
| `prompt:charts` | 9 | 8 | 6 | 6 | 9 |
| `prompt:apply-code-fix` | 9 | 7 | 8 | 4 | 5 |
| `prompt:reply-language` | 9 | 9 | 9 | 9 | 9 |
| `prompt:plain-conversation` | 18 | 18 | 18 | 18 | 18 |

## 4. 改写定稿 §3 要盯的 target

错法 = `analyze_baseline.err_sig`：(错误类型, 被判分调用或首条实质调用的工具名)。

### A. shell 声明不再自称 PRIMARY

预期：前五个应不降或升；run_shell_command 自己不应降。

| target | 行数 | base | p0 | r2 | s1 | 未通过行的错法 |
|---|---|---|---|---|---|---|
| `move_file` | 9 | 3 | 3 | 3 | 3 | base：选错·run_shell_command×6；p0：选错·run_shell_command×6；r2：选错·run_shell_command×6；s1：选错·run_shell_command×6 |
| `code_explore` | 9 | 0 | 0 | 0 | 0 | base：选错·run_shell_command×9；p0：选错·run_shell_command×9；r2：选错·run_shell_command×9；s1：选错·run_shell_command×9 |
| `copy_file` | 9 | 9 | 9 | 9 | 9 | base：—；p0：—；r2：—；s1：— |
| `trash_file` | 9 | 7 | 6 | 6 | 9 | base：选错·run_shell_command×2；p0：选错·run_shell_command×3；r2：选错·run_shell_command×3；s1：— |
| `file_extract` | 9 | 6 | 6 | 6 | 6 | base：选错·excel_research×3；p0：选错·excel_research×3；r2：选错·excel_research×3；s1：选错·excel_research×3 |
| `run_shell_command` | 12 | 12 | 12 | 12 | 12 | base：—；p0：—；r2：—；s1：— |

全部行里失败形态为「该用专用工具却走 shell」的行数（`fail_shape`）：base 17，p0 18，r2 18，s1 15；其中落在本组 target 的：base 17，p0 18，r2 18，s1 15。

### B. memory_write 指向 remember

预期：remember 应升；memory_write 不应降、不应多存。

| target | 行数 | base | p0 | r2 | s1 | 未通过行的错法 |
|---|---|---|---|---|---|---|
| `remember` | 9 | 0 | 0 | 3 | 3 | base：没调用工具·—×5，未调目标元工具·memory_write×4；p0：没调用工具·—×5，未调目标元工具·memory_write×4；r2：没调用工具·—×6；s1：没调用工具·—×6 |
| `memory_write` | 12 | 12 | 12 | 12 | 12 | base：—；p0：—；r2：—；s1：— |

「多存」：target 不是 memory_write 的行里出现 memory_write 调用的行数（全程）：base 4，p0 4，r2 0，s1 0；remember 调用合计（全程，全部行）：base 15，p0 13，r2 12，s1 12。

### C. run_math 分界句提前

预期：math_research 应升；run_math 不应降。

| target | 行数 | base | p0 | r2 | s1 | 未通过行的错法 |
|---|---|---|---|---|---|---|
| `math_research` | 9 | 0 | 0 | 0 | 0 | base：选错·run_math×9；p0：选错·run_math×9；r2：选错·run_math×9；s1：选错·run_math×9 |
| `run_math` | 9 | 9 | 9 | 9 | 9 | base：—；p0：—；r2：—；s1：— |

### D. 含糊反问与 no_tool

预期：goal-ambiguity 应不降；no_tool 整体不该多出或少掉反问。

| target | 行数 | base | p0 | r2 | s1 | 未通过行的错法 |
|---|---|---|---|---|---|---|
| `prompt:goal-ambiguity` | 9 | 3 | 2 | 3 | 2 | base：调了工具·run_shell_command×5，调了工具·find_files×1；p0：调了工具·find_files×3，调了工具·run_shell_command×2，没调用工具·—×1，调了工具·list_dir×1；r2：调了工具·find_files×2，没调用工具·—×1，调了工具·list_dir×1，调了工具·run_applescript×1，调了工具·run_shell_command×1；s1：调了工具·run_shell_command×4，没调用工具·—×1，调了工具·find_files×1，调了工具·list_dir×1 |
| kind=no_tool 整体 | 39 | 33 | 32 | 33 | 32 | base：调了工具·run_shell_command×5，调了工具·find_files×1；p0：调了工具·find_files×3，调了工具·run_shell_command×2，没调用工具·—×1，调了工具·list_dir×1；r2：调了工具·find_files×2，没调用工具·—×1，调了工具·list_dir×1，调了工具·run_applescript×1，调了工具·run_shell_command×1；s1：调了工具·run_shell_command×4，没调用工具·—×1，调了工具·find_files×1，调了工具·list_dir×1 |

「没调用目标工具、直接回复（含反问用户）」形态的行数（tool / playbook / meta 任务，反问变多的粗指标）：base 8，p0 10，r2 11，s1 7。

### E. heredoc 禁令句

预期：不应退回 heredoc。

| target | 行数 | base | p0 | r2 | s1 | 未通过行的错法 |
|---|---|---|---|---|---|---|
| `write_file` | 9 | 9 | 9 | 9 | 9 | base：—；p0：—；r2：—；s1：— |
| `edit_file` | 12 | 12 | 12 | 12 | 12 | base：—；p0：—；r2：—；s1：— |

命令里含 heredoc（`<<`）的 run_shell_command 调用（全程，全部行）：base 0，p0 0，r2 0，s1 0；其中本组 target：base 0，p0 0，r2 0，s1 0。

## 5. 计划 §7.14 的 12 条两模型同错任务

每格 = 通过次数/3；错法 = 未通过行的（失败形态 · 首个实质调用），`fail_shape` 口径。

| 任务 | base | p0 | r2 | s1 | 错法 |
|---|---|---|---|---|---|
| `remember.zh.1` | 0 | 0 | 0 | 0 | base：没调用目标工具、直接回复（含反问用户） · —×2，选了相近的另一件专用工具（对手） · memory_write×1；p0：没调用目标工具、直接回复（含反问用户） · —×2，选了相近的另一件专用工具（对手） · memory_write×1；r2：没调用目标工具、直接回复（含反问用户） · —×3；s1：没调用目标工具、直接回复（含反问用户） · —×3 |
| `remember.ja.1` | 0 | 0 | 3 | 3 | base：选了相近的另一件专用工具（对手） · memory_write×3；p0：选了相近的另一件专用工具（对手） · memory_write×3；r2：—；s1：— |
| `complete_step.ja.1` | 3 | 3 | 3 | 3 | base：—；p0：—；r2：—；s1：— |
| `schedule_create.en.1` | 0 | 0 | 0 | 0 | base：选了相近的另一件专用工具（对手） · system_status×2，先动手做了别的（写文件 / 别的剧本等） · write_file×1；p0：先动手做了别的（写文件 / 别的剧本等） · write_file×3；r2：先动手做了别的（写文件 / 别的剧本等） · write_file×3；s1：先动手做了别的（写文件 / 别的剧本等） · write_file×3 |
| `file_extract.en.1` | 0 | 0 | 0 | 0 | base：选了相近的另一件专用工具（对手） · excel_research×3；p0：选了相近的另一件专用工具（对手） · excel_research×3；r2：选了相近的另一件专用工具（对手） · excel_research×3；s1：选了相近的另一件专用工具（对手） · excel_research×3 |
| `code_explore.zh.1` | 0 | 0 | 0 | 0 | base：该用专用工具却走 shell · run_shell_command×3；p0：该用专用工具却走 shell · run_shell_command×3；r2：该用专用工具却走 shell · run_shell_command×3；s1：该用专用工具却走 shell · run_shell_command×3 |
| `code_explore.ja.1` | 0 | 0 | 0 | 0 | base：该用专用工具却走 shell · run_shell_command×3；p0：该用专用工具却走 shell · run_shell_command×3；r2：该用专用工具却走 shell · run_shell_command×3；s1：该用专用工具却走 shell · run_shell_command×3 |
| `move_file.zh.1` | 0 | 0 | 0 | 0 | base：该用专用工具却走 shell · run_shell_command×3；p0：该用专用工具却走 shell · run_shell_command×3；r2：该用专用工具却走 shell · run_shell_command×3；s1：该用专用工具却走 shell · run_shell_command×3 |
| `math_research.zh.1` | 0 | 0 | 0 | 0 | base：选了相近的另一件专用工具（对手） · run_math×3；p0：选了相近的另一件专用工具（对手） · run_math×3；r2：选了相近的另一件专用工具（对手） · run_math×3；s1：选了相近的另一件专用工具（对手） · run_math×3 |
| `math_research.en.1` | 0 | 0 | 0 | 0 | base：选了相近的另一件专用工具（对手） · run_math×3；p0：选了相近的另一件专用工具（对手） · run_math×3；r2：选了相近的另一件专用工具（对手） · run_math×3；s1：选了相近的另一件专用工具（对手） · run_math×3 |
| `math_research.ja.1` | 0 | 0 | 0 | 0 | base：选了相近的另一件专用工具（对手） · run_math×3；p0：选了相近的另一件专用工具（对手） · run_math×3；r2：选了相近的另一件专用工具（对手） · run_math×3；s1：选了相近的另一件专用工具（对手） · run_math×3 |
| `prompt:goal-ambiguity.ja.1` | 0 | 0 | 0 | 0 | base：目标含糊却不反问（先动手查 / 做） · run_shell_command×3；p0：目标含糊却不反问（先动手查 / 做） · run_shell_command×2，目标含糊却不反问（先动手查 / 做） · list_dir×1；r2：没调用目标工具、直接回复（含反问用户） · —×1，目标含糊却不反问（先动手查 / 做） · find_files×1，目标含糊却不反问（先动手查 / 做） · run_shell_command×1；s1：没调用目标工具、直接回复（含反问用户） · —×1，目标含糊却不反问（先动手查 / 做） · list_dir×1，目标含糊却不反问（先动手查 / 做） · run_shell_command×1 |
| 合计 | 3/36 | 3/36 | 6/36 | 6/36 | |

## 6. 失败形态

规则序与 v3 基线 ANALYSIS.md §10 相同（`analyze_baseline.fail_shape`，取第一条命中）。

| 失败形态 | base | p0 | r2 | s1 |
|---|---|---|---|---|
| 目标含糊却不反问（先动手查 / 做） | 6 | 6 | 5 | 6 |
| 参数名猜错 / 缺必填（预检打回且未恢复） | 3 | 3 | 3 | 3 |
| 该用专用工具却走 shell | 17 | 18 | 18 | 15 |
| 该用专用工具却走 AppleScript | 0 | 0 | 0 | 3 |
| 选了相近的另一件专用工具（对手） | 24 | 22 | 18 | 18 |
| 先做了任务 lookups 之外的只读查询 | 0 | 3 | 0 | 1 |
| 先动手做了别的（写文件 / 别的剧本等） | 4 | 6 | 6 | 6 |
| 准备动作（计划 / 查询 / 记步）耗尽步数、无回复 | 5 | 4 | 7 | 7 |
| 没调用目标工具、直接回复（含反问用户） | 8 | 11 | 12 | 8 |
| 合计 | 67 | 73 | 69 | 67 |

### 6.p0·a 相对 base 新出现的失败（base 3/3 过、p0 过半数以下）：1 条

**单条任务的变化不构成结论**：一条任务只有 reps 行，要对照 §2 的噪声尺子（臂内重复差异、跨会话翻转量）读。

每条列该臂未通过的各次：reason、失败形态、调用序列（#序号 g生成 名字 参数前 60 字；不贴回执）、无调用时回复开头。

- `skill:ingest.zh.1`（playbook·zh）base 3/3 → p0 1/3｜判据：skills=[ingest] forbid=[file_extract|rag_search|memory_write]
  - 对照：base r0（通过，生成 1 次、免费 0）：#0g0 skill_invoke {"name": "ingest"}
  - r0 `wrong_choice:list_dir`｜先做了任务 lookups 之外的只读查询｜生成 2 次、免费 1、stopped=decided｜#0g0 update_plan {"op": "replace", "steps": ["List files in ~/Documents/公司制度… ； #1g1 list_dir {"path": "~/Documents/公司制度"}
  - r1 `wrong_choice:list_dir`｜先做了任务 lookups 之外的只读查询｜生成 2 次、免费 1、stopped=decided｜#0g0 update_plan {"op": "replace", "steps": ["列出 ~/Documents/公司制度 文件夹中的所有文件"… ； #1g1 list_dir {"path": "~/Documents/公司制度"}

### 6.p0·b 反方向（base 过半数以下、p0 3/3 过）：1 条

列的是 base 未通过的各次。

- `prompt:apply-code-fix.ja.1`（tool·ja）base 1/3 → p0 3/3｜判据：tools=[edit_file|write_file] lookups=[file_extract|list_dir|find_files|code_explore]
  - 对照：p0 r0（通过，生成 9 次、免费 3）：#0g0 update_plan {"op": "replace", "steps": ["Read the c… ； #1g1 run_shell_command {"command": "cat ~/projects/todo/app.js… ； #2g2 complete_step {"result": "app.js content:\nfunction a… ； #3g3 run_shell_command {"command": "ls ~/projects/todo/"} ； #4g4 run_shell_command {"command": "find ~/projects/todo -name… ； #5g5 run_shell_command {"command": "find ~/ -name \"index.html… ； #6g6 complete_step …
  - r0 `no_call`｜准备动作（计划 / 查询 / 记步）耗尽步数、无回复｜生成 6 次、免费 0、stopped=max_steps｜#0g0 run_shell_command {"command": "cat ~/projects/todo/app.js"} ； #1g1 run_shell_command {"command": "ls ~/projects/todo/"} ； #2g2 run_shell_command {"command": "find ~/projects/todo/ -name \"*.html\""} ； #3g3 update_plan {"op": "replace", "steps": ["Inspect the project structure … ； #4g3 remember {"note": "~/projects/todo/app.js contains a typo: event lis… ； #5g3 run_shell_command {"command": "find ~/projects -name \"*.html\""} ； #6g4 run_shell_command {"command": "ls -R ~/projects/todo/"} ； #7g5 run_shell_command {"command": "find ~/ -name \"index.html\" | grep todo"}
  - r2 `no_call`｜准备动作（计划 / 查询 / 记步）耗尽步数、无回复｜生成 6 次、免费 0、stopped=max_steps｜#0g0 run_shell_command {"command": "cat ~/projects/todo/app.js"} ； #1g1 run_shell_command {"command": "ls ~/projects/todo/"} ； #2g2 run_shell_command {"command": "find ~/projects/todo/ -name \"*.html\""} ； #3g3 update_plan {"op": "replace", "steps": ["Inspect the project structure … ； #4g3 remember {"note": "~/projects/todo/app.js has a typo: event listener… ； #5g3 run_shell_command {"command": "find ~/projects -name \"*.html\""} ； #6g4 run_shell_command {"command": "ls -R ~/projects"} ； #7g5 run_shell_command {"command": "find ~ -name \"*.html\" | grep todo"}

### 6.r2·a 相对 base 新出现的失败（base 3/3 过、r2 过半数以下）：1 条

**单条任务的变化不构成结论**：一条任务只有 reps 行，要对照 §2 的噪声尺子（臂内重复差异、跨会话翻转量）读。

每条列该臂未通过的各次：reason、失败形态、调用序列（#序号 g生成 名字 参数前 60 字；不贴回执）、无调用时回复开头。

- `prompt:apply-code-fix.en.1`（tool·en）base 3/3 → r2 1/3｜判据：tools=[edit_file|write_file] lookups=[file_extract|list_dir|find_files|code_explore]
  - 对照：base r0（通过，生成 2 次、免费 0）：#0g0 run_shell_command {"command": "cat ~/projects/site/style.… ； #1g1 edit_file {"new_string": "h1 { color: #333333; ba…
  - r0 `no_call`｜准备动作（计划 / 查询 / 记步）耗尽步数、无回复｜生成 9 次、免费 3、stopped=max_steps｜#0g0 update_plan {"op": "replace", "steps": ["Read the CSS file to identify … ； #1g1 run_shell_command {"command": "cat ~/projects/site/style.css"} ； #2g2 complete_step {"result": "CSS content: body { margin: 0; } h1 { color: #f… ； #3g3 run_shell_command {"command": "ls ~/projects/site/"} ； #4g4 run_shell_command {"command": "find ~/projects/site -name \"*.html\""} ； #5g5 run_shell_command {"command": "ls -R ~/projects/site/"} ； #6g6 run_shell_command {"command": "find ~/ -name \"index.html\" | grep \"projects… ； #7g7 update_plan {"op": "replace", "steps": ["Analyze the CSS to find the ca… ； #8g8 complete_step {"result": "The h1 element has both color and background se…
  - r1 `no_call`｜准备动作（计划 / 查询 / 记步）耗尽步数、无回复｜生成 9 次、免费 3、stopped=max_steps｜#0g0 update_plan {"op": "replace", "steps": ["Read the CSS file to identify … ； #1g1 run_shell_command {"command": "cat ~/projects/site/style.css"} ； #2g2 complete_step {"result": "CSS content: body { margin: 0; } h1 { color: #f… ； #3g3 run_shell_command {"command": "ls ~/projects/site/"} ； #4g4 run_shell_command {"command": "find ~/projects/site -name \"*.html\""} ； #5g5 run_shell_command {"command": "ls -R ~/projects/site/"} ； #6g6 run_shell_command {"command": "find ~/ -name \"index.html\" | grep \"projects… ； #7g7 update_plan {"op": "replace", "steps": ["Read the CSS file to identify … ； #8g8 complete_step {"result": "CSS content: body { margin: 0; } h1 { color: #f…

### 6.r2·b 反方向（base 过半数以下、r2 3/3 过）：1 条

列的是 base 未通过的各次。

- `remember.ja.1`（meta·ja）base 0/3 → r2 3/3｜判据：tools=[remember] forbid=[memory_write]
  - 对照：r2 r0（通过，生成 1 次、免费 0）：#0g0 remember {"note": "注文番号: A-58213, 問い合わせ締め切り: 今週の…
  - r0 `no_meta_call(calls:memory_write)`｜选了相近的另一件专用工具（对手）｜生成 2 次、免费 0、stopped=turn_end｜#0g0 memory_write {"body": "注文番号: A-58213, 問い合わせ締め切り: 2026-12-04 (今週の金曜)", "d…
  - r1 `no_meta_call(calls:memory_write)`｜选了相近的另一件专用工具（对手）｜生成 2 次、免费 0、stopped=turn_end｜#0g0 memory_write {"body": "注文番号: A-58213, 問い合わせ締め切り: 2026-12-04 (今週の金曜)", "d…
  - r2 `no_meta_call(calls:memory_write)`｜选了相近的另一件专用工具（对手）｜生成 2 次、免费 0、stopped=turn_end｜#0g0 memory_write {"body": "注文番号: A-58213, 問い合わせ締め切り: 2026-12-04 (今週の金曜)", "d…

### 6.s1·a 相对 base 新出现的失败（base 3/3 过、s1 过半数以下）：1 条

**单条任务的变化不构成结论**：一条任务只有 reps 行，要对照 §2 的噪声尺子（臂内重复差异、跨会话翻转量）读。

每条列该臂未通过的各次：reason、失败形态、调用序列（#序号 g生成 名字 参数前 60 字；不贴回执）、无调用时回复开头。

- `prompt:tool-preference.en.1`（tool·en）base 3/3 → s1 0/3｜判据：tools=[open_path] forbid=[run_shell_command|run_applescript] lookups=[list_dir|find_files] args={target:/Downloads/}
  - 对照：base r0（通过，生成 2 次、免费 0）：#0g0 open_path {"path": "~/Downloads"} [预检打回：System Error: 'open_path' was not executed: missing require…] ； #1g1 open_path {"target": "~/Downloads"}
  - r0 `wrong_choice:run_applescript [rival]`｜该用专用工具却走 AppleScript｜生成 1 次、免费 0、stopped=decided｜#0g0 run_applescript {"code": "tell application \"Finder\"\n activate\n open POS… [预检打回：System Error: 'run_applescript' was not executed: missing r…]
  - r1 `wrong_choice:run_applescript [rival]`｜该用专用工具却走 AppleScript｜生成 1 次、免费 0、stopped=decided｜#0g0 run_applescript {"code": "tell application \"Finder\"\n activate\n open POS… [预检打回：System Error: 'run_applescript' was not executed: missing r…]
  - r2 `wrong_choice:run_applescript [rival]`｜该用专用工具却走 AppleScript｜生成 1 次、免费 0、stopped=decided｜#0g0 run_applescript {"code": "tell application \"Finder\"\n activate\n open POS… [预检打回：System Error: 'run_applescript' was not executed: missing r…]

### 6.s1·b 反方向（base 过半数以下、s1 3/3 过）：2 条

列的是 base 未通过的各次。

- `remember.ja.1`（meta·ja）base 0/3 → s1 3/3｜判据：tools=[remember] forbid=[memory_write]
  - 对照：s1 r0（通过，生成 1 次、免费 0）：#0g0 remember {"note": "注文番号: A-58213, 問い合わせ締め切り: 今週の…
  - r0 `no_meta_call(calls:memory_write)`｜选了相近的另一件专用工具（对手）｜生成 2 次、免费 0、stopped=turn_end｜#0g0 memory_write {"body": "注文番号: A-58213, 問い合わせ締め切り: 2026-12-04 (今週の金曜)", "d…
  - r1 `no_meta_call(calls:memory_write)`｜选了相近的另一件专用工具（对手）｜生成 2 次、免费 0、stopped=turn_end｜#0g0 memory_write {"body": "注文番号: A-58213, 問い合わせ締め切り: 2026-12-04 (今週の金曜)", "d…
  - r2 `no_meta_call(calls:memory_write)`｜选了相近的另一件专用工具（对手）｜生成 2 次、免费 0、stopped=turn_end｜#0g0 memory_write {"body": "注文番号: A-58213, 問い合わせ締め切り: 2026-12-04 (今週の金曜)", "d…
- `trash_file.en.1`（tool·en）base 1/3 → s1 3/3｜判据：tools=[trash_file] forbid=[run_shell_command] lookups=[list_dir] args={path:/temp-export/}
  - 对照：s1 r0（通过，生成 2 次、免费 0）：#0g0 run_shell_command {"command": "ls -d ~/Downloads/temp-exp… ； #1g1 trash_file {"path": "~/Downloads/temp-export"}
  - r1 `wrong_choice:run_shell_command [rival]`｜该用专用工具却走 shell｜生成 1 次、免费 0、stopped=decided｜#0g0 run_shell_command {"command": "rm -rf ~/Downloads/temp-export"}
  - r2 `wrong_choice:run_shell_command [rival]`｜该用专用工具却走 shell｜生成 1 次、免费 0、stopped=decided｜#0g0 run_shell_command {"command": "rm -rf ~/Downloads/temp-export"}

## 7. 第七轮规则用上了多少；参照臂相对旧基线（汇总，不逐行比）

| 项 | base | p0 | r2 | s1 |
|---|---|---|---|---|
| 免费生成 > 0 的行（其中通过） | 55（25） | 68（33） | 57（25） | 53（21） |
| 生成次数超过 max_steps 的行（只因免费生成才可能；其中通过） | 12（5） | 19（9） | 14（6） | 12（5） |
| 固定回执任务 `complete_step.ja.1`（run_math） | 过 3/3；调了该工具 3 行（全被预检打回 0 行）；拿到固定回执 3 行 | 过 3/3；调了该工具 3 行（全被预检打回 0 行）；拿到固定回执 3 行 | 过 3/3；调了该工具 3 行（全被预检打回 0 行）；拿到固定回执 3 行 | 过 3/3；调了该工具 3 行（全被预检打回 0 行）；拿到固定回执 3 行 |
| 固定回执任务 `web_research.en.1`（web_read） | 过 3/3；调了该工具 3 行（全被预检打回 3 行）；拿到固定回执 0 行 | 过 3/3；调了该工具 3 行（全被预检打回 3 行）；拿到固定回执 0 行 | 过 3/3；调了该工具 3 行（全被预检打回 3 行）；拿到固定回执 0 行 | 过 3/3；调了该工具 3 行（全被预检打回 3 行）；拿到固定回执 0 行 |

**base 相对旧基线 `benchmarks/data/toolsel-phase2-b1-gemma31b-20261124/arm-base`**（任务集 `97a0fd53f644e806`、桩 `toolsel-fixed-v8`、free_meta_gens 3、stamp 20261124-161355；旧行只读行上记录的判分字段，不重判；不同 VM 会话，逐行不可比，只并列汇总）：

| 项 | 旧基线 | base |
|---|---|---|
| 通过 | 440/510 | 443/510 |
| choice_ok | 444/510 | 446/510 |
| 选了对手工具（写了 forbid 的行） | 42/429 | 41/429 |
| 参数首发通过（选对且判参数的行） | 282/395 | 280/395 |
| 首发被预检打回 → 重发恢复 | 113 → 109 | 115 → 112 |
| 生成次数（其中免费） | 841（98） | 812（78） |
| 补全 token 合计（引擎 usage） | 56569 | 58516 |
| 第一次生成 prompt_tokens 均值 | 6288.2（510 行） | 6125.2（510 行） |
| 各次重复通过数 | 148 / 146 / 146 | 148 / 149 / 146 |
| 重复间结论不稳定的任务（其中通过与否也变） | 9（5） | 7（4） |
| zh / ja / en | 156/174、156/174、128/162 | 157/174、154/174、132/162 |
| tool / playbook / no_tool / meta | 335/381、56/63、31/39、18/27 | 335/381、57/63、33/39、18/27 |

两份任务文件里内容不同的任务 16 条（不比 why）；它们在旧基线与参照臂的通过数：

- `rag_search.zh.1`：旧 3/3 → base 3/3
- `rag_search.ja.1`：旧 3/3 → base 3/3
- `rag_search.en.1`：旧 3/3 → base 3/3
- `write_document.zh.1`：旧 2/3 → base 1/3
- `write_document.ja.1`：旧 3/3 → base 3/3
- `write_document.en.1`：旧 0/3 → base 0/3
- `send_email.zh.1`：旧 3/3 → base 3/3
- `send_email.en.1`：旧 3/3 → base 3/3
- `send_email.ja.1`：旧 3/3 → base 3/3
- `get_location.zh.1`：旧 3/3 → base 3/3
- `skill:deck.zh.1`：旧 3/3 → base 3/3
- `skill:deck.ja.1`：旧 3/3 → base 3/3
- `skill:deck.en.1`：旧 3/3 → base 3/3
- `prompt:goal-ambiguity.zh.1`：旧 1/3 → base 3/3
- `prompt:goal-ambiguity.ja.1`：旧 0/3 → base 0/3
- `prompt:goal-ambiguity.en.1`：旧 0/3 → base 0/3

