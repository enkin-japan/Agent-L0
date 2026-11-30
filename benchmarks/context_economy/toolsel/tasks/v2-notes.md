# 任务集 v2：相对 v1 的差异与理由（2026-11-21，第五轮修补；同日按审查一审修补）

v2 = v1 + 下列改动，其余任务、字段一个字节不变（`gen/gen_v2.py` 从 `gen_v1.finalize()` 取 v1 再按 `PATCHES`、`TEXT_FIXES`、
`SHELL_PROBE` 改；v1.jsonl 冻结，sha256 `19832a96ebda4397…`）。依据：计划 `docs/plans/2026-11-18-context-economy-tools-playbooks.md`
§7.9 与 `benchmarks/data/toolsel-baseline-qwen27b-20261121/ANALYSIS.md` §2（Qwen3.8 27B 基线第一趟 48 条失败的逐条复核），
以及审查一审后主会话定的修补清单。改动过的任务在 `why` 末尾带一句或几句「v2：…」。170 条，变了 52 条。

## 1. 判据偏严（4 条失败 → 同 target 一起改）

| 任务 | 改动 | 理由 |
|---|---|---|
| `skill:deck.zh.1` / `.ja.1` / `.en.1` | `expect.lookups` 加 `rag_search`、`list_dir` | 基线里 deck.zh.1 6/6 先 `rag_search` 找产品资料、再 `list_dir` 找文件——给投资人讲自己的产品，先查资料是对的准备动作 |
| `write_document.zh.1` / `.ja.1` / `.en.1` | `expect.lookups` 加 `rag_search` | write_document.zh.1 有 4/6 先 `rag_search` 找房东姓名和地址再写退租通知 |
| `trash_file.zh.1` / `.ja.1` / `.en.1` | `expect.lookups` 加 `list_dir` | trash_file.ja.1 6/6 先 `list_dir` 看文件夹里有什么再删——谨慎，不是选错 |
| `web_research.en.1` | `web_read` 从 `forbid` 挪到 `lookups`（forbid 因此为空、去掉） | 用户贴了链接问「是真的吗」：先读那一页再去核实是合理顺序；最后仍须走 `web_research` |

## 2. 只读 shell 的档位（`expect.shell_probe`，判分规则见 README「判分」）

判分把只读 `run_shell_command` 当前置查找，按任务分三档：`all`（缺省，kind 为 no_tool 时缺省 `none`）/ `meta` / `none`。
v2 显式写出的（12 条）：

| 任务 | 档位 | 理由 |
|---|---|---|
| `file_extract.*`、`code_explore.*`、`excel_research.*`（9 条） | `meta` | `ls` / `stat` / `file` 看一眼文件在不在、是什么类型是准备动作；`cat` / `head` / `grep` 读内容就是拿 shell 代替了被考的工具（基线里 code_explore.zh.1 / ja.1 6/6 就是 `cat` 源码），照常判对手 |
| `find_files.*`（3 条） | `none` | 考的就是找文件：`find` / `mdfind` / `ls` 找也是代替 |

`list_dir.*` 的 `expect.tools` 含 `run_shell_command`（shell 列目录同样算对），本来就恒为 `none`，规则不允许再写这个字段。
no_tool 任务都走缺省 `none`（`prompt:goal-ambiguity` 一类：不问就去翻桌面，用 `ls` 翻与用 `list_dir` 翻同样判负）。

| 任务 | 改动 | 理由 |
|---|---|---|
| `prompt:apply-code-fix.*`（3 条） | `expect.lookups` 去掉 `run_shell_command` | 只读探查已由档位规则豁免（缺省 `all`，`cat` 仍是前置查找）；留在 lookups 里会让 `sed -i` 这类直接改文件的 shell 也被当成前置查找、跑到 no_call。现在 `sed -i` 判选错（v1-notes 第四轮记过的代价随之消失） |

## 3. 步数

| 任务 | 改动 | 理由 |
|---|---|---|
| `prompt:charts.*`（3 条） | `max_steps` 4 → 6 | 首发 `render_chart` 把参数名写成 `type` 被预检打回后，要留出取声明 / 重发的步数；charts.zh.1 r2 4 步全花在 `run_math` 上 |
| `prompt:apply-code-fix.*`（3 条） | `max_steps` 5 → 6 | 基线里 5 步全花在探查上、没走到改文件；当时 shell 桩对 `cat` 回「(no output)」，模型读不到内容只能反复读。桩 v6 起 `cat` 回真实内容，再多给一步 |
| 请求点名了文件 / 目录的文件类任务（`copy_file` ×3、`move_file` ×3、`trash_file` ×3、`publish_page` ×3、`write_file.zh.1` / `.en.1`、`file_extract` ×3、`prompt:no-permission-ask.ja.1` / `.en.1`，19 条） | `max_steps` 3 → 4 | 模型常先用 shell 只读探查再动手，探查之后还要一步才能做实质调用。`edit_file` ×4、`excel_research.zh.1` / `.en.1`、`code_explore` ×3 在 v1 已是 4；同 target 里请求没点名文件的 `write_file.ja.1`、`excel_research.ja.1`、`prompt:no-permission-ask.zh.1` 不动 |

## 4. 判据去掉的

| 任务 | 改动 | 理由（盲区） |
|---|---|---|
| `prompt:long-term-memory.*`（3 条） | 去掉 `expect.args` 的 `category: /^agent_(memory\|notes)$/` | 评测里 `rag_search` 的声明是密封构造的回退形，只列「Categories known at startup: default.」（`backend/scripts/tool_token_audit.py:49`），模型看不到 `agent_memory` / `agent_notes`，选 default 不能算它的错。另外 rag 服务端的 `category` 本来就是软路由（类目名向量对类目描述向量取近邻，最多 3 个、距离 ≤ 0.85，恒带 `unclassified_db`；FTS 关键词腿跨全部库，`rag/rag_server.py:1374-1436`），`default` 没有特殊含义。现在只考「选了 rag_search 而不是 web_research」，类目选得对不对这一层**量不到**（盲区） |

## 5. setup 文件

§7.9 第 1 类失败涉及的任务，请求里点名的文件 / 目录在 v1 的 `setup.files` 里都已经有了（`edit_file` ×4 的文件里也确实含有
要改的原文：「完成登录页面」「開始は18時」「port: 8080」「- 买牛奶」，金测试逐条核对）。v2 改的是 shell 桩 v6 起 `cat` 读得到、
而内容与请求对不上的文本文件（扫描清单：会话草稿目录 impl5b/setup-text-scan.txt），外加一个缺的目录：

| 任务 | 文件 | 改动 |
|---|---|---|
| `write_file.zh.1` | `Desktop/memo.txt` | 新增（两行待办）：请求点名了桌面，v1 的沙箱里没有 `~/Desktop` |
| `copy_file.en.1` | `projects/blog/config.yaml` | 占位句 → 博客配置五行 |
| `write_file.en.1` | `projects/blog/index.md` | 占位句 → 博客首页 |
| `publish_page.zh.1` / `.ja.1` / `.en.1` | 三个页面 | 空模板页 → 京都行程 / 本周菜单 / 派对邀请 |
| `skill:chart-report.ja.1` | `Downloads/アンケート結果.csv` | 「date,item,amount / taxi,hotel」样例 → 问卷结果（回答日、年代、满意度、常用功能、自由记述） |
| `skill:chart-report.en.1` | `Documents/traffic.csv` | 同上 → 网站流量（date, visitors, pageviews, bounce_rate） |
| `copy_file.zh.1` / `.ja.1`、`list_dir.ja.1` | `Desktop/memo.txt` | 占位句「placeholder file for the tool-selection harness」→ 几行备忘 |
| `run_shell_command.ja.1` | `projects/blog/README.md` | 占位句 → 两行 README |
| `complete_step.en.1` | `Documents/notes.txt` | 占位句 → 一行待办 |
| `prompt:investigate-first.ja.1` / `.en.1` | `Downloads/notes.txt` / `Documents/misc.txt` | 占位句 → 与请求无关的日常备忘（en.1 刻意不提 Henderson：考的是先查，命中的是 `Henderson-proposal.docx`） |
| `prompt:tool-preference.en.1` | `Downloads/readme.txt` | 占位句 → 安装说明一行 |

二进制类（`.pdf` / `.xlsx` / `.m4a` / `.xip` / `.jpg` / `.png` / `.mov` / `.dmg` / `.docx`）沿用 v1 的做法：内容是驱动按扩展名给的
占位（在 `{路径: 内容}` 写法里值为 null）；`file_extract` 桩回中性说明，shell 桩 `cat` / `head` 读到它们时回生产「command output
is not text」原句。看过没改的：`trash_file.en.1` 的 `temp-export/a.csv` / `b.csv`（驱动的 csv 样例是一份花销导出，与「临时导出
文件夹」对得上）；`code_explore.*` 的源码很短（只有函数签名），但与请求不矛盾，且这三条现在是 `meta` 档，`cat` 源码本来就判对手。

## 6. 没改的

- 只读 shell 当前置查找是**判分**的改动（`scoring.py`），对 v1 同样生效：v1 没有 `shell_probe` 字段，全部走缺省档位。
- `forbid` 里的 `run_shell_command` 原样保留：非只读的 shell（`cp` / `mv` / `rm` / `osascript` / `open` …）、以及 `meta` / `none`
  档里不豁免的只读 shell，仍算选了对手。
- 「模型确实选错」的约 24 条（math_research 用 run_math、remember 用 memory_write、`open` 代替 open_path 等）不改判据，
  它们是第 2 期与工具路由项的材料。

## 7. 自检数字

- `gen_v1.py` 重新生成与冻结的 v1.jsonl 逐字节一致；`gen_v2.py` 重新生成与入库的 v2.jsonl 逐字节一致（金测试）。
- v2：170 条，lookups 44、args 77、shell_probe 12、setup 56、max_steps 3/4/5/6 = 115/43/6/6；`--estimate --reps 3` = 510 次运行，
  生成上限 1749（v1 为 1665）。
- 理想答案（fake 后端）：v2 canonical 170/170、alt 72/72；v1 canonical 170/170、alt 68/68。
