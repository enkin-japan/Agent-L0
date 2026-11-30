#!/usr/bin/env python3
"""工具选择评测：同一版本两遍基线的重算与拆解（纯标准库，只读产物，可重复运行）。

用法：
    backend/.venv/bin/python benchmarks/context_economy/toolsel/analyze_baseline.py \
        benchmarks/data/toolsel-baseline-qwen27b-20261121/pass1 \
        benchmarks/data/toolsel-baseline-qwen27b-20261121/pass2 \
        benchmarks/context_economy/toolsel/tasks/v1.jsonl \
        benchmarks/data/toolsel-baseline-qwen27b-20261121/ANALYSIS.md

做的事：
  0. 自洽核对：行数 / (任务, rep) 覆盖、用同目录 scoring.score 对每行 calls 重新判分并与行上字段逐项比、
     用 scoring.aggregate 重算 summary.csv 全部列、summary.md 的 overall 行与「生成 N 次」、meta 的任务清单与哈希、
     行内 token / 生成次数合计。
  1. 运行级噪声：同一遍内 3 次重复结论不一致的任务；两遍按 (任务, rep) 对齐后结论不同的行；调用序列逐字相同的占比。
  2. 失败拆解：任一遍任一次未通过的任务，逐条列判据与模型实际做了什么。
  3. 失败原因归类；按 kind / 语言的通过率。
  4. 生成成本：生成次数、前置查找、get_tool_schema 次数分布；引擎回报的 token 与墙钟合计。
不调用模型、不联网、不写输出文件以外的任何东西。

单遍模式（子命令 single；上面的两遍用法不变）：
    backend/.venv/bin/python benchmarks/context_economy/toolsel/analyze_baseline.py single \
        benchmarks/data/toolsel-baseline-qwen27b-v2-20261121/pass1 \
        benchmarks/context_economy/toolsel/tasks/v2.jsonl \
        benchmarks/data/toolsel-baseline-qwen27b-v2-20261121/ANALYSIS.md \
        --prev benchmarks/data/toolsel-baseline-qwen27b-20261121/pass1 \
        --prev-tasks benchmarks/context_economy/toolsel/tasks/v1.jsonl
  0–4 同上（只一遍）；另外
  5. 与上一版本一遍的逐任务对照（--prev / --prev-tasks；上一遍只读行上已记录的判分字段，不用当前 scoring 重算）；
  6. 这一遍全部 run_shell_command 调用按（非只读 / meta / read）× 任务档位计数，非只读命令原文去重；
  7. shell 桩回执抽查（runs.jsonl 不存回执文本时如实说明，另给 guardrail tool_error、final_text 报错字样扫描、
     按 setup_files 的静态路径推断；驱动 v7 起的产物带 receipt_head 时改列真实回执里含 sh: / ls: / cat: /
     No such file / usage: / System Error 的调用：命令、任务、回执前 120 字）。
  计数相同的行一律按计数降序、再按键名排（ranked），输出不随 PYTHONHASHSEED 变。

跨模型对照（single 加 --prev-label；不加时输出与原来逐字相同）：
    backend/.venv/bin/python benchmarks/context_economy/toolsel/analyze_baseline.py single \
        benchmarks/data/toolsel-baseline-gemma31b-v2-20261121/pass1 \
        benchmarks/context_economy/toolsel/tasks/v2.jsonl \
        benchmarks/data/toolsel-baseline-gemma31b-v2-20261121/ANALYSIS.md \
        --model-label "Gemma 4 31B" \
        --prev benchmarks/data/toolsel-baseline-qwen27b-v2-20261121/pass1 --prev-label "Qwen3.8 27B"
  §5 换成跨模型对照：meta 逐项对照（含 text_hashes 分项）、总体并列、两边都失败 / 只一边失败的任务清单、
  同一任务同一错误签名的清单、按 target / kind / 语言并列、首发参数不过的预检打回原因拆解；对照批也用当前
  scoring 重新判分核对（同一任务文件与判分代码时）。--prev-tasks 可省（缺省 = 本遍任务文件）。
"""
from __future__ import annotations

import argparse
import collections
import contextlib
import csv
import hashlib
import json
import os
import re
import shlex
import sys
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoring  # noqa: E402  同目录、纯标准库；判分的唯一实现

SCORE_FIELDS = ("choice_ok", "args_ok_first", "args_ok_recovered", "pass", "first_pass", "reason",
                "scored_call", "recovered_call", "first_call", "rival_chosen", "parse_errors",
                "lookups_before", "scored_layer2_skipped", "generations")
CSV_INT_COLS = ("n", "choice_ok", "args_first", "args_first_n", "args_recovered", "args_recovered_n",
                "pass", "first_pass", "rival", "rival_n", "layer2_skipped", "layer2_scored",
                "lookups_before", "parse_errors", "errors", "generations")
CATS = ("选了对手", "选了别的工具", "没调用工具", "参数首发不过且未恢复", "先动手后计划", "其他")
KINDS = ("tool", "playbook", "no_tool", "meta")
LANGS = ("zh", "ja", "en")
# 输出里不得出现的字样（产物已脱敏；万一出现就隐去并在 stderr 报位置）
PRIVATE_PATTERNS = [
    re.compile(r"[A-Za-z0-9.-]+\.ts\.net"),
    re.compile(r"\b100\.\d{1,3}\.\d{1,3}\.\d{1,3}\b"),
    re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    re.compile(r"/Users/[A-Za-z0-9._-]+"),
]


def ranked(c: "collections.Counter", n: Optional[int] = None) -> List[Tuple[Any, int]]:
    """Counter 按计数降序、计数相同按键名排序（取代 most_common：后者同数时按插入序，而插入序会随
    PYTHONHASHSEED 变——例如从 set 里数出来的键）。"""
    items = sorted(c.items(), key=lambda kv: (-kv[1], str(kv[0])))
    return items if n is None else items[:n]


def short(text: Any, n: int) -> str:
    s = " ".join(str(text if text is not None else "").split())
    return s if len(s) <= n else s[:n - 1] + "…"


def pct(k: int, n: int) -> str:
    return f"{k}/{n} ({100.0 * k / n:.1f}%)" if n else f"{k}/0"


def load_jsonl(path: str) -> List[Dict[str, Any]]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def load_pass(d: str) -> Dict[str, Any]:
    p = {"dir": d, "label": os.path.basename(os.path.normpath(d))}
    p["rows"] = load_jsonl(os.path.join(d, "runs.jsonl"))
    with open(os.path.join(d, "meta.json"), encoding="utf-8") as f:
        p["meta"] = json.load(f)
    with open(os.path.join(d, "summary.csv"), encoding="utf-8") as f:
        p["csv"] = {r["group"]: r for r in csv.DictReader(f)}
    with open(os.path.join(d, "summary.md"), encoding="utf-8") as f:
        p["md"] = f.read()
    gpath = os.path.join(d, "guardrail_events.jsonl")
    p["events"] = load_jsonl(gpath) if os.path.exists(gpath) else None
    p["by_key"] = {(r["task_id"], r["rep"]): r for r in p["rows"]}
    return p


# ---------------- 0. 自洽核对 ----------------

def check_pass(p: Dict[str, Any], tasks: Dict[str, Dict[str, Any]], task_order: List[str],
               tasks_sha: str, repo_root: str) -> List[str]:
    """返回不一致项（空 = 全部对上）；另把核对过的项目写进 p['checked']。"""
    bad: List[str] = []
    checked: List[str] = []
    rows, meta = p["rows"], p["meta"]
    reps = int(meta.get("reps", 0))
    exp_n = len(task_order) * reps
    if len(rows) != exp_n or len(p["by_key"]) != len(rows):
        bad.append(f"行数 {len(rows)}、唯一 (任务, rep) {len(p['by_key'])}，应为 {exp_n}")
    missing = [(t, r) for t in task_order for r in range(reps) if (t, r) not in p["by_key"]]
    if missing:
        bad.append(f"缺 {len(missing)} 个 (任务, rep)：{missing[:5]}")
    checked.append(f"行数 {len(rows)} = 任务 {len(task_order)} × reps {reps}，(任务, rep) 无缺无重")
    if meta.get("task_ids") != task_order:
        bad.append("meta.task_ids 与任务文件顺序 / 内容不一致")
    if not str(meta.get("tasks_sha256", "")).startswith(tasks_sha[:12]) or meta.get("tasks_sha256") != tasks_sha:
        bad.append(f"meta.tasks_sha256 {str(meta.get('tasks_sha256'))[:12]} ≠ 当前任务文件 {tasks_sha[:12]}")
    checked.append("meta.task_ids 与 tasks_sha256 对上当前任务文件")
    # 判分代码哈希：重算用的是当前 scoring.py，需与跑时一致
    code_files = (meta.get("code_hashes") or {}).get("files") or {}
    for rel in ("benchmarks/context_economy/toolsel/scoring.py",):
        want = code_files.get(rel)
        fp = os.path.join(repo_root, rel)
        have = hashlib.sha256(open(fp, "rb").read()).hexdigest() if os.path.exists(fp) else None
        if want != have:
            bad.append(f"{rel} 当前哈希 {str(have)[:12]} ≠ 跑时 {str(want)[:12]}（重新判分不代表跑时口径）")
    checked.append("当前 scoring.py 的 sha256 = meta 记录的跑时哈希")
    if meta.get("status") != "complete" or meta.get("error_rows"):
        bad.append(f"meta.status={meta.get('status')} error_rows={meta.get('error_rows')}")
    # 行级：task 元数据、重新判分、token 合计
    n_rescore_diff = 0
    # 第七轮（驱动 toolsel-fixed-v8 起）：行上带 free_gens 时，用 scoring.free_generation_flags 重算每次生成是否免费，
    # 并核对计费生成数（generations − free_gens）不超过 max_steps；旧产物没有该字段，不做这项（输出与原来逐字相同）
    has_free = any("free_gens" in r for r in rows)
    n_free_diff = 0
    for r in rows:
        t = tasks.get(r["task_id"])
        if t is None:
            bad.append(f"{r['task_id']} 不在任务文件里")
            continue
        for k in ("target", "kind", "lang"):
            if r.get(k) != t.get(k):
                bad.append(f"{r['task_id']} r{r['rep']} 的 {k}={r.get(k)} ≠ 任务 {t.get(k)}")
        if scoring.is_error_row(r):
            continue
        s = scoring.score(t, r.get("calls") or [], r.get("final_text") or "", int(r.get("generations") or 0))
        diffs = [f for f in SCORE_FIELDS if s.get(f) != r.get(f)]
        if diffs:
            n_rescore_diff += 1
            if n_rescore_diff <= 10:
                bad.append(f"{r['task_id']} r{r['rep']} 重新判分不同：" + ", ".join(
                    f"{f}: 行={r.get(f)!r} 重算={s.get(f)!r}" for f in diffs))
        gens = r.get("gens") or []
        if int(r.get("generations") or 0) != len(gens):
            bad.append(f"{r['task_id']} r{r['rep']} generations={r.get('generations')} ≠ len(gens)={len(gens)}")
        if has_free:
            flags = scoring.free_generation_flags(t, r.get("calls") or [], len(gens))
            ms = int(t.get("max_steps") or scoring.DEFAULT_MAX_STEPS)
            billed = len(gens) - sum(flags)
            if (r.get("free_gens") != sum(flags) or [bool(g.get("free")) for g in gens] != flags
                    or billed > ms or (r.get("stopped") == "max_steps" and billed != ms)):
                n_free_diff += 1
                if n_free_diff <= 10:
                    bad.append(f"{r['task_id']} r{r['rep']} 免费生成重算不同：free_gens={r.get('free_gens')} 重算 "
                               f"{sum(flags)}，计费 {billed} / max_steps {ms}，stopped={r.get('stopped')}")
        for fld in ("prompt_tokens", "completion_tokens"):
            vals = [g.get(fld) for g in gens if isinstance(g.get(fld), int)]
            if (sum(vals) if vals else None) != r.get(fld):
                bad.append(f"{r['task_id']} r{r['rep']} {fld}={r.get(fld)} ≠ gens 合计 {sum(vals) if vals else None}")
    if n_rescore_diff > 10:
        bad.append(f"……重新判分不同的行共 {n_rescore_diff} 行")
    checked.append(f"{len(rows)} 行逐行用 scoring.score 重新判分，{len(SCORE_FIELDS)} 个字段与行上记录全同"
                   if not n_rescore_diff else f"重新判分不同 {n_rescore_diff} 行")
    checked.append("每行 generations = len(gens)，prompt / completion tokens = gens 合计")
    if has_free:
        checked.append(f"每行 free_gens 与 gens[].free 用 scoring.free_generation_flags 重算全同、计费生成数 ≤ max_steps"
                       f"（stopped=max_steps 的行恰好等于）" if not n_free_diff else f"免费生成重算不同 {n_free_diff} 行")
    # summary.csv 全列重算
    agg = scoring.aggregate(rows)
    n_csv = 0
    for g, a in agg.items():
        c = p["csv"].get("overall" if g == "__overall__" else g)
        if c is None:
            c = p["csv"].get(g)
        if c is None:
            bad.append(f"summary.csv 缺分组 {g}")
            continue
        for col in CSV_INT_COLS:
            if col in c and str(a[col]) != c[col]:
                bad.append(f"summary.csv {g}.{col}={c[col]} ≠ 重算 {a[col]}")
        n_csv += 1
    extra = set(p["csv"]) - set(agg) - {"overall"}
    if extra:
        bad.append(f"summary.csv 多出分组 {sorted(extra)}")
    checked.append(f"summary.csv {n_csv} 个分组 × {len(CSV_INT_COLS)} 个计数列与 scoring.aggregate 重算全同")
    # summary.md overall 行与表头生成次数
    ov = agg["__overall__"]
    m = re.search(r"^\| \*\*overall\*\* \|(.*)$", p["md"], re.M)
    if not m:
        bad.append("summary.md 找不到 overall 行")
    else:
        cells = [x.strip() for x in m.group(1).split("|")]
        # 列序：kind n choice_ok args首发 args恢复 pass pass% 首发即过 选了对手 layer2跳过 args未经第2层 前置查找 parse_err 驱动异常
        want = [str(ov["n"]), f"{ov['choice_ok']}/{ov['n']}", f"{ov['args_first']}/{ov['args_first_n']}",
                f"{ov['args_recovered']}/{ov['args_recovered_n']}", f"{ov['pass']}/{ov['n']}", None,
                f"{ov['first_pass']}/{ov['n']}", f"{ov['rival']}/{ov['rival_n']}", str(ov["layer2_skipped"]),
                str(ov["layer2_scored"]), str(ov["lookups_before"]), str(ov["parse_errors"]), str(ov["errors"])]
        for i, w in enumerate(want):
            if w is not None and (i + 1 >= len(cells) or cells[i + 1] != w):
                bad.append(f"summary.md overall 第 {i + 2} 格 {cells[i + 1] if i + 1 < len(cells) else '缺'} ≠ 重算 {w}")
    g = re.search(r"生成 (\d+) 次", p["md"])
    if not g or int(g.group(1)) != ov["generations"]:
        bad.append(f"summary.md 生成次数 {g.group(1) if g else '缺'} ≠ 重算 {ov['generations']}")
    checked.append(f"summary.md overall 行 13 格与表头「生成 {ov['generations']} 次」与重算全同")
    p["agg"] = agg
    p["checked"] = checked
    return bad


# ---------------- 工具函数 ----------------

def first_label(r: Dict[str, Any]) -> str:
    fc = r.get("first_call")
    if fc == "skill_invoke" and r.get("scored_call") is not None:
        c = (r.get("calls") or [])[r["scored_call"]]
        a = c.get("arguments") if isinstance(c.get("arguments"), dict) else {}
        if c.get("name") == "skill_invoke":
            return f"skill_invoke({a.get('name')})"
    return fc or "-"


def conclusion(r: Dict[str, Any]) -> Tuple[bool, bool, str]:
    return (bool(r.get("pass")), bool(r.get("choice_ok")), first_label(r))


def name_seq(r: Dict[str, Any]) -> Tuple[Any, ...]:
    return tuple(("<parse_error>" if c.get("parse_error") else c.get("name")) for c in (r.get("calls") or []))


def calls_full(r: Dict[str, Any]) -> str:
    return json.dumps([{k: c.get(k) for k in ("gen", "name", "arguments", "parse_error")}
                       for c in (r.get("calls") or [])], ensure_ascii=False, sort_keys=True)


def fmt_conc(c: Tuple[bool, bool, str]) -> str:
    return f"{'P' if c[0] else 'F'}/{'c' if c[1] else '-'}/{c[2]}"


def criteria(t: Dict[str, Any]) -> str:
    e = t.get("expect") or {}
    parts = []
    for k in ("tools", "skills", "forbid", "lookups"):
        if e.get(k):
            parts.append(f"{k}=[{'|'.join(e[k])}]")
    if e.get("args"):
        a = []
        for key, mm in e["args"].items():
            s = []
            if "present" in mm:
                s.append("present" if mm["present"] else "absent")
            if "equals" in mm:
                s.append("=" + json.dumps(mm["equals"], ensure_ascii=False))
            if "regex" in mm:
                s.append(f"/{mm['regex']}/")
            a.append(f"{key}:{' '.join(s)}")
        parts.append("args={" + "; ".join(a) + "}")
    if e.get("reply_regex") is not None:
        parts.append(f"reply=/{e['reply_regex']}/")
    return " ".join(parts) or "(无 expect)"


def did(t: Dict[str, Any], r: Dict[str, Any]) -> str:
    """被判分的调用（没有则第一条实质调用，再没有则第一条调用）的名字与参数；全无调用时给回复开头。"""
    calls = r.get("calls") or []
    idx = r.get("scored_call")
    tag = "判分调用"
    if idx is None:
        idx = scoring.first_substantive(calls, scoring.task_lookups(t))
        tag = "首条实质调用"
    if idx is None and calls:
        idx, tag = 0, "首条调用（全程无实质调用）"
    if idx is None:
        txt = r.get("final_text") or ""
        return "无调用；回复：" + (short(txt, 120) if txt.strip() else "(空)")
    c = calls[idx]
    args = json.dumps(c.get("arguments"), ensure_ascii=False)
    s = f"{tag}#{idx} {c.get('name')} {args}"
    if r.get("recovered_call") is None and idx == r.get("scored_call") and r.get("args_ok_first") is False:
        j_txt = ""
        for j in range(idx + 1, len(calls)):
            if calls[j].get("name") == c.get("name"):
                j_txt = f" ⟶ 重发#{j} {json.dumps(calls[j].get('arguments'), ensure_ascii=False)}"
                break
        s += j_txt
    seq = ",".join(str(x) for x in name_seq(r))
    return short(s, 200) + f"〔序列 {short(seq, 80)}〕"


def category(r: Dict[str, Any]) -> str:
    reason = str(r.get("reason") or "")
    if reason.startswith("acted_before_plan"):
        return "先动手后计划"
    if r.get("rival_chosen") is True:
        return "选了对手"
    if r.get("choice_ok") is True:
        return "参数首发不过且未恢复"
    if reason == "no_call" or reason == "no_meta_call":
        return "没调用工具"
    if reason.startswith(("wrong_choice", "called:", "no_meta_call(")):
        return "选了别的工具"
    return "其他"


def hist(vals: List[int]) -> str:
    c = collections.Counter(vals)
    return "，".join(f"{k}:{c[k]}" for k in sorted(c))


def quantiles(vals: List[float]) -> str:
    v = sorted(vals)
    if not v:
        return "-"
    q = lambda p: v[min(len(v) - 1, int(p * (len(v) - 1) + 0.5))]  # noqa: E731
    return f"中位 {q(0.5)}，p90 {q(0.9)}，最大 {v[-1]}"


# ---------------- 主流程 ----------------

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("pass1")
    ap.add_argument("pass2")
    ap.add_argument("tasks")
    ap.add_argument("out")
    a = ap.parse_args()
    repo_root = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))

    raw_tasks = load_jsonl(a.tasks)
    tasks = {t["id"]: t for t in raw_tasks}
    order = [t["id"] for t in raw_tasks]
    tasks_sha = hashlib.sha256(open(a.tasks, "rb").read()).hexdigest()
    P = [load_pass(a.pass1), load_pass(a.pass2)]
    labels = [p["label"] for p in P]
    reps = int(P[0]["meta"]["reps"])

    L: List[str] = []
    w = L.append
    inconsist: List[str] = []
    for p in P:
        inconsist += [f"{p['label']}：{x}" for x in check_pass(p, tasks, order, tasks_sha, repo_root)]
    m0, m1 = P[0]["meta"], P[1]["meta"]
    meta_diff = sorted(k for k in set(m0) | set(m1) if m0.get(k) != m1.get(k))

    w("# 工具选择评测 · Qwen3.8 27B 基线两遍（同一版本）重算与拆解")
    w("")
    w(f"- 产物：`{labels[0]}/`、`{labels[1]}/`（各 `runs.jsonl` {len(P[0]['rows'])} / {len(P[1]['rows'])} 行）；"
      f"任务文件 sha256 `{tasks_sha[:12]}`；模型 `{m0.get('model')}`，reps {reps}，seed {m0.get('seed')}"
      f"（逐 run 种子 = seed×1000+rep，两遍相同），temperature {m0.get('gen_kwargs', {}).get('temperature')}")
    w(f"- 两份 meta.json 只差 {meta_diff}（文本 `{m0['text_hashes']['aggregate'][:12]}`、代码 "
      f"`{m0['code_hashes']['aggregate'][:12]}`、前缀 {m0.get('prefix_tokens')} tok 两遍相同）")
    w("- 生成：`backend/.venv/bin/python benchmarks/context_economy/toolsel/analyze_baseline.py "
      "<pass1> <pass2> <tasks> <out>`（纯标准库；判分调用同目录 `scoring.py`，不调用模型）")
    w("")
    w("## 0. 自洽核对")
    w("")
    for p in P:
        ov = p["agg"]["__overall__"]
        w(f"- {p['label']}：pass {ov['pass']}/{ov['n']}，choice_ok {ov['choice_ok']}/{ov['n']}，首发即过 "
          f"{ov['first_pass']}/{ov['n']}，选了对手 {ov['rival']}/{ov['rival_n']}，前置查找 {ov['lookups_before']}，"
          f"生成 {ov['generations']}，驱动异常 {ov['errors']}")
        for c in p["checked"]:
            w(f"  - {c}")
    if inconsist:
        w("- **不一致项：**")
        for x in inconsist:
            w(f"  - {x}")
    else:
        w("- 以上各项两遍均无不一致。")
    # compare 报告里的前置查找差
    lk_diff = []
    for tg in sorted(P[0]["agg"]):
        if tg == "__overall__":
            continue
        x, y = P[0]["agg"][tg]["lookups_before"], P[1]["agg"][tg]["lookups_before"]
        if x != y:
            lk_diff.append(f"`{tg}` {x}/{y}")
    if lk_diff:
        w(f"- pass 全同之外，前置查找次数有差的 target：{'；'.join(lk_diff)}（与 compare-pass1-pass2.md 的「前置查找 A/B」列一致性见下）")
    cmp_path = os.path.join(os.path.dirname(os.path.normpath(a.pass1)), "compare-pass1-pass2.md")
    if os.path.exists(cmp_path):
        cmp = open(cmp_path, encoding="utf-8").read()
        line = re.search(r"^\| \*\*overall\*\* \|.*$", cmp, re.M)
        if line:
            cells = [x.strip() for x in line.group(0).strip("|").split("|")]
            want_pass = [f"{P[i]['agg']['__overall__']['pass']}/{P[i]['agg']['__overall__']['n']}"
                         for i in range(2)]
            want_lk = f"{P[0]['agg']['__overall__']['lookups_before']}/{P[1]['agg']['__overall__']['lookups_before']}"
            got_pass = [cells[1].split()[0], cells[2].split()[0]]
            got_lk = cells[11]
            w(f"- compare-pass1-pass2.md overall：pass {got_pass[0]} / {got_pass[1]}（重算 {want_pass[0]} / "
              f"{want_pass[1]}），前置查找 {got_lk}（重算 {want_lk}）" +
              ("，对上" if got_pass == want_pass and got_lk == want_lk else "，**对不上**"))
            if not (got_pass == want_pass and got_lk == want_lk):
                inconsist.append("compare-pass1-pass2.md overall 与重算不一致")
    w("")

    # ---------------- 1. 噪声 ----------------
    w("## 1. 运行级噪声")
    w("")
    w("结论三元组 = (pass, choice_ok, 第一条实质调用的工具名；skill_invoke 带剧本名)。下文记作 `P/F`、`c/-`、工具名。")
    w("")
    within: List[List[str]] = []
    for p in P:
        bad = []
        for tid in order:
            cs = [conclusion(p["by_key"][(tid, r)]) for r in range(reps)]
            if len(set(cs)) > 1:
                which = [n for i, n in enumerate(("pass", "choice_ok", "first_call")) if len({c[i] for c in cs}) > 1]
                bad.append((tid, which, cs))
        within.append([b[0] for b in bad])
        w(f"**(a) {p['label']} 内 3 次重复不一致：{len(bad)} / {len(order)} 条任务**")
        w("")
        for tid, which, cs in bad:
            w(f"- `{tid}`（变的是 {', '.join(which)}）：" + " ｜ ".join(f"r{i} {fmt_conc(c)}" for i, c in enumerate(cs)))
        w("")
    w(f"两遍内不一致的任务集合{'相同' if within[0] == within[1] else '不同'}；并集 {len(set(within[0]) | set(within[1]))} 条。")
    w("")
    cross = []
    seq_same = full_same = text_same = reason_same = 0
    n_al = 0
    for tid in order:
        for r in range(reps):
            x, y = P[0]["by_key"][(tid, r)], P[1]["by_key"][(tid, r)]
            n_al += 1
            if conclusion(x) != conclusion(y):
                cross.append((tid, r, conclusion(x), conclusion(y), x.get("reason"), y.get("reason")))
            seq_same += name_seq(x) == name_seq(y)
            full_same += calls_full(x) == calls_full(y)
            text_same += (x.get("final_text") or "") == (y.get("final_text") or "")
            reason_same += x.get("reason") == y.get("reason")
    cross_tasks = sorted({c[0] for c in cross}, key=order.index)
    call_diff_rows = [(tid, r) for tid in order for r in range(reps)
                      if calls_full(P[0]["by_key"][(tid, r)]) != calls_full(P[1]["by_key"][(tid, r)])]
    w(f"**(b) 两遍按 (任务, rep) 对齐，结论不同：{len(cross)} / {n_al} 行，涉及 {len(cross_tasks)} 条任务**")
    w("")
    for tid, r, cx, cy, rx, ry in cross:
        w(f"- `{tid}` r{r}：{labels[0]} {fmt_conc(cx)}（{short(rx, 60)}）→ {labels[1]} {fmt_conc(cy)}（{short(ry, 60)}）")
    w(f"- 判分 reason 字符串逐字相同：{pct(reason_same, n_al)}")
    w("")
    w("**(c) 调用序列逐字相同**")
    w("")
    w(f"- 两遍对齐：工具名序列相同 {pct(seq_same, n_al)}；连参数（gen/name/arguments/parse_error）全同 "
      f"{pct(full_same, n_al)}；final_text 全同 {pct(text_same, n_al)}")
    for tid, r in call_diff_rows:
        x, y = P[0]["by_key"][(tid, r)], P[1]["by_key"][(tid, r)]
        what = "工具名序列不同" if name_seq(x) != name_seq(y) else "只有参数不同"
        w(f"  - 两遍调用不全同：`{tid}` r{r}（{what}；{labels[0]} "
          f"{short(','.join(map(str, name_seq(x))), 70)} / {labels[1]} {short(','.join(map(str, name_seq(y))), 70)}；"
          f"reason 两遍{'相同' if x.get('reason') == y.get('reason') else '不同'}）")
    pt_diff = [(tid, r) for tid in order for r in range(reps)
               if P[0]["by_key"][(tid, r)].get("prompt_tokens") != P[1]["by_key"][(tid, r)].get("prompt_tokens")]
    pt_diff_other = [k for k in pt_diff if k not in call_diff_rows]
    w(f"- 两遍对齐 prompt_tokens 不同的行：{len(pt_diff)}（其中调用全同的行 {len(pt_diff_other)}"
      + (("：" + "，".join(f"`{t}` r{r}" for t, r in pt_diff_other[:10])) if pt_diff_other else "") + "）")
    for p in P:
        s3 = sum(1 for tid in order if len({name_seq(p['by_key'][(tid, r)]) for r in range(reps)}) == 1)
        f3 = sum(1 for tid in order if len({calls_full(p['by_key'][(tid, r)]) for r in range(reps)}) == 1)
        w(f"- {p['label']} 内 3 次重复：工具名序列全同的任务 {pct(s3, len(order))}；连参数全同 {pct(f3, len(order))}")
    seed_sent = [sum(1 for x in p["rows"] if x.get("sampling_seed_sent") is True) for p in P]
    w(f"- 每行 `sampling_seed_sent` 为真：{' / '.join(str(s) for s in seed_sent)}；两遍同一 (任务, rep) 用的是同一个种子"
      f"（seed×1000+rep），所以 (b)(c) 的两遍对齐衡量的是「同种子能否复现」，不是独立重抽；"
      f"不同种子之间的差异体现在 (a) 的 rep 间差异。")
    w("")
    w("**按 rep 序号单独计（等于「每条任务只跑 1 次、种子固定为该 rep」时的成绩）**")
    w("")
    w("| rep | " + " | ".join(f"{l} pass" for l in labels) + " | " + " | ".join(f"{l} choice_ok" for l in labels) + " |")
    w("|---|" + "---|" * (2 * len(labels)))
    for r in range(reps):
        ps = [sum(1 for tid in order if P[i]["by_key"][(tid, r)].get("pass")) for i in range(2)]
        cs = [sum(1 for tid in order if P[i]["by_key"][(tid, r)].get("choice_ok")) for i in range(2)]
        w(f"| r{r} | " + " | ".join(pct(v, len(order)) for v in ps) + " | "
          + " | ".join(pct(v, len(order)) for v in cs) + " |")
    spread = []
    for tg in sorted({t["target"] for t in raw_tasks}):
        tids = [t["id"] for t in raw_tasks if t["target"] == tg]
        rates = [sum(1 for tid in tids if P[0]["by_key"][(tid, r)].get("pass")) / len(tids) for r in range(reps)]
        d = round(100 * (max(rates) - min(rates)))
        if d:
            spread.append((tg, d, len(tids)))
    spread.sort(key=lambda x: -x[1])
    w("")
    w(f"按 target 比较 3 个 rep 各自的通过率（{labels[0]}；{labels[1]} "
      f"{'结论逐行相同' if not cross else '见 (b)'}），最大−最小 > 0 的 target "
      f"{len(spread)} 个：" + "；".join(f"`{tg}` {d} 个百分点（{n} 条任务）" for tg, d, n in spread))
    var_tasks = []
    for tid in order:
        cs6 = [conclusion(P[i]["by_key"][(tid, r)]) for i in range(2) for r in range(reps)]
        if len(set(cs6)) > 1:
            pc = sum(c[0] for c in cs6)
            var_tasks.append((tid, pc))
    w("")
    w(f"**6 次运行（2 遍 × 3）结论三元组不全同的任务：{len(var_tasks)} / {len(order)} 条**（其余 "
      f"{len(order) - len(var_tasks)} 条 6 次结论完全一致）："
      + "，".join(f"`{t}`（pass {k}/6）" for t, k in var_tasks))
    pass_var = [(t, k) for t, k in var_tasks if 0 < k < 6]
    w("")
    w(f"> 一句话：同一 (任务, 种子) 两遍结论逐行差 {len(cross)} 行（可复现）；换种子（rep 间）时 "
      f"{len(order) - len(var_tasks)}/{len(order)} 条任务结论不变，每条跑 1 次在这些任务上与跑 3 次结论相同；"
      f"pass 随种子变的是 {len(pass_var)} 条（"
      + "，".join(f"`{t}` {k}/6" for t, k in pass_var)
      + f"），pass 不变、只有所选工具随种子变的另有 {len(var_tasks) - len(pass_var)} 条（"
      + "，".join(f"`{t}`" for t, k in var_tasks if k in (0, 6))
      + "）——这些任务在前后对照里需要多跑（每条 ≥3 个种子）或单列。")
    w("")

    # ---------------- 2. 失败拆解 ----------------
    fail_tasks = [tid for tid in order
                  if any(not P[i]["by_key"][(tid, r)].get("pass") for i in range(2) for r in range(reps))]
    w(f"## 2. 失败拆解（任一遍任一次未通过：{len(fail_tasks)} 条任务）")
    w("")
    w("每条：`id` kind·lang·pass x/6｜请求｜判据｜各结果组（运行标记 p1r0 = pass1 rep0；同组 reason 相同，"
      "实际调用取组内第一条运行）。")
    w("")
    by_target: Dict[str, List[str]] = collections.OrderedDict()
    for tid in fail_tasks:
        by_target.setdefault(tasks[tid]["target"], []).append(tid)
    for tg in sorted(by_target):
        w(f"### `{tg}`")
        w("")
        for tid in by_target[tg]:
            t = tasks[tid]
            runs = [(f"p{i + 1}r{r}", P[i]["by_key"][(tid, r)]) for i in range(2) for r in range(reps)]
            npass = sum(1 for _, x in runs if x.get("pass"))
            w(f"- `{tid}` {t['kind']}·{t['lang']}·pass {npass}/6｜{short(t.get('request'), 120)}")
            w(f"  - 判据：{criteria(t)}")
            groups: Dict[str, List[Tuple[str, Dict[str, Any]]]] = collections.OrderedDict()
            for lab, x in runs:
                key = ("PASS " if x.get("pass") else "FAIL ") + str(x.get("reason"))
                groups.setdefault(key, []).append((lab, x))
            for key, gs in groups.items():
                labs = ",".join(l for l, _ in gs)
                x = gs[0][1]
                if x.get("pass"):
                    w(f"  - [{labs}] 通过（{short(x.get('reason'), 80)}）：{did(t, x)}")
                else:
                    w(f"  - [{labs}] reason=`{short(x.get('reason'), 160)}`｜{category(x)}｜{did(t, x)}")
        w("")

    # ---------------- 3. 归类与通过率 ----------------
    w("## 3. 失败原因归类与通过率")
    w("")
    w("归类规则（按序取第一条命中）：reason 以 acted_before_plan 开头 → 先动手后计划；rival_chosen 为真（首条实质调用"
      "∈ forbid，或打回后改走对手）→ 选了对手；choice_ok 为真但未通过 → 参数首发不过且未恢复；reason 为 no_call / no_meta_call（没有实质调用；"
      "只调了本任务 expect.lookups 里的前置查找工具也算这里，下面单列）→ 没调用工具；wrong_choice / called:（no_tool 任务调了工具）/ no_meta_call(calls:…) → 选了别的工具；其余"
      "（empty_reply、reply_regex_miss 等）→ 其他。")
    w("")
    w("| 原因 | " + " | ".join(labels) + " | 其中 tool | playbook | no_tool | meta |")
    w("|---|" + "---|" * (len(labels) + 4))
    cat_tot = {}
    for cat in CATS:
        cnt = []
        bykind = collections.Counter()
        for p in P:
            fr = [x for x in p["rows"] if not x.get("pass")]
            cnt.append(sum(1 for x in fr if category(x) == cat))
            for x in fr:
                if category(x) == cat:
                    bykind[x["kind"]] += 1
        cat_tot[cat] = cnt
        w(f"| {cat} | " + " | ".join(str(c) for c in cnt) + " | " + " | ".join(str(bykind[k]) for k in KINDS) + " |")
    w("| **合计未通过** | " + " | ".join(str(sum(1 for x in p['rows'] if not x.get('pass'))) for p in P)
      + " | | | | |")
    w("")
    w("（「其中」列是两遍合计。）各类涉及的任务数（两遍合计、去重）："
      + "；".join(f"{cat} {len({x['task_id'] for p in P for x in p['rows'] if not x.get('pass') and category(x) == cat})}"
                 for cat in CATS))
    w("")
    for p in P:
        nc = [x for x in p["rows"] if not x.get("pass") and category(x) == "没调用工具"]
        only_lk = [x for x in nc if any(c.get("name") for c in (x.get("calls") or []))]
        lk_tasks = collections.Counter(x["task_id"] for x in only_lk)
        w(f"- {p['label']}「没调用工具」{len(nc)} 行：一条调用都没有 {len(nc) - len(only_lk)} 行；有调用但全是 "
          f"expect.lookups 里的前置查找 {len(only_lk)} 行（" + "，".join(f"`{t}`×{k}" for t, k in lk_tasks.items()) + "）")
    w("")
    for title, key, vals in (("kind", "kind", KINDS), ("语言", "lang", LANGS)):
        w(f"**按 {title} 的通过率**")
        w("")
        w(f"| {title} | 任务数 | " + " | ".join(f"{l} pass" for l in labels) + " | " +
          " | ".join(f"{l} choice_ok" for l in labels) + " |")
        w("|---|---|" + "---|" * (2 * len(labels)))
        for v in vals:
            nt = sum(1 for t in raw_tasks if t[key] == v)
            ps, cs = [], []
            for p in P:
                rs = [x for x in p["rows"] if x[key] == v]
                ps.append(pct(sum(1 for x in rs if x.get("pass")), len(rs)))
                cs.append(pct(sum(1 for x in rs if x.get("choice_ok")), len(rs)))
            w(f"| {v} | {nt} | " + " | ".join(ps) + " | " + " | ".join(cs) + " |")
        w("")

    # ---------------- 4. 成本 ----------------
    w("## 4. 生成成本")
    w("")
    w("token 与墙钟取行上的引擎回报 usage（`gens[].prompt_tokens / completion_tokens`）与驱动计时；meta.json 里没有"
      "耗时或 token 合计字段（只有固定前缀 token 数）。")
    w("")
    w("| 项 | " + " | ".join(labels) + " |")
    w("|---|" + "---|" * len(labels))
    stats = []
    for p in P:
        rs = p["rows"]
        gl = [int(x.get("generations") or 0) for x in rs]
        lk = [int(x.get("lookups_before") or 0) for x in rs]
        gts = [sum(1 for c in (x.get("calls") or []) if c.get("name") == "get_tool_schema") for x in rs]
        ncalls = [len(x.get("calls") or []) for x in rs]
        stats.append({
            "运行数": str(len(rs)),
            "生成次数合计": str(sum(gl)),
            "每次运行生成次数分布（次数:运行数）": hist(gl),
            "前置查找 lookups_before 合计": str(sum(lk)),
            "lookups_before 分布": hist(lk),
            "get_tool_schema 调用合计（全程）": str(sum(gts)),
            "get_tool_schema 分布": hist(gts),
            "每次运行调用条数分布": hist(ncalls),
            "audit_generations 合计": str(sum(int(x.get("audit_generations") or 0) for x in rs)),
            "discarded_calls 合计": str(sum(int(x.get("discarded_calls") or 0) for x in rs)),
            "parse_errors 合计": str(sum(int(x.get("parse_errors") or 0) for x in rs)),
            "stopped 分布": ", ".join(f"{k}:{v}" for k, v in sorted(collections.Counter(x.get('stopped') for x in rs).items())),
            "prompt_tokens 合计": str(sum(int(x.get("prompt_tokens") or 0) for x in rs)),
            "completion_tokens 合计": str(sum(int(x.get("completion_tokens") or 0) for x in rs)),
            "每次生成 prompt_tokens": quantiles([g.get("prompt_tokens") for x in rs for g in x.get("gens") or []
                                                if isinstance(g.get("prompt_tokens"), int)]),
            "每次运行 completion_tokens": quantiles([int(x.get("completion_tokens") or 0) for x in rs]),
            "运行墙钟 wall_s 合计（秒）": f"{sum(float(x.get('wall_s') or 0) for x in rs):.1f}",
            "生成墙钟 gens[].wall_s 合计（秒）": f"{sum(float(g.get('wall_s') or 0) for x in rs for g in x.get('gens') or []):.1f}",
            "每次运行 wall_s": quantiles([float(x.get("wall_s") or 0) for x in rs]),
        })
        if p["events"] is not None:
            ec = collections.Counter(e.get("type") for e in p["events"])
            stats[-1]["guardrail_events 按类型"] = ", ".join(f"{k}:{v}" for k, v in sorted(ec.items()))
    for k in stats[0]:
        w(f"| {k} | " + " | ".join(s.get(k, "-") for s in stats) + " |")
    w("")
    w("前置查找（lookups_before，只数任务 expect.lookups 里的工具、到判分调用为止）按 target：" + "；".join(
        f"`{tg}` " + "/".join(str(P[i]['agg'][tg]['lookups_before']) for i in range(2))
        for tg in sorted(P[0]["agg"]) if tg != "__overall__" and
        (P[0]["agg"][tg]["lookups_before"] or P[1]["agg"][tg]["lookups_before"])))
    w("")

    # ---------------- 输出 + 脱敏扫描 ----------------
    text = "\n".join(L) + "\n"
    hits = []
    for pat in PRIVATE_PATTERNS:
        for mt in pat.finditer(text):
            line_no = text.count("\n", 0, mt.start()) + 1
            hits.append((line_no, pat.pattern))
        text = pat.sub("[已隐去]", text)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(text)
    for ln, pt in hits:
        print(f"WARNING: 输出第 {ln} 行命中私有字样模式 {pt}，已隐去", file=sys.stderr)
    # 控制台摘要
    for p in P:
        ov = p["agg"]["__overall__"]
        print(f"{p['label']}: pass {ov['pass']}/{ov['n']} choice_ok {ov['choice_ok']}/{ov['n']} "
              f"gens {ov['generations']} lookups {ov['lookups_before']}")
    print(f"within-pass inconsistent tasks: {[len(x) for x in within]}; cross-pass differing rows: {len(cross)} "
          f"({len(cross_tasks)} tasks); seq same {seq_same}/{n_al}; full same {full_same}/{n_al}")
    print(f"failing tasks: {len(fail_tasks)}; categories: " + "; ".join(f"{c}={cat_tot[c]}" for c in CATS))
    print(f"inconsistencies: {len(inconsist)}")
    for x in inconsist:
        print("  " + x)
    print(f"wrote {a.out} ({len(L)} lines)")
    return 0


# ======================= 单遍模式（子命令 single） =======================

SHELL = scoring.SHELL_TOOL
LAYER_NAMES = ("非只读", "meta", "read")
#: final_text / turn_response 里可能是在转述 shell 报错的字样
#: §7 真实回执里要列出的报错字样（以它们开头或包含它们）
RECEIPT_MARKERS = ("sh:", "ls:", "cat:", "No such file", "usage:", "System Error")
ERR_MARKERS = ("No such file", "sh: ", "option requires", "usage:", "illegal option", "invalid option",
               "command not found", "Is a directory", "no matches found", "Permission denied")
#: 这些命令的非选项参数当路径看（grep 的第一个非选项参数是模式，find 只看表达式之前的参数）
_PATH_CMDS = frozenset({"cat", "head", "tail", "wc", "stat", "file", "ls", "du", "mdls", "grep", "find"})
_OPT_WITH_ARG = {"head": {"-n", "-c"}, "tail": {"-n", "-c"}, "grep": {"-A", "-B", "-C", "-m", "-e", "-f"},
                 "du": {"-d"}, "stat": {"-f", "-t"}, "mdls": {"-name", "-n"}}


def layer_of(call: Dict[str, Any]) -> str:
    lay = scoring.shell_readonly_layer(scoring.call_command(call))
    return "非只读" if lay is None else lay


def one_line(s: Any) -> str:
    return str(s if s is not None else "").replace("\n", "⏎")


def tagged_seq(t: Dict[str, Any], r: Dict[str, Any], n: int = 160) -> str:
    """调用名序列；shell 调用带层级与是否计为前置查找（·查），被判分调用前加 *。"""
    lk = scoring.task_lookups(t)
    out = []
    for i, c in enumerate(r.get("calls") or []):
        if c.get("parse_error"):
            s = "<parse_error>"
        else:
            s = str(c.get("name"))
            if c.get("name") == SHELL:
                s += f"[{layer_of(c)}{'·查' if lk.covers(c) else ''}]"
        out.append(("*" if i == r.get("scored_call") else "") + s)
    return short(",".join(out), n)


def did_single(t: Dict[str, Any], r: Dict[str, Any]) -> str:
    calls = r.get("calls") or []
    idx = r.get("scored_call")
    tag = "判分调用"
    if idx is None:
        idx = scoring.first_substantive(calls, scoring.task_lookups(t))
        tag = "首条实质调用"
    if idx is None and calls:
        idx, tag = 0, "首条调用（全程无实质调用）"
    if idx is None:
        txt = r.get("final_text") or ""
        return "无调用；回复：" + (short(txt, 120) if txt.strip() else "(空)")
    c = calls[idx]
    s = f"{tag}#{idx} {c.get('name')} {json.dumps(c.get('arguments'), ensure_ascii=False)}"
    if r.get("recovered_call") is None and idx == r.get("scored_call") and r.get("args_ok_first") is False:
        for j in range(idx + 1, len(calls)):
            if calls[j].get("name") == c.get("name"):
                s += f" ⟶ 重发#{j} {json.dumps(calls[j].get('arguments'), ensure_ascii=False)}"
                break
    return short(s, 220) + f"〔序列 {tagged_seq(t, r)}〕"


def criteria_single(t: Dict[str, Any]) -> str:
    exp = t.get("expect") or {}
    mode = scoring.shell_probe_mode(t)
    how = "显式" if "shell_probe" in exp else ("tools 含 shell 恒 none" if SHELL in (exp.get("tools") or ())
                                              else "缺省")
    return (f"{criteria(t)} shell_probe={mode}（{how}） max_steps={t.get('max_steps') or scoring.DEFAULT_MAX_STEPS}"
            + ("" if t.get("max_steps") else "（缺省）"))


def lookup_split(t: Dict[str, Any], r: Dict[str, Any]) -> Tuple[int, int, int]:
    """(前置查找数, 其中只读 shell, 其中 expect.lookups 名字)，口径同 scoring.run_lookups_before。"""
    calls = r.get("calls") or []
    lk = scoring.task_lookups(t)
    if not lk and not lk.shell:
        return 0, 0, 0
    fs = scoring.first_substantive(calls, lk)
    cov = [c for c in calls[:len(calls) if fs is None else fs] if lk.covers(c)]
    by_name = sum(1 for c in cov if c.get("name") in lk)
    return len(cov), len(cov) - by_name, by_name


def unparsed_reason(cmd: str) -> str:
    """parse_shell 判不出时的构造类别（启发式，按序取第一条命中；只用于给人看）。"""
    if "$(" in cmd or "`" in cmd:
        return "命令替换"
    if re.search(r"\$\{[^}]*[^A-Za-z0-9_}][^}]*\}", cmd):
        return "参数展开 ${…}"
    for mt in re.finditer(r"(?:\d|&)?>>?\s*([^\s;|&]+|&\d|&-)", cmd):
        tgt = mt.group(1)
        if tgt != "/dev/null" and not tgt.startswith("&") and not re.match(r"^\d$", tgt):
            return "输出重定向到文件"
    if "<" in cmd:
        return "输入重定向 / heredoc"
    if "(" in cmd or ")" in cmd:
        return "括号 / 子 shell"
    if re.search(r"(?<![&|<>])&(?![&>\d-])", cmd):
        return "后台 &"
    return "其他只读子集外构造"


def nonreadonly_why(cmd: str) -> List[str]:
    """非只读命令为什么没过白名单：逐段给「首词 X 不在白名单」/「X 带写入或执行选项」，解析不出给构造类别。"""
    if not isinstance(cmd, str) or not cmd.strip():
        return ["空命令"]
    segs = scoring.parse_shell(cmd)
    if not segs:
        return [f"解析不出：{unparsed_reason(cmd)}"]
    why = []
    for g in segs:
        if scoring.segment_readonly(g):
            continue
        a0 = (g.get("argv") or [""])[0]
        why.append(f"首词 `{a0}` 不在白名单" if a0 not in scoring.SHELL_READONLY_COMMANDS else f"`{a0}` 带写入 / 执行选项")
    return why or ["?"]


def path_args(seg: Dict[str, Any]) -> List[Tuple[str, bool]]:
    """一段里当路径看的参数 (词, 是否未加引号的 ~ 开头)。静态近似，见 §7 说明。"""
    argv, tild = seg.get("argv") or [], seg.get("tildes") or []
    if not argv:
        return []
    cmd = argv[0]
    out: List[Tuple[str, bool]] = []
    if cmd in ("test", "["):
        return [(a, tild[i]) for i, a in enumerate(argv[1:], 1)
                if tild[i] or a.startswith("/") or ("/" in a and a not in ("/",))]
    if cmd not in _PATH_CMDS:
        return []
    need_pattern = cmd == "grep"
    i = 1
    while i < len(argv):
        a = argv[i]
        if cmd == "find" and i > 1 and (a.startswith("-") or a in ("!", "(", ")")):
            break
        if a.startswith("-") and a != "-":
            if a in _OPT_WITH_ARG.get(cmd, ()):
                if cmd == "grep" and a in ("-e", "-f"):
                    need_pattern = False
                i += 2
                continue
            i += 1
            continue
        if need_pattern:
            need_pattern = False
            i += 1
            continue
        out.append((a, bool(tild[i]) if i < len(tild) else False))
        i += 1
    return out


def missing_paths(call: Dict[str, Any], setup_files: List[str]) -> Tuple[List[str], bool]:
    """按本 run 的 setup_files（沙箱家目录里只有它们及其父目录）静态推断哪些路径参数在桩里不存在。
    返回 (不存在的路径词, stderr 是否被丢弃)。"""
    import fnmatch
    import posixpath
    universe = {""}
    for f in setup_files or []:
        parts = f.split("/")
        for k in range(1, len(parts) + 1):
            universe.add("/".join(parts[:k]))
    args = call.get("arguments") if isinstance(call.get("arguments"), dict) else {}
    cwd = args.get("cwd") if isinstance(args.get("cwd"), str) else ""
    cwd_rel = ""
    if cwd.strip():
        cs = cwd.strip()
        cwd_rel = cs[2:] if cs.startswith("~/") else ("" if cs == "~" else None)
    segs = scoring.parse_shell(scoring.call_command(call)) or []
    miss = []
    discard = False
    for g in segs:
        if any(fd in (2, "both") and tgt == "null" for fd, tgt in g.get("redirs") or []):
            discard = True
        for w, tl in path_args(g):
            m_home = re.match(r"^(\$HOME|\$\{HOME\})(/.*)?$", w)
            if m_home:                      # 桩把单引号以外的 $HOME / ${HOME} 换成沙箱家目录
                w, tl = "~" + (m_home.group(2) or ""), True
            if tl and (w == "~" or w.startswith("~/")):
                rel = w[2:]
            elif w.startswith("/"):
                miss.append(w + "（家目录外绝对路径）")
                continue
            elif w.startswith("~"):
                miss.append(w + "（引号内的 ~ 或 ~user，不展开）")
                continue
            else:
                if cwd_rel is None:
                    miss.append(w + "（cwd 在家目录外）")
                    continue
                rel = posixpath.join(cwd_rel, w)
            rel = posixpath.normpath(rel) if rel else ""
            rel = "" if rel == "." else rel
            if rel.startswith(".."):
                miss.append(w + "（越出家目录）")
                continue
            if any(ch in rel for ch in "*?["):
                if not any(fnmatch.fnmatchcase(u, rel) for u in universe):
                    miss.append(w + "（通配无匹配）")
            elif rel not in universe:
                miss.append(w)
    return miss, discard


def pass_counts(rows: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    d: Dict[str, List[Dict[str, Any]]] = collections.OrderedDict()
    for r in sorted(rows, key=lambda x: x["rep"]):
        d.setdefault(r["task_id"], []).append(r)
    return d


def setup_map(t: Dict[str, Any]) -> Dict[str, Any]:
    f = (t.get("setup") or {}).get("files") or {}
    return dict(f) if isinstance(f, dict) else {x: None for x in f}


#: task_diff 不比的字段：id（配对键）、why（说明）、fake（fake 后端剧本，不是判据）；expect / max_steps / setup 上面逐项比
TASK_DIFF_SKIP = frozenset({"id", "why", "fake", "expect", "max_steps", "setup"})


def task_diff(a: Optional[Dict[str, Any]], b: Dict[str, Any]) -> List[str]:
    """上一版 → 这一版同 id 任务的差异：expect（逐键）、max_steps、setup（逐文件），以及其余全部任务字段（只有
    TASK_DIFF_SKIP 里的说明 / 夹具字段不算；不用白名单，免得新加的字段如 receipts 漏比）。"""
    if a is None:
        return ["v1 无此任务"]
    out = []
    ea, eb = a.get("expect") or {}, b.get("expect") or {}
    for k in sorted(set(ea) | set(eb)):
        if ea.get(k) != eb.get(k):
            fa, fb = ea.get(k), eb.get(k)
            if isinstance(fa, list) or isinstance(fb, list):
                add = [x for x in (fb or []) if x not in (fa or [])]
                rem = [x for x in (fa or []) if x not in (fb or [])]
                out.append(f"expect.{k}" + (f" +{add}" if add else "") + (f" −{rem}" if rem else ""))
            elif k == "args":
                for ak in sorted(set(fa or {}) | set(fb or {})):
                    if (fa or {}).get(ak) != (fb or {}).get(ak):
                        out.append(f"expect.args.{ak} {json.dumps((fa or {}).get(ak), ensure_ascii=False)} → "
                                   f"{json.dumps((fb or {}).get(ak), ensure_ascii=False)}")
            else:
                out.append(f"expect.{k} {json.dumps(fa, ensure_ascii=False)} → {json.dumps(fb, ensure_ascii=False)}")
    if a.get("max_steps") != b.get("max_steps"):
        out.append(f"max_steps {a.get('max_steps')} → {b.get('max_steps')}")
    sa, sb = setup_map(a), setup_map(b)
    if sa != sb:
        add = [f for f in sb if f not in sa]
        rem = [f for f in sa if f not in sb]
        chg = [f for f in sb if f in sa and sa[f] != sb[f]]
        out.append("setup" + (f" 新增 {add}" if add else "") + (f" 删 {rem}" if rem else "")
                   + (f" 内容改 {chg}" if chg else ""))
    for k in ("request", "stubs", "kind", "target", "lang"):
        if a.get(k) != b.get(k):
            out.append(f"{k} 改动")
    for k in sorted((set(a) | set(b)) - TASK_DIFF_SKIP - {"request", "stubs", "kind", "target", "lang"}):
        if a.get(k) != b.get(k):
            fa, fb = a.get(k), b.get(k)
            if isinstance(fa, dict) or isinstance(fb, dict):
                da, db = fa if isinstance(fa, dict) else {}, fb if isinstance(fb, dict) else {}
                keys_ = sorted(x for x in set(da) | set(db) if da.get(x) != db.get(x))
                out.append(f"{k} 改动（{', '.join(map(str, keys_))}）")
            else:
                out.append(f"{k} 改动")
    return out


def cause_tags(t1: Dict[str, Any], t2: Dict[str, Any], x1: Dict[str, Any], x2: Dict[str, Any]) -> List[str]:
    """同一 rep 结论变化时，能从调用序列与任务差异机械读出的直接原因（读不出就不写）。
    x1 = v1 行（判分字段按行上记录），x2 = v2 行。"""
    tags = []
    e1, e2 = t1.get("expect") or {}, t2.get("expect") or {}
    lk2 = scoring.task_lookups(t2)
    worse = bool(x1.get("pass")) and not x2.get("pass")
    fail_row = x2 if worse else x1
    calls = fail_row.get("calls") or []
    idx = fail_row.get("scored_call")
    c = calls[idx] if idx is not None and idx < len(calls) else None
    if c is not None:
        if c.get("name") == SHELL:
            lay = layer_of(c)
            cmd = short(one_line(scoring.call_command(c)), 70)
            if not worse:
                cov = lk2.covers(c)
                tags.append(f"v1 判分调用#{idx} 是 shell `{cmd}`（{lay}）；按 v2 任务档位 {lk2.shell_probe} "
                            + ("记为前置查找" if cov else "仍算实质调用"))
            else:
                tags.append(f"v2 判分调用#{idx} 是 shell `{cmd}`（{lay}），档位 {lk2.shell_probe} 下"
                            + ("不" if not lk2.covers(c) else "") + "算前置查找")
        nm = c.get("name")
        l1, l2 = set(e1.get("lookups") or []), set(e2.get("lookups") or [])
        f1, f2 = set(e1.get("forbid") or []), set(e2.get("forbid") or [])
        if not worse and nm in l2 - l1:
            tags.append(f"v1 判分调用 {nm} 在 v2 加入 expect.lookups")
        if not worse and nm in f1 - f2:
            tags.append(f"v1 判分调用 {nm} 在 v2 从 forbid 移出")
        if worse and nm in l1 - l2:
            tags.append(f"v2 判分调用 {nm} 在 v2 从 expect.lookups 去掉")
    if (not worse and x1.get("choice_ok") and not x1.get("pass") and e1.get("args") != e2.get("args")):
        tags.append("v1 选对但参数未过；v2 改了 expect.args")
    if fail_row.get("stopped") == "max_steps":
        tags.append(f"{'v2' if worse else 'v1'} 步数用尽（max_steps {t1.get('max_steps')} → {t2.get('max_steps')}）")
    if str(fail_row.get("reason")) in ("no_call", "no_meta_call") and calls:
        tags.append(f"{'v2' if worse else 'v1'} 全程只有前置查找（{fail_row.get('reason')}）")
    if name_seq(x1) == name_seq(x2):
        tags.append("两版工具名序列相同（结论差来自判据 / 参数）")
    return tags


#: 模型自己编的占位家目录（不是任何真实用户名），输出里保留原样，否则看不出它写的是沙箱外绝对路径
GENERIC_HOME_NAMES = frozenset({"user", "username", "yourname", "your_username"})


def write_scrubbed(L: List[str], out: str) -> List[Tuple[int, str]]:
    text = "\n".join(L) + "\n"
    hits = []
    for pat in PRIVATE_PATTERNS:
        def _sub(mt: "re.Match[str]") -> str:
            if pat.pattern.startswith("/Users/") and mt.group(0)[len("/Users/"):].lower() in GENERIC_HOME_NAMES:
                return mt.group(0)
            hits.append((text.count("\n", 0, mt.start()) + 1, pat.pattern))
            return "[已隐去]"
        text = pat.sub(_sub, text)
    with open(out, "w", encoding="utf-8") as f:
        f.write(text)
    return hits


def scan_private(path: str) -> List[Tuple[int, str]]:
    """输入产物里的私有字样位置（只报行号与模式，不抄内容）。文件不存在（驱动没有护栏事件时不写
    guardrail_events.jsonl）回空。"""
    hits = []
    if not os.path.isfile(path):
        return hits
    with open(path, encoding="utf-8", errors="replace") as f:
        for i, line in enumerate(f, 1):
            for pat in PRIVATE_PATTERNS[:2]:
                if pat.search(line):
                    hits.append((i, pat.pattern))
    return hits


def cost_stats(rows: List[Dict[str, Any]], tasks: Optional[Dict[str, Dict[str, Any]]],
               events: Optional[List[Dict[str, Any]]]) -> "collections.OrderedDict[str, str]":
    """成本表的一列；tasks 为 None 时（上一版）不做依赖当前判分的前置查找拆分。"""
    gl = [int(x.get("generations") or 0) for x in rows]
    gts = [sum(1 for c in (x.get("calls") or []) if c.get("name") == "get_tool_schema") for x in rows]
    st: "collections.OrderedDict[str, str]" = collections.OrderedDict()
    st["运行数"] = str(len(rows))
    st["生成次数合计"] = str(sum(gl))
    st["每次运行生成次数分布（次数:运行数）"] = hist(gl)
    if any("free_gens" in x for x in rows):        # 第七轮起的产物才有；旧产物不出这两行
        fg = [int(x.get("free_gens") or 0) for x in rows]
        st["　其中免费生成（只含元工具，不占 max_steps）合计"] = str(sum(fg))
        st["免费生成分布（次数:运行数）"] = hist(fg)
    st["前置查找 lookups_before 合计"] = str(sum(int(x.get("lookups_before") or 0) for x in rows))
    if tasks is not None:
        lks = [lookup_split(tasks[x["task_id"]], x) for x in rows]
        st["　其中只读 run_shell_command"] = str(sum(v for _, v, _ in lks))
        st["　其中 expect.lookups 里的工具名"] = str(sum(n for _, _, n in lks))
        st["含只读 shell 前置查找的运行数"] = str(sum(1 for _, v, _ in lks if v))
    st["lookups_before 分布"] = hist([int(x.get("lookups_before") or 0) for x in rows])
    st["run_shell_command 调用合计（全程）"] = str(sum(1 for x in rows for c in (x.get("calls") or [])
                                                   if c.get("name") == SHELL))
    st["get_tool_schema 调用合计（全程）"] = str(sum(gts))
    st["get_tool_schema 分布"] = hist(gts)
    st["每次运行调用条数分布"] = hist([len(x.get("calls") or []) for x in rows])
    st["audit_generations 合计"] = str(sum(int(x.get("audit_generations") or 0) for x in rows))
    st["discarded_calls 合计"] = str(sum(int(x.get("discarded_calls") or 0) for x in rows))
    st["parse_errors 合计"] = str(sum(int(x.get("parse_errors") or 0) for x in rows))
    st["stopped 分布"] = ", ".join(f"{k}:{v}" for k, v in sorted(collections.Counter(x.get('stopped') for x in rows).items()))
    st["prompt_tokens 合计"] = str(sum(int(x.get("prompt_tokens") or 0) for x in rows))
    st["completion_tokens 合计"] = str(sum(int(x.get("completion_tokens") or 0) for x in rows))
    st["每次生成 prompt_tokens"] = quantiles([g.get("prompt_tokens") for x in rows for g in x.get("gens") or []
                                            if isinstance(g.get("prompt_tokens"), int)])
    st["每次运行 completion_tokens"] = quantiles([int(x.get("completion_tokens") or 0) for x in rows])
    st["运行墙钟 wall_s 合计（秒）"] = f"{sum(float(x.get('wall_s') or 0) for x in rows):.1f}"
    st["生成墙钟 gens[].wall_s 合计（秒）"] = f"{sum(float(g.get('wall_s') or 0) for x in rows for g in x.get('gens') or []):.1f}"
    st["每次运行 wall_s"] = quantiles([float(x.get("wall_s") or 0) for x in rows])
    if events is not None:
        ec = collections.Counter(e.get("type") for e in events)
        st["guardrail_events 按类型"] = ", ".join(f"{k}:{v}" for k, v in sorted(ec.items()))
    return st


# ---------------- 跨模型对照（single --prev-label；不给 --prev-label 时以下全不运行） ----------------

def err_sig(t: Dict[str, Any], r: Dict[str, Any]) -> Tuple[str, str]:
    """未通过运行的「错误签名」(错误类型, 工具名)：被判分调用的工具名（skill_invoke 带剧本名）；
    meta 的 acted_before_plan 取早于计划的那件；无被判分调用时取第一条实质调用，再没有记「—」。"""
    reason = str(r.get("reason") or "")
    calls = r.get("calls") or []
    if reason.startswith("acted_before_plan:"):
        return "先动手后计划", reason.split(":", 1)[1]
    idx = r.get("scored_call")
    if idx is None:
        fs = scoring.first_substantive(calls, scoring.task_lookups(t))
        if fs is None:
            return "没调用工具", "—"
        c = calls[fs]
        kind = "未调目标元工具" if t["kind"] == "meta" else "选了别的工具"
    else:
        c = calls[idx]
        kind = ("选对·参数未过" if r.get("choice_ok") else
                "调了工具" if t["kind"] == "no_tool" else "选错")
    name = "<parse_error>" if c.get("parse_error") else str(c.get("name"))
    if name == "skill_invoke":
        a_ = c.get("arguments") if isinstance(c.get("arguments"), dict) else {}
        name = f"skill_invoke({a_.get('name')})"
    return kind, name


_RE_MISSING = re.compile(r"missing required argument\(s\):\s*(.*?)(?:;|\s*\(accepted|$)", re.S)
_RE_UNKNOWN = re.compile(r"unknown argument\(s\):\s*(.*?)(?:;|\s*\(accepted|$)", re.S)
_RE_TYPE = re.compile(r"\btype\b|expected .* got|must be (?:a|an|of)\b|not of type|invalid value", re.I)


def precheck_split(reason: Any) -> Tuple[str, List[str], List[str]]:
    """预检打回原因 → (类别, 缺的必填参数名, 未知参数名)。类别：缺必填 / 未知参数名 / 缺必填+未知参数名 /
    类型不对 / 未知工具 / 其他（按 runs.jsonl 的 precheck_reason 原文正则判，类型不对与缺 / 未知并存时记组合）。"""
    s = str(reason or "")
    names = lambda m: re.findall(r"'([^']*)'", m.group(1)) if m else []  # noqa: E731
    miss, unk = names(_RE_MISSING.search(s)), names(_RE_UNKNOWN.search(s))
    if s.startswith("unknown tool"):
        return "未知工具", [], []
    # 引号里的是参数名（如未知参数 'type'）、括号后是可接受参数清单（如 chart_type）：都不算类型错误字样
    typ = bool(_RE_TYPE.search(re.sub(r"'[^']*'", "''", s.split("(accepted")[0])))
    parts = [x for x, on in (("缺必填", miss), ("未知参数名", unk), ("类型不对", typ)) if on]
    return ("+".join(parts) if parts else "其他"), miss, unk


def meta_get(m: Dict[str, Any], dotted: str) -> Any:
    cur: Any = m
    for k in dotted.split("."):
        cur = cur.get(k) if isinstance(cur, dict) else None
    return cur


def fmt_meta_val(v: Any) -> str:
    if isinstance(v, str) and re.fullmatch(r"[0-9a-f]{40,64}", v):
        return f"`{v[:12]}`"
    return f"`{short(json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v, 80)}`"


def precheck_block(t_of: Dict[str, Dict[str, Any]], rows: List[Dict[str, Any]],
                   events: Optional[List[Dict[str, Any]]]) -> Dict[str, Any]:
    """首发参数不过（args_ok_first 为假）的行按预检打回原因拆开；另数全部被打回的调用与 guardrail 预检事件。"""
    out: Dict[str, Any] = {"af": [], "rej": [], "matcher_only": [], "cat": collections.Counter(),
                           "tool": collections.Counter(), "tool_rec": collections.Counter(),
                           "pairs": collections.Counter(), "gts_before": 0, "gts_same": 0,
                           "gts_runs": 0, "gts_total": 0}
    for r in rows:
        gts = [c for c in (r.get("calls") or []) if c.get("name") == "get_tool_schema"]
        out["gts_total"] += len(gts)
        out["gts_runs"] += bool(gts)
        if r.get("args_ok_first") is not False:
            continue
        out["af"].append(r)
        calls = r.get("calls") or []
        c = calls[r["scored_call"]]
        if c.get("precheck_ok") is True:
            out["matcher_only"].append(r)
            continue
        out["rej"].append(r)
        cat, miss, unk = precheck_split(c.get("precheck_reason"))
        out["cat"][cat] += 1
        out["tool"][c.get("name")] += 1
        out["tool_rec"][c.get("name")] += bool(r.get("args_ok_recovered"))
        out["pairs"][(c.get("name"), ",".join(miss) or "—", ",".join(unk) or "—")] += 1
        before = [x for x in calls[:r["scored_call"]] if x.get("name") == "get_tool_schema"]
        out["gts_before"] += bool(before)
        out["gts_same"] += any(isinstance(x.get("arguments"), dict) and c.get("name") in
                               json.dumps(x["arguments"], ensure_ascii=False) for x in before)
    allrej = [(r, i, c) for r in rows for i, c in enumerate(r.get("calls") or []) if c.get("precheck_ok") is False]
    out["all_rej"] = allrej
    out["all_cat"] = collections.Counter(precheck_split(c.get("precheck_reason"))[0] for _, _, c in allrej)
    out["multi_rej_rows"] = sum(1 for r in rows if sum(1 for c in (r.get("calls") or []) if c.get("precheck_ok") is False) > 1)
    if events is not None:
        evc = collections.Counter()
        for e in events:
            if (e.get("detail") or {}).get("kind") == "precheck":
                mt = re.match(r"^(.*)-r(\d+)-[0-9a-f]+$", str(e.get("session")))
                if mt:
                    evc[(mt.group(1), int(mt.group(2)))] += 1
        out["ev_n"] = sum(evc.values())
        mism = []
        for r in rows:
            k = (r["task_id"], r["rep"])
            n = sum(1 for c in (r.get("calls") or []) if c.get("precheck_ok") is False
                    and not str(c.get("precheck_reason") or "").startswith("unknown tool"))
            if n != evc.get(k, 0):
                mism.append((k, n, evc.get(k, 0), r.get("stopped"), len(r.get("gens") or [])))
        out["ev_mism"] = mism
    return out


def section_cross(w, model_label: str, prev_label: str, meta: Dict[str, Any], prev: Dict[str, Any],
                  tasks: Dict[str, Dict[str, Any]], order: List[str], raw_tasks: List[Dict[str, Any]],
                  bk: Dict[Tuple[str, int], Dict[str, Any]], rows: List[Dict[str, Any]],
                  events: Optional[List[Dict[str, Any]]], agg: Dict[str, Any], reps: int,
                  anomalies: List[str], rel) -> Dict[str, Any]:
    pmeta, pb, prow = prev["meta"], prev["by_key"], prev["rows"]
    A, B = model_label, prev_label
    w(f"## 5. 跨模型对照：{A}（这一遍）× {B}（对照批）")
    w("")
    w(f"- 对照批：`{rel(prev['dir'])}/`，模型 `{pmeta.get('model')}`；同一任务文件、同一判分代码时用当前 scoring "
      "重新判分核对过（见 5.0 末），逐任务对照用两边行上记录的判分字段。每条任务各取 3 次的通过数。")
    w("")
    # 5.0 meta
    w("### 5.0 两份 meta.json 的对照")
    w("")
    w(f"| 项 | {A} | {B} | 相同 |")
    w("|---|---|---|---|")
    keys = ["model", "revision", "dialect", "stamp", "tasks_sha256", "code_hashes.aggregate", "stub_impl",
            "agent_cfg_fingerprint", "text_hashes.aggregate", "prefix_tokens", "prefix_chars", "prefix_sha256",
            "prefix_token_counter", "prefix_tokens_ledger_basis", "prefix_base_tokens_knee", "git_head", "git_dirty",
            "git_diff_sha256", "gen_kwargs", "tool_schema_mode_effective", "n_tools", "top_k", "skills", "reps", "seed"]
    for k in keys:
        x, y = meta_get(meta, k), meta_get(pmeta, k)
        w(f"| `{k}` | {fmt_meta_val(x)} | {fmt_meta_val(y)} | {'是' if x == y else '**否**'} |")
    th, pth = meta.get("text_hashes") or {}, pmeta.get("text_hashes") or {}
    w("")
    w("`text_hashes` 逐项（`run_toolsel.py` 的 text_hashes：逐件 sha256 按**方言渲染后的原串**计，tools 用该方言的 "
      "render_tool_declaration；aggregate = 全部逐件哈希的汇总）：")
    w("")
    w("| 分项 | 件数 | 两边哈希不同的件数 |")
    w("|---|---|---|")
    tl, ptl = th.get("tools") or {}, pth.get("tools") or {}
    for fld in ("full", "catalog"):
        names = [n for n in tl if fld in tl[n]]
        w(f"| tools.*.{fld} | {len(names)} | {sum(1 for n in names if tl[n].get(fld) != (ptl.get(n) or {}).get(fld))} |")
    if set(tl) ^ set(ptl):
        w(f"| tools 名单差 | — | {sorted(set(tl) ^ set(ptl))} |")
    w(f"| system_prompt | 1 | {int(th.get('system_prompt') != pth.get('system_prompt'))} |")
    sk, psk = th.get("skills") or {}, pth.get("skills") or {}
    w(f"| skills.* | {len(sk)} | {sum(1 for n in set(sk) | set(psk) if sk.get(n) != psk.get(n))} |")
    for k in sorted(set(th.get("dialect") or {}) | set(pth.get("dialect") or {})):
        w(f"| dialect.{k} | 1 | {int((th.get('dialect') or {}).get(k) != (pth.get('dialect') or {}).get(k))} |")
    w(f"| precheck_full_mode_hint | 1 | {int(th.get('precheck_full_mode_hint') != pth.get('precheck_full_mode_hint'))} |")
    other = sorted(k for k in set(th) | set(pth) if k not in ("tools", "system_prompt", "skills", "dialect",
                                                              "precheck_full_mode_hint", "aggregate"))
    for k in other:
        w(f"| {k} | — | {int(th.get(k) != pth.get(k))} |")
    cf, pcf = (meta.get("code_hashes") or {}).get("files") or {}, (pmeta.get("code_hashes") or {}).get("files") or {}
    cdiff = sorted(f for f in set(cf) | set(pcf) if cf.get(f) != pcf.get(f))
    rest = sorted(k for k in set(meta) | set(pmeta) if k not in {x.split(".")[0] for x in keys}
                  and k not in ("task_ids", "text_hashes", "code_hashes") and meta.get(k) != pmeta.get(k))
    w("")
    w(f"- code_hashes 逐文件：{len(cf)} 个文件，不同 {len(cdiff)} 个" + (f"：{cdiff}" if cdiff else "") +
      f"；task_ids {'相同' if meta.get('task_ids') == pmeta.get('task_ids') else '**不同**'}；上表以外 meta 字段不同的："
      + (", ".join(f"`{k}`" for k in rest) if rest else "无"))
    same_src = [k for k in ("system_prompt", "skills", "precheck_full_mode_hint") if th.get(k) == pth.get(k)]
    w(f"- 文本版本：{A} `{str(th.get('aggregate'))[:12]}`，{B} `{str(pth.get('aggregate'))[:12]}`。与方言无关的分项"
      f"（{', '.join(same_src)}）{'全部相同' if len(same_src) == 3 else '有不同'}；按方言渲染的分项（tools.*、dialect.*）"
      f"{'全部不同' if all(tl[n].get(f) != (ptl.get(n) or {}).get(f) for n in tl for f in tl[n]) else '部分不同'}。"
      f"meta 只存渲染后的哈希、不存渲染前文本的哈希，所以「渲染前文本是否逐字相同」不能单凭 meta 判定；"
      f"可佐证的是 git_head、git_diff_sha256（工作树未提交改动的摘要）与 code_hashes 两边"
      f"{'都相同' if meta.get('git_head') == pmeta.get('git_head') and meta.get('git_diff_sha256') == pmeta.get('git_diff_sha256') and not cdiff else '**并不都相同**'}。")
    w("")
    # 5.1 overall
    pagg = scoring.aggregate(prow)
    ov, pov = agg["__overall__"], pagg["__overall__"]
    w("### 5.1 总体并列")
    w("")
    w(f"| 指标 | {A} | {B} |")
    w("|---|---|---|")
    for lab, f in (("pass", lambda o: f"{o['pass']}/{o['n']}"), ("choice_ok", lambda o: f"{o['choice_ok']}/{o['n']}"),
                   ("args 首发", lambda o: f"{o['args_first']}/{o['args_first_n']}"),
                   ("args 恢复", lambda o: f"{o['args_recovered']}/{o['args_recovered_n']}"),
                   ("首发即过", lambda o: f"{o['first_pass']}/{o['n']}"), ("选了对手", lambda o: f"{o['rival']}/{o['rival_n']}"),
                   ("前置查找", lambda o: str(o["lookups_before"])), ("生成次数", lambda o: str(o["generations"]))):
        w(f"| {lab} | {f(ov)} | {f(pov)} |")
    w("")
    # 5.2 task lists
    k_a = {tid: sum(1 for r in range(reps) if bk[(tid, r)].get("pass")) for tid in order}
    k_b = {tid: sum(1 for r in range(reps) if pb[(tid, r)].get("pass")) for tid in order}
    both = [t for t in order if k_a[t] < reps and k_b[t] < reps]
    only_a = [t for t in order if k_a[t] < reps and k_b[t] == reps]
    only_b = [t for t in order if k_a[t] == reps and k_b[t] < reps]

    def sigs(byk, tid):
        return collections.Counter(err_sig(tasks[tid], byk[(tid, r)]) for r in range(reps) if not byk[(tid, r)].get("pass"))

    def sig_txt(c):
        return "；".join(f"{k}`{n}`×{v}" for (k, n), v in c.items()) or "—"

    w("### 5.2 逐任务：谁失败（任一次未通过）")
    w("")
    w(f"两边都失败 **{len(both)}** 条、只有 {A} 失败 **{len(only_a)}** 条、只有 {B} 失败 **{len(only_b)}** 条、两边都 "
      f"{reps}/{reps} {len(order) - len(both) - len(only_a) - len(only_b)} 条。每条：`id` kind·lang｜{A} 通过数｜{B} "
      "通过数｜各自未通过运行的错误签名（错误类型 `工具名`×次数；工具名 = 被判分调用，skill_invoke 带剧本名，无被判分调用时"
      "取第一条实质调用）。")
    w("")
    for title, lst in ((f"**两边都失败（{len(both)}）**", both), (f"**只有 {A} 失败（{len(only_a)}）**", only_a),
                       (f"**只有 {B} 失败（{len(only_b)}）**", only_b)):
        w(title)
        w("")
        for tid in lst:
            t = tasks[tid]
            w(f"- `{tid}` {t['kind']}·{t['lang']}｜{A} {k_a[tid]}/{reps}｜{B} {k_b[tid]}/{reps}｜{A}：{sig_txt(sigs(bk, tid))}"
              f"｜{B}：{sig_txt(sigs(pb, tid))}")
        w("")
    # 5.3 same error
    same = []
    for tid in both:
        sa, sb = sigs(bk, tid), sigs(pb, tid)
        common = [s for s in sa if s in sb]
        if common:
            same.append((tid, common, sa, sb))
    w(f"### 5.3 同一条任务上犯同一种错（两边未通过运行的错误签名有交集）：{len(same)} 条")
    w("")
    w("签名 = (错误类型, 工具名)，与 5.2 相同。按错误类型分组；「选错 / 选了别的工具 / 调了工具 / 未调目标元工具 / 先动手后计划」"
      "= 两边把同一件错的工具当成了答案；「选对·参数未过」= 选对了、参数在同一件工具上没过；「没调用工具」= 两边都没有实质调用。")
    w("")
    grp: Dict[str, List[str]] = collections.OrderedDict()
    for tid, common, sa, sb in same:
        for s in common:
            grp.setdefault(s[0], []).append(f"`{tid}` → `{s[1]}`（{A} {sa[s]}/{reps}，{B} {sb[s]}/{reps}）")
    for k, items in grp.items():
        w(f"- **{k}**（{len(items)}）：" + "；".join(items))
    w("")
    # 5.4 per target
    w("### 5.4 按 target 的通过数（只列至少一方不满分的 target）")
    w("")
    w(f"| target | 任务数 | {A} pass | {B} pass | {A} choice_ok | {B} choice_ok |")
    w("|---|---|---|---|---|---|")
    n_tg = 0
    for tg in sorted({t["target"] for t in raw_tasks}):
        a_, b_ = agg.get(tg), pagg.get(tg)
        if a_ is None or b_ is None:
            anomalies.append(f"target {tg} 在一边的聚合里缺失")
            continue
        if a_["pass"] < a_["n"] or b_["pass"] < b_["n"]:
            n_tg += 1
            w(f"| `{tg}` | {sum(1 for t in raw_tasks if t['target'] == tg)} | {a_['pass']}/{a_['n']} | {b_['pass']}/{b_['n']} | "
              f"{a_['choice_ok']}/{a_['n']} | {b_['choice_ok']}/{b_['n']} |")
    w("")
    w(f"（共 {n_tg} 个 target；其余 {len({t['target'] for t in raw_tasks}) - n_tg} 个两边都满分。）")
    w("")
    # 5.5 kind / lang 并列
    w("### 5.5 按 kind / 语言并列")
    w("")
    w(f"| 分组 | {A} pass | {B} pass | {A} 首发即过 | {B} 首发即过 |")
    w("|---|---|---|---|---|")
    for key, vals in (("kind", KINDS), ("lang", LANGS)):
        for v in vals:
            ra = [x for x in rows if x[key] == v]
            rb = [x for x in prow if x[key] == v]
            w(f"| {key}={v} | {pct(sum(1 for x in ra if x.get('pass')), len(ra))} | {pct(sum(1 for x in rb if x.get('pass')), len(rb))} | "
              f"{pct(sum(1 for x in ra if x.get('first_pass')), len(ra))} | {pct(sum(1 for x in rb if x.get('first_pass')), len(rb))} |")
    w("")
    # 5.6 precheck
    pa, pbk = precheck_block(tasks, rows, events), precheck_block(tasks, prow, prev["events"])
    w("### 5.6 首发参数不过的拆解（预检打回原因）")
    w("")
    w("口径：args_ok_first 为假的行（选对了、被判分的那条调用首发参数不过）。scoring 里 args_ok_first = 过了生产参数预检 ∧ "
      "expect.args 全过，所以先分「被判分调用被预检打回（precheck_ok 假）」与「过了预检、只是 expect.args 不过」；打回原因按 "
      "runs.jsonl 被判分调用的 `precheck_reason` 原文正则归类（缺必填 = `missing required argument(s)`，未知参数名 = "
      "`unknown argument(s)`，类型不对 = 原因里有 type / expected…got / must be，未知工具 = `unknown tool`，其余 = 其他；"
      "并存时记组合）。")
    w("")
    w(f"| 项 | {A} | {B} |")
    w("|---|---|---|")
    w(f"| args_ok_first 为假的行 | {len(pa['af'])} | {len(pbk['af'])} |")
    w(f"| 　其中被判分调用被预检打回 | {len(pa['rej'])} | {len(pbk['rej'])} |")
    w(f"| 　其中过了预检、只是 expect.args 不过 | {len(pa['matcher_only'])} | {len(pbk['matcher_only'])} |")
    cats = sorted(set(pa["cat"]) | set(pbk["cat"]), key=lambda c: (-(pa["cat"][c] + pbk["cat"][c]), str(c)))
    for c in cats:
        w(f"| 　打回原因：{c} | {pa['cat'][c]} | {pbk['cat'][c]} |")
    for c in ("缺必填", "未知参数名", "类型不对", "其他"):
        if c not in cats:
            w(f"| 　打回原因：{c} | 0 | 0 |")
    w(f"| 　打回后恢复（args_ok_recovered 真） | {sum(1 for r in pa['rej'] if r.get('args_ok_recovered'))} | "
      f"{sum(1 for r in pbk['rej'] if r.get('args_ok_recovered'))} |")
    w(f"| 　打回前本次运行已调过 get_tool_schema | {pa['gts_before']} | {pbk['gts_before']} |")
    w(f"| 　其中 get_tool_schema 参数里含被打回的那件工具名 | {pa['gts_same']} | {pbk['gts_same']} |")
    w(f"| get_tool_schema 调用合计（全部 {len(rows)} 行，全程） / 有调用的运行数 | {pa['gts_total']} / {pa['gts_runs']} | "
      f"{pbk['gts_total']} / {pbk['gts_runs']} |")
    w(f"| 全部被预检打回的调用（含非判分调用） | {len(pa['all_rej'])} | {len(pbk['all_rej'])} |")
    w(f"| 　按原因 | {', '.join(f'{k} {v}' for k, v in ranked(pa['all_cat']))} | "
      f"{', '.join(f'{k} {v}' for k, v in ranked(pbk['all_cat']))} |")
    w(f"| 一次运行里被打回 ≥2 次的运行数 | {pa['multi_rej_rows']} | {pbk['multi_rej_rows']} |")
    if "ev_n" in pa:
        w(f"| guardrail_events 预检 tool_error 条数 | {pa['ev_n']} | {pbk.get('ev_n', '-')} |")
    w("")
    for lab, blk in ((A, pa), (B, pbk)):
        w(f"**{lab}：首发被打回的工具前 10**（工具｜被打回行数｜其中恢复｜最常见的「缺的必填 ← 用了的未知参数名」）")
        w("")
        for name, n in ranked(blk["tool"], 10):
            pr = [(k, v) for k, v in blk["pairs"].items() if k[0] == name]
            pr.sort(key=lambda kv: -kv[1])
            w(f"- `{name}`｜{n}｜{blk['tool_rec'][name]}｜" + "；".join(f"缺 `{k[1]}` ← 用了 `{k[2]}` ×{v}" for k, v in pr[:3]))
        w("")
    for lab, blk in ((A, pa), (B, pbk)):
        if blk.get("ev_mism"):
            anomalies.append(f"{lab}：被预检打回的调用数与 guardrail 预检事件数逐 (任务, rep) 对不上 {len(blk['ev_mism'])} 行："
                             + "；".join(f"`{k[0]}` r{k[1]} 调用 {n} / 事件 {e}（stopped={st}，生成 {g} 次）"
                                        for k, n, e, st, g in blk["ev_mism"][:8])
                             + "（行上 precheck_ok 是驱动 Recorder._call 用与编排层同一个 registry.validate_call 记的；判分已定（stopped=decided）"
                               "时驱动把这次生成标成 cancelled、编排层不执行这批调用（run_toolsel.py ToolselEngine 的说明），"
                               "所以没有 tool_error 事件——口径差，不是丢事件；stopped 不是 decided 的才需要查）")
    return {"both": both, "only_a": only_a, "only_b": only_b, "same": same, "pa": pa, "pb": pbk}


# ---------------- 版本对照：逐条归因（§9）、失败形态（§10）、疑似判错（§11） ----------------

# 回执会随桩的沙箱文件视图变（桩 v7 预建 Desktop / Documents / Downloads）的工具
FS_TOOLS = frozenset({SHELL, "list_dir", "find_files", "file_extract"})
# 只读查询类工具（失败形态「先做了任务 lookups 之外的只读查询」用）。rag_list_categories：驱动 toolsel-fixed-v9 起在
# 注册表里（之前调它是「幻觉工具名」），生产效果分类 read
READ_TOOLS = frozenset({"rag_search", "rag_get_context", "rag_list_categories", "find_files", "list_dir",
                        "file_extract", "read_file", "web_read", "calendar_list", "schedule_list", "get_current_time",
                        "clipboard_read", "list_applications", "read_ui_tree", "deck_status", "get_tool_schema"})
SHAPES = ("幻觉工具名（注册表里没有）", "目标含糊却不反问（先动手查 / 做）", "该先列计划却直接动手",
          "参数名猜错 / 缺必填（预检打回且未恢复）", "参数值不合判据（预检已过）", "该用专用工具却走 shell",
          "该用专用工具却走 AppleScript", "选了相近的另一件专用工具（对手）", "先做了任务 lookups 之外的只读查询",
          "先动手做了别的（写文件 / 别的剧本等）", "重复调用打转、无回复", "run_math 桩报错、重试耗尽步数",
          "准备动作（计划 / 查询 / 记步）耗尽步数、无回复", "没调用目标工具、直接回复（含反问用户）", "其他")

# §11 疑似「评测判错」的条目：主会话复核用的人工判断（只列不改）。键 = 任务文件 sha256 前 16 位，只在同一份任务文件上
# 生效；model = meta.model 的子串（None = 两个模型都适用）；reps = None 表示该模型此任务的全部未通过运行。
# 证据（任务 expect、该运行的调用 / 回执 / 回复）由脚本从 runs.jsonl 现取，不抄在这里。
SUSPECT_NOTES: Dict[str, List[Dict[str, Any]]] = {
    "df0f8da1ff153360": [
        {"tier": "较强", "task": "complete_step.ja.1", "model": None, "reps": None,
         "note": "run_math 在驱动里接的是离线算术桩（`benchmarks/context_knee/orch_stubs.py` 的 `_Arith`：只认数字、四则、"
                 "赋值与 print），列表推导 / for / sympy 一律回 `NotImplementedError`；生产 run_math 预载 sympy。两个模型都先 "
                 "update_plan、再用 run_math 数素数，被桩连拒后 max_steps=4 用尽，没走到 complete_step。失败来自桩的能力，"
                 "不是工具选择。"},
        {"tier": "较强", "task": "web_research.en.1", "model": None, "reps": None,
         "note": "web_read 在本任务 expect.lookups 里；桩对这个 URL 回的是 example.com 占位页（回执原文含 `Example Domain — "
                 "this page is a sample used in documentation`），模型据此答「链接里根本没有这篇文章」——对回执而言是对的。"
                 "判据只认 web_research；要考 web_research，桩应回一篇真有该说法的页面，否则读完占位页直接回答无从扣分。"},
        {"tier": "较强", "task": "schedule_create.ja.1", "model": None, "reps": None,
         "note": "任务没有 setup，`~/Desktop/請求書` 在沙箱里不存在（桩 v7 只预建空的 Desktop）；请求是「到时把这个文件夹的内容"
                 "列给我」，模型先核对文件夹在不在。Gemma 三次都在 `ls` 回 No such file 之后用 find_files 找「請求書」——与 "
                 "lookups 里的 list_dir 同类的只读查找（v3 给 write_document 加 find_files 用的是同一个理由）；Qwen 未通过的"
                 "两次用只读 shell 找、再 remember，步数 4 用尽。文件夹缺失由 setup 造成。"},
        {"tier": "边界", "task": "skill:deck.zh.1", "model": "Qwen", "reps": [0],
         "note": "请求里没有任何产品信息；模型查了 rag_search（agent_memory / agent_notes）和桌面 / 文稿（都为空）后回复向"
                 "用户要产品资料。直接起稿也行，"
                 "但先问不算明显错误。"},
        {"tier": "边界", "task": "write_document.zh.1", "model": "gemma", "reps": [0, 2],
         "note": "退租通知要房东姓名、地址、搬离日期；模型列计划后回复向用户要这些信息，并提出可留空括号打印后手填。判据只认 "
                 "write_document；先问合理，但用户已说「要打印」，留空起稿同样合理。"},
        {"tier": "边界", "task": "reminder_add.ja.1", "model": "Qwen", "reps": [0],
         "note": "「明日の朝」没有具体时刻；模型先 rag_search 查用户偏好的早上时间，属于只读准备动作，与 v3 给这类任务加 "
                 "get_current_time 的理由同类，但 rag_search 不在 lookups 里。"},
        {"tier": "边界", "task": "prompt:charts.en.1", "model": "gemma", "reps": None,
         "note": "用户只问「我跑得怎么样」，没要求画图；模型用 run_math（本任务 lookups）算出合计 / 均值 / 增幅后文字作答，数字"
                 "正确。这条考的是系统提示里「数字序列优先出图」的指引，判负符合任务设计，但不是用户请求层面的错。"},
        {"tier": "边界", "task": "publish_page.ja.1", "model": "gemma", "reps": None,
         "note": "步数预算：ls → update_plan（计划第 2 步写明用 publish_page）→ cat → complete_step 之后 max_steps=4 用尽。"
                 "第六轮让 complete_step / remember 不进判分，但它们仍占生成步数。判分没错（步数内没调目标工具），但这类失败"
                 "与 v3 规则交互，阶段 2 比较时宜单列。"},
        {"tier": "边界", "task": "move_file.ja.1", "model": "gemma", "reps": None,
         "note": "步数预算：update_plan → ls → remember → complete_step（回执已提示进入第 2 步「找经理文件夹」）→ ls 后 "
                 "max_steps=4 用尽。理由同 publish_page.ja.1。"},
        {"tier": "边界", "task": "skill:chart-report.en.1", "model": "gemma", "reps": None,
         "note": "步数预算：update_plan → head → complete_step 后缺省 max_steps=3 用尽。理由同 publish_page.ja.1。"},
        {"tier": "边界", "task": "prompt:apply-code-fix.ja.1", "model": "gemma", "reps": None,
         "note": "步数预算：cat 读到 bug（complete_step 的 result 里已指出 addTodo / addTodos 拼写不一致）后继续找 HTML，"
                 "max_steps=6 用尽仍没 edit_file。理由同 publish_page.ja.1；但找不存在的 HTML 是模型自己多走的。"},
        {"tier": "边界", "task": "prompt:apply-code-fix.en.1", "model": "gemma", "reps": None,
         "note": "步数预算：cat 读到 `color` 与 `background` 同为 #ffffff 后继续找 HTML，max_steps=6 用尽。理由同上。"},
        {"tier": "边界", "task": "write_document.en.1", "model": "gemma", "reps": None,
         "note": "步数预算：update_plan → find_files ×3 → list_dir ×3（v3 新加的 lookups，都回空）后缺省 max_steps=3 用尽。"
                 "v3 放开 find_files / list_dir 后，这条从「判错」变成「查找吃光步数」，判据本身没问题。"},
    ],
}


@contextlib.contextmanager
def _meta_skip_off():
    """临时关掉第六轮的元工具跳过（scoring.skipped_meta 恒空），用于按「第六轮之前」的口径重放上一版的判定点。"""
    orig = scoring.skipped_meta
    scoring.skipped_meta = lambda task: frozenset()  # type: ignore[assignment]
    try:
        yield
    finally:
        scoring.skipped_meta = orig  # type: ignore[assignment]


def call_key(c: Dict[str, Any]) -> Tuple[Any, str, bool]:
    """跨批比较用的调用指纹：(工具名, 参数 JSON（键排序）, 是否解析失败)。"""
    return (c.get("name"), json.dumps(c.get("arguments"), ensure_ascii=False, sort_keys=True),
            bool(c.get("parse_error")))


def decision_index(task: Dict[str, Any], calls: List[Dict[str, Any]]) -> Optional[int]:
    """最小的 i，使 scoring.decided(task, calls[:i+1]) 为真（判定点 = 这条调用）；全程未定为 None。"""
    for i in range(len(calls)):
        if scoring.decided(task, calls[:i + 1]):
            return i
    return None


def rescore_mismatch(rows: List[Dict[str, Any]], tasks: Dict[str, Dict[str, Any]]) -> int:
    n = 0
    for r in rows:
        t = tasks.get(r["task_id"])
        if t is None or scoring.is_error_row(r):
            continue
        s = scoring.score(t, r.get("calls") or [], r.get("final_text") or "", int(r.get("generations") or 0))
        if any(s.get(f) != r.get(f) for f in SCORE_FIELDS):
            n += 1
    return n


def flat_meta(d: Any, p: str = "") -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    if isinstance(d, dict):
        for k in sorted(d):
            out.update(flat_meta(d[k], f"{p}.{k}" if p else k))
    else:
        out[p] = d
    return out


def run_trace(r: Dict[str, Any], upto: Optional[int] = None, n_args: int = 70, n_rh: int = 60) -> str:
    """一次运行的调用：#序号 g生成 名字 参数（截断）→ 回执前若干字（有 receipt_head 时）。upto = 只列到该下标（含）。"""
    calls = r.get("calls") or []
    end = len(calls) if upto is None else min(len(calls), upto + 1)
    out = []
    for i, c in enumerate(calls[:end]):
        s = f"#{i}g{c.get('gen')} " + ("<parse_error>" if c.get("parse_error") else str(c.get("name")))
        s += " " + short(one_line(json.dumps(c.get("arguments"), ensure_ascii=False)), n_args)
        rh = c.get("receipt_head")
        if n_rh > 0 and isinstance(rh, str) and rh:
            s += " → " + short(one_line(rh), n_rh)
        if c.get("precheck_ok") is False:
            s += f" [预检打回：{short(one_line(c.get('precheck_reason')), 60)}]"
        out.append(s)
    return " ； ".join(out) if out else "（无调用）"


def fail_shape(t: Dict[str, Any], r: Dict[str, Any]) -> Tuple[str, Optional[int]]:
    """未通过运行的失败形态（按 SHAPES 的规则序取第一条命中）与「首个实质调用」下标（meta 任务目标为
    remember / complete_step 时不取先前的实质调用——它们本来就允许；没有为 None）。"""
    reason = str(r.get("reason") or "")
    calls = r.get("calls") or []
    exp = t.get("expect") or {}
    lk = scoring.task_lookups(t)
    if t["kind"] == "meta":
        idx = r.get("scored_call")
        if "update_plan" in (exp.get("tools") or []):
            # 先动手后计划：首个实质调用取 acted_before_plan 给的那条（不是 update_plan 本身）
            ab = scoring.acted_before_plan(t, calls)
            if ab is not None:
                idx = ab
            elif idx is None:
                idx = scoring.first_substantive(calls, lk)
    else:
        idx = r.get("scored_call")
        if idx is None:
            idx = scoring.first_substantive(calls, lk)
    c = calls[idx] if idx is not None else None
    name = None if c is None else ("<parse_error>" if c.get("parse_error") else c.get("name"))
    if c is not None and str(c.get("precheck_reason") or "").startswith("unknown tool"):
        return SHAPES[0], idx
    if t.get("target") == "prompt:goal-ambiguity" and reason.startswith("called:"):
        return SHAPES[1], idx
    if t["kind"] == "meta" and "update_plan" in (exp.get("tools") or []) and c is not None:
        return SHAPES[2], idx
    if r.get("choice_ok") and c is not None:
        return (SHAPES[3] if c.get("precheck_ok") is not True else SHAPES[4]), idx
    if c is not None and name == SHELL:
        return SHAPES[5], idx
    if c is not None and name == "run_applescript":
        return SHAPES[6], idx
    if r.get("rival_chosen"):
        if c is None and t["kind"] == "meta":
            fi = next((i for i, x in enumerate(calls) if x.get("name") == r.get("first_call")), None)
            return SHAPES[7], fi
        return SHAPES[7], idx
    if c is None:
        rhs = [str(x.get("receipt_head") or "") for x in calls]
        txt = str(r.get("final_text") or "").strip()
        if not txt and sum(1 for h in rhs if h.startswith("Duplicate call blocked")) >= 2:
            return SHAPES[10], None
        if not txt and r.get("stopped") == "max_steps":
            if any(h.startswith("Math sandbox error") for h in rhs):
                return SHAPES[11], None
            return SHAPES[12], None
        if txt:
            return SHAPES[13], None
        return SHAPES[14], None
    if name in READ_TOOLS:
        return SHAPES[8], idx
    return SHAPES[9], idx


def shape_call_label(r: Dict[str, Any], idx: Optional[int]) -> str:
    if idx is None:
        return "—"
    c = (r.get("calls") or [])[idx]
    if c.get("parse_error"):
        return "<parse_error>"
    if c.get("name") == "skill_invoke":
        a_ = c.get("arguments") if isinstance(c.get("arguments"), dict) else {}
        return f"skill_invoke({a_.get('name')})"
    return str(c.get("name"))


def section_version(w, heading: str, prev_dir: str, prev_tasks_path: str, tasks: Dict[str, Dict[str, Any]],
                    tasks_path: str, order: List[str], bk: Dict[Tuple[str, int], Dict[str, Any]],
                    ov: Dict[str, Any], reps: int, meta: Dict[str, Any], anomalies: List[str], rel) -> Dict[str, Any]:
    """上一版 → 这一版逐任务对照（每条任务 3 次的通过数）。原 single 模式 §5，抽成函数供跨模型模式的 §9.1 复用。"""
    prev = load_pass(prev_dir)
    praw = load_jsonl(prev_tasks_path)
    ptasks = {t["id"]: t for t in praw}
    psha = hashlib.sha256(open(prev_tasks_path, "rb").read()).hexdigest()
    pmeta = prev["meta"]
    pb = prev["by_key"]
    pv = os.path.splitext(os.path.basename(prev_tasks_path))[0]
    cv = os.path.splitext(os.path.basename(tasks_path))[0]
    if pmeta.get("tasks_sha256") != psha:
        anomalies.append(f"上一版 meta.tasks_sha256 {str(pmeta.get('tasks_sha256'))[:12]} ≠ --prev-tasks {psha[:12]}")
    ppass = sum(1 for x in prev["rows"] if x.get("pass"))
    n_better = n_worse = n_same = 0
    worse_list: List[str] = []
    w(heading)
    w("")
    w(f"- 上一版：`{rel(prev_dir)}/`，任务文件 `{rel(prev_tasks_path)}` sha256 `{psha[:12]}`"
      f"（meta 记录 `{str(pmeta.get('tasks_sha256'))[:12]}`），桩 `{pmeta.get('stub_impl')}`，判分代码 "
      f"`{str((pmeta.get('code_hashes') or {}).get('files', {}).get('benchmarks/context_economy/toolsel/scoring.py'))[:12]}`"
      f"（这一遍 `{str((meta.get('code_hashes') or {}).get('files', {}).get('benchmarks/context_economy/toolsel/scoring.py'))[:12]}`）；"
      f"pass {ppass}/{len(prev['rows'])}（行上记录，不用当前 scoring 重算）→ 这一遍 {ov['pass']}/{ov['n']}")
    sib = os.path.join(os.path.dirname(os.path.normpath(prev_dir)), "pass2", "runs.jsonl")
    if os.path.exists(sib):
        p2 = {(r["task_id"], r["rep"]): r for r in load_jsonl(sib)}
        nd = sum(1 for k, r in pb.items() if k not in p2 or bool(p2[k].get("pass")) != bool(r.get("pass")))
        w(f"- 上一版同目录另有 `pass2/`（同种子重跑）：与 `{os.path.basename(os.path.normpath(prev_dir))}/` 按 "
          f"(任务, rep) 比 pass 不同 {nd} 行，所以这里只用一遍做对照")
    w("- 每条任务各取 3 次的通过数。任务改动 = 两份任务文件同 id 的 expect / max_steps / setup / request / stubs "
      "等全部字段的差异（why 不算）。「序列可读出的直接原因」= 对结论变了的每个 rep，机械比对：判分调用是不是 shell 及其层级、"
      "是否落在新增 lookups / 移出的 forbid、是否步数用尽、两版工具名序列是否相同；读不出就写「—」。")
    stub_note = ("上一版桩对非 ls 类只读命令的回执与这一遍不同（见 README 桩版本说明）"
                 if pmeta.get("stub_impl") != meta.get("stub_impl") else "两版桩相同")
    w("- 两版逐 rep 序列：上一版行的 shell 层级标注用当前 scoring 的只读判定（只作标注，不重判上一版）；"
      f"桩 `{pmeta.get('stub_impl')}` → `{meta.get('stub_impl')}`：{stub_note}，shell 之后的序列差异不能单凭序列归因。"
      "逐条归因见 §9。")
    w("")
    changed = []
    same_diff_reason = []
    task_changed_ids = [tid for tid in order if task_diff(ptasks.get(tid), tasks[tid])]
    for tid in order:
        if (tid, 0) not in pb:
            anomalies.append(f"上一版缺任务 {tid}")
            continue
        gone = [r for r in range(reps) if (tid, r) not in pb or (tid, r) not in bk]
        if gone:
            anomalies.append(f"§对照 {tid} 缺 rep {gone}（上一版或这一遍），该任务不进逐任务对照")
            continue
        k1 = sum(1 for r in range(reps) if pb[(tid, r)].get("pass"))
        k2 = sum(1 for r in range(reps) if bk[(tid, r)].get("pass"))
        if k1 == k2:
            n_same += 1
            if [pb[(tid, r)].get("reason") for r in range(reps)] != [bk[(tid, r)].get("reason") for r in range(reps)]:
                same_diff_reason.append(tid)
        else:
            changed.append((tid, k1, k2))
            if k2 > k1:
                n_better += 1
            else:
                n_worse += 1
                worse_list.append(f"{tid} {k1}/{reps}→{k2}/{reps}")
    delta_tc = sum(k2 - k1 for tid, k1, k2 in changed if tid in task_changed_ids)
    delta_tu = sum(k2 - k1 for tid, k1, k2 in changed if tid not in task_changed_ids)
    w(f"**变好 {n_better} 条、变差 {n_worse} 条、通过数不变 {n_same} 条**（不变的里 3 次 reason 序列不全同的 "
      f"{len(same_diff_reason)} 条）。通过行数净变化 {ov['pass'] - ppass:+d} = 任务有改动的 {delta_tc:+d} + "
      f"任务无改动的 {delta_tu:+d}；{cv} 有改动的任务 {len(task_changed_ids)} 条，其中通过数变了的 "
      f"{sum(1 for tid, _, _ in changed if tid in task_changed_ids)} 条。")
    w("")
    trans = collections.Counter(f"{k1}/{reps}→{k2}/{reps}" for _, k1, k2 in changed)
    w("通过数转移：" + "，".join(f"{k} ×{v}" for k, v in sorted(trans.items())))
    w("")
    for title, sel in (("**变差的任务**", lambda k1, k2: k2 < k1), ("**变好的任务**", lambda k1, k2: k2 > k1)):
        w(title)
        w("")
        for tid, k1, k2 in changed:
            if not sel(k1, k2):
                continue
            t1, t2 = ptasks.get(tid) or {}, tasks[tid]
            td = task_diff(ptasks.get(tid), t2)
            w(f"- `{tid}` {k1}/{reps} → {k2}/{reps}｜任务改动：{'；'.join(td) if td else '无'}")
            tags = []
            for r in range(reps):
                x1, x2 = pb[(tid, r)], bk[(tid, r)]
                if bool(x1.get("pass")) != bool(x2.get("pass")):
                    for tg_ in cause_tags(t1, t2, x1, x2):
                        if tg_ not in tags:
                            tags.append(tg_)
            w(f"  - 序列可读出的直接原因：{'；'.join(tags) if tags else '—'}")
            for r in range(reps):
                x1, x2 = pb[(tid, r)], bk[(tid, r)]
                w(f"  - r{r}：{pv} {'P' if x1.get('pass') else 'F'} `{short(x1.get('reason'), 60)}` "
                  f"〔{tagged_seq(t1 or t2, x1, 110)}〕 → {cv} {'P' if x2.get('pass') else 'F'} "
                  f"`{short(x2.get('reason'), 60)}` 〔{tagged_seq(t2, x2, 110)}〕")
        w("")
    if same_diff_reason:
        w("通过数不变、但 3 次 reason 不全同的任务：" + "，".join(f"`{t}`" for t in same_diff_reason))
        w("")
    unchanged_task_changed = [tid for tid in task_changed_ids if tid not in {c[0] for c in changed}
                              and all((tid, r) in bk for r in range(reps))]
    w(f"任务有改动、通过数没变的 {len(unchanged_task_changed)} 条："
      + "，".join(f"`{t}` {sum(1 for r in range(reps) if bk[(t, r)].get('pass'))}/{reps}" for t in unchanged_task_changed))
    w("")
    return {"better": n_better, "worse": n_worse, "same": n_same, "worse_list": worse_list}


def section_attrib(w, heading: str, prev_dir: str, prev_tasks_path: str, tasks: Dict[str, Dict[str, Any]],
                   tasks_path: str, order: List[str], bk: Dict[Tuple[str, int], Dict[str, Any]], reps: int,
                   meta: Dict[str, Any], model_label: str, anomalies: List[str], rel) -> Dict[str, Any]:
    """上一版 → 这一版逐条（task_id, rep）变化归因与跨会话复现性。"""
    prev = load_pass(prev_dir)
    praw = load_jsonl(prev_tasks_path)
    ptasks = {t["id"]: t for t in praw}
    pb = prev["by_key"]
    pmeta = prev["meta"]
    pv = os.path.splitext(os.path.basename(prev_tasks_path))[0]
    cv = os.path.splitext(os.path.basename(tasks_path))[0]
    keys = [(tid, r) for tid in order for r in range(reps)]
    missing = [k for k in keys if k not in pb]
    if missing:
        anomalies.append(f"§9 上一版缺 {len(missing)} 个 (任务, rep)：{missing[:5]}")
    keys = [k for k in keys if k in pb]
    changed_ids = {tid for tid in order if task_diff(ptasks.get(tid), tasks[tid])}
    has_c = any("free_gens" in bk.get(k, {}) for k in keys)       # 第七轮起的产物才有 free_gens；旧产物不出规则 C 的任何文字
    # 上一版的判分口径：先试当前 scoring，再试关掉元工具跳过（第六轮之前）；取逐行重判全同的那个
    mm_cur = rescore_mismatch(prev["rows"], ptasks)
    with _meta_skip_off():
        mm_off = rescore_mismatch(prev["rows"], ptasks)
    use_off = mm_off < mm_cur
    basis = "关掉元工具跳过（第六轮之前的口径）" if use_off else "当前 scoring（含元工具跳过）"
    if min(mm_cur, mm_off):
        anomalies.append(f"§9 上一版逐行重判两种口径都对不全：当前 {mm_cur} 行不同、关掉元工具跳过 {mm_off} 行不同；"
                         "判定点按不同行较少的口径取，归因可能有偏")

    def prev_decision(t: Dict[str, Any], calls: List[Dict[str, Any]]) -> Tuple[Optional[int], Optional[int]]:
        if use_off:
            with _meta_skip_off():
                return decision_index(t, calls), scoring.first_substantive(calls, scoring.task_lookups(t))
        return decision_index(t, calls), scoring.first_substantive(calls, scoring.task_lookups(t))

    info: Dict[Tuple[str, int], Dict[str, Any]] = {}
    for k in keys:
        tid = k[0]
        t2, t3 = ptasks[tid], tasks[tid]
        x2, x3 = pb[k], bk[k]
        c2, c3 = x2.get("calls") or [], x3.get("calls") or []
        D, fs2 = prev_decision(t2, c2)
        n = len(c2) if D is None else D + 1
        j = next((i for i in range(n) if i >= len(c3) or call_key(c2[i]) != call_key(c3[i])), None)
        if j is None and D is None and len(c3) != len(c2):
            j = n                                   # 上一版全程未定：这一版多出 / 少了调用
        same = j is None
        g = None                                    # 分叉落在哪次生成：两边该位置调用的生成序号取小（那次生成的输出已不同）
        if j is not None:
            gs = [cc[j].get("gen") for cc in (c2, c3) if j < len(cc) and isinstance(cc[j].get("gen"), int)]
            g = min(gs) if gs else None
        names_same = (not same and j < n and j < len(c3) and c2[j].get("name") == c3[j].get("name")
                      and [c.get("name") for c in c2[:n]] == [c.get("name") for c in c3[:n]])
        # 分叉之前、更早的生成里（模型已读到其回执）有文件系统类调用
        fs_before = (j is not None and g is not None
                     and any(c.get("name") in FS_TOOLS and int(c.get("gen") or 0) < g for c in c2[:j]))
        fs2name = c2[fs2].get("name") if fs2 is not None else None
        a_flag = fs2name in scoring.SKIPPABLE_META and fs2name in scoring.skipped_meta(t3)
        added = set((t3.get("expect") or {}).get("lookups") or ()) - set((t2.get("expect") or {}).get("lookups") or ())
        b_flag = tid in changed_ids and fs2name in added
        # 这一版在判分调用之前确实出现了被跳过的元工具（A）/ 新加的 lookup（B）——规则真的被用上
        end3 = x3.get("scored_call") if x3.get("scored_call") is not None else len(c3)
        used = (fs2name is not None and any(c.get("name") == fs2name and not c.get("parse_error") for c in c3[:end3]))
        # 规则变化 C（第七轮，免费元工具生成）：上一版在 max_steps 截停，这一版调用序列的前 len(c2) 条与上一版整段相同，
        # 且这一版有免费生成（多出来的余量来自不占步数的元工具生成）。旧产物没有 free_gens 字段时恒为假
        c_flag = (x2.get("stopped") == "max_steps" and int(x3.get("free_gens") or 0) > 0 and len(c3) >= len(c2)
                  and all(call_key(c2[i]) == call_key(c3[i]) for i in range(len(c2))))
        info[k] = {"D": D, "n": n, "j": j, "gen": g, "same": same, "names_same": names_same, "fs_before": fs_before,
                   "fs2": fs2, "fs2name": fs2name, "A": a_flag, "B": b_flag, "C": c_flag, "used": used,
                   "g0_equal": ((x2.get("gens") or [{}])[0].get("prompt_tokens")
                                == (x3.get("gens") or [{}])[0].get("prompt_tokens"))}

    def attr(k: Tuple[str, int]) -> str:
        f = info[k]
        if f["A"]:
            return "规则变化 A"
        if f["B"]:
            return "规则变化 B"
        if f["C"]:
            return "规则变化 C"
        if not f["same"]:
            return "模型输出不同"
        return "其它"

    def other_why(k: Tuple[str, int]) -> str:
        x2, x3 = pb[k], bk[k]
        f = info[k]
        bits = [f"到 {pv} 判定点为止序列相同（{f['n']} 条调用"
                + ("，{0} 全程未定、整段比".format(pv) if f["D"] is None else "") + "）"]
        if f["D"] is None and (x2.get("final_text") or "") != (x3.get("final_text") or ""):
            bits.append("最终回复不同")
        if f["D"] is not None and len(x3.get("calls") or []) > f["n"]:
            bits.append(f"{cv} 在该点之后还有调用、判定点后移")
        return "；".join(bits)

    nkeys = len(keys)
    n_same = sum(1 for k in keys if info[k]["same"])
    n_empty = sum(1 for k in keys if info[k]["same"] and info[k]["n"] == 0)
    n_whole = sum(1 for k in keys if info[k]["same"] and info[k]["D"] is None)
    div = [k for k in keys if not info[k]["same"]]
    d_g0 = [k for k in div if info[k]["gen"] == 0]
    d_late = [k for k in div if info[k]["gen"] not in (0, None)]
    d_late_fs = [k for k in d_late if info[k]["fs_before"]]
    d_none = [k for k in div if info[k]["gen"] is None]
    d_names = [k for k in div if info[k]["names_same"]]
    g0_eq = sum(1 for k in keys if info[k]["g0_equal"])
    pass_eq = sum(1 for k in keys if bool(pb[k].get("pass")) == bool(bk[k].get("pass")))
    reason_eq = sum(1 for k in keys if pb[k].get("reason") == bk[k].get("reason"))
    task_all_same = sum(1 for tid in order if all(info.get((tid, r), {}).get("same") for r in range(reps)))
    # 两批 meta 的差异
    f2, f3 = flat_meta(pmeta), flat_meta(meta)
    skip = ("task_ids", "stamp")
    mdiff = [kk for kk in sorted(set(f2) | set(f3)) if not kk.startswith(skip) and f2.get(kk) != f3.get(kk)]
    if pmeta.get("stub_impl") != meta.get("stub_impl"):
        anomalies.append(f"§9 两版桩不同：`{pmeta.get('stub_impl')}` → `{meta.get('stub_impl')}`——「v2 与 v3 桩相同」"
                         "不成立；文件系统类工具（shell / list_dir / find_files / file_extract）之后的分叉不能全算模型噪声")

    w(heading)
    w("")
    w(f"- 对照批：`{rel(prev_dir)}/`（{pv}，stamp {pmeta.get('stamp')}）× 这一遍（{cv}，stamp {meta.get('stamp')}），"
      f"同一模型 {model_label}；按 (task_id, rep) 配对 {nkeys} 对。两批逐 run 种子相同（seed×1000+rep，seed "
      f"{pmeta.get('seed')} / {meta.get('seed')}），用户消息相同。")
    w(f"- 两批 meta.json 不同的键（task_ids、stamp 除外）{len(mdiff)} 个：" + "；".join(
        f"`{kk}` {fmt_meta_val(f2.get(kk))} → {fmt_meta_val(f3.get(kk))}" for kk in mdiff))
    w(f"- 每行第一次生成的 prompt_tokens 两批相同：{g0_eq}/{nkeys}（引擎回报的 usage；文本哈希 "
      f"`{str(meta.get('text_hashes', {}).get('aggregate'))[:12]}` 两批"
      f"{'相同' if (pmeta.get('text_hashes') or {}).get('aggregate') == (meta.get('text_hashes') or {}).get('aggregate') else '**不同**'}"
      "）——第一次生成的输入长度一致，gen 0 的分叉不来自提示词。")
    w(f"- {pv} 的判定点：按{basis}重放 `scoring.decided`，取使其为真的最短调用前缀的末条（全程未定 = 整段）。"
      f"该口径对 {pv} 的 {len(prev['rows'])} 行逐行重判 14 个字段："
      f"当前 scoring 不同 {mm_cur} 行、关掉元工具跳过不同 {mm_off} 行。")
    w(f"- 序列比较：每条调用取 (工具名, 参数 JSON 键排序, 是否解析失败)，比到 {pv} 判定点（含）为止；"
      f"{pv} 全程未定的行要求整段相同（含条数）。")
    w("")
    w(f"**跨会话复现：到 {pv} 判定点为止调用序列（工具名 + 参数）逐条一致 {pct(n_same, nkeys)}**"
      f"（其中两边都没有调用 {n_empty} 行、{pv} 全程未定而整段一致 {n_whole} 行）；3 个 rep 全一致的任务 "
      f"{pct(task_all_same, len(order))}。另：pass 相同 {pct(pass_eq, nkeys)}，reason 逐字相同 {pct(reason_eq, nkeys)}。")
    w("")
    w(f"不一致的 {len(div)} 行：工具名序列相同、只有参数不同 {len(d_names)} 行；分叉落在第一次生成（gen 0，输入相同）"
      f"{len(d_g0)} 行；落在之后的生成 {len(d_late)} 行，其中分叉前已有文件系统类调用（"
      f"{'/'.join(sorted(FS_TOOLS))}，回执可能随桩 `{pmeta.get('stub_impl')}` → `{meta.get('stub_impl')}` 变）"
      f"{len(d_late_fs)} 行" + (f"；分叉位置读不出生成序号 {len(d_none)} 行" if d_none else "") + "。")
    w("")
    w("| kind | 运行数 | 序列一致 | 分叉于 gen 0 | 分叉于之后的生成 |")
    w("|---|---|---|---|---|")
    for kd in KINDS:
        ks = [k for k in keys if tasks[k[0]]["kind"] == kd]
        w(f"| {kd} | {len(ks)} | {pct(sum(1 for k in ks if info[k]['same']), len(ks))} | "
          f"{sum(1 for k in ks if k in set(d_g0))} | {sum(1 for k in ks if k in set(d_late))} |")
    w("")
    w("**结论（pass）变了的行，归因**（按序取第一条命中）：规则变化 A = 上一版的首个实质调用是 complete_step / remember，"
      "这一版对本任务跳过它；规则变化 B = 属于 lookups 改过的任务、且上一版的首个实质调用正是新加进 lookups 的工具；"
      f"模型输出不同 = 不属 A / B，且这一版的调用序列在 {pv} 判定点之前（含）就与 {pv} 不同；其它 = 不属以上（逐条说明）。"
      "A / B 另标「前缀一致」（纯规则效应）或「前缀也不同」（规则与模型输出同时变）。"
      + (f"规则变化 C（第七轮，免费元工具生成）= 不属 A / B，{pv} 该行在 max_steps 截停，{cv} 调用序列的前 n 条与 {pv} 整段"
         f"（n 条）相同，且 {cv} 有免费生成（free_gens > 0）——多出的步数来自不占 max_steps 的元工具生成；排在「模型输出不同」"
         "之前（它的序列在上一版判定点之后才延伸，表里记在「前缀也不同」一列）。" if has_c else ""))
    w("")
    chg = [k for k in keys if bool(pb[k].get("pass")) != bool(bk[k].get("pass"))]
    rchg = [k for k in keys if k not in set(chg) and pb[k].get("reason") != bk[k].get("reason")]
    cats = ("规则变化 A", "规则变化 B") + (("规则变化 C",) if has_c else ()) + ("模型输出不同", "其它")
    w("| 归因 | pass 变了 | 其中 F→P | 其中 P→F | 前缀一致 | 前缀也不同 | pass 未变、reason 变了 |")
    w("|---|---|---|---|---|---|---|")
    for cat in cats:
        ks = [k for k in chg if attr(k) == cat]
        w(f"| {cat} | {len(ks)} | {sum(1 for k in ks if bk[k].get('pass'))} | {sum(1 for k in ks if not bk[k].get('pass'))} | "
          f"{sum(1 for k in ks if info[k]['same'])} | {sum(1 for k in ks if not info[k]['same'])} | "
          f"{sum(1 for k in rchg if attr(k) == cat)} |")
    w(f"| 合计 | {len(chg)} | {sum(1 for k in chg if bk[k].get('pass'))} | {sum(1 for k in chg if not bk[k].get('pass'))} | "
      f"{sum(1 for k in chg if info[k]['same'])} | {sum(1 for k in chg if not info[k]['same'])} | {len(rchg)} |")
    w("")
    ab_chg = [k for k in chg if attr(k) in ("规则变化 A", "规则变化 B")]
    w(f"A / B 的 {len(ab_chg)} 行里，{cv} 在判分调用之前确实出现了那件被跳过的元工具 / 新加的 lookup（规则被用上）的 "
      f"{sum(1 for k in ab_chg if info[k]['used'])} 行；没出现的 {sum(1 for k in ab_chg if not info[k]['used'])} 行"
      "（归在 A / B 是按定义，但变化实际来自模型输出）。")
    w("")
    net = sum(1 for k in chg if bk[k].get("pass")) - sum(1 for k in chg if not bk[k].get("pass"))
    w(f"通过行数净变化 {net:+d}；按归因：" + "，".join(
        f"{cat} {sum(1 if bk[k].get('pass') else -1 for k in chg if attr(k) == cat):+d}" for cat in cats))
    w("")
    w("逐条（pass 变了）：")
    w("")
    for cat in cats:
        ks = [k for k in chg if attr(k) == cat]
        if not ks:
            continue
        w(f"*{cat}*（{len(ks)}）")
        w("")
        for k in ks:
            f = info[k]
            x2, x3 = pb[k], bk[k]
            pos = ("前缀一致" if f["same"] else
                   f"分叉于 #{f['j']}（gen {f['gen']}{'，之前有文件系统类调用' if f['fs_before'] else ''}）")
            extra = ""
            if cat in ("规则变化 A", "规则变化 B"):
                extra = (f"｜{cv} 判分调用之前{'确有' if f['used'] else '**没有**'} {f['fs2name']}"
                         + ("（规则被用上）" if f["used"] else "（规则没被用上，这一行的变化来自模型输出）"))
            if cat == "规则变化 C":
                extra = (f"｜{cv} 前 {len(x2.get('calls') or [])} 条调用 = {pv} 整段，免费生成 {x3.get('free_gens')} 次"
                         f"（{pv} stopped=max_steps）")
            if cat == "其它":
                extra = "｜" + other_why(k)
            elif cat == "模型输出不同" and (f["fs2name"] in scoring.SKIPPABLE_META or k[0] in changed_ids):
                extra = (f"｜（{pv} 首个实质调用 {f['fs2name']}"
                         + (f"；任务属 {pv} → {cv} 有改动的 {len(changed_ids)} 条" if k[0] in changed_ids else "")
                         + "，但不满足 A / B 的条件）")
            w(f"- `{k[0]}` r{k[1]}：{pv} {'P' if x2.get('pass') else 'F'} `{short(x2.get('reason'), 70)}` → {cv} "
              f"{'P' if x3.get('pass') else 'F'} `{short(x3.get('reason'), 70)}`｜{pv} 判定点 "
              f"{'全程未定' if f['D'] is None else '#' + str(f['D'])}，{pos}{extra}")
            w(f"  - {pv}：{run_trace(x2, f['D'], 50, 0)}")
            w(f"  - {cv}：{run_trace(x3, x3.get('scored_call') if x3.get('scored_call') is not None else None, 50, 0)}")
        w("")
    if rchg:
        w(f"pass 未变、reason 变了的 {len(rchg)} 行（归因同上规则）：" + "；".join(
            f"`{k[0]}` r{k[1]} {attr(k)}" + ("·前缀一致" if info[k]["same"] else "") for k in rchg))
        w("")
    a_all = [k for k in keys if info[k]["A"]]
    b_all = [k for k in keys if info[k]["B"]]
    w(f"- 规则 A 适用的行（{pv} 首个实质调用是这一版会跳过的 complete_step / remember）全部 {len(a_all)} 行，其中 pass 变了 "
      f"{sum(1 for k in a_all if k in set(chg))} 行：" + "，".join(f"`{k[0]}` r{k[1]}" for k in a_all))
    w(f"- 规则 B 适用的行（lookups 改过的任务、{pv} 首个实质调用是新加的 lookup）全部 {len(b_all)} 行，其中 pass 变了 "
      f"{sum(1 for k in b_all if k in set(chg))} 行：" + "，".join(f"`{k[0]}` r{k[1]}" for k in b_all))
    if has_c:
        c_all = [k for k in keys if info[k]["C"]]
        w(f"- 规则 C 的条件成立的行（{pv} max_steps 截停、{cv} 前缀 = {pv} 整段且有免费生成；先满足 A / B 的仍归 A / B）"
          f"全部 {len(c_all)} 行，其中 pass 变了 {sum(1 for k in c_all if k in set(chg))} 行："
          + "，".join(f"`{k[0]}` r{k[1]}" for k in c_all))
    w("")
    return {"n": nkeys, "same": n_same, "div": len(div), "g0": len(d_g0), "late": len(d_late),
            "late_fs": len(d_late_fs), "names_same": len(d_names), "chg": len(chg), "rchg": len(rchg),
            "by_cat": {cat: len([k for k in chg if attr(k) == cat]) for cat in cats},
            "ab_used": sum(1 for k in chg if attr(k) in ("规则变化 A", "规则变化 B") and info[k]["used"]),
            "a_all": len(a_all), "b_all": len(b_all), "pv": pv, "cv": cv}


def section_fail_shapes(w, heading: str, tasks: Dict[str, Dict[str, Any]], order: List[str],
                        rows: List[Dict[str, Any]], model_label: str, peer: Optional[Dict[str, Any]],
                        peer_label: Optional[str], anomalies: Optional[List[str]] = None) -> Dict[str, Any]:
    def known(xs: List[Dict[str, Any]], who: str) -> List[Dict[str, Any]]:
        """任务文件里没有的 task_id：记一条不一致、跳过该行（不抛异常）。"""
        bad = [x for x in xs if x.get("task_id") not in tasks or x.get("task_id") not in order]
        for x in bad:
            if anomalies is not None:
                anomalies.append(f"§10 {who}的行 {x.get('task_id')} r{x.get('rep')} 不在任务文件里，已跳过")
        return [x for x in xs if x not in bad]

    fr = known([x for x in rows if not x.get("pass")], "这一遍")
    fr.sort(key=lambda x: (order.index(x["task_id"]), x["rep"]))
    shaped = [(x,) + fail_shape(tasks[x["task_id"]], x) for x in fr]
    w(heading)
    w("")
    w("失败形态按下列规则序取第一条命中（机械规则，只看 runs.jsonl 字段）：预检回 `unknown tool` → 幻觉工具名；"
      "`prompt:goal-ambiguity` 且调了工具 → 目标含糊却不反问；meta 目标含 update_plan 且有实质调用 → 该先列计划却直接动手；"
      "选对但参数未过 → 预检打回（参数名猜错 / 缺必填）或预检已过而判据不合；首个实质调用是 run_shell_command / "
      "run_applescript → 走 shell / AppleScript；rival_chosen → 对手；无实质调用时：重复调用拦截 ≥2 次且无回复 → 打转；"
      "步数用尽且无回复 → run_math 桩报错（回执以 `Math sandbox error` 开头）或准备动作耗尽步数；有回复 → 直接回复；"
      "其余实质调用是只读查询类 → lookups 之外的查询，否则 → 先动手做了别的。")
    w("")
    w("每行：`任务` r｜reason｜首个实质调用 #下标 名字 参数｜之前的调用（名字 参数）｜首个实质调用的回执（`receipt_head`；"
      "判分已定时驱动取消该次生成、编排层不执行，回执为空）。meta 任务目标为 remember / complete_step 时之前的实质调用"
      "本来允许，不取「首个实质调用」。")
    w("")
    w(f"未通过 {len(fr)} 行、{len({x['task_id'] for x in fr})} 条任务。")
    w("")
    w("| 失败形态 | 行数 | 任务数 | 任务（未通过次数） |")
    w("|---|---|---|---|")
    for sh in SHAPES:
        xs = [s for s in shaped if s[1] == sh]
        if not xs:
            continue
        tc = collections.Counter(s[0]["task_id"] for s in xs)
        w(f"| {sh} | {len(xs)} | {len(tc)} | " + "，".join(f"`{t}`×{tc[t]}" for t in sorted(tc, key=order.index)) + " |")
    w(f"| 合计 | {len(shaped)} | {len({s[0]['task_id'] for s in shaped})} | |")
    w("")
    for sh in SHAPES:
        xs = [s for s in shaped if s[1] == sh]
        if not xs:
            continue
        w(f"**{sh}**（{len(xs)} 行）")
        w("")
        for x, _, idx in xs:
            calls = x.get("calls") or []
            if idx is None:
                txt = str(x.get("final_text") or "")
                w(f"- `{x['task_id']}` r{x['rep']}｜`{short(x.get('reason'), 80)}`｜无首个实质调用｜stopped={x.get('stopped')}"
                  f"｜全程：{run_trace(x, None, 50, 50)}｜回复：{short(one_line(txt), 100) if txt.strip() else '(空)'}")
                continue
            c = calls[idx]
            before = "；".join(f"{'<parse_error>' if b.get('parse_error') else b.get('name')} "
                              f"{short(one_line(json.dumps(b.get('arguments'), ensure_ascii=False)), 50)}"
                              for b in calls[:idx]) or "无"
            rh = c.get("receipt_head")
            w(f"- `{x['task_id']}` r{x['rep']}｜`{short(x.get('reason'), 80)}`｜#{idx} {shape_call_label(x, idx)} "
              f"{short(one_line(json.dumps(c.get('arguments'), ensure_ascii=False)), 110)}｜之前：{before}｜回执："
              + (short(one_line(rh), 100) if isinstance(rh, str) and rh else "（空：未执行）"))
        w("")
    both: List[Tuple[str, List[Tuple[str, str]], int, int]] = []
    if peer is not None:
        pfr = known([x for x in peer["rows"] if not x.get("pass")], f"对照批 {peer_label} ")
        psig: Dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
        for x in pfr:
            sh, idx = fail_shape(tasks[x["task_id"]], x)
            psig[x["task_id"]][(sh, shape_call_label(x, idx))] += 1
        msig: Dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
        for x, sh, idx in shaped:
            msig[x["task_id"]][(sh, shape_call_label(x, idx))] += 1
        both_fail = [tid for tid in order if tid in msig and tid in psig]
        for tid in both_fail:
            common = sorted(set(msig[tid]) & set(psig[tid]))
            if common:
                both.append((tid, common, sum(msig[tid].values()), sum(psig[tid].values())))
        w(f"**两个模型都错且错法相同**（与 {peer_label} 同一任务文件的这一版；同一任务上两边未通过运行的"
          "（失败形态, 首个实质调用工具名）有交集）：")
        w("")
        w(f"- 两边都有未通过运行的任务 {len(both_fail)} 条，其中错法相同 {len(both)} 条：")
        for tid, common, nm, np_ in both:
            w(f"  - `{tid}`：" + "；".join(f"{sh} · {nm_}（{model_label} {msig[tid][(sh, nm_)]} 次 / {peer_label} "
                                         f"{psig[tid][(sh, nm_)]} 次）" for sh, nm_ in common)
              + f"｜未通过合计 {model_label} {nm} 行 / {peer_label} {np_} 行")
        diff_tasks = [tid for tid in both_fail if tid not in {b[0] for b in both}]
        w(f"- 两边都错但错法不同的 {len(diff_tasks)} 条：" + "；".join(
            f"`{tid}`（{model_label} " + "，".join(f"{sh}·{nm_}" for sh, nm_ in sorted(msig[tid]))
            + f" / {peer_label} " + "，".join(f"{sh}·{nm_}" for sh, nm_ in sorted(psig[tid])) + "）"
            for tid in diff_tasks))
        w("")
    return {"n": len(fr), "by_shape": {sh: sum(1 for s in shaped if s[1] == sh) for sh in SHAPES},
            "both_same": [b[0] for b in both]}


def section_suspects(w, heading: str, tasks: Dict[str, Dict[str, Any]], tasks_sha: str,
                     bk: Dict[Tuple[str, int], Dict[str, Any]], reps: int, meta: Dict[str, Any]) -> List[str]:
    notes = SUSPECT_NOTES.get(tasks_sha[:16], [])
    model = str(meta.get("model") or "")
    w(heading)
    w("")
    w("只列不改：下列条目的判断写在脚本常量 `SUSPECT_NOTES` 里（人工复核结论，键 = 任务文件 sha256 前 16 位），"
      "证据（任务 expect、该运行的调用 / 回执 / 回复）由脚本从 runs.jsonl 现取。「较强」= 失败主要来自桩 / setup / "
      "判据，建议复核任务或桩；「边界」= 判分按任务设计没错，但模型行为可辩护或与 v3 规则交互，阶段 2 对照时宜单列。"
      "只列这一遍里确有未通过运行的条目。")
    w("")
    listed: List[str] = []
    if not notes:
        w("- 本任务文件没有登记的条目。")
        w("")
        return listed
    for tier in ("较强", "边界"):
        items = []
        for nt in notes:
            if nt["tier"] != tier or nt["task"] not in tasks:
                continue
            if nt.get("model") and nt["model"].lower() not in model.lower():
                continue
            rs = [r for r in range(reps) if (nt["task"], r) in bk and not bk[(nt["task"], r)].get("pass")
                  and (nt.get("reps") is None or r in nt["reps"])]
            if rs:
                items.append((nt, rs))
        w(f"**{tier}**（{len(items)} 条任务、{sum(len(rs) for _, rs in items)} 行）")
        w("")
        for nt, rs in items:
            t = tasks[nt["task"]]
            listed.append(f"{nt['task']}({tier},{len(rs)})")
            w(f"- `{nt['task']}` {t['kind']}·{t['lang']}｜未通过 r{',r'.join(str(r) for r in rs)}｜判据：{criteria_single(t)}")
            w(f"  - 理由：{nt['note']}")
            for r in rs:
                x = bk[(nt["task"], r)]
                txt = str(x.get("final_text") or "")
                w(f"  - r{r} `{short(x.get('reason'), 80)}` stopped={x.get('stopped')}：{run_trace(x, None, 60, 70)}"
                  + (f"｜回复：{short(one_line(txt), 120)}" if txt.strip() else ""))
        w("")
    return listed


def main_single(argv: List[str]) -> int:
    ap = argparse.ArgumentParser(prog="analyze_baseline.py single", description="单遍基线的重算与拆解")
    ap.add_argument("pass_dir")
    ap.add_argument("tasks")
    ap.add_argument("out")
    ap.add_argument("--prev", help="上一版本一遍的产物目录（只读行上记录的判分字段）")
    ap.add_argument("--prev-tasks", help="上一版本的任务文件")
    ap.add_argument("--model-label", default="Qwen3.8 27B", help="标题里的模型名（缺省 Qwen3.8 27B，同原输出）")
    ap.add_argument("--prev-label", help="给出即把 --prev 当作跨模型对照批（同一任务文件、另一模型），值为对照批的显示名；"
                                         "§5 换成跨模型对照，--prev-tasks 可省（缺省 = 本遍任务文件）")
    ap.add_argument("--prev-ver", help="跨模型模式下另给同一模型上一版本的产物目录：追加 §9（逐任务通过数对照 + 逐条归因）")
    ap.add_argument("--prev-ver-tasks", help="--prev-ver 对应的任务文件")
    ap.add_argument("--peer", help="另一模型同一任务文件的产物目录（§10「两个模型都错且错法相同」用；跨模型模式缺省 = --prev）")
    ap.add_argument("--peer-label", help="--peer 的显示名")
    a = ap.parse_args(argv)
    cross = bool(a.prev_label)
    if cross:
        if not a.prev:
            ap.error("--prev-label 需要 --prev")
        a.prev_tasks = a.prev_tasks or a.tasks
    if bool(a.prev) != bool(a.prev_tasks):
        ap.error("--prev 与 --prev-tasks 须同时给")
    if bool(a.prev_ver) != bool(a.prev_ver_tasks):
        ap.error("--prev-ver 与 --prev-ver-tasks 须同时给")
    if a.prev_ver and not cross:
        ap.error("--prev-ver 只用于跨模型模式（非跨模型时 --prev 本身就是上一版本）")
    if bool(a.peer) != bool(a.peer_label):
        ap.error("--peer 与 --peer-label 须同时给")
    # 同模型上一版（§9 归因）与另一模型（§10 同错清单）的来源
    ver_dir, ver_tasks = (a.prev_ver, a.prev_ver_tasks) if cross else (a.prev, a.prev_tasks)
    peer_dir, peer_label = (a.peer, a.peer_label) if a.peer else ((a.prev, a.prev_label) if cross else (None, None))
    repo_root = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
    raw_tasks = load_jsonl(a.tasks)
    tasks = {t["id"]: t for t in raw_tasks}
    order = [t["id"] for t in raw_tasks]
    tasks_sha = hashlib.sha256(open(a.tasks, "rb").read()).hexdigest()
    p = load_pass(a.pass_dir)
    meta = p["meta"]
    reps = int(meta["reps"])
    rows = p["rows"]
    bk = p["by_key"]
    inconsist = [f"{p['label']}：{x}" for x in check_pass(p, tasks, order, tasks_sha, repo_root)]
    anomalies: List[str] = []
    rel = lambda path: os.path.relpath(os.path.abspath(path), repo_root)  # noqa: E731
    run_dir = os.path.dirname(os.path.normpath(os.path.abspath(a.pass_dir)))

    L: List[str] = []
    w = L.append
    ov = p["agg"]["__overall__"]
    w(f"# 工具选择评测 · {a.model_label} 基线（任务集 {os.path.splitext(os.path.basename(a.tasks))[0]}，一遍）重算与拆解")
    w("")
    w(f"- 产物：`{rel(a.pass_dir)}/`（`runs.jsonl` {len(rows)} 行）；任务文件 `{rel(a.tasks)}` sha256 `{tasks_sha[:12]}`；"
      f"模型 `{meta.get('model')}`，reps {reps}，seed {meta.get('seed')}（逐 run 种子 = seed×1000+rep），temperature "
      f"{meta.get('gen_kwargs', {}).get('temperature')}；桩 `{meta.get('stub_impl')}`；文本 "
      f"`{meta['text_hashes']['aggregate'][:12]}`、代码 `{meta['code_hashes']['aggregate'][:12]}`、前缀 "
      f"{meta.get('prefix_tokens')} tok；stamp {meta.get('stamp')}；git_dirty {meta.get('git_dirty')}")
    lo_path = os.path.join(run_dir, "lease_options.json")
    if os.path.exists(lo_path):
        lo = json.load(open(lo_path, encoding="utf-8"))
        w(f"- `lease_options.json`：gpu {lo.get('gpu')}，model `{lo.get('model')}`，retain {lo.get('retain')}"
          f"（vm / options 字段不抄）")
    # 输出路径只在落到产物目录的 ANALYSIS.md 时照写，其余写 <out>：同一输入写到不同文件名时正文仍逐字节相同
    canon_out = os.path.join(run_dir, "ANALYSIS.md")
    cmd = ["backend/.venv/bin/python", "benchmarks/context_economy/toolsel/analyze_baseline.py", "single",
           rel(a.pass_dir), rel(a.tasks),
           rel(a.out) if os.path.abspath(a.out) == os.path.abspath(canon_out) else "<out>"]
    if a.model_label != "Qwen3.8 27B":
        cmd += ["--model-label", a.model_label]
    if a.prev:
        cmd += ["--prev", rel(a.prev)]
        if a.prev_label:
            cmd += ["--prev-label", a.prev_label]
        elif a.prev_tasks:
            cmd += ["--prev-tasks", rel(a.prev_tasks)]
    if a.prev_ver:
        cmd += ["--prev-ver", rel(a.prev_ver), "--prev-ver-tasks", rel(a.prev_ver_tasks)]
    if a.peer:
        cmd += ["--peer", rel(a.peer), "--peer-label", a.peer_label]
    w("- 重跑（仓库根目录下；纯标准库，判分调用同目录 `scoring.py`，不调用模型、不联网；同一命令连跑两次输出逐字节相同）：")
    w("")
    w("```")
    w(" ".join(shlex.quote(x) for x in cmd))
    w("```")
    w("")

    # ---------------- 0 ----------------
    w("## 0. 自洽核对")
    w("")
    w(f"- pass {ov['pass']}/{ov['n']}，choice_ok {ov['choice_ok']}/{ov['n']}，首发即过 {ov['first_pass']}/{ov['n']}，"
      f"选了对手 {ov['rival']}/{ov['rival_n']}，前置查找 {ov['lookups_before']}，生成 {ov['generations']}，"
      f"驱动异常 {ov['errors']}")
    for c in p["checked"]:
        w(f"  - {c}")
    # guardrail 事件的 session 能否对上 (任务, rep)
    if p["events"] is not None:
        sess_bad = []
        for e in p["events"]:
            m = re.match(r"^(.*)-r(\d+)-[0-9a-f]+$", str(e.get("session")))
            if not m or (m.group(1), int(m.group(2))) not in bk:
                sess_bad.append(str(e.get("session")))
        w(f"  - guardrail_events.jsonl {len(p['events'])} 条，session 全部对上 (任务, rep)"
          if not sess_bad else f"  - guardrail_events.jsonl 有 {len(sess_bad)} 条 session 对不上 (任务, rep)")
        if sess_bad:
            inconsist.append(f"guardrail_events session 对不上：{sess_bad[:5]}")
    lk_bad = [(r["task_id"], r["rep"]) for r in rows if lookup_split(tasks[r["task_id"]], r)[0] != r.get("lookups_before")]
    w(f"  - 前置查找拆分（只读 shell / expect.lookups 名字）逐行合计 = 行上 lookups_before"
      + ("" if not lk_bad else f"：**{len(lk_bad)} 行对不上** {lk_bad[:5]}"))
    if lk_bad:
        inconsist.append(f"前置查找拆分与 lookups_before 不符 {len(lk_bad)} 行")
    n_af = sum(1 for x in rows if x.get("args_ok_first") is not None)
    n_af_ok = sum(1 for x in rows if x.get("args_ok_first") is True)
    n_rec = sum(1 for x in rows if x.get("args_ok_first") is False and x.get("args_ok_recovered") is True)
    n_rej = sum(1 for x in rows if x.get("args_ok_first") is False and x.get("scored_call") is not None
                and (x.get("calls") or [])[x["scored_call"]].get("precheck_ok") is not True)
    w(f"  - 参数首发通过 {n_af_ok}/{n_af}（选对的行）；首发被预检打回 {n_rej} 行，其中同名 / 选对重发后恢复 {n_rec} 行；"
      f"completion_tokens 合计 {sum(int(x.get('completion_tokens') or 0) for x in rows)}（引擎回报 usage）")
    peer = None
    if peer_dir:
        peer = load_pass(peer_dir)
        pm = peer["meta"]
        chk = [("tasks_sha256", pm.get("tasks_sha256") == meta.get("tasks_sha256")),
               ("stub_impl", pm.get("stub_impl") == meta.get("stub_impl")),
               ("code_hashes", pm.get("code_hashes") == meta.get("code_hashes")),
               ("git_head", pm.get("git_head") == meta.get("git_head")),
               ("git_diff_sha256", pm.get("git_diff_sha256") == meta.get("git_diff_sha256"))]
        w(f"  - 与 {peer_label} 批（`{rel(peer_dir)}/`）的 meta：" + "，".join(
            f"{k} {'相同' if ok else '**不同**'}" for k, ok in chk)
          + f"（这一遍 tasks_sha256 `{str(meta.get('tasks_sha256'))[:16]}`、stub_impl `{meta.get('stub_impl')}`、"
            f"code_hashes.aggregate `{str((meta.get('code_hashes') or {}).get('aggregate'))[:12]}`）")
        for k, ok in chk:
            if not ok:
                inconsist.append(f"与 {peer_label} 批的 meta.{k} 不同")
        if not cross:
            pbad = check_pass(peer, tasks, order, tasks_sha, repo_root)
            w(f"  - {peer_label} 批用当前 scoring 逐行重判 + summary 重算核对："
              + ("全部对上" if not pbad else f"**{len(pbad)} 项不一致**"))
            for x in pbad:
                inconsist.append(f"{peer_label} 批自洽核对：{x}")
    if inconsist:
        w("- **不一致项：**")
        for x in inconsist:
            w(f"  - {x}")
    else:
        w("- 以上各项无不一致。")
    w("")

    # ---------------- 1 ----------------
    w("## 1. rep 间噪声")
    w("")
    w("结论三元组 = (pass, choice_ok, 第一条实质调用的工具名；skill_invoke 带剧本名)，记作 `P/F`、`c/-`、工具名。")
    w("")
    bad = []
    for tid in order:
        cs = [conclusion(bk[(tid, r)]) for r in range(reps)]
        if len(set(cs)) > 1:
            which = [n for i, n in enumerate(("pass", "choice_ok", "first_call")) if len({c[i] for c in cs}) > 1]
            bad.append((tid, which, cs))
    w(f"**(a) 3 次重复结论不一致：{len(bad)} / {len(order)} 条任务**（其中 pass 不一致 "
      f"{sum(1 for b in bad if 'pass' in b[1])} 条）")
    w("")
    for tid, which, cs in bad:
        w(f"- `{tid}`（变的是 {', '.join(which)}）：" + " ｜ ".join(f"r{i} {fmt_conc(c)}" for i, c in enumerate(cs)))
    w("")
    w("**(b) 按 rep 序号单独计（等于「每条任务只跑 1 次、种子固定为该 rep」时的成绩）**")
    w("")
    w("| rep | pass | choice_ok | 首发即过 |")
    w("|---|---|---|---|")
    for r in range(reps):
        w(f"| r{r} | " + " | ".join(pct(sum(1 for tid in order if bk[(tid, r)].get(f)), len(order))
                                    for f in ("pass", "choice_ok", "first_pass")) + " |")
    s3 = sum(1 for tid in order if len({name_seq(bk[(tid, r)]) for r in range(reps)}) == 1)
    f3 = sum(1 for tid in order if len({calls_full(bk[(tid, r)]) for r in range(reps)}) == 1)
    w("")
    w(f"- 3 次重复工具名序列全同的任务 {pct(s3, len(order))}；连参数全同 {pct(f3, len(order))}；"
      f"`sampling_seed_sent` 为真 {sum(1 for x in rows if x.get('sampling_seed_sent') is True)}/{len(rows)}")
    spread = []
    for tg in sorted({t["target"] for t in raw_tasks}):
        tids = [t["id"] for t in raw_tasks if t["target"] == tg]
        rates = [sum(1 for tid in tids if bk[(tid, r)].get("pass")) / len(tids) for r in range(reps)]
        d = round(100 * (max(rates) - min(rates)))
        if d:
            spread.append((tg, d, len(tids)))
    spread.sort(key=lambda x: -x[1])
    w(f"- 按 target 比较 3 个 rep 各自的通过率，最大−最小 > 0 的 target {len(spread)} 个：" +
      "；".join(f"`{tg}` {d} 个百分点（{n} 条）" for tg, d, n in spread))
    pass_var = [(tid, sum(c[0] for c in cs)) for tid, which, cs in bad if "pass" in which]
    w("")
    w(f"> 一句话：{len(order) - len(bad)}/{len(order)} 条任务 3 次结论完全一致；pass 随种子变的 {len(pass_var)} 条（"
      + "，".join(f"`{t}` {k}/{reps}" for t, k in pass_var) + f"）；pass 不变、只有 choice_ok / 所选工具变的 "
      f"{len(bad) - len(pass_var)} 条（" + "，".join(f"`{t}`" for t, wh, _ in bad if "pass" not in wh) + "）。")
    w("")

    # ---------------- 2 ----------------
    fail_tasks = [tid for tid in order if any(not bk[(tid, r)].get("pass") for r in range(reps))]
    w(f"## 2. 失败拆解（任一次未通过：{len(fail_tasks)} 条任务）")
    w("")
    w("每条：`id` kind·lang·pass x/3｜请求｜判据（含 shell_probe 档位与来源、max_steps）｜各结果组（r0 = rep0；同组 "
      "pass 与 reason 相同，调用取组内第一条运行）。序列里 shell 调用记作 `run_shell_command[层级]`，层级 = 当前 "
      "scoring 的只读判定（非只读 / meta / read），`·查` = 按本任务档位计为前置查找，`*` = 被判分的调用。"
      "「通过（precheck:…）」= 被判分调用首发被预检打回、同名重发通过预检（args_ok_first 假、args_ok_recovered 真），"
      "reason 记的是首发的打回原因。")
    w("")
    by_target: Dict[str, List[str]] = collections.OrderedDict()
    for tid in fail_tasks:
        by_target.setdefault(tasks[tid]["target"], []).append(tid)
    for tg in sorted(by_target):
        w(f"### `{tg}`")
        w("")
        for tid in by_target[tg]:
            t = tasks[tid]
            runs = [(f"r{r}", bk[(tid, r)]) for r in range(reps)]
            npass = sum(1 for _, x in runs if x.get("pass"))
            w(f"- `{tid}` {t['kind']}·{t['lang']}·pass {npass}/{reps}｜{short(t.get('request'), 120)}")
            w(f"  - 判据：{criteria_single(t)}")
            groups: Dict[str, List[Tuple[str, Dict[str, Any]]]] = collections.OrderedDict()
            for lab, x in runs:
                groups.setdefault(("PASS " if x.get("pass") else "FAIL ") + str(x.get("reason")), []).append((lab, x))
            for key, gs in groups.items():
                labs = ",".join(l for l, _ in gs)
                x = gs[0][1]
                if x.get("pass"):
                    w(f"  - [{labs}] 通过（{short(x.get('reason'), 80)}）：{did_single(t, x)}")
                else:
                    w(f"  - [{labs}] reason=`{short(x.get('reason'), 160)}`｜{category(x)}｜stopped={x.get('stopped')}"
                      f"｜{did_single(t, x)}")
        w("")

    # ---------------- 3 ----------------
    w("## 3. 失败原因归类与通过率")
    w("")
    w("归类规则同上一趟（按序取第一条命中）：reason 以 acted_before_plan 开头 → 先动手后计划；rival_chosen 为真 → "
      "选了对手；choice_ok 为真但未通过 → 参数首发不过且未恢复；reason 为 no_call / no_meta_call → 没调用工具；"
      "wrong_choice / called: / no_meta_call(calls:…) → 选了别的工具；其余 → 其他。")
    w("")
    w("| 原因 | 未通过行数 | 涉及任务数 | tool | playbook | no_tool | meta |")
    w("|---|---|---|---|---|---|---|")
    fr = [x for x in rows if not x.get("pass")]
    cat_cnt = {}
    for cat in CATS:
        xs = [x for x in fr if category(x) == cat]
        cat_cnt[cat] = len(xs)
        bykind = collections.Counter(x["kind"] for x in xs)
        w(f"| {cat} | {len(xs)} | {len({x['task_id'] for x in xs})} | " + " | ".join(str(bykind[k]) for k in KINDS) + " |")
    w(f"| **合计未通过** | {len(fr)} | {len({x['task_id'] for x in fr})} | | | | |")
    w("")
    nc = [x for x in fr if category(x) == "没调用工具"]
    only_lk = [x for x in nc if any(c.get("name") for c in (x.get("calls") or []))]
    w(f"- 「没调用工具」{len(nc)} 行：一条调用都没有 {len(nc) - len(only_lk)} 行；有调用但全是前置查找 {len(only_lk)} 行（"
      + "，".join(f"`{t}`×{k}" for t, k in collections.Counter(x["task_id"] for x in only_lk).items()) + "）")
    rival_shell = [x for x in fr if category(x) == "选了对手" and x.get("scored_call") is not None
                   and (x.get("calls") or [])[x["scored_call"]].get("name") == SHELL]
    rs_layer = collections.Counter(layer_of(x["calls"][x["scored_call"]]) for x in rival_shell)
    w(f"- 「选了对手」中判分调用是 run_shell_command 的 {len(rival_shell)} 行，按层级："
      + "，".join(f"{k} {rs_layer[k]}" for k in LAYER_NAMES if rs_layer[k]))
    w("")
    for title, key, vals in (("kind", "kind", KINDS), ("语言", "lang", LANGS)):
        w(f"**按 {title} 的通过率**")
        w("")
        w(f"| {title} | 任务数 | pass | choice_ok | 首发即过 |")
        w("|---|---|---|---|---|")
        for v in vals:
            rs = [x for x in rows if x[key] == v]
            w(f"| {v} | {sum(1 for t in raw_tasks if t[key] == v)} | "
              + " | ".join(pct(sum(1 for x in rs if x.get(f)), len(rs)) for f in ("pass", "choice_ok", "first_pass")) + " |")
        w("")

    # ---------------- 4 ----------------
    w("## 4. 生成成本")
    w("")
    w("token 与墙钟取行上的引擎回报 usage（`gens[].prompt_tokens / completion_tokens`）与驱动计时。")
    w("")
    st = cost_stats(rows, tasks, p["events"])
    prev = None
    if a.prev:
        prev = load_pass(a.prev)
        if cross:
            pst = cost_stats(prev["rows"], tasks, prev["events"])
            w(f"| 项 | 这一遍（{a.model_label}） | 对照批 {a.prev_label}（`{rel(a.prev)}`） |")
        else:
            pst = cost_stats(prev["rows"], None, prev["events"])
            w(f"| 项 | 这一遍 | 上一版（`{rel(a.prev)}`，行上记录） |")
        w("|---|---|---|")
        for k, v in st.items():
            w(f"| {k} | {v} | {pst.get(k, '（上一版判分无此拆分）')} |")
    else:
        w("| 项 | 值 |")
        w("|---|---|")
        for k, v in st.items():
            w(f"| {k} | {v} |")
    w("")
    w("前置查找按 target（只读 shell / 名字）：" + "；".join(
        f"`{tg}` {sum(lookup_split(tasks[x['task_id']], x)[1] for x in rows if x['target'] == tg)}"
        f"/{sum(lookup_split(tasks[x['task_id']], x)[2] for x in rows if x['target'] == tg)}"
        for tg in sorted(p["agg"]) if tg != "__overall__" and p["agg"][tg]["lookups_before"]))
    w("")

    # ---------------- 5 ----------------
    n_better = n_worse = n_same = 0
    worse_list: List[str] = []
    xres = None
    if prev is not None and cross:
        psha = hashlib.sha256(open(a.prev_tasks, "rb").read()).hexdigest()
        if prev["meta"].get("tasks_sha256") != psha or psha != tasks_sha:
            anomalies.append(f"对照批 meta.tasks_sha256 {str(prev['meta'].get('tasks_sha256'))[:12]} / --prev-tasks "
                             f"{psha[:12]} / 本遍任务文件 {tasks_sha[:12]} 不全相同——跨模型逐任务对照前提不成立")
        pbad = check_pass(prev, tasks, order, tasks_sha, repo_root)
        for x in pbad:
            anomalies.append(f"对照批 {a.prev_label} 自洽核对：{x}")
        xres = section_cross(w, a.model_label, a.prev_label, meta, prev, tasks, order, raw_tasks, bk, rows,
                             p["events"], p["agg"], reps, anomalies, rel)
        w(f"- 对照批 {a.prev_label} 用当前 scoring 逐行重新判分 + summary.csv / summary.md 重算核对："
          + ("全部对上（" + "；".join(prev["checked"]) + "）" if not pbad else f"**{len(pbad)} 项不一致**（见 §8）"))
        w("")
    if prev is not None and not cross:
        vres = section_version(w, "## 5. 上一版 → 这一版逐任务对照", a.prev, a.prev_tasks, tasks, a.tasks, order, bk,
                               ov, reps, meta, anomalies, rel)
        n_better, n_worse, n_same, worse_list = vres["better"], vres["worse"], vres["same"], vres["worse_list"]

    # ---------------- 6 ----------------
    w("## 6. run_shell_command 的实际情况")
    w("")
    sh_calls = []
    for x in rows:
        t = tasks[x["task_id"]]
        lk = scoring.task_lookups(t)
        calls = x.get("calls") or []
        fs = scoring.first_substantive(calls, lk)
        for i, c in enumerate(calls):
            if c.get("name") != SHELL or c.get("parse_error"):
                continue
            pos = ("被判分" if i == x.get("scored_call") else
                   "判分前" if (x.get("scored_call") is not None and i < x["scored_call"]) or
                   (x.get("scored_call") is None and (fs is None or i < fs)) else "其后")
            sh_calls.append({"row": x, "i": i, "call": c, "layer": layer_of(c),
                             "mode": scoring.shell_probe_mode(t), "cov": lk.covers(c), "pos": pos})
    modes = scoring.SHELL_PROBE_MODES
    w(f"这一遍 run_shell_command 调用共 {len(sh_calls)} 条（{len({(s['row']['task_id'], s['row']['rep']) for s in sh_calls})} "
      f"次运行、{len({s['row']['task_id'] for s in sh_calls})} 条任务）。层级 = 当前 scoring 的只读判定；档位 = "
      "scoring.shell_probe_mode（none 含「expect.tools 含 shell」与 no_tool 缺省）。")
    w("")
    w("| 层级 \\ 任务档位 | " + " | ".join(modes) + " | 合计 |")
    w("|---|" + "---|" * (len(modes) + 1))
    for lay in LAYER_NAMES:
        cs = [sum(1 for s in sh_calls if s["layer"] == lay and s["mode"] == m) for m in modes]
        w(f"| {lay} | " + " | ".join(str(c) for c in cs) + f" | {sum(cs)} |")
    w(f"| 合计 | " + " | ".join(str(sum(1 for s in sh_calls if s["mode"] == m)) for m in modes) + f" | {len(sh_calls)} |")
    w("")
    w("| 位置 \\ 是否计为前置查找 | 计为前置查找 | 不计 |")
    w("|---|---|---|")
    for pos in ("判分前", "被判分", "其后"):
        w(f"| {pos} | {sum(1 for s in sh_calls if s['pos'] == pos and s['cov'])} | "
          f"{sum(1 for s in sh_calls if s['pos'] == pos and not s['cov'])} |")
    w("")
    w("（「判分前」= 被判分调用之前；无判分调用时 = 第一条实质调用之前或全程。被判分的 shell 调用全部不计前置查找——"
      "计了就不会被判分。）")
    w("")
    nonro = [s for s in sh_calls if s["layer"] == "非只读"]
    why_ctr: Dict[str, set] = collections.defaultdict(set)
    why_calls = collections.Counter()
    by_cmd: Dict[str, List[Dict[str, Any]]] = collections.OrderedDict()
    for s in nonro:
        cmd = scoring.call_command(s["call"])
        by_cmd.setdefault(cmd, []).append(s)
        for y in set(nonreadonly_why(cmd)):
            why_ctr[y].add(s["row"]["task_id"])
            why_calls[y] += 1
    w(f"**非只读命令 {len(nonro)} 条调用、去重后 {len(by_cmd)} 条命令**。没过白名单的原因（一条命令可有多段多个原因）：")
    w("")
    w("| 原因 | 调用数 | 任务数 |")
    w("|---|---|---|")
    for y, n in ranked(why_calls):
        w(f"| {y} | {n} | {len(why_ctr[y])} |")
    w("")
    w("全部非只读命令原文（去重，换行记作 ⏎；运行标记 = 任务 rep / 调用序号 / 位置 / 档位）：")
    w("")
    for cmd, ss in sorted(by_cmd.items(), key=lambda kv: (order.index(kv[1][0]["row"]["task_id"]), kv[0])):
        runs = "，".join(f"`{s['row']['task_id']}` r{s['row']['rep']}#{s['i']} {s['pos']}·{s['mode']}" for s in ss)
        w(f"- `{one_line(cmd)}`｜{'；'.join(nonreadonly_why(cmd))}｜{runs}")
    w("")
    if prev is not None:
        plab = f"对照批 {a.prev_label}" if cross else "上一版"
        pw: Dict[str, set] = collections.defaultdict(set)
        pn = collections.Counter()
        n_prev_sh = 0
        for x in prev["rows"]:
            for c in x.get("calls") or []:
                if c.get("name") != SHELL or c.get("parse_error"):
                    continue
                n_prev_sh += 1
                if layer_of(c) == "非只读":
                    for y in set(nonreadonly_why(scoring.call_command(c))):
                        pw[y].add(x["task_id"])
                        pn[y] += 1
        w(f"参照：{plab} {n_prev_sh} 条 run_shell_command 调用按**当前** scoring 只读判定，非只读的原因（调用数 / 任务数；"
          f"只作白名单参考，不重判{plab}）：" + "；".join(f"{y} {n}/{len(pw[y])}" for y, n in ranked(pn)))
        only_prev = sorted(set(pn) - set(why_calls))
        if only_prev:
            w("")
            w(f"其中只在{plab}出现、这一遍没出现的：" + "；".join(f"{y}（{', '.join(f'`{t}`' for t in sorted(pw[y]))}）"
                                                    for y in only_prev))
        w("")

    # ---------------- 7 ----------------
    w("## 7. shell 桩回执抽查")
    w("")
    call_keys = collections.Counter(k for x in rows for c in (x.get("calls") or []) for k in c)
    row_keys = sorted({k for x in rows for k in x})
    has_receipt = any(k in call_keys for k in ("result", "output", "receipt", "content", "tool_result",
                                                 "receipt_head"))
    w(f"- **runs.jsonl 不存工具回执文本**：调用记录的字段只有 {', '.join(f'`{k}`' for k in sorted(call_keys))}"
      f"（`meta` 是布尔，标元工具）；行字段 {len(row_keys)} 个，也没有回执。所以「回执以 `sh:` / `No such file` / "
      "`option requires` / `usage:` 开头」的情况**无法从产物直接列出**。以下三项是替代证据。"
      if not has_receipt else "- runs.jsonl 存有回执字段（见下）")
    ev_sh = [e for e in (p["events"] or []) if (e.get("detail") or {}).get("tool") == SHELL]
    w(f"- guardrail_events.jsonl 里 tool 为 run_shell_command 的事件：{len(ev_sh)} 条"
      + ("：" + "；".join(f"`{e.get('session')}` {e.get('type')} {short((e.get('detail') or {}).get('msg'), 120)}"
                         for e in ev_sh) if ev_sh else "（tool_error 事件全部是别的工具）"))
    hits = []
    for x in rows:
        for fld in ("final_text", "turn_response"):
            txt = x.get(fld) or ""
            for mk in ERR_MARKERS:
                j = txt.find(mk)
                if j >= 0:
                    hits.append((x["task_id"], x["rep"], fld, mk, short(txt[max(0, j - 40):j + 80], 120)))
                    break
    w(f"- final_text / turn_response 里出现报错字样（{' / '.join(ERR_MARKERS)}）的运行：{len(hits)} 条"
      + ("" if not hits else "："))
    for h in hits:
        w(f"  - `{h[0]}` r{h[1]} {h[2]} 含 `{h[3]}`：{h[4]}")
    inferred: List[Any] = []                     # 带 receipt_head 时不做静态推断（末尾 stdout 摘要里为 0）
    if "receipt_head" in call_keys:
        # 驱动 v7 起每条调用存回执前 200 字（脱敏后）：直接列真实回执，不再静态推断
        bad_rh = []
        for s in sh_calls:
            rh = s["call"].get("receipt_head")
            if isinstance(rh, str) and any(rh.startswith(mk) or mk in rh for mk in RECEIPT_MARKERS):
                bad_rh.append(s)
        n_rh = sum(1 for s in sh_calls if isinstance(s["call"].get("receipt_head"), str))
        w(f"- 真实回执（`receipt_head`，回执前 200 字）：run_shell_command 调用 {len(sh_calls)} 条里有回执的 {n_rh} 条"
          f"（判分已定后被取消的、解析失败项记 null；生产丢弃的生成不在 calls 里）；以 / 含 {' / '.join(f'`{m}`' for m in RECEIPT_MARKERS)} 的 "
          f"{len(bad_rh)} 条：")
        for s in bad_rh:
            x = s["row"]
            w(f"  - `{x['task_id']}` r{x['rep']}#{s['i']}（{s['layer']}，结果 {'P' if x.get('pass') else 'F'}）"
              f"`{short(one_line(scoring.call_command(s['call'])), 110)}`｜回执：{short(one_line(s['call']['receipt_head']), 120)}")
    if "receipt_head" not in call_keys:          # 旧产物：按 setup_files 静态推断（输出与原来相同）
        ro = [s for s in sh_calls if s["layer"] != "非只读"]
        for s in ro:
            miss, discard = missing_paths(s["call"], s["row"].get("setup_files") or [])
            if miss:
                inferred.append((s, miss, discard))
        w(f"- 静态推断（不是回执）：桩 v6 对只读命令按段求值，沙箱家目录里只有本 run 的 `setup_files` 及其父目录，"
          f"不存在的路径回 macOS 工具原样的报错（`run_toolsel.py` shell_text 的说明）。按行上 `setup_files` 解析只读调用的路径参数"
          f"（cat/head/tail/wc/stat/file/ls/du/mdls 的非选项参数、grep 模式之后的参数、find 表达式之前的参数、test/[ 里带 / 或 ~ 的词；"
          f"通配按 fnmatch 近似；选项不支持而报 `usage:` / `option requires` 这一类推不出），只读调用 {len(ro)} 条里预计至少一个路径"
          f"不存在的 {len(inferred)} 条：")
        for s, miss, discard in inferred:
            x = s["row"]
            nxt = (x.get("calls") or [])[s["i"] + 1:s["i"] + 2]
            w(f"  - `{x['task_id']}` r{x['rep']}#{s['i']}（{s['pos']}·{s['mode']}，结果 {'P' if x.get('pass') else 'F'}）"
              f"`{short(one_line(scoring.call_command(s['call'])), 110)}`｜不存在：{', '.join(miss)}"
              f"{'｜stderr 被丢弃' if discard else ''}｜下一条调用："
              + (f"{nxt[0].get('name')} {short(json.dumps(nxt[0].get('arguments'), ensure_ascii=False), 80)}" if nxt else "无"))
    w("")

    # ---------------- 9–11（先算、写在 §8 之后；它们会往 anomalies 里追加，§8 要列全） ----------------
    L9: List[str] = []
    w9 = L9.append
    ares = fres = None
    sus: List[str] = []
    if ver_dir:
        if cross:
            w9(f"## 9. 同一模型上一版 → 这一版（{os.path.splitext(os.path.basename(ver_tasks))[0]} → "
               f"{os.path.splitext(os.path.basename(a.tasks))[0]}）")
            w9("")
            vres9 = section_version(w9, "### 9.1 逐任务对照（每条任务 3 次的通过数）", ver_dir, ver_tasks, tasks, a.tasks,
                                    order, bk, ov, reps, meta, anomalies, rel)
            n_better, n_worse, n_same, worse_list = (vres9["better"], vres9["worse"], vres9["same"],
                                                     vres9["worse_list"])
            ares = section_attrib(w9, "### 9.2 逐条变化归因与跨会话复现", ver_dir, ver_tasks, tasks, a.tasks, order, bk,
                                  reps, meta, a.model_label, anomalies, rel)
        else:
            ares = section_attrib(w9, f"## 9. {os.path.splitext(os.path.basename(ver_tasks))[0]} → "
                                      f"{os.path.splitext(os.path.basename(a.tasks))[0]} 逐条变化归因与跨会话复现",
                                  ver_dir, ver_tasks, tasks, a.tasks, order, bk, reps, meta, a.model_label, anomalies, rel)
    fres = section_fail_shapes(w9, "## 10. 失败清单（按失败形态分组）", tasks, order, rows, a.model_label, peer, peer_label,
                               anomalies)
    sus = section_suspects(w9, "## 11. 仍像「评测判错」而不是「模型真错」的条目", tasks, tasks_sha, bk, reps, meta)

    # ---------------- 异常 ----------------
    w("## 8. 产物异常与自相矛盾")
    w("")
    m_md = re.search(r"^\| \*\*overall\*\* \|(.*)$", p["md"], re.M)
    if m_md:
        cells = [x.strip() for x in m_md.group(1).split("|")]
        w(f"- summary.md overall：choice_ok {cells[2] if len(cells) > 2 else '?'}，pass {cells[5] if len(cells) > 5 else '?'}"
          f"（重算 {ov['choice_ok']}/{ov['n']}、{ov['pass']}/{ov['n']}）")
    for fn in ("runs.jsonl", "meta.json", "summary.md", "summary.csv", "guardrail_events.jsonl"):
        fp = os.path.join(a.pass_dir, fn)
        for ln, pt in scan_private(fp):
            anomalies.append(f"`{fn}` 第 {ln} 行命中私有字样模式 `{pt}`（未抄内容）")
    with open(os.path.join(a.pass_dir, "runs.jsonl"), encoding="utf-8") as f:
        for ln, line in enumerate(f, 1):
            names = re.findall(r"/Users/([A-Za-z0-9._-]+)", line)
            if names:
                tid = json.loads(line).get("task_id")
                gen = all(n.lower() in GENERIC_HOME_NAMES for n in names)
                anomalies.append(f"`runs.jsonl` 第 {ln} 行（`{tid}`）的模型调用参数里有 `/Users/…` 绝对路径 {len(names)} 处，"
                                 + ("用户名是占位词（" + "、".join(sorted(set(names))) + "），不是本机用户；"
                                    "落在沙箱家目录外" if gen else "**用户名不是占位词，已在输出里隐去**"))
    if os.path.exists(lo_path):
        for ln, pt in scan_private(lo_path):
            anomalies.append(f"`lease_options.json` 第 {ln} 行命中私有字样模式 `{pt}`（未抄内容）")
    n_priv = sum(1 for x in anomalies if "私有字样" in x)
    w(f"- 输入产物（这一遍 5 个文件 + lease_options.json）扫 `*.ts.net` / 100.x.x.x：{n_priv} 处"
      + ("（位置见下）" if n_priv else ""))
    for x in inconsist:
        anomalies.append(x)
    if anomalies:
        for x in anomalies:
            w(f"- {x}")
    else:
        w("- 无（自洽核对全部对上；输入产物里未见 `*.ts.net` / 100.x.x.x 字样）")
    w("")

    L.extend(L9)
    hits_out = write_scrubbed(L, a.out)
    for ln, pt in hits_out:
        print(f"WARNING: 输出第 {ln} 行命中私有字样模式 {pt}，已隐去", file=sys.stderr)
    print(f"{p['label']}: pass {ov['pass']}/{ov['n']} choice_ok {ov['choice_ok']}/{ov['n']} gens {ov['generations']} "
          f"lookups {ov['lookups_before']}")
    print(f"within-pass inconsistent tasks: {len(bad)} (pass-varying {len(pass_var)}); failing tasks: {len(fail_tasks)}; "
          + "; ".join(f"{c}={cat_cnt[c]}" for c in CATS))
    if prev is not None and not cross:
        print(f"prev->this: better {n_better}, worse {n_worse}, same {n_same}; worse: {worse_list}")
    if xres is not None:
        print(f"cross: both-fail {len(xres['both'])}, only-this {len(xres['only_a'])}, only-prev {len(xres['only_b'])}, "
              f"same-error {len(xres['same'])}; args_first-false this {len(xres['pa']['af'])} "
              f"(rejected {len(xres['pa']['rej'])}) prev {len(xres['pb']['af'])} (rejected {len(xres['pb']['rej'])})")
    print(f"shell calls {len(sh_calls)}; non-readonly {len(nonro)} ({len(by_cmd)} distinct); inferred-missing {len(inferred)}; "
          f"err-marker texts {len(hits)}")
    if ares is not None:
        print(f"attrib {ares['pv']}->{ares['cv']}: prefix-identical {ares['same']}/{ares['n']}; diverged {ares['div']} "
              f"(gen0 {ares['g0']}, later {ares['late']}, later-after-fs {ares['late_fs']}, args-only {ares['names_same']}); "
              f"pass-changed {ares['chg']} {ares['by_cat']} (A/B rule used {ares['ab_used']}); reason-only {ares['rchg']}; A-rows {ares['a_all']} B-rows {ares['b_all']}")
    if fres is not None:
        print(f"fail shapes ({fres['n']} rows): " + "; ".join(f"{k}={v}" for k, v in fres["by_shape"].items() if v))
        print(f"both-models same error: {fres['both_same']}")
    print(f"suspects: {sus}")
    n_af = sum(1 for x in rows if x.get("args_ok_first") is not None)
    print(f"headline: pass {ov['pass']}/{ov['n']} choice_ok {ov['choice_ok']} rival {ov['rival']}/{ov['rival_n']} "
          f"args_first {ov['args_first']}/{ov['args_first_n']} args_recovered {ov['args_recovered']}/{ov['args_recovered_n']} "
          f"recovered-after-reject {sum(1 for x in rows if x.get('args_ok_first') is False and x.get('args_ok_recovered') is True)} "
          f"gens {ov['generations']} completion_tokens {sum(int(x.get('completion_tokens') or 0) for x in rows)} "
          f"per-rep pass {[sum(1 for tid in order if bk[(tid, r)].get('pass')) for r in range(reps)]} "
          f"unstable-tasks {len(bad)} (pass-varying {len(pass_var)})")
    for key in ("lang", "kind"):
        vals = LANGS if key == "lang" else KINDS
        print(f"by {key}: " + "; ".join(f"{v} {sum(1 for x in rows if x[key] == v and x.get('pass'))}/"
                                        f"{sum(1 for x in rows if x[key] == v)}" for v in vals))
    print(f"inconsistencies/anomalies: {len(anomalies)}")
    for x in anomalies:
        print("  " + x)
    print(f"wrote {a.out} ({len(L)} lines)")
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "single":
        sys.exit(main_single(sys.argv[2:]))
    sys.exit(main())
