# 任务集的生成脚本（v1：2026-11-18 起草，11-19 入库，第二、三轮按判据审查修订；v2：11-21 第五轮）

- `gen_v1.py <out.jsonl> [--coverage <coverage.txt>]`：`../v1.jsonl` 的唯一出处。v1.jsonl 不手改：改这里再重新生成，
  重新生成的结果须与入库的 v1.jsonl 逐字节相同。`--coverage` 同时写出覆盖统计。
- `gen_v2.py <out.jsonl> [--coverage <coverage-v2.txt>]`：`../v2.jsonl` 的唯一出处。从 `gen_v1.finalize()` 取 v1，
  再按 `PATCHES` 逐条改（改动与理由见 `../v2-notes.md`）；v1.jsonl 冻结不动。
- `gen_v3.py <out.jsonl> [--coverage <coverage-v3.txt>]`：`../v3.jsonl` 的唯一出处。从 `gen_v2.build()` 取 v2 再改
  （write_document 加 find_files / list_dir、时间类加 get_current_time，见 `../v3-notes.md`）；v2.jsonl 冻结不动。
- `gen_v4.py <out.jsonl> [--coverage <coverage-v4.txt>]`：`../v4.jsonl` 的唯一出处。从 `gen_v3.build()` 取 v3 再改 5 条
  （complete_step.ja.1 / web_research.en.1 的固定回执 `receipts`、schedule_create.ja.1 的 setup、三条 schedule_create
  加 find_files，见 `../v4-notes.md`）；v3.jsonl 冻结不动。
- `gen_v5.py <out.jsonl> [--coverage <coverage-v5.txt>]`：`../v5.jsonl` 的唯一出处。从 `gen_v4.build()` 取 v4 再改 17 条
  （lookups 含 rag_search 或 target 是 rag_search 的 16 条加 rag_list_categories、run_shell_command.en.1 的 why 引文，
  见 `../v5-notes.md`）；v4.jsonl 冻结不动。
- `ideal.py <v1.jsonl|v2.jsonl|v3.jsonl|v4.jsonl|v5.jsonl> <out.jsonl> [--variant canonical|alt]`：给任务造「理想答案」的 fake 剧本，用来自检判据。
  canonical = 每条一份规范写法（全部任务）；alt = 第二种同样正确的写法（只含有第二种写法的任务：list_dir 选 shell、
  日历 / 提醒用 T 分隔或单位数月日、先查再发信、先读再改、deck 走 deck_init、goal-ambiguity 先查再问、once 单位数日期、通知 title / message 互换、技能名尾连字符等）。
  v5 里 lookups 含 rag_list_categories 的 16 条，alt 先调它再走原写法（没有原 alt 的用 canonical）。两份在 fake 后端
  （驱动 toolsel-fixed-v9、注册表 63 件）都应逐条 PASS。
- `dump_decl.py <out.json>`：把驱动里的真实工具声明导出成 JSON，起草 / 审查任务时对照用。
- `coverage.txt`：`gen_v1.py --coverage` 的输出（每个 target 的条数与中 / 日 / 英分布、各字段计数）；
  `coverage-v2.txt` … `coverage-v5.txt`：`gen_v2.py` … `gen_v5.py --coverage` 的输出
  （覆盖统计不数 receipts）。

判据的审查记录、已知局限与自检数字见 `../v1-notes.md`；v2 相对 v1 的差异见 `../v2-notes.md`，v3 相对 v2 见 `../v3-notes.md`，v4 相对 v3 见 `../v4-notes.md`，v5 相对 v4 见 `../v5-notes.md`。
