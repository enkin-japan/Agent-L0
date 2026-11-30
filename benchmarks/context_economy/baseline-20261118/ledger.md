# 上下文精简第 0 期：逐件 token 账

生成：`benchmarks/context_economy/ledger.py`（分词器 mlx-community/gemma-4-31b-it-4bit / mlx-community/Qwen3.8-27B-4bit，HF encode, add_special_tokens=False）。core = config.yaml agent.tool_routing.core ['memory_write', 'edit_file', 'write_file', 'find_files', 'list_dir', 'skill_invoke', 'run_shell_command', 'run_math', 'rag_search']；top_k=6。

## 合计

| 口径 | gemma4 | qwen35 | 预算闸打印 (g4 / q35) | 一致 |
|---|---:|---:|---|---|
| full 逐件声明之和（59 件） | 12420 | 12533 | 12420 / 12533 | 是 |
| catalog 逐件声明之和（60 件） | 4564 | 4526 | 4564 / 4526 | 是 |
| A 级合计（catalog 模式一轮请求的固定开销，各件之和） | 6199 | 6188 | — | — |
| 整段前缀实测（catalog，system+声明+环境块+生成头，一次 encode） | 6199 | 6188 | — | 与上一行差 = 0（骨架行由差值定义） |
| 整段前缀实测（full） | 14053 | 14194 | — | — |

系统提示词按行拆分后逐段之和 g4 1415 / q35 1374（整段 1436 / 1395；差为换行与跨段合并）。

A 级构成：目录行 47 件合计 g4 928 / q35 943（15.0% / 15.2%）；其余各件见下表。

## A 级（catalog 模式每轮都在），按 gemma4 降序（含逐条目录行）

| 类 | 件 | core | 形态 | g4 | q35 | %A g4 | %A q35 |
|---|---|---|---|---|---|---|---|
| system_prompt | DEFAULT_SYSTEM_PROMPT（整段） |  | 完整 | 1436 | 1395 | 23.17 | 22.54 |
| tool | memory_write | core | 完整 | 520 | 522 | 8.39 | 8.44 |
| tool | run_shell_command | core | 完整 | 459 | 454 | 7.40 | 7.34 |
| tool | run_math | core | 完整 | 387 | 383 | 6.24 | 6.19 |
| tool | rag_search | core | 完整 | 361 | 349 | 5.82 | 5.64 |
| tool | skill_invoke | core | 完整 | 325 | 314 | 5.24 | 5.07 |
| tool | update_plan | meta | 完整 | 315 | 307 | 5.08 | 4.96 |
| tool | edit_file | core | 完整 | 276 | 270 | 4.45 | 4.36 |
| tool | remember | meta | 完整 | 205 | 202 | 3.31 | 3.26 |
| tool | write_file | core | 完整 | 205 | 208 | 3.31 | 3.36 |
| tool | complete_step | meta | 完整 | 178 | 171 | 2.87 | 2.76 |
| tool | find_files | core | 完整 | 172 | 172 | 2.77 | 2.78 |
| tool | list_dir | core | 完整 | 137 | 137 | 2.21 | 2.21 |
| fixed_block | 工具声明块包裹（gemma4 <|tool>…<tool|>；qwen35 # Tools 头 + <tools> + 调用格式教学） |  | 完整 | 120 | 185 | 1.94 | 2.99 |
| catalog_meta | get_tool_schema | meta | 完整 | 96 | 94 | 1.55 | 1.52 |
| fixed_block | 环境块：静态事实三行（OS / 时区 / locale） |  | 完整 | 43 | 43 | 0.69 | 0.69 |
| tool | read_ui_tree |  | 目录行 | 29 | 28 | 0.47 | 0.45 |
| tool | run_applescript |  | 目录行 | 28 | 28 | 0.45 | 0.45 |
| tool | render_chart |  | 目录行 | 26 | 26 | 0.42 | 0.42 |
| tool | schedule_create |  | 目录行 | 25 | 25 | 0.40 | 0.40 |
| tool | deck_set_slide |  | 目录行 | 24 | 23 | 0.39 | 0.37 |
| tool | send_email |  | 目录行 | 24 | 22 | 0.39 | 0.36 |
| tool | cloud_consult |  | 目录行 | 23 | 23 | 0.37 | 0.37 |
| tool | list_applications |  | 目录行 | 23 | 23 | 0.37 | 0.37 |
| tool | unpublish_page |  | 目录行 | 23 | 24 | 0.37 | 0.39 |
| tool | web_research |  | 目录行 | 23 | 25 | 0.37 | 0.40 |
| tool | deck_critique |  | 目录行 | 22 | 21 | 0.35 | 0.34 |
| tool | deck_init |  | 目录行 | 22 | 21 | 0.35 | 0.34 |
| tool | file_extract |  | 目录行 | 22 | 23 | 0.35 | 0.37 |
| tool | publish_page |  | 目录行 | 22 | 23 | 0.35 | 0.37 |
| tool | code_explore |  | 目录行 | 21 | 22 | 0.34 | 0.36 |
| tool | deck_export_pptx |  | 目录行 | 21 | 23 | 0.34 | 0.37 |
| tool | get_current_time |  | 目录行 | 21 | 21 | 0.34 | 0.34 |
| tool | set_ui_element_value |  | 目录行 | 21 | 20 | 0.34 | 0.32 |
| tool | system_status |  | 目录行 | 21 | 21 | 0.34 | 0.34 |
| tool | clipboard_read |  | 目录行 | 20 | 21 | 0.32 | 0.34 |
| tool | get_location |  | 目录行 | 20 | 20 | 0.32 | 0.32 |
| tool | open_path |  | 目录行 | 20 | 21 | 0.32 | 0.34 |
| tool | rag_get_context |  | 目录行 | 20 | 19 | 0.32 | 0.31 |
| tool | trash_file |  | 目录行 | 20 | 19 | 0.32 | 0.31 |
| tool | excel_research |  | 目录行 | 19 | 21 | 0.31 | 0.34 |
| tool | math_research |  | 目录行 | 19 | 21 | 0.31 | 0.34 |
| tool | write_document |  | 目录行 | 19 | 21 | 0.31 | 0.34 |
| fixed_block | 模板骨架（BOS / 轮头 / 收口 / 生成头预填，整段减各件） |  | 完整 | 19 | 22 | 0.31 | 0.36 |
| tool | click_ui_element |  | 目录行 | 18 | 18 | 0.29 | 0.29 |
| tool | clipboard_write |  | 目录行 | 18 | 18 | 0.29 | 0.29 |
| tool | deck_remove_slide |  | 目录行 | 18 | 18 | 0.29 | 0.29 |
| tool | notify_user |  | 目录行 | 18 | 19 | 0.29 | 0.31 |
| tool | press_keys |  | 目录行 | 18 | 17 | 0.29 | 0.27 |
| tool | deck_export_pdf |  | 目录行 | 17 | 17 | 0.27 | 0.27 |
| tool | deck_status |  | 目录行 | 17 | 17 | 0.27 | 0.27 |
| tool | media_download |  | 目录行 | 17 | 18 | 0.27 | 0.29 |
| tool | register_api_tool |  | 目录行 | 17 | 18 | 0.27 | 0.29 |
| tool | reminder_add |  | 目录行 | 17 | 18 | 0.27 | 0.29 |
| tool | type_text |  | 目录行 | 17 | 18 | 0.27 | 0.29 |
| fixed_block | 环境块：日期行 |  | 完整 | 17 | 17 | 0.27 | 0.27 |
| tool | calendar_add |  | 目录行 | 16 | 16 | 0.26 | 0.26 |
| tool | move_file |  | 目录行 | 16 | 17 | 0.26 | 0.27 |
| tool | schedule_update |  | 目录行 | 16 | 17 | 0.26 | 0.27 |
| tool | web_read |  | 目录行 | 16 | 17 | 0.26 | 0.27 |
| tool | calendar_list |  | 目录行 | 15 | 15 | 0.24 | 0.24 |
| tool | copy_file |  | 目录行 | 15 | 15 | 0.24 | 0.24 |
| tool | register_skill |  | 目录行 | 15 | 15 | 0.24 | 0.24 |
| tool | schedule_list |  | 目录行 | 15 | 15 | 0.24 | 0.24 |
| tool | schedule_delete |  | 目录行 | 14 | 15 | 0.23 | 0.24 |

## A?（有条件常驻，不计入 A 合计）

| 件 | 字符 | g4 | q35 | 备注 |
|---|---|---|---|---|
| 长期笔记索引：表头行 | 112 | 28 | 24 | 有任一笔记时每轮注入；每条另加 '- name (type): description' |
| 长期笔记索引：每条行壳（'- name (type): '，不含名字与描述） | 11 | 5 | 5 | 上限 40 行 / 4000 字符 |
| 任务状态块外壳（空目标空计划） | 482 | 128 | 122 | 多步任务期内每轮在尾部；计划行、目标、记事板另计 |

## B 级（非 core 工具完整声明，被路由到才出现），按 gemma4 降序

| 工具 | g4 | q35 | g4 desc | g4 params | g4 参数说明 | g4 目录行 | q35 目录行 |
|---|---|---|---|---|---|---|---|
| deck_set_slide | 879 | 928 | 147 | 719 | 242 | 24 | 23 |
| render_chart | 502 | 509 | 214 | 277 | 114 | 26 | 26 |
| register_api_tool | 474 | 464 | 77 | 384 | 257 | 17 | 18 |
| schedule_create | 413 | 422 | 87 | 315 | 209 | 25 | 25 |
| web_research | 376 | 363 | 309 | 56 | 32 | 23 | 25 |
| excel_research | 344 | 339 | 226 | 107 | 73 | 19 | 21 |
| file_extract | 332 | 330 | 147 | 174 | 116 | 22 | 23 |
| schedule_update | 322 | 323 | 51 | 260 | 141 | 16 | 17 |
| write_document | 302 | 300 | 195 | 96 | 56 | 19 | 21 |
| code_explore | 299 | 297 | 163 | 125 | 59 | 21 | 22 |
| media_download | 282 | 284 | 142 | 129 | 73 | 17 | 18 |
| web_read | 239 | 239 | 134 | 94 | 54 | 16 | 17 |
| run_applescript | 228 | 236 | 113 | 103 | 52 | 28 | 28 |
| register_skill | 218 | 222 | 36 | 171 | 107 | 15 | 15 |
| cloud_consult | 215 | 221 | 108 | 96 | 56 | 23 | 23 |
| math_research | 197 | 200 | 128 | 58 | 34 | 19 | 21 |
| rag_get_context | 184 | 183 | 67 | 104 | 56 | 20 | 19 |
| calendar_add | 175 | 175 | 50 | 114 | 60 | 16 | 16 |
| deck_init | 166 | 166 | 53 | 102 | 47 | 22 | 21 |
| send_email | 161 | 162 | 75 | 75 | 27 | 24 | 22 |
| reminder_add | 148 | 148 | 46 | 91 | 51 | 17 | 18 |
| get_location | 135 | 143 | 116 | 8 | 0 | 20 | 20 |
| read_ui_tree | 135 | 138 | 81 | 41 | 23 | 29 | 28 |
| set_ui_element_value | 132 | 127 | 50 | 67 | 31 | 21 | 20 |
| deck_critique | 126 | 136 | 106 | 8 | 0 | 22 | 21 |
| press_keys | 124 | 123 | 60 | 53 | 29 | 18 | 17 |
| move_file | 117 | 121 | 43 | 63 | 27 | 16 | 17 |
| copy_file | 115 | 117 | 41 | 63 | 27 | 15 | 15 |
| open_path | 115 | 112 | 60 | 44 | 20 | 20 | 21 |
| calendar_list | 105 | 109 | 28 | 66 | 40 | 15 | 15 |
| notify_user | 102 | 108 | 33 | 58 | 26 | 18 | 19 |
| deck_export_pptx | 98 | 108 | 76 | 8 | 0 | 21 | 23 |
| get_current_time | 98 | 104 | 77 | 8 | 0 | 21 | 21 |
| schedule_delete | 95 | 95 | 42 | 42 | 14 | 14 | 15 |
| type_text | 95 | 96 | 46 | 38 | 14 | 17 | 18 |
| click_ui_element | 94 | 92 | 37 | 44 | 20 | 18 | 18 |
| publish_page | 87 | 91 | 40 | 36 | 12 | 22 | 23 |
| clipboard_write | 82 | 85 | 33 | 38 | 14 | 18 | 18 |
| unpublish_page | 79 | 80 | 31 | 36 | 12 | 23 | 24 |
| trash_file | 78 | 82 | 29 | 38 | 14 | 20 | 19 |
| deck_export_pdf | 68 | 77 | 47 | 8 | 0 | 17 | 17 |
| deck_remove_slide | 66 | 67 | 14 | 39 | 15 | 18 | 18 |
| deck_status | 57 | 63 | 38 | 8 | 0 | 17 | 17 |
| list_applications | 56 | 66 | 37 | 8 | 0 | 23 | 23 |
| schedule_list | 56 | 64 | 37 | 8 | 0 | 15 | 15 |
| system_status | 55 | 65 | 36 | 8 | 0 | 21 | 21 |
| clipboard_read | 54 | 64 | 35 | 8 | 0 | 20 | 21 |

## 工具逐件全表（59 件，按名）

| 工具 | core | 级 | g4 | q35 | g4 desc | q35 desc | g4 params | q35 params | g4 参数说明 | q35 参数说明 | summary 字符 | g4 目录行 | q35 目录行 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| calendar_add |  | B | 175 | 175 | 50 | 47 | 114 | 116 | 60 | 57 | 7 | 16 | 16 |
| calendar_list |  | B | 105 | 109 | 28 | 25 | 66 | 72 | 40 | 37 | 6 | 15 | 15 |
| click_ui_element |  | B | 94 | 92 | 37 | 35 | 44 | 44 | 20 | 16 | 9 | 18 | 18 |
| clipboard_read |  | B | 54 | 64 | 35 | 35 | 8 | 17 | 0 | 0 | 13 | 20 | 21 |
| clipboard_write |  | B | 82 | 85 | 33 | 32 | 38 | 41 | 14 | 13 | 8 | 18 | 18 |
| cloud_consult |  | B | 215 | 221 | 108 | 108 | 96 | 100 | 56 | 54 | 16 | 23 | 23 |
| code_explore |  | B | 299 | 297 | 163 | 158 | 125 | 126 | 59 | 58 | 16 | 21 | 22 |
| complete_step | meta | A | 178 | 171 | 93 | 91 | 74 | 68 | 50 | 46 | 70 | 27 | 28 |
| copy_file |  | B | 115 | 117 | 41 | 40 | 63 | 65 | 27 | 25 | 8 | 15 | 15 |
| deck_critique |  | B | 126 | 136 | 106 | 106 | 8 | 17 | 0 | 0 | 13 | 22 | 21 |
| deck_export_pdf |  | B | 68 | 77 | 47 | 47 | 8 | 17 | 0 | 0 | 9 | 17 | 17 |
| deck_export_pptx |  | B | 98 | 108 | 76 | 76 | 8 | 17 | 0 | 0 | 13 | 21 | 23 |
| deck_init |  | B | 166 | 166 | 53 | 50 | 102 | 104 | 47 | 45 | 14 | 22 | 21 |
| deck_remove_slide |  | B | 66 | 67 | 14 | 13 | 39 | 41 | 15 | 13 | 8 | 18 | 18 |
| deck_set_slide |  | B | 879 | 928 | 147 | 147 | 719 | 768 | 242 | 238 | 16 | 24 | 23 |
| deck_status |  | B | 57 | 63 | 38 | 34 | 8 | 17 | 0 | 0 | 9 | 17 | 17 |
| edit_file | core | A | 276 | 270 | 139 | 135 | 126 | 123 | 76 | 71 | 15 | 19 | 20 |
| excel_research |  | B | 344 | 339 | 226 | 217 | 107 | 109 | 73 | 71 | 17 | 19 | 21 |
| file_extract |  | B | 332 | 330 | 147 | 140 | 174 | 178 | 116 | 113 | 23 | 22 | 23 |
| find_files | core | A | 172 | 172 | 48 | 47 | 113 | 113 | 70 | 66 | 12 | 18 | 19 |
| get_current_time |  | B | 98 | 104 | 77 | 74 | 8 | 17 | 0 | 0 | 12 | 21 | 21 |
| get_location |  | B | 135 | 143 | 116 | 114 | 8 | 17 | 0 | 0 | 15 | 20 | 20 |
| list_applications |  | B | 56 | 66 | 37 | 36 | 8 | 17 | 0 | 0 | 18 | 23 | 23 |
| list_dir | core | A | 137 | 137 | 54 | 52 | 72 | 73 | 37 | 35 | 7 | 15 | 15 |
| math_research |  | B | 197 | 200 | 128 | 127 | 58 | 60 | 34 | 32 | 12 | 19 | 21 |
| media_download |  | B | 282 | 284 | 142 | 141 | 129 | 131 | 73 | 71 | 10 | 17 | 18 |
| memory_write | core | A | 520 | 522 | 246 | 251 | 263 | 259 | 183 | 178 | 15 | 21 | 20 |
| move_file |  | B | 117 | 121 | 43 | 43 | 63 | 66 | 27 | 26 | 8 | 16 | 17 |
| notify_user |  | B | 102 | 108 | 33 | 33 | 58 | 63 | 26 | 26 | 12 | 18 | 19 |
| open_path |  | B | 115 | 112 | 60 | 54 | 44 | 46 | 20 | 18 | 16 | 20 | 21 |
| press_keys |  | B | 124 | 123 | 60 | 56 | 53 | 55 | 29 | 27 | 10 | 18 | 17 |
| publish_page |  | B | 87 | 91 | 40 | 40 | 36 | 39 | 12 | 11 | 18 | 22 | 23 |
| rag_get_context |  | B | 184 | 183 | 67 | 64 | 104 | 106 | 56 | 55 | 13 | 20 | 19 |
| rag_search | core | A | 361 | 349 | 123 | 118 | 227 | 219 | 162 | 153 | 15 | 20 | 20 |
| read_ui_tree |  | B | 135 | 138 | 81 | 77 | 41 | 48 | 23 | 22 | 22 | 29 | 28 |
| register_api_tool |  | B | 474 | 464 | 77 | 72 | 384 | 379 | 257 | 251 | 14 | 17 | 18 |
| register_skill |  | B | 218 | 222 | 36 | 35 | 171 | 175 | 107 | 104 | 6 | 15 | 15 |
| remember | meta | A | 205 | 202 | 151 | 149 | 45 | 42 | 21 | 20 | 80 | 27 | 29 |
| reminder_add |  | B | 148 | 148 | 46 | 42 | 91 | 94 | 51 | 48 | 9 | 17 | 18 |
| render_chart |  | B | 502 | 509 | 214 | 215 | 277 | 282 | 114 | 106 | 16 | 26 | 26 |
| run_applescript |  | B | 228 | 236 | 113 | 111 | 103 | 111 | 52 | 53 | 35 | 28 | 28 |
| run_math | core | A | 387 | 383 | 296 | 289 | 80 | 82 | 48 | 45 | 14 | 18 | 19 |
| run_shell_command | core | A | 459 | 454 | 334 | 325 | 112 | 116 | 72 | 70 | 21 | 23 | 23 |
| schedule_create |  | B | 413 | 422 | 87 | 86 | 315 | 324 | 209 | 210 | 21 | 25 | 25 |
| schedule_delete |  | B | 95 | 95 | 42 | 40 | 42 | 43 | 14 | 13 | 6 | 14 | 15 |
| schedule_list |  | B | 56 | 64 | 37 | 35 | 8 | 17 | 0 | 0 | 6 | 15 | 15 |
| schedule_update |  | B | 322 | 323 | 51 | 47 | 260 | 264 | 141 | 135 | 9 | 16 | 17 |
| send_email |  | B | 161 | 162 | 75 | 72 | 75 | 78 | 27 | 26 | 20 | 24 | 22 |
| set_ui_element_value |  | B | 132 | 127 | 50 | 46 | 67 | 67 | 31 | 27 | 10 | 21 | 20 |
| skill_invoke | core | A | 325 | 314 | 271 | 256 | 43 | 47 | 19 | 18 | 12 | 21 | 20 |
| system_status |  | B | 55 | 65 | 36 | 36 | 8 | 17 | 0 | 0 | 14 | 21 | 21 |
| trash_file |  | B | 78 | 82 | 29 | 29 | 38 | 41 | 14 | 13 | 11 | 20 | 19 |
| type_text |  | B | 95 | 96 | 46 | 43 | 38 | 41 | 14 | 13 | 9 | 17 | 18 |
| unpublish_page |  | B | 79 | 80 | 31 | 29 | 36 | 38 | 12 | 10 | 17 | 23 | 24 |
| update_plan | meta | A | 315 | 307 | 89 | 85 | 215 | 210 | 110 | 103 | 42 | 21 | 21 |
| web_read |  | B | 239 | 239 | 134 | 129 | 94 | 98 | 54 | 51 | 9 | 16 | 17 |
| web_research |  | B | 376 | 363 | 309 | 292 | 56 | 58 | 32 | 30 | 19 | 23 | 25 |
| write_document |  | B | 302 | 300 | 195 | 193 | 96 | 96 | 56 | 53 | 18 | 19 | 21 |
| write_file | core | A | 205 | 208 | 79 | 79 | 115 | 117 | 83 | 80 | 11 | 18 | 17 |

## 系统提示词逐段

| 段 | 字符 | g4 | q35 | %A g4 |
|---|---|---|---|---|
| 01 [intro] You are an autonomous agent running on the user's Mac. You c | 270 | 61 | 59 | 0.98 |
| 02 [Core behavior] Core behavior: | 14 | 3 | 3 | 0.05 |
| 03 [Core behavior] - Find things out yourself before asking the user. When the  | 380 | 86 | 86 | 1.39 |
| 04 [Core behavior] - Only ask the user when you are truly blocked: the missing  | 309 | 53 | 53 | 0.85 |
| 05 [Core behavior] - When the user mentions something on the system (a file, pr | 129 | 29 | 29 | 0.47 |
| 06 [Core behavior] - Goal ambiguity is different from missing facts: when the d | 855 | 187 | 183 | 3.02 |
| 07 [Core behavior] - Long-term memory: earlier conversation may have been folde | 291 | 58 | 55 | 0.94 |
| 08 [Core behavior] - Check memory BEFORE asking. When you are about to ask the  | 527 | 118 | 114 | 1.90 |
| 09 [Task execution] Task execution: | 15 | 3 | 3 | 0.05 |
| 10 [Task execution] - For tasks that need multiple steps and multiple tool calls | 560 | 118 | 113 | 1.90 |
| 11 [Task execution] - Tool preference for desktop tasks: when a dedicated tool e | 382 | 94 | 88 | 1.52 |
| 12 [Task execution] - For sensitive or side-effectful operations (deleting data, | 278 | 53 | 52 | 0.85 |
| 13 [Task execution] - Math: never compute non-trivial math in your head. One qui | 555 | 115 | 110 | 1.86 |
| 14 [Task execution] - Charts: when the user would benefit from seeing data as a  | 174 | 35 | 35 | 0.56 |
| 15 [Task execution] - Presentations: to make slides / a PPT, use the deck tools  | 589 | 132 | 126 | 2.13 |
| 16 [Code fixes & debugging] Code fixes & debugging: | 23 | 5 | 5 | 0.08 |
| 17 [Code fixes & debugging] - When the user asks you to fix or change code, APPLY the ch | 268 | 65 | 63 | 1.05 |
| 18 [Code fixes & debugging] - Before editing, make sure your fix matches the actual symp | 305 | 63 | 63 | 1.02 |
| 19 [Code fixes & debugging] - After editing, verify the EFFECT, not the bytes: a success | 342 | 77 | 74 | 1.24 |
| 20 [Style] Style: | 6 | 2 | 2 | 0.03 |
| 21 [Style] - Be accurate; say so when you are speculating. Be as concis | 80 | 18 | 19 | 0.29 |
| 22 [Style] - Always respond in the same language as the user's most rec | 200 | 40 | 39 | 0.65 |

## 剧本

| 部分 | 剧本 | 级 | 字符 | g4 | q35 | 备注 |
|---|---|---|---|---|---|---|
| skill_desc | briefing（skills/briefing.md） | A | 42 | 27 | 24 | 已含在 skill_invoke 声明内，不另计 |
| skill_body | briefing（skills/briefing.md） | C | 1732 | 442 | 431 | 经 skill_invoke 返回 1790 字符；未超 4000 |
| skill_desc | chart-report（skills/chart-report.md） | A | 47 | 28 | 25 | 已含在 skill_invoke 声明内，不另计 |
| skill_body | chart-report（skills/chart-report.md） | C | 2098 | 511 | 505 | 经 skill_invoke 返回 2160 字符；未超 4000 |
| skill_desc | deck（skills/deck.md） | A | 36 | 23 | 22 | 已含在 skill_invoke 声明内，不另计 |
| skill_body | deck（skills/deck.md） | C | 1959 | 516 | 505 | 经 skill_invoke 返回 2013 字符；未超 4000 |
| skill_desc | ingest（skills/ingest.md） | A | 41 | 28 | 24 | 已含在 skill_invoke 声明内，不另计 |
| skill_body | ingest（skills/ingest.md） | C | 1864 | 443 | 435 | 经 skill_invoke 返回 1920 字符；未超 4000 |
| skill_desc | research（skills/research.md） | A | 43 | 24 | 22 | 已含在 skill_invoke 声明内，不另计 |
| skill_body | research（skills/research.md） | C | 1901 | 482 | 482 | 经 skill_invoke 返回 1959 字符；未超 4000 |
| skill_desc | page（docs/plans/demo-20261111/page.md） | A(装了才有) | 92 | 55 | 51 | 数据目录装了才进 skill_invoke 索引；增量见下一行 |
| skill_body | page（docs/plans/demo-20261111/page.md） | C | 7533 | 2784 | 2706 | 经 skill_invoke 返回 7587 字符；超过 observation_max_chars 4000，会被截断 |
| skill_desc | page：装入后 skill_invoke 声明增量 | A(装了才有) | 94 | 56 | 52 | skill_invoke 是 core，装了即每轮多这些 |

## 工具结果固定套话（C 级）

| 套话 | 字符 | g4 | q35 | 备注 |
|---|---|---|---|---|
| 截断中缝：未落盘 | 206 | 63 | 62 | 数字为合成载荷；落盘路径为合成样例（真实路径长度随数据根而变） |
| 截断中缝：已落盘、多行（含 file_extract 句柄） | 459 | 165 | 156 | 数字为合成载荷；落盘路径为合成样例（真实路径长度随数据根而变） |
| 截断中缝：已落盘、单行 | 407 | 136 | 131 | 数字为合成载荷；落盘路径为合成样例（真实路径长度随数据根而变） |
| skill_invoke 结果前缀 | 58 | 15 | 15 | 每次 skill_invoke 成功都带 |
| 实参预检尾句 PRECHECK_FULL_MODE_HINT | 48 | 12 | 11 | 常量字符串 |
| 强制作答尾注 FORCED_ANSWER_NOTE | 334 | 72 | 70 | 常量字符串 |
| 强制作答失败尾注 FORCED_ANSWER_FAILURE_NOTE | 112 | 27 | 25 | 常量字符串 |
| 检索未完成尾注 REPAIR_NOTE | 370 | 74 | 71 | 常量字符串 |
| 任务块撤销 TASK_BLOCK_RETRACT_NOTE | 78 | 17 | 16 | 常量字符串 |
| 滚动摘要块表头 SUMMARY_BLOCK_HEADER | 118 | 25 | 24 | 常量字符串 |
| 工具超时回执（orchestrator 内联 f-string，样例值） | 165 | 40 | 38 | 按源码拼出，非导入 |

## 顺带观察：在 ≥2 件工具的 description（含参数说明）里逐字重复的句子（≥30 字符）

- ×3（10 g4 tok/次）「Requires the deck to have at least one slide.」— deck_critique, deck_export_pdf, deck_export_pptx
- ×2（13 g4 tok/次）「One-line rationale shown to the user in the pending queue.」— register_api_tool, register_skill
- ×2（21 g4 tok/次）「daily/weekly: "HH:MM"; once: "YYYY-MM-DD HH:MM".」— schedule_create, schedule_update
- ×2（15 g4 tok/次）「Times are the user's local time, 24h format.」— schedule_create, schedule_update
- ×2（15 g4 tok/次）「The element's [n] index from read_ui_tree.」— click_ui_element, set_ui_element_value
- ×2（9 g4 tok/次）「Target task id (from schedule_list).」— schedule_delete, schedule_update
- ×2（8 g4 tok/次）「interval only: run every N minutes.」— schedule_create, schedule_update
- ×2（6 g4 tok/次）「Never overwrites existing files.」— copy_file, move_file

口径说明：description / params 两列是差分值（完整声明 − 去掉该部分后的声明），二者与骨架之和 = 完整声明；「参数说明」= 只去掉参数 schema 内各 description 的差分。环境静态事实、落盘路径为合成样例。
