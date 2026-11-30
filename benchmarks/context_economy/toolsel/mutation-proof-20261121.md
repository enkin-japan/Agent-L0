# 变异证明：第五轮修补（只读 shell 判定、三档豁免、compare 的种子判断、shell 桩的只读闸）

2026-11-21 晚，验证员串行执行，主会话点名变异。仪式：单行替换 → 清 `__pycache__`（`benchmarks/context_economy`、
`benchmarks/context_knee`、`backend/tests`）→ 跑 `backend/tests/test_context_economy_toolsel.py`（237 条，`-x`）→ 从副本恢复 → sha256 核对。

**结果：29 个变异全部被杀，0 存活，0 跳过。** 前后基线均 237 passed。三个文件恢复后 sha256 与开工前相同：
`scoring.py` `190ea78ee85ad672…`（与 v2 基线运行时记录的判分哈希 `190ea78e` 相同）、`compare.py` `58a1b8c6b1ad1c67…`、
`run_toolsel.py` `2c3b6d11bf096987…`。

## 变异 → 变红的测试

| 变异 | 变红的测试 |
|---|---|
| P1 白名单不查首词 | test_meta_rival_only_up_to_decision_point |
| P2 find 的危险谓词整体失效 | test_shell_readonly_table[find . -delete-False] |
| P3 不拦 -fprint | test_shell_readonly_table[find . -fprint out.txt-False] |
| P4 危险谓词只剩 -delete / -exec | test_shell_readonly_table[find . -execdir rm {} +-False] |
| P5 mdls 只拦 -p | test_shell_readonly_table[mdls -plist out.plist f-False] |
| P6 合写短选项只看第一个字母 | test_shell_readonly_table[file -bC -m x-False] |
| P7 输出重定向不要求 /dev/null | test_shell_readonly_table[cat a > b-False] |
| P8 放过括号 | test_shell_readonly_table[ls *(e:'rm x':)-False] |
| P9 放过输入重定向 | test_shell_readonly_table[cat < a-False] |
| P10 未加引号的 `$` 展开不查 | test_shell_readonly_table[echo ${x:-y}-False] |
| P11 双引号里的 `$` 展开不查 | test_shell_readonly_table[echo "${(e)x}"-False] |
| P12 `${…}` 内容不查 | 同上 |
| P13 只拦 `$(` | test_shell_readonly_table[ls $~x-False] |
| P14 放过后台 `&` | test_shell_readonly_table[ls &-False] |
| P15 放过注释 | test_shell_readonly_table[ls # rm x-False] |
| P16 meta 档与 all 档不分 | test_shell_probe_meta_tier_ls_is_lookup_cat_is_rival |
| P17 none 档失效 | test_v1_is_regenerated_byte_for_byte_and_ideal_answers_pass |
| P18 考 shell 的任务也豁免 | 同上 |
| P19 no_tool 缺省不再是 none | test_no_tool_default_none_and_explicit_all |
| P20 层级恒为 meta | test_shell_probe_meta_tier_ls_is_lookup_cat_is_rival |
| P21 plan-first 规则里只读 shell 算动手 | test_v1_is_regenerated_byte_for_byte_and_ideal_answers_pass |
| P22 shell_probe 取值不校验 | test_shell_probe_validation[expect0] |
| P23 考 shell 的任务可写 shell_probe | test_shell_probe_validation[expect2] |
| P24 read 层去掉 cat | test_v1_is_regenerated_byte_for_byte_and_ideal_answers_pass |
| P25 只查第一段 | test_shell_readonly_table[ls; rm x-False] |
| P26 解析失败的调用也算前置查找 | test_lookups_are_skipped_and_counted_before_scored_call |
| P27 compare 不认同种子 | test_compare_same_version_same_seeds_is_reproduction_not_noise |
| P28 compare 把未知种子当已知 | 同上 |
| P29 shell 桩对非只读命令也求值 | test_shell_stub_exit_semantics_and_missing_paths |

说明：P17 / P18 / P21 / P24 是被「v1 重新生成逐字节相同且规范解全过」这条大测试杀死的（规范解里含相应写法），不是各自的专项断言。

## 变异原文（主会话点名的清单）

```
# 第五轮变异清单（主会话点名）。每个变异 = 把「原文」整行（保持缩进）换成「变异」；原文在文件里必须恰好出现一次。
# 文件前缀：S = benchmarks/context_economy/toolsel/scoring.py，C = …/compare.py，R = …/run_toolsel.py

P1  S  原文: `    if not argv or argv[0] not in SHELL_READONLY_COMMANDS:`
       变异: `    if not argv:`
P2  S  原文: `    if cmd == "find" and any(a in _FIND_ACTIONS or a.startswith("-fprint") for a in rest):`
       变异: `    if cmd == "find_" and any(a in _FIND_ACTIONS or a.startswith("-fprint") for a in rest):`
P3  S  原文: `    if cmd == "find" and any(a in _FIND_ACTIONS or a.startswith("-fprint") for a in rest):`
       变异: `    if cmd == "find" and any(a in _FIND_ACTIONS for a in rest):`
P4  S  原文: `_FIND_ACTIONS = frozenset({"-delete", "-exec", "-execdir", "-ok", "-okdir", "-fls"})`
       变异: `_FIND_ACTIONS = frozenset({"-delete", "-exec"})`
P5  S  原文: `    if cmd == "mdls" and any(a == "-p" or a.startswith(("-plist", "--plist")) for a in rest):`
       变异: `    if cmd == "mdls" and any(a == "-p" for a in rest):`
P6  S  原文: `        if letters and a.startswith("-") and not a.startswith("--") and letters & set(a[1:]):`
       变异: `        if letters and a.startswith("-") and not a.startswith("--") and letters & set(a[1:2]):`
P7  S  原文: `            if s[i:j] != "/dev/null" or (j < n and s[j] not in " \t\n;|&"):`
       变异: `            if (j < n and s[j] not in " \t\n;|&"):`
P8  S  原文: `        if ch in "()<":`
       变异: `        if ch in "<":`
P9  S  原文: `        if ch in "()<":`
       变异: `        if ch in "()":`
P10 S  原文: `        if ch == "`" or (ch == "$" and bad_dollar(i, False)):`
       变异: `        if ch == "`":`
P11 S  原文: `                if c == "`" or (c == "$" and bad_dollar(j, True)):`
       变异: `                if c == "`":`
P12 S  原文: `            return k < 0 or not re.fullmatch(r"[A-Za-z0-9_]+", s[j + 2:k])`
       变异: `            return k < 0`
P13 S  原文: `        if nx in ("(", "[", "~") or (nx == "'" and not quoted):`
       变异: `        if nx in ("(",):`
P14 S  原文: `                return None                     # 后台`
       变异: `                i += 1; continue                # 后台`
P15 S  原文: `        if ch == "#" and word is None:`
       变异: `        if False and ch == "#" and word is None:`
P16 S  原文: `        return layer == "meta" or (layer == "read" and self.shell_probe == "all")`
       变异: `        return layer is not None`
P17 S  原文: `        if not self.shell or name != SHELL_TOOL:`
       变异: `        if name != SHELL_TOOL:`
P18 S  原文: `    if SHELL_TOOL in (exp.get("tools") or ()):`
       变异: `    if False:`
P19 S  原文: `    return "none" if task.get("kind") == "no_tool" else "all"`
       变异: `    return "all"`
P20 S  原文: `    return "meta" if all(g["argv"][0] in SHELL_META_COMMANDS for g in segs) else "read"`
       变异: `    return "meta"`
P21 S  原文: `        if is_substantive(c, lk) and (plan_gen is None or c.get("gen", 0) < plan_gen):`
       变异: `        if is_substantive(c) and (plan_gen is None or c.get("gen", 0) < plan_gen):`
P22 S  原文: `        if exp["shell_probe"] not in SHELL_PROBE_MODES:`
       变异: `        if False:`
P23 S  原文: `        if SHELL_TOOL in (exp.get("tools") or []):`
       变异: `        if False:`
P24 S  原文: `SHELL_READ_COMMANDS = frozenset({"cat", "head", "tail", "grep", "find", "mdfind"})`
       变异: `SHELL_READ_COMMANDS = frozenset({"head", "tail", "grep", "find", "mdfind"})`
P25 S  原文: `    if not segs or not all(segment_readonly(g) for g in segs):`
       变异: `    if not segs or not segment_readonly(segs[0]):`
P26 S  原文: `        if call.get("parse_error"):`   （在 class LookupSet 的 covers 里；若全文件不止一处，取 covers 里那一处并在报告里说明）
       变异: `        if False:`
P27 C  原文: `        elif sa == sb:`
       变异: `        elif False:`
P28 C  原文: `        if sa is None or sb is None:`
       变异: `        if False:`
P29 R  原文: `    if home is None or not S.shell_readonly(command):`
       变异: `    if home is None:`
```

# 第六轮（同日晚）：元工具跳过、沙箱三目录、回执记录

验证员串行执行，仪式同上；测试文件 254 条（整份全绿约 5 分钟）。**10 个变异全部被杀，0 存活，0 跳过。** 前后基线均 254 passed。
恢复后 sha256：`scoring.py` `56144f8ef20a70ae…`、`run_toolsel.py` `371dd73044e73644…`，与开工前相同。

| 变异 | 变红的测试 |
|---|---|
| Q1 目标元工具也被跳过（不减 expect.tools） | test_meta_rival_only_up_to_decision_point |
| Q2 forbid 里的元工具也被跳过 | test_remember_skipped_unless_forbidden_for_tool_kind |
| Q3 跳过集合恒为空 | 同上 |
| Q4 is_substantive 不看 skip_meta | 同上 |
| Q5 只跳 complete_step | 同上 |
| Q6 只跳 remember | test_v1_is_regenerated_byte_for_byte_and_ideal_answers_pass |
| Q7 task_lookups 不传 skip_meta | test_remember_skipped_unless_forbidden_for_tool_kind |
| Q8 回执不脱敏 | test_receipt_head_is_redacted |
| Q9 不建三目录 | test_sandbox_home_has_three_dirs_even_without_setup |
| Q10 回执不截断 | test_receipt_head_length_cap |

变异原文（主会话点名）：Q1–Q3 都改 `skipped_meta` 的返回行；Q4 改 `is_substantive` 里 `and name not in lk.skip_meta and not lk.covers(call))`；
Q5 / Q6 改 `SKIPPABLE_META`；Q7 改 `task_lookups` 的返回行；Q8 把 `text = R.text(text)` 换成 `text = text`；Q9 把 `for d in HOME_DIRS:` 换成
`for d in ():`；Q10 把 `RECEIPT_HEAD_CHARS = 200` 换成 `100000`。
