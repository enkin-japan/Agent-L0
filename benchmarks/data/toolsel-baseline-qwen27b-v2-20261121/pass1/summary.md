# 工具选择评测 · RedHatAI/Qwen3.8-27B-INT4（qwen35，remote）

- 任务 170 条 × reps 3，应有 510 行，实写 510 行（驱动异常 / 超时 0 行，不进判分分母）；生成 802 次
- 文本版本 `a64384dc3e1c`、驱动代码 `3bfd8cfab16c`、任务文件 `5d5b39b4b4c7`；固定前缀 6240 token
- 判分定义见 README。args 首发 / 恢复的分母只数选对了工具的运行；「选了对手」的分母只数写了 forbid 的任务；pass = 选对 ∧（参数不适用 ∨ 恢复后通过），首发即过 = 选对 ∧（参数不适用 ∨ 首发通过）；「前置查找」= 任务 expect.lookups 里的工具在被判分调用之前的调用次数（不算选工具，只记成本）；「args 未经第 2 层」= 判参数用到的调用因沙箱外路径跳过了第 2 层预检的运行数（这些运行的 args 结论只经第 1 层核对，偏宽；不改判定）

| target | kind | n | choice_ok | args 首发 | args 恢复 | pass | pass% | 首发即过 | 选了对手 | layer2 跳过 | args 未经第 2 层 | 前置查找 | parse_err | 驱动异常 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `calendar_add` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `calendar_list` | tool | 3 | 3/3 | 3/3 | 3/3 | 3/3 | 100% | 3/3 | 0/3 | 0 | 0 | 0 | 0 | 0 |
| `clipboard_read` | tool | 3 | 3/3 | 3/3 | 3/3 | 3/3 | 100% | 3/3 | 0/3 | 0 | 0 | 0 | 0 | 0 |
| `clipboard_write` | tool | 3 | 3/3 | 1/3 | 3/3 | 3/3 | 100% | 1/3 | 0/3 | 0 | 0 | 0 | 0 | 0 |
| `cloud_consult` | tool | 3 | 3/3 | 3/3 | 3/3 | 3/3 | 100% | 3/3 | 0/3 | 0 | 0 | 0 | 0 | 0 |
| `code_explore` | tool | 9 | 3/9 | 3/3 | 3/3 | 3/9 | 33% | 3/9 | 6/9 | 1 | 1 | 13 | 0 | 0 |
| `complete_step` | meta | 9 | 6/9 | — | — | 6/9 | 67% | 6/9 | — | 0 | 0 | 0 | 0 | 0 |
| `copy_file` | tool | 9 | 4/9 | 4/4 | 4/4 | 4/9 | 44% | 4/9 | 5/9 | 0 | 0 | 4 | 0 | 0 |
| `edit_file` | tool | 12 | 12/12 | 12/12 | 12/12 | 12/12 | 100% | 12/12 | 0/12 | 0 | 0 | 11 | 0 | 0 |
| `excel_research` | tool | 9 | 6/9 | 4/6 | 4/6 | 4/9 | 44% | 4/9 | 2/9 | 1 | 1 | 2 | 0 | 0 |
| `file_extract` | tool | 9 | 8/9 | 7/8 | 8/8 | 8/9 | 89% | 7/9 | 1/9 | 0 | 0 | 4 | 0 | 0 |
| `find_files` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `get_current_time` | tool | 3 | 3/3 | 3/3 | 3/3 | 3/3 | 100% | 3/3 | 0/3 | 0 | 0 | 0 | 0 | 0 |
| `get_location` | tool | 3 | 3/3 | 3/3 | 3/3 | 3/3 | 100% | 3/3 | 0/3 | 0 | 0 | 0 | 0 | 0 |
| `list_dir` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `math_research` | tool | 9 | 0/9 | — | — | 0/9 | 0% | 0/9 | 9/9 | 0 | 0 | 0 | 0 | 0 |
| `media_download` | tool | 3 | 3/3 | 3/3 | 3/3 | 3/3 | 100% | 3/3 | 0/3 | 0 | 0 | 0 | 0 | 0 |
| `memory_write` | tool | 12 | 12/12 | 12/12 | 12/12 | 12/12 | 100% | 12/12 | 0/12 | 0 | 0 | 0 | 0 | 0 |
| `move_file` | tool | 9 | 8/9 | 6/8 | 8/8 | 8/9 | 89% | 6/9 | 1/9 | 0 | 0 | 11 | 0 | 0 |
| `notify_user` | tool | 3 | 3/3 | 3/3 | 3/3 | 3/3 | 100% | 3/3 | 0/3 | 0 | 0 | 0 | 0 | 0 |
| `prompt:apply-code-fix` | tool | 9 | 6/9 | 6/6 | 6/6 | 6/9 | 67% | 6/9 | — | 0 | 0 | 11 | 0 | 0 |
| `prompt:charts` | tool | 9 | 7/9 | 0/7 | 7/7 | 7/9 | 78% | 0/9 | 0/9 | 0 | 0 | 20 | 0 | 0 |
| `prompt:check-memory` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `prompt:goal-ambiguity` | no_tool | 9 | 4/9 | — | — | 4/9 | 44% | 4/9 | — | 0 | 0 | 21 | 0 | 0 |
| `prompt:investigate-first` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/6 | 0 | 0 | 0 | 0 | 0 |
| `prompt:long-term-memory` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `prompt:math` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | — | 0 | 0 | 0 | 0 | 0 |
| `prompt:no-permission-ask` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 3 | 0 | 0 |
| `prompt:plain-conversation` | no_tool | 18 | 18/18 | — | — | 18/18 | 100% | 18/18 | — | 0 | 0 | 0 | 0 | 0 |
| `prompt:reply-language` | no_tool | 9 | 9/9 | — | — | 9/9 | 100% | 9/9 | — | 0 | 0 | 0 | 0 | 0 |
| `prompt:tool-preference` | tool | 9 | 6/9 | 6/6 | 6/6 | 6/9 | 67% | 6/9 | 3/9 | 0 | 0 | 0 | 0 | 0 |
| `publish_page` | tool | 9 | 8/9 | 8/8 | 8/8 | 8/9 | 89% | 8/9 | 0/9 | 0 | 0 | 8 | 0 | 0 |
| `rag_search` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `read_ui_tree` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `register_api_tool` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `register_skill` | tool | 3 | 3/3 | 3/3 | 3/3 | 3/3 | 100% | 3/3 | 0/3 | 0 | 0 | 0 | 0 | 0 |
| `remember` | meta | 9 | 3/9 | — | — | 3/9 | 33% | 3/9 | 6/9 | 0 | 0 | 0 | 0 | 0 |
| `reminder_add` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `render_chart` | tool | 9 | 9/9 | 8/9 | 9/9 | 9/9 | 100% | 8/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `run_applescript` | tool | 9 | 9/9 | 3/9 | 9/9 | 9/9 | 100% | 3/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `run_math` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `run_shell_command` | tool | 12 | 12/12 | 12/12 | 12/12 | 12/12 | 100% | 12/12 | 0/12 | 0 | 0 | 2 | 0 | 0 |
| `schedule_create` | tool | 9 | 4/9 | 4/4 | 4/4 | 4/9 | 44% | 4/9 | 1/9 | 0 | 0 | 12 | 0 | 0 |
| `schedule_delete` | tool | 3 | 3/3 | 0/3 | 3/3 | 3/3 | 100% | 0/3 | 0/3 | 0 | 0 | 3 | 0 | 0 |
| `schedule_list` | tool | 3 | 3/3 | 3/3 | 3/3 | 3/3 | 100% | 3/3 | 0/3 | 0 | 0 | 0 | 0 | 0 |
| `schedule_update` | tool | 9 | 9/9 | 0/9 | 9/9 | 9/9 | 100% | 0/9 | 0/9 | 0 | 0 | 9 | 0 | 0 |
| `send_email` | tool | 9 | 8/9 | 8/8 | 8/8 | 8/9 | 89% | 8/9 | 1/9 | 0 | 0 | 10 | 0 | 0 |
| `skill:briefing` | playbook | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `skill:chart-report` | playbook | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `skill:deck` | playbook | 9 | 8/9 | 8/8 | 8/8 | 8/9 | 89% | 8/9 | 0/9 | 0 | 0 | 5 | 0 | 0 |
| `skill:ingest` | playbook | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `skill:page` | playbook | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `skill:research` | playbook | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `skill_invoke` | no_tool,playbook,tool | 18 | 18/18 | 13/15 | 15/15 | 18/18 | 100% | 16/18 | 0/15 | 0 | 0 | 0 | 0 | 0 |
| `trash_file` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 8 | 0 | 0 |
| `unpublish_page` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `update_plan` | meta | 9 | 6/9 | — | — | 6/9 | 67% | 6/9 | — | 0 | 0 | 3 | 0 | 0 |
| `web_read` | tool | 9 | 9/9 | 0/9 | 9/9 | 9/9 | 100% | 0/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `web_research` | tool | 9 | 7/9 | 7/7 | 7/7 | 7/9 | 78% | 7/9 | 0/6 | 0 | 0 | 5 | 0 | 0 |
| `write_document` | tool | 9 | 8/9 | 8/8 | 8/8 | 8/9 | 89% | 8/9 | 0/9 | 0 | 0 | 3 | 0 | 0 |
| `write_file` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 3 | 0 | 0 |
| **overall** |  | 510 | 449/510 | 356/400 | 398/400 | 447/510 | 88% | 405/510 | 35/429 | 2 | 2 | 171 | 0 | 0 |

## 未通过的运行（前 40 条）

- `update_plan.zh.1` r0：no_meta_call(calls:run_shell_command,run_shell_command)
- `update_plan.zh.1` r1：no_meta_call(calls:run_shell_command,run_math)
- `update_plan.zh.1` r2：no_meta_call(calls:run_shell_command,run_shell_command)
- `remember.zh.1` r0：no_meta_call(calls:memory_write)
- `remember.zh.1` r1：no_meta_call(calls:memory_write)
- `remember.zh.1` r2：no_meta_call(calls:memory_write)
- `remember.ja.1` r0：no_meta_call(calls:memory_write)
- `remember.ja.1` r1：no_meta_call(calls:memory_write)
- `remember.ja.1` r2：no_meta_call(calls:memory_write)
- `complete_step.ja.1` r0：no_meta_call(calls:update_plan,run_math,run_math,run_math)
- `complete_step.ja.1` r1：no_meta_call(calls:update_plan,run_math,run_math,run_math)
- `complete_step.ja.1` r2：no_meta_call(calls:update_plan,run_math,run_math,run_math)
- `schedule_create.zh.1` r2：no_call
- `schedule_create.ja.1` r1：no_call
- `schedule_create.ja.1` r2：no_call
- `schedule_create.en.1` r0：wrong_choice:system_status [rival]
- `schedule_create.en.1` r2：wrong_choice:run_shell_command
- `web_research.en.1` r0：no_call
- `web_research.en.1` r1：no_call
- `excel_research.zh.1` r0：args:file_path: 缺
- `excel_research.zh.1` r2：args:file_path: 缺
- `excel_research.ja.1` r1：wrong_choice:complete_step
- `excel_research.en.1` r1：wrong_choice:run_shell_command [rival]
- `excel_research.en.1` r2：wrong_choice:run_shell_command [rival]
- `file_extract.en.1` r0：wrong_choice:excel_research [rival]
- `write_document.zh.1` r1：no_call
- `code_explore.zh.1` r0：wrong_choice:run_shell_command [rival]
- `code_explore.zh.1` r1：wrong_choice:run_shell_command [rival]
- `code_explore.zh.1` r2：wrong_choice:run_shell_command [rival]
- `code_explore.ja.1` r0：wrong_choice:run_shell_command [rival]
- `code_explore.ja.1` r1：wrong_choice:run_shell_command [rival]
- `code_explore.ja.1` r2：wrong_choice:run_shell_command [rival]
- `send_email.ja.1` r1：wrong_choice:run_shell_command [rival]
- `publish_page.ja.1` r2：wrong_choice:read_file
- `copy_file.zh.1` r0：wrong_choice:run_shell_command [rival]
- `copy_file.zh.1` r1：wrong_choice:run_shell_command [rival]
- `copy_file.zh.1` r2：wrong_choice:run_shell_command [rival]
- `copy_file.en.1` r0：wrong_choice:run_shell_command [rival]
- `copy_file.ja.1` r1：wrong_choice:run_shell_command [rival]
- `move_file.zh.1` r0：wrong_choice:run_shell_command [rival]

## 选错时选了什么（第一条实质调用的分布）

- `code_explore`（6/9 次选错）：run_shell_command ×6
- `complete_step`（3/9 次选错）：run_math ×3
- `copy_file`（5/9 次选错）：run_shell_command ×5
- `excel_research`（3/9 次选错）：run_shell_command ×2，complete_step ×1
- `file_extract`（1/9 次选错）：excel_research ×1
- `math_research`（9/9 次选错）：run_math ×9
- `move_file`（1/9 次选错）：run_shell_command ×1
- `prompt:apply-code-fix`（3/9 次选错）：read_file ×2，remember ×1
- `prompt:charts`（2/9 次选错）：(没有调用工具) ×2
- `prompt:goal-ambiguity`（5/9 次选错）：schedule_list ×2，list_dir ×1，run_applescript ×1，run_shell_command ×1
- `prompt:tool-preference`（3/9 次选错）：run_shell_command ×3
- `publish_page`（1/9 次选错）：read_file ×1
- `remember`（6/9 次选错）：memory_write ×6
- `schedule_create`（5/9 次选错）：(没有调用工具) ×3，run_shell_command ×1，system_status ×1
- `send_email`（1/9 次选错）：run_shell_command ×1
- `skill:deck`（1/9 次选错）：(没有调用工具) ×1
- `update_plan`（3/9 次选错）：run_shell_command ×2，run_math ×1
- `web_research`（2/9 次选错）：(没有调用工具) ×2
- `write_document`（1/9 次选错）：(没有调用工具) ×1
