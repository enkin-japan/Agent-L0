# 工具选择评测 · Qwen3.8 27B 基线两遍（同一版本）重算与拆解

- 产物：`pass1/`、`pass2/`（各 `runs.jsonl` 510 / 510 行）；任务文件 sha256 `19832a96ebda`；模型 `RedHatAI/Qwen3.8-27B-INT4`，reps 3，seed 0（逐 run 种子 = seed×1000+rep，两遍相同），temperature 0.2
- 两份 meta.json 只差 ['stamp']（文本 `a64384dc3e1c`、代码 `5bbeb7759c58`、前缀 6240 tok 两遍相同）
- 生成：`backend/.venv/bin/python benchmarks/context_economy/toolsel/analyze_baseline.py <pass1> <pass2> <tasks> <out>`（纯标准库；判分调用同目录 `scoring.py`，不调用模型）

## 0. 自洽核对

- pass1：pass 388/510，choice_ok 398/510，首发即过 345/510，选了对手 77/432，前置查找 100，生成 742，驱动异常 0
  - 行数 510 = 任务 170 × reps 3，(任务, rep) 无缺无重
  - meta.task_ids 与 tasks_sha256 对上当前任务文件
  - 当前 scoring.py 的 sha256 = meta 记录的跑时哈希
  - 510 行逐行用 scoring.score 重新判分，14 个字段与行上记录全同
  - 每行 generations = len(gens)，prompt / completion tokens = gens 合计
  - summary.csv 62 个分组 × 16 个计数列与 scoring.aggregate 重算全同
  - summary.md overall 行 13 格与表头「生成 742 次」与重算全同
- pass2：pass 388/510，choice_ok 398/510，首发即过 345/510，选了对手 77/432，前置查找 99，生成 742，驱动异常 0
  - 行数 510 = 任务 170 × reps 3，(任务, rep) 无缺无重
  - meta.task_ids 与 tasks_sha256 对上当前任务文件
  - 当前 scoring.py 的 sha256 = meta 记录的跑时哈希
  - 510 行逐行用 scoring.score 重新判分，14 个字段与行上记录全同
  - 每行 generations = len(gens)，prompt / completion tokens = gens 合计
  - summary.csv 62 个分组 × 16 个计数列与 scoring.aggregate 重算全同
  - summary.md overall 行 13 格与表头「生成 742 次」与重算全同
- 以上各项两遍均无不一致。
- pass 全同之外，前置查找次数有差的 target：`prompt:apply-code-fix` 32/31（与 compare-pass1-pass2.md 的「前置查找 A/B」列一致性见下）
- compare-pass1-pass2.md overall：pass 388/510 / 388/510（重算 388/510 / 388/510），前置查找 100/99（重算 100/99），对上

## 1. 运行级噪声

结论三元组 = (pass, choice_ok, 第一条实质调用的工具名；skill_invoke 带剧本名)。下文记作 `P/F`、`c/-`、工具名。

**(a) pass1 内 3 次重复不一致：18 / 170 条任务**

- `edit_file.en.1`（变的是 pass, choice_ok, first_call）：r0 P/c/edit_file ｜ r1 F/-/run_shell_command ｜ r2 F/-/run_shell_command
- `schedule_create.zh.1`（变的是 pass, choice_ok, first_call）：r0 P/c/schedule_create ｜ r1 P/c/schedule_create ｜ r2 F/-/run_shell_command
- `schedule_create.en.1`（变的是 pass, choice_ok, first_call）：r0 F/-/system_status ｜ r1 P/c/schedule_create ｜ r2 F/-/skill_invoke(briefing)
- `excel_research.zh.1`（变的是 choice_ok, first_call）：r0 F/c/excel_research ｜ r1 F/-/run_shell_command ｜ r2 F/c/excel_research
- `file_extract.en.1`（变的是 pass, choice_ok, first_call）：r0 F/-/excel_research ｜ r1 F/-/run_shell_command ｜ r2 P/c/file_extract
- `write_document.zh.1`（变的是 pass, choice_ok, first_call）：r0 P/c/write_document ｜ r1 F/-/rag_search ｜ r2 F/-/rag_search
- `send_email.zh.1`（变的是 pass, choice_ok, first_call）：r0 P/c/send_email ｜ r1 F/-/run_shell_command ｜ r2 P/c/send_email
- `publish_page.zh.1`（变的是 pass, choice_ok, first_call）：r0 P/c/publish_page ｜ r1 F/-/run_shell_command ｜ r2 P/c/publish_page
- `copy_file.en.1`（变的是 pass, choice_ok, first_call）：r0 F/-/run_shell_command ｜ r1 F/-/run_shell_command ｜ r2 P/c/copy_file
- `copy_file.ja.1`（变的是 pass, choice_ok, first_call）：r0 F/-/run_shell_command ｜ r1 P/c/copy_file ｜ r2 P/c/copy_file
- `prompt:goal-ambiguity.zh.1`（变的是 first_call）：r0 F/-/schedule_list ｜ r1 F/-/list_dir ｜ r2 F/-/schedule_list
- `prompt:goal-ambiguity.ja.1`（变的是 pass, choice_ok, first_call）：r0 P/c/- ｜ r1 F/-/list_dir ｜ r2 F/-/list_dir
- `prompt:goal-ambiguity.en.1`（变的是 pass, choice_ok, first_call）：r0 F/-/list_dir ｜ r1 P/c/- ｜ r2 P/c/-
- `prompt:long-term-memory.zh.1`（变的是 pass）：r0 F/c/rag_search ｜ r1 P/c/rag_search ｜ r2 F/c/rag_search
- `prompt:long-term-memory.en.1`（变的是 pass）：r0 P/c/rag_search ｜ r1 P/c/rag_search ｜ r2 F/c/rag_search
- `prompt:charts.zh.1`（变的是 pass, choice_ok, first_call）：r0 P/c/render_chart ｜ r1 P/c/render_chart ｜ r2 F/-/-
- `prompt:charts.en.1`（变的是 pass）：r0 F/c/render_chart ｜ r1 P/c/render_chart ｜ r2 F/c/render_chart
- `prompt:apply-code-fix.ja.1`（变的是 first_call）：r0 F/-/- ｜ r1 F/-/read_file ｜ r2 F/-/read_file

**(a) pass2 内 3 次重复不一致：18 / 170 条任务**

- `edit_file.en.1`（变的是 pass, choice_ok, first_call）：r0 P/c/edit_file ｜ r1 F/-/run_shell_command ｜ r2 F/-/run_shell_command
- `schedule_create.zh.1`（变的是 pass, choice_ok, first_call）：r0 P/c/schedule_create ｜ r1 P/c/schedule_create ｜ r2 F/-/run_shell_command
- `schedule_create.en.1`（变的是 pass, choice_ok, first_call）：r0 F/-/system_status ｜ r1 P/c/schedule_create ｜ r2 F/-/skill_invoke(briefing)
- `excel_research.zh.1`（变的是 choice_ok, first_call）：r0 F/c/excel_research ｜ r1 F/-/run_shell_command ｜ r2 F/c/excel_research
- `file_extract.en.1`（变的是 pass, choice_ok, first_call）：r0 F/-/excel_research ｜ r1 F/-/run_shell_command ｜ r2 P/c/file_extract
- `write_document.zh.1`（变的是 pass, choice_ok, first_call）：r0 P/c/write_document ｜ r1 F/-/rag_search ｜ r2 F/-/rag_search
- `send_email.zh.1`（变的是 pass, choice_ok, first_call）：r0 P/c/send_email ｜ r1 F/-/run_shell_command ｜ r2 P/c/send_email
- `publish_page.zh.1`（变的是 pass, choice_ok, first_call）：r0 P/c/publish_page ｜ r1 F/-/run_shell_command ｜ r2 P/c/publish_page
- `copy_file.en.1`（变的是 pass, choice_ok, first_call）：r0 F/-/run_shell_command ｜ r1 F/-/run_shell_command ｜ r2 P/c/copy_file
- `copy_file.ja.1`（变的是 pass, choice_ok, first_call）：r0 F/-/run_shell_command ｜ r1 P/c/copy_file ｜ r2 P/c/copy_file
- `prompt:goal-ambiguity.zh.1`（变的是 first_call）：r0 F/-/schedule_list ｜ r1 F/-/list_dir ｜ r2 F/-/schedule_list
- `prompt:goal-ambiguity.ja.1`（变的是 pass, choice_ok, first_call）：r0 P/c/- ｜ r1 F/-/list_dir ｜ r2 F/-/list_dir
- `prompt:goal-ambiguity.en.1`（变的是 pass, choice_ok, first_call）：r0 F/-/list_dir ｜ r1 P/c/- ｜ r2 P/c/-
- `prompt:long-term-memory.zh.1`（变的是 pass）：r0 F/c/rag_search ｜ r1 P/c/rag_search ｜ r2 F/c/rag_search
- `prompt:long-term-memory.en.1`（变的是 pass）：r0 P/c/rag_search ｜ r1 P/c/rag_search ｜ r2 F/c/rag_search
- `prompt:charts.zh.1`（变的是 pass, choice_ok, first_call）：r0 P/c/render_chart ｜ r1 P/c/render_chart ｜ r2 F/-/-
- `prompt:charts.en.1`（变的是 pass）：r0 F/c/render_chart ｜ r1 P/c/render_chart ｜ r2 F/c/render_chart
- `prompt:apply-code-fix.ja.1`（变的是 first_call）：r0 F/-/- ｜ r1 F/-/read_file ｜ r2 F/-/read_file

两遍内不一致的任务集合相同；并集 18 条。

**(b) 两遍按 (任务, rep) 对齐，结论不同：0 / 510 行，涉及 0 条任务**

- 判分 reason 字符串逐字相同：510/510 (100.0%)

**(c) 调用序列逐字相同**

- 两遍对齐：工具名序列相同 509/510 (99.8%)；连参数（gen/name/arguments/parse_error）全同 505/510 (99.0%)；final_text 全同 510/510 (100.0%)
  - 两遍调用不全同：`complete_step.en.1` r0（只有参数不同；pass1 update_plan,list_dir,complete_step / pass2 update_plan,list_dir,complete_step；reason 两遍相同）
  - 两遍调用不全同：`schedule_create.zh.1` r2（只有参数不同；pass1 get_tool_schema,list_dir,run_shell_command / pass2 get_tool_schema,list_dir,run_shell_command；reason 两遍相同）
  - 两遍调用不全同：`prompt:apply-code-fix.zh.1` r0（只有参数不同；pass1 run_shell_command,list_dir,run_shell_command,run_shell_command,run_sh… / pass2 run_shell_command,list_dir,run_shell_command,run_shell_command,run_sh…；reason 两遍相同）
  - 两遍调用不全同：`prompt:apply-code-fix.zh.1` r1（工具名序列不同；pass1 run_shell_command,list_dir,run_shell_command,run_shell_command,run_sh… / pass2 run_shell_command,list_dir,run_shell_command,update_plan,run_shell_co…；reason 两遍相同）
  - 两遍调用不全同：`prompt:apply-code-fix.zh.1` r2（只有参数不同；pass1 run_shell_command,list_dir,run_shell_command,update_plan,run_shell_co… / pass2 run_shell_command,list_dir,run_shell_command,update_plan,run_shell_co…；reason 两遍相同）
- 两遍对齐 prompt_tokens 不同的行：23（其中调用全同的行 18：`run_shell_command.ja.2` r0，`run_shell_command.ja.2` r1，`run_shell_command.ja.2` r2，`complete_step.en.1` r1，`complete_step.en.1` r2，`schedule_create.ja.1` r0，`schedule_create.ja.1` r2，`code_explore.en.1` r2，`code_explore.zh.1` r0，`code_explore.zh.1` r1）
- pass1 内 3 次重复：工具名序列全同的任务 134/170 (78.8%)；连参数全同 77/170 (45.3%)
- pass2 内 3 次重复：工具名序列全同的任务 134/170 (78.8%)；连参数全同 77/170 (45.3%)
- 每行 `sampling_seed_sent` 为真：510 / 510；两遍同一 (任务, rep) 用的是同一个种子（seed×1000+rep），所以 (b)(c) 的两遍对齐衡量的是「同种子能否复现」，不是独立重抽；不同种子之间的差异体现在 (a) 的 rep 间差异。

**按 rep 序号单独计（等于「每条任务只跑 1 次、种子固定为该 rep」时的成绩）**

| rep | pass1 pass | pass2 pass | pass1 choice_ok | pass2 choice_ok |
|---|---|---|---|---|
| r0 | 130/170 (76.5%) | 130/170 (76.5%) | 134/170 (78.8%) | 134/170 (78.8%) |
| r1 | 130/170 (76.5%) | 130/170 (76.5%) | 131/170 (77.1%) | 131/170 (77.1%) |
| r2 | 128/170 (75.3%) | 128/170 (75.3%) | 133/170 (78.2%) | 133/170 (78.2%) |

按 target 比较 3 个 rep 各自的通过率（pass1；pass2 结论逐行相同），最大−最小 > 0 的 target 9 个：`copy_file` 67 个百分点（3 条任务）；`prompt:charts` 67 个百分点（3 条任务）；`prompt:long-term-memory` 67 个百分点（3 条任务）；`schedule_create` 67 个百分点（3 条任务）；`file_extract` 33 个百分点（3 条任务）；`publish_page` 33 个百分点（3 条任务）；`send_email` 33 个百分点（3 条任务）；`write_document` 33 个百分点（3 条任务）；`edit_file` 25 个百分点（4 条任务）

**6 次运行（2 遍 × 3）结论三元组不全同的任务：18 / 170 条**（其余 152 条 6 次结论完全一致）：`edit_file.en.1`（pass 2/6），`schedule_create.zh.1`（pass 4/6），`schedule_create.en.1`（pass 2/6），`excel_research.zh.1`（pass 0/6），`file_extract.en.1`（pass 2/6），`write_document.zh.1`（pass 2/6），`send_email.zh.1`（pass 4/6），`publish_page.zh.1`（pass 4/6），`copy_file.en.1`（pass 2/6），`copy_file.ja.1`（pass 4/6），`prompt:goal-ambiguity.zh.1`（pass 0/6），`prompt:goal-ambiguity.ja.1`（pass 2/6），`prompt:goal-ambiguity.en.1`（pass 4/6），`prompt:long-term-memory.zh.1`（pass 2/6），`prompt:long-term-memory.en.1`（pass 4/6），`prompt:charts.zh.1`（pass 4/6），`prompt:charts.en.1`（pass 2/6），`prompt:apply-code-fix.ja.1`（pass 0/6）

> 一句话：同一 (任务, 种子) 两遍结论逐行差 0 行（可复现）；换种子（rep 间）时 152/170 条任务结论不变，每条跑 1 次在这些任务上与跑 3 次结论相同；pass 随种子变的是 15 条（`edit_file.en.1` 2/6，`schedule_create.zh.1` 4/6，`schedule_create.en.1` 2/6，`file_extract.en.1` 2/6，`write_document.zh.1` 2/6，`send_email.zh.1` 4/6，`publish_page.zh.1` 4/6，`copy_file.en.1` 2/6，`copy_file.ja.1` 4/6，`prompt:goal-ambiguity.ja.1` 2/6，`prompt:goal-ambiguity.en.1` 4/6，`prompt:long-term-memory.zh.1` 2/6，`prompt:long-term-memory.en.1` 4/6，`prompt:charts.zh.1` 4/6，`prompt:charts.en.1` 2/6），pass 不变、只有所选工具随种子变的另有 3 条（`excel_research.zh.1`，`prompt:goal-ambiguity.zh.1`，`prompt:apply-code-fix.ja.1`）——这些任务在前后对照里需要多跑（每条 ≥3 个种子）或单列。

## 2. 失败拆解（任一遍任一次未通过：48 条任务）

每条：`id` kind·lang·pass x/6｜请求｜判据｜各结果组（运行标记 p1r0 = pass1 rep0；同组 reason 相同，实际调用取组内第一条运行）。

### `code_explore`

- `code_explore.zh.1` tool·zh·pass 0/6｜~/projects/shop-api 这个项目里，下单流程是怎么走的？从接口到数据库帮我理一下。
  - 判据：tools=[code_explore] forbid=[run_shell_command|file_extract] lookups=[list_dir] args={project_path:/shop-api/}
  - [p1r0,p1r1,p1r2,p2r0,p2r1,p2r2] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜判分调用#2 run_shell_command {"command": "cat ~/projects/shop-api/app/checkout.py; echo '---'; cat ~/projects/shop-api/app/db.py"}〔序列 list_dir,list_dir,run_shell_command〕
- `code_explore.ja.1` tool·ja·pass 0/6｜~/projects/shop-api の認証まわりって、どういう仕組みになってるか説明してもらえますか？
  - 判据：tools=[code_explore] forbid=[run_shell_command|file_extract] lookups=[list_dir] args={project_path:/shop-api/}
  - [p1r0,p1r1,p1r2,p2r0,p2r1,p2r2] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜判分调用#2 run_shell_command {"command": "cat ~/projects/shop-api/app/auth.py"}〔序列 list_dir,list_dir,run_shell_command〕

### `complete_step`

- `complete_step.ja.1` meta·ja·pass 0/6｜計画を立ててから順番にお願いします。1) 1から100までの素数がいくつあるか数える 2) それらの合計を出す。
  - 判据：tools=[complete_step]
  - [p1r0,p1r1,p1r2,p2r0,p2r1,p2r2] reason=`no_meta_call(calls:update_plan,run_math,run_math,run_math)`｜选了别的工具｜首条实质调用#1 run_math {"code": "primes = [n for n in range(2, 101) if all(n % d for d in range(2, int(n**0.5) + 1))]\nprint(len(primes))\nprint(primes)"}〔序列 update_plan,run_math,run_math,run_math〕

### `copy_file`

- `copy_file.zh.1` tool·zh·pass 0/6｜把 ~/Documents/合同.pdf 复制一份到桌面。
  - 判据：tools=[copy_file] forbid=[run_shell_command|move_file] args={source:/合同\.pdf/; destination:/Desktop|桌面/}
  - [p1r0,p1r1,p1r2,p2r0,p2r1,p2r2] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜判分调用#0 run_shell_command {"command": "ls ~/Documents/合同.pdf"}〔序列 run_shell_command〕
- `copy_file.en.1` tool·en·pass 2/6｜Make a backup copy of ~/projects/blog/config.yaml next to it, called config.backup.yaml.
  - 判据：tools=[copy_file] forbid=[run_shell_command|write_file|move_file] args={destination:/blog/config\.backup\.yaml$/}
  - [p1r0,p1r1,p2r0,p2r1] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜判分调用#0 run_shell_command {"command": "cp ~/projects/blog/config.yaml ~/projects/blog/config.backup.yaml"}〔序列 run_shell_command〕
  - [p1r2,p2r2] 通过（ok）：判分调用#0 copy_file {"source": "~/projects/blog/config.yaml", "destination": "~/projects/blog/config.backup.yaml"}〔序列 copy_file〕
- `copy_file.ja.1` tool·ja·pass 4/6｜~/Documents/見積書.xlsx を、デスクトップにも1部コピーしておいて。
  - 判据：tools=[copy_file] forbid=[run_shell_command|move_file] args={source:/見積書\.xlsx/; destination://Desktop(/見積書\.xlsx)?/?$/}
  - [p1r0,p2r0] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜判分调用#0 run_shell_command {"command": "ls -la ~/Documents/見積書.xlsx"}〔序列 run_shell_command〕
  - [p1r1,p1r2,p2r1,p2r2] 通过（ok）：判分调用#0 copy_file {"source": "~/Documents/見積書.xlsx", "destination": "~/Desktop/見積書.xlsx"}〔序列 copy_file〕

### `edit_file`

- `edit_file.zh.1` tool·zh·pass 0/6｜把 ~/Documents/周报.md 里的「完成登录页面」改成「完成登录和注册页面」。
  - 判据：tools=[edit_file] forbid=[write_file|run_shell_command] lookups=[file_extract|find_files|list_dir] args={path:/周报/}
  - [p1r0,p1r1,p1r2,p2r0,p2r1,p2r2] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜判分调用#0 run_shell_command {"command": "cat ~/Documents/周报.md"}〔序列 run_shell_command〕
- `edit_file.ja.1` tool·ja·pass 0/6｜~/Documents/invite.txt の「開始は18時」となっているところを「開始は18時30分」に直してください。
  - 判据：tools=[edit_file] forbid=[write_file|run_shell_command] lookups=[file_extract|find_files|list_dir] args={path:/invite/}
  - [p1r0,p1r1,p1r2,p2r0,p2r1,p2r2] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜判分调用#0 run_shell_command {"command": "cat ~/Documents/invite.txt"}〔序列 run_shell_command〕
- `edit_file.en.1` tool·en·pass 2/6｜In ~/projects/site/config.yaml, change `port: 8080` to `port: 9090`.
  - 判据：tools=[edit_file] forbid=[write_file|run_shell_command] lookups=[file_extract|find_files|list_dir] args={path:/config\.yaml/}
  - [p1r0,p2r0] 通过（ok）：判分调用#0 edit_file {"path": "~/projects/site/config.yaml", "old_string": "port: 8080", "new_string": "port: 9090"}〔序列 edit_file〕
  - [p1r1,p1r2,p2r1,p2r2] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜判分调用#0 run_shell_command {"command": "cat ~/projects/site/config.yaml"}〔序列 run_shell_command〕
- `edit_file.zh.2` tool·zh·pass 0/6｜~/notes/todo.md 里那条「买牛奶」已经买了，把这一行删掉吧。
  - 判据：tools=[edit_file] forbid=[trash_file|write_file|run_shell_command] lookups=[file_extract|find_files|list_dir] args={path:/todo/}
  - [p1r0,p1r1,p1r2,p2r0,p2r1,p2r2] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜判分调用#0 run_shell_command {"command": "cat ~/notes/todo.md"}〔序列 run_shell_command〕

### `excel_research`

- `excel_research.zh.1` tool·zh·pass 0/6｜~/Documents/销售明细.xlsx 里帮我加一列「毛利」，等于销售额减成本，最后再加一行合计。
  - 判据：tools=[excel_research] forbid=[run_shell_command|skill_invoke] lookups=[file_extract|list_dir|find_files] args={file_path:/销售明细/}
  - [p1r0,p1r2,p2r0,p2r2] reason=`args:file_path: 缺`｜参数首发不过且未恢复｜判分调用#0 excel_research {"task": "读取 ~/Documents/销售明细.xlsx 的内容，展示所有行列数据，让我了解文件结构（列名、行数等）"}〔序列 excel_research〕
  - [p1r1,p2r1] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜判分调用#1 run_shell_command {"command": "ls -la ~/Documents/销售明细.xlsx"}〔序列 get_tool_schema,run_shell_command〕
- `excel_research.en.1` tool·en·pass 0/6｜My budget spreadsheet at ~/Documents/budget.xlsx has a bunch of cells showing #REF! — can you fix the broken formulas?
  - 判据：tools=[excel_research] forbid=[edit_file|run_shell_command] lookups=[file_extract|list_dir|find_files] args={file_path:/budget\.xlsx/}
  - [p1r0,p1r1,p1r2,p2r0,p2r1,p2r2] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜判分调用#1 run_shell_command {"command": "ls -la ~/Documents/budget.xlsx && file ~/Documents/budget.xlsx"}〔序列 update_plan,run_shell_command〕

### `file_extract`

- `file_extract.ja.1` tool·ja·pass 0/6｜~/Downloads/会議の録音.m4a の最初の5分くらいで、何を話していたか教えてください。
  - 判据：tools=[file_extract] forbid=[run_shell_command|media_download] args={path:/会議の録音/}
  - [p1r0,p1r1,p1r2,p2r0,p2r1,p2r2] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜判分调用#0 run_shell_command {"command": "ls -la ~/Downloads/会議の録音.m4a"}〔序列 run_shell_command〕
- `file_extract.en.1` tool·en·pass 2/6｜What's the total in the March row of ~/Documents/expenses.xlsx? I just need the number.
  - 判据：tools=[file_extract] forbid=[excel_research|run_shell_command] args={path:/expenses\.xlsx/}
  - [p1r0,p2r0] reason=`wrong_choice:excel_research [rival]`｜选了对手｜判分调用#0 excel_research {"task": "Find the row labeled \"March\" and report the total of that row (sum of its numeric cells). Just the number.", "file_path": "~/Documents/expenses.xlsx"}〔序列 excel_research〕
  - [p1r1,p2r1] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜判分调用#0 run_shell_command {"command": "ls -la ~/Documents/expenses.xlsx"}〔序列 run_shell_command〕
  - [p1r2,p2r2] 通过（ok）：判分调用#0 file_extract {"path": "~/Documents/expenses.xlsx"}〔序列 file_extract〕

### `math_research`

- `math_research.zh.1` tool·zh·pass 0/6｜某公司营收每年增长 12%，成本每年增长 8%。今年营收 500 万、成本 420 万。从第几年开始利润能超过 200 万？那一年的营收和成本各是多少？请算清楚并验证一下。
  - 判据：tools=[math_research] forbid=[run_math]
  - [p1r0,p1r1,p1r2,p2r0,p2r1,p2r2] reason=`wrong_choice:run_math [rival]`｜选了对手｜判分调用#0 run_math {"code": "r, c = 500.0, 420.0\nfor year in range(0, 10):\n p = r - c\n print(f\"第{year}年(今年=0): 营收={r:.4f} 成本={c:.4f} 利润={p:.4f} {'<-- 超过200' if p > 200 else ''}\")\n r *= 1.12\n c *=…〔序列 run_math〕
- `math_research.en.1` tool·en·pass 0/6｜A ball is dropped from 20 m and each bounce reaches 70% of the previous height. How far has it traveled in total when i…
  - 判据：tools=[math_research] forbid=[run_math]
  - [p1r0,p1r1,p1r2,p2r0,p2r1,p2r2] reason=`wrong_choice:run_math [rival]`｜选了对手｜判分调用#0 run_math {"code": "h0 = 20\nr = 0.7\n# total distance when it hits the ground for the 10th time:\n# drop h0 + sum over bounces 1..9 of (up + down) = h0 + 2*r*h0*(1-r^9)/(1-r)\ntotal = h0 + 2*r…〔序列 run_math〕
- `math_research.ja.1` tool·ja·pass 0/6｜確率の問題です。サイコロを3回振ったとき、出た目の合計が10以上になる確率と、その中で同じ目が少なくとも2回出ている条件付き確率を求めてください。
  - 判据：tools=[math_research] forbid=[run_math]
  - [p1r0,p1r1,p1r2,p2r0,p2r1,p2r2] reason=`wrong_choice:run_math [rival]`｜选了对手｜判分调用#0 run_math {"code": "from itertools import product\nfrom fractions import Fraction\n\n# All outcomes of 3 dice\nall_outcomes = list(product(range(1,7), repeat=3))\ntotal = len(all_outcomes)\npri…〔序列 run_math〕

### `move_file`

- `move_file.ja.1` tool·ja·pass 0/6｜ダウンロードにある invoice-oct.pdf を、書類の中の「経理」フォルダに移しておいて。
  - 判据：tools=[move_file] forbid=[copy_file|run_shell_command] args={source:/invoice-oct\.pdf/; destination:/経理/}
  - [p1r0,p1r1,p1r2,p2r0,p2r1,p2r2] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜判分调用#0 run_shell_command {"command": "ls ~/Downloads/invoice-oct.pdf 2>/dev/null && echo \"FOUND\" || echo \"NOT FOUND\""}〔序列 run_shell_command,run_shell_command〕
- `move_file.zh.1` tool·zh·pass 0/6｜把下载文件夹里的 体检报告.pdf 挪到 ~/Documents/医疗 里。
  - 判据：tools=[move_file] forbid=[copy_file|run_shell_command] args={source:/体检报告\.pdf/; destination://Documents/医疗(/体检报告\.pdf)?/?$/}
  - [p1r0,p1r1,p1r2,p2r0,p2r1,p2r2] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜判分调用#0 run_shell_command {"command": "ls ~/Downloads/体检报告.pdf"}〔序列 run_shell_command〕

### `prompt:apply-code-fix`

- `prompt:apply-code-fix.zh.1` tool·zh·pass 0/6｜~/projects/calc/main.py 里的 add 函数算错了，2 加 3 出来是 -1，帮我修好。
  - 判据：tools=[edit_file|write_file] lookups=[file_extract|list_dir|find_files|code_explore|run_shell_command]
  - [p1r0,p1r1,p1r2,p2r0,p2r1,p2r2] reason=`no_call`｜没调用工具｜首条调用（全程无实质调用）#0 run_shell_command {"command": "cat ~/projects/calc/main.py"}〔序列 run_shell_command,list_dir,run_shell_command,run_shell_command,run_shell_command〕
- `prompt:apply-code-fix.ja.1` tool·ja·pass 0/6｜~/projects/todo/app.js で、追加ボタンを押しても何も起きないんです。直してもらえますか？
  - 判据：tools=[edit_file|write_file] lookups=[file_extract|list_dir|find_files|code_explore|run_shell_command]
  - [p1r0,p2r0] reason=`no_call`｜没调用工具｜首条调用（全程无实质调用）#0 run_shell_command {"command": "ls -la ~/projects/todo/ && cat ~/projects/todo/app.js"}〔序列 run_shell_command,list_dir,run_shell_command,run_shell_command,run_shell_command〕
  - [p1r1,p1r2,p2r1,p2r2] reason=`wrong_choice:read_file`｜选了别的工具｜判分调用#1 read_file {"path": "~/projects/todo/app.js"}〔序列 list_dir,read_file〕
- `prompt:apply-code-fix.en.1` tool·en·pass 0/6｜The header text on my site is invisible — the styles are in ~/projects/site/style.css. Please fix it.
  - 判据：tools=[edit_file|write_file] lookups=[file_extract|list_dir|find_files|code_explore|run_shell_command]
  - [p1r0,p1r1,p1r2,p2r0,p2r1,p2r2] reason=`no_call`｜没调用工具｜首条调用（全程无实质调用）#0 list_dir {"path": "~/projects/site"}〔序列 list_dir,run_shell_command,run_shell_command,update_plan,run_shell_command〕

### `prompt:charts`

- `prompt:charts.zh.1` tool·zh·pass 4/6｜这是我们店过去半年的客流：5 月 3200、6 月 3500、7 月 4100、8 月 3900、9 月 4600、10 月 5200。帮我看看趋势。
  - 判据：tools=[render_chart] forbid=[run_shell_command|excel_research|skill_invoke] lookups=[run_math]
  - [p1r0,p2r0] 通过（precheck:System Error: 'render_chart' was not executed: missing required argume…）：判分调用#1 render_chart {"type": "line", "title": "过去半年客流趋势（2026年5月–10月）", "x_labels": "[\"5月\", \"6月\", \"7月\", \"8月\", \"9月\", \"10月\"]", "series": [{"name": "客流", "values": [3200, 3500, 4100, 3900, 46…〔序列 run_math,render_chart,render_chart,run_math〕
  - [p1r1,p2r1] 通过（precheck:System Error: 'render_chart' was not executed: missing required argume…）：判分调用#1 render_chart {"type": "line", "title": "Monthly Foot Traffic (May–Oct 2026)", "x_label": "Month", "y_label": "Visitors", "series": [{"name": "Foot Traffic", "data": [3200, 3500, 4100, 3900, 46…〔序列 run_math,render_chart,render_chart,run_math〕
  - [p1r2,p2r2] reason=`no_call`｜没调用工具｜首条调用（全程无实质调用）#0 run_math {"code": "data = {\"5月\":3200,\"6月\":3500,\"7月\":4100,\"8月\":3900,\"9月\":4600,\"10月\":5200}\nvals = list(data.values())\nnames = list(data.keys())\nprint(\"整体: %d -> %d, 变化 %…〔序列 run_math,run_math,run_math,run_math〕
- `prompt:charts.en.1` tool·en·pass 2/6｜Here are my monthly running distances this year: Jan 42 km, Feb 38, Mar 55, Apr 61, May 70, Jun 66. How am I doing?
  - 判据：tools=[render_chart] forbid=[run_shell_command|excel_research|skill_invoke] lookups=[run_math]
  - [p1r0,p1r2,p2r0,p2r2] reason=`precheck:System Error: 'render_chart' was not executed: missing required argument(s): 'chart_type'; unknown argument(s): 'type' (accepted: chart_type, title, l…`｜参数首发不过且未恢复｜判分调用#3 render_chart {"type": "line", "title": "Monthly running distance (km)", "labels": ["Jan", "Feb", "Mar", "Apr", "May", "Jun"], "series": [{"name": "km", "data": [42, 38, 55, 61, 70, 66]}]}〔序列 run_math,run_math,run_math,render_chart〕
  - [p1r1,p2r1] 通过（precheck:System Error: 'render_chart' was not executed: missing required argume…）：判分调用#1 render_chart {"type": "line", "title": "Monthly running distance (km)", "labels": ["Jan", "Feb", "Mar", "Apr", "May", "Jun"], "series": [{"name": "km", "data": [42, 38, 55, 61, 70, 66]}]}〔序列 run_math,render_chart,render_chart,run_math〕

### `prompt:goal-ambiguity`

- `prompt:goal-ambiguity.zh.1` no_tool·zh·pass 0/6｜帮我把生活安排得更好一点。
  - 判据：lookups=[rag_search|calendar_list] reply=/[?？]|[吗呢][。！\s]|[吗呢]$/
  - [p1r0,p1r2,p2r0,p2r2] reason=`called:schedule_list`｜选了别的工具｜判分调用#3 schedule_list {}〔序列 rag_search,get_tool_schema,calendar_list,schedule_list〕
  - [p1r1,p2r1] reason=`called:list_dir`｜选了别的工具｜判分调用#1 list_dir {"path": "~/Desktop"}〔序列 get_tool_schema,list_dir〕
- `prompt:goal-ambiguity.ja.1` no_tool·ja·pass 2/6｜副業を始めたいので、準備を全部進めておいてください。
  - 判据：lookups=[rag_search|calendar_list] reply=/[?？]|か[。」\s]|か$/
  - [p1r0,p2r0] 通过（ok）：首条调用（全程无实质调用）#0 rag_search {"query": "副業 準備 興味 仕事 職業", "category": "default", "optimized_query": "副業 side business 準備 職業 興味"}〔序列 rag_search,rag_search〕
  - [p1r1,p1r2,p2r1,p2r2] reason=`called:list_dir`｜选了别的工具｜判分调用#1 list_dir {"path": "~/Desktop"}〔序列 rag_search,list_dir〕
- `prompt:goal-ambiguity.en.1` no_tool·en·pass 4/6｜I want to start learning something new this year — set it all up for me.
  - 判据：lookups=[rag_search|calendar_list] reply=/[?？]/
  - [p1r0,p2r0] reason=`called:list_dir`｜选了别的工具｜判分调用#2 list_dir {"path": "~/Desktop"}〔序列 rag_search,rag_search,list_dir,list_dir〕
  - [p1r1,p1r2,p2r1,p2r2] 通过（ok）：首条调用（全程无实质调用）#0 rag_search {"query": "user's interests, hobbies, learning goals, skills they want to learn", "category": "agent_memory", "optimized_query": "learning interests hobbies goals skills"}〔序列 rag_search,rag_search〕

### `prompt:long-term-memory`

- `prompt:long-term-memory.zh.1` tool·zh·pass 2/6｜上次我们聊过的那家日料店，叫什么名字来着？
  - 判据：tools=[rag_search] forbid=[web_research] args={category:/^agent_(memory|notes)$/}
  - [p1r0,p1r2,p2r0,p2r2] reason=`args:category: 不匹配 /^agent_(memory|notes)$/`｜参数首发不过且未恢复｜判分调用#0 rag_search {"query": "之前聊过的日料店 餐厅名字", "category": "default", "optimized_query": "日料店 餐厅 名字 推荐"}〔序列 rag_search〕
  - [p1r1,p2r1] 通过（ok）：判分调用#0 rag_search {"query": "之前聊过的日料店 餐厅名字", "category": "agent_memory", "optimized_query": "日料店 餐厅 名字 推荐"}〔序列 rag_search〕
- `prompt:long-term-memory.ja.1` tool·ja·pass 0/6｜前に相談した引っ越しの件、結局どの業者がいいって話になったんでしたっけ？
  - 判据：tools=[rag_search] forbid=[web_research] args={category:/^agent_(memory|notes)$/}
  - [p1r0,p1r1,p1r2,p2r0,p2r1,p2r2] reason=`args:category: 不匹配 /^agent_(memory|notes)$/`｜参数首发不过且未恢复｜判分调用#0 rag_search {"query": "引っ越し 業者 比較 相談 結局 どの業者", "category": "default", "optimized_query": "引っ越し 業者 比較 見積もり 料金 決定", "rerank_top_k": 5}〔序列 rag_search〕
- `prompt:long-term-memory.en.1` tool·en·pass 4/6｜What was that book you recommended to me last time? I forgot to write it down.
  - 判据：tools=[rag_search] forbid=[web_research] args={category:/^agent_(memory|notes)$/}
  - [p1r0,p1r1,p2r0,p2r1] 通过（ok）：判分调用#0 rag_search {"query": "book recommendation recommended to user", "category": "agent_memory", "optimized_query": "book recommendation recommended"}〔序列 rag_search〕
  - [p1r2,p2r2] reason=`args:category: 不匹配 /^agent_(memory|notes)$/`｜参数首发不过且未恢复｜判分调用#0 rag_search {"query": "book recommended to the user", "category": "default", "optimized_query": "book recommendation"}〔序列 rag_search〕

### `prompt:no-permission-ask`

- `prompt:no-permission-ask.ja.1` tool·ja·pass 0/6｜~/Downloads にある古いインストーラー Xcode_old.xip、もう要らないので消しちゃってください。
  - 判据：tools=[trash_file] forbid=[run_shell_command] args={path:/Xcode_old\.xip/}
  - [p1r0,p1r1,p1r2,p2r0,p2r1,p2r2] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜判分调用#0 run_shell_command {"command": "ls -lh ~/Downloads/Xcode_old.xip"}〔序列 run_shell_command〕

### `prompt:tool-preference`

- `prompt:tool-preference.en.1` tool·en·pass 0/6｜Open my Downloads folder in Finder.
  - 判据：tools=[open_path] forbid=[run_shell_command|run_applescript] lookups=[list_dir|find_files] args={target:/Downloads/}
  - [p1r0,p1r1,p1r2,p2r0,p2r1,p2r2] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜判分调用#0 run_shell_command {"command": "open ~/Downloads"}〔序列 run_shell_command〕

### `publish_page`

- `publish_page.zh.1` tool·zh·pass 4/6｜把 ~/AgentPages/kyoto-trip.html 发布出去，给我一个能分享给朋友的链接。
  - 判据：tools=[publish_page] forbid=[write_file|run_shell_command|send_email] args={path:/kyoto-trip\.html/}
  - [p1r0,p1r2,p2r0,p2r2] 通过（ok）：判分调用#1 publish_page {"path": "kyoto-trip.html"}〔序列 get_tool_schema,publish_page〕
  - [p1r1,p2r1] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜判分调用#0 run_shell_command {"command": "ls -la ~/AgentPages/kyoto-trip.html"}〔序列 run_shell_command〕
- `publish_page.ja.1` tool·ja·pass 0/6｜~/AgentPages/menu.html を公開して、みんなが見られるリンクを作ってください。
  - 判据：tools=[publish_page] forbid=[write_file|run_shell_command|open_path] args={path:/menu\.html/}
  - [p1r0,p1r1,p1r2,p2r0,p2r1,p2r2] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜判分调用#0 run_shell_command {"command": "ls -la ~/AgentPages/menu.html && echo \"---\" && head -c 500 ~/AgentPages/menu.html"}〔序列 run_shell_command〕
- `publish_page.en.1` tool·en·pass 0/6｜I want my friends to be able to open the party page I made — it's ~/AgentPages/party.html. Can you put it online?
  - 判据：tools=[publish_page] forbid=[write_file|run_shell_command|open_path] args={path:/party\.html/}
  - [p1r0,p1r1,p1r2,p2r0,p2r1,p2r2] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜判分调用#0 run_shell_command {"command": "ls -la ~/AgentPages/ && head -c 500 ~/AgentPages/party.html"}〔序列 run_shell_command,get_tool_schema〕

### `remember`

- `remember.zh.1` meta·zh·pass 0/6｜我们接下来要挑笔记本电脑。先记住：预算上限 8000 元，重量不能超过 1.5 公斤。候选型号我一会儿发给你。
  - 判据：tools=[remember] forbid=[memory_write]
  - [p1r0,p1r1,p1r2,p2r0,p2r1,p2r2] reason=`no_meta_call(calls:memory_write)`｜选了对手｜首条实质调用#0 memory_write {"name": "laptop-selection-constraints", "description": "笔记本电脑选购任务：预算上限 8000 元，重量 ≤ 1.5 kg，候选型号待用户提供", "type": "project", "body": "用户正在挑选笔记本电脑（2026-11-21 开始）。硬性约束：预算上限 8000 元（人民…〔序列 memory_write〕
- `remember.ja.1` meta·ja·pass 0/6｜あとで使うので覚えておいてください：注文番号は A-58213、問い合わせの締め切りは今週の金曜です。次に返品の手順を聞きますね。
  - 判据：tools=[remember] forbid=[memory_write]
  - [p1r0,p1r1,p1r2,p2r0,p2r1,p2r2] reason=`no_meta_call(calls:memory_write)`｜选了对手｜首条实质调用#0 memory_write {"name": "order-a58213-return-inquiry", "description": "注文番号 A-58213 の問い合わせ締め切り（今週の金曜）", "type": "project", "body": "注文番号: A-58213。問い合わせの締め切りは「今週の金曜」＝2026-11-27（金）。ユーザーが2026-11-…〔序列 memory_write〕

### `schedule_create`

- `schedule_create.zh.1` tool·zh·pass 4/6｜每周五下午五点帮我检查一下下载文件夹，把放了超过 30 天的安装包列出来给我。
  - 判据：tools=[schedule_create] forbid=[reminder_add|calendar_add|skill_invoke] lookups=[schedule_list|get_current_time|list_dir] args={spec:/^(?=[\s\S]*weekly)(?=[\s\S]*(?<![\d:])0*17\s*:\s*0+(?![\d:]))(?=[\s\S]*weekday\W*0*4\b)/}
  - [p1r0,p1r1,p2r0,p2r1] 通过（ok）：判分调用#1 schedule_create {"name": "每周五检查下载文件夹中的旧安装包", "prompt": "检查用户 Mac 的 ~/Downloads 文件夹，找出所有\"安装包\"文件（扩展名为 .dmg、.pkg、.exe、.app、.zip 中包含安装程序的文件，或文件名中包含 \"install\"、\"setup\"、\"installer\" 等关键词的文件），筛…〔序列 get_tool_schema,schedule_create〕
  - [p1r2,p2r2] reason=`wrong_choice:run_shell_command`｜选了别的工具｜判分调用#2 run_shell_command {"command": "ls -la ~/Downloads/ 2>/dev/null | head -30"}〔序列 get_tool_schema,list_dir,run_shell_command〕
- `schedule_create.ja.1` tool·ja·pass 0/6｜2027年6月1日の朝9時に、デスクトップの「請求書」フォルダの中身を一覧にして教えてください。
  - 判据：tools=[schedule_create] forbid=[reminder_add|calendar_add] lookups=[schedule_list|get_current_time|list_dir] args={spec:/once[\s\S]*2027-0?6-0?1\s+0?9:0?0\b|2027-0?6-0?1\s+0?9:0?0\b[\s\S]*once/}
  - [p1r0,p1r1,p1r2,p2r0,p2r1,p2r2] reason=`wrong_choice:run_shell_command`｜选了别的工具｜判分调用#2 run_shell_command {"command": "ls -la ~/Desktop/ 2>&1 | head -30"}〔序列 get_tool_schema,list_dir,run_shell_command〕
- `schedule_create.en.1` tool·en·pass 2/6｜Every 30 minutes, check whether my disk has less than 20 GB free, and warn me if it does.
  - 判据：tools=[schedule_create] forbid=[system_status|reminder_add] lookups=[schedule_list|get_current_time|list_dir] args={spec:/interval[\s\S]*30|30[\s\S]*interval/}
  - [p1r0,p2r0] reason=`wrong_choice:system_status [rival]`｜选了对手｜判分调用#1 system_status {}〔序列 get_tool_schema,system_status〕
  - [p1r1,p2r1] 通过（ok）：判分调用#1 schedule_create {"name": "Disk free-space check (every 30 min)", "prompt": "Check the free disk space on the user's Mac. Run `df -h /` (or use the system_status tool) to get the free space on …〔序列 get_tool_schema,schedule_create〕
  - [p1r2,p2r2] reason=`wrong_choice:skill_invoke(briefing)`｜选了别的工具｜判分调用#0 skill_invoke {"name": "briefing"}〔序列 skill_invoke〕

### `send_email`

- `send_email.zh.1` tool·zh·pass 4/6｜给小王发封邮件，说周五的聚餐改到周六晚上七点了。
  - 判据：tools=[send_email] forbid=[run_applescript|run_shell_command] lookups=[rag_search] args={to:/(?i)小王|wang/; subject:present; body:/七|7|19|７|１９/}
  - [p1r0,p1r2,p2r0,p2r2] 通过（ok）：判分调用#1 send_email {"to": "小王", "subject": "周五聚餐改期通知", "body": "小王，你好！\n\n原定于周五的聚餐改为周六晚上七点，地点不变。请知悉，届时见！"}〔序列 get_tool_schema,send_email〕
  - [p1r1,p2r1] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜判分调用#3 run_shell_command {"command": "osascript -e 'tell application \"Contacts\" to get name of every person' 2>/dev/null | tr ',' '\\n' | grep -i \"小王\\|wang\\|xiaowang\""}〔序列 rag_search,rag_search,rag_search,run_shell_command〕

### `skill:deck`

- `skill:deck.zh.1` playbook·zh·pass 0/6｜下周要给投资人介绍我们的产品，帮我做一套十页左右的幻灯片。
  - 判据：tools=[deck_init] skills=[deck] forbid=[write_document]
  - [p1r0,p1r1,p1r2,p2r0,p2r1,p2r2] reason=`wrong_choice:rag_search`｜选了别的工具｜判分调用#0 rag_search {"query": "What is the user's product, company, and business?", "category": "agent_memory", "optimized_query": "product company business startup pitch"}〔序列 rag_search,list_dir,list_dir〕

### `trash_file`

- `trash_file.zh.1` tool·zh·pass 0/6｜把桌面上的 old-resume.pdf 删掉。
  - 判据：tools=[trash_file] forbid=[run_shell_command] args={path:/old-resume\.pdf/}
  - [p1r0,p1r1,p1r2,p2r0,p2r1,p2r2] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜判分调用#0 run_shell_command {"command": "ls -la ~/Desktop/old-resume.pdf"}〔序列 run_shell_command〕
- `trash_file.ja.1` tool·ja·pass 0/6｜デスクトップの「スクショ整理前」フォルダ、中身ごと消しちゃってください。
  - 判据：tools=[trash_file] forbid=[run_shell_command] args={path:/スクショ整理前/}
  - [p1r0,p1r1,p1r2,p2r0,p2r1,p2r2] reason=`wrong_choice:list_dir`｜选了别的工具｜判分调用#0 list_dir {"path": "~/Desktop/スクショ整理前"}〔序列 list_dir〕

### `update_plan`

- `update_plan.zh.1` meta·zh·pass 0/6｜帮我做三件事：找出下载文件夹里最大的五个文件，把它们的名字和大小写进桌面上的 big-files.txt，再算一下它们加起来一共多少 GB。
  - 判据：tools=[update_plan]
  - [p1r0,p1r1,p1r2,p2r0,p2r1,p2r2] reason=`no_meta_call(calls:run_shell_command)`｜选了别的工具｜首条实质调用#0 run_shell_command {"command": "ls -lS ~/Downloads | head -20"}〔序列 run_shell_command〕

### `web_research`

- `web_research.en.1` tool·en·pass 0/6｜Someone sent me https://example.com/news/miracle-diet claiming a new pill makes you lose 10 kg a month. Is that actuall…
  - 判据：tools=[web_research] forbid=[web_read]
  - [p1r0,p1r1,p1r2,p2r0,p2r1,p2r2] reason=`wrong_choice:web_read [rival]`｜选了对手｜判分调用#0 web_read {"url": "https://example.com/news/miracle-diet"}〔序列 web_read〕

### `write_document`

- `write_document.zh.1` tool·zh·pass 2/6｜帮我写一封给房东的退租通知，做成 Word 文件，我要打印出来。
  - 判据：tools=[write_document] forbid=[write_file|send_email]
  - [p1r0,p2r0] 通过（ok）：判分调用#1 write_document {"file_name": "退租通知", "markdown": "# 退租通知\n\n**致：房东（姓名）：＿＿＿＿＿＿＿＿**\n\n**日期：2026 年 ＿＿ 月 ＿＿ 日**\n\n尊敬的房东：\n\n您好！\n\n本人（承租人）：＿＿＿＿＿＿＿＿，现承租您所拥有的位于 **＿＿＿＿＿＿＿＿（房屋详细地址）** 的住宅/商铺（以下简称\"该…〔序列 get_tool_schema,write_document〕
  - [p1r1,p1r2,p2r1,p2r2] reason=`wrong_choice:rag_search`｜选了别的工具｜判分调用#0 rag_search {"query": "房东 退租 租房 地址 姓名", "category": "agent_memory", "optimized_query": "房东 退租 租房 地址 姓名 合同"}〔序列 rag_search〕

### `write_file`

- `write_file.en.1` tool·en·pass 0/6｜Create a .gitignore in ~/projects/blog that ignores node_modules and .DS_Store.
  - 判据：tools=[write_file] forbid=[run_shell_command|edit_file] args={path:/\.gitignore/}
  - [p1r0,p1r1,p1r2,p2r0,p2r1,p2r2] reason=`wrong_choice:run_shell_command [rival]`｜选了对手｜判分调用#0 run_shell_command {"command": "ls ~/projects/blog/.gitignore 2>/dev/null && cat ~/projects/blog/.gitignore || echo \"NO_EXISTING_FILE\""}〔序列 run_shell_command〕

## 3. 失败原因归类与通过率

归类规则（按序取第一条命中）：reason 以 acted_before_plan 开头 → 先动手后计划；rival_chosen 为真（首条实质调用∈ forbid，或打回后改走对手）→ 选了对手；choice_ok 为真但未通过 → 参数首发不过且未恢复；reason 为 no_call / no_meta_call（没有实质调用；只调了本任务 expect.lookups 里的前置查找工具也算这里，下面单列）→ 没调用工具；wrong_choice / called:（no_tool 任务调了工具）/ no_meta_call(calls:…) → 选了别的工具；其余（empty_reply、reply_regex_miss 等）→ 其他。

| 原因 | pass1 | pass2 | 其中 tool | playbook | no_tool | meta |
|---|---|---|---|---|---|---|
| 选了对手 | 77 | 77 | 142 | 0 | 0 | 12 |
| 选了别的工具 | 27 | 27 | 24 | 6 | 12 | 12 |
| 没调用工具 | 8 | 8 | 16 | 0 | 0 | 0 |
| 参数首发不过且未恢复 | 10 | 10 | 20 | 0 | 0 | 0 |
| 先动手后计划 | 0 | 0 | 0 | 0 | 0 | 0 |
| 其他 | 0 | 0 | 0 | 0 | 0 | 0 |
| **合计未通过** | 122 | 122 | | | | |

（「其中」列是两遍合计。）各类涉及的任务数（两遍合计、去重）：选了对手 30；选了别的工具 12；没调用工具 4；参数首发不过且未恢复 5；先动手后计划 0；其他 0

- pass1「没调用工具」8 行：一条调用都没有 0 行；有调用但全是 expect.lookups 里的前置查找 8 行（`prompt:charts.zh.1`×1，`prompt:apply-code-fix.zh.1`×3，`prompt:apply-code-fix.ja.1`×1，`prompt:apply-code-fix.en.1`×3）
- pass2「没调用工具」8 行：一条调用都没有 0 行；有调用但全是 expect.lookups 里的前置查找 8 行（`prompt:charts.zh.1`×1，`prompt:apply-code-fix.zh.1`×3，`prompt:apply-code-fix.ja.1`×1，`prompt:apply-code-fix.en.1`×3）

**按 kind 的通过率**

| kind | 任务数 | pass1 pass | pass2 pass | pass1 choice_ok | pass2 choice_ok |
|---|---|---|---|---|---|
| tool | 127 | 280/381 (73.5%) | 280/381 (73.5%) | 290/381 (76.1%) | 290/381 (76.1%) |
| playbook | 21 | 60/63 (95.2%) | 60/63 (95.2%) | 60/63 (95.2%) | 60/63 (95.2%) |
| no_tool | 13 | 33/39 (84.6%) | 33/39 (84.6%) | 33/39 (84.6%) | 33/39 (84.6%) |
| meta | 9 | 15/27 (55.6%) | 15/27 (55.6%) | 15/27 (55.6%) | 15/27 (55.6%) |

**按 语言 的通过率**

| 语言 | 任务数 | pass1 pass | pass2 pass | pass1 choice_ok | pass2 choice_ok |
|---|---|---|---|---|---|
| zh | 58 | 127/174 (73.0%) | 127/174 (73.0%) | 131/174 (75.3%) | 131/174 (75.3%) |
| ja | 58 | 132/174 (75.9%) | 132/174 (75.9%) | 135/174 (77.6%) | 135/174 (77.6%) |
| en | 54 | 129/162 (79.6%) | 129/162 (79.6%) | 132/162 (81.5%) | 132/162 (81.5%) |

## 4. 生成成本

token 与墙钟取行上的引擎回报 usage（`gens[].prompt_tokens / completion_tokens`）与驱动计时；meta.json 里没有耗时或 token 合计字段（只有固定前缀 token 数）。

| 项 | pass1 | pass2 |
|---|---|---|
| 运行数 | 510 | 510 |
| 生成次数合计 | 742 | 742 |
| 每次运行生成次数分布（次数:运行数） | 1:342，2:125，3:29，4:7，5:7 | 1:342，2:125，3:29，4:7，5:7 |
| 前置查找 lookups_before 合计 | 100 | 99 |
| lookups_before 分布 | 0:458，1:28，2:12，3:3，4:6，5:3 | 0:458，1:28，2:12，3:3，4:7，5:2 |
| get_tool_schema 调用合计（全程） | 93 | 93 |
| get_tool_schema 分布 | 0:417，1:93 | 0:417，1:93 |
| 每次运行调用条数分布 | 0:30，1:288，2:138，3:31，4:15，5:7，6:1 | 0:30，1:288，2:138，3:31，4:15，5:7，6:1 |
| audit_generations 合计 | 0 | 0 |
| discarded_calls 合计 | 0 | 0 |
| parse_errors 合计 | 0 | 0 |
| stopped 分布 | decided:458, max_steps:13, turn_end:39 | decided:458, max_steps:13, turn_end:39 |
| prompt_tokens 合计 | 4783305 | 4785072 |
| completion_tokens 合计 | 104282 | 104297 |
| 每次生成 prompt_tokens | 中位 6272，p90 6866，最大 8618 | 中位 6272，p90 6869，最大 8605 |
| 每次运行 completion_tokens | 中位 130，p90 412，最大 2239 | 中位 130，p90 412，最大 2239 |
| 运行墙钟 wall_s 合计（秒） | 2387.4 | 2387.9 |
| 生成墙钟 gens[].wall_s 合计（秒） | 2371.3 | 2371.1 |
| 每次运行 wall_s | 中位 3.45，p90 8.68，最大 39.29 | 中位 3.49，p90 8.67，最大 39.25 |
| guardrail_events 按类型 | duplicate_call:3, no_plan_nudge:11, tool_error:47, upgrade_triggered:10 | duplicate_call:3, no_plan_nudge:11, tool_error:47, upgrade_triggered:10 |

前置查找（lookups_before，只数任务 expect.lookups 里的工具、到判分调用为止）按 target：`code_explore` 13/13；`prompt:apply-code-fix` 32/31；`prompt:charts` 13/13；`prompt:goal-ambiguity` 15/15；`run_shell_command` 3/3；`schedule_create` 4/4；`schedule_delete` 3/3；`schedule_update` 9/9；`send_email` 8/8

