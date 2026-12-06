# Colab 计算端

从本机 Colab CLI 创建独立的 A100 会话，把当前工作树的计算端源码白名单上传过去，
由 `devctl.sh start infer|rag-compute` 在 VM 上启动推理与 RAG 计算面；数据面留在 Mac。
RAG 计算使用 VM 的 CPU，生成模型独占 GPU。不会上传 `.env*`、`.keys/`、会话、知识库或整个仓库。
Colab 上只使用合成提示与测试资料。

唯一入口是 `./colab/deploy.sh`。旧一代的 notebook / 日用 / bench 脚本已迁到
[`colab/legacy/`](legacy/README.md)，不要与本流程混用（尤其不要运行旧保活链）。

## 前置

- 本机已装 `uv`、`colab`（google-colab-cli）、`tailscale`，且 Tailscale 在线、tailnet 已启用 MagicDNS。
- Tailnet auth key 手工填入 `.keys/tailnet-colab.authkey`（父目录 700，文件 600）。一键重建需要有效的
  **Reusable（可复用）** key；单次 key 首次入网即消耗。VM 使用 `tailscaled --state=mem:` 强制注册
  ephemeral 临时节点，不依赖 key 是否勾选 Ephemeral，也不复用旧 VM 的节点身份。key 仍应最小权限。
- 本机 `.env.local` 的 `INFER_API_KEY`、`RAG_COMPUTE_API_KEY` 已配置且不少于 16 字符。脚本只传这两项及
  可选 `HF_TOKEN`，不显示其值；auth key 经私密文件交给 Tailscale，不放命令参数。CLI 凭据与会话文件由
  CLI 自己管理，脚本从不读取或改写。

`deploy.sh` 用 `uv` 在 `.colab-compute/launcher-venv` 建固定的轻量环境（PyYAML 6.0.3）。该环境在启动终端
退出后仍保留，供后台进程做 DNS 与健康检查；租约运行期间不要删除 `.colab-compute/`。

## 命令

```bash
./colab/deploy.sh prepare                  # 打包检查；不读密钥、不创建 VM
./colab/deploy.sh models                   # config.yaml 中钉了 revision 的 CUDA 模型
./colab/deploy.sh start --minutes 120      # 占住终端直到部署任务在 VM 上启动（申请被拒自动重试，Ctrl+C 终止）；返回后在后台部署，不代表已 READY
./colab/deploy.sh start --no-retry        # 只申请一次并立即返回（链脚本用）
./colab/deploy.sh start --retain           # READY 后一直保留，直到手动 stop
./colab/deploy.sh start --vm a100-80       # 要求 80GB 卡（缺省 a100-40）；分到另一种会释放并报错，见「资源与性能记录」
./colab/deploy.sh start --foreground       # 前台模式；Ctrl+C 请求回收，请等待最终确认
./colab/deploy.sh switch --model <repo>    # 在现有 VM 上切换模型或推理选项（见下）
./colab/deploy.sh watch --retain           # 监督进程退出后，为已有 READY VM 重新挂监督；不新建 VM
./colab/deploy.sh logs -f                  # 跟随部署进度；Ctrl+C 只退出查看器
./colab/deploy.sh logs --remote --lines 80 # VM 上脱敏后的部署日志末尾（快照，最多 64 KiB）
./colab/deploy.sh status                   # 租约、监督进程、服务端 VM、本机可见遗留节点、CLI 版本
./colab/deploy.sh stop                     # 注销临时节点、释放本工具的 VM，并核对服务端
./colab/deploy.sh <命令> --help            # 每个命令只接受与它相关的选项
```

`start` / `switch` 的部署选项：`--model <完整 repo>`（默认 `RedHatAI/Qwen3.8-27B-INT4`）、
`--speculative off|mtp`（默认 off，所有模型一律；D21 2026-10-31：P0 实测 MTP 开 0 档已损 25 点、16K 起崩。`mtp` 须显式给出，且只允许注册表标明 `supports_mtp` 的模型，如 Qwen3.8-27B）、
`--draft-tokens 1..5`（只配 mtp，默认 3）、
`--attention-backend auto|triton|flashinfer`、`--kv-cache-dtype auto|bfloat16|fp8`、
`--max-model-len`（默认 65536）、`--gpu-memory`（默认 0.72）、`--stall-timeout`（默认 600 秒）、
`--bootstrap-timeout`（默认 3600 秒）、`--poll-interval`（默认 10 秒）。`start` 另有 `--vm a100-40|a100-80`（默认 `a100-40`）、`--minutes`（1–240）、
`--hostname`（默认 `agent-compute`）、`--auth-key`、`--retain`、`--foreground`、`--no-retry`、`--health-interval`（默认 60 秒）。
默认值和取值范围各只在 `compute_ctl.py` 的 `DEFAULTS` / `LIMITS` 里定义一次。

`start` 返回之后，后台进程独立于启动终端，关闭终端不影响部署，停止必须用 `stop`；返回之前关闭终端等同于 Ctrl+C（`--no-retry` 除外：它派出后台进程就返回）。后台 worker 的全部参数都从租约
记录读取（命令行只传租约身份），不会出现前台校验与后台执行用了两套参数的情况。后台启动成功只说明
已交给工作进程，是否部署完成以日志的 `READY` 与 `status` 为准。

### 申请 VM 的等待与重试

`start` 缺省占住当前终端，直到 VM 申请到、通过 GPU 检查、部署任务已在 VM 上启动（租约进入 `booting`）
才返回 0；之后的装环境、下模型、监督照旧由后台进程完成，用 `logs -f` / `status` 看进度。等待期间终端里
显示的就是 `deploy.log` 的内容。

- **每次申请只发一次分配请求。** `colab new` 带 `COLAB_CLI_ASSIGN_RETRIES=0` 运行，CLI 不再自己重试。
  起因（2026-11-08 起）：服务端对分配请求约 30–60 s 后回 503，CLI 自带的三次退避重试合计超过
  本机给它的超时，CLI 在请求途中被杀，分配身份就成了未知，租约落到 `release-unconfirmed`，只能人工
  `stop --confirm-unallocated`。现在是 CLI 自己报错退出，回收路径连续三次核对服务端后记为 `stopped`。
- **只有「服务端回 502 / 503、且核对服务端为空」的失败才自动重试**（按 CLI 的报错原文判定，报错被
  终端折行也认；认不出的一律不算），且三次核对既没有本会话、也没有身份不明（`?`）的 VM。
  每次重试是一条新租约，间隔 30 s，不限次数。502 / 503 并不能证明服务端什么都没受理（CLI 自己把它
  当作「结果不确定」），所以重试靠的是服务端列表：失败后的三次核对、下一次申请自己的预检查、以及
  申请成功后的再看一眼——最后这一步若发现身份不明的 VM，会在输出里警告并保留新 VM；那台来历不明的
  VM 本工具不会回收，要到 Colab 控制台人工释放。504（网关等上游超时）与请求超时同等对待，不重试。
- **其余情形一律停下来交给人**：请求超时（服务端可能事后仍然分配）、配额 / 权益 / 会话数被拒、
  `release-unconfirmed`、本机预检查失败、申请到后又被回收。后台进程异常退出而租约未停止时，前台会
  按记录走一次回收（按身份核对服务端，查不清就落到 `release-unconfirmed`），同样不再重试。
- **终止重试**：在这个终端按 Ctrl+C（或关掉终端），或在任何地方运行 `./colab/deploy.sh stop`。
  `stop` 会在租约记录上留下标记：之后后台进程不能再把租约写回活动状态，重试循环也不会再开新租约。
  正在途中的请求要等它返回（通常一分钟内，上限 5 分钟）才能确认并回收，期间不要强杀进程。
- **申请到之后的失败不重试。** 这一段已经在计费：GPU 检查不过、上传或启动部署任务失败时，VM 被回收，
  终端报「申请到 VM 后启动失败」并以非零退出，由人决定是否再起。
- **首次联络新 VM 给 3 分钟。** 刚分配的 VM 上 Jupyter 可能还没起来（2026-11-10 实测：建内核 12 s、
  连通 30 s，平时各不到 1 s），原先 60 s 的时限会把一台正常的 VM 判死。GPU 检查会建私有目录、不可重复
  执行，所以是延长等待（代码 120 s + 连接余量 60 s），不是失败重发。
  这只放宽了本机的总时限；CLI 连接内核时自己的单次 10 s 时限与 3 次退避重试没有动，Jupyter 再慢就仍会失败。
  这段时间里收到 stop / Ctrl+C，VM 立即回收，后台进程不会再往上传凭据或启动部署。
- `--no-retry` 保留旧行为：只申请一次、派出后台进程后立即返回；链脚本用它，自己负责重试。
  `--foreground` 也只申请一次。

## 模型与 MTP

模型只能选 `models` 列表里的 CUDA 条目，不能把 MLX 权重交给 CUDA。`./colab/deploy.sh models` 列出的就是注册表里
的两件 CUDA checkpoint（D27，2026-10-31）：`RedHatAI/Qwen3.8-27B-INT4`（revision
`91bd022d5b49442a868bc35008f6c21e1860edfa`，默认；CUDA compressed-tensors INT4 权重，自带原生 MTP 头，无需另下
MLX drafter）与 `google/gemma-4-31B-it-qat-w4a16-ct`（revision `52f3f65bc7a02d555763bc923bd1d9094898219d`；QAT
W4A16，不开 MTP）。D25：CUDA 条目一律是预量化 4-bit（注册表 `cuda_deployment.prequantized: true`，缺这一项
`registered_models()` 直接报错），不做在线量化，`--quantization` 已删除、传入即被拒绝。列表只表示已注册，
其他组合的显存、质量和速度仍需实测。

```bash
# 新建 VM（仅在没有现存租约时）：默认即 Qwen3.8-27B INT4 + MTP 关 + 上下文 65536 + 显存 0.72
./colab/deploy.sh start --retain

# 显式开 MTP（只在 vLLM 升级或换 draft 配置后、用 benchmarks/context_knee 同一 harness 复测通过再用于生产）
./colab/deploy.sh start --retain --speculative mtp --draft-tokens 3

# Gemma 4 31B QAT W4A16（无 MTP 头，不可开）
./colab/deploy.sh start --retain --model google/gemma-4-31B-it-qat-w4a16-ct

# 复用已有 READY VM：后台切换推理，保留 VM、Tailnet 名称和 RAG 服务
# （switch 不带 --model 时同样切到默认模型）
# MTP 缺省关（D21：长上下文开 MTP 退化）；--max-model-len 须与执行端 config.yaml 的
# agent.context_guard 对表：ceiling = max_model_len − reserve 必须大于 hard，否则执行端
# bind/refresh 抛 ValueError、算力节点被判不可用而 VM 照常计费（缺省 65536 已对表）
./colab/deploy.sh switch --model RedHatAI/Qwen3.8-27B-INT4 \
  --gpu-memory 0.85 --max-model-len 65536

# 显式开 MTP（仅注册表 supports_mtp 的模型）；资源参数每次显式传入
./colab/deploy.sh switch --model RedHatAI/Qwen3.8-27B-INT4 \
  --speculative mtp --draft-tokens 3 --attention-backend triton --kv-cache-dtype bfloat16 \
  --gpu-memory 0.85 --max-model-len 65536
```

资源缺省（上下文 65536、显存 0.72）的依据：2026-10-24 在 A100 40GB 上以 Qwen3.8-27B INT4 + MTP 3 启动，
权重 18.5 GiB，vLLM 报 KV cache 101,344 token，即单请求 65,536 token 的 1.55 倍，加载与鉴权检查均通过
（该次 VM 随后因本机 DNS 缓存被误回收，没有测吞吐；吞吐数据见下方 32768 / 0.85 的记录）。验证脚本见
`benchmarks/qwen-deployment/`；结果原件在本机 `logs/qwen-deployment/`（Git 忽略，未发布）。

Qwen+MTP 的 auto 解析为 **TRITON_ATTN + bfloat16**（此前 A100 实测的组合）；其他模型保持原有 auto 行为。
MTP 只允许注册表明确声明 `supports_mtp` 的模型。服务并发与 vLLM `max_num_seqs` 均设为 1，避免只限 HTTP
并发而底层仍按大并发预分配缓存。显式的其他 attention/KV 组合交给当前 vLLM 验证，不承诺 A100 都支持。
MTP 收益随输出内容、提示长度和草稿接受率变化，`--draft-tokens` 越大不保证越快。
**MTP 缺省关（D21，2026-10-31）**：P0 上下文拐点测量（`benchmarks/data/context-knee-20261031`）显示 Qwen INT4 开 MTP 在 0 档
即损 25 点、16K 起崩，关 MTP 则 49K 内无拐点；速度收益不抵质量损失。重新启用须在 vLLM 升级或换 draft 配置后用同一 harness 复测。

## 切换（switch）

`switch` 核验当前租约与服务端 endpoint 完全一致，不新建或释放 VM，不重新加入 Tailnet。它把源码与新版
helper 上传到隔离的 staging，核对推理鉴权及空闲，再 `devctl.sh stop infer`，确认 GPU 无计算进程后更新
推理代码与配置、下载/加载模型，最后核验真实 `/health` 的 repo、revision、MTP/attention/KV 参数及 RAG 身份。
活动依据鉴权 `/metrics.active_gpu_work`（含 OpenAI 门面请求）；正在生成或活动未知时拒绝切换，缺该字段的
旧服务须在维护窗口确认调用方已停、在原 VM 上 `devctl.sh stop infer` 后重试。远端锁防止遗留 worker 与重试
同时加载模型；`stop` 标记及本地状态 CAS 防止迟到的 READY 复活租约。切换期间计算端不可用。

- 失败保存 `switch-failed` 与日志，保留 VM 供排查，可重试；不会自动回滚模型或申请新 VM。本地 CLI 超时
  不代表远端 worker 已结束，先看 `logs --remote`。
- `switch --foreground` 的 Ctrl+C 只中断本地等待，VM 保留；回收仍用 `stop`。
- 切换保持现有租期及 `retain`，不延长租期。缺少 `switch_aware` 监督标记的旧版**限时**租约会被拒绝
  （其监督进程可能在停服期间回收 VM），须先正常 `stop` 再 `start`；`switch --retain` 不能绕过。
  `retain: true` 的租约可直接切换。
- `/health.inference_options` 只证明启动配置；MTP 是否真在执行，看鉴权 `/metrics.speculative_decode` 中
  `draft_tokens`、`accepted_tokens`、`num_drafts` 的生成前后增量，`unknown` 或零增量都不算证明。
- 执行端需使用含该模型注册项的 `config.yaml`；切换完成后重启执行层，让它重新发现模型身份并采用对应
  方言（旧进程会拒绝向身份不符的模型发请求）。部署脚本不改本机 App 的配置、签名或安装包。

## 保留与监督（retain / watch）

`--retain` 是显式手动保留：启动失败或超时仍回收未就绪 VM；READY 后不再按租期回收，健康失败只记录告警
并继续监督，只有手动 `stop` 才注销节点并释放 VM。`status` 中 `retain: true` 表示原 `deadline` 仅用作启动预算。

`watch --retain` 只接管当前租约记录中身份核对一致的 READY VM；已有监督进程持锁时拒绝重复接管。它用于
监督进程意外退出后的恢复，不读凭据、不建 VM、不加载模型。`watch` 返回 0 只表示监督已启动，以 `status`
中 `supervision.state: active` 和日志「后台监督已确认运行」为准；`interrupted` 表示监督已退出但 VM 仍保留。
Colab 自身仍可能回收实例，Mac 休眠/断网也会中断监督；手动保留不保证永久在线。

默认限时模式 READY 后每 60 秒通过 Colab kernel 检查推理及 RAG 健康，一轮检查最多试三次；一轮没过不回收，要连续 8 分钟以上每一轮都没通过（`HEALTH_GRACE_SECONDS = 480`，从第一轮失败的起点算；超时型失败一轮约 160 秒，实际约 10 分钟）才记录并尝试回收，中间通过一轮或发生 switch 即重新计时——
2026-12-01 起放宽：此前一轮没过就回收，一次约 3 分钟的检查无答复放掉了一台 VM（事后的服务日志显示推理当时仍在答请求；读作 kernel 通道间歇超时，证据中等偏弱，未定论）。每次失败在
`deploy.log` 里记下种类（`cause`：`no-answer` / 异常类型名 / `unhealthy:<服务>` / `bad-answer`）。租约到期照常回收，不会悄悄
申请新 VM。这是真实服务监督，没有 GPU 空转、模拟点击或已废止的 keepalive API。CLI 0.7.5 没有独立保活守护
进程；后端按 kernel 活动维护会话，但 Colab 仍可因空闲、资源策略或最长生命周期回收 VM，参见
[CLI 会话说明](https://github.com/googlecolab/google-colab-cli/blob/main/docs/01_session_management.md) 与
[Colab FAQ](https://research.google.com/colaboratory/faq.html)。

## 回收与资源核对

- 启动前读取 Colab 服务端列表并检查本地租约：即使本地标为 stopped，只要端点仍在就阻止重建。发现本工具
  创建的其他 VM（`agent-compute-*`，以及旧布局的 `agent-demo-*`）、身份未知的 `?` VM、可见的遗留或同名节点
  （包括离线节点）都会阻止新建，先运行 `status` 排查。
- 只释放当前租约的端点；创建响应丢失时，按创建前已保存的精确随机会话名恢复端点。不会按名称前缀批量删除
  设备或会话。状态更新使用独立文件锁，关停后到达的旧进度不能把租约重新标为运行中。
- 完整关停另有互斥锁：另一进程正在关停时等待其结果，成功则退出，失败或中断则接手。回收期间屏蔽重复中断
  信号，最多三轮尝试，只有服务端端点消失才打印释放确认；否则记录 `release-unconfirmed`，阻止重建，
  不能视为已回收，需重试 `stop`。例外：`colab new` 自己报错（无 A100、配额、网络）且服务端随后既无本会话也无
  身份不明的 `?` VM 时，收尾直接记 `stopped`；`new` 超时这类说不清服务端有没有分配的情况仍保持
  `release-unconfirmed`，人工核对 `colab sessions` 确认没有本工具的 VM 后用 `stop --confirm-unallocated`
  清除本地租约（服务端仍有同名或 `?` VM 时照旧拒绝）。启动的收尾即使本地状态文件丢失或损坏，也按本进程所知的
  租约回收已分配的 VM。
- 预检查期间 `stop` 会阻止后续申请 VM；分配期间 Ctrl+C 会等当前申请返回（上限 120 秒）并记录端点后立即回收。
- 关停先尝试 `tailscale logout`，无论成败都释放已知端点并核对服务端。`current.json` 分开记录 VM 状态与
  `tailnet_cleanup`：`ephemeral-logout-confirmed` 表示临时节点注销成功；`logout-unconfirmed` 表示未确认，
  不能宣称已删除；普通节点即使注销成功也记 `logout-confirmed-removal-unverified`。失联的临时节点通常由
  Tailscale 在最后活动后约 30–60 分钟自动删除，期间可能阻塞同名重建。
- CLI 0.7.5 的 `stop` 在 exec 清掉本地记录后会静默成功，因此端点仍在时脚本会用已安装 CLI 自己的客户端按
  端点释放。这依赖 CLI 私有接口，只对 `compute_ctl.py` 中 `VERIFIED_COLAB_CLI` 列出的版本放行；其他版本
  直接报错并记 `release-unconfirmed`，请在 Colab 控制台手动释放后再 `stop` 核对。`status` 会显示当前 CLI 版本。
- 本机节点视图受 ACL 限制，不能证明管理后台没有不可见的遗留节点；遗失租约或旧非临时节点需在管理后台核对
  身份后删除。脚本不需要 Tailscale 管理 API 密钥。

## 网络与 DNS

计算端默认使用固定名称 `agent-compute.<tailnet>.ts.net`，可用 `--hostname` 改名。**MagicDNS 固定的是名称，
不是 IP**；临时节点重建后 IP 可能变化。Mac/iPhone 应在同一 tailnet 并接受 Tailscale DNS 设置。VM 的
`--accept-dns=false` 只表示 VM 不接管自身 DNS。READY 前会核对新节点获配的名称精确匹配，并以本机
`tailscale status` 为准确认该名称在 tailnet 中指向本次 VM；名称冲突产生 `-1` 后缀会失败并释放 VM。

两台 VM 之间这个名称并不存在，期间 Mac 上的查询会让系统解析器（mDNSResponder）缓存「无此主机」，
且可能远长于空窗（2026-10-24 实测超过 20 分钟，同时 100.100.100.100 早已给出新地址）。因此 Mac 系统解析器
只作为附加检查：结果不对时 VM 照常 READY，日志给出刷新命令（`sudo dscacheutil -flushcache; sudo killall -HUP
mDNSResponder`），`status` 中记为 `local_dns: stale`（READY 时的快照，之后不再刷新）。本机 Tailscale 状态
读不到时同样不回收，记为 `unknown`：VM 记录自身身份时已拒绝任何带后缀的名字。App 的后端和 RAG 进程对
**所配置的**算力端 `*.ts.net` 全名，在系统解析失败时改问 Tailscale 自身解析器
（`backend/framework/utils/tailnet_dns.py`），不需要手动刷新；其他 tailnet 名不受影响，App 设置里只填短名
（如 `agent-compute`）时也不生效。参见
[临时节点](https://tailscale.com/docs/features/ephemeral-nodes)、[MagicDNS](https://tailscale.com/docs/features/magicdns)
与[机器名称冲突](https://tailscale.com/docs/concepts/machine-names)。

VM 上的 Tailscale 安装官方静态包，版本与 sha256 钉在 `compute_vm.py`（`TAILSCALE_VERSION` /
`TAILSCALE_SHA256`），校验不符即拒绝安装；不执行任何远程安装脚本。升级时两个常量一起改。

终端显示 `READY` 后，把 host 和上述两把服务 key 填入 MacAgent 设置页。

## 日志与诊断

日志在 `.colab-compute/deploy.log`；后台进程的 stdout/stderr（只剩 traceback 一类）在 `worker.log`；新一轮开始时
上一轮保留为 `.previous`。日志覆盖源码打包、每个文件上传、Python 与依赖安装、入网、模型配置、下载（已下载/总
GiB、百分比、速度）、模型加载/编译与鉴权检查；加载阶段持续转发脱敏后的推理/RAG 日志。每条进度带总用时与
无进展时长；无进展达到 `--stall-timeout` 或超过整体时限即诊断并回收（`switch` 超时保留 VM）。

启动失败时，释放 VM 前会把脱敏服务诊断保存到 `.colab-compute/failure-<会话名>.log`（权限 600，每份服务日志
保留末尾 64 KiB）；VM 不可达时明确报告诊断收集失败，仍继续释放。脱敏在 VM 上完成，传回本机前就已去掉密钥。
进度查询遇到暂时超时或 CLI 错误会有界重试三次，并受启动与租期时限约束。

## 资源与性能记录

默认请求 A100，装模型前验证为单张 40GB 卡且无已有计算进程；分配到 80GB 会释放并报错，不自动扩大开销。
`start --vm a100-80` 把要求改成单张 80GB 卡（缺省 `a100-40`）。Colab CLI 的 `colab new --gpu A100` 没有显存规格
选项，分到 40GB 还是 80GB 由服务端决定：`--vm` 只决定「接受哪一种」，分到另一种时释放 VM 并报错；这次分配已计费，不自动重试，要再试需重新 `start`。
VM 上的检查在拒绝前会打印分到的型号与显存，CLI 把这行带回本机时失败原因里会写明；CLI 0.7.5 在 exec 失败时是否
带回任务输出尚未在真机上验证（2026-11-20），带不回时日志只有 `CalledProcessError`，与「GPU 已被占用」「多张卡」
无法区分。规格记在租约的 `vm` 字段，`switch` 不能改。
VM 的 `config.yaml` 把推理显存上限设为 `--gpu-memory`、并发 1、上下文 `--max-model-len`；Mac 的配置不受修改。
`enforce_eager=False` 保留 torch.compile 与 CUDA Graph，首次启动需要编译和捕获。完整 CUDA 环境由 uv 建立
Python 3.12 隔离环境（避开 Colab 系统 Python 缺 ensurepip）；直接依赖见 `requirements-compute.txt`，Linux
解析版本锁在 `requirements-compute.lock`，实际安装版本写入 VM 私密部署日志。

（历史证据：下文的 26B NVFP4 件已随 D27 出册，数字只用来说明 CUDA Graph 相对 eager 的收益。）
A100 上 NVFP4 实际走 Marlin W4A16，不是原生 FP4/FP8 运算。2026-10-23 同一 A100 40GB、26B NVFP4、单请求、
256 token 输出、各预热一次后测三次：51 token 提示的 decode 中位数从 eager 的 11.81 升至 163.46 token/s；
13,704 token 提示从 11.71 升至 122.78 token/s（VM 回环 SSE，排除首 token，正式样本命中前缀缓存；Graph 配置下
总显存约 38,401 MiB，含 RAG）。此前 App 中的 12.1 token/s 来自强制 eager 的配置，不代表该卡的正常水平。

2026-10-24 通过正式 `switch` 在同一 A100 40GB 上完成 Qwen3.8 的 MTP 开 → 关 → 开验证，保持 RAG 与 VM。
配置为上下文 32768、显存 0.85、单请求、Triton/BF16 KV，启用前缀缓存与 CUDA Graph；每类合成提示预热一次后测
三次，输出截至 256 token，以下为去除首 token 后的 decode 中位数（token/s）：

| 提示 | MTP 关闭 | MTP 3 token |
| --- | ---: | ---: |
| 短文（79 token 提示） | 64.9 | 84.3 |
| 代码（78 token 提示） | 64.9 | 131.0 |
| 长提示（13,722 token） | 58.8 | 61.2 |

这只是少量、固定顺序、重复提示的吞吐对照：短文和代码输出不逐字一致，不构成质量或无损性评测；decode 提升也
不代表端到端延迟同比改善（长提示预热后首 token 中位数约 0.26 / 0.50 秒）。真实 MTP 计数增量、工具 XML 解析、
OpenAI 门面与生成期间拒绝切换均有验收；本机 `RemoteBackend` 经 Tailnet 的请求也确认草稿 129 / 接受 107 token。
注意：该轮工具解析验收是关闭思考的单段生成；开启思考的两段式生成在 MTP 下会丢失工具调用开头的问题，已在
`backend/framework/backends/cuda/backend.py` 修复（`_trim_after_stop`），随下一次 `switch` / `start`
上传到 VM 后生效。生成本表的脚本见 `benchmarks/qwen-deployment/`；结果原件在本机 `logs/qwen-deployment/`
（Git 忽略，未发布）。合成基准不等同于所有 App 请求或多模态负载的性能保证。

## 代码结构

| 文件 | 运行位置 | 职责 |
| --- | --- | --- |
| `deploy.sh` | Mac | 唯一入口：准备 launcher venv 后转交 `compute_ctl.py` |
| `compute_ctl.py` | Mac | 租约状态机、资源核对、上传、进度跟踪、监督、切换、回收 |
| `compute_common.py` | Mac 与 VM | 两侧共用的事实：私密 `.env` 语法、密钥判定、脱敏、VM 布局、端口、GPU 规格 |
| `vm_tasks/*.py` | VM（`colab exec`） | 每个远端动作一个独立脚本，参数由本机注入；见 [vm_tasks/README.md](vm_tasks/README.md) |
| `compute_vm.py` | VM | 首次部署（环境、Tailnet、模型配置、起服）与切换事务 |
| `compute_fetch.py` | VM | 观察产品模型解析器的下载进度并校验 revision |
| `test_*.py` | Mac | CPU-only 测试：假 colab CLI、临时 git 仓与状态目录；`./devctl.sh check --only colab` |

本机状态目录 `.colab-compute/`（Git 忽略）：`current.json` 租约记录、各类锁、`deploy.log` / `worker.log`、
失败诊断与 `launcher-venv`。

### 旧布局兼容

2026-10-24 之前创建的租约没有 `vm_layout` 字段，VM 上的路径是 `/content/agent-demo*`、会话名是
`agent-demo-*`，VM 上的 helper 是旧版 `demo_vm.py`（经 PATH 上的 `tailscale` 入网）。新代码按
`compute_common.LEGACY_LAYOUT` 继续管理这类租约（stop / switch / logs / watch）；新建的租约一律使用新布局。

旧租约的本机记录原在 `logs/colab-demo/`，需一次性迁到 `.colab-compute/`（新代码只读后者）：

1. 结束旧监督进程：对 `status` 里旧的 `_watch` / `_worker` pid 发 SIGTERM。它会按原设计把监督标为
   `interrupted` 并保留 retained VM；**不要**对非保留的限时租约这样做（它会开始回收）。
2. 把 `logs/colab-demo/current.json` 复制为 `.colab-compute/current.json`（权限 600）；`deploy.log` 可一并复制
   以保留历史。锁文件不复制，新代码会重建。`logs/colab-demo/` 原样留作存档。
3. `./colab/deploy.sh watch --retain` 用新代码重新挂上监督，再用 `status` 确认 `supervision.state: active`。

`status` 中不再有缺少 `vm_layout` 的租约后，可以删掉 `LEGACY_*` 与相关分支。
