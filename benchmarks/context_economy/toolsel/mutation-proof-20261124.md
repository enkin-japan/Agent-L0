# 变异证明：analyze_arms.py（2026-11-24）

对象 `benchmarks/context_economy/toolsel/analyze_arms.py`（sha256 前缀 `1a73f492783a3bed`），测试
`backend/tests/test_toolsel_analyze_arms.py`（24 条；最终 sha256 前缀 `7dd3dbf30fb6e58f`）。主会话点名 14 个变异，验证者串行执行
（整行替换 → 清 `__pycache__` → 跑整个测试文件 → 从副本还原并核对 sha256）。结果 14/14 被杀。

| 编号 | 变红的测试 |
|---|---|
| G1 | test_rejects_seed_not_sent |
| G2 | test_rejects_missing_expect_text_diff、test_integrity_rejects_unexpected_text_diff_and_rescore_mismatch |
| G3 | test_rejects_unreadable_driver_stub |
| G4 | test_rejects_arms_consistent_but_different_from_current[stub_impl] |
| G5 | test_rejects_rows_without_free_gens |
| G6 | test_rejects_invalid_main_tasks_file |
| G7 | test_rejects_unusable_prev_baseline[missing_dir] |
| G8 | test_rejects_unusable_prev_baseline[empty_rows] |
| G9 | test_rejects_arms_consistent_but_different_from_current[tasks_sha256] |
| G10 | 13 条（总闸失效） |
| G11 | test_sign_test_p_exact_values、test_paired_flips_counts_and_task_majority |
| G12 | 同 G11 |
| G13 | test_paired_flips_counts_and_task_majority、test_clean_artifacts_pass_and_output_is_hash_seed_independent |
| G14 | 首轮存活：reps=3 时 `>` 与 `>=` 等价，夹具分不出。主会话补了 `test_majority_requires_strict_majority_on_even_reps`，自己重注入一次：该条变红（1 failed / 23 passed），还原后 24 passed、sha256 复原 |

收尾：文件 sha256 前缀仍是 `1a73f492783a3bed`；`git status --short` 条目数前后都是 88。

## 变异原文

| 编号 | 旧（整行） | 新（整行） | 意图 |
|---|---|---|---|
| G1（8） | `        if no_seed:` | `        if False:` | 种子没进请求不再拒绝 |
| G2（8） | `        if a["label"] not in expect_diff:` | `        if False:` | 没给期望文本差异不再拒绝 |
| G3（4） | `    if cur_stub is None:` | `    if False:` | 读不出当前桩版本不再拒绝 |
| G4（8） | `        if meta.get("stub_impl") != cur_stub:` | `        if False:` | 桩版本与当前驱动不同不再拒绝 |
| G5（8） | `        if n_nofree:` | `        if False:` | 行里缺 free_gens 不再拒绝 |
| G6（8） | `        if not lenient:` | `        if False:` | 主任务文件校验失败悄悄退回宽松读法 |
| G7（4） | `    if not os.path.isdir(d):` | `    if False:` | 旧基线目录不存在不再拒绝 |
| G8（4） | `    if not rows:` | `    if False:` | 旧基线空行不再拒绝 |
| G9（8） | `        if meta.get("tasks_sha256") != tasks_sha:` | `        if False:` | 任务集哈希与当前不同不再拒绝 |
| G10（4） | `    if problems and not a.allow_incomplete:` | `    if False:` | 总闸失效：有问题也出表 |
| G11（4） | `    return float(min(Fraction(1), 2 * tail))` | `    return float(min(Fraction(1), tail))` | 符号检验变单侧 |
| G12（4） | `    tail = sum(Fraction(math.comb(n, i)) for i in range(k + 1)) / Fraction(2 ** n)` | `    tail = sum(Fraction(math.comb(n, i)) for i in range(k)) / Fraction(2 ** n)` | 尾概率少算一项 |
| G13（8） | `        out.setdefault((r.get("task_id"), r.get("rep")), r)` | `        out.setdefault((r.get("task_id"), 0), r)` | 配对键丢掉 rep |
| G14（4） | `    return {t: 2 * c[t] > reps for t in seen}` | `    return {t: 2 * c[t] >= reps for t in seen}` | 多数通过的口径放宽 |
