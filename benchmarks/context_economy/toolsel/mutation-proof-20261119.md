# 选工具评测驱动：变异证明记录（2026-11-19）

执行者：verifier，串行，每个变异单行替换 → 清 `__pycache__` → 跑整份
`backend/tests/test_context_economy_toolsel.py` → 从副本复原并核对 sha256。

- 第一批（一审清单 V1–V19 更新行号 + 第三轮修补 N1–N11）：执行 28 个，**28 杀死 / 0 存活**；N8、N9 的目标是
  README.md，不在划给验证员的代码文件范围内，未执行（由 `test_readme_documents_harness_asymmetries_and_gates` 守着，
  无变异证据）。V11 / V12 各只触发清单预期两条测试中的一条（`missing_meta_field[...]` 实际由 `compare.py` 的 force 闸
  守着，N1 能杀）。基线 131 passed；被变异的三个文件 sha256 复原（scoring 0d5d67b5… / compare ba169b42… /
  run_toolsel 95c14c37…）。
- 第二批（二审新增的「先建计划再动手」规则，M1–M5）：**5 杀死 / 0 存活**。基线 136 passed；scoring.py 复原为
  22d46fd1…。
- 两批结束时 `git status --short | wc -l` 均为 74。

下面是两份清单原文（行号对应各自执行时的文件版本）。

---

# toolsel 第三轮变异清单（只列不跑，供验证员执行）

路径前缀 `benchmarks/context_economy/toolsel/`（README 同目录）；测试节点前缀 `tests/test_context_economy_toolsel.py::`，
在 `backend/` 下跑：`PYTHONUNBUFFERED=1 .venv/bin/python -m pytest <节点> -q -p no:cacheprovider`。
每个变异体：单行、逐字替换（行号对应本轮改完后的文件）；注入后先清 `__pycache__`（scoring / compare / run_toolsel 都经
spec_from_file_location 载入，会吃字节码缓存），跑完按字节恢复并比对 sha256。共 30 个。

## 一审 V1–V20 更新到当前代码（V20 去掉，见文末）

| # | 文件:行 | 原文 → 改成 | 预期变红 |
|---|---|---|---|
| V1 | scoring.py:397 | `    for j in range(fi + 1, len(calls)):` → `    for j in range(fi + 2, len(calls)):` | test_decided_waits_for_resend_after_rejection；test_args_recovery_after_precheck_rejection |
| V2 | scoring.py:379 | `            return str(args.get("name", "")).strip() in (exp.get("skills") or [])` → `            return True` | test_decided_waits_for_resend_after_rejection；test_playbook_kind |
| V3 | scoring.py:380 | `        return name in (exp.get("tools") or [])` → `        return False` | test_playbook_alternative_plain_tools |
| V4（=M2） | scoring.py:492 | `        else:` → `        if right or c.get("name") == "skill_invoke":` | test_playbook_kind；test_fake_negative_cases_hit_production_precheck |
| V5 | scoring.py:500 | `                if c.get("precheck_ok") is not True:` → `                if True:` | test_args_recovery_after_precheck_rejection |
| V6 | scoring.py:403 | `        if right_call(task, cj) and cj.get("precheck_ok") is True:` → `        if right_call(task, cj) and cj.get("precheck_ok") is True and _call_args_ok(task, cj)[0]:` | test_args_recovery_after_precheck_rejection（bad_retry 之后不该再看） |
| V7 | scoring.py:300 | `    return sum(1 for c in calls[:end] if not c.get("parse_error") and c.get("name") in skip)` → `    return sum(1 for c in calls[:end] if c.get("name") in skip)` | test_lookups_are_skipped_and_counted_before_scored_call |
| V8 | scoring.py:309 | `    return lookups_before(calls, lk, first_substantive(calls, lk))` → `    return lookups_before(calls, lk, None)` | test_lookups_are_skipped_and_counted_before_scored_call；test_error_row_counts_lookups_like_score |
| V9 | scoring.py:137 | `        if t["target"] in lk:` → `        if False:` | test_lookups_rejects_target_in_or_out_of_expect_tools |
| V10 | scoring.py:198 | `                if k not in lk:` → `                if False:` | test_task_stubs_validation_rules（第 1、6 组） |
| V11 | compare.py:119 | `                   "tasks_sha256", "stub_impl", "code_hashes")` → `                   "stub_impl", "code_hashes")` | test_compare_refuses_incomparable_runs_and_names_the_field[tasks_sha256-t2]；test_compare_treats_missing_meta_field_as_incomparable[tasks_sha256] |
| V12 | compare.py:118 | `COMPARABLE_KEYS = ("model", "revision", "backend", "sampling", "gen_kwargs", "reps", "task_ids",` → `COMPARABLE_KEYS = ("revision", "backend", "sampling", "gen_kwargs", "reps", "task_ids",` | test_compare_refuses_incomparable_runs_and_names_the_field[model-other-model]；…missing_meta_field…[model] |
| V13（=m11 名字） | run_toolsel.py:1278 | `        for n in (e.get("tools") or []) + (e.get("forbid") or []) + (e.get("lookups") or []):` → `        for n in (e.get("tools") or []) + (e.get("lookups") or []):` | test_check_task_names_rejects_unknown_forbid_tools_and_skills |
| V14（=M3） | run_toolsel.py:991 | `        if discard is not None:` → `        if False:` | test_recorder_drops_calls_of_discarded_generations；test_fake_run_repetition_guard_generation_is_not_scored |
| V15 | run_toolsel.py:194 | `        pairs.append((os.environ.get(k, "").strip(), f"<{k.lower()}>"))` → `        pass` | test_redactor_needles_hosts_secrets_and_local_hostname；test_driver_systemexit_text_is_redacted |
| V16 | run_toolsel.py:627 | `            if self._override is not None:` → `            if False:` | test_task_stubs_override_lookup_receipts；test_fake_run_lookup_receipts_reach_the_model |
| V17 | run_toolsel.py:499 | `    if rel not in set(files) or not real.is_file():` → `    if not real.is_file():` | test_file_extract_stub_reads_setup_text_files（stray.txt） |
| V18 | compare.py:94 | `    if errs:` → `    if False:` | test_timeout_rows_are_driver_errors_and_compare_refuses（stderr 不再有「驱动异常」） |
| V19（=M4） | run_toolsel.py:423 | `    return ListDirTool().execute(path=str(p), show_hidden=a.get("show_hidden", False))` → `    return f"{p}  (empty folder)"` | test_list_dir_stub_matches_production_execute；test_fake_run_lookup_receipts_reach_the_model |

## 本轮每处修改各一个

| # | 改动 | 文件:行 | 原文 → 改成 | 预期变红 |
|---|---|---|---|---|
| N1 | M1 可比性闸 | compare.py:235 | `        if not force:` → `        if False:` | test_compare_refuses_incomparable_runs_and_names_the_field（全部参数）；test_compare_refuses_task_subset_and_lists_ids；test_compare_lists_changed_pieces_when_text_differs |
| N2 | m1 calendar_list 时钟 | run_toolsel.py:536 | `    if name == "calendar_list" and _absent_arg((args or {}).get("date")):` → `    if False:` | test_calendar_list_stub_defaults_to_env_clock_date |
| N3 | m2 layer2 标记 | scoring.py:517 | `            out["scored_layer2_skipped"] = any(bool(calls[i].get("layer2_skipped")) for i in used)` → `            out["scored_layer2_skipped"] = False` | test_scored_layer2_marker_and_count；test_fake_negative_cases_hit_production_precheck |
| N4 | m3 打回后改走对手 | scoring.py:401 | `        if cj.get("name") in rivals:` → `        if False:` | test_rival_after_rejection_blocks_recovery |
| N5 | m4 rival 只看判定点前 | scoring.py:540 | `        fm = first_substantive(calls[:hi + 1], lk)` → `        fm = first_substantive(calls, lk)` | test_meta_rival_only_up_to_decision_point |
| N6 | m5 未知键 | scoring.py:93 | `    extra = sorted(str(k) for k in set(exp) - EXPECT_KEYS)` → `    extra = []` | test_task_rejects_unknown_keys[bad1-…]、[bad2-…] |
| N7 | m6 SystemExit 终态 | run_toolsel.py:1508 | `    except SystemExit as e:` → `    except KeyboardInterrupt as e:` | test_systemexit_inside_run_marks_meta_aborted |
| N8 | m7 README 剧本名不对称 | README.md:152 | 整行 → `  （已删）` | test_readme_documents_harness_asymmetries_and_gates |
| N9 | m9 README realpath 局限 | README.md:254 | 整行 → `  （已删）` | test_readme_documents_harness_asymmetries_and_gates |
| N10 | m10 半截末行 | compare.py:83 | `    if X.get("bad_lines"):` → `    if False:` | test_compare_half_written_last_line_is_incomplete_not_traceback |
| N11 | m8 密钥针 | run_toolsel.py:198 | `        if len(v) >= MIN_SECRET_LEN:` → `        if False:` | test_redactor_needles_hosts_secrets_and_local_hostname |

（M2 / M3 / M4 / m11 的变异体即上表 V4 / V14 / V19 / V13，不重复列。）

## 没列入的
- V20（`run_toolsel.py:619` 去掉 `or self._sandbox.outside(...)`）：一审已标「不确定、可能存活」，本轮没动那处判定；
  为把总数压在 30 以内去掉。
- m11 的 setup.files 规范化（`scoring.py:217`）、M3 的 `is_forced_answer`（`run_toolsel.py:906`）、M4 的 find_files
  名字匹配（`run_toolsel.py:445`）、M1 的版本项（`compare.py:160`）：都有专门测试（test_setup_files_reject_noncanonical_paths、
  test_production_discard_rules、test_find_files_stub_matches_production_format、
  test_compare_version_keys_make_before_after_not_noise），名额所限未列；需要时可各补一个同形的单行变异。
- N11 与 V15 的「本机主机名」那根针：只在本机主机名 ≥ 4 字符时有断言（短名不当针）。

---

# 第 1 处（update_plan 先计划后动手）的单行变异清单 —— 只列不跑

文件：`benchmarks/context_economy/toolsel/scoring.py`（行号为本次改后）。测试从 `backend/` 跑：
`PYTHONUNBUFFERED=1 .venv/bin/python -m pytest tests/test_context_economy_toolsel.py -q`。每个变异前清 `__pycache__`。

| # | 位置 | 原文 → 变异 | 预期变红的测试节点 |
|---|---|---|---|
| M1 | scoring.py:330 | `if is_substantive(c, lk) and (plan_gen is None or c.get("gen", 0) < plan_gen):` → `... c.get("gen", 0) <= plan_gen):`（同一次生成并行也算先动手） | `tests/test_context_economy_toolsel.py::test_update_plan_task_parallel_in_same_generation_passes` |
| M2 | scoring.py:324 | `if task["kind"] != "meta" or "update_plan" not in (task["expect"].get("tools") or []):` → `if task["kind"] != "meta":`（规则对所有 meta 生效） | `::test_remember_and_complete_step_tasks_unaffected_by_plan_rule`、`::test_decided_waits_for_resend_after_rejection`（remember 任务 `not S.decided(meta, [run_math])`）、`::test_meta_kind`（`[memory_write, remember]` 的 `choice_ok is True`） |
| M3 | scoring.py:434 | `                or acted_before_plan(task, calls) is not None)` → `                )`（decided 不看这条规则） | `::test_update_plan_task_acting_in_an_earlier_generation_fails`（`S.decided(t, calls[:2]) is True`） |
| M4 | scoring.py:564 | `        if early is not None:` → `        if False:`（score 不看这条规则） | `::test_update_plan_task_acting_in_an_earlier_generation_fails`、`::test_meta_rival_only_up_to_decision_point` |

备选（若要第 5 个）：scoring.py:327 `plan_gen = calls[p].get("gen", 0) if p is not None else None` 不动、把 330 行的
`plan_gen is None or` 改成 `plan_gen is not None and`（还没计划时不算先动手 → decided 不再提前判负）→ 预期
`::test_update_plan_task_acting_in_an_earlier_generation_fails` 红（`S.decided(t, calls[:2])`）。
