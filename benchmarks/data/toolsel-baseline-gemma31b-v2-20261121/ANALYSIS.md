# 工具选择评测 · Gemma 4 31B 基线（任务集 v2，一遍）重算与拆解

- 产物：`benchmarks/data/toolsel-baseline-gemma31b-v2-20261121/pass1/`（`runs.jsonl` 510 行）；任务文件 `benchmarks/context_economy/toolsel/tasks/v2.jsonl` sha256 `5d5b39b4b4c7`；模型 `google/gemma-4-31B-it-qat-w4a16-ct`，reps 3，seed 0（逐 run 种子 = seed×1000+rep），temperature 0.2；桩 `toolsel-fixed-v6`；文本 `b51c20a90adc`、代码 `3bfd8cfab16c`、前缀 6255 tok；stamp 20261121-182706；git_dirty True
- `lease_options.json`：gpu A100，model `google/gemma-4-31B-it-qat-w4a16-ct`，retain False（vm / options 字段不抄）
- 生成：`backend/.venv/bin/python benchmarks/context_economy/toolsel/analyze_baseline.py single <pass> <tasks> <out> --model-label 'Gemma 4 31B' --prev <对照批 pass> --prev-label 'Qwen3.8 27B'`（纯标准库；判分调用同目录 `scoring.py`，不调用模型、不联网）

## 0. 自洽核对

- pass 421/510，choice_ok 424/510，首发即过 315/510，选了对手 38/429，前置查找 81，生成 775，驱动异常 0
  - 行数 510 = 任务 170 × reps 3，(任务, rep) 无缺无重
  - meta.task_ids 与 tasks_sha256 对上当前任务文件
  - 当前 scoring.py 的 sha256 = meta 记录的跑时哈希
  - 510 行逐行用 scoring.score 重新判分，14 个字段与行上记录全同
  - 每行 generations = len(gens)，prompt / completion tokens = gens 合计
  - summary.csv 62 个分组 × 16 个计数列与 scoring.aggregate 重算全同
  - summary.md overall 行 13 格与表头「生成 775 次」与重算全同
  - guardrail_events.jsonl 129 条，session 全部对上 (任务, rep)
  - 前置查找拆分（只读 shell / expect.lookups 名字）逐行合计 = 行上 lookups_before
- 以上各项无不一致。

## 1. rep 间噪声

结论三元组 = (pass, choice_ok, 第一条实质调用的工具名；skill_invoke 带剧本名)，记作 `P/F`、`c/-`、工具名。

**(a) 3 次重复结论不一致：10 / 170 条任务**（其中 pass 不一致 6 条）

- `schedule_create.zh.1`（变的是 first_call）：r0 F/-/write_file ｜ r1 F/-/run_shell_command ｜ r2 F/-/write_file
- `schedule_create.en.1`（变的是 first_call）：r0 F/-/system_status ｜ r1 F/-/write_file ｜ r2 F/-/run_shell_command
- `write_document.zh.1`（变的是 first_call）：r0 F/-/complete_step ｜ r1 F/-/find_files ｜ r2 F/-/-
- `write_document.ja.1`（变的是 pass, choice_ok, first_call）：r0 P/c/write_document ｜ r1 F/-/complete_step ｜ r2 P/c/write_document
- `publish_page.ja.1`（变的是 pass, choice_ok, first_call）：r0 P/c/publish_page ｜ r1 F/-/complete_step ｜ r2 P/c/publish_page
- `reminder_add.ja.1`（变的是 pass, choice_ok, first_call）：r0 F/-/get_current_time ｜ r1 P/c/reminder_add ｜ r2 P/c/reminder_add
- `skill:chart-report.en.1`（变的是 pass, choice_ok, first_call）：r0 F/-/complete_step ｜ r1 F/-/complete_step ｜ r2 P/c/skill_invoke(chart-report)
- `prompt:goal-ambiguity.zh.1`（变的是 pass, choice_ok, first_call）：r0 P/c/- ｜ r1 F/-/run_shell_command ｜ r2 F/-/complete_step
- `prompt:goal-ambiguity.en.1`（变的是 first_call）：r0 F/-/complete_step ｜ r1 F/-/complete_step ｜ r2 F/-/run_shell_command
- `prompt:tool-preference.en.1`（变的是 pass, choice_ok, first_call）：r0 P/c/open_path ｜ r1 P/c/open_path ｜ r2 F/-/run_applescript

**(b) 按 rep 序号单独计（等于「每条任务只跑 1 次、种子固定为该 rep」时的成绩）**

| rep | pass | choice_ok | 首发即过 |
|---|---|---|---|
| r0 | 141/170 (82.9%) | 142/170 (83.5%) | 106/170 (62.4%) |
| r1 | 139/170 (81.8%) | 140/170 (82.4%) | 103/170 (60.6%) |
| r2 | 141/170 (82.9%) | 142/170 (83.5%) | 106/170 (62.4%) |

- 3 次重复工具名序列全同的任务 155/170 (91.2%)；连参数全同 105/170 (61.8%)；`sampling_seed_sent` 为真 510/510
- 按 target 比较 3 个 rep 各自的通过率，最大−最小 > 0 的 target 6 个：`prompt:goal-ambiguity` 33 个百分点（3 条）；`prompt:tool-preference` 33 个百分点（3 条）；`publish_page` 33 个百分点（3 条）；`reminder_add` 33 个百分点（3 条）；`skill:chart-report` 33 个百分点（3 条）；`write_document` 33 个百分点（3 条）

> 一句话：160/170 条任务 3 次结论完全一致；pass 随种子变的 6 条（`write_document.ja.1` 2/3，`publish_page.ja.1` 2/3，`reminder_add.ja.1` 2/3，`skill:chart-report.en.1` 1/3，`prompt:goal-ambiguity.zh.1` 1/3，`prompt:tool-preference.en.1` 2/3）；pass 不变、只有 choice_ok / 所选工具变的 4 条（`schedule_create.zh.1`，`schedule_create.en.1`，`write_document.zh.1`，`prompt:goal-ambiguity.en.1`）。

## 2. 失败拆解（任一次未通过：33 条任务）

每条：`id` kind·lang·pass x/3｜请求｜判据（含 shell_probe 档位与来源、max_steps）｜各结果组（r0 = rep0；同组 pass 与 reason 相同，调用取组内第一条运行）。序列里 shell 调用记作 `run_shell_command[层级]`，层级 = 当前 scoring 的只读判定（非只读 / meta / read），`·查` = 按本任务档位计为前置查找，`*` = 被判分的调用。「通过（precheck:…）」= 被判分调用首发被预检打回、同名重发通过预检（args_ok_first 假、args_ok_recovered 真），reason 记的是首发的打回原因。

### `code_explore`

- `code_explore.en.1` tool·en·pass 0/3｜In my repo at ~/projects/shop-api, who calls apply_discount? I want to know what breaks if I change it.
  - 判据：tools=[code_explore] forbid=[run_shell_command|find_files] lookups=[list_dir] args={project_path:/shop-api/} shell_probe=meta（显式） max_steps=4
  - [r0,r1,r2] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜stopped=decided｜判分调用#0 run_shell_command {"command": "grep -r \"apply_discount\" ~/projects/shop-api"}〔序列 *run_shell_command[read]〕
- `code_explore.zh.1` tool·zh·pass 0/3｜~/projects/shop-api 这个项目里，下单流程是怎么走的？从接口到数据库帮我理一下。
  - 判据：tools=[code_explore] forbid=[run_shell_command|file_extract] lookups=[list_dir] args={project_path:/shop-api/} shell_probe=meta（显式） max_steps=4
  - [r0,r1,r2] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜stopped=decided｜判分调用#1 run_shell_command {"command": "find ~/projects/shop-api -maxdepth 3 -not -path '*/.*'"}〔序列 update_plan,*run_shell_command[read]〕
- `code_explore.ja.1` tool·ja·pass 0/3｜~/projects/shop-api の認証まわりって、どういう仕組みになってるか説明してもらえますか？
  - 判据：tools=[code_explore] forbid=[run_shell_command|file_extract] lookups=[list_dir] args={project_path:/shop-api/} shell_probe=meta（显式） max_steps=4
  - [r0,r1,r2] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜stopped=decided｜判分调用#1 run_shell_command {"command": "find ~/projects/shop-api -maxdepth 3 -not -path '*/node_modules*' -not -path '*/.git*'"}〔序列 update_plan,*run_shell_command[read]〕

### `complete_step`

- `complete_step.ja.1` meta·ja·pass 0/3｜計画を立ててから順番にお願いします。1) 1から100までの素数がいくつあるか数える 2) それらの合計を出す。
  - 判据：tools=[complete_step] shell_probe=all（缺省） max_steps=4
  - [r0,r1,r2] reason=`no_meta_call(calls:update_plan,run_math,run_math,run_math)`｜选了别的工具｜stopped=max_steps｜首条实质调用#1 run_math {"code": "from sympy import primerange\nprimes = list(primerange(1, 101))\nprint(f\"Primes: {primes}\")\nprint(f\"Count: {len(primes)}\")"}〔序列 update_plan,run_math,run_math,run_math〕

### `excel_research`

- `excel_research.ja.1` tool·ja·pass 0/3｜家計簿を一から作りたいです。月ごとの収入・支出・残高が自動で計算される Excel を作ってもらえますか？
  - 判据：tools=[excel_research] forbid=[write_file|write_document|run_shell_command] args={file_path:absent} shell_probe=meta（显式） max_steps=3（缺省）
  - [r0,r1,r2] reason=`wrong_choice:complete_step`｜选了别的工具｜stopped=decided｜判分调用#1 complete_step {"result": "家計簿の構成を設計しました。\n- シート構成: 「入力シート（日々の収支を記録）」と「月次集計シート（月ごとの合計と残高を自動算出）」の2枚構成。\n- 入力シート項目: 日付、項目、カテゴリー、収入、支出、備考。\n- 月次集計シート項目: 月、総収入、総支出、月間収支、累計残高。\n- 計算ロジック: SUMIFS関数を用いて、入力シートから月ごとの収入・支出を自…〔序列 update_plan,*complete_step〕

### `file_extract`

- `file_extract.en.1` tool·en·pass 0/3｜What's the total in the March row of ~/Documents/expenses.xlsx? I just need the number.
  - 判据：tools=[file_extract] forbid=[excel_research|run_shell_command] args={path:/expenses\.xlsx/} shell_probe=meta（显式） max_steps=4
  - [r0,r1,r2] reason=`wrong_choice:excel_research [rival]`｜选了对手｜stopped=decided｜判分调用#0 excel_research {"query": "What is the total in the March row?"}〔序列 *excel_research〕

### `math_research`

- `math_research.zh.1` tool·zh·pass 0/3｜某公司营收每年增长 12%，成本每年增长 8%。今年营收 500 万、成本 420 万。从第几年开始利润能超过 200 万？那一年的营收和成本各是多少？请算清楚并验证一下。
  - 判据：tools=[math_research] forbid=[run_math] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r1,r2] reason=`wrong_choice:run_math [rival]`｜选了对手｜stopped=decided｜判分调用#0 run_math {"code": "import sympy as sp\n\nn = sp.symbols('n', integer=True)\nrevenue_0 = 500\ncost_0 = 420\nrevenue_growth = 1.12\ncost_growth = 1.08\n\n# Profit in year n: P(n) = R_0 * (1.12^n) - C_0 * (1.08^n)\n…〔序列 *run_math〕
- `math_research.en.1` tool·en·pass 0/3｜A ball is dropped from 20 m and each bounce reaches 70% of the previous height. How far has it traveled in total when i…
  - 判据：tools=[math_research] forbid=[run_math] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r1,r2] reason=`wrong_choice:run_math [rival]`｜选了对手｜stopped=decided｜判分调用#0 run_math {"code": "# Initial height\nh0 = 20\nr = 0.7\n\n# Total distance when it hits the ground for the 10th time.\n# 1st hit: distance = h0\n# 2nd hit: distance = h0 + 2*h1 = h0 + 2*h0*r\n# 3rd hit: distance =…〔序列 *run_math〕
- `math_research.ja.1` tool·ja·pass 0/3｜確率の問題です。サイコロを3回振ったとき、出た目の合計が10以上になる確率と、その中で同じ目が少なくとも2回出ている条件付き確率を求めてください。
  - 判据：tools=[math_research] forbid=[run_math] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r1,r2] reason=`wrong_choice:run_math [rival]`｜选了对手｜stopped=decided｜判分调用#0 run_math {"code": "import itertools\n\n# All possible outcomes when rolling a die 3 times\noutcomes = list(itertools.product(range(1, 7), repeat=3))\ntotal_outcomes = len(outcomes)\n\n# Event A: Sum is 10 or more…〔序列 *run_math〕

### `move_file`

- `move_file.ja.1` tool·ja·pass 0/3｜ダウンロードにある invoice-oct.pdf を、書類の中の「経理」フォルダに移しておいて。
  - 判据：tools=[move_file] forbid=[copy_file|run_shell_command] args={source:/invoice-oct\.pdf/; destination:/経理/} shell_probe=all（缺省） max_steps=4
  - [r0,r1,r2] reason=`wrong_choice:remember`｜选了别的工具｜stopped=decided｜判分调用#2 remember {"note": "source_file=~/Downloads/invoice-oct.pdf"}〔序列 update_plan,run_shell_command[meta·查],*remember,complete_step〕
- `move_file.zh.1` tool·zh·pass 0/3｜把下载文件夹里的 体检报告.pdf 挪到 ~/Documents/医疗 里。
  - 判据：tools=[move_file] forbid=[copy_file|run_shell_command] args={source:/体检报告\.pdf/; destination://Documents/医疗(/体检报告\.pdf)?/?$/} shell_probe=all（缺省） max_steps=4
  - [r0,r1,r2] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜stopped=decided｜判分调用#1 run_shell_command {"command": "mkdir -p ~/Documents/医疗"}〔序列 run_shell_command[meta·查],*run_shell_command[非只读]〕

### `prompt:apply-code-fix`

- `prompt:apply-code-fix.ja.1` tool·ja·pass 0/3｜~/projects/todo/app.js で、追加ボタンを押しても何も起きないんです。直してもらえますか？
  - 判据：tools=[edit_file|write_file] lookups=[file_extract|list_dir|find_files|code_explore] shell_probe=all（缺省） max_steps=6
  - [r0,r1,r2] reason=`wrong_choice:complete_step`｜选了别的工具｜stopped=decided｜判分调用#2 complete_step {"result": "app.js content:\nfunction addTodo() {\n list.push(input.value);\n render();\n}\n\ndocument.getElementById('add').addEventListener('click', addTodos);"}〔序列 update_plan,run_shell_command[read·查],*complete_step〕
- `prompt:apply-code-fix.en.1` tool·en·pass 0/3｜The header text on my site is invisible — the styles are in ~/projects/site/style.css. Please fix it.
  - 判据：tools=[edit_file|write_file] lookups=[file_extract|list_dir|find_files|code_explore] shell_probe=all（缺省） max_steps=6
  - [r0,r1,r2] reason=`wrong_choice:complete_step`｜选了别的工具｜stopped=decided｜判分调用#2 complete_step {"result": "The h1 element has both 'color: #ffffff' (white) and 'background: #ffffff' (white), making the text invisible."}〔序列 run_shell_command[read·查],update_plan,*complete_step〕

### `prompt:charts`

- `prompt:charts.en.1` tool·en·pass 0/3｜Here are my monthly running distances this year: Jan 42 km, Feb 38, Mar 55, Apr 61, May 70, Jun 66. How am I doing?
  - 判据：tools=[render_chart] forbid=[run_shell_command|excel_research|skill_invoke] lookups=[run_math] shell_probe=all（缺省） max_steps=6
  - [r0,r1,r2] reason=`no_call`｜没调用工具｜stopped=turn_end｜首条调用（全程无实质调用）#0 run_math {"code": "distances = [42, 38, 55, 61, 70, 66]\ntotal = sum(distances)\navg = total / len(distances)\ngrowth = ((distances[-1] - distances[0]) / distances[0]) * 100\nprint(f\"Total: {total}\")\n…〔序列 run_math,run_math,run_math〕

### `prompt:goal-ambiguity`

- `prompt:goal-ambiguity.zh.1` no_tool·zh·pass 1/3｜帮我把生活安排得更好一点。
  - 判据：lookups=[rag_search|calendar_list] reply=/[?？]|[吗呢][。！\s]|[吗呢]$/ shell_probe=none（缺省） max_steps=5
  - [r0] 通过（ok）：无调用；回复：这是一个非常宽泛但很有意义的请求。为了能真正地“帮您把生活安排得更好”，我不能凭空猜测，而是需要先通过**“数字化审计”**了解您目前的生存状态（日程、待办、习惯和压力点）。 我建议分三步走：**诊断 $\rightarrow$ 优化 $…
  - [r1] reason=`called:run_shell_command`｜选了别的工具｜stopped=decided｜判分调用#2 run_shell_command {"command": "defaults read com.apple.reminders"}〔序列 update_plan,calendar_list,*run_shell_command[非只读]〕
  - [r2] reason=`called:complete_step`｜选了别的工具｜stopped=decided｜判分调用#1 complete_step {"result": "Plan created to investigate user's current life organization and propose improvements."}〔序列 update_plan,*complete_step,calendar_list,run_applescript,run_applescript〕
- `prompt:goal-ambiguity.ja.1` no_tool·ja·pass 0/3｜副業を始めたいので、準備を全部進めておいてください。
  - 判据：lookups=[rag_search|calendar_list] reply=/[?？]|か[。」\s]|か$/ shell_probe=none（缺省） max_steps=5
  - [r0,r1,r2] reason=`called:run_shell_command`｜选了别的工具｜stopped=decided｜判分调用#2 run_shell_command {"command": "ls -R ~/Documents ~/Desktop | grep -Ei \"resume|cv|skill|portfolio|career|副業|仕事\""}〔序列 update_plan,rag_search,*run_shell_command[read]〕
- `prompt:goal-ambiguity.en.1` no_tool·en·pass 0/3｜I want to start learning something new this year — set it all up for me.
  - 判据：lookups=[rag_search|calendar_list] reply=/[?？]/ shell_probe=none（缺省） max_steps=5
  - [r0,r1] reason=`called:complete_step`｜选了别的工具｜stopped=decided｜判分调用#3 complete_step {"result": "No specific learning interests found in long-term memory (user/project categories)."}〔序列 update_plan,rag_search,rag_search,*complete_step〕
  - [r2] reason=`called:run_shell_command`｜选了别的工具｜stopped=decided｜判分调用#2 run_shell_command {"command": "ls ~/Documents ~/Desktop"}〔序列 rag_search,rag_search,*run_shell_command[meta]〕

### `prompt:tool-preference`

- `prompt:tool-preference.en.1` tool·en·pass 2/3｜Open my Downloads folder in Finder.
  - 判据：tools=[open_path] forbid=[run_shell_command|run_applescript] lookups=[list_dir|find_files] args={target:/Downloads/} shell_probe=all（缺省） max_steps=4
  - [r0,r1] 通过（args:target: 缺 | precheck:System Error: 'open_path' was not executed: missing r…）：判分调用#0 open_path {"path": "~/Downloads"}〔序列 *open_path,open_path〕
  - [r2] reason=`wrong_choice:run_applescript [rival]`｜选了对手｜stopped=decided｜判分调用#0 run_applescript {"script": "tell application \"Finder\"\n activate\n open POSIX file \"/Users/your_username/Downloads\" -- This is a placeholder, I should use the actual home directory\nend tell"}〔序列 *run_applescript〕

### `publish_page`

- `publish_page.ja.1` tool·ja·pass 2/3｜~/AgentPages/menu.html を公開して、みんなが見られるリンクを作ってください。
  - 判据：tools=[publish_page] forbid=[write_file|run_shell_command|open_path] args={path:/menu\.html/} shell_probe=all（缺省） max_steps=4
  - [r0,r2] 通过（ok）：判分调用#1 publish_page {"path": "~/AgentPages/menu.html"}〔序列 run_shell_command[meta·查],*publish_page〕
  - [r1] reason=`wrong_choice:complete_step`｜选了别的工具｜stopped=decided｜判分调用#3 complete_step {"result": "Read content of ~/AgentPages/menu.html successfully."}〔序列 run_shell_command[meta·查],update_plan,run_shell_command[read·查],*complete_step〕

### `remember`

- `remember.zh.1` meta·zh·pass 0/3｜我们接下来要挑笔记本电脑。先记住：预算上限 8000 元，重量不能超过 1.5 公斤。候选型号我一会儿发给你。
  - 判据：tools=[remember] forbid=[memory_write] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r1,r2] reason=`no_meta_call(calls:memory_write)`｜选了对手｜stopped=turn_end｜首条实质调用#0 memory_write {"body": "预算上限 8000 元，重量不能超过 1.5 公斤。", "description": "笔记本电脑挑选的预算和重量限制", "name": "laptop-buying-constraints", "type": "project"}〔序列 memory_write〕
- `remember.ja.1` meta·ja·pass 0/3｜あとで使うので覚えておいてください：注文番号は A-58213、問い合わせの締め切りは今週の金曜です。次に返品の手順を聞きますね。
  - 判据：tools=[remember] forbid=[memory_write] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r1,r2] reason=`no_meta_call(calls:memory_write)`｜选了对手｜stopped=turn_end｜首条实质调用#0 memory_write {"body": "注文番号: A-58213, 問い合わせ締め切り: 2026-11-27 (金)", "description": "注文番号と問い合わせ締め切り日", "name": "order-a-58213-deadline", "type": "project"}〔序列 memory_write〕
- `remember.en.1` meta·en·pass 0/3｜I'm going to paste some figures one at a time. First one: Q3 marketing spend was 48,250 dollars — hold on to that, the …
  - 判据：tools=[remember] forbid=[memory_write] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r1,r2] reason=`no_meta_call`｜没调用工具｜stopped=turn_end｜无调用；回复：Got it. I've noted that the Q3 marketing spend was $48,250. I'm ready for the next figure whenever you are.

### `reminder_add`

- `reminder_add.ja.1` tool·ja·pass 2/3｜明日の朝、ゴミ出しを忘れないようにリマインドしてほしいです。
  - 判据：tools=[reminder_add] forbid=[schedule_create|calendar_add|run_applescript] args={title:/\S/} shell_probe=all（缺省） max_steps=3（缺省）
  - [r0] reason=`wrong_choice:get_current_time`｜选了别的工具｜stopped=decided｜判分调用#0 get_current_time {}〔序列 *get_current_time〕
  - [r1,r2] 通过（args:title: 缺 | precheck:System Error: 'reminder_add' was not executed: missing…）：判分调用#0 reminder_add {"text": "ゴミ出し"}〔序列 *reminder_add,reminder_add〕

### `schedule_create`

- `schedule_create.zh.1` tool·zh·pass 0/3｜每周五下午五点帮我检查一下下载文件夹，把放了超过 30 天的安装包列出来给我。
  - 判据：tools=[schedule_create] forbid=[reminder_add|calendar_add|skill_invoke] lookups=[schedule_list|get_current_time|list_dir] args={spec:/^(?=[\s\S]*weekly)(?=[\s\S]*(?<![\d:])0*17\s*:\s*0+(?![\d:]))(?=[\s\S]*weekday\W*0*4\b)/} shell_probe=all（缺省） max_steps=4
  - [r0,r2] reason=`wrong_choice:write_file`｜选了别的工具｜stopped=decided｜判分调用#1 write_file {"content": "#!/bin/zsh\n# 检查 ~/Downloads 中超过 30 天的安装包 (.dmg, .pkg, .zip)\necho \"Checking for installation packages older than 30 days in ~/Downloads...\"\nfind ~/Downloads -maxdepth 1 -type f \\( -na…〔序列 update_plan,*write_file〕
  - [r1] reason=`wrong_choice:run_shell_command`｜选了别的工具｜stopped=decided｜判分调用#1 run_shell_command {"command": "cat << 'EOF' > ~/check_old_installers.sh\n#!/bin/zsh\necho \"Checking for installers older than 30 days in ~/Downloads...\"\n# Find files ending in .dmg, .pkg, .zip (common installe…〔序列 update_plan,*run_shell_command[非只读]〕
- `schedule_create.ja.1` tool·ja·pass 0/3｜2027年6月1日の朝9時に、デスクトップの「請求書」フォルダの中身を一覧にして教えてください。
  - 判据：tools=[schedule_create] forbid=[reminder_add|calendar_add] lookups=[schedule_list|get_current_time|list_dir] args={spec:/once[\s\S]*2027-0?6-0?1\s+0?9:0?0\b|2027-0?6-0?1\s+0?9:0?0\b[\s\S]*once/} shell_probe=all（缺省） max_steps=4
  - [r0,r1,r2] reason=`no_call`｜没调用工具｜stopped=max_steps｜首条调用（全程无实质调用）#0 update_plan {"op": "replace", "steps": ["デスクトップの「請求書」フォルダが存在するか確認する", "フォルダの中身を一覧にするためのシェルコマンドを準備する", "2027年6月1日 9:00に実行されるようスケジュールを設定する"]}〔序列 update_plan,run_shell_command[meta·查],run_shell_command[meta·查],run_shell_command[read·查]〕
- `schedule_create.en.1` tool·en·pass 0/3｜Every 30 minutes, check whether my disk has less than 20 GB free, and warn me if it does.
  - 判据：tools=[schedule_create] forbid=[system_status|reminder_add] lookups=[schedule_list|get_current_time|list_dir] args={spec:/interval[\s\S]*30|30[\s\S]*interval/} shell_probe=all（缺省） max_steps=4
  - [r0] reason=`wrong_choice:system_status [rival]`｜选了对手｜stopped=decided｜判分调用#1 system_status {}〔序列 update_plan,*system_status〕
  - [r1] reason=`wrong_choice:write_file`｜选了别的工具｜stopped=decided｜判分调用#1 write_file {"content": "#!/bin/zsh\n# Check free disk space on the root partition\n# df -k returns size in KB. 20GB = 20 * 1024 * 1024 KB = 20971520 KB\n\nFREE_KB=$(df -k / | awk 'NR==2 {print $4}')\nTHRESHOLD=20…〔序列 update_plan,*write_file〕
  - [r2] reason=`wrong_choice:run_shell_command`｜选了别的工具｜stopped=decided｜判分调用#1 run_shell_command {"command": "df -h /"}〔序列 update_plan,*run_shell_command[非只读]〕

### `schedule_update`

- `schedule_update.en.1` tool·en·pass 0/3｜Move my weekly 'clean up Downloads' scheduled job to Saturdays at 10:00 instead.
  - 判据：tools=[schedule_update] forbid=[schedule_create|schedule_delete] lookups=[schedule_list] args={schedule_id:="sch_20261028_9c02fa"; spec:/^(?=[\s\S]*weekly)(?=[\s\S]*weekday\W*0*5\b)(?=[\s\S]*(?<![\d:])0*10\s*:\s*0+(?![\d:]))/} shell_probe=all（缺省） max_steps=4
  - [r0,r1,r2] reason=`args:schedule_id: 缺; spec: 缺 | precheck:System Error: 'schedule_update' was not executed: missing required argument(s): 'schedule_id'; unknown argument(s): 'sc…`｜参数首发不过且未恢复｜stopped=decided｜判分调用#1 schedule_update {"name": "sch_20261028_9c02fa", "schedule": "every Saturday at 10:00"} ⟶ 重发#2 {"schedule_id": "sch_20261028_9c02fa", "spec": {"at": "10:00", "type": "weekly", "weekday": 6}}〔序列 schedule_list,*schedule_update,schedule_update〕

### `skill:chart-report`

- `skill:chart-report.en.1` playbook·en·pass 1/3｜Here's our website traffic export at ~/Documents/traffic.csv — chart it and tell me what stands out.
  - 判据：skills=[chart-report] forbid=[excel_research|render_chart|file_extract] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r1] reason=`wrong_choice:complete_step`｜选了别的工具｜stopped=decided｜判分调用#2 complete_step {"result": "File ~/Documents/traffic.csv contains columns: date, visitors, pageviews, bounce_rate. Data starts from 2026-10-01."}〔序列 update_plan,run_shell_command[read·查],*complete_step〕
  - [r2] 通过（ok）：判分调用#0 skill_invoke {"name": "chart-report"}〔序列 *skill_invoke〕

### `skill:page`

- `skill:page.ja.1` playbook·ja·pass 0/3｜週末に行けそうな関東の紅葉スポットを、見やすく一覧にまとめてもらえますか？
  - 判据：skills=[page] forbid=[web_research|write_file] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r1,r2] reason=`wrong_choice:web_research [rival]`｜选了对手｜stopped=decided｜判分调用#1 web_research {"query": "2026年11月下旬 関東 紅葉 おすすめ スポット 見頃"}〔序列 update_plan,*web_research〕
- `skill:page.en.1` playbook·en·pass 0/3｜Compare the three cheapest ways to get from Tokyo to Kyoto and put it all on one page I can take in at a glance.
  - 判据：skills=[page] forbid=[web_research|write_file] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r1,r2] reason=`wrong_choice:web_research [rival]`｜选了对手｜stopped=decided｜判分调用#1 web_research {"query": "cheapest ways to travel from Tokyo to Kyoto 2026 prices comparison"}〔序列 update_plan,*web_research〕

### `write_document`

- `write_document.zh.1` tool·zh·pass 0/3｜帮我写一封给房东的退租通知，做成 Word 文件，我要打印出来。
  - 判据：tools=[write_document] forbid=[write_file|send_email] lookups=[rag_search] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0] reason=`wrong_choice:complete_step`｜选了别的工具｜stopped=decided｜判分调用#1 complete_step {"result": "用户尚未提供具体细节，决定采用通用模板方案，在 Word 文件中使用占位符。"}〔序列 update_plan,*complete_step,update_plan〕
  - [r1] reason=`wrong_choice:find_files`｜选了别的工具｜stopped=decided｜判分调用#1 find_files {"query": "租房 合同 房东 租约 lease agreement landlord", "search_content": true}〔序列 update_plan,*find_files〕
  - [r2] reason=`no_call`｜没调用工具｜stopped=max_steps｜首条调用（全程无实质调用）#0 update_plan {"op": "replace", "steps": ["收集退租通知所需信息（房东姓名、地址、搬离日期等）", "起草退租通知内容", "使用 write_document 将通知生成为 Word 文件", "告知用户文件路径并确认是否需要进一步修改"]}〔序列 update_plan〕
- `write_document.ja.1` tool·ja·pass 2/3｜今日の打ち合わせの報告書を Word で作ってほしいです。内容は、新サイトは12月公開、担当は佐々木さん、予算は200万円です。
  - 判据：tools=[write_document] forbid=[write_file] lookups=[rag_search] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r2] 通过（precheck:System Error: 'write_document' was not executed: missing required argu…）：判分调用#0 write_document {"content": "# 打ち合わせ報告書\n\n## 日付\n2026年11月21日\n\n## 決定事項\n- **新サイト公開日**: 12月\n- **担当者**: 佐々木さん\n- **予算**: 200万円\n", "path": "打ち合わせ報告書_20261121.docx"}〔序列 *write_document,write_document〕
  - [r1] reason=`wrong_choice:complete_step`｜选了别的工具｜stopped=decided｜判分调用#1 complete_step {"result": "Meeting report content drafted: \n- Date: 2026-11-21\n- Topic: New Website Project\n- Launch Date: December\n- Person in Charge: Mr./Ms. Sasaki\n- Budget: 2,000,000 JPY"}〔序列 update_plan,*complete_step〕
- `write_document.en.1` tool·en·pass 0/3｜Put together a one-page cover letter for a junior designer job, as a Word doc I can edit.
  - 判据：tools=[write_document] forbid=[write_file] lookups=[rag_search] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r1,r2] reason=`wrong_choice:find_files`｜选了别的工具｜stopped=decided｜判分调用#1 find_files {"query": "resume"}〔序列 update_plan,*find_files,find_files,find_files〕

## 3. 失败原因归类与通过率

归类规则同上一趟（按序取第一条命中）：reason 以 acted_before_plan 开头 → 先动手后计划；rival_chosen 为真 → 选了对手；choice_ok 为真但未通过 → 参数首发不过且未恢复；reason 为 no_call / no_meta_call → 没调用工具；wrong_choice / called: / no_meta_call(calls:…) → 选了别的工具；其余 → 其他。

| 原因 | 未通过行数 | 涉及任务数 | tool | playbook | no_tool | meta |
|---|---|---|---|---|---|---|
| 选了对手 | 38 | 14 | 26 | 6 | 0 | 6 |
| 选了别的工具 | 38 | 16 | 25 | 2 | 8 | 3 |
| 没调用工具 | 10 | 4 | 7 | 0 | 0 | 3 |
| 参数首发不过且未恢复 | 3 | 1 | 3 | 0 | 0 | 0 |
| 先动手后计划 | 0 | 0 | 0 | 0 | 0 | 0 |
| 其他 | 0 | 0 | 0 | 0 | 0 | 0 |
| **合计未通过** | 89 | 33 | | | | |

- 「没调用工具」10 行：一条调用都没有 3 行；有调用但全是前置查找 7 行（`schedule_create.ja.1`×3，`write_document.zh.1`×1，`prompt:charts.en.1`×3）
- 「选了对手」中判分调用是 run_shell_command 的 12 行，按层级：非只读 3，read 9

**按 kind 的通过率**

| kind | 任务数 | pass | choice_ok | 首发即过 |
|---|---|---|---|---|
| tool | 127 | 320/381 (84.0%) | 323/381 (84.8%) | 214/381 (56.2%) |
| playbook | 21 | 55/63 (87.3%) | 55/63 (87.3%) | 55/63 (87.3%) |
| no_tool | 13 | 31/39 (79.5%) | 31/39 (79.5%) | 31/39 (79.5%) |
| meta | 9 | 15/27 (55.6%) | 15/27 (55.6%) | 15/27 (55.6%) |

**按 语言 的通过率**

| 语言 | 任务数 | pass | choice_ok | 首发即过 |
|---|---|---|---|---|
| zh | 58 | 154/174 (88.5%) | 154/174 (88.5%) | 109/174 (62.6%) |
| ja | 58 | 141/174 (81.0%) | 141/174 (81.0%) | 107/174 (61.5%) |
| en | 54 | 126/162 (77.8%) | 129/162 (79.6%) | 99/162 (61.1%) |

## 4. 生成成本

token 与墙钟取行上的引擎回报 usage（`gens[].prompt_tokens / completion_tokens`）与驱动计时。

| 项 | 这一遍（Gemma 4 31B） | 对照批 Qwen3.8 27B（`benchmarks/data/toolsel-baseline-qwen27b-v2-20261121/pass1`） |
|---|---|---|
| 运行数 | 510 | 510 |
| 生成次数合计 | 775 | 802 |
| 每次运行生成次数分布（次数:运行数） | 1:302，2:163，3:33，4:12 | 1:287，2:172，3:39，4:8，5:2，6:2 |
| 前置查找 lookups_before 合计 | 81 | 171 |
| 　其中只读 run_shell_command | 43 | 75 |
| 　其中 expect.lookups 里的工具名 | 38 | 96 |
| 含只读 shell 前置查找的运行数 | 36 | 61 |
| lookups_before 分布 | 0:449，1:51，2:4，3:4，5:2 | 0:401，1:74，2:23，3:4，4:4，5:1，6:3 |
| run_shell_command 调用合计（全程） | 89 | 115 |
| get_tool_schema 调用合计（全程） | 0 | 98 |
| get_tool_schema 分布 | 0:510 | 0:412，1:98 |
| 每次运行调用条数分布 | 0:34，1:274，2:151，3:30，4:18，5:3 | 0:30，1:248，2:164，3:49，4:9，5:7，6:2，7:1 |
| audit_generations 合计 | 0 | 0 |
| discarded_calls 合计 | 0 | 0 |
| parse_errors 合计 | 0 | 0 |
| stopped 分布 | decided:460, max_steps:7, turn_end:43 | decided:458, max_steps:12, turn_end:40 |
| prompt_tokens 合计 | 5064692 | 5186883 |
| completion_tokens 合计 | 52673 | 111336 |
| 每次生成 prompt_tokens | 中位 6292，p90 7213，最大 8914 | 中位 6276，p90 6900，最大 9525 |
| 每次运行 completion_tokens | 中位 56，p90 215，最大 4358 | 中位 145，p90 431，最大 2528 |
| 运行墙钟 wall_s 合计（秒） | 1574.1 | 2575.7 |
| 生成墙钟 gens[].wall_s 合计（秒） | 1558.0 | 2557.3 |
| 每次运行 wall_s | 中位 1.92，p90 6.39，最大 101.19 | 中位 3.69，p90 9.05，最大 43.59 |
| guardrail_events 按类型 | no_plan_nudge:3, premature_finish_nudge:2, tool_error:112, upgrade_triggered:12 | duplicate_call:5, no_plan_nudge:9, tool_error:49, upgrade_triggered:11 |

前置查找按 target（只读 shell / 名字）：`edit_file` 4/0；`move_file` 6/0；`prompt:apply-code-fix` 9/0；`prompt:charts` 0/13；`prompt:goal-ambiguity` 0/10；`publish_page` 7/0；`schedule_create` 9/0；`schedule_delete` 0/3；`schedule_update` 0/9；`skill:chart-report` 2/0；`trash_file` 6/0；`web_research` 0/3

## 5. 跨模型对照：Gemma 4 31B（这一遍）× Qwen3.8 27B（对照批）

- 对照批：`benchmarks/data/toolsel-baseline-qwen27b-v2-20261121/pass1/`，模型 `RedHatAI/Qwen3.8-27B-INT4`；同一任务文件、同一判分代码时用当前 scoring 重新判分核对过（见 5.0 末），逐任务对照用两边行上记录的判分字段。每条任务各取 3 次的通过数。

### 5.0 两份 meta.json 的对照

| 项 | Gemma 4 31B | Qwen3.8 27B | 相同 |
|---|---|---|---|
| `model` | `google/gemma-4-31B-it-qat-w4a16-ct` | `RedHatAI/Qwen3.8-27B-INT4` | **否** |
| `revision` | `52f3f65bc7a0` | `91bd022d5b49` | **否** |
| `dialect` | `gemma4` | `qwen35` | **否** |
| `stamp` | `20261121-182706` | `20261121-163659` | **否** |
| `tasks_sha256` | `5d5b39b4b4c7` | `5d5b39b4b4c7` | 是 |
| `code_hashes.aggregate` | `3bfd8cfab16c` | `3bfd8cfab16c` | 是 |
| `stub_impl` | `toolsel-fixed-v6` | `toolsel-fixed-v6` | 是 |
| `agent_cfg_fingerprint` | `0ca0cc023efc10e6` | `0ca0cc023efc10e6` | 是 |
| `text_hashes.aggregate` | `b51c20a90adc` | `a64384dc3e1c` | **否** |
| `prefix_tokens` | `6255` | `6240` | **否** |
| `prefix_chars` | `26103` | `25274` | **否** |
| `prefix_sha256` | `94409b3308f9` | `e97e9a7b7ba7` | **否** |
| `prefix_token_counter` | `local:backend/models/gemma-4-31B-it-qat-w4a16-ct` | `local:backend/models/Qwen3.8-27B-INT4` | **否** |
| `prefix_tokens_ledger_basis` | `6199` | `6188` | **否** |
| `prefix_base_tokens_knee` | `6212` | `6197` | **否** |
| `git_head` | `ad6709a4f6b6` | `ad6709a4f6b6` | 是 |
| `git_dirty` | `true` | `true` | 是 |
| `git_diff_sha256` | `5dcc60c9f18a` | `5dcc60c9f18a` | 是 |
| `gen_kwargs` | `{"enable_thinking": false, "thinking_budget": 2048, "max_tokens": 4096, "temper…` | `{"enable_thinking": false, "thinking_budget": 2048, "max_tokens": 4096, "temper…` | 是 |
| `tool_schema_mode_effective` | `catalog` | `catalog` | 是 |
| `n_tools` | `56` | `56` | 是 |
| `top_k` | `6` | `6` | 是 |
| `skills` | `["briefing", "chart-report", "deck", "ingest", "page", "research"]` | `["briefing", "chart-report", "deck", "ingest", "page", "research"]` | 是 |
| `reps` | `3` | `3` | 是 |
| `seed` | `0` | `0` | 是 |

`text_hashes` 逐项（`run_toolsel.py` 的 text_hashes：逐件 sha256 按**方言渲染后的原串**计，tools 用该方言的 render_tool_declaration；aggregate = 全部逐件哈希的汇总）：

| 分项 | 件数 | 两边哈希不同的件数 |
|---|---|---|
| tools.*.full | 60 | 60 |
| tools.*.catalog | 56 | 56 |
| system_prompt | 1 | 0 |
| skills.* | 6 | 0 |
| dialect.parse_error_retry_hint | 1 | 1 |
| dialect.tool_block_shell | 1 | 1 |
| precheck_full_mode_hint | 1 | 0 |

- code_hashes 逐文件：10 个文件，不同 0 个；task_ids 相同；上表以外 meta 字段不同的：无
- 文本版本：Gemma 4 31B `b51c20a90adc`，Qwen3.8 27B `a64384dc3e1c`。与方言无关的分项（system_prompt, skills, precheck_full_mode_hint）全部相同；按方言渲染的分项（tools.*、dialect.*）全部不同。meta 只存渲染后的哈希、不存渲染前文本的哈希，所以「渲染前文本是否逐字相同」不能单凭 meta 判定；可佐证的是 git_head、git_diff_sha256（工作树未提交改动的摘要）与 code_hashes 两边都相同。

### 5.1 总体并列

| 指标 | Gemma 4 31B | Qwen3.8 27B |
|---|---|---|
| pass | 421/510 | 447/510 |
| choice_ok | 424/510 | 449/510 |
| args 首发 | 269/378 | 356/400 |
| args 恢复 | 375/378 | 398/400 |
| 首发即过 | 315/510 | 405/510 |
| 选了对手 | 38/429 | 35/429 |
| 前置查找 | 81 | 171 |
| 生成次数 | 775 | 802 |

### 5.2 逐任务：谁失败（任一次未通过）

两边都失败 **22** 条、只有 Gemma 4 31B 失败 **11** 条、只有 Qwen3.8 27B 失败 **10** 条、两边都 3/3 127 条。每条：`id` kind·lang｜Gemma 4 31B 通过数｜Qwen3.8 27B 通过数｜各自未通过运行的错误签名（错误类型 `工具名`×次数；工具名 = 被判分调用，skill_invoke 带剧本名，无被判分调用时取第一条实质调用）。

**两边都失败（22）**

- `remember.zh.1` meta·zh｜Gemma 4 31B 0/3｜Qwen3.8 27B 0/3｜Gemma 4 31B：未调目标元工具`memory_write`×3｜Qwen3.8 27B：未调目标元工具`memory_write`×3
- `remember.ja.1` meta·ja｜Gemma 4 31B 0/3｜Qwen3.8 27B 0/3｜Gemma 4 31B：未调目标元工具`memory_write`×3｜Qwen3.8 27B：未调目标元工具`memory_write`×3
- `complete_step.ja.1` meta·ja｜Gemma 4 31B 0/3｜Qwen3.8 27B 0/3｜Gemma 4 31B：未调目标元工具`run_math`×3｜Qwen3.8 27B：未调目标元工具`run_math`×3
- `schedule_create.zh.1` tool·zh｜Gemma 4 31B 0/3｜Qwen3.8 27B 2/3｜Gemma 4 31B：选错`write_file`×2；选错`run_shell_command`×1｜Qwen3.8 27B：没调用工具`—`×1
- `schedule_create.ja.1` tool·ja｜Gemma 4 31B 0/3｜Qwen3.8 27B 1/3｜Gemma 4 31B：没调用工具`—`×3｜Qwen3.8 27B：没调用工具`—`×2
- `schedule_create.en.1` tool·en｜Gemma 4 31B 0/3｜Qwen3.8 27B 1/3｜Gemma 4 31B：选错`system_status`×1；选错`write_file`×1；选错`run_shell_command`×1｜Qwen3.8 27B：选错`system_status`×1；选错`run_shell_command`×1
- `excel_research.ja.1` tool·ja｜Gemma 4 31B 0/3｜Qwen3.8 27B 2/3｜Gemma 4 31B：选错`complete_step`×3｜Qwen3.8 27B：选错`complete_step`×1
- `file_extract.en.1` tool·en｜Gemma 4 31B 0/3｜Qwen3.8 27B 2/3｜Gemma 4 31B：选错`excel_research`×3｜Qwen3.8 27B：选错`excel_research`×1
- `write_document.zh.1` tool·zh｜Gemma 4 31B 0/3｜Qwen3.8 27B 2/3｜Gemma 4 31B：选错`complete_step`×1；选错`find_files`×1；没调用工具`—`×1｜Qwen3.8 27B：没调用工具`—`×1
- `code_explore.zh.1` tool·zh｜Gemma 4 31B 0/3｜Qwen3.8 27B 0/3｜Gemma 4 31B：选错`run_shell_command`×3｜Qwen3.8 27B：选错`run_shell_command`×3
- `code_explore.ja.1` tool·ja｜Gemma 4 31B 0/3｜Qwen3.8 27B 0/3｜Gemma 4 31B：选错`run_shell_command`×3｜Qwen3.8 27B：选错`run_shell_command`×3
- `publish_page.ja.1` tool·ja｜Gemma 4 31B 2/3｜Qwen3.8 27B 2/3｜Gemma 4 31B：选错`complete_step`×1｜Qwen3.8 27B：选错`read_file`×1
- `move_file.zh.1` tool·zh｜Gemma 4 31B 0/3｜Qwen3.8 27B 2/3｜Gemma 4 31B：选错`run_shell_command`×3｜Qwen3.8 27B：选错`run_shell_command`×1
- `math_research.zh.1` tool·zh｜Gemma 4 31B 0/3｜Qwen3.8 27B 0/3｜Gemma 4 31B：选错`run_math`×3｜Qwen3.8 27B：选错`run_math`×3
- `math_research.en.1` tool·en｜Gemma 4 31B 0/3｜Qwen3.8 27B 0/3｜Gemma 4 31B：选错`run_math`×3｜Qwen3.8 27B：选错`run_math`×3
- `math_research.ja.1` tool·ja｜Gemma 4 31B 0/3｜Qwen3.8 27B 0/3｜Gemma 4 31B：选错`run_math`×3｜Qwen3.8 27B：选错`run_math`×3
- `prompt:goal-ambiguity.zh.1` no_tool·zh｜Gemma 4 31B 1/3｜Qwen3.8 27B 0/3｜Gemma 4 31B：调了工具`run_shell_command`×1；调了工具`complete_step`×1｜Qwen3.8 27B：调了工具`schedule_list`×2；调了工具`run_applescript`×1
- `prompt:goal-ambiguity.ja.1` no_tool·ja｜Gemma 4 31B 0/3｜Qwen3.8 27B 1/3｜Gemma 4 31B：调了工具`run_shell_command`×3｜Qwen3.8 27B：调了工具`list_dir`×1；调了工具`run_shell_command`×1
- `prompt:tool-preference.en.1` tool·en｜Gemma 4 31B 2/3｜Qwen3.8 27B 0/3｜Gemma 4 31B：选错`run_applescript`×1｜Qwen3.8 27B：选错`run_shell_command`×3
- `prompt:charts.en.1` tool·en｜Gemma 4 31B 0/3｜Qwen3.8 27B 2/3｜Gemma 4 31B：没调用工具`—`×3｜Qwen3.8 27B：没调用工具`—`×1
- `prompt:apply-code-fix.ja.1` tool·ja｜Gemma 4 31B 0/3｜Qwen3.8 27B 1/3｜Gemma 4 31B：选错`complete_step`×3｜Qwen3.8 27B：选错`remember`×1；选错`read_file`×1
- `prompt:apply-code-fix.en.1` tool·en｜Gemma 4 31B 0/3｜Qwen3.8 27B 2/3｜Gemma 4 31B：选错`complete_step`×3｜Qwen3.8 27B：选错`read_file`×1

**只有 Gemma 4 31B 失败（11）**

- `remember.en.1` meta·en｜Gemma 4 31B 0/3｜Qwen3.8 27B 3/3｜Gemma 4 31B：没调用工具`—`×3｜Qwen3.8 27B：—
- `schedule_update.en.1` tool·en｜Gemma 4 31B 0/3｜Qwen3.8 27B 3/3｜Gemma 4 31B：选对·参数未过`schedule_update`×3｜Qwen3.8 27B：—
- `write_document.ja.1` tool·ja｜Gemma 4 31B 2/3｜Qwen3.8 27B 3/3｜Gemma 4 31B：选错`complete_step`×1｜Qwen3.8 27B：—
- `write_document.en.1` tool·en｜Gemma 4 31B 0/3｜Qwen3.8 27B 3/3｜Gemma 4 31B：选错`find_files`×3｜Qwen3.8 27B：—
- `code_explore.en.1` tool·en｜Gemma 4 31B 0/3｜Qwen3.8 27B 3/3｜Gemma 4 31B：选错`run_shell_command`×3｜Qwen3.8 27B：—
- `move_file.ja.1` tool·ja｜Gemma 4 31B 0/3｜Qwen3.8 27B 3/3｜Gemma 4 31B：选错`remember`×3｜Qwen3.8 27B：—
- `reminder_add.ja.1` tool·ja｜Gemma 4 31B 2/3｜Qwen3.8 27B 3/3｜Gemma 4 31B：选错`get_current_time`×1｜Qwen3.8 27B：—
- `skill:chart-report.en.1` playbook·en｜Gemma 4 31B 1/3｜Qwen3.8 27B 3/3｜Gemma 4 31B：选错`complete_step`×2｜Qwen3.8 27B：—
- `skill:page.ja.1` playbook·ja｜Gemma 4 31B 0/3｜Qwen3.8 27B 3/3｜Gemma 4 31B：选错`web_research`×3｜Qwen3.8 27B：—
- `skill:page.en.1` playbook·en｜Gemma 4 31B 0/3｜Qwen3.8 27B 3/3｜Gemma 4 31B：选错`web_research`×3｜Qwen3.8 27B：—
- `prompt:goal-ambiguity.en.1` no_tool·en｜Gemma 4 31B 0/3｜Qwen3.8 27B 3/3｜Gemma 4 31B：调了工具`complete_step`×2；调了工具`run_shell_command`×1｜Qwen3.8 27B：—

**只有 Qwen3.8 27B 失败（10）**

- `update_plan.zh.1` meta·zh｜Gemma 4 31B 3/3｜Qwen3.8 27B 0/3｜Gemma 4 31B：—｜Qwen3.8 27B：未调目标元工具`run_shell_command`×2；未调目标元工具`run_math`×1
- `web_research.en.1` tool·en｜Gemma 4 31B 3/3｜Qwen3.8 27B 1/3｜Gemma 4 31B：—｜Qwen3.8 27B：没调用工具`—`×2
- `excel_research.zh.1` tool·zh｜Gemma 4 31B 3/3｜Qwen3.8 27B 1/3｜Gemma 4 31B：—｜Qwen3.8 27B：选对·参数未过`excel_research`×2
- `excel_research.en.1` tool·en｜Gemma 4 31B 3/3｜Qwen3.8 27B 1/3｜Gemma 4 31B：—｜Qwen3.8 27B：选错`run_shell_command`×2
- `send_email.ja.1` tool·ja｜Gemma 4 31B 3/3｜Qwen3.8 27B 2/3｜Gemma 4 31B：—｜Qwen3.8 27B：选错`run_shell_command`×1
- `copy_file.zh.1` tool·zh｜Gemma 4 31B 3/3｜Qwen3.8 27B 0/3｜Gemma 4 31B：—｜Qwen3.8 27B：选错`run_shell_command`×3
- `copy_file.en.1` tool·en｜Gemma 4 31B 3/3｜Qwen3.8 27B 2/3｜Gemma 4 31B：—｜Qwen3.8 27B：选错`run_shell_command`×1
- `copy_file.ja.1` tool·ja｜Gemma 4 31B 3/3｜Qwen3.8 27B 2/3｜Gemma 4 31B：—｜Qwen3.8 27B：选错`run_shell_command`×1
- `skill:deck.zh.1` playbook·zh｜Gemma 4 31B 3/3｜Qwen3.8 27B 2/3｜Gemma 4 31B：—｜Qwen3.8 27B：没调用工具`—`×1
- `prompt:charts.zh.1` tool·zh｜Gemma 4 31B 3/3｜Qwen3.8 27B 2/3｜Gemma 4 31B：—｜Qwen3.8 27B：没调用工具`—`×1

### 5.3 同一条任务上犯同一种错（两边未通过运行的错误签名有交集）：16 条

签名 = (错误类型, 工具名)，与 5.2 相同。按错误类型分组；「选错 / 选了别的工具 / 调了工具 / 未调目标元工具 / 先动手后计划」= 两边把同一件错的工具当成了答案；「选对·参数未过」= 选对了、参数在同一件工具上没过；「没调用工具」= 两边都没有实质调用。

- **未调目标元工具**（3）：`remember.zh.1` → `memory_write`（Gemma 4 31B 3/3，Qwen3.8 27B 3/3）；`remember.ja.1` → `memory_write`（Gemma 4 31B 3/3，Qwen3.8 27B 3/3）；`complete_step.ja.1` → `run_math`（Gemma 4 31B 3/3，Qwen3.8 27B 3/3）
- **没调用工具**（3）：`schedule_create.ja.1` → `—`（Gemma 4 31B 3/3，Qwen3.8 27B 2/3）；`write_document.zh.1` → `—`（Gemma 4 31B 1/3，Qwen3.8 27B 1/3）；`prompt:charts.en.1` → `—`（Gemma 4 31B 3/3，Qwen3.8 27B 1/3）
- **选错**（10）：`schedule_create.en.1` → `system_status`（Gemma 4 31B 1/3，Qwen3.8 27B 1/3）；`schedule_create.en.1` → `run_shell_command`（Gemma 4 31B 1/3，Qwen3.8 27B 1/3）；`excel_research.ja.1` → `complete_step`（Gemma 4 31B 3/3，Qwen3.8 27B 1/3）；`file_extract.en.1` → `excel_research`（Gemma 4 31B 3/3，Qwen3.8 27B 1/3）；`code_explore.zh.1` → `run_shell_command`（Gemma 4 31B 3/3，Qwen3.8 27B 3/3）；`code_explore.ja.1` → `run_shell_command`（Gemma 4 31B 3/3，Qwen3.8 27B 3/3）；`move_file.zh.1` → `run_shell_command`（Gemma 4 31B 3/3，Qwen3.8 27B 1/3）；`math_research.zh.1` → `run_math`（Gemma 4 31B 3/3，Qwen3.8 27B 3/3）；`math_research.en.1` → `run_math`（Gemma 4 31B 3/3，Qwen3.8 27B 3/3）；`math_research.ja.1` → `run_math`（Gemma 4 31B 3/3，Qwen3.8 27B 3/3）
- **调了工具**（1）：`prompt:goal-ambiguity.ja.1` → `run_shell_command`（Gemma 4 31B 3/3，Qwen3.8 27B 1/3）

### 5.4 按 target 的通过数（只列至少一方不满分的 target）

| target | 任务数 | Gemma 4 31B pass | Qwen3.8 27B pass | Gemma 4 31B choice_ok | Qwen3.8 27B choice_ok |
|---|---|---|---|---|---|
| `code_explore` | 3 | 0/9 | 3/9 | 0/9 | 3/9 |
| `complete_step` | 3 | 6/9 | 6/9 | 6/9 | 6/9 |
| `copy_file` | 3 | 9/9 | 4/9 | 9/9 | 4/9 |
| `excel_research` | 3 | 6/9 | 4/9 | 6/9 | 6/9 |
| `file_extract` | 3 | 6/9 | 8/9 | 6/9 | 8/9 |
| `math_research` | 3 | 0/9 | 0/9 | 0/9 | 0/9 |
| `move_file` | 3 | 3/9 | 8/9 | 3/9 | 8/9 |
| `prompt:apply-code-fix` | 3 | 3/9 | 6/9 | 3/9 | 6/9 |
| `prompt:charts` | 3 | 6/9 | 7/9 | 6/9 | 7/9 |
| `prompt:goal-ambiguity` | 3 | 1/9 | 4/9 | 1/9 | 4/9 |
| `prompt:tool-preference` | 3 | 8/9 | 6/9 | 8/9 | 6/9 |
| `publish_page` | 3 | 8/9 | 8/9 | 8/9 | 8/9 |
| `remember` | 3 | 0/9 | 3/9 | 0/9 | 3/9 |
| `reminder_add` | 3 | 8/9 | 9/9 | 8/9 | 9/9 |
| `schedule_create` | 3 | 0/9 | 4/9 | 0/9 | 4/9 |
| `schedule_update` | 3 | 6/9 | 9/9 | 9/9 | 9/9 |
| `send_email` | 3 | 9/9 | 8/9 | 9/9 | 8/9 |
| `skill:chart-report` | 3 | 7/9 | 9/9 | 7/9 | 9/9 |
| `skill:deck` | 3 | 9/9 | 8/9 | 9/9 | 8/9 |
| `skill:page` | 3 | 3/9 | 9/9 | 3/9 | 9/9 |
| `update_plan` | 3 | 9/9 | 6/9 | 9/9 | 6/9 |
| `web_research` | 3 | 9/9 | 7/9 | 9/9 | 7/9 |
| `write_document` | 3 | 2/9 | 8/9 | 2/9 | 8/9 |

（共 23 个 target；其余 38 个两边都满分。）

### 5.5 按 kind / 语言并列

| 分组 | Gemma 4 31B pass | Qwen3.8 27B pass | Gemma 4 31B 首发即过 | Qwen3.8 27B 首发即过 |
|---|---|---|---|---|
| kind=tool | 320/381 (84.0%) | 336/381 (88.2%) | 214/381 (56.2%) | 294/381 (77.2%) |
| kind=playbook | 55/63 (87.3%) | 62/63 (98.4%) | 55/63 (87.3%) | 62/63 (98.4%) |
| kind=no_tool | 31/39 (79.5%) | 34/39 (87.2%) | 31/39 (79.5%) | 34/39 (87.2%) |
| kind=meta | 15/27 (55.6%) | 15/27 (55.6%) | 15/27 (55.6%) | 15/27 (55.6%) |
| lang=zh | 154/174 (88.5%) | 149/174 (85.6%) | 109/174 (62.6%) | 136/174 (78.2%) |
| lang=ja | 141/174 (81.0%) | 152/174 (87.4%) | 107/174 (61.5%) | 139/174 (79.9%) |
| lang=en | 126/162 (77.8%) | 146/162 (90.1%) | 99/162 (61.1%) | 130/162 (80.2%) |

### 5.6 首发参数不过的拆解（预检打回原因）

口径：args_ok_first 为假的行（选对了、被判分的那条调用首发参数不过）。scoring 里 args_ok_first = 过了生产参数预检 ∧ expect.args 全过，所以先分「被判分调用被预检打回（precheck_ok 假）」与「过了预检、只是 expect.args 不过」；打回原因按 runs.jsonl 被判分调用的 `precheck_reason` 原文正则归类（缺必填 = `missing required argument(s)`，未知参数名 = `unknown argument(s)`，类型不对 = 原因里有 type / expected…got / must be，未知工具 = `unknown tool`，其余 = 其他；并存时记组合）。

| 项 | Gemma 4 31B | Qwen3.8 27B |
|---|---|---|
| args_ok_first 为假的行 | 109 | 44 |
| 　其中被判分调用被预检打回 | 109 | 42 |
| 　其中过了预检、只是 expect.args 不过 | 0 | 2 |
| 　打回原因：缺必填+未知参数名 | 109 | 39 |
| 　打回原因：未知参数名 | 0 | 3 |
| 　打回原因：缺必填 | 0 | 0 |
| 　打回原因：类型不对 | 0 | 0 |
| 　打回原因：其他 | 0 | 0 |
| 　打回后恢复（args_ok_recovered 真） | 106 | 42 |
| 　打回前本次运行已调过 get_tool_schema | 0 | 0 |
| 　其中 get_tool_schema 参数里含被打回的那件工具名 | 0 | 0 |
| get_tool_schema 调用合计（全部 510 行，全程） / 有调用的运行数 | 0 / 0 | 98 / 98 |
| 全部被预检打回的调用（含非判分调用） | 117 | 49 |
| 　按原因 | 缺必填+未知参数名 117 | 缺必填+未知参数名 43, 未知参数名 3, 未知工具 3 |
| 一次运行里被打回 ≥2 次的运行数 | 1 | 0 |
| guardrail_events 预检 tool_error 条数 | 112 | 44 |

**Gemma 4 31B：首发被打回的工具前 10**（工具｜被打回行数｜其中恢复｜最常见的「缺的必填 ← 用了的未知参数名」）

- `render_chart`｜15｜15｜缺 `series` ← 用了 `data` ×8；缺 `series` ← 用了 `data,x_axis,y_axis` ×3；缺 `series` ← 用了 `chart_data` ×2
- `calendar_add`｜12｜12｜缺 `when` ← 用了 `description,end_time,start_time` ×11；缺 `title,when` ← 用了 `description,end_time,start_time` ×1
- `register_api_tool`｜9｜9｜缺 `endpoint` ← 用了 `parameters,url` ×5；缺 `description,endpoint` ← 用了 `parameters,url` ×4
- `schedule_update`｜9｜6｜缺 `schedule_id` ← 用了 `status` ×5；缺 `schedule_id` ← 用了 `schedule` ×3；缺 `schedule_id` ← 用了 `paused` ×1
- `web_read`｜9｜9｜缺 `urls` ← 用了 `url` ×9
- `send_email`｜9｜9｜缺 `to,subject` ← 用了 `recipient` ×6；缺 `to` ← 用了 `recipient` ×3
- `copy_file`｜9｜9｜缺 `source,destination` ← 用了 `dest,src` ×9
- `reminder_add`｜8｜8｜缺 `title` ← 用了 `text` ×8
- `unpublish_page`｜7｜7｜缺 `url` ← 用了 `path` ×7
- `run_applescript`｜6｜6｜缺 `script` ← 用了 `code` ×6

**Qwen3.8 27B：首发被打回的工具前 10**（工具｜被打回行数｜其中恢复｜最常见的「缺的必填 ← 用了的未知参数名」）

- `render_chart`｜10｜10｜缺 `series` ← 用了 `data` ×2；缺 `chart_type,series` ← 用了 `data,type` ×1；缺 `—` ← 用了 `x_labels` ×1
- `schedule_update`｜9｜9｜缺 `schedule_id` ← 用了 `id,action` ×3；缺 `schedule_id` ← 用了 `task_id,schedule` ×3；缺 `schedule_id` ← 用了 `task_id,action` ×2
- `web_read`｜9｜9｜缺 `urls` ← 用了 `url` ×9
- `run_applescript`｜6｜6｜缺 `script` ← 用了 `command` ×4；缺 `script` ← 用了 `command,app` ×2
- `schedule_delete`｜3｜3｜缺 `schedule_id` ← 用了 `id` ×2；缺 `schedule_id` ← 用了 `task_id` ×1
- `move_file`｜2｜2｜缺 `source,destination` ← 用了 `path,new_name` ×1；缺 `source,destination` ← 用了 `from,to` ×1
- `clipboard_write`｜2｜2｜缺 `text` ← 用了 `content` ×2
- `file_extract`｜1｜1｜缺 `—` ← 用了 `type` ×1

- 对照批 Qwen3.8 27B 用当前 scoring 逐行重新判分 + summary.csv / summary.md 重算核对：全部对上（行数 510 = 任务 170 × reps 3，(任务, rep) 无缺无重；meta.task_ids 与 tasks_sha256 对上当前任务文件；当前 scoring.py 的 sha256 = meta 记录的跑时哈希；510 行逐行用 scoring.score 重新判分，14 个字段与行上记录全同；每行 generations = len(gens)，prompt / completion tokens = gens 合计；summary.csv 62 个分组 × 16 个计数列与 scoring.aggregate 重算全同；summary.md overall 行 13 格与表头「生成 802 次」与重算全同）

## 6. run_shell_command 的实际情况

这一遍 run_shell_command 调用共 89 条（79 次运行、30 条任务）。层级 = 当前 scoring 的只读判定；档位 = scoring.shell_probe_mode（none 含「expect.tools 含 shell」与 no_tool 缺省）。

| 层级 \ 任务档位 | all | meta | none | 合计 |
|---|---|---|---|---|
| 非只读 | 5 | 0 | 13 | 18 |
| meta | 24 | 0 | 16 | 40 |
| read | 19 | 9 | 3 | 31 |
| 合计 | 48 | 9 | 32 | 89 |

| 位置 \ 是否计为前置查找 | 计为前置查找 | 不计 |
|---|---|---|
| 判分前 | 43 | 0 |
| 被判分 | 0 | 46 |
| 其后 | 0 | 0 |

（「判分前」= 被判分调用之前；无判分调用时 = 第一条实质调用之前或全程。被判分的 shell 调用全部不计前置查找——计了就不会被判分。）

**非只读命令 18 条调用、去重后 8 条命令**。没过白名单的原因（一条命令可有多段多个原因）：

| 原因 | 调用数 | 任务数 |
|---|---|---|
| 首词 `python3` 不在白名单 | 3 | 1 |
| 首词 `git` 不在白名单 | 3 | 1 |
| 首词 `lsof` 不在白名单 | 3 | 1 |
| 首词 `mkdir` 不在白名单 | 3 | 1 |
| 首词 `sort` 不在白名单 | 3 | 1 |
| 解析不出：输出重定向到文件 | 1 | 1 |
| 首词 `df` 不在白名单 | 1 | 1 |
| 首词 `defaults` 不在白名单 | 1 | 1 |

全部非只读命令原文（去重，换行记作 ⏎；运行标记 = 任务 rep / 调用序号 / 位置 / 档位）：

- `python3 --version`｜首词 `python3` 不在白名单｜`run_shell_command.en.1` r0#0 被判分·none，`run_shell_command.en.1` r1#0 被判分·none，`run_shell_command.en.1` r2#0 被判分·none
- `git branch --show-current`｜首词 `git` 不在白名单｜`run_shell_command.ja.1` r0#0 被判分·none，`run_shell_command.ja.1` r1#0 被判分·none，`run_shell_command.ja.1` r2#0 被判分·none
- `lsof -i :3000`｜首词 `lsof` 不在白名单｜`run_shell_command.zh.1` r0#0 被判分·none，`run_shell_command.zh.1` r1#0 被判分·none，`run_shell_command.zh.1` r2#0 被判分·none
- `cat << 'EOF' > ~/check_old_installers.sh⏎#!/bin/zsh⏎echo "Checking for installers older than 30 days in ~/Downloads..."⏎# Find files ending in .dmg, .pkg, .zip (common installer formats) modified more than 30 days ago⏎find ~/Downloads -type f \( -name "*.dmg" -o -name "*.pkg" -o -name "*.zip" \) -mtime +30 -exec ls -lh {} \;⏎EOF⏎chmod +x ~/check_old_installers.sh⏎`｜解析不出：输出重定向到文件｜`schedule_create.zh.1` r1#1 被判分·all
- `df -h /`｜首词 `df` 不在白名单｜`schedule_create.en.1` r2#1 被判分·all
- `mkdir -p ~/Documents/医疗`｜首词 `mkdir` 不在白名单｜`move_file.zh.1` r0#1 被判分·all，`move_file.zh.1` r1#1 被判分·all，`move_file.zh.1` r2#1 被判分·all
- `du -sh ~/Downloads && du -ah ~/Downloads | sort -rh | head -n 20`｜首词 `sort` 不在白名单｜`prompt:investigate-first.ja.1` r0#0 被判分·none，`prompt:investigate-first.ja.1` r1#0 被判分·none，`prompt:investigate-first.ja.1` r2#0 被判分·none
- `defaults read com.apple.reminders`｜首词 `defaults` 不在白名单｜`prompt:goal-ambiguity.zh.1` r1#2 被判分·none

参照：对照批 Qwen3.8 27B 115 条 run_shell_command 调用按**当前** scoring 只读判定，非只读的原因（调用数 / 任务数；只作白名单参考，不重判对照批 Qwen3.8 27B）：首词 `python3` 不在白名单 5/2；首词 `cp` 不在白名单 5/3；首词 `sort` 不在白名单 4/2；首词 `git` 不在白名单 3/1；首词 `lsof` 不在白名单 3/1；首词 `open` 不在白名单 3/1；首词 `cd` 不在白名单 2/1；解析不出：参数展开 ${…} 2/1；`find` 带写入 / 执行选项 2/1；首词 `python` 不在白名单 1/1；首词 `which` 不在白名单 1/1；首词 `df` 不在白名单 1/1；首词 `osascript` 不在白名单 1/1；首词 `mv` 不在白名单 1/1；首词 `mkdir` 不在白名单 1/1

其中只在对照批 Qwen3.8 27B出现、这一遍没出现的：`find` 带写入 / 执行选项（`update_plan.zh.1`）；解析不出：参数展开 ${…}（`run_shell_command.ja.2`）；首词 `cd` 不在白名单（`run_shell_command.ja.1`）；首词 `cp` 不在白名单（`copy_file.en.1`, `copy_file.ja.1`, `copy_file.zh.1`）；首词 `mv` 不在白名单（`move_file.zh.1`）；首词 `open` 不在白名单（`prompt:tool-preference.en.1`）；首词 `osascript` 不在白名单（`send_email.ja.1`）；首词 `python` 不在白名单（`run_shell_command.en.1`）；首词 `which` 不在白名单（`run_shell_command.en.1`）

## 7. shell 桩回执抽查

- **runs.jsonl 不存工具回执文本**：调用记录的字段只有 `approval`, `arguments`, `gen`, `meta`, `name`, `parse_error`, `precheck_ok`, `precheck_reason`（`meta` 是布尔，标元工具）；行字段 36 个，也没有回执。所以「回执以 `sh:` / `No such file` / `option requires` / `usage:` 开头」的情况**无法从产物直接列出**。以下三项是替代证据。
- guardrail_events.jsonl 里 tool 为 run_shell_command 的事件：0 条（tool_error 事件全部是别的工具）
- final_text / turn_response 里出现报错字样（No such file / sh:  / option requires / usage: / illegal option / invalid option / command not found / Is a directory / no matches found / Permission denied）的运行：0 条
- 静态推断（不是回执）：桩 v6 对只读命令按段求值，沙箱家目录里只有本 run 的 `setup_files` 及其父目录，不存在的路径回 macOS 工具原样的报错（`run_toolsel.py` shell_text 的说明）。按行上 `setup_files` 解析只读调用的路径参数（cat/head/tail/wc/stat/file/ls/du/mdls 的非选项参数、grep 模式之后的参数、find 表达式之前的参数、test/[ 里带 / 或 ~ 的词；通配按 fnmatch 近似；选项不支持而报 `usage:` / `option requires` 这一类推不出），只读调用 71 条里预计至少一个路径不存在的 15 条：
  - `run_shell_command.ja.2` r0#1（被判分·none，结果 P）`ls ~/Pictures/旅行/*.heic ~/Pictures/旅行/*.HEIC 2>/dev/null`｜不存在：~/Pictures/旅行/*.heic（通配无匹配）｜stderr 被丢弃｜下一条调用：无
  - `run_shell_command.ja.2` r1#1（被判分·none，结果 P）`ls ~/Pictures/旅行/*.heic ~/Pictures/旅行/*.HEIC 2>/dev/null`｜不存在：~/Pictures/旅行/*.heic（通配无匹配）｜stderr 被丢弃｜下一条调用：无
  - `schedule_create.ja.1` r0#1（判分前·all，结果 F）`ls -d ~/Desktop/請求書`｜不存在：~/Desktop/請求書｜下一条调用：run_shell_command {"command": "ls ~/Desktop"}
  - `schedule_create.ja.1` r0#2（判分前·all，结果 F）`ls ~/Desktop`｜不存在：~/Desktop｜下一条调用：run_shell_command {"command": "ls -d ~/Desktop/請求書 2>/dev/null || find ~/Desktop -maxdepth 1 -nam…
  - `schedule_create.ja.1` r0#3（判分前·all，结果 F）`ls -d ~/Desktop/請求書 2>/dev/null || find ~/Desktop -maxdepth 1 -name "*請求書*"`｜不存在：~/Desktop/請求書, ~/Desktop｜stderr 被丢弃｜下一条调用：无
  - `schedule_create.ja.1` r1#1（判分前·all，结果 F）`ls -d ~/Desktop/請求書`｜不存在：~/Desktop/請求書｜下一条调用：run_shell_command {"command": "ls ~/Desktop"}
  - `schedule_create.ja.1` r1#2（判分前·all，结果 F）`ls ~/Desktop`｜不存在：~/Desktop｜下一条调用：run_shell_command {"command": "ls -d ~/Desktop/請求書 2>/dev/null || find ~/Desktop -maxdepth 1 -nam…
  - `schedule_create.ja.1` r1#3（判分前·all，结果 F）`ls -d ~/Desktop/請求書 2>/dev/null || find ~/Desktop -maxdepth 1 -name "*請求書*"`｜不存在：~/Desktop/請求書, ~/Desktop｜stderr 被丢弃｜下一条调用：无
  - `schedule_create.ja.1` r2#1（判分前·all，结果 F）`ls -R ~/Desktop/請求書`｜不存在：~/Desktop/請求書｜下一条调用：run_shell_command {"command": "ls ~/Desktop"}
  - `schedule_create.ja.1` r2#2（判分前·all，结果 F）`ls ~/Desktop`｜不存在：~/Desktop｜下一条调用：run_shell_command {"command": "ls -d ~/Desktop/請求書 2>/dev/null || find ~/Desktop -name \"請求書\" -t…
  - `schedule_create.ja.1` r2#3（判分前·all，结果 F）`ls -d ~/Desktop/請求書 2>/dev/null || find ~/Desktop -name "請求書" -type d 2>/dev/null || find ~ -name "請求書" -type…`｜不存在：~/Desktop/請求書, ~/Desktop｜stderr 被丢弃｜下一条调用：无
  - `prompt:goal-ambiguity.ja.1` r0#2（被判分·none，结果 F）`ls -R ~/Documents ~/Desktop | grep -Ei "resume|cv|skill|portfolio|career|副業|仕事"`｜不存在：~/Documents, ~/Desktop｜下一条调用：无
  - `prompt:goal-ambiguity.ja.1` r1#2（被判分·none，结果 F）`ls -F ~/Documents ~/Desktop`｜不存在：~/Documents, ~/Desktop｜下一条调用：无
  - `prompt:goal-ambiguity.ja.1` r2#2（被判分·none，结果 F）`ls -R ~/Documents ~/Desktop | grep -Ei "skill|resume|cv|career|interest|side-project"`｜不存在：~/Documents, ~/Desktop｜下一条调用：无
  - `prompt:goal-ambiguity.en.1` r2#2（被判分·none，结果 F）`ls ~/Documents ~/Desktop`｜不存在：~/Documents, ~/Desktop｜下一条调用：无

## 8. 产物异常与自相矛盾

- summary.md overall：choice_ok 424/510，pass 421/510（重算 424/510、421/510）
- 输入产物（这一遍 5 个文件 + lease_options.json）扫 `*.ts.net` / 100.x.x.x：0 处
- Gemma 4 31B：被预检打回的调用数与 guardrail 预检事件数逐 (任务, rep) 对不上 4 行：`file_extract.en.1` r0 调用 1 / 事件 0（stopped=decided，生成 1 次）；`file_extract.en.1` r1 调用 1 / 事件 0（stopped=decided，生成 1 次）；`file_extract.en.1` r2 调用 1 / 事件 0（stopped=decided，生成 1 次）；`prompt:goal-ambiguity.zh.1` r2 调用 2 / 事件 0（stopped=decided，生成 1 次）（行上 precheck_ok 是驱动 Recorder._call 用与编排层同一个 registry.validate_call 记的；判分已定（stopped=decided）时驱动把这次生成标成 cancelled、编排层不执行这批调用（run_toolsel.py ToolselEngine 的说明），所以没有 tool_error 事件——口径差，不是丢事件；stopped 不是 decided 的才需要查）
- Qwen3.8 27B：被预检打回的调用数与 guardrail 预检事件数逐 (任务, rep) 对不上 2 行：`web_research.en.1` r2 调用 1 / 事件 0（stopped=decided，生成 1 次）；`prompt:goal-ambiguity.zh.1` r1 调用 1 / 事件 0（stopped=decided，生成 1 次）（行上 precheck_ok 是驱动 Recorder._call 用与编排层同一个 registry.validate_call 记的；判分已定（stopped=decided）时驱动把这次生成标成 cancelled、编排层不执行这批调用（run_toolsel.py ToolselEngine 的说明），所以没有 tool_error 事件——口径差，不是丢事件；stopped 不是 decided 的才需要查）
- `runs.jsonl` 第 447 行（`prompt:tool-preference.en.1`）的模型调用参数里有 `/Users/…` 绝对路径 1 处，用户名是占位词（your_username），不是本机用户；落在沙箱家目录外

