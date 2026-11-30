# 变异证明：run_toolsel.py / scoring.py / analyze_baseline.py / analyze_arms.py / tasks（2026-11-30）

对象：`benchmarks/context_economy/toolsel/{run_toolsel.py, scoring.py, analyze_baseline.py, analyze_arms.py,
tasks/v5.jsonl, tasks/gen/gen_v5.py, tasks/gen/ideal.py}`。测试：`backend/tests/test_context_economy_toolsel.py`
（304 条）与 `backend/tests/test_toolsel_analyze_arms.py`（40 条）。清单来自第八轮变异清单（M1–M10、A1–A10、N1–N5，
A9/A10 各含两条独立子变异，故实际执行 29 条）。验证者串行执行（整行替换 → 清 `__pycache__` → 跑整个测试文件 →
从副本还原并核对 sha256）。结果 29/29 被杀，0 存活，0 条「清单与文件不符」。

| 编号 | 文件 | 变红的测试 | 判定 |
|---|---|---|---|
| M1 | run_toolsel.py:1859 | test_fake_dry_run_writes_complete_consistent_artifacts、test_registry_is_63_with_production_rag_admin_declarations、test_fake_run_list_categories_lookup_then_target_passes（+ 6 条连带） | 杀死 |
| M2 | run_toolsel.py:1772 | test_rag_admin_tools_load_without_network（+ 21 条连带） | 杀死 |
| M3 | run_toolsel.py:1772 | test_rag_admin_tools_fail_closed_if_probe_reaches_socket | 杀死 |
| M4 | run_toolsel.py:309 | test_rag_admin_tools_fail_closed_if_probe_reaches_socket、test_no_network_restores_socket_on_every_exit_path、test_build_world_fails_closed_on_network_attempt | 杀死 |
| M5 | tasks/v5.jsonl:31 | test_v5_sha256_pinned_and_older_pins_unchanged、test_v5_regenerates_and_differs_from_v4_only_in_lookups_and_why、test_scoring_list_categories_as_declared_lookup_only、TA::test_round8_v5_tasks_load_strictly | 杀死 |
| M6 | tasks/gen/gen_v5.py:82（重生成 v5.jsonl） | test_v5_regenerates_and_differs_from_v4_only_in_lookups_and_why、test_v5_sha256_pinned_and_older_pins_unchanged | 杀死 |
| M7 | scoring.py:359 | test_scoring_list_categories_as_declared_lookup_only、test_fake_run_list_categories_lookup_then_target_passes、test_v5_ideal_answers_pass_on_fake_backend | 杀死 |
| M8 | scoring.py:359 | test_scoring_list_categories_as_declared_lookup_only、test_fake_run_list_categories_lookup_then_target_passes（+ 1 条连带） | 杀死 |
| M9 | run_toolsel.py:1678 | test_rag_admin_stub_receipts_match_production_shapes、test_fake_run_list_categories_lookup_then_target_passes、test_v5_ideal_answers_pass_on_fake_backend | 杀死 |
| M10 | analyze_baseline.py:1405 | test_analyze_fail_shape_list_categories_is_a_read_query | 杀死 |
| A1 | analyze_arms.py:289 | TA::test_meta_diff_declared_but_equal_rejected[r1=core,agent_cfg_fingerprint]、[r1=core] | 杀死 |
| A2 | analyze_arms.py:287 | TA::test_meta_diff_core_declared_but_fingerprint_undeclared_rejected | 杀死 |
| A3 | analyze_arms.py:292 | TA::test_meta_diff_undeclared_structural_arm_rejected、test_meta_diff_core_declared_but_fingerprint_undeclared_rejected | 杀死 |
| A4 | analyze_arms.py:283 | TA::test_meta_diff_integrity_also_rejects_bad_declarations_directly | 杀死 |
| A5 | analyze_arms.py:281 | TA::test_meta_diff_integrity_also_rejects_bad_declarations_directly | 杀死 |
| A6 | analyze_arms.py:504 | TA::test_meta_diff_usage_errors_refuse_to_run[r1=core,top_k-…]、[r1=model-…] | 杀死 |
| A7 | analyze_arms.py:507 | TA::test_meta_diff_usage_errors_refuse_to_run[zz=core-…] | 杀死 |
| A8 | analyze_arms.py:509 | TA::test_meta_diff_usage_errors_refuse_to_run[base=core-…] | 杀死 |
| A9a | analyze_arms.py:497 | TA::test_meta_diff_usage_errors_refuse_to_run[r1-须为 臂=键,键] | 杀死 |
| A9b | analyze_arms.py:502 | TA::test_meta_diff_usage_errors_refuse_to_run[r1=-没有给键] | 杀死 |
| A10a | analyze_arms.py:716 | TA::test_meta_diff_declared_passes_and_report_lists_core_delta | 杀死 |
| A10b | analyze_arms.py:615 | TA::test_meta_diff_declared_passes_and_report_lists_core_delta | 杀死 |
| N1 | run_toolsel.py:308 | test_no_network_restores_socket_on_every_exit_path | 杀死 |
| N2 | run_toolsel.py:1857 | test_build_world_fails_closed_on_network_attempt（探针打印 `BUILT 2` 而非 `REFUSED`） | 杀死 |
| N3 | run_toolsel.py:303 | test_no_network_restores_socket_on_every_exit_path | 杀死 |
| N4 | run_toolsel.py:1779 | test_registry_is_63_with_production_rag_admin_declarations | 杀死 |
| N5 | tasks/gen/ideal.py:227 | test_v5_ideal_answers_pass_on_fake_backend | 杀死 |

## 变异原文

| 编号 | 旧（整行） | 新（整行） |
|---|---|---|
| M1 | `        rag_tools = rag_admin_tools(audit)` | `        rag_tools = []` |
| M2 | `    with audit.hermetic_construction(), no_network("loading rag_admin"), \` | `    with no_network("loading rag_admin"), \` |
| M3 | 同上 | `    with audit.hermetic_construction(), \` |
| M4 | `    if attempts:` | `    if False:` |
| M5 | `tasks/v5.jsonl:31`（rag_search.zh.1 的 v5 整行） | 换成 v4.jsonl:31 的整行（去掉 lookups 与「v5：」追加说明） |
| M6 | `    t["why"] = t["why"].replace(OLD_SHELL_QUOTE, NEW_SHELL_QUOTE)` | 同句 + `; t["max_steps"] = 4`（随后重生成 v5.jsonl） |
| M7 | `        if name in self:` | `        if name in self and name != "rag_list_categories":` |
| M8 | 同上 | `        if name in self or name == "rag_list_categories":` |
| M9 | `        return RAG_LIST_CATEGORIES_TEXT` | `        return "The RAG database currently has no categories. Documents will go to the unclassified pool."` |
| M10 | `READ_TOOLS = frozenset({"rag_search", "rag_get_context", "rag_list_categories", "find_files", "list_dir",` | 去掉 `"rag_list_categories", ` |
| A1 | `            if a["meta"].get(k) == ref["meta"].get(k):` | `            if False:` |
| A2 | `        declared = set(expect_meta.get(a["label"]) or []) & set(META_DIFF_KEYS)` | `        declared = set(META_DIFF_KEYS) if a["label"] in expect_meta else set()` |
| A3 | `            if k in declared:` | `            if k in declared or k in META_DIFF_KEYS:` |
| A4 | `        bad = sorted(set(keys) - set(META_DIFF_KEYS))`（:283） | `        bad = []` |
| A5 | `        if lab not in [a["label"] for a in arms[1:]]:` | `        if False:` |
| A6 | `        bad = sorted(set(keys) - set(META_DIFF_KEYS))`（:504） | `        bad = []` |
| A7 | `        if lab not in labels:` | `        if False:` |
| A8 | `        if lab == labels[0]:` | `        if False:` |
| A9a | `        if "=" not in v:`（:497，非 :485 同名行） | `        if False:` |
| A9b | `        if not keys:` | `        if False:` |
| A10a | `    if expect_meta:`（:716） | `    if False:` |
| A10b | `        if "agent_cfg_fingerprint" in keys:`（:615） | `        if False:` |
| N1 | `        set_points(orig)` | `        pass` |
| N2 | `    with no_network("building the toolsel registry"):` | `    with contextlib.nullcontext():` |
| N3 | `…resolver("getaddrinfo"), resolver("gethostbyname"),` | `…resolver("getaddrinfo"), socket.gethostbyname,` |
| N4 | `                out.append(obj())` | `                out.insert(0, obj())` |
| N5 | `    if LIST_CATEGORIES in _lk(t):` | `    if False:` |

## 收尾

29/29 杀死，0 存活，0「清单与文件不符」。最终全绿：`test_context_economy_toolsel.py` 304 passed，
`test_toolsel_analyze_arms.py` 40 passed。七个被动过的文件还原后 sha256 前 16 位与变异前一致：
`run_toolsel.py`=`50f82f14c01239ef`、`scoring.py`=`943322f5f0000bae`、`analyze_baseline.py`=`e01c8a1fdf015046`、
`analyze_arms.py`=`e2d7951dd830645c`、`tasks/v5.jsonl`=`352e685c831ef57d`、`tasks/gen/gen_v5.py`=`669e4fa1ea35d44f`、
`tasks/gen/ideal.py`=`b31e0753de38002c`。还原后 `git status --short` 条目数与变异开始前相同（98；本文件写入后变为 99，
这是本次任务唯一授权的新建文件）。
