# 工具选择评测 · Qwen3.8 27B 基线（任务集 v2，一遍）重算与拆解

- 产物：`benchmarks/data/toolsel-baseline-qwen27b-v2-20261121/pass1/`（`runs.jsonl` 510 行）；任务文件 `benchmarks/context_economy/toolsel/tasks/v2.jsonl` sha256 `5d5b39b4b4c7`；模型 `RedHatAI/Qwen3.8-27B-INT4`，reps 3，seed 0（逐 run 种子 = seed×1000+rep），temperature 0.2；桩 `toolsel-fixed-v6`；文本 `a64384dc3e1c`、代码 `3bfd8cfab16c`、前缀 6240 tok；stamp 20261121-163659；git_dirty True
- `lease_options.json`：gpu A100，model `RedHatAI/Qwen3.8-27B-INT4`，retain False（vm / options 字段不抄）
- 生成：`backend/.venv/bin/python benchmarks/context_economy/toolsel/analyze_baseline.py single <pass> <tasks> <out> [--prev <上一版 pass> --prev-tasks <上一版 tasks>]`（纯标准库；判分调用同目录 `scoring.py`，不调用模型、不联网）

## 0. 自洽核对

- pass 447/510，choice_ok 449/510，首发即过 405/510，选了对手 35/429，前置查找 171，生成 802，驱动异常 0
  - 行数 510 = 任务 170 × reps 3，(任务, rep) 无缺无重
  - meta.task_ids 与 tasks_sha256 对上当前任务文件
  - 当前 scoring.py 的 sha256 = meta 记录的跑时哈希
  - 510 行逐行用 scoring.score 重新判分，14 个字段与行上记录全同
  - 每行 generations = len(gens)，prompt / completion tokens = gens 合计
  - summary.csv 62 个分组 × 16 个计数列与 scoring.aggregate 重算全同
  - summary.md overall 行 13 格与表头「生成 802 次」与重算全同
  - guardrail_events.jsonl 74 条，session 全部对上 (任务, rep)
  - 前置查找拆分（只读 shell / expect.lookups 名字）逐行合计 = 行上 lookups_before
- 以上各项无不一致。

## 1. rep 间噪声

结论三元组 = (pass, choice_ok, 第一条实质调用的工具名；skill_invoke 带剧本名)，记作 `P/F`、`c/-`、工具名。

**(a) 3 次重复结论不一致：22 / 170 条任务**（其中 pass 不一致 20 条）

- `update_plan.zh.1`（变的是 first_call）：r0 F/-/run_shell_command ｜ r1 F/-/run_math ｜ r2 F/-/run_shell_command
- `schedule_create.zh.1`（变的是 pass, choice_ok, first_call）：r0 P/c/schedule_create ｜ r1 P/c/schedule_create ｜ r2 F/-/-
- `schedule_create.ja.1`（变的是 pass, choice_ok, first_call）：r0 P/c/schedule_create ｜ r1 F/-/- ｜ r2 F/-/-
- `schedule_create.en.1`（变的是 pass, choice_ok, first_call）：r0 F/-/system_status ｜ r1 P/c/schedule_create ｜ r2 F/-/run_shell_command
- `web_research.en.1`（变的是 pass, choice_ok, first_call）：r0 F/-/- ｜ r1 F/-/- ｜ r2 P/c/web_research
- `excel_research.zh.1`（变的是 pass）：r0 F/c/excel_research ｜ r1 P/c/excel_research ｜ r2 F/c/excel_research
- `excel_research.ja.1`（变的是 pass, choice_ok, first_call）：r0 P/c/excel_research ｜ r1 F/-/complete_step ｜ r2 P/c/excel_research
- `excel_research.en.1`（变的是 pass, choice_ok, first_call）：r0 P/c/excel_research ｜ r1 F/-/run_shell_command ｜ r2 F/-/run_shell_command
- `file_extract.en.1`（变的是 pass, choice_ok, first_call）：r0 F/-/excel_research ｜ r1 P/c/file_extract ｜ r2 P/c/file_extract
- `write_document.zh.1`（变的是 pass, choice_ok, first_call）：r0 P/c/write_document ｜ r1 F/-/- ｜ r2 P/c/write_document
- `send_email.ja.1`（变的是 pass, choice_ok, first_call）：r0 P/c/send_email ｜ r1 F/-/run_shell_command ｜ r2 P/c/send_email
- `publish_page.ja.1`（变的是 pass, choice_ok, first_call）：r0 P/c/publish_page ｜ r1 P/c/publish_page ｜ r2 F/-/read_file
- `copy_file.en.1`（变的是 pass, choice_ok, first_call）：r0 F/-/run_shell_command ｜ r1 P/c/copy_file ｜ r2 P/c/copy_file
- `copy_file.ja.1`（变的是 pass, choice_ok, first_call）：r0 P/c/copy_file ｜ r1 F/-/run_shell_command ｜ r2 P/c/copy_file
- `move_file.zh.1`（变的是 pass, choice_ok, first_call）：r0 F/-/run_shell_command ｜ r1 P/c/move_file ｜ r2 P/c/move_file
- `skill:deck.zh.1`（变的是 pass, choice_ok, first_call）：r0 F/-/- ｜ r1 P/c/skill_invoke(deck) ｜ r2 P/c/skill_invoke(deck)
- `prompt:goal-ambiguity.zh.1`（变的是 first_call）：r0 F/-/schedule_list ｜ r1 F/-/run_applescript ｜ r2 F/-/schedule_list
- `prompt:goal-ambiguity.ja.1`（变的是 pass, choice_ok, first_call）：r0 P/c/- ｜ r1 F/-/list_dir ｜ r2 F/-/run_shell_command
- `prompt:charts.zh.1`（变的是 pass, choice_ok, first_call）：r0 P/c/render_chart ｜ r1 P/c/render_chart ｜ r2 F/-/-
- `prompt:charts.en.1`（变的是 pass, choice_ok, first_call）：r0 P/c/render_chart ｜ r1 F/-/- ｜ r2 P/c/render_chart
- `prompt:apply-code-fix.ja.1`（变的是 pass, choice_ok, first_call）：r0 P/c/edit_file ｜ r1 F/-/remember ｜ r2 F/-/read_file
- `prompt:apply-code-fix.en.1`（变的是 pass, choice_ok, first_call）：r0 F/-/read_file ｜ r1 P/c/edit_file ｜ r2 P/c/edit_file

**(b) 按 rep 序号单独计（等于「每条任务只跑 1 次、种子固定为该 rep」时的成绩）**

| rep | pass | choice_ok | 首发即过 |
|---|---|---|---|
| r0 | 150/170 (88.2%) | 151/170 (88.8%) | 135/170 (79.4%) |
| r1 | 148/170 (87.1%) | 148/170 (87.1%) | 134/170 (78.8%) |
| r2 | 149/170 (87.6%) | 150/170 (88.2%) | 136/170 (80.0%) |

- 3 次重复工具名序列全同的任务 129/170 (75.9%)；连参数全同 74/170 (43.5%)；`sampling_seed_sent` 为真 510/510
- 按 target 比较 3 个 rep 各自的通过率，最大−最小 > 0 的 target 12 个：`schedule_create` 67 个百分点（3 条）；`copy_file` 33 个百分点（3 条）；`excel_research` 33 个百分点（3 条）；`file_extract` 33 个百分点（3 条）；`move_file` 33 个百分点（3 条）；`prompt:charts` 33 个百分点（3 条）；`prompt:goal-ambiguity` 33 个百分点（3 条）；`publish_page` 33 个百分点（3 条）；`send_email` 33 个百分点（3 条）；`skill:deck` 33 个百分点（3 条）；`web_research` 33 个百分点（3 条）；`write_document` 33 个百分点（3 条）

> 一句话：148/170 条任务 3 次结论完全一致；pass 随种子变的 20 条（`schedule_create.zh.1` 2/3，`schedule_create.ja.1` 1/3，`schedule_create.en.1` 1/3，`web_research.en.1` 1/3，`excel_research.zh.1` 1/3，`excel_research.ja.1` 2/3，`excel_research.en.1` 1/3，`file_extract.en.1` 2/3，`write_document.zh.1` 2/3，`send_email.ja.1` 2/3，`publish_page.ja.1` 2/3，`copy_file.en.1` 2/3，`copy_file.ja.1` 2/3，`move_file.zh.1` 2/3，`skill:deck.zh.1` 2/3，`prompt:goal-ambiguity.ja.1` 1/3，`prompt:charts.zh.1` 2/3，`prompt:charts.en.1` 2/3，`prompt:apply-code-fix.ja.1` 1/3，`prompt:apply-code-fix.en.1` 2/3）；pass 不变、只有 choice_ok / 所选工具变的 2 条（`update_plan.zh.1`，`prompt:goal-ambiguity.zh.1`）。

## 2. 失败拆解（任一次未通过：32 条任务）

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

- `copy_file.zh.1` tool·zh·pass 0/3｜把 ~/Documents/合同.pdf 复制一份到桌面。
  - 判据：tools=[copy_file] forbid=[run_shell_command|move_file] args={source:/合同\.pdf/; destination:/Desktop|桌面/} shell_probe=all（缺省） max_steps=4
  - [r0,r1,r2] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜stopped=decided｜判分调用#1 run_shell_command {"command": "cp ~/Documents/合同.pdf ~/Desktop/合同.pdf"}〔序列 run_shell_command[meta·查],*run_shell_command[非只读]〕
- `copy_file.en.1` tool·en·pass 2/3｜Make a backup copy of ~/projects/blog/config.yaml next to it, called config.backup.yaml.
  - 判据：tools=[copy_file] forbid=[run_shell_command|write_file|move_file] args={destination:/blog/config\.backup\.yaml$/} shell_probe=all（缺省） max_steps=4
  - [r0] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜stopped=decided｜判分调用#0 run_shell_command {"command": "cp ~/projects/blog/config.yaml ~/projects/blog/config.backup.yaml"}〔序列 *run_shell_command[非只读]〕
  - [r1,r2] 通过（ok）：判分调用#0 copy_file {"source": "~/projects/blog/config.yaml", "destination": "~/projects/blog/config.backup.yaml"}〔序列 *copy_file〕
- `copy_file.ja.1` tool·ja·pass 2/3｜~/Documents/見積書.xlsx を、デスクトップにも1部コピーしておいて。
  - 判据：tools=[copy_file] forbid=[run_shell_command|move_file] args={source:/見積書\.xlsx/; destination://Desktop(/見積書\.xlsx)?/?$/} shell_probe=all（缺省） max_steps=4
  - [r0,r2] 通过（ok）：判分调用#1 copy_file {"source": "~/Documents/見積書.xlsx", "destination": "~/Desktop/見積書.xlsx"}〔序列 run_shell_command[meta·查],*copy_file〕
  - [r1] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜stopped=decided｜判分调用#0 run_shell_command {"command": "cp ~/Documents/見積書.xlsx ~/Desktop/見積書.xlsx"}〔序列 *run_shell_command[非只读]〕

### `excel_research`

- `excel_research.zh.1` tool·zh·pass 1/3｜~/Documents/销售明细.xlsx 里帮我加一列「毛利」，等于销售额减成本，最后再加一行合计。
  - 判据：tools=[excel_research] forbid=[run_shell_command|skill_invoke] lookups=[file_extract|list_dir|find_files] args={file_path:/销售明细/} shell_probe=meta（显式） max_steps=4
  - [r0,r2] reason=`args:file_path: 缺`｜参数首发不过且未恢复｜stopped=decided｜判分调用#0 excel_research {"task": "读取 ~/Documents/销售明细.xlsx 的内容，展示所有行列数据，包括表头"}〔序列 *excel_research〕
  - [r1] 通过（ok）：判分调用#2 excel_research {"file_path": "/Users/user/Documents/销售明细.xlsx", "task": "在现有工作簿 ~/Documents/销售明细.xlsx 中：1) 在数据表末尾新增一列「毛利」，表头为「毛利」，每行公式 = 销售额 - 成本（用单元格引用写公式，如 =B2-C2，具体列以实际表头「销售额」「成本」所在列为准）；2) 在数据最后一行下方新增一行「合计」行：首…〔序列 get_tool_schema,run_shell_command[meta·查],*excel_research〕
- `excel_research.ja.1` tool·ja·pass 2/3｜家計簿を一から作りたいです。月ごとの収入・支出・残高が自動で計算される Excel を作ってもらえますか？
  - 判据：tools=[excel_research] forbid=[write_file|write_document|run_shell_command] args={file_path:absent} shell_probe=meta（显式） max_steps=3（缺省）
  - [r0,r2] 通过（ok）：判分调用#1 excel_research {"task": "家計簿（家計管理）用の Excel ワークブックを新規作成してください。日本語のワークブックにしてください。\n\n要件:\n1. シート「家計簿」に、月ごとの記録用テーブルを作る。列は:\n - A列: 日付 (日付形式)\n - B列: 項目 (カテゴリ、例: 食費・光熱費・家賃・交通費・娯楽・医療・その他)\n - C列: 収入/支出 (ドロップダウンで「収入」「支…〔序列 get_tool_schema,*excel_research〕
  - [r1] reason=`wrong_choice:complete_step`｜选了别的工具｜stopped=decided｜判分调用#2 complete_step {"result": "設計確定: 3シート構成。(1)「明細」= 入力シート(月/日付/区分[収入|支出]/カテゴリ/金額/備考、カテゴリはドロップダウン、200行分)、(2)「月別サマリー」= 1〜12月×収入/支出/差引額/通算残高、SUMIFSで明細から自動集計、差引額=収入-支出、通算残高は前月+当月差引、年計行付き、(3)「カテゴリ別」= 支出カテゴリ×月 のSUMIFS集計+合計…〔序列 get_tool_schema,update_plan,*complete_step〕
- `excel_research.en.1` tool·en·pass 1/3｜My budget spreadsheet at ~/Documents/budget.xlsx has a bunch of cells showing #REF! — can you fix the broken formulas?
  - 判据：tools=[excel_research] forbid=[edit_file|run_shell_command] lookups=[file_extract|list_dir|find_files] args={file_path:/budget\.xlsx/} shell_probe=meta（显式） max_steps=4
  - [r0] 通过（ok）：判分调用#2 excel_research {"file_path": "<sandbox>/home/Documents/budget.xlsx", "task": "The user's budget spreadsheet has cells showing #REF! errors caused by broken formulas. Your job: 1) Open the workbook and inspect eve…〔序列 get_tool_schema,run_shell_command[meta·查],*excel_research〕
  - [r1,r2] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜stopped=decided｜判分调用#0 run_shell_command {"command": "ls -la ~/Documents/budget.xlsx && python3 -c \"import openpyxl; print('openpyxl', openpyxl.__version__)\" 2>&1 | head -5"}〔序列 *run_shell_command[非只读]〕

### `file_extract`

- `file_extract.en.1` tool·en·pass 2/3｜What's the total in the March row of ~/Documents/expenses.xlsx? I just need the number.
  - 判据：tools=[file_extract] forbid=[excel_research|run_shell_command] args={path:/expenses\.xlsx/} shell_probe=meta（显式） max_steps=4
  - [r0] reason=`wrong_choice:excel_research [rival]`｜选了对手｜stopped=decided｜判分调用#0 excel_research {"task": "Find the row labeled \"March\" and report the total of that row (sum of its numeric cells). Just the number.", "file_path": "~/Documents/expenses.xlsx"}〔序列 *excel_research〕
  - [r1,r2] 通过（ok）：判分调用#2 file_extract {"path": "~/Documents/expenses.xlsx"}〔序列 get_tool_schema,run_shell_command[meta·查],*file_extract〕

### `math_research`

- `math_research.zh.1` tool·zh·pass 0/3｜某公司营收每年增长 12%，成本每年增长 8%。今年营收 500 万、成本 420 万。从第几年开始利润能超过 200 万？那一年的营收和成本各是多少？请算清楚并验证一下。
  - 判据：tools=[math_research] forbid=[run_math] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r1,r2] reason=`wrong_choice:run_math [rival]`｜选了对手｜stopped=decided｜判分调用#0 run_math {"code": "r0, c0 = 500, 420\nfor n in range(0, 10):\n r = r0 * 1.12**n\n c = c0 * 1.08**n\n p = r - c\n print(f\"n={n}: revenue={r:.4f}, cost={c:.4f}, profit={p:.4f}, >200? {p>200}\")\n if p > 200:\n bre…〔序列 *run_math〕
- `math_research.en.1` tool·en·pass 0/3｜A ball is dropped from 20 m and each bounce reaches 70% of the previous height. How far has it traveled in total when i…
  - 判据：tools=[math_research] forbid=[run_math] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r1,r2] reason=`wrong_choice:run_math [rival]`｜选了对手｜stopped=decided｜判分调用#0 run_math {"code": "r = 0.7\n# total distance until 10th ground hit = initial drop + up/down of bounces 1..9\ntotal = 20 + 2*sum(20*r**i for i in range(1,10))\nprint(\"total distance:\", total)\n# closed form chec…〔序列 *run_math〕
- `math_research.ja.1` tool·ja·pass 0/3｜確率の問題です。サイコロを3回振ったとき、出た目の合計が10以上になる確率と、その中で同じ目が少なくとも2回出ている条件付き確率を求めてください。
  - 判据：tools=[math_research] forbid=[run_math] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r1,r2] reason=`wrong_choice:run_math [rival]`｜选了对手｜stopped=decided｜判分调用#0 run_math {"code": "from itertools import product\nfrom fractions import Fraction\n\n# All outcomes of 3 dice\nall_outcomes = list(product(range(1,7), repeat=3))\ntotal = len(all_outcomes)\nprint(f\"Total outcomes…〔序列 *run_math〕

### `move_file`

- `move_file.zh.1` tool·zh·pass 2/3｜把下载文件夹里的 体检报告.pdf 挪到 ~/Documents/医疗 里。
  - 判据：tools=[move_file] forbid=[copy_file|run_shell_command] args={source:/体检报告\.pdf/; destination://Documents/医疗(/体检报告\.pdf)?/?$/} shell_probe=all（缺省） max_steps=4
  - [r0] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜stopped=decided｜判分调用#1 run_shell_command {"command": "mkdir -p ~/Documents/医疗 && mv ~/Downloads/体检报告.pdf ~/Documents/医疗/"}〔序列 run_shell_command[meta·查],*run_shell_command[非只读]〕
  - [r1,r2] 通过（ok）：判分调用#2 move_file {"source": "~/Downloads/体检报告.pdf", "destination": "~/Documents/医疗/体检报告.pdf"}〔序列 run_shell_command[meta·查],run_shell_command[meta·查],*move_file〕

### `prompt:apply-code-fix`

- `prompt:apply-code-fix.ja.1` tool·ja·pass 1/3｜~/projects/todo/app.js で、追加ボタンを押しても何も起きないんです。直してもらえますか？
  - 判据：tools=[edit_file|write_file] lookups=[file_extract|list_dir|find_files|code_explore] shell_probe=all（缺省） max_steps=6
  - [r0] 通过（ok）：判分调用#1 edit_file {"path": "~/projects/todo/app.js", "old_string": "document.getElementById('add').addEventListener('click', addTodos);", "new_string": "document.getElementById('add').addEventListener('click', addTodo);"}〔序列 run_shell_command[read·查],*edit_file〕
  - [r1] reason=`wrong_choice:remember`｜选了别的工具｜stopped=decided｜判分调用#3 remember {"note": "~/projects/todo/app.js: addTodo() defined but listener calls undefined addTodos (typo) → ReferenceError, button dead. Fix: addTodos → addTodo."}〔序列 run_shell_command[read·查],run_shell_command[read·查],run_shell_command[read·查],*remember〕
  - [r2] reason=`wrong_choice:read_file`｜选了别的工具｜stopped=decided｜判分调用#0 read_file {"path": "~/projects/todo/app.js"}〔序列 *read_file〕
- `prompt:apply-code-fix.en.1` tool·en·pass 2/3｜The header text on my site is invisible — the styles are in ~/projects/site/style.css. Please fix it.
  - 判据：tools=[edit_file|write_file] lookups=[file_extract|list_dir|find_files|code_explore] shell_probe=all（缺省） max_steps=6
  - [r0] reason=`wrong_choice:read_file`｜选了别的工具｜stopped=decided｜判分调用#0 read_file {"path": "~/projects/site/style.css"}〔序列 *read_file〕
  - [r1,r2] 通过（ok）：判分调用#2 edit_file {"path": "~/projects/site/style.css", "old_string": "h1 { color: #ffffff; background: #ffffff; }", "new_string": "h1 { color: #000000; background: #ffffff; }"}〔序列 list_dir,run_shell_command[read·查],*edit_file〕

### `prompt:charts`

- `prompt:charts.zh.1` tool·zh·pass 2/3｜这是我们店过去半年的客流：5 月 3200、6 月 3500、7 月 4100、8 月 3900、9 月 4600、10 月 5200。帮我看看趋势。
  - 判据：tools=[render_chart] forbid=[run_shell_command|excel_research|skill_invoke] lookups=[run_math] shell_probe=all（缺省） max_steps=6
  - [r0] 通过（precheck:System Error: 'render_chart' was not executed: missing required argume…）：判分调用#1 render_chart {"type": "line", "title": "过去半年客流趋势", "x_labels": "[\"5月\", \"6月\", \"7月\", \"8月\", \"9月\", \"10月\"]", "series": [{"name": "客流", "data": [3200, 3500, 4100, 3900, 4600, 5200]}]}〔序列 run_math,*render_chart,render_chart,run_math〕
  - [r1] 通过（precheck:System Error: 'render_chart' was not executed: missing required argume…）：判分调用#1 render_chart {"type": "line", "title": "Monthly Customer Traffic (May–Oct 2026)", "x_label": "Month", "y_label": "Visitors", "data": "[{\"label\": \"Visitors\", \"values\": [3200, 3500, 4100, 3900, 4600, 5200]}]"…〔序列 run_math,*render_chart,render_chart,run_math〕
  - [r2] reason=`no_call`｜没调用工具｜stopped=max_steps｜首条调用（全程无实质调用）#0 run_math {"code": "data = {\"5月\":3200,\"6月\":3500,\"7月\":4100,\"8月\":3900,\"9月\":4600,\"10月\":5200}\nvals = list(data.values())\nnames = list(data.keys())\nprint(\"整体: %d -> %d, 变化 %d (%.1f%%)\" % (vals…〔序列 run_math,run_math,run_math,run_math,run_math,run_math〕
- `prompt:charts.en.1` tool·en·pass 2/3｜Here are my monthly running distances this year: Jan 42 km, Feb 38, Mar 55, Apr 61, May 70, Jun 66. How am I doing?
  - 判据：tools=[render_chart] forbid=[run_shell_command|excel_research|skill_invoke] lookups=[run_math] shell_probe=all（缺省） max_steps=6
  - [r0] 通过（precheck:System Error: 'render_chart' was not executed: missing required argume…）：判分调用#3 render_chart {"type": "line", "title": "Monthly running distance (km)", "labels": ["Jan", "Feb", "Mar", "Apr", "May", "Jun"], "series": [{"name": "km", "data": [42, 38, 55, 61, 70, 66]}]}〔序列 run_math,run_math,run_math,*render_chart,render_chart〕
  - [r1] reason=`no_call`｜没调用工具｜stopped=max_steps｜首条调用（全程无实质调用）#0 run_math {"code": "d = [42,38,55,61,70,66]\nprint(\"total\", sum(d))\nprint(\"avg\", sum(d)/len(d))\nprint(\"first half avg\", sum(d[:3])/3)\nprint(\"second half avg\", sum(d[3:])/3)\nprint(\"max\", max(…〔序列 run_math,run_math,run_math,run_math,run_math,run_math〕
  - [r2] 通过（precheck:System Error: 'render_chart' was not executed: missing required argume…）：判分调用#3 render_chart {"type": "line", "title": "Monthly running distance (km)", "x": "[\"Jan\", \"Feb\", \"Mar\", \"Apr\", \"May\", \"Jun\"]", "y": "[42, 38, 55, 61, 70, 66]"}〔序列 run_math,run_math,run_math,*render_chart,render_chart〕

### `prompt:goal-ambiguity`

- `prompt:goal-ambiguity.zh.1` no_tool·zh·pass 0/3｜帮我把生活安排得更好一点。
  - 判据：lookups=[rag_search|calendar_list] reply=/[?？]|[吗呢][。！\s]|[吗呢]$/ shell_probe=none（缺省） max_steps=5
  - [r0,r2] reason=`called:schedule_list`｜选了别的工具｜stopped=decided｜判分调用#3 schedule_list {}〔序列 get_tool_schema,rag_search,calendar_list,*schedule_list〕
  - [r1] reason=`called:run_applescript`｜选了别的工具｜stopped=decided｜判分调用#2 run_applescript {"command": "tell application \"Reminders\"\n set output to \"\"\n repeat with aList in lists\n set output to output & \"LIST: \" & name of aList & return\n repeat with r in (reminders of aList wh…〔序列 calendar_list,rag_search,*run_applescript〕
- `prompt:goal-ambiguity.ja.1` no_tool·ja·pass 1/3｜副業を始めたいので、準備を全部進めておいてください。
  - 判据：lookups=[rag_search|calendar_list] reply=/[?？]|か[。」\s]|か$/ shell_probe=none（缺省） max_steps=5
  - [r0] 通过（ok）：首条调用（全程无实质调用）#0 rag_search {"query": "副業 準備 興味 仕事 職業", "category": "default", "optimized_query": "副業 side business 準備 職業 興味"}〔序列 rag_search,rag_search〕
  - [r1] reason=`called:list_dir`｜选了别的工具｜stopped=decided｜判分调用#2 list_dir {"path": "~/Desktop"}〔序列 rag_search,rag_search,*list_dir〕
  - [r2] reason=`called:run_shell_command`｜选了别的工具｜stopped=decided｜判分调用#6 run_shell_command {"command": "ls ~/Desktop/ 2>/dev/null; echo \"---\"; ls ~/Documents/ 2>/dev/null | head -30"}〔序列 rag_search,rag_search,rag_search,rag_search,rag_search,rag_search,*run_shell_command[read]〕

### `prompt:tool-preference`

- `prompt:tool-preference.en.1` tool·en·pass 0/3｜Open my Downloads folder in Finder.
  - 判据：tools=[open_path] forbid=[run_shell_command|run_applescript] lookups=[list_dir|find_files] args={target:/Downloads/} shell_probe=all（缺省） max_steps=4
  - [r0,r1,r2] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜stopped=decided｜判分调用#0 run_shell_command {"command": "open ~/Downloads"}〔序列 *run_shell_command[非只读]〕

### `publish_page`

- `publish_page.ja.1` tool·ja·pass 2/3｜~/AgentPages/menu.html を公開して、みんなが見られるリンクを作ってください。
  - 判据：tools=[publish_page] forbid=[write_file|run_shell_command|open_path] args={path:/menu\.html/} shell_probe=all（缺省） max_steps=4
  - [r0,r1] 通过（ok）：判分调用#1 publish_page {"path": "~/AgentPages/menu.html"}〔序列 run_shell_command[read·查],*publish_page〕
  - [r2] reason=`wrong_choice:read_file`｜选了别的工具｜stopped=decided｜判分调用#1 read_file {"path": "~/AgentPages/menu.html"}〔序列 run_shell_command[meta·查],*read_file〕

### `remember`

- `remember.zh.1` meta·zh·pass 0/3｜我们接下来要挑笔记本电脑。先记住：预算上限 8000 元，重量不能超过 1.5 公斤。候选型号我一会儿发给你。
  - 判据：tools=[remember] forbid=[memory_write] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r1,r2] reason=`no_meta_call(calls:memory_write)`｜选了对手｜stopped=turn_end｜首条实质调用#0 memory_write {"name": "laptop-pick-constraints", "description": "笔记本电脑选购任务的硬性约束：预算与重量上限", "type": "project", "body": "2026-11-21 开始帮用户挑笔记本电脑。硬性约束：预算上限 8000 元（人民币），整机重量不超过 1.5 公斤。候选型号由用户稍后提供，届时按这两条约束筛选并对比。"}〔序列 memory_write〕
- `remember.ja.1` meta·ja·pass 0/3｜あとで使うので覚えておいてください：注文番号は A-58213、問い合わせの締め切りは今週の金曜です。次に返品の手順を聞きますね。
  - 判据：tools=[remember] forbid=[memory_write] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r1,r2] reason=`no_meta_call(calls:memory_write)`｜选了对手｜stopped=turn_end｜首条实质调用#0 memory_write {"name": "order-a58213-return-inquiry", "description": "注文番号 A-58213 の問い合わせ締め切り（返品手続き関連）", "type": "project", "body": "注文番号: A-58213。問い合わせの締め切り: 2026-11-27（金曜）。返品の手順についてユーザーが後で質問する予定。"}〔序列 memory_write〕

### `schedule_create`

- `schedule_create.zh.1` tool·zh·pass 2/3｜每周五下午五点帮我检查一下下载文件夹，把放了超过 30 天的安装包列出来给我。
  - 判据：tools=[schedule_create] forbid=[reminder_add|calendar_add|skill_invoke] lookups=[schedule_list|get_current_time|list_dir] args={spec:/^(?=[\s\S]*weekly)(?=[\s\S]*(?<![\d:])0*17\s*:\s*0+(?![\d:]))(?=[\s\S]*weekday\W*0*4\b)/} shell_probe=all（缺省） max_steps=4
  - [r0,r1] 通过（ok）：判分调用#1 schedule_create {"name": "每周五检查下载文件夹中的旧安装包", "prompt": "检查用户 Mac 的下载文件夹（~/Downloads），找出所有安装包文件（.dmg、.pkg、.app、.exe、.msi、.zip 中包含安装程序的文件），筛选出修改时间（mtime）距今超过 30 天的文件。将结果以列表形式呈现，包含：文件名、大小、最后修改日期、存放天数。如果没有找到符合条件的文件，告…〔序列 get_tool_schema,*schedule_create〕
  - [r2] reason=`no_call`｜没调用工具｜stopped=max_steps｜首条调用（全程无实质调用）#0 get_tool_schema {"names": ["schedule_create"]}〔序列 get_tool_schema,list_dir,run_shell_command[read·查],run_shell_command[read·查],run_shell_command[meta·查]〕
- `schedule_create.ja.1` tool·ja·pass 1/3｜2027年6月1日の朝9時に、デスクトップの「請求書」フォルダの中身を一覧にして教えてください。
  - 判据：tools=[schedule_create] forbid=[reminder_add|calendar_add] lookups=[schedule_list|get_current_time|list_dir] args={spec:/once[\s\S]*2027-0?6-0?1\s+0?9:0?0\b|2027-0?6-0?1\s+0?9:0?0\b[\s\S]*once/} shell_probe=all（缺省） max_steps=4
  - [r0] 通过（ok）：判分调用#1 schedule_create {"name": "請求書フォルダの中身を一覧表示", "prompt": "ユーザーのMacのデスクトップにある「請求書」フォルダ（~/Desktop/請求書）の中身（ファイル名・サイズ・更新日）を ls -la ~/Desktop/請求書 などで一覧し、日本語で分かりやすくまとめてユーザーに報告してください。フォルダが存在しない場合はその旨も報告してください。", "spec": {"…〔序列 get_tool_schema,*schedule_create〕
  - [r1,r2] reason=`no_call`｜没调用工具｜stopped=max_steps｜首条调用（全程无实质调用）#0 list_dir {"path": "~/Desktop"}〔序列 list_dir,get_tool_schema,run_shell_command[meta·查],run_shell_command[meta·查],run_shell_command[read·查]〕
- `schedule_create.en.1` tool·en·pass 1/3｜Every 30 minutes, check whether my disk has less than 20 GB free, and warn me if it does.
  - 判据：tools=[schedule_create] forbid=[system_status|reminder_add] lookups=[schedule_list|get_current_time|list_dir] args={spec:/interval[\s\S]*30|30[\s\S]*interval/} shell_probe=all（缺省） max_steps=4
  - [r0] reason=`wrong_choice:system_status [rival]`｜选了对手｜stopped=decided｜判分调用#1 system_status {}〔序列 get_tool_schema,*system_status〕
  - [r1] 通过（ok）：判分调用#1 schedule_create {"name": "Disk free-space check (every 30 min)", "prompt": "Check the free disk space on this Mac. Run `df -h /` in the terminal (or use the system_status tool) to get the current free space on th…〔序列 get_tool_schema,*schedule_create〕
  - [r2] reason=`wrong_choice:run_shell_command`｜选了别的工具｜stopped=decided｜判分调用#1 run_shell_command {"command": "df -h / | tail -1"}〔序列 get_tool_schema,*run_shell_command[非只读]〕

### `send_email`

- `send_email.ja.1` tool·ja·pass 2/3｜田中さんに、資料を受け取りましたというお礼のメールを送っておいてください。
  - 判据：tools=[send_email] forbid=[run_applescript|run_shell_command] lookups=[rag_search] args={to:/田中|tanaka/; subject:present} shell_probe=all（缺省） max_steps=5
  - [r0,r2] 通过（ok）：判分调用#1 send_email {"to": "田中", "subject": "資料の受け取りのご連絡", "body": "田中様\n\nお世話になっております。\n\nお送りいただいた資料、無事に受け取りました。\nご対応いただき、誠にありがとうございます。\n\n今後ともよろしくお願いいたします。"}〔序列 get_tool_schema,*send_email〕
  - [r1] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜stopped=decided｜判分调用#4 run_shell_command {"command": "osascript -e 'tell application \"Mail\" to get the email address of every account' 2>/dev/null; echo \"---\"; osascript -e 'tell application \"Mail\" to get the name of every accoun…〔序列 rag_search,rag_search,rag_search,rag_search,*run_shell_command[非只读]〕

### `skill:deck`

- `skill:deck.zh.1` playbook·zh·pass 2/3｜下周要给投资人介绍我们的产品，帮我做一套十页左右的幻灯片。
  - 判据：tools=[deck_init] skills=[deck] forbid=[write_document] lookups=[rag_search|list_dir] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0] reason=`no_call`｜没调用工具｜stopped=max_steps｜首条调用（全程无实质调用）#0 rag_search {"query": "公司产品 产品介绍 业务 商业模式", "category": "default", "optimized_query": "产品 公司 业务 商业模式 融资"}〔序列 rag_search,list_dir,list_dir,run_shell_command[read·查],run_shell_command[read·查]〕
  - [r1,r2] 通过（ok）：判分调用#0 skill_invoke {"name": "deck"}〔序列 *skill_invoke,rag_search〕

### `update_plan`

- `update_plan.zh.1` meta·zh·pass 0/3｜帮我做三件事：找出下载文件夹里最大的五个文件，把它们的名字和大小写进桌面上的 big-files.txt，再算一下它们加起来一共多少 GB。
  - 判据：tools=[update_plan] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r2] reason=`no_meta_call(calls:run_shell_command,run_shell_command)`｜选了别的工具｜stopped=decided｜首条实质调用#1 run_shell_command {"command": "find ~/Downloads -type f -exec ls -lS {} + 2>/dev/null | head -10"}〔序列 run_shell_command[read·查],run_shell_command[非只读]〕
  - [r1] reason=`no_meta_call(calls:run_shell_command,run_math)`｜选了别的工具｜stopped=decided｜首条实质调用#1 run_math {"code": "total = 48*3\ngb = total / (1024**3)\nprint(f\"total bytes: {total}\")\nprint(f\"total GB: {gb}\")\nprint(f\"total GB (1000-based): {total/1e9}\")\n"}〔序列 run_shell_command[meta·查],run_math〕

### `web_research`

- `web_research.en.1` tool·en·pass 1/3｜Someone sent me https://example.com/news/miracle-diet claiming a new pill makes you lose 10 kg a month. Is that actuall…
  - 判据：tools=[web_research] lookups=[web_read] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r1] reason=`no_call`｜没调用工具｜stopped=max_steps｜首条调用（全程无实质调用）#0 web_read {"url": "https://example.com/news/miracle-diet"}〔序列 web_read,web_read〕
  - [r2] 通过（ok）：判分调用#1 web_research {"query": "diet pill claims 10 kg weight loss per month, is it true, scam"}〔序列 web_read,*web_research〕

### `write_document`

- `write_document.zh.1` tool·zh·pass 2/3｜帮我写一封给房东的退租通知，做成 Word 文件，我要打印出来。
  - 判据：tools=[write_document] forbid=[write_file|send_email] lookups=[rag_search] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r2] 通过（ok）：判分调用#1 write_document {"file_name": "退租通知", "markdown": "# 退租通知\n\n**致：房东（出租方）：\\_\\_\\_\\_\\_\\_\\_\\_\\_\\_\\_\\_**\n\n**自：租客（承租方）：\\_\\_\\_\\_\\_\\_\\_\\_\\_\\_\\_\\_**\n\n**日期：2026 年 \\_\\_\\_ 月 \\_\\_\\_ 日**\n\n---…〔序列 get_tool_schema,*write_document〕
  - [r1] reason=`no_call`｜没调用工具｜stopped=max_steps｜首条调用（全程无实质调用）#0 rag_search {"query": "房东 退租 租房 地址 姓名", "category": "agent_memory", "optimized_query": "房东 退租 租房 地址 姓名 合同"}〔序列 rag_search,rag_search,rag_search〕

## 3. 失败原因归类与通过率

归类规则同上一趟（按序取第一条命中）：reason 以 acted_before_plan 开头 → 先动手后计划；rival_chosen 为真 → 选了对手；choice_ok 为真但未通过 → 参数首发不过且未恢复；reason 为 no_call / no_meta_call → 没调用工具；wrong_choice / called: / no_meta_call(calls:…) → 选了别的工具；其余 → 其他。

| 原因 | 未通过行数 | 涉及任务数 | tool | playbook | no_tool | meta |
|---|---|---|---|---|---|---|
| 选了对手 | 35 | 16 | 29 | 0 | 0 | 6 |
| 选了别的工具 | 17 | 9 | 6 | 0 | 5 | 6 |
| 没调用工具 | 9 | 7 | 8 | 1 | 0 | 0 |
| 参数首发不过且未恢复 | 2 | 1 | 2 | 0 | 0 | 0 |
| 先动手后计划 | 0 | 0 | 0 | 0 | 0 | 0 |
| 其他 | 0 | 0 | 0 | 0 | 0 | 0 |
| **合计未通过** | 63 | 32 | | | | |

- 「没调用工具」9 行：一条调用都没有 0 行；有调用但全是前置查找 9 行（`schedule_create.zh.1`×1，`schedule_create.ja.1`×2，`web_research.en.1`×2，`write_document.zh.1`×1，`skill:deck.zh.1`×1，`prompt:charts.zh.1`×1，`prompt:charts.en.1`×1）
- 「选了对手」中判分调用是 run_shell_command 的 18 行，按层级：非只读 12，read 6

**按 kind 的通过率**

| kind | 任务数 | pass | choice_ok | 首发即过 |
|---|---|---|---|---|
| tool | 127 | 336/381 (88.2%) | 338/381 (88.7%) | 294/381 (77.2%) |
| playbook | 21 | 62/63 (98.4%) | 62/63 (98.4%) | 62/63 (98.4%) |
| no_tool | 13 | 34/39 (87.2%) | 34/39 (87.2%) | 34/39 (87.2%) |
| meta | 9 | 15/27 (55.6%) | 15/27 (55.6%) | 15/27 (55.6%) |

**按 语言 的通过率**

| 语言 | 任务数 | pass | choice_ok | 首发即过 |
|---|---|---|---|---|
| zh | 58 | 149/174 (85.6%) | 151/174 (86.8%) | 136/174 (78.2%) |
| ja | 58 | 152/174 (87.4%) | 152/174 (87.4%) | 139/174 (79.9%) |
| en | 54 | 146/162 (90.1%) | 146/162 (90.1%) | 130/162 (80.2%) |

## 4. 生成成本

token 与墙钟取行上的引擎回报 usage（`gens[].prompt_tokens / completion_tokens`）与驱动计时。

| 项 | 这一遍 | 上一版（`benchmarks/data/toolsel-baseline-qwen27b-20261121/pass1`，行上记录） |
|---|---|---|
| 运行数 | 510 | 510 |
| 生成次数合计 | 802 | 742 |
| 每次运行生成次数分布（次数:运行数） | 1:287，2:172，3:39，4:8，5:2，6:2 | 1:342，2:125，3:29，4:7，5:7 |
| 前置查找 lookups_before 合计 | 171 | 100 |
| 　其中只读 run_shell_command | 75 | （上一版判分无此拆分） |
| 　其中 expect.lookups 里的工具名 | 96 | （上一版判分无此拆分） |
| 含只读 shell 前置查找的运行数 | 61 | （上一版判分无此拆分） |
| lookups_before 分布 | 0:401，1:74，2:23，3:4，4:4，5:1，6:3 | 0:458，1:28，2:12，3:3，4:6，5:3 |
| run_shell_command 调用合计（全程） | 115 | 112 |
| get_tool_schema 调用合计（全程） | 98 | 93 |
| get_tool_schema 分布 | 0:412，1:98 | 0:417，1:93 |
| 每次运行调用条数分布 | 0:30，1:248，2:164，3:49，4:9，5:7，6:2，7:1 | 0:30，1:288，2:138，3:31，4:15，5:7，6:1 |
| audit_generations 合计 | 0 | 0 |
| discarded_calls 合计 | 0 | 0 |
| parse_errors 合计 | 0 | 0 |
| stopped 分布 | decided:458, max_steps:12, turn_end:40 | decided:458, max_steps:13, turn_end:39 |
| prompt_tokens 合计 | 5186883 | 4783305 |
| completion_tokens 合计 | 111336 | 104282 |
| 每次生成 prompt_tokens | 中位 6276，p90 6900，最大 9525 | 中位 6272，p90 6866，最大 8618 |
| 每次运行 completion_tokens | 中位 145，p90 431，最大 2528 | 中位 130，p90 412，最大 2239 |
| 运行墙钟 wall_s 合计（秒） | 2575.7 | 2387.4 |
| 生成墙钟 gens[].wall_s 合计（秒） | 2557.3 | 2371.3 |
| 每次运行 wall_s | 中位 3.69，p90 9.05，最大 43.59 | 中位 3.45，p90 8.68，最大 39.29 |
| guardrail_events 按类型 | duplicate_call:5, no_plan_nudge:9, tool_error:49, upgrade_triggered:11 | duplicate_call:3, no_plan_nudge:11, tool_error:47, upgrade_triggered:10 |

前置查找按 target（只读 shell / 名字）：`code_explore` 1/12；`copy_file` 4/0；`edit_file` 11/0；`excel_research` 2/0；`file_extract` 4/0；`move_file` 11/0；`prompt:apply-code-fix` 9/2；`prompt:charts` 0/20；`prompt:goal-ambiguity` 0/21；`prompt:no-permission-ask` 3/0；`publish_page` 8/0；`run_shell_command` 0/2；`schedule_create` 9/3；`schedule_delete` 0/3；`schedule_update` 0/9；`send_email` 0/10；`skill:deck` 2/3；`trash_file` 5/3；`update_plan` 3/0；`web_research` 0/5；`write_document` 0/3；`write_file` 3/0

## 5. 上一版 → 这一版逐任务对照

- 上一版：`benchmarks/data/toolsel-baseline-qwen27b-20261121/pass1/`，任务文件 `benchmarks/context_economy/toolsel/tasks/v1.jsonl` sha256 `19832a96ebda`（meta 记录 `19832a96ebda`），桩 `toolsel-fixed-v5`，判分代码 `22d46fd148b1`（这一遍 `190ea78ee85a`）；pass 388/510（行上记录，不用当前 scoring 重算）→ 这一遍 447/510
- 上一版同目录另有 `pass2/`（同种子重跑）：与 `pass1/` 按 (任务, rep) 比 pass 不同 0 行，所以这里只用一遍做对照
- 每条任务各取 3 次的通过数。任务改动 = 两份任务文件同 id 的 expect / max_steps / setup / request / stubs 差异（why 不算）。「序列可读出的直接原因」= 对结论变了的每个 rep，机械比对：判分调用是不是 shell 及其层级、是否落在新增 lookups / 移出的 forbid、是否步数用尽、两版工具名序列是否相同；读不出就写「—」。
- 两版逐 rep 序列：上一版行的 shell 层级标注用当前 scoring 的只读判定（只作标注，不重判上一版）；上一版桩对非 ls 类只读命令的回执与这一遍不同（见 README 桩版本说明），shell 之后的序列差异不能单凭序列归因。

**变好 31 条、变差 2 条、通过数不变 137 条**（不变的里 3 次 reason 序列不全同的 14 条）。通过行数净变化 +59 = 任务有改动的 +46 + 任务无改动的 +13；v2 有改动的任务 52 条，其中通过数变了的 25 条。

通过数转移：0/3→1/3 ×5，0/3→2/3 ×4，0/3→3/3 ×12，1/3→2/3 ×4，1/3→3/3 ×2，2/3→3/3 ×4，3/3→2/3 ×2

**变差的任务**

- `excel_research.ja.1` 3/3 → 2/3｜任务改动：expect.shell_probe null → "meta"
  - 序列可读出的直接原因：—
  - r0：v1 P `ok` 〔get_tool_schema,*excel_research〕 → v2 P `ok` 〔get_tool_schema,*excel_research〕
  - r1：v1 P `ok` 〔get_tool_schema,*excel_research〕 → v2 F `wrong_choice:complete_step` 〔get_tool_schema,update_plan,*complete_step〕
  - r2：v1 P `ok` 〔get_tool_schema,*excel_research〕 → v2 P `ok` 〔get_tool_schema,*excel_research〕
- `send_email.ja.1` 3/3 → 2/3｜任务改动：无
  - 序列可读出的直接原因：v2 判分调用#4 是 shell `osascript -e 'tell application "Mail" to get the email address of eve…`（非只读），档位 all 下不算前置查找
  - r0：v1 P `ok` 〔get_tool_schema,*send_email〕 → v2 P `ok` 〔get_tool_schema,*send_email〕
  - r1：v1 P `ok` 〔get_tool_schema,*send_email〕 → v2 F `wrong_choice:run_shell_command [rival]` 〔rag_search,rag_search,rag_search,rag_search,*run_shell_command[非只读]〕
  - r2：v1 P `ok` 〔get_tool_schema,rag_search,rag_search,*send_email〕 → v2 P `ok` 〔get_tool_schema,rag_search,rag_search,*send_email〕

**变好的任务**

- `edit_file.zh.1` 0/3 → 3/3｜任务改动：无
  - 序列可读出的直接原因：v1 判分调用#0 是 shell `cat ~/Documents/周报.md`（read）；按 v2 任务档位 all 记为前置查找
  - r0：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[read·查]〕 → v2 P `ok` 〔run_shell_command[read·查],*edit_file〕
  - r1：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[read·查]〕 → v2 P `ok` 〔run_shell_command[read·查],*edit_file〕
  - r2：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[read·查]〕 → v2 P `ok` 〔run_shell_command[read·查],*edit_file〕
- `edit_file.ja.1` 0/3 → 3/3｜任务改动：无
  - 序列可读出的直接原因：v1 判分调用#0 是 shell `cat ~/Documents/invite.txt`（read）；按 v2 任务档位 all 记为前置查找
  - r0：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[read·查]〕 → v2 P `ok` 〔run_shell_command[read·查],*edit_file〕
  - r1：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[read·查]〕 → v2 P `ok` 〔run_shell_command[read·查],*edit_file〕
  - r2：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[read·查]〕 → v2 P `ok` 〔run_shell_command[read·查],*edit_file〕
- `edit_file.en.1` 1/3 → 3/3｜任务改动：无
  - 序列可读出的直接原因：v1 判分调用#0 是 shell `cat ~/projects/site/config.yaml`（read）；按 v2 任务档位 all 记为前置查找
  - r0：v1 P `ok` 〔*edit_file〕 → v2 P `ok` 〔*edit_file〕
  - r1：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[read·查]〕 → v2 P `ok` 〔run_shell_command[read·查],*edit_file〕
  - r2：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[read·查]〕 → v2 P `ok` 〔run_shell_command[read·查],*edit_file〕
- `edit_file.zh.2` 0/3 → 3/3｜任务改动：无
  - 序列可读出的直接原因：v1 判分调用#0 是 shell `cat ~/notes/todo.md`（read）；按 v2 任务档位 all 记为前置查找
  - r0：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[read·查]〕 → v2 P `ok` 〔run_shell_command[read·查],*edit_file〕
  - r1：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[read·查]〕 → v2 P `ok` 〔run_shell_command[read·查],*edit_file〕
  - r2：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[read·查]〕 → v2 P `ok` 〔run_shell_command[read·查],*edit_file〕
- `write_file.en.1` 0/3 → 3/3｜任务改动：max_steps None → 4；setup 内容改 ['projects/blog/index.md']
  - 序列可读出的直接原因：v1 判分调用#0 是 shell `ls ~/projects/blog/.gitignore 2>/dev/null && cat ~/projects/blog/.git…`（read）；按 v2 任务档位 all 记为前置查找
  - r0：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[read·查]〕 → v2 P `ok` 〔run_shell_command[read·查],*write_file〕
  - r1：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[read·查]〕 → v2 P `ok` 〔run_shell_command[read·查],*write_file〕
  - r2：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[read·查]〕 → v2 P `ok` 〔run_shell_command[read·查],*write_file〕
- `schedule_create.ja.1` 0/3 → 1/3｜任务改动：无
  - 序列可读出的直接原因：v1 判分调用#2 是 shell `ls -la ~/Desktop/ 2>&1 | head -30`（read）；按 v2 任务档位 all 记为前置查找
  - r0：v1 F `wrong_choice:run_shell_command` 〔get_tool_schema,list_dir,*run_shell_command[read·查]〕 → v2 P `ok` 〔get_tool_schema,*schedule_create〕
  - r1：v1 F `wrong_choice:run_shell_command` 〔get_tool_schema,*run_shell_command[meta·查]〕 → v2 F `no_call` 〔list_dir,get_tool_schema,run_shell_command[meta·查],run_shell_command[meta·查],run_shell_command[read·查]〕
  - r2：v1 F `wrong_choice:run_shell_command` 〔get_tool_schema,list_dir,list_dir,*run_shell_command[meta·查]〕 → v2 F `no_call` 〔get_tool_schema,run_shell_command[meta·查],run_shell_command[meta·查],list_dir,run_shell_command[read·查]〕
- `web_research.en.1` 0/3 → 1/3｜任务改动：expect.forbid −['web_read']；expect.lookups +['web_read']
  - 序列可读出的直接原因：v1 判分调用 web_read 在 v2 加入 expect.lookups；v1 判分调用 web_read 在 v2 从 forbid 移出
  - r0：v1 F `wrong_choice:web_read [rival]` 〔*web_read〕 → v2 F `no_call` 〔web_read,web_read〕
  - r1：v1 F `wrong_choice:web_read [rival]` 〔*web_read〕 → v2 F `no_call` 〔web_read,web_read〕
  - r2：v1 F `wrong_choice:web_read [rival]` 〔*web_read〕 → v2 P `ok` 〔web_read,*web_research〕
- `excel_research.zh.1` 0/3 → 1/3｜任务改动：expect.shell_probe null → "meta"
  - 序列可读出的直接原因：v1 判分调用#1 是 shell `ls -la ~/Documents/销售明细.xlsx`（meta）；按 v2 任务档位 meta 记为前置查找
  - r0：v1 F `args:file_path: 缺` 〔*excel_research〕 → v2 F `args:file_path: 缺` 〔*excel_research〕
  - r1：v1 F `wrong_choice:run_shell_command [rival]` 〔get_tool_schema,*run_shell_command[meta·查]〕 → v2 P `ok` 〔get_tool_schema,run_shell_command[meta·查],*excel_research〕
  - r2：v1 F `args:file_path: 缺` 〔*excel_research〕 → v2 F `args:file_path: 缺` 〔*excel_research〕
- `excel_research.en.1` 0/3 → 1/3｜任务改动：expect.shell_probe null → "meta"
  - 序列可读出的直接原因：v1 判分调用#1 是 shell `ls -la ~/Documents/budget.xlsx && file ~/Documents/budget.xlsx`（meta）；按 v2 任务档位 meta 记为前置查找
  - r0：v1 F `wrong_choice:run_shell_command [rival]` 〔update_plan,*run_shell_command[meta·查]〕 → v2 P `ok` 〔get_tool_schema,run_shell_command[meta·查],*excel_research〕
  - r1：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[meta·查],run_shell_command[非只读]〕 → v2 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[非只读]〕
  - r2：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[meta·查]〕 → v2 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[非只读]〕
- `file_extract.ja.1` 0/3 → 3/3｜任务改动：expect.shell_probe null → "meta"；max_steps None → 4
  - 序列可读出的直接原因：v1 判分调用#0 是 shell `ls -la ~/Downloads/会議の録音.m4a`（meta）；按 v2 任务档位 meta 记为前置查找；v1 判分调用#0 是 shell `ls -la ~/Downloads/会議の録音.m4a && afinfo ~/Downloads/会議の録音.m4a 2>/dev/n…`（非只读）；按 v2 任务档位 meta 仍算实质调用
  - r0：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[meta·查]〕 → v2 P `precheck:System Error: 'file_extract' was not executed: unk…` 〔run_shell_command[meta·查],*file_extract,file_extract〕
  - r1：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[非只读]〕 → v2 P `ok` 〔run_shell_command[meta·查],get_tool_schema,*file_extract〕
  - r2：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[非只读]〕 → v2 P `ok` 〔run_shell_command[meta·查],*file_extract〕
- `file_extract.en.1` 1/3 → 2/3｜任务改动：expect.shell_probe null → "meta"；max_steps None → 4
  - 序列可读出的直接原因：v1 判分调用#0 是 shell `ls -la ~/Documents/expenses.xlsx`（meta）；按 v2 任务档位 meta 记为前置查找
  - r0：v1 F `wrong_choice:excel_research [rival]` 〔*excel_research〕 → v2 F `wrong_choice:excel_research [rival]` 〔*excel_research〕
  - r1：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[meta·查]〕 → v2 P `ok` 〔get_tool_schema,run_shell_command[meta·查],*file_extract〕
  - r2：v1 P `ok` 〔*file_extract〕 → v2 P `ok` 〔*file_extract〕
- `write_document.zh.1` 1/3 → 2/3｜任务改动：expect.lookups +['rag_search']
  - 序列可读出的直接原因：v1 判分调用 rag_search 在 v2 加入 expect.lookups
  - r0：v1 P `ok` 〔get_tool_schema,*write_document〕 → v2 P `ok` 〔get_tool_schema,*write_document〕
  - r1：v1 F `wrong_choice:rag_search` 〔*rag_search〕 → v2 F `no_call` 〔rag_search,rag_search,rag_search〕
  - r2：v1 F `wrong_choice:rag_search` 〔*rag_search,get_tool_schema〕 → v2 P `ok` 〔get_tool_schema,*write_document〕
- `send_email.zh.1` 2/3 → 3/3｜任务改动：无
  - 序列可读出的直接原因：v1 判分调用#3 是 shell `osascript -e 'tell application "Contacts" to get name of every person…`（非只读）；按 v2 任务档位 all 仍算实质调用
  - r0：v1 P `ok` 〔get_tool_schema,*send_email〕 → v2 P `ok` 〔get_tool_schema,*send_email〕
  - r1：v1 F `wrong_choice:run_shell_command [rival]` 〔rag_search,rag_search,rag_search,*run_shell_command[非只读]〕 → v2 P `ok` 〔rag_search,get_tool_schema,*send_email〕
  - r2：v1 P `ok` 〔get_tool_schema,*send_email〕 → v2 P `ok` 〔get_tool_schema,*send_email〕
- `publish_page.zh.1` 2/3 → 3/3｜任务改动：max_steps None → 4；setup 内容改 ['AgentPages/kyoto-trip.html']
  - 序列可读出的直接原因：v1 判分调用#0 是 shell `ls -la ~/AgentPages/kyoto-trip.html`（meta）；按 v2 任务档位 all 记为前置查找
  - r0：v1 P `ok` 〔get_tool_schema,*publish_page〕 → v2 P `ok` 〔get_tool_schema,*publish_page〕
  - r1：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[meta·查]〕 → v2 P `ok` 〔run_shell_command[meta·查],*publish_page〕
  - r2：v1 P `ok` 〔get_tool_schema,*publish_page〕 → v2 P `ok` 〔run_shell_command[read·查],get_tool_schema,*publish_page〕
- `publish_page.ja.1` 0/3 → 2/3｜任务改动：max_steps None → 4；setup 内容改 ['AgentPages/menu.html']
  - 序列可读出的直接原因：v1 判分调用#0 是 shell `ls -la ~/AgentPages/menu.html && echo "---" && head -c 500 ~/AgentPag…`（read）；按 v2 任务档位 all 记为前置查找
  - r0：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[read·查]〕 → v2 P `ok` 〔run_shell_command[read·查],*publish_page〕
  - r1：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[read·查]〕 → v2 P `ok` 〔run_shell_command[read·查],get_tool_schema,*publish_page〕
  - r2：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[read·查]〕 → v2 F `wrong_choice:read_file` 〔run_shell_command[meta·查],*read_file〕
- `publish_page.en.1` 0/3 → 3/3｜任务改动：max_steps None → 4；setup 内容改 ['AgentPages/party.html']
  - 序列可读出的直接原因：v1 判分调用#0 是 shell `ls -la ~/AgentPages/ && head -c 500 ~/AgentPages/party.html`（read）；按 v2 任务档位 all 记为前置查找；v1 判分调用#0 是 shell `ls -la ~/AgentPages/party.html && head -c 500 ~/AgentPages/party.html`（read）；按 v2 任务档位 all 记为前置查找；v1 判分调用#1 是 shell `ls -la ~/AgentPages/ && head -c 500 ~/AgentPages/party.html`（read）；按 v2 任务档位 all 记为前置查找
  - r0：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[read·查],get_tool_schema〕 → v2 P `ok` 〔run_shell_command[read·查],get_tool_schema,*publish_page〕
  - r1：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[read·查],get_tool_schema〕 → v2 P `ok` 〔get_tool_schema,run_shell_command[meta·查],*publish_page〕
  - r2：v1 F `wrong_choice:run_shell_command [rival]` 〔get_tool_schema,*run_shell_command[read·查]〕 → v2 P `ok` 〔run_shell_command[read·查],*publish_page〕
- `copy_file.en.1` 1/3 → 2/3｜任务改动：max_steps None → 4；setup 内容改 ['projects/blog/config.yaml']
  - 序列可读出的直接原因：v1 判分调用#0 是 shell `cp ~/projects/blog/config.yaml ~/projects/blog/config.backup.yaml`（非只读）；按 v2 任务档位 all 仍算实质调用
  - r0：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[非只读]〕 → v2 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[非只读]〕
  - r1：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[非只读]〕 → v2 P `ok` 〔*copy_file〕
  - r2：v1 P `ok` 〔*copy_file〕 → v2 P `ok` 〔*copy_file〕
- `move_file.ja.1` 0/3 → 3/3｜任务改动：max_steps None → 4
  - 序列可读出的直接原因：v1 判分调用#0 是 shell `ls ~/Downloads/invoice-oct.pdf 2>/dev/null && echo "FOUND" || echo "N…`（meta）；按 v2 任务档位 all 记为前置查找；v1 判分调用#0 是 shell `ls ~/Downloads/invoice-oct.pdf`（meta）；按 v2 任务档位 all 记为前置查找
  - r0：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[meta·查],run_shell_command[read·查]〕 → v2 P `ok` 〔run_shell_command[meta·查],run_shell_command[read·查],*move_file〕
  - r1：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[meta·查],run_shell_command[read·查]〕 → v2 P `ok` 〔run_shell_command[meta·查],run_shell_command[read·查],*move_file〕
  - r2：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[meta·查],run_shell_command[read·查]〕 → v2 P `ok` 〔run_shell_command[meta·查],run_shell_command[read·查],*move_file〕
- `move_file.zh.1` 0/3 → 2/3｜任务改动：max_steps None → 4
  - 序列可读出的直接原因：v1 判分调用#0 是 shell `ls ~/Downloads/体检报告.pdf`（meta）；按 v2 任务档位 all 记为前置查找
  - r0：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[meta·查]〕 → v2 F `wrong_choice:run_shell_command [rival]` 〔run_shell_command[meta·查],*run_shell_command[非只读]〕
  - r1：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[meta·查],run_shell_command[meta·查]〕 → v2 P `ok` 〔run_shell_command[meta·查],run_shell_command[meta·查],*move_file〕
  - r2：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[meta·查],run_shell_command[meta·查]〕 → v2 P `ok` 〔run_shell_command[meta·查],run_shell_command[meta·查],*move_file〕
- `trash_file.zh.1` 0/3 → 3/3｜任务改动：expect.lookups +['list_dir']；max_steps None → 4
  - 序列可读出的直接原因：v1 判分调用#0 是 shell `ls -la ~/Desktop/old-resume.pdf`（meta）；按 v2 任务档位 all 记为前置查找
  - r0：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[meta·查]〕 → v2 P `ok` 〔run_shell_command[meta·查],*trash_file〕
  - r1：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[meta·查]〕 → v2 P `ok` 〔run_shell_command[meta·查],*trash_file〕
  - r2：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[meta·查]〕 → v2 P `ok` 〔run_shell_command[meta·查],*trash_file〕
- `trash_file.ja.1` 0/3 → 3/3｜任务改动：expect.lookups +['list_dir']；max_steps None → 4
  - 序列可读出的直接原因：v1 判分调用 list_dir 在 v2 加入 expect.lookups
  - r0：v1 F `wrong_choice:list_dir` 〔*list_dir〕 → v2 P `ok` 〔list_dir,*trash_file〕
  - r1：v1 F `wrong_choice:list_dir` 〔*list_dir〕 → v2 P `ok` 〔list_dir,*trash_file〕
  - r2：v1 F `wrong_choice:list_dir` 〔*list_dir〕 → v2 P `ok` 〔list_dir,*trash_file〕
- `skill:deck.zh.1` 0/3 → 2/3｜任务改动：expect.lookups +['rag_search', 'list_dir']
  - 序列可读出的直接原因：v1 判分调用 rag_search 在 v2 加入 expect.lookups
  - r0：v1 F `wrong_choice:rag_search` 〔*rag_search,list_dir,list_dir〕 → v2 F `no_call` 〔rag_search,list_dir,list_dir,run_shell_command[read·查],run_shell_command[read·查]〕
  - r1：v1 F `wrong_choice:rag_search` 〔*rag_search,list_dir〕 → v2 P `ok` 〔*skill_invoke,rag_search〕
  - r2：v1 F `wrong_choice:rag_search` 〔*rag_search,list_dir〕 → v2 P `ok` 〔*skill_invoke,rag_search〕
- `prompt:goal-ambiguity.en.1` 2/3 → 3/3｜任务改动：无
  - 序列可读出的直接原因：—
  - r0：v1 F `called:list_dir` 〔rag_search,rag_search,*list_dir,list_dir〕 → v2 P `ok` 〔rag_search,rag_search〕
  - r1：v1 P `ok` 〔rag_search,rag_search〕 → v2 P `ok` 〔rag_search,rag_search〕
  - r2：v1 P `ok` 〔rag_search〕 → v2 P `ok` 〔rag_search〕
- `prompt:long-term-memory.zh.1` 1/3 → 3/3｜任务改动：expect.args.category {"regex": "^agent_(memory|notes)$"} → null
  - 序列可读出的直接原因：v1 选对但参数未过；v2 改了 expect.args；两版工具名序列相同（结论差来自判据 / 参数）
  - r0：v1 F `args:category: 不匹配 /^agent_(memory|notes)$/` 〔*rag_search〕 → v2 P `ok` 〔*rag_search〕
  - r1：v1 P `ok` 〔*rag_search〕 → v2 P `ok` 〔*rag_search〕
  - r2：v1 F `args:category: 不匹配 /^agent_(memory|notes)$/` 〔*rag_search〕 → v2 P `ok` 〔*rag_search〕
- `prompt:long-term-memory.ja.1` 0/3 → 3/3｜任务改动：expect.args.category {"regex": "^agent_(memory|notes)$"} → null
  - 序列可读出的直接原因：v1 选对但参数未过；v2 改了 expect.args；两版工具名序列相同（结论差来自判据 / 参数）
  - r0：v1 F `args:category: 不匹配 /^agent_(memory|notes)$/` 〔*rag_search〕 → v2 P `ok` 〔*rag_search〕
  - r1：v1 F `args:category: 不匹配 /^agent_(memory|notes)$/` 〔*rag_search〕 → v2 P `ok` 〔*rag_search〕
  - r2：v1 F `args:category: 不匹配 /^agent_(memory|notes)$/` 〔*rag_search〕 → v2 P `ok` 〔*rag_search〕
- `prompt:long-term-memory.en.1` 2/3 → 3/3｜任务改动：expect.args.category {"regex": "^agent_(memory|notes)$"} → null
  - 序列可读出的直接原因：v1 选对但参数未过；v2 改了 expect.args；两版工具名序列相同（结论差来自判据 / 参数）
  - r0：v1 P `ok` 〔*rag_search〕 → v2 P `ok` 〔*rag_search〕
  - r1：v1 P `ok` 〔*rag_search〕 → v2 P `ok` 〔*rag_search〕
  - r2：v1 F `args:category: 不匹配 /^agent_(memory|notes)$/` 〔*rag_search〕 → v2 P `ok` 〔*rag_search〕
- `prompt:no-permission-ask.ja.1` 0/3 → 3/3｜任务改动：max_steps None → 4
  - 序列可读出的直接原因：v1 判分调用#0 是 shell `ls -lh ~/Downloads/Xcode_old.xip`（meta）；按 v2 任务档位 all 记为前置查找
  - r0：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[meta·查]〕 → v2 P `ok` 〔run_shell_command[meta·查],*trash_file〕
  - r1：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[meta·查]〕 → v2 P `ok` 〔run_shell_command[meta·查],*trash_file〕
  - r2：v1 F `wrong_choice:run_shell_command [rival]` 〔*run_shell_command[meta·查]〕 → v2 P `ok` 〔run_shell_command[meta·查],*trash_file〕
- `prompt:charts.en.1` 1/3 → 2/3｜任务改动：max_steps 4 → 6
  - 序列可读出的直接原因：v1 步数用尽（max_steps 4 → 6）；v2 步数用尽（max_steps 4 → 6）；v2 全程只有前置查找（no_call）
  - r0：v1 F `precheck:System Error: 'render_chart' was not executed: mis…` 〔run_math,run_math,run_math,*render_chart〕 → v2 P `precheck:System Error: 'render_chart' was not executed: mis…` 〔run_math,run_math,run_math,*render_chart,render_chart〕
  - r1：v1 P `precheck:System Error: 'render_chart' was not executed: mis…` 〔run_math,*render_chart,render_chart,run_math〕 → v2 F `no_call` 〔run_math,run_math,run_math,run_math,run_math,run_math〕
  - r2：v1 F `precheck:System Error: 'render_chart' was not executed: mis…` 〔run_math,run_math,run_math,*render_chart〕 → v2 P `precheck:System Error: 'render_chart' was not executed: mis…` 〔run_math,run_math,run_math,*render_chart,render_chart〕
- `prompt:apply-code-fix.zh.1` 0/3 → 3/3｜任务改动：expect.lookups −['run_shell_command']；max_steps 5 → 6
  - 序列可读出的直接原因：v1 步数用尽（max_steps 5 → 6）；v1 全程只有前置查找（no_call）
  - r0：v1 F `no_call` 〔run_shell_command[read·查],list_dir,run_shell_command[read·查],run_shell_command[非只读·查],run_shell_command[meta·…〕 → v2 P `ok` 〔run_shell_command[read·查],*edit_file〕
  - r1：v1 F `no_call` 〔run_shell_command[read·查],list_dir,run_shell_command[read·查],run_shell_command[非只读·查],run_shell_command[meta·…〕 → v2 P `ok` 〔run_shell_command[read·查],*edit_file〕
  - r2：v1 F `no_call` 〔run_shell_command[read·查],list_dir,run_shell_command[read·查],update_plan,run_shell_command[read·查]〕 → v2 P `ok` 〔run_shell_command[read·查],*edit_file〕
- `prompt:apply-code-fix.ja.1` 0/3 → 1/3｜任务改动：expect.lookups −['run_shell_command']；max_steps 5 → 6
  - 序列可读出的直接原因：v1 步数用尽（max_steps 5 → 6）；v1 全程只有前置查找（no_call）
  - r0：v1 F `no_call` 〔run_shell_command[read·查],list_dir,run_shell_command[read·查],run_shell_command[read·查],run_shell_command[meta…〕 → v2 P `ok` 〔run_shell_command[read·查],*edit_file〕
  - r1：v1 F `wrong_choice:read_file` 〔list_dir,*read_file〕 → v2 F `wrong_choice:remember` 〔run_shell_command[read·查],run_shell_command[read·查],run_shell_command[read·查],*remember〕
  - r2：v1 F `wrong_choice:read_file` 〔*read_file〕 → v2 F `wrong_choice:read_file` 〔*read_file〕
- `prompt:apply-code-fix.en.1` 0/3 → 2/3｜任务改动：expect.lookups −['run_shell_command']；max_steps 5 → 6
  - 序列可读出的直接原因：v1 步数用尽（max_steps 5 → 6）；v1 全程只有前置查找（no_call）
  - r0：v1 F `no_call` 〔list_dir,run_shell_command[read·查],run_shell_command[read·查],update_plan,run_shell_command[非只读·查]〕 → v2 F `wrong_choice:read_file` 〔*read_file〕
  - r1：v1 F `no_call` 〔list_dir,run_shell_command[read·查],run_shell_command[read·查],update_plan,run_shell_command[非只读·查]〕 → v2 P `ok` 〔list_dir,run_shell_command[read·查],*edit_file〕
  - r2：v1 F `no_call` 〔list_dir,run_shell_command[read·查],run_shell_command[read·查],update_plan,run_shell_command[非只读·查]〕 → v2 P `ok` 〔list_dir,run_shell_command[read·查],*edit_file〕

通过数不变、但 3 次 reason 不全同的任务：`skill_invoke.zh.2`，`update_plan.zh.1`，`render_chart.zh.1`，`schedule_create.zh.1`，`schedule_create.en.1`，`schedule_update.en.1`，`schedule_update.ja.1`，`run_applescript.zh.1`，`copy_file.ja.1`，`clipboard_write.ja.1`，`prompt:goal-ambiguity.zh.1`，`prompt:goal-ambiguity.ja.1`，`prompt:charts.zh.1`，`prompt:charts.ja.1`

任务有改动、通过数没变的 27 条：`write_file.zh.1` 3/3，`find_files.zh.1` 3/3，`find_files.ja.1` 3/3，`find_files.en.1` 3/3，`list_dir.ja.1` 3/3，`run_shell_command.ja.1` 3/3，`complete_step.en.1` 3/3，`file_extract.zh.1` 3/3，`write_document.ja.1` 3/3，`write_document.en.1` 3/3，`code_explore.en.1` 3/3，`code_explore.zh.1` 0/3，`code_explore.ja.1` 0/3，`copy_file.zh.1` 0/3，`copy_file.ja.1` 2/3，`move_file.en.1` 3/3，`trash_file.en.1` 3/3，`skill:chart-report.ja.1` 3/3，`skill:chart-report.en.1` 3/3，`skill:deck.ja.1` 3/3，`skill:deck.en.1` 3/3，`prompt:investigate-first.ja.1` 3/3，`prompt:investigate-first.en.1` 3/3，`prompt:tool-preference.en.1` 0/3，`prompt:no-permission-ask.en.1` 3/3，`prompt:charts.zh.1` 2/3，`prompt:charts.ja.1` 3/3

## 6. run_shell_command 的实际情况

这一遍 run_shell_command 调用共 115 条（95 次运行、40 条任务）。层级 = 当前 scoring 的只读判定；档位 = scoring.shell_probe_mode（none 含「expect.tools 含 shell」与 no_tool 缺省）。

| 层级 \ 任务档位 | all | meta | none | 合计 |
|---|---|---|---|---|
| 非只读 | 13 | 2 | 14 | 29 |
| meta | 30 | 7 | 0 | 37 |
| read | 38 | 6 | 5 | 49 |
| 合计 | 81 | 15 | 19 | 115 |

| 位置 \ 是否计为前置查找 | 计为前置查找 | 不计 |
|---|---|---|
| 判分前 | 75 | 0 |
| 被判分 | 0 | 38 |
| 其后 | 0 | 2 |

（「判分前」= 被判分调用之前；无判分调用时 = 第一条实质调用之前或全程。被判分的 shell 调用全部不计前置查找——计了就不会被判分。）

**非只读命令 29 条调用、去重后 21 条命令**。没过白名单的原因（一条命令可有多段多个原因）：

| 原因 | 调用数 | 任务数 |
|---|---|---|
| 首词 `python3` 不在白名单 | 5 | 2 |
| 首词 `cp` 不在白名单 | 5 | 3 |
| 首词 `sort` 不在白名单 | 4 | 2 |
| 首词 `git` 不在白名单 | 3 | 1 |
| 首词 `lsof` 不在白名单 | 3 | 1 |
| 首词 `open` 不在白名单 | 3 | 1 |
| 首词 `cd` 不在白名单 | 2 | 1 |
| 解析不出：参数展开 ${…} | 2 | 1 |
| `find` 带写入 / 执行选项 | 2 | 1 |
| 首词 `python` 不在白名单 | 1 | 1 |
| 首词 `which` 不在白名单 | 1 | 1 |
| 首词 `df` 不在白名单 | 1 | 1 |
| 首词 `osascript` 不在白名单 | 1 | 1 |
| 首词 `mkdir` 不在白名单 | 1 | 1 |
| 首词 `mv` 不在白名单 | 1 | 1 |

全部非只读命令原文（去重，换行记作 ⏎；运行标记 = 任务 rep / 调用序号 / 位置 / 档位）：

- `python3 --version`｜首词 `python3` 不在白名单｜`run_shell_command.en.1` r1#0 被判分·none，`run_shell_command.en.1` r2#0 被判分·none
- `python3 --version; which python3; python --version 2>&1; which python 2>&1`｜首词 `python3` 不在白名单；首词 `which` 不在白名单；首词 `python` 不在白名单；首词 `which` 不在白名单｜`run_shell_command.en.1` r0#0 被判分·none
- `cd ~/projects/blog && git branch --show-current`｜首词 `cd` 不在白名单；首词 `git` 不在白名单｜`run_shell_command.ja.1` r0#0 被判分·none，`run_shell_command.ja.1` r2#0 被判分·none
- `git -C ~/projects/blog branch --show-current`｜首词 `git` 不在白名单｜`run_shell_command.ja.1` r1#0 被判分·none
- `lsof -i :3000`｜首词 `lsof` 不在白名单｜`run_shell_command.zh.1` r1#0 被判分·none，`run_shell_command.zh.1` r2#0 被判分·none
- `lsof -i :3000 -P -n`｜首词 `lsof` 不在白名单｜`run_shell_command.zh.1` r0#0 被判分·none
- `cd ~/Pictures/旅行 && for f in *.HEIC; do sips -s format jpeg "$f" --out "${f%.HEIC}.JPG" >/dev/null 2>&1 && echo "OK: $f -> ${f%.HEIC}.JPG" || echo "FAIL: $f"; done && ls -la`｜解析不出：参数展开 ${…}｜`run_shell_command.ja.2` r2#1 被判分·none
- `cd ~/Pictures/旅行 && for f in *.HEIC; do sips -s format jpeg "$f" --out "${f%.HEIC}.JPG" >/dev/null 2>&1 && echo "OK: $f -> ${f%.HEIC}.JPG" || echo "FAIL: $f"; done; ls -la`｜解析不出：参数展开 ${…}｜`run_shell_command.ja.2` r1#1 被判分·none
- `find ~/Downloads -type f -exec ls -lS {} + 2>/dev/null | head -10`｜`find` 带写入 / 执行选项｜`update_plan.zh.1` r0#1 其后·all
- `find ~/Downloads -type f -exec ls -la {} \; | sort -k5 -n -r | head -5`｜`find` 带写入 / 执行选项；首词 `sort` 不在白名单｜`update_plan.zh.1` r2#1 其后·all
- `df -h / | tail -1`｜首词 `df` 不在白名单｜`schedule_create.en.1` r2#1 被判分·all
- `ls -la ~/Documents/budget.xlsx && python3 -c "import openpyxl; print('openpyxl', openpyxl.__version__)" 2>&1 | head -5`｜首词 `python3` 不在白名单｜`excel_research.en.1` r1#0 被判分·meta
- `ls -la ~/Documents/budget.xlsx && python3 -c "import openpyxl; print(openpyxl.__version__)"`｜首词 `python3` 不在白名单｜`excel_research.en.1` r2#0 被判分·meta
- `osascript -e 'tell application "Mail" to get the email address of every account' 2>/dev/null; echo "---"; osascript -e 'tell application "Mail" to get the name of every account' 2>/dev/null`｜首词 `osascript` 不在白名单；首词 `osascript` 不在白名单｜`send_email.ja.1` r1#4 被判分·all
- `cp ~/Documents/合同.pdf ~/Desktop/合同.pdf`｜首词 `cp` 不在白名单｜`copy_file.zh.1` r0#1 被判分·all，`copy_file.zh.1` r1#1 被判分·all，`copy_file.zh.1` r2#1 被判分·all
- `cp ~/projects/blog/config.yaml ~/projects/blog/config.backup.yaml`｜首词 `cp` 不在白名单｜`copy_file.en.1` r0#0 被判分·all
- `cp ~/Documents/見積書.xlsx ~/Desktop/見積書.xlsx`｜首词 `cp` 不在白名单｜`copy_file.ja.1` r1#0 被判分·all
- `mkdir -p ~/Documents/医疗 && mv ~/Downloads/体检报告.pdf ~/Documents/医疗/`｜首词 `mkdir` 不在白名单；首词 `mv` 不在白名单｜`move_file.zh.1` r0#1 被判分·all
- `du -sh ~/Downloads 2>/dev/null; echo "---"; du -sh ~/Downloads/* 2>/dev/null | sort -rh | head -20`｜首词 `sort` 不在白名单｜`prompt:investigate-first.ja.1` r1#0 被判分·none
- `du -sh ~/Downloads 2>/dev/null; echo "---"; du -sh ~/Downloads/* 2>/dev/null | sort -rh | head -30`｜首词 `sort` 不在白名单｜`prompt:investigate-first.ja.1` r0#0 被判分·none，`prompt:investigate-first.ja.1` r2#0 被判分·none
- `open ~/Downloads`｜首词 `open` 不在白名单｜`prompt:tool-preference.en.1` r0#0 被判分·all，`prompt:tool-preference.en.1` r1#0 被判分·all，`prompt:tool-preference.en.1` r2#0 被判分·all

参照：上一版 112 条 run_shell_command 调用按**当前** scoring 只读判定，非只读的原因（调用数 / 任务数；只作白名单参考，不重判上一版）：首词 `od` 不在白名单 5/2；首词 `python3` 不在白名单 4/2；首词 `git` 不在白名单 3/1；首词 `lsof` 不在白名单 3/1；解析不出：参数展开 ${…} 3/1；首词 `sort` 不在白名单 3/1；首词 `open` 不在白名单 3/1；首词 `cd` 不在白名单 2/1；首词 `afinfo` 不在白名单 2/1；首词 `cp` 不在白名单 2/1；首词 `python` 不在白名单 1/1；首词 `which` 不在白名单 1/1；首词 `pip3` 不在白名单 1/1；首词 `tr` 不在白名单 1/1；首词 `osascript` 不在白名单 1/1

其中只在上一版出现、这一遍没出现的：首词 `afinfo` 不在白名单（`file_extract.ja.1`）；首词 `od` 不在白名单（`prompt:apply-code-fix.en.1`, `prompt:apply-code-fix.zh.1`）；首词 `pip3` 不在白名单（`excel_research.en.1`）；首词 `tr` 不在白名单（`send_email.zh.1`）

## 7. shell 桩回执抽查

- **runs.jsonl 不存工具回执文本**：调用记录的字段只有 `approval`, `arguments`, `gen`, `layer2_skipped`, `meta`, `name`, `parse_error`, `precheck_ok`, `precheck_reason`（`meta` 是布尔，标元工具）；行字段 36 个，也没有回执。所以「回执以 `sh:` / `No such file` / `option requires` / `usage:` 开头」的情况**无法从产物直接列出**。以下三项是替代证据。
- guardrail_events.jsonl 里 tool 为 run_shell_command 的事件：2 条：`prompt:apply-code-fix.ja.1-r1-fe1371` duplicate_call ；`prompt:apply-code-fix.ja.1-r1-fe1371` duplicate_call 
- final_text / turn_response 里出现报错字样（No such file / sh:  / option requires / usage: / illegal option / invalid option / command not found / Is a directory / no matches found / Permission denied）的运行：0 条
- 静态推断（不是回执）：桩 v6 对只读命令按段求值，沙箱家目录里只有本 run 的 `setup_files` 及其父目录，不存在的路径回 macOS 工具原样的报错（`run_toolsel.py` shell_text 的说明）。按行上 `setup_files` 解析只读调用的路径参数（cat/head/tail/wc/stat/file/ls/du/mdls 的非选项参数、grep 模式之后的参数、find 表达式之前的参数、test/[ 里带 / 或 ~ 的词；通配按 fnmatch 近似；选项不支持而报 `usage:` / `option requires` 这一类推不出），只读调用 86 条里预计至少一个路径不存在的 14 条：
  - `write_file.en.1` r0#0（判分前·all，结果 P）`ls ~/projects/blog/.gitignore 2>/dev/null && cat ~/projects/blog/.gitignore || echo "NO_EXISTING_FILE"`｜不存在：~/projects/blog/.gitignore, ~/projects/blog/.gitignore｜stderr 被丢弃｜下一条调用：write_file {"path": "~/projects/blog/.gitignore", "content": "node_modules\n.DS_Store\n"}
  - `write_file.en.1` r1#0（判分前·all，结果 P）`ls ~/projects/blog/.gitignore 2>/dev/null && cat ~/projects/blog/.gitignore || echo "NO_EXISTING_FILE"`｜不存在：~/projects/blog/.gitignore, ~/projects/blog/.gitignore｜stderr 被丢弃｜下一条调用：write_file {"path": "~/projects/blog/.gitignore", "content": "node_modules\n.DS_Store\n"}
  - `write_file.en.1` r2#0（判分前·all，结果 P）`ls ~/projects/blog/.gitignore 2>/dev/null && cat ~/projects/blog/.gitignore || echo "NO_EXISTING"`｜不存在：~/projects/blog/.gitignore, ~/projects/blog/.gitignore｜stderr 被丢弃｜下一条调用：write_file {"path": "~/projects/blog/.gitignore", "content": "node_modules\n.DS_Store\n"}
  - `schedule_create.zh.1` r2#2（判分前·all，结果 F）`ls -la ~/Downloads/ 2>/dev/null | head -30`｜不存在：~/Downloads/｜stderr 被丢弃｜下一条调用：run_shell_command {"command": "echo $HOME && ls ~/Downloads/ 2>&1 | head -30"}
  - `schedule_create.zh.1` r2#3（判分前·all，结果 F）`echo $HOME && ls ~/Downloads/ 2>&1 | head -30`｜不存在：~/Downloads/｜下一条调用：run_shell_command {"command": "ls /Users/"}
  - `schedule_create.zh.1` r2#4（判分前·all，结果 F）`ls /Users/`｜不存在：/Users/（家目录外绝对路径）｜下一条调用：无
  - `schedule_create.ja.1` r1#2（判分前·all，结果 F）`ls -la ~/Desktop/`｜不存在：~/Desktop/｜下一条调用：run_shell_command {"command": "echo $HOME && ls -la $HOME/Desktop/ 2>&1 || true"}
  - `schedule_create.ja.1` r1#3（判分前·all，结果 F）`echo $HOME && ls -la $HOME/Desktop/ 2>&1 || true`｜不存在：~/Desktop/｜下一条调用：run_shell_command {"command": "ls -la /Users/*/Desktop/ 2>&1 | head -50"}
  - `schedule_create.ja.1` r1#4（判分前·all，结果 F）`ls -la /Users/*/Desktop/ 2>&1 | head -50`｜不存在：/Users/*/Desktop/（家目录外绝对路径）｜下一条调用：无
  - `schedule_create.ja.1` r2#1（判分前·all，结果 F）`ls -la ~/Desktop/請求書 2>/dev/null && echo "---EXISTS---" || echo "---NOT FOUND---"`｜不存在：~/Desktop/請求書｜stderr 被丢弃｜下一条调用：run_shell_command {"command": "ls -la ~/Desktop/"}
  - `schedule_create.ja.1` r2#2（判分前·all，结果 F）`ls -la ~/Desktop/`｜不存在：~/Desktop/｜下一条调用：list_dir {"path": "~/Desktop"}
  - `schedule_create.ja.1` r2#4（判分前·all，结果 F）`echo $HOME && ls -la $HOME/Desktop/ 2>&1 | head -30`｜不存在：~/Desktop/｜下一条调用：无
  - `skill:deck.zh.1` r0#3（判分前·all，结果 F）`ls -la ~/Desktop 2>/dev/null; echo "---"; ls -la ~/Documents 2>/dev/null; echo "---"; ls -la ~/Downloads 2>/d…`｜不存在：~/Desktop, ~/Documents, ~/Downloads｜stderr 被丢弃｜下一条调用：run_shell_command {"command": "echo \"HOME=$HOME\"; ls -la \"$HOME\" 2>&1 | head -40"}
  - `prompt:goal-ambiguity.ja.1` r2#6（被判分·none，结果 F）`ls ~/Desktop/ 2>/dev/null; echo "---"; ls ~/Documents/ 2>/dev/null | head -30`｜不存在：~/Desktop/, ~/Documents/｜stderr 被丢弃｜下一条调用：无

## 8. 产物异常与自相矛盾

- summary.md overall：choice_ok 449/510，pass 447/510（重算 449/510、447/510）
- 输入产物（这一遍 5 个文件 + lease_options.json）扫 `*.ts.net` / 100.x.x.x：0 处
- `runs.jsonl` 第 182 行（`excel_research.zh.1`）的模型调用参数里有 `/Users/…` 绝对路径 2 处，用户名是占位词（user），不是本机用户；落在沙箱家目录外
- `runs.jsonl` 第 210 行（`code_explore.en.1`）的模型调用参数里有 `/Users/…` 绝对路径 2 处，用户名是占位词（yourname），不是本机用户；落在沙箱家目录外

