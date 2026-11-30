"""benchmarks/context_economy/toolsel/analyze_arms.py：多臂对照分析脚本（纯标准库、只读产物）。

合成小产物（4 条任务 × 3 次重复 × 三臂）放在临时目录，覆盖：配对翻转计数、精确符号检验 p 值、完整性核对在
缺行 / 重复行 / 哈希不同时报错（并让 main 以退出码 2 拒绝出表），以及输出不随 PYTHONHASHSEED 变。
"""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import math
import os
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
TOOLSEL = REPO / "benchmarks" / "context_economy" / "toolsel"
SCRIPT = TOOLSEL / "analyze_arms.py"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


AA = _load("toolsel_analyze_arms_under_test", SCRIPT)
S = AA.scoring

TASKS = [
    {"id": "list_dir.zh.1", "lang": "zh", "target": "list_dir", "kind": "tool", "request": "桌面上有什么？",
     "expect": {"tools": ["list_dir"]}},
    {"id": "find_files.ja.1", "lang": "ja", "target": "find_files", "kind": "tool", "request": "請求書を探して",
     "expect": {"tools": ["find_files"], "forbid": ["run_shell_command"]}},
    {"id": "copy_file.en.1", "lang": "en", "target": "copy_file", "kind": "tool", "request": "Copy a.txt to b.txt",
     "expect": {"tools": ["copy_file"]}},
    {"id": "prompt:plain.en.1", "lang": "en", "target": "prompt:plain", "kind": "no_tool", "request": "Hi there"},
]
REPS = 3
WRONG = {"list_dir.zh.1": "find_files", "find_files.ja.1": "run_shell_command", "copy_file.en.1": "move_file"}


def _row(task, rep, passed):
    if task["kind"] == "no_tool":
        calls = [] if passed else [{"gen": 0, "name": "list_dir", "arguments": {"path": "~"}, "parse_error": None,
                                    "precheck_ok": True}]
        final = "Hello!" if passed else ""
    else:
        name = task["expect"]["tools"][0] if passed else WRONG[task["id"]]
        args = {"command": "mkdir x"} if name == "run_shell_command" else {}
        calls = [{"gen": 0, "name": name, "arguments": args, "parse_error": None, "precheck_ok": True}]
        final = ""
    gens = [{"i": 0, "prompt_tokens": 100 + rep, "completion_tokens": 7, "free": False}]
    s = S.score(S.normalize_task(task), calls, final, len(gens))
    assert s["pass"] is passed, (task["id"], s)
    return {"task_id": task["id"], "target": task["target"], "kind": task["kind"], "lang": task["lang"], "rep": rep,
            "seed": rep, "sampling_seed_sent": True, **s, "calls": calls, "final_text": final, "gens": gens,
            "free_gens": 0, "prompt_tokens": 100 + rep, "completion_tokens": 7, "stopped": "decided",
            "turn_status": "cancelled", "wall_s": 1.0}


#: 每臂未通过的 (task_id, rep)
FAILS = {
    "base": {("list_dir.zh.1", 0), ("list_dir.zh.1", 1)},
    "m1": {("find_files.ja.1", 0), ("copy_file.en.1", 0), ("copy_file.en.1", 1), ("copy_file.en.1", 2)},
    "r1": {("list_dir.zh.1", 0), ("prompt:plain.en.1", 2)},
}
#: 各臂相对 base 不同的 text_hashes 件（扁平键）：m1 3 件、r1 4 件（≥3 件，PYTHONHASHSEED 那条要靠它排序）
DIFF = {"base": [], "m1": ["skills.deck", "system_prompt", "tools.list_dir.full"],
        "r1": ["skills.deck", "system_prompt", "tools.list_dir.full", "tools.run_shell_command.full"]}


def _text_hashes(label):
    ch = lambda k: ("x-" + label) if k in DIFF[label] else "h0"  # noqa: E731
    return {"aggregate": "agg-" + label, "system_prompt": ch("system_prompt"), "skills": {"deck": ch("skills.deck")},
            "tools": {"list_dir": {"full": ch("tools.list_dir.full"), "catalog": "c"},
                      "run_shell_command": {"full": ch("tools.run_shell_command.full"), "catalog": "c"},
                      "run_math": {"full": "h0", "catalog": "c"}}}


def _meta(label, tasks_sha):
    sc = hashlib.sha256((TOOLSEL / "scoring.py").read_bytes()).hexdigest()
    return {"status": "complete", "status_reason": None, "expected_rows": len(TASKS) * REPS,
            "rows_written": len(TASKS) * REPS, "error_rows": 0, "model": "fake-model", "revision": "r",
            "dialect": "gemma4", "backend": "remote", "reps": REPS, "seed": 0, "stamp": f"stamp-{label}",
            "tasks_file": "t.jsonl", "tasks_sha256": tasks_sha, "task_ids": [t["id"] for t in TASKS],
            "stub_impl": AA.current_stub_impl(), "free_meta_gens": S.FREE_META_GENS,
            "code_hashes": {"files": {AA.SCORING_REL: sc}, "aggregate": "codeagg"},
            "text_hashes": _text_hashes(label),
            "prefix_sha256": "p-" + label, "prefix_tokens": 1000, "agent_cfg_fingerprint": "cfg",
            "gen_kwargs": {"temperature": 0.2}}


@pytest.fixture()
def art(tmp_path):
    tf = tmp_path / "t.jsonl"
    tf.write_text("".join(json.dumps(t, ensure_ascii=False) + "\n" for t in TASKS), encoding="utf-8")
    sha = hashlib.sha256(tf.read_bytes()).hexdigest()
    root = tmp_path / "root"
    for lab in ("base", "m1", "r1"):
        d = root / f"arm-{lab}"
        d.mkdir(parents=True)
        rows = [_row(t, i, (t["id"], i) not in FAILS[lab]) for t in TASKS for i in range(REPS)]
        (d / "runs.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                      encoding="utf-8")
        (d / "meta.json").write_text(json.dumps(_meta(lab, sha), ensure_ascii=False), encoding="utf-8")
    return {"root": root, "tasks": tf, "sha": sha, "tmp": tmp_path}


def _args(art, out, *extra):
    return [str(art["root"]), "--arms", "base,m1,r1", "--tasks", str(art["tasks"]), "--out", str(out),
            "--expect-text-diff", "m1=" + ",".join(DIFF["m1"]), "--expect-text-diff", "r1=" + ",".join(DIFF["r1"]),
            *extra]


def _integrity(art, **kw):
    arms = [AA.load_arm(str(art["root"]), lab) for lab in ("base", "m1", "r1")]
    tl, _ = AA.load_tasks(str(art["tasks"]))
    exp = kw.pop("expect", {"m1": DIFF["m1"], "r1": DIFF["r1"]})
    return AA.check_integrity(arms, {t["id"]: t for t in tl}, [t["id"] for t in tl], art["sha"], exp,
                              cur_stub=AA.current_stub_impl(), cur_free=S.FREE_META_GENS,
                              expect_meta=kw.pop("expect_meta", None))


def _rewrite_rows(art, lab, fn):
    p = art["root"] / f"arm-{lab}" / "runs.jsonl"
    rows = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]
    rows = fn(rows)
    p.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def _rewrite_meta(art, lab, fn):
    p = art["root"] / f"arm-{lab}" / "meta.json"
    m = json.loads(p.read_text(encoding="utf-8"))
    fn(m)
    p.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")


# ---------------- 符号检验与配对翻转 ----------------

def _brute_p(a, b):
    n, k = a + b, min(a, b)
    if n == 0:
        return 1.0
    return float(min(Fraction(1), 2 * sum(Fraction(math.comb(n, i)) for i in range(k + 1)) / 2 ** n))


def test_sign_test_p_exact_values():
    assert AA.sign_test_p(0, 0) == 1.0
    assert AA.sign_test_p(0, 5) == pytest.approx(0.0625)          # 2 / 32
    assert AA.sign_test_p(9, 1) == pytest.approx(22 / 1024)       # 2 · (1 + 10) / 1024
    assert AA.sign_test_p(2, 5) == pytest.approx(58 / 128)        # 2 · (1 + 7 + 21) / 128
    assert AA.sign_test_p(5, 5) == 1.0 and AA.sign_test_p(3, 4) == 1.0
    assert AA.sign_test_p(1, 9) == AA.sign_test_p(9, 1)
    for a in range(0, 12):
        for b in range(0, 12):
            assert AA.sign_test_p(a, b) == pytest.approx(_brute_p(a, b)), (a, b)


def test_paired_flips_counts_and_task_majority(art):
    arms = {lab: AA.load_arm(str(art["root"]), lab) for lab in ("base", "m1", "r1")}
    f = AA.paired_flips(arms["base"]["rows"], arms["m1"]["rows"])
    # base 未过 (list_dir,0/1) 而 m1 过 → 负→正 2；base 过而 m1 未过：find_files r0 + copy_file r0–r2 → 正→负 4
    assert (f["n"], f["neg_to_pos"], f["pos_to_neg"], f["net"]) == (12, 2, 4, -2)
    assert f["p"] == pytest.approx(2 * (1 + 6 + 15) / 64)
    g = AA.paired_flips(arms["base"]["rows"], arms["r1"]["rows"])
    assert (g["neg_to_pos"], g["pos_to_neg"], g["net"]) == (1, 1, 0) and g["p"] == 1.0
    # 按任务（3 次里 ≥2 次通过算通过）：base list_dir 1/3 → m1 3/3（负→正），copy_file 3/3 → 0/3（正→负）
    t = AA.task_flips(arms["base"]["rows"], arms["m1"]["rows"], REPS)
    assert (t["n"], t["neg_to_pos"], t["pos_to_neg"], t["net"]) == (4, 1, 1, 0)
    # 臂内重复之间：base 的 r0/r1 都只在 list_dir 未过 → r0–r1 无不一致，r0–r2、r1–r2 各 1
    rd = AA.rep_discordance(arms["base"]["rows"], REPS)
    assert [(i, j, d) for i, j, _, d, _ in rd["pairs"]] == [(0, 1, 0), (0, 2, 1), (1, 2, 1)]


def test_clean_artifacts_pass_and_output_is_hash_seed_independent(art):
    problems, _ = _integrity(art)
    assert problems == []
    outs = []
    out = art["tmp"] / "o.md"          # 同一路径（重跑命令里写着它），两次之间读走字节
    for seed in ("0", "7"):
        env = dict(os.environ, PYTHONHASHSEED=seed)
        p = subprocess.run([sys.executable, str(SCRIPT), *_args(art, out)], capture_output=True, text=True,
                           timeout=120, cwd=str(REPO), env=env)
        assert p.returncode == 0, p.stderr[-2000:]
        outs.append(out.read_bytes())
    assert outs[0] == outs[1]
    text = outs[0].decode("utf-8")
    assert "全部对上" in text and "| base→m1 | 行·pass | 12 | 2 | 4 | -2 |" in text


# ---------------- 完整性核对 ----------------

def test_integrity_rejects_missing_row(art):
    _rewrite_rows(art, "m1", lambda rows: rows[:-1])
    problems, _ = _integrity(art)
    assert any(p.startswith("m1：") and "缺 (task_id, rep) 1 个" in p for p in problems), problems
    assert any(p.startswith("m1：") and "11 行" in p for p in problems), problems
    assert AA.main(_args(art, art["tmp"] / "x.md")) == 2 and not (art["tmp"] / "x.md").exists()


def test_integrity_rejects_duplicate_row(art):
    _rewrite_rows(art, "r1", lambda rows: rows + [copy.deepcopy(rows[0])])
    problems, _ = _integrity(art)
    assert any(p.startswith("r1：") and "重复的 (task_id, rep) 1 个" in p for p in problems), problems
    assert AA.main(_args(art, art["tmp"] / "x.md")) == 2


@pytest.mark.parametrize("field,mutate,needle", [
    ("tasks_sha256", lambda m: m.__setitem__("tasks_sha256", "0" * 64), "tasks_sha256"),
    ("code_hashes", lambda m: m["code_hashes"].__setitem__("aggregate", "other"), "code_hashes"),
    ("stub_impl", lambda m: m.__setitem__("stub_impl", "toolsel-fixed-v7"), "stub_impl"),
    ("free_meta_gens", lambda m: m.__setitem__("free_meta_gens", 0), "free_meta_gens"),
])
def test_integrity_rejects_hash_or_rule_mismatch(art, field, mutate, needle):
    _rewrite_meta(art, "m1", mutate)
    problems, _ = _integrity(art)
    assert any(needle in p and "m1" in p for p in problems), (field, problems)
    assert AA.main(_args(art, art["tmp"] / "x.md")) == 2


def test_integrity_rejects_unexpected_text_diff_and_rescore_mismatch(art):
    problems, _ = _integrity(art, expect={"m1": ["system_prompt"]})
    assert any("text_hashes 差异与预期不符" in p for p in problems), problems

    def flip(rows):
        rows[0]["pass"] = not rows[0]["pass"]
        return rows
    _rewrite_rows(art, "base", flip)
    problems, _ = _integrity(art)
    assert any(p.startswith("base：") and "重判与行上记录不同 1 行" in p for p in problems), problems


def test_allow_incomplete_writes_warning(art):
    _rewrite_rows(art, "m1", lambda rows: rows[:-1])
    out = art["tmp"] / "warn.md"
    assert AA.main(_args(art, out, "--allow-incomplete")) == 0
    assert "完整性核对不过" in out.read_text(encoding="utf-8")


# ---------------- fail-closed 分支：main 退出码 2、不写输出、stderr 带原因 ----------------

def _rejects(art, capsys, needle, argv=None, *extra):
    out = art["tmp"] / "rej.md"
    rc = AA.main(argv if argv is not None else _args(art, out, *extra))
    err = capsys.readouterr().err
    assert rc == 2, err
    assert not out.exists(), "被拒时不应写输出文件"
    assert needle in err, err
    return err


def _all_arms_meta(art, fn):
    for lab in ("base", "m1", "r1"):
        _rewrite_meta(art, lab, fn)


def test_rejects_seed_not_sent(art, capsys):
    def f(rows):
        rows[3]["sampling_seed_sent"] = False
        return rows
    _rewrite_rows(art, "r1", f)
    _rejects(art, capsys, "sampling_seed_sent 不为真的行 1")


def test_rejects_missing_expect_text_diff(art, capsys):
    out = art["tmp"] / "rej.md"
    argv = [str(art["root"]), "--arms", "base,m1,r1", "--tasks", str(art["tasks"]), "--out", str(out),
            "--expect-text-diff", "m1=" + ",".join(DIFF["m1"])]
    _rejects(art, capsys, "r1 没给 --expect-text-diff", argv)


def test_rejects_unreadable_driver_stub(art, capsys, monkeypatch):
    monkeypatch.setattr(AA, "DRIVER_PATH", str(art["tmp"] / "no-such-driver.py"))
    assert AA.current_stub_impl() is None
    _rejects(art, capsys, "读不出当前驱动的 STUB_IMPL")


def test_rejects_rows_without_free_gens(art, capsys):
    def f(rows):
        for r in rows:
            r.pop("free_gens")
        return rows
    _rewrite_rows(art, "m1", f)
    _rejects(art, capsys, "行没有 free_gens 字段")


def test_rejects_invalid_main_tasks_file(art, capsys):
    bad = dict(TASKS[0], id="bad.zh.1", kind="not-a-kind")
    with open(art["tasks"], "a", encoding="utf-8") as f:
        f.write(json.dumps(bad, ensure_ascii=False) + "\n")
    _rejects(art, capsys, "任务文件按当前 scoring 校验不过")


@pytest.mark.parametrize("case", ["missing_dir", "empty_rows", "empty_meta"])
def test_rejects_unusable_prev_baseline(art, capsys, case):
    pb = art["tmp"] / "prev"
    if case != "missing_dir":
        pb.mkdir()
        src = art["root"] / "arm-base"
        (pb / "runs.jsonl").write_text("" if case == "empty_rows" else (src / "runs.jsonl").read_text("utf-8"),
                                       encoding="utf-8")
        (pb / "meta.json").write_text("{}" if case == "empty_meta" else (src / "meta.json").read_text("utf-8"),
                                      encoding="utf-8")
    needle = {"missing_dir": "目录不存在", "empty_rows": "没有任何行", "empty_meta": "meta.json 为空"}[case]
    _rejects(art, capsys, needle, None, "--prev-baseline", str(pb))


@pytest.mark.parametrize("field,value,needle", [
    ("tasks_sha256", "0" * 64, "≠ 任务文件"),
    ("stub_impl", "toolsel-fixed-v7", "≠ 当前驱动"),
    ("free_meta_gens", 2, "free_meta_gens=2"),
])
def test_rejects_arms_consistent_but_different_from_current(art, capsys, field, value, needle):
    """三臂之间一致（跨臂比对挑不出来），但与当前任务文件 / 驱动 / scoring 不同。"""
    _all_arms_meta(art, lambda m: m.__setitem__(field, value))
    problems, _ = _integrity(art)
    assert not any("的 meta." in p for p in problems), problems     # 跨臂一致
    _rejects(art, capsys, needle)


def test_prev_baseline_lenient_tasks_noted(art):
    """旧基线的任务文件按当前校验不过时退回宽松读取，并在输出里注明；主任务文件不受影响。"""
    pb = art["tmp"] / "prev"
    pb.mkdir()
    old_tasks = art["tmp"] / "old.jsonl"
    old = [dict(t) for t in TASKS]
    old[0]["expect"] = {"tools": ["list_dir"], "lookup": ["find_files"]}     # 拼错的键：当前校验拒载
    old_tasks.write_text("".join(json.dumps(t, ensure_ascii=False) + "\n" for t in old), encoding="utf-8")
    src = art["root"] / "arm-base"
    (pb / "runs.jsonl").write_text((src / "runs.jsonl").read_text("utf-8"), encoding="utf-8")
    m = json.loads((src / "meta.json").read_text("utf-8"))
    m["tasks_file"] = str(old_tasks)
    (pb / "meta.json").write_text(json.dumps(m), encoding="utf-8")
    out = art["tmp"] / "ok.md"
    assert AA.main(_args(art, out, "--prev-baseline", str(pb))) == 0
    text = out.read_text(encoding="utf-8")
    assert "已退回宽松读取" in text and "`list_dir.zh.1`" in text.split("退回宽松读取")[1]


def test_majority_requires_strict_majority_on_even_reps():
    """reps 为偶数时平局不算通过（2*c > reps）。reps=3 的夹具分不出 > 与 >=（变异 G14 因此存活），单独钉一条。"""
    rows = [{"task_id": "t", "rep": 0, "pass": True}, {"task_id": "t", "rep": 1, "pass": False},
            {"task_id": "u", "rep": 0, "pass": True}, {"task_id": "u", "rep": 1, "pass": True}]
    assert AA.majority(rows, 2) == {"t": False, "u": True}


# ---------------- 第八轮（驱动 toolsel-fixed-v9、任务集 v5、注册表 63 件）----------------

def test_round8_current_stub_is_v9_and_v8_arms_are_rejected(art, capsys):
    """当前驱动是 v9；三臂一致地停在 v8（第八轮之前的产物）时，完整性核对照样拒（跨臂比对挑不出来，靠「≠ 当前驱动」）。"""
    assert AA.current_stub_impl() == "toolsel-fixed-v9"
    _all_arms_meta(art, lambda m: m.__setitem__("stub_impl", "toolsel-fixed-v8"))
    problems, _ = _integrity(art)
    assert any("stub_impl toolsel-fixed-v8 ≠ 当前驱动 toolsel-fixed-v9" in p for p in problems), problems
    _rejects(art, capsys, "≠ 当前驱动")


def test_round8_registry_size_mismatch_across_arms_rejected(art):
    """n_tools 在 SAME_META 里：一臂 56（没有 rag_admin）、其余 63 → 拒。"""
    _all_arms_meta(art, lambda m: m.__setitem__("n_tools", 63))
    assert not [p for p in _integrity(art)[0] if "n_tools" in p]
    _rewrite_meta(art, "r1", lambda m: m.__setitem__("n_tools", 56))
    problems, _ = _integrity(art)
    assert any("r1 与 base 的 meta.n_tools 不同" in p for p in problems), problems


def test_round8_v5_tasks_load_strictly():
    """v5（lookups 含 rag_list_categories）按当前 scoring 校验能严格读入，不退回宽松读取。"""
    tl, lenient = AA.load_tasks(str(TOOLSEL / "tasks" / "v5.jsonl"))
    assert not lenient and len(tl) == 170
    assert sum(1 for t in tl if "rag_list_categories" in (t["expect"].get("lookups") or [])) == 16


# ---------------- --expect-meta-diff（结构臂：只差 agent.tool_routing.core）----------------

BASE_CORE = ["memory_write", "edit_file", "write_file", "find_files", "list_dir", "run_math", "rag_search"]


def _structural(art, fp_s1="cfg-s1", core_s1=None):
    """三臂都写上 core / agent_cfg_fingerprint；r1 当结构臂（core 少 memory_write、指纹不同）。"""
    for lab in ("base", "m1"):
        _rewrite_meta(art, lab, lambda m: m.update(core=list(BASE_CORE), agent_cfg_fingerprint="cfg"))
    core = [c for c in BASE_CORE if c != "memory_write"] if core_s1 is None else core_s1
    _rewrite_meta(art, "r1", lambda m: m.update(core=list(core), agent_cfg_fingerprint=fp_s1))


def _meta_args(art, out, *decl):
    extra = []
    for d in decl:
        extra += ["--expect-meta-diff", d]
    return _args(art, out, *extra)


def test_meta_diff_undeclared_structural_arm_rejected(art, capsys):
    _structural(art)
    problems, _ = _integrity(art)
    assert any("r1 与 base 的 meta.core 不同" in p for p in problems), problems
    assert any("r1 与 base 的 meta.agent_cfg_fingerprint 不同" in p for p in problems), problems
    _rejects(art, capsys, "meta.core 不同")


def test_meta_diff_declared_passes_and_report_lists_core_delta(art):
    _structural(art)
    problems, _ = _integrity(art, expect_meta={"r1": ["agent_cfg_fingerprint", "core"]})
    assert problems == [], problems
    outs = []
    out = art["tmp"] / "o.md"
    for seed in ("0", "7"):
        env = dict(os.environ, PYTHONHASHSEED=seed)
        p = subprocess.run([sys.executable, str(SCRIPT), *_meta_args(art, out, "r1=core,agent_cfg_fingerprint")],
                           capture_output=True, text=True, timeout=120, cwd=str(REPO), env=env)
        assert p.returncode == 0, p.stderr[-2000:]
        outs.append(out.read_bytes())
    assert outs[0] == outs[1]
    text = outs[0].decode("utf-8")
    assert "全部对上" in text and "**已声明的 meta 差异（--expect-meta-diff）**" in text
    assert "- `r1` core（6 件，排序后）：" in text and "（增 —；删 `memory_write`）" in text
    assert "- `base` core（7 件，排序后）：`edit_file`、`find_files`、`list_dir`、`memory_write`、`rag_search`、" \
           "`run_math`、`write_file`（参照臂）" in text
    assert "- `r1`：agent_cfg_fingerprint 不同（已声明）；除 core 外的配置差异本脚本无法从 meta 判断。" in text
    assert "--expect-meta-diff r1=core,agent_cfg_fingerprint" in text           # 重跑命令带上声明


def test_meta_diff_absent_report_has_no_meta_section(art):
    out = art["tmp"] / "o.md"
    assert AA.main(_args(art, out)) == 0
    assert "--expect-meta-diff" not in out.read_text(encoding="utf-8")


@pytest.mark.parametrize("decl", ["r1=core,agent_cfg_fingerprint", "r1=core"])
def test_meta_diff_declared_but_equal_rejected(art, capsys, decl):
    """声明了 core 但 r1 的 core 与 base 相同 → 声明过时，拒。"""
    _structural(art, core_s1=list(BASE_CORE))
    keys = decl.split("=", 1)[1].split(",")
    problems, _ = _integrity(art, expect_meta={"r1": keys})
    assert any("r1 声明了 --expect-meta-diff core，但它与 base 相同（声明过时）" in p for p in problems), problems
    _rejects(art, capsys, "声明过时", None, *["--expect-meta-diff", decl])


def test_meta_diff_core_declared_but_fingerprint_undeclared_rejected(art, capsys):
    _structural(art)
    problems, _ = _integrity(art, expect_meta={"r1": ["core"]})
    assert problems == ["r1 与 base 的 meta.agent_cfg_fingerprint 不同"], problems
    _rejects(art, capsys, "agent_cfg_fingerprint 不同", None, "--expect-meta-diff", "r1=core")


@pytest.mark.parametrize("decl,needle", [
    ("r1=core,top_k", "不许豁免的键 ['top_k']"),
    ("r1=model", "不许豁免的键 ['model']"),
    ("zz=core", "不在 --arms 里"),
    ("base=core", "不能点参照臂"),
    ("r1", "须为 臂=键,键"),
    ("r1=", "没有给键"),
])
def test_meta_diff_usage_errors_refuse_to_run(art, capsys, decl, needle):
    _structural(art)
    out = art["tmp"] / "u.md"
    with pytest.raises(SystemExit) as e:
        AA.main(_meta_args(art, out, decl))
    assert e.value.code == 2 and needle in capsys.readouterr().err
    assert not out.exists()


def test_meta_diff_integrity_also_rejects_bad_declarations_directly(art):
    """check_integrity 被直接调用（不经 main 的用法检查）时同样 fail-closed：非法键、参照臂都记问题。"""
    _structural(art)
    problems, _ = _integrity(art, expect_meta={"r1": ["core", "agent_cfg_fingerprint", "top_k"], "base": ["core"]})
    assert any("--expect-meta-diff r1 点名了不许豁免的键 ['top_k']" in p for p in problems), problems
    assert any("--expect-meta-diff 给了 base，但它不是非参照臂" in p for p in problems), problems
