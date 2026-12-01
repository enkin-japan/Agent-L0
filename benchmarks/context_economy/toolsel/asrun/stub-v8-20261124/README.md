# 当时跑数据用的评测驱动（桩 toolsel-fixed-v8，56 件注册表，任务集 v4）

来历：阶段复审（2026-11-30）指出，`benchmarks/data/toolsel-phase2-b1-gemma31b-20261124/` 与
`…-qwen27b-20261130/` 两批三臂产物的 `meta.code_hashes` 记的是 v8 驱动，而整个阶段压成了一次提交
（2060dc89），git 里只有第八轮之后的 v9。这里是 v8 的原样副本，取自 11-29 建的基线臂工作树副本（那棵树的
评测文件在起机前逐字节核对过与当时的主检出相同）。

- `SHA256SUMS`：每个文件的 sha256。`meta.json` 的 `code_hashes.files` 里列的 10 个文件都在，哈希逐个相符。
- 另存了当时的 `analyze_arms.py` / `analyze_baseline.py` / `compare.py` 与两个测试文件（它们不在 code_hashes 里，
  但两份 `ARMS.md` 开头的重跑命令要用当时的分析脚本才逐字节复现；用现在的分析脚本重跑会因桩版本 v8 ≠ v9 被拒，
  加 `--allow-incomplete` 后数字逐格相同、只差表头）。
- 只作存档与复算用：不被任何代码 import。驱动在这里不能直接运行（相对路径已不对）；分析脚本可以。不要改这里的文件。
- 逐字节复现两份 `ARMS.md`（反方审查 2026-11-30 实测 `cmp` 相同）：在仓库外建一棵叠加树——把这里
  `benchmarks/context_economy/toolsel/` 下的文件放回同名路径，`tasks/` 与 `benchmarks/data/` 用软链指回仓库，
  然后原样运行 `ARMS.md` 开头的命令并把 `--out` 指到树外。直接在本目录原位运行存档的 `analyze_arms.py`（加 `--tasks`）
  数字相同，只是报告里的路径不同。
- 这里只有评测文件。要重建当时的基线臂（生产代码在第一批补丁合入之前的状态），先对主检出的副本按相反顺序
  `patch -R` 三份 `patches/phase2-batch1/*.patch`，再叠加这里的评测文件。
- 没能存下的更早版本（git 与草稿区都已找不到，只有 `meta.code_hashes` 里的哈希为证）：v1 基线的驱动与判分（桩 v5）、
  v2 基线的驱动与判分（桩 v6）、v3 基线的驱动（桩 v7）与判分、build 87 的 S3 验证用的桩 v2 与第一轮任务文件。
  这几批的 `ANALYSIS.md` 因此不能逐字节复现（v3 用现在的脚本重跑只多出「判分哈希与跑时不同」这一类提示，逐行重判与
  汇总全部对得上）；数字都可由各自的 `runs.jsonl` 重算，阶段复审重算过。
