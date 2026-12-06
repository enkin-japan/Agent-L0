# 第 2 期第一批补丁（M1 + R1）

三份按顺序叠加，路径以仓库根为基准（`patch -p1`）。措辞定稿见 `../../phase2-rewrite-batch1-20261124.md`，
M1 取舍见计划 §7.17、候选原文见 `../../phase2-candidates-20261122.md`。每份都含重生成后的
`backend/tests/data/model_visible_text.snap`。

- `m1.patch`（基线 → M1，14 条机械删减）：`memory_write.py`（A1 A2 A3）、`run_math.py`（A7 最小版）、
  `memory/session.py`（A9 A10）、`core/orchestrator.py`（A11）、`rag_search.py`（A12）、`file_nav.py`（A13）、
  `render_chart.py`（B2 B11）、`code_explore.py`（B7）、`schedule_manage.py`（B9）、`skills/deck.md`（P4）。
- `r1-tools.patch`（M1 → 工具声明改写，定稿 §1）：`memory_write.py`（description + body / description；valid_until 不动）、
  `shell_exec.py`（description 前两段 + command；第三段与 timeout 一字节未动）、`run_math.py`（description）、
  `rag_search.py`（category / optimized_query / query）。三份补丁都不改任何测试文件（快照除外）。
- `r1-prompt.patch`（→ 系统提示词改写，定稿 §2）：`memory/session.py` 的 DEFAULT_SYSTEM_PROMPT。

## 重建四棵树（目标目录必须不存在，且不能在任何 git 仓库里）

```sh
B=benchmarks/context_economy/phase2_build_tree.sh; P=benchmarks/context_economy/patches/phase2-batch1
$B <根>/base                                                   # 零补丁（基线臂）
$B <根>/m1  $P/m1.patch
$B <根>/r1t $P/m1.patch $P/r1-tools.patch
$B <根>/r1p $P/m1.patch $P/r1-tools.patch $P/r1-prompt.patch
```

脚本结束时打印各补丁 sha256 前 16 位与快照 sha256 前 16 位，应为：base `b8629c8c637ff817`、m1 `423f66bbbf05a740`、
r1t `a942cc8af45dfe59`、r1p `e855a27aa7486f89`。删树时先 `unlink backend/.venv backend/models` 再删其余。
副本不含任何名为 `results` 的目录与 `.DS_Store`（脚本复制时排除并自检）。

## 核对

1. 树里 `cd backend && .venv/bin/python -m pytest tests/test_model_visible_text.py -v`：5 条全过、预算闸不 skip。
2. 渲染文本与定稿逐字一致（定稿文本从 md 程序化抽取，并证明未列的件 / 参数 / 行与前一状态逐字相同）：
   `python3 $P/verify_final.py <定稿.md> <m1 快照> <r1t 快照> tools`、`... <r1t 快照> <r1p 快照> prompt`。
3. fake 冒烟（树根下 `backend/.venv/bin/python benchmarks/context_economy/toolsel/run_toolsel.py --backend fake --limit 5 --out <目录>`）：
   各树相对 base 的 `text_hashes` 只在补丁改到的件上不同，`code_hashes` 全同。
4. token 账见 `token-delta.md`。

## 2026-11-30 之后读这份说明的人注意

三份补丁已合入主检出（提交 2060dc89），上面「重建四棵树」的命令在现在的主检出上不再成立（零补丁树已经是 r1p 状态）。
要重建当时的基线臂：对**提交 2060dc89 的副本**（不是现在的主检出——9e3a3a2d 起又合入了第二批，`patch -R` 会失败）按相反顺序 `patch -R` 三份补丁（阶段复审验证过快照会回到 `b8629c8c637ff817`），
再叠加当时的评测文件 `../../toolsel/asrun/stub-v8-20261124/`（现在的评测驱动是第八轮之后的 v9，注册表与桩都不同）。

