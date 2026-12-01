"""两个 run_toolsel 产物目录按 target 对比。

  backend/.venv/bin/python benchmarks/context_economy/toolsel/compare.py <A 目录> <B 目录> \\
      [--out compare.md] [--allow-incomplete] [--force]

- 完整性：任何一边 meta.status != complete、runs.jsonl 行数 ≠ expected_rows、或含驱动异常 / 超时行，
  就拒绝出表（退出码 2）并说明原因；显式 --allow-incomplete 才放行，输出顶部带醒目警告。
- 两边都从 runs.jsonl 重新聚合（scoring.aggregate，与 summary.csv 同一实现）。驱动异常行不进判分分母，
  单列「驱动异常」。「前置查找 A/B」= 两边各自的 lookups_before 之和（与 summary 同口径，含驱动异常行；
  没有该字段的旧产物按 0 计）。
- 可比性（任何对比的前提）：模型与 revision、后端、采样覆盖与生成参数、reps、任务 id 集合、任务文件 sha256、
  桩实现版本、驱动代码汇总哈希（判分 / 驱动 / 桩 / 复用部件，meta.code_hashes）全部相同。任一项不同或 meta 缺
  该字段（旧产物）就拒绝（退出码 2），指名哪一项；显式 --force 才放行，输出顶部带醒目警告、列出全部不同项，
  且不出噪声段。步数规则（meta.free_meta_gens，第七轮：每条运行最多几次只含元工具的生成不占 max_steps）同样须相同；
  它在第七轮之前不存在，缺该键按旧规则记 0（不当「缺字段」：旧批之间照旧可比，新旧之间按取值不同拒绝）。
- 同一版本 = 可比 ∧ 文本汇总哈希（meta.text_hashes.aggregate）、固定前缀 sha256、agent 配置指纹都相同。这时再看
  逐运行种子（runs.jsonl 每行的 seed；旧行缺字段时按 meta.seed × 1000 + rep 推）：按 (task_id, rep) 对齐后种子全同
  = 「同种子复现」段，只报逐行一致 / 不一致的行数，不给噪声结论（同种子两遍的差异不是抽样噪声）；种子全不同才出
  「噪声幅度」段；部分相同（「种子部分相同」）或无法确认（含 sampling_seed_sent 为假的行）时只报行数、不给噪声结论。可比但不同版本 = 前后对照，按件名列出两边文本不同
  的件。git_head / git_diff_sha256 不同只点名。
- rep 间差异（每次都出）：每一批按 target 给出各 rep 上的通过数与极差（最大 − 最小），以及按 rep 的总体通过数——
  这是同一版本里换种子时的抽样差异尺度。前后对照时并列两批，并把 |Δpass|（折成每个 rep 平均差几条）不超过两批
  该 target rep 极差较大者的行标成「在 rep 差异以内」；reps ≤ 1 时没有这一尺度，不出判读列。
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

HERE = Path(__file__).resolve().parent


def _load_sibling(name: str):
    key = f"toolsel_{name}"
    mod = sys.modules.get(key)
    if mod is None:
        spec = importlib.util.spec_from_file_location(key, HERE / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    return mod


S = _load_sibling("scoring")
EXIT_REFUSED = 2


def load(run_dir: Path) -> Dict[str, Any]:
    """读一个产物目录。runs.jsonl 里解析不了的行（如 SIGKILL 时写了一半的末行）不抛异常，记进 bad_lines，
    由完整性闸拒绝；meta.json 解析不了同样按「没有 meta」处理。"""
    run_dir = Path(run_dir)
    runs = run_dir / "runs.jsonl"
    if not runs.is_file():
        raise SystemExit(f"❌ 没有 {runs}")
    rows, bad = [], []
    for no, ln in enumerate(runs.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        if not ln.strip():
            continue
        try:
            r = json.loads(ln)
        except json.JSONDecodeError:
            bad.append(no)
            continue
        if isinstance(r, dict):
            rows.append(r)
        else:
            bad.append(no)
    meta_p = run_dir / "meta.json"
    meta: Dict[str, Any] = {}
    meta_bad = False
    if meta_p.is_file():
        try:
            meta = json.loads(meta_p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            meta_bad = True
        if not isinstance(meta, dict):
            meta, meta_bad = {}, True
    return {"dir": run_dir, "rows": rows, "bad_lines": bad, "meta_bad": meta_bad, "meta": meta,
            "agg": S.aggregate(rows, key="target")}


def integrity_problems(X: Dict[str, Any]) -> List[str]:
    m, rows = X["meta"], X["rows"]
    out = []
    if X.get("bad_lines"):
        out.append(f"runs.jsonl 有解析不了的行（产物不完整，如写了一半的末行）：第 {X['bad_lines']} 行")
    if X.get("meta_bad"):
        out.append("meta.json 解析不了")
    elif not m:
        out.append("没有 meta.json")
    if m.get("status") != "complete":
        out.append(f"status = {m.get('status')!r}" + (f"（{m['status_reason']}）" if m.get("status_reason") else ""))
    if m.get("expected_rows") is not None and len(rows) != m["expected_rows"]:
        out.append(f"runs.jsonl {len(rows)} 行 ≠ 应有 {m['expected_rows']} 行")
    errs = sum(1 for r in rows if S.is_error_row(r))
    if errs:
        out.append(f"含 {errs} 行驱动异常 / 超时")
    return out


def _agg_hash(m: Dict[str, Any], key: str) -> Optional[str]:
    return (m.get(key) or {}).get("aggregate")


_MISSING = object()


def _field(m: Dict[str, Any], key: str) -> Any:
    """meta 的一项（_MISSING = 键不存在；None 是合法取值，如 revision）。task_ids 按集合比；*_hashes 取 aggregate。"""
    if key in ("text_hashes", "code_hashes"):
        d = m.get(key)
        return d["aggregate"] if isinstance(d, dict) and "aggregate" in d else _MISSING
    if key not in m:
        return DEFAULTED_KEYS.get(key, _MISSING)
    v = m[key]
    return sorted(v) if key == "task_ids" and isinstance(v, list) else v


#: 可比性：任一项不同（或缺）就拒绝对比
COMPARABLE_KEYS = ("model", "revision", "backend", "sampling", "gen_kwargs", "reps", "task_ids",
                   "tasks_sha256", "stub_impl", "code_hashes")
#: 可比性里缺键时有确定缺省值的项（键在某一轮才加进 meta；缺 = 那一轮之前的规则）：free_meta_gens 缺 = 0 次免费生成
DEFAULTED_KEYS = {"free_meta_gens": 0}
#: 同一版本另需相同的项（可比时它们不同 = 前后对照）
VERSION_KEYS = ("text_hashes", "prefix_sha256", "agent_cfg_fingerprint")
#: 不同时只点名的项
NOTE_KEYS = ("git_head", "git_diff_sha256")


def _short_val(v: Any) -> str:
    s = json.dumps(v, ensure_ascii=False, sort_keys=True, default=str)
    return s if len(s) <= 80 else s[:77] + "…"


def field_differences(ma: Dict[str, Any], mb: Dict[str, Any], keys) -> List[str]:
    """逐项比较，返回人读的不同项（含「缺该字段」）。task_ids 另列只在一边的 id。"""
    out = []
    for k in keys:
        a, b = _field(ma, k), _field(mb, k)
        if a is _MISSING or b is _MISSING:
            side = "、".join(t for t, v in (("A", a), ("B", b)) if v is _MISSING)
            out.append(f"{k}（{side} 的 meta 缺该字段：旧产物，无法确认可比）")
        elif a != b or (k in DEFAULTED_KEYS and not (type(a) is int and type(b) is int)):
            # DEFAULTED_KEYS（步数规则）只认真正的 int：True == 1 在 Python 里成立，但 bool 不是合法的规则取值
            if k == "task_ids":
                oa, ob = sorted(set(a) - set(b)), sorted(set(b) - set(a))
                out.append(f"task_ids（A {len(a)} 条 / B {len(b)} 条；只在 A：{_short_val(oa)}；"
                           f"只在 B：{_short_val(ob)}）")
            elif k == "code_hashes":
                out.append(f"code_hashes（驱动 / 桩 / 判分代码不同：{', '.join(code_diff(ma, mb)) or '汇总哈希不同'}）")
            else:
                out.append(f"{k}（A {_short_val(a)} / B {_short_val(b)}）")
    return out


def comparability_problems(ma: Dict[str, Any], mb: Dict[str, Any]) -> List[str]:
    """两边不可比的理由（空 = 可比）：COMPARABLE_KEYS 与 VERSION_KEYS 里缺字段的、COMPARABLE_KEYS 与 DEFAULTED_KEYS
    里不同的（DEFAULTED_KEYS 缺键按缺省值比）。"""
    out = field_differences(ma, mb, COMPARABLE_KEYS + tuple(DEFAULTED_KEYS))
    out += [d for d in field_differences(ma, mb, VERSION_KEYS) if "缺该字段" in d]
    return out


def same_version(ma: Dict[str, Any], mb: Dict[str, Any]) -> bool:
    """可比 ∧ 文本汇总哈希、固定前缀 sha256、agent 配置指纹都相同。"""
    return not comparability_problems(ma, mb) and not field_differences(ma, mb, VERSION_KEYS)


def _flatten(th: Dict[str, Any]) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for n, d in (th.get("tools") or {}).items():
        for k, v in d.items():
            out[f"tool:{n}:{k}"] = v
    out["system_prompt"] = th.get("system_prompt")
    for n, v in (th.get("skills") or {}).items():
        out[f"skill:{n}"] = v
    for n, v in (th.get("dialect") or {}).items():
        out[f"dialect:{n}"] = v
    out["precheck_full_mode_hint"] = th.get("precheck_full_mode_hint")
    return out


def text_diff(ma: Dict[str, Any], mb: Dict[str, Any]) -> Tuple[List[str], List[str], List[str]]:
    """(两边都有但不同, 只在 A, 只在 B)，按件名排序。"""
    fa, fb = _flatten(ma.get("text_hashes") or {}), _flatten(mb.get("text_hashes") or {})
    changed = sorted(k for k in set(fa) & set(fb) if fa[k] != fb[k])
    return changed, sorted(set(fa) - set(fb)), sorted(set(fb) - set(fa))


def code_diff(ma: Dict[str, Any], mb: Dict[str, Any]) -> List[str]:
    a = (ma.get("code_hashes") or {}).get("files") or {}
    b = (mb.get("code_hashes") or {}).get("files") or {}
    return sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))


def _rate(a: Dict[str, Any], key: str) -> Optional[float]:
    return a.get(f"{key}_rate")


def _d(b: Optional[float], a: Optional[float]) -> Optional[float]:
    return None if a is None or b is None else round(b - a, 4)


def _fmt_rate(k: int, n: int, r: Optional[float]) -> str:
    return "—" if not n or r is None else f"{k}/{n} ({r * 100:.0f}%)"


def _fmt_d(x: Optional[float]) -> str:
    return "—" if x is None else f"{x * 100:+.0f}"


def noise_stats(ga: Dict[str, Any], gb: Dict[str, Any], targets: List[str]) -> Dict[str, Any]:
    """同版本两次运行的噪声：各 target |Δpass| 平均 / 最大，总体 Δpass，总体通过率之差的标准误
    （独立二项近似：√2 × √(p(1−p)/n)；同一任务的多次重复不独立，这是下界，以实测为准）。"""
    deltas = [abs(d) for t in targets
              if (d := _d(_rate(gb[t], "pass"), _rate(ga[t], "pass"))) is not None]
    oa, ob = ga["__overall__"], gb["__overall__"]
    n = min(oa["n"], ob["n"])
    p = ((oa["pass"] + ob["pass"]) / (oa["n"] + ob["n"])) if (oa["n"] + ob["n"]) else 0.0
    se_diff = math.sqrt(2 * p * (1 - p) / n) if n else float("nan")
    return {"mean_abs": (sum(deltas) / len(deltas)) if deltas else 0.0,
            "max_abs": max(deltas) if deltas else 0.0, "n_targets": len(deltas),
            "overall_delta": _d(ob["pass_rate"], oa["pass_rate"]), "pooled_pass": p,
            "se_diff": se_diff, "n": n}


def _seed_of(row: Dict[str, Any], meta: Dict[str, Any]) -> Optional[int]:
    """一行的逐运行种子：行上的 seed（驱动写 seed×1000+rep）；旧行缺字段时按 meta.seed × 1000 + rep 推；都没有为 None。
    行上 sampling_seed_sent 为假（种子没进请求，如 fake 后端）= 种子未发送、无法确认，也为 None。"""
    if row.get("sampling_seed_sent") is False:
        return None
    v = row.get("seed")
    if isinstance(v, int) and not isinstance(v, bool):
        return v
    ms, rep = meta.get("seed"), row.get("rep")
    if isinstance(ms, int) and not isinstance(ms, bool) and isinstance(rep, int) and not isinstance(rep, bool):
        return ms * 1000 + rep
    return None


def _key(r: Dict[str, Any]) -> Tuple[Any, Any]:
    return (r.get("task_id"), r.get("rep"))


#: 逐行一致的判据：结论三元组（与 ANALYSIS 的口径相同）
ROW_FIELDS = ("pass", "choice_ok", "first_call")


def seed_relation(A: Dict[str, Any], B: Dict[str, Any]) -> Dict[str, Any]:
    """两批按 (task_id, rep) 对齐后的种子关系与逐行一致性。status：same（每对种子都已知且相同）/ differ（都已知且
    都不同）/ mixed（已知但有同有异）/ unknown（有一对以上无法确认）/ none（没有可对齐的行）。"""
    rb = {_key(r): r for r in B["rows"] if not S.is_error_row(r)}
    same = differ = unknown = agree = 0
    pairs = 0
    for ra in A["rows"]:
        if S.is_error_row(ra) or _key(ra) not in rb:
            continue
        pairs += 1
        rbb = rb[_key(ra)]
        sa, sb = _seed_of(ra, A["meta"]), _seed_of(rbb, B["meta"])
        if sa is None or sb is None:
            unknown += 1
        elif sa == sb:
            same += 1
        else:
            differ += 1
        agree += all(ra.get(f) == rbb.get(f) for f in ROW_FIELDS)
    status = ("none" if not pairs else "unknown" if unknown else "same" if same == pairs
              else "differ" if differ == pairs else "mixed")
    return {"status": status, "pairs": pairs, "same": same, "differ": differ, "unknown": unknown,
            "agree": agree, "disagree": pairs - agree}


def rep_spread(X: Dict[str, Any]) -> Dict[str, Any]:
    """一批之内的 rep 间差异：{reps: [rep…], by_target: {target: {rep: 通过数}}, range: {target: 极差},
    tasks: {target: 每个 rep 的任务数}, overall: {rep: 通过数}}。驱动异常行不计（完整性闸本来就拒它们）。"""
    rows = [r for r in X["rows"] if not S.is_error_row(r)]
    reps = sorted({r.get("rep") for r in rows if isinstance(r.get("rep"), int)})
    by_t: Dict[str, Dict[int, int]] = {}
    tasks: Dict[str, set] = {}
    for r in rows:
        t, rep = str(r.get("target")), r.get("rep")
        if rep not in reps:
            continue
        by_t.setdefault(t, {k: 0 for k in reps})
        tasks.setdefault(t, set()).add(r.get("task_id"))
        by_t[t][rep] += 1 if r.get("pass") is True else 0
    overall = {k: sum(v[k] for v in by_t.values()) for k in reps}
    return {"reps": reps, "by_target": by_t,
            "range": {t: (max(v.values()) - min(v.values())) if v else 0 for t, v in by_t.items()},
            "tasks": {t: len(v) for t, v in tasks.items()}, "overall": overall}


def within_rep_spread(ga: Dict[str, Any], gb: Dict[str, Any], sa: Dict[str, Any], sb: Dict[str, Any],
                      target: str, reps: int) -> Tuple[Optional[float], Optional[int], Optional[bool]]:
    """(|Δpass| 折成每个 rep 平均差几条, 两批该 target rep 极差的较大者, 是否在 rep 差异以内)。"""
    if target not in ga or target not in gb or not reps:
        return None, None, None
    d = abs(gb[target]["pass"] - ga[target]["pass"]) / reps
    spread = max(sa["range"].get(target, 0), sb["range"].get(target, 0))
    return d, spread, d <= spread + 1e-9


def _per_rep(sp: Dict[str, Any], t: str) -> str:
    v = sp["by_target"].get(t)
    return "/".join(str(v[k]) for k in sp["reps"]) if v else "—"


def compare(A: Dict[str, Any], B: Dict[str, Any], allow_incomplete: bool = False,
            force: bool = False) -> Tuple[int, str]:
    pa, pb = integrity_problems(A), integrity_problems(B)
    head: List[str] = []
    if pa or pb:
        why = [f"A：{'；'.join(pa)}" for _ in [0] if pa] + [f"B：{'；'.join(pb)}" for _ in [0] if pb]
        if not allow_incomplete:
            return EXIT_REFUSED, ("❌ 拒绝对比：至少一边不是完整、无驱动异常的批次。\n" + "\n".join(why)
                                  + "\n（确需查看用 --allow-incomplete，结果不能作结论。）")
        head = ["> ⚠️⚠️ **不完整的批次参与了对比（--allow-incomplete）——下表不能作为结论** ⚠️⚠️",
                *[f"> {w}" for w in why], ""]
    ma, mb = A["meta"], B["meta"]
    cp = comparability_problems(ma, mb)
    if cp:
        if not force:
            return EXIT_REFUSED, ("❌ 拒绝对比：两边不可比（任何对比都要求这些项相同）。不同项：\n"
                                  + "\n".join(f"- {x}" for x in cp)
                                  + "\n（明知故犯用 --force，结果不能作结论。）")
        head += ["> ⚠️⚠️ **两边不可比（--force）——下表不能作为结论，也不出噪声段** ⚠️⚠️",
                 *[f"> - {x}" for x in cp], ""]
    ga, gb = A["agg"], B["agg"]
    common = sorted((set(ga) & set(gb)) - {"__overall__"})
    only_a = sorted(set(ga) - set(gb) - {"__overall__"})
    only_b = sorted(set(gb) - set(ga) - {"__overall__"})
    same = not cp and same_version(ma, mb)
    sr = seed_relation(A, B)
    if same:
        mode = {"same": "同一版本：同种子复现（不是噪声测量）", "differ": "同一版本：噪声测量",
                "mixed": "同一版本：种子部分相同，不出噪声结论"}.get(sr["status"], "同一版本：种子无法确认，不出噪声结论")
    else:
        mode = "不可比（--force）：Δ = B − A，不能作结论" if cp else "不同版本：前后对照，Δ = B − A"
    lines = head + [f"# 对比：A = {A['dir'].name}  ·  B = {B['dir'].name}（{mode}）", ""]
    for tag, m in (("A", ma), ("B", mb)):
        lines.append(f"- {tag}: {m.get('model')}（{m.get('dialect')}，{m.get('backend')}），reps {m.get('reps')}，"
                     f"文本 `{str(_agg_hash(m, 'text_hashes') or '')[:12]}`，代码 "
                     f"`{str(_agg_hash(m, 'code_hashes') or '')[:12]}`，任务 `{str(m.get('tasks_sha256') or '')[:12]}`，"
                     f"前缀 {m.get('prefix_tokens')} tok")
    if ma.get("prefix_tokens") is not None and mb.get("prefix_tokens") is not None:
        lines.append(f"- 固定前缀 token：{ma['prefix_tokens']} → {mb['prefix_tokens']}"
                     f"（{mb['prefix_tokens'] - ma['prefix_tokens']:+d}）")
    for d in field_differences(ma, mb, NOTE_KEYS):
        lines.append(f"- 注意：{d}（代码状态不同；只点名，不拒）")
    for tag, m in (("A", ma), ("B", mb)):
        if m.get("git_dirty") is True:
            lines.append(f"- ⚠️ {tag} 跑时工作树有未提交改动（git_dirty）：版本以各项哈希为准，git_head 不足以复现")
    if ma.get("seed") != mb.get("seed"):
        lines.append(f"- 注意：seed 不同（A {ma.get('seed')!r} / B {mb.get('seed')!r}）")
    if not same:
        vd = field_differences(ma, mb, VERSION_KEYS)
        if vd:
            lines.append(f"- 版本项不同：{'；'.join(vd)}")
        changed, oa_, ob_ = text_diff(ma, mb)
        lines.append(f"- 文本不同的件（{len(changed)}）：{', '.join(changed) or '—'}")
        if oa_ or ob_:
            lines.append(f"- 只在 A 的件：{', '.join(oa_) or '—'}；只在 B 的件：{', '.join(ob_) or '—'}")
        cd = code_diff(ma, mb)
        if cd:
            lines.append(f"- ⚠️ 驱动 / 桩代码不同：{', '.join(cd)}（测量工具本身变了，差异不全是文本造成的）")
    lines += ["", "| target | A pass | B pass | Δpass | Δ首发即过 | Δchoice | Δargs 首发 | Δargs 恢复 | "
              "A 选了对手 | B 选了对手 | layer2 跳过 A/B | 前置查找 A/B | 驱动异常 A/B |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for t in common + ["__overall__"]:
        a, b = ga[t], gb[t]
        name = "**overall**" if t == "__overall__" else f"`{t}`"
        lines.append(
            f"| {name} | {_fmt_rate(a['pass'], a['n'], a['pass_rate'])} | "
            f"{_fmt_rate(b['pass'], b['n'], b['pass_rate'])} | "
            f"{_fmt_d(_d(_rate(b, 'pass'), _rate(a, 'pass')))} | "
            f"{_fmt_d(_d(_rate(b, 'first_pass'), _rate(a, 'first_pass')))} | "
            f"{_fmt_d(_d(_rate(b, 'choice'), _rate(a, 'choice')))} | "
            f"{_fmt_d(_d(_rate(b, 'args_first'), _rate(a, 'args_first')))} | "
            f"{_fmt_d(_d(_rate(b, 'args_recovered'), _rate(a, 'args_recovered')))} | "
            f"{_fmt_rate(a['rival'], a['rival_n'], a['rival_rate'])} | "
            f"{_fmt_rate(b['rival'], b['rival_n'], b['rival_rate'])} | "
            f"{a['layer2_skipped']}/{b['layer2_skipped']} | {a['lookups_before']}/{b['lookups_before']} | "
            f"{a['errors']}/{b['errors']} |")
    if only_a or only_b:
        lines += ["", f"- 只在 A：{', '.join(only_a) or '—'}；只在 B：{', '.join(only_b) or '—'}"]
    sa, sb = rep_spread(A), rep_spread(B)
    reps = int(ma.get("reps") or len(sa["reps"]) or 0)
    multi = len(sa["reps"]) > 1 and len(sb["reps"]) > 1
    judge = not same and not cp and multi                 # reps ≤ 1 没有 rep 间差异，不作判读
    lines += ["", "## rep 间差异（每批之内、各 rep 的通过数）", "",
              "同一版本里换种子（rep）时的抽样差异尺度：每个 target 在各 rep 上的通过数（r0/r1/…）与极差（最大 − 最小）。"
              + (" 前后对照时：|Δpass| 折成每个 rep 平均差几条（|B pass − A pass| / reps），不超过两批该 target 极差的"
                 "较大者 = 「在 rep 差异以内」。" if judge else ""), ""]
    if not multi:
        lines.append("- reps ≤ 1：没有 rep 间差异可言（极差恒 0），下表只作对照，不出判读列")
    head_cols = "| target | A 各 rep pass | A 极差 | B 各 rep pass | B 极差 |" + (" 每 rep \\|Δpass\\| | 判读 |" if judge else "")
    lines += [head_cols, "|" + "---|" * (7 if judge else 5)]
    for t in common:
        row = (f"| `{t}` | {_per_rep(sa, t)} | {sa['range'].get(t, 0)} | {_per_rep(sb, t)} | "
               f"{sb['range'].get(t, 0)} |")
        if judge:
            d, spread, ok = within_rep_spread(ga, gb, sa, sb, t, reps)
            row += (f" {d:.2f} | {'在 rep 差异以内' if ok else '超出 rep 差异'} |" if d is not None else " — | — |")
        lines.append(row)
    ov = ("| **按 rep 总体** | " + "/".join(str(sa["overall"][k]) for k in sa["reps"]) + " | "
          + str((max(sa["overall"].values()) - min(sa["overall"].values())) if sa["overall"] else 0) + " | "
          + "/".join(str(sb["overall"][k]) for k in sb["reps"]) + " | "
          + str((max(sb["overall"].values()) - min(sb["overall"].values())) if sb["overall"] else 0) + " |")
    lines.append(ov + (" — | — |" if judge else ""))
    if judge:
        n_in = sum(1 for t in common if within_rep_spread(ga, gb, sa, sb, t, reps)[2])
        lines += ["", f"- {n_in} / {len(common)} 个 target 的变化在 rep 差异以内；其余的才可能是真变化"
                      "（rep 少时极差本身也不稳，单条任务的结论仍要看逐行）"]
    if same and sr["status"] == "same":
        lines += ["", "## 同种子复现（同一版本、逐运行种子相同）", "",
                  f"- 按 (task_id, rep) 对齐 {sr['pairs']} 行：结论（{' / '.join(ROW_FIELDS)}）逐行一致 {sr['agree']} 行，"
                  f"不一致 {sr['disagree']} 行",
                  "- 两批每一行用的是同一个种子：这里量的是「同种子能否复现」，**不能当噪声幅度**；抽样噪声的尺度看上面的"
                  "「rep 间差异」"]
    elif same and sr["status"] == "mixed":
        lines += ["", "## 种子部分相同（同一版本）", "",
                  f"- 对齐 {sr['pairs']} 行：种子相同 {sr['same']}、不同 {sr['differ']}；"
                  f"结论逐行一致 {sr['agree']} 行，不一致 {sr['disagree']} 行",
                  "- 两批不是独立重抽，不出噪声结论；抽样噪声的尺度看上面的「rep 间差异」"]
    elif same and sr["status"] != "differ":
        lines += ["", "## 种子无法确认（同一版本）", "",
                  f"- 对齐 {sr['pairs']} 行：种子相同 {sr['same']}、不同 {sr['differ']}、无法确认 {sr['unknown']}；"
                  f"结论逐行一致 {sr['agree']} 行，不一致 {sr['disagree']} 行",
                  "- 有的行种子未知（行上没有 seed、meta 也没有，或 sampling_seed_sent 为假 = 种子没进请求）：无法确认两批"
                  "是不是独立重抽，不出噪声结论；抽样噪声的尺度看上面的「rep 间差异」"]
    if same and sr["status"] == "differ":
        ns = noise_stats(ga, gb, common)
        lines += ["", "## 噪声幅度（同一版本的两次运行，逐运行种子全不同）", "",
                  f"- 各 target |Δpass|：平均 {ns['mean_abs'] * 100:.1f} 个百分点，最大 {ns['max_abs'] * 100:.0f} "
                  f"个百分点（{ns['n_targets']} 个 target）",
                  f"- 总体 Δpass {_fmt_d(ns['overall_delta'])} 个百分点；合并通过率 {ns['pooled_pass'] * 100:.1f}%，"
                  f"两次运行总体通过率之差的标准误 ≈ {ns['se_diff'] * 100:.1f} 个百分点"
                  f"（独立二项近似 √2·√(p(1−p)/n)，n = {ns['n']}）",
                  "- 同一任务的多次重复不独立（按任务聚类），上面的标准误是下界；噪声以两次同版本运行的实测 |Δ| 为准。"
                  "之后的前后对照里，某 target 的 |Δ| 落在这里的最大值以内，不算变化"]
    return 0, "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--out", default=None, help="另存 markdown")
    ap.add_argument("--allow-incomplete", action="store_true",
                    help="放行不完整 / 含驱动异常的批次（输出顶部带警告，不能作结论）")
    ap.add_argument("--force", action="store_true",
                    help="放行不可比的两批（模型 / 后端 / 采样 / reps / 任务 / 桩 / 驱动代码不同）：输出顶部带警告"
                         "并列出全部不同项，不出噪声段，不能作结论")
    args = ap.parse_args(argv)
    rc, text = compare(load(Path(args.a)), load(Path(args.b)), args.allow_incomplete, args.force)
    if rc:
        print(text, file=sys.stderr)
        return rc
    print(text)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
