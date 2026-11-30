# 第 2 期第二批（R2 改写 + S1 结构）定稿 — 2026-11-30，主会话

模型可见文本的措辞由主会话定；本文件是定稿与理由，实现者照此落到源码，渲染结果（快照）必须与「新」逐字一致。
前提：第一批（M1 + R1）已合入主检出（计划 §7.21），「旧」是现在主检出的渲染文本；没列出的句子、参数、条目一律不动。
事实依据：账本与逐字原文是 11-30 侦察量的（合入后每轮固定成本 gemma4 5885 / qwen35 5879），被测试或注释钉住的句子清单见 §5。

两份补丁按顺序叠加，各自是下一次起机的一条候选臂：

- `r2.patch`（基线 → R2）：§1 的工具声明改写、§2 的系统提示词一条、§3 的一处错名修正。预计每轮省约 110 token。
- `s1.patch`（R2 → S1）：§4，把 `memory_write` 移出每轮常驻的 core 清单。预计每轮再省约 435 token。

起机时的三臂：base（现行主检出）/ r2 / s1（= r2 + s1.patch）。

原则同第一批：不删任何指令，只合并重复、去掉动机性的话与多余限定。有意改变倾向的只有 §1.1 一处，单列在 §6。

## 1. 工具声明（r2.patch）

### 1.1 remember

description 新（整段替换，单段）：

```
Save one short note to your scratchpad — a concrete value you will need LATER in this conversation (a url, an id, a file path, a number, a name). You do not need a plan to use it: when a tool result gives you a value you may need again, or the user asks you to note one for use later in this conversation, call remember with it right away — raw tool results are shortened or dropped as the conversation grows, while the scratchpad is carried into the summary when older turns are folded, and during a planned task it stays visible in every later step. For a fact to keep across conversations, use memory_write instead.
```

参数 `note`：不动。

### 1.2 edit_file

description 新（整段替换，单段）：

```
Edit an existing text file by exact string replacement — the PREFERRED way to modify files. old_string must match EXACTLY ONE location: copy it verbatim from the file (whitespace and line breaks included) and extend it with surrounding lines until it is unique. Keep each edit SMALL (old_string at most ~10 lines); for a big change make a SERIES of small edit_file calls, one per spot. Never include line-number prefixes like '  14 | ' in old_string — they are display decoration, not file content. The user approves each edit before it is applied.
```

参数说明新：

- old_string：`The exact text to replace.`
- path、new_string：不动。

### 1.3 write_file

description 新（整段替换，单段）：

```
Create a new text file or completely overwrite an existing one. Use this ONLY for new files or full rewrites — to change part of an existing file, use edit_file instead (smaller, safer, easier to review). An existing file is backed up as <path>.bak before overwriting. The user approves each write.
```

参数 `path`、`content`：不动。

### 1.4 rag_search

description 新（整段替换，单段）：

```
Search the user's LOCAL knowledge base — documents they ingested (notes, files, papers, manuals, records). Use it when the answer likely lives in the user's own stored documents ('what did that report say'). It knows NOTHING about the public web or current events: for news, prices, or up-to-date public facts use web_research instead. If a first search misses, retry ONCE with rephrased keywords (synonyms, or the language the documents are written in) before concluding the knowledge base doesn't have it.
```

参数说明：全部不动（三条在第一批已改写）。

### 1.5 本批不动的常驻件（及理由）

- `skill_invoke` 整件：源码注释钉了多语言例句与斜杠形态（`skill_invoke.py:20-21`），W-2 明定不动，剧本类任务通过率高。
- `update_plan`、`complete_step` 整件：Gemma 上有过「改写臂先列计划变少」的疑点（§7.19），在弄清之前不碰计划类元工具；
  `complete_step` 三处「结果带具体值」是事故后加的（候选清单表 1）。
- `get_tool_schema`：两条测试钉措辞，本身只有 42 token。
- `find_files`、`list_dir`：description 各约 50 token，没有重复可并。
- `run_shell_command` 第 3 段（凭据环境）与 `timeout`：密钥邻接 / 测试钉住，同第一批。
- `write_file` 的 `path` 参数：「parent directories created」在候选清单表 1 里列为不删。
- 目录行 47 条 summary：文本只占 385 token，且进路由语料，改它会混淆对照。

## 2. 系统提示词（r2.patch）

只改 Task execution 的 Presentations 一条，其余条目一个字不动。

新（整条替换）：

```
- Presentations: to make slides / a PPT, use the deck tools — deck_init once, then deck_set_slide one slide at a time; for more than a few slides, plan the outline first with update_plan. The deck changes ONLY through deck tool calls: to revise or fill in a slide, call deck_set_slide with its position and the complete new content. Never tell the user you refined, polished, or completed slides unless you actually called the tools in this turn.
```

本批不动的系统提示词条目：intro、Tool preference（§7.14 失败形态相关，且与 shell 声明的自称要保持一致）、Charts、
Code fixes 的「Before editing」「After editing」两条（已经很紧，且 Gemma 的代码修复任务在第一批对照里有一条整任务翻转待复查）、Style 两条。

## 3. 错名修正（r2.patch）

`file_extract` 的 description 里写了不存在的工具名 `search_files`（应为 `find_files`，计划 §7.17 记下未修）。只换这一个词：

- 旧：`file discovered via list_dir/search_files (e.g. a PDF found in a folder). `
- 新：`file discovered via list_dir/find_files (e.g. a PDF found in a folder). `

`file_extract` 不在 core，它的 description 进路由语料；这一处改动会让 `text_hashes.tools.file_extract.full` 变化，对照时把
file_extract 这个 target 单列出来看（它本来就是已知的「走 shell」失败件之一）。

## 4. 结构：memory_write 移出 core（s1.patch）

`config.yaml` 的 `tool_routing.core` 清单删掉 `memory_write` 一行（`config.yaml` 是红线文件，这份补丁由主会话亲手出）。
效果：`memory_write` 的完整声明（gemma4 458 token）不再每轮常驻，只留一行目录（约 22 token）；任务建立时若被词法路由选中
（top_k=6）则完整声明照常进前缀；否则模型要先 `get_tool_schema` 或直接猜参数。

为什么值得试：它是 13 件常驻声明里最大的一件（占每轮固定成本 7.8%），而写长期笔记在多数对话里一次都不发生。
为什么可能不行（对照要回答的问题）：
1. 长期笔记是「主动」行为——模型看不到那四种类型的说明时，还会不会想起来存？（看 memory_write 这个 target 与「目标之外多存」）
2. Gemma 从不调 `get_tool_schema`，靠猜参数被预检打回再重发（§7.12）；`memory_write` 有四个必填参数，猜错的代价是多一轮往返。
   （看 memory_write 任务的生成次数与预检打回次数）
3. 「不该存什么」那段清单不在每轮都在的地方了，会不会多存？（看「目标之外多存」的次数）
4. `remember` 与 `memory_write` 的分界现在各自声明里都有一句；`memory_write` 的声明不常驻之后，`remember` 那句成了唯一每轮在场的分界。
5. `memory_write` 移出 core 后进入词法路由的候选集（`tool_disclosure.py:221-225`），所有任务的打分与入选都可能跟着变——这是 s1 臂
   相对 r2 臂多出来的一个混杂变量，不只影响记忆类任务。对照时看 s1 相对 r2 的「离线路由集合」变了多少条任务。
6. 「被路由选中时完整声明照常进前缀」只在立了任务的轮次成立；写长期笔记的典型场景是不立计划的聊天轮，那时不路由，
   模型只看得到一行目录。所以这条不能当作缓解来指望。

通过标准比改写臂严：memory_write 这个 target（两模型现在都是 12/12）不得下降超过 1 行，「目标之外多存」不得上升，整体不出噪声。
不过就不合入，`memory_write` 留在 core。

`memory_write` 的目录行 summary（「记下长期要记住的用户事实或偏好」）不动。

## 5. 钉住的句子（实现时核对，撞上就停下来报告，不要改测试）

- remember：`"You do not need a plan to use it"`（`test_orchestrator_lifecycles.py:877`）——新文本保留。
- rag_search：`"LOCAL"`、`"web_research"`、`"retry ONCE"` 必须在；`"external sources for verification"` 不得出现
  （`test_tool_norms.py:39-42`）——新文本满足。
- edit_file / write_file 的「The user approves…」句（防口头求权，`TOOL_NORMS_AUDIT.md:140-142`）——保留。
- edit_file 的行号前缀句、「PREFERRED way」——保留。
- heredoc 禁令的主本在 `run_shell_command`（`file_edit.py:251`、`:330` 的注释）——edit_file / write_file 里不加回。
- 路由三条测试（`test_tool_disclosure.py:166-184`）：`file_extract` 的错名修正会改路由语料，三条必须仍过。
- core 清单若被测试逐项钉住，`s1.patch` 需要带上对应测试的改动——这是唯一允许改测试的情形，且要在报告里单列。

## 6. 有意改变倾向的一处（对照时单看）

`remember`：两个模型在 remember 任务上都差（第一批 Qwen 3 → 5 / 9，Gemma 0 / 9），失败形态里有「嘴上说已经记下、却没有调用工具」。
新文本做了三件事：
1. 触发条件加上「用户让你记一个本次对话里待会要用的值」（原文只说工具结果里出现的值；限定「in this conversation」是为了不把
   「记一下我的偏好 / 某个长期事实」引向 remember——对照时单看 `memory_write.zh.2` 这类「记一下：…」的任务）；
2. 「right away」前移到调用指令上，去掉结尾那句泛泛的「Write down key intermediate results…」；
3. 加一句与 `memory_write` 的分界（第一批已在 `memory_write` 那边加了对称的一句）。

要盯的 target：remember、memory_write、「目标之外多存」。

## 7. 删掉或并掉的话（逐条）

- remember：「in ordinary conversation too」并进「You do not need a plan to use it」；「so you never have to re-derive or re-fetch what you
  already found」（动机）删；「每步可见」仍限定在有计划的任务里（记事板只在计划非空时渲染进任务块，`orchestrator.py:1579-1582`；
  一审指出初稿把这个限定并掉了，已改回）；「Write down key intermediate results the moment you obtain them, instead of trusting they will stay in view.」
  并为「right away」。
- edit_file：「old_string is replaced with new_string」删（参数名自明）；`old_string` 参数说明里与 description 重复的括注删。
- write_file：「with the given content」删；「with a small unique snippet」删（edit_file 自己的声明说了）；.bak 句改主动为被动、缩短，信息不变。
- rag_search：括注里的例子合并（notes/manuals/records 并进文档类型列表）；「stored」去重。
- Presentations：前两句并一句；「an existing slide … with that slide's position」缩为「a slide … with its position」。
