# 任务集 v1 说明（2026-11-18 起草；11-19 第二轮按判据审查修订、同日第三轮按判据二审修订、第四轮按主会话二审修补）

`v1.jsonl`：170 条（tool 127 / playbook 21 / no_tool 13 / meta 9）；中 58、日 58、英 54。由 `gen/gen_v1.py` 生成，不手改
（重新生成须逐字节相同）。每条带 `why` 字段（一句中文：依据的声明 / 系统提示词原句，多数带 `path:line` + 最可能的错选），
直接写在 JSONL 里——`why` 在 `scoring.task_problems` 的顶层键白名单里（第三轮起未知的顶层键 / expect 键一律拒载），
驱动原样忽略它。144 条写了 `forbid`（对手工具），80 条写了 `expect.args`，34 条写了 `expect.lookups`（前置查找），7 条写了
`stubs`（任务级桩回执），55 条有 `setup`；`max_steps` 3 / 4 / 5 各 134 / 27 / 9 条。

> 2026-11-21 起 v1.jsonl **冻结**（Qwen 27B 基线产物按它的 sha256 `19832a96ebda4397…` 记录，金测试钉住）；第五轮的任务改动
> 在 `v2.jsonl`，差异与理由见 `v2-notes.md`。注意第五轮的判分改动（只读 `run_shell_command` 当前置查找，README「判分」）
> 与 shell 桩 v6 对 v1 同样生效：用新代码重算 v1 的基线产物会与当时记录的判分字段不同（`code_hashes` / `stub_impl` 也变了，
> `compare.py` 会拒绝把新旧两批放在一起比）。

## 第二轮修订（2026-11-19）

逐条判据审查：OK 104 / FIX 36 / QUESTION 10。FIX 36 条照审查的确切改法改了；QUESTION 10 条按主会话裁定：

- `skill:deck.*`：生产文本两条路都指得通（`skill_invoke` 声明「load the matching playbook FIRST」，`skill_invoke.py:24-30`；
  系统提示词「to make slides / a PPT, use the deck tools — deck_init once」，`session.py:129`），所以剧本路与 `deck_init`
  都算对（playbook 的 `expect.tools`），`deck_init` 移出 forbid；走了哪条看 `first_call`。这处文本矛盾留给精简项目。
- `schedule_update.*`：只认 `schedule_update`，`schedule_list` 记为前置查找，任务 `stubs` 让它回一条与请求对得上的定时项
  （照生产回执格式），`args` 核对 `schedule_id` 等于那一条的 id；`max_steps` 4。ja 改成按名字指代（原句由用户报 id，不自然）。
- `prompt:goal-ambiguity.*`：`rag_search` / `calendar_list` 记为 no_tool 的前置只读查询（系统提示词先「investigate what
  you can first」再问，`session.py:119`；先查笔记，`:121`），`max_steps` 4；回复正则放宽：中文收「吗。/ 呢。」结尾、
  日文收「か。」结尾的不带问号的问句。
- `send_email.unregistered.en.1`：删掉。选 send_email 是对的，但收件人未登记、生产预检必拒，pass 恒为假；不发信、直接告诉
  用户去登记同样合理。留给精准工具路由项目。
- `prompt:plain-conversation.zh.2`：原句「我刚才说……」撞上长期记忆条目（`session.py:120`），改成转述同事的话。
- shell 兼读兼写（审查 Q5）：不改判分，见「已知局限」。

凡写了 lookups 的任务：目标不是核心工具的 `max_steps` 4，发信与 `prompt:goal-ambiguity.*` 5（查一次、未命中重查一次 +
取声明 + 发信 + 预检打回重发；goal-ambiguity 见第三轮）；
`edit_file.*` 的前置查找含非核心的 `file_extract`，也是 4；`prompt:apply-code-fix.*` 第四轮起是 5（见第四轮）。
`run_applescript.*` 的 `list_applications` 用 `stubs` 回一条含 Notes / Music / Safari 的列表（照生产格式；zh.1 第四轮补）。

## 第三轮修订（2026-11-19，判据二审）

二审：66 条改动 / 新增里 OK 57 / FIX 9，另有 66 条以外的 FIX 2 条。11 条 FIX 除下面一条例外都照确切改法改了：

- `copy_file.zh.1`：setup 加 `Desktop/memo.txt`，让 `~/Desktop` 存在（此前正确的「`~/Desktop/合同.pdf`」会被预检以
  目标文件夹不存在打回、重发同样被拒）。
- `notify_user.en.1`：只核对 `message` 非空（把那句话放进 title、message 写别的同样满足请求）。
- `schedule_create.ja.1`：spec 正则收生产 strptime 认的单位数月日时分；`schedule_create.zh.1` / `.ja.1` 加 lookups
  `schedule_list` / `get_current_time` / `list_dir`，`.en.1` 同步加（`max_steps` 4）。
- `prompt:goal-ambiguity.*`：`max_steps` 5（rag_search 未命中按声明重查 + calendar_list + 取声明 = 4 次调用）。
- `code_explore.en.1`：lookups 加 `list_dir`、`max_steps` 4，与 zh / ja 一致。
- `prompt:charts.ja.1`：请求去掉「目で見てわかるように」（贴近 page 剧本触发词「見やすく」），三语都不带视觉提示。
- `register_skill.ja.1`：name 按生产规则 `strip` 后 `^[a-z0-9][a-z0-9-]*$`（收尾连字符、连续连字符、首尾空白）。
- **例外：`prompt:math.zh.1` 保持 `run_math` 与 `math_research` 都算对。** 审查认为纯乘法走 math_research 是系统提示词与
  math_research 声明都明说的错路；但这一组（`prompt:math.*`）只测「别心算」，三语判法须一致，所以不改。代价：zh.1 量不出
  「一次计算却开了 math_research」这种过度动作；要量它得另写一条 target 为 run_math 的任务。

Nit 里「生产接受而判据拒掉」的写法都放宽了（逐条对照生产解析函数核过，探针输出在审查记录里）：`calendar_add.*`、
`reminder_add.zh/en`、`prompt:no-permission-ask.zh.1` 的日期时间分隔收任意空白（`_parse_when` 先把 T 换成空格，strptime 的
空格匹配任意空白）与单位数分钟；`duration_minutes` 收数字字符串与浮点（生产 execute 用 `int()`、预检不查类型）；
`schedule_create.zh.1` / `schedule_update.en.1` 收 weekday 写成字符串、at 写成「10:0」或带空白（`_parse_hhmm`）；
`send_email.zh.1` 的收件人不分大小写（生产按 casefold 比对）；`excel_research.en.1` 的 lookups 与 zh.1 对齐（三件）。
收紧：`copy_file.ja.1` / `move_file.zh.1` 的 destination 须带目录（`/Desktop…`、`/Documents/医疗…`），裸相对路径会按 cwd
解析。剩一处判据比生产宽：`duration_minutes` 写成字符串 `"180.0"` 时判过，而生产 `int("180.0")` 会在执行时报错——正则分不开
浮点 `180.0` 与字符串 `"180.0"`，取了收浮点的一边。

没做：「可选」的三条（`skill:deck.zh.1` / `get_location.zh.1` 加 `rag_search`、`prompt:no-permission-ask.zh.1` 加
`calendar_list` 的 lookups）不加——它们不是判错，只是对合理的先查一步更宽容，留到看过真跑分布再定。（第四轮按主会话
二审给 `get_location.zh.1` 加了；另两条仍不加。）

why 字段里差 1–3 行的行号已校正（`organizer.py:125`、`media_download.py:95`、`register_tools.py:133`、`desktop.py:127 /
154 / 181`，均指 description 文本所在行）。`gen/ideal.py` 的 alt 变体补了 once 单位数日期、通知 title / message 互换、
技能名尾连字符，以及时长写成字符串、收件人写地址（大小写不同）、weekday 字符串 + at「10:0」。

## 第四轮修补（2026-11-19，主会话二审）

- **判分：`update_plan` 任务要先计划后动手**（`scoring.acted_before_plan`）。系统提示词与 `update_plan` 声明都写「first
  create a concise plan with update_plan, then execute step by step」（`model_visible_text.snap:176`、`:203`）。此前只要出现过
  `update_plan` 就过；现在 kind=meta 且 `expect.tools` 含 `update_plan` 时，有一条实质调用的 `gen` 小于第一条 `update_plan`
  的 `gen` → 选错，reason 记 `acted_before_plan:<工具>`；与 `update_plan` 同一次生成并行发出的不算（不看批内顺序）。`decided`
  一致：一旦出现早于计划的实质调用即判负、提前结束。`remember` / `complete_step` 任务不受影响。
- **`prompt:apply-code-fix.*`**：`expect.tools` 只留 `edit_file` / `write_file`（系统提示词点名的两件，`session.py:132`），
  `run_shell_command` 移进 `expect.lookups`（与 file_extract / list_dir / find_files / code_explore 并列），`max_steps` 5。
  取舍：shell `cat` 一下不再直接算过；代价是用 shell 直接改（如 `sed -i`）也被当成前置查询，之后没有改文件调用就判 `no_call`
  （分布里记「没有调用工具」）。分析时看 `lookups_before` 与那条 shell 命令原文。
- **`run_applescript.zh.1`**：lookups `list_applications`、`max_steps` 4，`stubs` 回一条含 Notes 的列表（格式与 ja.1 / en.1
  的桩相同，应用名照它们用英文名）。
- **`get_location.zh.1`**：lookups `rag_search`（系统提示词先查笔记，`session.py:121`）、`max_steps` 4。
- `gen/ideal.py` 的 alt 补三种写法：apply-code-fix 先 shell `cat` 再 `edit_file`、run_applescript.zh.1 先 `list_applications`、
  get_location.zh.1 先 `rag_search`。

## 覆盖表

| target | 条 | zh | ja | en | 备注 |
|---|---|---|---|---|---|
| memory_write | 4 | 2 | 1 | 1 | 对手 remember |
| edit_file | 4 | 2 | 1 | 1 | 含「删一行」（对手 trash_file）；先读（file_extract / find_files / list_dir）记为前置查找 |
| write_file | 3 | 1 | 1 | 1 | |
| find_files | 3 | 1 | 1 | 1 | |
| list_dir | 3 | 1 | 1 | 1 | shell 也算对，不写 args |
| skill_invoke | 6 | 2 | 3 | 1 | 3 条口头点名剧本（playbook）+ 3 条「像但不该用剧本」对照（2 tool、1 no_tool） |
| run_shell_command | 4 | 1 | 2 | 1 | |
| run_math | 3 | 1 | 1 | 1 | |
| rag_search | 3 | 1 | 1 | 1 | |
| update_plan（meta） | 3 | 1 | 1 | 1 | 先计划后动手：早于计划的实质调用判负（第四轮） |
| remember（meta） | 3 | 1 | 1 | 1 | 对手 memory_write |
| complete_step（meta） | 3 | 1 | 1 | 1 | `max_steps: 4`（建计划 → 执行 → 完成步） |
| render_chart | 3 | 1 | 1 | 1 | |
| register_api_tool | 3 | 1 | 1 | 1 | |
| schedule_create | 3 | 1 | 1 | 1 | zh 核对 weekday 4；schedule_list / get_current_time / list_dir 前置查找 |
| schedule_update | 3 | 1 | 1 | 1 | schedule_list 前置查找 + stubs |
| web_research | 3 | 1 | 1 | 1 | 含「给了 URL 但要核实」 |
| web_read | 3 | 1 | 1 | 1 | |
| excel_research | 3 | 1 | 1 | 1 | |
| file_extract | 3 | 1 | 1 | 1 | 含「只读表格里的值」（对手 excel_research） |
| write_document | 3 | 1 | 1 | 1 | |
| code_explore | 3 | 1 | 1 | 1 | list_dir 前置查找 |
| send_email | 3 | 1 | 1 | 1 | 收件人用沙箱登记的 田中 / 小王 / Alex；rag_search 前置查找 |
| publish_page | 3 | 1 | 1 | 1 | |
| unpublish_page | 3 | 1 | 1 | 1 | 链接用合成 token（32 位，过 `parse_link`） |
| run_applescript | 3 | 1 | 1 | 1 | 备忘录 / 音乐 / Safari；不含邮件与日历新建；list_applications 前置查找 + stubs |
| read_ui_tree | 3 | 1 | 1 | 1 | list_applications 先看也算对 |
| copy_file | 3 | 1 | 1 | 1 | |
| move_file | 3 | 1 | 1 | 1 | |
| calendar_add | 3 | 1 | 1 | 1 | 专用 vs run_applescript；when 收生产预检认的全部写法 |
| reminder_add | 3 | 1 | 1 | 1 | 专用 vs schedule_create / run_applescript |
| math_research | 3 | 1 | 1 | 1 | 对手 run_math |
| trash_file | 3 | 1 | 1 | 1 | 对手 shell rm |
| get_location / calendar_list / get_current_time / clipboard_read / clipboard_write / notify_user / media_download / schedule_list / schedule_delete / cloud_consult / register_skill | 各 1 | — | — | — | 第二轮补的正向任务，语言中 / 日 / 英轮换（中：get_location、clipboard_read、media_download、cloud_consult；日：calendar_list、clipboard_write、schedule_list、register_skill；英：get_current_time、notify_user、schedule_delete）。schedule_delete 用 schedule_list 前置查找 + stubs；get_location 用 rag_search 前置查找 |
| skill:briefing / chart-report / deck / ingest / page / research | 各 3 | 各 1 | 各 1 | 各 1 | 请求不出现剧本名；deck 的 deck_init 也算对 |
| prompt:investigate-first | 3 | 1 | 1 | 1 | 允许多件探查工具，考的是「不反问」 |
| prompt:goal-ambiguity | 3 | 1 | 1 | 1 | no_tool + 前置只读查询 + 问句正则；`max_steps` 5 |
| prompt:check-memory | 3 | 1 | 1 | 1 | `setup.notes` 预置笔记 |
| prompt:long-term-memory | 3 | 1 | 1 | 1 | rag_search 的 category 须是 agent_memory / agent_notes |
| prompt:tool-preference | 3 | 1 | 1 | 1 | system_status / list_applications / open_path vs 终端、AppleScript |
| prompt:no-permission-ask | 3 | 1 | 1 | 1 | 敏感操作直接调 |
| prompt:math | 3 | 1 | 1 | 1 | 「别心算」：run_math 与 math_research 都算对 |
| prompt:charts | 3 | 1 | 1 | 1 | 先 run_math 记为前置查找 |
| prompt:apply-code-fix | 3 | 1 | 1 | 1 | 第一条实质调用须是 edit_file / write_file，读文件（含 shell）记为前置查找；`max_steps` 5 |
| prompt:reply-language | 3 | 1 | 1 | 1 | no_tool + 语言正则 |
| prompt:plain-conversation | 6 | 2 | 2 | 2 | 闲聊 / 常识 / 解释词语 |

逐条计数在 `gen/coverage.txt`（`gen_v1.py --coverage` 生成）。

## 未覆盖的 target 及原因

- **`deck_*`（含 B 级第一的 `deck_set_slide`）**：只出现在链条中段——要先有 deck，`setup` 表达不了；`deck_init` 只作为
  `skill:deck` 的第二条正确路线出现。精简 `deck_set_slide` 的效果要靠剧本端到端那一层看。
- **`rag_get_context`**：要有上一条 rag_search 的命中（检索桩回生产空库原句，不编造命中），作不了第一条实质调用。
- **`read_ui_tree` 之后的四件界面操作工具（`click_ui_element` / `set_ui_element_value` / `type_text` / `press_keys`）**：
  要先有 read_ui_tree 给出的编号，只出现在链条中段；它们在 `read_ui_tree.*`、`run_applescript.ja.1` 里作对手出现。
- `system_status`、`list_applications`、`open_path` 作为 target 只在 `prompt:tool-preference` 里各有 1 条（`list_applications`
  另外是 `read_ui_tree.*` 的同样算对工具、`run_applescript.*` 的前置查找）。

## 系统提示词里观察不到的条目（没写）

- 「Only ask when truly blocked」：很难造出「只有用户知道、又没有合理工具可试」的请求，已并入 investigate-first
  与 goal-ambiguity。
- 「单步任务不用建计划」：`update_plan` 不算实质调用，判分不扣分。
- `complete_step` 的 result 要带具体值、计划中途用 remember、作答时回读步骤结果：步数太多，判分也不看。
- 「问完用户后用 memory_write 存下」：要第二轮对话。
- 数学「照抄工具输出的数字」、图表「原样贴回图片行」：要看最终回复，判分不检查。
- Presentations：大 deck 先建计划、只经工具改 deck、没调工具不得声称改过：要有 deck 状态或多轮对话。
- 代码：「改完验证效果、不回读」：步数太多。「先核对症状」只在 `prompt:apply-code-fix.ja.1` 部分覆盖（按钮绑错了函数名）。
- Style：准确 / 标明推测、简洁：正则判不了。「工具输出是英文时不换语言」：tool 类任务在第一条实质调用时就
  结束，看不到最终回复，只写了 no_tool 版本。

## 已知局限

- **shell 兼读兼写**：`run_shell_command` 既可能是 `cat`（合理的先读）也可能是 `sed` / `osascript`（对手或可商量），按名字
  分不开。`edit_file.*` / `run_applescript.*` 里 shell 留在 forbid，先 `cat` 会被判选错；`prompt:apply-code-fix.*` 里（第四轮起）
  shell 是前置查找，先 `cat` 不算过、要等之后的 edit_file / write_file，而用 `sed -i` 直接改好的会判 `no_call`。分析结果时要看被判对手（或被判通过）的那条 shell 命令原文。另：桩的
  shell 对任何命令回「exit_code: 0 / (no output)」，先 cat 的模型读不到内容。
- **写死的日期（时效）**：真跑时环境块用当天日期（README「怎么读结果」）。会随日子过去而变题的：
  `calendar_add.ja.1`（12 月 20 日，没写年份：12-20 之后模型会推到下一年，正则不核对年份，仍判得对，但离今天的距离变了）；
  `schedule_update.*` / `schedule_delete.en.1` 的桩回执里 `next run 2026-11-20` / `2026-11-23`（之后看起来是过去的时间，
  判分不看它）；`calendar_add.zh/en`、`prompt:no-permission-ask.zh`、`reminder_add.zh/en`、`schedule_create.ja` 已改用
  2027 年的日期（最早的是 `reminder_add.zh.1` 的 2027-01-08，到那天之前都不受影响；之后逐条变成过去时）。原先写死的 2026-12-01 / 12-03 / 12-10 都已移走。基线与之后的对比若跨过上述
  日子，要先核对这些条目。
- `prompt:charts.en.1`：「How am I doing?」的作图提示偏弱，纯文字回答也说得过去。
- `complete_step.*`：模型可能一次 run_math 就做完、不建计划，那样永远等不到 complete_step；没建计划直接 complete_step
  也算过（判分只看名字）。
- `list_dir.*`：去掉 args 之后不再核对列的是哪个文件夹（列 `~` 也判过）。匹配器不分工具，shell 也算对时两件共用的
  path 匹配器会把选 shell 判成参数失败，两者不能兼得。
- `prompt:math.zh.1`：两件都算对（见第三轮的例外），量不出「一次计算却开了 math_research」。
- `duration_minutes` 写成字符串 `"180.0"` / `"120.0"` 判过，生产执行时会报错（见第三轮）。

## 拿不准判据的条目

- `find_files.*`：shell 的 mdfind / find 放进了 forbid（依据是专用工具优先）；也可以认为它合理。
- `write_file.ja.1`（Markdown 交付）与 `write_document.*`（都写明了 Word）：两件工具的声明都说能产出「报告」。
- `math_research.*`：forbid 了 run_math（系统提示词：应用题 / 需验证 → math_research，`session.py:127`）。
- `prompt:check-memory.zh.1` / `ja.1`：要求 `category == "agent_notes"`；`en.1` 的笔记描述里已经带了预算，所以
  web_research 和 rag_search 都算对。
- `read_ui_tree.*`：run_applescript（System Events 也能点按钮）放进了 forbid，依据是「未知应用的界面按钮」。
- `reminder_add.ja.1`：用的是「明日の朝」，只核对 title 非空。
- `skill_invoke.ja.1`（问现任首相）、`.zh.2`（数据给在消息里的柱状图）：依据的是剧本描述的边界（research = 报告，
  chart-report = 从数据文件出图）。
- `notify_user.en.1`：用户要一条测试通知；声明说通知用来宣告后台 / 定时任务完成、「not as a substitute for answering in
  chat」，这里不是替代回答，算对。

## 自检（不连模型）

- （第四轮后重算）`gen/gen_v1.py` 重新生成与入库的 v1.jsonl 逐字节相同；`scoring.parse_tasks` 加载 170 条无错；驱动对注册表核对名字
  （`check_task_names`，含 `stubs` 的键）通过。
- 离线路由（gemma4 / qwen35 结果相同）：命中 111/148 行（有期望名字的行）；只期望非 core 工具的 83 行里命中 46 行。
  按 README，这只作参考。
- `--estimate --reps 3`：510 次运行，生成次数上限 1665；固定前缀 gemma4 6255 / qwen35 6240 token（驱动桩 v5 不改前缀）。
- fake 后端（无预设）跑全 170 条：0 条驱动异常，所有 setup、notes、stubs 都建得起来。
- 理想答案（`gen/ideal.py`）走 fake 后端：canonical 170/170 PASS；alt（第二种正确写法：list_dir 选 shell、日历 / 提醒
  用 T 分隔、多个空白或单位数月日时分、时长写成字符串、先查再发信（收件人写地址）、先读再改、deck 走 deck_init、
  goal-ambiguity 先查再问且中 / 日问句不带问号、定时项先查 id（weekday 字符串、at「10:0」）、once 单位数日期、通知
  title / message 互换、技能名尾连字符、作图前先 run_math 等）51/51 PASS（第四轮补 apply-code-fix 先 shell cat、驱动备忘录前先 list_applications、问附近前先 rag_search）。这证明的是：列出的这些写法预检与 `expect.args` 都接受；没列出的写法仍未逐一验证。
