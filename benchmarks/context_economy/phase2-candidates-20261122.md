# 第 2 期第一批：机械可判的删除候选（scout，2026-11-22）

仓库 /Volumes/enkin/project/Agent，HEAD `ad6709a4`（工作树脏；所有行号按 2026-11-22 现工作树核对，原文逐字可在该行找到）。
未改仓库任何文件；未跑测试；只在 CPU 上载两家分词器计数。

## 口径
- token = 删前减删后（`benchmarks/context_economy/ledger.py` 的 `_tokenizer`，HF encode，add_special_tokens=False）。
  工具声明的上下文取 `backend/tests/data/model_visible_text.snap`（gemma4 渲染）对应行；**q35 数也是在 gemma4 渲染串上量的**
  （qwen35 实际渲染为 JSON，参数说明类条目误差约 ±3）。系统提示词取快照 DEFAULT_SYSTEM_PROMPT 段；剧本取文件原文。
  计数脚本：`.../scratchpad/slim/phase2/count.py`。
- A 级 = catalog 模式每轮都在（四条注册表条目都是 catalog），标「每轮都省」。B 级只在被路由 / get_tool_schema / 预检打回时出现。
- 「守卫」：凡改 description / 参数说明 / 系统提示词，`backend/tests/test_model_visible_text.py:146 def test_model_visible_text_snapshot`
  必红，按 `UPDATE_MODEL_VISIBLE_SNAPSHOT=1` 流程重生成；预算两门（:92、:134）只会更绿。我对 backend/tests/*.py 逐条 grep 了
  每条候选的独特片段：**没有一条被子串断言钉住**。剧本正文不进快照；剧本测试不钉正文。
- 路由：BM25 语料 = 名字 + 完整 description + summary（`backend/framework/core/tool_disclosure.py:175`
  `return f"{name}\n{schema.get('description', '')}\n{summary}"`）——**参数说明不进路由语料**；B 级 description 句的删除会改路由打分
  （BM25 有长度归一，删词也可能抬高剩余词的分），带 `test_tool_disclosure.py:166/172/180` 三条真工具路由测试一起看。
- 来历：`3b2d4d60 2026-07-09 new` 是历史重写后的根提交，说明只有 "new"，查不到理由。

## A 级（每轮都省），同级按省得多排

### A6 · D · edit_file 参数 old_string 的说明（整条参数说明删）
- `backend/framework/mcp/tools/file_edit.py:264` `"description": "The exact text to replace (verbatim from the file, must be unique in it)."`
- 另一处（同一声明 description，留这处——它是超集，多出「带空白换行」「扩到唯一」）：`file_edit.py:245-247`
  `"new_string. old_string must match EXACTLY ONE location in the file (copy it verbatim "` … `"until it is unique). …"`
- 省：g4 23 / q35 26（每轮）。快照变（snap:50）。无子串钉。
- 来历：根提交 3b2d4d60。评测：edit_file.zh.1/ja.1/en.1/zh.2（只判 path，不判 old_string）。
- 存疑点：按「留离决定最近处」本该留参数说明，但参数那句是 description 的真子集，删 description 那句会丢信息。
- 风险：填参时缺就近提示 → old_string 不唯一 / 不逐字的打回增多（代码会打回并附最近片段，`file_edit.py:141-147`）。

### A1 · D · memory_write description 第 2 句
- `backend/framework/mcp/tools/memory_write.py:20-21` `"conversations. One fact per note; give it a kebab-case name and rewrite the same "` `"name to update it.\n"`
  （删 "One fact per note; give it a kebab-case name and rewrite the same name to update it."）
- 另一处：`memory_write.py:19` `"Save ONE durable fact to your long-term notes, …"`（"One fact"）；`:46-47` name 参数
  `"kebab-case identifier, e.g. 'prefers-terse-replies'. "` `"Reuse an existing name to update that note."`（kebab + 同名覆盖）。留参数处。
- 省：g4 21 / q35 21（每轮）。快照变（snap:80）。`test_notes.py:177-181` 钉的 DO NOT save / git history / When unsure / 四个 `{type}:` 都不受影响。
- 来历：c4aa1863 2026-07-16「[R4] 文件式长期记忆」（首版即有，无事故记录）。评测：memory_write.zh.1/ja.1/en.1/zh.2。
- 风险：同名覆盖意识变弱 → 重复笔记（name 参数仍写着 Reuse）。kebab 由 `memory/notes.py:68 _slug_ok` 拒收兜底（白撞一次）。

### A7 · D · run_math 参数 code 的说明（整条删；最小版只删第 2 句）
- `backend/framework/mcp/tools/run_math.py:40` `"description": "Self-contained Python code to run. Math libraries are pre-imported.",`
- 另一处：`run_math.py:32` `"file access; runs are stateless — each call must be self-contained."`；`:18-21` 列出 SymPy/numpy/scipy 等预载。
- 省：整条 g4 20 / q35 22；最小版（只删 " Math libraries are pre-imported."）g4 7 / q35 7（每轮）。快照变（snap:135）。
- 来历：根提交。评测：run_math.zh.1/ja.1/en.1（只判 code 非空）。
- 风险：低。run_math 属 §7.14 失败形态（与 math_research 混），但这条参数说明与二者分工无关；分工句不动（见表 3）。

### A4 · R · write_file description 的 .bak 句（存疑）
- `backend/framework/mcp/tools/file_edit.py:331-332` `"If the file already exists, a backup "` `"is saved as <path>.bak before overwriting. The user approves each write."`（只删前一句）
- 强制：`file_edit.py:370` `shutil.copy2(p, p + ".bak")`；使用时刻回执自证 `:376` `note = f" (previous version backed up to {p}.bak)" if backed_up else ""`
- 省：g4 19 / q35 19（每轮）。快照变（snap:188）。
- 来历：`git log -S` 只到根提交。评测：write_file.zh.1/ja.1/en.1（只判选择 / path）。
- 风险（存疑原因）：模型不知道有自动备份，可能先用 shell `cp` 手动备份（多一次审批）——属「多做一步」型，主会话定。

### A10 · D · 系统提示词 Presentations 条的 "Charts inside slides …" 句（存疑：跨 A/B）
- `backend/framework/memory/session.py:129` `… Charts inside slides take real data, same rule as render_chart. …`
- 另一处（B 级，用 deck_set_slide 时必在场）：`deck_tools.py:40-41` `"description": "Structured chart data (you never write plotting code; use REAL numbers, "` `"never invented ones).",`
  以及 `deck_tools.py:101-102` `… Charts take structured data — use REAL numbers from the "` `"conversation or tool results, never invented ones. …`；deck 剧本 `skills/deck.md:27` 规则 1 也说。
- 省：g4 14 / q35 13（每轮）。快照变（snap:208）。
- 来历：根提交。评测：无（v4 没有 deck_set_slide 目标；skill:deck.* 只判到 deck_init）。
- 风险：只在 deck_set_slide 声明不在场（未路由、靠目录行盲调）时丢这条；与 B1 不要同时删（同时删则只剩参数说明 + 剧本）。

### A8 · D · update_plan description 末句
- `backend/framework/core/orchestrator.py:200` `"Do NOT create a plan for simple questions — just answer them."`
- 另一处（留——它同时是评测 prompt:plain-conversation 的依据句）：`session.py:124` `… For single-step actions or plain conversation, just do it — no plan needed.`
- 省：g4 13 / q35 13（每轮）。快照变（snap:176）。
- 来历：根提交。评测：update_plan.zh/en/ja.1 只测「该建计划时建」；「简单题不建计划」**无覆盖**——
  `benchmarks/context_economy/toolsel/scoring.py:26` `SKIP_FOR_FIRST = frozenset({"get_tool_schema", "update_plan"})`，no_tool 题里多调 update_plan 不判负。
- 风险：简单问题也先建计划（多一轮生成），评测看不出来。

### A2 · D · memory_write type 列表 project 行末句
- `memory_write.py:28` `"or git history. Use absolute dates, never 'today'/'last week'.\n"`（删 "Use absolute dates, never 'today'/'last week'."）
- 另一处（留，且被钉）：`memory_write.py:56-57` body 参数 `"… Convert relative dates to "` `"absolute ('2026-07-18', not 'today'/'yesterday') — notes "`；`test_time_anchoring.py:39-40` 断言 body 含 `absolute` 与 `not 'today'`。
- 省：g4 12 / q35 12（每轮）。快照变（snap:85）。`git history` 在 :31 的 DO NOT save 行仍在，test_notes 不红。
- 来历：c4aa1863。评测：memory_write.zh.2（判 body 含 2027 = 相对日期转绝对，正好测这条）。
- 风险：低；body 参数处更贴近落笔。

### A9 · D · 系统提示词 Presentations 条的括注（整括注删）
- `session.py:129` `… then deck_set_slide one slide at a time (the user watches the deck build in a live preview). …`
- 另一处：`deck_tools.py:67-68` deck_init `"Start a presentation deck for this session (one deck per session; the user watches it "` `"build live in the preview panel). …"`；`deck_tools.py:104` `"Add slides one per call so the user can follow along in the live preview."`
- 省：g4 11 / q35 11（每轮）。快照变（snap:208）。来历：根提交。评测：无（同 A10）。
- 风险：低；指令本身（one slide at a time）保留。与 B5、P5 三者至少留一处理由句。

### A5 · R · run_shell_command description 末句（密钥邻接，建议在 Opus 会话处理）
- `backend/framework/mcp/tools/shell_exec.py:853` `"GH_TOKEN / HF_TOKEN. Known secret values are redacted from output."`（只删 "Known secret values are redacted from output."）
- 强制：`shell_exec.py:141` `def _redact_secrets(text: str) -> str:`（:150 `text = text.replace(value, f"[REDACTED:{name}]")`）；`:978`
  `return _redact_secrets("\n".join(parts) + _usage_hint(command, proc.returncode, stderr))`；行为测试 `backend/tests/test_shell_exec_approval.py:245 def test_tool_output_is_redacted_end_to_end`。
  输出里的 `[REDACTED:NAME]` 在使用时刻自证。
- 省：g4 8 / q35 9（每轮）。快照变（snap:140）。
- 来历：051c5a29 2026-10-26 build 76 阶段复审「shell_exec secret guards …; outputs are redacted. model_visible_text.snap updated for the one added description sentence.」——阶段复审加的，不是事故后补的措辞。
- 评测：run_shell_command.* ×4（只判选择）。风险：几乎无（脱敏不依赖模型）；只是 CLAUDE.md「分类器回退」提醒适用。

### A11 · R · update_plan 参数 position 的括注
- `orchestrator.py:212` `"description": "Insert position for op=add (defaults to appending at the end)"`
- 强制：`backend/framework/core/task_state.py:120-123` `if isinstance(position, int) and 0 <= position <= len(self.plan):` … `else:` `self.plan.append(step)`
- 省：g4 8 / q35 7（每轮）。快照变（snap:176）。来历：根提交。评测：update_plan.*（不判 position）。风险：几乎无。

### A12 · R · rag_search 参数 rerank_top_k 的 "Default is 3."
- `backend/framework/mcp/tools/rag_search.py:166` `"description": "Number of top results to return after reranking. Default is 3."`
- 强制：`rag_search.py:176` `def execute(self, query: str, category: str, optimized_query: str, rerank_top_k: int = 3) -> str:`
- 省：g4 5 / q35 5（每轮）。快照变（snap:111）。来历：根提交。评测：rag_search.*（不判该参数）。风险：几乎无。

### A3 · D · memory_write type 列表 feedback 行末句
- `memory_write.py:26` `"Always include why.\n"`
- 另一处：`memory_write.py:55-56` body `"The fact itself. For feedback/project, follow with why it "` `"matters and how to apply it. …"`
- 省：g4 4 / q35 4（每轮）。快照变（snap:84）。来历：c4aa1863。评测：memory_write.*（不判 body 含理由）。风险：低。

### A13 · R · list_dir 参数 show_hidden 的 "Default false."
- `backend/framework/mcp/tools/file_nav.py:47` `"description": "Also list entries starting with a dot. Default false."},`
- 强制：`file_nav.py:52` `def execute(self, path: str, show_hidden: bool = False) -> str:`
- 省：g4 3 / q35 3（每轮）。快照变（snap:71）。来历：ae3c167f 2026-07-17「[D2 首批] 桌面日常七件套」。评测：list_dir.*。风险：无。

**A 级合计（A7 取整条）：g4 161 / q35 165，每轮都省**（约占 A 级 6199 / 6188 的 2.6% / 2.7%）。A7 取最小版则 g4 148 / q35 150。

## B 级（被路由到才出现；§7.1 最大十件里能机械判的），按省得多排

### B3 · D · excel_research description 的 file_path 句（存疑）
- `backend/framework/mcp/tools/excel_research.py:48-49` `"style. For files the user "` `"uploaded, pass file_path from the context provenance marker ([原文件：/abs/path]). "`
- 另一处（留）：`excel_research.py:71-72` `"description": "Absolute path of the input workbook (from the context provenance "` `"marker). Omit when creating a workbook from scratch.",`
- 省：g4 24 / q35 23。快照变（snap:53）。改路由语料。来历：6a2876ce 2026-07-11「Excel 工程沙箱」首版。
- 评测：excel_research.zh.1 / en.1（判 file_path）、ja.1（判 file_path 不出现）——**直接覆盖**。
- 存疑：标记字面 `[原文件：/abs/path]` 只在这句里给了（file_extract 也有，但同为 B 级）；上下文里真实标记本身可见。

### B2 · R+D · render_chart description 的「复制图片行」句
- `backend/framework/mcp/tools/render_chart.py:23-24` `"none — do not ask for data you can compute. Returns a markdown image "` `"line — copy that line into your reply EXACTLY as returned to display the chart. "`
- 强制：`backend/framework/core/orchestrator.py:85` `def _append_missing_asset_links(text: str, turn_messages: List[Dict[str, Any]]) -> str:`
  （docstring：`render_chart / deck_export_pdf 的回执要求模型「原样复制这行 markdown」，但弱模型 经常丢` … `凡 /api/v1/files/ 链接未出现在最终文本里的一律补挂。`），
  `:1491` 收尾必经 `text_ = _append_missing_asset_links(`。使用时刻回执也说：`render_chart.py:103-104`
  `"Chart rendered successfully. To show it to the user, include this exact markdown "` `f"line in your reply:\n![{alt}]({url})"`。
  同一前缀另有 `session.py:128` `… copy the returned markdown image line into your reply verbatim.`
- 省：g4 21 / q35 22。快照变（snap:129）。改路由语料。来历：根提交。
- 评测：render_chart.* ×3、prompt:charts.* ×3（只判首个实质调用，**不判回复里有没有图片行**）。
- 风险：图片从「行文中」挪到「末尾补挂」，排版变差；不会丢图。

### B1 · D · deck_set_slide description 的 "Charts take structured data …" 句
- `backend/framework/mcp/tools/deck_tools.py:101-102` `"image_full→image(+title). Charts take structured data — use REAL numbers from the "` `"conversation or tool results, never invented ones. Images render as styled placeholders "`
- 另一处（留，填参时最近）：`deck_tools.py:40-41` chart 参数 `"Structured chart data (you never write plotting code; use REAL numbers, "` `"never invented ones).",`；系统提示词 `session.py:129`（A10）。
- 省：g4 19 / q35 19。快照变（snap:44）。改路由语料。来历：根提交。评测：无。风险：与 A10 二选一，别同时删。

### B4 · D · deck_set_slide description 的 position 句
- `deck_tools.py:97-98` `"Add or replace ONE slide of the session deck. position 1..N replaces that slide, "` `"N+1 or omitted appends. Fill only the slots your chosen layout uses: "`
- 另一处（留）：`deck_tools.py:111` `"description": "1-based slide position: existing = replace, N+1/omit = append."},`
- 省：g4 17 / q35 17。快照变（snap:44）。改路由语料。来历：根提交。评测：无。风险：低。

### B7 · D/R · code_explore 参数 mode 的说明（整条删）
- `backend/framework/mcp/tools/code_explore.py:101` `"description": "explore (default) | symbol | impact | status | init"},`
- 另一处 / 强制：同声明 enum（`code_explore.py:100` `"mode": {"type": "string", "enum": list(_MODES),`）列全值；description `:85`
  `"hops that text search cannot. mode='explore' (default): free-form question or area, "` 给了缺省。
- 省：g4 17 / q35 22（q35 为近似）。快照变（snap:20）。参数说明不进路由语料。来历：4e790f46 2026-07-18 首版。
- 评测：code_explore.* ×3（判 project_path）。风险：几乎无。注意 code_explore 是 §7.14「走 shell」的失败件——本条与选不选它无关。

### B5 · R+D · deck_set_slide description 末句
- `deck_tools.py:104` `"Add slides one per call so the user can follow along in the live preview."`
- 强制：schema 一次只收一张（`deck_tools.py:97` `"Add or replace ONE slide of the session deck. …"`，参数是单个 layout + 各槽）。
  重复：`session.py:129` `deck_set_slide one slide at a time`；`deck_tools.py:68` `Call once, then add slides one at a time with "` `"deck_set_slide.`。
- 省：g4 16 / q35 16。快照变（snap:44）。改路由语料。来历：根提交。评测：无。风险：与 A9、P5 三处理由句至少留一处。

### B6 · D · write_document 参数 markdown 的第 2 句
- `backend/framework/mcp/tools/doc_write.py:45-46` `"description": "The COMPLETE document content in Markdown. This is the whole "` `"document — include all sections, tables and text.",`
- 另一处：同一参数第 1 句 "The COMPLETE document content in Markdown."；description（snap:185）`Write the full document content in Markdown: …`
- 省：g4 14 / q35 14。快照变（snap:185）。参数说明不进路由语料。来历：9f517cf3 2026-08-05 OfficeCLI·Word 生成波（提交说明无相关理由）。
- 评测：write_document.* ×3（不判 markdown 内容）。风险：模型只写大纲 / 半篇（评测看不出）。

### B9 · D · schedule_update 参数 schedule_id 的说明（整条删）
- `backend/framework/mcp/tools/schedule_manage.py:111` `"schedule_id": {"type": "string", "description": "Target task id (from schedule_list)."},`
- 另一处（留，含条件）：`schedule_manage.py:100-101` `"enable/disable it. Provide only the fields to change. Call schedule_list first if "` `"you are not sure of the schedule_id. Requires the user's approval."`
- 省：g4 14 / q35 17。快照变（snap:152）。参数说明不进路由语料。来历：根提交。
- 评测：schedule_update.zh.1/en.1/ja.1（判 schedule_id 等值）——**直接覆盖**。schedule_delete 的同句（`:150`）不在本批。
- 风险：低。

### B8 · D · code_explore description 末句
- `code_explore.py:90` `"project_path must be the absolute path of the repository."`
- 另一处（留）：`code_explore.py:99` `"description": "Absolute path of the code repository to inspect."},`（代码另会打回相对路径 `:47-49`）。
- 省：g4 12 / q35 11。快照变（snap:20）。改路由语料。来历：4e790f46。评测：code_explore.* ×3（判 project_path）。风险：低。

### B10 · R · register_api_tool description 末句（密钥邻接，建议 Opus 会话处理）
- `backend/framework/mcp/tools/register_tools.py:32-33` `"Settings key field after confirming. Declarations containing literal secrets "` `"are rejected."`
- 强制：`register_tools.py:111-113` `leak = pending.find_inline_secret(decl)` / `if leak:` / `return f"已拒绝：{leak}"`；
  `backend/framework/core/pending_registrations.py:37 def find_inline_secret(decl: Dict[str, Any]) -> Optional[str]:`（扫 headers 与全部字段）。
  规则本身（"NEVER put a real API key/token anywhere …"，`:29-31`）保留，所以不属「白撞」型。
- 省：g4 8 / q35 7。快照变（snap:117）。改路由语料。来历：44b569cc 2026-08-09 #79 首版。
- 评测：register_api_tool.* ×3（判 auth_env 有 / 无）。风险：威慑句没了；拦截不受影响。

### B11 · D/R · render_chart 参数 chart_type 的 "Chart kind."
- `render_chart.py:41` `"description": "Chart kind.",`
- 另一处 / 强制：同参数 enum（snap:129 `enum:[bar,barh,line,pie,scatter]`）；description `render_chart.py:18` `"Render a data chart (bar / barh / line / pie / scatter) …"`
- 省：g4 8 / q35 11。快照变。参数说明不进路由。来历：根提交。评测：render_chart.zh.1/ja.1（判 chart_type）。风险：无。

### B12 · R · file_extract description 末句
- `backend/framework/mcp/tools/file_extract.py:40` `"document -> full text. Read-only."`（删 " Read-only."）
- 强制：schema 无任何写入参数（`:50-56`）；`file_extract.py:43` `effect = "read"     # 审批策略分类：只读取，进程外无副作用`
- 省：g4 4 / q35 3。快照变（snap:56）。改路由语料。来历：根提交。评测：file_extract.* ×3。风险：无。

**B 级合计：g4 174 / q35 182**（每次被路由到时省；也计入 full 预算口径）。
其余几件（web_research、schedule_create、register_api_tool 其余句、file_extract 其余句）没有找到可整句删、又不碰钉句 / 失败形态的句子。

## 剧本（仓库五份；page 未纳入本批）

### P1 · D+R · research.md 第 4 步的括注（整括注删；存疑：事故波加的）
- `skills/research.md:21-22` `` `research-<topic>.md` (a bare filename lands in the session workspace; the tool `` / `returns a download link — copy that link verbatim into your reply). Structure:`
- 另一处（A 级 core，每轮在场）：`file_edit.py:339-341` write_file path `"Path to write: a plain filename (e.g. report-topic.md) lands in the "` `"session workspace and returns a download link for the user — …"`；
  回执 `file_edit.py:382` `f"Download link for your reply (copy verbatim): [{name}]({url})"`；补挂兜底 `orchestrator.py:85`（同 B2）。
- 省：g4 27 / q35 28。不影响快照。来历：72eb22a0 2026-07-16「[D1] 实机二轮三修：工作区落点」——
  原文「write_file/edit_file 相对文件名落 sessions/{sid}/assets/ 并返回出货链接（模型此前幻觉 /workspace/ 撞只读根 Errno 30，交付物无处安放）」。
- 评测：skill:research.* ×3 只判选中剧本，正文后续无覆盖。风险：事故波里剧本与工具同时补的，删剧本这半边后只剩工具声明那半边。

### P2 · D · briefing.md 开场第 2 句（存疑）
- `skills/briefing.md:7-8` `You are setting up a recurring briefing. The scheduled run executes with NO memory` / `of this conversation — the schedule's prompt is the entire specification it gets.`
- 另一处：同剧本规则 1 `skills/briefing.md:26-28` `**The scheduled prompt must be self-contained.** …`；schedule_create prompt 参数 `schedule_manage.py:71-72`
  `"Complete standalone instruction to execute on each run "` …（被路由时）。
- 省：g4 24 / q35 23。来历：57488a40 2026-07-16「[D1] 首批剧本 ×4」。评测：skill:briefing.* 只判选中剧本——无覆盖。
- 风险：开场的「为什么」没了，规则 1 仍在；schedule_create 是失败形态件，但这句管 prompt 自足、不管选不选它。

### P3 · R · deck.md 第 5 步第 2 句
- `skills/deck.md:22-23` `5. **`deck_export_pdf`** only when the deck is complete. Put the returned markdown` / `link in your reply, or the user cannot download it.`
- 强制：`orchestrator.py:85-106` 补挂（docstring 点名 deck_export_pdf）；回执 `deck_tools.py:197` `return ("PDF exported. Include this markdown link in your reply so the user can "`。
  补挂机制在根提交里就有，剧本 ba12f94d（07-16）晚于它——「or the user cannot download it」写的时候就不成立。
- 省：g4 18 / q35 18。来历：ba12f94d 2026-07-16「[R2a] Skill 剧本体系 … deck 试点」。评测：无（skill:deck 只判到 deck_init）。风险：无。

### P4 · D · deck.md 开场第 2 句
- `skills/deck.md:7-8` `You are building a presentation deck for the user. One deck per session; the user` / `watches it build live in the preview panel.`
- 另一处（几乎逐字）：`deck_tools.py:67-68` deck_init `(one deck per session; the user watches it "` `"build live in the preview panel)`；系统提示词 `session.py:129` 括注（A9）。
- 省：g4 17 / q35 18。来历：ba12f94d。评测：skill:deck.* ×3（判剧本后的 deck_init——唯一测到剧本正文之后行为的）。
- 风险：低；deck_init 声明不在场时（未路由）丢「一会话一份」。

### P5 · D · deck.md 第 4 步第 2 句
- `skills/deck.md:20-21` `4. **`deck_set_slide`, one call per slide, in order.** The user follows along in the` / `live preview — batching defeats that. Slide 1 is `title`.`
- 另一处：同步骤粗体标题（one call per slide）；`deck_tools.py:104`（B5）；`session.py:129`（A9）。
- 省：g4 16 / q35 15。来历：ba12f94d。评测：无。风险：与 A9、B5 三处理由句至少留一处。

**剧本合计：g4 102 / q35 102**（剧本被调用时省；均在 4000 上限内，不改 S5 结论）。

## 总计
| 级 | 条数 | gemma4 | qwen35 |
|---|---|---|---|
| A（每轮） | 13 | 161 | 165 |
| B | 12 | 174 | 182 |
| 剧本 | 5 | 102 | 102 |
互斥提醒：A10 与 B1 二选一；A9 / B5 / P5 三处理由句至少留一处（全删则只剩 deck_init 一处）。

## 表 1：看着像重复 / 复述，但不建议删（≤10）
1. 审批句：`session.py:126`、run_shell_command「so just call the tool directly, do NOT ask the user for permission in words」（`shell_exec.py:833-835`）、
   edit_file「The user approves each edit…」（`file_edit.py:250-251`）、write_file「The user approves each write.」（`:332`）——
   `TOOL_NORMS_AUDIT.md:140-142` 明确留着：「防口头求权准则的一部分，删除可能复发 26B 口头求权」；且有评测目标 prompt:no-permission-ask。
2. complete_step 三份「结果要带具体值」（`session.py:124` 从句、`orchestrator.py:224-227`、参数 `:234-236`）——事故后加：
   5034622b「长任务两侧确定性虚报完成（读完 8 站日志交不出任何数值）」。
3. edit_file「Never include line-number prefixes …」（`file_edit.py:248-250`）——代码不剥前缀，只会打回（`:144-147`），白撞型。
4. write_file path「(parent directories created if missing)」（`file_edit.py:342`；强制 `:368 os.makedirs`）——不知道就会先 shell mkdir（多一次审批）。
5. run_shell_command 凭据环境句（`shell_exec.py:851-853` 前半）——代码剥变量，但模型不知道就会对 gh / hf 认证失败瞎猜，白撞型。
6. rag_search「Default」以外的 category 说明、web_research 的钉句（`do NOT pre-translate` / `timeframe` / `conversation's language`，`test_tool_norms.py`）——被钉。
7. web_research「Runs a sandboxed search-and-read loop internally; you never see raw pages, only the digest.」（`web_research.py:34`）——没有可拦截的行为，不算严格 R；且改路由语料。
8. skill_invoke 整件（`skill_invoke.py`）——W-2 明定不动（「事故驱动措辞」，补中文例句 2/5 → 5/5）。
9. chart-report.md 规则 6（`skills/chart-report.md:38-41`）——补挂兜底会补真链接，但不删假链接；且写明是验收观测到的事故（`example.com/chart_link`）。
10. 系统提示词「Tool output overrides your own mental estimate …」（`session.py:127`）——与 run_math 句近似，但它是对全部工具的总则，且在 Math 条里（失败形态区）。

## 表 2：改写候选（不是整句删能解决的；留给下一批）
1. `session.py:128` Charts 条从句「and copy the returned markdown image line into your reply verbatim」——R（补挂），约 12 tok，A 级。
2. `orchestrator.py:194-197` update_plan 首句与 `session.py:124` 首句近乎同义——约 25 tok，A 级（各含独有信息，只能合并改写）。
3. `deck_tools.py:21-33` `_SIDE_SCHEMA` 被 left / right 引用、整段渲染两遍——约 40 tok，B 级（要改结构，不是删句）。
4. `render_chart.py:25-27` "For bar/line… For pie… For scatter…" 与各参数说明重叠——约 40 tok，B 级。
5. `file_extract.py:36-40` 各模式从句与 page / start / end 参数说明重叠——约 30 tok，B 级；`:34` 还写着不存在的工具名 `search_files`（应为 find_files）。
6. `file_nav.py:34` list_dir 首句「sub-folders first, then files with size and modified date」——输出自证，约 12 tok，A 级（从句）。
7. `session.py:127` 「(prefer one high-level SymPy call over hand-coded formulas)」与 run_math「Write SHORT high-level calls…」重叠——约 12 tok，A 级；在 Math 条里，慎动。
8. run_shell_command timeout「larger values are capped」——R（`_clamp_timeout`），约 5 tok，A 级；同括注里的 `max` 被 `test_shell_exec_timeout_clamp.py` 钉。
9. schedule_update 三个「(optional)」与 render_chart x_label / y_label「(optional)」——R（required 列表），每处约 3 tok，B 级。
10. memory_write valid_until「OPTIONAL,」——R（不在 required），约 3 tok，A 级；同句后半被 `test_temporal_and_pointers.py` 钉。

## 表 3：与 §7.14 失败形态直接相关、本批不许动的句子
1. 走 shell：`session.py:125` Tool preference 整条；`shell_exec.py:829-830` 「This is your PRIMARY tool — prefer the terminal …」；`:838-839` heredoc 禁令；
   edit_file「This is the PREFERRED way to modify files.」（`file_edit.py:250`）；render_chart「Give it STRUCTURED DATA ONLY — you never write plotting code.」（`render_chart.py:19`）。
2. code_explore（code_explore.zh/ja.1 → shell）：「follows dynamic-dispatch hops that text search cannot」与「Read modes auto-sync the index first.」（`code_explore.py:85-89`；后者是 R，但可能影响「索引会不会旧、不如 grep」的判断，故不动）。
3. remember ↔ memory_write：remember 整件（`orchestrator.py` REMEMBER_SCHEMA，含参数 note 与描述的重复）；memory_write「Write only when a fact is durable and non-obvious. If the user asks you to remember …」（`memory_write.py:36-37`）；`session.py:121` 末句「then save the answer with memory_write …」。
4. math_research ↔ run_math：`session.py:127` 「a complete multi-step problem … goes to math_research」；`run_math.py:30-31` 「For a multi-step problem that needs several dependent computations, use math_research instead.」。
5. 含糊不反问：`session.py:116`、`:117`、`:119`（Goal ambiguity 整条）。
6. schedule_create 被立即执行替代：schedule_create description 全部（「Use when the user asks for something periodic … or at a future time」与审批句，snap:143）。

## 没查清 / 未核实
- q35 token 是在 gemma4 渲染串上量的近似值（参数说明类条目偏差最大，B7 / B9 / B11 q35 可能高估 2–4）。
- A4（.bak）与 B3（标记字面）是否真算「多做一步 / 丢信息」只能靠真模型；已标存疑。
- `test_precommit_gate.py`（剧本走全量门）沿用侦察全文 §3 的结论，本次未重读。
- page 剧本（仓库副本）未纳入本批：它的骨架代码块不属 R / D 两类。

## 顺带
- 侦察全文的未决项已有答案：`backend/tests/test_model_eval_realtools_longchain.py:116-118`
  `@pytest.mark.skipif(not os.environ.get("MODEL_EVAL_LIVE_REGISTRY"), …)`——`test_snapshot_matches_live_registry` 缺省就跳过，不是该红没红。
- `skills/deck.md:32` 「max 6 per slide」与 deck_set_slide「(max 10, keep each short)」（`deck_tools.py:99`）矛盾；代码里没找到 bullets 上限。
