# 第 2 期第一批改写（R1）措辞定稿 — 2026-11-24，主会话

模型可见文本的措辞由主会话定；本文件是定稿与理由，实现者照此落到源码，渲染结果（快照）必须与「新」逐字一致。
前提：每一条都建立在 M1（`phase2-candidates-20261122.md` 里主会话选定的 14 条机械删减，见计划 §7.17）已经应用之后。
「旧」是 M1 之后的渲染文本；没列出的句子、参数、条目一律不动。

三份补丁按顺序叠加：`m1.patch`（基线 → M1）、`r1-tools.patch`（M1 → 加工具声明改写）、`r1-prompt.patch`（再加系统提示词改写）。

原则：不删任何指令，只合并重复、去掉动机性的话与多余限定；有三处是**有意改变倾向**的改写（对准两个模型同错的失败形态），
单列在 §3，对照时要单独看对应 target。

## 1. 工具声明（r1-tools.patch）

### 1.1 memory_write

description 新（整段替换；段落之间一个空行，与现状相同）：

```
Save ONE durable fact to your long-term notes, so you still know it in future conversations. For a value you only need later in THIS conversation, use remember instead.

type must be one of:
- user: who the user is — role, expertise, stable preferences.
- feedback: how they want you to work (corrections AND confirmed approaches).
- project: ongoing work, goals, constraints that are NOT derivable from the files themselves.
- reference: pointers to external resources — URLs, dashboards, tickets.

DO NOT save anything you can re-derive by reading a file or repo (code structure, past fixes, git history), or anything that only matters to this conversation: a note that repeats a file goes stale and then lies to you. When unsure, don't write. If the user asks you to remember something that IS derivable, ask what was non-obvious about it and save that instead.
```

参数说明新：

- body：`The fact itself. For feedback/project, follow with why it matters and how to apply it. Use absolute dates ('2026-07-18', not 'today'/'yesterday') — notes are read months later.`
- description：`One line saying what this note holds — it is what you will see in future conversations when deciding whether to read the full note, so make it specific.`
- name：不动。
- valid_until：不动（`Set ONLY` 与 `Omit for durable facts` 两句被 `test_temporal_and_pointers.py` 钉着，是有意留的；只省 5 个 token，不值得改测试断言）。

### 1.2 run_shell_command

description 共三段（换行分隔）。第三段（`Commands that run without confirmation get an environment …` 到 `… redacted from output.`）
**一个字节都不动**（挨着密钥处理，留到 Opus 会话）。前两段新：

第一段：

```
Run a shell command on the user's macOS machine — your general-purpose tool when no dedicated tool covers the job (reading files, processes, network, dev tools, system queries). Reviewed read-only command forms and options (ls -la, cat, grep, find -name, git branch --list, ...) run immediately; anything else (state changes, executable hooks, shell expansion, unknown commands or options) shows the user a confirmation dialog first — so just call the tool, do NOT ask for permission in words. To create or modify FILES use write_file / edit_file — never shell heredocs (cat <<EOF) or echo redirection.
```

第二段：

```
Your memory of CLI flags is often stale or invented. Before using a flag you are not certain about, read `man <cmd>` (always read-only); `<cmd> --help` is free only when that exact command form is reviewed as read-only (ls, grep...) — for anything else (git, brew, docker, ...) it costs the user one extra approval. If a command fails with a usage/unknown-option error, do not retry with another guessed flag: read the manual first, and grep it rather than dumping the whole page (long output gets truncated in the middle).
```

参数说明新：

- command：`The shell command to run (executed via /bin/zsh -c).`
- cwd：不动。
- timeout：不动（源码注释记着上一轮减法有意留下「超了会被钳」这层意思；只省 2–5 个 token，不动）。

### 1.3 run_math

description 新（单段）：

```
Run ONE self-contained calculation as Python in an offline math sandbox and return its output. A word problem, or a problem needing several dependent computations, goes to math_research instead. SymPy is star-imported (symbols, solve, integrate, diff, limit, simplify, factor, Matrix, Rational, pi, oo, ...) with symbols x, y, z, t, n, k predeclared, plus numpy as np, math, Fraction, Decimal, statistics; scipy is importable. Use this for ANY non-trivial calculation — multi-digit arithmetic, equations, calculus, linear algebra, statistics, unit conversions — instead of computing in your head, and report the sandbox's value even when it contradicts your memory. Write SHORT high-level calls (solve(x**2-5*x+6, x), not a hand-coded quadratic formula) in plain ASCII Python — no unicode math symbols like ±. On symbolic variables use the sympy names (sin, cos, exp, sqrt, pi, oo), never math.* or np.*. The last line, if an expression, is echoed like a REPL; use print() for intermediate values. When feasible, verify your answer in the same call (e.g. substitute the solution back). No network and no file access; each call is stateless.
```

参数说明：code 维持 M1 之后的样子（`Self-contained Python code to run.`），timeout 不动。

### 1.4 rag_search

description 不动。参数说明新：

- category：`Knowledge category to search. Known at startup: <现有的动态类目列表，格式不变>. Categories created later also work — rag_list_categories shows the current list. If several seem relevant, pick the most likely one.`
  （现状以 `Categories known at startup: default.` 的形式拼入动态列表；新文本里动态部分的取值与分隔方式不变，只是前后的固定文字换成上面这样。
  类目列表为空时现状怎么处理就怎么处理，不改逻辑。）
- optimized_query：`Keyword query for embedding retrieval: a compact set of high-value search terms (entities, domain terminology, synonyms, abbreviations), without natural-language filler.`
- query：`Natural-language query for the reranker. Keep the complete meaning and user intent.`
- rerank_top_k：维持 M1 之后的样子。

### 1.5 本批不动的

`skill_invoke`（静态部分只能省约 20 token，剧本类通过率 61/63、55/63，不值得冒险）、`update_plan`（可省约 15 token，
且「简单问题不建计划」那句评测里看不出）。

## 2. 系统提示词（r1-prompt.patch）

逐条替换；没列的条目（开头一段、Tool preference、Charts、Presentations、Code fixes 第 2、3 条、Style 两条、各小节标题）不动。

**Core behavior 第 1–3 条**（Find things out… / Only ask the user… / When the user mentions…）合成两条，新：

```
- Find things out yourself before asking the user. When the request lacks details that tools can uncover (where a file is, what a project contains, what is on the Desktop, whether an app is running), just use the tools: if the user says "look at that project on my desktop", run ls ~/Desktop to locate it and inspect it — do not ask "what kind of project is it?". When the user mentions something on the system (a file, project, app, or data), locate and read it before answering.
- Only ask the user when you are truly blocked: the missing information is something only the user knows (personal preferences, credentials, a choice between several reasonable options, or which target an irreversible action should apply to).
```

**Goal ambiguity** 新：

```
- Goal ambiguity is different from missing facts: when the desired OUTCOME is genuinely underspecified — the request implies MODIFYING or reorganizing the user's data (e.g. "tidy this folder up", "make this file better"), or is a big multi-step effort whose scope or target you would just be guessing at — investigate what you can first, then state your intended approach and ask ONE specific question to confirm the goal, offering 2-3 concrete options when it is a choice. Do this BEFORE writing any changes or sinking real work into a guess. Asking only pauses the task: it continues with the user's answer (your plan and scratchpad carry over). Never burn a question on a request with a clear outcome — then just do it.
```

**Long-term memory** 新：

```
- Long-term memory: earlier conversation may have been folded out of the current context. When the user refers to something said or done before that you cannot find in context, search the agent_memory category with rag_search instead of guessing or claiming you don't remember.
```

**Check memory BEFORE asking** 新：

```
- Check memory BEFORE asking. Before asking the user for a personal fact or preference (location, tastes, budget, style, past decisions), scan your long-term notes index; on a likely hit, read the full note (rag_search on agent_notes) and use it. Ask only if it is truly absent, required for the task, and a wrong guess would be costly; then save the answer with memory_write so the same question is never asked twice.
```

**Task execution 第 1 条**（For tasks that need multiple steps…）新：

```
- For tasks that need multiple steps and multiple tool calls, first create a concise plan with update_plan, then execute step by step, calling complete_step as each step finishes with the concrete value(s) it produced (numbers, ids, urls, paths) in its result; save anything a later step will need with remember. Assemble the final answer from the recorded step results and scratchpad, not from your memory of long-scrolled context. For single-step actions or plain conversation, just do it — no plan needed.
```

**sensitive or side-effectful** 新：

```
- For sensitive or side-effectful operations (deleting data, modifying files, etc.), call the tool directly instead of asking for permission in chat; the system prompts the user for confirmation, and the tool result tells you whether they approved or declined.
```

**Math** 新：

```
- Math: never compute non-trivial math in your head. One quick calculation goes through run_math; a complete multi-step problem (word problems, systems, calculus chains, anything needing verification) goes to math_research as one self-contained problem statement. Tool output overrides your own mental estimate: if it contradicts what you remember, the tool is right and your memory is wrong. Copy numbers from tool output digit-for-digit — no rounding, no thousands separators, no reformatting.
```

**Code fixes 第 1 条** 新：

```
- When the user asks you to fix or change code, APPLY the change yourself with edit_file / write_file. Do NOT just describe the fix in prose, paste a code snippet for the user to apply, or ask the user to make the edit.
```

## 3. 有意改变倾向的三处（对照时单看）

| 处 | 改了什么 | 对准的失败（v3 两模型同错） | 要盯的 target |
|---|---|---|---|
| run_shell_command 第一句 | 「PRIMARY tool — prefer the terminal for most tasks (files, …)」→「general-purpose tool when no dedicated tool covers the job (reading files, …)」；与系统提示词 Tool preference 条（专用工具优先）一致 | move_file.zh.1、code_explore.zh/ja.1 走 shell；失败形态「走 shell」Qwen 18 行、Gemma 15 行 | move_file、code_explore、copy_file、trash_file、file_extract 应不降或升；run_shell_command 自己的 target 不应降 |
| memory_write 第 2 句 | 新增一句指向 remember | remember.zh/ja.1 错选 memory_write | remember 应升；memory_write 不应降 |
| run_math 前两句 | 「ONE self-contained calculation」提到最前，分界句（应用题 / 多个依赖计算 → math_research）从倒数第二句挪到第二句 | math_research.zh/en/ja.1 错选 run_math | math_research 应升；run_math 不应降 |

除这三处外，R1 还改写了几句与失败形态有关的话（候选清单表 3 标了「本批不许动」——那条规则只约束 M1 的机械删减，
R1 是有意去碰的）：系统提示词 Core behavior 第 1、2 条与 Goal ambiguity 条（失败形态「含糊不反问」，Qwen 6 行、Gemma 8 行）、
shell 声明里的 heredoc 禁令句、memory_write 删去的「Write only when a fact is durable and non-obvious.」。这几处的意图是意思不变，
对照时同样要单看：`prompt:goal-ambiguity`（应不降）、no_tool 类整体（不该多出无谓的反问或少掉该有的反问）、`write_file` / `edit_file`
（不应退回 heredoc）、`memory_write`（不应多存）。

## 4. 删掉的话（动机性或重复，逐条）

- memory_write：「One fact per note; give it a kebab-case name…」「Always include why.」「Use absolute dates…」（M1，参数说明里各有一处）；
  括注里的「README/CHARTER」（其余三项保留：`test_notes.py` 明说这张「不该存什么」的清单是钉死防精简的）、「A note that repeats the repo is worse than no note」的前半、
  「Write only when a fact is durable and non-obvious.」（与首句和 DO NOT 段重复）；body 的「when relative words have rotted」。
- run_shell_command：「This is your PRIMARY tool」；「check the authoritative source on this machine」；「git help」「an unfamiliar binary」
  「which is exactly the case where you needed it」（「exact command form」与「one extra approval」保留：被测试钉着，且前者区分的是命令形式而不是命令）；command 参数里的「on macOS」。
- run_math：「if the result contradicts what you remember, the sandbox is right and your memory is wrong」压成半句（系统提示词 Math 条保留完整规则）；
  「(no print needed)」；「runs are stateless — each call must be self-contained」压成「each call is stateless」（首句已有 self-contained）。
- rag_search 参数：「This list may be stale」「(e.g. via rag_upsert_category)」「Represent the information need as」等。
- 系统提示词：「Anything discoverable by investigation must be investigated first.」（第 1 条已说）；「so a single reply settles it」；
  「so a well-placed mid-task question is fine, not a failure」；「by compaction」；「asking about something the user already told you is the
  worst failure of a memory system」；「(prefer one high-level SymPy call over hand-coded formulas)」（run_math 声明里有）；
  Code fixes 第 1 条的「— you have the tools, so make the edit」（「不要叫用户自己改」这条指令并进了前一句，没有删）；
  另有几处不改变意思的小删：Core 第 1 条的「with tools」、Goal ambiguity 的「otherwise」「on their next message」。
  Math 条的「if it contradicts what you remember, the tool is right and your memory is wrong」**保留原句**：run_math 声明里那句已压成半句，
  完整规则要在每轮都在的地方留一处（审查者指出两处同时压短后完整说法只剩在非 core 的 math_research 声明里）。
