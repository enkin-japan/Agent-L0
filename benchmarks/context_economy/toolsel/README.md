# toolsel：工具选择评测（宽而便宜的一层）

计划：`docs/plans/2026-11-18-context-economy-tools-playbooks.md` §7.3。每批精简模型可见文本（系统提示词、
工具声明、目录行、剧本清单）之前和之后各跑一次，按 `target` 对比「选对工具」「参数合法」的通过率。
剧本端到端那一层不在这里。（与计划 §7.3 的出入：任务集放在本目录 `tasks/`；`max_steps` 缺省 3，
容得下「取声明 → 调用」或「猜参数 → 打回 → 重发」。）

## 怎么跑

仓库根目录下（fake / 离线路由 / 估算都不联网、不起服务、不载权重，只载 `backend/models/` 里的分词器）：

```sh
PY=backend/.venv/bin/python
D=benchmarks/context_economy/toolsel

$PY $D/run_toolsel.py --backend fake --out /tmp/toolsel-dry            # 干跑样例任务集
$PY $D/run_toolsel.py --offline-routing [--out DIR]                   # 离线路由层表
$PY $D/run_toolsel.py --estimate --reps 5 --model Qwen3.8-27B-INT4    # 生成次数上限 + 前缀 token
$PY $D/compare.py <A 产物目录> <B 产物目录> [--out compare.md] [--force]  # 按 target 对比
```

真模型（起机 / 租约由主会话负责，本目录不含任何起机脚本）：

```sh
INFER_REMOTE_HOST=<算力端> INFER_API_KEY=… $PY $D/run_toolsel.py --backend remote \
    --model Qwen3.8-27B-INT4 --tasks <任务集> --reps 5 --out <产物目录>
```

远端后端沿用 `context_knee/run_knee.make_engine`（同一组环境变量，只拉分词器、身份护栏）。其余参数：

| 参数 | 缺省 | 说明 |
|---|---|---|
| `--ids a,b` / `--limit N` | — | 过滤任务 |
| `--seed` | 0 | 逐 run 种子 = seed×1000+rep，进请求体（服务端是否用上无回执） |
| `--sampling k=v` | — | 同 run_knee |
| `--run-timeout` | 300 | 单 run 墙钟上限（秒，0 = 不限）；超时记一行驱动异常（`error_kind=timeout`） |
| `--max-consecutive-errors` | 5 | 连续这么多次驱动异常 / 超时即中止整批（`status=aborted`，退出码 3） |
| `--fake-delay` | 0 | fake 后端每次生成前等待的秒数，只给测试与演练中断 / 超时用 |
| `--sandbox DIR` / `--keep-sandbox` | mkdtemp，跑完删除 | 沙箱根须不存在或为空目录 |

前后对照 = 在两个代码状态下各跑一次再 `compare.py`；驱动里没有换文本的机制。两次必须可比（同模型、后端、
采样、reps、任务集、桩与驱动代码，见「对比」），否则 `compare.py` 拒绝。**同一版本只跑一遍**：驱动给每次运行发
固定种子（seed×1000+rep），同一 `--seed` 再跑一遍只是同种子复现（Qwen 27B 基线两遍逐行一致 510/510），量不到噪声；
抽样差异看同一批里 rep 之间的差异（`compare.py` 的「rep 间差异」段）。前后对照用相同的 `--seed`（成对）。

## 任务集

- `tasks/v1.jsonl`：170 条，**冻结**（基线产物按它的 sha256 `19832a96…` 记录），唯一出处 `tasks/gen/gen_v1.py`；
  判据审查与局限见 `tasks/v1-notes.md`。
- `tasks/v2.jsonl`：v1 + 第五轮修补（Qwen 27B 基线第一趟的失败复核，计划 §7.9），唯一出处 `tasks/gen/gen_v2.py`
  （从 `gen_v1.finalize()` 取 v1 再按 `PATCHES` 逐条改，别的不动；重新生成 v1 仍须与冻结文件逐字节一致，金测试钉住
  v1 的 sha256）。改动：`skill:deck.*` 的 lookups 加 `rag_search` / `list_dir`；`write_document.*` 加 `rag_search`；
  `trash_file.*` 加 `list_dir`；`web_research.en.1` 的 `web_read` 从 forbid 挪到 lookups；`prompt:charts.*` 与
  `prompt:apply-code-fix.*` 的 `max_steps` 6、lookups 去掉 `run_shell_command`；请求点名了文件 / 目录的文件类任务 `max_steps`
  不足 4 的提到 4；`expect.shell_probe`：`file_extract.*` / `code_explore.*` / `excel_research.*` = `meta`、`find_files.*` = `none`；
  `prompt:long-term-memory.*` 去掉 `category` 判据；`cat` 读得到的文本类 setup 文件换成与请求对得上的内容（v1 是按扩展名的
  占位内容或对不上的样例）。理由与逐条清单见 `tasks/v2-notes.md`，覆盖统计
  `tasks/gen/coverage-v2.txt`（`gen_v2.py --coverage`；`coverage.txt` 仍是 v1 的）。
- `tasks/v3.jsonl`：v2（冻结，sha256 `5d5b39b4…`）+ 第六轮（计划 §7.12，Gemma 4 31B v2 基线复核），唯一出处
  `tasks/gen/gen_v3.py`（从 `gen_v2.build()` 取 v2 再改）。只改：`write_document.*` 的 lookups 加 `find_files` / `list_dir`；
  时间类 `reminder_add.*` / `calendar_add.*` / `schedule_create.*` / `schedule_update.*` 的 lookups 加 `get_current_time`
  （已有的不重复加，`schedule_create.*` 本来就有）。差异见 `tasks/v3-notes.md`，覆盖统计 `tasks/gen/coverage-v3.txt`。
- `tasks/v4.jsonl`：v3（冻结，sha256 `df0f8da1…`）+ 第七轮（计划 §7.14，两份 v3 基线里仍是评测造成的失败），唯一出处
  `tasks/gen/gen_v4.py`（从 `gen_v3.build()` 取 v3 再改），只改 5 条：`complete_step.ja.1` 给 run_math 固定回执、
  `web_research.en.1` 给 web_read 固定回执（`receipts`，见任务文件一节）、`schedule_create.ja.1` 补 `Desktop/請求書/` 的
  setup、三条 `schedule_create.*` 的 lookups 加 `find_files`。差异与 v3 / v4 数字的可比性见 `tasks/v4-notes.md`，
  覆盖统计 `tasks/gen/coverage-v4.txt`。
- `tasks/v5.jsonl`：v4（冻结，sha256 `97a0fd53…`）+ 第八轮（计划 §7.22，注册表补齐 rag_admin 7 件），唯一出处
  `tasks/gen/gen_v5.py`（从 `gen_v4.build()` 取 v4 再改），只改 17 条：`expect.lookups` 含 `rag_search` 或 target 是
  `rag_search` 的 16 条在 lookups 末尾加 `rag_list_categories`；`run_shell_command.en.1` 的 `why` 引文跟上现行声明。
  差异见 `tasks/v5-notes.md`，覆盖统计 `tasks/gen/coverage-v5.txt`。
- 理想答案自检（`tasks/gen/ideal.py <任务集> <out> --variant canonical|alt`）在 fake 后端对 v1–v5 五份任务集都应逐条 PASS
  （金测试钉 v4 与 v5，驱动 `toolsel-fixed-v9`、注册表 63 件）；alt 里含「先用 shell 只读探查再动手」、v2 / v3 新前置查找的写法、
  「立计划后先 complete_step / 先 remember 再干活」，以及 v5 那 16 条「先调 rag_list_categories 再走原写法」。

## 生产形态与复用

一条任务 = 一条用户消息，新建 `ChatSession` 后直调 `Orchestrator.run_turn`（与 `run_knee --orchestrator`
同一套路）：`DEFAULT_SYSTEM_PROMPT`、注册表条目的 `tool_schema_mode`（四条都是 catalog）、`config.yaml`
`agent` 段原样（core 清单、BM25 `top_k`、护栏、goal_verify）、四个元工具、环境块、方言（按 `--model` 的
条目选 gemma4 / qwen35）。生成参数取 `framework/api/routes.py` 的表单缺省（`enable_thinking=False` 即
dynamic 策略下首轮思考、`max_tokens 4096`、`temperature 0.2`、`min_p 0.05`）。

| 部件 | 来源 |
|---|---|
| 生产确定性工具 56 件 + 元工具的声明、summary、core、top_k | `context_knee/prefix.production_toolset()`（= 预算闸 / ledger 的密封构造） |
| rag_admin 7 件的声明与 summary（v9 起；注册表共 63 件，RAG 在线时的生产形态） | 生产 `rag_admin.py` 的类（`run_toolsel.rag_admin_tools`）：模块体 import 时的 `/health` 探活在评测侧打断——载入放在 `requests.get` 打断（`tool_token_audit.hermetic_construction`）与 socket 层断网（`no_network`，有任何连接 / 解析尝试即报错退出）两道闸里，整个装注册表过程同样断网；不改生产代码。插在生产注册顺序里的位置（模块名排序，`rag_search` 之前） |
| `skill_invoke` | 真工具；剧本表 = 沙箱里的仓库五份（repo 目录）+ `docs/plans/demo-20261111/page.md`（用户目录，第六份） |
| `get_tool_schema` / 参数预检打回附声明 | 编排层真实现 |
| 其余工具的执行 | `ToolselStub`（继承 `orch_stubs.UsableStub`：生产效果分类、缺参回执）；顺序：生产参数预检打回的调用不执行（拿不到下面任何一种回执）；缺参 → 生产缺参回执；任务写了 `stubs` 或 `receipts`（v8 起）的那件 → 任务给的文本（两者不许同名；只是字符串，从不执行模型写的代码）；否则每件一段固定文本，计算类复用 orch_stubs 的确定性实现。`list_dir` / `find_files`（v5 起）：直接调生产 `file_nav` 的 `execute`，回执与生产逐字相同（金测试比对）——`list_dir` 只对落在本 run 沙箱家目录里的路径调用（单层、文件夹带 `[dir]`、不存在 / 是文件回生产原句），家目录之外一律回生产「path not found」原句；`find_files` 把生产调的 `mdfind` 换成只搜沙箱家目录的替身（`-name` = 名字包含、不分大小写；内容模式 = 每个词都出现在名字或文本内容里），家目录外的 `folder` 回生产「folder not found」原句。`calendar_list` 不带日期时从环境块时钟的当天起（v5 起；此前 orch_stubs 写死 2026-01-01）。检索两件（`rag_search` / `rag_get_context`）回生产「空库 / 无切片」的原句（`orch_stubs.do_rag_search` / `do_rag_get_context`，金测试对生产 `execute` 逐字比对）——不编造命中，免得模型去追一份不存在的笔记（v3 起）。rag_admin 7 件（v9 起，`rag_admin_text`）：只读的 `rag_list_categories` 照生产「有类别」分支的格式列出 `rag_search` 声明里唯一的类别 `default`（`Found 1 categories:` + `- default: …`，描述为合成样例）；写入类（入库、建 / 改 / 删类别、删文档、标过时、重分拣）回生产成功路径的形状（rag 服务的 msg 原文 + `rag_admin.py` 追加的英文尾句，参数原样嵌入），不做生产的类别存在性 / id 合法性校验。只是字符串，不联网。`file_extract`：路径（`~` 按沙箱家目录展开）解析到本 run `setup.files` 里的文件时，文本类直接调生产 `read_text_range` 回真实内容（`file_extract.py:121-124` → `ingestion/parsers/text.py:36-56`），PDF / 音频 / Office 类只有占位内容、回一句中性说明；其余一律回生产「文件不存在」原句（`file_extract.py:79`），不读沙箱外（v4 起，此前任何路径都回三行样例，`edit_file` 的 old_string 永远对不上）。`get_current_time`：时钟与环境块「Current date」行同一个（方言 builder 模块的 `datetime.now()`，`dialects/gemma4/prompt_builder.py:338` / `qwen35/prompt_builder.py:271`；真跑 = 当天，固定前缀换掉它时两处一起变），格式照生产 `datetime_now.py:26-30`（v4 起，此前固定 2026-01-01）。`run_shell_command`（v6 起，见下「shell 桩」） |
| 参数预检 | `MCPRegistry.validate_call`：第 1 层按声明核对缺参 / 未知键，第 2 层委托真工具实例的 `validate_arguments` |
| 引擎代理 / gens 记账 / 采样种子 / 事件流与审批策略 | `run_knee.OrchKneeEngine`、`set_run_seed`、`install_sampling_override`、`_OrchGlobals` |
| 固定前缀的合成环境块 | `context_economy/ledger.py` 的 `SYNTH_ENV_LINES` 与固定日期 |

**shell 桩（`shell_text`，v6 起；当前 `STUB_IMPL = toolsel-fixed-v9`——`toolsel-fixed-v7` 只多了家目录的三个预建目录，`toolsel-fixed-v8` 只多了任务级固定回执 `receipts`，v9 只多了 rag_admin 7 件及其固定回执）**：命令被判为只读（`scoring.shell_readonly`，与判分同一
判定，规则见「判分」）时按段求值，结果与沙箱一致；其余命令（含判不出的）照旧回「exit_code: 0 / (no output)」。
- `cat` / `head` / `tail`（`-n N` / `-N` / `-c N` / `tail -n +N`）/ `wc` / `grep`（`-r -i -n -l -c -v -E -F -w -x -o -q`）读本 run
  `setup.files` 的真实内容，与 `file_extract` 桩同一条路（`_setup_file`）；PDF / Office / 音频 / 图片 / 压缩包这类只有
  占位内容的文件被 `cat` / `head` 读到 stdout 时，回生产「command output is not text」原句（`shell_exec.py:957-959`）。
- `ls`（`-a -A -l -h -S -t -r -d -F -1`；非终端一行一个、按名字排序、`-l` 带 total，属主写死 `user staff`，`-F` 给目录 `/`、
  链接 `@`）、`find`（起点前的 `-H -L -P` 接受但从不跟随；`-name -iname -path -type -maxdepth -mindepth -empty`、`!` / `-o` /
  括号；时间 / 大小类谓词近似为恒真）、`du`、`stat`、`file`、`test` / `[`（`-e -f -d -s -L -n -z`、字符串 / 整数比较）看沙箱家目录
  里的真实条目；`mdfind` 用 `find_files` 桩的同一个替身；`echo` / `pwd` / `true` 照常。桩的命令表键集合 = 判分白名单两层的并集
  （金测试比对）。`tail -n N` / `-n -N` 取最后 N 行、`-n +N` 从第 N 行起（BSD 语义）；`head` 的负数照 BSD 报 illegal count。
- 路径：未加引号的 `~`、单引号以外的 `$HOME` / `${HOME}` 展开成沙箱家目录（`'$HOME'` 原样）；相对路径以 shell 的 cwd 为基准——
  `cwd` 参数缺省时就是沙箱家目录（与生产 `shell_exec.py:924` 缺省 `~` 相同）。每个路径过 `_shell_path`：先按字符串（normpath）
  判在沙箱家目录内，再判 realpath（解析符号链接后）也在家目录内，两道都过才碰文件系统，否则当不存在，报 macOS 工具原样的错
  （`ls: X: No such file or directory`、`cat: X: Is a directory` 等）。这与 `list_dir` 桩的闸（`_inside_home`：只判 realpath）
  目的相同、写法不同：shell 桩多一道字符串判断，家目录外的路径连 realpath 都不做。遍历（`find` / `du` / `grep -r` / 通配展开）
  只看 lstat、不跟随符号链接；指向家目录外的链接当不存在。`cwd` 在家目录外回生产「working directory does not exist」原句。
  通配只在家目录的真目录里展开，没有匹配时照 zsh 报 `no matches found` 并中止整条命令。
- 保护层：任何只读命令都不把异常抛给编排层——选项缺参数回「<命令>: option requires an argument -- x」（退出码 1），其余意外回一行
  「sh: <命令>: <异常类名>」（金测试做了一轮 fuzz）。
- 段与段：`&&` / `||` / `;` / 换行按退出码短路，`|` 把上一段的 stdout 当下一段的 stdin，丢弃式重定向（`2>/dev/null`、
  `2>&1`、`>/dev/null 2>&1`）照做。回执格式照生产（`shell_exec.py:963-978`：首行 `exit_code: N`，良性否定码打生产的同一
  标记，stdout / stderr 分节，都空写 `(no output)`）。
- 近似（不影响判分，只影响模型看到的回执）：只读命令的选项只实现了常用的那些，没实现的选项静默忽略；`ls -l` 的块数、
  `du` 的占用按 4 KiB 一块估；`grep` 的基本正则按 Python `re` 近似（含 `\|` 扩展）。

`send_email` / `publish_page` 的可用性判定为真：沙箱数据根里写了合成的 `mail_settings.json`（联系人
`田中` / `小王` / `Alex`，地址都在 `example.com`）与 `page_publish.json`（发布目录在沙箱、基址
`https://pages.example.com`），邮件密码走内存替身（同 `tests/conftest.py`）。

审批：桩不要求审批（不卡在审批上）；每条调用另记生产缺省策略下的审批需求（`approval`：`needs_approval`、
`pinned`、`card_only`，取自真工具实例）。

## 隔离与隐私

- 驱动在 import 任何 `framework` 模块之前把 `HOME`、`AGENT_DATA_DIR`、cwd 指到沙箱，并**强制**
  `HF_HUB_OFFLINE=1` / `TRANSFORMERS_OFFLINE=1`（覆盖调用方的设置）；每次运行清空沙箱 `home/` 与
  `data/notes/` 后，先建好 `Desktop` / `Documents` / `Downloads` 三个空目录（v7 起，`HOME_DIRS`），再按 `setup` 建文件；
  `list_dir` / `find_files` / shell 桩看到的都是这个家目录。会话、事件流、设置、剧本副本都在沙箱里。
- fake / 离线路由 / 估算模式下 `socket.connect` 一律拒绝并计数（`meta.network_attempts`，应为 0）。
- **沙箱外路径**：真工具的 `validate_arguments` 会对路径类参数做 stat / realpath / exists（path_guard 对
  `.key` 读 4 字节魔数）。`pathcheck.py` 的 `FS_PARAMS` 逐件列出这些参数（来历写在模块头；金测试保证每件带
  验证器的工具都归了类）；只有这些参数落在沙箱外（覆盖绝对路径、`//…`、`~user/…`、`..` 逃逸、`file://…`、
  沙箱内软链指出去）时才跳过那件工具的第 2 层、只按第 1 层判预检，并在调用上记 `layer2_skipped`、按行与
  target 计数（summary / compare 都有这一列）。正文、命令、查询等自由文本以 `/` 开头不算。
- remote 后端在沙箱 `data/models` 放一个指向 `backend/models` 的软链（`resolve_tokenizer_only_path` 按数据根
  找分词器；HF 已强制离线，缺分词器时报错而不是下载）。
- 产物（`runs.jsonl`、`meta.json`、`summary.*`、`routing.*`、事件流副本）写出前，沙箱根、家目录、仓库根、
  临时目录、`INFER_REMOTE_HOST` / `RAG_COMPUTE_HOST` 与 config 里推理端主机名一律换成 `<sandbox>` `<home>`
  `<repo>` `<tmp>` `<infer_remote_host>` 等占位符；`tasks_file` 记仓库相对路径（仓库外记 `<external>/文件名`）。
  密钥类环境变量（`AGENT_API_KEY` / `INFER_API_KEY` / `RAG_API_KEY` / `RAG_COMPUTE_API_KEY`）的值只在进程内当脱敏针
  （≥ 8 字符时换成 `<infer_api_key>` 等，纵深防御：后端报错回显请求头时也不进产物），从不打印、不落盘；config 里推理端
  与 rag 计算端的 host 换成 `<config-host>`；本机主机名（`socket.gethostname()` 及其短名）换成 `<local-host>`。
- **标准输出 / 标准错误不得归档，只归档 `--out` 目录。** 驱动自己打印的进度行、报错文本（含 `SystemExit`
  与未接住的异常及其 traceback）都先过同一个脱敏函数；但 remote 装配时后端（`RemoteBackend` 等生产代码）
  自己打印的连接行驱动管不到，会带真实的算力端主机名。

**生产丢弃的生成**：生产对两类生成整体丢弃（不落 history，tool_calls 一起丢）——流式复读打断
（`repetition_guard` 非空，`orchestrator.py:1680-1709`），以及强制作答（编排层传 `tools=[]`）里吐了工具调用 /
没有正文 / 复读（`orchestrator.py:1662-1678`）。这类生成里的调用在这里同样不存在：不记进 `calls`、不参与判分，
只计入行上的 `discarded_calls`（`gens[].discarded` 记原因）。强制作答成功的正文即最终回复（截断也收，生产同）。
带工具调用的截断不丢（生产照常走调用 / 解析错误路径）。

## 任务文件（JSONL，一行一条；空行与 `#` 行跳过）

| 字段 | 必填 | 说明 |
|---|---|---|
| `id` | 是 | 唯一 |
| `lang` | 是 | `zh` / `ja` / `en` |
| `target` | 是 | 这条主要考哪一件：工具名、`skill:<名字>`、`prompt:<条目>`（汇总按它分组） |
| `kind` | 是 | `tool` / `playbook` / `no_tool` / `meta` |
| `request` | 是 | 用户消息原文（照普通人说话的方式写，不点名工具） |
| `expect` | 视 kind | `tools`（tool / meta 必填；playbook 可选 = 同样算对的普通工具，见判分）、`skills`（playbook 必填）、`forbid`（对手工具，见判分）、`lookups`（前置查找工具，tool / playbook / no_tool，见判分）、`args`（tool / playbook）、`reply_regex`（no_tool） |
| `setup` | 否 | `notes`: `[{name, type, description, body?}]`（写进沙箱笔记本，进笔记索引；name 须是小写 kebab-case，否则该 run 记驱动异常）；`files`: 家目录下的相对路径列表，或 `{路径: 内容}`（缺内容按扩展名给占位内容；桩的 `list_dir` / `find_files` 结果会列出它们，`file_extract` 读得到文本类文件的内容） |
| `stubs` | 否 | 任务级桩覆盖：`{工具名: 回执文本}`。本 run 里这件工具（参数不缺时）回这段文本，例如让 `schedule_list` 回一条与请求对得上的定时项、让 `list_applications` 列出要驱动的应用（文本照生产回执格式写）。只给前置查找用：判分在第一条实质调用定案后就结束本 run，桩回执只在这件工具被当作前置查询时影响结果。内容随任务文件进 `tasks_sha256`（版本判定的一部分） |
| `receipts` | 否 | 任务级固定回执（v8 起）：`{工具名: 回执文本}`。这件工具在本任务里**被执行**的每次调用都原样回这段文本、不走原桩（预检打回的调用不执行，拿不到它）；不看参数——对它的任何调用都回同一段文本。只是字符串，不执行模型写的代码（例：v4 `complete_step.ja.1` 让 run_math 回素数个数与和，免得离线算术桩把列表推导 / sympy 报成 NotImplementedError）。内容随任务文件进 `tasks_sha256` |
| `max_steps` | 否 | 主会话的计费生成次数上限，缺省 3（只含元工具的生成每条运行最多 3 次不计，见判分「停机」；生成次数硬上限 = `max_steps` + 3） |
| `fake` | 否 | fake 后端的预设回复，每步一项：`{"calls": [{"name", "arguments"}]}`、`{"text": …}`、`{"parse_error": "<原文>"}`，可另带 `"repetition_guard": {…}` / `"truncated": true` |
| `why` | 否 | 判据依据（人读，驱动忽略） |

校验（`scoring.task_problems`，任何一条不过整个文件拒载）：顶层只认上表的键、`expect` 只认 `tools` / `skills` /
`forbid` / `lookups` / `args` / `reply_regex`（拼错的键如 `lookup` / `forbids` / `stub` 不再被静默忽略）；
`setup.files` 只收规范的家目录相对路径（不以 `/` 或 `~` 开头，没有 `..` / `.` / 空段，不以 `/` 结尾——
`file_extract` 桩按原串比对）；`kind=tool` 的 `expect.tools` 不能写元工具
（考元工具用 `kind=meta`）；`kind=no_tool` 不能写 `tools` / `skills` / `forbid` / `args`；`kind=meta` 不能写
`args`；`reply_regex` 只用于 `no_tool`；`forbid` 不能含 `get_tool_schema` / `update_plan`，也不能与
`expect.tools` 重叠（playbook 不能 forbid `skill_invoke` 与它的 `expect.tools`）；`lookups` 只用于 `tool` / `playbook` /
`no_tool`，须为非空字符串列表，不能有重复项，不能含元工具（`get_tool_schema` / `update_plan` / `remember` /
`complete_step`）、不能含本任务的 `target`（不论它在不在 `expect.tools` 里），不能与 `expect.tools`、`forbid` 重叠，也不能含
`skill_invoke`（三种 kind 都不行）。playbook 的 `expect.tools`（可选）须为非空字符串列表，不能含 `skill_invoke`（剧本路本来就
算对）或元工具，写了它就不能写 `expect.args`（匹配器不分工具）。`stubs` 须为非空对象，每个键都须出现在本任务的
`expect.lookups` 里，值为非空字符串。`receipts` 须为非空对象，值为非空字符串且不超过 2000 字符；键不能是元工具、
本任务的目标（`target`、`expect.tools`、playbook 的 `skill_invoke`）或 `expect.forbid` 里的工具，也不能与 `stubs` 同名。
报错带行号与任务 id。
驱动启动时另核对 `expect` 里的工具名（含 `forbid` / `lookups`）/ 剧本名都真实存在，`stubs` / `receipts` 的键是已注册的
物理工具（`skill_invoke` 是真工具、不能覆盖）。任何一项不合格即报错退出。

`expect.args` 是「参数名 → 匹配器」：`{"present": true|false}`（`null` 与空白字符串都算缺）、
`{"equals": 值}`（JSON 语义：`true` ≠ `1`、`"1"` ≠ `1`，整数与浮点按数值比）、`{"regex": "…"}`（`re.search`
于字符串值；非字符串值先 JSON 序列化），可在一个匹配器里组合。缺席的参数只有 `present: false` 能过。
匹配器不分工具：`expect.tools` 有多件且参数名不同时不要写 `args`。

## 判分（`scoring.py`，纯函数）

调用按生成序、批内序展开；**实质调用** = 有名字、不是解析失败项、不是 `get_tool_schema` / `update_plan`、不是本任务
跳过的元工具（见下）、不是本任务的前置查找（`expect.lookups`，及下面的只读 shell）。选工具只看第一条实质调用。

- **元工具跳过**（第六轮，`scoring.skipped_meta`）：`complete_step` / `remember` 与 `update_plan` 同类。一条任务里只要它**不在**
  `expect.tools`、**也不在** `expect.forbid` 里，就单纯跳过——不定案、不算选错、不算对手、不计入 `lookups_before`（它们不是前置
  查找）。四种 kind 都适用：meta 任务里 `expect.tools` 点名的那件（目标）行为不变，没点名的那件同样跳过（目标是 `update_plan`
  时先 `remember` 不算「先动手」，先 `cp` 仍算）。`forbid` 里写了它的任务保持原样（实质调用、算对手）：v2 / v3 里是
  `memory_write.*`（4 条，forbid `remember`）与 `run_applescript.zh.1`（forbid `remember`）。驱动的提前结束用同一判定。

- `tool`：第一条实质调用的名字 ∈ `expect.tools` → `choice_ok`。选对时判参数两项（选错时都为 null）：
  - `args_ok_first`：这条调用过了生产参数预检 ∧ `expect.args` 全过；
  - `args_ok_recovered`：`args_ok_first`，或（这条被预检**打回**，且 `max_steps` 内对同一件工具的第一次过了预检
    的重发满足 `expect.args`）。首发过了预检但匹配器不过 = 已经按错参数执行，不算可恢复。生产里「按目录行猜
    参数 → 打回附完整声明 → 重发」是正常轨迹，所以它算通过。
  打回之后定案的是「第一条过了预检的选对调用」：`expect.tools` 里任一件都算（例如 list_dir 被打回后改用同样算对的
  `run_shell_command` 并通过 = 恢复，reason 记 `recovered:<工具>`）。打回之后、定案之前先出现了 `expect.forbid` 里的
  调用 = 改走了对手：`rival_chosen = true`、不算恢复（reason 记 `rival_after_rejection:<工具>`），判分就此定案。
- `playbook`：第一条实质调用是 `skill_invoke` 且 `arguments.name` ∈ `expect.skills`（剧本路）；或它在 playbook 的
  `expect.tools` 里（同样算对的普通工具，例如 deck：系统提示词让直接 `deck_init`、`skill_invoke` 声明让先载剧本，两条路都
  算对），命中普通工具时不查剧本名。走的是哪条路看 `first_call`。只有选对时才判参数两项（同上，判的是被选中的那件）；
  剧本名不对 = 选错，参数两项为 null、不进 args 分母。
  **剧本名未知时驱动当场判选错**，不等重发：生产 `skill_invoke` 把未知剧本名当手滑、打回让模型重发
  （`skill_invoke.py:71-81`），而参数路径允许「打回 → 重发」。两者不对称是有意的（剧本名属于选择，不属于参数），
  但精简剧本清单的前后对照里，「名字写错一次、重发写对」在这里记为选错。
- `no_tool`：`max_steps` 内没有实质调用（`expect.lookups` 里的前置只读查询跳过、计入 `lookups_before`），且最后一次
  （未被截断 / 复读打断的）纯文本生成非空（可选 `reply_regex`）。
- `meta`：`max_steps` 内出现了 `expect.tools` 里的元工具。`expect.tools` 含 `update_plan` 时另要求**先计划后动手**
  （系统提示词与 `update_plan` 声明都写「first create a concise plan with update_plan, then execute step by step」）：
  有一条实质调用的 `gen` **小于**第一条 `update_plan` 的 `gen` → `choice_ok = false`，reason 记
  `acted_before_plan:<那件工具名>`；与 `update_plan` 在同一次生成里并行发出的实质调用不算违规（不看批内顺序）；一直没有
  `update_plan` 时所有实质调用都算「之前」。`remember` / `complete_step` 任务目标元工具之前先有实质调用**不扣分**——这是
  有意的：`complete_step` 要先做完那一步才调（`update_plan → run_math → complete_step`）。代价是 `remember` 任务里「先动手、
  后记」也判通过（`first_call` 记得下先动的那件，分析时看它）。
- `expect.forbid` = **对手工具**：最容易被误选的那几件（例如 `send_email` 的对手 `run_applescript`）。
  `first_call` = 第一条实质调用的工具名（没有则 null）；`rival_chosen` 只看**判定点及之前**的调用：`first_call` ∈
  `forbid`，或首发被打回后、定案前改走了对手（见上）；meta 的 `first_call` 只在目标元工具及之前找。没写 `forbid`
  为 null。它是另一个指标，不影响 `choice_ok`（打回后改走对手时 `pass` 为假，因为没有恢复）。
- `expect.lookups` = **本任务的前置查找工具**（例如发信前用 `rag_search` 查收件人地址）：只对这条任务，像
  `get_tool_schema` 一样在找第一条实质调用时跳过——它是准备动作，不是选工具。只有它们时判分未定、继续生成；
  到 `max_steps` 仍只有它们 = 没有实质调用（tool / playbook 判 `no_call`，分布里记「没有调用工具」，不算选错；
  no_tool 则按回复判）。
  `lookups_before` = 被判分调用之前（没有被判分调用则全程）这些工具（及适用时的只读 shell）的非解析失败调用次数。
  不写 `lookups` 时各判分字段的取值与加 `lookups` 之前相同（第五轮的只读 shell 除外，见下条）；但产物不是逐字节相同：`runs.jsonl` 多了
  `lookups_before` 一列（恒 0）、summary 多了「前置查找」一列，`code_hashes` 也随代码变了（`compare.py` 会把
  加 `lookups` 前后的两批判为不同版本）。
- **只读 shell = 前置查找**（第五轮，`scoring.shell_readonly_layer` / `shell_probe_mode` / `task_lookups`）：只读白名单分两层——
  **meta 层** `ls stat file test [ du wc echo true pwd mdls`（只看元数据 / 存在性）、**read 层** `cat head tail grep find mdfind`
  （读内容或按内容 / 名字搜）。一条只读命令的层级 = 每段首词都在 meta 层时为 meta，否则为 read。任务字段
  `expect.shell_probe` 定档位：
  - `all`：两层都算前置查找；`meta`：只有 meta 层的命令算（命令里出现任何 read 层段——包括 `ls x | head`——就是实质调用，
    照常判对手）；`none`：只读 shell 也一律是实质调用。
  - 缺省（不写时）：kind 为 `no_tool` → `none`，其余 → `all`。`expect.tools` 含 `run_shell_command` 的任务（考的就是 shell）
    恒为 `none`、且**不能写**这个字段（校验拒载）；取值只认这三个。
  - 算前置查找时与 `expect.lookups` 里的调用同样处理——不定案、不算对手（即使 `forbid` 里有 `run_shell_command`）、计入
    `lookups_before`；meta 任务「先计划后动手」里也不算动手（`ls` 之后再 `update_plan` 仍算先计划；`cp` 之后再 `update_plan` 判
    `acted_before_plan:run_shell_command`）。非只读的 shell 调用照旧是实质调用 / 对手。驱动的提前结束用同一判定（`decided`）。
  - v2 显式写出的档位：`file_extract.*` / `code_explore.*` / `excel_research.*` = `meta`（`cat` / `head` / `grep` 读内容就是拿 shell
    代替了被考的工具）；`find_files.*` = `none`（`find` / `mdfind` / `ls` 找文件也是代替）；`list_dir.*` 的 `expect.tools` 含
    `run_shell_command`，本来就是 `none`。
  只读判定从严、判不出一律算实质调用：按 `&&` `||` `;` `|` 与换行拆段（引号、反斜杠按 shell 规则处理，引号不闭合 = 判不出），
  每段首词须在两层白名单里（字面相同：`/bin/ls`、`sudo ls`、`FOO=1 ls` 都不算）；出现以下任一即不算只读：输出重定向（去向不是
  `/dev/null`；`2>/dev/null`、`2>&1`、`>/dev/null 2>&1`、`&>/dev/null` 这类丢弃 / 复制式除外）、任何输入重定向 `<` / heredoc、
  命令替换 `$(…)` / `$((…))` / 反引号（双引号里同样）、`$[…]`、`$~`、未加引号的 `$'…'`、`${…}` 里有 `[A-Za-z0-9_]` 以外的字符
  （`${x:-y}`、`${(e)x}`、`${~x}` 都不算）、进程替换、子 shell / 分组括号与 zsh 通配限定符（未加引号的 `(` `)`）、后台 `&`、`|&`、
  注释、`find` 的 `-delete` / `-exec` / `-execdir` / `-ok` / `-okdir` / `-fls` / `-fprint*`、`file -C` / `--compile`、`test` / `[`
  的 `-v`（zsh 对数组下标求值、可执行命令）、`mdls -p` / `-plist`（写 plist 文件）、`&&` / `||` / `|` 旁的空段、多行命令里任何
  一行不合格。短选项合写（`-bC`）逐字母查危险字母。空命令或缺 `command` 为不只读。（`tree` 不在白名单：它的 `-o` / `-R -H`
  会写文件，桩也不实现它。）
- `pass` = `choice_ok` ∧（参数不适用 ∨ `args_ok_recovered`）；`first_pass`（首发即过）= `choice_ok` ∧
  （参数不适用 ∨ `args_ok_first`）。
- `scored_layer2_skipped`：判参数用到的调用（首发，及定案的重发）因沙箱外路径跳过了第 2 层预检——这些运行的
  args 结论只经第 1 层核对（生产里文件不存在等会被第 2 层打回），偏宽。只标记、不改判定；summary 的
  「args 未经第 2 层」列（`layer2_scored`）数这样的运行。
- 提前结束（与判分同一判定，前置查找含只读 shell 不定案）：判分已定（选错；或选对且首发过了预检；或首发被打回后已定案——选对的重发过了预检，或改走了对手；
  no_tool 出现实质调用；meta 出现目标元工具，或 `update_plan` 任务已有早于计划的实质调用）或计费生成数到 `max_steps`，就把这次生成标成取消，编排层就地收尾（这批调用不执行）。
- **停机：只含元工具的生成不占步数**（第七轮，`scoring.is_free_generation` / `free_generation_flags`）：一次生成至少有一条
  调用、没有解析失败项、且每条调用都属于免费集合 = (`update_plan` / `get_tool_schema` ∪ 本任务跳过的 `complete_step` /
  `remember`) − `expect.tools` − `expect.forbid`，就是免费生成，不占 `max_steps`；每条运行最多 3 次（`FREE_META_GENS`），第 4 次起
  照常计费。停机条件 = 计费生成数（生成数 − 免费生成数）≥ `max_steps`，`stopped` 仍记 `max_steps`（= 计费步数用尽），一条运行的
  生成次数硬上限 = `max_steps` + 3。前置查找（lookups、只读 shell）照常计费；零调用的生成（纯文本、被生产丢弃）不免费。
- 汇总：**驱动异常 / 超时的行不进任何判分分母**，单列「驱动异常」；args 两项的分母只数该项非 null 的运行；
  「选了对手」的分母只数写了 `forbid` 的任务。

## 产物

- `meta.json`：
  - 完整性：`status`（`running` → `complete` | `aborted` | `interrupted`）、`status_reason`、`expected_rows`
    （任务数 × reps）、`rows_written`、`error_rows`。Ctrl-C / SIGTERM → `interrupted`（退出码 130 / 143）；
    连续驱动异常、装配失败、行数不符 → `aborted`（退出码 3）。
  - 版本：`text_hashes`（全部模型可见文本逐件 sha256：`tools.<名>.full` = 方言渲染后的完整声明，63 件物理工具
    + 4 个元工具；`tools.<名>.catalog` = 目录行；`system_prompt`；`skills.<名>` = 剧本 description + 正文；
    `dialect.tool_block_shell`（工具块外壳 / 教学文本，用一件固定哑工具渲染）、`dialect.parse_error_retry_hint`；
    `precheck_full_mode_hint`；`aggregate` 汇总）、`code_hashes`（驱动、判分、路径判定、复用的 context_knee 部件、
    ledger.py、tool_token_audit.py、fake_engine.py 逐件 + `aggregate`）、`git_head`、`git_dirty`（含未跟踪文件）、
    `git_diff_sha256`（`git diff HEAD` 的哈希，不记内容）、`agent_cfg_fingerprint`、`stub_impl`、`free_meta_gens`
    （第七轮起：每条运行最多几次只含元工具的生成不占 `max_steps`，当前 3；之前的产物没有这个键）。
  - 前缀：`prefix_sha256` / `prefix_tokens`（固定前缀：system + catalog 基座声明 + ledger 合成环境块 + 固定日期 +
    生成头）、`prefix_tokens_ledger_basis`（`skill_invoke` 换回仓库五份剧本 = ledger.md A 级口径；与
    `prefix_tokens` 之差就是 page 的清单行）、`prefix_base_tokens_knee`、`decl_self_consistent`（只证明驱动内部
    自洽，与 app 实际注册表一致与否由预算闸 / 快照金测试守）。
  - 其余：模型、方言、后端、reps、种子、任务文件（相对路径与 sha256）、core、top_k、剧本表、可用性、生成参数、
    `run_timeout_s`、`max_consecutive_errors`、`network_attempts`。
- `runs.jsonl`（任务 × 重复一行）：`task_id target kind lang rep seed`；判分 `choice_ok args_ok_first
  args_ok_recovered pass first_pass reason scored_call recovered_call first_call rival_chosen parse_errors
  lookups_before scored_layer2_skipped generations`；`free_gens`（第七轮起：本行的免费生成数，见判分「停机」）；`discarded_calls`（生产丢弃的生成里的调用数，不判分）；`calls`（每条 `gen name arguments parse_error precheck_ok precheck_reason approval
  [layer2_skipped] [meta] receipt_head`；`receipt_head`（v7 起）= 回给模型的那条工具结果文本（追加进会话 history 那一刻的；响应体是字符串
  或 ToolOutput 时是它的文本，是 dict 等其它对象时记的是 Python repr，不是方言渲染后模型看到的样子）先过脱敏、再取前 200 字符；
  生产丢弃的生成不在 `calls` 里，判分已定后被取消的那次生成、解析失败项、驱动异常行为 null；summary / compare / 判分都不读它）、`layer2_skipped`（本行跳过次数）；`final_text turn_status turn_response stopped`
  （`decided` / `max_steps` / `turn_end`）；`routed_at_start`、`gens[].routed_full`、`routed_offline`；`gens[]`
  （`prompt_tokens completion_tokens` = 引擎回报的 usage，fake 为 null；`gens[].free` = 这次生成是否免费，第七轮起）与合计；`audit_generations`、
  `setup_files`、`wall_s`；驱动异常行带 `error error_kind(exception|timeout) traceback`。
- `summary.md` / `summary.csv`：按 `target` 与总体，带分子分母（choice / args 首发 / args 恢复 / pass / 首发即过 /
  选了对手 / layer2 跳过 / args 未经第 2 层（`layer2_scored`）/ 前置查找（`lookups_before` 之和，含驱动异常行）/ parse_err / 驱动异常）；`status != complete` 时顶部有警告；末尾列出驱动异常行与
  「选错时选了什么」（`first_call` 的分布，含「没有调用工具」）。
- `guardrail_events.jsonl`：本批护栏事件流的副本（同样换过占位符）。

## 对比（`compare.py`）

- **完整性闸**：任何一边 `status != complete`、`runs.jsonl` 行数 ≠ `expected_rows`、或含驱动异常行，拒绝出表
  （退出码 2，原因写到 stderr）；`--allow-incomplete` 才放行，输出顶部带醒目警告，不能作结论。
- **可比性闸**（任何对比的前提）：`model`、`revision`、`backend`、`sampling`、`gen_kwargs`、`reps`、任务 id 集合
  （`task_ids`，`--ids` / `--limit` 子集对全量也在这里拦下）、`tasks_sha256`、`stub_impl`、驱动代码汇总哈希
  （`code_hashes`：判分 / 驱动 / 桩 / 复用部件）、步数规则 `free_meta_gens`（须两边都是整数且相等；第七轮之前的产物缺这个键，
  按 0 计——旧批之间照旧可比）全部相同；任一项不同，或 meta 缺这些字段（或缺下面三项版本字段，
  旧产物），就拒绝（退出码 2），逐项指名（代码不同时列出文件、任务集不同时列出只在一边的 id）。两边不可比时
  `--force` 才放行：输出顶部醒目警告、列出全部不同项、不出噪声段，不能作结论。
- **版本判定**：可比，且 `text_hashes.aggregate`、`prefix_sha256`（固定前缀，含 core / top_k 等 agent 配置的
  效果）、`agent_cfg_fingerprint` 都相同 = 同一版本（输出噪声幅度）；可比但这三项有不同 = 前后对照，指名哪项不同，
  并按件名列出两边文本不同的件（如 `tool:send_email:full`、`skill:page`）。`git_head` / `git_diff_sha256` 不同只
  点名、不拒；任何一边 `git_dirty` 为真另行醒目标注；`seed` 不同提示。
- 产物不完整（`runs.jsonl` 有解析不了的行，如 SIGKILL 时写了一半的末行；meta 解析不了）归完整性闸，同样拒绝，
  不抛 traceback。
- 表：按 target 的 A / B pass、Δpass、Δ首发即过、Δchoice、Δargs 首发、Δargs 恢复、两边「选了对手」、
  layer2 跳过、前置查找（两边各自的 `lookups_before` 之和，与 summary 同口径）与驱动异常次数。
- **同种子复现 vs 噪声**（同一版本时）：按 `(task_id, rep)` 对齐两批，比逐运行种子（`runs.jsonl` 每行的 `seed`；旧行
  缺字段时按 `meta.seed × 1000 + rep` 推；`sampling_seed_sent` 为假——种子没进请求，如 fake 后端——算无法确认）。种子全同 → 「同种子复现」段：只报结论（`pass / choice_ok / first_call`）逐行
  一致 / 不一致的行数，并写明**不能当噪声幅度**（Qwen 27B 基线两遍就是这种情况，「两遍差 0」只说明可复现）；种子全不同
  才出「噪声幅度」段；部分相同（「种子部分相同」）或无法确认只报行数、不出噪声结论。
- **噪声**（仅种子全不同的同版本两批）：各 target |Δpass| 的平均 / 最大、总体 Δpass、两次运行总体通过率之差的标准误
  （独立二项近似 √2·√(p(1−p)/n)）。同一任务的多次重复不独立（按任务聚类），这个标准误是下界。
- **rep 间差异**（每次都出）：每一批按 target 给出各 rep 的通过数（r0/r1/…）与极差（最大 − 最小），以及按 rep 的总体
  通过数——同一版本里换种子时的抽样差异尺度。前后对照（不同版本）时并列两批，另给每个 target 的 |Δpass| 折成每个 rep
  平均差几条（`|B pass − A pass| / reps`），不超过两批该 target 极差较大者的标「在 rep 差异以内」，并数出这样的 target 个数。
  reps ≤ 1 时没有这一尺度：注明，不出判读列，也不写「其余的才可能是真变化」。

## 怎么读结果

- **`routed_at_start` 多数为空是生产行为，不是缺陷**：生产里一条消息的首次生成只看到 core + 元工具 + 目录行；
  BM25 路由件要到建成计划（`update_plan`）后的下一次生成才以完整声明出现（`orchestrator._tools_decl_for`）。
  所以非 core 工具的典型正确轨迹是 `get_tool_schema` → 调用（或按目录行猜参数调用，被预检打回附声明后重发——
  `args_ok_recovered` 记它，`args_ok_first` 与「首发即过」看第一次就对的比例）。精简目录行 / summary 时，这条
  轨迹是主要看点。
- `routed_offline` 与 `--offline-routing` 只是参考：量的是「路由一旦发生会不会选中它」，不是首次生成看到的东西。
- 真跑时环境块用当天日期与执行端本机的环境事实（生产行为），所以引擎回报的 prompt_tokens 与 `prefix_tokens`
  会有几个 token 的出入；`prefix_*` 是为了标识文本版本，日期与环境行是固定的。

## 盲区（这里没建模的生产行为）

- 动态 api 工具不在注册表。`rag_admin` 7 件（v9 起）在注册表里，模拟的是 RAG 在线的生产形态；ledger / 预算闸
  不含它们（口径不同：`prefix_tokens_ledger_basis` 不含这 7 行目录）。
- 生产注册时会丢掉 `is_available()` 为假的工具（如没配云 key 的 `cloud_consult`、缺依赖的 `code_explore`、RAG 离线时的
  rag_search / rag_admin），这里恒注册 63 件；某台机器上实际可见的工具可能更少。
- 审批：桩不要求审批、编排层审批策略为 auto。生产里写类调用会停在审批卡，本轮不会再继续——所以 `remember` / `complete_step`
  任务里「目标元工具之前先发了一条需审批的调用」在这里会继续跑到元工具（`update_plan` 任务里它已判负，不受影响），通过率可能偏高（每条调用的 `approval`
  字段记了生产里会不会停）。
- 审批需求的记录（`approval`）调真工具的 `needs_approval`：不在 `pathcheck.FS_PARAMS` 里的工具（如
  `run_shell_command`）会对命令里的操作数做 realpath / expanduser（`shell_exec.py:666-697`），落在沙箱外也照做——
  只碰元数据（stat / 路径解析），不读写内容。`pathcheck` 模块头「不让沙箱外路径引到本机文件」说的是预检第 2 层。
- 方言的环境参数写死 `{}`（与 run_knee 相同），不读 `config.yaml` 的 `agent.environment`；现在 config 是缺省值，
  用户改了 language / location 后会与生产不一致。
- fake 后端直接给结构化的 `tool_calls`，不经过方言的 `parse_response`（含参数类型还原、错误项生成）；那条路径
  只有真跑时才经过。
- 工具执行是固定文本：调用之后的轮次（重发、收尾措辞）看到的结果不是真的。例外：`file_extract` 读本 run 的
  `setup.files`、`list_dir` / `find_files` 列 / 搜沙箱家目录、`get_current_time` / `calendar_list` 用环境块的时钟、
  任务 `stubs` 指定的回执、只读 shell（v6，见「shell 桩」）。`list_dir` / 只读 shell 对沙箱家目录之外（含家目录的上级）
  一律当不存在，生产会列出来；`find_files` 的匹配是 Spotlight 的近似（不建索引元数据）。非只读的 `run_shell_command`
  回「exit_code: 0 / (no output)」（`sed -i` 改文件之后再 `cat` 读到的仍是原文）。
- `rag_search` 的声明在这里恒为「Categories known at startup: default.」（`tool_token_audit.hermetic_construction` 打断
  探活的回退形）；生产里 RAG 在线时列的是真实类目名（含 `agent_memory` / `agent_notes`）。`category` 在 rag 服务端是软路由
  （类目名的向量对类目描述的向量取近邻，`rag/rag_server.py:1374-1397`），不是精确选库，`default` 没有特殊含义。所以 v2 的 `prompt:long-term-memory.*` 不判 `category`（只考选 `rag_search`）——类目选得对不对，这一层量不到。

## 旧版本存档

`asrun/` 存着跑过数据的旧版评测文件（现在只有桩 v8 那一版，见 `asrun/README.md`）。`benchmarks/data/toolsel-phase2-b1-*`
两批产物的 `meta.code_hashes` 指的是那一版；它们 `ARMS.md` 开头的重跑命令用现在（v9）的分析脚本会因桩版本不符被拒，
要逐字节复现请按 `asrun/stub-v8-20261124/README.md` 的办法。

