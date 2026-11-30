# 工具 / 剧本的上下文精简（2026-11-18 立项）

## 0. 用户原话（2026-11-18）

> 本项目以稍微强一些的本地消费级设备就能运行的小模型为核心，因此上下文长度不可能像云端大模型一样上限那么高，
> 因此每一分上下文额度都应该最大化利用效率。正好碰上这个问题，就集中一起处理。单独立项，优化并测试所有剧本工具，
> 看能不能精简化所有的工具/剧本，当然，优化的前提是能正常工作，而不是为了精简反而让Agent干不了活儿了。
> 优化结束之后再考虑按工具设上限。

起因：build 87 波的 S5——page 剧本正文 7,533 字符，经 `skill_invoke` 返回时被 4000 字符的工具结果上限截断，模型
回读两次，把单个计划步的 4 次生成用完，页面步骤显示红色 ✗（成因读代码得出，见
`docs/plans/2026-11-17-build87-backlog-wave.md` §4.1）。用户没有在三案里选，而是要求先精简、后谈上限。

## 1. 原则

1. **能干活在先**：每一处精简都要有真模型的前后对照；对照不过的不合入。
2. **先精简，后设上限**：「按工具设结果上限」（原 S5 的 c 案）留到本项目收尾时再议，本项目内不做。
3. 不为省字数上调任何一条预算线；本项目的产出应当是预算线下调。

## 2. 范围

**做（模型每轮或每次调用都要读的文本）**
- 工具声明：名字以外的 description、参数说明、目录模式下的 summary。现状 59 件，逐件之和 gemma4 12,395 /
  qwen35 12,509 token（线 12,550）；目录口径 4,563 / 4,526（线 4,590）——数字是 build 87 波 S3 改动之前的，
  开工时重测。
- 剧本：仓库 `skills/` 下五份（正文 1,732–2,098 字符）与 page 剧本（仓库里的副本
  `docs/plans/demo-20261111/page.md`；装在数据目录里的那份是用户数据，读它之前要用户点头）。
- 系统提示词（`backend/framework/memory/session.py` 的 `DEFAULT_SYSTEM_PROMPT`）——先量，改不改看占比，
  拿数据问用户。

**候选（量完再定是否纳入）**
- 工具结果的固定套话（前缀、提示尾巴、截断中缝提示）。
- 环境块、长期笔记索引等每轮注入的内容。

**不做**
- 上下文管理机制本身（压缩、水位线、D48 / D49 那条研究线）。
- 审批三级化（搁置中）。
- 按工具设结果上限（见原则 2）。

## 3. 做法（分期；每期结束向用户报告后再进下一期）

**第 0 期：摸底（只读，不起机）**
- 既往工作：仓库里已有过「减法」波（代码注释里的 `TOOL_NORMS_AUDIT`「减法与预算」台账、`W-2 前缀瘦身`、
  `backend/scripts/tool_token_audit.py`）。先读清当时的方法、结论和明确放弃的方向，不重做。
- 基线：逐件 token 账（两家分词器）、目录口径、系统提示词、各剧本；再按「大小 × 出现频率」排序——core 工具每轮
  都在，目录外的工具只在被路由到时才整件出现，剧本只在被调用时出现。
- 现有的自动化守卫：预算测试、快照测试、路由测试（`test_tool_disclosure.py`）、剧本相关测试；哪些会因改措辞而红。
- 现有的真模型评测手段：仓库里有哪些可复用的任务集 / 驱动（`benchmarks/` 下），缺什么。
- 产出：一张排序表 + 「值得动的前 N 件」+ 评测缺口清单。

**第 1 期：评测先行**
- 为要动的每件工具 / 剧本准备最小任务集：选对工具、参数合法、任务完成三个指标；每个任务重复若干次（次数按
  基线波动定，不拍脑袋）。
- 先在未改动的声明上跑一遍得到基线通过率——没有基线就谈不上「没变差」。
- 需要起机；跑之前报预计 unit 数，等用户的起机令（build 87 波那句「你来决定」只管那一波的验证）。

**第 2 期：精简**
- 一批一类（例如：重复的免责句、与参数 schema 重复的说明、可由结果文案承担的格式说明、示例过多的剧本骨架）。
- 措辞由主会话定（模型可见文本），改动走 chore-worker / implementer，照常两道门；快照按文档流程重生成。
- 每批跑第 1 期的任务集对照；通过率掉了的那一处回滚，记下原因。

**第 3 期：收尾**
- 下调预算线到「新总量上取到下一个 50」，记档。
- page 剧本精简后若仍超过 4000 字符的工具结果上限，此时再把「按工具设上限」拿给用户定。
- 阶段复审 + 阶段清理。

## 4. 验收

- 每一处合入的精简都有前后对照数字（任务集、次数、通过率），记在本文件。
- 预算测试、快照测试、路由测试、全量 check 绿。
- 总量下降的 token 数与新预算线写进本文件与 `test_model_visible_text.py` 的历史注释。
- page 步骤的红色 ✗ 在真模型上复测：出现 / 不出现都如实记。

## 5. 与 build 87 波的关系

- S5 从 build 87 波移出，归本项目；build 87 发版时那个 ✗ 仍在，属已知问题。
- build 87 波的 S3 会改三处模型可见文本（系统提示词一句、`run_applescript` 与 `send_email` 的声明），先落地；
  本项目的基线在那之后量，避免两边同时改同一批文字。

## 6. 开工时要用户定的

1. 何时开工：我的安排是 build 87 波的后端改动落到主检出后先做第 0 期（只读、不花算力），第 1 期起机前再问。
2. 系统提示词是否纳入精简（第 0 期给出占比后问）。
3. 数据目录里装的 page 剧本可否读（否则只按仓库副本做，改完由用户自己装）。

## 7. 进度记录

- 2026-11-18：用户定「先做精简」（工具路由项目用户还要考虑详细计划），/compact 之后开工第 0 期。
  开工时 build 87 波还没收尾（全部改动未提交、S7 仍在实现、一审与全量检查未做，见
  `2026-11-17-build87-backlog-wave.md` §4.4）。第 0 期是只读摸底，可以和 build 87 的收尾并行；基线数字要在
  build 87 的改动定稿后再量一次（S3 已让 full 口径变为 gemma4 12420 / qwen35 12533）。
- §6 的三问：第 1 问已由用户答（先做）；第 2、3 问到第 0 期报告时再问。
- 2026-11-18 下午：用户「build 87 的收尾和精简摸底可以并行。开工」。第 0 期分两路：只读侦察（既往减法波、
  每轮提示词组成、现有守卫、现有评测手段）与逐件 token 账。

### 7.1 第 0 期基线账（2026-11-18；build 87 未提交的工作树）

数据与脚本：`benchmarks/context_economy/`（`ledger.py`、`README.md`、`baseline-20261118/ledger.{csv,md}`）。
计数用 HF 分词器对方言渲染出的原串 encode，与预算测试用的计数在 59 件声明上逐件相等；没有跑真模型。
build 87 定稿后按 README 的命令重量一次，作为精简前的正式基线。

| 口径 | gemma4 | qwen35 | 说明 |
|---|---|---|---|
| full（59 件完整声明逐件相加） | 12420 | 12533 | 线 12550，qwen35 只剩 17 |
| catalog（59 件 + `get_tool_schema`） | 4564 | 4526 | 线 4590 |
| **目录模式一轮固定开销（A 级）** | **6199** | **6188** | 系统提示词 + 声明 + 环境块 + 模板骨架，整段前缀一次 encode |
| full 模式整段前缀 | 14053 | 14194 | |

- **A 级（每轮都在）最大的几件**（gemma4，占 A 级的比例）：系统提示词 1436（23.2%）；47 件非 core 工具的目录行
  合计 928（15.0%，单条最大 29）；`memory_write` 520（8.4%）；`run_shell_command` 459（7.4%）；`run_math` 387
  （6.2%）；`rag_search` 361（5.8%）；`skill_invoke` 325（5.2%）；`update_plan` 315（5.1%）；`edit_file` 276
  （4.5%）；`remember` 205、`write_file` 205（各 3.3%）；`complete_step` 178；`find_files` 172；`list_dir` 137。
  core 清单在 `config.yaml:547-556`（9 件），另有常驻元工具 `update_plan`、`complete_step`、`remember`，目录模式
  再加 `get_tool_schema`。
- **系统提示词逐条**（gemma4）：「Goal ambiguity」187、Presentations 132、「Check memory BEFORE asking」118、
  多步计划 118、Math 115，其余都在 86 以下。
- **B 级（被路由到才整件出现）最大的几件**：`deck_set_slide` 879（参数说明 242）；`render_chart` 502；
  `register_api_tool` 474（参数说明 257）；`schedule_create` 413；`web_research` 376（description 309）；
  `excel_research` 344；`file_extract` 332；`schedule_update` 322；`write_document` 302；`code_explore` 299。
- **剧本**（正文字符 / gemma4 token）：briefing 1732 / 442；chart-report 2098 / 511；deck 1959 / 516；ingest
  1864 / 443；research 1901 / 482——都在 4000 字符的工具结果上限内。page（仓库副本）7533 / 2784，超限。
  page 装进数据目录后，`skill_invoke` 的声明每轮多 56 token（它是 core）。
- **工具结果套话**：截断中缝 63（未落盘）/ 165（落盘多行）；`FORCED_ANSWER_NOTE` 72；`REPAIR_NOTE` 74；
  工具超时回执 40；`skill_invoke` 前缀 15。有条件常驻：任务状态块外壳（空计划）128；笔记索引表头 28 + 每条 5。
- **逐字重复的句子很少**（deck 三件一句、schedule 两件三句等，单句 6–21 token）；大头在参数说明和长 description
  （`memory_write` 参数说明 183、`rag_search` 162、`update_plan` 110）。
- 没量到的：RAG 在线时才注册的 7 件 `rag_admin` 工具、动态 api 工具、数据目录里的用户剧本、真实笔记与计划内容。
- 顺带：`config.yaml:534` 的注释「56 件 13.6K」已过时。

### 7.2 第 0 期侦察结论（2026-11-18）

全文（187 行，逐条带 `path:line` 与原文）：`benchmarks/context_economy/phase0-recon-20261118.md`。行号基于
`ad6709a4`，带【WT】的是当天工作树里的位置。要点：

**每轮真正的成本在哪**
- 四条模型条目都是目录模式（`config.yaml` :163 / :184 / :208 / :219）。所以每轮的固定开销由「系统提示词 + core
  九件 + 四个元工具 + 47 行目录行」决定（§7.1 的 A 级）；full 口径那条 12550 的线量的是没有条目在用的形态
  （侦察的推断，未另行核实）。
- 非 core 工具拿到完整声明的三种情况：建任务时 BM25 选中前 6 件（任务期内冻结）、模型调 `get_tool_schema`、参数
  预检打回时附上。**路由打分的语料是完整 description + summary**（`tool_disclosure.py:172-175`）——精简非 core
  工具的描述等于改路由，必须带着路由测试和真模型对照做。
- 剧本清单没有单独的块，拼在 `skill_invoke` 的描述里（它是 core，每轮都在）；用户目录里装的剧本也拼进去，但预算
  测试和快照都量不到（已登记的盲区）。
- 剧本正文：经 `skill_invoke` 返回时受 4000 字符上限截断；`/page` 斜杠路径把正文注入用户消息，没有截断。所以
  page 的红色 ✗ 只出在 `skill_invoke` 路径上，复测要两条路径分开测。
- 截断中缝的文案与压缩层耦合（`spill.py:43-44` 的两个正则从中缝正文里取句柄），改它的措辞会弄坏压缩层——
  这一项从「候选」里划掉，除非连正则一起改并有测试。

**既往减法工作（不重做的部分）**
- 08-28 的 D2 减法：15 处，full 12185 → 11986。纪律（`TOOL_NORMS_AUDIT.md:113-119`）：判定绑定生产档模型；
  **删就删整句、不改词**；只删两类机械可判的句子——代码已强制的事实的复述、同一前缀里的重复。
- 明确放弃过的方向：单工具字节上限（与准则句测试互相拉扯）、把横切规范写成剧本（08-17）；每轮 embedding 路由、
  本机 / 远端分档（11-01 W-2）。W-2 还明确不动 qwen35 的 122 token 教学文本和 `skill_invoke` 的 325 token
  （「事故驱动措辞」；`skill_invoke` 补中文例句后 2/5 → 5/5）。
- 留着没删、等真机裁决的候补在 `TOOL_NORMS_AUDIT.md:139-145`（如审批句，注「删除可能复发口头求权」）。
- 那套纪律的第 1 条自己写着「换生产档，所有『可删』结论作废重判」；生产档已从 26B 换成 Qwen3.8 27B /
  Gemma 4 31B，所以 08-28 的逐句判定按它自己的规则要重判（侦察的推断）。

**现有守卫**
- 快照：59 件的 gemma4 渲染 + 系统提示词，逐字节。description、参数说明、系统提示词、剧本 frontmatter 的
  description 一改就红；不覆盖 summary、教学文本、结果套话、剧本正文。重生成流程见 `backend/tests/data/README.md`。
- 预算线：改线要用户点头（`test_model_visible_text.py:41-42`）。summary 一行、≤40 字。
- 被子串断言钉死的句子：正向 44 条、反向 4 条，分在 11 个测试文件（清单在侦察全文 §3）——这些句子多半是事故后
  加的，动之前逐条看来历。
- `skills/*.md` 的提交走全量门，不走文档快速通道。

**评测缺口（第 1 期要补的）**
1. 没有按工具逐件的任务集：`model_eval` 的 30 题只覆盖约 17 / 59 件，且它的工具描述快照停在 08-24。
2. 没有剧本级端到端任务，也没有驱动；page 只有 11-11 的手工彩排记录。
3. `model_eval` 不是生产形态（极简系统提示、无目录 / 路由 / 元工具）。唯一能在生产前缀形态下跑真模型的是
   `benchmarks/context_knee/run_knee.py`（Colab），但题是长链文件题。
4. 整栈驱动没有逐调用的参数合法性判分；工具选择题没有既定的重复次数 / 方差口径（`context_knee` 的噪声基线法可借）。

**没查清**：`test_snapshot_matches_live_registry`（`test_model_eval_realtools_longchain.py:120`）现在是跳过还是
本该红，要 verifier 跑一次定。

**要用户裁定的（第 0 期报告时提出）**
1. 系统提示词是否纳入精简——它是 A 级里最大的单件（1436 token，23%）。主会话建议纳入。
2. 数据目录里装的 page 剧本可否读（只读这一个文件）；不读就只按仓库副本做。
3. 「删整句、不改词」的旧纪律还管不管本项目。主会话建议：本项目自带真模型前后对照这道门，允许改写；但先做
   机械可判的两类删除，改写放在后面、逐处对照。
4. 第 1 期的做法（下节草案），以及建好之后的起机令。

**用户 2026-11-18 的裁定：「按建议走」**——四处都照主会话的建议：(1) 系统提示词纳入精简；(2) 数据目录里装的
page 剧本可以读（只读这一个文件）；(3) 允许改写措辞，先做机械可判的删除，改写放后面、逐处对照；(4) 第 1 期照
§7.3 做，现在就开始写任务集和驱动。起机仍要先报预计 unit 数、等起机令。

**2026-11-18 下午停工时的状态（用户：「目前5小时窗口已经95%了，先全停」）**：评测驱动已建好
（`benchmarks/context_economy/toolsel/`，测试 23 条绿，含「选了对手工具」统计），**还没过一审**，远端推理端没有
实连过。任务集 v1 的起草在半路被停：`toolsel/tasks/v1.jsonl` 与 `v1-notes.md` 可能不存在或只写了一部分，
回来时先看文件再决定续写还是重派（原委派要求：约 120–150 条，覆盖 core 九件与元工具、B 级最大十件与有
「专用 vs 通用」重叠的工具、六份剧本、系统提示词的行为条目、不该调工具的对照；中日英各约三分之一；每条带
`why`）。回来先问用户是否继续。

**18:03 续做**：任务集 v1 文件不存在，已按原委派重派；评测驱动一审完成——Critical 0 / Major 2 / Minor 13 / Nit 9
（全文在 scratchpad `toolsel/review-harness.md`，修补完成后把结论并入本节）。待修（等 build 87 的全量检查跑完再
派，免得驱动的测试在检查中途变红）：
- M1 「同一版本」只比固定前缀、任务文件、模型——非 core 工具的完整声明、剧本正文、桩与驱动代码都不在判据里，
  只改一件非 core 工具的描述会被当成同一版本。改：`meta.json` 记全部模型可见文本的逐件哈希（59 件完整声明、
  目录行、系统提示词、各剧本正文）与驱动 / 桩代码哈希、git HEAD 与是否有未提交改动；对比时列出两边哪些件不同。
- M2 半份产物会被当成完整结果。改：`meta.json` 带运行状态（进行中 / 完成 / 中止）与应有行数；对比脚本遇到
  不完整或含驱动异常行的一边就拒绝并说明；连续多次驱动异常即中止整批；单次运行缺省超时。
- 主会话加的一条：产物里不记远端地址与本机绝对路径（结果要进公开仓库）。
- 判分定义（主会话定）：选工具仍看第一条实质调用；参数另记两项——首发是否过预检、在 `max_steps` 内被预检
  打回后重发是否通过（生产里「猜参数 → 打回附声明 → 重发」是正常轨迹）。`max_steps` 缺省 3（§7.3 原写两步）。
- 其余：沙箱外路径的判定收紧并把跳过次数计入汇总；两次之差的标准误乘 √2；任务校验补漏；元工具清单与生产
  常量加对齐测试；参数匹配器 `present` 不认空串、`equals` 区分类型；README 的盲区一节补全。

**驱动的一审修补已完成（2026-11-18 晚；测试 34 条绿；主会话还没二审，修补本身也还没复核）**：上面列的待修项
都已做——`meta.json` 的 `text_hashes`（60 件完整声明、56 行目录行、系统提示词、6 份剧本、方言外壳，逐件 + 汇总）
与 `code_hashes`、`git_head` / `git_dirty` / `git_diff_sha256`；`status` 与行数核对，`compare.py` 遇不完整或含驱动
异常行即拒绝（`--allow-incomplete` 才放行）；连续 5 次驱动异常中止、单次缺省超时 300 秒；产物写出前把沙箱根、
家目录、仓库根、推理端主机换成占位符；参数判分拆成 `args_ok_first` / `args_ok_recovered`，`pass` = 选对且（无
参数判据或恢复后通过），另出「首发即过」；沙箱外路径只对会碰文件系统的参数判定（新文件 `pathcheck.py`）；
fake / 离线 / 估算模式拒绝一切网络连接并计数。没修：fake 后端不经方言解析（写进 README 盲区）、`ledger.py`
的 docstring 小错。**任务集里要改的一处**：`list_dir.{zh,ja,en}.1` 同时写了两件可选工具和 `path` 匹配器，模型选
shell 时参数必判不过——审判据时去掉匹配器或拆成两条。

**任务集 v1 已起草（2026-11-18 晚，未审、未提交）**：`benchmarks/context_economy/toolsel/tasks/v1.jsonl` 150 条 +
`v1-notes.md`（覆盖表、没写的 target、拿不准的清单）。tool 107 / playbook 21 / no_tool 13 / meta 9；中 49 / 日 50 /
英 51；127 条写了对手工具，69 条写了参数判据。`--estimate --reps 3`：450 次运行，生成次数上限 1359，固定前缀
gemma4 6255 / qwen35 6240 token。fake 后端空跑 150 条无驱动异常；「理想答案」变体 148 条通过（另 2 条按设计不过）。
生成脚本在 scratchpad `toolsel/v1work/`（审定后入库）。
- **主会话还没逐条审判据**——这是下一步。起草者点名要重点看的：`list_dir.*`（shell 也算对）、`edit_file.*`（先读
  文件会被判负）、`math_research.*` 与 `prompt:charts.*`（把 `run_math` 列为对手，可能偏严）、
  `prompt:check-memory.zh/ja`（要求 category 必须是 `agent_notes`）、`prompt:goal-ambiguity.*`（靠问号判断是否
  追问）、`complete_step.*`（模型不建计划就等不到）、`send_email.unregistered`（按设计恒不通过，只看选择）、
  `schedule_update.ja.1`（用户直接报 id，不自然）。
- 没覆盖：deck 工具（要先有 deck，改测 deck 剧本）、`media_download` / `cloud_consult` / `register_skill` /
  `rag_get_context` 等不在前十也无重叠的几件；系统提示词里三步内观察不到的条目列在 notes。
- ~~顺带发现的声明缺口：`schedule_create` 的声明没写 weekday 的 0 代表周一~~ **此条是误记（11-19 判据审查
  发现并经主会话核对）**：`schedule_manage.py:28` 的参数说明写着「weekly only: 0=Monday .. 6=Sunday」，渲染快照里
  也有。第 2 期不要据此加字。
- 审完判据、驱动修补完成后，才能报起机的 unit 估算。

### 7.3 第 1 期做法（用户 2026-11-18 同意）

- **宽而便宜的一层：选工具 + 参数合法**。新任务集放 `benchmarks/context_economy/tasks/`：每件要动的工具若干条
  自然语言请求（中 / 日 / 英，照普通人说话的方式，不点名工具），标注应调的工具（可为一组）与参数判据。走生产的
  提示词拼装（系统提示词 + 目录 + BM25 路由 + 环境块），工具执行用桩，最多跟两步（容许 `get_tool_schema` →
  调用）。判分：首个实质调用是否选对；参数是否过生产预检。驱动优先改造 `context_knee` 的远端后端与生产前缀
  部分，不另起一套。
- **窄而贵的一层：剧本端到端**。五份仓库剧本 + page，各一两条任务，整栈跑，判产物；page 的两条进入路径分开测。
- 重复次数用噪声基线定：先把同一未改动配置跑两遍，看两遍之间的差，再定每题几次。
- 这一层与「精准工具路由」项目要的评测集是同一件东西，建成后两边共用。
- 任务集与驱动的编写不花算力；跑基线要起机，届时报预计 unit 数并等起机令。

### 7.4 驱动首次实连远端（2026-11-19，借 build 87 的 S3 验证）

`benchmarks/build87_s3_mail/` 用本驱动在 Qwen3.8 27B 上跑了两轮（各 5 条 × 3 次），远端后端走通：模型身份核对、
方言解析、判分已定即提前结束、产物脱敏都正常，15 次运行约 1.5–2 分钟，固定前缀 6240 token。详见 build 87 计划 §4.6。

**跑基线之前必须先处理（否则 150 条基线会被同样的假象污染）**
- **桩的检索回执是诱饵**：`run_toolsel.py` 里 `rag_search` 恒回「notes/sample.md — excerpt mentioning '<query>'…」，
  模型会顺着去读这份并不存在的笔记（S3 第二轮 8/15 次因此落到 `run_shell_command`）。非检索类任务应回生产的
  空库 / 无相关结果原句（`orch_stubs.do_rag_search` 已有），检索类任务另给针对性回执。改后 `STUB_IMPL` 升版。
- **「第一条实质调用」对前置只读查询太严**：已加按任务声明的 `expect.lookups`（判分跳过、`lookups_before` 记次数）。
  v1 的 150 条还没有逐条决定哪些任务该写 lookups——与判据逐条审一起做。
- `lookups` 一审留下的次要项：`_error_row` 的 `lookups_before` 数全程、与 `score` 口径不一；解析失败项不计入的
  测试是空测（解析失败项 name 恒为 None，该分支走不到）；`aggregate` 含异常行、`_error_row` 路径没有测试；
  校验放行重复项、元工具（`remember` / `complete_step`）、kind=tool 时的 `skill_invoke`、lookups = target 但 target
  不在 tools 里；README「逐字节相同」只对判分值成立（产物多了一列，`code_hashes` 也变了）；`compare.py` 表里
  还没有前置查找一列。
- 远端后端的连接行与异常文本带算力端主机名、不经脱敏，会进驱动的标准输出——标准输出不得归档；
  产物目录里的文件已核对无主机名、无本机路径。

**给第 2 期 / 精准工具路由的观察**
- 发信请求下约三分之二的运行先去查收件人地址，尽管目录行与声明都写了「登记的联系人」。只取声明、不并行查询的
  运行全部直接发对。可试的措辞：目录行里写明「收件人写登记名即可」。
- 模型在第一次生成里并行发 `get_tool_schema` 与别的调用很常见；判分与步数上限要按这个形态设计。

**租约链**：`benchmarks/build87_s3_mail/run_colab.sh` 可作基线批次的链脚本底子（单例锁、起机前干跑、瞬时拒绝的
有界重试、墙钟预算、无条件停机）。有界重试那段只过了主会话二审。

### 7.5 /compact 之后的开工清单（2026-11-19 中午落盘）

用户 11-19：「先做精简」「确认落盘，等我 /compact 之后开工精简项」；build 87「先不急着提交」（74 个文件仍未提交，
精简的改动继续叠在同一棵工作树上——别切分支、别 stash、别 checkout 文件）；工具路由仍等用户的详细计划。

按顺序：
1. **修驱动**（implementer → reviewer → 主会话二审，不花算力）：§7.4 的检索桩诱饵、`lookups` 一审的次要项；
   顺带让 reviewer 复核 11-18 那轮修补（版本身份、未完成产物的处理），它还没被复核过。
2. **审任务集 v1 的判据**（150 条逐条；主会话二审按「测试判据」逐行读）：起草者标出的几组
   （`list_dir.*`、`edit_file.*`、`math_research.*`、`prompt:charts.*`、`prompt:check-memory.zh/ja`、
   `prompt:goal-ambiguity.*`、`complete_step.*`、`send_email.unregistered`、`schedule_update.ja.1`），
   `list_dir.{zh,ja,en}.1` 把两件允许的工具配了同一个 `path` 匹配器要改；逐条决定哪些任务写 `expect.lookups`。
   生成脚本已入库：`benchmarks/context_economy/toolsel/tasks/gen/`。
3. **报估算、等起机令**：`--estimate --reps 3`（450 次运行，生成上限约 1359 次，前缀约 6250 token），两个模型，
   外加同版本再跑一遍量噪声。S3 的实测可作参照：15 次运行约 2 分钟，起机到 READY 约 13–16 分钟。
   链脚本以 `benchmarks/build87_s3_mail/run_colab.sh` 为底子改（两个模型要换模型重起）。
4. 基线出来后进第 2 期：先机械删减、后改写，逐项对比。已记的线索：（「`schedule_create` 声明没说 weekday 0 = 周一」是误记，见 §7.2 末的更正；）
   目录行不在快照里（守卫缺口）；page 剧本超 4000 字符上限（可读已装的那一份，仅此一个文件）；
   发信目录行可试「收件人写登记名即可」。

### 7.6 第 1 期开工当天的进度（2026-11-19 下午；全部未提交）

**驱动（`benchmarks/context_economy/toolsel/`）**
- 第一轮：检索桩改用生产「无结果」原句（复用 `orch_stubs`，有金测试逐字钉住）；`run_lookups_before` 统一口径；
  lookups 校验四条拒绝规则；`compare` 加前置查找列；驱动经手的异常文本先脱敏再打印。测试 39 → 53。
- 第二轮：`file_extract` 桩读沙箱真实文件；`get_current_time` 桩与环境块同一时钟；任务级 `stubs`；no_tool 任务可写
  lookups；playbook 任务可再列同样算对的普通工具（deck 两条路）；`STUB_IMPL` v4。测试 53 → 79。
- 一审（整份，含 11-18 修补轮）：无 Critical；Major 4（`compare` 的同版本判断漏项、选错剧本仍计参数分、生产丢弃的
  生成仍被判分、`list_dir` 桩格式与生产不一致）；Minor 11；20 个变异的清单（约 6 个现有测试接不住）。明细当时在
  草稿目录，结论已并入第三轮派工：可比性与同版本分两层判断、`--force` 降级为警告、未知键拒绝、恢复判定看中间调用等。
- 第三轮（一审修补）派出后的结果、变异证明、主会话二审：见下文追加。

**任务集 v1：150 → 170 条**
- 第一轮判据审查：OK 104 / FIX 36 / QUESTION 10。FIX 全部照改；QUESTION 的裁定——deck 剧本路与 `deck_init` 都算对
  （系统提示词 `session.py:129` 与 `skill_invoke` 声明互相矛盾，**记给第 2 期**）；`schedule_update` 用任务级桩让
  `schedule_list` 回一条匹配任务；goal-ambiguity 允许前置查询并放宽问句正则；`send_email.unregistered` 删除（pass
  恒为假，留给工具路由项目）；`plain-conversation.zh.2` 换句子；shell 兼读兼写按名字分不开，记为已知局限。
- 补覆盖 21 条：11 件此前没有正向任务的工具各 1 条，10 条语言缺口。不补 `deck_*`、`rag_get_context`、四件界面操作
  工具（只出现在链条中段）。
- 第二轮判据审查（66 条新增 / 改动 + 抽 10 条）：OK 57 / FIX 9，另有 2 条未改任务要修；并入第三轮。
  `prompt:math.*` 保持两件数学工具都算对（这组只测「别心算」）。
- 估算基数（第三轮前）：`--reps 3` = 510 次运行，生成上限 1635；固定前缀 gemma4 6255 / qwen35 6240 token。

**顺带查清的一件环境事故**
- 全量测试里两条原生测试真红（`test_native_asset_disk_lifecycle_and_backup_policy`、`test_native_build76_guard_mutations`），
  根因相同：测试调 `tmutil isexcluded`，`tmutil` 枚举所有挂载卷，本机一个不响应的 SMB 网络共享让它挂死在 `fsctl`。
  HEAD 版本同样失败，与 build 87 未提交改动无关。`test_native_task_control[review-paused-cancel-suspended]` 是负载假红
  （空闲时三次全绿）。留有 7 个挂住的测试 / tmutil 进程与 `$TMPDIR` 下的 `tmp.*` 残留，未动，等用户恢复挂载。
  是否给测试加超时保护（tmutil 10 秒期限、每个变异 60 秒上限）已问用户，待答复。
- 教训：这台机器上别跑 `df`、`tmutil`、对 `/Volumes` 的遍历，直到那个共享恢复。

### 7.7 第三轮修补、主会话二审与待办（2026-11-19 傍晚；全部未提交）

**第三轮（一审修补）交付**：M1–M4、m1–m11 全部处理（m7 / m9 只进 README）；`STUB_IMPL` v5；测试 79 → 131；任务集仍 170 条
（lookups 32 条，max_steps 3/4/5 = 136/28/6）；`--estimate --reps 3` = 510 次运行、生成上限 1650，固定前缀 gemma4 6255 /
qwen35 6240 token；理想答案 canonical 170/170、alt 49/49。`compare.py` 现在分两层：可比性（model / revision / backend /
sampling / gen_kwargs / reps / task_ids / tasks_sha256 / stub_impl / code_hashes 任一不同即拒绝，`--force` 降为警告）与
同一版本（另需 text_hashes / prefix_sha256 / agent_cfg_fingerprint 相同才出噪声段）。`code_hashes` 只含驱动侧文件，
第 2 期改工具声明不会触发「不可比」。

**主会话二审（读的是 11-19 傍晚的快照：scoring.py 0d5d67b5…、compare.py ba169b42…、run_toolsel.py 95c14c37…、v1.jsonl 1589c522…）**
- 逐行读：`scoring.py` 全文；`compare.py` 的完整性闸、可比性闸与同版本判断；`run_toolsel.py` 的生产丢弃判定与 Recorder
  （对照 `orchestrator.py` 1618–1621、1662–1709 原文，条件一致）；v1 全部 170 条的请求与判据（去掉 why 字段的紧凑表）。
- 按摘要读：桩实现的其余部分、README、测试文件（靠变异证明覆盖）。
- 二审要改的四处（等变异证明跑完再派，避免与验证员改同一批文件）：
  1. `update_plan` 的 meta 任务：系统提示词要求「先建计划再动手」，现判分是「只要出现过 update_plan 就过」。改为：
     早于第一条 update_plan 的那次生成里若已有实质调用 → 选错（同一次生成里并行发出不算）。
  2. `prompt:apply-code-fix.*`：`run_shell_command` 在 tools 里时 `cat` 一下就算过，量不到「真的去改」。改为 tools 只留
     `edit_file` / `write_file`，shell 移进 lookups，max_steps 5；代价是用 shell 直接改（sed）会被判没改，记进 v1-notes。
  3. `run_applescript.zh.1` 补 `list_applications` 前置查询与桩（与 ja / en 一致）。
  4. `get_location.zh.1` 补 `rag_search` 前置查询（先查笔记不算错）。
- 变异证明：30 个变异的清单（一审 V1–V20 更新行号 + 本轮每处修改各一个）已交验证员执行；结果与上面四处修完后的补跑，
  见下文追加。

**§7.7 追加（11-19 晚）**
- 变异证明：第一批 28/28 杀死（另 2 个目标是 README，未执行），第二批（先建计划再动手）5/5 杀死；清单与结果已入库
  `benchmarks/context_economy/toolsel/mutation-proof-20261119.md`。
- 二审的四处已改并读过差异（判分只加了 `acted_before_plan` 及其在 `decided` / `score` 的两处接入；任务集只有 5 条变了，
  字段与要求一致）。测试 131 → 136。现版本：scoring.py 22d46fd1…、run_toolsel.py 95c14c37…、compare.py ba169b42…、
  v1.jsonl 19832a96…；170 条（lookups 34、stubs 7、max_steps 3/4/5 = 134/27/9）。
- **估算基数**：`--estimate --reps 3` = 510 次运行，生成上限 1665；固定前缀 gemma4 6255 / qwen35 6240 token。
- **起机估算（已报用户，等起机令）**：参照 S3 实测（15 次运行约 1.5–2 分钟、READY 约 13–16 分钟），一遍 510 次运行约
  50–70 分钟；同一版本要跑两遍量噪声。建议第一趟只起 Qwen3.8 27B：READY + 两遍 ≈ 2–2.6 小时，租约上限设 3 小时；
  看完噪声再定重复次数与 Gemma 4 31B 那一趟（同样约 2–2.6 小时）。每小时 unit 数仓库里没有记录，按 Colab 页面为准。
- **起机前还差**：链脚本（主会话写，以 `benchmarks/build87_s3_mail/run_colab.sh` 为底：同一租约内连跑两遍、两个
  `--out`、墙钟预算放宽、其余不变）+ reviewer 一审。未写。
- 已知未做 / 局限：驱动的标准输出不得归档（后端连接行带主机名）；`find_files` 桩的 mdfind 替身只是近似；`list_dir` 桩对
  沙箱家目录之外一律回 path not found；shell 兼读兼写按名字分不开；写死的 2026-12 / 2027 日期与桩里的 next run 日期
  有时效；N8 / N9 无变异证据；一审报告原文只在会话草稿目录（结论已并入本节与 v1-notes）。
- 仍等用户：两处原生测试要不要加超时保护；网络共享恢复后清 7 个挂住的进程与 `$TMPDIR` 残留。

### 7.8 基线第一趟起跑（2026-11-21）

- 用户 11-21 13:40 前后答复：「已经起机了，趁着这趟开工，用完记得关。」VM 由用户自己起好（Qwen3.8 27B INT4，A100 40G，
  12:39 起、带 `--retain`、speculative off、max_model_len 65536），所以链脚本不起机，只接手。
- 新脚本 `benchmarks/context_economy/toolsel/run_baseline_colab.sh`（主会话写；骨架取自 build87_s3_mail/run_colab.sh）：
  干跑 → 核对租约（ready ∧ 模型一致）→ 接手 → 同版本连跑 2 遍（每遍墙钟上限 90 分钟）→ 任何路径都停机一次。
  另有 `SMOKE_ONLY=1`：前 3 条 × 1，不接手、不停机。
- 13:43 前台冒烟通过（3 次运行约 25 秒，含启动；真实推理，3/3）。13:44 整链后台起跑，监视循环同时挂上。
  产物根目录 `benchmarks/data/toolsel-baseline-qwen27b-20261121/`（`pass1/`、`pass2/`、`lease_options.json`）；
  链日志在 `benchmarks/context_economy/toolsel/results/baseline-chain/`（带主机名，不归档）。
- 审查顺序说明：VM 已在计费，链脚本先经主会话逐行自查与冒烟后起跑，审查员一审与运行并行；一审的发现在本节后补记。
- 链脚本一审（审查员，11-21 13:50 回报，证据原在会话草稿目录）：无 Critical；「接手后必停机」在 shell 正常退出路径里没找到反例
  （驱动非零 / 超预算 / INT·TERM·HUP / 函数内 exit / set -u 中止都经停机）。待修（**等这趟跑完再改，运行中的脚本文件不动**）：
  - Major：`on_exit` 先等子进程最多 20 秒再停机；外部 TERM 后 20 秒内升级成 KILL 时脚本在停机前被带走，而 retain 租约没有到期兜底。
    改法：接手后先给子进程发 TERM、立刻停机，再等 / KILL 子进程，锁最后释放。
  - Minor：只 trap 了 INT TERM HUP（USR1 / PIPE / ALRM 等会绕过 EXIT trap，实测）；锁在停机前释放；`deploy.sh stop` 没有超时；
    接手前被信号打断、接手后意外中止时不写 DONE（文件头说一定写）；`read_lease` 只看本机记录（过时的 ready 会被接手，结局仍是停机）。
  - Nit：source `.env.local` 之前先把 MODEL 等存成局部值、文件不存在时退出；冒烟与整链共用 DONE；文件头补退出码 1 / 2。
  - 提交时注意：`.gitignore` 里 `benchmarks/context_economy/toolsel/results/` 那一行只在工作区，必须与脚本同一次提交。
- 实测速度：13:44:01–13:50:54 写出 110 行，约 3.8 秒一次运行，一遍约 32 分钟（先前估 50–70 分钟偏高），每遍 90 分钟的预算有余量。

### 7.9 Qwen 27B 基线第一趟的结果与判据复核（2026-11-21）

**运行。** 13:44:01–15:09:08 两遍各 510 次运行全部写出、驱动退出码 0；15:09:13 `deploy.sh stop` rc=0，核对租约 stopped、服务端会话 0。
每遍墙钟约 42.5 分钟（运行合计约 2388 秒，742 次生成，约 478 万 prompt token / 10.4 万 completion token）。
产物 `benchmarks/data/toolsel-baseline-qwen27b-20261121/`（`pass1/`、`pass2/`、`lease_options.json`、`compare-pass1-pass2.md`、
`ANALYSIS.md`）；分析脚本 `benchmarks/context_economy/toolsel/analyze_baseline.py`（分析员写，重算与 summary 逐项对上）。

**数字。** 两遍各 388/510 通过（76.1%），choice_ok 398/510。按 kind：tool 280/381、playbook 60/63、no_tool 33/39、meta 15/27；
按语言 zh 127/174、ja 132/174、en 129/162。任一次未通过的任务 48 条（33 条 6 次全挂）。122 次未通过的运行：
选了对手 77、选了别的工具 27、参数首发不过且未恢复 10、只做了前置查找没发出实质调用 8。

**「两遍差 0」不是噪声（更正）。** 驱动给每次运行发种子（seed×1000+rep），两遍种子相同，所以两遍逐行一致只说明
同种子可复现；`compare.py` 的「噪声幅度」段在这种情况下是误导。真实的抽样差异在 rep 之间：18/170 条任务 3 次结论不一致
（其中 15 条 pass 在变），按 rep 单独计 130 / 130 / 128。**第二遍白跑了**——判据一审二审都没看出「同版本两遍」种子相同。
往后：同一版本只跑一遍；前后对照用相同种子（成对），噪声尺度取 rep 间差异。

**主会话逐条读 48 条失败后的判定（ANALYSIS.md §2）。**
- 判不出、不是模型错（约 20 条，占失败的四成）：模型先用 shell 做只读探查（`ls` / `cat` / `head`）再动手，而判据把
  `run_shell_command` 列为对手、第一条实质调用即定案。涉及 edit_file ×4、copy_file.zh.1 / ja.1、move_file ×2、trash_file.zh.1、
  publish_page ×3、write_file.en.1、file_extract.ja.1 / en.1(r1)、excel_research.en.1 / zh.1(r1)、no-permission-ask.ja.1、
  code_explore ×2（`cat` 源码）。apply-code-fix ×3 已把 shell 放进 lookups，但 5 步全花在探查上、没走到改文件——要查 shell 桩
  对 `cat` 返回了什么。这是 §7.7 记过的已知限制（shell 读写按名字分不开），实测证明它不是边角。
- 判据偏严（4 条）：skill:deck.zh.1（先 rag_search / list_dir 找产品资料）、write_document.zh.1（先 rag_search 找房东信息）、
  trash_file.ja.1（删文件夹前先 list_dir）、web_research.en.1（先 web_read 用户给的链接）。
- 模型确实选错或做错（约 24 条，第 2 期与工具路由项的材料）：math_research ×3 全用 run_math；remember ×2 用成 memory_write；
  copy_file.en.1 直接 `cp`；tool-preference.en.1 用 `open` 而不是 open_path；schedule_create（ja.1 当场去列目录、en.1 当场查
  system_status 或调 briefing）；send_email.zh.1 一次去 shell 里跑 osascript 查通讯录（用户 11-18 见过的那个现象）；
  render_chart 把参数名写成 `type`（应为 `chart_type`，没先取 schema）；excel_research 漏 `file_path`；apply-code-fix.ja.1
  调了不存在的 `read_file`；complete_step.ja.1 做完不报步；update_plan.zh.1 没先立计划；goal-ambiguity 不问就去翻桌面；
  long-term-memory 的 `category` 用了 default（default 是否也搜记忆库待查，查清前不改判据）。

**第五轮修补（不花算力；派实现者，照常过两道门，判分改动要变异证明）。**
1. 判分：`run_shell_command` 的命令若判为只读，就当前置查找（记成本、不定案）；任务的 expect.tools 含 run_shell_command 时不适用。
   只读判定从严、判不出一律算实质调用：按 `&&` `||` `;` `|` 拆段，每段首词须在白名单
   （ls cat head tail file stat wc du tree grep find echo test [ true pwd mdls mdfind）；含输出重定向（`2>/dev/null`、`2>&1` 除外）、
   命令替换、`find` 的 -delete / -exec / -ok、`sed`、`osascript`、`open`、`cp` `mv` `rm` 等一律不算只读。
2. shell 桩：只读命令要返回与沙箱一致的内容（`cat` / `head` 读任务 setup 文件的真实内容，`ls` 走 list_dir 桩同一实现，
   文件不存在给 shell 原样的报错）；受影响任务缺 setup 文件的补上。
3. 任务集出 `tasks/v2.jsonl`（`v1.jsonl` 冻结不动，基线产物按它的哈希记录）：deck 加 lookups rag_search / list_dir；
   write_document 加 rag_search；trash_file 加 list_dir；web_research.en.1 把 web_read 从 forbid 挪到 lookups；
   prompt:charts 与 apply-code-fix 的 max_steps 提到 6（给预检拒绝后的恢复留一步）。
4. `compare.py`：两批同版本且种子相同时，那一段改叫「同种子复现」、不给噪声结论；新增按 rep 的差异作为噪声尺度
   （每个 target 在各 rep 上的通过数极差），前后对照时并列给出。
5. 链脚本 `PASSES` 默认改 1（主会话改）。
之后需要重跑一遍基线（一遍约 43 分钟 + 起机到就绪约 15 分钟），**要用户新的起机令**。

**链脚本修补（主会话，11-21 15:20 前后）。** 按一审改完：接手后停机排在等子进程之前；信号集扩到
INT TERM HUP QUIT USR1 USR2 ALRM PIPE XCPU XFSZ VTALRM PROF；锁最后释放；停机前 DONE 先写 STOPPING；接手后意外中止写 ABORTED；
冒烟另写 SMOKE_DONE；source `.env.local` 前先存值、读不到退出 97；文件头补全。`zsh -n` 通过；同构小片段实测
USR1 / PIPE / ALRM / QUIT → 停机 + 退出码 130，未定义变量中止与正常结束都是停机在先。**改后的整份脚本没有再对真 VM 跑过**，
下次起机前先冒烟。未做：`read_lease` 加 pipefail（不知道 ready 状态下 status 的退出码，怕误拒；已在文件头记为已知限制）。

### 7.10 第五轮修补回报与起机授权（2026-11-21 下午）

- 用户答复「可以，你来起」：评测修完并过审后，由主会话起机重跑一遍基线（约 1 小时）。只覆盖这一趟。
- 链脚本加了起机模式 `START=1`（起机段照搬 build87_s3_mail/run_colab.sh 第 116–156 行，逐行对照只差 READY 截止时间一行；
  租约不带 `--retain`）。计划用 `START=1 MINUTES=120 PASS_BUDGET_SEC=4200 TASKS=…/tasks/v2.jsonl OUT=…`。
- 实现者回报（第五轮）：只读 shell 判定与 `LookupSet` 在 `scoring.py`，shell 桩 `shell_text` 在 `run_toolsel.py`（`STUB_IMPL` → v6），
  `compare.py` 加「同种子复现」「rep 间差异」，`tasks/v2.jsonl`（sha256 前缀 `f0d5b95263cd`，`gen_v2.py` 生成，v1 逐字节未变），
  测试 136 → 197 全绿；v2 规范解 170/170、备选 72/72；`--estimate` v2 生成上限 1749。
- 实现者查清：`rag_search` 的 `category=default` 没有特殊含义，服务端按类目描述的向量软路由，是否搜到记忆库不确定；
  而评测的密封构造下模型只看到 default 一个类目（`backend/scripts/tool_token_audit.py:49`），所以 long-term-memory 的
  category 判据在评测里不公平。
- 主会话已定的两处下一轮修补：(a) no_tool 任务不享受只读 shell 豁免（否则 `ls ~/Desktop` 放过而 `list_dir` 判负）；
  (b) v2 去掉 `prompt:long-term-memory.*` 的 category 参数判据，记为盲区。
- 两位审查员在审（评测第五轮；链脚本修补 + 起机模式）。之后：修补 → 变异证明 → 主会话二审 → 起机。
- 两份一审回报（11-21 16:00 前后；证据原在会话草稿目录 `slim/review5/`、`slim/review-chain2.md`）：
  - **链脚本（修补 + 起机模式）**：接手后没有绕开停机的有序退出路径；不该停机的路径都对。Major：把 PIPE 接进信号集后，
    `print … | grep -m1` 左端子 shell 在 status 输出超过约 64 KiB 时挂死（实测）。已改：PIPE 移出信号集、陷阱在子 shell 里只退出；
    超预算路径只发 TERM 就返回（停机在先）；READY 截止从起机命令之前起算、余量 180 → 300 秒；拒绝起机写 FAIL_BUSY；
    等待改成顶层 `sleep N & wait $!`（实测：包进函数时陷阱里的 exit 会被拖到后台 sleep 结束，顶层立刻收尾）；
    起机三项参数只在 START=1 时校验；文件头同步。改后 `zsh -n` 通过、同构片段实测 200 KB 管道输出不挂。
    未改：锁建好到 trap 装上之间的窗口、ABRT / SEGV / SIGSTOP 不在信号集（记在文件头）。**这一轮修补没有再送审**——
    起机后的实跑是它的第一次整链验证。
  - **评测第五轮**：197 条测试全绿；232 条命令试探，只读判定误放 9 条（`mdls -p`、`tree -R`、几种 zsh 展开），基线里判只读的
    47 条全对。Major：读类目标（file_extract / code_explore / find_files / excel_research）下，用 shell 读文件本身就是要测的选错，
    一律豁免会把对手率系统性压低。主会话定：豁免改成按任务三档 `expect.shell_probe`（all / meta / none；meta 层只认
    ls stat file test [ du wc echo true pwd mdls，read 层 cat head tail grep find mdfind；`tree` 删掉）；no_tool 缺省 none；
    file_extract / code_explore / excel_research 用 meta，find_files / list_dir 用 none；apply-code-fix 的 lookups 去掉
    run_shell_command。其余 Minor（展开从严、桩不跟符号链接、桩不抛异常、chart-report 的 CSV 内容、compare 在 reps ≤ 1 时的判读列、
    测试补强）与 long-term-memory 去掉 category 判据一并发回实现者。
- 实现者交回修补（237 条测试全绿；v2 sha256 前缀 `5d5b39b4b4c7ecfa`，相对 v1 改 52 条；v2 规范解 170/170、备选 72/72）。
  主会话二审：`scoring.py` 的 `parse_shell` / `segment_readonly` / `shell_readonly_layer` / `shell_probe_mode` / `LookupSet.covers`
  与接入段（`task_lookups` 到 `decided`）逐行读；基线 63 条 shell 命令的新判定逐条看（非只读 18 / meta 19 / read 26，无误判）；
  v1→v2 的 52 处差异逐条对规格。按摘要读、没逐行读的：shell 桩 `shell_text` 及 `_sh_*`、`compare.py` 的改动、新增测试。
  已知取舍：meta 档下 `ls x | head` 因含 head 算 read 层（基线里 meta 档任务没出现这种写法）；`od` / `sort` / `which` / `afinfo`
  不在白名单，apply-code-fix 若再出现 `od -c` 探查会判成选错——看这一趟结果再定。
- **变异证明还没做**（判分改动属 guard 类）：为避免变异 harness 改写正在被运行中驱动用到的源文件，排在这一趟跑完之后。
- 16:16:34 按用户授权起机（起机命令已发出，租约到 18:16 自停）：`START=1 MINUTES=120 PASS_BUDGET_SEC=4200 TASKS=…/v2.jsonl OUT=benchmarks/data/toolsel-baseline-qwen27b-v2-20261121`。

### 7.11 Qwen 27B 的 v2 基线（2026-11-21 傍晚）——第 2 期前后对照用这一份

**运行。** 起机模式第一次实跑：16:16 起，前两次申请被服务端暂时拒绝（无 VM、无计费，各等 120 秒重试），16:22:45 第三次起成，
16:36:55 READY，16:36:57–17:22:37 跑完一遍（驱动 rc=0，510 行），17:22:42 `stop` rc=0；核对租约 stopped、服务端会话 0。
VM 计费约 1 小时。租约选项与上午用户起的那台逐项相同（`lease_options.json` 的 options 段 diff 为空）。
产物 `benchmarks/data/toolsel-baseline-qwen27b-v2-20261121/`（`pass1/`、`lease_options.json`、`ANALYSIS.md`）；
任务集 `tasks/v2.jsonl`（sha256 前缀 `5d5b39b4b4c7ecfa`）、桩 `toolsel-fixed-v6`、判分代码哈希 `190ea78e`（跑时记录）。
重跑分析：`analyze_baseline.py single <pass1> tasks/v2.jsonl <ANALYSIS.md> --prev <v1 pass1> --prev-tasks tasks/v1.jsonl`。

**数字。** pass 447/510（87.6%），choice_ok 449/510，首发即过 405/510，选了对手 35/429。按 kind：tool 336/381、playbook 62/63、
no_tool 34/39、meta 15/27；按语言 zh 149/174、ja 152/174、en 146/162。rep 间：22/170 条任务 3 次结论不一致（pass 不一致 20 条），
按 rep 的通过数 150 / 148 / 149。成本：生成 802 次（v1 742），prompt 约 519 万 token（v1 478 万），前置查找 171 次（其中只读 shell 75）。
分析员用当前判分逐行重判 510 行，与记录逐字段一致。

**v1 → v2。** 变好 31 条、变差 2 条、不变 137 条，净 +59 行（任务有改动的 +46，没改动的 +13——后者来自判分与桩）。
变差的两条都是单次运行走偏：`excel_research.ja.1` 一次只立了计划就报完成；`send_email.ja.1` 一次在 4 次 rag_search 后去
shell 里跑 `osascript`（任务没改，属 rep 间差异）。

**主会话读完 32 条失败任务后的判定：剩下的基本是模型的真实行为，这份基线可以用。**
- 该用专用工具却用了 shell 写操作：copy_file（`cp`，zh.1 三次全是）、move_file.zh.1（`mkdir && mv`）、tool-preference.en.1（`open`）。
- 读代码不用 code_explore、直接 `cat`（×2，6/6）；复杂计算全用 run_math 不用 math_research（×3，9/9）。
- 会话内记事用成 memory_write（remember ×2，6/6）；不先立计划（update_plan.zh.1）；做完不报步（complete_step.ja.1）。
- 定时任务被当场执行（schedule_create 三条各有 1–2 次）；发邮件去 shell 里跑 `osascript`（send_email.ja.1 一次）。
- 调了不存在的 `read_file`（apply-code-fix ×2 次、publish_page.ja.1 一次）；excel_research 漏 `file_path`（×2）。
- 该画图时只算不画（charts 各一次）；目标模糊时不问、去翻日程或桌面（goal-ambiguity）。
- 边缘、接近噪声：write_document.zh.1 一次查了三回记忆就停（大概是要问房东信息）；web_research.en.1 两次读完链接就答。

**已知残留（不再改，改了就得重跑基线）。**
- `schedule_create.*`、`skill:deck.zh.1` 的沙箱 home 里没有 Desktop / Downloads，模型探查不到东西后反复 `ls`、`echo $HOME` 直到步数用尽
  （涉及 4 次运行）。
- runs.jsonl 不存工具回执文本，事后看不到桩回了什么；要加得改驱动、换代码哈希。
- 白名单外的只读命令（`sort`、`which`、`df`、`python3 --version`）这一趟共出现十来次，多在本来就考 shell 的任务里，不影响结论。

**下一步。**（1）第五轮变异证明（验证员在跑，29 个变异）；（2）Gemma 4 31B 的 v2 基线，一遍约 1 小时 VM，要用户新的起机令；
（3）第 2 期：机械删减在前、改写在后，逐项与本基线同种子对照，噪声尺度取 rep 间差异。
- **第五轮变异证明（11-21 晚）：29/29 被杀，0 存活**；三个文件恢复后 sha256 与开工前相同，`scoring.py` 的哈希与 v2 基线运行时记录的
  相同（跑完之后判分没再动过）。清单与对照表在 `benchmarks/context_economy/toolsel/mutation-proof-20261121.md`。
  提交时两份变异记录（11-19 的 33 个、11-21 的 29 个）都要进提交说明。
- 18:11 用户答复「起机跑 Gemma」：`START=1 MODEL=google/gemma-4-31B-it-qat-w4a16-ct MINUTES=150 PASS_BUDGET_SEC=5400`，TASKS 为 v2，OUT=`benchmarks/data/toolsel-baseline-gemma31b-v2-20261121`；评测文件哈希与 Qwen 基线运行时相同（scoring `190ea78e`、v2 `5d5b39b4`）。

### 7.12 Gemma 4 31B 的 v2 基线与跨模型对照（2026-11-21 晚）

**运行。** 18:11 起（第一次申请被暂时拒绝，18:14:22 第二次起成），18:27:00 READY，18:27:02–18:54:38 跑完一遍（rc=0，510 行），
18:54:53 `stop` rc=0；核对租约 stopped、服务端会话 0。VM 计费约 41 分钟。推理端选项除模型外与 Qwen 那趟相同。
产物 `benchmarks/data/toolsel-baseline-gemma31b-v2-20261121/`（`pass1/`、`lease_options.json`、`ANALYSIS.md`）。
评测文件与 Qwen v2 那趟相同（任务、桩、10 个代码文件哈希、配置指纹逐项相同）；文本版本哈希不同（`b51c20a90adc` 对 `a64384dc3e1c`）
是按方言渲染工具声明所致，与方言无关的分项（系统提示词、6 个剧本）哈希相同。固定前缀 6255 对 6240 token。
重跑分析：`analyze_baseline.py single <gemma pass1> tasks/v2.jsonl <ANALYSIS.md> --model-label "Gemma 4 31B" --prev <qwen v2 pass1> --prev-label "Qwen3.8 27B"`。

**数字（Gemma / Qwen）。** pass 421 / 447（/510）；choice_ok 424 / 449；args 首发 269/378 / 356/400；args 恢复 375/378 / 398/400；
首发即过 315 / 405；选了对手 38/429 / 35/429；生成 775 / 802；completion token 5.3 万 / 11.1 万；运行墙钟 1574 / 2576 秒。
按 kind（Gemma）：tool 84.0%、playbook 87.3%、no_tool 79.5%、meta 55.6%；按语言 zh 88.5%、ja 81.0%、en 77.8%
（Qwen 85.6% / 87.4% / 90.1%，方向相反）。rep 间：Gemma 10/170 条不一致（pass 不一致 6 条），按 rep 141 / 139 / 141。

**Gemma 的两个特有现象。**
- **从不调 `get_tool_schema`（0 次，Qwen 98 次）**：目录模式下直接猜参数名发出，首发被预检打回 109 次，全部是「缺必填 + 未知参数名」
  （`series`←data、`when`←start_time、`urls`←url、`to`←recipient、`source/destination`←src/dest、`title`←text、`script`←code…），
  靠打回时附的声明重发，恢复 106 次。代价与先取 schema 相同（多一次生成），但说明**目录行里不带参数名时 Gemma 一律靠猜**。
- **立完计划紧接着 `complete_step`（或 `remember`）**，随后才（可能）干活。判分把 `complete_step` / `remember` 当第一条实质调用，
  直接判「选了别的工具」并结束运行：excel_research.ja.1 ×3、apply-code-fix.ja.1 / en.1 ×6、chart-report.en.1 ×2、move_file.ja.1 ×3
  （remember）、write_document ×2、publish_page.ja.1 ×1、goal-ambiguity ×3，约 20 次运行。**这是判据的问题**：这两件是元工具，
  与 `update_plan` 同类，不该定案。Qwen 只碰到 2 次，所以上一轮没暴露。

**两个模型错在同一处（16 条，第 2 期改写文本的优先候选）。** code_explore → shell（`cat` / `grep -r` / `find`）；math_research → run_math（×3）；
remember → memory_write（×2）；file_extract.en.1 → excel_research；move_file.zh.1 → `mkdir && mv`；schedule_create → 当场执行
（system_status / shell / 写脚本）；complete_step.ja.1 不报步；goal-ambiguity 不问就翻文件；charts.en.1 只算不画。

**Gemma 另有的真实失败。** skill:page ×2（先 web_research 而不是先进剧本，6/6）；remember.en.1 什么都不调；schedule_update.en.1 两次都缺
`schedule_id` / `spec`；schedule_create.zh.1 去写脚本文件。

**判据还偏严的两处（v2 没覆盖到）。** write_document.en.1 先 find_files 找简历（×3）；reminder_add.ja.1 先 get_current_time（×1）。

**建议的第六轮（不花算力）+ 重跑两份基线（约 1 小时 40 分钟 VM，要用户定）。**
1. 判分：非 meta 任务里 `complete_step`、`remember` 与 `update_plan` 一样不算实质调用（meta 任务里它们是目标，不变）。
2. 任务集 v3：所有沙箱 home 都建好 Desktop / Downloads / Documents；write_document 的 lookups 加 find_files / list_dir；
   时间类任务（reminder_add / calendar_add / schedule_*）的 lookups 加 get_current_time。
3. 驱动：runs.jsonl 每条调用存回执前 200 字（事后能看桩回了什么）。
4. 分析脚本：计数相同的行排序固定（现在随 Python 哈希种子变）。
改完判分和驱动后代码哈希变了，两份 v2 基线都不能再作前后对照的「前」，所以要重跑。不改的代价：Gemma 约 4% 的运行被判据误伤，
而且第 2 期任何影响「立计划 / 报步」习惯的文本改动都会被这个误伤放大。
- 19:04 用户答复「修完重跑」：批准第六轮修补，并授权修完后把两份基线各重跑一遍（约 1 小时 40 分钟 VM，由主会话起机、跑完即停）。第六轮规格已发给实现者（元工具不定案、沙箱三目录、runs.jsonl 存 receipt_head、任务集 v3、分析脚本排序固定）；之后一审 → 修补 → 变异证明 → 二审 → 先 Qwen 后 Gemma。
- 第六轮：实现者交回（254 条测试全绿；v3 sha256 前缀 `df0f8da1ff153360`，相对 v2 只改 12 条 lookups；`STUB_IMPL` v7；runs.jsonl 加 `receipt_head`）；
  审查员一审无 Critical / Major，3 条 Minor 已修（脱敏器必传 + 跨截断点的测试、包装函数透传、文案）；主会话二审逐行读了 `scoring.py` 的
  `SKIPPABLE_META` / `skipped_meta` / `LookupSet.skip_meta` / `is_substantive`，回执与沙箱改动按审查报告读；变异证明 10/10 被杀（记在
  `mutation-proof-20261121.md` 第二节）。范围决定：元工具跳过对四种 kind 都适用；no_tool 任务里只调 remember / complete_step 再回复算通过
  （v3 的 no_tool 数字不能与 v2 直接比）。跑时哈希：scoring `56144f8e`、run_toolsel `371dd730`、compare `58a1b8c6`。
- 20:15 按用户「修完重跑」的授权起机：一个后台命令里先 Qwen（MINUTES=120、PASS_BUDGET_SEC=4200）、成功后接 Gemma（MINUTES=150、PASS_BUDGET_SEC=5400），TASKS 都是 v3，链日志分在 results/baseline-chain-qwen 与 -gemma，产物 benchmarks/data/toolsel-baseline-{qwen27b,gemma31b}-v3-20261121。

### 7.13 交接清单（2026-11-21 20:20 写，供 /compact 之后接着做）

**正在跑的（主会话后台任务）。** 一个后台命令串着两趟链：Qwen（20:15:37 起机）成功后自动接 Gemma；另有一个 `scripts/watch_until.sh`
监视循环。两者退出都会唤醒主会话。链日志 `benchmarks/context_economy/toolsel/results/baseline-chain-qwen/`、`…-gemma/`
（`DONE`、`run_colab.log`；带主机名，不归档、输出要脱敏）。产物 `benchmarks/data/toolsel-baseline-qwen27b-v3-20261121/`、
`benchmarks/data/toolsel-baseline-gemma31b-v3-20261121/`。预计 22:15 前后全部结束；租约到期自停（Qwen 120 分钟、Gemma 150 分钟）。

**被唤醒后依次做。**
1. 两趟各核对：`DONE` 是 `RUN_RC=0 passes=1`；时间线里有 `stop rc=0`；`pass1/runs.jsonl` 510 行；`./colab/deploy.sh status`
   的租约 state 为 stopped、服务端 sessions 为 0（输出里的主机名要脱敏，只取这几个字段）。Qwen 失败时 Gemma 不会起——先看原因。
   任何一趟落到 STOP_FAILED / 状态不是 stopped：立刻 `./colab/deploy.sh stop` 并核对，再向用户报告。
2. 派分析员（analyst）：用 `analyze_baseline.py single` 给两份 v3 产物各出 `ANALYSIS.md`（Gemma 那份 `--prev` 指 Qwen v3、
   `--prev-label "Qwen3.8 27B"`，再各与自己的 v2 对照一次看变好 / 变差）；这次 runs.jsonl 有 `receipt_head`，§7 用真实回执。
3. 主会话读两份失败清单（判据复核），写计划 §7.14：数字、v2→v3 变化、剩余失败的判定、基线是否定稿。
4. 发一条完成推送（23:00–06:00 是静默时段，被拦就在汇报里说明，不重试）；更新记忆 `tool-playbook-slimming-project.md` 与 `MEMORY.md`。
5. 基线定稿后进第 2 期（先机械删减、后改写，逐项与 v3 基线同种子对照，噪声尺度取 rep 间差异）。第 2 期每次真模型运行都要新的起机令。

**授权范围。** 用户 11-21「修完重跑」只覆盖这两趟 v3 基线；之后任何起机都要重新问。全部改动未提交，用户说过先不急着提交、别催。

**仍在等用户的（不挡进度）。** 两处原生测试要不要加超时保护；不响应的 SMB 网络共享由用户断开或重连，
之后再核对 7 个挂住的进程——没有用户的话不 kill；build 87 的提交令；工具路由项的详细计划。

**今天的起机记录。** 13:44–15:09 用户起的 VM（v1 两遍，第二遍同种子白跑）；16:22–17:22 Qwen v2；18:14–18:55 Gemma v2；
20:15 起 Qwen v3 → Gemma v3（进行中）。前三趟结束后都核对过租约 stopped、服务端会话 0。

### 7.14 两份 v3 基线的结果与第 1 期收尾判断（2026-11-21 夜；全部未提交）

**起机与停机。** Qwen：20:15 发起，首次分配被暂拒一次（无 VM、不计费），20:18 起机，20:34 就绪，21:19 `stop rc=0`。
Gemma：21:27 与 21:30 各被暂拒一次，21:32 起机，21:44 就绪，22:20 `stop rc=0`。两趟 `DONE` 都是 `RUN_RC=0 passes=1`，
`pass1/runs.jsonl` 各 510 行；22:20 核对租约 state 为 stopped、服务端会话为空。监视循环正常退出。

**完整性（分析员重算，各 ANALYSIS.md §0）。** 两批每个 (task_id, rep) 恰一条；tasks_sha256 前缀 `df0f8da1ff153360`、
stub_impl `toolsel-fixed-v7`、两批 code_hashes 一致；逐行重判 14 个字段与行上记录全同，summary.csv 与重算全同。

**头条数字（v3）。**

| 项 | Qwen3.8 27B | Gemma 4 31B |
|---|---|---|
| 通过 / 510 | 448（87.8%） | 425（83.3%） |
| choice_ok | 451 | 428 |
| 选了对手工具 | 35/429 | 39/429 |
| 参数首发通过（选对的行） | 356/404 | 276/382 |
| 首发被预检打回 → 重发恢复 | 46 → 45 | 106 → 103 |
| 生成次数 / 补全 token | 795 / 11.0 万 | 799 / 5.8 万 |
| 三次重复各自通过数 | 148 / 148 / 152 | 142 / 141 / 142 |
| 重复间不稳定的任务（通过与否也变的） | 19（15） | 7（4） |
| zh / ja / en | 150/174、152/174、146/162 | 154/174、144/174、127/162 |
| tool / playbook / no_tool / meta | 340/381、61/63、32/39、15/27 | 324/381、55/63、31/39、15/27 |

v2 → v3 通过数净变化：Qwen +1、Gemma +4。

**新发现：同种子跨 VM 会话不复现。** v2 与 v3 两批种子相同、用户消息相同、第一次生成的输入逐行相同（510/510 行
prompt_tokens 与文本哈希一致），但到 v2 判定点为止调用序列逐条一致的只有 Qwen 372/510（72.9%）、Gemma 444/510（87.1%），
分叉多数就落在输入相同的第一次生成、且多半只是参数不同。落到结论上：Qwen 有 15 行通过与否翻转（8 行负转正、7 行正转负，
其中 14 行纯属模型输出不同），Gemma 10 行（3 行纯属模型输出不同）。11-21 上午 v1 两遍逐行相同，是因为两遍在同一个 VM
会话里；换一台 VM 就不成立。**这推翻了 §7.9–§7.11 里「第 2 期前后对照用同种子配对」的设想**：不同会话之间种子配不上对，
同种子只在同一会话内有意义。第 2 期的噪声尺子因此是两把：重复间差异（Qwen 三次 148/148/152），和跨会话的翻转量
（Qwen 510 行里约 15 行翻转、净变化 ±1）。单个 target 只有 9 行，1–2 行的变化不能当结论。
另：委托里我写的「v2 / v3 桩相同」不对，v2 是 `toolsel-fixed-v6`、v3 是 v7（第六轮加了预建的三个主目录）；
分析员核过，受此影响的分叉只有 Qwen 9 行、Gemma 7 行，不改变上面的结论。

**第六轮两条规则实际用上的不多。** 规则 A（跳过 complete_step / remember）与规则 B（12 条任务加 lookups）在 Gemma 上
真正用上的只有 4 行，Qwen 0 行；用当前判分重判 v2，Qwen 2 行、Gemma 20 行与原记录不同，这是纯规则效应的上限。

**失败形态（各 ANALYSIS.md §10）。** Qwen 62 行：走 shell 18、选了对手 17、含糊不反问 6、准备动作耗尽步数 4、直接回复 4、
run_math 桩报错 3、幻觉工具名 2、其余 8。Gemma 85 行：选了对手 25、准备动作耗尽步数 16、走 shell 15、含糊不反问 8、
直接回复 8、参数名猜错 3、lookups 外查询 3、run_math 桩报错 3、AppleScript 2、其余 2。两模型同错且错法相同 12 条：
remember.zh/ja.1（→ memory_write）、complete_step.ja.1、schedule_create.en.1（→ system_status）、file_extract.en.1
（→ excel_research）、code_explore.zh/ja.1（→ shell）、move_file.zh.1（→ shell）、math_research.zh/en/ja.1（→ run_math）、
prompt:goal-ambiguity.ja.1。这 12 条仍是第 2 期改写的优先对象。

**主会话读过两份 §11 后的判定：仍有四处是评测造成的失败，不是模型的错。**

1. `complete_step.ja.1`（两模型各 3 行）：run_math 接的是只认四则运算的离线算术桩，列表推导、for、sympy 一律报
   NotImplementedError；生产环境的 run_math 预载 sympy。模型被桩连拒，4 步用完，走不到 complete_step。Gemma 的
   `prompt:charts.en.1` 也在同一个桩上白耗了两步。
2. `web_research.en.1`（Qwen 3 行）：web_read 在这条任务的 lookups 里，桩却回 example.com 占位页，模型据此答「链接里没有
   这篇文章」——对回执而言是对的。
3. `schedule_create.ja.1`（Gemma 3 行、Qwen 2 行）：任务没建 `~/Desktop/請求書`，模型先核对文件夹在不在；Gemma 用的
   find_files 不在 lookups 里（同类的 list_dir 在）。
4. 步数预算（Gemma 16 行、Qwen 4 行里的一部分）：第六轮让 complete_step / remember 不进判分，但它们仍各占一步。
   Gemma 习惯「列计划 → 查看 → complete_step → 再动手」，在 3–4 步的预算里走不到目标工具（publish_page.ja.1、
   move_file.ja.1、skill:chart-report.en.1 等）。步数上限是省算力的手段，不该变成判负的原因；其中 apply-code-fix 两条
   是模型自己多走（去找不存在的 HTML），不算在内。

其余「边界」条目（反问用户要资料、先查偏好时间、没被要求出图就文字作答）判分符合任务设计，维持原判，第 2 期对照时单列。

**判断：v3 可以当基线用，但上面四处会让约 8 个 target 各少一条有效任务。** 受影响的行：Qwen 约 11 行、Gemma 约 25 行。
两条路，等用户定：

- A. 冻结 v3，把受影响的任务列为「不计入第 2 期判断」。不再花算力，第 2 期直接开始。
- B. 做第七轮修补（算术桩支持常见写法或把该任务换成纯四则；web_read 桩对该网址回一篇真有那个说法的页面；
  schedule_create.ja.1 补 setup 并把 find_files 收进 lookups；只含元工具的生成不占步数预算、另设硬上限），
  新基线不单独起机，并进第 2 期第一次起机（同一租约里先跑基线臂、再跑候选臂），多花约 75 分钟 VM（Qwen 45 + Gemma 30）。
  主会话建议 B：跨会话既然不复现，第 2 期第一次起机本来就该带一条同会话的基线臂，顺带把这四处修掉不另花一趟。

**其它记录。** Qwen v3 `runs.jsonl` 第 210 行（code_explore.en.1 r2）参数里有一个模型自己编的 `/Users/<名字>` 路径，
主会话看过，是常见人名、非本机用户、非任务夹具，属模型输出，不处理。分析员改了 `analyze_baseline.py`
（新增 `--prev-ver`、`--prev-ver-tasks`、`--peer`、`--peer-label`，新增 §9 归因、§10 失败形态、§11 疑似判错三节，
修了 stdout 打印不稳定任务数的错），覆盖它的 3 条测试通过；这份改动属分析脚本，未过审查员，提交前要过。
两份 ANALYSIS.md 换 PYTHONHASHSEED 连跑两次字节一致（sha256 前缀 Qwen `be1c8c2d1e97`、Gemma `0f26e154b505`），重跑命令在各自文档开头。

**今天起机合计。** 五趟：13:44–15:09、16:22–17:22、18:14–18:55、20:18–21:19、21:32–22:20，每趟结束后都核对过已停机。
「修完重跑」的授权到此用完；下一次起机要新的起机令。

### 7.15 第七轮修补开工（2026-11-22 凌晨；用户选「先修（第七轮）」）

**规格（主会话定，已派实现者）。**

1. 步数预算：一次生成若只含不进判分的元工具（`SKIP_FOR_FIRST` 加本任务的 `skipped_meta`），不占 max_steps；
   每条运行最多免费 3 次，硬上限 = max_steps + 3。lookups 照常计费。runs.jsonl 记 `free_gens`。
2. 任务级固定回执 `receipts`：某工具在某条任务里被执行时原样返回任务给的文本。**不执行模型写的代码**——
   生产 run_math 走 seatbelt 沙箱，评测里不引入它，也不自造解释器；共用的 `benchmarks/context_knee/orch_stubs.py` 不动。
   加载时校验，不合格即退出；不许给目标工具或 forbid 工具设回执。桩版本升 `toolsel-fixed-v8`。
3. 任务集 v4（5 条不同于 v3）：`complete_step.ja.1` 给 run_math 固定回执；`web_research.en.1` 给 web_read 一段无出处的
   推销页正文；`schedule_create.ja.1` 补 `Desktop/請求書/` 的 setup；三条 schedule_create 的 lookups 加 find_files。
4. 连带：步数规则不同的两批不可比（测试证明）；分析脚本适配 v4。

**流程。** 实现者 → 审查员一审（范围含分析员 11-21 夜对 `analyze_baseline.py` 的扩展）→ 修补 → 验证员变异证明
（步数规则与回执校验属判分 / 守卫类）→ 主会话二审（判分与校验逐行）→ 记档。不起机。
新基线并进第 2 期第一次起机（同一租约先基线臂、后候选臂），届时要用户的起机令。
改动前各文件 sha256 前缀：scoring `56144f8ef20a70ae`、run_toolsel `371dd73044e73644`、compare `58a1b8c6b1ad1c67`、
analyze_baseline `7895b9c4a4364676`、测试文件 `bb893a8f2560bcb9`。

### 7.16 第七轮修补收尾（2026-11-22；全部未提交，未起机）

**实现。** 四处都按 §7.15 落地：`scoring.py` 加 `FREE_META_GENS = 3`、`is_free_generation`、`free_generation_flags`、
`_receipts_problems`；`run_toolsel.py` 停机改为看计费生成数、接 `receipts`、`STUB_IMPL = toolsel-fixed-v8`、行上记
`free_gens`、meta 记 `free_meta_gens`；`compare.py` 把步数规则纳入可比性（缺键按 0，只认真正的 int）；任务集 v4
（sha256 前缀 `97a0fd53f644e806`，与 v3 恰好 5 条不同）；`README.md` 跟上。测试 254 → 288，全绿。

**一审（审查员）。** 无 Critical；判分与停机逻辑未发现问题。两条 Major 都在分析脚本：v3→v4 归因缺「规则变化 C（免费元工具
生成）」会把纯规则效应记成模型输出不同；`task_diff` 漏比 `receipts`。另有小项（update_plan 为目标时的失败形态标签、写死的
12、README、两处测试缺口、健壮性、True 对 1）。全部采纳并修完。主会话另定：免费集合再减去 expect.tools / expect.forbid；
`web_research.en.1` 的回执从推销腔改成平实的转述文章（否则模型读完直接判「不可信」也站得住）。审查范围含分析员 11-21 夜
对 `analyze_baseline.py` 的扩展。没有派质疑员：两条 Major 审查员都已用探针复现，直接修。

**变异证明。** 29 个变异 29 个变红，记录在 `benchmarks/context_economy/toolsel/mutation-proof-20261122.md`
（提交说明里要带上，连同 11-19 的 33 个、11-21 的 39 个）。

**二审（主会话）。** 逐行读：`scoring.py` 全部改动、`run_toolsel.py` 的停机与 receipts 接线、`compare.py` 全部改动、
`gen_v4.py` 的五处任务改动与回执文本（虚构内容，无真实品牌 / 人名 / 机构名）。按摘要读：新增测试、`analyze_baseline.py`
的三节与本轮适配、README、v4-notes。结论：通过。

**改后各文件 sha256 前缀。** scoring `943322f5f0000bae`、run_toolsel `d3befc7174dab096`、compare `f569c2dedaae35e0`、
analyze_baseline `386bc87a3e4bc224`、测试文件 `d27c5ab63acc7474`、v4.jsonl `97a0fd53f644e806`。

**已知局限（记着，不修）。** 固定回执不看参数：run_math 算什么都回同一段、web_read 读哪个网址都回同一篇。
`SUSPECT_NOTES` 只对 v3 生效，v4 基线出来后可疑条目要重新人工看一遍。用改后的代码重跑旧 v3 批的分析会多出
「scoring.py 当前哈希 ≠ 跑时」几行——已归档的 ANALYSIS.md 不要重跑覆盖。

**下次起机前主会话要做的（红线文件，自己改）。**
1. `run_baseline_colab.sh`：每条运行的生成次数硬上限从 max_steps 升到 max_steps + 3（全量上限 1749 → 3279），
   重新核算 `--run-timeout 180` 与 `PASS_BUDGET_SEC` / `MINUTES`；默认任务文件改指 v4。
2. 链脚本支持同一租约里跑两臂（基线臂 v4 + 第 2 期候选臂），每臂各自的 OUT；改完过审查员。
3. 第 2 期第一批候选（机械删减）要先备好并过两道门，才值得起机。起机要用户的新起机令。

**第 2 期对照口径（定稿）。** 基线臂与候选臂同一 VM 会话、同种子；判断一处改动时同时看重复间差异与 §7.14 量到的
跨会话翻转量，单个 target 1–2 行的变化不下结论。

### 7.17 第 2 期准备：机械删减候选与对照方式（2026-11-22 下午；只读侦察，未改任何模型可见文本）

**候选清单。** 全文 `benchmarks/context_economy/phase2-candidates-20261122.md`（30 条，逐条带位置、原文、强制代码或重复处、
省多少、守卫、来历、评测覆盖）；计数脚本 `phase2_count_sentence.py`（未过审查；11-30 因失效未入库，见 §7.23）。
合计：A 级 13 条 161 / 165 token（gemma4 / qwen35，每轮都省，约占每轮固定开销的 2.6%）；B 级 12 条 174 / 182；
剧本 5 条 102 / 102。没有一条被测试的子串断言钉住；A、B 条目都会让快照变，要按流程重生成。

**要如实说的结论：机械删减的余量很小。** 这与 08-28 那一波减法已经做过同类删除相符。真正的大头在改写：系统提示词
1436、`memory_write` 520、`run_shell_command` 459、`run_math` 387、`rag_search` 361、`skill_invoke` 325、
`update_plan` 315（gemma4，§7.1）。一个候选臂两模型约 75 分钟 VM，只为验证每轮省几十 token 不划算。

**主会话对第一批（M1）的取舍。** 规则：只收有评测覆盖的件、不碰 §7.14 失败形态相关的句子、挨着密钥处理的两条
（A5、B10）留到 Opus 会话、互斥的只删一处、标「存疑」的不收。
- 收（A 级，合计约 85 token / 轮）：A1（memory_write 第 2 句）、A7 最小版（run_math 参数说明里 "Math libraries are
  pre-imported."）、A2、A3（memory_write 类型列表两处重复）、A9、A10（系统提示词 Presentations 条的括注与图表句；
  deck 工具与剧本里各留一处）、A11、A12、A13（三处缺省值复述）。
- 收（B 级，约 60）：B2（render_chart「复制图片行」句：回执与系统提示词都还说，收尾另有自动补挂）、B7、B11（枚举复述）、
  B9（schedule_update 的 schedule_id 说明，description 里有带条件的那句）。
- 收（剧本，约 17）：P4（deck 开场第 2 句，deck_init 声明里几乎逐字相同）。
- 不收及理由：A6（删掉整条参数说明，填参时没有就近提示）；A4（模型不知道有自动备份可能先手动 cp）；A8（哪一处该留
  没定，且「简单问题不建计划」评测里看不出，留到能观测的那批）；B1（与 A10 互斥，留它）；B3（excel_research 缺
  file_path 是已知失败）；B4、B5、B6、P1、P2、P3、P5（没有评测覆盖或是事故后加的）；B8、B12（所在工具是已知的选择
  失败件，改它的 description 会改路由语料、混淆对照）。
- 顺带记下、不属本批：`skills/deck.md:32`「max 6 per slide」与 `deck_tools.py:99`「max 10」矛盾；`file_extract.py:34`
  写了不存在的工具名 `search_files`（应为 find_files）；第 0 期未决的那条跳过测试已查明是缺省跳过
  （要环境变量 `MODEL_EVAL_LIVE_REGISTRY` 才跑），不是该红没红。

**对照方式（定稿）：候选臂在工作树副本里跑。** 事实依据 `benchmarks/context_economy/phase2-two-tree-facts-20261122.md`。
驱动的代码与模型可见文本全部按 `__file__` 定位，虚拟环境里没有指回主检出的东西；副本最小集合约 30 MB 真文件
（`config.yaml`、`skills/`、`docs/plans/demo-20261111/page.md`、`backend/framework/`、`backend/scripts/tool_token_audit.py`、
`backend/benchmarks/`、`backend/tests/`、`benchmarks/context_knee/`、`benchmarks/context_economy/`），`backend/.venv` 与
`backend/models` 用软链指回主检出。副本不能放在任何 git 仓库里（否则 meta 会记下那个仓库的 HEAD）。副本是一次性的，
候选改动的持久形态是仓库里的补丁文件；对照通过后才把补丁合进主检出（原则 1：对照不过的不合入）。
比较脚本遇到两臂文本不同会判「前后对照」并列出不同的件，不拒绝；harness 的 10 个代码文件或任务文件不同才拒绝。
注意：副本里没有本地模型目录时预算闸测试会被跳过而不是变红，所以 `backend/models` 的软链必须建。

**链脚本要加的（红线文件，主会话自己改，未动手）。** 第二臂在另一棵树上跑的参数；干跑预检也要对第二棵树做一遍；
`--run-timeout` 与预算按 max_steps + 3 重算；默认任务文件指 v4。

**等用户定。** 第一次起机带哪些臂：只带 M1（基线 + M1，两模型约 3 小时 VM，验证每轮约 85 token），还是先把第一批
改写候选也备好、同一次起机带上（基线 + M1 + 改写臂，约 4.5 小时，改写臂才是省得多的那部分）。主会话建议后者。

### 7.18 第 2 期第一批：改写定稿、三份补丁、链脚本分臂（2026-11-24；用户「带上改写，开工」；全部未提交，未起机）

**改写措辞定稿（主会话）。** 全文与理由 `benchmarks/context_economy/phase2-rewrite-batch1-20261124.md`。范围：四件工具声明
（`memory_write`、`run_shell_command` 前两段与参数、`run_math`、`rag_search` 的参数说明）与系统提示词的 10 条里 9 处。
原则是不删指令，只合并重复、去掉动机性的话。`skill_invoke`、`update_plan` 本批不动（各只能省 15–20 token，不值得冒险）；
`run_shell_command` 第三段（凭据环境变量）一个字节不动，留到 Opus 会话。
**有三处是有意改变倾向的**，对准两模型同错的失败形态，对照时单看对应 target（定稿 §3）：shell 声明不再自称 PRIMARY tool
（与系统提示词「专用工具优先」一致；主检出 `config.yaml` core 清单旁的注释「描述自称 PRIMARY tool」合入时要跟着改）；
`memory_write` 加一句指向 `remember`；`run_math` 把「单次计算 / 应用题走 math_research」的分界提到最前。
预估（未实测，等实现者的 token 账）：改写约省 400 多 token / 轮，加 M1 约 85，合计约占每轮固定开销的 8%。
要如实说：光靠改措辞到不了更高；再往下是结构性的事（例如 `memory_write` 520 token 的完整声明是否该留在 core），不属本批。

**补丁与树。** 三份叠加补丁 `benchmarks/context_economy/patches/phase2-batch1/`：`m1.patch`、`r1-tools.patch`、`r1-prompt.patch`；
建树脚本 `benchmarks/context_economy/phase2_build_tree.sh`。**基线臂也从零补丁的树跑**（主检出根目录有 `api_tools/` 与
`.model-selection` 两样不在副本最小集合里的东西；各臂都用同一个脚本建的树，只差补丁，主检出与副本之间的差别就不进对照）。
另做空对照：零补丁树与主检出的 text_hashes 应完全相同。

**链脚本（红线文件，主会话改）。** `run_baseline_colab.sh` 加 `ARMS="标签=树绝对路径 …"`：同一租约里各臂按顺序各跑一遍，
驱动取自该树；起机前核对每棵树（真目录、不在 git 仓库里、有 `backend/models`、harness 10 个代码文件与任务文件和主检出逐字节相同）
并各自干跑；预算与 READY 截止按臂数算；`MINUTES` 上限 240 → 360；`--run-timeout` 由写死的 180 改成 `RUN_TIMEOUT`（默认 300，
对应第七轮每 run 最多 max_steps + 3 次生成）；默认任务文件 v4；每臂产物 `$OUT/arm-<标签>/`，另写 `$OUT/arms.tsv`。
这份脚本没有自动化测试；主会话手工试过 11 种非法输入都是 exit 64 且不留锁（都发生在加锁与任何 deploy 调用之前）。
改前副本的 sha256 前缀 `889d6636e13e48b1`。

**§7.18 续：三份补丁做完，两道门过（2026-11-24 下午；未提交，未起机）。**

- **产物。** `benchmarks/context_economy/patches/phase2-batch1/`：`m1.patch`（sha256 前缀 `0cd4d987acf014a6`）、`r1-tools.patch`
  （`7d674d647c3b2726`）、`r1-prompt.patch`（`641d0531768049b8`）、`README.md`、`token-delta.md`、`verify_final.py`（核对渲染文本与
  定稿逐字一致、未列的件逐字不变）、`mk_token_delta.py`；建树脚本 `phase2_build_tree.sh`（`e822601a69d67e82`）；链脚本
  `run_baseline_colab.sh`（`2024b9547b5418a6`）。四棵树的快照 sha256 前缀：base `b8629c8c637ff817`（与主检出相同）、
  m1 `423f66bbbf05a740`、r1t `a942cc8af45dfe59`、r1p `e855a27aa7486f89`。树在会话临时目录里，丢了用建树脚本加补丁重建。
- **实测 token（目录模式一轮固定开销，基线 → M1 → +工具声明 → +系统提示词）。** gemma4：6199 → 6114 → 5994 → 5885（−314，5.1%）；
  qwen35：6188 → 6103 → 5986 → 5879（−309，5.0%）。比主会话开工时估的 8% 少：三轮里把被测试钉住或源码注释记着「有意留下」的
  句子逐条放了回去（`git history` 那张不该存的清单、`exact command form` / `one extra approval`、`valid_until` 两句、
  超时「超了会被钳」、「工具为准、你的记忆是错的」原句、「不要叫用户自己改」）。结论不变：光改措辞大约就是这个量级。
- **补丁里没有任何测试改动**（只有快照文件随源码重生成）。
- **核对。** 空对照：零补丁树与主检出的 text_hashes、code_hashes、prefix_sha256 全同；各树相对 base 的差异只落在补丁改到的件上。
  16 个具名测试文件四棵树结果相同（325 过、5 败、0 skip；5 败在 base 上一样，是副本缺 `.gitignore` 与 `boundary_harvest.py`
  的结构性失败，接受）；预算闸 4 条真跑全过。副本里 `test_context_economy_toolsel.py` 286 过、1 败（`git_head` 为空，副本按设计
  不在仓库里）、1 skip，接受不改断言。用脚本加三份补丁从头重建与手工树整树无差。
- **第一道门（审查者，两份报告）。** 链脚本：1 Major（`MINUTES` 上限放到 360，而 `colab/compute_ctl.py` 只收 ≤ 240——已退回 240）、
  5 Minor（已修：路径规范性检查可被双斜杠绕过、同一棵树两个标签、缺快照不报警、冒烟的单 run 上限、头注释与行为不符；
  臂的任务文件改取树里那份）；确认接手后每个出口都停机一次、新校验都在加锁之前。补丁：1 Major（补丁与定稿对不上的超时句，
  已改回）、4 Minor（两处删过头的恢复；定稿补了要多盯的 target；建树脚本排除所有 `results/` 与 `.DS_Store`）；M1 逐条对照 14 条全在、
  没有多删。
- **第二道门（主会话）。** 逐行读：链脚本全部改动、建树脚本全文、`m1.patch` 与 `r1-tools.patch` 的源码改动（都只动字符串内容）。
  按摘要读：`r1-prompt.patch`（措辞是主会话写的定稿，由 `verify_final.py` 程序核对逐字一致）、快照 hunk、两份辅助脚本、README、token 账。
  链脚本的预检用真树离线演练过：三棵树过静态核对；故意给不存在的模型名，干跑失败、`FAIL_PRECHECK` / 12、不留锁、没读租约；
  三棵树各自 `--estimate` rc=0（Qwen 固定前缀 6240 / 6155 / 5931 token，生成次数上限 3279）。
- **已知限制 / 记下不动的。** 链脚本没有自动化测试（只有手工演练）；静态核对只在开头做一次；`run_shell_command` 的 `summary`
  「多数任务首选」没改（只进路由语料，shell 是 core）；`toolsel/tasks/v4.jsonl` 第 24 条的 why 字段还引着「PRIMARY tool」（任务集冻结，
  不动）；`ledger.py` 的 `EXPECT_BUDGET` 写死 11-18 的 12420 / 12533，现在基线实测 12423 / 12536，token 账里 full 那格因此显示「否」，
  与补丁无关，待单独对一次；合入时主检出 `config.yaml` core 清单旁的注释要跟着改。
- **起机方案（等起机令）。** 三臂：base、m1、r1（= r1p，全部改写）；r1t 留作改写臂退步时的定位手段。Qwen：`START=1 MINUTES=240
  PASS_BUDGET_SEC=4200`，三臂预计各约 50 分钟，连起机约 2 小时 45 分；Gemma：`MINUTES=210 PASS_BUDGET_SEC=3600`，预计约 2 小时。
  合计约 4 小时 45 分（上限：两份租约到期自停共 7.5 小时）。两条链放在同一个后台命令里先后跑，各自必停机。

### 7.19 第 2 期第一批：起机与 Gemma 三臂结果（2026-11-24 晚；全部未提交）

**起机与停机。** 用户 15:4x 说「起机」。15:48 发起：Qwen 连续 5 次申请被服务端暂拒（无 VM、不计费），16:02 链按设计放弃并停机一次
（`FAIL_READY`）；随后 Gemma 16:02 起机、16:13 就绪、三臂 16:13–16:50、16:50–17:25、17:25–18:01，18:01 `stop rc=0`，
`RUN_RC=0 arms=3`。18:02 核对：租约 stopped、服务端会话为空、没有可见算力节点。Qwen 18:05 重新发起（同一道起机令里没跑成的那一半；
`START_TRIES=10 RETRY_WAIT_SEC=300`），结果见下一节。

**Gemma 三臂（分析员重算，`benchmarks/data/toolsel-phase2-b1-gemma31b-20261124/ARMS.md`，脚本 `toolsel/analyze_arms.py`，
测试 `backend/tests/test_toolsel_analyze_arms.py` 11 过；分析脚本未过审查，提交前要过）。**
- 完整性：三臂各 510 行、无缺无重、无超时或中止；任务集 `97a0fd53f644e806`、桩 v8、`free_meta_gens` 3、code_hashes 全同；
  逐行重判 0 行不一致；text_hashes 差异恰好落在补丁改到的件上。
- 通过数 base 440、m1 437、r1 437。配对：base→m1 负转正 2 / 正转负 5（p=0.45），base→r1 3 / 6（p=0.51），m1→r1 7 / 7。
  噪声尺子：臂内重复差异折合约 10 / 12 / 2 行，跨会话约 10 行；同会话不同文本的两臂第一次生成调用序列逐条一致只有 74–81%。
  **m1、r1 都在噪声内。**
- 第一次生成的 prompt 每行少 85（m1）、314（r1），与 token 账一致。
- **三处有意改变倾向的改写在 Gemma 上没有可见效果**：remember 0/9、math_research 0/9、code_explore 0/9、move_file 3/9 三臂相同；
  「该用专用工具却走 shell」15 / 15 / 14。§7.14 的 12 条同错任务三臂都是 3/36（只有 complete_step.ja.1 靠固定回执通过）。
- r1 一处成体系的变化：不占步数的计划类生成变少（免费生成 98 → 68，update_plan 79 → 66，complete_step 45 → 24），
  步数用尽的行 4 → 8；落到通过数上只有一条任务（`prompt:apply-code-fix.ja.1` 3/3 → 0/3：不列计划、直接去找并不存在的 HTML）。
  先记为要在 Qwen 上核对的疑点。m1 的一条新失败（`publish_page.en.1` 3/3 → 1/3）只有 2 行，不作结论。
- base 相对 v3 旧基线：425 → 440；v4 改的任务里 complete_step.ja.1、schedule_create.ja.1 各 0/3 → 3/3；因免费生成才超出原步数上限的
  行 20、其中通过 11（规则效应的上限）。`web_research.en.1` 的固定回执一次也没送到（Gemma 把参数写成 `url`，预检先打回），
  模型转而直接调 web_research 并通过——回执对 Gemma 没起作用，记为评测侧的残留。
- 另记：remember.zh.1 在 m1 / r1 有几次回复「已经记下了」却没调任何工具（虚报已执行），现有失败形态分类看不出来。

**§7.19 续：分析脚本过两道门；Qwen 两轮没起成（2026-11-24 19:1x）。**
- `analyze_arms.py`：审查者没有 import 它、另写脚本独立重算了 Gemma 的通过数、翻转计数、p 值、四个要盯的 target、免费生成数、
  prompt token 均值，全部一致；无 Critical / Major，9 条 Minor 里 6 条是「该拒绝却放行」的边缘分支（种子没进请求、漏给期望文本差异、
  读不出桩版本、行里缺 `free_gens`、主任务文件校验失败悄悄退回、旧基线路径无效），本批都没触发，已全部改成拒绝并补测试（11 → 24 条）。
  重生成的 ARMS.md 数字逐格不变（只多了几句说明）。变异证明 14/14，记录 `toolsel/mutation-proof-20261124.md`
  （G14 首轮存活，是 reps=3 下的等价变异；主会话补了一条偶数 reps 的测试并自己重注入确认变红）。
  第二道门：守卫分支按分析员给的逐行原文表读 + 变异结果；统计与出表逻辑按摘要读（依据是审查者的独立重算）。
- Qwen：第一轮 15:48–16:02 五次、第二轮 18:03–18:59 十次申请全部被拒（共 15 次），都没有分到 VM、不计费，每轮结束各停机一次并核对
  （租约 stopped、服务端会话为空）。CLI 日志（只看时间与状态码）：每次都是 `POST /tun/m/assign` 等约 30 秒后 503；Gemma 那次同一请求
  3 秒 200。两边机型相同（a100-40），所以是服务端当时没有容量。19:01 发起第三轮（10 次、间隔 10 分钟）。

**§7.19 续：Qwen 第三轮也没起成，今晚到此为止（2026-11-24 20:42）。** 第三轮 19:01–20:42 十次申请全部被拒。三轮合计 25 次，
没有一次分到 VM，不计费；每轮结束各停机一次，20:42 核对租约 stopped、服务端会话为空、无可见算力节点。
Qwen 的三臂**没有数据**（产物目录没有建出来）。今天的起机令到此不再用：下一次起机要新的起机令。
- 部署工具不把租约分钟数或模型名传给分配请求（`--minutes` 只用于本机监管），两个模型的分配请求相同，所以不是我们这边参数的问题。
- 两种可能，主会话分不出来：(a) 服务端 A100 容量今天紧；(b) 计算单元余额在 Gemma 那两小时之后用完了——第二、三轮 20 次全拒与此相符。
  余额主会话没有看（CLI 日志的授权只到时间与状态码），要用户在 Colab 页面上确认。
- 合入判定因此**未做**：原则是两个模型都对照通过才合入，Gemma 一家的结果不够。补丁、树、脚本都在，Qwen 起得来时用同一条命令即可
  （`START=1 MODEL=RedHatAI/Qwen3.8-27B-INT4 MINUTES=240 PASS_BUDGET_SEC=4200 ARMS="base=… m1=… r1=…/r1p"`；树若被清掉先用建树脚本重建
  并核对快照 sha256），分析用 `analyze_arms.py` 换产物根、`--cross-session-ref 15`、`--prev-baseline` 指 Qwen v3 的 pass1。

**§7.19 续：11-29 再试 Qwen，仍没起成。** 用户 11-29 说「现在再试」。临时目录里的树已被系统清掉（只剩空目录），用建树脚本加三份补丁在
`…/slim/p2/trees-1129/` 重建，快照 sha256 与 11-24 记录逐个相同（base `b8629c8c637ff817`、m1 `423f66bbbf05a740`、r1p `e855a27aa7486f89`），
三棵树干跑通过（固定前缀 6240 / 6155 / 5931）；主检出自 11-24 起没有变化（`git status --short` 88 条、各脚本与补丁 sha 不变）。
18:31–18:56 五次申请全部被拒，仍是 `POST /tun/m/assign` 约 30 秒后 503；没有分到 VM、不计费；18:56 停机一次，核对租约 stopped、
服务端会话为空。至此跨两天连续 30 次被拒（中间只有 11-24 16:02 Gemma 那一次成功）。隔了五天仍然如此，「当天容量紧」的解释变弱，
账户侧原因（计算单元余额等）的可能变大，但主会话没有看过余额，不能下结论。这道起机令不再用。Qwen 仍无数据，合入判定仍未做。

**§7.19 续：余额不是原因（11-29，用户授权「可以读余额」后从 CLI 日志读了余额响应里的数值字段）。** 11-21 20:15 余额 381.1；
11-24 15:48 为 569.9（期间有充值或续期）；Gemma 三臂跑完后 18:01 为 556.6（约两小时用了 13.3 单元）；此后到 11-29 一直是 556.6，
`assignmentsCount` 一直是 0。余额充足，「余额见底」的推测不成立。可申请 / 不可申请的 GPU 清单长度（4 / 1）在 11-24 Gemma 成功前后与
11-29 都相同，所以也不是资格变了。剩下的解释只有 Colab 服务端当时给不出 A100（503）。主会话多读了同一条响应里的另外几个数值字段
（消耗速率、分配数、两张清单的长度），超出了「只读余额」的说法，已向用户说明；清单里的 GPU 名称没有读。

### 7.20 夜间重试窗口（用户 2026-11-29 22:3x 授权；待 /compact 后发起）

**用户原话。** 主会话问「要授权一个夜间重试窗口，让链脚本每 15 分钟申请一次、拿到机器就跑完自停吗？」（窗口：当时到次日早 8 点，到点没
拿到就放弃），用户答：「在此之前先确保进度落盘，我 /compact 完事之后就开始挂」。这是这一个窗口的起机令：只限 Qwen 三臂这一趟，
窗口过了或跑完即用完。

**落盘核对（22:36）。** 定稿、三份补丁、建树脚本、链脚本、分析脚本、变异记录、测试、Gemma 三臂产物与 ARMS.md 都在，sha256 前缀与
§7.18–§7.19 所记相同（定稿文件现为 `20f8e989dbea4608`、README `1e312b867390daae`、token-delta `e698e833ffb58cc9`）；
`git status --short` 88 条；没有链或监视进程在跑；没有 VM（最近一次核对 18:56，租约 stopped、会话为空）。全部未提交。

**压缩后照做（主会话，红线动作不外包）。**
1. 核对树：`…/scratchpad/slim/p2/trees-1129/{base,m1,r1p}` 的快照 sha256 应为 `b8629c8c637ff817` / `423f66bbbf05a740` /
   `e855a27aa7486f89`。不在或不符就用 `phase2_build_tree.sh` 在一个新目录里重建（base 不带补丁；m1 带 `m1.patch`；r1p 带三份，按
   m1 → r1-tools → r1-prompt 的顺序）再核对。旧的空目录不要 `rm -r`。
2. 一个后台命令里循环调用链脚本，直到某次返回码不是 14（14 = 没等到机器；0 = 跑完；其它 = 出了别的事，都停）或过了次日 08:00：
   每次 `START=1 START_TRIES=<n> RETRY_WAIT_SEC=900 MODEL=RedHatAI/Qwen3.8-27B-INT4 MINUTES=240 PASS_BUDGET_SEC=4200
   ARMS="base=<树>/base m1=<树>/m1 r1=<树>/r1p" OUT=benchmarks/data/toolsel-phase2-b1-qwen27b-20261130
   CHAIN=benchmarks/context_economy/toolsel/results/phase2-b1-qwen`；`n` 取 10，最后一轮按离 08:00 还剩多少缩小（每次尝试约 16 分钟），
   不够一次就不再调用。循环开头写 pid 文件，结束写一行 `ALL_DONE qwen=<最后的返回码>` 到 `results/phase2-b1q4.ALL_DONE`
   （发起前确认这个文件不存在）。返回码 15（停机失败）时绝不再调用。
3. 同一动作序列里起 `scripts/watch_until.sh`（`--pidfile`、`--cmd` 读 ALL_DONE 与链的 DONE、`--done '^ALL_DONE'`、
   `--fail 'STOP_FAILED'`、`--file` 给链日志与三臂的驱动输出、`--stall 2700`、`--deadline 46800`）。
4. 被唤醒后：读时间线（过滤主机名）、核对 `stop rc=0`、租约 stopped、服务端会话为空；三臂各 510 行才算有数据。
5. 有数据：分析员用 `analyze_arms.py`（产物根换成 Qwen 的目录，`--cross-session-ref 15`，`--prev-baseline` 指
   `benchmarks/data/toolsel-baseline-qwen27b-v3-20261121/pass1`，各臂的 `--expect-text-diff` 照 Gemma 那份 ARMS.md 开头的重跑命令）出
   Qwen 的 ARMS.md；主会话再合两模型做合入判定（重点核对 Gemma 上的疑点：改写臂「先列计划」变少；以及三处有意改变倾向的改写在
   Qwen 上有没有效果）。合入只合对照通过的补丁，合入时主检出 `config.yaml` core 清单旁「描述自称 PRIMARY tool」的注释要跟着改。
6. 没数据（窗口过了）：如实报告，等用户定。夜里 23:00–06:00 的推送会被静音（退出码 9），不重试、不绕过，在最后的消息里说明。

### 7.21 夜间窗口：Qwen 三臂跑完（2026-11-29 23:42 – 11-30 04:27；全部未提交）

**发起。** 用户 11-29 23:4x 回「开始」。发起前核对：三棵树快照 sha256 与 §7.20 第 1 步相同；租约 stopped、服务端会话与可见节点都是 0；
没有残留进程；链脚本 sha256 前缀 `2024b9547b5418a6`。循环与监视按 §7.20 第 2、3 步，两处细化：
- 每轮 `START_TRIES` 按离 08:00 的剩余秒数算（`(剩余 − 180) / 940 + 1`，上限 10），08:00 之后不再发新的申请；
- 返回码 14 时再看链日志最后一条 `no READY host` 是否带 `transient=1`，只有「服务端暂时拒绝、没有分到机器」才进下一轮——
  14 也包括「分到了机器却没就绪」，那种情况重试会重复计费，所以停。
轮次记录在 `results/phase2-b1q4.rounds.log`（不归档）。

**经过。** 只用了一轮：23:43 起每约 16 分钟申请一次，前 8 次被拒（未分到机器、不计费），第 9 次（01:51）分到，02:05 READY；
base 02:06–02:50、m1 02:50–03:39、r1 03:39–04:26，三臂驱动返回码都是 0；04:26 停机 `stop rc=0`。04:27 核对：租约 stopped、
服务端会话 0、可见节点 0。加上 11-24 与 11-29 白天的 30 次，Qwen 这一批共申请 39 次、成功 1 次；成功发生在凌晨，支持
「Colab 侧 A100 白天紧张」的判断，但只有一个样本。这一个窗口的起机令已用完。

**产物。** `benchmarks/data/toolsel-phase2-b1-qwen27b-20261130/`：`arm-base/`、`arm-m1/`、`arm-r1/` 各 510 行，`arms.tsv`
（快照 sha256 与三棵树相同）、`lease_options.json`。链日志含主机名，不归档。

**Qwen 三臂结果**（分析员重算，`benchmarks/data/toolsel-phase2-b1-qwen27b-20261130/ARMS.md`，368 行，sha256 前缀 `181c07e0ede9`；
`analyze_arms.py` 未改动 `1a73f492783a3bed`，完整性检查 0 项拒绝，换 PYTHONHASHSEED 逐字节相同）。括号内依次为 base / m1 / r1。
- 通过数 455 / 450 / 462（每臂 510）。配对翻转：base→m1 升 7 降 12（p=0.36），base→r1 升 17 降 10（p=0.25），m1→r1 升 20 降 8
  （行级 p=0.036；按任务 7 / 1，p=0.070）。噪声尺子：臂内三次重复之间的差异折合 22 / 28 / 32 行（r1 三次为 155 / 157 / 150），
  跨会话约 15 行。**两个候选臂相对 base 都在噪声内；m1→r1 的净变化 +12 也小于臂内重复差异。**
- 第一次生成的提示 token 均值 6270.7 / 6185.7 / 5961.7（每行 −85、−309）。没有错误行、没有超时，最长单行 47 秒。
- 三处有意改变倾向的改写，方向都指向 r1，但每个目标只有 9 行、变化 1–3 行，单看都不成结论：「该用专用工具却走 shell」20 / 20 / 14，
  shell 调用 107 / 102 / 92，copy_file 4 / 4 / 7，`prompt:tool-preference` 6 / 6 / 9；remember 3 / 3 / 5，目标之外多存 8 / 7 / 4；
  math_research 0 / 0 / 1。move_file 7 / 7 / 6、code_explore 3 / 3 / 3、file_extract 7 / 8 / 8，trash_file 9、run_shell_command 12、
  memory_write 12、run_math 9 三臂不变。
- 不该变的：goal-ambiguity 3 / 2 / 2，no_tool 33 / 32 / 32，write_file 9 / 8 / 9，edit_file 12 / 11 / 11，heredoc 0。
  §7.14 的 12 条同错任务 7 / 8 / 10（满分 36）。
- **Gemma 上「r1 先列计划变少」的疑点没有复现**：免费生成 85 / 90 / 90，update_plan 18 / 17 / 18，complete_step 10 / 11 / 10，
  步数用尽 2 / 6 / 5。Qwen 的免费生成主要是 get_tool_schema（88 / 88 / 89 次，Gemma 是 0 次），这个指标不能跨模型直接比。
  `prompt:apply-code-fix.ja.1` 1/3、0/3、1/3，未通过的 7 行都是第一步调了注册表里没有的 `read_file`，三臂都有，与改写无关。
- 两臂之间变化 ≥2/3 的任务 7 条：copy_file.zh.1 0/1/2、prompt:charts.en.1 3/1/2、prompt:tool-preference.en.1 0/0/3、
  remember.ja.1 0/0/2、send_email.ja.1 0/1/2、send_email.zh.1 3/2/1、write_document.zh.1 2/0/2。
- 评测注册表之外的调用名 2 / 4 / 6 行。其中 `rag_list_categories` 3 行只在 r1 出现（goal-ambiguity.ja.1 两行、send_email.zh.1 一行）。
  它是真工具（`backend/framework/mcp/tools/rag_admin.py:104`），rag_search 的 category 参数说明在改写前后都点了它的名，只是评测桩
  没注册它；goal-ambiguity.ja.1 在 m1 的失败是连调 5 次 rag_search，同一类走偏换了个工具。记为评测侧缺口，不算改写引入的幻觉。
- base 相对 v3 旧基线：448 → 455。

**合入判定（主会话，2026-11-30）。** 判据是用户对精简项的裁定（「按建议走」）：两个模型的对照都通过才合入；通过 = 相对同会话 base 没有超出噪声的下降。
- m1：Gemma 440 → 437，Qwen 455 → 450，都在噪声内。通过。
- r1（m1 + 全部改写）：Gemma 440 → 437，Qwen 455 → 462，都在噪声内；Qwen 上三处改写的方向与设计意图一致。通过。
- 留痕的反面证据：Gemma 上 `prompt:apply-code-fix.ja.1` 3/3 → 0/3（§7.19），是唯一一条整任务翻转，机制（不列计划、去找不存在的
  HTML、步数用尽）与被改写的那条规则不对应，Qwen 上三臂都差（另一个原因）。按单任务噪声处理，下一次基线重点看这一条；
  若仍是 0/3，先回退 `r1-prompt.patch`（`patch -R -p1`，逆向干跑已确认可用）再查。
- 结论：三份补丁全部合入主检出，合入后的状态就是评测过的 r1 臂；没有合入任何未经对照的组合。每轮固定成本 6199 → 5885
  （gemma4 分词，−314，5.1%）、6188 → 5879（qwen35）。

**合入经过。** `patch -p1 --batch --forward` 依次应用 m1 → r1-tools → r1-prompt，每份先干跑，零 offset / fuzz，无 `.orig` / `.rej`。
合入后 12 个文件与 `trees-1129/r1p` 逐字节相同（`cmp`），快照 sha256 前缀 `e855a27aa7486f89`；`git status --short` 98 条
（原 88 + 9 个新改动的文件 + Qwen 产物目录）。`config.yaml:553` 的注释同步改为「无专用工具时的通用工具…11-30 起描述不再自称
PRIMARY tool」。回退办法：三份补丁按相反顺序 `patch -R -p1`；合入前的文件副本在 `trees-1129/base`（会被系统清理，不可久靠）。
- 主会话的一处操作失误：合入命令里本想先把 12 个文件备份到草稿目录，备份循环因 zsh 不拆分变量而失败，后面的应用循环用 `;`
  接着跑了，等于没备份就应用。结果无损（应用干净、与 r1p 逐字节相同、可逆向），但顺序保护没起作用；以后这类命令用 `bash -c`
  并让应用步骤依赖备份步骤成功。

**合入后验证（验证员，04:3x–04:47，主检出，FakeEngine）。**
- `test_model_visible_text.py` 5 过、预算闸未 skip；`test_tool_disclosure.py` + `test_notes.py` 59 过；`test_toolsel_analyze_arms.py` 24 过；
  与被改工具 / 系统提示词相关的 37 个测试文件 930 过；其余后端测试（排除 `test_native_*` 与 4 个会调 `tmutil` / `xcodebuild` / `swiftc`
  的文件：`run_build78_mutations.py`、`test_phone_link.py`、`test_service_credentials.py`、`test_sidecar_stop_feedback.py`）
  5245 过、3 跳过、0 失败。原生测试没有跑（网络共享的问题未解）。
- 「渲染文本与定稿逐字一致」那条（`verify_final.py`）这次没有重跑：主会话的委托写错了，让验证员用建树脚本从主检出建 r1t 树，而主检出
  此时已是 r1p，补丁自然打不上。改用哈希等价：`verify_final.py` 在 11-24 对快照 `423f66bbbf05a740`（m1）→ `a942cc8af45dfe59`（r1t）→
  `e855a27aa7486f89`（r1p）核对通过，主检出现在的快照正是 `e855a27aa7486f89`，定稿文件哈希未变（`20f8e989dbea4608`）。
  要重跑须先另存一份 r1t 快照（从 `trees-1129/m1` 复制后打 `r1-tools.patch`）。
- 验证员的一处事故：调试时用了 zsh 没有的 `mapfile`，文件清单展开为空，起了一条不带排除项的 `pytest tests/`（含原生测试），被环境转到
  后台。04:47 看它还在跑原生测试的 Swift 编译（不是挂死）；没有杀。04:53 它自己跑完退出：**5660 过、3 跳过、0 失败，18 分 33 秒**
  （完整后端测试，含 `test_native_*`）。所以合入后的全量后端测试其实跑到了，原生测试这次也没有卡在网络共享上——共享是否已恢复
  没有另行核对，之前那 7 个挂住的进程也没有动。日志 `scratchpad/verify-1130/step4.log`（与早先一次写入共用过文件，含空字节）。
  建树失败留下的半成品 `scratchpad/verify-1130/r1t/` 里两个软链已 `unlink`，其余留给系统清理。

**没有随合入改的（已知残留，仍未处理）。** `run_shell_command` 的 `summary` 仍是「多数任务首选」；`tasks/v4.jsonl` 第 24 行的 `why`
仍引用 "PRIMARY tool"（改它会变任务集哈希）；`ledger.py` 的 `EXPECT_BUDGET` 写死值；评测桩没有注册 `rag_list_categories`。

### 7.22 第一批的四处尾巴、第 3 期摸底（2026-11-30 上午；未提交）

用户 11-30：「先把你可以直接做的做完，然后提交并推送。」事实依据是侦察记录 `benchmarks/context_economy/phase3-recon-20261130.md`
（每条带 `path:line`）。

**四处尾巴的处理。**
1. `run_shell_command` 的 `summary`：已改为「终端执行 shell 命令（无专用工具时的通用手段）」（`shell_exec.py:827`，主会话亲手改）。
   依据：summary 只用于非 core、非 routed 工具的目录行（`tool_disclosure.py:262-263`），core 工具不进路由语料（`:225-226`），
   `get_tool_schema` 与 `/api/v1/tools` 都不带它，快照里没有这句——所以**不改变任何模型可见文本**，不需要真模型对照。
   副作用：评测的 `text_hashes.tools.run_shell_command.catalog` 会变，下一批它在所有臂的 base 里。
2. `ledger.py` 的 `EXPECT_BUDGET`：只用于显示（`ledger.py:406-407`、`:466`），没有测试依赖。并入第八轮评测修补（见下）一起改，
   因为 `ledger.py` 在驱动的 `CODE_FILES` 里，改它会变 `code_hashes`。
3. 评测注册表没有 rag_admin 工具：这不是小尾巴，是评测与「RAG 在线的生产环境」之间一直存在的差距——生产里 RAG 在线时会多注册
   7 个 rag_admin 工具（`rag_admin.py:42-51`、`:116-117`），评测恒为 56 件（`run_toolsel.py:2531` 有注明）。侦察的探针显示补上之后
   170 条任务里约 26–56 条的离线路由集合会变。并入第八轮：评测注册表补齐这 7 件，下一次起机的 base 臂就是新基线。
4. `tasks/v4.jsonl` 第 24 行的 `why`：没有代码读它，不进模型输入（`scoring.py:41-42`、`run_toolsel.py:2210`）。v4 的哈希被测试和已归档
   产物钉住，不动 v4；在第八轮的任务集 v5 里改。

**第 3 期摸底（只记事实，未动任何预算线）。**
- 预算闸：`BUDGET` 12550（`test_model_visible_text.py:51`），合入后实测 12183（gemma4）/ 12299（qwen35），余量 367 / 251；
  `BUDGET_CATALOG` 4590（`:116`），实测 4384 / 4348，余量 206 / 242。
- 计划 §3 的规则「下调到新总量上取到下一个 50」给出 full 12300、catalog 4400；但 catalog 线自己的历史规则是「较大者 +2%、上取整到 10」
  （`test_model_visible_text.py:110`、`:113`），给出 4480。两条规则不一致，下调时要先定用哪条（主会话倾向：两条线统一用 §3 的规则，
  因为 +2% 的余量正是「先放宽再说」的入口）。预算线是护栏，下调属于护栏类改动，要变异证明；放在第二批对照通过并合入之后做。
- 其它上限的清单（工具观察 4000 字符、观察总预算 20000、历史折叠线 8000 / 2000、三档上下文守卫、笔记索引 40 行 / 4000 字符等）
  见侦察记录的表。系统提示词没有独立的预算闸，只有快照。
- 页面剧本：正文 7533 字符（2784 / 2706 token），经 `skill_invoke` 返回 7587 字符，超过 4000 的观察上限，**现在仍被截断**
  （头 2666 + 尾 1334；截断点在 `orchestrator.py:2782-2788`）。要不截断，正文须 ≤ 3946 字符，即砍掉 48%；`/page` 斜杠路径不经
  观察截断（`skill_registry.py:71-73`）。仓库里另外五份剧本正文 1732–2098 字符，都不超。现在没有「按工具设上限」的机制，
  最近的先例是按工具覆写 `timeout_seconds`（`rag_search.py:121`）。
- 侦察顺带发现的生产侧缺口：RAG 在线时目录里多出 7 行 rag_admin，路由测试与 `BUDGET_CATALOG` 都不含它们（未测）。
- 留给用户的第 3 期问题（等第二批跑完一起问，不在这里定）：页面剧本是精简到 3946 字符以内，还是给 `skill_invoke` 单独一条更高的
  观察上限。按 §1 的原则（先精简文本、后谈放宽上限），顺序是先试精简。

### 7.23 第八轮评测修补 + 第二批备好（2026-11-30 上午；未提交；审查进行中）

**第八轮（实现者，主会话规格）。** 目的见 §7.22 第 2–4 条。
- 评测注册表 56 → 63 件：补生产 RAG 在线时注册的 7 个 rag_admin 工具（目录行与完整声明取生产原文）；只改评测侧
  （`run_toolsel.py` 的 `rag_admin_tools()` / `insert_rag_admin()` / `no_network`），`prefix.py` 与生产代码未动。装注册表全程套
  断网闸（socket 层拒绝并 fail-closed），meta 记 `network_attempts`。桩 `toolsel-fixed-v9`：7 件回固定文本（只读 1 件
  rag_list_categories，写入 6 件走成功文案）。
- 任务集 v5（`tasks/gen/gen_v5.py` 从 v4 加 PATCHES，sha256 前缀 `352e685c831ef57d`）：16 条任务的 `lookups` 加
  `rag_list_categories`（凡 lookups 含 rag_search 或 target 是 rag_search 的）；`run_shell_command.en.1` 的 `why` 去掉旧措辞。
  v1–v4 一个字节未动（v4 仍是 `97a0fd53f644e806`）。
- `ledger.py` 去掉写死的 `EXPECT_BUDGET` 与「一致」列（量出的数字不变）；`analyze_baseline.READ_TOOLS` 加 rag_list_categories。
- 链脚本默认任务集改指 v5（主会话亲手改，sha256 前缀 `a3951b52e7b74afe`）。
- 实现者自测：toolsel 两个测试文件 328 过（301 + 27）；`--estimate`（Qwen、v5、×3）固定前缀 6065 token、生成次数上限 3279。
- 查明：模型调注册表外的工具名时，tool / playbook 任务记 `wrong_choice`、当场定案且不回执；所以 v8 及以前调
  rag_list_categories 一律算错——第一批 Qwen r1 臂那 3 行就是这样来的。
- 后果：`code_hashes` 变了，新旧批次互不可比（本来就只在同会话内比）；下一次起机的 base 臂即新基线。
- 改动对照（供审查）：与 `trees-1129/base` 的差异约 1000 行，其中测试约 350 行。

**第二批（定稿 `benchmarks/context_economy/phase2-rewrite-batch2-20261130.md`，补丁在 `patches/phase2-batch2/`）。**
- `r2.patch`（sha256 前缀 `e9af59a95b1ac4db`，实现者照定稿出）：remember / edit_file（含 old_string 参数）/ write_file / rag_search 四个
  description 改写，系统提示词 Presentations 一条，`file_extract` 里不存在的工具名 `search_files` → `find_files`。不含测试改动。
  每轮固定成本 gemma4 5885 → 5804（−81），qwen35 5879 → 5805（−74）；比定稿预估的 110 少。
- `s1.patch`（`12a3dd32c15c3f8e`，主会话亲手出，只删 `config.yaml` core 清单里的 `memory_write` 一行）：再省 437 / 438，
  到 5367 / 5367（相对现行累计 −518 / −512，约 8.8%）。没有测试钉 core 清单；快照与 r2 相同。
- 树快照 sha256 前缀：base `e855a27aa7486f89`、r2 `f0a2cd4126c79228`、s1 同 r2。`verify_final2.py` 91 项全部一致。
- 起机方案：三臂 base / r2 / s1，任务集 v5、桩 v9；s1 的通过标准比改写臂严（定稿 §4）。**起机要用户新的起机令。**
- 起机前还差：`analyze_arms.py` 的 `SAME_META` 含 `core` 与 `agent_cfg_fingerprint`，s1 臂会被完整性检查拒收——要加一个显式声明
  「这条臂的这些 meta 键预期不同」的参数（不声明照旧拒收）；r2 / s1 的 `--expect-text-diff` 清单要用 fake 冒烟实测一遍。

**一审（reviewer，11-30 上午）与处理。** 范围：第八轮改动、第二批补丁与定稿、此前缺审查记录的文件。无 Critical，2 条 Major：
- 定稿 remember 一条把「记事板每步可见」的限定并掉了，而记事板只在计划非空时渲染（`orchestrator.py:1579-1582`）——成立，
  主会话改回准确说法，并把「用户让记」限定为「本次对话里待会要用」；`r2.patch` 重出。
- 两份付费链脚本（`build87_s3_mail/run_colab.sh`、`toolsel/run_baseline_colab.sh`）的重试判据比 `compute_ctl.retryable_failure`
  少了 `stop_requested`：等待重试期间有人手动 `deploy.sh stop`，脚本仍会再申请一台——成立，主会话亲手补上两处检查
  （判暂时拒绝时要求没有 stop_requested；每次重试等待之后再读一次状态，有就不再申请、按 FAIL_READY 退出且日志写 transient=0，
  外层夜间循环因此不会再进下一轮）。依据：`stop_requested` 只由 `request_stop()` 写（显式 stop / start 被打断），服务端拒绝的
  回收路径不写；新的 `start` 是新会话记录，不继承上一份的标记。链脚本仍无自动化测试，这两处只做了语法检查与对现状态输出的
  grep 实测（已记 stop 时命中）。
- 小问题分给两位实现者修（断网闸的还原与外层闸补测试、7 件顺序钉死、v5 理想答案自检、README、token 账的措辞与恒真断言、
  `gen_fixture_020.py` 显式设审批策略等）；`phase2_count_sentence.py`（11-22 的一次性计数脚本，按旧快照行号取文本、现已失效，
  且未过审查）不入库，已移出仓库。定稿 §4 补了 s1 的两条风险（进入路由候选集是混杂变量；「被路由选中」的缓解在聊天轮不成立）。
- 重出后的第二批（一审修补后，取代上面的数字）：`r2.patch` sha256 前缀 `b987d8aa3642e815`，r2 / s1 树快照 `75c636d408c592d8`；
  每轮固定成本 gemma4 5885 → 5814（r2，−71）→ 5377（s1，再 −437）；qwen35 5879 → 5815（−64）→ 5377（再 −438）。
  `verify_final2.py` 91 项一致；三棵树上 7 个点名测试文件结果相同（141 过，1 条结构性失败是副本缺 `.gitignore`）。
  fake 冒烟实测的声明清单：`--expect-text-diff` r2 与 s1 都是 `system_prompt,tools.edit_file.full,tools.file_extract.full,
  tools.rag_search.full,tools.remember.full,tools.write_file.full`；`--expect-meta-diff s1=core,agent_cfg_fingerprint`
  （`analyze_arms.py` 新参数：只许这两个键，不声明照旧拒收，声明了却相同也拒收）。

**复审（同一 reviewer，11-30 中午）。** 五项都通过，两条 Major 关闭。留下的不阻塞项（记为已知残留）：
- `--expect-meta-diff` 声明 `agent_cfg_fingerprint` 等于豁免整个 agent 配置段的变化（指纹是整段的 sha256）；s1.patch 只删一行，
  现实风险低。更严的做法是驱动另记一个去掉 core 之后的指纹并列为不可豁免——留到下一轮。
- 链脚本的 stop 检查与紧随其后的新一次申请之间还有几秒的竞态窗口（未实测）；要消掉得改用 `compute_ctl` 自带的重试。
- `build87_s3_mail/run_colab.sh` 的两处等待仍是前台 `sleep`，信号最多被推迟一个等待周期才处理（停机只晚不丢）。
- `protocol/fixtures/gen/gen_fixture_019.py` 还没有 020 那样的自带隔离（未找到实际写入点）。
