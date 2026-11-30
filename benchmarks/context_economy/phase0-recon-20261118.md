# 工具 / 剧本精简 · 第 0 期只读摸底（scout，2026-11-18）

仓库 /Volumes/enkin/project/Agent，HEAD `ad6709a4`（main，工作树脏：build 87 未提交改动）。
行号以 2026-11-18 读到的当下为准；标【WT】的文件在工作树里有未提交改动（orchestrator.py、
session.py、config.yaml、test_tool_disclosure.py、model_visible_text.snap、test_send_email.py），
行号可能随 build 87 收尾而移动。没有运行任何测试 / 服务 / 模型。

---------------------------------------------------------------------------------------------
## 1. 既往减法工作

| 日期 | 提交 / 文档 | 做了什么 | 结论 / 放弃的方向 |
|---|---|---|---|
| 08-10 | `backend/framework/mcp/TOOL_NORMS_AUDIT.md`（#83） | 61 件工具逐件准则审计；7 处**加**准则 | 原则 1「描述是行为契约，按 26B 的理解力写」；原则 4「只给错误代价高+已观测跑偏的工具加准则」。证据：skill_invoke 只写英文线索例 → 中文点名 2/5，补例后 5/5 |
| 08-17 | `docs/history/AGENT-L0-OSS-SCAN-20260817.md:484,498` | 提出 D0 真账脚本、D1 可见文本金测试、D2 减法纪律 | **放弃「单工具字节上限」**（与 test_tool_norms 准则句对着拉，会把「删准则句最省」变成激励）；**不新建 skills/cli-ops.md**（横切规范做成剧本 = 永远挂在索引里稀释预算，见 :632） |
| 08-22 | D0 `backend/scripts/tool_token_audit.py` | 真分词器逐件账 | full 12185 vs chars/4 12673（−3.9%）；catalog 6268；top-1 deck_set_slide 879（ledger :3879） |
| 08-28 | `4ae8b0b0` D2-减法半 | 8 文件 12 处删句，full 12185→11887 | 三条纪律（TOOL_NORMS_AUDIT.md:111-119）：no-op 判据绑生产档、**删整句不改词**、只删两类机械可判（A=代码已强制事实的复述，B=同一前缀内重复）。其余进「候补观测」**不删** |
| 08-28 | `d95d9cda` D1+D2-闸半 | 预算闸 + 快照金测试；第二批删 3 句（−35） | 口径订正 C3：第一批「回线下」是裸类形口径，生产形（含剧本索引 +134）仍越线 |
| 08-28 | `5dc7d367` D.26 | 线重锚 12300（真 token 生产形）；类 B 8 处用户追认 | 越线阶梯：再减法 → 议重锚（用户）→ catalog（最后） |
| 10-31 | D28（context-management-plan :135-138） | 两家族共用一条线 | qwen35 `# Tools` 头+调用格式教学 122 tok 不计入闸，「归 W-2 一并看」 |
| 11-01 | `90a9ace0` W-2 静态前缀瘦身（D29–D32） | 条目级 full/catalog、summary 目录行、任务期词法路由 | **放弃**：每轮 embedding 路由（击穿前缀缓存、rag 无 /embed）；「本机 catalog / 远端 full」分档（与 D26 冲突）；原 catalog 取描述首行只省 43%。**不动**：qwen35 教学文本 122 tok 与 skill_invoke 325 tok（「事故驱动措辞」）。run_shell_command 入 core 致 catalog ≤5000 目标未达，主会话接受 |
| 11-05/06 | D44 (iii)，`c76492f` | Qwen 两条也 catalog；core 7→9（+run_math +rag_search） | 依据 d44 批：catalog 下打回最高频件进 core；BUDGET_CATALOG 3810→4590 |
| 11-11 | build 86（test_model_visible_text.py:45-50） | send_email/publish_page/unpublish_page 三件 | 线 12300→12350→12450→12550（用户批）；「描述已压到仍可读的最短」 |

**被明确留着不删的候补（TOOL_NORMS_AUDIT.md:139-145）**：update_plan.op 语义映射行；schedule_update / write_file /
edit_file 的「Requires/The user approves…」句（原文：「删除可能复发 26B 口头求权」）；deck_export_pdf「Requires ≥1 slide」；
deck_set_slide「(generation arrives later)」；cloud_consult 整件不动。另挂「已删句回填监测」：register 双件用中文响应
文案替代英文描述句，26B 跨语未实测，「跑偏即回填」。
**删了又加回的实例：仓库里没查到**（查过 git log 关键词 减法/瘦身/精简/加回/回填/summary/W-2、TOOL_NORMS_AUDIT、
ledger D2 块、context plan W-2 节）。唯一「先少后多」的是 skill_invoke 例句（加例 2/5→5/5）和 R2b 的回退开关
（skill_invoke.py:9-11「若在弱模型上复发，回退开关=恢复旧描述」）。

引用原文：
- TOOL_NORMS_AUDIT.md:113 `1. **no-op 判据绑定生产档模型**（现 26b-4bit）。换生产档，所有「可删」结论作废重判。`
  → 推断：生产档已换成 Qwen3.8 27B / Gemma 4 31B（W-3），08-28 的 no-op 判定按本条已失效，要重判。
- TOOL_NORMS_AUDIT.md:114 `2. **判为可删的，删整句不改词**——改词是新的提示词工程，要走完整的准则调优流程。`
- test_model_visible_text.py:24-25 `不设单工具字节上限(与` / `test_tool_norms 准则句对着拉)→不做`
- context-management-plan.md:173 `qwen35 固定教学文本 122 tok 与 skill_invoke 325 tok 不动（事故驱动措辞）`

---------------------------------------------------------------------------------------------
## 2. 模型每轮读到什么

组装入口：`backend/framework/core/engine.py:397 def _assemble_prompt(...)` → 方言 `build_prompt`。
qwen35 布局写在 `backend/framework/dialects/qwen35/prompt_builder.py:4-7`：
`[稳定前缀] system 提示词 + 工具声明（启动后不变）` / `[追加区] 对话历史` / `[可变尾部] task_block + tail_notes + 环境锚点块`。

| 块 | 位置 | 何时进 |
|---|---|---|
| 系统提示词 | `memory/session.py:112 DEFAULT_SYSTEM_PROMPT = """`【WT】 | 每轮（首条 system） |
| reasoning 指令 | qwen35 prompt_builder `REASONING_INSTRUCTIONS`，build() 内 | 仅注册表设键时 |
| 工具声明块 | qwen35 `format_tools_declaration`（:93-103），`# Tools` 头 + `<tools>` 每行一 JSON + `_TOOL_FORMAT_GUIDE`（:56-67） | 每轮，紧跟首条 system |
| 历史（含工具结果 `<tool_response>`） | qwen35 `_build_tool_responses`（:168-175） | 追加区 |
| task_block | `orchestrator.py:1579-1581` `task.render(...) if task is not None and task.plan`【WT】；`task_state.py:246 def render` | 有计划时每轮 |
| tail_notes（一次性护栏尾注） | `orchestrator.py` 多处 `pending_tail_notes.append`（如 :1608 `FORCED_ANSWER_NOTE`）【WT】 | 触发时一次 |
| 环境块 | qwen35 `_env_block_content`（:268-280）：`Current date` + `compute_static_env_lines`（`dialects/env_facts.py:44`）+ 笔记索引 | 每轮尾部；个人事实只在 include_env |
| 长期笔记索引 | `engine.py:239 _notes_index` → `memory/notes.py:124 index_lines`，头 `Your long-term notes (write with memory_write; ...`，上限 `MAX_INDEX_LINES = 40` / `MAX_INDEX_CHARS = 4000`（:41-42） | 每轮（env_extra） |
| 剧本清单 | 不单独成块：`skill_invoke` 描述内嵌（`mcp/tools/skill_invoke.py:38-40` `index = "; ".join(...)` / `Available skills — {index}`） | skill_invoke 在 core → **每轮** |

**披露模式**：config.yaml【WT】四条注册表条目全部 `tool_schema_mode: "catalog"`（:163, :184, :208, :219）；
全局缺省 :533 `tool_schema_mode: "full"`。→ 生产实际是 catalog；full 口径的 12550 预算线量的是一个
**没有生产条目在用的形态**（推断，由四条 catalog 得出）。

**core 清单**：config.yaml :544 `core:` 下 9 件：memory_write, edit_file, write_file, find_files, list_dir,
skill_invoke, run_shell_command, run_math, rag_search（:547-556）。元工具 `orchestrator.py:278 META_TOOL_NAMES =
{"update_plan", "complete_step", "remember", "get_tool_schema"}` 天然常驻（get_tool_schema 只在 catalog）。
→ catalog 每轮：system + 4 元 + 9 core 完整 + 其余 47 件目录行（59−3 元−9 core）。

**非 core 工具何时拿到完整声明**（`core/tool_disclosure.py`）：
1. 任务期路由：`route_tools`（:216）在任务建立时按 BM25 选 top_k=6（config.yaml:538 `top_k: 6`），
   `orchestrator.py:919-925` 冻结在 `task.routed_tools`，任务后保留在 `session.last_routed_tools` 到下一任务。
   首个任务前的纯聊天轮无路由件。
2. 模型调 `get_tool_schema`（`orchestrator.py:242-255`）。
3. 参数预检打回：非 core/非路由件附完整声明（`orchestrator.py:2465-2476 _precheck_schema_feedback`）；
   core 件只给 `mcp/registry.py:14 PRECHECK_FULL_MODE_HINT = "\nCheck the tool's declaration and call it again."`。
目录行：`tool_disclosure.py:135-142` 显式 summary 优先、否则描述首句，`SUMMARY_MAX_CHARS = 80`（:26）。
**注意**：路由打分语料 = 名字 + **完整 description** + summary（`tool_disclosure.py:172-175 _doc_text`）——
非 core 工具的描述即使不显示，也决定它会不会被路由进来。精简描述 = 改路由。

**剧本正文何时进上下文**：
- `skill_invoke`：`skill_invoke.py:90-91` 返回 `Playbook for skill '{skill.name}' — follow it for this task:\n\n{skill.body}`，
  作为工具结果走 `orchestrator.py:2780` `if len(result_text) > self.observation_max_chars > 0:` 截断（无按工具豁免）。
- `/page` 斜杠：`turn_runner.py:285 dispatch_slash_skill` → `core/skill_registry.py:71-72`
  `[系统注入：用户以 /{skill.name} 点名了剧本…]\n\n{skill.body}` 注入 ingested_text，进用户消息
  （`session.py:643-644` extra_text 原样追加）。**没查到截断**——斜杠路径整本进上下文，skill_invoke 路径被截到 4000。

**工具结果固定套话**：
- 截断中缝：`core/spill.py:138 truncate_observation`，三种文案（:161-163 未落盘、:176-180 单行、:188-192 带
  `file_extract(...)` 句柄 + `Do NOT re-run this tool just to see it again`）；上限 config.yaml:608
  `observation_max_chars: 4000`；`orchestrator.py:477` 读取。**代码耦合**：`spill.py:43 _SPILL_CALL_RE` 与 :44
  `_SPILL_TOTAL_RE = re.compile(r"\((\d+) chars total\)")` 从中缝正文捞句柄——改中缝措辞会断压缩层。
- 超时：`orchestrator.py:2739-2743` `System Error: tool '{name}' timed out after {timeout_s}s ...`【WT】。
- 预检 / 未知工具 / 异常：`registry.py:297`、`:432`、`:447`（`System Error: ...`）。
- 尾注常量：`orchestrator.py:292 FORCED_ANSWER_NOTE`、:298 `FORCED_ANSWER_FAILURE_NOTE`；`core/dialect_protocol.py:38
  TASK_BLOCK_RETRACT_NOTE`；`core/retrieval_evidence.py:35 REPAIR_NOTE`【WT】；notice_codes.py 为 build 87 新文件，未读。

---------------------------------------------------------------------------------------------
## 3. 现有守卫

| 测试 | 断言 | 改措辞时 | 处置 |
|---|---|---|---|
| `test_model_visible_text.py:92-103` 预算闸 full | 59 件逐件声明之和（gemma4 DSL / qwen35 JSON，各自分词器）≤ `BUDGET = 12550`（:51） | 只会更绿 | 第 3 期下调线（:41-42「再动须用户拍板」） |
| 同 :134-143 catalog 门 | 元+core 完整+其余目录行 ≤ `BUDGET_CATALOG = 4590`（:116），件数 = 59+1 | 改 core 描述 / summary 影响 | 同上 |
| 同 :146-168 快照 | 59 件 gemma4 渲染 + DEFAULT_SYSTEM_PROMPT 逐字节 = `tests/data/model_visible_text.snap` | **任何**描述 / 参数说明 / 系统提示 / 剧本 frontmatter description（经 skill_invoke 索引）变动都红 | `UPDATE_MODEL_VISIBLE_SNAPSHOT=1` 重跑该测试（重生成**必红**，:150-154），diff 纳入评审，再不带变量跑绿；绝不手改（`tests/data/README.md:3-8`）。**不含**：summary、get_tool_schema、qwen35 教学文本、工具结果套话、剧本正文 |
| `test_tool_disclosure.py:78-85` | 显式 summary 一行且 ≤40 字、≥47 件 | 改 summary | — |
| 同 :166-184【WT，:180-184 为 build 87 新增】 | 真工具路由：英文闲聊路由为空；直呼 run_shell_command 不捎带；日语「メールで送って」路由到 send_email | **改非 core 描述 / summary 可能红**（BM25 语料） | 红=路由行为真变了，按需求判 |
| 同 :307-323 | 四条目全 catalog；core 含 run_shell_command 且都已注册 | 不涉措辞 | — |
| `test_tool_routing.py` | 编排层冻结 / 恢复 / get_tool_schema 取回（FakeTool） | 不涉真措辞 | — |
| `test_skill_registry.py:120-131, 238-245, 248-267` | skills/ 全部可解析、requires 名字真实、发货清单 `_SHIPPED_SKILLS = {"deck", "research", "chart-report", "ingest", "briefing"}`（:208） | 改剧本正文不红；改名/删剧本红 | — |
| `test_precommit_gate.py:116-128` | skills/*.md 与 backend/skills/*.md 走全量门 | 改剧本 = 全量 check，不走文档快速通道 | — |
| `test_model_eval_realtools_longchain.py:120-142` | 冻结快照 `real_tool_schemas.json` 与活注册表交集描述逐字相同 | 改描述该红 | 重跑 `snapshot_real_tools.py`。**疑点**见文末 |

**被测试钉死的措辞（子串断言，正向 44 条 + 反向 4 条）**：
- `test_tool_norms.py:19-23` 沙箱提示（非工具声明）：`SOURCE COMMUNITY`、`English queries`、`Japanese queries`、
  `BOTH English and the topic's native language`、`original/primary source`、`redundant multilingual searches`；:27 `ORIGINAL`
- 同 :32-34 web_research：`do NOT pre-translate`、`timeframe`、`conversation's language`
- 同 :40-42 rag_search：`LOCAL`、`web_research`、`retry ONCE`；反向 `external sources for verification`
- 同 :46-48：`language the USER is conversing in`（write_document、render_chart）、`conversation language`（excel_research）
- `test_notes.py:177-181` memory_write：`DO NOT save`、`git history`、`only matters to this conversation`、
  `When unsure, don't write.`、四个 `{type}:`
- `test_temporal_and_pointers.py:65-66` memory_write.valid_until：`Set ONLY`、`Omit for durable facts`
- `test_time_anchoring.py:39` memory_write.body：`absolute`、`not 'today'`
- `test_shell_exec_timeout_clamp.py:174-175` timeout 参数：`max {_MAX_INNER_TIMEOUT_S}`、反向 `600`；
  :184-185 `man <cmd>`、`stale or invented`；:194-198 `--help`、`free only when`、`one extra approval`、
  `exact command form`、反向 `git status, ...`
- `test_cloud_advisor.py:173` `leave this machine`
- `test_pptx_export.py:123-125` deck_export_pptx：`EDITABLE`、`approximation`、`exactly`
- `test_send_email.py:217`【WT；HEAD 为 :210】`publish_page`
- `test_orchestrator_lifecycles.py:877` remember：`You do not need a plan to use it`
- `test_catalog_escape.py:73, 80` get_tool_schema：`catalog`、`fetch`、`before calling`
- 剧本注入：`test_skill_registry.py:147` `系统注入`；:191 `不可用`
- 中缝：`test_render_hint.py:162` `observation truncated`；`test_memo_injection_boundary.py:252-255`、
  `test_summary_calibration.py:488-491` 逐字重建带句柄中缝（夹具形态）
- 系统提示词：除快照外没有子串断言（查过 tests/*.py 的 DEFAULT_SYSTEM_PROMPT 引用，只有 knee harness 与估算用）。

---------------------------------------------------------------------------------------------
## 4. 现有真模型评测手段

| 驱动 | 入口 | 任务来源 | 打分 | 推理端 | 最近使用 | 对本项目 |
|---|---|---|---|---|---|---|
| model_eval tool_call | `backend/benchmarks/model_eval/run_eval.py`（`--backend mlx|cuda` 进程内装载，:176-177） | `items/tool_call/real.jsonl` 30 题（zh15/en13/ja2），`tools_ref` 指 `real_tool_schemas.json`（46 件，`_generated_at 2026-08-24`，e5ae069） | 规则：首发合格 / 解析错 / 纠错 / 克制（`scorers/tool_call.py`） | 进程内 MLX 或 Colab VM 上 CUDA；**不经** :14161 | results 最新目录 20260824 | 最接近「选对工具+参数合法」；但系统提示是 `executor.py:28 "You are a helpful assistant. Use tools when needed."`，每题 8–12 件，无 catalog / 路由 / 剧本；期望工具只覆盖 ~17 件；快照描述停在 08-24 |
| model_eval longchain | 同上 `--dims longchain` | `items/longchain/seed.jsonl`、`hard.jsonl`（mock vfs/office 环境） | 终态断言 | 同上 | 同上 | 任务完成度有，但工具是 mock |
| context_knee | `benchmarks/context_knee/run_knee.py`（`--prefix mock|prod|catalog|routed`，`--orchestrator`） | 复用 model_eval longchain；prod/catalog 档挂生产声明 + `orch_stubs.py` 可用桩 | longchain 终态 + Pass^2 | `--backend remote`（Colab，INFER_REMOTE_HOST） | `benchmarks/data/context-knee-20261109-d48b` | 唯一能在**生产前缀形态**（DEFAULT_SYSTEM_PROMPT + catalog + 路由）下跑真模型的 harness；但题是长链文件题，不是逐工具 |
| attention driver | `backend/benchmarks/attention/driver.py`（HTTP `BASE ... "http://127.0.0.1:14159"` :26） | 内置 6 题 A–F（文件编辑 / CSV / 模糊澄清） | 文件系统断言 + 涣散计数 | 整栈（:14159 → 算力端） | 最后提交 08-09；RESULTS.md 07-08 | 走真生产路径（含剧本、审批），可改造为任务驱动器 |
| norms_probe | `backend/benchmarks/tool_norms/norms_probe.py` | 4 例（语言 / 职权） | 读会话 history 的 tool_calls | 整栈 :14159 + 真联网 | 08-10 | 准则型探针模板 |
| drill_catalog_e2e | `backend/scripts/drill_catalog_e2e.py` | 1 例（file_extract 目录行逃生口） | ①–③ 硬判据 | 整栈 | 11-06（c76492f1） | 目录行→get_tool_schema→调用的单点演练 |
| page 彩排 | 手工在 app 上跑；记录在 `docs/plans/2026-11-10-build85-demo-hardening.md:157, 212-222` + `docs/plans/demo-20261111/run*.html` | 1 条日语提示语 | 人工表（耗时 / 步数 / 字符 / 卡片数） | 本机 app + A100 | 11-11 | 唯一的剧本级端到端记录，无驱动脚本 |
（l0_eval / officecli_eval / summary_trace / titleprobe 与工具选择无关，未列。）

**评测缺口**
1. 没有按工具逐件覆盖的任务集：real.jsonl 只覆盖 ~17/59 件，且没有 send_email、publish_page、skill_invoke、rag_*、deck_*、
   web_research 等件（快照里就没有 rag_*/web_research/skill_invoke，`_note` 原文写明）。
2. 没有剧本级端到端任务：没有一个驱动会测「选对剧本（skill_invoke / 斜杠）→ 照做 → 产物合格」；page 只有手工彩排。
3. model_eval 不是生产形态：极简系统提示、无 catalog / 路由 / 元工具；而生产四条目全是 catalog——精简目录 summary /
   非 core 描述的效果（路由与 get_tool_schema 往返）只有 context_knee routed 档和整栈驱动能看到。
4. 「参数是否合法」只有 model_eval 的 matcher 与生产预检事件（System Error 打回）两处；整栈驱动没有现成的逐调用参数判分。
5. real_tool_schemas.json 快照陈旧（见文末），复用前要重生成，否则基线测的是 08-24 的旧描述。
6. 没有重复次数 / 方差的既定口径给工具选择题（context_knee 有 `--level-reps` 噪声基线法可借）。

---------------------------------------------------------------------------------------------
## 5. 剧本

| 文件 | frontmatter 键 | description 长度 | 正文字符 | 结构 | 骨架 / 代码块 |
|---|---|---|---|---|---|
| skills/briefing.md | name, description, requires | 45 | 1732 | 开场段 + `## Sequence` + `## Rules`，编号 8 条 | 无代码块 |
| skills/chart-report.md | 同 | 46 | 2098 | 同，编号 10 | 无 |
| skills/deck.md | 同 | 43 | 1959 | 同，编号 11 | 无 |
| skills/ingest.md | 同 | 46 | 1864 | 同，编号 8 | 无 |
| skills/research.md | 同 | 46 | 1901 | 同，编号 9 | 无 |
| docs/plans/demo-20261111/page.md | 同（requires `[web_research, write_file, open_path]`） | 99 | 7533 | `## Sequence`（:10）、`## Page rules`（:44）、`## Skeleton`（:74） | html 代码块 :78-158，3330 字符 ≈ 44% |
| page.v1-rehearsed.md（同目录，彩排版） | 同 | 99 | 6756 | 同 | 3330 |
（字符数由 python 读文件、剥 frontmatter 后计；「描述长度」是 `description:` 整行字符数。五份最后修改 07-16，page 11-11。）
粗估（推断）：五份正文每条规则常带一句理由句（如 deck.md「A deck built without an agreed spine gets rebuilt.」），
这类理由句是第 2 期「一批一类」的候选；五份无示例 / 骨架可删。page 的骨架近一半。

加载：`app.py:683` / `:748-749` `SkillRegistry(SKILLS_DIR, ..., user_dir=data_dir() / "skills")`；`skill_registry.py:131-166`
逐文件解析，要求 name/description/正文非空，requires 探活不过即舍弃。frontmatter description 进 skill_invoke 描述（每轮）；
正文只在调用时进。截断：skill_invoke 路径被 4000 截断（page 7533 > 4000，S5 的成因）；斜杠路径不截断。
用户目录剧本（含装好的 page）的 description 同样拼进 skill_invoke 描述，但预算闸 / 快照只装 repo 剧本
（test_model_visible_text.py:20 「动态 api_tools/用户目录剧本/活 RAG 类目(挂账盲区…)」）。

---------------------------------------------------------------------------------------------
## 没查清 / 没核实
- `test_snapshot_matches_live_registry`（test_model_eval_realtools_longchain.py:120）现在是跳过还是红：快照仍含 find_files
  的 `Returns up to 30 matches, newest first.`，而这句 08-28 已删（file_nav.py:90 注释、TOOL_NORMS_AUDIT.md:151）。照代码
  读应该红；全量门一直绿，所以推断是跳过（ledger D2 验收「1819 passed + 1 skipped」可能就是它）。要 verifier 跑一次才能定。
- 逐件 token 数没量（按委托不做）。
- notice_codes.py（build 87 新文件）与 gemma4 方言的工具声明包裹 / 教学文本没细读。
- 装在数据目录里的 page 剧本没读（用户数据）。
