# build 87 · S3 发信提示语的真模型验证

S3 改了三处模型可见措辞（系统提示词的工具优先级、`run_applescript` 与 `send_email` 的声明），目的是只发信的请求
不再先选 `run_applescript`。这里用工具选择评测驱动（`benchmarks/context_economy/toolsel/`）在真模型上验。

- `tasks.jsonl`：5 条只发信的请求（日语 3、中文 1、英文 1），对手工具 `run_applescript` / `run_shell_command`，
  `rag_search` / `rag_get_context` 记为前置查询（`expect.lookups`），步数上限 5。联系人是驱动沙箱里的合成联系人。
- `run_colab.sh`：付费算力链——干跑 → 起机 → 等 READY → 跑驱动 → 无论结果都停机。用法与退出码见文件头。
  链日志在 gitignore 的 `benchmarks/context_economy/toolsel/results/build87-s3-mail-chain/`（带算力端主机名，
  不得归档）。
- 产物（已脱敏）：`benchmarks/data/build87-s3-mail-20261119/`（第一轮，判分还没有 `lookups`）、
  `benchmarks/data/build87-s3-mail-20261119-r2/`（第二轮）。

结果与解读见 `docs/plans/2026-11-17-build87-backlog-wave.md` §4.6。要点：30 次运行里 `run_applescript` 为 0；
走到发信的 10 次全是 `send_email` 且参数首发即过；其余 20 次停在「先查收件人地址」上，其中第二轮的 8 次
`run_shell_command` 是顺着驱动桩的假检索结果去读文件，不是用终端发信。摘要表里的 pass% 不能直接当作
「选对率」读。
