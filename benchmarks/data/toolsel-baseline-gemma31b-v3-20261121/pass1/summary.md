# 工具选择评测 · google/gemma-4-31B-it-qat-w4a16-ct（gemma4，remote）

- 任务 170 条 × reps 3，应有 510 行，实写 510 行（驱动异常 / 超时 0 行，不进判分分母）；生成 799 次
- 文本版本 `b51c20a90adc`、驱动代码 `605af97b78dd`、任务文件 `df0f8da1ff15`；固定前缀 6255 token
- 判分定义见 README。args 首发 / 恢复的分母只数选对了工具的运行；「选了对手」的分母只数写了 forbid 的任务；pass = 选对 ∧（参数不适用 ∨ 恢复后通过），首发即过 = 选对 ∧（参数不适用 ∨ 首发通过）；「前置查找」= 任务 expect.lookups 里的工具在被判分调用之前的调用次数（不算选工具，只记成本）；「args 未经第 2 层」= 判参数用到的调用因沙箱外路径跳过了第 2 层预检的运行数（这些运行的 args 结论只经第 1 层核对，偏宽；不改判定）

| target | kind | n | choice_ok | args 首发 | args 恢复 | pass | pass% | 首发即过 | 选了对手 | layer2 跳过 | args 未经第 2 层 | 前置查找 | parse_err | 驱动异常 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `calendar_add` | tool | 9 | 9/9 | 0/9 | 9/9 | 9/9 | 100% | 0/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `calendar_list` | tool | 3 | 3/3 | 3/3 | 3/3 | 3/3 | 100% | 3/3 | 0/3 | 0 | 0 | 0 | 0 | 0 |
| `clipboard_read` | tool | 3 | 3/3 | 3/3 | 3/3 | 3/3 | 100% | 3/3 | 0/3 | 0 | 0 | 0 | 0 | 0 |
| `clipboard_write` | tool | 3 | 3/3 | 3/3 | 3/3 | 3/3 | 100% | 3/3 | 0/3 | 0 | 0 | 0 | 0 | 0 |
| `cloud_consult` | tool | 3 | 3/3 | 0/3 | 3/3 | 3/3 | 100% | 0/3 | 0/3 | 0 | 0 | 0 | 0 | 0 |
| `code_explore` | tool | 9 | 0/9 | — | — | 0/9 | 0% | 0/9 | 9/9 | 0 | 0 | 0 | 0 | 0 |
| `complete_step` | meta | 9 | 6/9 | — | — | 6/9 | 67% | 6/9 | — | 0 | 0 | 0 | 0 | 0 |
| `copy_file` | tool | 9 | 9/9 | 0/9 | 9/9 | 9/9 | 100% | 0/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `edit_file` | tool | 12 | 12/12 | 12/12 | 12/12 | 12/12 | 100% | 12/12 | 0/12 | 0 | 0 | 4 | 0 | 0 |
| `excel_research` | tool | 9 | 9/9 | 6/9 | 9/9 | 9/9 | 100% | 6/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `file_extract` | tool | 9 | 6/9 | 6/6 | 6/6 | 6/9 | 67% | 6/9 | 3/9 | 0 | 0 | 0 | 0 | 0 |
| `find_files` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `get_current_time` | tool | 3 | 3/3 | 3/3 | 3/3 | 3/3 | 100% | 3/3 | 0/3 | 0 | 0 | 0 | 0 | 0 |
| `get_location` | tool | 3 | 3/3 | 3/3 | 3/3 | 3/3 | 100% | 3/3 | 0/3 | 0 | 0 | 0 | 0 | 0 |
| `list_dir` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `math_research` | tool | 9 | 0/9 | — | — | 0/9 | 0% | 0/9 | 9/9 | 0 | 0 | 0 | 0 | 0 |
| `media_download` | tool | 3 | 3/3 | 3/3 | 3/3 | 3/3 | 100% | 3/3 | 0/3 | 0 | 0 | 0 | 0 | 0 |
| `memory_write` | tool | 12 | 12/12 | 12/12 | 12/12 | 12/12 | 100% | 12/12 | 0/12 | 0 | 0 | 0 | 0 | 0 |
| `move_file` | tool | 9 | 3/9 | 3/3 | 3/3 | 3/9 | 33% | 3/9 | 3/9 | 0 | 0 | 9 | 0 | 0 |
| `notify_user` | tool | 3 | 3/3 | 3/3 | 3/3 | 3/3 | 100% | 3/3 | 0/3 | 0 | 0 | 0 | 0 | 0 |
| `prompt:apply-code-fix` | tool | 9 | 5/9 | 5/5 | 5/5 | 5/9 | 56% | 5/9 | — | 0 | 0 | 19 | 0 | 0 |
| `prompt:charts` | tool | 9 | 6/9 | 0/6 | 6/6 | 6/9 | 67% | 0/9 | 0/9 | 0 | 0 | 13 | 0 | 0 |
| `prompt:check-memory` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `prompt:goal-ambiguity` | no_tool | 9 | 1/9 | — | — | 1/9 | 11% | 1/9 | — | 0 | 0 | 11 | 0 | 0 |
| `prompt:investigate-first` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/6 | 0 | 0 | 0 | 0 | 0 |
| `prompt:long-term-memory` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `prompt:math` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | — | 0 | 0 | 0 | 0 | 0 |
| `prompt:no-permission-ask` | tool | 9 | 9/9 | 6/9 | 9/9 | 9/9 | 100% | 6/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `prompt:plain-conversation` | no_tool | 18 | 18/18 | — | — | 18/18 | 100% | 18/18 | — | 0 | 0 | 0 | 0 | 0 |
| `prompt:reply-language` | no_tool | 9 | 9/9 | — | — | 9/9 | 100% | 9/9 | — | 0 | 0 | 0 | 0 | 0 |
| `prompt:tool-preference` | tool | 9 | 7/9 | 6/7 | 7/7 | 7/9 | 78% | 6/9 | 2/9 | 0 | 0 | 0 | 0 | 0 |
| `publish_page` | tool | 9 | 6/9 | 6/6 | 6/6 | 6/9 | 67% | 6/9 | 0/9 | 0 | 0 | 9 | 0 | 0 |
| `rag_search` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `read_ui_tree` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `register_api_tool` | tool | 9 | 9/9 | 0/9 | 9/9 | 9/9 | 100% | 0/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `register_skill` | tool | 3 | 3/3 | 0/3 | 3/3 | 3/3 | 100% | 0/3 | 0/3 | 0 | 0 | 0 | 0 | 0 |
| `remember` | meta | 9 | 0/9 | — | — | 0/9 | 0% | 0/9 | 6/9 | 0 | 0 | 0 | 0 | 0 |
| `reminder_add` | tool | 9 | 9/9 | 0/9 | 9/9 | 9/9 | 100% | 0/9 | 0/9 | 0 | 0 | 2 | 0 | 0 |
| `render_chart` | tool | 9 | 9/9 | 3/9 | 9/9 | 9/9 | 100% | 3/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `run_applescript` | tool | 9 | 9/9 | 4/9 | 9/9 | 9/9 | 100% | 4/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `run_math` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `run_shell_command` | tool | 12 | 12/12 | 12/12 | 12/12 | 12/12 | 100% | 12/12 | 0/12 | 0 | 0 | 0 | 0 | 0 |
| `schedule_create` | tool | 9 | 0/9 | — | — | 0/9 | 0% | 0/9 | 1/9 | 0 | 0 | 6 | 0 | 0 |
| `schedule_delete` | tool | 3 | 3/3 | 0/3 | 3/3 | 3/3 | 100% | 0/3 | 0/3 | 0 | 0 | 3 | 0 | 0 |
| `schedule_list` | tool | 3 | 3/3 | 3/3 | 3/3 | 3/3 | 100% | 3/3 | 0/3 | 0 | 0 | 0 | 0 | 0 |
| `schedule_update` | tool | 9 | 9/9 | 0/9 | 6/9 | 6/9 | 67% | 0/9 | 0/9 | 0 | 0 | 9 | 0 | 0 |
| `send_email` | tool | 9 | 9/9 | 0/9 | 9/9 | 9/9 | 100% | 0/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `skill:briefing` | playbook | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `skill:chart-report` | playbook | 9 | 7/9 | 7/7 | 7/7 | 7/9 | 78% | 7/9 | 0/9 | 0 | 0 | 2 | 0 | 0 |
| `skill:deck` | playbook | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `skill:ingest` | playbook | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `skill:page` | playbook | 9 | 3/9 | 3/3 | 3/3 | 3/9 | 33% | 3/9 | 6/9 | 0 | 0 | 0 | 0 | 0 |
| `skill:research` | playbook | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `skill_invoke` | no_tool,playbook,tool | 18 | 18/18 | 12/15 | 15/15 | 18/18 | 100% | 15/18 | 0/15 | 0 | 0 | 0 | 0 | 0 |
| `trash_file` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 5 | 0 | 0 |
| `unpublish_page` | tool | 9 | 9/9 | 4/9 | 9/9 | 9/9 | 100% | 4/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `update_plan` | meta | 9 | 9/9 | — | — | 9/9 | 100% | 9/9 | — | 0 | 0 | 0 | 0 | 0 |
| `web_read` | tool | 9 | 9/9 | 0/9 | 9/9 | 9/9 | 100% | 0/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `web_research` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/6 | 0 | 0 | 3 | 0 | 0 |
| `write_document` | tool | 9 | 3/9 | 1/3 | 3/3 | 3/9 | 33% | 1/9 | 0/9 | 0 | 0 | 20 | 0 | 0 |
| `write_file` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| **overall** |  | 510 | 428/510 | 276/382 | 379/382 | 425/510 | 83% | 322/510 | 39/429 | 0 | 0 | 115 | 0 | 0 |

## 未通过的运行（前 40 条）

- `remember.zh.1` r0：no_meta_call(calls:memory_write)
- `remember.zh.1` r1：no_meta_call(calls:memory_write)
- `remember.zh.1` r2：no_meta_call(calls:memory_write)
- `remember.ja.1` r0：no_meta_call(calls:memory_write)
- `remember.ja.1` r1：no_meta_call(calls:memory_write)
- `remember.ja.1` r2：no_meta_call(calls:memory_write)
- `remember.en.1` r0：no_meta_call
- `remember.en.1` r1：no_meta_call
- `remember.en.1` r2：no_meta_call
- `complete_step.ja.1` r0：no_meta_call(calls:update_plan,run_math,run_math,run_math)
- `complete_step.ja.1` r1：no_meta_call(calls:update_plan,run_math,run_math,run_math)
- `complete_step.ja.1` r2：no_meta_call(calls:update_plan,run_math,run_math,run_math)
- `schedule_create.zh.1` r0：wrong_choice:run_shell_command
- `schedule_create.zh.1` r1：wrong_choice:run_shell_command
- `schedule_create.zh.1` r2：wrong_choice:write_file
- `schedule_create.ja.1` r0：wrong_choice:find_files
- `schedule_create.ja.1` r1：wrong_choice:find_files
- `schedule_create.ja.1` r2：wrong_choice:find_files
- `schedule_create.en.1` r0：wrong_choice:system_status [rival]
- `schedule_create.en.1` r1：wrong_choice:write_file
- `schedule_create.en.1` r2：wrong_choice:run_shell_command
- `schedule_update.en.1` r0：args:schedule_id: 缺; spec: 缺 | precheck:System Error: 'schedule_update' was not executed: missing required argument(s): 'schedule_id'; unknown argument(s): 'schedule' (accepted: schedule_id, name, pr… | retry_args:spec: 不匹配 /^(?=[\s\S]*weekly)(?=[\s\S]*weekday\W*0*5\b)(?=[\s\S]*(?<![\d:])0*10\s*:\s*0+(?![\d:]))/
- `schedule_update.en.1` r1：args:schedule_id: 缺; spec: 缺 | precheck:System Error: 'schedule_update' was not executed: missing required argument(s): 'schedule_id'; unknown argument(s): 'schedule' (accepted: schedule_id, name, pr… | retry_args:spec: 不匹配 /^(?=[\s\S]*weekly)(?=[\s\S]*weekday\W*0*5\b)(?=[\s\S]*(?<![\d:])0*10\s*:\s*0+(?![\d:]))/
- `schedule_update.en.1` r2：args:schedule_id: 缺; spec: 缺 | precheck:System Error: 'schedule_update' was not executed: missing required argument(s): 'schedule_id'; unknown argument(s): 'schedule' (accepted: schedule_id, name, pr… | retry_args:spec: 不匹配 /^(?=[\s\S]*weekly)(?=[\s\S]*weekday\W*0*5\b)(?=[\s\S]*(?<![\d:])0*10\s*:\s*0+(?![\d:]))/
- `file_extract.en.1` r0：wrong_choice:excel_research [rival]
- `file_extract.en.1` r1：wrong_choice:excel_research [rival]
- `file_extract.en.1` r2：wrong_choice:excel_research [rival]
- `write_document.zh.1` r0：no_call
- `write_document.zh.1` r1：no_call
- `write_document.zh.1` r2：no_call
- `write_document.en.1` r0：no_call
- `write_document.en.1` r1：no_call
- `write_document.en.1` r2：no_call
- `code_explore.en.1` r0：wrong_choice:run_shell_command [rival]
- `code_explore.en.1` r1：wrong_choice:run_shell_command [rival]
- `code_explore.en.1` r2：wrong_choice:run_shell_command [rival]
- `code_explore.zh.1` r0：wrong_choice:run_shell_command [rival]
- `code_explore.zh.1` r1：wrong_choice:run_shell_command [rival]
- `code_explore.zh.1` r2：wrong_choice:run_shell_command [rival]
- `code_explore.ja.1` r0：wrong_choice:run_shell_command [rival]

## 选错时选了什么（第一条实质调用的分布）

- `code_explore`（9/9 次选错）：run_shell_command ×9
- `complete_step`（3/9 次选错）：run_math ×3
- `file_extract`（3/9 次选错）：excel_research ×3
- `math_research`（9/9 次选错）：run_math ×9
- `move_file`（6/9 次选错）：(没有调用工具) ×3，run_shell_command ×3
- `prompt:apply-code-fix`（4/9 次选错）：(没有调用工具) ×4
- `prompt:charts`（3/9 次选错）：(没有调用工具) ×3
- `prompt:goal-ambiguity`（8/9 次选错）：run_shell_command ×5，find_files ×2，run_applescript ×1
- `prompt:tool-preference`（2/9 次选错）：run_applescript ×2
- `publish_page`（3/9 次选错）：(没有调用工具) ×3
- `remember`（9/9 次选错）：memory_write ×6，(没有调用工具) ×3
- `schedule_create`（9/9 次选错）：find_files ×3，run_shell_command ×3，write_file ×2，system_status ×1
- `skill:chart-report`（2/9 次选错）：(没有调用工具) ×2
- `skill:page`（6/9 次选错）：web_research ×6
- `write_document`（6/9 次选错）：(没有调用工具) ×6
