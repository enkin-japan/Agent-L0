#!/usr/bin/env python3
"""工具选择评测第 2 期第二批的盯防项（纯标准库 + 同目录 scoring.py / analyze_arms.py，只读产物，可重复运行）。

`analyze_arms.py` 的盯防表（WATCH_GROUPS）绑定第一批；第二批定稿要另盯的项由本脚本从 runs.jsonl 现算。
**完整的文本差异核对（text_hashes 与 --expect-text-diff）由 analyze_arms.py 负责，应先跑它。**

1. 按 target 的通过行数（target = 行上 `target`，已核对与任务文件一致）；
2. 「多存」拆三行：(a) target 既不是 memory_write 也不是 remember 却调了该工具（定稿 §4「不该存却存」判据行）；
   (b) 两件记事工具之间选错（定稿 §6 的分界）；(c) 合计（口径同 analyze_arms.py 第 4 节「多存」）。两件工具对称；
3. memory_write / remember 目标的每条任务逐次通过与首选工具（行上 `first_call`），标出「X：…」式的记事请求；
4. 全臂 update_plan、complete_step 调用次数（全程逐条计，同 analyze_arms.py 头条表）；点名任务逐次通过；
5. memory_write 目标任务的生成次数（`generations`，其中免费 `free_gens`）；预检打回只数 memory_write 调用
   （`precheck_ok is False`），其它工具的打回另列；原因按「缺哪些必填 / 用了哪些未知参数」归并；
6. 臂对之间逐任务通过数的变化，3/3↔0/3 整任务翻转单列；离线路由集合（`routed_offline`）的差异分两类：
   只差 memory_write 自身进出（只报条数）与其它工具被挤动（逐条列）；
7. 可选 --partial <臂>：只取该臂 reps 次都跑完且无驱动异常行的任务子集出参考表（不作判定）。

完整性（任一不符：退出码 2、原因写 stderr、不写输出）：臂目录与 JSON 可读；meta.reps 为正整数、runs.jsonl 非空；
(task_id, rep) 无重、不越界；meta.expected_rows = 任务数 × reps、meta.rows_written = 行数、meta.error_rows = 驱动异常行数；
tasks_sha256 / task_ids 与任务文件相同；stub_impl = 当前驱动、free_meta_gens = 当前 scoring、跑时 scoring.py 哈希 = 当前；
臂间 analyze_arms.SAME_META 逐项相同（--expect-meta-diff 声明的键必须真的不同）；同一 (task_id, rep) 的逐 run 种子相同；
sampling_seed_sent 为真；每行用当前 scoring.score 重判 analyze_baseline.SCORE_FIELDS（含 first_call、args_ok_first、
scored_call、args_ok_recovered、generations）、用 scoring.free_generation_flags 重算 free_gens，与行上不同即拒；
generations = len(gens)。完整臂另须 meta.status=complete、行数齐、无驱动异常行。
取行上记录、无法重判的值：调用的 `name` / `precheck_ok` / `precheck_reason`（驱动预检的记录）与 `routed_offline`。

用法（仓库根目录下）：
    backend/.venv/bin/python benchmarks/context_economy/toolsel/b2_watch.py \
        benchmarks/data/toolsel-phase2-b2-qwen27b-20261130 --arms base,r2 [--partial s1] \
        [--expect-meta-diff s1=core,agent_cfg_fingerprint] [--ref-only] [--out <产物根>/B2-WATCH.md]
多于两臂时缺省出全部两两对比（按 --arms 顺序 i<j）；--ref-only 只和参照臂（--arms 第一个）比。
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import re
import sys
from typing import Any, Dict, List, Optional, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import scoring  # noqa: E402  判分的唯一实现（只依赖标准库）
import analyze_arms as AA  # noqa: E402  复用 SAME_META / META_DIFF_KEYS / 哈希与桩版本读取 / rejected_first
import analyze_baseline as AB  # noqa: E402  复用 SCORE_FIELDS / PRIVATE_PATTERNS

REPO_ROOT = AA.REPO_ROOT

#: 第二批定稿要盯的 target
WATCH_TARGETS = ("remember", "memory_write", "file_extract", "edit_file", "write_file", "rag_search")
#: 两件记事工具（「多存」拆分与逐任务表都按它们）
MEM_TOOLS = ("memory_write", "remember")
#: 「记一下：…」式请求：记事动词后 12 字以内跟全角或半角冒号
NOTE_RE = re.compile(r"(记一下|记住|记下|記録|覚えて|メモ|note|remember|keep in mind)[^：:\n]{0,12}[：:]", re.I)
#: 全臂调用次数
COUNT_TOOLS = ("update_plan", "complete_step")
#: 逐次列出的点名任务
NAMED_TASKS = ("prompt:apply-code-fix.ja.1", "write_document.zh.1")
#: 预检原因的两段（驱动预检 verr 的固定写法）
MISSING_RE = re.compile(r"missing required argument\(s\):\s*([^;(]+)")
UNKNOWN_RE = re.compile(r"unknown argument\(s\):\s*(.+?)\s*(?:\(accepted|$)")


class Refuse(Exception):
    pass


def esc(x: Any) -> str:
    return str(x).replace("|", "\\|")


def rel(p: str) -> str:
    ap = os.path.abspath(p)
    return os.path.relpath(ap, REPO_ROOT) if ap.startswith(REPO_ROOT + os.sep) else os.path.basename(ap)


def is_err(r: Dict[str, Any]) -> bool:
    return scoring.is_error_row(r)


def load_arm(root: str, label: str) -> Dict[str, Any]:
    d = os.path.join(root, f"arm-{label}")
    if not os.path.isdir(d):
        raise Refuse(f"{label}：臂目录不存在：{rel(d)}")
    rp, mp = os.path.join(d, "runs.jsonl"), os.path.join(d, "meta.json")
    rows: List[Dict[str, Any]] = []
    try:
        with open(rp, encoding="utf-8") as f:
            for i, x in enumerate(f, 1):
                if x.strip():
                    try:
                        rows.append(json.loads(x))
                    except json.JSONDecodeError:
                        raise Refuse(f"{label}：runs.jsonl 第 {i} 行解析不了")
        with open(mp, encoding="utf-8") as f:
            meta = json.load(f)
    except OSError as e:
        raise Refuse(f"{label}：读不了 {e.filename and rel(e.filename)}：{e.strerror}")
    except json.JSONDecodeError:
        raise Refuse(f"{label}：meta.json 解析不了")
    if not rows:
        raise Refuse(f"{label}：runs.jsonl 没有任何行")
    if not isinstance(meta, dict) or not isinstance(meta.get("reps"), int) or isinstance(meta.get("reps"), bool) \
            or meta["reps"] <= 0:
        raise Refuse(f"{label}：meta.json 不是对象或没有正整数 reps")
    by: Dict[Tuple[str, int], Dict[str, Any]] = {}
    for r in rows:
        by.setdefault((r.get("task_id"), r.get("rep")), r)
    return {"label": label, "rows": rows, "meta": meta, "by": by}


def check_arm(arm: Dict[str, Any], tasks: Dict[str, Dict[str, Any]], order: List[str], tasks_sha: str,
              partial: bool, cur: Dict[str, Any]) -> List[str]:
    lab, rows, meta = arm["label"], arm["rows"], arm["meta"]
    p: List[str] = []
    reps = meta["reps"]
    cnt = collections.Counter((r.get("task_id"), r.get("rep")) for r in rows)
    dup = [k for k, v in cnt.items() if v > 1]
    if dup:
        p.append(f"{lab}：重复的 (task_id, rep) {len(dup)} 个")
    extra = [k for k in cnt if k[0] not in tasks or not isinstance(k[1], int) or not 0 <= k[1] < reps]
    if extra:
        p.append(f"{lab}：任务文件 / rep 范围之外的行 {len(extra)} 个")
    n_err = sum(1 for r in rows if is_err(r))
    if meta.get("expected_rows") != len(order) * reps:
        p.append(f"{lab}：meta.expected_rows={meta.get('expected_rows')} ≠ {len(order)} × {reps}")
    if meta.get("rows_written") != len(rows):
        p.append(f"{lab}：meta.rows_written={meta.get('rows_written')} ≠ 实际 {len(rows)} 行")
    if (meta.get("error_rows") or 0) != n_err:
        p.append(f"{lab}：meta.error_rows={meta.get('error_rows')} ≠ 实际驱动异常行 {n_err}")
    if meta.get("tasks_sha256") != tasks_sha:
        p.append(f"{lab}：meta.tasks_sha256 与任务文件不同")
    if meta.get("task_ids") != order:
        p.append(f"{lab}：meta.task_ids 与任务文件的 id 顺序不同")
    if meta.get("stub_impl") != cur["stub"]:
        p.append(f"{lab}：stub_impl {meta.get('stub_impl')} ≠ 当前驱动 {cur['stub']}")
    fm = meta.get("free_meta_gens")
    if not isinstance(fm, int) or isinstance(fm, bool) or fm != cur["free"]:
        p.append(f"{lab}：free_meta_gens={fm!r} ≠ 当前 scoring.FREE_META_GENS={cur['free']}")
    run_sha = ((meta.get("code_hashes") or {}).get("files") or {}).get(AA.SCORING_REL)
    if run_sha != cur["scoring_sha"]:
        p.append(f"{lab}：跑时 scoring.py {str(run_sha)[:16]} ≠ 当前 {str(cur['scoring_sha'])[:16]}")
    if not partial:
        if meta.get("status") != "complete":
            p.append(f"{lab}：meta.status={meta.get('status')}")
        if len(rows) != len(order) * reps:
            p.append(f"{lab}：{len(rows)} 行 ≠ {len(order)} × {reps}")
        if n_err:
            p.append(f"{lab}：驱动异常行 {n_err}")
    bad_meta = bad_score = bad_free = bad_gen = no_seed = 0
    first_bad: List[str] = []
    for r in rows:
        t = tasks.get(r.get("task_id"))
        if t is None or is_err(r):
            continue
        if r.get("sampling_seed_sent") is not True:
            no_seed += 1
        if any(r.get(k) != t.get(k) for k in ("target", "kind", "lang")):
            bad_meta += 1
        calls = r.get("calls") or []
        gens = r.get("gens") or []
        s = scoring.score(t, calls, r.get("final_text") or "", int(r.get("generations") or 0))
        diffs = [f for f in AB.SCORE_FIELDS if s.get(f) != r.get(f)]
        if diffs:
            bad_score += 1
            if len(first_bad) < 3:
                first_bad.append(f"{r['task_id']} r{r['rep']}：{','.join(diffs)}")
        flags = scoring.free_generation_flags(t, calls, len(gens))
        if r.get("free_gens") != sum(flags) or [bool(g.get("free")) for g in gens] != flags:
            bad_free += 1
        if int(r.get("generations") or 0) != len(gens):
            bad_gen += 1
    if no_seed:
        p.append(f"{lab}：sampling_seed_sent 不为真的行 {no_seed}")
    if bad_meta:
        p.append(f"{lab}：行上 target / kind / lang 与任务文件不同 {bad_meta} 行")
    if bad_score:
        p.append(f"{lab}：当前 scoring.score 重判与行上不同 {bad_score} 行：" + "；".join(first_bad))
    if bad_free:
        p.append(f"{lab}：free_gens 用 scoring.free_generation_flags 重算与行上不同 {bad_free} 行")
    if bad_gen:
        p.append(f"{lab}：generations ≠ len(gens) {bad_gen} 行")
    return p


def check_cross(ref: Dict[str, Any], others: List[Dict[str, Any]], expect_meta: Dict[str, List[str]]) -> List[str]:
    p: List[str] = []
    for a in others:
        declared = set(expect_meta.get(a["label"]) or [])
        for k in sorted(declared):
            if a["meta"].get(k) == ref["meta"].get(k):
                p.append(f"{a['label']} 声明了 --expect-meta-diff {k}，但它与 {ref['label']} 相同（声明过时）")
        for k in AA.SAME_META:
            if k in declared:
                continue
            if a["meta"].get(k) != ref["meta"].get(k):
                what = k
                if k == "code_hashes":
                    fa, fb = AA.flat(ref["meta"].get(k) or {}), AA.flat(a["meta"].get(k) or {})
                    what += "（" + "，".join(sorted(x for x in set(fa) | set(fb) if fa.get(x) != fb.get(x))) + "）"
                p.append(f"{a['label']} 与 {ref['label']} 的 meta.{what} 不同")
        seed_bad = sum(1 for key, r in a["by"].items()
                       if key in ref["by"] and r.get("seed") != ref["by"][key].get("seed"))
        if seed_bad:
            p.append(f"{a['label']} 与 {ref['label']} 同一 (task_id, rep) 的逐 run 种子不同 {seed_bad} 行")
    return p


def ok_rows(arm: Dict[str, Any], tids: Optional[set] = None) -> List[Dict[str, Any]]:
    return [r for r in arm["rows"] if not is_err(r) and (tids is None or r["task_id"] in tids)]


def called(r: Dict[str, Any], name: str) -> bool:
    return any(c.get("name") == name for c in r.get("calls") or [])


def task_pass(arm: Dict[str, Any], tid: str, reps: int) -> Tuple[int, int, str, List[str]]:
    """(通过数, 有效次数, 逐次标记, 逐次 first_call)。缺行记「·」、驱动异常行记「E」。"""
    k = n = 0
    marks, firsts = [], []
    for i in range(reps):
        r = arm["by"].get((tid, i))
        if r is None:
            marks.append("·")
            firsts.append("—")
        elif is_err(r):
            marks.append("E")
            firsts.append("—")
        else:
            n += 1
            k += int(bool(r.get("pass")))
            marks.append("✓" if r.get("pass") else "✗")
            firsts.append(str(r.get("first_call")) if r.get("first_call") else "（无调用）")
    return k, n, "".join(marks), firsts


def reason_key(reason: Any) -> str:
    """预检原因按「缺哪些必填 / 用了哪些未知参数」归并；两段都抽不出时归「其它」（不截断原文去归并）。"""
    s = " ".join(str(reason).split())
    m, u = MISSING_RE.search(s), UNKNOWN_RE.search(s)
    if not m and not u:
        return "其它（非缺参 / 未知参数）"
    norm = lambda x: ", ".join(sorted(v.strip(" '\"") for v in x.split(",") if v.strip(" '\"")))  # noqa: E731
    return f"缺 [{norm(m.group(1)) if m else ''}]；未知 [{norm(u.group(1)) if u else ''}]"


def counted_cell(rows: List[Dict[str, Any]]) -> str:
    c = collections.Counter(r["task_id"] for r in rows)
    return f"{len(rows)}" + ("（" + "，".join(f"`{esc(k)}`×{v}" for k, v in sorted(c.items())) + "）" if c else "")


def watch_tables(w, arms: List[Dict[str, Any]], tasks: Dict[str, Dict[str, Any]], order: List[str], reps: int,
                 tids: Optional[set] = None) -> None:
    labels = [a["label"] for a in arms]
    w("| 项 | " + " | ".join(esc(x) for x in labels) + " |")
    w("|---|" + "---|" * len(arms))
    w("| 通过（全部 target） | " + " | ".join(
        f"{sum(1 for r in ok_rows(a, tids) if r.get('pass'))}/{len(ok_rows(a, tids))}" for a in arms) + " |")
    for t in WATCH_TARGETS:
        cells = []
        for a in arms:
            rs = [r for r in ok_rows(a, tids) if r["target"] == t]
            cells.append(f"{sum(1 for r in rs if r.get('pass'))}/{len(rs)}" if rs else "—")
        w(f"| target `{t}` 通过 | " + " | ".join(cells) + " |")
    for tool in MEM_TOOLS:
        other = [x for x in MEM_TOOLS if x != tool][0]
        rows_a = lambda a: [r for r in ok_rows(a, tids) if r["target"] not in MEM_TOOLS and called(r, tool)]  # noqa: E731
        rows_b = lambda a: [r for r in ok_rows(a, tids) if r["target"] == other and called(r, tool)]  # noqa: E731
        rows_c = lambda a: [r for r in ok_rows(a, tids) if r["target"] != tool and called(r, tool)]  # noqa: E731
        title_a = (f"多存 (a) 不该存却存（定稿 §4 判据行）：target 既非 memory_write 也非 remember、却调了 `{tool}` 的行"
                   if tool == "memory_write" else
                   f"多存 (a)：target 既非 memory_write 也非 remember、却调了 `{tool}` 的行")
        title_b = (f"多存 (b) remember 任务选成 memory_write（两件工具的分界，定稿 §6）：target=`{other}` 却调了 `{tool}` 的行"
                   if tool == "memory_write" else
                   f"多存 (b) memory_write 任务调了 remember（两件工具的分界，定稿 §6）：target=`{other}` 却调了 `{tool}` 的行")
        w(f"| {title_a} | " + " | ".join(counted_cell(rows_a(a)) for a in arms) + " |")
        w(f"| {title_b} | " + " | ".join(counted_cell(rows_b(a)) for a in arms) + " |")
        w(f"| 多存 (c) 合计：target ≠ `{tool}` 却调了 `{tool}` 的行（口径同 analyze_arms.py 第 4 节「多存」） | "
          + " | ".join(counted_cell(rows_c(a)) for a in arms) + " |")
    for tool in COUNT_TOOLS:
        w(f"| `{tool}` 调用次数（全程，逐条） | " + " | ".join(
            str(sum(1 for r in ok_rows(a, tids) for c in r.get("calls") or [] if c.get("name") == tool))
            for a in arms) + " |")
    mw = lambda a: [r for r in ok_rows(a, tids) if r["target"] == "memory_write"]  # noqa: E731
    mwc = lambda a: [c for r in mw(a) for c in r.get("calls") or [] if c.get("name") == "memory_write"]  # noqa: E731
    w("| memory_write 任务：行数 | " + " | ".join(str(len(mw(a))) for a in arms) + " |")
    w("| memory_write 任务：生成次数合计（其中免费） | " + " | ".join(
        f"{sum(int(r.get('generations') or 0) for r in mw(a))}（{sum(int(r.get('free_gens') or 0) for r in mw(a))}）"
        for a in arms) + " |")
    w("| memory_write 任务：memory_write 调用次数（其中被预检打回） | " + " | ".join(
        f"{len(mwc(a))}（{sum(1 for c in mwc(a) if c.get('precheck_ok') is False)}）" for a in arms) + " |")
    w("| memory_write 任务：其它工具调用被预检打回次数（另列） | " + " | ".join(
        str(sum(1 for r in mw(a) for c in r.get("calls") or []
                if c.get("name") != "memory_write" and c.get("precheck_ok") is False)) for a in arms) + " |")
    w("| memory_write 任务：被判分调用首发被预检打回的行 → 重发恢复（analyze_arms.rejected_first） | " + " | ".join(
        f"{sum(1 for r in mw(a) if AA.rejected_first(r))} → "
        f"{sum(1 for r in mw(a) if AA.rejected_first(r) and r.get('args_ok_recovered'))}" for a in arms) + " |")
    w("")
    for a in arms:
        reasons = collections.Counter(reason_key(c.get("precheck_reason")) for c in mwc(a)
                                      if c.get("precheck_ok") is False)
        if reasons:
            w(f"- `{esc(a['label'])}` memory_write 调用的预检打回原因（按缺参 / 未知参数归并）：" + "；".join(
                f"{esc(k)} ×{v}" for k, v in sorted(reasons.items(), key=lambda kv: (-kv[1], kv[0]))) + "。")
    w("")
    mem = [t for t in order if tasks[t]["target"] in MEM_TOOLS and (tids is None or t in tids)]
    w("记事类任务逐次（✓ 过 / ✗ 未过 / E 驱动异常 / · 缺行；首选工具 = 行上 `first_call`；★ = 请求形如「记一下：…」）：")
    w("")
    task_table(w, arms, mem, tasks, reps, star=True)
    named = [t for t in NAMED_TASKS if t in tasks and (tids is None or t in tids)]
    if named:
        w("点名任务逐次：")
        w("")
        task_table(w, arms, named, tasks, reps, star=False)


def task_table(w, arms, tids_list, tasks, reps, star: bool) -> None:
    w("| 任务 | " + " | ".join(f"{esc(a['label'])} 逐次 | {esc(a['label'])} 首选工具" for a in arms) + " |")
    w("|---|" + "---|---|" * len(arms))
    for t in tids_list:
        mark = " ★" if star and NOTE_RE.search(tasks[t].get("request") or "") else ""
        cells = []
        for a in arms:
            k, n, m, f = task_pass(a, t, reps)
            cells += [f"{m}（{k}/{n}）", " / ".join(esc(x) for x in f)]
        w(f"| `{esc(t)}`{mark} | " + " | ".join(cells) + " |")
    w("")


def flips(w, a: Dict[str, Any], b: Dict[str, Any], tasks: Dict[str, Dict[str, Any]], order: List[str], reps: int,
          tids: Optional[set] = None) -> None:
    sel = [t for t in order if tids is None or t in tids]
    ch, full = [], []
    for t in sel:
        ka, na, ma, _ = task_pass(a, t, reps)
        kb, nb, mb, _ = task_pass(b, t, reps)
        if (ka, na) != (kb, nb):
            ch.append((t, ka, na, kb, nb, ma, mb))
            if na == nb == reps and {ka, kb} == {0, reps}:
                full.append((t, ka, kb))
    up = sum(x[3] - x[1] for x in ch if x[3] > x[1])
    down = sum(x[1] - x[3] for x in ch if x[3] < x[1])
    w(f"**{esc(a['label'])} → {esc(b['label'])}**：通过数不同的任务 {len(ch)} 条（升 {sum(1 for x in ch if x[3] > x[1])} 条"
      f"共 +{up} 行，降 {sum(1 for x in ch if x[3] < x[1])} 条共 −{down} 行）；整任务翻转（{reps}/{reps}↔0/{reps}）"
      f"{len(full)} 条" + ("：" + "，".join(f"`{esc(t)}` {ka}/{reps}→{kb}/{reps}" for t, ka, kb in full) if full else "")
      + "。")
    w("")
    if ch:
        w(f"| 任务 | target | {esc(a['label'])} | {esc(b['label'])} | 差 |")
        w("|---|---|---|---|---|")
        for t, ka, na, kb, nb, ma, mb in sorted(ch, key=lambda x: (x[3] - x[1], x[0])):
            w(f"| `{esc(t)}` | `{esc(tasks[t]['target'])}` | {ma}（{ka}/{na}） | {mb}（{kb}/{nb}） | {kb - ka:+d} |")
        w("")
    # 离线路由：同一 (task_id, rep) 配对比集合；两边都有有效行的 rep 才比
    only_mw, moved = 0, []
    for t in sel:
        ins: set = set()
        outs: set = set()
        for i in range(reps):
            ra, rb = a["by"].get((t, i)), b["by"].get((t, i))
            if ra is None or rb is None or is_err(ra) or is_err(rb):
                continue
            sa, sb = set(ra.get("routed_offline") or []), set(rb.get("routed_offline") or [])
            ins |= sb - sa
            outs |= sa - sb
        if not ins and not outs:
            continue
        if (ins | outs) <= {"memory_write"}:
            only_mw += 1
        else:
            moved.append((t, sorted(ins), sorted(outs)))
    w(f"- 离线路由集合（行上 `routed_offline`，同一 (task_id, rep) 配对）{esc(a['label'])} → {esc(b['label'])}："
      f"只差 memory_write 自身进出的任务 {only_mw} 条；其它工具被挤动的任务 {len(moved)} 条"
      + ("：" + "；".join(f"`{esc(t)}` 进 " + ("、".join(f"`{esc(x)}`" for x in i_) or "—") + " 出 "
                         + ("、".join(f"`{esc(x)}`" for x in o_) or "—") for t, i_, o_ in moved) if moved else "")
      + "。")
    w("")


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("root", help="产物根目录（其下 arm-<标签>/）")
    ap.add_argument("--arms", required=True, help="完整臂，逗号分隔；第一个是参照臂")
    ap.add_argument("--partial", help="不完整的臂（只出子集参考表，不作判定）")
    ap.add_argument("--tasks", help="任务文件（缺省 = 第一臂 meta.tasks_file，按仓库根解析）")
    ap.add_argument("--expect-meta-diff", action="append", default=[],
                    help="臂=键,键：该臂相对参照臂应当不同的 meta 键（只许 core、agent_cfg_fingerprint；同 analyze_arms.py）")
    ap.add_argument("--ref-only", action="store_true", help="翻转清单只取参照臂对其余各臂（缺省全部两两）")
    ap.add_argument("--out", help="输出 Markdown（缺省 stdout）")
    a = ap.parse_args(argv)
    labels = [x.strip() for x in a.arms.split(",") if x.strip()]
    if not labels or len(set(labels)) != len(labels) or (a.partial and a.partial in labels):
        ap.error("--arms 至少一个、不重复，且不含 --partial 的臂")
    try:
        expect_meta = AA.parse_expect_meta(a.expect_meta_diff, labels + ([a.partial] if a.partial else []))
    except ValueError as e:
        ap.error(str(e))
    try:
        arms = [load_arm(a.root, lab) for lab in labels]
        part = load_arm(a.root, a.partial) if a.partial else None
    except Refuse as e:
        print(f"完整性核对不过，不出表：\n  - {e}", file=sys.stderr)
        return 2
    tasks_path = a.tasks or os.path.join(REPO_ROOT, str(arms[0]["meta"].get("tasks_file") or ""))
    if not os.path.isfile(tasks_path):
        print(f"完整性核对不过，不出表：\n  - 任务文件不存在：{rel(tasks_path)}", file=sys.stderr)
        return 2
    try:
        with open(tasks_path, encoding="utf-8") as f:
            tl = scoring.parse_tasks(f.read().splitlines(), source=os.path.basename(tasks_path))
    except (ValueError, json.JSONDecodeError) as e:
        print(f"完整性核对不过，不出表：\n  - 任务文件按当前 scoring 校验不过：{str(e)[:300]}", file=sys.stderr)
        return 2
    tasks = {t["id"]: t for t in tl}
    order = [t["id"] for t in tl]
    tsha = AA.sha256_file(tasks_path) or ""
    cur = {"stub": AA.current_stub_impl(), "free": scoring.FREE_META_GENS,
           "scoring_sha": AA.sha256_file(os.path.join(REPO_ROOT, AA.SCORING_REL))}
    reps = arms[0]["meta"]["reps"]
    problems: List[str] = []
    if cur["stub"] is None:
        problems.append("读不出当前驱动的 STUB_IMPL")
    for x in arms + ([part] if part else []):
        problems += check_arm(x, tasks, order, tsha, partial=x is part, cur=cur)
    problems += check_cross(arms[0], arms[1:] + ([part] if part else []), expect_meta)
    if problems:
        print("完整性核对不过，不出表：", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        return 2

    L: List[str] = []
    w = L.append
    cmd = ["backend/.venv/bin/python", rel(os.path.abspath(__file__)), rel(a.root), "--arms", a.arms]
    if a.partial:
        cmd += ["--partial", a.partial]
    for v in a.expect_meta_diff:
        cmd += ["--expect-meta-diff", v]
    if a.tasks:
        cmd += ["--tasks", rel(a.tasks)]
    if a.ref_only:
        cmd.append("--ref-only")
    if a.out:
        cmd += ["--out", rel(a.out)]
    w(f"# 工具选择评测 · 第二批盯防项（{', '.join(labels)}" + (f"；{a.partial} 只取子集" if a.partial else "") + "）")
    w("")
    w("重跑（仓库根目录下；只读产物、不调模型、不联网）：")
    w("")
    w("```sh")
    w(" ".join(cmd))
    w("```")
    w("")
    w(f"- 任务文件 `{rel(tasks_path)}` sha256 `{tsha[:16]}`，{len(order)} 条 × reps {reps}。各臂：" + "，".join(
        f"`{x['label']}` {len(x['rows'])} 行（stamp {x['meta'].get('stamp')}）" for x in arms)
        + (f"；`{part['label']}`（--partial）{len(part['rows'])} 行，其中驱动异常 {sum(1 for r in part['rows'] if is_err(r))}，"
           f"meta.status={part['meta'].get('status')}" if part else "") + "。")
    w("- 已核对（全部通过）：臂目录与 JSON 可读、reps 为正整数、runs.jsonl 非空；(task_id, rep) 无重不越界；meta.expected_rows / "
      "rows_written / error_rows 与行数相符；tasks_sha256、task_ids 与任务文件相同；stub_impl、free_meta_gens、跑时 scoring.py "
      "哈希与当前相同；臂间 `analyze_arms.SAME_META` 逐项相同" + (
          "（声明豁免且确实不同：" + "；".join(f"{k}={','.join(v)}" for k, v in sorted(expect_meta.items())) + "）"
          if expect_meta else "") + "；同一 (task_id, rep) 种子相同、sampling_seed_sent 为真；行上 target / kind / lang 与任务文件"
      "相同；每行用当前 `scoring.score` 重判 `analyze_baseline.SCORE_FIELDS`（含 first_call、args_ok_first、scored_call、"
      "args_ok_recovered、generations）、用 `scoring.free_generation_flags` 重算 free_gens，均与行上一致；generations = "
      "len(gens)。完整臂另核 status=complete、行数齐、无驱动异常行。")
    w("- **完整的文本差异核对（text_hashes 与声明）不在本脚本里，由 `analyze_arms.py` 负责，应先跑它。**")
    w("- 取行上记录、无法重判的值：调用的 `name` / `precheck_ok` / `precheck_reason`（驱动预检的记录）与 `routed_offline`。"
      "驱动异常行不进任何分母。")
    w("")
    w("## 1. 盯防项（完整臂）")
    w("")
    watch_tables(w, arms, tasks, order, reps)
    w("## 2. 逐任务翻转")
    w("")
    pairs = ([(arms[0], x) for x in arms[1:]] if a.ref_only
             else [(arms[i], arms[j]) for i in range(len(arms)) for j in range(i + 1, len(arms))])
    if not pairs:
        w("（只有一臂，没有对照。）")
        w("")
    for x, y in pairs:
        flips(w, x, y, tasks, order, reps)
    if part is not None:
        sub = [t for t in order if all((t, i) in part["by"] and not is_err(part["by"][(t, i)]) for i in range(reps))]
        subset = set(sub)
        touched = [t for t in order if t not in subset and any((t, i) in part["by"] for i in range(reps))]
        aborted = part["meta"].get("status") != "complete"
        w(f"## 3. `{esc(part['label'])}` 参考表（" + ("不完整，" if aborted or len(sub) < len(order) else "")
          + "仅供参考，不作判定）")
        w("")
        w((f"`{esc(part['label'])}` 中途中止（meta.status={part['meta'].get('status')}）。" if aborted else
           f"`{esc(part['label'])}` 的 meta.status=complete（并未中止），按 --partial 只取子集。")
          + f"下表只取它 {reps} 次都跑完且无驱动异常行的任务子集：{len(sub)} 条任务 = {len(sub) * reps} 行（全集 {len(order)} 条）。"
          "有行但不进子集的任务：" + ("，".join(f"`{esc(t)}`" for t in touched) if touched else "无") + "。")
        w("")
        sub_targets = collections.Counter(tasks[t]["target"] for t in sub)
        w("子集里的 target 分布：" + "，".join(f"`{esc(k)}` {v}" for k, v in sorted(sub_targets.items())) + "。")
        w("")
        watch_tables(w, arms + [part], tasks, order, reps, tids=subset)
        for x in ([arms[0]] if a.ref_only else arms):
            flips(w, x, part, tasks, order, reps, tids=subset)
    text = "\n".join(L) + "\n"
    for pat in AB.PRIVATE_PATTERNS:
        text = pat.sub("[已隐去]", text)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"写出 {rel(a.out)}（{text.count(chr(10))} 行）", file=sys.stderr)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
