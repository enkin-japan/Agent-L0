#!/usr/bin/env python3
"""工具选择评测：同一 VM 会话里多臂（只差模型可见文本）的对照重算（纯标准库，只读产物，可重复运行）。

用法（仓库根目录下）：
    backend/.venv/bin/python benchmarks/context_economy/toolsel/analyze_arms.py \
        benchmarks/data/toolsel-phase2-b1-gemma31b-20261124 --arms base,m1,r1 \
        --out benchmarks/data/toolsel-phase2-b1-gemma31b-20261124/ARMS.md \
        [--tasks <任务文件>]                         # 缺省 = 第一臂 meta.tasks_file（仓库相对）
        [--model-label "Gemma 4 31B"]
        [--expect-text-diff m1=件,件 --expect-text-diff r1=件,件]   # 相对第一臂应当不同的 text_hashes 件（不含 aggregate）
        [--expect-meta-diff s1=core,agent_cfg_fingerprint]          # 结构臂：相对第一臂应当不同的 meta 键（只许这两个）
        [--cross-session-ref 10 --cross-session-note "…"]           # 计划 §7.14 记的跨会话翻转量（外部尺子，原样引用）
        [--prev-baseline <旧基线 pass 目录>]          # 第一臂相对旧基线的汇总（跨会话，不逐行比）
        [--allow-incomplete]                          # 完整性核对不过时仍出表（顶部警告，不能作结论）

产物根目录下每臂一个 `arm-<标签>/`（runs.jsonl、meta.json）。第一臂是参照臂；配对对照取全部 i<j 的臂对。
全部数字由本脚本从 runs.jsonl / meta.json 现算；判分用同目录 scoring.py 逐行重判并与行上记录核对；失败形态、错误签名等
口径直接 import analyze_baseline.py 的函数（不改它）。输出不随 PYTHONHASHSEED 变（计数同数时按键名排）。
完整性核对（行数、(task_id, rep) 无缺无重、任务集 / 桩 / 步数规则 / 驱动代码哈希各臂一致且等于当前驱动、重判一致、无驱动异常行、
逐行种子确认进了请求、每个非参照臂都给了 --expect-text-diff 且 text_hashes 差异与之相符、--prev-baseline 可读且非空；
--expect-meta-diff 声明的键必须真的与参照臂不同，没声明的 SAME_META 键照旧必须相同）
不过时：退出码 2、原因写 stderr、不写输出（--allow-incomplete 除外）。
不调用模型、不联网、不写输出文件以外的任何东西。

换批次时要改的两张表：`WATCH_GROUPS`（改写定稿 §3 要盯的 target 组）与 `SAME_FAIL_V3`（计划 §7.14 的 12 条）——
二者绑定第 2 期第一批；另 `SHAPE_SHELL` / `SHAPE_REPLY` 按 `analyze_baseline.SHAPES` 的下标取，SHAPES 改序时跟着改。
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import math
import os
import re
import shlex
import sys
from fractions import Fraction
from typing import Any, Dict, List, Optional, Sequence, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import scoring  # noqa: E402  判分的唯一实现
import analyze_baseline as AB  # noqa: E402  复用：fail_shape / err_sig / conclusion / run_trace / 脱敏写出等

REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
SCORING_REL = "benchmarks/context_economy/toolsel/scoring.py"
DRIVER_PATH = os.path.join(HERE, "run_toolsel.py")
SHELL = scoring.SHELL_TOOL

#: 各臂必须相同的 meta 字段（模型、采样、任务、配置；文本与前缀除外；network_attempts 逐批不同，不比）
SAME_META = ("model", "revision", "dialect", "backend", "reps", "seed", "gen_kwargs", "sampling", "tasks_sha256",
             "task_ids", "stub_impl", "free_meta_gens", "code_hashes", "agent_cfg_fingerprint", "core", "top_k",
             "skills", "availability", "tool_schema_mode_effective", "run_timeout_s", "n_tools", "meta_tools",
             "max_consecutive_errors", "decl_self_consistent")

#: 改写定稿 §3 要单看的 target 组（`benchmarks/context_economy/phase2-rewrite-batch1-20261124.md` §3）。
#: 组名 → (target 列表, 是否附 kind=no_tool 整体, 说明)
WATCH_GROUPS: List[Tuple[str, List[str], bool, str]] = [
    ("A. shell 声明不再自称 PRIMARY", ["move_file", "code_explore", "copy_file", "trash_file", "file_extract",
                                    "run_shell_command"], False,
     "前五个应不降或升；run_shell_command 自己不应降"),
    ("B. memory_write 指向 remember", ["remember", "memory_write"], False, "remember 应升；memory_write 不应降、不应多存"),
    ("C. run_math 分界句提前", ["math_research", "run_math"], False, "math_research 应升；run_math 不应降"),
    ("D. 含糊反问与 no_tool", ["prompt:goal-ambiguity"], True, "goal-ambiguity 应不降；no_tool 整体不该多出或少掉反问"),
    ("E. heredoc 禁令句", ["write_file", "edit_file"], False, "不应退回 heredoc"),
]

#: 计划 §7.14：v3 两模型同错且错法相同的 12 条任务（第 2 期改写的优先对象）
SAME_FAIL_V3 = ("remember.zh.1", "remember.ja.1", "complete_step.ja.1", "schedule_create.en.1", "file_extract.en.1",
                "code_explore.zh.1", "code_explore.ja.1", "move_file.zh.1", "math_research.zh.1",
                "math_research.en.1", "math_research.ja.1", "prompt:goal-ambiguity.ja.1")

#: --expect-meta-diff 只许点名的 SAME_META 键（结构臂：只改 config.yaml 的 agent.tool_routing.core；
#: agent_cfg_fingerprint 随 core 变）。别的键一律不许豁免
META_DIFF_KEYS = ("core", "agent_cfg_fingerprint")

SHAPE_SHELL = AB.SHAPES[5]
SHAPE_REPLY = AB.SHAPES[13]


# ---------------- 小工具 ----------------

def sha256_file(path: str) -> Optional[str]:
    if not os.path.isfile(path):
        return None
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def current_stub_impl() -> Optional[str]:
    """不 import 驱动（会拉 framework），只按字面读 STUB_IMPL。"""
    if not os.path.isfile(DRIVER_PATH):
        return None
    with open(DRIVER_PATH, encoding="utf-8") as f:
        m = re.search(r'^STUB_IMPL\s*=\s*"([^"]+)"', f.read(), re.M)
    return m.group(1) if m else None


def sign_test_p(n_pos: int, n_neg: int) -> float:
    """精确二项符号检验（双侧，p=1/2）：不一致对里 n_pos 个向一边、n_neg 个向另一边。没有不一致对时为 1。"""
    n = n_pos + n_neg
    if n == 0:
        return 1.0
    k = min(n_pos, n_neg)
    tail = sum(Fraction(math.comb(n, i)) for i in range(k + 1)) / Fraction(2 ** n)
    return float(min(Fraction(1), 2 * tail))


def fmt_p(p: float) -> str:
    return "1" if p >= 0.9995 else (f"{p:.3f}" if p >= 0.001 else f"{p:.1e}")


def load_tasks(path: str, lenient: bool = False) -> Tuple[List[Dict[str, Any]], bool]:
    """返回 (任务列表, 是否退回了宽松读取)。缺省严格：scoring.parse_tasks 不过即抛 ValueError。
    lenient=True 只给旧基线的任务文件用：按当前校验不过时退回原样读取，并由调用方在输出里注明。"""
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    try:
        return scoring.parse_tasks(lines, source=os.path.basename(path)), False
    except ValueError:
        if not lenient:
            raise
        return [scoring.normalize_task(json.loads(x)) for x in lines
                if x.strip() and not x.strip().startswith("#")], True


def load_arm(root: str, label: str) -> Dict[str, Any]:
    d = os.path.join(root, f"arm-{label}")
    arm: Dict[str, Any] = {"label": label, "dir": d, "rows": [], "meta": {}, "load_errors": []}
    rp, mp = os.path.join(d, "runs.jsonl"), os.path.join(d, "meta.json")
    if not os.path.isfile(rp):
        arm["load_errors"].append(f"缺 {os.path.relpath(rp, root)}")
    else:
        with open(rp, encoding="utf-8") as f:
            for i, line in enumerate(f, 1):
                if not line.strip():
                    continue
                try:
                    arm["rows"].append(json.loads(line))
                except json.JSONDecodeError:
                    arm["load_errors"].append(f"runs.jsonl 第 {i} 行解析不了")
    if not os.path.isfile(mp):
        arm["load_errors"].append(f"缺 {os.path.relpath(mp, root)}")
    else:
        try:
            with open(mp, encoding="utf-8") as f:
                arm["meta"] = json.load(f)
        except json.JSONDecodeError:
            arm["load_errors"].append("meta.json 解析不了")
    arm["by_key"] = first_by_key(arm["rows"])
    return arm


def first_by_key(rows: Sequence[Dict[str, Any]]) -> Dict[Tuple[Any, Any], Dict[str, Any]]:
    """(task_id, rep) → 行；同键多行时一律保留第一行（重复行本身由完整性核对拒绝，只在 --allow-incomplete 下走到这里）。"""
    out: Dict[Tuple[Any, Any], Dict[str, Any]] = {}
    for r in rows:
        out.setdefault((r.get("task_id"), r.get("rep")), r)
    return out


def flat(d: Any, p: str = "") -> Dict[str, Any]:
    return AB.flat_meta(d, p)


def text_diff(m_a: Dict[str, Any], m_b: Dict[str, Any]) -> List[str]:
    fa, fb = flat(m_a.get("text_hashes") or {}), flat(m_b.get("text_hashes") or {})
    return sorted(k for k in set(fa) | set(fb) if k != "aggregate" and fa.get(k) != fb.get(k))


# ---------------- 0. 完整性 ----------------

def check_integrity(arms: List[Dict[str, Any]], tasks: Dict[str, Dict[str, Any]], order: List[str], tasks_sha: str,
                    expect_diff: Optional[Dict[str, List[str]]] = None,
                    cur_scoring_sha: Optional[str] = None, cur_stub: Optional[str] = None,
                    cur_free: Optional[int] = None,
                    expect_meta: Optional[Dict[str, List[str]]] = None) -> Tuple[List[str], List[str]]:
    """返回 (problems, notes)。problems 非空 = 不能作结论。notes = 核对过的项目（Markdown 行）。
    expect_meta = {臂: [键]}（--expect-meta-diff）：这些键在该臂上必须与参照臂不同（相同 = 声明过时，拒）；只许
    META_DIFF_KEYS、只许非参照臂（否则同样记问题）。没声明的 SAME_META 键照旧必须相同。"""
    problems: List[str] = []
    notes: List[str] = []
    expect_diff = expect_diff or {}
    expect_meta = expect_meta or {}
    if cur_scoring_sha is None:
        cur_scoring_sha = sha256_file(os.path.join(REPO_ROOT, SCORING_REL))
    ref = arms[0]
    if cur_stub is None:
        problems.append("读不出当前驱动的 STUB_IMPL（run_toolsel.py 缺失或没有该常量），无法核对桩版本")
    if cur_free is None:
        problems.append("没有给出当前 scoring.FREE_META_GENS，无法核对步数规则")
    for a in arms:
        lab, rows, meta = a["label"], a["rows"], a["meta"]
        problems += [f"{lab}：{x}" for x in a["load_errors"]]
        reps = int(meta.get("reps") or 0)
        exp_n = len(order) * reps
        cnt = collections.Counter((r.get("task_id"), r.get("rep")) for r in rows)
        dup = sorted((k for k, v in cnt.items() if v > 1), key=str)
        missing = [(t, i) for t in order for i in range(reps) if (t, i) not in cnt]
        extra = sorted((k for k in cnt if k[0] not in tasks or not isinstance(k[1], int) or not 0 <= k[1] < reps),
                       key=str)
        if len(rows) != exp_n:
            problems.append(f"{lab}：runs.jsonl {len(rows)} 行 ≠ 任务 {len(order)} × reps {reps} = {exp_n}")
        if dup:
            problems.append(f"{lab}：重复的 (task_id, rep) {len(dup)} 个：{dup[:5]}")
        if missing:
            problems.append(f"{lab}：缺 (task_id, rep) {len(missing)} 个：{missing[:5]}")
        if extra:
            problems.append(f"{lab}：任务文件 / rep 范围之外的行 {len(extra)} 个：{extra[:5]}")
        if meta.get("status") != "complete":
            problems.append(f"{lab}：meta.status={meta.get('status')}（{meta.get('status_reason')}）")
        if meta.get("expected_rows") != exp_n or meta.get("rows_written") != len(rows):
            problems.append(f"{lab}：meta expected_rows={meta.get('expected_rows')} rows_written="
                            f"{meta.get('rows_written')}，实际 {len(rows)} / 应 {exp_n}")
        if meta.get("tasks_sha256") != tasks_sha:
            problems.append(f"{lab}：meta.tasks_sha256 {str(meta.get('tasks_sha256'))[:16]} ≠ 任务文件 {tasks_sha[:16]}")
        if meta.get("task_ids") != order:
            problems.append(f"{lab}：meta.task_ids 与任务文件的 id 顺序不同")
        if meta.get("stub_impl") != cur_stub:
            problems.append(f"{lab}：stub_impl {meta.get('stub_impl')} ≠ 当前驱动 {cur_stub}")
        fm = meta.get("free_meta_gens")
        if not isinstance(fm, int) or isinstance(fm, bool) or fm != cur_free:
            problems.append(f"{lab}：free_meta_gens={fm!r}（当前 scoring.FREE_META_GENS={cur_free}）")
        run_sha = ((meta.get("code_hashes") or {}).get("files") or {}).get(SCORING_REL)
        if run_sha != cur_scoring_sha:
            problems.append(f"{lab}：跑时 scoring.py {str(run_sha)[:16]} ≠ 当前 {str(cur_scoring_sha)[:16]}（重判不代表跑时口径）")
        # 行级
        errs = [r for r in rows if scoring.is_error_row(r)]
        if errs or meta.get("error_rows"):
            ek = collections.Counter(str(r.get("error_kind")) for r in errs)
            problems.append(f"{lab}：驱动异常行 {len(errs)}（meta.error_rows={meta.get('error_rows')}）："
                            + "，".join(f"{k}×{v}" for k, v in AB.ranked(ek)))
        n_res = n_free = n_meta_row = n_gen = n_tok = n_nofree = 0
        first_bad: List[str] = []
        for r in rows:
            t = tasks.get(r.get("task_id"))
            if t is None or scoring.is_error_row(r):
                continue
            if any(r.get(k) != t.get(k) for k in ("target", "kind", "lang")):
                n_meta_row += 1
            gens = r.get("gens") or []
            s = scoring.score(t, r.get("calls") or [], r.get("final_text") or "", int(r.get("generations") or 0))
            diffs = [f for f in AB.SCORE_FIELDS if s.get(f) != r.get(f)]
            if diffs:
                n_res += 1
                if len(first_bad) < 5:
                    first_bad.append(f"{r['task_id']} r{r['rep']}：" + ", ".join(
                        f"{f} 行={r.get(f)!r} 重算={s.get(f)!r}" for f in diffs))
            if "free_gens" not in r and isinstance(fm, int) and fm > 0:
                n_nofree += 1
            if "free_gens" in r:
                flags = scoring.free_generation_flags(t, r.get("calls") or [], len(gens))
                billed = len(gens) - sum(flags)
                ms = int(t.get("max_steps") or scoring.DEFAULT_MAX_STEPS)
                if (r.get("free_gens") != sum(flags) or [bool(g.get("free")) for g in gens] != flags
                        or billed > ms or (r.get("stopped") == "max_steps" and billed != ms)):
                    n_free += 1
            if int(r.get("generations") or 0) != len(gens):
                n_gen += 1
            for fld in ("prompt_tokens", "completion_tokens"):
                vals = [g.get(fld) for g in gens if isinstance(g.get(fld), int)]
                if (sum(vals) if vals else None) != r.get(fld):
                    n_tok += 1
        if n_res:
            problems.append(f"{lab}：用当前 scoring.score 重判与行上记录不同 {n_res} 行：" + "；".join(first_bad))
        if n_free:
            problems.append(f"{lab}：免费生成重算（scoring.free_generation_flags）与行上不同或计费超 max_steps {n_free} 行")
        if n_nofree:
            problems.append(f"{lab}：meta.free_meta_gens={fm} 但 {n_nofree} 行没有 free_gens 字段（免费生成无法重算）")
        if n_meta_row:
            problems.append(f"{lab}：行上 target / kind / lang 与任务文件不同 {n_meta_row} 行")
        if n_gen or n_tok:
            problems.append(f"{lab}：generations ≠ len(gens) {n_gen} 行；token 合计 ≠ gens 合计 {n_tok} 处")
        no_seed = sum(1 for r in rows if r.get("sampling_seed_sent") is not True)
        if no_seed:
            problems.append(f"{lab}：sampling_seed_sent 不为真的行 {no_seed}（种子未确认进了请求，同种子配对的前提不成立）")
    # 跨臂一致
    for lab, keys in sorted(expect_meta.items()):
        if lab not in [a["label"] for a in arms[1:]]:
            problems.append(f"--expect-meta-diff 给了 {lab}，但它不是非参照臂")
        bad = sorted(set(keys) - set(META_DIFF_KEYS))
        if bad:
            problems.append(f"--expect-meta-diff {lab} 点名了不许豁免的键 {bad}（只许 {list(META_DIFF_KEYS)}）")
    for a in arms[1:]:
        declared = set(expect_meta.get(a["label"]) or []) & set(META_DIFF_KEYS)
        for k in sorted(declared):
            if a["meta"].get(k) == ref["meta"].get(k):
                problems.append(f"{a['label']} 声明了 --expect-meta-diff {k}，但它与 {ref['label']} 相同（声明过时）")
        for k in SAME_META:
            if k in declared:
                continue
            if a["meta"].get(k) != ref["meta"].get(k):
                what = k
                if k == "code_hashes":
                    fa = flat(ref["meta"].get(k) or {})
                    fb = flat(a["meta"].get(k) or {})
                    what += "（" + "，".join(sorted(x for x in set(fa) | set(fb) if fa.get(x) != fb.get(x))) + "）"
                problems.append(f"{a['label']} 与 {ref['label']} 的 meta.{what} 不同")
        seed_bad = sum(1 for key, r in a["by_key"].items()
                       if key in ref["by_key"] and r.get("seed") != ref["by_key"][key].get("seed"))
        if seed_bad:
            problems.append(f"{a['label']} 与 {ref['label']} 同一 (task_id, rep) 的逐 run 种子不同 {seed_bad} 行")
        td = text_diff(ref["meta"], a["meta"])
        if a["label"] not in expect_diff:
            problems.append(f"{a['label']} 没给 --expect-text-diff：每个非参照臂都必须给出相对 {ref['label']} 应当不同的 "
                            f"text_hashes 件（实际不同的是 {td}）")
        else:
            want = sorted(expect_diff[a["label"]])
            if td != want:
                problems.append(f"{a['label']} 相对 {ref['label']} 的 text_hashes 差异与预期不符：多出 "
                                f"{sorted(set(td) - set(want))}，缺少 {sorted(set(want) - set(td))}")
        if not td:
            notes.append(f"- {a['label']} 的 text_hashes 与 {ref['label']} 完全相同（这一臂是空对照）")
    for lab in expect_diff:
        if lab not in [a["label"] for a in arms[1:]]:
            problems.append(f"--expect-text-diff 给了 {lab}，但它不是非参照臂")
    return problems, notes


# ---------------- 统计 ----------------

def ok(rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [r for r in rows if not scoring.is_error_row(r)]


def first_gen_pt(r: Dict[str, Any]) -> Optional[int]:
    g = (r.get("gens") or [])
    v = g[0].get("prompt_tokens") if g else None
    return v if isinstance(v, int) else None


def rejected_first(r: Dict[str, Any]) -> bool:
    """被判分调用首发被预检打回（口径同 analyze_baseline single：args_ok_first 假且被判分调用 precheck_ok 不为真）。"""
    return (r.get("args_ok_first") is False and r.get("scored_call") is not None
            and (r.get("calls") or [])[r["scored_call"]].get("precheck_ok") is not True)


def headline(rows: List[Dict[str, Any]], reps: int, order: List[str]) -> "collections.OrderedDict[str, str]":
    rows = ok(rows)
    n = len(rows)
    h: "collections.OrderedDict[str, str]" = collections.OrderedDict()
    h["通过"] = f"{sum(1 for r in rows if r.get('pass'))}/{n}"
    h["首发即过"] = f"{sum(1 for r in rows if r.get('first_pass'))}/{n}"
    h["choice_ok"] = f"{sum(1 for r in rows if r.get('choice_ok'))}/{n}"
    rv = [r for r in rows if r.get("rival_chosen") is not None]
    h["选了对手工具（写了 forbid 的行）"] = f"{sum(1 for r in rv if r.get('rival_chosen'))}/{len(rv)}"
    af = [r for r in rows if r.get("args_ok_first") is not None]
    h["参数首发通过（选对且判参数的行）"] = f"{sum(1 for r in af if r.get('args_ok_first'))}/{len(af)}"
    rej = [r for r in rows if rejected_first(r)]
    h["首发被预检打回 → 重发恢复"] = f"{len(rej)} → {sum(1 for r in rej if r.get('args_ok_recovered'))}"
    gens = sum(int(r.get("generations") or 0) for r in rows)
    has_free = any("free_gens" in r for r in rows)
    fg = sum(int(r.get("free_gens") or 0) for r in rows)
    h["生成次数（其中免费）"] = f"{gens}（{fg}）" if has_free else f"{gens}（无 free_gens 字段）"
    h["免费生成 > 0 的行"] = str(sum(1 for r in rows if int(r.get("free_gens") or 0) > 0)) if has_free else "—"
    h["补全 token 合计（引擎 usage）"] = str(sum(int(r.get("completion_tokens") or 0) for r in rows))
    h["prompt token 合计（引擎 usage）"] = str(sum(int(r.get("prompt_tokens") or 0) for r in rows))
    pts = [v for v in (first_gen_pt(r) for r in rows) if v is not None]
    h["第一次生成 prompt_tokens 均值"] = f"{sum(pts) / len(pts):.1f}（{len(pts)} 行）" if pts else "—"
    by_rep = [sum(1 for r in rows if r.get("rep") == i and r.get("pass")) for i in range(reps)]
    h["各次重复通过数"] = " / ".join(str(x) for x in by_rep)
    per_task = collections.defaultdict(list)
    for r in rows:
        per_task[r["task_id"]].append(r)
    unst = sum(1 for xs in per_task.values() if len({AB.conclusion(x) for x in xs}) > 1)
    unst_p = sum(1 for xs in per_task.values() if len({bool(x.get("pass")) for x in xs}) > 1)
    h["重复间结论不稳定的任务（其中通过与否也变）"] = f"{unst}（{unst_p}）"
    for k, vals in (("zh / ja / en", AB.LANGS), ("tool / playbook / no_tool / meta", AB.KINDS)):
        fld = "lang" if k.startswith("zh") else "kind"
        h[k] = "、".join(f"{sum(1 for r in rows if r.get(fld) == v and r.get('pass'))}/"
                        f"{sum(1 for r in rows if r.get(fld) == v)}" for v in vals)
    h["stopped 分布"] = ", ".join(f"{k}:{v}" for k, v in sorted(collections.Counter(
        str(r.get("stopped")) for r in rows).items()))
    h["run_shell_command 调用（全程）"] = str(sum(1 for r in rows for c in (r.get("calls") or []) if c.get("name") == SHELL))
    for mt in ("get_tool_schema", "update_plan", "complete_step", "remember"):
        h[f"{mt} 调用（全程）"] = str(sum(1 for r in rows for c in (r.get("calls") or []) if c.get("name") == mt))
    h["第一次生成就是 update_plan 的行"] = str(sum(1 for r in rows if "update_plan" in
                                              [c.get("name") for c in (r.get("calls") or []) if int(c.get("gen") or 0) == 0]))
    h["运行墙钟合计（秒）"] = f"{sum(float(r.get('wall_s') or 0) for r in rows):.0f}"
    return h


def majority(rows: Sequence[Dict[str, Any]], reps: int) -> Dict[str, bool]:
    c: Dict[str, int] = collections.Counter()
    seen = set()
    for r in first_by_key(rows).values():
        seen.add(r["task_id"])
        c[r["task_id"]] += int(bool(r.get("pass")))
    return {t: 2 * c[t] > reps for t in seen}


def paired_flips(a_rows: Sequence[Dict[str, Any]], b_rows: Sequence[Dict[str, Any]],
                 field: str = "pass") -> Dict[str, Any]:
    """按 (task_id, rep) 配对：neg_to_pos = A 假 B 真；pos_to_neg = A 真 B 假；net = B − A；p = 精确符号检验。"""
    a = {k: bool(r.get(field)) for k, r in first_by_key(ok(a_rows)).items()}
    b = {k: bool(r.get(field)) for k, r in first_by_key(ok(b_rows)).items()}
    keys = sorted(set(a) & set(b), key=str)
    up = sum(1 for k in keys if not a[k] and b[k])
    down = sum(1 for k in keys if a[k] and not b[k])
    return {"n": len(keys), "neg_to_pos": up, "pos_to_neg": down, "net": up - down, "p": sign_test_p(up, down)}


def task_flips(a_rows, b_rows, reps: int) -> Dict[str, Any]:
    ma, mb = majority(ok(a_rows), reps), majority(ok(b_rows), reps)
    keys = sorted(set(ma) & set(mb))
    up = sum(1 for k in keys if not ma[k] and mb[k])
    down = sum(1 for k in keys if ma[k] and not mb[k])
    return {"n": len(keys), "neg_to_pos": up, "pos_to_neg": down, "net": up - down, "p": sign_test_p(up, down)}


def rep_discordance(rows: Sequence[Dict[str, Any]], reps: int) -> Dict[str, Any]:
    """臂内：任意两次重复之间（同一任务、同一文本、不同种子）通过与否不同的任务数。"""
    by = {k: bool(r.get("pass")) for k, r in first_by_key(ok(rows)).items()}
    tids = sorted({k[0] for k in by})
    pairs = []
    for i in range(reps):
        for j in range(i + 1, reps):
            ks = [t for t in tids if (t, i) in by and (t, j) in by]
            up = sum(1 for t in ks if not by[(t, i)] and by[(t, j)])
            down = sum(1 for t in ks if by[(t, i)] and not by[(t, j)])
            pairs.append((i, j, len(ks), up + down, up - down))
    return {"pairs": pairs, "mean": (sum(p[3] for p in pairs) / len(pairs)) if pairs else None}


def gen_calls(r: Dict[str, Any], g: int) -> List[Tuple[Any, str, bool]]:
    return [AB.call_key(c) for c in (r.get("calls") or []) if int(c.get("gen") or 0) == g]


def seq_identity(a_rows, b_rows) -> Dict[str, int]:
    a = first_by_key(ok(a_rows))
    b = first_by_key(ok(b_rows))
    keys = sorted(set(a) & set(b), key=str)
    out = {"n": len(keys), "gen0": 0, "gen0_empty": 0, "all_calls": 0, "conclusion": 0}
    for k in keys:
        ga, gb = gen_calls(a[k], 0), gen_calls(b[k], 0)
        if ga == gb:
            out["gen0"] += 1
            if not ga:
                out["gen0_empty"] += 1
        if [AB.call_key(c) for c in a[k].get("calls") or []] == [AB.call_key(c) for c in b[k].get("calls") or []]:
            out["all_calls"] += 1
        if AB.conclusion(a[k]) == AB.conclusion(b[k]):
            out["conclusion"] += 1
    return out


def by_target(rows, order_targets: List[str]) -> Dict[str, Tuple[int, int]]:
    out = {t: [0, 0] for t in order_targets}
    for r in ok(rows):
        out.setdefault(r["target"], [0, 0])
        out[r["target"]][1] += 1
        out[r["target"]][0] += int(bool(r.get("pass")))
    return {k: (v[0], v[1]) for k, v in out.items()}


def fail_sig(t: Dict[str, Any], r: Dict[str, Any]) -> str:
    k, name = AB.err_sig(t, r)
    return f"{k}·{name}"


def sig_counter(tasks, rows) -> "collections.Counter[str]":
    return collections.Counter(fail_sig(tasks[r["task_id"]], r) for r in ok(rows) if not r.get("pass"))


def fmt_counter(c: "collections.Counter[str]") -> str:
    return "，".join(f"{k}×{v}" for k, v in AB.ranked(c)) or "—"


def heredoc_calls(rows) -> int:
    return sum(1 for r in ok(rows) for c in (r.get("calls") or [])
               if c.get("name") == SHELL and "<<" in scoring.call_command(c))


def rel(path: str) -> str:
    return os.path.relpath(os.path.abspath(path), REPO_ROOT)


# ---------------- 主流程 ----------------

def parse_expect(vals: List[str]) -> Dict[str, List[str]]:
    out: Dict[str, List[str]] = {}
    for v in vals or []:
        if "=" not in v:
            raise SystemExit(f"--expect-text-diff 须为 标签=件,件：{v}")
        lab, items = v.split("=", 1)
        out[lab.strip()] = sorted(x.strip() for x in items.split(",") if x.strip())
    return out


def parse_expect_meta(vals: List[str], labels: List[str]) -> Dict[str, List[str]]:
    """--expect-meta-diff 臂=键,键（可重复，同一臂合并）。用法错误（格式、键不在 META_DIFF_KEYS、臂不存在、点参照臂）
    抛 ValueError，由 main 以用法错误拒绝运行。"""
    out: Dict[str, List[str]] = {}
    for v in vals or []:
        if "=" not in v:
            raise ValueError(f"--expect-meta-diff 须为 臂=键,键：{v}")
        lab, items = v.split("=", 1)
        lab = lab.strip()
        keys = [x.strip() for x in items.split(",") if x.strip()]
        if not keys:
            raise ValueError(f"--expect-meta-diff {lab} 没有给键")
        bad = sorted(set(keys) - set(META_DIFF_KEYS))
        if bad:
            raise ValueError(f"--expect-meta-diff {lab} 点名了不许豁免的键 {bad}（只许 {list(META_DIFF_KEYS)}）")
        if lab not in labels:
            raise ValueError(f"--expect-meta-diff 的臂 {lab!r} 不在 --arms 里")
        if lab == labels[0]:
            raise ValueError(f"--expect-meta-diff 不能点参照臂 {lab!r}")
        out[lab] = sorted(set(out.get(lab, [])) | set(keys))
    return out


def rerun_command(a: argparse.Namespace) -> str:
    parts = ["backend/.venv/bin/python", "benchmarks/context_economy/toolsel/analyze_arms.py", rel(a.root),
             "--arms", a.arms, "--out", rel(a.out)]
    if a.tasks:
        parts += ["--tasks", rel(a.tasks)]
    if a.model_label:
        parts += ["--model-label", a.model_label]
    for v in a.expect_text_diff or []:
        parts += ["--expect-text-diff", v]
    for v in getattr(a, "expect_meta_diff", None) or []:
        parts += ["--expect-meta-diff", v]
    if a.cross_session_ref is not None:
        parts += ["--cross-session-ref", str(a.cross_session_ref)]
    if a.cross_session_note:
        parts += ["--cross-session-note", a.cross_session_note]
    if a.prev_baseline:
        parts += ["--prev-baseline", rel(a.prev_baseline)]
    if a.allow_incomplete:
        parts.append("--allow-incomplete")
    return " ".join(shlex.quote(p) for p in parts)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("root", help="产物根目录（其下 arm-<标签>/）")
    ap.add_argument("--arms", required=True, help="臂标签，逗号分隔；第一个是参照臂")
    ap.add_argument("--out", required=True)
    ap.add_argument("--tasks", help="任务文件（缺省 = 第一臂 meta.tasks_file，按仓库根解析）")
    ap.add_argument("--model-label", default="")
    ap.add_argument("--expect-text-diff", action="append", default=[],
                    help="标签=件,件：该臂相对参照臂应当不同的 text_hashes 件（扁平键，如 tools.run_math.full）")
    ap.add_argument("--expect-meta-diff", action="append", default=[],
                    help="臂=键,键：该臂相对参照臂应当不同的 meta 键（只许 core、agent_cfg_fingerprint；结构臂用）")
    ap.add_argument("--cross-session-ref", type=int, help="跨会话翻转量（计划 §7.14，同模型 510 行里翻转的行数）")
    ap.add_argument("--cross-session-note", default="", help="跨会话尺子的出处说明")
    ap.add_argument("--prev-baseline", help="旧基线一遍的产物目录（只给汇总）")
    ap.add_argument("--allow-incomplete", action="store_true")
    a = ap.parse_args(argv)

    labels = [x.strip() for x in a.arms.split(",") if x.strip()]
    if len(labels) < 2 or len(set(labels)) != len(labels):
        ap.error("--arms 至少两个、不重复")
    try:
        expect_meta = parse_expect_meta(a.expect_meta_diff, labels)
    except ValueError as e:
        ap.error(str(e))
    arms = [load_arm(a.root, lab) for lab in labels]
    tasks_path = a.tasks or os.path.join(REPO_ROOT, str(arms[0]["meta"].get("tasks_file") or ""))
    if not os.path.isfile(tasks_path):
        print(f"任务文件不存在：{tasks_path}", file=sys.stderr)
        return 2
    try:
        task_list, _ = load_tasks(tasks_path)
    except (ValueError, json.JSONDecodeError) as e:
        print(f"任务文件按当前 scoring 校验不过，不出表：{rel(tasks_path)}：{str(e)[:300]}", file=sys.stderr)
        return 2
    tasks = {t["id"]: t for t in task_list}
    order = [t["id"] for t in task_list]
    tasks_sha = sha256_file(tasks_path) or ""
    expect = parse_expect(a.expect_text_diff)
    problems, notes = check_integrity(arms, tasks, order, tasks_sha, expect, cur_stub=current_stub_impl(),
                                      cur_free=scoring.FREE_META_GENS, expect_meta=expect_meta)
    prev = None
    if a.prev_baseline:
        prev, why = load_prev_baseline(a.prev_baseline)
        if prev is None:
            print(f"--prev-baseline 不可用，不出表：{why}", file=sys.stderr)
            return 2
    if problems and not a.allow_incomplete:
        print("完整性核对不过，不出表（--allow-incomplete 可强行出表，不能作结论）：", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        return 2
    L: List[str] = []
    w = L.append
    write_report(w, a, arms, tasks, order, tasks_path, tasks_sha, problems, notes, expect, prev, expect_meta)
    hits = AB.write_scrubbed(L, a.out)
    for ln, pat in hits:
        print(f"输出第 {ln} 行命中私有字样模式 {pat}，已隐去", file=sys.stderr)
    print(f"写出 {a.out}（{len(L)} 行）；完整性问题 {len(problems)} 项", file=sys.stderr)
    return 0


def write_meta_diff(w, arms: List[Dict[str, Any]], expect_meta: Dict[str, List[str]]) -> None:
    """--expect-meta-diff 声明过的 meta 差异：core 清单（排序后）与相对参照臂的增删；agent_cfg_fingerprint 只能如实说明。"""
    ref = arms[0]
    w("**已声明的 meta 差异（--expect-meta-diff）**")
    w("")
    for lab, keys in sorted(expect_meta.items()):
        w(f"- `{lab}`：声明 " + "、".join(f"`{k}`" for k in keys))
    if any("core" in keys for keys in expect_meta.values()):
        base_core = sorted(str(x) for x in (ref["meta"].get("core") or []))
        for x in arms:
            core = sorted(str(c) for c in (x["meta"].get("core") or []))
            add = sorted(set(core) - set(base_core))
            rm = sorted(set(base_core) - set(core))
            delta = "参照臂" if x is ref else ("增 " + ("、".join(f"`{c}`" for c in add) or "—") + "；删 "
                                             + ("、".join(f"`{c}`" for c in rm) or "—"))
            w(f"- `{x['label']}` core（{len(core)} 件，排序后）：" + "、".join(f"`{c}`" for c in core) + f"（{delta}）")
    for lab, keys in sorted(expect_meta.items()):
        if "agent_cfg_fingerprint" in keys:
            w(f"- `{lab}`：agent_cfg_fingerprint 不同（已声明）；除 core 外的配置差异本脚本无法从 meta 判断。")
    w("")


def load_prev_baseline(d: str) -> Tuple[Optional[Dict[str, Any]], str]:
    """旧基线一遍：目录、runs.jsonl（非空、每行可解析）、meta.json（非空对象，带 reps）都在才返回；否则 (None, 原因)。"""
    rp, mp = os.path.join(d, "runs.jsonl"), os.path.join(d, "meta.json")
    if not os.path.isdir(d):
        return None, f"目录不存在：{d}"
    if not os.path.isfile(rp) or not os.path.isfile(mp):
        return None, f"缺 runs.jsonl 或 meta.json：{d}"
    try:
        rows = AB.load_jsonl(rp)
        with open(mp, encoding="utf-8") as f:
            meta = json.load(f)
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        return None, f"解析失败：{e}"
    if not rows:
        return None, f"runs.jsonl 没有任何行：{rp}"
    if not isinstance(meta, dict) or not meta or not isinstance(meta.get("reps"), int) or meta["reps"] <= 0:
        return None, f"meta.json 为空或没有正整数 reps：{mp}"
    return {"dir": d, "rows": rows, "meta": meta}, ""


def write_report(w, a, arms, tasks, order, tasks_path, tasks_sha, problems, notes, expect, prev,
                 expect_meta: Optional[Dict[str, List[str]]] = None) -> None:
    ref = arms[0]
    labels = [x["label"] for x in arms]
    meta0 = ref["meta"]
    reps = int(meta0.get("reps") or 0)
    order_targets: List[str] = []
    for t in order:
        if tasks[t]["target"] not in order_targets:
            order_targets.append(tasks[t]["target"])
    title_model = a.model_label or str(meta0.get("model"))
    w(f"# 工具选择评测 · {title_model} 多臂对照（{'、'.join(labels)}）重算")
    w("")
    w("重跑（仓库根目录下；只读产物、不调模型、不联网；换 PYTHONHASHSEED 输出逐字节相同）：")
    w("")
    w("```sh")
    w(rerun_command(a))
    w("```")
    w("")
    if problems:
        w("> **警告：完整性核对不过（`--allow-incomplete` 强行出表），下面的数字不能作结论。**")
        for p in problems:
            w(f"> - {p}")
        w("")
    w(f"- 产物根：`{rel(a.root)}/`；臂：" + "，".join(f"`{x['label']}`（stamp {x['meta'].get('stamp')}）" for x in arms)
      + f"；参照臂 `{ref['label']}`。")
    w(f"- 任务文件 `{rel(tasks_path)}` sha256 `{tasks_sha[:16]}`，{len(order)} 条 × reps {reps}；模型 `{meta0.get('model')}`；"
      f"seed {meta0.get('seed')}（逐 run 种子 = seed×1000+rep）；temperature {(meta0.get('gen_kwargs') or {}).get('temperature')}。")
    w("- 判分：同目录 `scoring.py` 逐行重判；失败形态、错误签名用 `analyze_baseline.py` 的 `fail_shape` / `err_sig`（口径同 v3 基线 "
      "ANALYSIS.md §10 / §5）。驱动异常行不进任何分母。")
    w("")

    # ---- §0
    w("## 0. 完整性")
    w("")
    w("| 项 | " + " | ".join(labels) + " |")
    w("|---|" + "---|" * len(arms))
    rowsets = {x["label"]: x["rows"] for x in arms}

    def line(name, fn):
        w(f"| {name} | " + " | ".join(str(fn(x)) for x in arms) + " |")
    line("runs.jsonl 行数 / 应有", lambda x: f"{len(x['rows'])} / {len(order) * int(x['meta'].get('reps') or 0)}")
    line("唯一 (task_id, rep)", lambda x: len({(r.get('task_id'), r.get('rep')) for r in x["rows"]}))
    line("meta.status / error_rows", lambda x: f"{x['meta'].get('status')} / {x['meta'].get('error_rows')}")
    line("驱动异常行（按 error_kind）", lambda x: fmt_counter(collections.Counter(
        str(r.get("error_kind")) for r in x["rows"] if scoring.is_error_row(r))))
    line("turn_status", lambda x: ", ".join(f"{k}:{v}" for k, v in sorted(collections.Counter(
        str(r.get("turn_status")) for r in x["rows"]).items())))
    line("tasks_sha256 前 16 位", lambda x: f"`{str(x['meta'].get('tasks_sha256'))[:16]}`")
    line("stub_impl", lambda x: f"`{x['meta'].get('stub_impl')}`")
    line("free_meta_gens", lambda x: x["meta"].get("free_meta_gens"))
    line("code_hashes.aggregate 前 12 位", lambda x: f"`{str((x['meta'].get('code_hashes') or {}).get('aggregate'))[:12]}`")
    line("text_hashes.aggregate 前 12 位", lambda x: f"`{str((x['meta'].get('text_hashes') or {}).get('aggregate'))[:12]}`")
    line("prefix_sha256 前 12 位", lambda x: f"`{str(x['meta'].get('prefix_sha256'))[:12]}`")
    line("固定前缀 prefix_tokens（本地分词器）", lambda x: x["meta"].get("prefix_tokens"))
    line("agent_cfg_fingerprint", lambda x: f"`{x['meta'].get('agent_cfg_fingerprint')}`")
    w("")
    w(f"- 当前驱动 `STUB_IMPL` = `{current_stub_impl()}`，当前 `scoring.FREE_META_GENS` = {scoring.FREE_META_GENS}，"
      f"当前 `scoring.py` sha256 `{str(sha256_file(os.path.join(REPO_ROOT, SCORING_REL)))[:16]}`。")
    w(f"- 各臂必须相同的 meta 字段（{', '.join(SAME_META)}）逐项比对；逐 run 种子按 (task_id, rep) 比对；每行用当前 "
      f"`scoring.score` 重判 {len(AB.SCORE_FIELDS)} 个字段、用 `scoring.free_generation_flags` 重算免费生成、核对 "
      "generations = len(gens) 与 token 合计。")
    tsv = os.path.join(a.root, "arms.tsv")
    if os.path.isfile(tsv):
        with open(tsv, encoding="utf-8") as f:
            tl = [x.rstrip("\n").split("\t") for x in f if x.strip()]
        w("- `arms.tsv`（链脚本写的）：" + "；".join(
            f"`{c[0]}` 树 `{c[1] if len(c) > 1 else '?'}` 快照 `{(c[2] if len(c) > 2 else '?')[:16]}`" for c in tl)
          + "。第三列是该臂工作树里 `backend/tests/data/model_visible_text.snap` 的 sha256；meta 里没有对应字段，"
          "无法与 runs / meta 交叉核对，只照录。")
    else:
        w("- 产物根下没有 `arms.tsv`。")
    w("- 结论：" + ("**全部对上。**" if not problems else f"**{len(problems)} 项不符**（见顶部警告）。"))
    for n_ in notes:
        w(n_)
    w("")
    if expect_meta:
        write_meta_diff(w, arms, expect_meta)
    w("**text_hashes 差异（扁平键，不含 aggregate）**")
    w("")
    for i, x in enumerate(arms[1:], 1):
        for base_arm in ([ref] if i == 1 else [ref, arms[i - 1]]):
            td = text_diff(base_arm["meta"], x["meta"])
            tag = ""
            if base_arm is ref and x["label"] in expect:
                tag = "（与 --expect-text-diff 一致）" if td == expect[x["label"]] else "（**与预期不符**）"
            w(f"- {base_arm['label']} → {x['label']}：{len(td)} 件{tag}：" + "、".join(f"`{k}`" for k in td))
    w("")
    w("**输入产物里的私有字样（tailnet 主机名、100.x 地址，模式同 analyze_baseline.PRIVATE_PATTERNS 前两条；只报文件与行号）**")
    w("")
    scan_files = [os.path.join(a.root, f) for f in ("arms.tsv", "lease_options.json")]
    for x in arms:
        scan_files += [os.path.join(x["dir"], f) for f in ("runs.jsonl", "meta.json", "guardrail_events.jsonl",
                                                          "summary.md", "summary.csv")]
    found = []
    for fp in scan_files:
        hits = AB.scan_private(fp)
        if hits:
            found.append(f"`{rel(fp)}` 行 " + "、".join(str(h[0]) for h in hits[:20]))
    w("- " + ("；".join(found) if found else f"扫了 {sum(1 for f in scan_files if os.path.isfile(f))} 个文件，未见。"))
    w("")

    # ---- §1
    heads = {x["label"]: headline(x["rows"], reps, order) for x in arms}
    w("## 1. 头条表")
    w("")
    w("| 项 | " + " | ".join(labels) + " |")
    w("|---|" + "---|" * len(arms))
    for k in heads[labels[0]]:
        w(f"| {k} | " + " | ".join(heads[lab][k] for lab in labels) + " |")
    # 第一次生成 prompt_tokens 的配对差
    ref_pt = {(r["task_id"], r["rep"]): first_gen_pt(r) for r in ok(ref["rows"])}
    cells = []
    for x in arms:
        ds = [first_gen_pt(r) - ref_pt[(r["task_id"], r["rep"])] for r in ok(x["rows"])
              if first_gen_pt(r) is not None and ref_pt.get((r["task_id"], r["rep"])) is not None]
        cells.append(f"{sum(ds) / len(ds):+.1f}（{min(ds):+d}…{max(ds):+d}）" if ds else "—")
    w(f"| 第一次生成 prompt_tokens 相对 {ref['label']} 的配对差：均值（最小…最大） | " + " | ".join(cells) + " |")
    w("")
    w("「首发被预检打回」= 被判分调用首发 `precheck_ok` 不为真（args_ok_first 假）；「恢复」= 其中 args_ok_recovered 真。"
      "token 一律是引擎回报的 usage。第一次生成的输入 = 固定前缀 + 同一条用户消息，配对差就是文本改动实际省下的 prompt token。")
    w("")

    # ---- §2
    w("## 2. 配对对照与噪声尺子")
    w("")
    pairs = [(arms[i], arms[j]) for i in range(len(arms)) for j in range(i + 1, len(arms))]
    w("按 (task_id, rep) 配对（同一会话、同一种子、只差文本）。「负→正」= 前一臂未过、后一臂通过。p = 精确二项符号检验（双侧），"
      "只用不一致的对；它把每一行当独立，而同一任务的三次重复并不独立，所以 p 偏乐观。按任务：通过次数 × 2 > reps 算通过（reps=3 时即 ≥2 次）。")
    w("")
    w("| 对照 | 指标 | 配对数 | 负→正 | 正→负 | 净变化 | 符号检验 p |")
    w("|---|---|---|---|---|---|---|")
    for x, y in pairs:
        for fld in ("pass", "choice_ok"):
            f = paired_flips(x["rows"], y["rows"], fld)
            w(f"| {x['label']}→{y['label']} | 行·{fld} | {f['n']} | {f['neg_to_pos']} | {f['pos_to_neg']} | "
              f"{f['net']:+d} | {fmt_p(f['p'])} |")
        f = task_flips(x["rows"], y["rows"], reps)
        w(f"| {x['label']}→{y['label']} | 任务·多数通过 | {f['n']} | {f['neg_to_pos']} | {f['pos_to_neg']} | "
          f"{f['net']:+d} | {fmt_p(f['p'])} |")
    w("")
    w("**噪声尺子**")
    w("")
    w("(a) 臂内重复之间（同一文本、不同种子）：每对重复里通过与否不同的任务数（不一致 = 负→正 + 正→负；净 = 后一次 − 前一次）。"
      f"把一对重复的不一致数 × reps 折成与配对对照同样的 {len(order) * reps} 行口径。")
    w("")
    w("| 臂 | 各次重复通过数 | 极差 | 各对重复的不一致数（净） | 平均不一致 / 对 | 折合全量行 |")
    w("|---|---|---|---|---|---|")
    for x in arms:
        rd = rep_discordance(x["rows"], reps)
        bys = [sum(1 for r in ok(x["rows"]) if r.get("rep") == i and r.get("pass")) for i in range(reps)]
        w(f"| {x['label']} | {' / '.join(map(str, bys))} | {max(bys) - min(bys) if bys else '-'} | "
          + "，".join(f"r{i}–r{j}: {d}（{nt:+d}）" for i, j, _, d, nt in rd["pairs"]) + " | "
          + (f"{rd['mean']:.1f} | {rd['mean'] * reps:.1f}" if rd["mean"] is not None else "- | -") + " |")
    w("")
    if a.cross_session_ref is not None:
        w(f"(b) 跨会话翻转量（外部引用，不由本脚本计算）：{len(order) * reps} 行里约 {a.cross_session_ref} 行通过与否翻转"
          + (f"——{a.cross_session_note}" if a.cross_session_note else "") + "。")
    else:
        w("(b) 跨会话翻转量：未给（`--cross-session-ref`）。")
    w("")
    w("(c) 同一会话、同一种子、文本不同的两臂逐行可复现到什么程度（参考：文本一变，同种子也不保证同输出）：")
    w("")
    w("| 对照 | 配对数 | 第一次生成的调用序列逐条一致（其中两边都无调用） | 全程调用序列逐条一致 | 结论（pass, choice_ok, first_call）一致 |")
    w("|---|---|---|---|---|")
    for x, y in pairs:
        s = seq_identity(x["rows"], y["rows"])
        w(f"| {x['label']}→{y['label']} | {s['n']} | {AB.pct(s['gen0'], s['n'])}（{s['gen0_empty']}） | "
          f"{AB.pct(s['all_calls'], s['n'])} | {AB.pct(s['conclusion'], s['n'])} |")
    w("")
    w("调用指纹 = (工具名, 参数 JSON 键排序, 是否解析失败)，同 analyze_baseline 的 `call_key`。")
    w("")

    # ---- §3
    tg = {x["label"]: by_target(x["rows"], order_targets) for x in arms}
    w("## 3. 按 target 的通过数")
    w("")
    sizes = collections.Counter(tg[labels[0]][t][1] for t in order_targets)
    w(f"target {len(order_targets)} 个；每个 target 的行数分布（行数:target 数）："
      + "，".join(f"{k}:{v}" for k, v in sorted(sizes.items())) + "。只展开任一对臂之间变化 ≥2 行的 target；"
      "单个 target 只有几行，**1–2 行的变化不构成结论**（臂内重复之间的差异就是这个量级，见 §2 (a)）。")
    w("")
    changed = []
    for t in order_targets:
        vals = [tg[lab][t][0] for lab in labels]
        if max(vals) - min(vals) >= 2:
            changed.append(t)
    w(f"变化 ≥2 行的 target {len(changed)} 个（全表在 §3.2）。")
    w("")
    w("### 3.1 变化 ≥2 行的 target")
    w("")
    w("| target | 行数 | " + " | ".join(labels) + " | 逐任务通过次数（" + " / ".join(labels)
      + "） | 各臂未通过行的错法（错误签名×行数） |")
    w("|---|---|" + "---|" * len(labels) + "---|---|")
    for t in changed:
        sigs = []
        for x in arms:
            rs = [r for r in ok(x["rows"]) if r["target"] == t]
            sigs.append(f"{x['label']}：{fmt_counter(sig_counter(tasks, rs))}")
        per_task = "，".join(
            f"`{tid}` " + "/".join(str(sum(1 for i in range(reps) if (x["by_key"].get((tid, i)) or {}).get("pass")))
                                   for x in arms)
            for tid in order if tasks[tid]["target"] == t)
        w(f"| `{t}` | {tg[labels[0]][t][1]} | " + " | ".join(str(tg[lab][t][0]) for lab in labels) + " | "
          + per_task + " | " + "；".join(sigs) + " |")
    w("")
    w("### 3.2 全部 target")
    w("")
    w("| target | 行数 | " + " | ".join(labels) + " |")
    w("|---|---|" + "---|" * len(labels))
    for t in order_targets:
        w(f"| `{t}` | {tg[labels[0]][t][1]} | " + " | ".join(str(tg[lab][t][0]) for lab in labels) + " |")
    w("")

    # ---- §4
    w("## 4. 改写定稿 §3 要盯的 target")
    w("")
    w("错法 = `analyze_baseline.err_sig`：(错误类型, 被判分调用或首条实质调用的工具名)。")
    w("")
    for name, tlist, with_no_tool, why in WATCH_GROUPS:
        w(f"### {name}")
        w("")
        w(f"预期：{why}。")
        w("")
        w("| target | 行数 | " + " | ".join(labels) + " | 未通过行的错法 |")
        w("|---|---|" + "---|" * len(labels) + "---|")
        groups = [(f"`{t}`", lambda r, t=t: r["target"] == t) for t in tlist if t in tg[labels[0]]]
        if with_no_tool:
            groups.append(("kind=no_tool 整体", lambda r: r["kind"] == "no_tool"))
        for lab_, pred in groups:
            cells, sigs = [], []
            for x in arms:
                rs = [r for r in ok(x["rows"]) if pred(r)]
                cells.append(f"{sum(1 for r in rs if r.get('pass'))}")
                sigs.append(f"{x['label']}：{fmt_counter(sig_counter(tasks, rs))}")
            n_ = sum(1 for r in ok(ref["rows"]) if pred(r))
            w(f"| {lab_} | {n_} | " + " | ".join(cells) + " | " + "；".join(sigs) + " |")
        missing_t = [t for t in tlist if t not in tg[labels[0]]]
        if missing_t:
            w(f"| （任务集里没有：{', '.join(missing_t)}） | | " + " | " * len(labels) + " |")
        w("")
        if name.startswith("A."):
            w("全部行里失败形态为「该用专用工具却走 shell」的行数（`fail_shape`）：" + "，".join(
                f"{x['label']} {sum(1 for r in ok(x['rows']) if not r.get('pass') and AB.fail_shape(tasks[r['task_id']], r)[0] == SHAPE_SHELL)}"
                for x in arms) + "；其中落在本组 target 的：" + "，".join(
                f"{x['label']} {sum(1 for r in ok(x['rows']) if r['target'] in tlist and not r.get('pass') and AB.fail_shape(tasks[r['task_id']], r)[0] == SHAPE_SHELL)}"
                for x in arms) + "。")
            w("")
        if name.startswith("B."):
            w("「多存」：target 不是 memory_write 的行里出现 memory_write 调用的行数（全程）：" + "，".join(
                f"{x['label']} {sum(1 for r in ok(x['rows']) if r['target'] != 'memory_write' and any(c.get('name') == 'memory_write' for c in r.get('calls') or []))}"
                for x in arms) + "；remember 调用合计（全程，全部行）：" + "，".join(
                f"{x['label']} {sum(1 for r in ok(x['rows']) for c in r.get('calls') or [] if c.get('name') == 'remember')}"
                for x in arms) + "。")
            w("")
        if name.startswith("D."):
            w("「没调用目标工具、直接回复（含反问用户）」形态的行数（tool / playbook / meta 任务，反问变多的粗指标）：" + "，".join(
                f"{x['label']} {sum(1 for r in ok(x['rows']) if r['kind'] != 'no_tool' and not r.get('pass') and AB.fail_shape(tasks[r['task_id']], r)[0] == SHAPE_REPLY)}"
                for x in arms) + "。")
            w("")
        if name.startswith("E."):
            w("命令里含 heredoc（`<<`）的 run_shell_command 调用（全程，全部行）：" + "，".join(
                f"{x['label']} {heredoc_calls(x['rows'])}" for x in arms) + "；其中本组 target：" + "，".join(
                f"{x['label']} {heredoc_calls([r for r in x['rows'] if r['target'] in tlist])}" for x in arms) + "。")
            w("")

    # ---- §5
    w("## 5. 计划 §7.14 的 12 条两模型同错任务")
    w("")
    w(f"每格 = 通过次数/{reps}；错法 = 未通过行的（失败形态 · 首个实质调用），`fail_shape` 口径。")
    w("")
    w("| 任务 | " + " | ".join(labels) + " | 错法 |")
    w("|---|" + "---|" * len(labels) + "---|")
    tot = {lab: 0 for lab in labels}
    for tid in SAME_FAIL_V3:
        if tid not in tasks:
            w(f"| `{tid}` | " + " | ".join("（任务集里没有）" for _ in labels) + " | |")
            continue
        cells, sigs = [], []
        for x in arms:
            rs = [x["by_key"].get((tid, i)) for i in range(reps)]
            rs = [r for r in rs if r is not None and not scoring.is_error_row(r)]
            k = sum(1 for r in rs if r.get("pass"))
            tot[x["label"]] += k
            cells.append(str(k))
            c = collections.Counter()
            for r in rs:
                if not r.get("pass"):
                    sh, idx = AB.fail_shape(tasks[tid], r)
                    c[f"{sh} · {AB.shape_call_label(r, idx)}"] += 1
            sigs.append(f"{x['label']}：{fmt_counter(c)}")
        w(f"| `{tid}` | " + " | ".join(cells) + " | " + "；".join(sigs) + " |")
    w(f"| 合计 | " + " | ".join(f"{tot[lab]}/{len([t for t in SAME_FAIL_V3 if t in tasks]) * reps}" for lab in labels)
      + " | |")
    w("")

    # ---- §6
    w("## 6. 失败形态")
    w("")
    shapes = {}
    for x in arms:
        c = collections.Counter()
        for r in ok(x["rows"]):
            if not r.get("pass"):
                c[AB.fail_shape(tasks[r["task_id"]], r)[0]] += 1
        shapes[x["label"]] = c
    w("规则序与 v3 基线 ANALYSIS.md §10 相同（`analyze_baseline.fail_shape`，取第一条命中）。")
    w("")
    w("| 失败形态 | " + " | ".join(labels) + " |")
    w("|---|" + "---|" * len(labels))
    for sh in AB.SHAPES:
        if any(shapes[lab][sh] for lab in labels):
            w(f"| {sh} | " + " | ".join(str(shapes[lab][sh]) for lab in labels) + " |")
    w("| 合计 | " + " | ".join(str(sum(shapes[lab].values())) for lab in labels) + " |")
    w("")
    for x in arms[1:]:
        for direction in ("new", "fixed"):
            items = []
            for tid in order:
                rr = [ref["by_key"].get((tid, i)) for i in range(reps)]
                xr = [x["by_key"].get((tid, i)) for i in range(reps)]
                if any(r is None or scoring.is_error_row(r) for r in rr + xr):
                    continue
                kr = sum(1 for r in rr if r.get("pass"))
                kx = sum(1 for r in xr if r.get("pass"))
                if direction == "new" and kr == reps and 2 * kx < reps:
                    items.append((tid, kr, kx, xr))
                if direction == "fixed" and 2 * kr < reps and kx == reps:
                    items.append((tid, kr, kx, rr))
            if direction == "new":
                w(f"### 6.{x['label']}·a 相对 {ref['label']} 新出现的失败（{ref['label']} {reps}/{reps} 过、"
                  f"{x['label']} 过半数以下）：{len(items)} 条")
                w("")
                w("**单条任务的变化不构成结论**：一条任务只有 reps 行，要对照 §2 的噪声尺子（臂内重复差异、跨会话翻转量）读。")
                w("")
                w("每条列该臂未通过的各次：reason、失败形态、调用序列（#序号 g生成 名字 参数前 60 字；不贴回执）、无调用时回复开头。")
            else:
                w(f"### 6.{x['label']}·b 反方向（{ref['label']} 过半数以下、{x['label']} {reps}/{reps} 过）：{len(items)} 条")
                w("")
                w(f"列的是 {ref['label']} 未通过的各次。")
            w("")
            for tid, kr, kx, rs in items:
                t = tasks[tid]
                w(f"- `{tid}`（{t['kind']}·{t['lang']}）{ref['label']} {kr}/{reps} → {x['label']} {kx}/{reps}｜判据："
                  f"{AB.short(AB.criteria(t), 140)}")
                other = ref if direction == "new" else x
                r0 = next((r for r in (other["by_key"].get((tid, i)) for i in range(reps)) if r and r.get("pass")), None)
                if r0 is not None:
                    w(f"  - 对照：{other['label']} r{r0['rep']}（通过，生成 {r0.get('generations')} 次、免费 "
                      f"{r0.get('free_gens', '—')}）：{AB.short(AB.run_trace(r0, None, 40, 0), 400)}")
                for r in rs:
                    if r.get("pass"):
                        continue
                    sh, _ = AB.fail_shape(t, r)
                    txt = str(r.get("final_text") or "")
                    w(f"  - r{r['rep']} `{AB.short(r.get('reason'), 60)}`｜{sh}｜生成 {r.get('generations')} 次、免费 "
                      f"{r.get('free_gens', '—')}、stopped={r.get('stopped')}｜{AB.run_trace(r, None, 60, 0)}"
                      + (f"｜回复：{AB.short(AB.one_line(txt), 80)}" if not (r.get('calls') or []) and txt.strip() else ""))
            w("")

    # ---- §7
    w("## 7. 第七轮规则用上了多少；参照臂相对旧基线（汇总，不逐行比）")
    w("")
    w("| 项 | " + " | ".join(labels) + " |")
    w("|---|" + "---|" * len(labels))

    def rule7(x):
        rs = ok(x["rows"])
        fr = [r for r in rs if int(r.get("free_gens") or 0) > 0]
        ext = [r for r in rs if int(r.get("generations") or 0) > int(tasks[r["task_id"]].get("max_steps")
                                                                     or scoring.DEFAULT_MAX_STEPS)]
        return fr, ext
    line_r = lambda nm, fn: w(f"| {nm} | " + " | ".join(fn(x) for x in arms) + " |")  # noqa: E731
    line_r("免费生成 > 0 的行（其中通过）", lambda x: f"{len(rule7(x)[0])}（{sum(1 for r in rule7(x)[0] if r.get('pass'))}）")
    line_r("生成次数超过 max_steps 的行（只因免费生成才可能；其中通过）",
           lambda x: f"{len(rule7(x)[1])}（{sum(1 for r in rule7(x)[1] if r.get('pass'))}）")
    rc_tasks = [tid for tid in order if tasks[tid].get("receipts")]
    for tid in rc_tasks:
        keys = sorted(tasks[tid]["receipts"])

        def rc_cell(x, tid=tid, keys=keys):
            rs = [x["by_key"].get((tid, i)) for i in range(reps)]
            rs = [r for r in rs if r is not None and not scoring.is_error_row(r)]
            called = [r for r in rs if any(c.get("name") in keys for c in r.get("calls") or [])]
            rejected = sum(1 for r in called if all(c.get("precheck_ok") is False for c in r.get("calls") or []
                                                    if c.get("name") in keys))
            used = sum(1 for r in rs if any(c.get("name") in keys and isinstance(c.get("receipt_head"), str)
                                            and c["receipt_head"][:40] == tasks[tid]["receipts"][c["name"]][:40]
                                            for c in r.get("calls") or []))
            return (f"过 {sum(1 for r in rs if r.get('pass'))}/{len(rs)}；调了该工具 {len(called)} 行（全被预检打回 "
                    f"{rejected} 行）；拿到固定回执 {used} 行")
        line_r(f"固定回执任务 `{tid}`（{', '.join(keys)}）", rc_cell)
    w("")
    if prev is not None:
        prev_rows, pm = prev["rows"], prev["meta"]
        preps = int(pm.get("reps") or 0)
        ph = headline(prev_rows, preps, [])
        w(f"**{ref['label']} 相对旧基线 `{rel(a.prev_baseline)}`**（任务集 `{str(pm.get('tasks_sha256'))[:16]}`、桩 "
          f"`{pm.get('stub_impl')}`、free_meta_gens {pm.get('free_meta_gens', '无（第七轮前）')}、stamp {pm.get('stamp')}；"
          "旧行只读行上记录的判分字段，不重判；不同 VM 会话，逐行不可比，只并列汇总）：")
        w("")
        w(f"| 项 | 旧基线 | {ref['label']} |")
        w("|---|---|---|")
        for k in ("通过", "choice_ok", "选了对手工具（写了 forbid 的行）", "参数首发通过（选对且判参数的行）",
                  "首发被预检打回 → 重发恢复", "生成次数（其中免费）", "补全 token 合计（引擎 usage）",
                  "第一次生成 prompt_tokens 均值", "各次重复通过数", "重复间结论不稳定的任务（其中通过与否也变）",
                  "zh / ja / en", "tool / playbook / no_tool / meta"):
            w(f"| {k} | {ph[k]} | {heads[ref['label']][k]} |")
        w("")
        ptp = os.path.join(REPO_ROOT, str(pm.get("tasks_file") or ""))
        if os.path.isfile(ptp):
            plist, lenient = load_tasks(ptp, lenient=True)
            ptasks = {t["id"]: t for t in plist}
            if lenient:
                w(f"（旧基线的任务文件 `{rel(ptp)}` 按当前 scoring 校验不过，已退回宽松读取，只用于下面的任务差异对照。）")
                w("")
            changed_t = [tid for tid in order if tid in ptasks and
                         {k: v for k, v in ptasks[tid].items() if k != "why"} != {k: v for k, v in tasks[tid].items() if k != "why"}]
            only = sorted(set(order) ^ set(ptasks))
            pbk = first_by_key(prev_rows)
            w(f"两份任务文件里内容不同的任务 {len(changed_t)} 条（不比 why）" + (f"，只在一边的 {only}" if only else "")
              + "；它们在旧基线与参照臂的通过数：")
            w("")
            for tid in changed_t:
                kp = sum(1 for i in range(preps) if pbk.get((tid, i), {}).get("pass"))
                kr = sum(1 for i in range(reps) if ref["by_key"].get((tid, i), {}).get("pass"))
                w(f"- `{tid}`：旧 {kp}/{preps} → {ref['label']} {kr}/{reps}")
            w("")
        else:
            w(f"（旧基线的任务文件 `{pm.get('tasks_file')}` 不在仓库里，不比任务差异。）")
            w("")


if __name__ == "__main__":
    sys.exit(main())
