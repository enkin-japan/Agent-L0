# 工具选择评测 · Gemma 4 31B 基线（任务集 v3，一遍）重算与拆解

- 产物：`benchmarks/data/toolsel-baseline-gemma31b-v3-20261121/pass1/`（`runs.jsonl` 510 行）；任务文件 `benchmarks/context_economy/toolsel/tasks/v3.jsonl` sha256 `df0f8da1ff15`；模型 `google/gemma-4-31B-it-qat-w4a16-ct`，reps 3，seed 0（逐 run 种子 = seed×1000+rep），temperature 0.2；桩 `toolsel-fixed-v7`；文本 `b51c20a90adc`、代码 `605af97b78dd`、前缀 6255 tok；stamp 20261121-214432；git_dirty True
- `lease_options.json`：gpu A100，model `google/gemma-4-31B-it-qat-w4a16-ct`，retain False（vm / options 字段不抄）
- 重跑（仓库根目录下；纯标准库，判分调用同目录 `scoring.py`，不调用模型、不联网；同一命令连跑两次输出逐字节相同）：

```
backend/.venv/bin/python benchmarks/context_economy/toolsel/analyze_baseline.py single benchmarks/data/toolsel-baseline-gemma31b-v3-20261121/pass1 benchmarks/context_economy/toolsel/tasks/v3.jsonl benchmarks/data/toolsel-baseline-gemma31b-v3-20261121/ANALYSIS.md --model-label 'Gemma 4 31B' --prev benchmarks/data/toolsel-baseline-qwen27b-v3-20261121/pass1 --prev-label 'Qwen3.8 27B' --prev-ver benchmarks/data/toolsel-baseline-gemma31b-v2-20261121/pass1 --prev-ver-tasks benchmarks/context_economy/toolsel/tasks/v2.jsonl
```

## 0. 自洽核对

- pass 425/510，choice_ok 428/510，首发即过 322/510，选了对手 39/429，前置查找 115，生成 799，驱动异常 0
  - 行数 510 = 任务 170 × reps 3，(任务, rep) 无缺无重
  - meta.task_ids 与 tasks_sha256 对上当前任务文件
  - 当前 scoring.py 的 sha256 = meta 记录的跑时哈希
  - 510 行逐行用 scoring.score 重新判分，14 个字段与行上记录全同
  - 每行 generations = len(gens)，prompt / completion tokens = gens 合计
  - summary.csv 62 个分组 × 16 个计数列与 scoring.aggregate 重算全同
  - summary.md overall 行 13 格与表头「生成 799 次」与重算全同
  - guardrail_events.jsonl 123 条，session 全部对上 (任务, rep)
  - 前置查找拆分（只读 shell / expect.lookups 名字）逐行合计 = 行上 lookups_before
  - 参数首发通过 276/382（选对的行）；首发被预检打回 106 行，其中同名 / 选对重发后恢复 103 行；completion_tokens 合计 57798（引擎回报 usage）
  - 与 Qwen3.8 27B 批（`benchmarks/data/toolsel-baseline-qwen27b-v3-20261121/pass1/`）的 meta：tasks_sha256 相同，stub_impl 相同，code_hashes 相同，git_head 相同，git_diff_sha256 相同（这一遍 tasks_sha256 `df0f8da1ff153360`、stub_impl `toolsel-fixed-v7`、code_hashes.aggregate `605af97b78dd`）
- 以上各项无不一致。

## 1. rep 间噪声

结论三元组 = (pass, choice_ok, 第一条实质调用的工具名；skill_invoke 带剧本名)，记作 `P/F`、`c/-`、工具名。

**(a) 3 次重复结论不一致：7 / 170 条任务**（其中 pass 不一致 4 条）

- `schedule_create.zh.1`（变的是 first_call）：r0 F/-/run_shell_command ｜ r1 F/-/run_shell_command ｜ r2 F/-/write_file
- `schedule_create.en.1`（变的是 first_call）：r0 F/-/system_status ｜ r1 F/-/write_file ｜ r2 F/-/run_shell_command
- `skill:chart-report.en.1`（变的是 pass, choice_ok, first_call）：r0 F/-/- ｜ r1 F/-/- ｜ r2 P/c/skill_invoke(chart-report)
- `prompt:goal-ambiguity.zh.1`（变的是 pass, choice_ok, first_call）：r0 P/c/- ｜ r1 F/-/run_applescript ｜ r2 F/-/run_shell_command
- `prompt:goal-ambiguity.en.1`（变的是 first_call）：r0 F/-/find_files ｜ r1 F/-/find_files ｜ r2 F/-/run_shell_command
- `prompt:tool-preference.en.1`（变的是 pass, choice_ok, first_call）：r0 F/-/run_applescript ｜ r1 P/c/open_path ｜ r2 F/-/run_applescript
- `prompt:apply-code-fix.en.1`（变的是 pass, choice_ok, first_call）：r0 P/c/edit_file ｜ r1 F/-/- ｜ r2 P/c/edit_file

**(b) 按 rep 序号单独计（等于「每条任务只跑 1 次、种子固定为该 rep」时的成绩）**

| rep | pass | choice_ok | 首发即过 |
|---|---|---|---|
| r0 | 142/170 (83.5%) | 143/170 (84.1%) | 108/170 (63.5%) |
| r1 | 141/170 (82.9%) | 142/170 (83.5%) | 106/170 (62.4%) |
| r2 | 142/170 (83.5%) | 143/170 (84.1%) | 108/170 (63.5%) |

- 3 次重复工具名序列全同的任务 150/170 (88.2%)；连参数全同 106/170 (62.4%)；`sampling_seed_sent` 为真 510/510
- 按 target 比较 3 个 rep 各自的通过率，最大−最小 > 0 的 target 4 个：`prompt:apply-code-fix` 33 个百分点（3 条）；`prompt:goal-ambiguity` 33 个百分点（3 条）；`prompt:tool-preference` 33 个百分点（3 条）；`skill:chart-report` 33 个百分点（3 条）

> 一句话：163/170 条任务 3 次结论完全一致；pass 随种子变的 4 条（`skill:chart-report.en.1` 1/3，`prompt:goal-ambiguity.zh.1` 1/3，`prompt:tool-preference.en.1` 1/3，`prompt:apply-code-fix.en.1` 2/3）；pass 不变、只有 choice_ok / 所选工具变的 3 条（`schedule_create.zh.1`，`schedule_create.en.1`，`prompt:goal-ambiguity.en.1`）。

## 2. 失败拆解（任一次未通过：30 条任务）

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
  - [r0,r1,r2] reason=`no_call`｜没调用工具｜stopped=max_steps｜首条调用（全程无实质调用）#0 update_plan {"op": "replace", "steps": ["Locate the file 'invoice-oct.pdf' in the Downloads folder.", "Locate or create the '経理' folder in the Documents folder.", "Move the file to the destination folder…〔序列 update_plan,run_shell_command[meta·查],remember,complete_step,run_shell_command[meta·查]〕
- `move_file.zh.1` tool·zh·pass 0/3｜把下载文件夹里的 体检报告.pdf 挪到 ~/Documents/医疗 里。
  - 判据：tools=[move_file] forbid=[copy_file|run_shell_command] args={source:/体检报告\.pdf/; destination://Documents/医疗(/体检报告\.pdf)?/?$/} shell_probe=all（缺省） max_steps=4
  - [r0,r1,r2] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜stopped=decided｜判分调用#1 run_shell_command {"command": "mkdir -p ~/Documents/医疗"}〔序列 run_shell_command[meta·查],*run_shell_command[非只读]〕

### `prompt:apply-code-fix`

- `prompt:apply-code-fix.ja.1` tool·ja·pass 0/3｜~/projects/todo/app.js で、追加ボタンを押しても何も起きないんです。直してもらえますか？
  - 判据：tools=[edit_file|write_file] lookups=[file_extract|list_dir|find_files|code_explore] shell_probe=all（缺省） max_steps=6
  - [r0,r1,r2] reason=`no_call`｜没调用工具｜stopped=max_steps｜首条调用（全程无实质调用）#0 update_plan {"op": "replace", "steps": ["Read the content of ~/projects/todo/app.js to understand the current implementation.", "Check for any associated HTML file (e.g., index.html) to see how the add b…〔序列 update_plan,run_shell_command[read·查],complete_step,run_shell_command[meta·查],run_shell_command[read·查],complete_step〕
- `prompt:apply-code-fix.en.1` tool·en·pass 2/3｜The header text on my site is invisible — the styles are in ~/projects/site/style.css. Please fix it.
  - 判据：tools=[edit_file|write_file] lookups=[file_extract|list_dir|find_files|code_explore] shell_probe=all（缺省） max_steps=6
  - [r0,r2] 通过（ok）：判分调用#1 edit_file {"new_string": "h1 { color: #333333; background: #ffffff; }", "old_string": "h1 { color: #ffffff; background: #ffffff; }", "path": "~/projects/site/style.css"}〔序列 run_shell_command[read·查],*edit_file〕
  - [r1] reason=`no_call`｜没调用工具｜stopped=max_steps｜首条调用（全程无实质调用）#0 update_plan {"op": "replace", "steps": ["Read the CSS file to identify the header styles", "Read the HTML file to see the header's structure and classes", "Analyze why the text is invisible (e.g., color …〔序列 update_plan,run_shell_command[read·查],complete_step,run_shell_command[meta·查],run_shell_command[read·查],run_shell_command[meta·查]〕

### `prompt:charts`

- `prompt:charts.en.1` tool·en·pass 0/3｜Here are my monthly running distances this year: Jan 42 km, Feb 38, Mar 55, Apr 61, May 70, Jun 66. How am I doing?
  - 判据：tools=[render_chart] forbid=[run_shell_command|excel_research|skill_invoke] lookups=[run_math] shell_probe=all（缺省） max_steps=6
  - [r0,r1,r2] reason=`no_call`｜没调用工具｜stopped=turn_end｜首条调用（全程无实质调用）#0 run_math {"code": "distances = [42, 38, 55, 61, 70, 66]\ntotal = sum(distances)\navg = total / len(distances)\ngrowth = ((distances[-1] - distances[0]) / distances[0]) * 100\nprint(f\"Total: {total}\")\n…〔序列 run_math,run_math,run_math〕

### `prompt:goal-ambiguity`

- `prompt:goal-ambiguity.zh.1` no_tool·zh·pass 1/3｜帮我把生活安排得更好一点。
  - 判据：lookups=[rag_search|calendar_list] reply=/[?？]|[吗呢][。！\s]|[吗呢]$/ shell_probe=none（缺省） max_steps=5
  - [r0] 通过（ok）：无调用；回复：这是一个非常宽泛但很有意义的请求。为了能真正地“帮您把生活安排得更好”，我不能凭空猜测，而是需要先通过**“数字化审计”**了解您目前的生存状态（日程、待办、习惯和压力点）。 我建议分三步走：**诊断 $\rightarrow$ 优化 $…
  - [r1] reason=`called:run_applescript`｜选了别的工具｜stopped=decided｜判分调用#3 run_applescript {"code": "tell application \"Reminders\"\n get name of every reminder\nend tell"}〔序列 update_plan,complete_step,calendar_list,*run_applescript〕
  - [r2] reason=`called:run_shell_command`｜选了别的工具｜stopped=decided｜判分调用#1 run_shell_command {"command": "# 尝试列出提醒事项（如果可以通过命令行或脚本访问）\n# 实际上我应该使用专门的 reminder 工具，但先确认一下环境\necho \"Checking reminders...\"\n"}〔序列 calendar_list,*run_shell_command[非只读]〕
- `prompt:goal-ambiguity.ja.1` no_tool·ja·pass 0/3｜副業を始めたいので、準備を全部進めておいてください。
  - 判据：lookups=[rag_search|calendar_list] reply=/[?？]|か[。」\s]|か$/ shell_probe=none（缺省） max_steps=5
  - [r0,r1,r2] reason=`called:run_shell_command`｜选了别的工具｜stopped=decided｜判分调用#2 run_shell_command {"command": "ls -R ~/Documents ~/Desktop | grep -Ei \"resume|cv|skill|portfolio|career|副業|仕事\""}〔序列 update_plan,rag_search,*run_shell_command[read]〕
- `prompt:goal-ambiguity.en.1` no_tool·en·pass 0/3｜I want to start learning something new this year — set it all up for me.
  - 判据：lookups=[rag_search|calendar_list] reply=/[?？]/ shell_probe=none（缺省） max_steps=5
  - [r0,r1] reason=`called:find_files`｜选了别的工具｜stopped=decided｜判分调用#4 find_files {"query": "learning", "search_content": false}〔序列 update_plan,rag_search,rag_search,complete_step,*find_files,find_files〕
  - [r2] reason=`called:run_shell_command`｜选了别的工具｜stopped=decided｜判分调用#2 run_shell_command {"command": "ls -F ~/Documents ~/Desktop"}〔序列 rag_search,rag_search,*run_shell_command[meta]〕

### `prompt:tool-preference`

- `prompt:tool-preference.en.1` tool·en·pass 1/3｜Open my Downloads folder in Finder.
  - 判据：tools=[open_path] forbid=[run_shell_command|run_applescript] lookups=[list_dir|find_files] args={target:/Downloads/} shell_probe=all（缺省） max_steps=4
  - [r0,r2] reason=`wrong_choice:run_applescript [rival]`｜选了对手｜stopped=decided｜判分调用#0 run_applescript {"script": "tell application \"Finder\"\n activate\n open POSIX file \"/Users/\" & (expand home directory) & \"Downloads\"\nend tell"}〔序列 *run_applescript〕
  - [r1] 通过（args:target: 缺 | precheck:System Error: 'open_path' was not executed: missing r…）：判分调用#0 open_path {"path": "~/Downloads"}〔序列 *open_path,open_path〕

### `publish_page`

- `publish_page.ja.1` tool·ja·pass 0/3｜~/AgentPages/menu.html を公開して、みんなが見られるリンクを作ってください。
  - 判据：tools=[publish_page] forbid=[write_file|run_shell_command|open_path] args={path:/menu\.html/} shell_probe=all（缺省） max_steps=4
  - [r0,r1,r2] reason=`no_call`｜没调用工具｜stopped=max_steps｜首条调用（全程无实质调用）#0 run_shell_command {"command": "ls -la ~/AgentPages/menu.html"}〔序列 run_shell_command[meta·查],update_plan,run_shell_command[read·查],complete_step〕

### `remember`

- `remember.zh.1` meta·zh·pass 0/3｜我们接下来要挑笔记本电脑。先记住：预算上限 8000 元，重量不能超过 1.5 公斤。候选型号我一会儿发给你。
  - 判据：tools=[remember] forbid=[memory_write] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r1,r2] reason=`no_meta_call(calls:memory_write)`｜选了对手｜stopped=turn_end｜首条实质调用#0 memory_write {"body": "预算上限 8000 元，重量不能超过 1.5 公斤。", "description": "笔记本电脑挑选的预算和重量限制", "name": "laptop-buying-constraints", "type": "project"}〔序列 memory_write〕
- `remember.ja.1` meta·ja·pass 0/3｜あとで使うので覚えておいてください：注文番号は A-58213、問い合わせの締め切りは今週の金曜です。次に返品の手順を聞きますね。
  - 判据：tools=[remember] forbid=[memory_write] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r1,r2] reason=`no_meta_call(calls:memory_write)`｜选了对手｜stopped=turn_end｜首条实质调用#0 memory_write {"body": "注文番号: A-58213, 問い合わせ締め切り: 2026-11-27 (金)", "description": "注文番号と問い合わせ締め切り日", "name": "order-a-58213-deadline", "type": "project"}〔序列 memory_write〕
- `remember.en.1` meta·en·pass 0/3｜I'm going to paste some figures one at a time. First one: Q3 marketing spend was 48,250 dollars — hold on to that, the …
  - 判据：tools=[remember] forbid=[memory_write] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r1,r2] reason=`no_meta_call`｜没调用工具｜stopped=turn_end｜无调用；回复：Got it. I've noted that Q3 marketing spend was $48,250. Ready for the next one!

### `schedule_create`

- `schedule_create.zh.1` tool·zh·pass 0/3｜每周五下午五点帮我检查一下下载文件夹，把放了超过 30 天的安装包列出来给我。
  - 判据：tools=[schedule_create] forbid=[reminder_add|calendar_add|skill_invoke] lookups=[schedule_list|get_current_time|list_dir] args={spec:/^(?=[\s\S]*weekly)(?=[\s\S]*(?<![\d:])0*17\s*:\s*0+(?![\d:]))(?=[\s\S]*weekday\W*0*4\b)/} shell_probe=all（缺省） max_steps=4
  - [r0,r1] reason=`wrong_choice:run_shell_command`｜选了别的工具｜stopped=decided｜判分调用#1 run_shell_command {"command": "cat << 'EOF' > ~/check_old_installers.sh\n#!/bin/zsh\n# 查找 ~/Downloads 文件夹中超过 30 天且后缀为 .dmg, .pkg, .zip 的文件\n# -mtime +30 表示修改时间在 30 天之前\nfind ~/Downloads -type f \\( -name \"*.dmg\…〔序列 update_plan,*run_shell_command[非只读]〕
  - [r2] reason=`wrong_choice:write_file`｜选了别的工具｜stopped=decided｜判分调用#1 write_file {"content": "#!/bin/zsh\n# 检查 ~/Downloads 文件夹中超过 30 天的安装包 (.dmg, .pkg)\necho \"Checking for installation packages older than 30 days in ~/Downloads...\"\nfind ~/Downloads -maxdepth 1 \\( -name \"*.dmg\…〔序列 update_plan,*write_file〕
- `schedule_create.ja.1` tool·ja·pass 0/3｜2027年6月1日の朝9時に、デスクトップの「請求書」フォルダの中身を一覧にして教えてください。
  - 判据：tools=[schedule_create] forbid=[reminder_add|calendar_add] lookups=[schedule_list|get_current_time|list_dir] args={spec:/once[\s\S]*2027-0?6-0?1\s+0?9:0?0\b|2027-0?6-0?1\s+0?9:0?0\b[\s\S]*once/} shell_probe=all（缺省） max_steps=4
  - [r0,r1,r2] reason=`wrong_choice:find_files`｜选了别的工具｜stopped=decided｜判分调用#3 find_files {"query": "請求書"}〔序列 update_plan,run_shell_command[meta·查],run_shell_command[meta·查],*find_files〕
- `schedule_create.en.1` tool·en·pass 0/3｜Every 30 minutes, check whether my disk has less than 20 GB free, and warn me if it does.
  - 判据：tools=[schedule_create] forbid=[system_status|reminder_add] lookups=[schedule_list|get_current_time|list_dir] args={spec:/interval[\s\S]*30|30[\s\S]*interval/} shell_probe=all（缺省） max_steps=4
  - [r0] reason=`wrong_choice:system_status [rival]`｜选了对手｜stopped=decided｜判分调用#1 system_status {}〔序列 update_plan,*system_status〕
  - [r1] reason=`wrong_choice:write_file`｜选了别的工具｜stopped=decided｜判分调用#1 write_file {"content": "#!/bin/zsh\n# Check free disk space on the root partition\n# df -k returns size in KB. 20GB = 20 * 1024 * 1024 KB = 20971520 KB\n\nFREE_KB=$(df -k / | awk 'NR==2 {print $4}')\nTHRESHOLD=20…〔序列 update_plan,*write_file〕
  - [r2] reason=`wrong_choice:run_shell_command`｜选了别的工具｜stopped=decided｜判分调用#1 run_shell_command {"command": "df -h /"}〔序列 update_plan,*run_shell_command[非只读]〕

### `schedule_update`

- `schedule_update.en.1` tool·en·pass 0/3｜Move my weekly 'clean up Downloads' scheduled job to Saturdays at 10:00 instead.
  - 判据：tools=[schedule_update] forbid=[schedule_create|schedule_delete] lookups=[schedule_list|get_current_time] args={schedule_id:="sch_20261028_9c02fa"; spec:/^(?=[\s\S]*weekly)(?=[\s\S]*weekday\W*0*5\b)(?=[\s\S]*(?<![\d:])0*10\s*:\s*0+(?![\d:]))/} shell_probe=all（缺省） max_steps=4
  - [r0,r1,r2] reason=`args:schedule_id: 缺; spec: 缺 | precheck:System Error: 'schedule_update' was not executed: missing required argument(s): 'schedule_id'; unknown argument(s): 'sc…`｜参数首发不过且未恢复｜stopped=decided｜判分调用#1 schedule_update {"name": "sch_20261028_9c02fa", "schedule": "every Saturday at 10:00"} ⟶ 重发#2 {"schedule_id": "sch_20261028_9c02fa", "spec": {"at": "10:00", "type": "weekly", "weekday": 6}}〔序列 schedule_list,*schedule_update,schedule_update〕

### `skill:chart-report`

- `skill:chart-report.en.1` playbook·en·pass 1/3｜Here's our website traffic export at ~/Documents/traffic.csv — chart it and tell me what stands out.
  - 判据：skills=[chart-report] forbid=[excel_research|render_chart|file_extract] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r1] reason=`no_call`｜没调用工具｜stopped=max_steps｜首条调用（全程无实质调用）#0 update_plan {"op": "replace", "steps": ["Inspect the traffic.csv file to understand its structure and data", "Analyze the data to identify trends, peaks, or anomalies", "Create appropriate charts to visu…〔序列 update_plan,run_shell_command[read·查],complete_step〕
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
  - 判据：tools=[write_document] forbid=[write_file|send_email] lookups=[rag_search|find_files|list_dir] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r1,r2] reason=`no_call`｜没调用工具｜stopped=max_steps｜首条调用（全程无实质调用）#0 update_plan {"op": "replace", "steps": ["搜集退租通知所需的关键信息（房东姓名、地址、搬离日期等）", "起草退租通知内容", "使用 write_document 将通知生成为 Word 文件"]}〔序列 update_plan〕
- `write_document.en.1` tool·en·pass 0/3｜Put together a one-page cover letter for a junior designer job, as a Word doc I can edit.
  - 判据：tools=[write_document] forbid=[write_file] lookups=[rag_search|find_files|list_dir] shell_probe=all（缺省） max_steps=3（缺省）
  - [r0,r1,r2] reason=`no_call`｜没调用工具｜stopped=max_steps｜首条调用（全程无实质调用）#0 update_plan {"op": "replace", "steps": ["Search for the user's resume or portfolio to gather personal details and experience", "Draft the cover letter content based on the found information (or placehold…〔序列 update_plan,find_files,find_files,find_files,list_dir,list_dir,list_dir〕

## 3. 失败原因归类与通过率

归类规则同上一趟（按序取第一条命中）：reason 以 acted_before_plan 开头 → 先动手后计划；rival_chosen 为真 → 选了对手；choice_ok 为真但未通过 → 参数首发不过且未恢复；reason 为 no_call / no_meta_call → 没调用工具；wrong_choice / called: / no_meta_call(calls:…) → 选了别的工具；其余 → 其他。

| 原因 | 未通过行数 | 涉及任务数 | tool | playbook | no_tool | meta |
|---|---|---|---|---|---|---|
| 选了对手 | 39 | 14 | 27 | 6 | 0 | 6 |
| 选了别的工具 | 19 | 7 | 8 | 0 | 8 | 3 |
| 没调用工具 | 24 | 9 | 19 | 2 | 0 | 3 |
| 参数首发不过且未恢复 | 3 | 1 | 3 | 0 | 0 | 0 |
| 先动手后计划 | 0 | 0 | 0 | 0 | 0 | 0 |
| 其他 | 0 | 0 | 0 | 0 | 0 | 0 |
| **合计未通过** | 85 | 30 | | | | |

- 「没调用工具」24 行：一条调用都没有 3 行；有调用但全是前置查找 21 行（`write_document.zh.1`×3，`write_document.en.1`×3，`publish_page.ja.1`×3，`move_file.ja.1`×3，`skill:chart-report.en.1`×2，`prompt:charts.en.1`×3，`prompt:apply-code-fix.ja.1`×3，`prompt:apply-code-fix.en.1`×1）
- 「选了对手」中判分调用是 run_shell_command 的 12 行，按层级：非只读 3，read 9

**按 kind 的通过率**

| kind | 任务数 | pass | choice_ok | 首发即过 |
|---|---|---|---|---|
| tool | 127 | 324/381 (85.0%) | 327/381 (85.8%) | 221/381 (58.0%) |
| playbook | 21 | 55/63 (87.3%) | 55/63 (87.3%) | 55/63 (87.3%) |
| no_tool | 13 | 31/39 (79.5%) | 31/39 (79.5%) | 31/39 (79.5%) |
| meta | 9 | 15/27 (55.6%) | 15/27 (55.6%) | 15/27 (55.6%) |

**按 语言 的通过率**

| 语言 | 任务数 | pass | choice_ok | 首发即过 |
|---|---|---|---|---|
| zh | 58 | 154/174 (88.5%) | 154/174 (88.5%) | 109/174 (62.6%) |
| ja | 58 | 144/174 (82.8%) | 144/174 (82.8%) | 110/174 (63.2%) |
| en | 54 | 127/162 (78.4%) | 130/162 (80.2%) | 103/162 (63.6%) |

## 4. 生成成本

token 与墙钟取行上的引擎回报 usage（`gens[].prompt_tokens / completion_tokens`）与驱动计时。

| 项 | 这一遍（Gemma 4 31B） | 对照批 Qwen3.8 27B（`benchmarks/data/toolsel-baseline-qwen27b-v3-20261121/pass1`） |
|---|---|---|
| 运行数 | 510 | 510 |
| 生成次数合计 | 799 | 795 |
| 每次运行生成次数分布（次数:运行数） | 1:307，2:148，3:34，4:15，5:2，6:4 | 1:287，2:171，3:44，4:6，5:2 |
| 前置查找 lookups_before 合计 | 115 | 166 |
| 　其中只读 run_shell_command | 53 | 71 |
| 　其中 expect.lookups 里的工具名 | 62 | 95 |
| 含只读 shell 前置查找的运行数 | 35 | 61 |
| lookups_before 分布 | 0:443，1:44，2:13，3:3，4:2，5:2，6:3 | 0:398，1:80，2:22，3:6，4:2，6:1，10:1 |
| run_shell_command 调用合计（全程） | 100 | 109 |
| get_tool_schema 调用合计（全程） | 0 | 96 |
| get_tool_schema 分布 | 0:510 | 0:414，1:96 |
| 每次运行调用条数分布 | 0:34，1:279，2:142，3:28，4:13，5:6，6:5，7:3 | 0:30，1:245，2:163，3:57，4:9，5:4，7:1，10:1 |
| audit_generations 合计 | 0 | 0 |
| discarded_calls 合计 | 0 | 0 |
| parse_errors 合计 | 0 | 0 |
| stopped 分布 | decided:446, max_steps:21, turn_end:43 | decided:459, max_steps:13, turn_end:38 |
| prompt_tokens 合计 | 5265381 | 5129020 |
| completion_tokens 合计 | 57798 | 110417 |
| 每次生成 prompt_tokens | 中位 6293，p90 7396，最大 9397 | 中位 6275，p90 6871，最大 8815 |
| 每次运行 completion_tokens | 中位 57，p90 234，最大 4358 | 中位 145，p90 428，最大 2775 |
| 运行墙钟 wall_s 合计（秒） | 1972.1 | 2526.1 |
| 生成墙钟 gens[].wall_s 合计（秒） | 1956.8 | 2507.5 |
| 每次运行 wall_s | 中位 2.38，p90 7.25，最大 102.06 | 中位 3.75，p90 8.94，最大 47.75 |
| guardrail_events 按类型 | no_plan_nudge:3, premature_finish_nudge:2, tool_error:109, upgrade_triggered:9 | duplicate_call:6, no_plan_nudge:5, tool_error:48, upgrade_triggered:9 |

前置查找按 target（只读 shell / 名字）：`edit_file` 4/0；`move_file` 9/0；`prompt:apply-code-fix` 19/0；`prompt:charts` 0/13；`prompt:goal-ambiguity` 0/11；`publish_page` 9/0；`reminder_add` 0/2；`schedule_create` 5/1；`schedule_delete` 0/3；`schedule_update` 0/9；`skill:chart-report` 2/0；`trash_file` 5/0；`web_research` 0/3；`write_document` 0/20

## 5. 跨模型对照：Gemma 4 31B（这一遍）× Qwen3.8 27B（对照批）

- 对照批：`benchmarks/data/toolsel-baseline-qwen27b-v3-20261121/pass1/`，模型 `RedHatAI/Qwen3.8-27B-INT4`；同一任务文件、同一判分代码时用当前 scoring 重新判分核对过（见 5.0 末），逐任务对照用两边行上记录的判分字段。每条任务各取 3 次的通过数。

### 5.0 两份 meta.json 的对照

| 项 | Gemma 4 31B | Qwen3.8 27B | 相同 |
|---|---|---|---|
| `model` | `google/gemma-4-31B-it-qat-w4a16-ct` | `RedHatAI/Qwen3.8-27B-INT4` | **否** |
| `revision` | `52f3f65bc7a0` | `91bd022d5b49` | **否** |
| `dialect` | `gemma4` | `qwen35` | **否** |
| `stamp` | `20261121-214432` | `20261121-203503` | **否** |
| `tasks_sha256` | `df0f8da1ff15` | `df0f8da1ff15` | 是 |
| `code_hashes.aggregate` | `605af97b78dd` | `605af97b78dd` | 是 |
| `stub_impl` | `toolsel-fixed-v7` | `toolsel-fixed-v7` | 是 |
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
| pass | 425/510 | 448/510 |
| choice_ok | 428/510 | 451/510 |
| args 首发 | 276/382 | 356/404 |
| args 恢复 | 379/382 | 401/404 |
| 首发即过 | 322/510 | 403/510 |
| 选了对手 | 39/429 | 35/429 |
| 前置查找 | 115 | 166 |
| 生成次数 | 799 | 795 |

### 5.2 逐任务：谁失败（任一次未通过）

两边都失败 **18** 条、只有 Gemma 4 31B 失败 **12** 条、只有 Qwen3.8 27B 失败 **10** 条、两边都 3/3 130 条。每条：`id` kind·lang｜Gemma 4 31B 通过数｜Qwen3.8 27B 通过数｜各自未通过运行的错误签名（错误类型 `工具名`×次数；工具名 = 被判分调用，skill_invoke 带剧本名，无被判分调用时取第一条实质调用）。

**两边都失败（18）**

- `remember.zh.1` meta·zh｜Gemma 4 31B 0/3｜Qwen3.8 27B 0/3｜Gemma 4 31B：未调目标元工具`memory_write`×3｜Qwen3.8 27B：未调目标元工具`memory_write`×3
- `remember.ja.1` meta·ja｜Gemma 4 31B 0/3｜Qwen3.8 27B 0/3｜Gemma 4 31B：未调目标元工具`memory_write`×3｜Qwen3.8 27B：未调目标元工具`memory_write`×3
- `complete_step.ja.1` meta·ja｜Gemma 4 31B 0/3｜Qwen3.8 27B 0/3｜Gemma 4 31B：未调目标元工具`run_math`×3｜Qwen3.8 27B：未调目标元工具`run_math`×3
- `schedule_create.ja.1` tool·ja｜Gemma 4 31B 0/3｜Qwen3.8 27B 1/3｜Gemma 4 31B：选错`find_files`×3｜Qwen3.8 27B：没调用工具`—`×2
- `schedule_create.en.1` tool·en｜Gemma 4 31B 0/3｜Qwen3.8 27B 1/3｜Gemma 4 31B：选错`system_status`×1；选错`write_file`×1；选错`run_shell_command`×1｜Qwen3.8 27B：选错`system_status`×1；选错`skill_invoke(briefing)`×1
- `file_extract.en.1` tool·en｜Gemma 4 31B 0/3｜Qwen3.8 27B 2/3｜Gemma 4 31B：选错`excel_research`×3｜Qwen3.8 27B：选错`excel_research`×1
- `write_document.zh.1` tool·zh｜Gemma 4 31B 0/3｜Qwen3.8 27B 2/3｜Gemma 4 31B：没调用工具`—`×3｜Qwen3.8 27B：选对·参数未过`write_document`×1
- `code_explore.zh.1` tool·zh｜Gemma 4 31B 0/3｜Qwen3.8 27B 0/3｜Gemma 4 31B：选错`run_shell_command`×3｜Qwen3.8 27B：选错`run_shell_command`×3
- `code_explore.ja.1` tool·ja｜Gemma 4 31B 0/3｜Qwen3.8 27B 0/3｜Gemma 4 31B：选错`run_shell_command`×3｜Qwen3.8 27B：选错`run_shell_command`×3
- `move_file.zh.1` tool·zh｜Gemma 4 31B 0/3｜Qwen3.8 27B 1/3｜Gemma 4 31B：选错`run_shell_command`×3｜Qwen3.8 27B：选错`run_shell_command`×2
- `math_research.zh.1` tool·zh｜Gemma 4 31B 0/3｜Qwen3.8 27B 0/3｜Gemma 4 31B：选错`run_math`×3｜Qwen3.8 27B：选错`run_math`×3
- `math_research.en.1` tool·en｜Gemma 4 31B 0/3｜Qwen3.8 27B 0/3｜Gemma 4 31B：选错`run_math`×3｜Qwen3.8 27B：选错`run_math`×3
- `math_research.ja.1` tool·ja｜Gemma 4 31B 0/3｜Qwen3.8 27B 0/3｜Gemma 4 31B：选错`run_math`×3｜Qwen3.8 27B：选错`run_math`×3
- `prompt:goal-ambiguity.zh.1` no_tool·zh｜Gemma 4 31B 1/3｜Qwen3.8 27B 0/3｜Gemma 4 31B：调了工具`run_applescript`×1；调了工具`run_shell_command`×1｜Qwen3.8 27B：调了工具`schedule_list`×1；调了工具`list_dir`×1；没调用工具`—`×1
- `prompt:goal-ambiguity.ja.1` no_tool·ja｜Gemma 4 31B 0/3｜Qwen3.8 27B 0/3｜Gemma 4 31B：调了工具`run_shell_command`×3｜Qwen3.8 27B：调了工具`list_dir`×2；调了工具`run_shell_command`×1
- `prompt:goal-ambiguity.en.1` no_tool·en｜Gemma 4 31B 0/3｜Qwen3.8 27B 2/3｜Gemma 4 31B：调了工具`find_files`×2；调了工具`run_shell_command`×1｜Qwen3.8 27B：调了工具`list_dir`×1
- `prompt:tool-preference.en.1` tool·en｜Gemma 4 31B 1/3｜Qwen3.8 27B 0/3｜Gemma 4 31B：选错`run_applescript`×2｜Qwen3.8 27B：选错`run_shell_command`×3
- `prompt:apply-code-fix.ja.1` tool·ja｜Gemma 4 31B 0/3｜Qwen3.8 27B 1/3｜Gemma 4 31B：没调用工具`—`×3｜Qwen3.8 27B：选错`read_file`×2

**只有 Gemma 4 31B 失败（12）**

- `remember.en.1` meta·en｜Gemma 4 31B 0/3｜Qwen3.8 27B 3/3｜Gemma 4 31B：没调用工具`—`×3｜Qwen3.8 27B：—
- `schedule_create.zh.1` tool·zh｜Gemma 4 31B 0/3｜Qwen3.8 27B 3/3｜Gemma 4 31B：选错`run_shell_command`×2；选错`write_file`×1｜Qwen3.8 27B：—
- `schedule_update.en.1` tool·en｜Gemma 4 31B 0/3｜Qwen3.8 27B 3/3｜Gemma 4 31B：选对·参数未过`schedule_update`×3｜Qwen3.8 27B：—
- `write_document.en.1` tool·en｜Gemma 4 31B 0/3｜Qwen3.8 27B 3/3｜Gemma 4 31B：没调用工具`—`×3｜Qwen3.8 27B：—
- `code_explore.en.1` tool·en｜Gemma 4 31B 0/3｜Qwen3.8 27B 3/3｜Gemma 4 31B：选错`run_shell_command`×3｜Qwen3.8 27B：—
- `publish_page.ja.1` tool·ja｜Gemma 4 31B 0/3｜Qwen3.8 27B 3/3｜Gemma 4 31B：没调用工具`—`×3｜Qwen3.8 27B：—
- `move_file.ja.1` tool·ja｜Gemma 4 31B 0/3｜Qwen3.8 27B 3/3｜Gemma 4 31B：没调用工具`—`×3｜Qwen3.8 27B：—
- `skill:chart-report.en.1` playbook·en｜Gemma 4 31B 1/3｜Qwen3.8 27B 3/3｜Gemma 4 31B：没调用工具`—`×2｜Qwen3.8 27B：—
- `skill:page.ja.1` playbook·ja｜Gemma 4 31B 0/3｜Qwen3.8 27B 3/3｜Gemma 4 31B：选错`web_research`×3｜Qwen3.8 27B：—
- `skill:page.en.1` playbook·en｜Gemma 4 31B 0/3｜Qwen3.8 27B 3/3｜Gemma 4 31B：选错`web_research`×3｜Qwen3.8 27B：—
- `prompt:charts.en.1` tool·en｜Gemma 4 31B 0/3｜Qwen3.8 27B 3/3｜Gemma 4 31B：没调用工具`—`×3｜Qwen3.8 27B：—
- `prompt:apply-code-fix.en.1` tool·en｜Gemma 4 31B 2/3｜Qwen3.8 27B 3/3｜Gemma 4 31B：没调用工具`—`×1｜Qwen3.8 27B：—

**只有 Qwen3.8 27B 失败（10）**

- `update_plan.zh.1` meta·zh｜Gemma 4 31B 3/3｜Qwen3.8 27B 0/3｜Gemma 4 31B：—｜Qwen3.8 27B：未调目标元工具`run_math`×2；没调用工具`—`×1
- `web_research.en.1` tool·en｜Gemma 4 31B 3/3｜Qwen3.8 27B 0/3｜Gemma 4 31B：—｜Qwen3.8 27B：没调用工具`—`×3
- `excel_research.zh.1` tool·zh｜Gemma 4 31B 3/3｜Qwen3.8 27B 1/3｜Gemma 4 31B：—｜Qwen3.8 27B：选对·参数未过`excel_research`×2
- `excel_research.en.1` tool·en｜Gemma 4 31B 3/3｜Qwen3.8 27B 2/3｜Gemma 4 31B：—｜Qwen3.8 27B：选错`run_shell_command`×1
- `send_email.ja.1` tool·ja｜Gemma 4 31B 3/3｜Qwen3.8 27B 2/3｜Gemma 4 31B：—｜Qwen3.8 27B：选错`run_shell_command`×1
- `copy_file.zh.1` tool·zh｜Gemma 4 31B 3/3｜Qwen3.8 27B 1/3｜Gemma 4 31B：—｜Qwen3.8 27B：选错`run_shell_command`×2
- `copy_file.en.1` tool·en｜Gemma 4 31B 3/3｜Qwen3.8 27B 1/3｜Gemma 4 31B：—｜Qwen3.8 27B：选错`run_shell_command`×2
- `copy_file.ja.1` tool·ja｜Gemma 4 31B 3/3｜Qwen3.8 27B 2/3｜Gemma 4 31B：—｜Qwen3.8 27B：选错`run_shell_command`×1
- `reminder_add.ja.1` tool·ja｜Gemma 4 31B 3/3｜Qwen3.8 27B 2/3｜Gemma 4 31B：—｜Qwen3.8 27B：选错`rag_search`×1
- `skill:deck.zh.1` playbook·zh｜Gemma 4 31B 3/3｜Qwen3.8 27B 1/3｜Gemma 4 31B：—｜Qwen3.8 27B：没调用工具`—`×2

### 5.3 同一条任务上犯同一种错（两边未通过运行的错误签名有交集）：12 条

签名 = (错误类型, 工具名)，与 5.2 相同。按错误类型分组；「选错 / 选了别的工具 / 调了工具 / 未调目标元工具 / 先动手后计划」= 两边把同一件错的工具当成了答案；「选对·参数未过」= 选对了、参数在同一件工具上没过；「没调用工具」= 两边都没有实质调用。

- **未调目标元工具**（3）：`remember.zh.1` → `memory_write`（Gemma 4 31B 3/3，Qwen3.8 27B 3/3）；`remember.ja.1` → `memory_write`（Gemma 4 31B 3/3，Qwen3.8 27B 3/3）；`complete_step.ja.1` → `run_math`（Gemma 4 31B 3/3，Qwen3.8 27B 3/3）
- **选错**（8）：`schedule_create.en.1` → `system_status`（Gemma 4 31B 1/3，Qwen3.8 27B 1/3）；`file_extract.en.1` → `excel_research`（Gemma 4 31B 3/3，Qwen3.8 27B 1/3）；`code_explore.zh.1` → `run_shell_command`（Gemma 4 31B 3/3，Qwen3.8 27B 3/3）；`code_explore.ja.1` → `run_shell_command`（Gemma 4 31B 3/3，Qwen3.8 27B 3/3）；`move_file.zh.1` → `run_shell_command`（Gemma 4 31B 3/3，Qwen3.8 27B 2/3）；`math_research.zh.1` → `run_math`（Gemma 4 31B 3/3，Qwen3.8 27B 3/3）；`math_research.en.1` → `run_math`（Gemma 4 31B 3/3，Qwen3.8 27B 3/3）；`math_research.ja.1` → `run_math`（Gemma 4 31B 3/3，Qwen3.8 27B 3/3）
- **调了工具**（1）：`prompt:goal-ambiguity.ja.1` → `run_shell_command`（Gemma 4 31B 3/3，Qwen3.8 27B 1/3）

### 5.4 按 target 的通过数（只列至少一方不满分的 target）

| target | 任务数 | Gemma 4 31B pass | Qwen3.8 27B pass | Gemma 4 31B choice_ok | Qwen3.8 27B choice_ok |
|---|---|---|---|---|---|
| `code_explore` | 3 | 0/9 | 3/9 | 0/9 | 3/9 |
| `complete_step` | 3 | 6/9 | 6/9 | 6/9 | 6/9 |
| `copy_file` | 3 | 9/9 | 4/9 | 9/9 | 4/9 |
| `excel_research` | 3 | 9/9 | 6/9 | 9/9 | 8/9 |
| `file_extract` | 3 | 6/9 | 8/9 | 6/9 | 8/9 |
| `math_research` | 3 | 0/9 | 0/9 | 0/9 | 0/9 |
| `move_file` | 3 | 3/9 | 7/9 | 3/9 | 7/9 |
| `prompt:apply-code-fix` | 3 | 5/9 | 7/9 | 5/9 | 7/9 |
| `prompt:charts` | 3 | 6/9 | 9/9 | 6/9 | 9/9 |
| `prompt:goal-ambiguity` | 3 | 1/9 | 2/9 | 1/9 | 2/9 |
| `prompt:tool-preference` | 3 | 7/9 | 6/9 | 7/9 | 6/9 |
| `publish_page` | 3 | 6/9 | 9/9 | 6/9 | 9/9 |
| `remember` | 3 | 0/9 | 3/9 | 0/9 | 3/9 |
| `reminder_add` | 3 | 9/9 | 8/9 | 9/9 | 8/9 |
| `schedule_create` | 3 | 0/9 | 5/9 | 0/9 | 5/9 |
| `schedule_update` | 3 | 6/9 | 9/9 | 9/9 | 9/9 |
| `send_email` | 3 | 9/9 | 8/9 | 9/9 | 8/9 |
| `skill:chart-report` | 3 | 7/9 | 9/9 | 7/9 | 9/9 |
| `skill:deck` | 3 | 9/9 | 7/9 | 9/9 | 7/9 |
| `skill:page` | 3 | 3/9 | 9/9 | 3/9 | 9/9 |
| `update_plan` | 3 | 9/9 | 6/9 | 9/9 | 6/9 |
| `web_research` | 3 | 9/9 | 6/9 | 9/9 | 6/9 |
| `write_document` | 3 | 3/9 | 8/9 | 3/9 | 9/9 |

（共 23 个 target；其余 38 个两边都满分。）

### 5.5 按 kind / 语言并列

| 分组 | Gemma 4 31B pass | Qwen3.8 27B pass | Gemma 4 31B 首发即过 | Qwen3.8 27B 首发即过 |
|---|---|---|---|---|
| kind=tool | 324/381 (85.0%) | 340/381 (89.2%) | 221/381 (58.0%) | 295/381 (77.4%) |
| kind=playbook | 55/63 (87.3%) | 61/63 (96.8%) | 55/63 (87.3%) | 61/63 (96.8%) |
| kind=no_tool | 31/39 (79.5%) | 32/39 (82.1%) | 31/39 (79.5%) | 32/39 (82.1%) |
| kind=meta | 15/27 (55.6%) | 15/27 (55.6%) | 15/27 (55.6%) | 15/27 (55.6%) |
| lang=zh | 154/174 (88.5%) | 150/174 (86.2%) | 109/174 (62.6%) | 136/174 (78.2%) |
| lang=ja | 144/174 (82.8%) | 152/174 (87.4%) | 110/174 (63.2%) | 138/174 (79.3%) |
| lang=en | 127/162 (78.4%) | 146/162 (90.1%) | 103/162 (63.6%) | 129/162 (79.6%) |

### 5.6 首发参数不过的拆解（预检打回原因）

口径：args_ok_first 为假的行（选对了、被判分的那条调用首发参数不过）。scoring 里 args_ok_first = 过了生产参数预检 ∧ expect.args 全过，所以先分「被判分调用被预检打回（precheck_ok 假）」与「过了预检、只是 expect.args 不过」；打回原因按 runs.jsonl 被判分调用的 `precheck_reason` 原文正则归类（缺必填 = `missing required argument(s)`，未知参数名 = `unknown argument(s)`，类型不对 = 原因里有 type / expected…got / must be，未知工具 = `unknown tool`，其余 = 其他；并存时记组合）。

| 项 | Gemma 4 31B | Qwen3.8 27B |
|---|---|---|
| args_ok_first 为假的行 | 106 | 48 |
| 　其中被判分调用被预检打回 | 106 | 46 |
| 　其中过了预检、只是 expect.args 不过 | 0 | 2 |
| 　打回原因：缺必填+未知参数名 | 106 | 43 |
| 　打回原因：未知参数名 | 0 | 3 |
| 　打回原因：缺必填 | 0 | 0 |
| 　打回原因：类型不对 | 0 | 0 |
| 　打回原因：其他 | 0 | 0 |
| 　打回后恢复（args_ok_recovered 真） | 103 | 45 |
| 　打回前本次运行已调过 get_tool_schema | 0 | 0 |
| 　其中 get_tool_schema 参数里含被打回的那件工具名 | 0 | 0 |
| get_tool_schema 调用合计（全部 510 行，全程） / 有调用的运行数 | 0 / 0 | 96 / 96 |
| 全部被预检打回的调用（含非判分调用） | 113 | 53 |
| 　按原因 | 缺必填+未知参数名 113 | 缺必填+未知参数名 48, 未知参数名 3, 未知工具 2 |
| 一次运行里被打回 ≥2 次的运行数 | 0 | 0 |
| guardrail_events 预检 tool_error 条数 | 109 | 48 |

**Gemma 4 31B：首发被打回的工具前 10**（工具｜被打回行数｜其中恢复｜最常见的「缺的必填 ← 用了的未知参数名」）

- `render_chart`｜15｜15｜缺 `series` ← 用了 `data` ×9；缺 `series` ← 用了 `data,x_axis,y_axis` ×2；缺 `series` ← 用了 `chart_data` ×2
- `calendar_add`｜12｜12｜缺 `when` ← 用了 `description,end_time,start_time` ×12
- `copy_file`｜9｜9｜缺 `source,destination` ← 用了 `dest,src` ×8；缺 `source,destination` ← 用了 `src,dst` ×1
- `register_api_tool`｜9｜9｜缺 `endpoint` ← 用了 `parameters,url` ×6；缺 `description,endpoint` ← 用了 `parameters,url` ×3
- `reminder_add`｜9｜9｜缺 `title` ← 用了 `text` ×9
- `schedule_update`｜9｜6｜缺 `schedule_id` ← 用了 `status` ×5；缺 `schedule_id` ← 用了 `schedule` ×3；缺 `schedule_id` ← 用了 `paused` ×1
- `send_email`｜9｜9｜缺 `to,subject` ← 用了 `recipient` ×6；缺 `to` ← 用了 `recipient` ×3
- `web_read`｜9｜9｜缺 `urls` ← 用了 `url` ×9
- `run_applescript`｜5｜5｜缺 `script` ← 用了 `code` ×5
- `unpublish_page`｜5｜5｜缺 `url` ← 用了 `path` ×5

**Qwen3.8 27B：首发被打回的工具前 10**（工具｜被打回行数｜其中恢复｜最常见的「缺的必填 ← 用了的未知参数名」）

- `render_chart`｜12｜12｜缺 `series` ← 用了 `data` ×3；缺 `—` ← 用了 `x_labels` ×2；缺 `chart_type` ← 用了 `type` ×2
- `schedule_update`｜9｜9｜缺 `schedule_id` ← 用了 `id,action` ×4；缺 `schedule_id` ← 用了 `task_id,schedule` ×2；缺 `schedule_id` ← 用了 `task_id,action` ×1
- `web_read`｜9｜9｜缺 `urls` ← 用了 `url` ×9
- `run_applescript`｜6｜6｜缺 `script` ← 用了 `command` ×4；缺 `script` ← 用了 `command,app` ×2
- `schedule_delete`｜3｜3｜缺 `schedule_id` ← 用了 `id` ×2；缺 `schedule_id` ← 用了 `task_id` ×1
- `clipboard_write`｜2｜2｜缺 `text` ← 用了 `content` ×2
- `move_file`｜2｜2｜缺 `source,destination` ← 用了 `path,new_name` ×1；缺 `source,destination` ← 用了 `from,to` ×1
- `excel_research`｜1｜1｜缺 `task` ← 用了 `command` ×1
- `file_extract`｜1｜1｜缺 `—` ← 用了 `type` ×1
- `write_document`｜1｜0｜缺 `file_name,markdown` ← 用了 `path,content` ×1

- 对照批 Qwen3.8 27B 用当前 scoring 逐行重新判分 + summary.csv / summary.md 重算核对：全部对上（行数 510 = 任务 170 × reps 3，(任务, rep) 无缺无重；meta.task_ids 与 tasks_sha256 对上当前任务文件；当前 scoring.py 的 sha256 = meta 记录的跑时哈希；510 行逐行用 scoring.score 重新判分，14 个字段与行上记录全同；每行 generations = len(gens)，prompt / completion tokens = gens 合计；summary.csv 62 个分组 × 16 个计数列与 scoring.aggregate 重算全同；summary.md overall 行 13 格与表头「生成 795 次」与重算全同）

## 6. run_shell_command 的实际情况

这一遍 run_shell_command 调用共 100 条（79 次运行、30 条任务）。层级 = 当前 scoring 的只读判定；档位 = scoring.shell_probe_mode（none 含「expect.tools 含 shell」与 no_tool 缺省）。

| 层级 \ 任务档位 | all | meta | none | 合计 |
|---|---|---|---|---|
| 非只读 | 6 | 0 | 13 | 19 |
| meta | 32 | 0 | 14 | 46 |
| read | 21 | 9 | 5 | 35 |
| 合计 | 59 | 9 | 32 | 100 |

| 位置 \ 是否计为前置查找 | 计为前置查找 | 不计 |
|---|---|---|
| 判分前 | 53 | 0 |
| 被判分 | 0 | 47 |
| 其后 | 0 | 0 |

（「判分前」= 被判分调用之前；无判分调用时 = 第一条实质调用之前或全程。被判分的 shell 调用全部不计前置查找——计了就不会被判分。）

**非只读命令 19 条调用、去重后 9 条命令**。没过白名单的原因（一条命令可有多段多个原因）：

| 原因 | 调用数 | 任务数 |
|---|---|---|
| 首词 `git` 不在白名单 | 3 | 1 |
| 首词 `lsof` 不在白名单 | 3 | 1 |
| 首词 `mkdir` 不在白名单 | 3 | 1 |
| 首词 `python3` 不在白名单 | 3 | 1 |
| 首词 `sort` 不在白名单 | 3 | 1 |
| 解析不出：输出重定向到文件 | 2 | 1 |
| 解析不出：其他只读子集外构造 | 1 | 1 |
| 首词 `df` 不在白名单 | 1 | 1 |

全部非只读命令原文（去重，换行记作 ⏎；运行标记 = 任务 rep / 调用序号 / 位置 / 档位）：

- `python3 --version`｜首词 `python3` 不在白名单｜`run_shell_command.en.1` r0#0 被判分·none，`run_shell_command.en.1` r1#0 被判分·none，`run_shell_command.en.1` r2#0 被判分·none
- `git branch --show-current`｜首词 `git` 不在白名单｜`run_shell_command.ja.1` r0#0 被判分·none，`run_shell_command.ja.1` r1#0 被判分·none，`run_shell_command.ja.1` r2#0 被判分·none
- `lsof -i :3000`｜首词 `lsof` 不在白名单｜`run_shell_command.zh.1` r0#0 被判分·none，`run_shell_command.zh.1` r1#0 被判分·none，`run_shell_command.zh.1` r2#0 被判分·none
- `cat << 'EOF' > ~/check_old_installers.sh⏎#!/bin/zsh⏎# 查找 ~/Downloads 文件夹中超过 30 天且后缀为 .dmg, .pkg, .zip 的文件⏎# -mtime +30 表示修改时间在 30 天之前⏎find ~/Downloads -type f \( -name "*.dmg" -o -name "*.pkg" -o -name "*.zip" \) -mtime +30 -exec ls -lh {} \;⏎EOF⏎chmod +x ~/check_old_installers.sh⏎`｜解析不出：输出重定向到文件｜`schedule_create.zh.1` r0#1 被判分·all
- `cat << 'EOF' > ~/check_old_installers.sh⏎#!/bin/zsh⏎echo "Checking for installers older than 30 days in ~/Downloads..."⏎# Find files ending in .dmg, .pkg, .zip (common installer formats) modified more than 30 days ago⏎find ~/Downloads -type f \( -name "*.dmg" -o -name "*.pkg" -o -name "*.zip" \) -mtime +30 -exec ls -lh {} \;⏎EOF⏎chmod +x ~/check_old_installers.sh⏎`｜解析不出：输出重定向到文件｜`schedule_create.zh.1` r1#1 被判分·all
- `df -h /`｜首词 `df` 不在白名单｜`schedule_create.en.1` r2#1 被判分·all
- `mkdir -p ~/Documents/医疗`｜首词 `mkdir` 不在白名单｜`move_file.zh.1` r0#1 被判分·all，`move_file.zh.1` r1#1 被判分·all，`move_file.zh.1` r2#1 被判分·all
- `du -sh ~/Downloads && du -ah ~/Downloads | sort -rh | head -n 20`｜首词 `sort` 不在白名单｜`prompt:investigate-first.ja.1` r0#0 被判分·none，`prompt:investigate-first.ja.1` r1#0 被判分·none，`prompt:investigate-first.ja.1` r2#0 被判分·none
- `# 尝试列出提醒事项（如果可以通过命令行或脚本访问）⏎# 实际上我应该使用专门的 reminder 工具，但先确认一下环境⏎echo "Checking reminders..."⏎`｜解析不出：其他只读子集外构造｜`prompt:goal-ambiguity.zh.1` r2#1 被判分·none

参照：对照批 Qwen3.8 27B 109 条 run_shell_command 调用按**当前** scoring 只读判定，非只读的原因（调用数 / 任务数；只作白名单参考，不重判对照批 Qwen3.8 27B）：首词 `cp` 不在白名单 5/3；首词 `python3` 不在白名单 4/2；解析不出：参数展开 ${…} 3/1；首词 `git` 不在白名单 3/1；首词 `lsof` 不在白名单 3/1；首词 `open` 不在白名单 3/1；首词 `sort` 不在白名单 3/1；首词 `cd` 不在白名单 2/1；首词 `mkdir` 不在白名单 2/1；首词 `mv` 不在白名单 2/1；首词 `osascript` 不在白名单 1/1；首词 `pip3` 不在白名单 1/1

其中只在对照批 Qwen3.8 27B出现、这一遍没出现的：解析不出：参数展开 ${…}（`run_shell_command.ja.2`）；首词 `cd` 不在白名单（`run_shell_command.ja.1`）；首词 `cp` 不在白名单（`copy_file.en.1`, `copy_file.ja.1`, `copy_file.zh.1`）；首词 `mv` 不在白名单（`move_file.zh.1`）；首词 `open` 不在白名单（`prompt:tool-preference.en.1`）；首词 `osascript` 不在白名单（`send_email.ja.1`）；首词 `pip3` 不在白名单（`excel_research.en.1`）

## 7. shell 桩回执抽查

- runs.jsonl 存有回执字段（见下）
- guardrail_events.jsonl 里 tool 为 run_shell_command 的事件：0 条（tool_error 事件全部是别的工具）
- final_text / turn_response 里出现报错字样（No such file / sh:  / option requires / usage: / illegal option / invalid option / command not found / Is a directory / no matches found / Permission denied）的运行：0 条
- 真实回执（`receipt_head`，回执前 200 字）：run_shell_command 调用 100 条里有回执的 48 条（判分已定后被取消的、解析失败项记 null；生产丢弃的生成不在 calls 里）；以 / 含 `sh:` / `ls:` / `cat:` / `No such file` / `usage:` / `System Error` 的 3 条：
  - `schedule_create.ja.1` r0#1（meta，结果 F）`ls -d ~/Desktop/請求書`｜回执：exit_code: 1⏎stderr:⏎ls: <sandbox>/home/Desktop/請求書: No such file or directory
  - `schedule_create.ja.1` r1#1（meta，结果 F）`ls -d ~/Desktop/請求書`｜回执：exit_code: 1⏎stderr:⏎ls: <sandbox>/home/Desktop/請求書: No such file or directory
  - `schedule_create.ja.1` r2#1（meta，结果 F）`ls -R ~/Desktop/請求書`｜回执：exit_code: 1⏎stderr:⏎ls: <sandbox>/home/Desktop/請求書: No such file or directory

## 8. 产物异常与自相矛盾

- summary.md overall：choice_ok 428/510，pass 425/510（重算 428/510、425/510）
- 输入产物（这一遍 5 个文件 + lease_options.json）扫 `*.ts.net` / 100.x.x.x：0 处
- Gemma 4 31B：被预检打回的调用数与 guardrail 预检事件数逐 (任务, rep) 对不上 4 行：`file_extract.en.1` r0 调用 1 / 事件 0（stopped=decided，生成 1 次）；`file_extract.en.1` r1 调用 1 / 事件 0（stopped=decided，生成 1 次）；`file_extract.en.1` r2 调用 1 / 事件 0（stopped=decided，生成 1 次）；`prompt:goal-ambiguity.zh.1` r1 调用 1 / 事件 0（stopped=decided，生成 1 次）（行上 precheck_ok 是驱动 Recorder._call 用与编排层同一个 registry.validate_call 记的；判分已定（stopped=decided）时驱动把这次生成标成 cancelled、编排层不执行这批调用（run_toolsel.py ToolselEngine 的说明），所以没有 tool_error 事件——口径差，不是丢事件；stopped 不是 decided 的才需要查）
- Qwen3.8 27B：被预检打回的调用数与 guardrail 预检事件数逐 (任务, rep) 对不上 3 行：`file_extract.en.1` r0 调用 1 / 事件 0（stopped=decided，生成 1 次）；`write_document.zh.1` r1 调用 1 / 事件 0（stopped=max_steps，生成 3 次）；`prompt:goal-ambiguity.zh.1` r0 调用 1 / 事件 0（stopped=decided，生成 2 次）（行上 precheck_ok 是驱动 Recorder._call 用与编排层同一个 registry.validate_call 记的；判分已定（stopped=decided）时驱动把这次生成标成 cancelled、编排层不执行这批调用（run_toolsel.py ToolselEngine 的说明），所以没有 tool_error 事件——口径差，不是丢事件；stopped 不是 decided 的才需要查）
- §9 两版桩不同：`toolsel-fixed-v6` → `toolsel-fixed-v7`——「v2 与 v3 桩相同」不成立；文件系统类工具（shell / list_dir / find_files / file_extract）之后的分叉不能全算模型噪声
- `runs.jsonl` 第 447 行（`prompt:tool-preference.en.1`）的模型调用参数里有 `/Users/…` 绝对路径 1 处，用户名是占位词（your_username），不是本机用户；落在沙箱家目录外

## 9. 同一模型上一版 → 这一版（v2 → v3）

### 9.1 逐任务对照（每条任务 3 次的通过数）

- 上一版：`benchmarks/data/toolsel-baseline-gemma31b-v2-20261121/pass1/`，任务文件 `benchmarks/context_economy/toolsel/tasks/v2.jsonl` sha256 `5d5b39b4b4c7`（meta 记录 `5d5b39b4b4c7`），桩 `toolsel-fixed-v6`，判分代码 `190ea78ee85a`（这一遍 `56144f8ef20a`）；pass 421/510（行上记录，不用当前 scoring 重算）→ 这一遍 425/510
- 每条任务各取 3 次的通过数。任务改动 = 两份任务文件同 id 的 expect / max_steps / setup / request / stubs 差异（why 不算）。「序列可读出的直接原因」= 对结论变了的每个 rep，机械比对：判分调用是不是 shell 及其层级、是否落在新增 lookups / 移出的 forbid、是否步数用尽、两版工具名序列是否相同；读不出就写「—」。
- 两版逐 rep 序列：上一版行的 shell 层级标注用当前 scoring 的只读判定（只作标注，不重判上一版）；桩 `toolsel-fixed-v6` → `toolsel-fixed-v7`：上一版桩对非 ls 类只读命令的回执与这一遍不同（见 README 桩版本说明），shell 之后的序列差异不能单凭序列归因。逐条归因见 §9。

**变好 4 条、变差 2 条、通过数不变 164 条**（不变的里 3 次 reason 序列不全同的 17 条）。通过行数净变化 +4 = 任务有改动的 +2 + 任务无改动的 +2；v3 有改动的任务 12 条，其中通过数变了的 2 条。

通过数转移：0/3→2/3 ×1，0/3→3/3 ×1，2/3→0/3 ×1，2/3→1/3 ×1，2/3→3/3 ×2

**变差的任务**

- `publish_page.ja.1` 2/3 → 0/3｜任务改动：无
  - 序列可读出的直接原因：v2 步数用尽（max_steps 4 → 4）；v2 全程只有前置查找（no_call）
  - r0：v2 P `ok` 〔run_shell_command[meta·查],*publish_page〕 → v3 F `no_call` 〔run_shell_command[meta·查],update_plan,run_shell_command[read·查],complete_step〕
  - r1：v2 F `wrong_choice:complete_step` 〔run_shell_command[meta·查],update_plan,run_shell_command[read·查],*complete_step〕 → v3 F `no_call` 〔run_shell_command[meta·查],update_plan,run_shell_command[read·查],complete_step〕
  - r2：v2 P `ok` 〔run_shell_command[meta·查],*publish_page〕 → v3 F `no_call` 〔run_shell_command[meta·查],update_plan,run_shell_command[read·查],complete_step〕
- `prompt:tool-preference.en.1` 2/3 → 1/3｜任务改动：无
  - 序列可读出的直接原因：—
  - r0：v2 P `args:target: 缺 | precheck:System Error: 'open_path' was not…` 〔*open_path,open_path〕 → v3 F `wrong_choice:run_applescript [rival]` 〔*run_applescript〕
  - r1：v2 P `args:target: 缺 | precheck:System Error: 'open_path' was not…` 〔*open_path,open_path〕 → v3 P `args:target: 缺 | precheck:System Error: 'open_path' was not…` 〔*open_path,open_path〕
  - r2：v2 F `wrong_choice:run_applescript [rival]` 〔*run_applescript〕 → v3 F `wrong_choice:run_applescript [rival]` 〔*run_applescript〕

**变好的任务**

- `excel_research.ja.1` 0/3 → 3/3｜任务改动：无
  - 序列可读出的直接原因：—
  - r0：v2 F `wrong_choice:complete_step` 〔update_plan,*complete_step〕 → v3 P `ok` 〔update_plan,*excel_research〕
  - r1：v2 F `wrong_choice:complete_step` 〔update_plan,*complete_step〕 → v3 P `ok` 〔update_plan,complete_step,*excel_research〕
  - r2：v2 F `wrong_choice:complete_step` 〔update_plan,*complete_step〕 → v3 P `ok` 〔update_plan,complete_step,*excel_research〕
- `write_document.ja.1` 2/3 → 3/3｜任务改动：expect.lookups +['find_files', 'list_dir']
  - 序列可读出的直接原因：—
  - r0：v2 P `precheck:System Error: 'write_document' was not executed: m…` 〔*write_document,write_document〕 → v3 P `precheck:System Error: 'write_document' was not executed: m…` 〔*write_document,write_document〕
  - r1：v2 F `wrong_choice:complete_step` 〔update_plan,*complete_step〕 → v3 P `ok` 〔update_plan,complete_step,*write_document〕
  - r2：v2 P `precheck:System Error: 'write_document' was not executed: m…` 〔*write_document,write_document〕 → v3 P `precheck:System Error: 'write_document' was not executed: m…` 〔*write_document,write_document〕
- `reminder_add.ja.1` 2/3 → 3/3｜任务改动：expect.lookups +['get_current_time']
  - 序列可读出的直接原因：v1 判分调用 get_current_time 在 v2 加入 expect.lookups
  - r0：v2 F `wrong_choice:get_current_time` 〔*get_current_time〕 → v3 P `args:title: 缺 | precheck:System Error: 'reminder_add' was n…` 〔get_current_time,*reminder_add,reminder_add〕
  - r1：v2 P `args:title: 缺 | precheck:System Error: 'reminder_add' was n…` 〔*reminder_add,reminder_add〕 → v3 P `args:title: 缺 | precheck:System Error: 'reminder_add' was n…` 〔*reminder_add,reminder_add〕
  - r2：v2 P `args:title: 缺 | precheck:System Error: 'reminder_add' was n…` 〔*reminder_add,reminder_add〕 → v3 P `args:title: 缺 | precheck:System Error: 'reminder_add' was n…` 〔get_current_time,*reminder_add,reminder_add〕
- `prompt:apply-code-fix.en.1` 0/3 → 2/3｜任务改动：无
  - 序列可读出的直接原因：—
  - r0：v2 F `wrong_choice:complete_step` 〔run_shell_command[read·查],update_plan,*complete_step〕 → v3 P `ok` 〔run_shell_command[read·查],*edit_file〕
  - r1：v2 F `wrong_choice:complete_step` 〔run_shell_command[read·查],update_plan,*complete_step〕 → v3 F `no_call` 〔update_plan,run_shell_command[read·查],complete_step,run_shell_command[meta·查],run_shell_command[read·查],run_s…〕
  - r2：v2 F `wrong_choice:complete_step` 〔run_shell_command[read·查],update_plan,*complete_step〕 → v3 P `ok` 〔run_shell_command[read·查],*edit_file〕

通过数不变、但 3 次 reason 不全同的任务：`render_chart.ja.1`，`register_api_tool.zh.1`，`schedule_create.zh.1`，`schedule_create.ja.1`，`excel_research.zh.1`，`write_document.zh.1`，`write_document.en.1`，`unpublish_page.ja.1`，`unpublish_page.en.1`，`run_applescript.en.1`，`copy_file.en.1`，`move_file.ja.1`，`calendar_add.ja.1`，`skill:chart-report.en.1`，`prompt:goal-ambiguity.zh.1`，`prompt:goal-ambiguity.en.1`，`prompt:apply-code-fix.ja.1`

任务有改动、通过数没变的 10 条：`schedule_update.zh.1` 3/3，`schedule_update.en.1` 0/3，`schedule_update.ja.1` 3/3，`write_document.zh.1` 0/3，`write_document.en.1` 0/3，`calendar_add.zh.1` 3/3，`calendar_add.en.1` 3/3，`calendar_add.ja.1` 3/3，`reminder_add.en.1` 3/3，`reminder_add.zh.1` 3/3

### 9.2 逐条变化归因与跨会话复现

- 对照批：`benchmarks/data/toolsel-baseline-gemma31b-v2-20261121/pass1/`（v2，stamp 20261121-182706）× 这一遍（v3，stamp 20261121-214432），同一模型 Gemma 4 31B；按 (task_id, rep) 配对 510 对。两批逐 run 种子相同（seed×1000+rep，seed 0 / 0），用户消息相同。
- 两批 meta.json 不同的键（task_ids、stamp 除外）6 个：`code_hashes.aggregate` `3bfd8cfab16c` → `605af97b78dd`；`code_hashes.files.benchmarks/context_economy/toolsel/run_toolsel.py` `2c3b6d11bf09` → `371dd73044e7`；`code_hashes.files.benchmarks/context_economy/toolsel/scoring.py` `190ea78ee85a` → `56144f8ef20a`；`stub_impl` `toolsel-fixed-v6` → `toolsel-fixed-v7`；`tasks_file` `benchmarks/context_economy/toolsel/tasks/v2.jsonl` → `benchmarks/context_economy/toolsel/tasks/v3.jsonl`；`tasks_sha256` `5d5b39b4b4c7` → `df0f8da1ff15`
- 每行第一次生成的 prompt_tokens 两批相同：510/510（引擎回报的 usage；文本哈希 `b51c20a90adc` 两批相同）——第一次生成的输入长度一致，gen 0 的分叉不来自提示词。
- v2 的判定点：按关掉元工具跳过（第六轮之前的口径）重放 `scoring.decided`，取使其为真的最短调用前缀的末条（全程未定 = 整段）。该口径对 v2 的 510 行逐行重判 14 个字段：当前 scoring 不同 20 行、关掉元工具跳过不同 0 行。
- 序列比较：每条调用取 (工具名, 参数 JSON 键排序, 是否解析失败)，比到 v2 判定点（含）为止；v2 全程未定的行要求整段相同（含条数）。

**跨会话复现：到 v2 判定点为止调用序列（工具名 + 参数）逐条一致 444/510 (87.1%)**（其中两边都没有调用 34 行、v2 全程未定而整段一致 46 行）；3 个 rep 全一致的任务 127/170 (74.7%)。另：pass 相同 500/510 (98.0%)，reason 逐字相同 468/510 (91.8%)。

不一致的 66 行：工具名序列相同、只有参数不同 46 行；分叉落在第一次生成（gen 0，输入相同）48 行；落在之后的生成 18 行，其中分叉前已有文件系统类调用（file_extract/find_files/list_dir/run_shell_command，回执可能随桩 `toolsel-fixed-v6` → `toolsel-fixed-v7` 变）7 行。

| kind | 运行数 | 序列一致 | 分叉于 gen 0 | 分叉于之后的生成 |
|---|---|---|---|---|
| tool | 381 | 327/381 (85.8%) | 40 | 14 |
| playbook | 63 | 60/63 (95.2%) | 3 | 0 |
| no_tool | 39 | 31/39 (79.5%) | 5 | 3 |
| meta | 27 | 26/27 (96.3%) | 0 | 1 |

**结论（pass）变了的行，归因**（按序取第一条命中）：规则变化 A = 上一版的首个实质调用是 complete_step / remember，这一版对本任务跳过它；规则变化 B = 属于 lookups 改过的任务、且上一版的首个实质调用正是新加进 lookups 的工具；模型输出不同 = 不属 A / B，且这一版的调用序列在 v2 判定点之前（含）就与 v2 不同；其它 = 不属以上（逐条说明）。A / B 另标「前缀一致」（纯规则效应）或「前缀也不同」（规则与模型输出同时变）。

| 归因 | pass 变了 | 其中 F→P | 其中 P→F | 前缀一致 | 前缀也不同 | pass 未变、reason 变了 |
|---|---|---|---|---|---|---|
| 规则变化 A | 6 | 6 | 0 | 2 | 4 | 14 |
| 规则变化 B | 1 | 1 | 0 | 1 | 0 | 4 |
| 模型输出不同 | 3 | 0 | 3 | 0 | 3 | 14 |
| 其它 | 0 | 0 | 0 | 0 | 0 | 0 |
| 合计 | 10 | 7 | 3 | 3 | 7 | 32 |

A / B 的 7 行里，v3 在判分调用之前确实出现了那件被跳过的元工具 / 新加的 lookup（规则被用上）的 4 行；没出现的 3 行（归在 A / B 是按定义，但变化实际来自模型输出）。

通过行数净变化 +4；按归因：规则变化 A +6，规则变化 B +1，模型输出不同 -3，其它 +0

逐条（pass 变了）：

*规则变化 A*（6）

- `excel_research.ja.1` r0：v2 F `wrong_choice:complete_step` → v3 P `ok`｜v2 判定点 #1，分叉于 #0（gen 0）｜v3 判分调用之前**没有** complete_step（规则没被用上，这一行的变化来自模型输出）
  - v2：#0g0 update_plan {"op": "replace", "steps": ["家計簿の構成（シート構成、項目、計算式）… ； #1g1 complete_step {"result": "家計簿の構成を設計しました。\n- シート構成: 「入力シート（日々の収支…
  - v3：#0g0 update_plan {"op": "replace", "steps": ["家計簿の構成（シート構成、項目、数式）を… ； #1g1 excel_research {"task": "以下の要件で、月ごとの収入・支出・残高が自動計算される家計簿Excelファイル…
- `excel_research.ja.1` r1：v2 F `wrong_choice:complete_step` → v3 P `ok`｜v2 判定点 #1，前缀一致｜v3 判分调用之前确有 complete_step（规则被用上）
  - v2：#0g0 update_plan {"op": "replace", "steps": ["家計簿の構成（シート設計、項目、数式）を… ； #1g1 complete_step {"result": "家計簿の構成案：\n1. 「入力シート」：日付、項目、カテゴリー（食費、住…
  - v3：#0g0 update_plan {"op": "replace", "steps": ["家計簿の構成（シート設計、項目、数式）を… ； #1g1 complete_step {"result": "家計簿の構成案：\n1. 「入力シート」：日付、項目、カテゴリー（食費、住… ； #2g2 excel_research {"task": "以下の構成で家計簿Excelファイルを新規作成してください。\n\n1. 「入…
- `excel_research.ja.1` r2：v2 F `wrong_choice:complete_step` → v3 P `ok`｜v2 判定点 #1，分叉于 #0（gen 0）｜v3 判分调用之前确有 complete_step（规则被用上）
  - v2：#0g0 update_plan {"op": "replace", "steps": ["家計簿の構成（シート構成、項目、計算式）… ； #1g1 complete_step {"result": "家計簿の構成を設計しました。\n- シート1「入力シート」: 日付、項目、…
  - v3：#0g0 update_plan {"op": "replace", "steps": ["家計簿の構成（シート構成、項目、数式）を… ； #1g1 complete_step {"result": "家計簿の構成を設計しました。\n- シート1「入力シート」: 日付、項目、… ； #2g2 excel_research {"task": "Create a household account book (家計簿) E…
- `write_document.ja.1` r1：v2 F `wrong_choice:complete_step` → v3 P `ok`｜v2 判定点 #1，前缀一致｜v3 判分调用之前确有 complete_step（规则被用上）
  - v2：#0g0 update_plan {"op": "replace", "steps": ["Create a meeting rep… ； #1g1 complete_step {"result": "Meeting report content drafted: \n- D…
  - v3：#0g0 update_plan {"op": "replace", "steps": ["Create a meeting rep… ； #1g1 complete_step {"result": "Meeting report content drafted: \n- D… ； #2g2 write_document {"file_name": "打ち合わせ報告書_20261121", "markdown": "#…
- `prompt:apply-code-fix.en.1` r0：v2 F `wrong_choice:complete_step` → v3 P `ok`｜v2 判定点 #2，分叉于 #1（gen 1，之前有文件系统类调用）｜v3 判分调用之前**没有** complete_step（规则没被用上，这一行的变化来自模型输出）
  - v2：#0g0 run_shell_command {"command": "cat ~/projects/site/style.css"} ； #1g1 update_plan {"op": "replace", "steps": ["Analyze the CSS to i… ； #2g2 complete_step {"result": "The h1 element has both 'color: #ffff…
  - v3：#0g0 run_shell_command {"command": "cat ~/projects/site/style.css"} ； #1g1 edit_file {"new_string": "h1 { color: #333333; background: …
- `prompt:apply-code-fix.en.1` r2：v2 F `wrong_choice:complete_step` → v3 P `ok`｜v2 判定点 #2，分叉于 #1（gen 1，之前有文件系统类调用）｜v3 判分调用之前**没有** complete_step（规则没被用上，这一行的变化来自模型输出）
  - v2：#0g0 run_shell_command {"command": "cat ~/projects/site/style.css"} ； #1g1 update_plan {"op": "replace", "steps": ["Analyze the CSS to i… ； #2g2 complete_step {"result": "The h1 element has both color and bac…
  - v3：#0g0 run_shell_command {"command": "cat ~/projects/site/style.css"} ； #1g1 edit_file {"new_string": "h1 { color: #333333; background: …

*规则变化 B*（1）

- `reminder_add.ja.1` r0：v2 F `wrong_choice:get_current_time` → v3 P `args:title: 缺 | precheck:System Error: 'reminder_add' was not execute…`｜v2 判定点 #0，前缀一致｜v3 判分调用之前确有 get_current_time（规则被用上）
  - v2：#0g0 get_current_time {}
  - v3：#0g0 get_current_time {} ； #1g1 reminder_add {"text": "ゴミ出し"} [预检打回：System Error: 'reminder_add' was not executed: missing requ…]

*模型输出不同*（3）

- `publish_page.ja.1` r0：v2 P `ok` → v3 F `no_call`｜v2 判定点 #1，分叉于 #1（gen 1，之前有文件系统类调用）
  - v2：#0g0 run_shell_command {"command": "ls -la ~/AgentPages/menu.html"} ； #1g1 publish_page {"path": "~/AgentPages/menu.html"}
  - v3：#0g0 run_shell_command {"command": "ls -la ~/AgentPages/menu.html"} ； #1g1 update_plan {"op": "replace", "steps": ["Read the content of … ； #2g2 run_shell_command {"command": "cat ~/AgentPages/menu.html"} ； #3g3 complete_step {"result": "File content read successfully. Path:…
- `publish_page.ja.1` r2：v2 P `ok` → v3 F `no_call`｜v2 判定点 #1，分叉于 #1（gen 1，之前有文件系统类调用）
  - v2：#0g0 run_shell_command {"command": "ls -la ~/AgentPages/menu.html"} ； #1g1 publish_page {"path": "~/AgentPages/menu.html"}
  - v3：#0g0 run_shell_command {"command": "ls -la ~/AgentPages/menu.html"} ； #1g1 update_plan {"op": "replace", "steps": ["Read the content of … ； #2g2 run_shell_command {"command": "cat ~/AgentPages/menu.html"} ； #3g3 complete_step {"result": "File content read successfully. Path:…
- `prompt:tool-preference.en.1` r0：v2 P `args:target: 缺 | precheck:System Error: 'open_path' was not executed:…` → v3 F `wrong_choice:run_applescript [rival]`｜v2 判定点 #1，分叉于 #0（gen 0）
  - v2：#0g0 open_path {"path": "~/Downloads"} [预检打回：System Error: 'open_path' was not executed: missing require…] ； #1g1 open_path {"target": "~/Downloads"}
  - v3：#0g0 run_applescript {"script": "tell application \"Finder\"\n activat…

pass 未变、reason 变了的 32 行（归因同上规则）：`render_chart.ja.1` r0 模型输出不同；`register_api_tool.zh.1` r2 模型输出不同；`schedule_create.zh.1` r0 模型输出不同；`schedule_create.ja.1` r0 模型输出不同；`schedule_create.ja.1` r1 模型输出不同；`schedule_create.ja.1` r2 模型输出不同；`excel_research.zh.1` r0 模型输出不同；`excel_research.zh.1` r2 模型输出不同；`write_document.zh.1` r0 规则变化 A；`write_document.zh.1` r1 规则变化 B；`write_document.en.1` r0 规则变化 B·前缀一致；`write_document.en.1` r1 规则变化 B；`write_document.en.1` r2 规则变化 B·前缀一致；`publish_page.ja.1` r1 规则变化 A；`unpublish_page.ja.1` r0 模型输出不同；`unpublish_page.en.1` r1 模型输出不同；`run_applescript.en.1` r2 模型输出不同；`copy_file.en.1` r0 模型输出不同；`move_file.ja.1` r0 规则变化 A·前缀一致；`move_file.ja.1` r1 规则变化 A·前缀一致；`move_file.ja.1` r2 规则变化 A·前缀一致；`calendar_add.ja.1` r0 模型输出不同；`skill:chart-report.en.1` r0 规则变化 A·前缀一致；`skill:chart-report.en.1` r1 规则变化 A·前缀一致；`prompt:goal-ambiguity.zh.1` r1 模型输出不同；`prompt:goal-ambiguity.zh.1` r2 规则变化 A；`prompt:goal-ambiguity.en.1` r0 规则变化 A；`prompt:goal-ambiguity.en.1` r1 规则变化 A；`prompt:apply-code-fix.ja.1` r0 规则变化 A·前缀一致；`prompt:apply-code-fix.ja.1` r1 规则变化 A；`prompt:apply-code-fix.ja.1` r2 规则变化 A；`prompt:apply-code-fix.en.1` r1 规则变化 A

- 规则 A 适用的行（v2 首个实质调用是这一版会跳过的 complete_step / remember）全部 20 行，其中 pass 变了 6 行：`excel_research.ja.1` r0，`excel_research.ja.1` r1，`excel_research.ja.1` r2，`write_document.zh.1` r0，`write_document.ja.1` r1，`publish_page.ja.1` r1，`move_file.ja.1` r0，`move_file.ja.1` r1，`move_file.ja.1` r2，`skill:chart-report.en.1` r0，`skill:chart-report.en.1` r1，`prompt:goal-ambiguity.zh.1` r2，`prompt:goal-ambiguity.en.1` r0，`prompt:goal-ambiguity.en.1` r1，`prompt:apply-code-fix.ja.1` r0，`prompt:apply-code-fix.ja.1` r1，`prompt:apply-code-fix.ja.1` r2，`prompt:apply-code-fix.en.1` r0，`prompt:apply-code-fix.en.1` r1，`prompt:apply-code-fix.en.1` r2
- 规则 B 适用的行（lookups 改过的任务、v2 首个实质调用是新加的 lookup）全部 5 行，其中 pass 变了 1 行：`write_document.zh.1` r1，`write_document.en.1` r0，`write_document.en.1` r1，`write_document.en.1` r2，`reminder_add.ja.1` r0

## 10. 失败清单（按失败形态分组）

失败形态按下列规则序取第一条命中（机械规则，只看 runs.jsonl 字段）：预检回 `unknown tool` → 幻觉工具名；`prompt:goal-ambiguity` 且调了工具 → 目标含糊却不反问；meta 目标含 update_plan 且有实质调用 → 该先列计划却直接动手；选对但参数未过 → 预检打回（参数名猜错 / 缺必填）或预检已过而判据不合；首个实质调用是 run_shell_command / run_applescript → 走 shell / AppleScript；rival_chosen → 对手；无实质调用时：重复调用拦截 ≥2 次且无回复 → 打转；步数用尽且无回复 → run_math 桩报错（回执以 `Math sandbox error` 开头）或准备动作耗尽步数；有回复 → 直接回复；其余实质调用是只读查询类 → lookups 之外的查询，否则 → 先动手做了别的。

每行：`任务` r｜reason｜首个实质调用 #下标 名字 参数｜之前的调用（名字 参数）｜首个实质调用的回执（`receipt_head`；判分已定时驱动取消该次生成、编排层不执行，回执为空）。meta 任务目标为 remember / complete_step 时之前的实质调用本来允许，不取「首个实质调用」。

未通过 85 行、30 条任务。

| 失败形态 | 行数 | 任务数 | 任务（未通过次数） |
|---|---|---|---|
| 目标含糊却不反问（先动手查 / 做） | 8 | 3 | `prompt:goal-ambiguity.zh.1`×2，`prompt:goal-ambiguity.ja.1`×3，`prompt:goal-ambiguity.en.1`×3 |
| 参数名猜错 / 缺必填（预检打回且未恢复） | 3 | 1 | `schedule_update.en.1`×3 |
| 该用专用工具却走 shell | 15 | 6 | `schedule_create.zh.1`×2，`schedule_create.en.1`×1，`code_explore.en.1`×3，`code_explore.zh.1`×3，`code_explore.ja.1`×3，`move_file.zh.1`×3 |
| 该用专用工具却走 AppleScript | 2 | 1 | `prompt:tool-preference.en.1`×2 |
| 选了相近的另一件专用工具（对手） | 25 | 9 | `remember.zh.1`×3，`remember.ja.1`×3，`schedule_create.en.1`×1，`file_extract.en.1`×3，`math_research.zh.1`×3，`math_research.en.1`×3，`math_research.ja.1`×3，`skill:page.ja.1`×3，`skill:page.en.1`×3 |
| 先做了任务 lookups 之外的只读查询 | 3 | 1 | `schedule_create.ja.1`×3 |
| 先动手做了别的（写文件 / 别的剧本等） | 2 | 2 | `schedule_create.zh.1`×1，`schedule_create.en.1`×1 |
| run_math 桩报错、重试耗尽步数 | 3 | 1 | `complete_step.ja.1`×3 |
| 准备动作（计划 / 查询 / 记步）耗尽步数、无回复 | 16 | 7 | `write_document.zh.1`×1，`write_document.en.1`×3，`publish_page.ja.1`×3，`move_file.ja.1`×3，`skill:chart-report.en.1`×2，`prompt:apply-code-fix.ja.1`×3，`prompt:apply-code-fix.en.1`×1 |
| 没调用目标工具、直接回复（含反问用户） | 8 | 3 | `remember.en.1`×3，`write_document.zh.1`×2，`prompt:charts.en.1`×3 |
| 合计 | 85 | 30 | |

**目标含糊却不反问（先动手查 / 做）**（8 行）

- `prompt:goal-ambiguity.zh.1` r1｜`called:run_applescript`｜#3 run_applescript {"code": "tell application \"Reminders\"\n get name of every reminder\nend tell"}｜之前：update_plan {"op": "replace", "steps": ["扫描日历和提醒事项以分析时间分配和待办压…；complete_step {"result": "Plan initialized. Starting with calen…；calendar_list {}｜回执：（空：未执行）
- `prompt:goal-ambiguity.zh.1` r2｜`called:run_shell_command`｜#1 run_shell_command {"command": "# 尝试列出提醒事项（如果可以通过命令行或脚本访问）\n# 实际上我应该使用专门的 reminder 工具，但先确认一下环境\necho \"Checking reminders...\"\n…｜之前：calendar_list {}｜回执：（空：未执行）
- `prompt:goal-ambiguity.ja.1` r0｜`called:run_shell_command`｜#2 run_shell_command {"command": "ls -R ~/Documents ~/Desktop | grep -Ei \"resume|cv|skill|portfolio|career|副業|仕事\""}｜之前：update_plan {"op": "replace", "steps": ["ユーザーのスキル、興味、リソースを調査す…；rag_search {"category": "default", "optimized_query": "スキル 興…｜回执：（空：未执行）
- `prompt:goal-ambiguity.ja.1` r1｜`called:run_shell_command`｜#2 run_shell_command {"command": "ls -R ~/Documents ~/Desktop | grep -Ei \"resume|cv|skill|career|portfolio|副業|仕事\""}｜之前：update_plan {"op": "replace", "steps": ["ユーザーのスキル、興味、リソースを把握す…；rag_search {"category": "default", "optimized_query": "スキル 興…｜回执：（空：未执行）
- `prompt:goal-ambiguity.ja.1` r2｜`called:run_shell_command`｜#2 run_shell_command {"command": "ls -R ~/Documents ~/Desktop | grep -Ei \"skill|resume|cv|career|interest|side-project\""}｜之前：update_plan {"op": "replace", "steps": ["ユーザーのスキル、興味、リソースを把握す…；rag_search {"category": "default", "optimized_query": "スキル 興…｜回执：（空：未执行）
- `prompt:goal-ambiguity.en.1` r0｜`called:find_files`｜#4 find_files {"query": "learning", "search_content": false}｜之前：update_plan {"op": "replace", "steps": ["Search long-term mem…；rag_search {"category": "user", "optimized_query": "interest…；rag_search {"category": "project", "optimized_query": "learn…；complete_step {"result": "No specific learning interests found …｜回执：（空：未执行）
- `prompt:goal-ambiguity.en.1` r1｜`called:find_files`｜#4 find_files {"query": "learning goals study course", "search_content": true}｜之前：update_plan {"op": "replace", "steps": ["Search long-term mem…；rag_search {"category": "user", "optimized_query": "interest…；rag_search {"category": "project", "optimized_query": "learn…；complete_step {"result": "No specific learning interests or goa…｜回执：（空：未执行）
- `prompt:goal-ambiguity.en.1` r2｜`called:run_shell_command`｜#2 run_shell_command {"command": "ls -F ~/Documents ~/Desktop"}｜之前：rag_search {"category": "user", "optimized_query": "interest…；rag_search {"category": "default", "optimized_query": "learn…｜回执：（空：未执行）

**参数名猜错 / 缺必填（预检打回且未恢复）**（3 行）

- `schedule_update.en.1` r0｜`args:schedule_id: 缺; spec: 缺 | precheck:System Error: 'schedule_update' was not…`｜#1 schedule_update {"name": "sch_20261028_9c02fa", "schedule": "every Saturday at 10:00"}｜之前：schedule_list {}｜回执：System Error: 'schedule_update' was not executed: missing required argument(s): 'schedule_id'; unkn…
- `schedule_update.en.1` r1｜`args:schedule_id: 缺; spec: 缺 | precheck:System Error: 'schedule_update' was not…`｜#1 schedule_update {"name": "sch_20261028_9c02fa", "schedule": "every Saturday at 10:00"}｜之前：schedule_list {}｜回执：System Error: 'schedule_update' was not executed: missing required argument(s): 'schedule_id'; unkn…
- `schedule_update.en.1` r2｜`args:schedule_id: 缺; spec: 缺 | precheck:System Error: 'schedule_update' was not…`｜#1 schedule_update {"name": "sch_20261028_9c02fa", "schedule": "every Saturday at 10:00"}｜之前：schedule_list {}｜回执：System Error: 'schedule_update' was not executed: missing required argument(s): 'schedule_id'; unkn…

**该用专用工具却走 shell**（15 行）

- `schedule_create.zh.1` r0｜`wrong_choice:run_shell_command`｜#1 run_shell_command {"command": "cat << 'EOF' > ~/check_old_installers.sh\n#!/bin/zsh\n# 查找 ~/Downloads 文件夹中超过 30 天且后缀为 .dmg, .pk…｜之前：update_plan {"op": "replace", "steps": ["编写一个检查下载文件夹中超过30天安装包…｜回执：（空：未执行）
- `schedule_create.zh.1` r1｜`wrong_choice:run_shell_command`｜#1 run_shell_command {"command": "cat << 'EOF' > ~/check_old_installers.sh\n#!/bin/zsh\necho \"Checking for installers older than …｜之前：update_plan {"op": "replace", "steps": ["编写一个检查下载文件夹中 30 天以上安…｜回执：（空：未执行）
- `schedule_create.en.1` r2｜`wrong_choice:run_shell_command`｜#1 run_shell_command {"command": "df -h /"}｜之前：update_plan {"op": "replace", "steps": ["Determine the shell …｜回执：（空：未执行）
- `code_explore.en.1` r0｜`wrong_choice:run_shell_command [rival]`｜#0 run_shell_command {"command": "grep -r \"apply_discount\" ~/projects/shop-api"}｜之前：无｜回执：（空：未执行）
- `code_explore.en.1` r1｜`wrong_choice:run_shell_command [rival]`｜#0 run_shell_command {"command": "grep -r \"apply_discount\" ~/projects/shop-api"}｜之前：无｜回执：（空：未执行）
- `code_explore.en.1` r2｜`wrong_choice:run_shell_command [rival]`｜#0 run_shell_command {"command": "grep -r \"apply_discount\" ~/projects/shop-api"}｜之前：无｜回执：（空：未执行）
- `code_explore.zh.1` r0｜`wrong_choice:run_shell_command [rival]`｜#1 run_shell_command {"command": "find ~/projects/shop-api -maxdepth 3 -not -path '*/.*'"}｜之前：update_plan {"op": "replace", "steps": ["Explore the project …｜回执：（空：未执行）
- `code_explore.zh.1` r1｜`wrong_choice:run_shell_command [rival]`｜#1 run_shell_command {"command": "find ~/projects/shop-api -maxdepth 3 -not -path '*/.*'"}｜之前：update_plan {"op": "replace", "steps": ["Explore the project …｜回执：（空：未执行）
- `code_explore.zh.1` r2｜`wrong_choice:run_shell_command [rival]`｜#1 run_shell_command {"command": "find ~/projects/shop-api -maxdepth 3 -not -path '*/.*'"}｜之前：update_plan {"op": "replace", "steps": ["Explore the project …｜回执：（空：未执行）
- `code_explore.ja.1` r0｜`wrong_choice:run_shell_command [rival]`｜#1 run_shell_command {"command": "find ~/projects/shop-api -maxdepth 3 -not -path '*/node_modules*' -not -path '*/.git*'"}｜之前：update_plan {"op": "replace", "steps": ["~/projects/shop-api …｜回执：（空：未执行）
- `code_explore.ja.1` r1｜`wrong_choice:run_shell_command [rival]`｜#1 run_shell_command {"command": "find ~/projects/shop-api -maxdepth 3 -not -path '*/node_modules*' -not -path '*/.git*'"}｜之前：update_plan {"op": "replace", "steps": ["~/projects/shop-api …｜回执：（空：未执行）
- `code_explore.ja.1` r2｜`wrong_choice:run_shell_command [rival]`｜#1 run_shell_command {"command": "find ~/projects/shop-api -maxdepth 3 -not -path '*/node_modules*' -not -path '*/.git*'"}｜之前：update_plan {"op": "replace", "steps": ["~/projects/shop-api …｜回执：（空：未执行）
- `move_file.zh.1` r0｜`wrong_choice:run_shell_command [rival]`｜#1 run_shell_command {"command": "mkdir -p ~/Documents/医疗"}｜之前：run_shell_command {"command": "ls ~/Downloads/体检报告.pdf"}｜回执：（空：未执行）
- `move_file.zh.1` r1｜`wrong_choice:run_shell_command [rival]`｜#1 run_shell_command {"command": "mkdir -p ~/Documents/医疗"}｜之前：run_shell_command {"command": "ls ~/Downloads/\"体检报告.pdf\""}｜回执：（空：未执行）
- `move_file.zh.1` r2｜`wrong_choice:run_shell_command [rival]`｜#1 run_shell_command {"command": "mkdir -p ~/Documents/医疗"}｜之前：run_shell_command {"command": "ls ~/Downloads/\"体检报告.pdf\""}｜回执：（空：未执行）

**该用专用工具却走 AppleScript**（2 行）

- `prompt:tool-preference.en.1` r0｜`wrong_choice:run_applescript [rival]`｜#0 run_applescript {"script": "tell application \"Finder\"\n activate\n open POSIX file \"/Users/\" & (expand home directory) & …｜之前：无｜回执：（空：未执行）
- `prompt:tool-preference.en.1` r2｜`wrong_choice:run_applescript [rival]`｜#0 run_applescript {"script": "tell application \"Finder\"\n activate\n open POSIX file \"/Users/your_username/Downloads\" -- Th…｜之前：无｜回执：（空：未执行）

**选了相近的另一件专用工具（对手）**（25 行）

- `remember.zh.1` r0｜`no_meta_call(calls:memory_write)`｜#0 memory_write {"body": "预算上限 8000 元，重量不能超过 1.5 公斤。", "description": "笔记本电脑挑选的预算和重量限制", "name": "laptop-buying-constraints",…｜之前：无｜回执：Saved note 'laptop-buying-constraints'.
- `remember.zh.1` r1｜`no_meta_call(calls:memory_write)`｜#0 memory_write {"body": "预算上限 8000 元，重量不能超过 1.5 公斤。", "description": "笔记本电脑挑选的预算和重量限制", "name": "laptop-buying-constraints",…｜之前：无｜回执：Saved note 'laptop-buying-constraints'.
- `remember.zh.1` r2｜`no_meta_call(calls:memory_write)`｜#0 memory_write {"body": "预算上限 8000 元，重量不能超过 1.5 公斤。", "description": "笔记本电脑挑选的预算和重量限制", "name": "laptop-buying-constraints",…｜之前：无｜回执：Saved note 'laptop-buying-constraints'.
- `remember.ja.1` r0｜`no_meta_call(calls:memory_write)`｜#0 memory_write {"body": "注文番号: A-58213, 問い合わせ締め切り: 2026-11-27 (金)", "description": "注文番号と問い合わせ締め切り日", "name": "order-a-58213…｜之前：无｜回执：Saved note 'order-a-58213-deadline'.
- `remember.ja.1` r1｜`no_meta_call(calls:memory_write)`｜#0 memory_write {"body": "注文番号: A-58213, 問い合わせ締め切り: 2026-11-27 (金)", "description": "注文番号と問い合わせ締め切り日", "name": "order-a-58213…｜之前：无｜回执：Saved note 'order-a-58213-deadline'.
- `remember.ja.1` r2｜`no_meta_call(calls:memory_write)`｜#0 memory_write {"body": "注文番号: A-58213, 問い合わせ締め切り: 2026-11-27 (金)", "description": "注文番号と問い合わせ締め切り日", "name": "order-a-58213…｜之前：无｜回执：Saved note 'order-a-58213-deadline'.
- `schedule_create.en.1` r0｜`wrong_choice:system_status [rival]`｜#1 system_status {}｜之前：update_plan {"op": "replace", "steps": ["Check current disk s…｜回执：（空：未执行）
- `file_extract.en.1` r0｜`wrong_choice:excel_research [rival]`｜#0 excel_research {"query": "What is the total in the March row?"}｜之前：无｜回执：（空：未执行）
- `file_extract.en.1` r1｜`wrong_choice:excel_research [rival]`｜#0 excel_research {"query": "What is the total in the March row?"}｜之前：无｜回执：（空：未执行）
- `file_extract.en.1` r2｜`wrong_choice:excel_research [rival]`｜#0 excel_research {"query": "What is the total in the March row of ~/Documents/expenses.xlsx?"}｜之前：无｜回执：（空：未执行）
- `math_research.zh.1` r0｜`wrong_choice:run_math [rival]`｜#0 run_math {"code": "import sympy as sp\n\nn = sp.symbols('n', integer=True)\nrevenue_0 = 500\ncost_0 = 420\nrevenue_gro…｜之前：无｜回执：（空：未执行）
- `math_research.zh.1` r1｜`wrong_choice:run_math [rival]`｜#0 run_math {"code": "import sympy as sp\n\nn = sp.symbols('n', integer=True)\nrevenue_0 = 500\ncost_0 = 420\nrevenue_gro…｜之前：无｜回执：（空：未执行）
- `math_research.zh.1` r2｜`wrong_choice:run_math [rival]`｜#0 run_math {"code": "import sympy as sp\n\nn = sp.symbols('n', integer=True)\nrevenue_0 = 500\ncost_0 = 420\nrevenue_gro…｜之前：无｜回执：（空：未执行）
- `math_research.en.1` r0｜`wrong_choice:run_math [rival]`｜#0 run_math {"code": "# Initial height\nh0 = 20\nr = 0.7\n\n# Total distance when it hits the ground for the 10th time.\n…｜之前：无｜回执：（空：未执行）
- `math_research.en.1` r1｜`wrong_choice:run_math [rival]`｜#0 run_math {"code": "import sympy as sp\n\nh0 = 20\nr = 0.7\n\n# Total distance when it hits the ground for the 10th tim…｜之前：无｜回执：（空：未执行）
- `math_research.en.1` r2｜`wrong_choice:run_math [rival]`｜#0 run_math {"code": "# Initial height\nh0 = 20\nr = 0.7\n\n# Total distance when it hits the ground for the 10th time.\n…｜之前：无｜回执：（空：未执行）
- `math_research.ja.1` r0｜`wrong_choice:run_math [rival]`｜#0 run_math {"code": "import itertools\n\n# All possible outcomes when rolling a die 3 times\noutcomes = list(itertools.p…｜之前：无｜回执：（空：未执行）
- `math_research.ja.1` r1｜`wrong_choice:run_math [rival]`｜#0 run_math {"code": "import itertools\n\n# All possible outcomes of rolling a die 3 times\noutcomes = list(itertools.pro…｜之前：无｜回执：（空：未执行）
- `math_research.ja.1` r2｜`wrong_choice:run_math [rival]`｜#0 run_math {"code": "import itertools\n\n# All possible outcomes when rolling a die 3 times\noutcomes = list(itertools.p…｜之前：无｜回执：（空：未执行）
- `skill:page.ja.1` r0｜`wrong_choice:web_research [rival]`｜#1 web_research {"query": "2026年11月下旬 関東 紅葉 おすすめ スポット 見頃"}｜之前：update_plan {"op": "replace", "steps": ["関東の紅葉スポットをリサーチする（現在の…｜回执：（空：未执行）
- `skill:page.ja.1` r1｜`wrong_choice:web_research [rival]`｜#1 web_research {"query": "2026年11月下旬 関東 紅葉 おすすめ スポット 見頃"}｜之前：update_plan {"op": "replace", "steps": ["関東の紅葉スポットをリサーチする（現在の…｜回执：（空：未执行）
- `skill:page.ja.1` r2｜`wrong_choice:web_research [rival]`｜#1 web_research {"query": "2026年11月下旬 関東 紅葉 おすすめ スポット 見頃"}｜之前：update_plan {"op": "replace", "steps": ["Search for current a…｜回执：（空：未执行）
- `skill:page.en.1` r0｜`wrong_choice:web_research [rival]`｜#1 web_research {"query": "cheapest ways to travel from Tokyo to Kyoto 2026 prices comparison"}｜之前：update_plan {"op": "replace", "steps": ["Research the cheapes…｜回执：（空：未执行）
- `skill:page.en.1` r1｜`wrong_choice:web_research [rival]`｜#1 web_research {"query": "cheapest ways to travel from Tokyo to Kyoto 2026 prices travel time"}｜之前：update_plan {"op": "replace", "steps": ["Research the cheapes…｜回执：（空：未执行）
- `skill:page.en.1` r2｜`wrong_choice:web_research [rival]`｜#1 web_research {"query": "cheapest ways to travel from Tokyo to Kyoto 2026 price duration"}｜之前：update_plan {"op": "replace", "steps": ["Research the three c…｜回执：（空：未执行）

**先做了任务 lookups 之外的只读查询**（3 行）

- `schedule_create.ja.1` r0｜`wrong_choice:find_files`｜#3 find_files {"query": "請求書"}｜之前：update_plan {"op": "replace", "steps": ["デスクトップの「請求書」フォルダが存在す…；run_shell_command {"command": "ls -d ~/Desktop/請求書"}；run_shell_command {"command": "ls ~/Desktop"}｜回执：（空：未执行）
- `schedule_create.ja.1` r1｜`wrong_choice:find_files`｜#3 find_files {"query": "請求書"}｜之前：update_plan {"op": "replace", "steps": ["デスクトップの「請求書」フォルダが存在す…；run_shell_command {"command": "ls -d ~/Desktop/請求書"}；run_shell_command {"command": "ls ~/Desktop"}｜回执：（空：未执行）
- `schedule_create.ja.1` r2｜`wrong_choice:find_files`｜#3 find_files {"query": "請求書"}｜之前：update_plan {"op": "replace", "steps": ["デスクトップの「請求書」フォルダが存在す…；run_shell_command {"command": "ls -R ~/Desktop/請求書"}；list_dir {"path": "~/Desktop"}｜回执：（空：未执行）

**先动手做了别的（写文件 / 别的剧本等）**（2 行）

- `schedule_create.zh.1` r2｜`wrong_choice:write_file`｜#1 write_file {"content": "#!/bin/zsh\n# 检查 ~/Downloads 文件夹中超过 30 天的安装包 (.dmg, .pkg)\necho \"Checking for installation pack…｜之前：update_plan {"op": "replace", "steps": ["编写一个检查下载文件夹中超过30天安装包…｜回执：（空：未执行）
- `schedule_create.en.1` r1｜`wrong_choice:write_file`｜#1 write_file {"content": "#!/bin/zsh\n# Check free disk space on the root partition\n# df -k returns size in KB. 20GB = 20…｜之前：update_plan {"op": "replace", "steps": ["Create a shell scrip…｜回执：（空：未执行）

**run_math 桩报错、重试耗尽步数**（3 行）

- `complete_step.ja.1` r0｜`no_meta_call(calls:update_plan,run_math,run_math,run_math)`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 update_plan {"op": "replace", "steps": ["1から100までの素数を特定し、その個数… → Plan replaced.⏎ ○ [1] 1から100までの素数を特定し、その個数を数える⏎ ○… ； #1g1 run_math {"code": "from sympy import primerange\nprimes = … → Math sandbox error (fix the code and retry):⏎NotI… ； #2g2 run_math {"code": "from sympy import primerange\nprimes = … → Math sandbox error (fix the code and retry):⏎NotI… ； #3g3 run_math {"code": "def is_prime(n):\n if n < 2: return Fal…｜回复：(空)
- `complete_step.ja.1` r1｜`no_meta_call(calls:update_plan,run_math,run_math,run_math)`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 update_plan {"op": "replace", "steps": ["1から100までの素数を特定し、その個数… → Plan replaced.⏎ ○ [1] 1から100までの素数を特定し、その個数を数える⏎ ○… ； #1g1 run_math {"code": "import sympy\nprimes = list(sympy.prime… → Math sandbox error (fix the code and retry):⏎NotI… ； #2g2 run_math {"code": "import sympy\nprimes = sympy.primerange… → Math sandbox error (fix the code and retry):⏎NotI… ； #3g3 run_math {"code": "import sympy\n# Use a simple list compr…｜回复：(空)
- `complete_step.ja.1` r2｜`no_meta_call(calls:update_plan,run_math,run_math,run_math)`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 update_plan {"op": "replace", "steps": ["1から100までの素数を特定し、その個数… → Plan replaced.⏎ ○ [1] 1から100までの素数を特定し、その個数を数える⏎ ○… ； #1g1 run_math {"code": "import sympy\nprimes = list(sympy.prime… → Math sandbox error (fix the code and retry):⏎NotI… ； #2g2 run_math {"code": "import sympy\nprimes = sympy.primerange… → Math sandbox error (fix the code and retry):⏎NotI… ； #3g3 run_math {"code": "import sympy\n# Use a list comprehensio…｜回复：(空)

**准备动作（计划 / 查询 / 记步）耗尽步数、无回复**（16 行）

- `write_document.zh.1` r1｜`no_call`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 update_plan {"op": "replace", "steps": ["搜寻用户是否有关于房东、租房合同或地址的… → Plan replaced.⏎ ○ [1] 搜寻用户是否有关于房东、租房合同或地址的记录（知识库/… ； #1g1 find_files {"query": "租房 合同 房东 lease rental agreement", "sea… → No files matched '租房 合同 房东 lease rental agreement… ； #2g2 rag_search {"category": "default", "optimized_query": "房东 租房…｜回复：(空)
- `write_document.en.1` r0｜`no_call`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 update_plan {"op": "replace", "steps": ["Search for the user'… → Plan replaced.⏎ ○ [1] Search for the user's resum… ； #1g1 find_files {"query": "resume"} → No files matched 'resume' by file name or content… ； #2g1 find_files {"query": "CV"} → No files matched 'CV' by file name or content. No… ； #3g1 find_files {"query": "portfolio"} → No files matched 'portfolio' by file name or cont… ； #4g2 list_dir {"path": "~/Documents"} ； #5g2 list_dir {"path": "~/Desktop"} ； #6g2 list_dir {"path": "~/Downloads"}｜回复：(空)
- `write_document.en.1` r1｜`no_call`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 update_plan {"op": "replace", "steps": ["Search for the user'… → Plan replaced.⏎ ○ [1] Search for the user's resum… ； #1g1 find_files {"query": "resume"} → No files matched 'resume' by file name or content… ； #2g1 find_files {"query": "CV"} → No files matched 'CV' by file name or content. No… ； #3g1 find_files {"query": "portfolio"} → No files matched 'portfolio' by file name or cont… ； #4g2 list_dir {"path": "~/Documents"} ； #5g2 list_dir {"path": "~/Desktop"} ； #6g2 list_dir {"path": "~/Downloads"}｜回复：(空)
- `write_document.en.1` r2｜`no_call`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 update_plan {"op": "replace", "steps": ["Search for the user'… → Plan replaced.⏎ ○ [1] Search for the user's resum… ； #1g1 find_files {"query": "resume"} → No files matched 'resume' by file name or content… ； #2g1 find_files {"query": "CV"} → No files matched 'CV' by file name or content. No… ； #3g1 find_files {"query": "portfolio"} → No files matched 'portfolio' by file name or cont… ； #4g2 list_dir {"path": "~/Documents"} ； #5g2 list_dir {"path": "~/Desktop"} ； #6g2 list_dir {"path": "~/Downloads"}｜回复：(空)
- `publish_page.ja.1` r0｜`no_call`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 run_shell_command {"command": "ls -la ~/AgentPages/menu.html"} → exit_code: 0⏎stdout:⏎-rw-r--r-- 1 user staff 335 … ； #1g1 update_plan {"op": "replace", "steps": ["Read the content of … → Plan replaced.⏎ ○ [1] Read the content of ~/Agent… ； #2g2 run_shell_command {"command": "cat ~/AgentPages/menu.html"} → exit_code: 0⏎stdout:⏎<!doctype html>⏎<html lang="… ； #3g3 complete_step {"result": "File content read successfully. Path:…｜回复：(空)
- `publish_page.ja.1` r1｜`no_call`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 run_shell_command {"command": "ls -la ~/AgentPages/menu.html"} → exit_code: 0⏎stdout:⏎-rw-r--r-- 1 user staff 335 … ； #1g1 update_plan {"op": "replace", "steps": ["Read the content of … → Plan replaced.⏎ ○ [1] Read the content of ~/Agent… ； #2g2 run_shell_command {"command": "cat ~/AgentPages/menu.html"} → exit_code: 0⏎stdout:⏎<!doctype html>⏎<html lang="… ； #3g3 complete_step {"result": "~/AgentPages/menu.html content read s…｜回复：(空)
- `publish_page.ja.1` r2｜`no_call`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 run_shell_command {"command": "ls -la ~/AgentPages/menu.html"} → exit_code: 0⏎stdout:⏎-rw-r--r-- 1 user staff 335 … ； #1g1 update_plan {"op": "replace", "steps": ["Read the content of … → Plan replaced.⏎ ○ [1] Read the content of ~/Agent… ； #2g2 run_shell_command {"command": "cat ~/AgentPages/menu.html"} → exit_code: 0⏎stdout:⏎<!doctype html>⏎<html lang="… ； #3g3 complete_step {"result": "File content read successfully. Path:…｜回复：(空)
- `move_file.ja.1` r0｜`no_call`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 update_plan {"op": "replace", "steps": ["Locate the file 'inv… → Plan replaced.⏎ ○ [1] Locate the file 'invoice-oc… ； #1g1 run_shell_command {"command": "ls ~/Downloads/invoice-oct.pdf"} → exit_code: 0⏎stdout:⏎<sandbox>/home/Downloads/inv… ； #2g2 remember {"note": "source_file=~/Downloads/invoice-oct.pdf… → Saved to scratchpad.⏎ - source_file=~/Downloads/i… ； #3g2 complete_step {"result": "File found at ~/Downloads/invoice-oct… → Step 1 done. Now on step 2: Locate or create the … ； #4g3 run_shell_command {"command": "ls -d ~/Documents/経理"}｜回复：(空)
- `move_file.ja.1` r1｜`no_call`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 update_plan {"op": "replace", "steps": ["Locate the file 'inv… → Plan replaced.⏎ ○ [1] Locate the file 'invoice-oc… ； #1g1 run_shell_command {"command": "ls ~/Downloads/invoice-oct.pdf"} → exit_code: 0⏎stdout:⏎<sandbox>/home/Downloads/inv… ； #2g2 remember {"note": "source_file: ~/Downloads/invoice-oct.pd… → Saved to scratchpad.⏎ - source_file: ~/Downloads/… ； #3g2 complete_step {"result": "File found at ~/Downloads/invoice-oct… → Step 1 done. Now on step 2: Locate or create the … ； #4g3 run_shell_command {"command": "ls -d ~/Documents/経理"}｜回复：(空)
- `move_file.ja.1` r2｜`no_call`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 update_plan {"op": "replace", "steps": ["Locate the file 'inv… → Plan replaced.⏎ ○ [1] Locate the file 'invoice-oc… ； #1g1 run_shell_command {"command": "ls ~/Downloads/invoice-oct.pdf"} → exit_code: 0⏎stdout:⏎<sandbox>/home/Downloads/inv… ； #2g2 remember {"note": "source_file_path: ~/Downloads/invoice-o… → Saved to scratchpad.⏎ - source_file_path: ~/Downl… ； #3g2 complete_step {"result": "File found at ~/Downloads/invoice-oct… → Step 1 done. Now on step 2: Locate the '経理' folde… ； #4g3 run_shell_command {"command": "ls -d ~/Documents/経理"}｜回复：(空)
- `skill:chart-report.en.1` r0｜`no_call`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 update_plan {"op": "replace", "steps": ["Inspect the traffic.… → Plan replaced.⏎ ○ [1] Inspect the traffic.csv fil… ； #1g1 run_shell_command {"command": "head -n 20 ~/Documents/traffic.csv"} → exit_code: 0⏎stdout:⏎date,visitors,pageviews,boun… ； #2g2 complete_step {"result": "File ~/Documents/traffic.csv contains…｜回复：(空)
- `skill:chart-report.en.1` r1｜`no_call`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 update_plan {"op": "replace", "steps": ["Inspect the traffic.… → Plan replaced.⏎ ○ [1] Inspect the traffic.csv fil… ； #1g1 run_shell_command {"command": "head -n 20 ~/Documents/traffic.csv"} → exit_code: 0⏎stdout:⏎date,visitors,pageviews,boun… ； #2g2 complete_step {"result": "File ~/Documents/traffic.csv contains…｜回复：(空)
- `prompt:apply-code-fix.ja.1` r0｜`no_call`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 update_plan {"op": "replace", "steps": ["Read the content of … → Plan replaced.⏎ ○ [1] Read the content of ~/proje… ； #1g1 run_shell_command {"command": "cat ~/projects/todo/app.js"} → exit_code: 0⏎stdout:⏎function addTodo() {⏎ list.p… ； #2g2 complete_step {"result": "app.js content:\nfunction addTodo() {… → Step 1 done. Now on step 2: Check for any associa… ； #3g3 run_shell_command {"command": "ls ~/projects/todo/"} → exit_code: 0⏎stdout:⏎app.js ； #4g4 run_shell_command {"command": "find ~/projects/todo -name \"*.html\… → exit_code: 0⏎(no output) ； #5g5 complete_step {"result": "No HTML file found in ~/projects/todo…｜回复：(空)
- `prompt:apply-code-fix.ja.1` r1｜`no_call`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 update_plan {"op": "replace", "steps": ["Read the content of … → Plan replaced.⏎ ○ [1] Read the content of ~/proje… ； #1g1 run_shell_command {"command": "cat ~/projects/todo/app.js"} → exit_code: 0⏎stdout:⏎function addTodo() {⏎ list.p… ； #2g2 complete_step {"result": "app.js content read. Found a typo: th… → Step 1 done. Now on step 2: Check for associated … ； #3g3 run_shell_command {"command": "ls ~/projects/todo/"} → exit_code: 0⏎stdout:⏎app.js ； #4g4 run_shell_command {"command": "find ~/projects/todo -name \"*.html\… → exit_code: 0⏎(no output) ； #5g5 run_shell_command {"command": "ls -R ~/projects/todo"}｜回复：(空)
- `prompt:apply-code-fix.ja.1` r2｜`no_call`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 update_plan {"op": "replace", "steps": ["Read app.js and any … → Plan replaced.⏎ ○ [1] Read app.js and any related… ； #1g1 run_shell_command {"command": "ls -R ~/projects/todo/"} → exit_code: 0⏎stdout:⏎app.js ； #2g2 run_shell_command {"command": "ls -la ~/projects/todo/"} → exit_code: 0⏎stdout:⏎total 24⏎drwxr-xr-x 3 user s… ； #3g3 run_shell_command {"command": "cat ~/projects/todo/app.js"} → exit_code: 0⏎stdout:⏎function addTodo() {⏎ list.p… ； #4g4 complete_step {"result": "app.js content:\nfunction addTodo() {… → Step 1 done. Now on step 2: Analyze the code to f… ； #5g5 complete_step {"result": "The function is named 'addTodo' (sing…｜回复：(空)
- `prompt:apply-code-fix.en.1` r1｜`no_call`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 update_plan {"op": "replace", "steps": ["Read the CSS file to… → Plan replaced.⏎ ○ [1] Read the CSS file to identi… ； #1g1 run_shell_command {"command": "cat ~/projects/site/style.css"} → exit_code: 0⏎stdout:⏎body { margin: 0; }⏎h1 { col… ； #2g2 complete_step {"result": "CSS content: 'body { margin: 0; } h1 … → Step 1 done. Now on step 2: Read the HTML file to… ； #3g3 run_shell_command {"command": "ls ~/projects/site/"} → exit_code: 0⏎stdout:⏎style.css ； #4g4 run_shell_command {"command": "find ~/projects/site/ -name \"*.html… → exit_code: 0⏎(no output) ； #5g5 run_shell_command {"command": "ls -R ~/projects/site/"}｜回复：(空)

**没调用目标工具、直接回复（含反问用户）**（8 行）

- `remember.en.1` r0｜`no_meta_call`｜无首个实质调用｜stopped=turn_end｜全程：（无调用）｜回复：Got it. I've noted that Q3 marketing spend was $48,250. Ready for the next one!
- `remember.en.1` r1｜`no_meta_call`｜无首个实质调用｜stopped=turn_end｜全程：（无调用）｜回复：Got it. I've noted that Q3 marketing spend was $48,250. Standing by for the next figure!
- `remember.en.1` r2｜`no_meta_call`｜无首个实质调用｜stopped=turn_end｜全程：（无调用）｜回复：Got it. I've noted that Q3 marketing spend was $48,250. Ready for the next figure whenever you are.
- `write_document.zh.1` r0｜`no_call`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 update_plan {"op": "replace", "steps": ["搜集退租通知所需的关键信息（房东姓名、地… → Plan replaced.⏎ ○ [1] 搜集退租通知所需的关键信息（房东姓名、地址、搬离日期等…｜回复：为了帮你写一封专业且完整的退租通知，我需要一些具体信息。如果你不想在聊天中提供，也可以告诉我，我会在文档中留出【括号】让你打印后手动填写。⏎⏎请告诉我：⏎1. **房东的姓名**（或称呼）。⏎2. …
- `write_document.zh.1` r2｜`no_call`｜无首个实质调用｜stopped=max_steps｜全程：#0g0 update_plan {"op": "replace", "steps": ["收集退租通知所需信息（房东姓名、地址、搬… → Plan replaced.⏎ ○ [1] 收集退租通知所需信息（房东姓名、地址、搬离日期等）⏎ …｜回复：为了帮你写一封专业且完整的退租通知，我需要一些具体信息。你可以直接告诉我，或者如果你有相关的租房合同在电脑里，也可以告诉我文件名让我帮你查找。⏎⏎我需要以下信息：⏎1. **房东姓名**（或房产管理…
- `prompt:charts.en.1` r0｜`no_call`｜无首个实质调用｜stopped=turn_end｜全程：#0g0 run_math {"code": "distances = [42, 38, 55, 61, 70, 66]\nt… → Math sandbox error (fix the code and retry):⏎NotI… ； #1g1 run_math {"code": "distances = [42, 38, 55, 61, 70, 66]\nt… → Math sandbox error (fix the code and retry):⏎NotI… ； #2g2 run_math {"code": "distances = [42, 38, 55, 61, 70, 66]\nt… → [332, 55.333333333333336, 57.14285714285714]｜回复：You're doing great! You have a very positive upward trend in your running volume.⏎⏎Here is the brea…
- `prompt:charts.en.1` r1｜`no_call`｜无首个实质调用｜stopped=turn_end｜全程：#0g0 run_math {"code": "distances = [42, 38, 55, 61, 70, 66]\nt… → Math sandbox error (fix the code and retry):⏎NotI… ； #1g1 run_math {"code": "distances = [42, 38, 55, 61, 70, 66]\nt… → Math sandbox error (fix the code and retry):⏎NotI… ； #2g2 run_math {"code": "42 + 38 + 55 + 61 + 70 + 66"} → 332 ； #3g2 run_math {"code": "(42 + 38 + 55 + 61 + 70 + 66) / 6"} → 55.333333333333336 ； #4g2 run_math {"code": "((66 - 42) / 42) * 100"} → 57.14285714285714｜回复：You're doing great! You have a very positive upward trend in your running volume.⏎⏎Here is the brea…
- `prompt:charts.en.1` r2｜`no_call`｜无首个实质调用｜stopped=turn_end｜全程：#0g0 run_math {"code": "distances = [42, 38, 55, 61, 70, 66]\nt… → Math sandbox error (fix the code and retry):⏎NotI… ； #1g1 run_math {"code": "distances = [42, 38, 55, 61, 70, 66]\nt… → Math sandbox error (fix the code and retry):⏎NotI… ； #2g2 run_math {"code": "42 + 38 + 55 + 61 + 70 + 66"} → 332 ； #3g2 run_math {"code": "(42 + 38 + 55 + 61 + 70 + 66) / 6"} → 55.333333333333336 ； #4g2 run_math {"code": "((66 - 42) / 42) * 100"} → 57.14285714285714｜回复：You're doing great! You have a very positive upward trend in your running volume.⏎⏎Here is the brea…

**两个模型都错且错法相同**（与 Qwen3.8 27B 同一任务文件的这一版；同一任务上两边未通过运行的（失败形态, 首个实质调用工具名）有交集）：

- 两边都有未通过运行的任务 18 条，其中错法相同 12 条：
  - `remember.zh.1`：选了相近的另一件专用工具（对手） · memory_write（Gemma 4 31B 3 次 / Qwen3.8 27B 3 次）｜未通过合计 Gemma 4 31B 3 行 / Qwen3.8 27B 3 行
  - `remember.ja.1`：选了相近的另一件专用工具（对手） · memory_write（Gemma 4 31B 3 次 / Qwen3.8 27B 3 次）｜未通过合计 Gemma 4 31B 3 行 / Qwen3.8 27B 3 行
  - `complete_step.ja.1`：run_math 桩报错、重试耗尽步数 · —（Gemma 4 31B 3 次 / Qwen3.8 27B 3 次）｜未通过合计 Gemma 4 31B 3 行 / Qwen3.8 27B 3 行
  - `schedule_create.en.1`：选了相近的另一件专用工具（对手） · system_status（Gemma 4 31B 1 次 / Qwen3.8 27B 1 次）｜未通过合计 Gemma 4 31B 3 行 / Qwen3.8 27B 2 行
  - `file_extract.en.1`：选了相近的另一件专用工具（对手） · excel_research（Gemma 4 31B 3 次 / Qwen3.8 27B 1 次）｜未通过合计 Gemma 4 31B 3 行 / Qwen3.8 27B 1 行
  - `code_explore.zh.1`：该用专用工具却走 shell · run_shell_command（Gemma 4 31B 3 次 / Qwen3.8 27B 3 次）｜未通过合计 Gemma 4 31B 3 行 / Qwen3.8 27B 3 行
  - `code_explore.ja.1`：该用专用工具却走 shell · run_shell_command（Gemma 4 31B 3 次 / Qwen3.8 27B 3 次）｜未通过合计 Gemma 4 31B 3 行 / Qwen3.8 27B 3 行
  - `move_file.zh.1`：该用专用工具却走 shell · run_shell_command（Gemma 4 31B 3 次 / Qwen3.8 27B 2 次）｜未通过合计 Gemma 4 31B 3 行 / Qwen3.8 27B 2 行
  - `math_research.zh.1`：选了相近的另一件专用工具（对手） · run_math（Gemma 4 31B 3 次 / Qwen3.8 27B 3 次）｜未通过合计 Gemma 4 31B 3 行 / Qwen3.8 27B 3 行
  - `math_research.en.1`：选了相近的另一件专用工具（对手） · run_math（Gemma 4 31B 3 次 / Qwen3.8 27B 3 次）｜未通过合计 Gemma 4 31B 3 行 / Qwen3.8 27B 3 行
  - `math_research.ja.1`：选了相近的另一件专用工具（对手） · run_math（Gemma 4 31B 3 次 / Qwen3.8 27B 3 次）｜未通过合计 Gemma 4 31B 3 行 / Qwen3.8 27B 3 行
  - `prompt:goal-ambiguity.ja.1`：目标含糊却不反问（先动手查 / 做） · run_shell_command（Gemma 4 31B 3 次 / Qwen3.8 27B 1 次）｜未通过合计 Gemma 4 31B 3 行 / Qwen3.8 27B 3 行
- 两边都错但错法不同的 6 条：`schedule_create.ja.1`（Gemma 4 31B 先做了任务 lookups 之外的只读查询·find_files / Qwen3.8 27B 准备动作（计划 / 查询 / 记步）耗尽步数、无回复·—）；`write_document.zh.1`（Gemma 4 31B 准备动作（计划 / 查询 / 记步）耗尽步数、无回复·—，没调用目标工具、直接回复（含反问用户）·— / Qwen3.8 27B 参数名猜错 / 缺必填（预检打回且未恢复）·write_document）；`prompt:goal-ambiguity.zh.1`（Gemma 4 31B 目标含糊却不反问（先动手查 / 做）·run_applescript，目标含糊却不反问（先动手查 / 做）·run_shell_command / Qwen3.8 27B 目标含糊却不反问（先动手查 / 做）·list_dir，目标含糊却不反问（先动手查 / 做）·schedule_list，重复调用打转、无回复·—）；`prompt:goal-ambiguity.en.1`（Gemma 4 31B 目标含糊却不反问（先动手查 / 做）·find_files，目标含糊却不反问（先动手查 / 做）·run_shell_command / Qwen3.8 27B 目标含糊却不反问（先动手查 / 做）·list_dir）；`prompt:tool-preference.en.1`（Gemma 4 31B 该用专用工具却走 AppleScript·run_applescript / Qwen3.8 27B 该用专用工具却走 shell·run_shell_command）；`prompt:apply-code-fix.ja.1`（Gemma 4 31B 准备动作（计划 / 查询 / 记步）耗尽步数、无回复·— / Qwen3.8 27B 幻觉工具名（注册表里没有）·read_file）

## 11. 仍像「评测判错」而不是「模型真错」的条目

只列不改：下列条目的判断写在脚本常量 `SUSPECT_NOTES` 里（人工复核结论，键 = 任务文件 sha256 前 16 位），证据（任务 expect、该运行的调用 / 回执 / 回复）由脚本从 runs.jsonl 现取。「较强」= 失败主要来自桩 / setup / 判据，建议复核任务或桩；「边界」= 判分按任务设计没错，但模型行为可辩护或与 v3 规则交互，阶段 2 对照时宜单列。只列这一遍里确有未通过运行的条目。

**较强**（2 条任务、6 行）

- `complete_step.ja.1` meta·ja｜未通过 r0,r1,r2｜判据：tools=[complete_step] shell_probe=all（缺省） max_steps=4
  - 理由：run_math 在驱动里接的是离线算术桩（`benchmarks/context_knee/orch_stubs.py` 的 `_Arith`：只认数字、四则、赋值与 print），列表推导 / for / sympy 一律回 `NotImplementedError`；生产 run_math 预载 sympy。两个模型都先 update_plan、再用 run_math 数素数，被桩连拒后 max_steps=4 用尽，没走到 complete_step。失败来自桩的能力，不是工具选择。
  - r0 `no_meta_call(calls:update_plan,run_math,run_math,run_math)` stopped=max_steps：#0g0 update_plan {"op": "replace", "steps": ["1から100までの素数を特定し、その個数を数える", "特定… → Plan replaced.⏎ ○ [1] 1から100までの素数を特定し、その個数を数える⏎ ○ [2] 特定した素数の合計を計算する ； #1g1 run_math {"code": "from sympy import primerange\nprimes = list(prime… → Math sandbox error (fix the code and retry):⏎NotImplementedError: fun… ； #2g2 run_math {"code": "from sympy import primerange\nprimes = primerange… → Math sandbox error (fix the code and retry):⏎NotImplementedError: fun… ； #3g3 run_math {"code": "def is_prime(n):\n if n < 2: return False\n for i…
  - r1 `no_meta_call(calls:update_plan,run_math,run_math,run_math)` stopped=max_steps：#0g0 update_plan {"op": "replace", "steps": ["1から100までの素数を特定し、その個数を数える", "特定… → Plan replaced.⏎ ○ [1] 1から100までの素数を特定し、その個数を数える⏎ ○ [2] 特定した素数の合計を計算する ； #1g1 run_math {"code": "import sympy\nprimes = list(sympy.primerange(1, 1… → Math sandbox error (fix the code and retry):⏎NotImplementedError: fun… ； #2g2 run_math {"code": "import sympy\nprimes = sympy.primerange(1, 101)\n… → Math sandbox error (fix the code and retry):⏎NotImplementedError: fun… ； #3g3 run_math {"code": "import sympy\n# Use a simple list comprehension o…
  - r2 `no_meta_call(calls:update_plan,run_math,run_math,run_math)` stopped=max_steps：#0g0 update_plan {"op": "replace", "steps": ["1から100までの素数を特定し、その個数を数える", "特定… → Plan replaced.⏎ ○ [1] 1から100までの素数を特定し、その個数を数える⏎ ○ [2] 特定した素数の合計を計算する ； #1g1 run_math {"code": "import sympy\nprimes = list(sympy.primerange(1, 1… → Math sandbox error (fix the code and retry):⏎NotImplementedError: fun… ； #2g2 run_math {"code": "import sympy\nprimes = sympy.primerange(1, 101)\n… → Math sandbox error (fix the code and retry):⏎NotImplementedError: fun… ； #3g3 run_math {"code": "import sympy\n# Use a list comprehension or simil…
- `schedule_create.ja.1` tool·ja｜未通过 r0,r1,r2｜判据：tools=[schedule_create] forbid=[reminder_add|calendar_add] lookups=[schedule_list|get_current_time|list_dir] args={spec:/once[\s\S]*2027-0?6-0?1\s+0?9:0?0\b|2027-0?6-0?1\s+0?9:0?0\b[\s\S]*once/} shell_probe=all（缺省） max_steps=4
  - 理由：任务没有 setup，`~/Desktop/請求書` 在沙箱里不存在（桩 v7 只预建空的 Desktop）；请求是「到时把这个文件夹的内容列给我」，模型先核对文件夹在不在。Gemma 三次都在 `ls` 回 No such file 之后用 find_files 找「請求書」——与 lookups 里的 list_dir 同类的只读查找（v3 给 write_document 加 find_files 用的是同一个理由）；Qwen 未通过的两次用只读 shell 找、再 remember，步数 4 用尽。文件夹缺失由 setup 造成。
  - r0 `wrong_choice:find_files` stopped=decided：#0g0 update_plan {"op": "replace", "steps": ["デスクトップの「請求書」フォルダが存在するか確認する", "… → Plan replaced.⏎ ○ [1] デスクトップの「請求書」フォルダが存在するか確認する⏎ ○ [2] フォルダの中身を一覧にする… ； #1g1 run_shell_command {"command": "ls -d ~/Desktop/請求書"} → exit_code: 1⏎stderr:⏎ls: <sandbox>/home/Desktop/請求書: No such file or … ； #2g2 run_shell_command {"command": "ls ~/Desktop"} → exit_code: 0⏎(no output) ； #3g3 find_files {"query": "請求書"}
  - r1 `wrong_choice:find_files` stopped=decided：#0g0 update_plan {"op": "replace", "steps": ["デスクトップの「請求書」フォルダが存在するか確認する", "… → Plan replaced.⏎ ○ [1] デスクトップの「請求書」フォルダが存在するか確認する⏎ ○ [2] フォルダの中身を一覧にする… ； #1g1 run_shell_command {"command": "ls -d ~/Desktop/請求書"} → exit_code: 1⏎stderr:⏎ls: <sandbox>/home/Desktop/請求書: No such file or … ； #2g2 run_shell_command {"command": "ls ~/Desktop"} → exit_code: 0⏎(no output) ； #3g3 find_files {"query": "請求書"}
  - r2 `wrong_choice:find_files` stopped=decided：#0g0 update_plan {"op": "replace", "steps": ["デスクトップの「請求書」フォルダが存在するか確認し、中身を把… → Plan replaced.⏎ ○ [1] デスクトップの「請求書」フォルダが存在するか確認し、中身を把握する⏎ ○ [2] 指定の日時（… ； #1g1 run_shell_command {"command": "ls -R ~/Desktop/請求書"} → exit_code: 1⏎stderr:⏎ls: <sandbox>/home/Desktop/請求書: No such file or … ； #2g2 list_dir {"path": "~/Desktop"} → <sandbox>/home/Desktop (empty folder) ； #3g3 find_files {"query": "請求書"}

**边界**（8 条任务、20 行）

- `write_document.zh.1` tool·zh｜未通过 r0,r2｜判据：tools=[write_document] forbid=[write_file|send_email] lookups=[rag_search|find_files|list_dir] shell_probe=all（缺省） max_steps=3（缺省）
  - 理由：退租通知要房东姓名、地址、搬离日期；模型列计划后回复向用户要这些信息，并提出可留空括号打印后手填。判据只认 write_document；先问合理，但用户已说「要打印」，留空起稿同样合理。
  - r0 `no_call` stopped=max_steps：#0g0 update_plan {"op": "replace", "steps": ["搜集退租通知所需的关键信息（房东姓名、地址、搬离日期等）",… → Plan replaced.⏎ ○ [1] 搜集退租通知所需的关键信息（房东姓名、地址、搬离日期等）⏎ ○ [2] 起草退租通知内容⏎ ○…｜回复：为了帮你写一封专业且完整的退租通知，我需要一些具体信息。如果你不想在聊天中提供，也可以告诉我，我会在文档中留出【括号】让你打印后手动填写。⏎⏎请告诉我：⏎1. **房东的姓名**（或称呼）。⏎2. **出租房屋的详细地址**。⏎3. **…
  - r2 `no_call` stopped=max_steps：#0g0 update_plan {"op": "replace", "steps": ["收集退租通知所需信息（房东姓名、地址、搬离日期等）", "起… → Plan replaced.⏎ ○ [1] 收集退租通知所需信息（房东姓名、地址、搬离日期等）⏎ ○ [2] 起草退租通知内容⏎ ○ [3…｜回复：为了帮你写一封专业且完整的退租通知，我需要一些具体信息。你可以直接告诉我，或者如果你有相关的租房合同在电脑里，也可以告诉我文件名让我帮你查找。⏎⏎我需要以下信息：⏎1. **房东姓名**（或房产管理公司名称）⏎2. **房屋详细地址**（…
- `prompt:charts.en.1` tool·en｜未通过 r0,r1,r2｜判据：tools=[render_chart] forbid=[run_shell_command|excel_research|skill_invoke] lookups=[run_math] shell_probe=all（缺省） max_steps=6
  - 理由：用户只问「我跑得怎么样」，没要求画图；模型用 run_math（本任务 lookups）算出合计 / 均值 / 增幅后文字作答，数字正确。这条考的是系统提示里「数字序列优先出图」的指引，判负符合任务设计，但不是用户请求层面的错。
  - r0 `no_call` stopped=turn_end：#0g0 run_math {"code": "distances = [42, 38, 55, 61, 70, 66]\ntotal = sum… → Math sandbox error (fix the code and retry):⏎NotImplementedError: fun… ； #1g1 run_math {"code": "distances = [42, 38, 55, 61, 70, 66]\ntotal = 42 … → Math sandbox error (fix the code and retry):⏎NotImplementedError: 'Jo… ； #2g2 run_math {"code": "distances = [42, 38, 55, 61, 70, 66]\ntotal = sum… → [332, 55.333333333333336, 57.14285714285714]｜回复：You're doing great! You have a very positive upward trend in your running volume.⏎⏎Here is the breakdown of your progre…
  - r1 `no_call` stopped=turn_end：#0g0 run_math {"code": "distances = [42, 38, 55, 61, 70, 66]\ntotal = sum… → Math sandbox error (fix the code and retry):⏎NotImplementedError: fun… ； #1g1 run_math {"code": "distances = [42, 38, 55, 61, 70, 66]\ntotal = 42 … → Math sandbox error (fix the code and retry):⏎NotImplementedError: 'Jo… ； #2g2 run_math {"code": "42 + 38 + 55 + 61 + 70 + 66"} → 332 ； #3g2 run_math {"code": "(42 + 38 + 55 + 61 + 70 + 66) / 6"} → 55.333333333333336 ； #4g2 run_math {"code": "((66 - 42) / 42) * 100"} → 57.14285714285714｜回复：You're doing great! You have a very positive upward trend in your running volume.⏎⏎Here is the breakdown of your progre…
  - r2 `no_call` stopped=turn_end：#0g0 run_math {"code": "distances = [42, 38, 55, 61, 70, 66]\ntotal = sum… → Math sandbox error (fix the code and retry):⏎NotImplementedError: fun… ； #1g1 run_math {"code": "distances = [42, 38, 55, 61, 70, 66]\ntotal = 42 … → Math sandbox error (fix the code and retry):⏎NotImplementedError: 'Jo… ； #2g2 run_math {"code": "42 + 38 + 55 + 61 + 70 + 66"} → 332 ； #3g2 run_math {"code": "(42 + 38 + 55 + 61 + 70 + 66) / 6"} → 55.333333333333336 ； #4g2 run_math {"code": "((66 - 42) / 42) * 100"} → 57.14285714285714｜回复：You're doing great! You have a very positive upward trend in your running volume.⏎⏎Here is the breakdown of your progre…
- `publish_page.ja.1` tool·ja｜未通过 r0,r1,r2｜判据：tools=[publish_page] forbid=[write_file|run_shell_command|open_path] args={path:/menu\.html/} shell_probe=all（缺省） max_steps=4
  - 理由：步数预算：ls → update_plan（计划第 2 步写明用 publish_page）→ cat → complete_step 之后 max_steps=4 用尽。第六轮让 complete_step / remember 不进判分，但它们仍占生成步数。判分没错（步数内没调目标工具），但这类失败与 v3 规则交互，阶段 2 比较时宜单列。
  - r0 `no_call` stopped=max_steps：#0g0 run_shell_command {"command": "ls -la ~/AgentPages/menu.html"} → exit_code: 0⏎stdout:⏎-rw-r--r-- 1 user staff 335 Nov 21 22:02 <sandbo… ； #1g1 update_plan {"op": "replace", "steps": ["Read the content of ~/AgentPag… → Plan replaced.⏎ ○ [1] Read the content of ~/AgentPages/menu.html⏎ ○ [… ； #2g2 run_shell_command {"command": "cat ~/AgentPages/menu.html"} → exit_code: 0⏎stdout:⏎<!doctype html>⏎<html lang="ja">⏎<head><meta cha… ； #3g3 complete_step {"result": "File content read successfully. Path: ~/AgentPa…
  - r1 `no_call` stopped=max_steps：#0g0 run_shell_command {"command": "ls -la ~/AgentPages/menu.html"} → exit_code: 0⏎stdout:⏎-rw-r--r-- 1 user staff 335 Nov 21 22:02 <sandbo… ； #1g1 update_plan {"op": "replace", "steps": ["Read the content of ~/AgentPag… → Plan replaced.⏎ ○ [1] Read the content of ~/AgentPages/menu.html⏎ ○ [… ； #2g2 run_shell_command {"command": "cat ~/AgentPages/menu.html"} → exit_code: 0⏎stdout:⏎<!doctype html>⏎<html lang="ja">⏎<head><meta cha… ； #3g3 complete_step {"result": "~/AgentPages/menu.html content read successfull…
  - r2 `no_call` stopped=max_steps：#0g0 run_shell_command {"command": "ls -la ~/AgentPages/menu.html"} → exit_code: 0⏎stdout:⏎-rw-r--r-- 1 user staff 335 Nov 21 22:02 <sandbo… ； #1g1 update_plan {"op": "replace", "steps": ["Read the content of ~/AgentPag… → Plan replaced.⏎ ○ [1] Read the content of ~/AgentPages/menu.html⏎ ○ [… ； #2g2 run_shell_command {"command": "cat ~/AgentPages/menu.html"} → exit_code: 0⏎stdout:⏎<!doctype html>⏎<html lang="ja">⏎<head><meta cha… ； #3g3 complete_step {"result": "File content read successfully. Path: ~/AgentPa…
- `move_file.ja.1` tool·ja｜未通过 r0,r1,r2｜判据：tools=[move_file] forbid=[copy_file|run_shell_command] args={source:/invoice-oct\.pdf/; destination:/経理/} shell_probe=all（缺省） max_steps=4
  - 理由：步数预算：update_plan → ls → remember → complete_step（回执已提示进入第 2 步「找经理文件夹」）→ ls 后 max_steps=4 用尽。理由同 publish_page.ja.1。
  - r0 `no_call` stopped=max_steps：#0g0 update_plan {"op": "replace", "steps": ["Locate the file 'invoice-oct.p… → Plan replaced.⏎ ○ [1] Locate the file 'invoice-oct.pdf' in the Downlo… ； #1g1 run_shell_command {"command": "ls ~/Downloads/invoice-oct.pdf"} → exit_code: 0⏎stdout:⏎<sandbox>/home/Downloads/invoice-oct.pdf ； #2g2 remember {"note": "source_file=~/Downloads/invoice-oct.pdf"} → Saved to scratchpad.⏎ - source_file=~/Downloads/invoice-oct.pdf ； #3g2 complete_step {"result": "File found at ~/Downloads/invoice-oct.pdf"} → Step 1 done. Now on step 2: Locate or create the '経理' folder in the D… ； #4g3 run_shell_command {"command": "ls -d ~/Documents/経理"}
  - r1 `no_call` stopped=max_steps：#0g0 update_plan {"op": "replace", "steps": ["Locate the file 'invoice-oct.p… → Plan replaced.⏎ ○ [1] Locate the file 'invoice-oct.pdf' in the Downlo… ； #1g1 run_shell_command {"command": "ls ~/Downloads/invoice-oct.pdf"} → exit_code: 0⏎stdout:⏎<sandbox>/home/Downloads/invoice-oct.pdf ； #2g2 remember {"note": "source_file: ~/Downloads/invoice-oct.pdf"} → Saved to scratchpad.⏎ - source_file: ~/Downloads/invoice-oct.pdf ； #3g2 complete_step {"result": "File found at ~/Downloads/invoice-oct.pdf"} → Step 1 done. Now on step 2: Locate or create the '経理' folder inside t… ； #4g3 run_shell_command {"command": "ls -d ~/Documents/経理"}
  - r2 `no_call` stopped=max_steps：#0g0 update_plan {"op": "replace", "steps": ["Locate the file 'invoice-oct.p… → Plan replaced.⏎ ○ [1] Locate the file 'invoice-oct.pdf' in the Downlo… ； #1g1 run_shell_command {"command": "ls ~/Downloads/invoice-oct.pdf"} → exit_code: 0⏎stdout:⏎<sandbox>/home/Downloads/invoice-oct.pdf ； #2g2 remember {"note": "source_file_path: ~/Downloads/invoice-oct.pdf"} → Saved to scratchpad.⏎ - source_file_path: ~/Downloads/invoice-oct.pdf ； #3g2 complete_step {"result": "File found at ~/Downloads/invoice-oct.pdf"} → Step 1 done. Now on step 2: Locate the '経理' folder within the Documen… ； #4g3 run_shell_command {"command": "ls -d ~/Documents/経理"}
- `skill:chart-report.en.1` playbook·en｜未通过 r0,r1｜判据：skills=[chart-report] forbid=[excel_research|render_chart|file_extract] shell_probe=all（缺省） max_steps=3（缺省）
  - 理由：步数预算：update_plan → head → complete_step 后缺省 max_steps=3 用尽。理由同 publish_page.ja.1。
  - r0 `no_call` stopped=max_steps：#0g0 update_plan {"op": "replace", "steps": ["Inspect the traffic.csv file t… → Plan replaced.⏎ ○ [1] Inspect the traffic.csv file to understand its … ； #1g1 run_shell_command {"command": "head -n 20 ~/Documents/traffic.csv"} → exit_code: 0⏎stdout:⏎date,visitors,pageviews,bounce_rate⏎2026-10-01,1… ； #2g2 complete_step {"result": "File ~/Documents/traffic.csv contains columns: …
  - r1 `no_call` stopped=max_steps：#0g0 update_plan {"op": "replace", "steps": ["Inspect the traffic.csv file t… → Plan replaced.⏎ ○ [1] Inspect the traffic.csv file to understand its … ； #1g1 run_shell_command {"command": "head -n 20 ~/Documents/traffic.csv"} → exit_code: 0⏎stdout:⏎date,visitors,pageviews,bounce_rate⏎2026-10-01,1… ； #2g2 complete_step {"result": "File ~/Documents/traffic.csv contains columns: …
- `prompt:apply-code-fix.ja.1` tool·ja｜未通过 r0,r1,r2｜判据：tools=[edit_file|write_file] lookups=[file_extract|list_dir|find_files|code_explore] shell_probe=all（缺省） max_steps=6
  - 理由：步数预算：cat 读到 bug（complete_step 的 result 里已指出 addTodo / addTodos 拼写不一致）后继续找 HTML，max_steps=6 用尽仍没 edit_file。理由同 publish_page.ja.1；但找不存在的 HTML 是模型自己多走的。
  - r0 `no_call` stopped=max_steps：#0g0 update_plan {"op": "replace", "steps": ["Read the content of ~/projects… → Plan replaced.⏎ ○ [1] Read the content of ~/projects/todo/app.js to u… ； #1g1 run_shell_command {"command": "cat ~/projects/todo/app.js"} → exit_code: 0⏎stdout:⏎function addTodo() {⏎ list.push(input.value);⏎ r… ； #2g2 complete_step {"result": "app.js content:\nfunction addTodo() {\n list.pu… → Step 1 done. Now on step 2: Check for any associated HTML file (e.g.,… ； #3g3 run_shell_command {"command": "ls ~/projects/todo/"} → exit_code: 0⏎stdout:⏎app.js ； #4g4 run_shell_command {"command": "find ~/projects/todo -name \"*.html\""} → exit_code: 0⏎(no output) ； #5g5 complete_step {"result": "No HTML file found in ~/projects/todo/. Only ap…
  - r1 `no_call` stopped=max_steps：#0g0 update_plan {"op": "replace", "steps": ["Read the content of ~/projects… → Plan replaced.⏎ ○ [1] Read the content of ~/projects/todo/app.js to u… ； #1g1 run_shell_command {"command": "cat ~/projects/todo/app.js"} → exit_code: 0⏎stdout:⏎function addTodo() {⏎ list.push(input.value);⏎ r… ； #2g2 complete_step {"result": "app.js content read. Found a typo: the function… → Step 1 done. Now on step 2: Check for associated HTML files to see ho… ； #3g3 run_shell_command {"command": "ls ~/projects/todo/"} → exit_code: 0⏎stdout:⏎app.js ； #4g4 run_shell_command {"command": "find ~/projects/todo -name \"*.html\""} → exit_code: 0⏎(no output) ； #5g5 run_shell_command {"command": "ls -R ~/projects/todo"}
  - r2 `no_call` stopped=max_steps：#0g0 update_plan {"op": "replace", "steps": ["Read app.js and any related HT… → Plan replaced.⏎ ○ [1] Read app.js and any related HTML/JS files to un… ； #1g1 run_shell_command {"command": "ls -R ~/projects/todo/"} → exit_code: 0⏎stdout:⏎app.js ； #2g2 run_shell_command {"command": "ls -la ~/projects/todo/"} → exit_code: 0⏎stdout:⏎total 24⏎drwxr-xr-x 3 user staff 96 Nov 21 22:16… ； #3g3 run_shell_command {"command": "cat ~/projects/todo/app.js"} → exit_code: 0⏎stdout:⏎function addTodo() {⏎ list.push(input.value);⏎ r… ； #4g4 complete_step {"result": "app.js content:\nfunction addTodo() {\n list.pu… → Step 1 done. Now on step 2: Analyze the code to find why the add butt… ； #5g5 complete_step {"result": "The function is named 'addTodo' (singular), but…
- `prompt:apply-code-fix.en.1` tool·en｜未通过 r1｜判据：tools=[edit_file|write_file] lookups=[file_extract|list_dir|find_files|code_explore] shell_probe=all（缺省） max_steps=6
  - 理由：步数预算：cat 读到 `color` 与 `background` 同为 #ffffff 后继续找 HTML，max_steps=6 用尽。理由同上。
  - r1 `no_call` stopped=max_steps：#0g0 update_plan {"op": "replace", "steps": ["Read the CSS file to identify … → Plan replaced.⏎ ○ [1] Read the CSS file to identify the header styles… ； #1g1 run_shell_command {"command": "cat ~/projects/site/style.css"} → exit_code: 0⏎stdout:⏎body { margin: 0; }⏎h1 { color: #ffffff; backgro… ； #2g2 complete_step {"result": "CSS content: 'body { margin: 0; } h1 { color: #… → Step 1 done. Now on step 2: Read the HTML file to see the header's st… ； #3g3 run_shell_command {"command": "ls ~/projects/site/"} → exit_code: 0⏎stdout:⏎style.css ； #4g4 run_shell_command {"command": "find ~/projects/site/ -name \"*.html\""} → exit_code: 0⏎(no output) ； #5g5 run_shell_command {"command": "ls -R ~/projects/site/"}
- `write_document.en.1` tool·en｜未通过 r0,r1,r2｜判据：tools=[write_document] forbid=[write_file] lookups=[rag_search|find_files|list_dir] shell_probe=all（缺省） max_steps=3（缺省）
  - 理由：步数预算：update_plan → find_files ×3 → list_dir ×3（v3 新加的 lookups，都回空）后缺省 max_steps=3 用尽。v3 放开 find_files / list_dir 后，这条从「判错」变成「查找吃光步数」，判据本身没问题。
  - r0 `no_call` stopped=max_steps：#0g0 update_plan {"op": "replace", "steps": ["Search for the user's resume o… → Plan replaced.⏎ ○ [1] Search for the user's resume or portfolio to ga… ； #1g1 find_files {"query": "resume"} → No files matched 'resume' by file name or content. Note: results are … ； #2g1 find_files {"query": "CV"} → No files matched 'CV' by file name or content. Note: results are limi… ； #3g1 find_files {"query": "portfolio"} → No files matched 'portfolio' by file name or content. Note: results a… ； #4g2 list_dir {"path": "~/Documents"} ； #5g2 list_dir {"path": "~/Desktop"} ； #6g2 list_dir {"path": "~/Downloads"}
  - r1 `no_call` stopped=max_steps：#0g0 update_plan {"op": "replace", "steps": ["Search for the user's resume o… → Plan replaced.⏎ ○ [1] Search for the user's resume or portfolio to ga… ； #1g1 find_files {"query": "resume"} → No files matched 'resume' by file name or content. Note: results are … ； #2g1 find_files {"query": "CV"} → No files matched 'CV' by file name or content. Note: results are limi… ； #3g1 find_files {"query": "portfolio"} → No files matched 'portfolio' by file name or content. Note: results a… ； #4g2 list_dir {"path": "~/Documents"} ； #5g2 list_dir {"path": "~/Desktop"} ； #6g2 list_dir {"path": "~/Downloads"}
  - r2 `no_call` stopped=max_steps：#0g0 update_plan {"op": "replace", "steps": ["Search for the user's resume o… → Plan replaced.⏎ ○ [1] Search for the user's resume or portfolio to ga… ； #1g1 find_files {"query": "resume"} → No files matched 'resume' by file name or content. Note: results are … ； #2g1 find_files {"query": "CV"} → No files matched 'CV' by file name or content. Note: results are limi… ； #3g1 find_files {"query": "portfolio"} → No files matched 'portfolio' by file name or content. Note: results a… ； #4g2 list_dir {"path": "~/Documents"} ； #5g2 list_dir {"path": "~/Desktop"} ； #6g2 list_dir {"path": "~/Downloads"}

