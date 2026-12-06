# 第 2 期第二批补丁（R2 + S1）

两份按顺序叠加，路径以仓库根为基准（`patch -p1`）。措辞定稿与理由见 `../../phase2-rewrite-batch2-20261130.md`；
基线是第一批合入后的主检出（计划 §7.21），即第一批 `r1p` 树的状态（快照 sha256 前缀 `e855a27aa7486f89`）。

- `r2.patch`（基线 → R2，定稿 §1–§3）：`core/orchestrator.py`（remember description，§1.1）、
  `mcp/tools/file_edit.py`（edit_file description 与 `old_string` 参数说明 §1.2；write_file description §1.3）、
  `mcp/tools/rag_search.py`（description，§1.4；三条参数说明不动）、`memory/session.py`（系统提示词 Task execution 的
  Presentations 一条，§2）、`mcp/tools/file_extract.py`（错名 `search_files` → `find_files`，§3，只换一个词），
  以及重生成后的 `backend/tests/data/model_visible_text.snap`。源码里每处被改字符串旁加了一行「第2期第二批 R2」注释，
  原有注释（含两条 D2-减法）一条未删。**不改任何测试文件**（快照除外）。
- `s1.patch`（R2 → S1，定稿 §4，主会话亲手写）：`config.yaml` 的 `agent.tool_routing.core` 删 `memory_write` 一行。
  不改快照（快照是全量确定性工具面，与 core 清单无关），所以 r2 与 s1 两棵树的快照逐字节相同。

## 重建三棵树（目标目录必须不存在，且不能在任何 git 仓库里）

```sh
B=benchmarks/context_economy/phase2_build_tree.sh; P=benchmarks/context_economy/patches/phase2-batch2
$B <根>/v-base                            # 零补丁（基线臂）
$B <根>/v-r2  $P/r2.patch
$B <根>/v-s1  $P/r2.patch $P/s1.patch
```

两份补丁在干净树上零 offset / fuzz 应用。脚本结束时打印的快照 sha256 前 16 位应为：base `e855a27aa7486f89`
（与主检出相同）、r2 `75c636d408c592d8`、s1 `75c636d408c592d8`（r2.patch sha256 前 16 位 `b987d8aa3642e815`，
s1.patch `12a3dd32c15c3f8e`）。删树时先 `unlink backend/.venv backend/models` 再删其余。

## 核对

1. 树里 `cd backend && .venv/bin/python -m pytest tests/test_model_visible_text.py -q -p no:cacheprovider`：5 条全过、预算闸不 skip。
2. 渲染文本与定稿逐字一致（定稿文本从 md 程序化抽取；并证明未列的件 / 参数 / 系统提示词条目与基线逐字相同，
   file_extract 只差那一个词）：
   `python3 $P/verify_final2.py <定稿.md> <根>/v-base/backend/tests/data/model_visible_text.snap <根>/v-r2/backend/tests/data/model_visible_text.snap`
   应输出「检查 91 项，失败 0」。
3. 具名测试文件三棵树结果逐条相同；失败与错误全部是副本缺最小集合以外的文件（`rag/`、`inference/`、`protocol/`、
   `.gitignore`、`backend/scripts/boundary_harvest.py`）的结构性失败，base 上一样。
4. token 账见 `token-delta.md`（`mk_token_delta2.py` 生成）。每轮固定成本（目录模式）：gemma4 5885 → r2 5814（−71）→ s1 5377（−437）；
   qwen35 5879 → r2 5815（−64）→ s1 5377（−438）。

## 起机对照时各臂的 `--expect-text-diff` / `--expect-meta-diff`（相对 base；fake 冒烟实测，2026-11-30）

实测方法：`phase2_build_tree.sh` 重建三棵树（base 零补丁、r2 = `r2.patch`、s1 = `r2.patch` + `s1.patch`；快照 sha256 前 16 位
`e855a27aa7486f89` / `75c636d408c592d8` / `75c636d408c592d8`），各在树根下跑驱动 `toolsel-fixed-v9`、任务集 v5 的 fake 冒烟
（`--limit 5`），比三份 `meta.json`。

`text_hashes` 相对 base 不同的扁平键（不含 aggregate）：r2 与 s1 相同，都是 6 件：

```
system_prompt,tools.edit_file.full,tools.file_extract.full,tools.rag_search.full,tools.remember.full,tools.write_file.full
```

`*.catalog`（目录行）不变：四件物理工具都有显式 summary，目录行不取 description；remember 是元工具，没有目录行。
s1 相对 r2 的 text_hashes 完全相同——它改的是 core 清单。

`SAME_META` 各键里 s1 相对 base 不同的恰为 `agent_cfg_fingerprint` 与 `core`（r2 相对 base 一个都没有）；起机对照给
`--expect-meta-diff s1=core,agent_cfg_fingerprint`。三棵树 `code_hashes` 全同、`n_tools` 都是 63；s1 的 `core` 里没有
`memory_write`，它在 s1 的 catalog 基座声明里变成目录行（`{"name": "memory_write", "description": "记下长期要记住的用户事实或偏好"}`），
base 里是完整声明。拿这三份 fake 产物试跑 `analyze_arms.py`（带上面两组声明）被拒，原因只有每臂 5 行 ≠ 170 行、缺行、
`task_ids` 与任务文件不符、`sampling_seed_sent` 不为真（fake 后端不送种子）；没有任何跨臂 meta 或 text_hashes 差异的问题。

## 2026-12-01 之后读这份说明的人注意

`r2-lite.patch` 与 `s1.patch` 已合入主检出（提交 9e3a3a2d）。上面「重建三棵树」与各项核对说的「零补丁 = base、快照
`e855a27aa7486f89`」只在提交 **2060dc89** 上成立：在之后的主检出上零补丁树已是合入态（快照 `09e8ffc90e1d8850`），
`r2.patch` 也套不上。要重建当时的三棵树，先取 2060dc89 的副本（例如 `git archive 2060dc89 | tar -x -C <空目录>`），
再在那份副本里跑上面的命令。`p0-revert-r1-prompt.patch`（对照臂 p0：把系统提示词退回第一批改写之前，只作对照、
不合入）同样以 2060dc89 为起点，快照 sha256 前 16 位 `a942cc8af45dfe59`。

## 实际合入的是哪一份（2026-12-01）

真机对照后（计划 §7.32）合入主检出的是 `r2-lite.patch` + `s1.patch`。`r2-lite.patch` 由 `r2.patch` 程序化生成：删去
`file_edit.py` 整节（edit_file / write_file 两件的声明保持基线文本），快照里对应的两处一并不动；其余与 `r2.patch` 逐字相同。
真机上跑过的臂是 `r2.patch` 与 `r2.patch` + `s1.patch`；`r2-lite` 这个组合没有单独跑过。
