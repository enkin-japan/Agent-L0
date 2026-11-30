# 变异证明 · 第七轮评测修补（2026-11-22）

对象：免费元工具生成（步数规则）、任务级固定回执及其校验、步数规则的可比性、分析脚本的两处核对、任务集 v4 的钉值。
执行：验证员串行，一次一个变异；每个变异注入后清 `benchmarks/context_economy`、`benchmarks/context_knee`、`backend/tests`
下的 `__pycache__`，跑整份 `backend/tests/test_context_economy_toolsel.py`（`-x`），再从副本还原并核对 sha256。
T1 的原始写法在文件里出现两次（回执本身与 why 说明各一次），验证员按规则记未注入；主会话改用只在回执里出现的
写法补跑了这一个（只跑 v4 相关用例，不提前停）。

结果：29 个变异，29 个变红，0 个存活。全部还原后整份测试 `288 passed`。
还原后的 sha256 前 16 位：scoring.py `943322f5f0000bae`、run_toolsel.py `d3befc7174dab096`、compare.py `f569c2dedaae35e0`、
analyze_baseline.py `386bc87a3e4bc224`、tasks/v4.jsonl `97a0fd53f644e806`。

| 变异 | 首个变红的用例 |
|---|---|
| S1 零调用的生成当免费 | test_free_generation_truth_table |
| S2 目标是元工具时该生成免费 | test_free_generation_truth_table |
| S3 无视任务点名 | test_free_generation_truth_table |
| S4 all → any | test_free_generation_truth_table |
| S5 不查解析失败 | test_free_generation_truth_table |
| S6 上限 `<` → `<=` | test_free_generation_flags_cap_and_grouping |
| S7 取消上限 | test_free_generation_flags_cap_and_grouping |
| S8 常量 3 → 2 | test_free_generation_truth_table |
| S9 允许给目标工具设回执 | test_task_receipts_validation_rejects[bad8-目标工具] |
| S10 允许给 forbid 工具设回执 | test_task_receipts_validation_rejects[bad9-forbid工具] |
| S11 长度上限 +1 | test_task_receipts_validation_rejects[bad7-超2000字符] |
| S12 接受空对象 | test_task_receipts_validation_rejects[bad2-非空对象] |
| S13 校验未接入 | test_task_receipts_validation_rejects[bad0-非空对象] |
| S14 允许与 stubs 同名 | test_task_receipts_validation_rejects[bad11-与stubs同名] |
| S15 允许给元工具设回执 | test_task_receipts_validation_rejects[bad10-元工具] |
| R1 停机退回旧规则 | test_fake_negative_cases_hit_production_precheck |
| R2 有 receipts 时 stubs 失效 | test_task_stubs_and_receipts_both_apply_in_one_task |
| R3 receipts 被忽略 | test_task_receipts_replace_execution_but_not_precheck |
| R4 receipts 工具名不核对 | test_task_receipts_key_must_be_registered_stub_tool |
| R5 行上 free_gens 恒 0 | test_fake_negative_cases_hit_production_precheck |
| R6 meta 不记步数规则 | test_fake_run_free_meta_generations_extend_the_budget |
| R7 桩版本没升 | test_rag_stubs_return_production_empty_sentences |
| C1 缺键无缺省值 | test_compare_noise_numbers |
| C2 缺省值写成 3 | test_compare_refuses_different_step_rule |
| C3 True 对 1 可比 | test_compare_step_rule_requires_real_int |
| C4 步数规则不参与可比性 | test_compare_refuses_different_step_rule |
| A1 免费生成重算核对失效 | test_analyze_check_pass_flags_tampered_free_gens |
| A2 规则 C 不要求免费生成 | test_analyze_attrib_rule_c_free_meta_generations[False] |
| T1 v4.jsonl 改一个字符（主会话补跑） | test_v4_sha256_pinned_and_older_pins_unchanged，另 2 条 v4 用例 |

## 变异原文

## scoring.py

- **S1**（零调用的生成被当成免费；4 空格缩进，两行块）
  旧：
  ```
      if not calls:
          return False
      exp = task.get("expect") or {}
      free = (SKIP_FOR_FIRST | skipped_meta(task)) - set(exp.get("tools") or ()) - set(exp.get("forbid") or ())
  ```
  新：
  ```
      if not calls:
          return True
      exp = task.get("expect") or {}
      free = (SKIP_FOR_FIRST | skipped_meta(task)) - set(exp.get("tools") or ()) - set(exp.get("forbid") or ())
  ```
- **S2**（目标是元工具的任务里该元工具的生成变免费）
  旧：`    free = (SKIP_FOR_FIRST | skipped_meta(task)) - set(exp.get("tools") or ()) - set(exp.get("forbid") or ())`
  新：`    free = (SKIP_FOR_FIRST | skipped_meta(task)) - set(exp.get("forbid") or ())`
- **S3**（无视任务点名：complete_step / remember 一律免费）
  旧：同 S2 的旧行
  新：`    free = (SKIP_FOR_FIRST | SKIPPABLE_META)`
- **S4**（混着实质调用的生成也免费）
  旧：`    return all(not c.get("parse_error") and c.get("name") in free for c in calls)`
  新：`    return any(not c.get("parse_error") and c.get("name") in free for c in calls)`
- **S5**（解析失败的调用不再使生成计费）
  旧：同 S4 的旧行
  新：`    return all(c.get("name") in free for c in calls)`
- **S6**（免费上限多放一次）
  旧：`        free = used < FREE_META_GENS and is_free_generation(task, by_gen.get(g, []))`
  新：`        free = used <= FREE_META_GENS and is_free_generation(task, by_gen.get(g, []))`
- **S7**（免费上限取消）
  旧：同 S6 的旧行
  新：`        free = is_free_generation(task, by_gen.get(g, []))`
- **S8**（常量改 2）
  旧：`FREE_META_GENS = 3`
  新：`FREE_META_GENS = 2`
- **S9**（允许给目标工具设固定回执）
  旧：`        if k in wanted:`
  新：`        if False:`
- **S10**（允许给 forbid 工具设固定回执）
  旧：`        if k in forbid:`
  新：`        if False:`
- **S11**（长度上限放宽 1）
  旧：`        elif len(v) > RECEIPT_MAX_CHARS:`
  新：`        elif len(v) > RECEIPT_MAX_CHARS + 1:`
- **S12**（空对象被接受）
  旧：`    if not isinstance(rc, dict) or not rc:`
  新：`    if not isinstance(rc, dict):`
- **S13**（回执校验没接进任务校验）
  旧：`    p.extend(_receipts_problems(t, exp))`
  新：`    pass`
- **S14**（允许与 stubs 同名）
  旧：`        if k in stubs:`
  新：`        if False:`
- **S15**（允许给元工具设回执）
  旧：`        if k in META_TOOLS:`
  新：`        if False:`

注意 S9 / S10 / S14 / S15 的旧行可能在文件别处也有同样文本；若不唯一，改用 `_receipts_problems` 函数体内的那一处（函数起止行以
`def _receipts_problems` 到下一个顶层 `def` 为界），并在结果里注明用了函数内定位。

## run_toolsel.py

- **R1**（停机退回旧规则）
  旧：`        if gi + 1 - sum(flags) >= int(self.task.get("max_steps") or S.DEFAULT_MAX_STEPS):`
  新：`        if gi + 1 >= int(self.task.get("max_steps") or S.DEFAULT_MAX_STEPS):`
- **R2**（有 receipts 时 stubs 失效）
  旧：`    overrides.update(receipts or {})`
  新：`    overrides = dict(receipts or {}) or overrides`
- **R3**（receipts 被忽略）
  旧：`    overrides.update(receipts or {})`
  新：`    pass`
- **R4**（receipts 的工具名不核对）
  旧：`        for field in ("stubs", "receipts"):`
  新：`        for field in ("stubs",):`
- **R5**（行上的 free_gens 恒为 0）
  旧：`                "discarded_calls": rec.discarded_calls, "free_gens": rec.free_gens,`
  新：`                "discarded_calls": rec.discarded_calls, "free_gens": 0,`
- **R6**（meta 不记步数规则）
  旧：`        "free_meta_gens": S.FREE_META_GENS, "network_attempts": None,`
  新：`        "network_attempts": None,`
- **R7**（桩版本没升）
  旧：`STUB_IMPL = "toolsel-fixed-v8"`
  新：`STUB_IMPL = "toolsel-fixed-v7"`

## compare.py

- **C1**（缺键不再有缺省值）
  旧：`        return DEFAULTED_KEYS.get(key, _MISSING)`
  新：`        return _MISSING`
- **C2**（缺省值写成新规则：旧批对新批变可比）
  旧：`DEFAULTED_KEYS = {"free_meta_gens": 0}`
  新：`DEFAULTED_KEYS = {"free_meta_gens": 3}`
- **C3**（True 对 1 可比）
  旧：`        elif a != b or (k in DEFAULTED_KEYS and not (type(a) is int and type(b) is int)):`
  新：`        elif a != b:`
- **C4**（步数规则不参与可比性）
  旧：`    out = field_differences(ma, mb, COMPARABLE_KEYS + tuple(DEFAULTED_KEYS))`
  新：`    out = field_differences(ma, mb, COMPARABLE_KEYS)`

## analyze_baseline.py

- **A1**（免费生成重算核对失效）
  旧：`            if (r.get("free_gens") != sum(flags) or [bool(g.get("free")) for g in gens] != flags`
  新：`            if (False or [bool(g.get("free")) for g in gens] != flags`
- **A2**（规则 C 不要求有免费生成）
  旧：`        c_flag = (x2.get("stopped") == "max_steps" and int(x3.get("free_gens") or 0) > 0 and len(c3) >= len(c2)`
  新：`        c_flag = (x2.get("stopped") == "max_steps" and len(c3) >= len(c2)`

## tasks/v4.jsonl

- **T1**（任务文件被改一个字符，钉值应拦住）
  旧：`count = 25`
  新：`count = 26`
