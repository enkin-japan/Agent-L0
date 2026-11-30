# build 87 波：权限重排以外的积压项（2026-11-17 立项）

用户 2026-11-17 原话：「权限问题搁置其他的先做，确认文档整理好了说一句，我 /compact 之后开工」。

来源清单：`DEFERRED.md` §10 / §11 / §12（本文件只排序、切片、写验收，不重抄背景）。
流程纪律照 `CLAUDE.md`：红线文件主会话自己改；其余侦察 → 实现 → reviewer 一审 → 守卫类变异证明 →
主会话二审 → 合成一次提交；提交、推送、发版、起机都等用户明说。

## 0. 交接时的现场（2026-11-17 16:00 前后）

- `main` = `origin/main` = `ad6709a4`。未提交：`DEFERRED.md`（§12 新增「发信先选 AppleScript」一条）与本文件。
- 已安装的是 build 86（不含路径守卫 `d02a7593`、不含 `unpublish_page`）。
- Colab VM 已停（15:51 核对服务端为空）；余额约 412 units。
- 仓库只剩 `main` 一个分支、一个工作树；`rag/.venv` 等三个失效虚拟环境已删，rag 开发栈要先
  `./devctl.sh setup`。
- 审批三级化：搁置，等用户表态（`docs/plans/2026-11-14-approval-three-levels-proposal.md`）。别催、别开工。

## 1. 范围

**做**：下表 S1–S10，然后 S11 发版（发版等用户令）。

**不做**（各有归属）：
- 审批三级化及随它一起改的项：写档 `auto` 的绕行路径、设置页「总是询问」脚注、`publish_page` 在
  `write=auto` 时免卡。
- 只能用户亲手做的：注销 Fastmail app 密码、联系 GitHub Support 清远端旧提交、笔记本重新克隆。
- `DEFERRED.md` 里标为「现状接受」的：搜索额度不计量、后加 API 不立即上架、`web_research` 可带出数据、
  发信正文链接不设白名单、页面无过期、curl 审批卡时弹时不弹。用户没说要动，本波不动。
- `DEFERRED.md` §1–§9 的成体系设计（各有重启条件）。
- 研究线 D48c / D49 与下一批拐点测量：等起机令，不在本波；开跑前先在 `agent_cfg()` 里显式处理
  `forced_answer`。

## 2. 切片（按先后）

每片开工前先派 `scout` 钉 `path:line`；下面的文件名来自 `DEFERRED.md`，未逐条回代码核对。

| # | 内容 | 谁做 | 验收 |
|---|---|---|---|
| S1 | **密钥处理三处**（`backend/framework/mcp/tools/api_tool_factory.py`，红线）：`write_secret` 改原子写（同目录 0600 临时文件 + fsync + `os.replace`，新建文件不再有按 umask 的一瞬）；`register_api_tool` 的 `auth_env` 拒保留名（`MAIL_SMTP_PASSWORD`、`SEARCH_API_KEY_*`）；加 `delete_secret`，删提供方不再留空行 | 主会话；**宜在 Opus 5 会话里做**（分类器回落风险，见 CLAUDE.md） | 新测试覆盖三处；守卫类 → 变异证明（中途失败不留空文件、保留名被拒两个变异必须红）；全量 check 绿 |
| S2 | **批准复核改为每条调用执行前即刻复核**（现为整批一次；同批前面的已批准调用可改变后面 `send_email` 解析到的地址）。`orchestrator.py` / `registry.py` | implementer | 新测试：同批先改 `mail_settings.json` 再发信 → 发信被复核拦下；变异证明 |
| S3 | **发信请求先选 `run_applescript`**：改 `apple_script.py:28-31` 与 `send_email.py:128-132` 两处声明措辞（模型可见文本：预算线 12550、快照测试、`EXPECTED_DECLS`） | 措辞主会话定；改动 chore-worker | 快照与预算测试绿；**真模型验证要起机令**：不做页面、只说「〇〇さんにメールで送って誘ってください」的提示语连跑 3 次，无一次先起 AppleScript |
| S4 | **`send_email` 结果文案**：登录被拒分支写明「用户确认设置改好之前不要再调用」；成功文案改为「服务器已接收」之意 | chore-worker | 对应测试更新；文案进模型可见文本预算 |
| S5 | **页面步骤的红色 ✗「iteration budget exhausted (4)」**：剧本正文约 7.6K 字符被 `observation_max_chars` 4000 截断。二选一：剧本正文缩到上限内，或剧本正文不受该截断 | scout 先给两案的改动面；主会话定 | 页面剧本一次读全；真模型验证并入 S3 的起机窗口（页面 + 发信提示语跑 1 次，无 ✗） |
| S6 | **设置页**：邮件 / 页面发布两个分区的「保存」按钮上移或做未保存提示（`MailSettingsSection.swift`、`PublishSettingsSection.swift`）；邮件设置加端口栏（后端 `mail/settings.py` 校验 + Swift + 三语文案） | implementer；`xcodebuild` 归 verifier | 后端设置测试含端口边界；Swift 编译与既有 UI 测试绿；旧设置文件（无端口字段）照常读 |
| S7 | **熔断 / 强制作答状态文字 code 化**：`orchestrator.py` 四个熔断出口说明与「工具预算已用尽…」活动文案改为后端发 code、app 侧三语模板（照 build 84 `tool_progress` 的路）。动协议 → `PROTOCOL.md` 主会话改 | 协议与切分主会话；实现 implementer | 协议夹具新增样例并做变异证明；旧客户端收到新 code 时有回退文案 |
| S8 | **web 前端审批卡不发 `card_ack`**（`frontend/src/store/useChatStore.ts`）：含发信的批次在网页端批不了，409 后静默重载无说明 | implementer | 前端测试：只认卡批次带 `card_ack`；409 有可见说明 |
| S9 | **补缺的测试**：mail 设置 `.corrupt` 备份分支；`_batch_card_only` 与 `registry.is_card_only` 的 except 分支；Swift 侧审批卡预览、仅卡片推送无 category、409 文案；协议夹具加 `preview` / `card_only` 样例 | implementer；变异证明 verifier | 每个新测试对应一个会红的变异（记进提交信息） |
| S10 | **记档补齐**：build 85 复审 m3–m5、build 86 复审 m6（`DEFERRED.md` §12「记档补齐」） | chore-worker | 纯文档；数字与出处对得上 |
| S11 | **发版 87**（等用户令）：版本号 86 → 87；先在打包后的 app 里实测一次文件写入（路径守卫依赖的模块在打包环境里加载失败会让所有写入被拒）、`unpublish_page` 走一遍；先 macOS 后 iOS | 主会话 | 实测结果记进本文件；发版后做阶段复审与阶段清理 |

## 3. 开工时要用户定的

1. S1 在哪个会话做：切到 Opus 5 会话做，还是留在当前会话、出现回落提示就停。
2. S3 / S5 的真模型验证需要起机，什么时候起。
3. S5 走哪一案（scout 报告出来后再问）。
4. S6 的保存按钮：上移，还是保留位置加「有未保存的改动」提示。

**用户 2026-11-18 的答复（开工令同条）：**

1. S1「交给子会话修改」——开一个 Opus 5 子会话在独立工作树里改，不提交；主会话照旧做二审并亲手重跑一个变异。
2. 起机「随时可以起机，你来决定，跟之前一样，用完就停」——主会话在 S3 / S5 改完后自行起机、验完即停。
3. S5「等你报告再说」。
4. S6「不应该是上移，而是应该将所有页面内保存合并，统一使用页面保存按钮」——不是挪按钮，是取消各分区自带的保存，
   整页一个保存按钮。

## 4. 进度记录

（开工后逐片追加：提交号、变异证明表、实测结果。）

- 2026-11-18 开工：S1 子会话已开；三个 scout 并行钉 S2–S9 的改动面（报告在会话 scratchpad，结论回填本节）。

### 4.1 侦察结论：§2 表里与代码不符的地方（2026-11-18）

- **预算线 12550 是 token 数，不是字符数**（`backend/tests/test_model_visible_text.py:51`，gemma4 / qwen35 两家
  分词器各数一遍）。改前余量：full 口径 gemma4 155、qwen35 41；catalog 口径（上限 4590）gemma4 27、qwen35 64。
  本波不上调任何一条线。
- **S3 的主因多半在系统提示词**：`backend/framework/memory/session.py:125` 写着「目标 app 可脚本化（Mail, Calendar…）
  就用 run_applescript」。三处一起改：该句、`run_applescript` 的声明与摘要、`send_email` 的声明。
- **S4 的结果文案不计入预算、也不在快照里**（§2 表 S4 的验收写错）。
- **S5 的数字**：page 剧本正文 7,533 字符（文件 7,702）；截断在 `orchestrator.py:2760-2766`，留前 2/3 后 1/3；
  「(4)」是 `react_max_steps`（`config.yaml:602`），限的是单个计划步的生成次数。`/page` 斜杠路径本来就不截断。
- **S6 的端口**：后端校验、Swift 模型、请求体、`L("端口")` 都已有，只缺表单里的输入框；「三个本地化文件」实为
  `L10n.swift` 一张表。只走隐式 TLS，没有 security 字段。
- **S7 的「工具预算已用尽…」活动文案两个客户端都不显示**（只进 `GET /task` 的 activity，协议标为调试用），
  不需要 code 化。真正对用户可见的是：四个熔断出口 + `orchestrator.py:1342 / 1423 / 1681` 三个同类出口（中文，
  作为助手消息进历史，模型也看得到），以及 `step_failed` 的 reason（写死英文，如「iteration budget exhausted (4)」）。
- **S8**：web 卡不显示 preview；协议 `PROTOCOL.md:409-417` 规定 `card_ack` 代表「看着审批卡批准」。

### 4.2 主会话定的设计（2026-11-18；用户可否决）

- **S2**：复核只留一条路——每条调用执行前即刻复核。接受的后果：同一批里「写文件 → `publish_page`」的发布会被拦
  （文件写出后预览变了），模型重调一次、用户再看一张带真实预览的卡。
- **S3 措辞**：系统提示词改为「有专用工具（如 send_email）就用它，否则终端 → AppleScript → GUI」，可脚本化 app
  的例子去掉 Mail；`run_applescript` 声明去掉 Mail 并加「Not for sending email: use send_email.」；`send_email`
  声明末尾加「Use this, not AppleScript or the Mail app, whenever asked to email someone.」
- **S4 措辞**：登录被拒 →「…do NOT call send_email again until the user says the settings are fixed.」；成功 →
  「Email accepted by the mail server for … This confirms acceptance, not delivery to the inbox.」
- **S6**（用户令：合并为页面保存）：邮件 / 页面发布两节的编辑状态上提为设置页共有的草稿；macOS 工具栏「保存」
  先存有改动的各节、全部成功后才存连接设置，连接值真变了才 `applySettings()`；iOS 右上角有改动时显示「保存」、
  无改动显示「完成」，推入页同样有「保存」，有改动时禁止下拉关闭。搜索 API 列表的添加 / 开关 / 删除仍是即时操作。
- **S8**：web 端只有审批卡这一种批准方式，所以给它补上 preview 显示，批次里有只认卡工具时发 `card_ack`；409 的
  说明文字显示给用户。`PROTOCOL.md` 那一段的措辞随之改（主会话）。
- **S9 增补**：`search_providers` 读文件遇瞬时 `OSError` 也按损坏处理（build 85 复审 m3，是代码问题）并入本片；
  `orchestrator.py:2327-2335` 的 `_card_only` except 分支同补测试；「旧邮件设置文件无 port 读作 465」补测试。

### 4.3 派工状态

- S1：Opus 子会话，工作树 `.claude/worktrees/s1-secrets-8b60f0`。
- S2–S4：implementer，主检出，后端。
- S6：implementer，独立工作树，仅 `apple-app/Sources/`。
- S8：implementer，主检出，仅 `frontend/src/`。
- S5：**移出本波**。用户 2026-11-18 没有在三案里选，令「单独立项，优化并测试所有剧本工具…优化结束之后再
  考虑按工具设上限」——见 `docs/plans/2026-11-18-context-economy-tools-playbooks.md`。本波发版时页面步骤的 ✗ 仍在，
  属已知问题；S3 的真模型验证照做（只验发信提示语，不再附带验 ✗）。
- S3：三处措辞已改完（测试绿、未提交）。用户 2026-11-18：「已经改了也不用回退，就就这样，另外立项工具路由」——
  改动留在本波；系统性的问题另立项 `docs/plans/2026-11-18-precise-tool-routing.md`。
- S7、S9 排在 S2–S4 与 S6 落到主检出之后（都动 `orchestrator.py` / `L10n.swift`）。
- S10：四处过时注释已改（`config.yaml`、`backend/README.md`、`AgentClient.swift`、`test_forced_answer.py`）。

### 4.4 交接快照（2026-11-18 傍晚，/compact 前落盘）

**用户当天后来的指示**：先做精简项目（`2026-11-18-context-economy-tools-playbooks.md`），/compact 之后开工；
工具路由项目用户还要考虑详细计划，不催、不开工；子会话用完即删。

**现场**：`main` = `origin/main` = `ad6709a4`，**本波全部改动未提交**，都在主检出的工作树里（约 48 个文件，
`git status --short` 可见）。只有 `main` 一个分支、一个工作树；S1 子会话已删，两个临时工作树已删（删前逐行核对
其改动都在主检出）。VM 未起。

**各片状态**

| 片 | 状态 | 证据 / 备注 |
|---|---|---|
| S1 | 两轮都已并入主检出；**主会话已逐行读过源码改动**；还没过 reviewer、主会话还没亲手重跑变异 | 变异记录与脚本 `benchmarks/build87_mutations/s1_secrets/`（两轮 17 个变异全红）。第二轮是主会话二审提的三处：保留名扩到后端服务密钥 / 云端顾问密钥 / `GIT_TOKEN`、`HF_TOKEN`、`BENCH_KEY`（引用 `shell_exec._SECRET_ENV_NAMES`）；`write_secret` / `delete_secret` 校验名字与值（拒全部 10 种行界）；`routes.py` 两处 `has_secret` 对保留名恒 False |
| S2–S4 | 已完成 | 完整后端套件 5096 过（多半跑在改名前的代码上，要 verifier 重跑）。预算：full gemma4 12420 / qwen35 12533（线 12550）；catalog 4564 / 4526（线 4590）。残留：`publish_page` 预览只显示大小，同批改写成同样大小会放行 |
| S5 | 移出本波 | 见上 |
| S6 | 已并入主检出 | implementer 在工作树里编过 macOS 与 iOS 两个目标（成功）；并入后未再编。超规格一处、主会话决定保留：iOS 有改动时左上角多「取消」。八项实机手测清单见下 |
| S7 | **implementer 仍在跑**（agent 结果会在 /compact 后以通知送达） | 协议形状（主会话定）：助手消息可带 `notice: [{code, args}]`，`content` 仍是原中文；`step_failed` 加可选平铺 `code` / `args`；后端一张表为唯一出处并由它生成中文；`notice` 持久化、进历史、**绝不进模型提示词**；夹具 `protocol/fixtures/020-guardrail-notice-code.*`。**`PROTOCOL.md` 要主会话照它报告里的代号表来写**（§2.2 事件表 `step_failed` 行、§2.3 熔断出口那几行） |
| S8 | 已完成 | 前端 261 项绿、`tsc -b` 绿。409 说明用全局 notice 横幅（会话内气泡会被重载清掉）。`PROTOCOL.md` 的 `card_ack` 一段主会话已改 |
| S9 后端 | 已完成 | 相关 485 项绿。另修：搜索提供方 / 邮件设置把瞬时读错误当损坏；搜索提供方写路径读不到文件就拒写（严格读）；主会话把 `_sp_known` 也改成严格读（PATCH / DELETE 读失败回 503） |
| S9 app 侧 | **未派工** | 审批卡预览渲染、仅卡片推送无 category（`PushManager` 桩现为 `fatalError`，要改桩或抽纯函数）、409 文案；协议夹具 `019`（`preview` / `card_only` 样例）。**另欠一个后端测试**：`POST /api/v1/api-tools` 的密钥含换行 → 400、文件不动（主会话在 `_save_api_tool_impl` 加的 `except ValueError`） |
| S10 | 已完成 | 统计表入库 `benchmarks/colab_ops/assign_hist_output/`；§6.5 / §6.7 更正；`DEFERRED.md` §12 已标 |

**还没做的（按顺序）**
1. 收 S7 的报告 → 主会话写 `PROTOCOL.md` 两处。
2. 派 S9 app 侧 + 上面欠的那个后端测试（implementer，主检出）。
3. `reviewer` 一审全部代码 diff（按片给它：S1 密钥、S2 复核、S6 设置页、S7 协议、S8 前端、S9）。
4. `verifier`：`./devctl.sh check` 全量、macOS + iOS 两个 `xcodebuild`、前端 `npm run test` + `tsc -b`；再串行跑
   变异证明（清单见下）。
5. 主会话二审：S1 已读过源码，补读它的测试断言；S2 复核点、S7 的 `notice` 不进提示词、S9 的严格读逐行读；其余按摘要。
   亲手重跑 S1 的一个变异（建议 M3：删 `_validate` 里的保留名检查）。
6. 起机验证：S3 的发信提示语连跑 3 次（用户授权「你来决定，用完就停」只管本波这一项）。
7. 汇报，等提交令（一次提交，分节信息，变异表进提交信息）。发版 87 另等令；发版前在打包的 app 里实测文件写入、
   `unpublish_page`，并走 S6 的八项手测。

**变异证明清单（verifier 用；S1 的 17 个子会话已跑过，主会话抽跑一个）**
- S2：(a) 串行分支跳过逐条复核 → `test_earlier_call_in_the_batch_changing_the_contact_blocks_the_send` 等；(b) `now != shown`
  → `False` → `test_changed_contact_between_card_and_approve_is_not_sent` 等；(c) 被拦调用继续执行 →
  `test_blocked_first_call_does_not_stop_the_rest_of_the_batch` 等；(d) 复核挪回循环前的整批事前复核 →
  `test_earlier_call_…` 与 `test_writing_the_page_then_publishing_it_in_one_batch_blocks_the_publish`。
- S8：(a) 不发 `card_ack` → `card-ack.test.ts`「approving a batch with a card_only tool sends card_ack: true」；
  (b) 丢 409 message → 同文件「shows the server's 409 message in the chat and keeps it after the history reload」。
- S9：`mail/settings.py` 删备份处的 `os.replace` → `test_corrupt_mail_settings_file_is_backed_up_before_being_overwritten`；
  `turn_runner.py` / `registry.py` / `orchestrator.py` 三处 except `return True` → `False` → `test_guard_fallbacks.py`
  各一条；`settings.py` 缺省端口改 587 → `test_mail_settings_file_without_port_loads_with_465`；
  `search_providers.py` 三个写路径去掉 `strict=True`（任一）→ `test_m3_write_paths_refuse_when_the_file_cannot_be_read[*]`；
  恢复「读与解析同一个 except」→ `test_m3_transient_read_error_is_reported_once_and_retried` 等。
- S7：等它的报告给出 M-a…M-d 对应的测试名。

**S6 实机手测清单（发版前，打包的 app 里）**
1. macOS 改邮件字段后切到别的标签再点「保存」：成功后关闭；重开值已存，且没有触发重连。
2. macOS 把发布文件夹填成相对路径再保存：自动切到「搜索」标签、节内红字、页面不关；同时改了的邮件一节变干净。
3. macOS 什么都不改按「保存」直接关闭；「取消」放弃草稿。
4. 两端：端口填 0 / 70000 / 空 / abc 都出节内提示、不发请求；改回 587 能存。
5. iOS 推入页改字段 → 导航栏出「保存」，存完留在本页；改了不存直接返回 → 根页右上角是「保存」、下拉关不掉。
6. iOS 根页「保存」失败时自动推入搜索页并显示错误；成功时关闭。
7. 密码：输入新密码算有改动；保存后栏位清空，占位文字变为「已保存（输入新密码可替换）」。
8. iOS 控制台有没有 `navigationDestination` + Form 的 lazy container 警告。

**没核实的**：Fastmail 备用入口在非标准端口上是否隐式 TLS（是 STARTTLS 的话只加端口栏不够）；S3 在真模型上
是否不再先起 AppleScript；S6 / S7 的 app 实机表现。

### 4.5 /compact 之后（2026-11-18 下午）

**S7**：原 implementer 在压缩时被停（改过的九个文件停在 13:38，夹具 020 未建，没有报告）。从会话记录取回原委派，
另派 implementer 先盘点再做完。

**一审（两路 reviewer；S7 与 S9 app 侧完成后另审）**

客户端（S6 / S8）：Critical 0 / Major 1 / Minor 7 / Nit 8。
- **M1（修）**：`SettingsDraft.saveDirty` 不核对草稿归属。iPhone 配两台 Mac 时，改了 A 的草稿、切到 B 再点「保存」，
  A 的整张表（含新密码、联系人白名单、发布目录）写到 B。主会话读代码确认。修法（主会话定）：归属不是当前
  client 的节作废、不发请求；client 一换草稿即作废，按钮回到「完成」。代价：切换机器静默丢弃未保存的改动
  （macOS 上「重新生成」key 后切回同理，即一审 m5）。归属判定不用 `ObjectIdentifier`（m6，地址可能复用）。
- **修**：m1 macOS 保存进行中「取消」未禁用；m2 web 的 `card_ack` 只在卡片确实渲染了 preview 时才发；m4 web 的
  409 提示用本地化文案；m7 给草稿的纯逻辑补原生单编测试（含 M1 的守卫测试）。
- **不修、记档**：m3（web 只看 `pending_tools`，后端 `_batch_card_only` 还看注册表；两边不一致会 409 循环，
  今天不可达）；Nit 八条（连点保存抖动、改回原值后旧错误仍显示、`+465` 算合法端口、全局横幅切会话后仍在等）。

后端（S1 / S2–S4 / S9）：Critical 0 / Major 0 / Minor 6 / Nit 11。
- **修**：m2 `_save_api_tool_impl` 的 `except ValueError` 把 `UnicodeDecodeError` 也当成格式错回 400、`OSError`
  成 500——主会话改为两者回 503（只记异常类型），其余 `ValueError` 回 400；测试另派。m4 逐条复核的并行分支
  （并发安全调用入队前复核、有副作用调用复核前先冲刷）没有测试——补测试，变异并入 verifier 清单。
- **待改（等 S7 收工，免得它的快照测试中途变红）**：m1 `run_applescript` 的声明无条件写「Not for sending email:
  use send_email」，而 `send_email` 只在邮件设置配好后才注册——没配邮件的用户说「发封邮件」时模型无路可走。
  改成带条件的说法，重生成快照、看预算（qwen35 full 只剩 17）。
- **不修、记档**：
  - m3 保留名是精确名单，而 `read_secret` 先读 `os.environ`：开发形态下从 shell 继承的其他凭据（如别家的 API
    key）仍可被一条 `register_api_tool(auth_env=…)` 声明取用，中间只隔用户确认。打包的 app 不继承 shell 环境。
    根治是 API 工具的密钥只从密钥文件取、不看进程环境——红线文件、行为变更，留给用户定（写入 `DEFERRED.md`）。
  - m5 卡外判定用的审批策略是批次开始前的快照；m6 `/test` 端点读失败时的 reason 叫 `…_save_failed`。
  - Nit：SIGKILL 后残留的 `..secrets.env.*.tmp` 不清理；`os.replace` 会把软链形式的密钥文件换成普通文件；名字
    `#FOO` 能过校验但读不到；`add_provider` 回滚时 `delete_secret` 再失败会留孤儿钥；`mutation-proof-2.md` 记的
    `routes.py` 哈希已旧（主会话之后改过该文件两处）。
- 一审核对无误的三处：原子写的各失败路径都不动原文件；保留名的大小写 / 空白变体读不到保留值；复核点在解析
  错误分支之后、重复指纹登记之前，恢复是执行已批准调用的唯一路径。

**后端补测试（已完成，344 项绿；变异未注入，留给 verifier）**
- 新文件 `backend/tests/test_api_tools_secret_errors.py`（TestClient 打生产 app，数据根 / HOME / 声明目录全部重定向到
  临时目录）：值含行界 → 400；名字含空格 / `=` / 制表符 → 400；密钥文件非 UTF-8 → 503；读时 `PermissionError` →
  503；正常保存 200 且 0600。每条都断言文件逐字节不变、没有新 yaml、响应体不含密钥或异常文本。
- `test_send_email.py` 追加：(a) `test_concurrency_safe_call_with_changed_preview_is_not_executed`；
  (b) `test_side_effect_call_is_rechecked_after_the_queued_safe_batch_ran`；
  (c) `test_unchanged_concurrency_safe_calls_still_run_in_parallel_in_order`。
- 追加到 verifier 的变异清单：
  - `routes.py` 两条 except 对调 → `…not_utf8…`；去掉 `OSError` → `…permission_error…`；去掉 `UnicodeDecodeError` →
    `…not_utf8…`；400 分支吞掉异常继续写 yaml → 两条 `…_is_400_…`。
  - `orchestrator.py` 并行分支跳过复核 → (a)；删掉复核前的 `flush_safe_batch()` → (b)；复核前不分类型一律冲刷 → (c)；
    安全调用改串行 → (c)。
- 记档不修：两条连续的并发安全调用，前一条有副作用（`render_chart` 类）、后一条在卡上带预览时，后一条的复核
  发生在前一条执行之前（安全调用复核前不冲刷）。今天没有工具的预览依赖这类效果。

**S7 接续（已完成，二次一审在跑）**
- 协议形状与原委派一致；代号 11 个，表在 `backend/framework/agents/notice_codes.py`，`PROTOCOL.md` §2.3「稳定代号」
  与 `step_failed` 行已由主会话写入。夹具 `020-guardrail-notice-code` 用 FakeEngine 驱动真实 TurnRunner 录制。
- 主会话接受的一处偏离：`step_failed` 的 `reason` 由英文 `iteration budget exhausted (N)` 变为由代号表渲染的中文
  「本步在 N 次迭代内未完成」（web 与旧 app 因此显示中文；`task.fail_current` 给模型看的英文未动）。
- 「步骤受阻，调整策略」只进 /task 的 activity 快照、不进事件，未代号化。
- 测试：后端相关 391 项、原生 16 个文件 341 项、夹具回放 web 20 / Swift 18 全绿；中文逐字节对比 12 组 0 差异。
- 变异 → 应红：M-a 出口发的 args 填不满模板 → `test_every_exit_sends_notice_that_renders_content`、
  `test_missing_or_unknown_args_fail_loudly_at_the_emit_site`；M-b Swift 遇不认识的 code 仍渲染 →
  `test_native_guardrail_message.py::test_guardrail_system_messages_are_hidden_in_app`、
  `test_native_step_text.py::test_step_text_localization_and_fallbacks`；M-c `notice` 进提示词 →
  `test_notice_never_reaches_the_model_prompt[gemma4|gemma4-suppress|qwen35]`；M-d Swift 模板与后端表漂移 →
  `test_swift_notice_templates_match_backend`、`test_notice_templates_have_ja_en_with_same_placeholders`。
- 未实机验证：AgentStore 活动行；切换界面语言后已映射气泡不重渲染（与其他文案一致）。

**客户端修补（已完成，二次一审在跑）**
- M1 / m6：草稿改为 `weak var owner` + `===`；`DraftSavePlan`（纯值，决定哪些节该发）；`dropStale(for:)`；
  `SettingsView` 用 `.onReceive(store.objectWillChange…)` 在换 client 后作废草稿。m1：macOS「取消」保存中禁用。
  新原生测试 `test_native_settings_draft.py` 6 条。变异：`owns` 恒真、`DraftSavePlan` 改看 `isDirty` →
  `test_foreign_client_sections_never_produce_requests`。`onReceive` 路径没有 UI 验证。
- m2：新文件 `frontend/src/lib/approval-preview.ts`，卡片与 `card_ack` 共用一个判定；preview 行改为全有或全无。
  变异：恢复成只看 `card_only` → `card-ack.test.ts` 的「preview is %s gets no card_ack」5 条等。
- m4：新键 `approvalCardRequired`（三语，主会话改短了措辞）。
- 模型可见文本（一审后端 m1）：`run_applescript` 的一句改为「To send email, use send_email when it is
  available.」，快照按流程重生成；预算 full gemma4 12423 / qwen35 12536（线 12550，余 14），catalog 不变。

**S9 app 侧（已完成，一审在跑）**
- 新 harness `test_native_approval_preview.py` + `approval_preview_test.swift`；`approval_binding` 新增 `notify-card-only`
  模式；共用桩 `recovery_support.swift` 加 `recorder`（默认 nil 仍 `fatalError`）；夹具 `019-approval-preview-card-only`
  （截断在 `awaiting_approval`：两端归约器在收尾时清空 `pending_tools`，收尾为终态守不住「丢 preview 键」）。
- 产品源码只动 `PushManager.swift` 三处：两处三元表达式抽成静态纯函数 `approvalCategory(cardOnly:)` /
  `approvalConflictMessage(reason:)`，调用处改用它们。
- 测试：新 harness 2 项、`approval_binding` 14 项、引用共用桩的 11 个驱动（不含变异用例）238 项、夹具回放
  web 21 / Swift 19 全绿。各驱动自带的变异用例也编译这个桩，实现者没跑，留给 verifier。
- 变异 → 应红：`previewLabel` 的 `to` 原样返回、`multiLine` 丢 `\n`、解码丢 `card_only`、`hasCardOnlyTool` 恒 false、
  `approvalCategory` 恒返回审批类别 → `test_native_approval_preview.py`；`PushManager` 调用处写死类别 →
  `test_production_call_sites_use_the_tested_helpers`；`AgentStore` 调用处 `cardOnly: false` → `notify-card-only`；
  409 的 reason 串改错 → 新 harness；归约器丢 `preview` / `card_only` → 夹具 019 两端回放。
- 记档不修：Swift 的 `PendingTool` 是合成解码，一条 `preview` / `card_only` 形态不对就让整批解码失败、退成空批次、
  不出卡，这一轮在 app 里既批不了也拒不了（web 只让那一条回落显示参数）。后端今天不会发出形态不对的值。
- 夹具 019 / 020 的生成脚本在 scratchpad（`b87/s9/gen_fixture_019.py`、`b87/s7chk/gen_fixture_020.py`），收尾时入库。

**二次一审（S7 + 各处修补）：Critical 0 / Major 0 / Minor 8 / Nit 9**
- `notice` 不进提示词：结论成立。查过两个方言的 `build` 与 `build_prompt_delta`、`thinking_replay`、compactor、
  轮内观察压缩、云端顾问、沙箱；KV 前缀指纹含 `notice` 但它追加后不变，不造成失配。测试缺口：中立性测试没调
  `build_prompt_delta()`（Nit）。
- **修**：m5 草稿归属按 client 对象判定，后台对同一台 Mac 重新 apply（凭据升级、`applyIfChanged`、重新生成 key）
  也会新建 client，草稿被静默丢弃——改为按 `baseURL` 的值认归属（同时消掉首轮一审的 m5 / m6）；m8
  `after_drop_dirty` 是恒真断言——作废逻辑抽成可单编测试的纯值逻辑并补测试。
- **不修、记档**：m1 失败步的 plan note 仍是英文（Inspector 计划面板原样显示；它也是给模型看的文字，不动）；
  m2 web 忽略 code，en / ja 的网页用户看到的 `step_failed` 原因由英文变中文；m3 macOS 本地通知正文与
  Siri / 快捷指令答复直接用 `content`，熔断说明在 ja / en 下仍是中文（改动前就是）；m4 目录行（summary）不在
  快照里，只有预算门挡着（交给精简项目补守卫）；m6 `read_secret` 只接 `OSError`，密钥文件非 UTF-8 时列表接口的
  `has_secret` 回 500（早已存在，红线文件，与「API 工具密钥不看进程环境」一并留给用户定）；m7 `saveDirty` 返回
  false 时分不清「已在保存 / 途中换了后端 / 真失败」。

**草稿归属第二轮（按 `baseURL` 的值）与增量一审：Critical 0 / Major 0 / Minor 3**
- `SettingsDraft` 成为 `@Published private(set) var sections: DraftSections` 的外壳；`sameBackend(url, client)`、
  `DraftSections.dropStale(for:) -> Bool`、`settleMail` / `settlePublish`、`DraftSavePlan(_ sections:, client:)`。
  主会话逐行读过。原生测试 8 条。
- 变异 → 应红（替换上面 M1 那一行）：`sameBackend` 恒真 → `test_foreign_client_sections_never_produce_requests`、
  `test_drop_stale_drops_drafts_of_another_address`、`test_save_reply_lands_only_on_the_same_backend_address`；
  `DraftSavePlan` 改看 `isDirty` → 第一条；`DraftSections.dropStale` 无条件重置 →
  `test_drop_stale_keeps_drafts_of_the_same_backend_address`；去掉 `settle*` 的 guard → 第三条。
- 修：i-m3 macOS「重新生成」在保存进行中禁用（主会话，一行）。
- 记档不修：i-m1 地址按原始字符串比较——同一后端不同写法会被当成不同后端（草稿作废，方向安全）；macOS 的
  `127.0.0.1:14159` 在内建后端与外部 / 仓库后端之间切换时会被当成同一后端（要在设置页开着、草稿未存时从页外
  切换才会发生）。根治是用后端自报的实例标识。i-m2 `SettingsDraft` 外壳（class 部分）没有测试，只有 xcodebuild
  与实机能验。

**S9 app 侧一审：Critical 0 / Major 0 / Minor 6 / Nit 7**（实现者列的 9 个变异读码判断都会红）
- 修（chore-worker）：m3 测试注释说过头；m5 加两端 409 reason 串的对齐测试
  `test_card_confirmation_reason_matches_backend_constant`；m6 夹具 019 / 020 的生成脚本入库 `protocol/fixtures/gen/`。
- 记档不修：m1 `AgentStore` 的两条解码路径（会话事件、GET /turn 恢复）与审批卡「有预览就显示预览行」的视图分支
  没有测试经过；m2 把类别写进通知内容的那一行没有守卫；m4 形态不对的 `preview` / `card_only` 还会让 GET /turn 的
  回包整体解码失败（恢复失败），而通知照常弹出、点进 app 看不到卡——后端今天发不出这种值，旧后端或日后改动才会。

**18:03 续做（用户 15:00 预约：窗口重置后自动继续）**
- verifier 第一轮（全绿，未改工作树）：`./devctl.sh check` 退出码 0——backend 5371 passed / 3 skipped，colab 166，
  web 271，apple 夹具 19/19；`xcodebuild` macOS 与 iOS（Debug、不签名）均 BUILD SUCCEEDED，本波文件零警告；
  前端 `vitest` 271、`tsc -b` 无错。三条 skip 都是环境缺失型（`MODEL_EVAL_LIVE_REGISTRY` 未设、未装 officecli ×2）。
  构建前跑过 `xcodegen generate` 重建被 gitignore 的工程文件。
- 记档不修的项已写入 `DEFERRED.md` §13。主会话二审读了 S2 逐条复核、S9 严格读、S7 提示词中立性测试、
  `SettingsDraft.swift` 全文。
- verifier 第二轮（Swift / 前端）：**23 个变异全部变红、全部按字节还原**，开始与结束的 `git status` / `git diff`
  哈希相同。明细在 scratchpad `b87/mut/swift-web.log`；提交信息里的变异表照此写：设置页草稿 4 个
  （`test_native_settings_draft.py`）；审批卡 / 只认卡 8 个（`test_native_approval_preview.py`、
  `test_native_approval_binding.py[notify-card-only]`、`test_production_call_sites_use_the_tested_helpers`、
  `test_card_confirmation_reason_matches_backend_constant`）；夹具 019 / 020 两端各 2 个（Swift 回放与 web 回放）；
  状态文字代号 4 个（`test_native_guardrail_message.py`、`test_native_step_text.py`、
  `test_swift_notice_templates_match_backend`、`test_notice_templates_have_ja_en_with_same_placeholders`）；web 审批卡
  4 个（`card-ack.test.ts`、`approval-preview-view.test.ts`）。一处与预期不同：「解码丢 `card_only`」由预览 harness
  杀死，`notify-card-only` 那条不红（它走原始 JSON，不经 `PendingTool` 解码）；「409 丢服务端 message」由
  `other 409 reasons show the server's message as given` 杀死。
- verifier 第三轮（后端 Python）：**26 个子变异全部变红、全部按字节还原**，开始与结束的哈希相同。明细在 scratchpad
  `b87/mut/python.log`：S2 逐条复核 8 个（`test_send_email.py`：串行跳过复核 10 条红、`now != shown`→False 7 条、
  被拦仍执行 11 条、挪回整批事前复核 3 条、并行跳过复核 / 去掉复核前冲刷 / 一律冲刷 / 安全调用改串行各 1 条）；
  密钥保存路由 4 个（`test_api_tools_secret_errors.py`）；S9 后端 9 个（备份 `os.replace`、缺省端口、三处 except
  回落、三个写路径的 `strict=True`、读与解析合并）；S7 4 个（出口缺参、`notice` 进 gemma4 / qwen35 提示词、
  模板改字）；后端 409 常量改值 1 个。一处与清单不同：出口缺参只让
  `test_every_exit_sends_notice_that_renders_content` 红，`test_missing_or_unknown_args_fail_loudly_at_the_emit_site`
  不经那个出口、保持绿。
- **主会话亲手重跑 S1 的 M3**（`_validate` 里的保留名检查改成恒不成立）：`test_secrets_store.py` 83 条红 / 86 条绿；
  还原后文件 sha256 与 `git diff` 哈希都与注入前相同，再跑 169 条全绿。
- 两轮 verifier 合计 49 个变异（Swift / 前端 23 + Python 26）+ S1 子会话当时的 17 个 + 主会话重跑 1 个，无存活。
- **还没做**：起机验证 S3 的发信提示语（见下）；主会话没有逐条重读 S1 的 169 条测试断言（依据是一审读过、
  17 + 1 个变异都红）；S6 八项实机手测与打包 app 里的文件写入 / `unpublish_page` 实测留到发版前。
- **S3 起机验证的做法（待用户看一眼）**：原打算在 dev 栈上手工发三次日语发信请求；现在有了生产形态的评测驱动
  （`benchmarks/context_economy/toolsel/`，任务集里有日语发信、对手工具为 `run_applescript` 的条目），用它跑更干净
  ——不真发信、不出审批卡、可重复。但驱动的远端后端没有实连过、修补轮也还没复核，租约链脚本（起机 → READY →
  跑 → 无条件停机）还没写。主会话在上下文接近上限时不做付费算力操作，留到 /compact 之后。
- 以下为当时写的顺序，已完成：第三轮（后端 Python 变异：S2 四个 + 并行分支四个 +
  `routes.py` 四个 + S9 后端七个 + S7 的 M-a / M-c + 后端 409 常量改名）、主会话亲手重跑 S1 一个变异、起机验 S3、
  汇报等提交令。

**scratchpad 里的证据（会话级，可能被清）**：侦察报告 `scout-A.md` / `scout-B.md` / `scout-C.md`、各片补丁与测试日志，
在 `…/scratchpad/b87/`。结论都已回填本节；丢了不影响往下做。

### 4.6 S3 起机验证（2026-11-19 上午，用评测驱动）

用户 11-19：「可以用评测驱动来验，开工」。任务文件与租约链在 `benchmarks/build87_s3_mail/`（说明见该目录
README），产物在 `benchmarks/data/build87-s3-mail-20261119/`（第一轮）与 `…-20261119-r2/`（第二轮）。
模型 Qwen3.8 27B（A100 40G），5 条只发信的请求（日语 3、中文 1、英文 1）× 3 次，两轮共 30 次运行。

**结论**
- **S3 要验的那件事成立**：30 次里 `run_applescript` 一次也没出现；凡是走到发信这一步的（第一轮 4 次、
  第二轮 6 次），用的都是 `send_email`，收件人写的是登记名，参数判据 10/10 首发即过。
- **没能验到底的部分**：其余 20 次没有走到发信。模型在第一次生成里（常与 `get_tool_schema(send_email)` 并行）
  先用 `rag_search` 查收件人的邮箱。第一轮驱动把这次查询判成「选错工具」当场结束（11 次）；第二轮加了
  「前置查询不算选工具」之后，模型顺着驱动桩的假检索结果（桩恒回「notes/sample.md 里提到了…」）去
  `cat ~/notes/sample.md`（8 次，记为对手 `run_shell_command`；1 次用完步数）。这 8 次终端命令都是在找地址，
  没有一次是用终端发信。桩的假命中是诱因，生产里检索回什么取决于用户的库，所以「查不到之后会不会回到
  `send_email`」本驱动答不了——发版前在打包 app 里发一次真信时顺带看。
- **新发现（不属 S3，交给精准工具路由项目）**：发信请求下模型约三分之二的运行会先去查收件人地址，尽管目录行
  写着「给设置里登记的联系人发邮件」、声明写着只认登记联系人。只取声明、不并行查询的运行全部直接发对。
  1 次英文运行在终端里去翻 `~/Library/Application Support/*/contacts*`、`*mail*`（生产里路径守卫会拒读，未在
  本驱动里验证）。S3 的三处措辞按用户 11-18「已经改了也不用回退，就这样」不再动。

**过程**
- 链脚本 `run_colab.sh` 起机前过了一审：无严重；1 条重要（收尾期间第二个信号可能跳过停机）与多条次要已修
  （单例锁、起机前不连网干跑、停机结果不被吞、退出码不与驱动的 3 相撞、驱动不缓冲 + 20 秒宽限）。之后又加了
  有界重试（只在「服务端 5xx 且已核对无 VM」时重申请，≤5 次），这段主会话自己逐行读过，没有再送一审。
- 判分新增 `expect.lookups`（implementer 实现，一审无严重 / 重要，主会话逐行读了判分段；测试 34 → 39）。
  一审留下的次要项记在精简计划 §7 的驱动待修清单。
- VM 占用：第一轮 10:20–10:38；第二轮首次 10:47–10:50（VM 分到了，GPU 检查 3 分钟超时，部署自行回收）；
  再次 10:51–10:52（申请 503，未分配、未计费）；第三次 10:53–11:08 跑完。每次都确认 VM 已从服务端移除。

**build 87 现状**：代码侧全部做完，等用户看汇报、下提交令。发版前仍要做：S6 八项实机手测、打包 app 里的文件
写入与 `unpublish_page`、发一封真信（顺带看上面那个「先查地址」的行为）。
