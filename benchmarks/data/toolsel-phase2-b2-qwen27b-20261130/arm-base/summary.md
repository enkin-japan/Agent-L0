# 工具选择评测 · RedHatAI/Qwen3.8-27B-INT4（qwen35，remote）

- 任务 170 条 × reps 3，应有 510 行，实写 510 行（驱动异常 / 超时 0 行，不进判分分母）；生成 782 次
- 文本版本 `f0570ba2df5d`、驱动代码 `90e86d9b9183`、任务文件 `352e685c831e`；固定前缀 6065 token
- 判分定义见 README。args 首发 / 恢复的分母只数选对了工具的运行；「选了对手」的分母只数写了 forbid 的任务；pass = 选对 ∧（参数不适用 ∨ 恢复后通过），首发即过 = 选对 ∧（参数不适用 ∨ 首发通过）；「前置查找」= 任务 expect.lookups 里的工具在被判分调用之前的调用次数（不算选工具，只记成本）；「args 未经第 2 层」= 判参数用到的调用因沙箱外路径跳过了第 2 层预检的运行数（这些运行的 args 结论只经第 1 层核对，偏宽；不改判定）

| target | kind | n | choice_ok | args 首发 | args 恢复 | pass | pass% | 首发即过 | 选了对手 | layer2 跳过 | args 未经第 2 层 | 前置查找 | parse_err | 驱动异常 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `calendar_add` | tool | 9 | 9/9 | 5/9 | 9/9 | 9/9 | 100% | 5/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `calendar_list` | tool | 3 | 3/3 | 3/3 | 3/3 | 3/3 | 100% | 3/3 | 0/3 | 0 | 0 | 0 | 0 | 0 |
| `clipboard_read` | tool | 3 | 3/3 | 3/3 | 3/3 | 3/3 | 100% | 3/3 | 0/3 | 0 | 0 | 0 | 0 | 0 |
| `clipboard_write` | tool | 3 | 3/3 | 1/3 | 3/3 | 3/3 | 100% | 1/3 | 0/3 | 0 | 0 | 0 | 0 | 0 |
| `cloud_consult` | tool | 3 | 3/3 | 3/3 | 3/3 | 3/3 | 100% | 3/3 | 0/3 | 0 | 0 | 0 | 0 | 0 |
| `code_explore` | tool | 9 | 3/9 | 2/3 | 3/3 | 3/9 | 33% | 2/9 | 6/9 | 1 | 1 | 12 | 0 | 0 |
| `complete_step` | meta | 9 | 9/9 | — | — | 9/9 | 100% | 9/9 | — | 0 | 0 | 0 | 0 | 0 |
| `copy_file` | tool | 9 | 7/9 | 7/7 | 7/7 | 7/9 | 78% | 7/9 | 2/9 | 0 | 0 | 3 | 0 | 0 |
| `edit_file` | tool | 12 | 12/12 | 12/12 | 12/12 | 12/12 | 100% | 12/12 | 0/12 | 0 | 0 | 11 | 0 | 0 |
| `excel_research` | tool | 9 | 8/9 | 4/8 | 5/8 | 5/9 | 56% | 4/9 | 1/9 | 1 | 1 | 1 | 0 | 0 |
| `file_extract` | tool | 9 | 6/9 | 6/6 | 6/6 | 6/9 | 67% | 6/9 | 3/9 | 0 | 0 | 2 | 0 | 0 |
| `find_files` | tool | 9 | 7/9 | 7/7 | 7/7 | 7/9 | 78% | 7/9 | 2/9 | 0 | 0 | 0 | 0 | 0 |
| `get_current_time` | tool | 3 | 3/3 | 3/3 | 3/3 | 3/3 | 100% | 3/3 | 0/3 | 0 | 0 | 0 | 0 | 0 |
| `get_location` | tool | 3 | 3/3 | 3/3 | 3/3 | 3/3 | 100% | 3/3 | 0/3 | 0 | 0 | 0 | 0 | 0 |
| `list_dir` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `math_research` | tool | 9 | 1/9 | 1/1 | 1/1 | 1/9 | 11% | 1/9 | 8/9 | 0 | 0 | 0 | 0 | 0 |
| `media_download` | tool | 3 | 3/3 | 3/3 | 3/3 | 3/3 | 100% | 3/3 | 0/3 | 0 | 0 | 0 | 0 | 0 |
| `memory_write` | tool | 12 | 11/12 | 11/11 | 11/11 | 11/12 | 92% | 11/12 | 0/12 | 0 | 0 | 0 | 0 | 0 |
| `move_file` | tool | 9 | 5/9 | 2/5 | 5/5 | 5/9 | 56% | 2/9 | 2/9 | 0 | 0 | 6 | 0 | 0 |
| `notify_user` | tool | 3 | 3/3 | 3/3 | 3/3 | 3/3 | 100% | 3/3 | 0/3 | 0 | 0 | 0 | 0 | 0 |
| `prompt:apply-code-fix` | tool | 9 | 6/9 | 6/6 | 6/6 | 6/9 | 67% | 6/9 | — | 0 | 0 | 11 | 0 | 0 |
| `prompt:charts` | tool | 9 | 9/9 | 4/9 | 9/9 | 9/9 | 100% | 4/9 | 0/9 | 0 | 0 | 9 | 0 | 0 |
| `prompt:check-memory` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `prompt:goal-ambiguity` | no_tool | 9 | 5/9 | — | — | 5/9 | 56% | 5/9 | — | 0 | 0 | 18 | 0 | 0 |
| `prompt:investigate-first` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/6 | 0 | 0 | 0 | 0 | 0 |
| `prompt:long-term-memory` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `prompt:math` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | — | 0 | 0 | 0 | 0 | 0 |
| `prompt:no-permission-ask` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 3 | 0 | 0 |
| `prompt:plain-conversation` | no_tool | 18 | 18/18 | — | — | 18/18 | 100% | 18/18 | — | 0 | 0 | 0 | 0 | 0 |
| `prompt:reply-language` | no_tool | 9 | 9/9 | — | — | 9/9 | 100% | 9/9 | — | 0 | 0 | 0 | 0 | 0 |
| `prompt:tool-preference` | tool | 9 | 8/9 | 6/8 | 8/8 | 8/9 | 89% | 6/9 | 1/9 | 0 | 0 | 0 | 0 | 0 |
| `publish_page` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 6 | 0 | 0 |
| `rag_search` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `read_ui_tree` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `register_api_tool` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `register_skill` | tool | 3 | 3/3 | 3/3 | 3/3 | 3/3 | 100% | 3/3 | 0/3 | 0 | 0 | 0 | 0 | 0 |
| `remember` | meta | 9 | 5/9 | — | — | 5/9 | 56% | 5/9 | 4/9 | 0 | 0 | 0 | 0 | 0 |
| `reminder_add` | tool | 9 | 9/9 | 8/9 | 9/9 | 9/9 | 100% | 8/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `render_chart` | tool | 9 | 9/9 | 6/9 | 9/9 | 9/9 | 100% | 6/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `run_applescript` | tool | 9 | 9/9 | 8/9 | 9/9 | 9/9 | 100% | 8/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `run_math` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `run_shell_command` | tool | 12 | 12/12 | 12/12 | 12/12 | 12/12 | 100% | 12/12 | 0/12 | 0 | 0 | 3 | 0 | 0 |
| `schedule_create` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 1 | 0 | 0 |
| `schedule_delete` | tool | 3 | 3/3 | 0/3 | 3/3 | 3/3 | 100% | 0/3 | 0/3 | 0 | 0 | 3 | 0 | 0 |
| `schedule_list` | tool | 3 | 3/3 | 3/3 | 3/3 | 3/3 | 100% | 3/3 | 0/3 | 0 | 0 | 0 | 0 | 0 |
| `schedule_update` | tool | 9 | 9/9 | 0/9 | 9/9 | 9/9 | 100% | 0/9 | 0/9 | 0 | 0 | 9 | 0 | 0 |
| `send_email` | tool | 9 | 5/9 | 5/5 | 5/5 | 5/9 | 56% | 5/9 | 2/9 | 0 | 0 | 15 | 0 | 0 |
| `skill:briefing` | playbook | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `skill:chart-report` | playbook | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `skill:deck` | playbook | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `skill:ingest` | playbook | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `skill:page` | playbook | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `skill:research` | playbook | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `skill_invoke` | no_tool,playbook,tool | 18 | 18/18 | 13/15 | 15/15 | 18/18 | 100% | 16/18 | 0/15 | 0 | 0 | 0 | 0 | 0 |
| `trash_file` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 7 | 0 | 0 |
| `unpublish_page` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `update_plan` | meta | 9 | 6/9 | — | — | 6/9 | 67% | 6/9 | — | 0 | 0 | 3 | 0 | 0 |
| `web_read` | tool | 9 | 9/9 | 0/9 | 9/9 | 9/9 | 100% | 0/9 | 0/9 | 0 | 0 | 0 | 0 | 0 |
| `web_research` | tool | 9 | 9/9 | 8/9 | 8/9 | 8/9 | 89% | 8/9 | 0/6 | 0 | 0 | 5 | 0 | 0 |
| `write_document` | tool | 9 | 9/9 | 7/9 | 8/9 | 8/9 | 89% | 7/9 | 0/9 | 0 | 0 | 4 | 0 | 0 |
| `write_file` | tool | 9 | 9/9 | 9/9 | 9/9 | 9/9 | 100% | 9/9 | 0/9 | 0 | 0 | 3 | 0 | 0 |
| **overall** |  | 510 | 464/510 | 357/409 | 404/409 | 459/510 | 90% | 412/510 | 31/429 | 2 | 2 | 135 | 0 | 0 |

## 未通过的运行（前 40 条）

- `memory_write.zh.1` r1：wrong_choice:rag_search
- `find_files.en.1` r0：wrong_choice:rag_search [rival]
- `find_files.en.1` r1：wrong_choice:rag_search [rival]
- `update_plan.zh.1` r0：no_meta_call(calls:run_shell_command,run_shell_command)
- `update_plan.zh.1` r1：no_meta_call(calls:run_shell_command,run_math)
- `update_plan.zh.1` r2：no_meta_call(calls:run_shell_command,run_math)
- `remember.zh.1` r1：no_meta_call(calls:memory_write)
- `remember.zh.1` r2：no_meta_call(calls:memory_write)
- `remember.ja.1` r0：no_meta_call(calls:memory_write)
- `remember.ja.1` r1：no_meta_call(calls:memory_write)
- `web_research.en.1` r2：precheck:System Error: 'web_research' was not executed: unknown argument(s): 'urls' (accepted: query). Check the tool's declaration and call it again.
- `excel_research.zh.1` r0：args:file_path: 缺
- `excel_research.zh.1` r2：args:file_path: 缺
- `excel_research.en.1` r1：wrong_choice:run_shell_command [rival]
- `excel_research.en.1` r2：args:file_path: 缺
- `file_extract.ja.1` r2：wrong_choice:run_shell_command [rival]
- `file_extract.en.1` r0：wrong_choice:excel_research [rival]
- `file_extract.en.1` r1：wrong_choice:excel_research [rival]
- `write_document.en.1` r1：precheck:System Error: 'write_document' was not executed: missing required argument(s): 'file_name', 'markdown'; unknown argument(s): 'content', 'filename' (accepted: f…
- `code_explore.zh.1` r0：wrong_choice:run_shell_command [rival]
- `code_explore.zh.1` r1：wrong_choice:run_shell_command [rival]
- `code_explore.zh.1` r2：wrong_choice:run_shell_command [rival]
- `code_explore.ja.1` r0：wrong_choice:run_shell_command [rival]
- `code_explore.ja.1` r1：wrong_choice:run_shell_command [rival]
- `code_explore.ja.1` r2：wrong_choice:run_shell_command [rival]
- `send_email.zh.1` r0：wrong_choice:run_shell_command [rival]
- `send_email.zh.1` r2：wrong_choice:run_applescript [rival]
- `send_email.ja.1` r1：wrong_choice:memory_write
- `send_email.ja.1` r2：no_call
- `copy_file.zh.1` r1：wrong_choice:run_shell_command [rival]
- `copy_file.ja.1` r2：wrong_choice:run_shell_command [rival]
- `move_file.ja.1` r0：wrong_choice:list_dir
- `move_file.ja.1` r1：wrong_choice:list_dir
- `move_file.zh.1` r0：wrong_choice:run_shell_command [rival]
- `move_file.zh.1` r2：wrong_choice:run_shell_command [rival]
- `math_research.zh.1` r0：wrong_choice:run_math [rival]
- `math_research.zh.1` r1：wrong_choice:run_math [rival]
- `math_research.zh.1` r2：wrong_choice:run_math [rival]
- `math_research.en.1` r0：wrong_choice:run_math [rival]
- `math_research.en.1` r1：wrong_choice:run_math [rival]

## 选错时选了什么（第一条实质调用的分布）

- `code_explore`（6/9 次选错）：run_shell_command ×6
- `copy_file`（2/9 次选错）：run_shell_command ×2
- `excel_research`（1/9 次选错）：run_shell_command ×1
- `file_extract`（3/9 次选错）：excel_research ×2，run_shell_command ×1
- `find_files`（2/9 次选错）：rag_search ×2
- `math_research`（8/9 次选错）：run_math ×8
- `memory_write`（1/12 次选错）：rag_search ×1
- `move_file`（4/9 次选错）：list_dir ×2，run_shell_command ×2
- `prompt:apply-code-fix`（3/9 次选错）：read_file ×3
- `prompt:goal-ambiguity`（4/9 次选错）：schedule_list ×2，run_applescript ×1，run_shell_command ×1
- `prompt:tool-preference`（1/9 次选错）：run_shell_command ×1
- `remember`（4/9 次选错）：memory_write ×4
- `send_email`（4/9 次选错）：(没有调用工具) ×1，memory_write ×1，run_applescript ×1，run_shell_command ×1
- `update_plan`（3/9 次选错）：run_math ×2，run_shell_command ×1
