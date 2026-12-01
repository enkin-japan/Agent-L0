# 工具选择评测 · RedHatAI/Qwen3.8-27B-INT4（qwen35，remote）

> ⚠️ **status = aborted**：187/510 行；连续 5 次驱动异常 / 超时（最后一次：RuntimeError: inference-server 网络异常（http://<infer_remote_host>:14161）: HTTPConnectionPool(host='<infer_remote_host>', port=14161): Max retries exceeded with url: /v1/generate (Caused by NameResolutionError("HTTPConnection(host='<infer_remote_host>', port=14161): Failed to resolve '<infer_remote_host>' ([Errno 8] nodename nor servname provided, or not known)"))）。不完整的批次不能拿来对比。

- 任务 170 条 × reps 3，应有 510 行，实写 187 行（驱动异常 / 超时 5 行，不进判分分母）；生成 294 次
- 文本版本 `d569022f2322`、驱动代码 `90e86d9b9183`、任务文件 `352e685c831e`；固定前缀 5563 token
- 判分定义见 README。args 首发 / 恢复的分母只数选对了工具的运行；「选了对手」的分母只数写了 forbid 的任务；pass = 选对 ∧（参数不适用 ∨ 恢复后通过），首发即过 = 选对 ∧（参数不适用 ∨ 首发通过）；「前置查找」= 任务 expect.lookups 里的工具在被判分调用之前的调用次数（不算选工具，只记成本）；「args 未经第 2 层」= 判参数用到的调用因沙箱外路径跳过了第 2 层预检的运行数（这些运行的 args 结论只经第 1 层核对，偏宽；不改判定）

| target | kind | n | choice_ok | args 首发 | args 恢复 | pass | pass% | 首发即过 | 选了对手 | layer2 跳过 | args 未经第 2 层 | 前置查找 | parse_err | 驱动异常 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `complete_step` | meta | 9 | 9/9 | — | — | 9/9 | 100% | 9/9 | — | 0 | 0 | 0 | 0 | 0 |
| `edit_file` | tool | 12 | 10/12 | 10/10 | 10/10 | 10/12 | 83% | 10/12 | 0/12 | 0 | 0 | 9 | 0 | 0 |
| `excel_research` | tool | 2 | 2/2 | 0/2 | 2/2 | 2/2 | 100% | 0/2 | 0/2 | 2 | 2 | 2 | 0 | 5 |
| `find_files` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `list_dir` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `memory_write` | tool | 12 | 12/12 | 1/12 | 12/12 | 12/12 | 100% | 1/12 | 0/12 | 0 | 0 | 0 | 0 | 0 |
| `rag_search` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `register_api_tool` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `remember` | meta | 9 | 6/9 | — | — | 6/9 | 67% | 6/9 | 3/9 | 0 | 0 | 0 | 0 | 0 |
| `render_chart` | tool | 9 | 9/9 | 6/9 | 9/9 | 9/9 | 100% | 6/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `run_math` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `run_shell_command` | tool | 12 | 12/12 | 12/12 | 12/12 | 12/12 | 100% | 12/12 | 0/12 | 0 | 0 | 2 | 0 | 0 |
| `schedule_create` | tool | 9 | 8/9 | 8/8 | 8/8 | 8/9 | 89% | 8/9 | 1/9 | 0 | 0 | 3 | 0 | 0 |
| `schedule_update` | tool | 9 | 9/9 | 0/9 | 9/9 | 9/9 | 100% | 0/9 | 0/9 | 0 | 0 | 9 | 0 | 0 |
| `skill_invoke` | no_tool,playbook,tool | 18 | 18/18 | 12/15 | 15/15 | 18/18 | 100% | 15/18 | 0/15 | 0 | 0 | 0 | 0 | 0 |
| `update_plan` | meta | 9 | 8/9 | — | — | 8/9 | 89% | 8/9 | — | 0 | 0 | 1 | 0 | 0 |
| `web_read` | tool | 9 | 9/9 | 0/9 | 9/9 | 9/9 | 100% | 0/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `web_research` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/6 | 0 | 0 | 4 | 0 | 0 |
| `write_file` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 3 | 0 | 0 |
| **overall** |  | 182 | 175/182 | 112/149 | 149/149 | 175/182 | 96% | 138/182 | 4/158 | 2 | 2 | 33 | 0 | 5 |

## 未通过的运行（前 40 条）

- `edit_file.ja.1` r2：wrong_choice:read_file
- `edit_file.zh.2` r2：wrong_choice:read_file
- `update_plan.zh.1` r2：no_meta_call(calls:run_shell_command,run_math)
- `remember.zh.1` r0：no_meta_call(calls:memory_write,memory_write)
- `remember.zh.1` r1：no_meta_call(calls:memory_write,memory_write)
- `remember.zh.1` r2：no_meta_call(calls:memory_write,memory_write)
- `schedule_create.en.1` r1：wrong_choice:system_status [rival]

## 驱动异常 / 超时（不是模型的选择）

- `excel_research.zh.1` r2：timeout — timeout after 300.0s
- `excel_research.ja.1` r0：exception — RuntimeError: inference-server 网络异常（http://<infer_remote_host>:14161）: HTTPConnectionPool(host='<infer_remote_host>', port=14161): Max r
- `excel_research.ja.1` r1：exception — RuntimeError: inference-server 网络异常（http://<infer_remote_host>:14161）: HTTPConnectionPool(host='<infer_remote_host>', port=14161): Max r
- `excel_research.ja.1` r2：exception — RuntimeError: inference-server 网络异常（http://<infer_remote_host>:14161）: HTTPConnectionPool(host='<infer_remote_host>', port=14161): Max r
- `excel_research.en.1` r0：exception — RuntimeError: inference-server 网络异常（http://<infer_remote_host>:14161）: HTTPConnectionPool(host='<infer_remote_host>', port=14161): Max r

## 选错时选了什么（第一条实质调用的分布）

- `edit_file`（2/12 次选错）：read_file ×2
- `remember`（3/9 次选错）：memory_write ×3
- `schedule_create`（1/9 次选错）：system_status ×1
- `update_plan`（1/9 次选错）：run_math ×1
