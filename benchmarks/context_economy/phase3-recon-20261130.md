# 四处残留 + 第 3 期事实底子（只读侦察，2026-11-30；HEAD ad6709a4，工作树含未提交改动，git status 98 条前后不变）

## 量测
- ledger（现成脚本，输出在 scratchpad/b2/ledger-now/）：full g4 12183 / q35 12299（EXPECT 12420/12533）；
  catalog g4 4384 / q35 4348（EXPECT 4564/4526）；A 级 = 整段 catalog 前缀 5885 / 5879；整段 full 前缀 13682 / 13829。
  与 benchmarks/context_economy/patches/phase2-batch1/token-delta.md 的 r1p 列逐数相同。
- 路由探针 scratchpad/b2/route_probe.py → route_probe.out（CPU、密封构造、不联网）：
  - 把 run_shell_command 的 summary 换成任意文本，v4 170 条请求的离线路由集合变化 0 条。
  - 评测注册表补 rag_list_categories：离线路由集合变化 26/170；补 rag_admin 全 7 件：56/170。
  - rag_list_categories 目录行：g4 `declaration:rag_list_categories{description:<|"|>列出知识库分类<|"|>}` 18 tok；
    q35 `{"name": "rag_list_categories", "description": "列出知识库分类"}` 16 tok（HF encode，不含包裹）。

## T1 summary 的渲染路径
- shell_exec.py:827  summary = "终端执行 shell 命令（多数任务首选）"
- base.py:40-42  缺省 = description 首句…/**不进 get_schema()**…/summary: str = ""
- registry.py:165 get_summaries（只给编排层）；registry.py:390-404 list_tools（UI /api/v1/tools）字段无 summary
- orchestrator.py:574-576 取 summaries；:884-889 disclose(...summaries)；:893-898 route_tools(...summaries)
- tool_disclosure.py:262-263 目录行只给 metas|cores|routes 以外的工具；:225-226 路由候选 = schemas − core − exclude；
  :237 lexical_scores(query, candidates, …)（core 的 summary 不进语料）
- orchestrator.py:2419-2429 get_tool_schema 回 registry.get_all_schemas() 的完整声明（schema 不含 summary）
- config.yaml:553 run_shell_command 在 core；:163/:184/:208/:219 四个注册表条目全是 catalog；:533 全局缺省 full（full 模式不用 summary）
- 快照 model_visible_text.snap 无此句（全仓 grep「多数任务首选」只命中 shell_exec.py:827、计划两处、r1-tools.patch:130）
- 测试：test_tool_disclosure.py:77-83 只断言所有 summary 一行且 ≤40 字；没有测试断言这句原文
- 评测侧：run_toolsel.py:1860-1861 text_hashes 对每件物理工具（含 core）都哈希 catalog 行 → 改它会变
  text_hashes.tools.run_shell_command.catalog 与 aggregate（compare.py 视为「不同版本」= 前后对照，不拒绝）

## T2 EXPECT_BUDGET
- ledger.py:52-53 定义；:406-407 只用于 ledger.md「预算闸打印 / 一致」列；:466 stdout「(expect …)」
- README.md:17-18「只作对照、不作断言」；无测试引用（grep backend/tests 无 EXPECT_BUDGET / 12420 / 12533）
- run_toolsel.py:122-128 CODE_FILES 含 ledger.py → code_hashes 变；compare.py:124-125 COMPARABLE_KEYS 含 code_hashes
  （新旧批次将被判「不可比」）；analyze_arms.py:51-52 SAME_META 含 code_hashes（同批各臂须同一 ledger.py）
- run_toolsel 只经 _load_ledger 取环境块常量（:1646-1654），不读 EXPECT_BUDGET

## T3 评测注册表
- run_toolsel.py:1740-1756 build_registry：world.ts.physical 逐件注册桩（skill_invoke 用真工具）
- context_knee/prefix.py:77 physical = audit.collect_schemas() − 元工具；:80 collect_summaries(include_rag_admin=False)
- tool_token_audit.py:74-75 跳过 rag_admin（模块体 import 即探活）
- run_toolsel.py:2531 meta notes：「rag_admin 7 件、动态 api 工具不在注册表；is_available 为假的工具生产会丢，这里恒注册 56 件」
- run_toolsel.py:1970-1972 未注册名 → precheck_reason "unknown tool … (not in the registry)"
- 生产：rag_admin.py:42-51 模块加载时 GET /health==200 探活一次存 _RAG_ALIVE；:116-117 is_available 返回它
  rag_search.py:127-138 __init__ 里 GET /api/v1/category（带鉴权头）.json() 失败即 _available=False；:169-171
  registry.py:67-71 is_available 假则舍弃
  rag_search 的 category 说明点名 rag_list_categories（rag_search.py:149-150）
- 测试钉件数：test_context_economy_toolsel.py:850 `meta["n_tools"] == 56`
- 任务：prompt:goal-ambiguity.ja.1 是 no_tool，lookups [rag_search, calendar_list]（v4.jsonl:139）；send_email.zh.1 lookups [rag_search]

## T4 why / 任务集哈希
- scoring.py:41-42 TASK_KEYS 白名单含 why（只校验键名）；analyze_baseline.py:913-914 task_diff 不比 why；
  run_toolsel.py:2210 模型输入只有 task["request"]；run_toolsel 内无 why 读取
- 出处链：gen_v4.py（v3 + 5 条 PATCHES，头注 :6）→ gen_v3 → gen_v2 → gen_v1.py:186（PRIMARY 原文）
- 哈希钉点：test_context_economy_toolsel.py:3005-3008（v4 97a0fd53f644e806 + v1–v3）；:3012-3031 v4 重生成逐字节相同且只 5 条不同；
  驱动 meta.tasks_sha256（run_toolsel.py:2518）；analyze_arms.py:207-208、analyze_baseline.py:136-137 比对；
  已归档（未跟踪）benchmarks/data/toolsel-phase2-b1-{gemma31b-20261124,qwen27b-20261130}/arm-*/meta.json 与 ARMS.md；
  v4-notes.md、mutation-proof-20261122.md、计划文件

## P3 预算 / 上限清单
| 位置 | 现值 | 用途 | 守它的测试 |
|---|---|---|---|
| test_model_visible_text.py:51 BUDGET | 12550 | full 59 件逐件声明之和（两家同线） | 本文件 :92-103 |
| test_model_visible_text.py:116 BUDGET_CATALOG | 4590 | catalog 60 件（元 + core 完整 + 目录行，不含 rag_admin） | :134-143 |
| tool_disclosure.py:26 SUMMARY_MAX_CHARS | 80 | 目录行硬截 | test_tool_disclosure（另有 ≤40 字规范 :77-83） |
| config.yaml:608 observation_max_chars | 4000 | 单条工具观察截断（头 2/3 尾 1/3，spill.py:157-158） | test_observation_cap 等用自建 cfg；未见钉 config 值的测试 |
| config.yaml:660 observation_budget_chars | 20000 | 机械层观察总预算 | test_context_guard_e2e / test_step_compaction |
| config.yaml:669-670 summary_high/low_threshold | 8000 / 2000 | 前缀之上的历史预算（折叠触发） | test_summary_calibration 等 |
| config.yaml:577-580 context_guard soft/hard/generation_reserve | 24576 / 51200 / 12288 | 整段 prompt 三档 | test_context_guard* |
| config.yaml:602 react_max_steps | 4 | 单计划步生成次数（S5 的「(4)」） | test_approval_policy 等 |
| notes.py:41-42 MAX_INDEX_LINES / CHARS | 40 / 4000 | 长期笔记索引注入上限 | 未见引用常量的测试 |
| file_extract.py:25 _PDF_MAX_CHARS | 3400 | 须活过 4000 截断 | test_file_extract_pdf.py:116-117 |
| config.yaml:435-436 parse_max_chars / text_inline_max_chars | 12000 / 4000 | 摄入注入上限 | 未查 |
| orchestrator.py:282 ESCALATED_MAX_TOKENS | 12288 | 截断升档上限 = generation_reserve | test_forced_answer |
| 系统提示词 | 无独立预算闸 | test_model_visible_text.py:18「预算另计,快照钉字」 | 只有快照 |

预算闸余量（ledger 口径，未跑测试本身）：full 12550−12183=367（g4）/ 251（q35）；catalog 4590−4384=206 / 242。
「上取到下一个 50」（计划 §3 :63）：full → 12300，catalog → 4400。但 catalog 线历史规则是「较大者 +2% 上取整到 10」
（test_model_visible_text.py:110、:113）→ 4384×1.02=4471.7 → 4480。两条规则不一致，要主会话定。

## 页面剧本
- page.md：文件 7702 字符、frontmatter 167、正文 7533（python len；`wc -m` 在 C locale 下报字节 8410，勿引）；
  ledger：正文 g4 2784 / q35 2706 tok，经 skill_invoke 返回 7587 字符（前缀「Playbook for skill 'page' — follow it…」54 字符，skill_invoke.py:90-91）
- 截断：orchestrator.py:2782-2788（build87 计划 §4.1 记的 2760-2766 已漂移）；head 2666 + tail 1334 + 中缝
- 要不截断，正文须 ≤ 4000 − 54 = 3946 字符（−48%）
- /page 斜杠路径：skill_registry.py:71-73 正文进 ingested_text，不经观察截断
- page.md 自 4cf5c222 起未改（git log），工作树无改动；仓库五份 skills 正文 1732–2098，均 < 4000
- 现无按工具上限机制；先例是按工具 timeout_seconds 覆写（rag_search.py:121）
