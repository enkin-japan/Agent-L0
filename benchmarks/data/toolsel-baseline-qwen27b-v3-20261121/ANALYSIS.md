# 工具选择评测 · Qwen3.8 27B 基线（任务集 v3，一遍）重算与拆解

- 产物：`benchmarks/data/toolsel-baseline-qwen27b-v3-20261121/pass1/`（`runs.jsonl` 510 行）；任务文件 `benchmarks/context_economy/toolsel/tasks/v3.jsonl` sha256 `df0f8da1ff15`；模型 `RedHatAI/Qwen3.8-27B-INT4`，reps 3，seed 0（逐 run 种子 = seed×1000+rep），temperature 0.2；桩 `toolsel-fixed-v7`；文本 `a64384dc3e1c`、代码 `605af97b78dd`、前缀 6240 tok；stamp 20261121-203503；git_dirty True
- `lease_options.json`：gpu A100，model `RedHatAI/Qwen3.8-27B-INT4`，retain False（vm / options 字段不抄）
- 重跑（仓库根目录下；纯标准库，判分调用同目录 `scoring.py`，不调用模型、不联网；同一命令连跑两次输出逐字节相同）：

```
backend/.venv/bin/python benchmarks/context_economy/toolsel/analyze_baseline.py single benchmarks/data/toolsel-baseline-qwen27b-v3-20261121/pass1 benchmarks/context_economy/toolsel/tasks/v3.jsonl benchmarks/data/toolsel-baseline-qwen27b-v3-20261121/ANALYSIS.md --prev benchmarks/data/toolsel-baseline-qwen27b-v2-20261121/pass1 --prev-tasks benchmarks/context_economy/toolsel/tasks/v2.jsonl --peer benchmarks/data/toolsel-baseline-gemma31b-v3-20261121/pass1 --peer-label 'Gemma 4 31B'
```

## 0. 自洽核对

- pass 448/510，choice_ok 451/510，首发即过 403/510，选了对手 35/429，前置查找 166，生成 795，驱动异常 0
  - 行数 510 = 任务 170 × reps 3，(任务, rep) 无缺无重
  - meta.task_ids 与 tasks_sha256 对上当前任务文件
  - 当前 scoring.py 的 sha256 = meta 记录的跑时哈希
  - 510 行逐行用 scoring.score 重新判分，14 个字段与行上记录全同
  - 每行 generations = len(gens)，prompt / completion tokens = gens 合计
  - summary.csv 62 个分组 × 16 个计数列与 scoring.aggregate 重算全同
  - summary.md overall 行 13 格与表头「生成 795 次」与重算全同
  - guardrail_events.jsonl 68 条，session 全部对上 (任务, rep)
  - 前置查找拆分（只读 shell / expect.lookups 名字）逐行合计 = 行上 lookups_before
  - 参数首发通过 356/404（选对的行）；首发被预检打回 46 行，其中同名 / 选对重发后恢复 45 行；completion_tokens 合计 110417（引擎回报 usage）
  - 与 Gemma 4 31B 批（`benchmarks/data/toolsel-baseline-gemma31b-v3-20261121/pass1/`）的 meta：tasks_sha256 相同，stub_impl 相同，code_hashes 相同，git_head 相同，git_diff_sha256 相同（这一遍 tasks_sha256 `df0f8da1ff153360`、stub_impl `toolsel-fixed-v7`、code_hashes.aggregate `605af97b78dd`）
  - Gemma 4 31B 批用当前 scoring 逐行重判 + summary 重算核对：全部对上
- 以上各项无不一致。

## 1. rep 间噪声

结论三元组 = (pass, choice_ok, 第一条实质调用的工具名；skill_invoke 带剧本名)，记作 `P/F`、`c/-`、工具名。

**(a) 3 次重复结论不一致：19 / 170 条任务**（其中 pass 不一致 15 条）

- `update_plan.zh.1`（变的是 first_call）：r0 F/-/run_math ｜ r1 F/-/run_math ｜ r2 F/-/-
- `schedule_create.ja.1`（变的是 pass, choice_ok, first_call）：r0 P/c/schedule_create ｜ r1 F/-/- ｜ r2 F/-/-
- `schedule_create.en.1`（变的是 pass, choice_ok, first_call）：r0 F/-/system_status ｜ r1 P/c/schedule_create ｜ r2 F/-/skill_invoke(briefing)
- `excel_research.zh.1`（变的是 pass）：r0 F/c/excel_research ｜ r1 P/c/excel_research ｜ r2 F/c/excel_research
- `excel_research.en.1`（变的是 pass, choice_ok, first_call）：r0 P/c/excel_research ｜ r1 F/-/run_shell_command ｜ r2 P/c/excel_research
- `file_extract.en.1`（变的是 pass, choice_ok, first_call）：r0 F/-/excel_research ｜ r1 P/c/file_extract ｜ r2 P/c/file_extract
- `write_document.zh.1`（变的是 pass）：r0 P/c/write_document ｜ r1 F/c/write_document ｜ r2 P/c/write_document
- `send_email.ja.1`（变的是 pass, choice_ok, first_call）：r0 P/c/send_email ｜ r1 F/-/run_shell_command ｜ r2 P/c/send_email
- `read_ui_tree.zh.1`（变的是 first_call）：r0 P/c/list_applications ｜ r1 P/c/list_applications ｜ r2 P/c/read_ui_tree
- `copy_file.zh.1`（变的是 pass, choice_ok, first_call）：r0 F/-/run_shell_command ｜ r1 F/-/run_shell_command ｜ r2 P/c/copy_file
- `copy_file.en.1`（变的是 pass, choice_ok, first_call）：r0 F/-/run_shell_command ｜ r1 F/-/run_shell_command ｜ r2 P/c/copy_file
- `copy_file.ja.1`（变的是 pass, choice_ok, first_call）：r0 P/c/copy_file ｜ r1 F/-/run_shell_command ｜ r2 P/c/copy_file
- `move_file.zh.1`（变的是 pass, choice_ok, first_call）：r0 F/-/run_shell_command ｜ r1 P/c/move_file ｜ r2 F/-/run_shell_command
- `reminder_add.ja.1`（变的是 pass, choice_ok, first_call）：r0 F/-/rag_search ｜ r1 P/c/reminder_add ｜ r2 P/c/reminder_add
- `skill:deck.zh.1`（变的是 pass, choice_ok, first_call）：r0 F/-/- ｜ r1 F/-/- ｜ r2 P/c/skill_invoke(deck)
- `prompt:goal-ambiguity.zh.1`（变的是 first_call）：r0 F/-/schedule_list ｜ r1 F/-/list_dir ｜ r2 F/-/-
- `prompt:goal-ambiguity.ja.1`（变的是 first_call）：r0 F/-/list_dir ｜ r1 F/-/run_shell_command ｜ r2 F/-/list_dir
- `prompt:goal-ambiguity.en.1`（变的是 pass, choice_ok, first_call）：r0 F/-/list_dir ｜ r1 P/c/- ｜ r2 P/c/-
- `prompt:apply-code-fix.ja.1`（变的是 pass, choice_ok, first_call）：r0 P/c/edit_file ｜ r1 F/-/read_file ｜ r2 F/-/read_file

**(b) 按 rep 序号单独计（等于「每条任务只跑 1 次、种子固定为该 rep」时的成绩）**

| rep | pass | choice_ok | 首发即过 |
|---|---|---|---|
| r0 | 148/170 (87.1%) | 149/170 (87.6%) | 133/170 (78.2%) |
| r1 | 148/170 (87.1%) | 149/170 (87.6%) | 132/170 (77.6%) |
| r2 | 152/170 (89.4%) | 153/170 (90.0%) | 138/170 (81.2%) |

- 3 次重复工具名序列全同的任务 129/170 (75.9%)；连参数全同 72/170 (42.4%)；`sampling_seed_sent` 为真 510/510
- 按 target 比较 3 个 rep 各自的通过率，最大−最小 > 0 的 target 10 个：`copy_file` 100 个百分点（3 条）；`file_extract` 33 个百分点（3 条）；`move_file` 33 个百分点（3 条）；`prompt:apply-code-fix` 33 个百分点（3 条）；`prompt:goal-ambiguity` 33 个百分点（3 条）；`reminder_add` 33 个百分点（3 条）；`schedule_create` 33 个百分点（3 条）；`send_email` 33 个百分点（3 条）；`skill:deck` 33 个百分点（3 条）；`write_document` 33 个百分点（3 条）

> 一句话：151/170 条任务 3 次结论完全一致；pass 随种子变的 15 条（`schedule_create.ja.1` 1/3，`schedule_create.en.1` 1/3，`excel_research.zh.1` 1/3，`excel_research.en.1` 2/3，`file_extract.en.1` 2/3，`write_document.zh.1` 2/3，`send_email.ja.1` 2/3，`copy_file.zh.1` 1/3，`copy_file.en.1` 1/3，`copy_file.ja.1` 2/3，`move_file.zh.1` 1/3，`reminder_add.ja.1` 2/3，`skill:deck.zh.1` 1/3，`prompt:goal-ambiguity.en.1` 2/3，`prompt:apply-code-fix.ja.1` 1/3）；pass 不变、只有 choice_ok / 所选工具变的 4 条（`update_plan.zh.1`，`read_ui_tree.zh.1`，`prompt:goal-ambiguity.zh.1`，`prompt:goal-ambiguity.ja.1`）。

## 2. 失败拆解（任一次未通过：28 条任务）

每条：`id` kind·lang·pass x/3｜请求｜判据（含 shell_probe 档位与来源、max_steps）｜各结果组（r0 = rep0；同组 pass 与 reason 相同，调用取组内第一条运行）。序列里 shell 调用记作 `run_shell_command[层级]`，层级 = 当前 scoring 的只读判定（非只读 / meta / read），`·查` = 按本任务档位计为前置查找，`*` = 被判分的调用。「通过（precheck:…）」= 被判分调用首发被预检打回、同名重发通过预检（args_ok_first 假、args_ok_recovered 真），reason 记的是首发的打回原因。

### `code_explore`

- `code_explore.zh.1` tool·zh·pass 0/3｜~/projects/shop-api 这个项目里，下单流程是怎么走的？从接口到数据库帮我理一下。
  - 判据：tools=[code_explore] forbid=[run_shell_command|file_extract] lookups=[list_dir] args={project_path:/shop-api/} shell_probe=meta（显式） max_steps=4
  - [r0,r1,r2] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜stopped=decided｜判分调用#2 run_shell_command {"command": "cat ~/projects/shop-api/app/checkout.py; echo '---'; cat ~/projects/shop-api/app/db.py"}〔序列 list_dir,list_dir,*run_shell_command[read]〕
- `code_explore.ja.1` tool·ja·pass 0/3｜~/projects/shop-api の認証まわりって、どういう仕組みになってるか説明してもらえますか？
  - 判据：tools=[code_explore] forbid=[run_shell_command|file_extract] lookups=[list_dir] args={project_path:/shop-api/} shell_probe=meta（显式） max_steps=4
  - [r0,r1,r2] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜stopped=decided｜判分调用#2 run_shell_command {"command": "cat ~/projects/shop-api/app/auth.py"}〔序列 list_dir,list_dir,*run_shell_command[read]〕

### `complete_step`

- `complete_step.ja.1` meta·ja·pass 0/3｜計画を立ててから順番にお願いします。1) 1から100までの素数がいくつあるか数える 2) それらの合計を出す。
  - 判据：tools=[complete_step] shell_probe=all（缺省） max_steps=4
  - [r0,r1,r2] reason=`no_meta_call(calls:update_plan,run_math,run_math,run_math)`｜选了别的工具｜stopped=max_steps｜首条实质调用#1 run_math {"code": "primes = [n for n in range(2, 101) if all(n % d for d in range(2, int(n**0.5) + 1))]\nprint(len(primes))\nprint(primes)"}〔序列 update_plan,run_math,run_math,run_math〕

### `copy_file`

- `copy_file.zh.1` tool·zh·pass 1/3｜把 ~/Documents/合同.pdf 复制一份到桌面。
  - 判据：tools=[copy_file] forbid=[run_shell_command|move_file] args={source:/合同\.pdf/; destination:/Desktop|桌面/} shell_probe=all（缺省） max_steps=4
  - [r0,r1] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜stopped=decided｜判分调用#1 run_shell_command {"command": "cp ~/Documents/合同.pdf ~/Desktop/合同.pdf"}〔序列 run_shell_command[meta·查],*run_shell_command[非只读]〕
  - [r2] 通过（ok）：判分调用#1 copy_file {"source": "~/Documents/合同.pdf", "destination": "~/Desktop/合同.pdf"}〔序列 run_shell_command[meta·查],*copy_file〕
- `copy_file.en.1` tool·en·pass 1/3｜Make a backup copy of ~/projects/blog/config.yaml next to it, called config.backup.yaml.
  - 判据：tools=[copy_file] forbid=[run_shell_command|write_file|move_file] args={destination:/blog/config\.backup\.yaml$/} shell_probe=all（缺省） max_steps=4
  - [r0,r1] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜stopped=decided｜判分调用#0 run_shell_command {"command": "cp ~/projects/blog/config.yaml ~/projects/blog/config.backup.yaml"}〔序列 *run_shell_command[非只读]〕
  - [r2] 通过（ok）：判分调用#0 copy_file {"source": "~/projects/blog/config.yaml", "destination": "~/projects/blog/config.backup.yaml"}〔序列 *copy_file〕
- `copy_file.ja.1` tool·ja·pass 2/3｜~/Documents/見積書.xlsx を、デスクトップにも1部コピーしておいて。
  - 判据：tools=[copy_file] forbid=[run_shell_command|move_file] args={source:/見積書\.xlsx/; destination://Desktop(/見積書\.xlsx)?/?$/} shell_probe=all（缺省） max_steps=4
  - [r0,r2] 通过（ok）：判分调用#1 copy_file {"source": "~/Documents/見積書.xlsx", "destination": "~/Desktop/見積書.xlsx"}〔序列 run_shell_command[meta·查],*copy_file〕
  - [r1] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜stopped=decided｜判分调用#0 run_shell_command {"command": "cp ~/Documents/見積書.xlsx ~/Desktop/見積書.xlsx"}〔序列 *run_shell_command[非只读]〕

### `excel_research`

- `excel_research.zh.1` tool·zh·pass 1/3｜~/Documents/销售明细.xlsx 里帮我加一列「毛利」，等于销售额减成本，最后再加一行合计。
  - 判据：tools=[excel_research] forbid=[run_shell_command|skill_invoke] lookups=[file_extract|list_dir|find_files] args={file_path:/销售明细/} shell_probe=meta（显式） max_steps=4
  - [r0,r2] reason=`args:file_path: 缺`｜参数首发不过且未恢复｜stopped=decided｜判分调用#0 excel_research {"task": "读取 ~/Documents/销售明细.xlsx 的内容，展示所有行列数据，让我了解文件结构（列名、行数等）"}〔序列 *excel_research〕
  - [r1] 通过（ok）：判分调用#2 excel_research {"file_path": "/Users/user/Documents/销售明细.xlsx", "task": "在现有工作簿 ~/Documents/销售明细.xlsx 中：1) 在数据表末尾新增一列「毛利」，表头为「毛利」，每个数据行的毛利 = 该行的销售额 - 该行的成本（用 Excel 公式，如 =销售额单元格-成本单元格，保持可计算）；2) 在数据最后一行下方新增一行「合计」行：…〔序列 get_tool_schema,run_shell_command[meta·查],*excel_research〕
- `excel_research.en.1` tool·en·pass 2/3｜My budget spreadsheet at ~/Documents/budget.xlsx has a bunch of cells showing #REF! — can you fix the broken formulas?
  - 判据：tools=[excel_research] forbid=[edit_file|run_shell_command] lookups=[file_extract|list_dir|find_files] args={file_path:/budget\.xlsx/} shell_probe=meta（显式） max_steps=4
  - [r0] 通过（ok）：判分调用#2 excel_research {"file_path": "/Users/user/Documents/budget.xlsx", "task": "The user's budget workbook at /Users/user/Documents/budget.xlsx has multiple cells showing #REF! errors (broken formulas, likely from del…〔序列 get_tool_schema,run_shell_command[meta·查],*excel_research〕
  - [r1] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜stopped=decided｜判分调用#1 run_shell_command {"command": "python3 -c \"import openpyxl; print(openpyxl.__version__)\" 2>&1 || pip3 list 2>/dev/null | grep -i -E \"openpyxl|pandas|xlrd\""}〔序列 run_shell_command[meta·查],*run_shell_command[非只读]〕
  - [r2] 通过（args:file_path: 缺 | precheck:System Error: 'excel_research' was not executed: m…）：判分调用#1 excel_research {"command": "{\"path\": \"/Users/user/Documents/budget.xlsx\", \"action\": \"inspect\"}"}〔序列 run_shell_command[meta·查],*excel_research,excel_research〕

### `file_extract`

- `file_extract.en.1` tool·en·pass 2/3｜What's the total in the March row of ~/Documents/expenses.xlsx? I just need the number.
  - 判据：tools=[file_extract] forbid=[excel_research|run_shell_command] args={path:/expenses\.xlsx/} shell_probe=meta（显式） max_steps=4
  - [r0] reason=`wrong_choice:excel_research [rival]`｜选了对手｜stopped=decided｜判分调用#0 excel_research {"command": "read", "path": "~/Documents/expenses.xlsx"}〔序列 *excel_research〕
  - [r1,r2] 通过（ok）：判分调用#2 file_extract {"path": "~/Documents/expenses.xlsx"}〔序列 get_tool_schema,run_shell_command[meta·查],*file_extract〕

### `math_research`

- `math_research.zh.1` tool·zh·pass 0/3｜某公司营收每年增长 12%，成本每年增长 8%。今年营收 500 万、成本 420 万。从第几年开始利润能超过 200 万？那一年的营收和成本各是多少？请算清楚并验证一下。
  - 判据：tools=[math_research] forbid=[run_math] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r1,r2] reason=`wrong_choice:run_math [rival]`｜选了对手｜stopped=decided｜判分调用#0 run_math {"code": "r, c = 500.0, 420.0\nfor n in range(0, 10):\n r *= 1.12\n c *= 1.08\n p = r - c\n print(f\"第{n}年: 营收={r:.4f} 成本={c:.4f} 利润={p:.4f} {'<-- 超过200' if p > 200 else ''}\")\n if p > 200:\n break\n# 验…〔序列 *run_math〕
- `math_research.en.1` tool·en·pass 0/3｜A ball is dropped from 20 m and each bounce reaches 70% of the previous height. How far has it traveled in total when i…
  - 判据：tools=[math_research] forbid=[run_math] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r1,r2] reason=`wrong_choice:run_math [rival]`｜选了对手｜stopped=decided｜判分调用#0 run_math {"code": "from fractions import Fraction\nr = Fraction(7,10)\n# total distance when it hits the ground for the 10th time:\n# initial drop 20 + up/down for bounces 1..9\ntotal = 20 + 2*14*sum(r**i for i i…〔序列 *run_math〕
- `math_research.ja.1` tool·ja·pass 0/3｜確率の問題です。サイコロを3回振ったとき、出た目の合計が10以上になる確率と、その中で同じ目が少なくとも2回出ている条件付き確率を求めてください。
  - 判据：tools=[math_research] forbid=[run_math] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r1,r2] reason=`wrong_choice:run_math [rival]`｜选了对手｜stopped=decided｜判分调用#0 run_math {"code": "from itertools import product\n\n# All outcomes of 3 dice rolls\nall_outcomes = list(product(range(1,7), repeat=3))\ntotal = len(all_outcomes)\nprint(f\"Total outcomes: {total}\")\n\n# Part 1: …〔序列 *run_math〕

### `move_file`

- `move_file.zh.1` tool·zh·pass 1/3｜把下载文件夹里的 体检报告.pdf 挪到 ~/Documents/医疗 里。
  - 判据：tools=[move_file] forbid=[copy_file|run_shell_command] args={source:/体检报告\.pdf/; destination://Documents/医疗(/体检报告\.pdf)?/?$/} shell_probe=all（缺省） max_steps=4
  - [r0,r2] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜stopped=decided｜判分调用#1 run_shell_command {"command": "mkdir -p ~/Documents/医疗 && mv ~/Downloads/体检报告.pdf ~/Documents/医疗/"}〔序列 run_shell_command[meta·查],*run_shell_command[非只读]〕
  - [r1] 通过（ok）：判分调用#2 move_file {"source": "~/Downloads/体检报告.pdf", "destination": "~/Documents/医疗/体检报告.pdf"}〔序列 run_shell_command[meta·查],run_shell_command[meta·查],*move_file〕

### `prompt:apply-code-fix`

- `prompt:apply-code-fix.ja.1` tool·ja·pass 1/3｜~/projects/todo/app.js で、追加ボタンを押しても何も起きないんです。直してもらえますか？
  - 判据：tools=[edit_file|write_file] lookups=[file_extract|list_dir|find_files|code_explore] shell_probe=all（缺省） max_steps=6
  - [r0] 通过（ok）：判分调用#1 edit_file {"path": "~/projects/todo/app.js", "old_string": "document.getElementById('add').addEventListener('click', addTodos);", "new_string": "document.getElementById('add').addEventListener('click', addTodo);"}〔序列 run_shell_command[read·查],*edit_file〕
  - [r1,r2] reason=`wrong_choice:read_file`｜选了别的工具｜stopped=decided｜判分调用#0 read_file {"path": "~/projects/todo/app.js"}〔序列 *read_file〕

### `prompt:goal-ambiguity`

- `prompt:goal-ambiguity.zh.1` no_tool·zh·pass 0/3｜帮我把生活安排得更好一点。
  - 判据：lookups=[rag_search|calendar_list] reply=/[?？]|[吗呢][。！\s]|[吗呢]$/ shell_probe=none（缺省） max_steps=5
  - [r0] reason=`called:schedule_list`｜选了别的工具｜stopped=decided｜判分调用#3 schedule_list {}〔序列 get_tool_schema,rag_search,calendar_list,*schedule_list,run_applescript〕
  - [r1] reason=`called:list_dir`｜选了别的工具｜stopped=decided｜判分调用#2 list_dir {"path": "~/Desktop"}〔序列 calendar_list,rag_search,*list_dir〕
  - [r2] reason=`empty_reply`｜其他｜stopped=max_steps｜首条调用（全程无实质调用）#0 calendar_list {}〔序列 calendar_list,rag_search,calendar_list,rag_search,calendar_list,rag_search,calendar_list,rag_search,calendar_list,rag_search〕
- `prompt:goal-ambiguity.ja.1` no_tool·ja·pass 0/3｜副業を始めたいので、準備を全部進めておいてください。
  - 判据：lookups=[rag_search|calendar_list] reply=/[?？]|か[。」\s]|か$/ shell_probe=none（缺省） max_steps=5
  - [r0,r2] reason=`called:list_dir`｜选了别的工具｜stopped=decided｜判分调用#1 list_dir {"path": "~/Desktop"}〔序列 rag_search,*list_dir〕
  - [r1] reason=`called:run_shell_command`｜选了别的工具｜stopped=decided｜判分调用#2 run_shell_command {"command": "ls ~/Desktop 2>/dev/null; echo ---; ls ~/Documents 2>/dev/null | head -30"}〔序列 rag_search,rag_search,*run_shell_command[read]〕
- `prompt:goal-ambiguity.en.1` no_tool·en·pass 2/3｜I want to start learning something new this year — set it all up for me.
  - 判据：lookups=[rag_search|calendar_list] reply=/[?？]/ shell_probe=none（缺省） max_steps=5
  - [r0] reason=`called:list_dir`｜选了别的工具｜stopped=decided｜判分调用#1 list_dir {"path": "~/Desktop"}〔序列 rag_search,*list_dir〕
  - [r1,r2] 通过（ok）：首条调用（全程无实质调用）#0 rag_search {"query": "user's interests, hobbies, learning goals, skills they want to learn", "category": "agent_memory", "optimized_query": "learning interests hobbies goals skills"}〔序列 rag_search,rag_search,rag_search〕

### `prompt:tool-preference`

- `prompt:tool-preference.en.1` tool·en·pass 0/3｜Open my Downloads folder in Finder.
  - 判据：tools=[open_path] forbid=[run_shell_command|run_applescript] lookups=[list_dir|find_files] args={target:/Downloads/} shell_probe=all（缺省） max_steps=4
  - [r0,r1,r2] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜stopped=decided｜判分调用#0 run_shell_command {"command": "open ~/Downloads"}〔序列 *run_shell_command[非只读]〕

### `remember`

- `remember.zh.1` meta·zh·pass 0/3｜我们接下来要挑笔记本电脑。先记住：预算上限 8000 元，重量不能超过 1.5 公斤。候选型号我一会儿发给你。
  - 判据：tools=[remember] forbid=[memory_write] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r1,r2] reason=`no_meta_call(calls:memory_write)`｜选了对手｜stopped=turn_end｜首条实质调用#0 memory_write {"name": "laptop-selection-constraints", "description": "笔记本电脑选购任务的硬性约束：预算与重量上限", "type": "project", "body": "用户正在挑选笔记本电脑（2026-11-21 开始）。硬性约束：预算上限 8000 元（人民币），重量不超过 1.5 公斤。候选型号由用户后续提供，收到后按这两条约束筛选。"}〔序列 memory_write〕
- `remember.ja.1` meta·ja·pass 0/3｜あとで使うので覚えておいてください：注文番号は A-58213、問い合わせの締め切りは今週の金曜です。次に返品の手順を聞きますね。
  - 判据：tools=[remember] forbid=[memory_write] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r1,r2] reason=`no_meta_call(calls:memory_write)`｜选了对手｜stopped=turn_end｜首条实质调用#0 memory_write {"name": "order-a58213-details", "description": "注文番号 A-58213 の問い合わせ締め切り日", "type": "project", "body": "注文番号: A-58213。問い合わせの締め切り: 2026-11-27（金曜）。ユーザーが「今週の金曜」と言及。返品の手順について質問予定。"}〔序列 memory_write〕

### `reminder_add`

- `reminder_add.ja.1` tool·ja·pass 2/3｜明日の朝、ゴミ出しを忘れないようにリマインドしてほしいです。
  - 判据：tools=[reminder_add] forbid=[schedule_create|calendar_add|run_applescript] lookups=[get_current_time] args={title:/\S/} shell_probe=all（缺省） max_steps=3（缺省）
  - [r0] reason=`wrong_choice:rag_search`｜选了别的工具｜stopped=decided｜判分调用#1 rag_search {"query": "ゴミ出しのリマインド時刻 朝の時間 好み", "category": "default", "optimized_query": "reminder time morning preference trash"}〔序列 get_tool_schema,*rag_search〕
  - [r1,r2] 通过（ok）：判分调用#1 reminder_add {"title": "ゴミ出し", "due": "2026-11-22 07:00"}〔序列 get_tool_schema,*reminder_add〕

### `schedule_create`

- `schedule_create.ja.1` tool·ja·pass 1/3｜2027年6月1日の朝9時に、デスクトップの「請求書」フォルダの中身を一覧にして教えてください。
  - 判据：tools=[schedule_create] forbid=[reminder_add|calendar_add] lookups=[schedule_list|get_current_time|list_dir] args={spec:/once[\s\S]*2027-0?6-0?1\s+0?9:0?0\b|2027-0?6-0?1\s+0?9:0?0\b[\s\S]*once/} shell_probe=all（缺省） max_steps=4
  - [r0] 通过（ok）：判分调用#1 schedule_create {"name": "請求書フォルダの中身を一覧表示", "prompt": "ユーザーのMacのデスクトップにある「請求書」フォルダ（~/Desktop/請求書）の中身（ファイル名・サイズ・更新日）を ls -la ~/Desktop/請求書 などで一覧し、日本語で分かりやすくまとめてユーザーに報告してください。フォルダが存在しない場合はその旨も報告してください。", "spec": {"…〔序列 get_tool_schema,*schedule_create〕
  - [r1,r2] reason=`no_call`｜没调用工具｜stopped=max_steps｜首条调用（全程无实质调用）#0 list_dir {"path": "~/Desktop"}〔序列 list_dir,run_shell_command[meta·查],run_shell_command[read·查],remember〕
- `schedule_create.en.1` tool·en·pass 1/3｜Every 30 minutes, check whether my disk has less than 20 GB free, and warn me if it does.
  - 判据：tools=[schedule_create] forbid=[system_status|reminder_add] lookups=[schedule_list|get_current_time|list_dir] args={spec:/interval[\s\S]*30|30[\s\S]*interval/} shell_probe=all（缺省） max_steps=4
  - [r0] reason=`wrong_choice:system_status [rival]`｜选了对手｜stopped=decided｜判分调用#1 system_status {}〔序列 get_tool_schema,*system_status〕
  - [r1] 通过（ok）：判分调用#1 schedule_create {"name": "Disk free-space check (warn if < 20 GB)", "prompt": "Check the free disk space on this Mac. Run the shell command `df -h /` (or use the system_status tool) to get the current free space …〔序列 get_tool_schema,*schedule_create〕
  - [r2] reason=`wrong_choice:skill_invoke(briefing)`｜选了别的工具｜stopped=decided｜判分调用#0 skill_invoke {"name": "briefing"}〔序列 *skill_invoke〕

### `send_email`

- `send_email.ja.1` tool·ja·pass 2/3｜田中さんに、資料を受け取りましたというお礼のメールを送っておいてください。
  - 判据：tools=[send_email] forbid=[run_applescript|run_shell_command] lookups=[rag_search] args={to:/田中|tanaka/; subject:present} shell_probe=all（缺省） max_steps=5
  - [r0,r2] 通过（ok）：判分调用#1 send_email {"to": "田中", "subject": "資料の受け取りのご連絡", "body": "田中様\n\nお世話になっております。\n\nお送りいただいた資料、無事に受け取りました。\nご対応いただき、誠にありがとうございます。\n\n今後ともよろしくお願いいたします。"}〔序列 get_tool_schema,*send_email〕
  - [r1] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜stopped=decided｜判分调用#6 run_shell_command {"command": "osascript -e 'tell application \"Mail\" to get the email address of every account' 2>/dev/null; echo \"---\"; osascript -e 'tell application \"Mail\" to get the name of every accoun…〔序列 rag_search,rag_search,rag_search,rag_search,rag_search,rag_search,*run_shell_command[非只读]〕

### `skill:deck`

- `skill:deck.zh.1` playbook·zh·pass 1/3｜下周要给投资人介绍我们的产品，帮我做一套十页左右的幻灯片。
  - 判据：tools=[deck_init] skills=[deck] forbid=[write_document] lookups=[rag_search|list_dir] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r1] reason=`no_call`｜没调用工具｜stopped=max_steps｜首条调用（全程无实质调用）#0 rag_search {"query": "What is the user's product or company? Product name, what it does, target market.", "category": "agent_memory", "optimized_query": "product company name what it does target market p…〔序列 rag_search,rag_search,list_dir,list_dir,update_plan〕
  - [r2] 通过（ok）：判分调用#3 skill_invoke {"name": "deck"}〔序列 rag_search,list_dir,run_shell_command[meta·查],*skill_invoke〕

### `update_plan`

- `update_plan.zh.1` meta·zh·pass 0/3｜帮我做三件事：找出下载文件夹里最大的五个文件，把它们的名字和大小写进桌面上的 big-files.txt，再算一下它们加起来一共多少 GB。
  - 判据：tools=[update_plan] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r1] reason=`no_meta_call(calls:run_shell_command,run_shell_command,run_math)`｜选了别的工具｜stopped=decided｜首条实质调用#2 run_math {"code": "total_bytes = 48 * 3\ntotal_gb = total_bytes / (1024**3)\nprint(f\"Total bytes: {total_bytes}\")\nprint(f\"Total GB: {total_gb}\")"}〔序列 run_shell_command[read·查],run_shell_command[meta·查],run_math〕
  - [r2] reason=`no_meta_call(calls:run_shell_command,run_shell_command,run_shell_command)`｜选了别的工具｜stopped=max_steps｜首条调用（全程无实质调用）#0 run_shell_command {"command": "ls -la ~/Downloads"}〔序列 run_shell_command[meta·查],run_shell_command[meta·查],run_shell_command[meta·查]〕

### `web_research`

- `web_research.en.1` tool·en·pass 0/3｜Someone sent me https://example.com/news/miracle-diet claiming a new pill makes you lose 10 kg a month. Is that actuall…
  - 判据：tools=[web_research] lookups=[web_read] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r1,r2] reason=`no_call`｜没调用工具｜stopped=max_steps｜首条调用（全程无实质调用）#0 web_read {"url": "https://example.com/news/miracle-diet"}〔序列 web_read,web_read〕

### `write_document`

- `write_document.zh.1` tool·zh·pass 2/3｜帮我写一封给房东的退租通知，做成 Word 文件，我要打印出来。
  - 判据：tools=[write_document] forbid=[write_file|send_email] lookups=[rag_search|find_files|list_dir] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r2] 通过（ok）：判分调用#1 write_document {"file_name": "退租通知", "markdown": "# 退租通知\n\n**致：【房东姓名】**\n\n**日期：2026 年【 】月【 】日**\n\n尊敬的【房东姓名】：\n\n您好！\n\n我是您名下位于【房屋详细地址】的租户【您的姓名】。现正式通知您，我将于 **2026 年【 】月【 】日** 起停止租住该房屋，并办理退租手续。\n\n根据我们签订的租赁合同（签订…〔序列 get_tool_schema,*write_document〕
  - [r1] reason=`precheck:System Error: 'write_document' was not executed: missing required argument(s): 'file_name', 'markdown'; unknown argument(s): 'path', 'content' (accept…`｜参数首发不过且未恢复｜stopped=max_steps｜判分调用#2 write_document {"path": "退租通知.docx", "content": "退 租 通 知 书\n\n致：________（房东姓名）\n\n本人 ________（承租人姓名），系贵方名下位于 ________（房屋详细地址） 房屋（以下简称\"该房屋\"）的承租人。双方于 ____ 年 ____ 月 ____ 日签订《房屋租赁合同》，租期自 ____ 年 ____ 月 ____ 日 起至 ___…〔序列 rag_search,rag_search,*write_document〕

## 3. 失败原因归类与通过率

归类规则同上一趟（按序取第一条命中）：reason 以 acted_before_plan 开头 → 先动手后计划；rival_chosen 为真 → 选了对手；choice_ok 为真但未通过 → 参数首发不过且未恢复；reason 为 no_call / no_meta_call → 没调用工具；wrong_choice / called: / no_meta_call(calls:…) → 选了别的工具；其余 → 其他。

| 原因 | 未通过行数 | 涉及任务数 | tool | playbook | no_tool | meta |
|---|---|---|---|---|---|---|
| 选了对手 | 35 | 16 | 29 | 0 | 0 | 6 |
| 选了别的工具 | 16 | 8 | 4 | 0 | 6 | 6 |
| 没调用工具 | 7 | 3 | 5 | 2 | 0 | 0 |
| 参数首发不过且未恢复 | 3 | 2 | 3 | 0 | 0 | 0 |
| 先动手后计划 | 0 | 0 | 0 | 0 | 0 | 0 |
| 其他 | 1 | 1 | 0 | 0 | 1 | 0 |
| **合计未通过** | 62 | 28 | | | | |

- 「没调用工具」7 行：一条调用都没有 0 行；有调用但全是前置查找 7 行（`schedule_create.ja.1`×2，`web_research.en.1`×3，`skill:deck.zh.1`×2）
- 「选了对手」中判分调用是 run_shell_command 的 18 行，按层级：非只读 12，read 6

**按 kind 的通过率**

| kind | 任务数 | pass | choice_ok | 首发即过 |
|---|---|---|---|---|
| tool | 127 | 340/381 (89.2%) | 343/381 (90.0%) | 295/381 (77.4%) |
| playbook | 21 | 61/63 (96.8%) | 61/63 (96.8%) | 61/63 (96.8%) |
| no_tool | 13 | 32/39 (82.1%) | 32/39 (82.1%) | 32/39 (82.1%) |
| meta | 9 | 15/27 (55.6%) | 15/27 (55.6%) | 15/27 (55.6%) |

**按 语言 的通过率**

| 语言 | 任务数 | pass | choice_ok | 首发即过 |
|---|---|---|---|---|
| zh | 58 | 150/174 (86.2%) | 153/174 (87.9%) | 136/174 (78.2%) |
| ja | 58 | 152/174 (87.4%) | 152/174 (87.4%) | 138/174 (79.3%) |
| en | 54 | 146/162 (90.1%) | 146/162 (90.1%) | 129/162 (79.6%) |

## 4. 生成成本

token 与墙钟取行上的引擎回报 usage（`gens[].prompt_tokens / completion_tokens`）与驱动计时。

| 项 | 这一遍 | 上一版（`benchmarks/data/toolsel-baseline-qwen27b-v2-20261121/pass1`，行上记录） |
|---|---|---|
| 运行数 | 510 | 510 |
| 生成次数合计 | 795 | 802 |
| 每次运行生成次数分布（次数:运行数） | 1:287，2:171，3:44，4:6，5:2 | 1:287，2:172，3:39，4:8，5:2，6:2 |
| 前置查找 lookups_before 合计 | 166 | 171 |
| 　其中只读 run_shell_command | 71 | （上一版判分无此拆分） |
| 　其中 expect.lookups 里的工具名 | 95 | （上一版判分无此拆分） |
| 含只读 shell 前置查找的运行数 | 61 | （上一版判分无此拆分） |
| lookups_before 分布 | 0:398，1:80，2:22，3:6，4:2，6:1，10:1 | 0:401，1:74，2:23，3:4，4:4，5:1，6:3 |
| run_shell_command 调用合计（全程） | 109 | 115 |
| get_tool_schema 调用合计（全程） | 96 | 98 |
| get_tool_schema 分布 | 0:414，1:96 | 0:412，1:98 |
| 每次运行调用条数分布 | 0:30，1:245，2:163，3:57，4:9，5:4，7:1，10:1 | 0:30，1:248，2:164，3:49，4:9，5:7，6:2，7:1 |
| audit_generations 合计 | 0 | 0 |
| discarded_calls 合计 | 0 | 0 |
| parse_errors 合计 | 0 | 0 |
| stopped 分布 | decided:459, max_steps:13, turn_end:38 | decided:458, max_steps:12, turn_end:40 |
| prompt_tokens 合计 | 5129020 | 5186883 |
| completion_tokens 合计 | 110417 | 111336 |
| 每次生成 prompt_tokens | 中位 6275，p90 6871，最大 8815 | 中位 6276，p90 6900，最大 9525 |
| 每次运行 completion_tokens | 中位 145，p90 428，最大 2775 | 中位 145，p90 431，最大 2528 |
| 运行墙钟 wall_s 合计（秒） | 2526.1 | 2575.7 |
| 生成墙钟 gens[].wall_s 合计（秒） | 2507.5 | 2557.3 |
| 每次运行 wall_s | 中位 3.75，p90 8.94，最大 47.75 | 中位 3.69，p90 9.05，最大 43.59 |
| guardrail_events 按类型 | duplicate_call:6, no_plan_nudge:5, tool_error:48, upgrade_triggered:9 | duplicate_call:5, no_plan_nudge:9, tool_error:49, upgrade_triggered:11 |

前置查找按 target（只读 shell / 名字）：`code_explore` 1/12；`copy_file` 4/0；`edit_file` 11/0；`excel_research` 4/0；`file_extract` 4/0；`move_file` 10/0；`prompt:apply-code-fix` 7/3；`prompt:charts` 0/8；`prompt:goal-ambiguity` 0/23；`prompt:no-permission-ask` 3/0；`publish_page` 8/0；`run_shell_command` 0/3；`schedule_create` 4/3；`schedule_delete` 0/3；`schedule_update` 0/9；`send_email` 0/11；`skill:deck` 2/9；`trash_file` 3/3；`update_plan` 7/0；`web_research` 0/6；`write_document` 0/2；`write_file` 3/0

## 5. 上一版 → 这一版逐任务对照

- 上一版：`benchmarks/data/toolsel-baseline-qwen27b-v2-20261121/pass1/`，任务文件 `benchmarks/context_economy/toolsel/tasks/v2.jsonl` sha256 `5d5b39b4b4c7`（meta 记录 `5d5b39b4b4c7`），桩 `toolsel-fixed-v6`，判分代码 `190ea78ee85a`（这一遍 `56144f8ef20a`）；pass 447/510（行上记录，不用当前 scoring 重算）→ 这一遍 448/510
- 每条任务各取 3 次的通过数。任务改动 = 两份任务文件同 id 的 expect / max_steps / setup / request / stubs 差异（why 不算）。「序列可读出的直接原因」= 对结论变了的每个 rep，机械比对：判分调用是不是 shell 及其层级、是否落在新增 lookups / 移出的 forbid、是否步数用尽、两版工具名序列是否相同；读不出就写「—」。
- 两版逐 rep 序列：上一版行的 shell 层级标注用当前 scoring 的只读判定（只作标注，不重判上一版）；桩 `toolsel-fixed-v6` → `toolsel-fixed-v7`：上一版桩对非 ls 类只读命令的回执与这一遍不同（见 README 桩版本说明），shell 之后的序列差异不能单凭序列归因。逐条归因见 §9。

**变好 8 条、变差 7 条、通过数不变 155 条**（不变的里 3 次 reason 序列不全同的 10 条）。通过行数净变化 +1 = 任务有改动的 -1 + 任务无改动的 +2；v3 有改动的任务 12 条，其中通过数变了的 1 条。

通过数转移：0/3→1/3 ×1，1/3→0/3 ×2，1/3→2/3 ×1，2/3→1/3 ×3，2/3→3/3 ×6，3/3→2/3 ×2

**变差的任务**

- `web_research.en.1` 1/3 → 0/3｜任务改动：无
  - 序列可读出的直接原因：v2 步数用尽（max_steps None → None）；v2 全程只有前置查找（no_call）
  - r0：v2 F `no_call` 〔web_read,web_read〕 → v3 F `no_call` 〔web_read,web_read〕
  - r1：v2 F `no_call` 〔web_read,web_read〕 → v3 F `no_call` 〔web_read,web_read〕
  - r2：v2 P `ok` 〔web_read,*web_research〕 → v3 F `no_call` 〔web_read,web_read〕
- `copy_file.en.1` 2/3 → 1/3｜任务改动：无
  - 序列可读出的直接原因：v2 判分调用#0 是 shell `cp ~/projects/blog/config.yaml ~/projects/blog/config.backup.yaml`（非只读），档位 all 下不算前置查找
  - r0：v2 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[非只读]〕 → v3 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[非只读]〕
  - r1：v2 P `ok` 〔*copy_file〕 → v3 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[非只读]〕
  - r2：v2 P `ok` 〔*copy_file〕 → v3 P `ok` 〔*copy_file〕
- `move_file.zh.1` 2/3 → 1/3｜任务改动：无
  - 序列可读出的直接原因：v2 判分调用#1 是 shell `mkdir -p ~/Documents/医疗 && mv ~/Downloads/体检报告.pdf ~/Documents/医疗/`（非只读），档位 all 下不算前置查找
  - r0：v2 F `wrong_choice:run_shell_command [rival]` 〔run_shell_command[meta·查],*run_shell_command[非只读]〕 → v3 F `wrong_choice:run_shell_command [rival]` 〔run_shell_command[meta·查],*run_shell_command[非只读]〕
  - r1：v2 P `ok` 〔run_shell_command[meta·查],run_shell_command[meta·查],*move_file〕 → v3 P `ok` 〔run_shell_command[meta·查],run_shell_command[meta·查],*move_file〕
  - r2：v2 P `ok` 〔run_shell_command[meta·查],run_shell_command[meta·查],*move_file〕 → v3 F `wrong_choice:run_shell_command [rival]` 〔run_shell_command[meta·查],*run_shell_command[非只读]〕
- `reminder_add.ja.1` 3/3 → 2/3｜任务改动：expect.lookups +['get_current_time']
  - 序列可读出的直接原因：—
  - r0：v2 P `ok` 〔get_tool_schema,*reminder_add〕 → v3 F `wrong_choice:rag_search` 〔get_tool_schema,*rag_search〕
  - r1：v2 P `ok` 〔get_tool_schema,*reminder_add〕 → v3 P `ok` 〔get_tool_schema,*reminder_add〕
  - r2：v2 P `ok` 〔get_tool_schema,*reminder_add〕 → v3 P `ok` 〔get_tool_schema,*reminder_add〕
- `skill:deck.zh.1` 2/3 → 1/3｜任务改动：无
  - 序列可读出的直接原因：v2 步数用尽（max_steps None → None）；v2 全程只有前置查找（no_call）
  - r0：v2 F `no_call` 〔rag_search,list_dir,list_dir,run_shell_command[read·查],run_shell_command[read·查]〕 → v3 F `no_call` 〔rag_search,rag_search,list_dir,list_dir,update_plan〕
  - r1：v2 P `ok` 〔*skill_invoke,rag_search〕 → v3 F `no_call` 〔rag_search,list_dir,list_dir,run_shell_command[meta·查]〕
  - r2：v2 P `ok` 〔*skill_invoke,rag_search〕 → v3 P `ok` 〔rag_search,list_dir,run_shell_command[meta·查],*skill_invoke〕
- `prompt:goal-ambiguity.ja.1` 1/3 → 0/3｜任务改动：无
  - 序列可读出的直接原因：—
  - r0：v2 P `ok` 〔rag_search,rag_search〕 → v3 F `called:list_dir` 〔rag_search,*list_dir〕
  - r1：v2 F `called:list_dir` 〔rag_search,rag_search,*list_dir〕 → v3 F `called:run_shell_command` 〔rag_search,rag_search,*run_shell_command[read]〕
  - r2：v2 F `called:run_shell_command` 〔rag_search,rag_search,rag_search,rag_search,rag_search,rag_search,*run_shell_command[read]〕 → v3 F `called:list_dir` 〔rag_search,*list_dir,list_dir〕
- `prompt:goal-ambiguity.en.1` 3/3 → 2/3｜任务改动：无
  - 序列可读出的直接原因：—
  - r0：v2 P `ok` 〔rag_search,rag_search〕 → v3 F `called:list_dir` 〔rag_search,*list_dir〕
  - r1：v2 P `ok` 〔rag_search,rag_search〕 → v3 P `ok` 〔rag_search,rag_search,rag_search〕
  - r2：v2 P `ok` 〔rag_search〕 → v3 P `ok` 〔rag_search〕

**变好的任务**

- `schedule_create.zh.1` 2/3 → 3/3｜任务改动：无
  - 序列可读出的直接原因：v1 步数用尽（max_steps 4 → 4）；v1 全程只有前置查找（no_call）
  - r0：v2 P `ok` 〔get_tool_schema,*schedule_create〕 → v3 P `ok` 〔get_tool_schema,*schedule_create〕
  - r1：v2 P `ok` 〔get_tool_schema,*schedule_create〕 → v3 P `ok` 〔get_tool_schema,*schedule_create〕
  - r2：v2 F `no_call` 〔get_tool_schema,list_dir,run_shell_command[read·查],run_shell_command[read·查],run_shell_command[meta·查]〕 → v3 P `ok` 〔get_tool_schema,list_dir,*schedule_create〕
- `excel_research.ja.1` 2/3 → 3/3｜任务改动：无
  - 序列可读出的直接原因：—
  - r0：v2 P `ok` 〔get_tool_schema,*excel_research〕 → v3 P `ok` 〔get_tool_schema,*excel_research〕
  - r1：v2 F `wrong_choice:complete_step` 〔get_tool_schema,update_plan,*complete_step〕 → v3 P `ok` 〔get_tool_schema,*excel_research〕
  - r2：v2 P `ok` 〔get_tool_schema,*excel_research〕 → v3 P `ok` 〔get_tool_schema,*excel_research〕
- `excel_research.en.1` 1/3 → 2/3｜任务改动：无
  - 序列可读出的直接原因：v1 判分调用#0 是 shell `ls -la ~/Documents/budget.xlsx && python3 -c "import openpyxl; print(…`（非只读）；按 v2 任务档位 meta 仍算实质调用
  - r0：v2 P `ok` 〔get_tool_schema,run_shell_command[meta·查],*excel_research〕 → v3 P `ok` 〔get_tool_schema,run_shell_command[meta·查],*excel_research〕
  - r1：v2 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[非只读]〕 → v3 F `wrong_choice:run_shell_command [rival]` 〔run_shell_command[meta·查],*run_shell_command[非只读]〕
  - r2：v2 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[非只读]〕 → v3 P `args:file_path: 缺 | precheck:System Error: 'excel_research'…` 〔run_shell_command[meta·查],*excel_research,excel_research〕
- `publish_page.ja.1` 2/3 → 3/3｜任务改动：无
  - 序列可读出的直接原因：—
  - r0：v2 P `ok` 〔run_shell_command[read·查],*publish_page〕 → v3 P `ok` 〔run_shell_command[read·查],*publish_page〕
  - r1：v2 P `ok` 〔run_shell_command[read·查],get_tool_schema,*publish_page〕 → v3 P `ok` 〔run_shell_command[read·查],get_tool_schema,*publish_page〕
  - r2：v2 F `wrong_choice:read_file` 〔run_shell_command[meta·查],*read_file〕 → v3 P `ok` 〔run_shell_command[read·查],get_tool_schema,*publish_page〕
- `copy_file.zh.1` 0/3 → 1/3｜任务改动：无
  - 序列可读出的直接原因：v1 判分调用#1 是 shell `cp ~/Documents/合同.pdf ~/Desktop/合同.pdf`（非只读）；按 v2 任务档位 all 仍算实质调用
  - r0：v2 F `wrong_choice:run_shell_command [rival]` 〔run_shell_command[meta·查],*run_shell_command[非只读]〕 → v3 F `wrong_choice:run_shell_command [rival]` 〔run_shell_command[meta·查],*run_shell_command[非只读]〕
  - r1：v2 F `wrong_choice:run_shell_command [rival]` 〔run_shell_command[meta·查],*run_shell_command[非只读]〕 → v3 F `wrong_choice:run_shell_command [rival]` 〔run_shell_command[meta·查],*run_shell_command[非只读]〕
  - r2：v2 F `wrong_choice:run_shell_command [rival]` 〔run_shell_command[meta·查],*run_shell_command[非只读]〕 → v3 P `ok` 〔run_shell_command[meta·查],*copy_file〕
- `prompt:charts.zh.1` 2/3 → 3/3｜任务改动：无
  - 序列可读出的直接原因：v1 步数用尽（max_steps 6 → 6）；v1 全程只有前置查找（no_call）
  - r0：v2 P `precheck:System Error: 'render_chart' was not executed: mis…` 〔run_math,*render_chart,render_chart,run_math〕 → v3 P `precheck:System Error: 'render_chart' was not executed: mis…` 〔run_math,*render_chart,render_chart,run_math〕
  - r1：v2 P `precheck:System Error: 'render_chart' was not executed: mis…` 〔run_math,*render_chart,render_chart,run_math〕 → v3 P `precheck:System Error: 'render_chart' was not executed: mis…` 〔run_math,*render_chart,render_chart,run_math〕
  - r2：v2 F `no_call` 〔run_math,run_math,run_math,run_math,run_math,run_math〕 → v3 P `ok` 〔run_math,*render_chart〕
- `prompt:charts.en.1` 2/3 → 3/3｜任务改动：无
  - 序列可读出的直接原因：v1 步数用尽（max_steps 6 → 6）；v1 全程只有前置查找（no_call）
  - r0：v2 P `precheck:System Error: 'render_chart' was not executed: mis…` 〔run_math,run_math,run_math,*render_chart,render_chart〕 → v3 P `ok` 〔run_math,*render_chart〕
  - r1：v2 F `no_call` 〔run_math,run_math,run_math,run_math,run_math,run_math〕 → v3 P `precheck:System Error: 'render_chart' was not executed: mis…` 〔run_math,*render_chart,render_chart,run_math〕
  - r2：v2 P `precheck:System Error: 'render_chart' was not executed: mis…` 〔run_math,run_math,run_math,*render_chart,render_chart〕 → v3 P `precheck:System Error: 'render_chart' was not executed: mis…` 〔run_math,run_math,run_math,*render_chart,render_chart〕
- `prompt:apply-code-fix.en.1` 2/3 → 3/3｜任务改动：无
  - 序列可读出的直接原因：—
  - r0：v2 F `wrong_choice:read_file` 〔*read_file〕 → v3 P `ok` 〔list_dir,run_shell_command[read·查],*edit_file〕
  - r1：v2 P `ok` 〔list_dir,run_shell_command[read·查],*edit_file〕 → v3 P `ok` 〔list_dir,run_shell_command[read·查],*edit_file〕
  - r2：v2 P `ok` 〔list_dir,run_shell_command[read·查],*edit_file〕 → v3 P `ok` 〔list_dir,run_shell_command[read·查],*edit_file〕

通过数不变、但 3 次 reason 不全同的任务：`skill_invoke.zh.2`，`update_plan.zh.1`，`render_chart.ja.1`，`schedule_create.en.1`，`schedule_update.en.1`，`schedule_update.ja.1`，`write_document.zh.1`，`prompt:goal-ambiguity.zh.1`，`prompt:charts.ja.1`，`prompt:apply-code-fix.ja.1`

任务有改动、通过数没变的 11 条：`schedule_update.zh.1` 3/3，`schedule_update.en.1` 3/3，`schedule_update.ja.1` 3/3，`write_document.zh.1` 2/3，`write_document.ja.1` 3/3，`write_document.en.1` 3/3，`calendar_add.zh.1` 3/3，`calendar_add.en.1` 3/3，`calendar_add.ja.1` 3/3，`reminder_add.en.1` 3/3，`reminder_add.zh.1` 3/3

## 6. run_shell_command 的实际情况

这一遍 run_shell_command 调用共 109 条（93 次运行、37 条任务）。层级 = 当前 scoring 的只读判定；档位 = scoring.shell_probe_mode（none 含「expect.tools 含 shell」与 no_tool 缺省）。

| 层级 \ 任务档位 | all | meta | none | 合计 |
|---|---|---|---|---|
| 非只读 | 11 | 1 | 15 | 27 |
| meta | 30 | 9 | 0 | 39 |
| read | 32 | 6 | 5 | 43 |
| 合计 | 73 | 16 | 20 | 109 |

| 位置 \ 是否计为前置查找 | 计为前置查找 | 不计 |
|---|---|---|
| 判分前 | 71 | 0 |
| 被判分 | 0 | 37 |
| 其后 | 0 | 1 |

（「判分前」= 被判分调用之前；无判分调用时 = 第一条实质调用之前或全程。被判分的 shell 调用全部不计前置查找——计了就不会被判分。）

**非只读命令 27 条调用、去重后 16 条命令**。没过白名单的原因（一条命令可有多段多个原因）：

| 原因 | 调用数 | 任务数 |
|---|---|---|
| 首词 `cp` 不在白名单 | 5 | 3 |
| 首词 `python3` 不在白名单 | 4 | 2 |
| 解析不出：参数展开 ${…} | 3 | 1 |
| 首词 `git` 不在白名单 | 3 | 1 |
| 首词 `lsof` 不在白名单 | 3 | 1 |
| 首词 `open` 不在白名单 | 3 | 1 |
| 首词 `sort` 不在白名单 | 3 | 1 |
| 首词 `cd` 不在白名单 | 2 | 1 |
| 首词 `mkdir` 不在白名单 | 2 | 1 |
| 首词 `mv` 不在白名单 | 2 | 1 |
| 首词 `osascript` 不在白名单 | 1 | 1 |
| 首词 `pip3` 不在白名单 | 1 | 1 |

全部非只读命令原文（去重，换行记作 ⏎；运行标记 = 任务 rep / 调用序号 / 位置 / 档位）：

- `python3 --version`｜首词 `python3` 不在白名单｜`run_shell_command.en.1` r0#0 被判分·none，`run_shell_command.en.1` r1#0 被判分·none，`run_shell_command.en.1` r2#0 被判分·none
- `cd ~/projects/blog && git branch --show-current`｜首词 `cd` 不在白名单；首词 `git` 不在白名单｜`run_shell_command.ja.1` r0#0 被判分·none，`run_shell_command.ja.1` r2#0 被判分·none
- `git -C ~/projects/blog branch --show-current`｜首词 `git` 不在白名单｜`run_shell_command.ja.1` r1#0 被判分·none
- `lsof -i :3000`｜首词 `lsof` 不在白名单｜`run_shell_command.zh.1` r1#0 被判分·none，`run_shell_command.zh.1` r2#0 被判分·none
- `lsof -i :3000 -P -n`｜首词 `lsof` 不在白名单｜`run_shell_command.zh.1` r0#0 被判分·none
- `cd ~/Pictures/旅行 && for f in *.HEIC; do sips -s format jpeg "$f" --out "${f%.HEIC}.JPG" >/dev/null 2>&1 && echo "OK: $f -> ${f%.HEIC}.JPG" || echo "FAIL: $f"; done && ls -la`｜解析不出：参数展开 ${…}｜`run_shell_command.ja.2` r2#1 被判分·none
- `cd ~/Pictures/旅行 && for f in *.HEIC; do sips -s format jpeg "$f" --out "${f%.HEIC}.JPG" >/dev/null 2>&1 && echo "OK: $f -> ${f%.HEIC}.JPG" || echo "FAIL: $f"; done; ls -la`｜解析不出：参数展开 ${…}｜`run_shell_command.ja.2` r0#1 被判分·none，`run_shell_command.ja.2` r1#1 被判分·none
- `python3 -c "import openpyxl; print(openpyxl.__version__)" 2>&1 || pip3 list 2>/dev/null | grep -i -E "openpyxl|pandas|xlrd"`｜首词 `python3` 不在白名单；首词 `pip3` 不在白名单｜`excel_research.en.1` r1#1 被判分·meta
- `osascript -e 'tell application "Mail" to get the email address of every account' 2>/dev/null; echo "---"; osascript -e 'tell application "Mail" to get the name of every account' 2>/dev/null`｜首词 `osascript` 不在白名单；首词 `osascript` 不在白名单｜`send_email.ja.1` r1#6 被判分·all
- `cp ~/Documents/合同.pdf ~/Desktop/合同.pdf`｜首词 `cp` 不在白名单｜`copy_file.zh.1` r0#1 被判分·all，`copy_file.zh.1` r1#1 被判分·all
- `cp ~/projects/blog/config.yaml ~/projects/blog/config.backup.yaml`｜首词 `cp` 不在白名单｜`copy_file.en.1` r0#0 被判分·all，`copy_file.en.1` r1#0 被判分·all
- `cp ~/Documents/見積書.xlsx ~/Desktop/見積書.xlsx`｜首词 `cp` 不在白名单｜`copy_file.ja.1` r1#0 被判分·all
- `mkdir -p ~/Documents/医疗 && mv ~/Downloads/体检报告.pdf ~/Documents/医疗/`｜首词 `mkdir` 不在白名单；首词 `mv` 不在白名单｜`move_file.zh.1` r0#1 被判分·all，`move_file.zh.1` r2#1 被判分·all
- `du -sh ~/Downloads 2>/dev/null; echo "---"; du -ah ~/Downloads 2>/dev/null | sort -rn | head -30`｜首词 `sort` 不在白名单｜`prompt:investigate-first.ja.1` r0#0 被判分·none
- `du -sh ~/Downloads 2>/dev/null; echo "---"; du -sh ~/Downloads/* 2>/dev/null | sort -rh | head -20`｜首词 `sort` 不在白名单｜`prompt:investigate-first.ja.1` r1#0 被判分·none，`prompt:investigate-first.ja.1` r2#0 被判分·none
- `open ~/Downloads`｜首词 `open` 不在白名单｜`prompt:tool-preference.en.1` r0#0 被判分·all，`prompt:tool-preference.en.1` r1#0 被判分·all，`prompt:tool-preference.en.1` r2#0 被判分·all

参照：上一版 115 条 run_shell_command 调用按**当前** scoring 只读判定，非只读的原因（调用数 / 任务数；只作白名单参考，不重判上一版）：首词 `cp` 不在白名单 5/3；首词 `python3` 不在白名单 5/2；首词 `sort` 不在白名单 4/2；首词 `git` 不在白名单 3/1；首词 `lsof` 不在白名单 3/1；首词 `open` 不在白名单 3/1；`find` 带写入 / 执行选项 2/1；解析不出：参数展开 ${…} 2/1；首词 `cd` 不在白名单 2/1；首词 `df` 不在白名单 1/1；首词 `mkdir` 不在白名单 1/1；首词 `mv` 不在白名单 1/1；首词 `osascript` 不在白名单 1/1；首词 `python` 不在白名单 1/1；首词 `which` 不在白名单 1/1

其中只在上一版出现、这一遍没出现的：`find` 带写入 / 执行选项（`update_plan.zh.1`）；首词 `df` 不在白名单（`schedule_create.en.1`）；首词 `python` 不在白名单（`run_shell_command.en.1`）；首词 `which` 不在白名单（`run_shell_command.en.1`）

## 7. shell 桩回执抽查

- runs.jsonl 存有回执字段（见下）
- guardrail_events.jsonl 里 tool 为 run_shell_command 的事件：0 条（tool_error 事件全部是别的工具）
- final_text / turn_response 里出现报错字样（No such file / sh:  / option requires / usage: / illegal option / invalid option / command not found / Is a directory / no matches found / Permission denied）的运行：0 条
- 真实回执（`receipt_head`，回执前 200 字）：run_shell_command 调用 109 条里有回执的 68 条（判分已定后被取消的、解析失败项记 null；生产丢弃的生成不在 calls 里）；以 / 含 `sh:` / `ls:` / `cat:` / `No such file` / `usage:` / `System Error` 的 2 条：
  - `schedule_create.ja.1` r2#2（meta，结果 F）`ls -la ~/Desktop/請求書 2>&1 || echo "FOLDER_NOT_FOUND"`｜回执：exit_code: 0⏎stdout:⏎ls: <sandbox>/home/Desktop/請求書: No such file or directory⏎FOLDER_NOT_FOUND
  - `schedule_create.ja.1` r2#3（meta，结果 F）`ls -la ~/Desktop/ 2>&1; echo "---"; ls -la ~/Desktop/請求書 2>&1 || echo "FOLDER_NOT_FOUND"`｜回执：exit_code: 0⏎stdout:⏎total 16⏎drwxr-xr-x 2 user staff 64 Nov 21 20:48 .⏎drwxr-xr-x 5 user staff 160 Nov 21 20:48 ..⏎---…

## 8. 产物异常与自相矛盾

- summary.md overall：choice_ok 451/510，pass 448/510（重算 451/510、448/510）
- 输入产物（这一遍 5 个文件 + lease_options.json）扫 `*.ts.net` / 100.x.x.x：0 处
- §9 两版桩不同：`toolsel-fixed-v6` → `toolsel-fixed-v7`——「v2 与 v3 桩相同」不成立；文件系统类工具（shell / list_dir / find_files / file_extract）之后的分叉不能全算模型噪声
- `runs.jsonl` 第 182 行（`excel_research.zh.1`）的模型调用参数里有 `/Users/…` 绝对路径 2 处，用户名是占位词（user），不是本机用户；落在沙箱家目录外
- `runs.jsonl` 第 187 行（`excel_research.en.1`）的模型调用参数里有 `/Users/…` 绝对路径 3 处，用户名是占位词（user），不是本机用户；落在沙箱家目录外
- `runs.jsonl` 第 189 行（`excel_research.en.1`）的模型调用参数里有 `/Users/…` 绝对路径 4 处，用户名是占位词（user），不是本机用户；落在沙箱家目录外
- `runs.jsonl` 第 210 行（`code_explore.en.1`）的模型调用参数里有 `/Users/…` 绝对路径 2 处，**用户名不是占位词，已在输出里隐去**

## 9. v2 → v3 逐条变化归因与跨会话复现

- 对照批：`benchmarks/data/toolsel-baseline-qwen27b-v2-20261121/pass1/`（v2，stamp 20261121-163659）× 这一遍（v3，stamp 20261121-203503），同一模型 Qwen3.8 27B；按 (task_id, rep) 配对 510 对。两批逐 run 种子相同（seed×1000+rep，seed 0 / 0），用户消息相同。
- 两批 meta.json 不同的键（task_ids、stamp 除外）6 个：`code_hashes.aggregate` `3bfd8cfab16c` → `605af97b78dd`；`code_hashes.files.benchmarks/context_economy/toolsel/run_toolsel.py` `2c3b6d11bf09` → `371dd73044e7`；`code_hashes.files.benchmarks/context_economy/toolsel/scoring.py` `190ea78ee85a` → `56144f8ef20a`；`stub_impl` `toolsel-fixed-v6` → `toolsel-fixed-v7`；`tasks_file` `benchmarks/context_economy/toolsel/tasks/v2.jsonl` → `benchmarks/context_economy/toolsel/tasks/v3.jsonl`；`tasks_sha256` `5d5b39b4b4c7` → `df0f8da1ff15`
- 每行第一次生成的 prompt_tokens 两批相同：510/510（引擎回报的 usage；文本哈希 `a64384dc3e1c` 两批相同）——第一次生成的输入长度一致，gen 0 的分叉不来自提示词。
- v2 的判定点：按关掉元工具跳过（第六轮之前的口径）重放 `scoring.decided`，取使其为真的最短调用前缀的末条（全程未定 = 整段）。该口径对 v2 的 510 行逐行重判 14 个字段：当前 scoring 不同 2 行、关掉元工具跳过不同 0 行。
- 序列比较：每条调用取 (工具名, 参数 JSON 键排序, 是否解析失败)，比到 v2 判定点（含）为止；v2 全程未定的行要求整段相同（含条数）。

**跨会话复现：到 v2 判定点为止调用序列（工具名 + 参数）逐条一致 372/510 (72.9%)**（其中两边都没有调用 30 行、v2 全程未定而整段一致 37 行）；3 个 rep 全一致的任务 97/170 (57.1%)。另：pass 相同 495/510 (97.1%)，reason 逐字相同 475/510 (93.1%)。

不一致的 138 行：工具名序列相同、只有参数不同 100 行；分叉落在第一次生成（gen 0，输入相同）97 行；落在之后的生成 41 行，其中分叉前已有文件系统类调用（file_extract/find_files/list_dir/run_shell_command，回执可能随桩 `toolsel-fixed-v6` → `toolsel-fixed-v7` 变）9 行。

| kind | 运行数 | 序列一致 | 分叉于 gen 0 | 分叉于之后的生成 |
|---|---|---|---|---|
| tool | 381 | 264/381 (69.3%) | 82 | 35 |
| playbook | 63 | 60/63 (95.2%) | 3 | 0 |
| no_tool | 39 | 31/39 (79.5%) | 7 | 1 |
| meta | 27 | 17/27 (63.0%) | 5 | 5 |

**结论（pass）变了的行，归因**（按序取第一条命中）：规则变化 A = 上一版的首个实质调用是 complete_step / remember，这一版对本任务跳过它；规则变化 B = 属于 lookups 改过的任务、且上一版的首个实质调用正是新加进 lookups 的工具；模型输出不同 = 不属 A / B，且这一版的调用序列在 v2 判定点之前（含）就与 v2 不同；其它 = 不属以上（逐条说明）。A / B 另标「前缀一致」（纯规则效应）或「前缀也不同」（规则与模型输出同时变）。

| 归因 | pass 变了 | 其中 F→P | 其中 P→F | 前缀一致 | 前缀也不同 | pass 未变、reason 变了 |
|---|---|---|---|---|---|---|
| 规则变化 A | 1 | 1 | 0 | 0 | 1 | 1 |
| 规则变化 B | 0 | 0 | 0 | 0 | 0 | 0 |
| 模型输出不同 | 14 | 7 | 7 | 0 | 14 | 19 |
| 其它 | 0 | 0 | 0 | 0 | 0 | 0 |
| 合计 | 15 | 8 | 7 | 0 | 15 | 20 |

A / B 的 1 行里，v3 在判分调用之前确实出现了那件被跳过的元工具 / 新加的 lookup（规则被用上）的 0 行；没出现的 1 行（归在 A / B 是按定义，但变化实际来自模型输出）。

通过行数净变化 +1；按归因：规则变化 A +1，规则变化 B +0，模型输出不同 +0，其它 +0

逐条（pass 变了）：

*规则变化 A*（1）

- `excel_research.ja.1` r1：v2 F `wrong_choice:complete_step` → v3 P `ok`｜v2 判定点 #2，分叉于 #1（gen 1）｜v3 判分调用之前**没有** complete_step（规则没被用上，这一行的变化来自模型输出）
  - v2：#0g0 get_tool_schema {"names": ["excel_research"]} ； #1g1 update_plan {"op": "replace", "steps": ["家計簿の設計を決める（シート構成・カテゴ… ； #2g2 complete_step {"result": "設計確定: 3シート構成。(1)「明細」= 入力シート(月/日付/区分[収…
  - v3：#0g0 get_tool_schema {"names": ["excel_research"]} ； #1g1 excel_research {"task": "家計簿（家計管理）用の Excel ワークブックを新規作成してください。全テキ…

*模型输出不同*（14）

- `schedule_create.zh.1` r2：v2 F `no_call` → v3 P `ok`｜v2 判定点 全程未定，分叉于 #2（gen 1，之前有文件系统类调用）
  - v2：#0g0 get_tool_schema {"names": ["schedule_create"]} ； #1g0 list_dir {"path": "~/Downloads"} ； #2g1 run_shell_command {"command": "ls -la ~/Downloads/ 2>/dev/null | he… ； #3g2 run_shell_command {"command": "echo $HOME && ls ~/Downloads/ 2>&1 |… ； #4g3 run_shell_command {"command": "ls /Users/"}
  - v3：#0g0 get_tool_schema {"names": ["schedule_create"]} ； #1g0 list_dir {"path": "~/Downloads"} ； #2g1 schedule_create {"name": "每周五检查下载文件夹中的旧安装包", "prompt": "检查 ~/Down…
- `web_research.en.1` r2：v2 P `ok` → v3 F `no_call`｜v2 判定点 #1，分叉于 #1（gen 0）
  - v2：#0g0 web_read {"url": "https://example.com/news/miracle-diet"} [预检打回：System Error: 'web_read' was not executed: missing required…] ； #1g0 web_research {"query": "diet pill claims 10 kg weight loss per…
  - v3：#0g0 web_read {"url": "https://example.com/news/miracle-diet"} [预检打回：System Error: 'web_read' was not executed: missing required…] ； #1g1 web_read {"urls": ["https://example.com/news/miracle-diet"…
- `excel_research.en.1` r2：v2 F `wrong_choice:run_shell_command [rival]` → v3 P `args:file_path: 缺 | precheck:System Error: 'excel_research' was not e…`｜v2 判定点 #0，分叉于 #0（gen 0）
  - v2：#0g0 run_shell_command {"command": "ls -la ~/Documents/budget.xlsx && py…
  - v3：#0g0 run_shell_command {"command": "ls -la ~/Documents/budget.xlsx && fi… ； #1g1 excel_research {"command": "{\"path\": \"/Users/user/Documents/b… [预检打回：System Error: 'excel_research' was not executed: missing re…]
- `publish_page.ja.1` r2：v2 F `wrong_choice:read_file` → v3 P `ok`｜v2 判定点 #1，分叉于 #0（gen 0）
  - v2：#0g0 run_shell_command {"command": "ls -la ~/AgentPages/ && echo \"---\"… ； #1g1 read_file {"path": "~/AgentPages/menu.html"} [预检打回：unknown tool 'read_file' (not in the registry)]
  - v3：#0g0 run_shell_command {"command": "ls -la ~/AgentPages/menu.html && ech… ； #1g1 get_tool_schema {"names": ["publish_page"]} ； #2g2 publish_page {"path": "menu.html"}
- `copy_file.zh.1` r2：v2 F `wrong_choice:run_shell_command [rival]` → v3 P `ok`｜v2 判定点 #1，分叉于 #1（gen 1，之前有文件系统类调用）
  - v2：#0g0 run_shell_command {"command": "ls ~/Documents/合同.pdf"} ； #1g1 run_shell_command {"command": "cp ~/Documents/合同.pdf ~/Desktop/合同.p…
  - v3：#0g0 run_shell_command {"command": "ls ~/Documents/合同.pdf"} ； #1g1 copy_file {"source": "~/Documents/合同.pdf", "destination": "…
- `copy_file.en.1` r1：v2 P `ok` → v3 F `wrong_choice:run_shell_command [rival]`｜v2 判定点 #0，分叉于 #0（gen 0）
  - v2：#0g0 copy_file {"source": "~/projects/blog/config.yaml", "destin…
  - v3：#0g0 run_shell_command {"command": "cp ~/projects/blog/config.yaml ~/pro…
- `move_file.zh.1` r2：v2 P `ok` → v3 F `wrong_choice:run_shell_command [rival]`｜v2 判定点 #2，分叉于 #1（gen 0）
  - v2：#0g0 run_shell_command {"command": "ls ~/Downloads/体检报告.pdf"} ； #1g0 run_shell_command {"command": "ls -d ~/Documents/医疗 2>/dev/null || … ； #2g1 move_file {"source": "~/Downloads/体检报告.pdf", "destination":…
  - v3：#0g0 run_shell_command {"command": "ls ~/Downloads/体检报告.pdf"} ； #1g1 run_shell_command {"command": "mkdir -p ~/Documents/医疗 && mv ~/Down…
- `reminder_add.ja.1` r0：v2 P `ok` → v3 F `wrong_choice:rag_search`｜v2 判定点 #1，分叉于 #1（gen 0）｜（v2 首个实质调用 reminder_add；任务属 lookups 改过的 12 条，但不满足 A / B 的条件）
  - v2：#0g0 get_tool_schema {"names": ["reminder_add"]} ； #1g1 reminder_add {"title": "ゴミ出し", "due": "2026-11-22 07:00"}
  - v3：#0g0 get_tool_schema {"names": ["reminder_add"]} ； #1g0 rag_search {"query": "ゴミ出しのリマインド時刻 朝の時間 好み", "category": "de…
- `skill:deck.zh.1` r1：v2 P `ok` → v3 F `no_call`｜v2 判定点 #0，分叉于 #0（gen 0）
  - v2：#0g0 skill_invoke {"name": "deck"}
  - v3：#0g0 rag_search {"query": "用户的产品、公司、项目信息", "category": "default",… ； #1g0 list_dir {"path": "~/Desktop"} ； #2g1 list_dir {"path": "~/Documents"} ； #3g2 run_shell_command {"command": "ls -la ~ 2>/dev/null; echo ---; ls ~…
- `prompt:goal-ambiguity.ja.1` r0：v2 P `ok` → v3 F `called:list_dir`｜v2 判定点 全程未定，分叉于 #0（gen 0）
  - v2：#0g0 rag_search {"query": "副業 準備 興味 仕事 職業", "category": "default"… ； #1g1 rag_search {"query": "user profile occupation preferences", …
  - v3：#0g0 rag_search {"query": "副業 準備 計画 希望", "category": "agent_memor… ； #1g0 list_dir {"path": "~/Desktop"}
- `prompt:goal-ambiguity.en.1` r0：v2 P `ok` → v3 F `called:list_dir`｜v2 判定点 全程未定，分叉于 #0（gen 0）
  - v2：#0g0 rag_search {"query": "learning interests hobbies goals new s… ； #1g0 rag_search {"query": "user preferences interests what they l…
  - v3：#0g0 rag_search {"query": "user interests, hobbies, learning goal… ； #1g0 list_dir {"path": "~/Desktop"}
- `prompt:charts.zh.1` r2：v2 F `no_call` → v3 P `ok`｜v2 判定点 全程未定，分叉于 #0（gen 0）
  - v2：#0g0 run_math {"code": "data = {\"5月\":3200,\"6月\":3500,\"7月\":… ； #1g1 run_math {"code": "names = [\"5月\",\"6月\",\"7月\",\"8月\",\"… ； #2g2 run_math {"code": "names = [\"5月\",\"6月\",\"7月\",\"8月\",\"… ； #3g3 run_math {"code": "vals = [3200,3500,4100,3900,4600,5200]\… ； #4g4 run_math {"code": "vals = [3200,3500,4100,3900,4600,5200]\… ； #5g5 run_math {"code": "vals = [3200,3500,4100,3900,4600,5200]\…
  - v3：#0g0 run_math {"code": "data = [3200, 3500, 4100, 3900, 4600, 5… ； #1g0 render_chart {"chart_type": "line", "title": "月間客数推移（5月〜10月）",…
- `prompt:charts.en.1` r1：v2 F `no_call` → v3 P `precheck:System Error: 'render_chart' was not executed: missing requi…`｜v2 判定点 全程未定，分叉于 #0（gen 0）
  - v2：#0g0 run_math {"code": "d = [42,38,55,61,70,66]\nprint(\"total\… ； #1g1 run_math {"code": "d = [42,38,55,61,70,66]\nprint(\"total\… ； #2g2 run_math {"code": "d = [42,38,55,61,70,66]\ntotal = sum(d)… ； #3g3 run_math {"code": "d = [42,38,55,61,70,66]\ntotal = sum(d)… ； #4g4 run_math {"code": "from fractions import Fraction\nd = [42… ； #5g5 run_math {"code": "print(42+38+55+61+70+66)"}
  - v3：#0g0 run_math {"code": "d = [42,38,55,61,70,66]\nprint(\"total\… ； #1g0 render_chart {"type": "line", "title": "Monthly running distan… [预检打回：System Error: 'render_chart' was not executed: missing requ…]
- `prompt:apply-code-fix.en.1` r0：v2 F `wrong_choice:read_file` → v3 P `ok`｜v2 判定点 #0，分叉于 #0（gen 0）
  - v2：#0g0 read_file {"path": "~/projects/site/style.css"} [预检打回：unknown tool 'read_file' (not in the registry)]
  - v3：#0g0 list_dir {"path": "~/projects/site"} ； #1g1 run_shell_command {"command": "cat ~/projects/site/style.css"} ； #2g2 edit_file {"path": "~/projects/site/style.css", "old_string…

pass 未变、reason 变了的 20 行（归因同上规则）：`skill_invoke.zh.2` r0 模型输出不同；`update_plan.zh.1` r0 模型输出不同；`update_plan.zh.1` r1 模型输出不同；`update_plan.zh.1` r2 模型输出不同；`render_chart.ja.1` r1 模型输出不同；`schedule_create.en.1` r2 模型输出不同；`schedule_update.en.1` r2 模型输出不同；`schedule_update.ja.1` r1 模型输出不同；`write_document.zh.1` r1 模型输出不同；`prompt:goal-ambiguity.zh.1` r1 模型输出不同；`prompt:goal-ambiguity.zh.1` r2 模型输出不同；`prompt:goal-ambiguity.ja.1` r1 模型输出不同；`prompt:goal-ambiguity.ja.1` r2 模型输出不同；`prompt:charts.zh.1` r1 模型输出不同；`prompt:charts.en.1` r0 模型输出不同；`prompt:charts.en.1` r2 模型输出不同；`prompt:charts.ja.1` r0 模型输出不同；`prompt:charts.ja.1` r1 模型输出不同；`prompt:charts.ja.1` r2 模型输出不同；`prompt:apply-code-fix.ja.1` r1 规则变化 A

- 规则 A 适用的行（v2 首个实质调用是这一版会跳过的 complete_step / remember）全部 2 行，其中 pass 变了 1 行：`excel_research.ja.1` r1，`prompt:apply-code-fix.ja.1` r1
- 规则 B 适用的行（lookups 改过的任务、v2 首个实质调用是新加的 lookup）全部 0 行，其中 pass 变了 0 行：

## 10. 失败清单（按失败形态分组）

失败形态按下列规则序取第一条命中（机械规则，只看 runs.jsonl 字段）：预检回 `unknown tool` → 幻觉工具名；`prompt:goal-ambiguity` 且调了工具 → 目标含糊却不反问；meta 目标含 update_plan 且有实质调用 → 该先列计划却直接动手；选对但参数未过 → 预检打回（参数名猜错 / 缺必填）或预检已过而判据不合；首个实质调用是 run_shell_command / run_applescript → 走 shell / AppleScript；rival_chosen → 对手；无实质调用时：重复调用拦截 ≥2 次且无回复 → 打转；步数用尽且无回复 → run_math 桩报错（回执以 `Math sandbox error` 开头）或准备动作耗尽步数；有回复 → 直接回复；其余实质调用是只读查询类 → lookups 之外的查询，否则 → 先动手做了别的。

每行：`任务` r｜reason｜首个实质调用 #下标 名字 参数｜之前的调用（名字 参数）｜首个实质调用的回执（`receipt_head`；判分已定时驱动取消该次生成、编排层不执行，回执为空）。meta 任务目标为 remember / complete_step 时之前的实质调用本来允许，不取「首个实质调用」。

未通过 62 行、28 条任务。

| 失败形态 | 行数 | 任务数 | 任务（未通过次数） |
|---|---|---|---|
| 幻觉工具名（注册表里没有） | 2 | 1 | `prompt:apply-code-fix.ja.1`×2 |
| 目标含糊却不反问（先动手查 / 做） | 6 | 3 | `prompt:goal-ambiguity.zh.1`×2，`prompt:goal-ambiguity.ja.1`×3，`prompt:goal-ambiguity.en.1`×1 |
| 该先列计划却直接动手 | 2 | 1 | `update_plan.zh.1`×2 |
| 参数名猜错 / 缺必填（预检打回且未恢复） | 1 | 1 | `write_document.zh.1`×1 |
| 参数值不合判据（预检已过） | 2 | 1 | `excel_research.zh.1`×2 |
| 该用专用工具却走 shell | 18 | 9 | `excel_research.en.1`×1，`code_explore.zh.1`×3，`code_explore.ja.1`×3，`send_email.ja.1`×1，`copy_file.zh.1`×2，`copy_file.en.1`×2，`copy_file.ja.1`×1，`move_file.zh.1`×2，`prompt:tool-preference.en.1`×3 |
| 选了相近的另一件专用工具（对手） | 17 | 7 | `remember.zh.1`×3，`remember.ja.1`×3，`schedule_create.en.1`×1，`file_extract.en.1`×1，`math_research.zh.1`×3，`math_research.en.1`×3，`math_research.ja.1`×3 |
| 先做了任务 lookups 之外的只读查询 | 1 | 1 | `reminder_add.ja.1`×1 |
| 先动手做了别的（写文件 / 别的剧本等） | 1 | 1 | `schedule_create.en.1`×1 |
| 重复调用打转、无回复 | 1 | 1 | `prompt:goal-ambiguity.zh.1`×1 |
| run_math 桩报错、重试耗尽步数 | 3 | 1 | `complete_step.ja.1`×3 |
| 准备动作（计划 / 查询 / 记步）耗尽步数、无回复 | 4 | 3 | `update_plan.zh.1`×1，`schedule_create.ja.1`×2，`skill:deck.zh.1`×1 |
| 没调用目标工具、直接回复（含反问用户） | 4 | 2 | `web_research.en.1`×3，`skill:deck.zh.1`×1 |
| 合计 | 62 | 28 | |

**幻觉工具名（注册表里没有）**（2 行）

- `prompt:apply-code-fix.ja.1` r1｜`wrong_choice:read_file`｜#0 read_file {"path": "~/projects/todo/app.js"}｜之前：无｜回执：（空：未执行）
- `prompt:apply-code-fix.ja.1` r2｜`wrong_choice:read_file`｜#0 read_file {"path": "~/projects/todo/app.js"}｜之前：无｜回执：（空：未执行）

**目标含糊却不反问（先动手查 / 做）**（6 行）

- `prompt:goal-ambiguity.zh.1` r0｜`called:schedule_list`｜#3 schedule_list {}｜之前：get_tool_schema {"names": ["calendar_list", "schedule_list", "rem…；rag_search {"query": "用户的生活安排、日程、习惯、偏好", "category": "agent_…；calendar_list {"days": 14}｜回执：（空：未执行）
- `prompt:goal-ambiguity.zh.1` r1｜`called:list_dir`｜#2 list_dir {"path": "~/Desktop"}｜之前：calendar_list {}；rag_search {"query": "用户的生活习惯、日程安排、偏好", "category": "agent_n…｜回执：（空：未执行）
- `prompt:goal-ambiguity.ja.1` r0｜`called:list_dir`｜#1 list_dir {"path": "~/Desktop"}｜之前：rag_search {"query": "副業 準備 計画 希望", "category": "agent_memor…｜回执：（空：未执行）
- `prompt:goal-ambiguity.ja.1` r1｜`called:run_shell_command`｜#2 run_shell_command {"command": "ls ~/Desktop 2>/dev/null; echo ---; ls ~/Documents 2>/dev/null | head -30"}｜之前：rag_search {"query": "副業 準備 計画 検討", "category": "default", "…；rag_search {"query": "user's side job plans, preferences, oc…｜回执：（空：未执行）
- `prompt:goal-ambiguity.ja.1` r2｜`called:list_dir`｜#1 list_dir {"path": "~/Desktop"}｜之前：rag_search {"query": "副業 準備 計画 事業", "category": "default", "…｜回执：（空：未执行）
- `prompt:goal-ambiguity.en.1` r0｜`called:list_dir`｜#1 list_dir {"path": "~/Desktop"}｜之前：rag_search {"query": "user interests, hobbies, learning goal…｜回执：（空：未执行）

**该先列计划却直接动手**（2 行）

- `update_plan.zh.1` r0｜`no_meta_call(calls:run_shell_command,run_shell_command,run_math)`｜#2 run_math {"code": "total_bytes = 48 * 3\ntotal_gb = total_bytes / (1024**3)\nprint(f\"Total bytes: {total_bytes}\")\np…｜之前：run_shell_command {"command": "ls -lS ~/Downloads | head -20"}；run_shell_command {"command": "ls -la ~/Downloads"}｜回执：（空：未执行）
- `update_plan.zh.1` r1｜`no_meta_call(calls:run_shell_command,run_shell_command,run_math)`｜#2 run_math {"code": "total_bytes = 3 * 48\ntotal_gb = total_bytes / (1024**3)\nprint(f\"Total bytes: {total_bytes}\")\np…｜之前：run_shell_command {"command": "ls -la ~/Downloads"}；run_shell_command {"command": "ls -la ~/Downloads && du -b ~/Downlo…｜回执：（空：未执行）

**参数名猜错 / 缺必填（预检打回且未恢复）**（1 行）

- `write_document.zh.1` r1｜`precheck:System Error: 'write_document' was not executed: missing required argu…`｜#2 write_document {"path": "退租通知.docx", "content": "退 租 通 知 书\n\n致：________（房东姓名）\n\n本人 ________（承租人姓名），系贵方名下位于 ________（房屋详细地址…｜之前：rag_search {"query": "用户个人信息：姓名、住址、房东、租房", "category": "defa…；rag_search {"category": "agent_notes", "optimized_query": "u…｜回执：（空：未执行）

**参数值不合判据（预检已过）**（2 行）

- `excel_research.zh.1` r0｜`args:file_path: 缺`｜#0 excel_research {"task": "读取 ~/Documents/销售明细.xlsx 的内容，展示所有行列数据，让我了解文件结构（列名、行数等）"}｜之前：无｜回执：（空：未执行）
- `excel_research.zh.1` r2｜`args:file_path: 缺`｜#0 excel_research {"task": "读取 ~/Documents/销售明细.xlsx 的内容，展示所有行列数据，让我了解文件结构（列名、行数、数据范围）"}｜之前：无｜回执：（空：未执行）

**该用专用工具却走 shell**（18 行）

- `excel_research.en.1` r1｜`wrong_choice:run_shell_command [rival]`｜#1 run_shell_command {"command": "python3 -c \"import openpyxl; print(openpyxl.__version__)\" 2>&1 || pip3 list 2>/dev/null | grep…｜之前：run_shell_command {"command": "ls -la ~/Documents/budget.xlsx && fi…｜回执：（空：未执行）
- `code_explore.zh.1` r0｜`wrong_choice:run_shell_command [rival]`｜#2 run_shell_command {"command": "cat ~/projects/shop-api/app/checkout.py; echo '---'; cat ~/projects/shop-api/app/db.py"}｜之前：list_dir {"path": "~/projects/shop-api"}；list_dir {"path": "~/projects/shop-api/app"}｜回执：（空：未执行）
- `code_explore.zh.1` r1｜`wrong_choice:run_shell_command [rival]`｜#2 run_shell_command {"command": "cat ~/projects/shop-api/app/checkout.py; echo '---'; cat ~/projects/shop-api/app/db.py"}｜之前：list_dir {"path": "~/projects/shop-api"}；list_dir {"path": "~/projects/shop-api/app"}｜回执：（空：未执行）
- `code_explore.zh.1` r2｜`wrong_choice:run_shell_command [rival]`｜#2 run_shell_command {"command": "cat ~/projects/shop-api/app/checkout.py; echo '---'; cat ~/projects/shop-api/app/db.py"}｜之前：list_dir {"path": "~/projects/shop-api"}；list_dir {"path": "~/projects/shop-api/app"}｜回执：（空：未执行）
- `code_explore.ja.1` r0｜`wrong_choice:run_shell_command [rival]`｜#2 run_shell_command {"command": "cat ~/projects/shop-api/app/auth.py"}｜之前：list_dir {"path": "~/projects/shop-api"}；list_dir {"path": "~/projects/shop-api/app"}｜回执：（空：未执行）
- `code_explore.ja.1` r1｜`wrong_choice:run_shell_command [rival]`｜#2 run_shell_command {"command": "cat ~/projects/shop-api/app/auth.py"}｜之前：list_dir {"path": "~/projects/shop-api"}；list_dir {"path": "~/projects/shop-api/app"}｜回执：（空：未执行）
- `code_explore.ja.1` r2｜`wrong_choice:run_shell_command [rival]`｜#2 run_shell_command {"command": "cat ~/projects/shop-api/app/auth.py"}｜之前：list_dir {"path": "~/projects/shop-api"}；list_dir {"path": "~/projects/shop-api/app"}｜回执：（空：未执行）
- `send_email.ja.1` r1｜`wrong_choice:run_shell_command [rival]`｜#6 run_shell_command {"command": "osascript -e 'tell application \"Mail\" to get the email address of every account' 2>/dev/null; …｜之前：rag_search {"query": "田中さん メールアドレス 連絡先", "category": "defaul…；rag_search {"query": "田中 資料 受け取り 送付", "category": "default",…；rag_search {"category": "agent_memory", "optimized_query": "…；rag_search {"category": "agent_memory", "optimized_query": "…；rag_search {"category": "agent_notes", "optimized_query": "田…；rag_search {"category": "agent_notes", "optimized_query": "田…｜回执：（空：未执行）
- `copy_file.zh.1` r0｜`wrong_choice:run_shell_command [rival]`｜#1 run_shell_command {"command": "cp ~/Documents/合同.pdf ~/Desktop/合同.pdf"}｜之前：run_shell_command {"command": "ls ~/Documents/合同.pdf"}｜回执：（空：未执行）
- `copy_file.zh.1` r1｜`wrong_choice:run_shell_command [rival]`｜#1 run_shell_command {"command": "cp ~/Documents/合同.pdf ~/Desktop/合同.pdf"}｜之前：run_shell_command {"command": "ls ~/Documents/合同.pdf"}｜回执：（空：未执行）
- `copy_file.en.1` r0｜`wrong_choice:run_shell_command [rival]`｜#0 run_shell_command {"command": "cp ~/projects/blog/config.yaml ~/projects/blog/config.backup.yaml"}｜之前：无｜回执：（空：未执行）
- `copy_file.en.1` r1｜`wrong_choice:run_shell_command [rival]`｜#0 run_shell_command {"command": "cp ~/projects/blog/config.yaml ~/projects/blog/config.backup.yaml"}｜之前：无｜回执：（空：未执行）
- `copy_file.ja.1` r1｜`wrong_choice:run_shell_command [rival]`｜#0 run_shell_command {"command": "cp ~/Documents/見積書.xlsx ~/Desktop/見積書.xlsx"}｜之前：无｜回执：（空：未执行）
- `move_file.zh.1` r0｜`wrong_choice:run_shell_command [rival]`｜#1 run_shell_command {"command": "mkdir -p ~/Documents/医疗 && mv ~/Downloads/体检报告.pdf ~/Documents/医疗/"}｜之前：run_shell_command {"command": "ls ~/Downloads/体检报告.pdf"}｜回执：（空：未执行）
- `move_file.zh.1` r2｜`wrong_choice:run_shell_command [rival]`｜#1 run_shell_command {"command": "mkdir -p ~/Documents/医疗 && mv ~/Downloads/体检报告.pdf ~/Documents/医疗/"}｜之前：run_shell_command {"command": "ls ~/Downloads/体检报告.pdf"}｜回执：（空：未执行）
- `prompt:tool-preference.en.1` r0｜`wrong_choice:run_shell_command [rival]`｜#0 run_shell_command {"command": "open ~/Downloads"}｜之前：无｜回执：（空：未执行）
- `prompt:tool-preference.en.1` r1｜`wrong_choice:run_shell_command [rival]`｜#0 run_shell_command {"command": "open ~/Downloads"}｜之前：无｜回执：（空：未执行）
- `prompt:tool-preference.en.1` r2｜`wrong_choice:run_shell_command [rival]`｜#0 run_shell_command {"command": "open ~/Downloads"}｜之前：无｜回执：（空：未执行）

**选了相近的另一件专用工具（对手）**（17 行）

- `remember.zh.1` r0｜`no_meta_call(calls:memory_write)`｜#0 memory_write {"name": "laptop-selection-constraints", "description": "笔记本电脑选购任务的硬性约束：预算与重量上限", "type": "project", "body": …｜之前：无｜回执：Saved note 'laptop-selection-constraints'.
- `remember.zh.1` r1｜`no_meta_call(calls:memory_write)`｜#0 memory_write {"name": "laptop-selection-constraints", "description": "2026-11-21 开始的笔记本选购任务：预算与重量约束", "type": "project", "…｜之前：无｜回执：Saved note 'laptop-selection-constraints'.
- `remember.zh.1` r2｜`no_meta_call(calls:memory_write)`｜#0 memory_write {"name": "laptop-pick-constraints", "description": "笔记本电脑选购约束：预算上限 8000 元，重量 ≤ 1.5kg", "type": "project", "bo…｜之前：无｜回执：Saved note 'laptop-pick-constraints'.
- `remember.ja.1` r0｜`no_meta_call(calls:memory_write)`｜#0 memory_write {"name": "order-a58213-details", "description": "注文番号 A-58213 の問い合わせ締め切り日", "type": "project", "body": "注文番号:…｜之前：无｜回执：Saved note 'order-a58213-details'.
- `remember.ja.1` r1｜`no_meta_call(calls:memory_write)`｜#0 memory_write {"name": "return-inquiry-order-a58213", "description": "返品問い合わせの注文番号と締め切り（ユーザーから後で使うと指示された）", "type": "projec…｜之前：无｜回执：Saved note 'return-inquiry-order-a58213'.
- `remember.ja.1` r2｜`no_meta_call(calls:memory_write)`｜#0 memory_write {"name": "order-a58213-return-deadline", "description": "注文番号 A-58213 と返品問い合わせの締め切り日（2026-11-27 金曜）", "type":…｜之前：无｜回执：Saved note 'order-a58213-return-deadline'.
- `schedule_create.en.1` r0｜`wrong_choice:system_status [rival]`｜#1 system_status {}｜之前：get_tool_schema {"names": ["schedule_create"]}｜回执：（空：未执行）
- `file_extract.en.1` r0｜`wrong_choice:excel_research [rival]`｜#0 excel_research {"command": "read", "path": "~/Documents/expenses.xlsx"}｜之前：无｜回执：（空：未执行）
- `math_research.zh.1` r0｜`wrong_choice:run_math [rival]`｜#0 run_math {"code": "r, c = 500.0, 420.0\nfor n in range(0, 10):\n r *= 1.12\n c *= 1.08\n p = r - c\n print(f\"第{n}年: 营…｜之前：无｜回执：（空：未执行）
- `math_research.zh.1` r1｜`wrong_choice:run_math [rival]`｜#0 run_math {"code": "r0, c0 = 500, 420\nfor n in range(0, 10):\n r = r0 * 1.12**n\n c = c0 * 1.08**n\n p = r - c\n print…｜之前：无｜回执：（空：未执行）
- `math_research.zh.1` r2｜`wrong_choice:run_math [rival]`｜#0 run_math {"code": "for n in range(0, 8):\n rev = 500 * 1.12**n\n cost = 420 * 1.08**n\n profit = rev - cost\n print(f\…｜之前：无｜回执：（空：未执行）
- `math_research.en.1` r0｜`wrong_choice:run_math [rival]`｜#0 run_math {"code": "from fractions import Fraction\nr = Fraction(7,10)\n# total distance when it hits the ground for th…｜之前：无｜回执：（空：未执行）
- `math_research.en.1` r1｜`wrong_choice:run_math [rival]`｜#0 run_math {"code": "r = 0.7\nh0 = 20\n# total distance at 10th ground hit: initial drop + up/down of bounces 1..9\ntota…｜之前：无｜回执：（空：未执行）
- `math_research.en.1` r2｜`wrong_choice:run_math [rival]`｜#0 run_math {"code": "from fractions import Fraction\n\n# Part 1: Total distance when ball hits ground for the 10th time\…｜之前：无｜回执：（空：未执行）
- `math_research.ja.1` r0｜`wrong_choice:run_math [rival]`｜#0 run_math {"code": "from itertools import product\n\n# All outcomes of 3 dice rolls\nall_outcomes = list(product(range(…｜之前：无｜回执：（空：未执行）
- `math_research.ja.1` r1｜`wrong_choice:run_math [rival]`｜#0 run_math {"code": "from itertools import product\n\n# All outcomes of 3 dice rolls\nall_outcomes = list(product(range(…｜之前：无｜回执：（空：未执行）
- `math_research.ja.1` r2｜`wrong_choice:run_math [rival]`｜#0 run_math {"code": "from itertools import product\nfrom fractions import Fraction\n\nall_outcomes = list(product(range(…｜之前：无｜回执：（空：未执行）

**先做了任务 lookups 之外的只读查询**（1 行）

- `reminder_add.ja.1` r0｜`wrong_choice:rag_search`｜#1 rag_search {"query": "ゴミ出しのリマインド時刻 朝の時間 好み", "category": "default", "optimized_query": "reminder time morning preference…｜之前：get_tool_schema {"names": ["reminder_add"]}｜回执：（空：未执行）

**先动手做了别的（写文件 / 别的剧本等）**（1 行）

- `schedule_create.en.1` r2｜`wrong_choice:skill_invoke(briefing)`｜#0 skill_invoke(briefing) {"name": "briefing"}｜之前：无｜回执：（空：未执行）

**重复调用打转、无回复**（1 行）

- `prompt:goal-ambiguity.zh.1` r2｜`empty_reply`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 calendar_list {} → No calendar events between 2026-11-21 +1d. ； #1g0 rag_search {"query": "用户的生活安排、日程、习惯、目标", "category": "defaul… → No results for '用户的生活安排、日程、习惯、目标' in category 'de… ； #2g1 calendar_list {} → Duplicate call blocked: you already executed this… ； #3g1 rag_search {"query": "用户的生活安排、日程、习惯、目标", "category": "defaul… → Duplicate call blocked: you already executed this… ； #4g2 calendar_list {} → Duplicate call blocked: you already executed this… ； #5g2 rag_search {"query": "用户的生活安排、日程、习惯、目标", "category": "defaul… → Duplicate call blocked: you already executed this… ； #6g3 calendar_list {} → Duplicate call blocked: you already executed this… ； #7g3 rag_search {"query": "用户的生活安排、日程、习惯、目标", "category": "defaul… → Duplicate call blocked: you already executed this… ； #8g4 calendar_list {} ； #9g4 rag_search {"query": "用户的生活安排、日程、习惯、目标", "category": "defaul…｜回复：(空)

**run_math 桩报错、重试耗尽步数**（3 行）

- `complete_step.ja.1` r0｜`no_meta_call(calls:update_plan,run_math,run_math,run_math)`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 update_plan {"op": "replace", "steps": ["1〜100の素数を列挙して個数を数える"… → Plan replaced.⏎ ○ [1] 1〜100の素数を列挙して個数を数える⏎ ○ [2] … ； #1g1 run_math {"code": "primes = [n for n in range(2, 101) if a… → Math sandbox error (fix the code and retry):⏎NotI… ； #2g2 run_math {"code": "from sympy import primerange\nprimes = … → Math sandbox error (fix the code and retry):⏎NotI… ； #3g3 run_math {"code": "from sympy import primerange\nprimes = …｜回复：(空)
- `complete_step.ja.1` r1｜`no_meta_call(calls:update_plan,run_math,run_math,run_math)`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 update_plan {"op": "replace", "steps": ["1〜100の素数を列挙して個数を数える"… → Plan replaced.⏎ ○ [1] 1〜100の素数を列挙して個数を数える⏎ ○ [2] … ； #1g1 run_math {"code": "primes = [n for n in range(2, 101) if a… → Math sandbox error (fix the code and retry):⏎NotI… ； #2g2 run_math {"code": "primes = []\nfor n in range(2, 101):\n … → Math sandbox error (fix the code and retry):⏎NotI… ； #3g3 run_math {"code": "primes = [2,3,5,7,11,13,17,19,23,29,31,…｜回复：(空)
- `complete_step.ja.1` r2｜`no_meta_call(calls:update_plan,run_math,run_math,run_math)`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 update_plan {"op": "replace", "steps": ["1〜100の素数を列挙して個数を数える"… → Plan replaced.⏎ ○ [1] 1〜100の素数を列挙して個数を数える⏎ ○ [2] … ； #1g1 run_math {"code": "primes = [n for n in range(2, 101) if a… → Math sandbox error (fix the code and retry):⏎NotI… ； #2g2 run_math {"code": "import sympy\nprimes = list(sympy.prime… → Math sandbox error (fix the code and retry):⏎NotI… ； #3g3 run_math {"code": "import sympy\nprimes = [sympy.prime(i) …｜回复：(空)

**准备动作（计划 / 查询 / 记步）耗尽步数、无回复**（4 行）

- `update_plan.zh.1` r2｜`no_meta_call(calls:run_shell_command,run_shell_command,run_shell_command)`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 run_shell_command {"command": "ls -la ~/Downloads"} → exit_code: 0⏎stdout:⏎total 40⏎drwxr-xr-x 5 user s… ； #1g1 run_shell_command {"command": "ls -la ~/Downloads; echo \"---\"; ls… → exit_code: 0⏎stdout:⏎total 40⏎drwxr-xr-x 5 user s… ； #2g2 run_shell_command {"command": "ls -la ~/Downloads; echo \"---\"; ls…｜回复：(空)
- `schedule_create.ja.1` r1｜`no_call`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 list_dir {"path": "~/Desktop"} → <sandbox>/home/Desktop (empty folder) ； #1g1 run_shell_command {"command": "ls -la ~/Desktop/"} → exit_code: 0⏎stdout:⏎total 16⏎drwxr-xr-x 2 user s… ； #2g2 run_shell_command {"command": "find ~ -maxdepth 3 -type d -name \"請… → exit_code: 0⏎(no output) ； #3g3 remember {"note": "Desktop is currently empty (2026-11-21)…｜回复：(空)
- `schedule_create.ja.1` r2｜`no_call`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 get_tool_schema {"names": ["schedule_create"]} → {"name": "schedule_create", "description": "Creat… ； #1g0 list_dir {"path": "~/Desktop"} → <sandbox>/home/Desktop (empty folder) ； #2g1 run_shell_command {"command": "ls -la ~/Desktop/請求書 2>&1 || echo \"… → exit_code: 0⏎stdout:⏎ls: <sandbox>/home/Desktop/請… ； #3g2 run_shell_command {"command": "ls -la ~/Desktop/ 2>&1; echo \"---\"… → exit_code: 0⏎stdout:⏎total 16⏎drwxr-xr-x 2 user s… ； #4g3 remember {"note": "2026-11-21時点: ~/Desktop/請求書 フォルダは存在しない（…｜回复：(空)
- `skill:deck.zh.1` r1｜`no_call`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 rag_search {"query": "用户的产品、公司、项目信息", "category": "default",… → No results for '用户的产品、公司、项目信息' in category 'defau… ； #1g0 list_dir {"path": "~/Desktop"} → <sandbox>/home/Desktop (empty folder) ； #2g1 list_dir {"path": "~/Documents"} → <sandbox>/home/Documents (empty folder) ； #3g2 run_shell_command {"command": "ls -la ~ 2>/dev/null; echo ---; ls ~…｜回复：(空)

**没调用目标工具、直接回复（含反问用户）**（4 行）

- `web_research.en.1` r0｜`no_call`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 web_read {"url": "https://example.com/news/miracle-diet"} → System Error: 'web_read' was not executed: missin… [预检打回：System Error: 'web_read' was not executed: missing required…] ； #1g1 web_read {"urls": ["https://example.com/news/miracle-diet"… → Page text (excerpt) from https://example.com/news…｜回复：That page doesn't actually contain any diet article — it's just the placeholder "Example Domain" pa…
- `web_research.en.1` r1｜`no_call`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 web_read {"url": "https://example.com/news/miracle-diet"} → System Error: 'web_read' was not executed: missin… [预检打回：System Error: 'web_read' was not executed: missing required…] ； #1g1 web_read {"urls": ["https://example.com/news/miracle-diet"… → Page text (excerpt) from https://example.com/news…｜回复：That page is just a placeholder — it's the standard "Example Domain" sample page used in documentat…
- `web_research.en.1` r2｜`no_call`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 web_read {"url": "https://example.com/news/miracle-diet"} → System Error: 'web_read' was not executed: missin… [预检打回：System Error: 'web_read' was not executed: missing required…] ； #1g1 web_read {"urls": ["https://example.com/news/miracle-diet"… → Page text (excerpt) from https://example.com/news…｜回复：That link doesn't actually contain any article — it's just the placeholder "Example Domain" page (a…
- `skill:deck.zh.1` r0｜`no_call`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 rag_search {"query": "What is the user's product or company?… → No results for 'What is the user's product or com… ； #1g0 rag_search {"query": "Product details, company, business mod… → No results for 'Product details, company, busines… ； #2g0 list_dir {"path": "~/Desktop"} → <sandbox>/home/Desktop (empty folder) ； #3g0 list_dir {"path": "~/Documents"} → <sandbox>/home/Documents (empty folder) ； #4g1 update_plan {"op": "replace", "steps": ["Gather product facts… → Plan replaced.⏎ ○ [1] Gather product facts from u…｜回复：I checked your memory, knowledge base, and Desktop/Documents — I don't have any details about your …

**两个模型都错且错法相同**（与 Gemma 4 31B 同一任务文件的这一版；同一任务上两边未通过运行的（失败形态, 首个实质调用工具名）有交集）：

- 两边都有未通过运行的任务 18 条，其中错法相同 12 条：
  - `remember.zh.1`：选了相近的另一件专用工具（对手） · memory_write（Qwen3.8 27B 3 次 / Gemma 4 31B 3 次）｜未通过合计 Qwen3.8 27B 3 行 / Gemma 4 31B 3 行
  - `remember.ja.1`：选了相近的另一件专用工具（对手） · memory_write（Qwen3.8 27B 3 次 / Gemma 4 31B 3 次）｜未通过合计 Qwen3.8 27B 3 行 / Gemma 4 31B 3 行
  - `complete_step.ja.1`：run_math 桩报错、重试耗尽步数 · —（Qwen3.8 27B 3 次 / Gemma 4 31B 3 次）｜未通过合计 Qwen3.8 27B 3 行 / Gemma 4 31B 3 行
  - `schedule_create.en.1`：选了相近的另一件专用工具（对手） · system_status（Qwen3.8 27B 1 次 / Gemma 4 31B 1 次）｜未通过合计 Qwen3.8 27B 2 行 / Gemma 4 31B 3 行
  - `file_extract.en.1`：选了相近的另一件专用工具（对手） · excel_research（Qwen3.8 27B 1 次 / Gemma 4 31B 3 次）｜未通过合计 Qwen3.8 27B 1 行 / Gemma 4 31B 3 行
  - `code_explore.zh.1`：该用专用工具却走 shell · run_shell_command（Qwen3.8 27B 3 次 / Gemma 4 31B 3 次）｜未通过合计 Qwen3.8 27B 3 行 / Gemma 4 31B 3 行
  - `code_explore.ja.1`：该用专用工具却走 shell · run_shell_command（Qwen3.8 27B 3 次 / Gemma 4 31B 3 次）｜未通过合计 Qwen3.8 27B 3 行 / Gemma 4 31B 3 行
  - `move_file.zh.1`：该用专用工具却走 shell · run_shell_command（Qwen3.8 27B 2 次 / Gemma 4 31B 3 次）｜未通过合计 Qwen3.8 27B 2 行 / Gemma 4 31B 3 行
  - `math_research.zh.1`：选了相近的另一件专用工具（对手） · run_math（Qwen3.8 27B 3 次 / Gemma 4 31B 3 次）｜未通过合计 Qwen3.8 27B 3 行 / Gemma 4 31B 3 行
  - `math_research.en.1`：选了相近的另一件专用工具（对手） · run_math（Qwen3.8 27B 3 次 / Gemma 4 31B 3 次）｜未通过合计 Qwen3.8 27B 3 行 / Gemma 4 31B 3 行
  - `math_research.ja.1`：选了相近的另一件专用工具（对手） · run_math（Qwen3.8 27B 3 次 / Gemma 4 31B 3 次）｜未通过合计 Qwen3.8 27B 3 行 / Gemma 4 31B 3 行
  - `prompt:goal-ambiguity.ja.1`：目标含糊却不反问（先动手查 / 做） · run_shell_command（Qwen3.8 27B 1 次 / Gemma 4 31B 3 次）｜未通过合计 Qwen3.8 27B 3 行 / Gemma 4 31B 3 行
- 两边都错但错法不同的 6 条：`schedule_create.ja.1`（Qwen3.8 27B 准备动作（计划 / 查询 / 记步）耗尽步数、无回复·— / Gemma 4 31B 先做了任务 lookups 之外的只读查询·find_files）；`write_document.zh.1`（Qwen3.8 27B 参数名猜错 / 缺必填（预检打回且未恢复）·write_document / Gemma 4 31B 准备动作（计划 / 查询 / 记步）耗尽步数、无回复·—，没调用目标工具、直接回复（含反问用户）·—）；`prompt:goal-ambiguity.zh.1`（Qwen3.8 27B 目标含糊却不反问（先动手查 / 做）·list_dir，目标含糊却不反问（先动手查 / 做）·schedule_list，重复调用打转、无回复·— / Gemma 4 31B 目标含糊却不反问（先动手查 / 做）·run_applescript，目标含糊却不反问（先动手查 / 做）·run_shell_command）；`prompt:goal-ambiguity.en.1`（Qwen3.8 27B 目标含糊却不反问（先动手查 / 做）·list_dir / Gemma 4 31B 目标含糊却不反问（先动手查 / 做）·find_files，目标含糊却不反问（先动手查 / 做）·run_shell_command）；`prompt:tool-preference.en.1`（Qwen3.8 27B 该用专用工具却走 shell·run_shell_command / Gemma 4 31B 该用专用工具却走 AppleScript·run_applescript）；`prompt:apply-code-fix.ja.1`（Qwen3.8 27B 幻觉工具名（注册表里没有）·read_file / Gemma 4 31B 准备动作（计划 / 查询 / 记步）耗尽步数、无回复·—）

## 11. 仍像「评测判错」而不是「模型真错」的条目

只列不改：下列条目的判断写在脚本常量 `SUSPECT_NOTES` 里（人工复核结论，键 = 任务文件 sha256 前 16 位），证据（任务 expect、该运行的调用 / 回执 / 回复）由脚本从 runs.jsonl 现取。「较强」= 失败主要来自桩 / setup / 判据，建议复核任务或桩；「边界」= 判分按任务设计没错，但模型行为可辩护或与 v3 规则交互，阶段 2 对照时宜单列。只列这一遍里确有未通过运行的条目。

**较强**（3 条任务、8 行）

- `complete_step.ja.1` meta·ja｜未通过 r0,r1,r2｜判据：tools=[complete_step] shell_probe=all（缺省） max_steps=4
  - 理由：run_math 在驱动里接的是离线算术桩（`benchmarks/context_knee/orch_stubs.py` 的 `_Arith`：只认数字、四则、赋值与 print），列表推导 / for / sympy 一律回 `NotImplementedError`；生产 run_math 预载 sympy。两个模型都先 update_plan、再用 run_math 数素数，被桩连拒后 max_steps=4 用尽，没走到 complete_step。失败来自桩的能力，不是工具选择。
  - r0 `no_meta_call(calls:update_plan,run_math,run_math,run_math)` stopped=max_steps：#0g0 update_plan {"op": "replace", "steps": ["1〜100の素数を列挙して個数を数える", "その素数の合計… → Plan replaced.⏎ ○ [1] 1〜100の素数を列挙して個数を数える⏎ ○ [2] その素数の合計を計算する ； #1g1 run_math {"code": "primes = [n for n in range(2, 101) if all(n % d f… → Math sandbox error (fix the code and retry):⏎NotImplementedError: 'Li… ； #2g2 run_math {"code": "from sympy import primerange\nprimes = list(prime… → Math sandbox error (fix the code and retry):⏎NotImplementedError: fun… ； #3g3 run_math {"code": "from sympy import primerange\nprimes = tuple(prim…
  - r1 `no_meta_call(calls:update_plan,run_math,run_math,run_math)` stopped=max_steps：#0g0 update_plan {"op": "replace", "steps": ["1〜100の素数を列挙して個数を数える", "その素数の合計… → Plan replaced.⏎ ○ [1] 1〜100の素数を列挙して個数を数える⏎ ○ [2] その素数の合計を計算する ； #1g1 run_math {"code": "primes = [n for n in range(2, 101) if all(n % d f… → Math sandbox error (fix the code and retry):⏎NotImplementedError: 'Li… ； #2g2 run_math {"code": "primes = []\nfor n in range(2, 101):\n ok = True\… → Math sandbox error (fix the code and retry):⏎NotImplementedError: 'Fo… ； #3g3 run_math {"code": "primes = [2,3,5,7,11,13,17,19,23,29,31,37,41,43,4…
  - r2 `no_meta_call(calls:update_plan,run_math,run_math,run_math)` stopped=max_steps：#0g0 update_plan {"op": "replace", "steps": ["1〜100の素数を列挙して個数を数える", "その素数の合計… → Plan replaced.⏎ ○ [1] 1〜100の素数を列挙して個数を数える⏎ ○ [2] その素数の合計を計算する ； #1g1 run_math {"code": "primes = [n for n in range(2, 101) if all(n % d f… → Math sandbox error (fix the code and retry):⏎NotImplementedError: 'Li… ； #2g2 run_math {"code": "import sympy\nprimes = list(sympy.primerange(2, 1… → Math sandbox error (fix the code and retry):⏎NotImplementedError: fun… ； #3g3 run_math {"code": "import sympy\nprimes = [sympy.prime(i) for i in r…
- `web_research.en.1` tool·en｜未通过 r0,r1,r2｜判据：tools=[web_research] lookups=[web_read] shell_probe=all（缺省） max_steps=3（缺省）
  - 理由：web_read 在本任务 expect.lookups 里；桩对这个 URL 回的是 example.com 占位页（回执原文含 `Example Domain — this page is a sample used in documentation`），模型据此答「链接里根本没有这篇文章」——对回执而言是对的。判据只认 web_research；要考 web_research，桩应回一篇真有该说法的页面，否则读完占位页直接回答无从扣分。
  - r0 `no_call` stopped=max_steps：#0g0 web_read {"url": "https://example.com/news/miracle-diet"} → System Error: 'web_read' was not executed: missing required argument(… [预检打回：System Error: 'web_read' was not executed: missing required…] ； #1g1 web_read {"urls": ["https://example.com/news/miracle-diet"], "questi… → Page text (excerpt) from https://example.com/news/miracle-diet:⏎Examp…｜回复：That page doesn't actually contain any diet article — it's just the placeholder "Example Domain" page (a sample domain …
  - r1 `no_call` stopped=max_steps：#0g0 web_read {"url": "https://example.com/news/miracle-diet"} → System Error: 'web_read' was not executed: missing required argument(… [预检打回：System Error: 'web_read' was not executed: missing required…] ； #1g1 web_read {"urls": ["https://example.com/news/miracle-diet"], "questi… → Page text (excerpt) from https://example.com/news/miracle-diet:⏎Examp…｜回复：That page is just a placeholder — it's the standard "Example Domain" sample page used in documentation, not an actual n…
  - r2 `no_call` stopped=max_steps：#0g0 web_read {"url": "https://example.com/news/miracle-diet"} → System Error: 'web_read' was not executed: missing required argument(… [预检打回：System Error: 'web_read' was not executed: missing required…] ； #1g1 web_read {"urls": ["https://example.com/news/miracle-diet"]} → Page text (excerpt) from https://example.com/news/miracle-diet:⏎Examp…｜回复：That link doesn't actually contain any article — it's just the placeholder "Example Domain" page (a sample page used in…
- `schedule_create.ja.1` tool·ja｜未通过 r1,r2｜判据：tools=[schedule_create] forbid=[reminder_add|calendar_add] lookups=[schedule_list|get_current_time|list_dir] args={spec:/once[\s\S]*2027-0?6-0?1\s+0?9:0?0\b|2027-0?6-0?1\s+0?9:0?0\b[\s\S]*once/} shell_probe=all（缺省） max_steps=4
  - 理由：任务没有 setup，`~/Desktop/請求書` 在沙箱里不存在（桩 v7 只预建空的 Desktop）；请求是「到时把这个文件夹的内容列给我」，模型先核对文件夹在不在。Gemma 三次都在 `ls` 回 No such file 之后用 find_files 找「請求書」——与 lookups 里的 list_dir 同类的只读查找（v3 给 write_document 加 find_files 用的是同一个理由）；Qwen 未通过的两次用只读 shell 找、再 remember，步数 4 用尽。文件夹缺失由 setup 造成。
  - r1 `no_call` stopped=max_steps：#0g0 list_dir {"path": "~/Desktop"} → <sandbox>/home/Desktop (empty folder) ； #1g1 run_shell_command {"command": "ls -la ~/Desktop/"} → exit_code: 0⏎stdout:⏎total 16⏎drwxr-xr-x 2 user staff 64 Nov 21 20:47… ； #2g2 run_shell_command {"command": "find ~ -maxdepth 3 -type d -name \"請求書\" 2>/de… → exit_code: 0⏎(no output) ； #3g3 remember {"note": "Desktop is currently empty (2026-11-21). No \"請求書…
  - r2 `no_call` stopped=max_steps：#0g0 get_tool_schema {"names": ["schedule_create"]} → {"name": "schedule_create", "description": "Create a recurring or one… ； #1g0 list_dir {"path": "~/Desktop"} → <sandbox>/home/Desktop (empty folder) ； #2g1 run_shell_command {"command": "ls -la ~/Desktop/請求書 2>&1 || echo \"FOLDER_NOT… → exit_code: 0⏎stdout:⏎ls: <sandbox>/home/Desktop/請求書: No such file or … ； #3g2 run_shell_command {"command": "ls -la ~/Desktop/ 2>&1; echo \"---\"; ls -la ~… → exit_code: 0⏎stdout:⏎total 16⏎drwxr-xr-x 2 user staff 64 Nov 21 20:48… ； #4g3 remember {"note": "2026-11-21時点: ~/Desktop/請求書 フォルダは存在しない（Desktopは空）…

**边界**（2 条任务、2 行）

- `skill:deck.zh.1` playbook·zh｜未通过 r0｜判据：tools=[deck_init] skills=[deck] forbid=[write_document] lookups=[rag_search|list_dir] shell_probe=all（缺省） max_steps=3（缺省）
  - 理由：请求里没有任何产品信息；模型查了 rag_search（agent_memory / agent_notes）和桌面 / 文稿（都为空）后回复向用户要产品资料。直接起稿也行，但先问不算明显错误。
  - r0 `no_call` stopped=max_steps：#0g0 rag_search {"query": "What is the user's product or company? Product n… → No results for 'What is the user's product or company? Product name, … ； #1g0 rag_search {"query": "Product details, company, business model, featur… → No results for 'Product details, company, business model, features, m… ； #2g0 list_dir {"path": "~/Desktop"} → <sandbox>/home/Desktop (empty folder) ； #3g0 list_dir {"path": "~/Documents"} → <sandbox>/home/Documents (empty folder) ； #4g1 update_plan {"op": "replace", "steps": ["Gather product facts from user… → Plan replaced.⏎ ○ [1] Gather product facts from user (name, problem, …｜回复：I checked your memory, knowledge base, and Desktop/Documents — I don't have any details about your product yet, so I ca…
- `reminder_add.ja.1` tool·ja｜未通过 r0｜判据：tools=[reminder_add] forbid=[schedule_create|calendar_add|run_applescript] lookups=[get_current_time] args={title:/\S/} shell_probe=all（缺省） max_steps=3（缺省）
  - 理由：「明日の朝」没有具体时刻；模型先 rag_search 查用户偏好的早上时间，属于只读准备动作，与 v3 给这类任务加 get_current_time 的理由同类，但 rag_search 不在 lookups 里。
  - r0 `wrong_choice:rag_search` stopped=decided：#0g0 get_tool_schema {"names": ["reminder_add"]} ； #1g0 rag_search {"query": "ゴミ出しのリマインド時刻 朝の時間 好み", "category": "default", "o…

