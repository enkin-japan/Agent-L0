# 第二批真机对照的起机外层（存档，不要直接运行）

这两份脚本决定「要不要再调一次付费的链脚本 `../../run_baseline_colab.sh`、什么时候停」，当时放在 gitignored 的
`toolsel/results/` 下由主会话在用户的起机令之下运行；这里是原样副本，供核对计划 §7.27–§7.32 的经过。
脚本里写死了当时的申请窗口与产物目录，过期后直接运行会立刻以「application window over」结束；
**再起机需要新的起机令，并且应当另写外层，不要改这两份。**

- `phase2-b2.launch.sh`：2026-11-30 14:11 发起（Gemma 四臂 → Qwen 三臂 → Gemma 重试）；`phase2-b2.wrapper-log.txt` 是它的
  外层日志（逐轮返回码与链日志要点；57 次申请的出处）。
- `phase2-b2r.launch.sh`：2026-12-01 10:37 发起的 Qwen 三臂补跑；`phase2-b2r.wrapper-log.txt` 同上。

日志里树目录的草稿区前缀已替换为 `<草稿区>`，其余原样（改名为 `.txt` 是因为仓库忽略 `*.log`）。
`stub-chain.sh` 是发起前测试外层用的替身链脚本：经 `CHAIN_SCRIPT` 换进去，从 `$STUB_SEQ` 逐行取「返回码 末行文本」，
不碰任何付费算力；六种走向的输入序列与输出没有保存。
