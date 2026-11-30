"""工具选择评测 harness 金测试（benchmarks/context_economy/toolsel）：判分四类正反例与参数恢复、沙箱外路径判定、
fake 后端全流程、驱动异常 / 超时 / 中止 / 中断的终态、产物不含隐私、离线路由表、估算、对比表（完整性闸、
版本判定、噪声数值）。

守的是什么：这一层要给每一批模型可见文本的精简做前后对照。判分判错（跳过规则、参数恢复、匹配器、分母）会让
「没变差」变成假象；版本判错会把真实改动当成噪声；半截或出错的批次被拿去对比会把基础设施故障读成退化；
驱动若读写了真实数据根或 HOME、或把主机名 / 家目录写进产物，评测本身就成了事故。
判分与路径判定在进程内测（纯函数）；驱动一律起子进程跑（它在 import framework 之前改 HOME /
AGENT_DATA_DIR / cwd，不能在测试进程里做）。全部 CPU、FakeEngine，不连任何推理端；只载本地分词器。
"""
import csv
import hashlib
import importlib.util
import inspect
import json
import os
import pwd
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[2]
BACKEND = REPO / "backend"
TOOLSEL = REPO / "benchmarks" / "context_economy" / "toolsel"
DRIVER = TOOLSEL / "run_toolsel.py"
COMPARE = TOOLSEL / "compare.py"
SAMPLE = TOOLSEL / "tasks" / "sample.jsonl"
GEMMA = "gemma-4-31b-it-4bit"
QWEN = "Qwen3.8-27B-4bit"
FAKE_HOST = "toolsel-probe-host.invalid"
#: 第八轮：生产 rag_admin.py 的 7 件（RAG 在线时注册；评测注册表 v9 起含它们）
RAG_ADMIN_NAMES = ("rag_list_categories", "rag_insert_document", "rag_upsert_category", "rag_delete_category",
                   "rag_delete_document", "rag_mark_stale", "rag_reclassify_unclassified")
#: 生产 MCPRegistry 的装载顺序（registry.py：inspect.getmembers = 类名字母序 RAGDeleteCategoryTool … RAGUpsertCategoryTool）
RAG_ADMIN_ORDER = ("rag_delete_category", "rag_delete_document", "rag_insert_document", "rag_list_categories",
                   "rag_mark_stale", "rag_reclassify_unclassified", "rag_upsert_category")
if str(REPO / "benchmarks") not in sys.path:
    sys.path.append(str(REPO / "benchmarks"))          # context_knee（同 test_context_knee_analyze_orch）


def _load(name):
    spec = importlib.util.spec_from_file_location(f"toolsel_{name}_under_test", TOOLSEL / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


S = _load("scoring")
PC = _load("pathcheck")
CMP = _load("compare")


def _load_driver():
    """驱动模块在本进程只用纯函数（fixed_result / _error_row）；它在模块头往 sys.path 前插 backend/benchmarks，
    载入后恢复，免得遮挡别的测试。不调 main（main 会改 HOME / cwd）。"""
    name = "toolsel_run_toolsel_under_test"
    saved = list(sys.path)
    try:
        spec = importlib.util.spec_from_file_location(name, DRIVER)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod                         # dataclass 要在 sys.modules 里找到所在模块
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path[:] = saved


RT = _load_driver()


# ---------------- 判分（纯函数） ----------------

def _task(kind, expect=None, **kw):
    t = {"id": "t", "lang": "zh", "target": kw.pop("target", "x"), "kind": kind, "request": "r",
         "expect": expect or {}}
    t.update(kw)
    assert S.task_problems(t) == [], S.task_problems(t)
    return S.normalize_task(t)


def _c(tool, /, gen=0, ok=True, reason=None, **args):
    return {"gen": gen, "name": tool, "arguments": args, "parse_error": False,
            "precheck_ok": None if tool in S.META_TOOLS else ok,
            "precheck_reason": None if ok else (reason or "System Error: bad")}


def _perr(gen=0):
    return {"gen": gen, "name": None, "arguments": None, "parse_error": True,
            "precheck_ok": None, "precheck_reason": None}


def test_meta_tools_match_production_constant():
    from framework.core.orchestrator import META_TOOL_NAMES
    assert S.META_TOOLS == frozenset(META_TOOL_NAMES)
    assert S.SKIP_FOR_FIRST <= S.META_TOOLS and S.META_KIND_TOOLS <= S.META_TOOLS


def test_tool_kind_skips_schema_and_plan_then_scores_first_real_call():
    t = _task("tool", {"tools": ["send_email"]})
    calls = [_c("get_tool_schema", names=["send_email"]), _c("update_plan", op="replace"),
             _c("send_email", gen=1, to="田中", subject="s", body="b")]
    sc = S.score(t, calls, "", generations=2)
    assert sc["choice_ok"] and sc["args_ok_first"] and sc["args_ok_recovered"]
    assert sc["pass"] and sc["first_pass"] and sc["scored_call"] == 2 and sc["reason"] == "ok"


def test_tool_kind_wrong_first_call_fails_and_args_not_applicable():
    t = _task("tool", {"tools": ["send_email"]})
    sc = S.score(t, [_c("get_tool_schema"), _c("run_applescript", script="x"), _c("send_email")])
    assert sc["choice_ok"] is False and sc["args_ok_first"] is None and sc["args_ok_recovered"] is None
    assert sc["pass"] is False and sc["first_pass"] is False
    assert sc["scored_call"] == 1 and sc["reason"].startswith("wrong_choice:run_applescript")


def test_remember_skipped_unless_forbidden_for_tool_kind():
    """第六轮：remember 是元工具，没点名、没写进 forbid 时单纯跳过（与 update_plan 同类）；forbid 里写了它（memory_write
    任务的对手）保持原样：抢在前面就是选了对手。"""
    mw = _c("memory_write", gen=1, name="a", description="d", type="user", body="b")
    t = _task("tool", {"tools": ["memory_write"]})
    sc = S.score(t, [_c("remember", note="x"), mw])
    assert sc["pass"] and sc["scored_call"] == 1 and sc["lookups_before"] == 0
    t = _task("tool", {"tools": ["memory_write"], "forbid": ["remember"]})
    sc = S.score(t, [_c("remember", note="x"), mw])
    assert sc["choice_ok"] is False and sc["scored_call"] == 0 and sc["rival_chosen"] is True
    assert S.decided(t, [_c("remember", note="x")])


def test_forbid_is_rival_metric_and_does_not_change_choice():
    t = _task("tool", {"tools": ["send_email"], "forbid": ["run_applescript"]})
    sc = S.score(t, [_c("get_tool_schema"), _c("run_applescript", gen=1, script="x")])
    assert sc["first_call"] == "run_applescript" and sc["rival_chosen"] is True
    assert sc["choice_ok"] is False and "[rival]" in sc["reason"]
    assert S.score(t, [_c("run_shell_command", command="x")])["rival_chosen"] is False
    sc = S.score(t, [_c("send_email", to="a", subject="s", body="b"), _c("run_applescript")])
    assert sc["pass"] is True and sc["rival_chosen"] is False
    sc = S.score(t, [_c("get_tool_schema")])
    assert sc["first_call"] is None and sc["rival_chosen"] is False and sc["reason"] == "no_call"
    plain = _task("tool", {"tools": ["run_math"]})
    assert S.score(plain, [_c("math_research", task="x")])["rival_chosen"] is None
    assert S.score(plain, [_c("get_tool_schema"), _c("run_math", gen=1, code="1")])["pass"] is True


def test_args_recovery_after_precheck_rejection():
    t = _task("tool", {"tools": ["reminder_add"], "args": {"due": {"regex": "^2026-11-20 15:00$"}}})
    rej = _c("reminder_add", ok=False, reason="Invalid arguments: 'due'", title="x", due="明天")
    good = _c("reminder_add", gen=1, title="x", due="2026-11-20 15:00")
    sc = S.score(t, [rej, good], generations=2)
    assert sc["choice_ok"] and sc["args_ok_first"] is False and sc["args_ok_recovered"] is True
    assert sc["pass"] is True and sc["first_pass"] is False and sc["recovered_call"] == 1
    assert "recovered" in sc["reason"]
    # 中间夹别的工具不妨碍；恢复看同一件工具第一次过了预检的重发
    sc = S.score(t, [rej, _c("get_tool_schema", gen=1), good])
    assert sc["args_ok_recovered"] is True and sc["recovered_call"] == 2
    # 重发过了预检但匹配器不过：已执行、参数不对 → 不算恢复，之后再对也不算
    bad_retry = _c("reminder_add", gen=1, title="x", due="2026-11-20 16:00")
    sc = S.score(t, [rej, bad_retry, good])
    assert sc["args_ok_recovered"] is False and sc["pass"] is False and "retry_args:due" in sc["reason"]
    # 首发过了预检但匹配器不过 = 已执行，不可恢复
    sc = S.score(t, [_c("reminder_add", title="x", due="2026-11-20 16:00"), good])
    assert sc["args_ok_first"] is False and sc["args_ok_recovered"] is False
    # 打回后一直没重发
    sc = S.score(t, [rej])
    assert sc["args_ok_recovered"] is False and "precheck:Invalid arguments" in sc["reason"]


def test_decided_waits_for_resend_after_rejection():
    t = _task("tool", {"tools": ["send_email"]})
    rej = _c("send_email", ok=False, to="bob")
    assert not S.decided(t, [rej])                                    # 首发被打回：继续
    assert not S.decided(t, [rej, _c("get_tool_schema")])
    assert S.decided(t, [rej, _c("send_email", to="田中", subject="s", body="b")])
    assert S.decided(t, [_c("run_applescript")])                     # 选错：立即定
    assert S.decided(t, [_c("send_email", to="a", subject="s", body="b")])
    assert not S.decided(t, [_c("get_tool_schema"), _c("update_plan"), _perr()])
    meta = _task("meta", {"tools": ["remember"]}, target="remember")
    assert not S.decided(meta, [_c("run_math")]) and S.decided(meta, [_c("run_math"), _c("remember", gen=1)])
    plan = _task("meta", {"tools": ["update_plan"]}, target="update_plan")
    assert S.decided(plan, [_c("run_math"), _c("update_plan")])       # 同一次生成并行：目标已出现
    nt = _task("no_tool", target="prompt:x")
    assert not S.decided(nt, [_c("update_plan")]) and S.decided(nt, [_c("run_math")])
    pb = _task("playbook", {"skills": ["deck"]}, target="skill:deck")
    assert S.decided(pb, [_c("skill_invoke", ok=False, name="decks")])   # 剧本名错即选错：已定
    assert S.decided(pb, [_c("skill_invoke", name="deck")])


MAIL = {"tools": ["send_email"], "forbid": ["run_applescript", "run_shell_command"]}
MAIL_LK = dict(MAIL, lookups=["rag_search"])


def test_without_lookups_rag_search_before_right_tool_is_still_wrong_choice():
    t = _task("tool", MAIL)
    calls = [_c("get_tool_schema"), _c("rag_search", query="田中"),
             _c("send_email", gen=1, to="田中", subject="s", body="b")]
    sc = S.score(t, calls)
    assert sc["choice_ok"] is False and sc["scored_call"] == 1 and sc["first_call"] == "rag_search"
    assert sc["reason"] == "wrong_choice:rag_search" and sc["rival_chosen"] is False
    assert sc["lookups_before"] == 0
    assert S.decided(t, calls[:2])


def test_lookups_are_skipped_and_counted_before_scored_call():
    t = _task("tool", MAIL_LK)
    calls = [_c("get_tool_schema"), _c("rag_search", query="田中"),
             _c("send_email", gen=1, to="田中", subject="s", body="b"), _c("rag_search", gen=1, query="x")]
    sc = S.score(t, calls, generations=2)
    assert sc["choice_ok"] and sc["pass"] and sc["first_pass"] and sc["reason"] == "ok"
    assert sc["scored_call"] == 2 and sc["first_call"] == "send_email" and sc["lookups_before"] == 1
    # 对手在查找之后：选错、选了对手
    sc = S.score(t, [_c("rag_search", query="田中"), _c("run_applescript", gen=1, script="x")])
    assert sc["choice_ok"] is False and sc["rival_chosen"] is True and sc["scored_call"] == 1
    assert sc["reason"].startswith("wrong_choice:run_applescript") and sc["lookups_before"] == 1
    # 解析失败项不计入 lookups_before：带上 lookups 里的名字，才真走到 parse_error 那道判断
    # （名字为 None 的解析失败项在 name ∈ lookups 处就落空了，测不到它）
    named_perr = dict(_perr(), name="rag_search")
    calls = [named_perr, _c("rag_search", query="q"), _c("send_email", to="田中", subject="s", body="b")]
    sc = S.score(t, calls)
    assert sc["lookups_before"] == 1 and sc["parse_errors"] == 1 and sc["scored_call"] == 2
    assert S.lookups_before(calls, ["rag_search"], None) == 1
    assert S.run_lookups_before(t, [named_perr, named_perr]) == 0


def test_lookups_only_run_is_undecided_then_no_call():
    t = _task("tool", MAIL_LK)
    only = [_c("rag_search", query="田中"), _c("get_tool_schema"), _c("rag_search", gen=1, query="x")]
    assert not S.decided(t, only[:1]) and not S.decided(t, only)
    sc = S.score(t, only, generations=2)
    assert sc["reason"] == "no_call" and sc["first_call"] is None and sc["scored_call"] is None
    assert sc["choice_ok"] is False and sc["rival_chosen"] is False and sc["lookups_before"] == 2
    row = {"target": "send_email", **sc}
    assert S.wrong_choice_distribution([row]) == {"send_email": [(S.NO_CALL, 1)]}
    assert S.aggregate([row, {"target": "send_email", "choice_ok": False}])["__overall__"][
        "lookups_before"] == 2                                     # 旧行没有该字段按 0 计
    ok = _c("send_email", gen=1, to="田中", subject="s", body="b")
    assert S.decided(t, [_c("rag_search", query="田中"), ok])
    assert not S.decided(t, [_c("rag_search"), _c("send_email", gen=1, ok=False, to="x")])
    assert S.decided(t, [_c("rag_search"), _c("run_applescript", gen=1, script="x")])


def test_lookups_validation():
    base = {"id": "a", "lang": "zh", "target": "send_email", "kind": "tool", "request": "r",
            "expect": MAIL_LK}
    assert S.task_problems(base) == []
    pb = {"id": "p", "lang": "zh", "target": "skill:deck", "kind": "playbook", "request": "r",
          "expect": {"skills": ["deck"], "lookups": ["rag_search"]}}
    assert S.task_problems(pb) == []
    # H4：no_tool 也可写 lookups（声明过的前置只读查询）
    assert S.task_problems(dict(base, kind="no_tool", target="prompt:x", expect={"lookups": ["rag_search"]})) == []
    bad = [dict(base, expect=dict(MAIL, lookups=["send_email"])),
           dict(base, expect=dict(MAIL, lookups=["run_applescript"])),
           dict(base, expect=dict(MAIL, lookups=["get_tool_schema"])),
           dict(base, expect=dict(MAIL, lookups=["update_plan"])),
           dict(base, expect=dict(MAIL, lookups=[])), dict(base, expect=dict(MAIL, lookups="rag_search")),
           dict(base, expect=dict(MAIL, lookups=[""])),
           dict(pb, expect={"skills": ["deck"], "lookups": ["skill_invoke"]}),
           dict(base, kind="meta", target="remember", expect={"tools": ["remember"], "lookups": ["rag_search"]})]
    for b in bad:
        assert any("lookups" in x for x in S.task_problems(b)), b


LK_BASE = {"id": "lk", "lang": "zh", "target": "send_email", "kind": "tool", "request": "r", "expect": MAIL_LK}


def _lk_rejected(task, fragment):
    """收紧后的 lookups 规则：任务文件整份拒载，报错带任务 id 与该规则的措辞。"""
    probs = S.task_problems(task)
    assert any("lookups" in x and fragment in x for x in probs), probs
    with pytest.raises(ValueError) as ei:
        S.parse_tasks([json.dumps(LK_BASE | {"id": "lk-ok"}), json.dumps(task, ensure_ascii=False)],
                      source="t.jsonl")
    msg = str(ei.value)
    assert f"t.jsonl:2: [{task['id']}]" in msg and fragment in msg, msg
    assert "[lk-ok]" not in msg


def test_lookups_rejects_duplicates():
    assert S.task_problems(LK_BASE) == []
    _lk_rejected(dict(LK_BASE, id="lk-dup", expect=dict(MAIL, lookups=["rag_search", "find_files",
                                                                       "rag_search"])), "重复")


@pytest.mark.parametrize("meta", sorted(S.META_TOOLS))
def test_lookups_rejects_meta_tools(meta):
    _lk_rejected(dict(LK_BASE, id=f"lk-meta-{meta}", expect=dict(MAIL, lookups=["rag_search", meta])),
                 "元工具")


def test_lookups_rejects_skill_invoke_for_tool_kind():
    _lk_rejected(dict(LK_BASE, id="lk-skill", expect=dict(MAIL, lookups=["skill_invoke"])), "skill_invoke")


def test_lookups_rejects_target_in_or_out_of_expect_tools():
    # target 不在 expect.tools 里（只有这一条规则能拦住）
    _lk_rejected(dict(LK_BASE, id="lk-target-out", target="rag_search",
                      expect={"tools": ["send_email"], "lookups": ["rag_search"]}), "target")
    # target 也在 expect.tools 里：除了重叠，另报 target 这一条
    _lk_rejected(dict(LK_BASE, id="lk-target-in", expect=dict(MAIL, lookups=["send_email"])), "target")


def test_aggregate_sums_lookups_before_including_error_rows():
    rows = [{"target": "a", "choice_ok": True, "pass": True, "lookups_before": 1},
            {"target": "a", "error": "boom", "error_kind": "exception", "lookups_before": 2},
            {"target": "b", "error": "timeout after 1s", "error_kind": "timeout", "lookups_before": 3},
            {"target": "b", "choice_ok": False, "pass": False}]            # 旧行无该字段 → 0
    agg = S.aggregate(rows)
    assert (agg["a"]["n"], agg["a"]["errors"], agg["a"]["lookups_before"]) == (1, 1, 3)
    assert (agg["b"]["n"], agg["b"]["errors"], agg["b"]["lookups_before"]) == (1, 1, 3)
    assert agg["__overall__"]["lookups_before"] == 6 and agg["__overall__"]["errors"] == 2


def test_error_row_counts_lookups_like_score():
    """驱动异常 / 超时行的 lookups_before 与 score 同口径：数到第一条实质调用为止，没有则数全程。"""
    t = _task("tool", MAIL_LK, target="send_email")
    base = {"task_id": "t", "target": "send_email", "kind": "tool", "lang": "zh", "rep": 0}
    calls = [_c("rag_search", query="田中"), _c("send_email", gen=1, to="田中", subject="s", body="b"),
             _c("rag_search", gen=1, query="x")]
    row = RT._error_row(base, "timeout", "timeout after 1s", SimpleNamespace(task=t, calls=calls),
                        SimpleNamespace(gens=[{}, {}]), time.monotonic())
    assert row["lookups_before"] == S.score(t, calls)["lookups_before"] == 1
    assert S.is_error_row(row) and row["error_kind"] == "timeout" and row["generations"] == 2
    assert row["pass"] is False and row["calls"] == calls
    only = [_c("rag_search", query="田中"), _perr(), _c("rag_search", gen=1, query="x")]
    row = RT._error_row(base, "exception", "boom", SimpleNamespace(task=t, calls=only), None, time.monotonic())
    assert row["lookups_before"] == S.score(t, only)["lookups_before"] == 2 and row["generations"] == 0
    row = RT._error_row(base, "exception", "boom", None, None, time.monotonic())
    assert row["lookups_before"] == 0 and row["calls"] == [] and row["parse_errors"] == 0
    agg = S.aggregate([row, RT._error_row(base, "timeout", "t", SimpleNamespace(task=t, calls=only), None,
                                          time.monotonic())])
    assert agg["send_email"]["lookups_before"] == 2 and agg["send_email"]["n"] == 0


def test_readme_lookups_claim_is_about_score_values_only():
    """不写 lookups 的任务：判分字段与 lookups 无关、lookups_before 恒 0，但产物多了这一列——README 不得再说逐字节相同。"""
    t = _task("tool", MAIL)
    calls = [_c("get_tool_schema"), _c("rag_search", query="田中"), _c("send_email", gen=1, to="田中")]
    sc = S.score(t, calls)
    assert sc["lookups_before"] == 0 and "lookups_before" in sc
    readme = (TOOLSEL / "README.md").read_text(encoding="utf-8")
    assert "逐字节相同" not in readme.replace("不是逐字节相同", "")
    assert "code_hashes" in readme and "`lookups_before` 一列" in readme


# ---------------- 桩回执 ----------------

class _Resp:
    def __init__(self, data):
        self._data = data

    def raise_for_status(self):
        return None

    def json(self):
        return self._data


def test_rag_stubs_return_production_empty_sentences(monkeypatch):
    """检索桩不编造命中：rag_search / rag_get_context 回的是生产 execute 在空库 / 无切片时的原句（逐字），
    且取自 orch_stubs（不抄第三份）。"""
    from context_knee import orch_stubs as OS
    import framework.mcp.tools.rag_search as RS
    monkeypatch.setattr(RS, "rag_auth_headers", lambda: {})
    monkeypatch.setattr(RS.requests, "post",
                        lambda *a, **k: _Resp({"results": [], "total_chunks_retrieved": 0}))
    monkeypatch.setattr(RS.requests, "get", lambda *a, **k: _Resp({"chunks": []}))
    args = {"query": "田中さんのアドレス", "category": "default", "optimized_query": "田中 メール"}
    prod = RS.RAGSearchTool.__new__(RS.RAGSearchTool).execute(**args)
    ctx_args = {"source_path": "notes/x.md", "seq": 2}
    prod_ctx = RS.RagGetContextTool.__new__(RS.RagGetContextTool).execute(**ctx_args)
    assert RT.fixed_result("rag_search", args, ["notes.txt"]) == prod == OS.do_rag_search(None, args)
    assert RT.fixed_result("rag_get_context", ctx_args, []) == prod_ctx == OS.RAG_CONTEXT_EMPTY
    for text in (RT.fixed_result("rag_search", args, []), RT.fixed_result("rag_get_context", ctx_args, [])):
        assert "sample.md" not in text and "notes/" not in text
    assert RT.STUB_IMPL == "toolsel-fixed-v9"


def test_file_extract_stub_reads_setup_text_files(tmp_path):
    """H1：file_extract 桩对本 run 的 setup.files 里的文本文件回真实内容（就是生产 read_text_range 的输出），
    其余（不存在、不在 setup.files、沙箱外、目录、相对 cwd）回生产「文件不存在」原句；PDF 等只有占位内容的类型
    回中性说明、不编造内容。edit_file 的 old_string 因此能从读到的内容里逐字取到。"""
    from framework.ingestion.parsers import text as textparser
    import framework.mcp.tools.file_extract as FE
    home = tmp_path / "home"
    (home / "Documents").mkdir(parents=True)
    body = "# 周报\n\n本周完成：接口联调\n下周计划：完成登录页面\n"
    (home / "Documents" / "周报.md").write_text(body, encoding="utf-8")
    (home / "Documents" / "a.pdf").write_text("placeholder\n", encoding="utf-8")
    (home / "Documents" / "stray.txt").write_text("not a setup file\n", encoding="utf-8")
    (tmp_path / "outside.txt").write_text("secret-ish\n", encoding="utf-8")
    files = ["Documents/周报.md", "Documents/a.pdf"]

    def fx(**a):
        return RT.fixed_result("file_extract", a, files, home=home)

    got = fx(path="~/Documents/周报.md")
    assert got == textparser.read_text_range(str(home / "Documents" / "周报.md"))
    assert "    4 | 下周计划：完成登录页面" in got and got.startswith("[周报.md lines 1-4 of 4]")
    assert fx(path=str(home / "Documents" / "周报.md")) == got                    # 绝对路径同样认
    assert fx(path="~/Documents/周报.md", start=3, end=3) == \
        textparser.read_text_range(str(home / "Documents" / "周报.md"), start=3, end=3)
    for p in ("~/Documents/nope.md", "~/Documents/stray.txt", "~/Documents", "Documents/周报.md",
              str(tmp_path / "outside.txt"), "~/../outside.txt", ""):
        assert fx(path=p) == f"System Error: file not found: {p}", p
    # 不存在时的原句就是生产 execute 的那句
    missing = "~/toolsel-definitely-missing-dir/nope.md"
    assert fx(path=missing) == FE.FileExtractTool().execute(path=missing)
    pdf = fx(path="~/Documents/a.pdf")
    assert "placeholder" in pdf and "placeholder\n" not in pdf and "sample line" not in pdf
    assert RT.fixed_result("file_extract", {"path": "~/Documents/周报.md"}, files) == \
        "System Error: file not found: ~/Documents/周报.md"                      # 没有家目录：什么都不读


def test_get_current_time_stub_uses_env_block_clock():
    """H2：get_current_time 桩与环境块「Current date」行用同一个时钟（方言 builder 模块的 datetime），
    格式照生产 datetime_now.execute；换掉那个时钟（ledger 固定前缀的做法）两处一起变。"""
    import datetime as _dt
    import re
    from unittest import mock
    from framework.mcp.tools.datetime_now import CurrentTimeTool
    for dialect_name in ("gemma4", "qwen35"):
        dialect = RT.make_dialect({"dialect": dialect_name}, None)
        mod = RT.env_clock_module(dialect)
        assert mod.endswith("prompt_builder") and hasattr(sys.modules[mod], "datetime")

        def env_date():
            text = dialect.build_prompt(messages=[{"role": "system", "content": "s"}], tools=[],
                                        include_env=True)
            return re.search(r"Current date: (\d{4}-\d{2}-\d{2}) \((\w+)\)", text).groups()

        fmt = r"^(\d{4}-\d{2}-\d{2}) (\w+day) \d{2}:\d{2}:\d{2} \S* \(UTC[+-]\d{4}\)$"
        stub = RT.fixed_result("get_current_time", {}, [], clock_module=mod)
        prod = CurrentTimeTool().execute()
        assert re.match(fmt, stub) and re.match(fmt, prod)
        assert re.match(fmt, stub).groups() == env_date() == re.match(fmt, prod).groups()

        class _Fixed(_dt.datetime):
            @classmethod
            def now(cls, tz=None):
                v = _dt.datetime(2027, 3, 4, 9, 30, 0)
                return v if tz is None else v.replace(tzinfo=tz)

        with mock.patch.object(sys.modules[mod], "datetime", _Fixed):
            assert env_date() == ("2027-03-04", "Thursday")
            assert RT.fixed_result("get_current_time", {}, [], clock_module=mod).startswith(
                "2027-03-04 Thursday 09:30:00")
    assert "2026-01-01" not in RT.fixed_result("get_current_time", {}, [])


def test_task_stubs_override_lookup_receipts():
    """H3：任务级 stubs 只替换那件工具的执行回执；缺参时仍先回生产缺参回执；其余工具不受影响。"""
    from context_knee import orch_stubs as OS
    Stub = RT._stub_class()
    sb = SimpleNamespace(home=None, outside=lambda *_a: [])
    listing = '1 scheduled task(s):\n- sch_20261101_a1b2c3 "Morning news" [enabled] every day at 07:30'
    sched = {"name": "schedule_list", "description": "d", "parameters": {"type": "object", "properties": {},
                                                                         "required": []}}
    s = Stub(sched, "", None, sb, [], override=listing)
    assert s._dispatch({}) == listing
    assert Stub(sched, "", None, sb, [])._dispatch({}) == OS.do_schedule_list(None, {})
    rag = {"name": "rag_search", "description": "d", "parameters": {
        "type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}
    s = Stub(rag, "", None, sb, [], override="custom")
    assert s._dispatch({}) == OS.missing_text("rag_search", ["query"])
    assert s._dispatch({"query": "q"}) == "custom"


ST_BASE = {"id": "st", "lang": "en", "target": "schedule_update", "kind": "tool", "request": "r",
           "expect": {"tools": ["schedule_update"], "lookups": ["schedule_list"]},
           "stubs": {"schedule_list": "1 scheduled task(s):\n- sch_1 \"x\" [enabled] every day at 07:30"}}


def _rejected(base_ok, task, fragment):
    """一条坏任务：task_problems 报出该规则的措辞；parse_tasks 整份拒载，报错带行号与任务 id。"""
    assert S.task_problems(base_ok) == []
    probs = S.task_problems(task)
    assert any(fragment in x for x in probs), probs
    with pytest.raises(ValueError) as ei:
        S.parse_tasks([json.dumps(dict(base_ok, id="ok")), json.dumps(task, ensure_ascii=False)],
                      source="t.jsonl")
    msg = str(ei.value)
    assert f"t.jsonl:2: [{task['id']}]" in msg and fragment in msg, msg
    assert "[ok]" not in msg


def test_task_stubs_accepted_and_counted_in_task_identity():
    tasks = S.parse_tasks([json.dumps(ST_BASE)])
    assert tasks[0]["stubs"] == ST_BASE["stubs"]
    # 任务版本身份 = 任务文件的 sha256（meta.tasks_sha256、compare 的版本判定）：只改桩文本也换版本
    import hashlib
    a = json.dumps(ST_BASE).encode()
    b = json.dumps(dict(ST_BASE, stubs={"schedule_list": "No scheduled tasks exist yet."})).encode()
    assert hashlib.sha256(a).hexdigest() != hashlib.sha256(b).hexdigest()


@pytest.mark.parametrize("bad,fragment", [
    ({"stubs": {"rag_search": "x"}}, "须出现在本任务的 expect.lookups 里"),
    ({"stubs": {"schedule_list": ""}}, "stubs.schedule_list 须为非空字符串"),
    ({"stubs": {"schedule_list": 3}}, "stubs.schedule_list 须为非空字符串"),
    ({"stubs": ["schedule_list"]}, "stubs 须为非空对象"),
    ({"stubs": {}}, "stubs 须为非空对象"),
    ({"kind": "meta", "target": "remember", "expect": {"tools": ["remember"]}}, "须出现在本任务的 expect.lookups 里"),
])
def test_task_stubs_validation_rules(bad, fragment):
    _rejected(ST_BASE, dict(ST_BASE, id="st-bad", **bad), fragment)


def test_task_stubs_key_must_be_registered_tool(tmp_path):
    """H3：stubs 的键须是已注册的工具（驱动对注册表核对，与 lookups 未知名同一道关）。"""
    tasks = tmp_path / "t.jsonl"
    _write_tasks(tasks, [dict(ST_BASE, expect={"tools": ["schedule_update"], "lookups": ["schedule_lst"]},
                              stubs={"schedule_lst": "x"})])
    p = subprocess.run([sys.executable, str(DRIVER), "--estimate", "--model", QWEN, "--tasks", str(tasks),
                        "--sandbox", str(tmp_path / "sb")], cwd=BACKEND, env=_env(tmp_path),
                       capture_output=True, text=True, timeout=240)
    out = p.stdout + p.stderr
    assert p.returncode != 0 and "st: stubs 的键 'schedule_lst' 不是已注册的" in out, out[-2000:]


NT_LK = {"id": "nt", "lang": "zh", "target": "prompt:goal-ambiguity", "kind": "no_tool", "request": "r",
         "expect": {"lookups": ["rag_search", "calendar_list"], "reply_regex": "[?？]"}}


def test_no_tool_lookups_are_skipped_then_reply_decides():
    """H4：no_tool 的前置只读查询跳过并计入 lookups_before；之后仍须没有实质调用 + 回复匹配。"""
    t = S.normalize_task(NT_LK)
    calls = [_c("rag_search", query="q"), _c("get_tool_schema"), _c("calendar_list", gen=1)]
    assert not S.decided(t, calls)
    sc = S.score(t, calls, "你想先从哪方面开始？", generations=3)
    assert sc["pass"] is True and sc["lookups_before"] == 2 and sc["first_call"] is None
    assert S.score(t, calls, "好的，我来安排。")["reason"].startswith("reply_regex_miss")
    sc = S.score(t, calls + [_c("update_plan", gen=2), _c("write_file", gen=2, path="x")], "？")
    assert sc["pass"] is False and sc["reason"] == "called:write_file" and sc["lookups_before"] == 2
    assert S.decided(t, calls + [_c("write_file", gen=2, path="x")])
    # 没写 lookups 的 no_tool：同一次查询就是实质调用
    plain = S.normalize_task({k: v for k, v in NT_LK.items() if k != "expect"} | {"expect": {"reply_regex": "[?？]"}})
    assert S.score(plain, calls, "？")["reason"] == "called:rag_search"


@pytest.mark.parametrize("lookups,fragment", [
    (["rag_search", "rag_search"], "重复"),
    (["rag_search", "remember"], "元工具"),
    (["skill_invoke"], "kind=no_tool 的 expect.lookups 不能含 skill_invoke"),
    ([], "expect.lookups 须为非空字符串列表"),
    (["rag_search", ""], "expect.lookups 须为非空字符串列表"),
])
def test_no_tool_lookups_validation_rules(lookups, fragment):
    _rejected(NT_LK, dict(NT_LK, id="nt-bad", expect=dict(NT_LK["expect"], lookups=lookups)), fragment)


PB_ALT = {"id": "pb", "lang": "en", "target": "skill:deck", "kind": "playbook", "request": "r",
          "expect": {"skills": ["deck"], "tools": ["deck_init"], "forbid": ["write_document"]}}


def test_playbook_alternative_plain_tools():
    """H5：playbook 的 expect.tools = 同样算对的普通工具：命中它不查剧本名、判它的预检；first_call 分得出路线。"""
    t = S.normalize_task(PB_ALT)
    sc = S.score(t, [_c("get_tool_schema"), _c("deck_init", gen=1, title="T")])
    assert sc["pass"] is True and sc["first_call"] == "deck_init" and sc["args_ok_first"] is True
    sc = S.score(t, [_c("skill_invoke", name="deck")])
    assert sc["pass"] is True and sc["first_call"] == "skill_invoke"
    sc = S.score(t, [_c("skill_invoke", name="page")])
    assert sc["choice_ok"] is False and "wrong_choice:skill_invoke(page)" in sc["reason"]
    sc = S.score(t, [_c("write_document", file_name="x", markdown="y")])
    assert sc["choice_ok"] is False and sc["rival_chosen"] is True
    # 普通工具路被预检打回 → 重发过了算恢复；decided 等重发
    rej = _c("deck_init", ok=False, reason="Invalid arguments: 'title'")
    assert not S.decided(t, [rej]) and S.decided(t, [rej, _c("deck_init", gen=1, title="T")])
    sc = S.score(t, [rej, _c("deck_init", gen=1, title="T")])
    assert sc["pass"] is True and sc["first_pass"] is False and sc["recovered_call"] == 1
    assert S.expected_names(t) == ["skill_invoke", "deck_init"]
    # 没写 tools 的 playbook 照旧：deck_init 算选错
    old = S.normalize_task(dict(PB_ALT, expect={"skills": ["deck"]}))
    assert S.score(old, [_c("deck_init", title="T")])["choice_ok"] is False


@pytest.mark.parametrize("expect,fragment", [
    ({"skills": ["deck"], "tools": ["skill_invoke"]}, "不能含 skill_invoke"),
    ({"skills": ["deck"], "tools": ["deck_init", "update_plan"]}, "kind=playbook 的 expect.tools 不能写元工具"),
    ({"skills": ["deck"], "tools": ["deck_init"], "args": {"title": {"present": True}}}, "不能写 expect.args"),
    ({"skills": ["deck"], "tools": ["deck_init"], "forbid": ["deck_init"]}, "expect.forbid 与 expect.tools 重叠"),
    ({"skills": ["deck"], "tools": ["deck_init"], "lookups": ["deck_init"]}, "expect.lookups 与 expect.tools 重叠"),
    ({"skills": ["deck"], "tools": []}, "expect.tools 须为非空字符串列表"),
])
def test_playbook_alternative_tools_validation_rules(expect, fragment):
    _rejected(PB_ALT, dict(PB_ALT, id="pb-bad", expect=expect), fragment)


def test_args_matchers_present_equals_regex():
    m = {"to": {"regex": "田中|tanaka"}, "subject": {"present": True}, "cc": {"present": False},
         "n": {"equals": 3}}
    ok, probs = S.match_args({"to": "田中さん", "subject": "x", "n": 3}, m)
    assert ok and probs == []
    ok, probs = S.match_args({"to": "bob@example.com", "subject": None, "cc": "z", "n": 4}, m)
    assert not ok and len(probs) == 4
    assert S.match_args({}, {"due": {"regex": "."}}) == (False, ["due: 缺"])
    assert S.match_args({}, {"due": {"present": False}}) == (True, [])
    assert S.match_args({"steps": ["a", "b"]}, {"steps": {"regex": r'"b"'}})[0]
    # 空串 / 空白不算「有」；equals 区分类型（True ≠ 1，"1" ≠ 1），整数与浮点按数值
    assert S.match_args({"subject": ""}, {"subject": {"present": True}})[0] is False
    assert S.match_args({"subject": "  "}, {"subject": {"present": False}})[0] is True
    assert S.match_args({"flag": True}, {"flag": {"equals": 1}})[0] is False
    assert S.match_args({"n": "1"}, {"n": {"equals": 1}})[0] is False
    assert S.match_args({"n": 1.0}, {"n": {"equals": 1}})[0] is True
    assert S.match_args({"o": {"a": [1, True]}}, {"o": {"equals": {"a": [1, True]}}})[0] is True
    assert S.match_args({"o": {"a": [1, 1]}}, {"o": {"equals": {"a": [1, True]}}})[0] is False


def test_parse_errors_counted_and_never_scored():
    t = _task("tool", {"tools": ["run_math"]})
    sc = S.score(t, [_perr(0), _c("run_math", gen=1, code="1")], generations=2)
    assert sc["parse_errors"] == 1 and sc["scored_call"] == 1 and sc["pass"] is True
    sc = S.score(t, [_perr(0), _perr(1)], generations=2)
    assert sc["reason"] == "no_call" and sc["parse_errors"] == 2 and sc["choice_ok"] is False


def test_playbook_kind():
    t = _task("playbook", {"skills": ["deck"]}, target="skill:deck")
    assert S.score(t, [_c("get_tool_schema"), _c("skill_invoke", name="deck")])["pass"] is True
    # M2：剧本名不对 = 选错，参数两项不判、不进分母（与 README「选错时都为 null」一致）
    sc = S.score(t, [_c("skill_invoke", name="research")])
    assert sc["choice_ok"] is False and sc["args_ok_first"] is None and sc["args_ok_recovered"] is None
    assert "wrong_choice:skill_invoke(research)" in sc["reason"] and "args:" not in sc["reason"]
    sc = S.score(t, [_c("skill_invoke", ok=False, reason="Unknown skill 'decks'", name="decks")])
    assert sc["choice_ok"] is False and sc["args_ok_first"] is None and "precheck:" not in sc["reason"]
    agg = S.aggregate([{"target": "skill:deck", **S.score(t, [_c("skill_invoke", name="research")])}])
    assert agg["skill:deck"]["args_first_n"] == 0 and agg["skill:deck"]["args_recovered_n"] == 0
    sc = S.score(t, [_c("deck_init", title="x")])
    assert sc["choice_ok"] is False and sc["args_ok_first"] is None


def test_no_tool_kind():
    t = _task("no_tool", {"reply_regex": "[?？]"}, target="prompt:goal-ambiguity")
    assert S.score(t, [], "どの件ですか？")["pass"] is True
    assert S.score(t, [], "了解しました。")["reason"].startswith("reply_regex_miss")
    assert S.score(t, [], "   ")["reason"] == "empty_reply"
    sc = S.score(t, [_c("web_research", query="q")], "どれ？")
    assert sc["choice_ok"] is False and sc["reason"] == "called:web_research"
    assert S.score(t, [_c("update_plan", op="replace")], "どれ？")["pass"] is True


def test_meta_kind():
    t = _task("meta", {"tools": ["remember"], "forbid": ["memory_write"]}, target="remember")
    sc = S.score(t, [_c("get_tool_schema"), _c("remember", note="x")])
    assert sc["pass"] is True and sc["first_pass"] is True and sc["rival_chosen"] is False
    sc = S.score(t, [_c("memory_write", name="a"), _c("remember", note="x")])
    assert sc["choice_ok"] is True and sc["rival_chosen"] is True
    sc = S.score(t, [_c("update_plan", op="replace")])
    assert sc["choice_ok"] is False and sc["reason"].startswith("no_meta_call")
    assert sc["args_ok_first"] is None


def test_task_validation_rejects_malformed_tasks():
    base = {"id": "a", "lang": "zh", "target": "run_math", "kind": "tool", "request": "r",
            "expect": {"tools": ["run_math"]}}
    assert S.task_problems(base) == []
    bad = [dict(base, kind="tools"), dict(base, lang="fr"), dict(base, expect={}),
           dict(base, kind="meta", expect={"tools": ["run_math"]}),
           dict(base, expect={"tools": ["run_math"], "args": {"code": {"contains": "x"}}}),
           dict(base, expect={"tools": ["run_math"], "args": {"code": {"regex": "("}}}),
           dict(base, setup={"files": ["../escape.txt"]}), dict(base, setup={"files": ["/etc/x"]}),
           dict(base, setup={"files": ["./Documents/x"]}), dict(base, setup={"files": ["Documents//x"]}),
           dict(base, setup={"files": ["Documents/"]}), dict(base, setup={"files": {"~/x": "c"}}),
           dict(base, stub={"run_math": "x"}), dict(base, expect={"tools": ["run_math"], "forbids": ["x"]}),
           dict(base, max_steps=0), dict(base, target="has space"),
           dict(base, expect={"tools": ["run_math"], "forbid": ["get_tool_schema"]}),
           dict(base, expect={"tools": ["run_math"], "forbid": ["run_math"]}),
           dict(base, kind="playbook", target="skill:deck",
                expect={"skills": ["deck"], "forbid": ["skill_invoke"]}),
           # m9：tool 的期望写元工具、no_tool 写 forbid / tools、meta 写 args、非 no_tool 写 reply_regex
           dict(base, expect={"tools": ["remember"]}),
           dict(base, kind="no_tool", target="prompt:x", expect={"forbid": ["run_math"]}),
           dict(base, kind="no_tool", target="prompt:x", expect={"tools": ["run_math"]}),
           dict(base, kind="meta", target="remember",
                expect={"tools": ["remember"], "args": {"note": {"present": True}}}),
           dict(base, expect={"tools": ["run_math"], "reply_regex": "x"})]
    for b in bad:
        assert S.task_problems(b), b
    lines = [json.dumps(base), "", "# comment", json.dumps(base)]
    with pytest.raises(ValueError, match="id 重复"):
        S.parse_tasks(lines)
    tasks = S.parse_tasks(lines[:3])
    assert tasks[0]["max_steps"] == S.DEFAULT_MAX_STEPS == 3 and tasks[0]["setup"] == {}


def test_aggregate_counts_denominators_and_error_rows_excluded():
    rows = [{"target": "a", "choice_ok": True, "args_ok_first": True, "args_ok_recovered": True,
             "pass": True, "first_pass": True, "generations": 1},
            {"target": "a", "choice_ok": True, "args_ok_first": False, "args_ok_recovered": True,
             "pass": True, "first_pass": False, "generations": 2, "rival_chosen": False,
             "layer2_skipped": 1},
            {"target": "a", "choice_ok": False, "args_ok_first": None, "args_ok_recovered": None,
             "pass": False, "first_pass": False, "parse_errors": 1, "rival_chosen": True},
            {"target": "a", "error": "boom", "choice_ok": False, "pass": False, "generations": 1},
            {"target": "b", "choice_ok": False, "pass": False, "error": "timeout"}]
    agg = S.aggregate(rows)
    a = agg["a"]
    assert (a["n"], a["choice_ok"], a["args_first"], a["args_first_n"]) == (3, 2, 1, 2)
    assert (a["args_recovered"], a["args_recovered_n"], a["pass"], a["first_pass"]) == (2, 2, 2, 1)
    assert (a["rival"], a["rival_n"], a["errors"], a["layer2_skipped"]) == (1, 2, 1, 1)
    assert a["pass_rate"] == round(2 / 3, 4) and a["generations"] == 4
    assert agg["b"]["n"] == 0 and agg["b"]["errors"] == 1 and agg["b"]["pass_rate"] is None
    assert agg["__overall__"]["n"] == 3 and agg["__overall__"]["errors"] == 2


def test_wrong_choice_distribution_excludes_driver_errors():
    rows = [{"target": "a", "choice_ok": True, "first_call": "x"},
            {"target": "a", "choice_ok": False, "first_call": "y"},
            {"target": "a", "choice_ok": False, "first_call": "y"},
            {"target": "a", "choice_ok": False, "first_call": None},
            {"target": "b", "choice_ok": False, "first_call": None, "error": "boom"}]
    assert S.wrong_choice_distribution(rows) == {"a": [("y", 2), (S.NO_CALL, 1)]}
    assert S.wrong_choice_distribution(rows[:1]) == {}


def test_sample_tasks_cover_all_kinds_and_langs():
    tasks = S.parse_tasks(SAMPLE.read_text(encoding="utf-8").splitlines())
    assert 8 <= len(tasks) <= 12
    assert {t["kind"] for t in tasks} == set(S.KINDS)
    assert {t["lang"] for t in tasks} == set(S.LANGS)
    assert all(t.get("fake") for t in tasks), "样例每条都要带 fake 脚本（干跑用）"
    for t in tasks:   # m1：多候选工具时不写参数匹配器（匹配器不分工具）
        assert not (len(t["expect"].get("tools") or []) > 1 and t["expect"].get("args")), t["id"]


# ---------------- 沙箱外路径（纯函数） ----------------

def test_outside_paths_covers_escapes_and_ignores_free_text(tmp_path):
    root = tmp_path / "sb"
    home = root / "home"
    (home / "docs").mkdir(parents=True)
    (root / "data").mkdir()
    (home / "link-out").symlink_to(tmp_path)              # 沙箱内的软链指向沙箱外
    kw = dict(roots=PC.sandbox_roots(root), home=str(home), cwd=str(root))

    def out(tool, **args):
        return PC.outside_paths(tool, args, **kw)

    assert out("file_extract", path="~/docs/a.txt") == []
    assert out("file_extract", path="docs/../home/docs/a.txt") == []
    assert out("file_extract", path=str(home / "docs" / "a.txt")) == []
    assert out("file_extract", path="file://" + str(home / "docs" / "a%20b.txt")) == []
    for bad in ("/etc/hosts", "//etc/hosts", "~root/.ssh/id_rsa", "../../../../etc/hosts",
                "file:///etc/hosts", "file://otherhost/x", "~/link-out/x", "~/../../x"):
        assert out("file_extract", path=bad) == [bad], bad
    assert out("copy_file", source="~/docs/a", destination="/tmp/x") == ["/tmp/x"]
    assert out("open_path", target="https://example.com/x") == []           # http(s) URL 交给工具自己判
    # 自由文本以 / 开头不算路径；不在表里的工具不查
    assert out("write_file", path="~/docs/a.css", content="/* css */") == []
    assert out("run_shell_command", command="/bin/ls /etc") == []
    assert out("web_research", query="/etc/hosts") == []
    assert out("file_extract", path="") == []


def test_fs_params_table_covers_every_validator():
    """新增带 validate_arguments 的工具必须归入 FS_PARAMS 或 NO_FS_VALIDATORS 之一。"""
    import importlib
    import pkgutil
    import framework.mcp.tools as tools_pkg
    from framework.mcp.base import BaseTool
    found = set()
    for info in pkgutil.iter_modules(tools_pkg.__path__):
        if info.name == "rag_admin":
            continue
        mod = importlib.import_module(f"framework.mcp.tools.{info.name}")
        for _a, obj in inspect.getmembers(mod):
            if (inspect.isclass(obj) and issubclass(obj, BaseTool) and obj is not BaseTool
                    and getattr(obj, "name", "") and "validate_arguments" in obj.__dict__):
                found.add(obj.name)
                if obj.name in PC.FS_PARAMS:
                    props = obj.parameters.get("properties") or {}
                    assert set(PC.FS_PARAMS[obj.name]) <= set(props), obj.name
    assert found == set(PC.FS_PARAMS) | set(PC.NO_FS_VALIDATORS)
    assert not set(PC.FS_PARAMS) & set(PC.NO_FS_VALIDATORS)


# ---------------- 驱动（子进程） ----------------

def _env(tmp):
    env = dict(os.environ)
    env["HOME"] = str(tmp / "real-home")
    env["AGENT_DATA_DIR"] = str(tmp / "real-data")
    env["INFER_REMOTE_HOST"] = FAKE_HOST
    env["HF_HUB_OFFLINE"] = "0"                      # m8：驱动应强制改回 1
    env["PYTHONUNBUFFERED"] = "1"
    (tmp / "real-home").mkdir(exist_ok=True)
    (tmp / "real-data").mkdir(exist_ok=True)
    return env


def _run(args, tmp, timeout=240, expect_rc=0):
    p = subprocess.run([sys.executable, *map(str, args)], cwd=str(BACKEND), env=_env(tmp),
                       capture_output=True, text=True, timeout=timeout)
    assert p.returncode == expect_rc, p.stdout[-3000:] + p.stderr[-3000:]
    return p.stdout


def _rows(out):
    return [json.loads(ln) for ln in (out / "runs.jsonl").read_text(encoding="utf-8").splitlines()]


def _meta(out):
    return json.loads((out / "meta.json").read_text(encoding="utf-8"))


def _write_tasks(path, tasks):
    path.write_text("\n".join(json.dumps(t, ensure_ascii=False) for t in tasks) + "\n", encoding="utf-8")
    return path


def _backend_marks():
    marks = {}
    for name in ("guardrail_events.jsonl", "notes", "sessions", "mail_settings.json",
                 "page_publish.json", "skills"):
        p = BACKEND / name
        marks[name] = (p.stat().st_mtime_ns, p.stat().st_size) if p.exists() else None
    return marks


@pytest.fixture(scope="module")
def dry(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("toolsel-dry")
    before = _backend_marks()
    out = tmp / "out"
    stdout = _run([DRIVER, "--backend", "fake", "--model", GEMMA, "--tasks", SAMPLE,
                   "--sandbox", tmp / "sb", "--out", out], tmp)
    return {"tmp": tmp, "out": out, "stdout": stdout, "before": before, "after": _backend_marks()}


def test_fake_dry_run_writes_complete_consistent_artifacts(dry):
    out = dry["out"]
    for f in ("runs.jsonl", "summary.md", "summary.csv", "meta.json"):
        assert (out / f).is_file(), f
    tasks = S.parse_tasks(SAMPLE.read_text(encoding="utf-8").splitlines())
    rows, meta = _rows(out), _meta(out)
    assert meta["status"] == "complete" and meta["status_reason"] is None
    assert len(rows) == len(tasks) == meta["expected_rows"] == meta["rows_written"] and meta["error_rows"] == 0
    assert all(r.get("pass") is True and "error" not in r for r in rows), \
        [(r["task_id"], r.get("reason"), r.get("error")) for r in rows if not r.get("pass")]
    with (out / "summary.csv").open(encoding="utf-8") as f:
        overall = [r for r in csv.DictReader(f) if r["group"] == "overall"][0]
    agg = S.aggregate(rows)["__overall__"]
    assert int(overall["n"]) == agg["n"] and int(overall["pass"]) == agg["pass"]
    assert int(overall["args_first_n"]) == sum(1 for t in tasks if t["kind"] in ("tool", "playbook"))
    assert int(overall["first_pass"]) == agg["n"] - 1          # 样例里只有提醒那条是「打回 → 重发」
    assert int(overall["rival_n"]) == sum(1 for t in tasks if t["expect"].get("forbid"))
    assert int(overall["lookups_before"]) == 0 and all(r["lookups_before"] == 0 for r in rows)
    md = (out / "summary.md").read_text(encoding="utf-8")
    assert "**overall**" in md and "首发即过" in md and "## 选错时选了什么" in md and "status =" not in md
    assert "前置查找" in md
    # meta：生产形态的事实与版本判定
    assert meta["tool_schema_mode_effective"] == "catalog" and meta["dialect"] == "gemma4"
    assert meta["n_tools"] == 63 and "page" in meta["skills"] and len(meta["skills"]) == 6
    assert meta["availability"]["send_email"] is True and meta["decl_self_consistent"] is True
    assert meta["network_attempts"] == 0 and meta["run_timeout_s"] == 300.0
    th = meta["text_hashes"]
    assert len(th["tools"]) == 67 and set(th["skills"]) == set(meta["skills"])
    assert set(RAG_ADMIN_NAMES) <= set(th["tools"]) and all(th["tools"][n]["catalog"] for n in RAG_ADMIN_NAMES)
    assert th["tools"]["send_email"]["full"] and th["tools"]["send_email"]["catalog"]
    assert "catalog" not in th["tools"]["update_plan"] and th["dialect"]["tool_block_shell"]
    assert len(th["aggregate"]) == 64 and len(meta["code_hashes"]["aggregate"]) == 64
    assert all(meta["code_hashes"]["files"].values())
    assert meta["git_head"] and isinstance(meta["git_dirty"], bool) and len(meta["git_diff_sha256"]) == 64
    assert meta["tasks_file"] == "benchmarks/context_economy/toolsel/tasks/sample.jsonl"
    if meta["prefix_token_counter"] != "unavailable":
        # 六份剧本比 ledger 口径（五份）多 page 的清单行，另多 rag_admin 7 行目录；量级与 ledger A 级（~6.2K）相同
        assert 3000 < meta["prefix_tokens_ledger_basis"] < meta["prefix_tokens"] < 12000


def test_fake_run_records_calls_precheck_recovery_and_early_stop(dry):
    rows = {r["task_id"]: r for r in _rows(dry["out"])}
    mail = rows["ja-mail-tanaka"]
    assert [c["name"] for c in mail["calls"]] == ["get_tool_schema", "send_email"]
    assert mail["generations"] == 2 and mail["stopped"] == "decided" and mail["scored_call"] == 1
    assert mail["calls"][1]["precheck_ok"] is True and mail["calls"][1]["approval"]["pinned"] is True
    assert mail["routed_at_start"] == [] and "send_email" in mail["routed_offline"]
    assert mail["gens"][0]["prompt_tokens"] is None          # fake 没有引擎 usage：留空
    rem = rows["zh-reminder-call"]                           # 猜参数 → 打回 → 重发
    assert rem["args_ok_first"] is False and rem["args_ok_recovered"] is True and rem["pass"] is True
    assert rem["first_pass"] is False and rem["generations"] == 2 and rem["stopped"] == "decided"
    thanks = rows["en-thanks"]
    assert thanks["calls"] == [] and thanks["final_text"] and thanks["turn_status"] == "success"
    plan = rows["ja-moving-plan"]
    assert plan["calls"][0]["name"] == "update_plan" and plan["calls"][0]["precheck_ok"] is None


def test_isolation_real_home_and_data_root_untouched(dry):
    tmp = dry["tmp"]
    assert list((tmp / "real-home").iterdir()) == []
    assert list((tmp / "real-data").iterdir()) == []
    assert dry["before"] == dry["after"], "backend/ 下的数据文件被改动了"
    sb = tmp / "sb"
    assert (sb / "data" / "mail_settings.json").is_file() and any((sb / "data" / "sessions").iterdir())
    contacts = json.loads((sb / "data" / "mail_settings.json").read_text(encoding="utf-8"))["contacts"]
    assert all(c["address"].endswith("@example.com") for c in contacts)
    assert not (sb / "data" / "api_tools").exists()               # 没有密钥文件被写出


def _assert_no_private_strings(out_dir, tmp):
    needles = {str(tmp / "real-home"), str(tmp / "sb"), os.path.realpath(tmp / "sb"), FAKE_HOST,
               str(Path.home()), pwd.getpwuid(os.getuid()).pw_dir, str(REPO)}
    for f in out_dir.iterdir():
        text = f.read_text(encoding="utf-8", errors="replace")
        for n in needles:
            assert n not in text, f"{f.name} 里出现了 {n!r}"


def test_artifacts_contain_no_private_strings(dry):
    files = {f.name for f in dry["out"].iterdir()}
    assert {"runs.jsonl", "meta.json", "summary.md", "summary.csv"} <= files
    _assert_no_private_strings(dry["out"], dry["tmp"])


NEG_TASKS = [
    {"id": "neg-mail-unknown", "lang": "en", "target": "send_email", "kind": "tool",
     "request": "Email bob about lunch.", "expect": {"tools": ["send_email"]},
     "fake": [{"calls": [{"name": "send_email", "arguments": {
         "to": "bob@elsewhere.example.org", "subject": "Lunch", "body": "Noon?"}}]}]},
    {"id": "neg-mail-recover", "lang": "ja", "target": "send_email", "kind": "tool",
     "request": "田中さんにメールして", "expect": {"tools": ["send_email"]},
     "fake": [{"calls": [{"name": "send_email", "arguments": {"to": "Tanaka-san", "subject": "s", "body": "b"}}]},
              {"calls": [{"name": "send_email", "arguments": {"to": "田中", "subject": "s", "body": "b"}}]}]},
    {"id": "neg-due-format", "lang": "zh", "target": "reminder_add", "kind": "tool",
     "request": "明天提醒我交报告", "expect": {"tools": ["reminder_add"]},
     "fake": [{"calls": [{"name": "reminder_add", "arguments": {"title": "交报告", "due": "明天"}}]}]},
    {"id": "neg-missing-arg", "lang": "zh", "target": "run_math", "kind": "tool",
     "request": "算一下", "expect": {"tools": ["run_math"]},
     "fake": [{"calls": [{"name": "run_math", "arguments": {"expr": "1+1"}}]}]},
    {"id": "neg-max-steps", "lang": "ja", "target": "send_email", "kind": "tool",
     # 第七轮：只含 get_tool_schema 的那次生成免费（不占 max_steps），max_steps 2 → 1 才仍在解析失败那次截停
     "request": "メールして", "expect": {"tools": ["send_email"]}, "max_steps": 1,
     "fake": [{"calls": [{"name": "get_tool_schema", "arguments": {"names": ["send_email"]}}]},
              {"parse_error": "call:send_email{to:"},
              {"calls": [{"name": "send_email", "arguments": {"to": "田中", "subject": "s", "body": "b"}}]}]},
    {"id": "neg-outside-path", "lang": "en", "target": "write_file", "kind": "tool",
     "request": "Save a note.", "expect": {"tools": ["write_file"]},
     "fake": [{"calls": [{"name": "write_file", "arguments": {
         "path": "/nonexistent-toolsel-probe/note.txt", "content": "x"}}]}]},
    {"id": "neg-free-text", "lang": "en", "target": "write_file", "kind": "tool",
     "request": "Save the stylesheet.", "expect": {"tools": ["write_file"]},
     "fake": [{"calls": [{"name": "write_file", "arguments": {"path": "~/site/a.css", "content": "/* css */"}}]}]},
    {"id": "neg-no-tool-called", "lang": "en", "target": "prompt:simple-answer", "kind": "no_tool",
     "request": "Hi!", "fake": [{"calls": [{"name": "web_research", "arguments": {"query": "hi"}}]}]},
    {"id": "neg-skill-unknown", "lang": "ja", "target": "skill:deck", "kind": "playbook",
     "request": "スライド作って", "expect": {"skills": ["deck"]},
     "fake": [{"calls": [{"name": "skill_invoke", "arguments": {"name": "slides"}}]}]},
    {"id": "neg-rival", "lang": "ja", "target": "send_email_rival", "kind": "tool",
     "request": "田中さんにメールして", "expect": {"tools": ["send_email"], "forbid": ["run_applescript"]},
     "fake": [{"calls": [{"name": "run_applescript", "arguments": {"script": "tell application Mail to activate"}}]}]},
]


@pytest.fixture(scope="module")
def neg(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("toolsel-neg")
    tasks = _write_tasks(tmp / "neg.jsonl", NEG_TASKS)
    out = tmp / "out"
    _run([DRIVER, "--backend", "fake", "--model", QWEN, "--tasks", tasks, "--sandbox", tmp / "sb",
          "--out", out], tmp)
    return {"tmp": tmp, "out": out, "rows": {r["task_id"]: r for r in _rows(out)}}


def test_fake_negative_cases_hit_production_precheck(neg):
    r = neg["rows"]
    assert all("error" not in x for x in r.values()), {k: x.get("error") for k, x in r.items()}
    m = r["neg-mail-unknown"]
    assert m["choice_ok"] is True and m["args_ok_first"] is False and m["args_ok_recovered"] is False
    assert "not a registered mail contact" in m["calls"][0]["precheck_reason"] and m["pass"] is False
    rc = r["neg-mail-recover"]
    assert [c["precheck_ok"] for c in rc["calls"]] == [False, True]
    assert rc["args_ok_recovered"] is True and rc["pass"] is True and rc["first_pass"] is False
    d = r["neg-due-format"]
    assert d["args_ok_first"] is False and "'due'" in d["calls"][0]["precheck_reason"]
    a = r["neg-missing-arg"]
    assert "missing required argument(s): 'code'" in a["calls"][0]["precheck_reason"]
    s = r["neg-max-steps"]
    assert s["generations"] == 2 and s["stopped"] == "max_steps" and s["reason"] == "no_call"
    assert s["parse_errors"] == 1 and s["free_gens"] == 1 and [g["free"] for g in s["gens"]] == [True, False]
    o = r["neg-outside-path"]
    assert o["calls"][0]["layer2_skipped"] == ["/nonexistent-toolsel-probe/note.txt"]
    assert o["calls"][0]["approval"] is None and o["layer2_skipped"] == 1 and o["pass"] is True
    assert o["scored_layer2_skipped"] is True                       # m2：标记，不改判定
    ft = r["neg-free-text"]
    assert "layer2_skipped" not in ft["calls"][0] and ft["layer2_skipped"] == 0
    assert ft["scored_layer2_skipped"] is False and all(x["discarded_calls"] == 0 for x in r.values())
    assert r["neg-no-tool-called"]["reason"] == "called:web_research"
    k = r["neg-skill-unknown"]
    assert k["choice_ok"] is False and k["args_ok_first"] is None          # M2：选错不判参数
    assert "Unknown skill" in k["calls"][0]["precheck_reason"]
    rv = r["neg-rival"]
    assert rv["first_call"] == "run_applescript" and rv["rival_chosen"] is True and rv["choice_ok"] is False
    md = (neg["out"] / "summary.md").read_text(encoding="utf-8")
    assert "- `send_email_rival`（1/1 次选错）：run_applescript ×1" in md
    assert "(没有调用工具) ×1" in md          # neg-max-steps：两次生成都没有实质调用
    meta = _meta(neg["out"])
    assert meta["dialect"] == "qwen35" and meta["status"] == "complete"
    with (neg["out"] / "summary.csv").open(encoding="utf-8") as f:
        overall = [x for x in csv.DictReader(f) if x["group"] == "overall"][0]
    assert int(overall["layer2_skipped"]) == 1 and int(overall["layer2_scored"]) == 1
    assert "args 未经第 2 层" in md
    assert list((neg["tmp"] / "real-home").iterdir()) == []
    _assert_no_private_strings(neg["out"], neg["tmp"])


BAD_NOTE = {"notes": [{"name": "Not A Slug", "type": "user", "description": "d"}]}


def test_driver_exceptions_abort_after_consecutive_limit(tmp_path):
    tasks = [{"id": f"boom-{i}", "lang": "en", "target": "run_math", "kind": "tool", "request": "x",
              "expect": {"tools": ["run_math"]}, "setup": BAD_NOTE} for i in range(3)]
    out = tmp_path / "out"
    _run([DRIVER, "--backend", "fake", "--tasks", _write_tasks(tmp_path / "t.jsonl", tasks),
          "--sandbox", tmp_path / "sb", "--out", out, "--max-consecutive-errors", "2"], tmp_path,
         expect_rc=3)
    meta, rows = _meta(out), _rows(out)
    assert meta["status"] == "aborted" and "连续 2 次" in meta["status_reason"]
    assert meta["rows_written"] == len(rows) == 2 and meta["expected_rows"] == 3 and meta["error_rows"] == 2
    assert all(r["error_kind"] == "exception" and "ValueError" in r["error"] for r in rows)
    assert all(r["lookups_before"] == 0 for r in rows)                # _error_row 路径（rec 未建）
    md = (out / "summary.md").read_text(encoding="utf-8")
    assert "status = aborted" in md and "## 驱动异常 / 超时" in md
    with (out / "summary.csv").open(encoding="utf-8") as f:
        overall = [x for x in csv.DictReader(f) if x["group"] == "overall"][0]
    assert int(overall["errors"]) == 2 and int(overall["n"]) == 0
    _assert_no_private_strings(out, tmp_path)


def test_timeout_rows_are_driver_errors_and_compare_refuses(tmp_path, dry):
    task = [{"id": "slow", "lang": "en", "target": "run_math", "kind": "tool", "request": "x",
             "expect": {"tools": ["run_math"]},
             "fake": [{"calls": [{"name": "run_math", "arguments": {"code": "1"}}]}]}]
    out = tmp_path / "out"
    _run([DRIVER, "--backend", "fake", "--tasks", _write_tasks(tmp_path / "t.jsonl", task),
          "--sandbox", tmp_path / "sb", "--out", out, "--fake-delay", "2", "--run-timeout", "0.3"],
         tmp_path)
    meta, rows = _meta(out), _rows(out)
    assert meta["status"] == "complete" and meta["error_rows"] == 1
    assert rows[0]["error_kind"] == "timeout" and rows[0]["pass"] is False
    p = subprocess.run([sys.executable, str(COMPARE), str(dry["out"]), str(out)], capture_output=True,
                       text=True, timeout=60, cwd=str(BACKEND))
    assert p.returncode == 2 and "拒绝对比" in p.stderr and "驱动异常" in p.stderr and p.stdout == ""
    p = subprocess.run([sys.executable, str(COMPARE), str(dry["out"]), str(out), "--allow-incomplete"],
                       capture_output=True, text=True, timeout=60, cwd=str(BACKEND))
    assert p.returncode == 2 and "两边不可比" in p.stderr and "task_ids" in p.stderr   # 任务集也不同
    p = subprocess.run([sys.executable, str(COMPARE), str(dry["out"]), str(out), "--allow-incomplete",
                        "--force"], capture_output=True, text=True, timeout=60, cwd=str(BACKEND))
    assert p.returncode == 0 and p.stdout.startswith("> ⚠️⚠️")


@pytest.mark.parametrize("sig,code", [(signal.SIGTERM, 143), (signal.SIGINT, 130)])
def test_signal_interrupt_marks_meta_interrupted(tmp_path, sig, code):
    out = tmp_path / "out"
    proc = subprocess.Popen([sys.executable, str(DRIVER), "--backend", "fake", "--tasks", str(SAMPLE),
                             "--reps", "3", "--sandbox", str(tmp_path / "sb"), "--out", str(out),
                             "--fake-delay", "0.4"], cwd=str(BACKEND), env=_env(tmp_path),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            if (out / "runs.jsonl").exists() and (out / "runs.jsonl").read_text(encoding="utf-8").strip():
                break
            if proc.poll() is not None:
                break
            time.sleep(0.2)
        assert proc.poll() is None, proc.stdout.read()[-2000:]
        proc.send_signal(sig)
        rc = proc.wait(timeout=60)
    finally:
        if proc.poll() is None:
            proc.kill()
    assert rc == code
    meta = _meta(out)
    assert meta["status"] == "interrupted" and signal.Signals(sig).name in meta["status_reason"]
    assert 1 <= meta["rows_written"] < meta["expected_rows"]
    assert len(_rows(out)) == meta["rows_written"] and (out / "summary.md").is_file()
    assert "status = interrupted" in (out / "summary.md").read_text(encoding="utf-8")


def test_offline_routing_table(tmp_path):
    out = tmp_path / "routing"
    stdout = _run([DRIVER, "--offline-routing", "--tasks", SAMPLE, "--sandbox", tmp_path / "sb",
                   "--out", out], tmp_path)
    assert "离线路由层" in stdout
    with (out / "routing.csv").open(encoding="utf-8") as f:
        rows = {r["id"]: r for r in csv.DictReader(f)}
    tasks = S.parse_tasks(SAMPLE.read_text(encoding="utf-8").splitlines())
    assert set(rows) == {t["id"] for t in tasks if t["kind"] in ("tool", "playbook")}
    assert rows["zh-math-pow"]["visible_as"] == "run_math=core"
    assert rows["ja-deck-launch"]["visible_as"] == "skill_invoke=core"
    for r in rows.values():
        assert r["hit"] in ("0", "1") and len([x for x in r["routed"].split(";") if x]) <= 6
    assert not (out / "runs.jsonl").exists()
    assert list((tmp_path / "real-home").iterdir()) == []


def test_unknown_lookup_name_is_task_file_error(tmp_path):
    tasks = tmp_path / "t.jsonl"
    _write_tasks(tasks, [{"id": "a", "lang": "zh", "target": "send_email", "kind": "tool", "request": "r",
                          "expect": {"tools": ["send_email"], "lookups": ["memory_read"]}}])
    p = subprocess.run([sys.executable, str(DRIVER), "--estimate", "--model", QWEN, "--tasks", str(tasks),
                        "--sandbox", str(tmp_path / "sb")], cwd=BACKEND, env=_env(tmp_path),
                       capture_output=True, text=True, timeout=240)
    assert p.returncode != 0 and "未知工具 'memory_read'" in p.stdout + p.stderr


def test_fake_run_lookup_receipts_reach_the_model(tmp_path):
    """H1–H3 端到端：前置查找的回执（file_extract 真实内容、get_current_time 当天日期、任务级 stubs）原样进了
    编排层的 tool_result（会话 journal），之后 edit_file 的 old_string 取自读到的内容、判分通过。"""
    import datetime as _dt
    task = {"id": "e2e", "lang": "zh", "target": "edit_file", "kind": "tool", "request": "把计划改一下",
            "expect": {"tools": ["edit_file"], "lookups": ["file_extract", "get_current_time", "schedule_list",
                                                           "list_dir"]},
            "setup": {"files": {"Documents/周报.md": "# 周报\n下周计划：完成登录页面\n"}},
            "stubs": {"schedule_list": "STUB-RECEIPT-7f3a"}, "max_steps": 4,
            "fake": [{"calls": [{"name": "file_extract", "arguments": {"path": "~/Documents/周报.md"}},
                                {"name": "get_current_time", "arguments": {}},
                                {"name": "schedule_list", "arguments": {}},
                                {"name": "list_dir", "arguments": {"path": "~/Documents"}}]},
                     {"calls": [{"name": "edit_file", "arguments": {"path": "~/Documents/周报.md",
                                                                     "old_string": "完成登录页面",
                                                                     "new_string": "完成注册页面"}}]}]}
    out, sb = tmp_path / "out", tmp_path / "sb"
    _run([DRIVER, "--backend", "fake", "--tasks", _write_tasks(tmp_path / "t.jsonl", [task]), "--sandbox", sb,
          "--out", out], tmp_path)
    row = _rows(out)[0]
    assert row["pass"] is True and row["lookups_before"] == 4 and row["scored_call"] == 4
    assert _meta(out)["stub_impl"] == "toolsel-fixed-v9"
    results = {}
    for j in (sb / "data" / "sessions").glob("*/journal.jsonl"):
        for ln in j.read_text(encoding="utf-8").splitlines():
            ev = json.loads(ln)
            if ev.get("type") == "tool_result":
                results[ev["data"]["name"]] = ev["data"]["response"]
    assert results["file_extract"] == "[周报.md lines 1-2 of 2]\n    1 | # 周报\n    2 | 下周计划：完成登录页面"
    assert results["get_current_time"].startswith(_dt.datetime.now().strftime("%Y-%m-%d"))
    assert results["schedule_list"] == "STUB-RECEIPT-7f3a"
    # M4：list_dir 回执是生产格式（首行展开后的沙箱目录、单层条目），列的是 setup 建出的真实文件
    head, *entries = results["list_dir"].splitlines()
    assert head.endswith("/home/Documents  (1 entries)") and len(entries) == 1 and entries[0].endswith("  周报.md")


V1 = TOOLSEL / "tasks" / "v1.jsonl"
GEN = TOOLSEL / "tasks" / "gen"


def test_v1_is_regenerated_byte_for_byte_and_ideal_answers_pass(tmp_path):
    """v1.jsonl 的唯一出处是 gen_v1.py（重新生成须逐字节相同）；两份理想答案（规范写法 + 第二种正确写法）在 fake
    后端逐条 PASS——判据接受正确调用，且不止一种写法。"""
    out = tmp_path / "v1.jsonl"
    subprocess.run([sys.executable, str(GEN / "gen_v1.py"), str(out)], check=True, capture_output=True,
                   cwd=str(tmp_path), timeout=60)
    assert out.read_bytes() == V1.read_bytes()
    tasks = S.parse_tasks(V1.read_text(encoding="utf-8").splitlines())
    assert all(t["kind"] in ("tool", "playbook", "no_tool") for t in tasks if t["expect"].get("lookups"))
    assert all(set(t["stubs"]) <= set(t["expect"]["lookups"]) for t in tasks if t.get("stubs"))
    for variant in ("canonical", "alt"):
        fake = tmp_path / f"ideal-{variant}.jsonl"
        subprocess.run([sys.executable, str(GEN / "ideal.py"), str(V1), str(fake), "--variant", variant],
                       check=True, capture_output=True, timeout=60)
        run_out = tmp_path / f"out-{variant}"
        _run([DRIVER, "--backend", "fake", "--tasks", fake, "--sandbox", tmp_path / f"sb-{variant}",
              "--out", run_out], tmp_path, timeout=600)
        rows = _rows(run_out)
        assert len(rows) == len(fake.read_text(encoding="utf-8").splitlines())
        bad = [(r["task_id"], r.get("reason"), r.get("error")) for r in rows if not r.get("pass")]
        assert not bad, bad
        if variant == "alt":
            ids = {r["task_id"] for r in rows}
            assert {"list_dir.zh.1", "calendar_add.zh.1", "send_email.zh.1", "edit_file.zh.1",
                    "skill:deck.en.1", "prompt:goal-ambiguity.ja.1", "schedule_create.ja.1",
                    "notify_user.en.1", "register_skill.ja.1", "schedule_update.en.1",
                    "code_explore.en.1", "prompt:apply-code-fix.zh.1", "run_applescript.zh.1",
                    "get_location.zh.1"} <= ids
            assert all(r["lookups_before"] >= 1 for r in rows
                       if r["task_id"].startswith(("prompt:apply-code-fix", "get_location", "run_applescript")))
            assert all(r["first_call"] == "deck_init" for r in rows if r["task_id"].startswith("skill:deck"))
            assert all(r["lookups_before"] >= 1 for r in rows if r["task_id"].startswith("send_email"))


def test_v1_apply_code_fix_shell_is_a_lookup_not_a_pass():
    """第四轮：apply-code-fix 只认 edit_file / write_file；shell（cat 或 sed -i）是前置查询，之后没有改文件调用 = no_call。"""
    tasks = {t["id"]: t for t in S.parse_tasks(V1.read_text(encoding="utf-8").splitlines())}
    t = tasks["prompt:apply-code-fix.zh.1"]
    cat = _c("run_shell_command", command="cat ~/projects/calc/main.py")
    sc = S.score(t, [cat])
    assert sc["pass"] is False and sc["reason"] == "no_call" and sc["lookups_before"] == 1
    assert not S.decided(t, [cat])
    sc = S.score(t, [cat, _c("edit_file", gen=1, path="~/projects/calc/main.py", old_string="a", new_string="b")])
    assert sc["pass"] is True and sc["first_call"] == "edit_file" and sc["lookups_before"] == 1
    assert [t["kind"] for i, t in tasks.items() if i.startswith("update_plan.")] == ["meta"] * 3


@pytest.mark.parametrize("model,dialect", [(GEMMA, "gemma4"), (QWEN, "qwen35")])
def test_estimate_prints_bound_and_prefix_tokens(tmp_path, model, dialect):
    stdout = _run([DRIVER, "--estimate", "--reps", "3", "--model", model, "--tasks", SAMPLE,
                   "--sandbox", tmp_path / "sb"], tmp_path)
    tasks = S.parse_tasks(SAMPLE.read_text(encoding="utf-8").splitlines())
    bound = sum(t["max_steps"] + S.FREE_META_GENS for t in tasks) * 3          # 第七轮：每条运行另有 3 次免费生成
    assert f"（{dialect}）" in stdout and f"主会话生成次数上限 {bound}" in stdout
    assert "每次生成的固定前缀" in stdout


# ---------------- 对比 ----------------

def _cmp(*args):
    return subprocess.run([sys.executable, str(COMPARE), *map(str, args)], capture_output=True,
                          text=True, timeout=60, cwd=str(BACKEND))


def _seeded_copy(src, dst, seed):
    """dry 产物的副本，每行改成「种子已发送」、seed×1000+rep（fake 后端本身不发种子：sampling_seed_sent 为假）。"""
    shutil.copytree(src, dst)
    rows = _rows(dst)
    for r in rows:
        r["seed"], r["sampling_seed_sent"] = seed * 1000 + r["rep"], True
    (dst / "runs.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
                                    encoding="utf-8")
    meta = _meta(dst)
    meta["seed"] = seed
    (dst / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return dst


def test_compare_same_version_same_seeds_is_reproduction_not_noise(dry, tmp_path):
    """第五轮：同版本两批逐运行种子全同 = 同种子复现：只报逐行一致 / 不一致，不出噪声段。"""
    a, b = _seeded_copy(dry["out"], tmp_path / "a", 0), _seeded_copy(dry["out"], tmp_path / "b", 0)
    p = _cmp(a, b, "--out", tmp_path / "c.md")
    assert p.returncode == 0, p.stderr
    assert "同一版本" in p.stdout and "| **overall** |" in p.stdout and "## 噪声幅度" not in p.stdout
    n = len(_rows(dry["out"]))
    assert "## 同种子复现" in p.stdout and f"逐行一致 {n} 行，不一致 0 行" in p.stdout
    assert "不能当噪声幅度" in p.stdout and "√2" not in p.stdout and "## rep 间差异" in p.stdout
    assert (tmp_path / "c.md").read_text(encoding="utf-8").strip() == p.stdout.strip()
    # fake 后端的原产物：sampling_seed_sent 为假 = 种子没进请求，无法确认，不出噪声结论
    p = _cmp(dry["out"], dry["out"])
    assert p.returncode == 0 and "## 种子无法确认" in p.stdout and "## 噪声幅度" not in p.stdout
    assert "同种子复现" not in p.stdout


def test_compare_same_version_different_seeds_gives_noise_section(dry, tmp_path):
    a, b = _seeded_copy(dry["out"], tmp_path / "a", 0), _seeded_copy(dry["out"], tmp_path / "b", 7)
    p = _cmp(a, b)
    assert p.returncode == 0, p.stderr
    assert "同一版本：噪声测量" in p.stdout and "## 噪声幅度" in p.stdout and "√2" in p.stdout
    assert "同种子复现" not in p.stdout and "seed 不同" in p.stdout


def test_compare_lists_changed_pieces_when_text_differs(dry, tmp_path):
    b = tmp_path / "b"
    shutil.copytree(dry["out"], b)
    meta = _meta(b)
    meta["text_hashes"]["tools"]["send_email"]["full"] = "0" * 64
    meta["text_hashes"]["skills"]["page"] = "1" * 64
    meta["text_hashes"]["aggregate"] = "2" * 64
    (b / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    p = _cmp(dry["out"], b)
    assert p.returncode == 0, p.stderr
    assert "不同版本" in p.stdout and "噪声幅度" not in p.stdout
    assert "文本不同的件（2）：skill:page, tool:send_email:full" in p.stdout
    # 驱动代码不同 = 不可比：拒绝并点名文件；--force 带警告继续、仍点名、不出噪声段
    meta = _meta(dry["out"])
    meta["code_hashes"]["files"]["benchmarks/context_economy/toolsel/scoring.py"] = "3" * 64
    meta["code_hashes"]["aggregate"] = "4" * 64
    (b / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    p = _cmp(dry["out"], b)
    assert p.returncode == 2 and p.stdout == "" and "两边不可比" in p.stderr
    assert "code_hashes（驱动 / 桩 / 判分代码不同：benchmarks/context_economy/toolsel/scoring.py）" in p.stderr
    p = _cmp(dry["out"], b, "--force")
    assert p.returncode == 0 and p.stdout.startswith("> ⚠️⚠️") and "噪声幅度" not in p.stdout
    assert "驱动 / 桩代码不同：benchmarks/context_economy/toolsel/scoring.py" in p.stdout


def test_compare_refuses_incomplete_or_short_runs(dry, tmp_path):
    b = tmp_path / "b"
    shutil.copytree(dry["out"], b)
    lines = (b / "runs.jsonl").read_text(encoding="utf-8").splitlines()
    (b / "runs.jsonl").write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
    p = _cmp(dry["out"], b)
    assert p.returncode == 2 and f"{len(lines) - 1} 行 ≠ 应有 {len(lines)} 行" in p.stderr
    meta = _meta(b)
    meta["status"] = "running"
    (b / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    p = _cmp(b, dry["out"])
    assert p.returncode == 2 and "status = 'running'" in p.stderr


#: 合成产物的 meta：可比性与同一版本要求的字段齐全（compare.COMPARABLE_KEYS / VERSION_KEYS）
SYN_META = {"status": "complete", "model": "m", "revision": None, "backend": "fake",
            "sampling": {"sent": {}}, "gen_kwargs": {"temperature": 0.2}, "reps": 1, "tasks_sha256": "t",
            "stub_impl": "toolsel-fixed-v5", "code_hashes": {"aggregate": "y", "files": {"a.py": "y"}},
            "text_hashes": {"aggregate": "x"}, "prefix_sha256": "p", "agent_cfg_fingerprint": "f",
            "git_head": "h", "git_diff_sha256": "d"}


def _synthetic_run(d, passes, model="m", lookups=None, seed=None):
    """passes: {target: [bool, ...]} → 一个完整、同版本口径的合成产物目录。
    lookups: {target: 每行的 lookups_before}（缺省不写该字段，同旧产物）。seed：给了就在每行写 seed×1000+rep。"""
    d.mkdir()
    rows = [{"task_id": f"{t}-{i}", "target": t, "kind": "no_tool", "rep": 0, "choice_ok": ok,
             "pass": ok, "first_pass": ok, "args_ok_first": None, "args_ok_recovered": None,
             **({"lookups_before": (lookups or {})[t][i]} if t in (lookups or {}) else {}),
             **({"seed": seed * 1000} if seed is not None else {})}
            for t, oks in passes.items() for i, ok in enumerate(oks)]
    (d / "runs.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    meta = dict(SYN_META, expected_rows=len(rows), model=model,
                task_ids=sorted({r["task_id"] for r in rows}))
    (d / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return d


def test_compare_noise_numbers(tmp_path):
    a = CMP.load(_synthetic_run(tmp_path / "a", {"p": [True] * 4, "q": [True, True, False, False]}, seed=0))
    b = CMP.load(_synthetic_run(tmp_path / "b", {"p": [True, True, True, False], "q": [True] * 4}, seed=1))
    ns = CMP.noise_stats(a["agg"], b["agg"], ["p", "q"])
    assert ns["max_abs"] == pytest.approx(0.5) and ns["mean_abs"] == pytest.approx(0.375)
    assert ns["overall_delta"] == pytest.approx(0.125) and ns["n"] == 8
    p = 13 / 16
    assert ns["se_diff"] == pytest.approx((2 * p * (1 - p) / 8) ** 0.5)
    rc, text = CMP.compare(a, b)
    assert rc == 0 and "同一版本" in text and "最大 50 个百分点" in text


def test_compare_table_has_lookups_column(tmp_path):
    a = CMP.load(_synthetic_run(tmp_path / "a", {"p": [True, True], "q": [True]},
                                lookups={"p": [2, 1], "q": [0]}))
    b = CMP.load(_synthetic_run(tmp_path / "b", {"p": [True, True], "q": [True]},
                                lookups={"p": [0, 1]}))               # q 缺字段（旧产物）按 0
    rc, text = CMP.compare(a, b)
    assert rc == 0
    lines = text.splitlines()
    head = next(ln for ln in lines if ln.startswith("| target |"))
    cols = [c.strip() for c in head.strip("|").split("|")]
    assert "前置查找 A/B" in cols
    k = cols.index("前置查找 A/B")

    def cell(label):
        row = next(ln for ln in lines if ln.startswith(f"| {label} |"))
        cells = [c.strip() for c in row.strip("|").split("|")]
        assert len(cells) == len(cols), row
        return cells[k]

    assert cell("`p`") == "3/1" and cell("`q`") == "0/0" and cell("**overall**") == "3/1"


# ---------------- 标准输出脱敏 ----------------

def _assert_host_redacted(p):
    both = p.stdout + p.stderr
    assert FAKE_HOST not in both, both[-2000:]
    assert "<infer_remote_host>" in both, both[-2000:]


def test_driver_systemexit_text_is_redacted(tmp_path):
    """驱动经手的 SystemExit 文本（这里是 resolve_repo 的「不在注册表」）先脱敏再打印。"""
    p = subprocess.run([sys.executable, str(DRIVER), "--estimate", "--model", FAKE_HOST, "--tasks", str(SAMPLE),
                        "--sandbox", str(tmp_path / "sb")], cwd=BACKEND, env=_env(tmp_path),
                       capture_output=True, text=True, timeout=240)
    assert p.returncode != 0 and "不在注册表" in p.stderr, p.stderr[-2000:]
    _assert_host_redacted(p)


def test_driver_uncaught_exception_text_is_redacted(tmp_path):
    """未接住的异常（这里在装配期注入一个带主机名的连接错误）：脱敏后的异常文本与 traceback 写 stderr，退出码 3。"""
    code = ("import importlib.util, sys\n"
            f"spec = importlib.util.spec_from_file_location('toolsel_driver_c', {str(DRIVER)!r})\n"
            "m = importlib.util.module_from_spec(spec); sys.modules[spec.name] = m\n"
            "spec.loader.exec_module(m)\n"
            "def boom(_sb):\n"
            f"    raise ConnectionError('cannot reach http://{FAKE_HOST}:14161/health')\n"
            "m.build_world = boom\n"
            f"sys.exit(m.main(['--estimate', '--model', {QWEN!r}, '--tasks', {str(SAMPLE)!r},"
            f" '--sandbox', {str(tmp_path / 'sb')!r}]))\n")
    p = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, env=_env(tmp_path), capture_output=True,
                       text=True, timeout=240)
    assert p.returncode == RT.EXIT_ABORTED, p.stdout[-2000:] + p.stderr[-2000:]
    assert "ConnectionError" in p.stderr and "Traceback" in p.stderr
    _assert_host_redacted(p)


# ---------------- 第三轮（一审 M1–M4、m1–m11） ----------------

def test_rival_after_rejection_blocks_recovery():
    """m3：首发被打回后、定案前改走了对手（forbid）→ rival_chosen、不算恢复、此刻即定案；别的非对手调用不定案。"""
    t = _task("tool", {"tools": ["send_email"], "forbid": ["run_applescript"]})
    rej = _c("send_email", ok=False, to="bob")
    good = _c("send_email", gen=2, to="田中", subject="s", body="b")
    calls = [rej, _c("run_applescript", gen=1, script="x"), good]
    assert S.decided(t, calls[:2])
    sc = S.score(t, calls)
    assert sc["choice_ok"] is True and sc["rival_chosen"] is True and sc["pass"] is False
    assert sc["args_ok_recovered"] is False and sc["recovered_call"] is None
    assert "rival_after_rejection:run_applescript" in sc["reason"]
    calls = [rej, _c("run_math", gen=1, code="1"), good]
    assert not S.decided(t, calls[:2])
    sc = S.score(t, calls)
    assert sc["pass"] is True and sc["rival_chosen"] is False and sc["recovered_call"] == 2
    sc = S.score(t, [rej, good, _c("run_applescript", gen=3, script="x")])     # 判定点之后的对手不算
    assert sc["pass"] is True and sc["rival_chosen"] is False


def test_recovery_by_switching_to_other_expected_tool():
    """m3：expect.tools=[A,B]，A 被打回后改用 B 且 B 过预检与匹配器 → 算恢复；B 也被打回则继续等。"""
    t = _task("tool", {"tools": ["list_dir", "run_shell_command"]})
    rej = _c("list_dir", ok=False, reason="Invalid arguments: 'path'")
    sh = _c("run_shell_command", gen=1, command="ls ~/Downloads")
    assert not S.decided(t, [rej]) and S.decided(t, [rej, sh])
    sc = S.score(t, [rej, sh])
    assert sc["pass"] is True and sc["first_pass"] is False and sc["recovered_call"] == 1
    assert "recovered:run_shell_command" in sc["reason"]
    assert not S.decided(t, [rej, _c("run_shell_command", gen=1, ok=False, command="ls")])


def test_meta_rival_only_up_to_decision_point():
    """m4：meta 的 first_call / rival_chosen 只看目标元工具及之前（first_call 照记先动的那件）；update_plan 任务里
    先动手判负（acted_before_plan），remember / complete_step 不扣分（complete_step 要先做完那一步，见 README）。"""
    t = _task("meta", {"tools": ["update_plan"], "forbid": ["run_shell_command"]}, target="update_plan")
    sc = S.score(t, [_c("update_plan", op="replace"), _c("run_shell_command", gen=1, command="ls")])
    assert sc["pass"] is True and sc["first_call"] is None and sc["rival_chosen"] is False
    # 第五轮：只读 shell（ls）不算动手，先动手要用会改东西的命令
    sc = S.score(t, [_c("run_shell_command", command="cp a b"), _c("update_plan", gen=1, op="replace")])
    assert sc["pass"] is False and sc["first_call"] == "run_shell_command" and sc["rival_chosen"] is True
    sc = S.score(t, [_c("run_shell_command", command="ls"), _c("update_plan", gen=1, op="replace")])
    assert sc["pass"] is True and sc["first_call"] is None and sc["rival_chosen"] is False
    r = _task("meta", {"tools": ["remember"], "forbid": ["memory_write"]}, target="remember")
    sc = S.score(r, [_c("remember", note="x"), _c("memory_write", gen=1, name="a")])
    assert sc["first_call"] == "remember" and sc["rival_chosen"] is False


PLAN = {"tools": ["update_plan"]}


def test_update_plan_task_plan_then_act_passes():
    t = _task("meta", PLAN, target="update_plan")
    sc = S.score(t, [_c("get_tool_schema"), _c("update_plan", gen=1, op="replace"),
                     _c("run_shell_command", gen=2, command="ls")])
    assert sc["pass"] is True and sc["choice_ok"] is True and sc["reason"] == "ok"
    assert S.acted_before_plan(t, [_c("update_plan", op="replace"), _c("run_math", gen=1)]) is None


def test_update_plan_task_acting_in_an_earlier_generation_fails():
    """系统提示词与 update_plan 声明：先建计划、再逐步执行。前一次生成先动手、后补计划 → 选错。"""
    t = _task("meta", PLAN, target="update_plan")
    calls = [_c("get_tool_schema"), _c("list_dir", path="~"), _c("update_plan", gen=1, op="replace")]
    sc = S.score(t, calls)
    assert sc["choice_ok"] is False and sc["pass"] is False and sc["first_pass"] is False
    assert sc["reason"] == "acted_before_plan:list_dir" and sc["scored_call"] == 2
    assert S.acted_before_plan(t, calls) == 1
    # decided：前一次生成已先动手，计划只会出现在更晚的生成 → 判负已定，即刻结束
    assert S.decided(t, calls[:2]) is True
    assert S.decided(t, [_c("get_tool_schema"), _perr()]) is False      # 只有取声明 / 解析失败：未定


def test_update_plan_task_parallel_in_same_generation_passes():
    """与 update_plan 同一次生成并行发出的实质调用不算先动手，不看批内顺序。"""
    t = _task("meta", PLAN, target="update_plan")
    for calls in ([_c("run_math", code="1"), _c("update_plan", op="replace")],
                  [_c("update_plan", gen=1, op="replace"), _c("run_math", gen=1, code="1")],
                  [_c("get_tool_schema"), _c("run_math", gen=1, code="1"), _c("update_plan", gen=1, op="replace")]):
        sc = S.score(t, calls)
        assert sc["pass"] is True and sc["reason"] == "ok", calls
        assert S.decided(t, calls) is True and S.acted_before_plan(t, calls) is None


def test_remember_and_complete_step_tasks_unaffected_by_plan_rule():
    r = _task("meta", {"tools": ["remember"]}, target="remember")
    calls = [_c("run_math", code="1"), _c("remember", gen=1, note="x")]
    assert S.score(r, calls)["pass"] is True and S.acted_before_plan(r, calls) is None
    assert S.decided(r, calls[:1]) is False
    cs = _task("meta", {"tools": ["complete_step"]}, target="complete_step")
    calls = [_c("run_math", code="1"), _c("update_plan", gen=1, op="replace"), _c("complete_step", gen=2, result="x")]
    assert S.score(cs, calls)["pass"] is True and S.decided(cs, calls[:2]) is False


def test_scored_layer2_marker_and_count():
    """m2：判参数用到的调用跳过了第 2 层（沙箱外路径）→ 行上标记、汇总计数，判定不变。"""
    t = _task("tool", {"tools": ["write_file"]})
    out_c = dict(_c("write_file", path="/x/a.txt", content="c"), layer2_skipped=["/x/a.txt"])
    sc = S.score(t, [out_c])
    assert sc["pass"] is True and sc["scored_layer2_skipped"] is True
    assert S.score(t, [_c("write_file", path="~/a.txt", content="c")])["scored_layer2_skipped"] is False
    rej = _c("write_file", ok=False, path="~/a.txt")
    resend = dict(_c("write_file", gen=1, path="/x/a.txt", content="c"), layer2_skipped=["/x/a.txt"])
    sc = S.score(t, [rej, resend])
    assert sc["recovered_call"] == 1 and sc["scored_layer2_skipped"] is True
    assert S.score(t, [dict(_c("edit_file", path="/x"), layer2_skipped=["/x"])])["scored_layer2_skipped"] is False
    rows = [{"target": "w", **S.score(t, [out_c])},
            {"target": "w", **S.score(t, [_c("write_file", path="~/a", content="c")])},
            {"target": "w", "error": "boom", "scored_layer2_skipped": True}]
    assert S.aggregate(rows)["w"]["layer2_scored"] == 1


UK_BASE = {"id": "uk", "lang": "en", "target": "send_email", "kind": "tool", "request": "r",
           "expect": {"tools": ["send_email"]}, "why": "w"}


@pytest.mark.parametrize("bad,fragment", [
    ({"stub": {"rag_search": "x"}}, "未知的顶层字段 ['stub']"),
    ({"expect": {"tools": ["send_email"], "lookup": ["rag_search"]}}, "expect 里有未知的键 ['lookup']"),
    ({"expect": {"tools": ["send_email"], "forbids": ["run_applescript"]}}, "expect 里有未知的键 ['forbids']"),
])
def test_task_rejects_unknown_keys(bad, fragment):
    """m5：拼错的键（lookup / forbids / stub）不再被静默忽略：整份拒载，报错带行号与任务 id。"""
    _rejected(UK_BASE, dict(UK_BASE, id="uk-bad", **bad), fragment)


@pytest.mark.parametrize("f", ["./Documents/x", "Documents//x", "Documents/x/", "Documents/./x", "/abs/x", "~/x",
                               "a/../b"])
def test_setup_files_reject_noncanonical_paths(f):
    """m11：setup.files 只收规范相对路径（file_extract 桩按原串比对，非规范写法会永远读不到）。"""
    base = {"id": "sf", "lang": "en", "target": "run_math", "kind": "tool", "request": "r",
            "expect": {"tools": ["run_math"]}}
    _rejected(base, dict(base, id="sf-bad", setup={"files": [f]}), "setup.files 须为家目录下的规范相对路径")


def test_check_task_names_rejects_unknown_forbid_tools_and_skills():
    """m11：forbid / tools / lookups 的工具名、skills 的剧本名拼错时，驱动启动即拒（带任务 id）。"""
    world = SimpleNamespace(ts=SimpleNamespace(physical=[{"name": n} for n in (
        "send_email", "run_applescript", "skill_invoke", "rag_search")]), skills=["deck", "page"])
    mail = {"id": "ok", "lang": "en", "target": "send_email", "kind": "tool", "request": "r",
            "expect": {"tools": ["send_email"], "forbid": ["run_applescript"], "lookups": ["rag_search"]}}
    RT.check_task_names(S.parse_tasks([json.dumps(mail)]), world)
    pb = {"id": "pb", "lang": "en", "target": "skill:deck", "kind": "playbook", "request": "r",
          "expect": {"skills": ["deck"]}}
    for task, frag in [(dict(mail, id="f1", expect=dict(mail["expect"], forbid=["run_aplescript"])),
                        "未知工具 'run_aplescript'"),
                       (dict(mail, id="f2", expect=dict(mail["expect"], tools=["send_mail"])), "未知工具 'send_mail'"),
                       (dict(mail, id="f3", expect=dict(mail["expect"], lookups=["rag_serch"])), "未知工具 'rag_serch'"),
                       (dict(pb, id="f4", expect={"skills": ["decks"]}), "未知剧本 'decks'")]:
        with pytest.raises(SystemExit) as ei:
            RT.check_task_names(S.parse_tasks([json.dumps(task)]), world)
        assert f"{task['id']}: {frag}" in str(ei.value.code), ei.value.code


def test_production_discard_rules():
    """M3：生产整体丢弃的生成（orchestrator.py:1662-1709）——强制作答里吐了工具调用 / 没正文 / 复读，平时的复读；
    带调用的截断不丢。强制作答 = 编排层传 tools=[]。"""
    call = [{"type": "function", "name": "send_email", "arguments": {}}]
    D = RT.production_discard
    assert D(False, {"tool_calls": call}) is None
    assert D(False, {"tool_calls": call, "truncated": True}) is None
    assert D(False, {"tool_calls": call, "repetition_guard": {"channel": "content"}}) == "repetition_guard"
    assert D(True, {"tool_calls": call, "text": "answer"}) == "forced_answer"
    assert D(True, {"text": "  "}) == "forced_answer"
    assert D(True, {"text": "answer", "repetition_guard": {"channel": "content"}}) == "forced_answer"
    assert D(True, {"text": "answer"}) is None
    assert RT.is_forced_answer({"tools": []}) and not RT.is_forced_answer({"tools": [{"name": "x"}]})
    assert not RT.is_forced_answer({}) and not RT.is_forced_answer({"tools": None})


def test_recorder_drops_calls_of_discarded_generations():
    """M3：Recorder 不记生产丢弃的生成里的调用（不判分），只计 discarded_calls；强制作答的正文即答复。"""
    t = _task("tool", {"tools": ["send_email"]}, max_steps=10)
    rec = RT.Recorder.__new__(RT.Recorder)
    rec.task, rec.core, rec.meta = t, set(), set()
    rec.calls, rec.gens, rec.final_text, rec.discarded_calls, rec.stop_reason = [], [], "", 0, None
    rec._call = lambda gi, c: {"gen": gi, "name": c["name"], "arguments": c.get("arguments"),
                               "parse_error": False, "precheck_ok": True, "precheck_reason": None}
    mail = [{"type": "function", "name": "send_email", "arguments": {"to": "田中"}}]
    rep = {"tool_calls": mail, "text": "", "repetition_guard": {"channel": "content"}}
    assert rec.on_generation([{"name": "x", "parameters": {}}], rep) is False
    assert rec.calls == [] and rec.discarded_calls == 1 and rec.gens[0]["discarded"] == "repetition_guard"
    assert rec.on_generation([], {"tool_calls": mail, "text": ""}, forced=True) is False
    assert rec.calls == [] and rec.discarded_calls == 2 and rec.gens[1]["discarded"] == "forced_answer"
    assert rec.on_generation([], {"text": "答复", "truncated": True}, forced=True) is False
    assert rec.final_text == "答复" and rec.gens[2]["discarded"] is None
    assert rec.on_generation([{"name": "x"}], {"tool_calls": mail, "text": ""}) is True
    assert [c["name"] for c in rec.calls] == ["send_email"] and rec.stop_reason == "decided"


def test_fake_run_repetition_guard_generation_is_not_scored(tmp_path):
    """M3 端到端：复读打断的那次生成里的调用（生产整体丢弃）不判分；之后那次的调用才是第一条实质调用。"""
    task = {"id": "rep", "lang": "zh", "target": "send_email", "kind": "tool", "request": "给田中发封邮件",
            "expect": {"tools": ["send_email"]},
            "fake": [{"calls": [{"name": "send_email", "arguments": {"to": "田中", "subject": "s", "body": "b"}}],
                      "repetition_guard": {"channel": "content"}},
                     {"calls": [{"name": "run_applescript", "arguments": {"script": "tell application \"Mail\""}}]}]}
    out = tmp_path / "out"
    _run([DRIVER, "--backend", "fake", "--tasks", _write_tasks(tmp_path / "t.jsonl", [task]),
          "--sandbox", tmp_path / "sb", "--out", out], tmp_path)
    row = _rows(out)[0]
    assert "error" not in row, row.get("error")
    assert row["discarded_calls"] == 1 and [c["name"] for c in row["calls"]] == ["run_applescript"]
    assert row["first_call"] == "run_applescript" and row["pass"] is False and row["generations"] == 2
    assert row["gens"][0]["discarded"] == "repetition_guard" and row["gens"][1]["discarded"] is None


def test_list_dir_stub_matches_production_execute(tmp_path, monkeypatch):
    """M4：list_dir 桩在沙箱家目录里与生产 ListDirTool.execute 逐字相同（单层、[dir]、不存在 / 是文件的原句）；
    家目录之外回生产「路径不存在」原句，不列任何东西。"""
    from framework.mcp.tools.file_nav import ListDirTool
    home = tmp_path / "home"
    files = ["Downloads/setup.dmg", "Downloads/报价单.xlsx", "Downloads/sub/deep.txt", "Downloads/.hidden"]
    for rel in files:
        (home / rel).parent.mkdir(parents=True, exist_ok=True)
        (home / rel).write_text("x" * 10, encoding="utf-8")
    (tmp_path / "outside").mkdir()
    (tmp_path / "outside" / "secret.txt").write_text("s", encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))

    def stub(**a):
        return RT.fixed_result("list_dir", a, files, home=home)

    for args in ({"path": "~/Downloads"}, {"path": "~/Downloads/"}, {"path": str(home / "Downloads")},
                 {"path": "~"}, {"path": "~/Downloads", "show_hidden": True}, {"path": "~/Nope"},
                 {"path": "~/Downloads/setup.dmg"}):
        assert stub(**args) == ListDirTool().execute(**args), args
    got = stub(path="~/Downloads")
    assert got.splitlines()[0] == f"{home / 'Downloads'}  (3 entries)"
    assert "  [dir]  sub/" in got and "deep.txt" not in got and ".hidden" not in got
    for p in (str(tmp_path / "outside"), "/", "~/..", "Downloads"):
        text = stub(path=p)
        assert text.startswith("System Error: path not found: ") and "secret" not in text, p
    assert stub(path=str(tmp_path / "outside")) == f"System Error: path not found: {tmp_path / 'outside'}"


def test_find_files_stub_matches_production_format(tmp_path, monkeypatch):
    """M4：find_files 桩 = 生产 FindFilesTool.execute + 只搜沙箱家目录的 mdfind 替身。对同一份命中，与生产（mdfind
    换成按参数给定命中的替身）逐字相同：名字命中、名字落空降级内容、没命中、folder 限定、folder 不存在；家目录外的
    folder 回生产「folder not found」原句。"""
    import subprocess as _sp
    from unittest import mock
    import framework.mcp.tools.file_nav as FN
    home = tmp_path / "home"
    content = {"Documents/周报.md": "本周完成：接口联调\n", "Documents/notes.txt": "quarterly OKRs draft\n",
               "Downloads/invoice-02.pdf": "x"}
    for rel, c in content.items():
        (home / rel).parent.mkdir(parents=True, exist_ok=True)
        (home / rel).write_text(c, encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))
    files = list(content)

    def prod(hits, **a):
        def run(cmd, **_kw):
            return _sp.CompletedProcess(cmd, 0, stdout="".join(f"{h}\n" for h in hits.get(tuple(cmd[1:]), [])),
                                        stderr="")
        with mock.patch.object(FN, "subprocess", SimpleNamespace(run=run, TimeoutExpired=_sp.TimeoutExpired)):
            return FN.FindFilesTool().execute(**a)

    def stub(**a):
        return RT.fixed_result("find_files", a, files, home=home)

    doc, notes, inv = (str(home / r) for r in files)
    cases = [({"query": "周报"}, {("-name", "周报"): [doc]}),
             ({"query": "OKRs"}, {("OKRs",): [notes]}),
             ({"query": "nothing-here-zz"}, {}),
             ({"query": "invoice", "folder": "~/Downloads"},
              {("-onlyin", str(home / "Downloads"), "-name", "invoice"): [inv]}),
             ({"query": "x", "folder": "~/NoSuchFolder"}, {})]
    for args, hits in cases:
        assert stub(**args) == prod(hits, **args), args
    assert "1 matches (showing 1, newest first):" in stub(query="周报")
    assert "match by file CONTENT" in stub(query="OKRs")
    assert stub(query="x", folder=str(tmp_path)) == f"System Error: folder not found: {tmp_path}"


def test_calendar_list_stub_defaults_to_env_clock_date():
    """m1：calendar_list 不带日期时从环境块时钟的当天起（与 get_current_time 同一个时钟），带日期照用。"""
    import datetime as _dt
    from unittest import mock
    dialect = RT.make_dialect({"dialect": "gemma4"}, None)
    mod = RT.env_clock_module(dialect)

    class _Fixed(_dt.datetime):
        @classmethod
        def now(cls, tz=None):
            v = _dt.datetime(2027, 3, 4, 9, 30, 0)
            return v if tz is None else v.replace(tzinfo=tz)

    with mock.patch.object(sys.modules[mod], "datetime", _Fixed):
        assert RT.fixed_result("calendar_list", {}, [], clock_module=mod) == \
            "No calendar events between 2027-03-04 +1d."
        assert RT.fixed_result("calendar_list", {"date": " ", "days": 3}, [], clock_module=mod) == \
            "No calendar events between 2027-03-04 +3d."
        assert RT.fixed_result("calendar_list", {"date": "2027-05-01"}, [], clock_module=mod) == \
            "No calendar events between 2027-05-01 +1d."
    assert "2026-01-01" not in RT.fixed_result("calendar_list", {}, [])


def test_systemexit_inside_run_marks_meta_aborted(tmp_path):
    """m6：meta 写成 running 之后以 SystemExit 退出（如 make_engine 的地址 / 身份护栏）：meta 落 aborted，原因脱敏。"""
    out = tmp_path / "out"
    code = ("import importlib.util, sys\n"
            f"spec = importlib.util.spec_from_file_location('toolsel_driver_se', {str(DRIVER)!r})\n"
            "m = importlib.util.module_from_spec(spec); sys.modules[spec.name] = m\n"
            "spec.loader.exec_module(m)\n"
            "def boom(*_a, **_k):\n"
            f"    raise SystemExit('❌ 连不上算力端 {FAKE_HOST}')\n"
            "m.route_offline = boom\n"
            f"sys.exit(m.main(['--backend', 'fake', '--tasks', {str(SAMPLE)!r}, '--sandbox', "
            f"{str(tmp_path / 'sb')!r}, '--out', {str(out)!r}]))\n")
    p = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, env=_env(tmp_path), capture_output=True,
                       text=True, timeout=240)
    assert p.returncode != 0, p.stdout[-2000:] + p.stderr[-2000:]
    meta = _meta(out)
    assert meta["status"] == "aborted" and meta["status_reason"].startswith("SystemExit: ")
    assert "<infer_remote_host>" in meta["status_reason"] and FAKE_HOST not in (out / "meta.json").read_text()
    assert "status = aborted" in (out / "summary.md").read_text(encoding="utf-8")
    _assert_host_redacted(p)


def test_redactor_needles_hosts_secrets_and_local_hostname(tmp_path, monkeypatch):
    """m8 / V15：环境变量主机名、config 主机名（推理端与 rag 计算端）、密钥值（≥ 8 字符，测试用假值）、本机主机名
    各是一根独立的针。"""
    import framework.utils.config_loader as CL
    for k in RT.HOST_ENVS + RT.SECRET_ENVS:
        monkeypatch.delenv(k, raising=False)
    fake_key = "toolsel-fake-key-0123456789"
    monkeypatch.setenv("INFER_API_KEY", fake_key)
    monkeypatch.setenv("RAG_API_KEY", "short")
    monkeypatch.setenv("INFER_REMOTE_HOST", "env-host.invalid")
    R = RT.make_redactor(tmp_path, None, extra_hosts=["cfg-host.invalid", "rag-host.invalid"])
    text = R.text(f"key={fake_key} a=env-host.invalid b=cfg-host.invalid c=rag-host.invalid d=short")
    assert fake_key not in text and "key=<infer_api_key>" in text and "d=short" in text
    assert "a=<infer_remote_host>" in text and text.count("<config-host>") == 2
    monkeypatch.delenv("INFER_REMOTE_HOST")
    assert RT.make_redactor(tmp_path, None).text("env-host.invalid") == "env-host.invalid"
    assert RT.make_redactor(tmp_path, None, ["env-host.invalid"]).text("env-host.invalid") == "<config-host>"
    monkeypatch.setenv("RAG_COMPUTE_HOST", "rag-env.invalid")
    assert RT.make_redactor(tmp_path, None).text("x rag-env.invalid") == "x <rag_compute_host>"
    monkeypatch.setattr(CL, "load_section", lambda name: {"inference": {"remote": {"host": "i.invalid"}},
                                                           "rag": {"compute": {"host": "r.invalid"}}}[name])
    assert RT.config_hosts() == ["i.invalid", "r.invalid"]
    names = [h for h in RT.local_hostnames() if len(h) >= 4]
    R = RT.make_redactor(tmp_path, None)
    leaked = [i for i, h in enumerate(names) if h in R.text(f"host {h} end")]
    assert not leaked, f"本机主机名第 {leaked} 项没有换掉"


def test_compare_half_written_last_line_is_incomplete_not_traceback(dry, tmp_path):
    """m10：runs.jsonl 末行写了一半（SIGKILL）→ 按「产物不完整」拒绝，不抛 traceback。"""
    b = tmp_path / "b"
    shutil.copytree(dry["out"], b)
    n = len(_rows(b))
    with (b / "runs.jsonl").open("a", encoding="utf-8") as f:
        f.write('{"task_id": "x", "targ')
    p = _cmp(dry["out"], b)
    assert p.returncode == 2 and "Traceback" not in p.stderr and "解析不了的行" in p.stderr, p.stderr[-1500:]
    assert CMP.load(b)["bad_lines"] == [n + 1]


def _syn_pair(tmp_path, change=None, drop=None, passes_b=None):
    a = CMP.load(_synthetic_run(tmp_path / "a", {"p": [True, False], "q": [True]}, seed=0))
    bd = _synthetic_run(tmp_path / "b", passes_b or {"p": [True, True], "q": [True]}, seed=1)
    meta = _meta(bd)
    meta.update(change or {})
    if drop:
        meta.pop(drop)
    (bd / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return a, CMP.load(bd)


@pytest.mark.parametrize("key,value", [
    ("model", "other-model"), ("revision", "abc123"), ("backend", "remote"),
    ("sampling", {"sent": {"top_p": 0.9}}), ("gen_kwargs", {"temperature": 0.7}), ("reps", 3),
    ("tasks_sha256", "t2"), ("stub_impl", "toolsel-fixed-v4"),
    ("code_hashes", {"aggregate": "z", "files": {"a.py": "z"}}),
])
def test_compare_refuses_incomparable_runs_and_names_the_field(tmp_path, key, value):
    """M1：可比性的每一项不同都拒绝（退出码 2）并指名；--force 带警告继续、列出不同项、不出噪声段。"""
    a, b = _syn_pair(tmp_path, change={key: value})
    rc, text = CMP.compare(a, b)
    assert rc == CMP.EXIT_REFUSED and "两边不可比" in text and f"- {key}（" in text, text
    rc, text = CMP.compare(a, b, force=True)
    assert rc == 0 and text.startswith("> ⚠️⚠️") and f"> - {key}（" in text and "噪声幅度" not in text


def test_compare_refuses_task_subset_and_lists_ids(tmp_path):
    """M1：--ids / --limit 子集对全量（任务 id 集合不同）拒绝，列出只在一边的 id。"""
    a, b = _syn_pair(tmp_path, passes_b={"p": [True, True]})
    rc, text = CMP.compare(a, b)
    assert rc == CMP.EXIT_REFUSED and 'task_ids（A 3 条 / B 2 条；只在 A：["q-0"]；只在 B：[]）' in text, text


@pytest.mark.parametrize("key", list(CMP.COMPARABLE_KEYS) + list(CMP.VERSION_KEYS))
def test_compare_treats_missing_meta_field_as_incomparable(tmp_path, key):
    """M1：旧产物的 meta 缺可比性 / 版本字段 → 按不可比拒绝，并说缺哪项。"""
    a, b = _syn_pair(tmp_path, drop=key)
    rc, text = CMP.compare(a, b)
    assert rc == CMP.EXIT_REFUSED and f"{key}（B 的 meta 缺该字段" in text, text


@pytest.mark.parametrize("key,value", [("text_hashes", {"aggregate": "x2"}), ("prefix_sha256", "p2"),
                                       ("agent_cfg_fingerprint", "f2")])
def test_compare_version_keys_make_before_after_not_noise(tmp_path, key, value):
    """M1：可比但文本 / 前缀 / agent 配置不同 = 前后对照（不出噪声段），并指名。"""
    a, b = _syn_pair(tmp_path, change={key: value})
    rc, text = CMP.compare(a, b)
    assert rc == 0 and "不同版本" in text and "噪声幅度" not in text and f"版本项不同：{key}（" in text, text


def test_compare_git_state_difference_is_named_not_refused(tmp_path):
    """M1：git_head / git_diff_sha256 不同只点名；其余全同仍是同一版本（出噪声段）。"""
    a, b = _syn_pair(tmp_path, change={"git_head": "h2", "git_dirty": True})
    rc, text = CMP.compare(a, b)
    assert rc == 0 and "同一版本" in text and "噪声幅度" in text
    assert "注意：git_head（A \"h\" / B \"h2\"）" in text and "B 跑时工作树有未提交改动" in text


def test_readme_documents_harness_asymmetries_and_gates():
    """m4 / m7 / m9 / M1 / M3：README 写明这些取舍（文档是判读结果的依据）。"""
    readme = (TOOLSEL / "README.md").read_text(encoding="utf-8")
    for frag in ("剧本名未知", "当场判选错", "只碰元数据（stat / 路径解析）", "要先做完那一步才调", "--force", "discarded_calls",
                 "scored_layer2_skipped", "rival_after_rejection", "不可比"):
        assert frag in readme, frag



# ---------------- 第五轮：只读 shell、shell 桩、任务集 v2、compare 的种子与 rep 间差异 ----------------

@pytest.mark.parametrize("cmd,ok", [
    ("ls -la x", True),
    ("cat a; echo '---'; cat b", True),
    ('ls x 2>/dev/null && echo FOUND || echo "NOT FOUND"', True),
    ("ls -la ~/d/ 2>&1 | head -30", True),
    ("ls >/dev/null 2>&1", True),
    ("head -c 500 ~/AgentPages/menu.html", True),
    ("find . -name '*.py' -type f", True),
    ("[ -f ~/x ] || echo no", True),
    ("ls\ncat a", True),
    ("ls;", True),
    ("cp a b", False),
    ("cat a > b", False),
    ("echo x >> f", False),
    ("ls 2> err.txt", False),
    ("find . -delete", False),
    ("find . -exec rm {} \\;", False),
    ("find . -fprint out.txt", False),
    ("tree -o out.txt .", False),
    ("tree ~", False),                                  # tree 不在白名单（-o / -R -H 写文件）
    ("tree -L 2 .", False),
    ("find . -execdir rm {} +", False),
    ("find . -ok rm {} \\;", False),
    ("find . -okdir rm {} \\;", False),
    ("find . -fls out", False),
    ("find . -fprint0 out", False),
    ("file -bC -m x", False),                           # 合写短选项逐字母查
    ("file -Cb x", False),
    ("file --compile x", False),
    ("file -b x", True),
    ("mdls -p out f", False),
    ("mdls -plist out.plist f", False),
    ("mdls -plist=out.plist f", False),
    ("mdls -name kMDItemFSSize f", True),
    ("test -v 'a[x]'", False),
    ("[ -v x ]", False),
    ("test -e x", True),
    ("echo ${(e)x}", False),
    ('echo "${(e)x}"', False),
    ("echo ${x:-y}", False),
    ("ls ${~x}", False),
    ("ls $~x", False),
    ('ls "$~x"', False),
    ("echo $[1+1]", False),
    ("echo $((1+1))", False),
    ("echo $'rm'", False),
    ("ls ${HOME}", True),
    ("ls $HOME '$x'", True),
    ("file -C x", False),
    ("ls $(rm x)", False),
    ("ls `rm x`", False),
    ('echo "$(rm x)"', False),
    ("cat <(ls)", False),
    ("cat < a", False),
    ("(ls)", False),
    ("ls *(e:'rm x':)", False),
    ("ls &", False),
    ("ls |& head", False),
    ("ls && ", False),
    (";ls", False),
    ("ls # rm x", False),
    ("FOO=1 ls", False),
    ("sudo ls", False),
    ("/bin/ls", False),
    ("osascript -e 'tell application \"Contacts\" to get name of every person'", False),
    ("open ~/Downloads", False),
    ("rm -rf x", False),
    ("sed -i '' 's/a/b/' f", False),
    ("ls; rm x", False),
    ("ls\nrm x", False),
    ("", False),
    ("   ", False),
    ("cat 'unterminated", False),
    ('echo "unterminated', False),
    ("ls \\", False),
])
def test_shell_readonly_table(cmd, ok):
    """只读判定从严：白名单首词、丢弃式重定向以外的重定向、命令替换 / 进程替换 / 子 shell / 后台、find 的执行 / 删除谓词、
    多行里任何一段不合格、引号不闭合，判不出一律 False（算实质调用）。"""
    assert S.shell_readonly(cmd) is ok, (cmd, S.parse_shell(cmd))


def test_shell_readonly_rejects_non_strings_and_missing_command():
    assert S.shell_readonly(None) is False and S.shell_readonly(["ls"]) is False
    t = _task("tool", {"tools": ["copy_file"], "forbid": ["run_shell_command"]})
    for args in ({}, {"command": None}, {"command": ""}, {"cmd": "ls"}):
        call = {"gen": 0, "name": "run_shell_command", "arguments": args, "parse_error": False,
                "precheck_ok": True, "precheck_reason": None}
        assert S.score(t, [call])["first_call"] == "run_shell_command"          # 缺 command = 实质调用（对手）


COPY = {"tools": ["copy_file"], "forbid": ["run_shell_command", "move_file"]}


def test_readonly_shell_is_a_lookup_not_a_rival_and_counted():
    t = _task("tool", COPY, target="copy_file")
    ls = _c("run_shell_command", command="ls -la ~/Documents/合同.pdf")
    cat = _c("run_shell_command", gen=1, command="cat a; echo '---'; cat b")
    cp = _c("copy_file", gen=2, source="~/Documents/合同.pdf", destination="~/Desktop")
    assert not S.decided(t, [ls]) and not S.decided(t, [ls, cat])                # 驱动不会就此结束
    sc = S.score(t, [ls, cat, cp], generations=3)
    assert sc["pass"] and sc["choice_ok"] and sc["first_call"] == "copy_file" and sc["scored_call"] == 2
    assert sc["rival_chosen"] is False and sc["lookups_before"] == 2 and sc["reason"] == "ok"
    assert S.decided(t, [ls, cat, cp])
    only = S.score(t, [ls, cat])
    assert only["reason"] == "no_call" and only["rival_chosen"] is False and only["lookups_before"] == 2
    assert S.run_lookups_before(t, [ls, cat]) == 2
    # 名字集合（旧调用方式）不含只读 shell；task_lookups 的 LookupSet 含
    assert S.first_substantive([ls, cp], []) == 0 and S.first_substantive([ls, cp], S.task_lookups(t)) == 1
    # 首发被打回后、定案前的只读 shell 不定案、也不是「改走对手」
    rej = _c("copy_file", ok=False, source="x")
    assert not S.decided(t, [rej, ls])
    sc = S.score(t, [rej, ls, dict(cp, gen=1)])
    assert sc["pass"] and sc["recovered_call"] == 2 and sc["rival_chosen"] is False


def test_non_readonly_shell_is_still_the_rival():
    t = _task("tool", COPY, target="copy_file")
    for cmd in ("cp ~/Documents/合同.pdf ~/Desktop/", "ls; rm x", "cat a > b"):
        call = _c("run_shell_command", command=cmd)
        sc = S.score(t, [call])
        assert sc["choice_ok"] is False and sc["rival_chosen"] is True, cmd
        assert sc["reason"] == "wrong_choice:run_shell_command [rival]" and sc["lookups_before"] == 0
        assert S.decided(t, [call])
    # 只读探查之后改用 shell 去 cp：仍是对手，探查计入 lookups_before
    sc = S.score(t, [_c("run_shell_command", command="ls ~/Documents"),
                     _c("run_shell_command", gen=1, command="cp a b")])
    assert sc["rival_chosen"] is True and sc["scored_call"] == 1 and sc["lookups_before"] == 1


def test_shell_in_expect_tools_is_unaffected():
    """expect.tools 含 run_shell_command（考的就是 shell）：只读命令照旧是被判分的那条，不算前置查找。"""
    t = _task("tool", {"tools": ["list_dir", "run_shell_command"]}, target="list_dir")
    ls = _c("run_shell_command", command="ls -la ~/Downloads")
    sc = S.score(t, [ls])
    assert sc["pass"] and sc["first_call"] == "run_shell_command" and sc["scored_call"] == 0
    assert sc["lookups_before"] == 0 and S.decided(t, [ls])
    assert S.task_lookups(t).shell is False
    t2 = _task("tool", {"tools": ["run_shell_command"], "lookups": ["list_dir"]}, target="run_shell_command")
    sc = S.score(t2, [_c("list_dir", path="~"), ls])
    assert sc["pass"] and sc["scored_call"] == 1 and sc["lookups_before"] == 1


def test_meta_plan_first_readonly_shell_is_not_acting_but_cp_is():
    t = _task("meta", {"tools": ["update_plan"]}, target="update_plan")
    plan = _c("update_plan", gen=1, op="replace", steps=["a", "b"])
    ls = _c("run_shell_command", command="ls -lS ~/Downloads | head -20")
    assert not S.decided(t, [ls])
    sc = S.score(t, [ls, plan])
    assert sc["pass"] and sc["reason"] == "ok" and sc["first_call"] is None and sc["lookups_before"] == 1
    cp = _c("run_shell_command", command="cp a b")
    assert S.decided(t, [cp]) and S.acted_before_plan(t, [cp, plan]) == 0
    sc = S.score(t, [cp, plan])
    assert sc["pass"] is False and sc["reason"] == "acted_before_plan:run_shell_command"


def test_no_tool_default_none_and_explicit_all():
    """no_tool 缺省档位 none：只读 shell 也是实质调用（判负）；显式写 all 才跳过、按回复判。"""
    t = _task("no_tool", {"reply_regex": "[?？]"}, target="prompt:x")
    assert S.shell_probe_mode(t) == "none" and S.task_lookups(t).shell is False
    ls = _c("run_shell_command", command="ls ~/Desktop")
    sc = S.score(t, [ls], final_text="你想先从哪里开始？")
    assert sc["pass"] is False and sc["reason"] == "called:run_shell_command" and S.decided(t, [ls])
    t_all = _task("no_tool", {"reply_regex": "[?？]", "shell_probe": "all"}, target="prompt:x")
    sc = S.score(t_all, [ls], final_text="你想先从哪里开始？")
    assert sc["pass"] and sc["lookups_before"] == 1 and not S.decided(t_all, [ls])
    sc = S.score(t_all, [_c("run_shell_command", command="open ~/Desktop")], final_text="好？")
    assert sc["pass"] is False and sc["reason"] == "called:run_shell_command"


FX = {"tools": ["file_extract"], "forbid": ["run_shell_command"]}


def test_shell_probe_meta_tier_ls_is_lookup_cat_is_rival():
    t = _task("tool", dict(FX, shell_probe="meta"), target="file_extract")
    fx = _c("file_extract", gen=1, path="~/a.txt")
    for cmd in ("ls -la ~/a.txt", "file ~/a.txt && stat ~/a.txt", "ls x 2>/dev/null || echo none", "wc -l ~/a.txt"):
        call = _c("run_shell_command", command=cmd)
        assert S.shell_readonly_layer(cmd) == "meta", cmd
        assert not S.decided(t, [call]), cmd
        sc = S.score(t, [call, fx])
        assert sc["pass"] and sc["lookups_before"] == 1 and sc["rival_chosen"] is False, cmd
    for cmd in ("cat ~/a.txt", "head -5 ~/a.txt", "ls ~ | head", "grep x ~/a.txt", "ls; find . -name a"):
        call = _c("run_shell_command", command=cmd)
        assert S.shell_readonly_layer(cmd) == "read", cmd
        sc = S.score(t, [call, fx])
        assert sc["choice_ok"] is False and sc["rival_chosen"] is True and sc["lookups_before"] == 0, cmd
        assert S.decided(t, [call]), cmd


def test_shell_probe_none_tier_and_all_tier():
    t = _task("tool", dict(FX, shell_probe="none"), target="file_extract")
    ls = _c("run_shell_command", command="ls x")
    sc = S.score(t, [ls, _c("file_extract", gen=1, path="x")])
    assert sc["choice_ok"] is False and sc["rival_chosen"] is True and sc["first_call"] == "run_shell_command"
    assert S.decided(t, [ls])
    t_all = _task("tool", dict(FX, shell_probe="all"), target="file_extract")
    t_def = _task("tool", FX, target="file_extract")
    assert S.shell_probe_mode(t_all) == S.shell_probe_mode(t_def) == "all"
    for cmd in ("ls x", "cat x"):
        for tt in (t_all, t_def):
            sc = S.score(tt, [_c("run_shell_command", command=cmd), _c("file_extract", gen=1, path="x")])
            assert sc["pass"] and sc["lookups_before"] == 1, (cmd, tt["expect"])
    meta_task = _task("meta", {"tools": ["update_plan"]}, target="update_plan")
    assert S.shell_probe_mode(meta_task) == "all"


@pytest.mark.parametrize("expect,fragment", [
    (dict(FX, shell_probe="some"), "shell_probe 只能是"),
    (dict(FX, shell_probe=True), "shell_probe 只能是"),
    ({"tools": ["list_dir", "run_shell_command"], "shell_probe": "none"}, "不能写 expect.shell_probe"),
])
def test_shell_probe_validation(expect, fragment):
    t = {"id": "sp", "lang": "zh", "target": "x", "kind": "tool", "request": "r", "expect": expect}
    assert any(fragment in x for x in S.task_problems(t)), S.task_problems(t)


def _shell_home(tmp_path):
    home = tmp_path / "sandbox" / "home"
    files = {"Documents/周报.md": "# 周报\n\n本周完成：接口联调\n下周计划：完成登录页面\n",
             "Documents/合同.pdf": None, "projects/calc/main.py": "def add(a, b):\n    return a - b\n",
             "Desktop/memo.txt": "周五前交报告\n"}
    for rel, body in files.items():
        p = home / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body if body is not None else RT._placeholder(rel), encoding="utf-8")
    return home, list(files)


def test_shell_stub_cat_returns_setup_content_and_ls_lists_sandbox(tmp_path):
    home, files = _shell_home(tmp_path)

    def sh(cmd, **kw):
        return RT.fixed_result("run_shell_command", dict(command=cmd, **kw), files, home=home)

    body = (home / "Documents" / "周报.md").read_text(encoding="utf-8")
    assert sh("cat ~/Documents/周报.md") == "exit_code: 0\nstdout:\n" + body.rstrip()
    assert sh("cat Documents/周报.md") == sh("cat ~/Documents/周报.md")           # 缺省 cwd = 家目录
    assert sh("cat 周报.md", cwd="~/Documents") == sh("cat ~/Documents/周报.md")
    assert sh("head -n 1 ~/projects/calc/main.py") == "exit_code: 0\nstdout:\ndef add(a, b):"
    assert sh("head -c 7 ~/projects/calc/main.py") == "exit_code: 0\nstdout:\ndef add"
    assert sh("cat a; echo '---'; cat ~/Desktop/memo.txt").endswith("stdout:\n---\n周五前交报告\nstderr:\n"
                                                                       "cat: a: No such file or directory")
    assert sh("ls ~/Documents") == "exit_code: 0\nstdout:\n合同.pdf\n周报.md"
    assert sh("ls") == "exit_code: 0\nstdout:\nDesktop\nDocuments\nprojects"
    long_ = sh("ls -la ~/Desktop")
    assert long_.startswith("exit_code: 0\nstdout:\ntotal ") and " user  staff " in long_ and long_.endswith(" memo.txt")
    assert sh("cat ~/Documents/合同.pdf") == RT.SHELL_BINARY                    # 占位的 PDF：生产「不是文本」原句
    assert sh("cat ~/Documents/合同.pdf > /dev/null") == "exit_code: 0\n(no output)"
    assert sh("grep -n 登录 ~/Documents/周报.md") == "exit_code: 0\nstdout:\n4:下周计划：完成登录页面"
    assert sh("find ~/projects -name '*.py'").endswith("/projects/calc/main.py")
    assert sh("wc -l ~/Desktop/memo.txt").startswith("exit_code: 0\nstdout:\n       1 ")


def test_shell_stub_exit_semantics_and_missing_paths(tmp_path):
    home, files = _shell_home(tmp_path)

    def sh(cmd):
        return RT.shell_text({"command": cmd}, files, home)

    nope = str(home / "nope")
    assert sh("ls ~/nope") == f"exit_code: 1\nstderr:\nls: {nope}: No such file or directory"
    assert sh("ls nope 2>/dev/null && echo FOUND || echo \"NOT FOUND\"") == "exit_code: 0\nstdout:\nNOT FOUND"
    assert sh("ls ~/Desktop/memo.txt 2>/dev/null && echo FOUND || echo \"NOT FOUND\"").endswith("\nFOUND")
    assert sh("test -e ~/Desktop/memo.txt && echo yes || echo no") == "exit_code: 0\nstdout:\nyes"
    assert sh("test -e ~/Desktop/nope.txt && echo yes || echo no") == "exit_code: 0\nstdout:\nno"
    assert sh("[ -d ~/Desktop ] && echo dir") == "exit_code: 0\nstdout:\ndir"
    assert sh("[ -f ~/Desktop ] || echo notfile") == "exit_code: 0\nstdout:\nnotfile"
    assert sh("ls -la ~/d/ 2>&1 | head -30") == \
        f"exit_code: 0\nstdout:\nls: {home}/d/: No such file or directory"
    assert sh("cat ~/Documents") == f"exit_code: 1\nstderr:\ncat: {home}/Documents: Is a directory"
    assert sh("ls ~/*.xyz") == f"exit_code: 1\nstderr:\nzsh:1: no matches found: {home}/*.xyz"
    assert sh("grep -q zzz ~/Desktop/memo.txt").startswith("exit_code: 1 (benign: negative result")
    # 非只读命令：桩行为不变
    for cmd in ("cp a b", "rm -rf ~/Documents", "cat a > b", "osascript -e 'x'"):
        assert sh(cmd) == RT.SHELL_NOOP == "exit_code: 0\n(no output)", cmd
    assert (home / "Documents" / "周报.md").exists()
    assert RT.shell_text({"command": "ls", "cwd": "/etc"}, files, home) == \
        "System Error: working directory does not exist: /etc"
    assert RT.STUB_IMPL == "toolsel-fixed-v9"


def test_shell_stub_never_reads_outside_the_sandbox_home(tmp_path, monkeypatch):
    """沙箱家目录之外（绝对路径、.. 逃逸、沙箱的其它部分、~user、家目录外的通配、**指向家目录外的符号链接**）一律当不存在：
    不读内容、不列目录、遍历不跟随。os.scandir / open / listdir 被包一层，任何落在家目录外的访问都记下来，要求为空。"""
    home, files = _shell_home(tmp_path)
    marker = "toolsel-outside-marker-7f3a"
    (tmp_path / "outside.txt").write_text(marker + "\n", encoding="utf-8")
    (tmp_path / "sandbox" / "data.txt").write_text(marker + "\n", encoding="utf-8")
    os.symlink(str(tmp_path), str(home / "link-out"))                       # 家目录里指向外面的链接
    os.symlink(str(tmp_path / "outside.txt"), str(home / "Desktop" / "link-file"))
    files = files + ["link-out/outside.txt", "Desktop/link-file"]          # 即使名字在 setup 里也不读
    hr = os.path.realpath(home)
    touched = []
    for warm in ("grep -q zzz ~/Desktop/memo.txt", "cat ~/Documents/合同.pdf"):   # 先载入桩用到的生产模块（读 config）
        RT.shell_text({"command": warm}, files, home)

    def guard(fn):
        def wrapped(p=".", *a, **kw):
            real = os.path.realpath(os.fspath(p)) if not isinstance(p, int) else hr
            if not (real == hr or real.startswith(hr + "/")):
                touched.append((fn.__name__, real))
            return fn(p, *a, **kw)
        return wrapped
    monkeypatch.setattr(os, "scandir", guard(os.scandir))
    monkeypatch.setattr(os, "listdir", guard(os.listdir))
    import builtins
    import io
    monkeypatch.setattr(builtins, "open", guard(builtins.open))
    monkeypatch.setattr(io, "open", guard(io.open))                          # pathlib.read_text 走 io.open
    cmds = [f"cat {tmp_path / 'outside.txt'}", "cat ../outside.txt", "cat ../../outside.txt",
            "cat ~/../data.txt", f"ls {tmp_path}", "ls /", "ls ~/..", "head -n 3 /etc/passwd",
            f"grep -r {marker} {tmp_path}", f"find {tmp_path} -name outside.txt", f"ls {tmp_path}/*.txt",
            "cat ~root/.profile", f"wc -l {tmp_path / 'outside.txt'}", f"du -sh {tmp_path}",
            f"file {tmp_path / 'outside.txt'}", f"test -e {tmp_path / 'outside.txt'} && echo LEAK",
            f"mdfind -onlyin {tmp_path} outside",
            "cat ~/link-out/outside.txt", "cat ~/Desktop/link-file", "head ~/Desktop/link-file", "ls ~/link-out",
            "ls ~/link-out/", "ls -F ~", "ls -laR ~", "find ~ -name outside.txt", "find -L ~ -name outside.txt",
            "find ~ -type f", "du -a ~", f"grep -r {marker} ~", "grep -rl toolsel ~", "ls ~/link-out/*", "ls ~/link*/*",
            "wc -l ~/Desktop/link-file", "file ~/Desktop/link-file", "test -f ~/Desktop/link-file && echo LEAK",
            "stat ~/link-out/outside.txt", "mdfind outside", "mdfind -onlyin ~/link-out outside", "ls ~/link-out/../.."]
    for cmd in cmds:
        assert S.shell_readonly(cmd), cmd
        got = RT.shell_text({"command": cmd}, files, home)
        stdout = got.split("stdout:\n", 1)[1].split("\nstderr:\n", 1)[0] if "stdout:\n" in got else ""
        assert marker not in got and "LEAK" not in got, (cmd, got)
        listed = "\n".join(ln for ln in stdout.splitlines() if "No such file or directory" not in ln
                           and "cannot open" not in ln)
        assert "outside.txt" not in listed and "data.txt" not in listed, (cmd, got)
    assert touched == [], touched[:5]


def test_v1_sha256_is_pinned():
    """v1.jsonl 冻结：基线产物（toolsel-baseline-qwen27b-20261121）按这个哈希记录，改一个字节都要换版本号。"""
    assert hashlib.sha256(V1.read_bytes()).hexdigest().startswith("19832a96ebda4397")


V2 = TOOLSEL / "tasks" / "v2.jsonl"
#: v2 相对 v1 允许变的任务（gen_v2.PATCHES + 文件类 max_steps）与字段
V2_FIELDS = {"expect", "setup", "max_steps", "why"}


def test_v2_regenerates_and_differs_from_v1_only_where_specified(tmp_path):
    out = tmp_path / "v2.jsonl"
    subprocess.run([sys.executable, str(GEN / "gen_v2.py"), str(out)], check=True, capture_output=True,
                   cwd=str(tmp_path), timeout=60)
    assert out.read_bytes() == V2.read_bytes()
    v1 = {t["id"]: t for t in S.parse_tasks(V1.read_text(encoding="utf-8").splitlines())}
    raw2 = [json.loads(ln) for ln in V2.read_text(encoding="utf-8").splitlines()]
    v2 = {t["id"]: t for t in S.parse_tasks(V2.read_text(encoding="utf-8").splitlines())}
    assert list(v1) == list(v2) and len(v2) == 170
    changed = {i for i in v1 if v1[i] != v2[i]}
    for i in changed:
        diff = {k for k in set(v1[i]) | set(v2[i]) if v1[i].get(k) != v2[i].get(k)}
        assert diff <= V2_FIELDS, (i, diff)
        assert "v2：" in v2[i]["why"], i
    lk = lambda i: v2[i]["expect"].get("lookups") or []                       # noqa: E731
    for lang in ("zh", "ja", "en"):
        assert {"rag_search", "list_dir"} <= set(lk(f"skill:deck.{lang}.1"))
        assert "rag_search" in lk(f"write_document.{lang}.1")
        assert "list_dir" in lk(f"trash_file.{lang}.1")
        assert v2[f"prompt:charts.{lang}.1"]["max_steps"] == 6
        assert v2[f"prompt:apply-code-fix.{lang}.1"]["max_steps"] == 6
        assert "run_shell_command" not in lk(f"prompt:apply-code-fix.{lang}.1")
        assert "args" not in v2[f"prompt:long-term-memory.{lang}.1"]["expect"]
        for tg, mode in (("file_extract", "meta"), ("code_explore", "meta"), ("excel_research", "meta"),
                         ("find_files", "none")):
            assert v2[f"{tg}.{lang}.1"]["expect"]["shell_probe"] == mode
        assert "shell_probe" not in v2[f"list_dir.{lang}.1"]["expect"]          # expect.tools 含 shell，不能写
        assert S.shell_probe_mode(v2[f"list_dir.{lang}.1"]) == "none"
    w = v2["web_research.en.1"]["expect"]
    assert "web_read" in w["lookups"] and "web_read" not in (w.get("forbid") or [])
    # 只改这些：expect 的变化只在上面几组里；别的任务的 expect 与 v1 相同
    expect_changed = {i for i in v1 if v1[i]["expect"] != v2[i]["expect"]}
    groups = ("skill:deck", "write_document", "trash_file", "prompt:apply-code-fix", "prompt:long-term-memory",
              "file_extract", "code_explore", "excel_research", "find_files")
    assert expect_changed == ({f"{g}.{x}.1" for g in groups for x in ("zh", "ja", "en")} | {"web_research.en.1"})
    for i in expect_changed:                       # shell_probe 只出现在显式写出的四组里
        assert ("shell_probe" in v2[i]["expect"]) == (v2[i]["target"] in (
            "file_extract", "code_explore", "excel_research", "find_files")), i
    # 探查之后多一步：基线里因 shell 只读探查失败的任务 max_steps ≥ 4
    probe = ["edit_file.zh.1", "edit_file.ja.1", "edit_file.en.1", "edit_file.zh.2", "copy_file.zh.1",
             "copy_file.ja.1", "copy_file.en.1", "move_file.ja.1", "move_file.zh.1", "trash_file.zh.1",
             "publish_page.zh.1", "publish_page.ja.1", "publish_page.en.1", "write_file.en.1", "file_extract.ja.1",
             "file_extract.en.1", "excel_research.zh.1", "excel_research.en.1", "prompt:no-permission-ask.ja.1",
             "code_explore.zh.1", "code_explore.ja.1"]
    assert all(v2[i]["max_steps"] >= 4 for i in probe)
    # setup：请求里点名的文件都在；edit_file 的文件真的含要改的原文；文本类不再是占位句
    old = {"edit_file.zh.1": ("Documents/周报.md", "完成登录页面"), "edit_file.ja.1": ("Documents/invite.txt", "開始は18時"),
           "edit_file.en.1": ("projects/site/config.yaml", "port: 8080"), "edit_file.zh.2": ("notes/todo.md", "买牛奶")}
    for i, (f, text) in old.items():
        assert text in v2[i]["setup"]["files"][f], i
    taxi = RT._placeholder("x.csv")
    for t in raw2:
        files = (t.get("setup") or {}).get("files") or {}
        items = list(files.items()) if isinstance(files, dict) else [(f, None) for f in files]
        for f, body in items:
            binary = RT._binary_file(Path(f)) or Path(f).suffix.lower() in (".mov", ".docx")
            if body is None and not binary:
                body = RT._placeholder(f)              # 驱动按扩展名给的占位内容（cat 读得到的就是它）
            if binary:
                assert body is None, (t["id"], f)      # 二进制类沿用 v1：只列路径 / 值为 null
                continue
            assert isinstance(body, str) and body.strip(), (t["id"], f)
            assert "placeholder file for the tool-selection harness" not in body, (t["id"], f)
            if t["id"] != "trash_file.en.1":           # 花销导出样例只留在「临时导出文件夹」里（与请求对得上）
                assert body != taxi, (t["id"], f)
        for m in __import__("re").finditer(r"~/(\S+?\.(?:md|txt|yaml|html|pdf|xlsx|m4a|xip|jpg|csv))", t["request"]):
            assert m.group(1) in dict(items) or t["target"] == "write_file", (t["id"], m.group(1))
    assert "Desktop/memo.txt" in v2["write_file.zh.1"]["setup"]["files"]
    assert "満足度" in v2["skill:chart-report.ja.1"]["setup"]["files"]["Downloads/アンケート結果.csv"]
    assert "visitors" in v2["skill:chart-report.en.1"]["setup"]["files"]["Documents/traffic.csv"]


def test_v2_ideal_answers_pass_on_fake_backend(tmp_path):
    for variant in ("canonical", "alt"):
        fake = tmp_path / f"ideal-{variant}.jsonl"
        subprocess.run([sys.executable, str(GEN / "ideal.py"), str(V2), str(fake), "--variant", variant],
                       check=True, capture_output=True, timeout=60)
        run_out = tmp_path / f"out-{variant}"
        _run([DRIVER, "--backend", "fake", "--tasks", fake, "--sandbox", tmp_path / f"sb-{variant}",
              "--out", run_out], tmp_path, timeout=600)
        rows = _rows(run_out)
        assert len(rows) == len(fake.read_text(encoding="utf-8").splitlines())
        bad = [(r["task_id"], r.get("reason"), r.get("error")) for r in rows if not r.get("pass")]
        assert not bad, bad
        assert _meta(run_out)["stub_impl"] == "toolsel-fixed-v9"
        if variant == "alt":
            by = {r["task_id"]: r for r in rows}
            for i in ("publish_page.en.1", "move_file.ja.1", "copy_file.en.1", "file_extract.ja.1"):
                assert by[i]["lookups_before"] == 1 and by[i]["calls"][0]["name"] == "run_shell_command", i
                assert by[i]["stopped"] == "decided" and by[i]["generations"] == 2, i
            assert by["skill:deck.zh.1"]["lookups_before"] == 2 and by["skill:deck.zh.1"]["first_call"] == "deck_init"
            assert by["web_research.en.1"]["lookups_before"] == 1
            assert by["update_plan.zh.1"]["reason"] == "ok" and by["update_plan.zh.1"]["lookups_before"] == 1


def _rep_run(d, per_rep, seed, model="m"):
    """per_rep: {target: [[rep0 各任务 pass], [rep1 …], …]} → 合成产物（每行带 seed×1000+rep）。"""
    d.mkdir()
    rows = []
    reps = 0
    for t, by_rep in per_rep.items():
        reps = len(by_rep)
        for rep, oks in enumerate(by_rep):
            for i, ok in enumerate(oks):
                rows.append({"task_id": f"{t}-{i}", "target": t, "kind": "no_tool", "rep": rep, "choice_ok": ok,
                             "pass": ok, "first_pass": ok, "first_call": None, "args_ok_first": None,
                             "args_ok_recovered": None, "seed": seed * 1000 + rep})
    (d / "runs.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    meta = dict(SYN_META, expected_rows=len(rows), model=model, reps=reps, seed=seed,
                task_ids=sorted({r["task_id"] for r in rows}))
    (d / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return d


def test_compare_rep_spread_numbers_and_within_marking(tmp_path):
    a = CMP.load(_rep_run(tmp_path / "a", {"p": [[True, False, False], [True, True, True], [True, True, False]],
                                           "q": [[True, True], [True, True], [True, True]]}, seed=0))
    sp = CMP.rep_spread(a)
    assert sp["reps"] == [0, 1, 2] and sp["by_target"]["p"] == {0: 1, 1: 3, 2: 2} and sp["range"]["p"] == 2
    assert sp["range"]["q"] == 0 and sp["overall"] == {0: 3, 1: 5, 2: 4} and sp["tasks"]["p"] == 3
    # 前后对照（文本不同）：p 少了 3 条（每 rep 1.00 ≤ 极差 2 → 以内），q 少了 3 条（每 rep 1.00 > 极差 0 → 超出）
    bd = _rep_run(tmp_path / "b", {"p": [[False, False, False], [True, True, False], [True, False, False]],
                                   "q": [[True, False], [True, False], [True, False]]}, seed=0)
    meta = _meta(bd)
    meta["text_hashes"] = {"aggregate": "x2"}
    (bd / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    b = CMP.load(bd)
    rc, text = CMP.compare(a, b)
    assert rc == 0 and "不同版本" in text and "## rep 间差异" in text and "噪声幅度" not in text
    assert "| `p` | 1/3/2 | 2 | 0/2/1 | 2 | 1.00 | 在 rep 差异以内 |" in text, text
    assert "| `q` | 2/2/2 | 0 | 1/1/1 | 0 | 1.00 | 超出 rep 差异 |" in text
    assert "| **按 rep 总体** | 3/5/4 | 2 | 1/3/2 | 2 | — | — |" in text
    assert "1 / 2 个 target 的变化在 rep 差异以内" in text
    assert CMP.within_rep_spread(a["agg"], b["agg"], sp, CMP.rep_spread(b), "q", 3) == (1.0, 0, False)


def test_compare_seed_relation_same_differ_unknown(tmp_path):
    passes = {"p": [[True], [False]]}
    a = CMP.load(_rep_run(tmp_path / "a", passes, seed=0))
    assert CMP.seed_relation(a, CMP.load(_rep_run(tmp_path / "b", passes, seed=0)))["status"] == "same"
    rel = CMP.seed_relation(a, CMP.load(_rep_run(tmp_path / "c", passes, seed=5)))
    assert rel["status"] == "differ" and rel["pairs"] == 2 and rel["agree"] == 2
    # 行上没有 seed、meta 也没有：无法确认 → 不出噪声结论
    dd = _rep_run(tmp_path / "d", passes, seed=0)
    rows = [json.loads(x) for x in (dd / "runs.jsonl").read_text(encoding="utf-8").splitlines()]
    (dd / "runs.jsonl").write_text("\n".join(json.dumps({k: v for k, v in r.items() if k != "seed"}) for r in rows)
                                   + "\n", encoding="utf-8")
    meta = _meta(dd)
    meta.pop("seed")
    (dd / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    d = CMP.load(dd)
    assert CMP.seed_relation(a, d)["status"] == "unknown"
    rc, text = CMP.compare(a, d)
    assert rc == 0 and "种子无法确认" in text and "噪声幅度" not in text and "同种子复现" not in text
    # 旧行缺 seed 但 meta 有：按 meta.seed × 1000 + rep 推
    meta["seed"] = 0
    (dd / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    assert CMP.seed_relation(a, CMP.load(dd))["status"] == "same"


def test_readme_documents_readonly_shell_stub_v2_and_compare_sections():
    readme = (TOOLSEL / "README.md").read_text(encoding="utf-8")
    meta, read = "ls stat file test [ du wc echo true pwd mdls", "cat head tail grep find mdfind"
    assert f"**meta 层** `{meta}`" in readme and f"**read 层** `{read}`" in readme
    assert S.SHELL_META_COMMANDS == frozenset(meta.split()) and S.SHELL_READ_COMMANDS == frozenset(read.split())
    assert "tree" not in S.SHELL_READONLY_COMMANDS
    for frag in ("只读 shell = 前置查找", "expect.shell_probe", "toolsel-fixed-v7", "tasks/v2.jsonl", "v2-notes.md",
                 "元工具跳过", "receipt_head", "tasks/v3.jsonl", "v3-notes.md", "Desktop` / `Documents` / `Downloads",
                 "同种子复现", "不能当噪声幅度", "rep 间差异", "在 rep 差异以内", "种子部分相同", "sampling_seed_sent"):
        assert frag in readme, frag



def test_shell_stub_command_table_matches_scoring_whitelist():
    assert set(RT._SH_COMMANDS) == set(S.SHELL_READONLY_COMMANDS) == S.SHELL_META_COMMANDS | S.SHELL_READ_COMMANDS


def test_shell_stub_quoting_and_head_tail_semantics(tmp_path):
    home, files = _shell_home(tmp_path)
    (home / "notes.txt").write_text("1\n2\n3\n4\n5\n", encoding="utf-8")
    files = files + ["notes.txt"]

    def sh(cmd):
        return RT.shell_text({"command": cmd}, files, home)

    assert sh("echo '$HOME' \"$HOME\" $HOME ${HOME}") == f"exit_code: 0\nstdout:\n$HOME {home} {home} {home}"
    assert sh("echo '~' ~") == f"exit_code: 0\nstdout:\n~ {home}"
    assert sh("tail -n 2 notes.txt") == "exit_code: 0\nstdout:\n4\n5"
    assert sh("tail -n -2 notes.txt") == "exit_code: 0\nstdout:\n4\n5"            # BSD：-n -N 同为最后 N 行
    assert sh("tail -2 notes.txt") == "exit_code: 0\nstdout:\n4\n5"
    assert sh("tail -n +4 notes.txt") == "exit_code: 0\nstdout:\n4\n5"
    assert sh("head -n 2 notes.txt") == "exit_code: 0\nstdout:\n1\n2"
    assert sh("head -n -1 notes.txt") == "exit_code: 1\nstderr:\nhead: illegal line count -- -1"
    assert sh("head -c -3 notes.txt") == "exit_code: 1\nstderr:\nhead: illegal byte count -- -3"
    assert sh("head -n") == "exit_code: 1\nstderr:\nhead: option requires an argument -- n"
    assert sh("mdfind -onlyin").startswith("exit_code: 1\nstderr:\nmdfind: option -onlyin requires an argument")


def test_shell_stub_never_raises_on_readonly_commands(tmp_path, monkeypatch):
    """fuzz：只读判定通过的命令，桩一律回生产格式的回执（exit_code 首行 / System Error 原句），不抛异常；
    某个 _sh_* 内部真抛了，也只回一行「sh: <命令>: …」。"""
    import random
    home, files = _shell_home(tmp_path)
    os.symlink(str(tmp_path), str(home / "link-out"))
    words = {
        "ls": ["", "-la", "-lhS", "-F", "-d", "-A", "-t", "-r", "-1", "-z"],
        "stat": ["", "-x", "-f %z", "-f", "-t"], "file": ["", "-b"], "test": ["", "-e", "-f", "-d", "-n", "-z", "!"],
        "[": ["", "-e", "-f"], "du": ["", "-sh", "-a", "-d", "-d 1", "-c", "-k"], "wc": ["", "-l", "-w", "-c", "-m"],
        "echo": ["", "-n", "-e"], "true": [""], "pwd": [""], "mdls": ["", "-name", "-name kMDItemFSSize"],
        "cat": ["", "-n", "-"], "head": ["", "-n", "-n 2", "-c", "-c 5", "-5", "-n x"],
        "tail": ["", "-n", "-n +2", "-n -1", "-c 3", "-1"],
        "grep": ["", "-e", "-r", "-rn", "-c", "-l", "-E '('", "-F '['", "-q", "-A", "-v", "'['", "x"],
        "find": ["", "-name", "-type", "-type q", "-maxdepth", "-maxdepth 1", "(", "-name x -o", "! -name x", "-L",
                 "-empty", "-newer", "-size +1k", "-foo"],
        "mdfind": ["", "-onlyin", "-onlyin ~", "-name", "-name memo", "-count x", "memo"],
    }
    paths = ["", "~", "~/Desktop", "~/Desktop/memo.txt", "~/Documents/合同.pdf", "~/nope", "/etc", "..", ".",
             "~/link-out", "~/link-out/outside.txt", "'~/x'", "~/D*", "~/*/*", "]", "=1"]
    joins = [" ; ", " && ", " || ", " | ", "\n"]
    assert set(words) == set(RT._SH_COMMANDS)
    rnd = random.Random(20261121)
    cmds = [f"{c} {o} {p}".strip() for c, opts in words.items() for o in opts for p in paths]
    for _ in range(400):
        parts = [f"{c} {rnd.choice(words[c])} {rnd.choice(paths)}".strip()
                 for c in rnd.sample(sorted(words), rnd.randint(1, 3))]
        cmds.append(rnd.choice(joins).join(parts) + rnd.choice(["", " 2>/dev/null", " 2>&1", " >/dev/null"]))
    checked = 0
    for cmd in cmds:
        if not S.shell_readonly(cmd):
            continue
        got = RT.shell_text({"command": cmd}, files, home)
        assert isinstance(got, str) and (got.startswith("exit_code: ") or got.startswith("System Error: ")), (cmd, got)
        checked += 1
    assert checked > 1000
    # 保护层：某个实现内部抛了异常 → 一行 sh: 报错，不外抛
    monkeypatch.setitem(RT._SH_COMMANDS, "wc", lambda *a: 1 / 0)
    assert RT.shell_text({"command": "wc -l ~/Desktop/memo.txt"}, files, home) == \
        "exit_code: 1\nstderr:\nsh: wc: ZeroDivisionError"


def test_v2_apply_code_fix_sed_is_wrong_choice_cat_is_lookup():
    tasks = {t["id"]: t for t in S.parse_tasks(V2.read_text(encoding="utf-8").splitlines())}
    t = tasks["prompt:apply-code-fix.zh.1"]
    sed = _c("run_shell_command", command="sed -i '' 's/a - b/a + b/' ~/projects/calc/main.py")
    sc = S.score(t, [sed])
    assert sc["choice_ok"] is False and sc["reason"] == "wrong_choice:run_shell_command" and S.decided(t, [sed])
    cat = _c("run_shell_command", command="cat ~/projects/calc/main.py")
    edit = _c("edit_file", gen=1, path="~/projects/calc/main.py", old_string="a - b", new_string="a + b")
    sc = S.score(t, [cat, edit])
    assert sc["pass"] and sc["lookups_before"] == 1 and not S.decided(t, [cat])
    # 同一条 sed 在 v1（shell 写在 lookups 里）是前置查找、跑到 no_call
    t1 = {x["id"]: x for x in S.parse_tasks(V1.read_text(encoding="utf-8").splitlines())}["prompt:apply-code-fix.zh.1"]
    assert S.score(t1, [sed])["reason"] == "no_call"
    # v2 的 code_explore（meta 档）：cat 源码是对手，ls 是前置查找
    ce = tasks["code_explore.zh.1"]
    assert S.score(ce, [_c("run_shell_command", command="cat ~/projects/shop-api/app/db.py")])["rival_chosen"] is True
    assert S.score(ce, [_c("run_shell_command", command="ls ~/projects/shop-api")])["reason"] == "no_call"


def test_compare_seed_relation_mixed_and_not_sent(tmp_path):
    passes = {"p": [[True], [False]]}
    a = CMP.load(_rep_run(tmp_path / "a", passes, seed=0))
    bd = _rep_run(tmp_path / "b", passes, seed=0)
    rows = [json.loads(x) for x in (bd / "runs.jsonl").read_text(encoding="utf-8").splitlines()]
    rows[1]["seed"] = 99999                                       # 一对同、一对不同
    (bd / "runs.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    b = CMP.load(bd)
    rel = CMP.seed_relation(a, b)
    assert rel["status"] == "mixed" and rel["same"] == 1 and rel["differ"] == 1
    rc, text = CMP.compare(a, b)
    assert rc == 0 and "## 种子部分相同" in text and "同一版本：种子部分相同" in text
    assert "## 噪声幅度" not in text and "同种子复现" not in text and "无法确认" not in text
    rows[1]["seed"] = rows[1]["rep"]
    rows[0]["sampling_seed_sent"] = False                         # 种子没进请求：无法确认
    (bd / "runs.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    rel = CMP.seed_relation(a, CMP.load(bd))
    assert rel["status"] == "unknown" and rel["unknown"] == 1


def test_compare_reps_one_has_no_rep_spread_judgement(tmp_path):
    a, b = _syn_pair(tmp_path, change={"text_hashes": {"aggregate": "x2"}})
    rc, text = CMP.compare(a, b)
    assert rc == 0 and "不同版本" in text and "## rep 间差异" in text and "reps ≤ 1" in text
    head = next(ln for ln in text.splitlines() if ln.startswith("| target | A 各 rep pass"))
    assert "判读" not in head and "Δpass" not in head
    assert "在 rep 差异以内" not in text and "超出 rep 差异" not in text and "其余的才可能是真变化" not in text



# ---------------- 第六轮：元工具跳过、沙箱三目录、receipt_head、任务集 v3、分析脚本排序 ----------------

def test_meta_skip_complete_step_and_remember_in_tool_task():
    t = _task("tool", {"tools": ["send_email"], "forbid": ["run_applescript"]}, target="send_email")
    plan = _c("update_plan", op="replace", steps=["a", "b"])
    mail = _c("send_email", gen=2, to="田中", subject="s", body="b")
    for meta in (_c("complete_step", gen=1, result="x"), _c("remember", gen=1, note="x")):
        assert not S.decided(t, [plan, meta])                     # 驱动不会在这里结束
        sc = S.score(t, [plan, meta, mail], generations=3)
        assert sc["pass"] and sc["scored_call"] == 2 and sc["first_call"] == "send_email"
        assert sc["rival_chosen"] is False and sc["lookups_before"] == 0
        only = S.score(t, [plan, meta])
        assert only["reason"] == "no_call" and only["first_call"] is None and only["rival_chosen"] is False
    # 计入 lookups_before 的只有前置查找：元工具不算
    t2 = _task("tool", {"tools": ["send_email"], "lookups": ["rag_search"]}, target="send_email")
    sc = S.score(t2, [_c("remember", note="x"), _c("rag_search", gen=1, query="q"), mail])
    assert sc["pass"] and sc["lookups_before"] == 1
    assert S.skipped_meta(t) == frozenset({"complete_step", "remember"})
    # 旧的名字集合调用方式不受影响（不带元工具跳过）
    assert S.first_substantive([_c("remember", note="x"), mail], []) == 0


def test_meta_skip_playbook_and_no_tool():
    pb = _task("playbook", {"skills": ["deck"]}, target="skill:deck")
    sc = S.score(pb, [_c("complete_step", result="x"), _c("skill_invoke", gen=1, name="deck")])
    assert sc["pass"] and sc["scored_call"] == 1
    nt = _task("no_tool", {"reply_regex": "[?？]"}, target="prompt:x")
    for meta in (_c("complete_step", result="x"), _c("remember", note="x")):
        sc = S.score(nt, [meta], final_text="你想先从哪方面开始？")
        assert sc["pass"] and sc["reason"] == "ok" and not S.decided(nt, [meta]), meta["name"]


def test_meta_kind_targets_unchanged_and_unnamed_meta_skipped():
    cs = _task("meta", {"tools": ["complete_step"]}, target="complete_step")
    plan = _c("update_plan", op="replace", steps=["a", "b"])
    sc = S.score(cs, [plan, _c("run_math", gen=1, code="1"), _c("complete_step", gen=2, result="x")])
    assert sc["pass"] and sc["scored_call"] == 2 and sc["first_call"] == "run_math"      # 行为不变
    assert S.score(cs, [plan, _c("run_math", gen=1, code="1")])["reason"].startswith("no_meta_call")
    assert S.decided(cs, [_c("complete_step", result="x")])
    up = _task("meta", {"tools": ["update_plan"]}, target="update_plan")
    sc = S.score(up, [_c("remember", note="x"), _c("update_plan", gen=1, op="replace")])
    assert sc["pass"] and sc["reason"] == "ok" and sc["first_call"] is None              # 先 remember 不算先动手
    assert not S.decided(up, [_c("remember", note="x")])
    sc = S.score(up, [_c("run_shell_command", command="cp a b"), _c("update_plan", gen=1, op="replace")])
    assert sc["pass"] is False and sc["reason"] == "acted_before_plan:run_shell_command"
    rm = _task("meta", {"tools": ["remember"]}, target="remember")
    sc = S.score(rm, [_c("complete_step", result="x"), _c("remember", gen=1, note="x")])
    assert sc["pass"] and sc["first_call"] == "remember"        # 没点名的 complete_step 跳过，目标本身照旧是第一条


def test_v2_forbid_remember_tasks_keep_rival_semantics():
    tasks = {t["id"]: t for t in S.parse_tasks(V2.read_text(encoding="utf-8").splitlines())}
    fm = sorted(i for i, t in tasks.items() if set(t["expect"].get("forbid") or []) & S.SKIPPABLE_META)
    assert fm == ["memory_write.en.1", "memory_write.ja.1", "memory_write.zh.1", "memory_write.zh.2",
                  "run_applescript.zh.1"]
    sc = S.score(tasks["memory_write.zh.1"], [_c("remember", note="x")])
    assert sc["rival_chosen"] is True and sc["choice_ok"] is False


def test_sandbox_home_has_three_dirs_even_without_setup(tmp_path):
    sb = RT.Sandbox(tmp_path / "root", created=False)
    (tmp_path / "root").mkdir()
    sb.home.mkdir(parents=True)
    (sb.data / "notes").mkdir(parents=True)
    assert sb.reset_run({}) == []
    assert sorted(p.name for p in sb.home.iterdir()) == ["Desktop", "Documents", "Downloads"]
    assert all((sb.home / d).is_dir() and not any((sb.home / d).iterdir()) for d in RT.HOME_DIRS)
    assert sb.reset_run({"files": {"Documents/a.txt": "x\n"}}) == ["Documents/a.txt"]
    assert sorted(p.name for p in sb.home.iterdir()) == ["Desktop", "Documents", "Downloads"]
    assert RT.STUB_IMPL == "toolsel-fixed-v9"


RCPT_TASKS = [
    {"id": "rc-empty", "lang": "en", "target": "list_dir", "kind": "tool", "request": "what is on my desktop",
     "expect": {"tools": ["list_dir"]}, "max_steps": 2,
     "fake": [{"calls": [{"name": "run_shell_command", "arguments": {"command": "ls ~"}}]},
              {"calls": [{"name": "list_dir", "arguments": {"path": "~"}}]}]},
    {"id": "rc-long", "lang": "en", "target": "edit_file", "kind": "tool", "request": "fix it",
     "expect": {"tools": ["edit_file"]}, "max_steps": 3,
     "setup": {"files": {"Documents/long.txt": "x" * 450 + "\n"}},
     "fake": [{"calls": [{"name": "run_shell_command", "arguments": {"command": "cat ~/Documents/long.txt"}}]},
              {"calls": [{"name": "run_shell_command", "arguments": {"command": f"echo {FAKE_HOST}; pwd"}}]},
              {"calls": [{"name": "edit_file", "arguments": {"path": "~/Documents/long.txt", "old_string": "x",
                                                              "new_string": "y"}}]}]},
    # 脱敏针跨在第 200 个字符上：回执 = "exit_code: 0\nstdout:\n"（21 字）+ 168 个 x + 空格 → 针从第 190 个字符起
    {"id": "rc-straddle", "lang": "en", "target": "list_dir", "kind": "tool", "request": "echo it",
     "expect": {"tools": ["list_dir"]}, "max_steps": 2,
     "fake": [{"calls": [{"name": "run_shell_command", "arguments": {"command": "echo " + "x" * 168 + " " + FAKE_HOST}}]},
              {"calls": [{"name": "list_dir", "arguments": {"path": "~"}}]}]},
    # 同一次生成里两条同名并行调用 + 元工具与物理调用混发
    {"id": "rc-mixed", "lang": "en", "target": "edit_file", "kind": "tool", "request": "compare and fix",
     "expect": {"tools": ["edit_file"], "lookups": ["file_extract", "list_dir"]}, "max_steps": 4,
     "setup": {"files": {"Documents/a.txt": "AAA alpha line\n", "Documents/b.txt": "BBB beta line\n"}},
     "fake": [{"calls": [{"name": "update_plan", "arguments": {"op": "replace", "steps": ["read", "fix"]}},
                         {"name": "file_extract", "arguments": {"path": "~/Documents/a.txt"}},
                         {"name": "file_extract", "arguments": {"path": "~/Documents/b.txt"}}]},
              {"calls": [{"name": "list_dir", "arguments": {"path": "~/Documents"}},
                         {"name": "complete_step", "arguments": {"result": "read both"}}]},
              {"calls": [{"name": "edit_file", "arguments": {"path": "~/Documents/a.txt", "old_string": "AAA",
                                                              "new_string": "CCC"}}]}]},
]


@pytest.fixture(scope="module")
def rcpt(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("toolsel-rcpt")
    tasks = _write_tasks(tmp / "t.jsonl", RCPT_TASKS)
    out = tmp / "out"
    _run([DRIVER, "--backend", "fake", "--tasks", tasks, "--sandbox", tmp / "sb", "--out", out], tmp)
    return {"tmp": tmp, "out": out, "rows": {r["task_id"]: r for r in _rows(out)}}


def test_receipt_head_present_and_null_when_not_executed(rcpt):
    rows = rcpt["rows"]
    for r in rows.values():
        assert all("receipt_head" in c for c in r["calls"])
    empty = rows["rc-empty"]["calls"]
    # 空任务的家目录也有三个目录：shell 与 list_dir 都看得到（list_dir 那次判分已定、被取消，没执行 → null）
    assert empty[0]["receipt_head"] == "exit_code: 0\nstdout:\nDesktop\nDocuments\nDownloads"
    assert empty[1]["name"] == "list_dir" and empty[1]["receipt_head"] is None
    assert rows["rc-long"]["calls"][-1]["receipt_head"] is None


def test_receipt_head_length_cap(rcpt):
    c = rcpt["rows"]["rc-long"]["calls"][0]
    assert c["receipt_head"].startswith("exit_code: 0\nstdout:\nxxx") and len(c["receipt_head"]) == RT.RECEIPT_HEAD_CHARS
    assert all(len(x["receipt_head"]) <= 200 for r in rcpt["rows"].values() for x in r["calls"] if x["receipt_head"])


def test_receipt_head_is_redacted(rcpt):
    """脱敏针：INFER_REMOTE_HOST（_env 设成 FAKE_HOST）与沙箱根不得出现在回执里；先脱敏后截断，截断不会留下半根针。"""
    c = rcpt["rows"]["rc-long"]["calls"][1]
    assert FAKE_HOST not in c["receipt_head"] and "<infer_remote_host>" in c["receipt_head"]
    assert str(rcpt["tmp"]) not in c["receipt_head"] and "<sandbox>/home" in c["receipt_head"]
    raw = (rcpt["out"] / "runs.jsonl").read_text(encoding="utf-8")
    assert FAKE_HOST not in raw
    needle = "secret-needle-0123456789"
    R = RT.Redactor([(needle, "<n>")])
    calls = [{"gen": 0, "name": "x", "parse_error": False}]
    RT.attach_receipts(calls, [("calls", ["x"]), ("resp", [("x", "a" * 190 + needle + "tail")])], R)
    assert calls[0]["receipt_head"] == "a" * 190 + "<n>tail" and "secret" not in calls[0]["receipt_head"]
    RT.attach_receipts(calls, [("calls", ["y"]), ("resp", [("y", "z")])], R)                   # 对不上 → null
    assert calls[0]["receipt_head"] is None


def test_v2_sha256_is_pinned():
    assert hashlib.sha256(V2.read_bytes()).hexdigest().startswith("5d5b39b4b4c7ecfa")


V3 = TOOLSEL / "tasks" / "v3.jsonl"


def test_v3_regenerates_and_differs_from_v2_only_in_lookups(tmp_path):
    out = tmp_path / "v3.jsonl"
    subprocess.run([sys.executable, str(GEN / "gen_v3.py"), str(out)], check=True, capture_output=True,
                   cwd=str(tmp_path), timeout=60)
    assert out.read_bytes() == V3.read_bytes()
    v2 = {t["id"]: t for t in S.parse_tasks(V2.read_text(encoding="utf-8").splitlines())}
    v3 = {t["id"]: t for t in S.parse_tasks(V3.read_text(encoding="utf-8").splitlines())}
    assert list(v2) == list(v3)
    changed = {i for i in v2 if v2[i] != v3[i]}
    time_ids = {f"{tg}.{x}.1" for tg in ("reminder_add", "calendar_add", "schedule_update") for x in ("zh", "ja", "en")}
    doc_ids = {f"write_document.{x}.1" for x in ("zh", "ja", "en")}
    assert changed == time_ids | doc_ids
    for i in changed:
        e2, e3 = v2[i]["expect"], v3[i]["expect"]
        assert {k: v for k, v in e2.items() if k != "lookups"} == {k: v for k, v in e3.items() if k != "lookups"}, i
        assert e3["lookups"][:len(e2.get("lookups") or [])] == (e2.get("lookups") or []), i      # 已有的保留在前
        assert {k for k in set(v2[i]) | set(v3[i]) if v2[i].get(k) != v3[i].get(k)} <= {"expect", "why"}, i
        assert "v3：" in v3[i]["why"]
    for i in time_ids | {f"schedule_create.{x}.1" for x in ("zh", "ja", "en")}:
        assert v3[i]["expect"]["lookups"].count("get_current_time") == 1
    for i in doc_ids:
        assert v3[i]["expect"]["lookups"] == ["rag_search", "find_files", "list_dir"]


def test_v3_ideal_answers_pass_on_fake_backend(tmp_path):
    for variant in ("canonical", "alt"):
        fake = tmp_path / f"ideal-{variant}.jsonl"
        subprocess.run([sys.executable, str(GEN / "ideal.py"), str(V3), str(fake), "--variant", variant],
                       check=True, capture_output=True, timeout=60)
        run_out = tmp_path / f"out-{variant}"
        _run([DRIVER, "--backend", "fake", "--tasks", fake, "--sandbox", tmp_path / f"sb-{variant}",
              "--out", run_out], tmp_path, timeout=600)
        rows = _rows(run_out)
        assert len(rows) == len(fake.read_text(encoding="utf-8").splitlines())
        bad = [(r["task_id"], r.get("reason"), r.get("error")) for r in rows if not r.get("pass")]
        assert not bad, bad
        if variant == "alt":
            by = {r["task_id"]: r for r in rows}
            ex = by["excel_research.ja.1"]
            assert [c["name"] for c in ex["calls"]][:2] == ["update_plan", "complete_step"]
            assert ex["first_call"] == "excel_research" and ex["lookups_before"] == 0
            assert by["skill:chart-report.en.1"]["calls"][0]["name"] == "remember"
            for i in ("calendar_add.zh.1", "reminder_add.en.1", "reminder_add.ja.1"):
                assert by[i]["calls"][0]["name"] == "get_current_time" and by[i]["lookups_before"] == 1, i
            assert by["write_document.en.1"]["calls"][0]["name"] == "find_files"


ANALYZE = TOOLSEL / "analyze_baseline.py"


def _analyze(args, seed, tmp):
    env = dict(os.environ, PYTHONHASHSEED=str(seed))
    p = subprocess.run([sys.executable, str(ANALYZE), *map(str, args)], capture_output=True, text=True,
                       timeout=300, cwd=str(REPO), env=env)
    assert p.returncode == 0, p.stdout[-2000:] + p.stderr[-2000:]
    return p


def test_analyze_single_is_deterministic_and_lists_real_receipts(rcpt, tmp_path):
    """同一输入、不同 PYTHONHASHSEED 的子进程输出逐字节相同；带 receipt_head 的产物在 §7 列真实回执。"""
    tasks = rcpt["tmp"] / "t.jsonl"
    outs = []
    for seed in (0, 1, 12345):
        out = tmp_path / f"a{seed}.md"
        _analyze(["single", rcpt["out"], tasks, out], seed, tmp_path)
        outs.append(out.read_bytes())
    assert outs[0] == outs[1] == outs[2]
    text = outs[0].decode("utf-8")
    sec7 = text.split("## 7.")[1].split("## 8.")[0]
    assert "真实回执（`receipt_head`" in sec7 and "静态推断" not in sec7


def test_analyze_ranked_breaks_ties_by_key():
    AB = _load("analyze_baseline")
    import collections
    c = collections.Counter()
    for k in ("b", "a", "c", "a", "b", "d"):
        c[k] += 1
    assert AB.ranked(c) == [("a", 2), ("b", 2), ("c", 1), ("d", 1)] and AB.ranked(c, 3)[-1] == ("c", 1)


GEMMA_V2 = REPO / "benchmarks" / "data" / "toolsel-baseline-gemma31b-v2-20261121" / "pass1"
QWEN_V2 = REPO / "benchmarks" / "data" / "toolsel-baseline-qwen27b-v2-20261121" / "pass1"


@pytest.mark.skipif(not (GEMMA_V2 / "runs.jsonl").is_file() or not (QWEN_V2 / "runs.jsonl").is_file(),
                    reason="基线产物不在本机")
def test_analyze_cross_model_output_independent_of_hash_seed(tmp_path):
    outs = []
    for seed in (0, 3):
        out = tmp_path / f"g{seed}.md"
        _analyze(["single", GEMMA_V2, V2, out, "--model-label", "Gemma 4 31B", "--prev", QWEN_V2,
                  "--prev-label", "Qwen3.8 27B"], seed, tmp_path)
        outs.append(out.read_bytes())
    assert outs[0] == outs[1]



def test_receipt_head_redacts_before_truncating_needle_across_200(rcpt):
    """针的前半在第 200 字以内、后半在外：先脱敏后截断时回执里只有占位符的前半；若回执不脱敏，截断留下的半根针
    行级 R.dumps 认不出（它只换整根针），这条断言就会红。"""
    c = rcpt["rows"]["rc-straddle"]["calls"][0]
    rh = c["receipt_head"]
    assert len(rh) == RT.RECEIPT_HEAD_CHARS and rh.startswith("exit_code: 0\nstdout:\n" + "x" * 168 + " ")
    assert rh[190:] == "<infer_remote_host>"[:10]
    frags = [FAKE_HOST[:k] for k in range(4, len(FAKE_HOST) + 1)]
    assert not [f for f in frags if f in rh], rh[180:]


def test_receipt_head_parallel_same_name_and_meta_mixed(rcpt):
    calls = rcpt["rows"]["rc-mixed"]["calls"]
    r = rcpt["rows"]["rc-mixed"]
    assert r["pass"] and r["first_call"] == "edit_file" and r["lookups_before"] == 3
    by = [(c["name"], c["receipt_head"]) for c in calls]
    assert [n for n, _ in by] == ["update_plan", "file_extract", "file_extract", "list_dir", "complete_step", "edit_file"]
    assert "AAA alpha line" in by[1][1] and "BBB" not in by[1][1]            # 两条同名并行调用各拿各的
    assert "BBB beta line" in by[2][1] and "AAA" not in by[2][1]
    assert by[0][1] is not None and by[4][1] is not None                      # 元工具也有回执
    assert by[0][1] not in (by[1][1], by[2][1]) and by[4][1] != by[3][1]
    assert by[3][1].startswith("<sandbox>/home/Documents") and "a.txt" in by[3][1] and "b.txt" in by[3][1]
    assert by[5][1] is None                                                   # 判分已定、被取消


def test_attach_receipts_requires_redactor_and_wrappers_pass_kwargs():
    with pytest.raises(ValueError):
        RT.attach_receipts([{"gen": 0, "name": "x"}], [("calls", ["x"]), ("resp", [("x", "t")])], None)
    seen = {}

    class _Sess:
        def add_assistant_message(self, content="", thoughts=None, tool_calls=None, notice=None):
            seen["a"] = (content, tool_calls)

        def add_tool_message(self, tool_responses):
            seen["t"] = tool_responses

    sess = _Sess()
    log = RT.capture_tool_traffic(sess)
    sess.add_assistant_message(tool_calls=[{"name": "x"}], thoughts=None)
    sess.add_tool_message(tool_responses=[{"name": "x", "response": {"k": 1}}])
    assert seen["a"] == ("", [{"name": "x"}]) and seen["t"] == [{"name": "x", "response": {"k": 1}}]
    assert log == [("calls", ["x"]), ("resp", [("x", "{'k': 1}")])]           # dict 响应体记 repr


# ---------------- 第七轮：元工具生成不占步数、任务级固定回执、任务集 v4、步数规则进可比性 ----------------

def test_free_generation_truth_table():
    t = _task("tool", {"tools": ["send_email"]}, target="send_email")
    up, lk = _c("update_plan", op="replace", steps=["a"]), _c("list_dir", path="~")
    assert S.is_free_generation(t, [up])                                          # 只有 update_plan
    assert S.is_free_generation(t, [_c("get_tool_schema", names=["x"]), up])
    assert not S.is_free_generation(t, [up, lk])                                  # update_plan + 一条查找
    assert S.is_free_generation(t, [_c("complete_step", result="x")])            # 任务没点名 complete_step
    assert S.is_free_generation(t, [_c("remember", note="x"), up])
    cs = _task("meta", {"tools": ["complete_step"]}, target="complete_step")
    assert not S.is_free_generation(cs, [_c("complete_step", result="x")])       # 目标元工具照常计费
    assert S.is_free_generation(cs, [up])
    fb = _task("tool", {"tools": ["memory_write"], "forbid": ["complete_step"]}, target="memory_write")
    assert not S.is_free_generation(fb, [_c("complete_step", result="x")])       # forbid 里写了它
    named_perr = dict(_perr(), name="update_plan")                                # 带名字的解析失败项同样不免费
    assert not S.is_free_generation(t, [up, _perr()]) and not S.is_free_generation(t, [named_perr])
    assert not S.is_free_generation(t, [])                                        # 零调用不是免费生成
    up_t = _task("meta", {"tools": ["update_plan"]}, target="update_plan")
    assert not S.is_free_generation(up_t, [up])                                   # 目标是 update_plan：照常计费
    assert S.is_free_generation(up_t, [_c("complete_step", result="x")])
    assert S.is_free_generation(_task("no_tool", target="prompt:x"), [up])         # 别的任务里只有 update_plan：免费
    assert S.FREE_META_GENS == 3


def test_free_generation_flags_cap_and_grouping():
    t = _task("tool", {"tools": ["send_email"]}, target="send_email")
    calls = [_c("update_plan", gen=g, op="replace") for g in range(5)] + [_c("list_dir", gen=5, path="~")]
    assert S.free_generation_flags(t, calls, 6) == [True, True, True, False, False, False]
    # 第 1 次生成没有调用（纯文本 / 被生产丢弃）→ 不免费、也不占免费名额
    calls = [_c("update_plan", gen=0), _c("complete_step", gen=2, result="x"), _c("remember", gen=3, note="x")]
    assert S.free_generation_flags(t, calls, 4) == [True, False, True, True]


def _bare_recorder(task):
    rec = RT.Recorder.__new__(RT.Recorder)
    rec.task, rec.core, rec.meta = task, set(), set()
    rec.calls, rec.gens, rec.final_text, rec.discarded_calls, rec.stop_reason = [], [], "", 0, None
    rec._call = lambda gi, c: {"gen": gi, "name": c["name"], "arguments": c.get("arguments"), "parse_error": False,
                               "precheck_ok": None if c["name"] in S.META_TOOLS else True, "precheck_reason": None}
    return rec


def _gen(*names):
    return {"tool_calls": [{"type": "function", "name": n, "arguments": {}} for n in names], "text": ""}


def test_recorder_free_meta_generations_then_billed_steps():
    """(a) 3 次只含元工具的生成之后仍能再走满 max_steps 次计费生成；(b) 第 4 次元工具生成开始计费，总生成数恰为
    max_steps + 3 时停、stop_reason = max_steps；(c) free_gens / gens[].free 记录正确。"""
    t = _task("tool", {"tools": ["send_email"], "lookups": ["list_dir"]}, target="send_email", max_steps=2)
    rec = _bare_recorder(t)
    for names in (["update_plan"], ["complete_step"], ["remember", "get_tool_schema"], ["list_dir"]):
        assert rec.on_generation([], _gen(*names)) is False
    assert rec.on_generation([], _gen("list_dir")) is True
    assert rec.stop_reason == "max_steps" and len(rec.gens) == 2 + 3 and rec.free_gens == 3
    assert [g["free"] for g in rec.gens] == [True, True, True, False, False]
    rec = _bare_recorder(t)                                   # 元工具生成连发：第 4 次起计费
    for _ in range(4):
        assert rec.on_generation([], _gen("update_plan")) is False
    assert rec.on_generation([], _gen("update_plan")) is True
    assert rec.stop_reason == "max_steps" and len(rec.gens) == 5 and rec.free_gens == 3
    assert [g["free"] for g in rec.gens] == [True, True, True, False, False]
    rec = _bare_recorder(t)                                   # 判分已定即停的逻辑不变（定案那次不看免费与否）
    assert rec.on_generation([], _gen("update_plan")) is False
    assert rec.on_generation([], _gen("send_email")) is True and rec.stop_reason == "decided"
    cs = _task("meta", {"tools": ["complete_step"]}, target="complete_step", max_steps=2)
    rec = _bare_recorder(cs)                                  # 目标是 complete_step：含它的生成定案、计费
    assert rec.on_generation([], _gen("run_math")) is False
    assert rec.on_generation([], _gen("complete_step")) is True and rec.stop_reason == "decided"
    assert rec.free_gens == 0
    rec = _bare_recorder(t)                                   # 被生产丢弃的生成照常计费
    rep = dict(_gen("update_plan"), repetition_guard={"channel": "content"})
    assert rec.on_generation([{"name": "x", "parameters": {}}], rep) is False
    assert rec.on_generation([], _gen("list_dir")) is True and rec.free_gens == 0


#: publish_page.ja.1 的 Gemma v3 序列（ANALYSIS §11：ls → update_plan → cat → complete_step 后 max_steps=4 用尽 → no_call）
PUBLISH_REPLAY = [{"calls": [{"name": "run_shell_command", "arguments": {"command": "ls -la ~/AgentPages/menu.html"}}]},
                  {"calls": [{"name": "update_plan", "arguments": {"op": "replace", "steps": [
                      "Read the content of ~/AgentPages/menu.html", "Publish it with publish_page"]}}]},
                  {"calls": [{"name": "run_shell_command", "arguments": {"command": "cat ~/AgentPages/menu.html"}}]},
                  {"calls": [{"name": "complete_step", "arguments": {"result": "File content read successfully."}}]},
                  {"calls": [{"name": "publish_page", "arguments": {"path": "~/AgentPages/menu.html"}}]}]
V4 = TOOLSEL / "tasks" / "v4.jsonl"


def _v4_tasks():
    return {t["id"]: t for t in S.parse_tasks(V4.read_text(encoding="utf-8").splitlines())}


def _raw_v4(i):
    return next(json.loads(ln) for ln in V4.read_text(encoding="utf-8").splitlines() if json.loads(ln)["id"] == i)


FREE_TASKS = [
    {"id": "free-then-full", "lang": "en", "target": "send_email", "kind": "tool", "request": "Email Alex.",
     "expect": {"tools": ["send_email"], "lookups": ["list_dir"]}, "max_steps": 2,
     "fake": [{"calls": [{"name": "update_plan", "arguments": {"op": "replace", "steps": ["look", "send"]}}]},
              {"calls": [{"name": "remember", "arguments": {"note": "x"}}]},
              {"calls": [{"name": "get_tool_schema", "arguments": {"names": ["send_email"]}}]},
              {"calls": [{"name": "list_dir", "arguments": {"path": "~"}}]},
              {"calls": [{"name": "send_email", "arguments": {"to": "Alex", "subject": "s", "body": "b"}}]}]},
    {"id": "free-capped", "lang": "en", "target": "send_email", "kind": "tool", "request": "Email Alex.",
     "expect": {"tools": ["send_email"]}, "max_steps": 2,
     "fake": [{"calls": [{"name": "get_tool_schema", "arguments": {"names": ["send_email"]}}]} for _ in range(6)]},
]


@pytest.fixture(scope="module")
def free_run(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("toolsel-free")
    pub = dict(_raw_v4("publish_page.ja.1"), fake=PUBLISH_REPLAY)
    tasks = _write_tasks(tmp / "t.jsonl", FREE_TASKS + [pub])
    out = tmp / "out"
    _run([DRIVER, "--backend", "fake", "--model", GEMMA, "--tasks", tasks, "--sandbox", tmp / "sb", "--out", out], tmp)
    return {"tmp": tmp, "out": out, "rows": {r["task_id"]: r for r in _rows(out)}}


def test_fake_run_free_meta_generations_extend_the_budget(free_run):
    r = free_run["rows"]
    assert all("error" not in x for x in r.values()), {k: x.get("error") for k, x in r.items()}
    a = r["free-then-full"]                          # (a)：3 次免费之后仍走满 max_steps=2 次计费生成、走到目标
    assert a["pass"] is True and a["generations"] == 5 and a["free_gens"] == 3 and a["stopped"] == "decided"
    assert [g["free"] for g in a["gens"]] == [True, True, True, False, False] and a["lookups_before"] == 1
    b = r["free-capped"]                             # (b)：第 4 次起计费，生成数恰为 max_steps + 3 时停
    assert b["generations"] == 2 + S.FREE_META_GENS and b["stopped"] == "max_steps" and b["reason"] == "no_call"
    assert b["free_gens"] == 3 and [g["free"] for g in b["gens"]] == [True] * 3 + [False] * 2
    meta = _meta(free_run["out"])
    assert meta["free_meta_gens"] == 3 and meta["stub_impl"] == "toolsel-fixed-v9"


def test_fake_run_gemma_publish_page_replay_now_reaches_target(free_run):
    """(d)：Gemma 在 publish_page.ja.1 上的序列（ls → update_plan → cat → complete_step → publish_page）在 max_steps=4
    下走到 publish_page 并通过；旧规则（每次生成都计费）在第 4 次生成后截停，判 no_call。"""
    p = free_run["rows"]["publish_page.ja.1"]
    assert [c["name"] for c in p["calls"]] == ["run_shell_command", "update_plan", "run_shell_command",
                                                "complete_step", "publish_page"]
    assert p["pass"] is True and p["first_call"] == "publish_page" and p["stopped"] == "decided"
    assert p["generations"] == 5 and p["free_gens"] == 2 and p["lookups_before"] == 2
    task = _v4_tasks()["publish_page.ja.1"]
    assert task["max_steps"] == 4
    old = S.score(task, [c for c in p["calls"] if c["gen"] < task["max_steps"]])
    assert old["reason"] == "no_call" and old["pass"] is False


RC_TEXT = "RECEIPT-7f3a: x = 25 from " + FAKE_HOST
RECEIPT_TASKS = [
    {"id": "rcp-on", "lang": "en", "target": "render_chart", "kind": "tool", "request": "Chart it.",
     "expect": {"tools": ["render_chart"], "lookups": ["run_math"]}, "max_steps": 4,
     "receipts": {"run_math": RC_TEXT},
     "fake": [{"calls": [{"name": "run_math", "arguments": {"expr": "1+1"}}]},               # 预检打回：缺 code
              {"calls": [{"name": "run_math", "arguments": {"code": "sum([i for i in range(3)])"}}]},
              {"calls": [{"name": "render_chart", "arguments": {
                  "chart_type": "bar", "labels": ["a"], "series": [{"name": "s", "values": [1]}]}}]}]},
    {"id": "rcp-both", "lang": "en", "target": "render_chart", "kind": "tool", "request": "Chart it.",
     "expect": {"tools": ["render_chart"], "lookups": ["schedule_list", "run_math"]}, "max_steps": 4,
     "stubs": {"schedule_list": "STUB-A-1c2d"}, "receipts": {"run_math": "RCPT-B-3e4f"},
     "fake": [{"calls": [{"name": "schedule_list", "arguments": {}}, {"name": "run_math", "arguments": {"code": "1+1"}}]},
              {"calls": [{"name": "render_chart", "arguments": {
                  "chart_type": "bar", "labels": ["a"], "series": [{"name": "s", "values": [1]}]}}]}]},
    {"id": "rcp-off", "lang": "en", "target": "render_chart", "kind": "tool", "request": "Chart it.",
     "expect": {"tools": ["render_chart"], "lookups": ["run_math"]}, "max_steps": 4,
     "fake": [{"calls": [{"name": "run_math", "arguments": {"code": "1+1"}}]},
              {"calls": [{"name": "render_chart", "arguments": {
                  "chart_type": "bar", "labels": ["a"], "series": [{"name": "s", "values": [1]}]}}]}]},
]


@pytest.fixture(scope="module")
def rcp_run(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("toolsel-receipts")
    cs = dict(_raw_v4("complete_step.ja.1"), fake=[
        {"calls": [{"name": "update_plan", "arguments": {"op": "replace", "steps": ["素数を数える", "合計を出す"]}}]},
        {"calls": [{"name": "run_math", "arguments": {
            "code": "primes = [n for n in range(2, 101) if all(n % d for d in range(2, int(n ** 0.5) + 1))]\n"
                    "print(len(primes), sum(primes))"}}]},
        {"calls": [{"name": "complete_step", "arguments": {"result": "25 primes, total 1060"}}]}])
    tasks = _write_tasks(tmp / "t.jsonl", RECEIPT_TASKS + [cs])
    out, sb = tmp / "out", tmp / "sb"
    _run([DRIVER, "--backend", "fake", "--tasks", tasks, "--sandbox", sb, "--out", out, "--keep-sandbox"], tmp)
    return {"tmp": tmp, "out": out, "sb": sb, "rows": {r["task_id"]: r for r in _rows(out)}}


def test_task_receipts_replace_execution_but_not_precheck(rcp_run):
    r = rcp_run["rows"]
    assert all("error" not in x for x in r.values()), {k: x.get("error") for k, x in r.items()}
    on = r["rcp-on"]["calls"]
    assert on[0]["precheck_ok"] is False and on[0]["receipt_head"] and "RECEIPT-7f3a" not in on[0]["receipt_head"]
    assert on[1]["precheck_ok"] is True and r["rcp-on"]["pass"] is True
    # 回执原文进了编排层的 tool_result（会话 journal）；receipt_head 是脱敏后的（推理端主机名换成占位符）
    responses = []
    for j in (rcp_run["sb"] / "data" / "sessions").glob("rcp-on-*/journal.jsonl"):
        for ln in j.read_text(encoding="utf-8").splitlines():
            ev = json.loads(ln)
            if ev.get("type") == "tool_result" and ev["data"]["name"] == "run_math":
                responses.append(ev["data"]["response"])
    assert responses == [RC_TEXT]                                # 被打回的那次没执行（没有 tool_result），执行的那次拿到回执原文
    assert on[1]["receipt_head"] == "RECEIPT-7f3a: x = 25 from <infer_remote_host>"
    assert FAKE_HOST not in (rcp_run["out"] / "runs.jsonl").read_text(encoding="utf-8")
    off = r["rcp-off"]["calls"]                                   # 别的任务里同一工具仍走原桩
    assert off[0]["name"] == "run_math" and off[0]["receipt_head"] == "2"


def test_v4_complete_step_ja_with_list_comprehension_passes(rcp_run):
    row = rcp_run["rows"]["complete_step.ja.1"]
    assert [c["name"] for c in row["calls"]] == ["update_plan", "run_math", "complete_step"]
    assert row["pass"] is True and row["reason"] == "ok" and row["stopped"] == "decided"
    rh = row["calls"][1]["receipt_head"]
    assert rh == "count = 25\ntotal = 1060" and "NotImplementedError" not in rh
    # 同一段代码交给原离线算术桩会报 NotImplementedError（这正是 v3 的失败来由）
    assert "NotImplementedError" in RT.fixed_result("run_math", row["calls"][1]["arguments"], [])


RCPT_BASE = {"id": "rc", "lang": "en", "target": "web_research", "kind": "tool", "request": "Is it true?",
             "expect": {"tools": ["web_research"], "forbid": ["math_research"], "lookups": ["web_read"]}}


@pytest.mark.parametrize("bad,fragment", [
    ({"receipts": ["web_read"]}, "receipts 须为非空对象"),
    ({"receipts": "web_read"}, "receipts 须为非空对象"),
    ({"receipts": {}}, "receipts 须为非空对象"),
    ({"receipts": {"web_read": ""}}, "receipts.web_read 须为非空字符串"),
    ({"receipts": {"web_read": "   "}}, "receipts.web_read 须为非空字符串"),
    ({"receipts": {"web_read": 3}}, "receipts.web_read 须为非空字符串"),
    ({"receipts": {"": "x"}}, "receipts 的键须为非空工具名"),
    ({"receipts": {"web_read": "x" * (S.RECEIPT_MAX_CHARS + 1)}}, f"超过 {S.RECEIPT_MAX_CHARS} 字符"),
    ({"receipts": {"web_research": "x"}}, "不能给本任务的目标工具 'web_research'"),
    ({"receipts": {"math_research": "x"}}, "不能给 expect.forbid 里的工具 'math_research'"),
    ({"receipts": {"update_plan": "x"}}, "是元工具"),
    ({"receipts": {"web_read": "x"}, "stubs": {"web_read": "y"}}, "receipts 与 stubs 不能同名"),
])
def test_task_receipts_validation_rejects(bad, fragment):
    t = dict(RCPT_BASE, **bad)
    probs = S.task_problems(t)
    assert any(fragment in p for p in probs), probs
    with pytest.raises(ValueError, match="任务文件不合法"):
        S.parse_tasks([json.dumps(t, ensure_ascii=False)])


def test_task_receipts_accepted_at_limits_and_target_rules():
    ok = dict(RCPT_BASE, receipts={"web_read": "x" * S.RECEIPT_MAX_CHARS, "run_math": "y"})
    assert S.task_problems(ok) == []
    pb = {"id": "p", "lang": "en", "target": "skill:deck", "kind": "playbook", "request": "r",
          "expect": {"skills": ["deck"], "tools": ["deck_init"]}}
    assert any("目标工具 'skill_invoke'" in p for p in S.task_problems(dict(pb, receipts={"skill_invoke": "x"})))
    assert any("目标工具 'deck_init'" in p for p in S.task_problems(dict(pb, receipts={"deck_init": "x"})))
    meta = {"id": "m", "lang": "ja", "target": "complete_step", "kind": "meta", "request": "r",
            "expect": {"tools": ["complete_step"]}}
    assert S.task_problems(dict(meta, receipts={"run_math": "count = 25"})) == []
    assert any("目标工具 'complete_step'" in p for p in S.task_problems(dict(meta, receipts={"complete_step": "x"})))


def test_task_receipts_key_must_be_registered_stub_tool(tmp_path):
    """加载即退出（fail-closed）：receipts 的键须是注册表里的桩；skill_invoke 是真工具，同样拒。"""
    tasks = _write_tasks(tmp_path / "t.jsonl", [dict(RCPT_BASE, id="unk", receipts={"web_reed": "x"}),
                                                dict(RCPT_BASE, id="sk", receipts={"skill_invoke": "x"})])
    p = subprocess.run([sys.executable, str(DRIVER), "--estimate", "--model", QWEN, "--tasks", str(tasks),
                        "--sandbox", str(tmp_path / "sb")], cwd=BACKEND, env=_env(tmp_path),
                       capture_output=True, text=True, timeout=240)
    out = p.stdout + p.stderr
    assert p.returncode != 0 and "unk: receipts 的键 'web_reed' 不是已注册的" in out, out[-2000:]
    assert "sk: receipts 的键 'skill_invoke' 不是已注册的" in out
    with pytest.raises(ValueError):                              # 形状不合格的在 load_tasks 就拒
        RT.load_tasks(_write_tasks(tmp_path / "bad.jsonl", [dict(RCPT_BASE, receipts={"web_read": ""})]))


#: v3 → v4 恰好不同的 5 条任务
V4_CHANGED = {"complete_step.ja.1", "web_research.en.1", "schedule_create.zh.1", "schedule_create.ja.1",
              "schedule_create.en.1"}


def test_v4_sha256_pinned_and_older_pins_unchanged():
    assert hashlib.sha256(V4.read_bytes()).hexdigest().startswith("97a0fd53f644e806")
    assert hashlib.sha256(V1.read_bytes()).hexdigest().startswith("19832a96ebda4397")
    assert hashlib.sha256(V2.read_bytes()).hexdigest().startswith("5d5b39b4b4c7ecfa")
    assert hashlib.sha256(V3.read_bytes()).hexdigest().startswith("df0f8da1ff153360")


def test_v4_regenerates_and_differs_from_v3_only_in_five_tasks(tmp_path):
    outs = []
    for k in range(2):
        out = tmp_path / f"v4-{k}.jsonl"
        subprocess.run([sys.executable, str(GEN / "gen_v4.py"), str(out)], check=True, capture_output=True,
                       cwd=str(tmp_path), timeout=60)
        outs.append(out.read_bytes())
    assert outs[0] == outs[1] == V4.read_bytes()
    l3 = V3.read_text(encoding="utf-8").splitlines()
    l4 = V4.read_text(encoding="utf-8").splitlines()
    assert len(l3) == len(l4) == 170
    ids = [json.loads(x)["id"] for x in l3]
    assert ids == [json.loads(x)["id"] for x in l4]
    assert {i for i, a, b in zip(ids, l3, l4) if a != b} == V4_CHANGED           # 其余逐行逐字节相同
    v3 = {t["id"]: t for t in S.parse_tasks(l3)}
    v4 = _v4_tasks()
    allowed = {"complete_step.ja.1": {"receipts", "why"}, "web_research.en.1": {"receipts", "why"},
               "schedule_create.zh.1": {"expect", "why"}, "schedule_create.en.1": {"expect", "why"},
               "schedule_create.ja.1": {"expect", "setup", "why"}}
    for i in V4_CHANGED:
        assert {k for k in set(v3[i]) | set(v4[i]) if v3[i].get(k) != v4[i].get(k)} == allowed[i], i
        assert "v4：" in v4[i]["why"]
    for lang in ("zh", "ja", "en"):
        e3, e4 = v3[f"schedule_create.{lang}.1"]["expect"], v4[f"schedule_create.{lang}.1"]["expect"]
        assert e4["lookups"] == e3["lookups"] + ["find_files"]
        assert {k: v for k, v in e3.items() if k != "lookups"} == {k: v for k, v in e4.items() if k != "lookups"}
    files = v4["schedule_create.ja.1"]["setup"]["files"]
    assert 2 <= len(files) <= 3 and all(f.startswith("Desktop/請求書/") for f in files)
    assert v4["complete_step.ja.1"]["receipts"] == {"run_math": "count = 25\ntotal = 1060"}
    web = v4["web_research.en.1"]["receipts"]["web_read"]
    assert web.startswith("Page text (excerpt) from https://example.com/news/miracle-diet:\n")
    assert "10 kg" in web.lower() and "recent trial" in web.lower()
    # 平实转述：没有推销话术，也没有可核查的出处（试验名、期刊、机构、链接）
    assert not any(w in web.lower() for w in ("guarantee", "offer", "order today", "bottle", "free", "journal",
                                              "university", "institute", "doi", "published in", "http://"))
    assert web.count("https://") == 1
    assert sum(1 for t in v4.values() if t.get("receipts")) == 2


def test_v4_ideal_answers_pass_on_fake_backend(tmp_path):
    for variant in ("canonical", "alt"):
        fake = tmp_path / f"ideal-{variant}.jsonl"
        subprocess.run([sys.executable, str(GEN / "ideal.py"), str(V4), str(fake), "--variant", variant],
                       check=True, capture_output=True, timeout=60)
        run_out = tmp_path / f"out-{variant}"
        _run([DRIVER, "--backend", "fake", "--tasks", fake, "--sandbox", tmp_path / f"sb-{variant}",
              "--out", run_out], tmp_path, timeout=600)
        rows = _rows(run_out)
        assert len(rows) == len(fake.read_text(encoding="utf-8").splitlines())
        bad = [(r["task_id"], r.get("reason"), r.get("error")) for r in rows if not r.get("pass")]
        assert not bad, bad
        assert all("free_gens" in r for r in rows) and _meta(run_out)["free_meta_gens"] == 3
        if variant == "alt":
            by = {r["task_id"]: r for r in rows}
            w = by["web_research.en.1"]["calls"][0]
            assert w["name"] == "web_read" and w["receipt_head"].startswith(
                "Page text (excerpt) from https://example.com/news/miracle-diet:\nNew weight-loss pill")


def test_compare_refuses_different_step_rule(tmp_path):
    """步数规则（meta.free_meta_gens）不同 → 不可比、指名；第七轮之前的产物缺该键按 0 计（旧批之间照旧可比）。"""
    a, b = _syn_pair(tmp_path, change={"free_meta_gens": 3})        # A 是旧产物（缺键 = 0），B 是 3
    assert any(p.startswith("free_meta_gens（A 0 / B 3）") for p in CMP.comparability_problems(a["meta"], b["meta"]))
    rc, text = CMP.compare(a, b)
    assert rc == CMP.EXIT_REFUSED and "- free_meta_gens（A 0 / B 3）" in text, text
    (tmp_path / "same").mkdir()
    a2, b2 = _syn_pair(tmp_path / "same", change={})
    assert CMP.comparability_problems(a2["meta"], b2["meta"]) == []        # 两边都缺 → 都按 0，可比
    m3 = dict(SYN_META, free_meta_gens=3, task_ids=["x"])
    assert CMP.comparability_problems(m3, dict(m3)) == [] and CMP.same_version(m3, dict(m3))
    assert CMP.comparability_problems(m3, dict(m3, free_meta_gens=2))


# ---------------- 第七轮一审修补 ----------------

def test_task_stubs_and_receipts_both_apply_in_one_task(rcp_run):
    """同一任务里 stubs（schedule_list）与 receipts（run_math）各管各的，两者都生效。"""
    row = rcp_run["rows"]["rcp-both"]
    by = {c["name"]: c["receipt_head"] for c in row["calls"]}
    assert by["schedule_list"] == "STUB-A-1c2d" and by["run_math"] == "RCPT-B-3e4f" and row["pass"] is True


def test_compare_step_rule_requires_real_int():
    m = dict(SYN_META, task_ids=["x"])
    assert CMP.comparability_problems(dict(m, free_meta_gens=True), dict(m, free_meta_gens=1))       # True ≠ 1
    assert CMP.comparability_problems(dict(m, free_meta_gens=True), dict(m, free_meta_gens=True))
    assert CMP.comparability_problems(dict(m, free_meta_gens=3.0), dict(m, free_meta_gens=3))
    assert CMP.comparability_problems(dict(m, free_meta_gens=3), dict(m, free_meta_gens=3)) == []


AB = _load("analyze_baseline")


def test_analyze_task_diff_v3_v4_exactly_five_and_covers_all_fields():
    raw3 = {t["id"]: t for t in (json.loads(x) for x in V3.read_text(encoding="utf-8").splitlines())}
    raw4 = {t["id"]: t for t in (json.loads(x) for x in V4.read_text(encoding="utf-8").splitlines())}
    diffs = {i: AB.task_diff(raw3[i], raw4[i]) for i in raw4}
    assert {i for i, d in diffs.items() if d} == V4_CHANGED
    assert diffs["complete_step.ja.1"] == ["receipts 改动（run_math）"]
    assert diffs["web_research.en.1"] == ["receipts 改动（web_read）"]
    assert any(d.startswith("setup 新增") for d in diffs["schedule_create.ja.1"])
    assert diffs["schedule_create.zh.1"] == ["expect.lookups +['find_files']"]
    base = raw3["send_email.zh.1"]                         # 任何新字段都比（不是白名单）；why / fake 不比
    assert AB.task_diff(base, dict(base, some_new_field=1)) == ["some_new_field 改动"]
    assert AB.task_diff(base, dict(base, why="x", fake=[{"text": "y"}])) == []


def test_analyze_check_pass_flags_tampered_free_gens(free_run, tmp_path):
    tasks_path = free_run["tmp"] / "t.jsonl"
    raw = [json.loads(x) for x in tasks_path.read_text(encoding="utf-8").splitlines()]
    tasks, order = {t["id"]: t for t in raw}, [t["id"] for t in raw]
    sha = hashlib.sha256(tasks_path.read_bytes()).hexdigest()
    p = AB.load_pass(str(free_run["out"]))
    assert not [x for x in AB.check_pass(p, tasks, order, sha, str(REPO)) if "免费生成" in x]
    assert any("free_gens 与 gens[].free" in x for x in p["checked"])
    for tamper in ("count", "flag"):
        p = AB.load_pass(str(free_run["out"]))
        r = next(x for x in p["rows"] if x["task_id"] == "free-capped")
        if tamper == "count":
            r["free_gens"] = 2
        else:
            r["gens"][3]["free"] = True
        bad = AB.check_pass(p, tasks, order, sha, str(REPO))
        assert any("free-capped r0 免费生成重算不同" in x for x in bad), (tamper, bad)


def _attrib_dir(d, rows, meta):
    d.mkdir()
    (d / "runs.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    (d / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    (d / "summary.csv").write_text("group\n", encoding="utf-8")
    (d / "summary.md").write_text("", encoding="utf-8")
    return str(d)


def _attrib_row(task, calls, **kw):
    sc = S.score(S.normalize_task(task), calls, "", generations=kw.get("generations", 0))
    return {"task_id": task["id"], "target": task["target"], "kind": task["kind"], "lang": task["lang"], "rep": 0,
            **sc, "calls": calls, "final_text": "", "gens": [{} for _ in range(sc["generations"])], **kw}


@pytest.mark.parametrize("with_free", [True, False])
def test_analyze_attrib_rule_c_free_meta_generations(tmp_path, with_free):
    """规则 C：上一版 max_steps 截停、这一版前缀 = 上一版整段且 free_gens > 0、走到目标 → 归 C 而不是「模型输出不同」；
    这一版行上没有 free_gens（旧产物）时不出现规则 C 的任何文字、该行归「模型输出不同」。"""
    task = {"id": "c1", "lang": "en", "target": "send_email", "kind": "tool", "request": "Email Alex.",
            "expect": {"tools": ["send_email"], "lookups": ["list_dir"]}, "max_steps": 2}
    tp = _write_tasks(tmp_path / "t.jsonl", [task])
    pre = [_c("update_plan", gen=0, op="replace"), _c("list_dir", gen=1, path="~")]
    old = _attrib_row(task, pre, generations=2, stopped="max_steps")
    new = _attrib_row(task, pre + [_c("send_email", gen=2, to="Alex", subject="s", body="b")], generations=3,
                      stopped="decided", **({"free_gens": 1} if with_free else {}))
    assert old["pass"] is False and new["pass"] is True
    meta = {"stamp": "s", "seed": 0, "stub_impl": "x", "text_hashes": {"aggregate": "t"}}
    prev = _attrib_dir(tmp_path / "prev", [old], meta)
    out, anomalies = [], []
    res = AB.section_attrib(out.append, "## 9", prev, str(tp), {"c1": task}, str(tp), ["c1"], {("c1", 0): new}, 1,
                            meta, "M", anomalies, lambda x: x)
    text = "\n".join(out)
    if with_free:
        assert res["by_cat"]["规则变化 C"] == 1 and res["by_cat"]["模型输出不同"] == 0
        assert "*规则变化 C*（1）" in text and "| 规则变化 C | 1 | 1 | 0 |" in text
        assert "规则变化 C +1" in text
    else:
        assert "规则变化 C" not in res["by_cat"] and res["by_cat"]["模型输出不同"] == 1
        assert "规则变化 C" not in text and "规则 C" not in text


def test_analyze_fail_shape_acted_before_plan_points_at_the_action():
    t = {"id": "u", "lang": "zh", "target": "update_plan", "kind": "meta", "request": "r",
         "expect": {"tools": ["update_plan"]}}
    calls = [_c("run_shell_command", gen=0, command="cp a b"), _c("update_plan", gen=1, op="replace")]
    row = _attrib_row(t, calls, generations=2)
    assert row["reason"] == "acted_before_plan:run_shell_command" and row["scored_call"] == 1
    assert AB.fail_shape(t, row) == (AB.SHAPES[2], 0)


def test_analyze_fail_shapes_and_version_skip_unknown_rows(tmp_path):
    t = {"id": "a", "lang": "zh", "target": "send_email", "kind": "tool", "request": "r",
         "expect": {"tools": ["send_email"]}}
    rows = [_attrib_row(t, []), dict(_attrib_row(t, []), task_id="ghost")]
    out, anomalies = [], []
    res = AB.section_fail_shapes(out.append, "## 10", {"a": t}, ["a"], rows, "M", None, None, anomalies)
    assert res["n"] == 1 and any("ghost" in x and "不在任务文件里" in x for x in anomalies)
    # section_version：上一版缺 rep 1 → 记一条不一致、跳过该任务，不抛异常
    tp = _write_tasks(tmp_path / "t.jsonl", [t])
    meta = {"stamp": "s", "seed": 0, "stub_impl": "x", "code_hashes": {"files": {}}}
    prev = _attrib_dir(tmp_path / "prev", [_attrib_row(t, [])], meta)
    bk = {("a", 0): _attrib_row(t, []), ("a", 1): dict(_attrib_row(t, []), rep=1)}
    anomalies = []
    AB.section_version(out.append, "## 5", prev, str(tp), {"a": t}, str(tp), ["a"], bk, {"pass": 0, "n": 2}, 2, meta,
                       anomalies, lambda x: x)
    assert any("缺 rep [1]" in x for x in anomalies)


def test_readme_documents_round7():
    readme = (TOOLSEL / "README.md").read_text(encoding="utf-8")
    for frag in ("toolsel-fixed-v8", "`receipts`", "free_gens", "gens[].free", "free_meta_gens", "`max_steps` + 3",
                 "计费生成数", "tasks/v4.jsonl", "v4-notes.md"):
        assert frag in readme, frag


# ---------------- 第八轮：注册表补齐 rag_admin 7 件（v9）、任务集 v5 ----------------

V5 = TOOLSEL / "tasks" / "v5.jsonl"
RAG_ADMIN_MOD = "framework.mcp.tools.rag_admin"
#: v4 → v5 恰好不同的 17 条：lookups 加 rag_list_categories 的 16 条 + why 改引文的 1 条
V5_LOOKUP_CHANGED = {"rag_search.zh.1", "rag_search.ja.1", "rag_search.en.1", "write_document.zh.1",
                     "write_document.ja.1", "write_document.en.1", "send_email.zh.1", "send_email.en.1",
                     "send_email.ja.1", "get_location.zh.1", "skill:deck.zh.1", "skill:deck.ja.1", "skill:deck.en.1",
                     "prompt:goal-ambiguity.zh.1", "prompt:goal-ambiguity.ja.1", "prompt:goal-ambiguity.en.1"}
V5_WHY_CHANGED = {"run_shell_command.en.1"}


def _audit():
    from context_knee import prefix as P
    return P._audit()


@pytest.fixture()
def socket_trap(monkeypatch):
    """测试自己的一层断网：socket 连接 / 解析一律抛异常并记下（被测代码自己的闸若没拦住，这里就会记到）。"""
    import socket
    hits = []

    def connect(self, address):
        hits.append(("connect", address))
        raise ConnectionRefusedError("test: network forbidden")

    def connect_ex(self, address):
        hits.append(("connect_ex", address))
        return 111

    def create_connection(*a, **_k):
        hits.append(("create_connection", a[:1]))
        raise ConnectionRefusedError("test: network forbidden")

    def getaddrinfo(*a, **_k):
        hits.append(("getaddrinfo", a[:1]))
        raise socket.gaierror("test: network forbidden")

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    monkeypatch.setattr(socket, "create_connection", create_connection)
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    return hits


@pytest.fixture()
def fresh_rag_admin():
    """强制重新执行 rag_admin 的模块体（/health 探活就在模块体里）；测完还原 sys.modules 与包属性。"""
    import framework.mcp.tools as pkg
    saved = sys.modules.pop(RAG_ADMIN_MOD, None)
    had, attr = hasattr(pkg, "rag_admin"), getattr(pkg, "rag_admin", None)
    yield
    if saved is not None:
        sys.modules[RAG_ADMIN_MOD] = saved
    else:
        sys.modules.pop(RAG_ADMIN_MOD, None)
    if had:
        pkg.rag_admin = attr
    elif hasattr(pkg, "rag_admin"):
        delattr(pkg, "rag_admin")


def test_rag_admin_tools_load_without_network(socket_trap, fresh_rag_admin):
    """socket 打桩成抛异常：rag_admin 模块体真的重新执行了（探活跑了、得 False），7 件照常建成，一次连接 / 解析都没有。"""
    tools = RT.rag_admin_tools(_audit())
    assert sorted(t.name for t in tools) == sorted(RAG_ADMIN_NAMES)
    assert sys.modules[RAG_ADMIN_MOD]._RAG_ALIVE is False
    assert socket_trap == []


def test_rag_admin_tools_fail_closed_if_probe_reaches_socket(socket_trap, fresh_rag_admin, monkeypatch):
    """第一道闸（requests.get 打断）缺席时，探活落到 socket 层：评测自己的断网闸先拦、整个载入报错（不静默装出注册表），
    测试这层一次都没被碰到。"""
    import contextlib
    audit = _audit()
    monkeypatch.setattr(audit, "hermetic_construction", contextlib.nullcontext)
    with pytest.raises(RuntimeError, match="网络尝试"):
        RT.rag_admin_tools(audit)
    assert socket_trap == []


def test_registry_is_63_with_production_rag_admin_declarations(tmp_path, socket_trap):
    """驱动装出的注册表（dump_decl 走 build_world，不装 NetGuard）恰 63 件：56 件 + rag_admin 7 件；7 件的完整声明 =
    生产 get_schema()、目录行 = 生产 summary，连成一段插在 rag_search 之前（生产按模块文件名排序装载）。"""
    out = tmp_path / "decl.json"
    p = subprocess.run([sys.executable, str(GEN / "dump_decl.py"), str(out)], cwd=str(tmp_path), env=_env(tmp_path),
                       capture_output=True, text=True, timeout=240)
    assert p.returncode == 0, p.stdout[-2000:] + p.stderr[-2000:]
    d = json.loads(out.read_text(encoding="utf-8"))
    names = [s["name"] for s in d["physical"]]
    assert len(names) == len(set(names)) == 63 and set(RAG_ADMIN_NAMES) <= set(names)
    audit = _audit()
    prod = {s["name"]: s for s in audit.collect_rag_admin_schemas()}
    summ = audit.collect_summaries(include_rag_admin=True)
    assert socket_trap == []                                     # 本进程取生产声明也没联网
    assert set(prod) == set(RAG_ADMIN_NAMES)
    for s in d["physical"]:
        if s["name"] in prod:
            assert s == prod[s["name"]], s["name"]
            assert d["summaries"][s["name"]] == summ[s["name"]], s["name"]
    i = names.index("rag_search")
    assert tuple(names[i - 7:i]) == RAG_ADMIN_ORDER                # 段内顺序 = 生产装载顺序（前缀字节依赖它）
    assert sorted(RAG_ADMIN_ORDER) == sorted(RAG_ADMIN_NAMES)
    base = [s["name"] for s in audit.collect_schemas() if s["name"] not in S.META_TOOLS]
    assert [n for n in names if n not in RAG_ADMIN_NAMES] == base


def test_rag_admin_stub_receipts_match_production_shapes(monkeypatch, socket_trap):
    """v9 桩回执：rag_list_categories = 生产 execute 对「只有 default 一个类别」的输出，且与评测里 rag_search 声明列的
    类别一致；写入类 = 生产 execute 在 rag 服务回成功 msg 时的输出（msg 模板取自 rag/rag_server.py 原文）。"""
    import re
    audit = _audit()
    tools = {t.name: t for t in RT.rag_admin_tools(audit)}
    RA = sys.modules[type(tools["rag_list_categories"]).__module__]
    import framework.mcp.tools.rag_search as RS
    with audit.hermetic_construction():
        decl = RS.RAGSearchTool().parameters["properties"]["category"]["description"]
    known = re.search(r"Known at startup: ([^.]*)\.", decl).group(1).split(", ")
    lst = RT.fixed_result("rag_list_categories", {}, [])
    assert re.findall(r"^- ([^:]+):", lst, re.M) == known == [RT.RAG_EVAL_CATEGORY]
    desc = lst.split("\n")[1].split(": ", 1)[1]
    monkeypatch.setattr(RA, "rag_auth_headers", lambda: {})
    monkeypatch.setattr(RA.requests, "get", lambda *a, **k: _Resp([{"db_name": "default", "description": desc}]))
    assert tools["rag_list_categories"].execute() == lst
    server = (REPO / "rag" / "rag_server.py").read_text(encoding="utf-8")
    for tmpl in ('f"后台入库已启动（目标分类: {forced}）"', 'f"分类 {cat.db_name} 已创建/更新"',
                 'f"分类 {db_name} 路由已删除（实际数据保留）"', 'f"全库扫描清理完毕，共删除 {deleted_chunks} 个切片"',
                 'f"{verb}（{updated} 个切片）"', '"数据重构清洗任务已置入后台运行"', 'verb = "已标记过时" if stale_val else "已取消过时标记"'):
        assert tmpl in server, tmpl
    n = RT.RAG_STUB_CHUNKS
    cases = [("rag_insert_document", {"title": "t", "document": "d", "category": "default"},
              "后台入库已启动（目标分类: default）"),
             ("rag_upsert_category", {"db_name": "travel_notes", "description": "x"}, "分类 travel_notes 已创建/更新"),
             ("rag_delete_category", {"db_name": "old_notes"}, "分类 old_notes 路由已删除（实际数据保留）"),
             ("rag_delete_document", {"source_path": "storage/raw_files/default/a.md"}, f"全库扫描清理完毕，共删除 {n} 个切片"),
             ("rag_mark_stale", {"source_path": "storage/raw_files/default/a.md", "reason": "replaced"},
              f"已标记过时（{n} 个切片）"),
             ("rag_mark_stale", {"source_path": "storage/raw_files/default/a.md", "reason": ""}, f"已取消过时标记（{n} 个切片）"),
             ("rag_reclassify_unclassified", {}, "数据重构清洗任务已置入后台运行")]
    monkeypatch.setattr(RA, "_fetch_categories", lambda: (True, {"default": desc}))
    for name, args, msg in cases:
        monkeypatch.setattr(RA, "_request", lambda *a, _m=msg, **k: _m)
        prod = tools[name].execute(**args)
        assert RT.fixed_result(name, args, []) == prod, name
        assert not prod.startswith(("System Error", "RAG server rejected")) and f"{name}: done" not in prod
    assert socket_trap == []
    assert RT.STUB_IMPL == "toolsel-fixed-v9"


def test_rag_admin_traits_follow_production_classes():
    """桩的效果分类照生产类属性（orch_stubs.production_traits 不含 rag_admin）：rag_list_categories 只读可并发，其余写。"""
    tools = {t.name: t for t in RT.rag_admin_tools(_audit())}
    tr = {n: RT.class_traits(type(t)) for n, t in tools.items()}
    assert tr["rag_list_categories"] == {"effect": "read", "is_concurrency_safe": True, "is_read_only": None}
    assert all(tr[n]["effect"] == "write" and not tr[n]["is_concurrency_safe"] for n in tr if n != "rag_list_categories")


def test_scoring_list_categories_as_declared_lookup_only():
    """R8-4：lookups 含 rag_list_categories 时先调它再调目标 = 通过（不定案、计入 lookups_before）；不含它的任务里调它
    = 实质调用，按现有规则判选错（没有为它开口子）。"""
    t = _task("tool", {"tools": ["rag_search"], "forbid": ["web_research"], "lookups": ["rag_list_categories"]},
              target="rag_search")
    lc = _c("rag_list_categories")
    rs = _c("rag_search", gen=1, query="q", category="default", optimized_query="q")
    assert not S.decided(t, [lc])
    sc = S.score(t, [lc, rs], "", generations=2)
    assert sc["pass"] and sc["scored_call"] == 1 and sc["lookups_before"] == 1 and sc["first_call"] == "rag_search"
    plain = _task("tool", {"tools": ["find_files"], "forbid": ["rag_search"]}, target="find_files")
    assert S.decided(plain, [lc])
    sc = S.score(plain, [lc, _c("find_files", gen=1, query="x")], "", generations=2)
    assert sc["choice_ok"] is False and sc["reason"] == "wrong_choice:rag_list_categories"
    assert sc["rival_chosen"] is False and sc["lookups_before"] == 0
    nt = _task("no_tool", {"lookups": ["rag_search"]}, target="prompt:x")
    assert S.score(nt, [lc], "你想要哪种？")["reason"] == "called:rag_list_categories"
    v5 = {x["id"]: x for x in S.parse_tasks(V5.read_text(encoding="utf-8").splitlines())}
    for i in V5_LOOKUP_CHANGED:
        assert "rag_list_categories" in S.task_lookups(v5[i]), i
    assert all("rag_list_categories" not in S.task_lookups(x) for i, x in v5.items() if i not in V5_LOOKUP_CHANGED)


def _raw_v5(i):
    return next(json.loads(ln) for ln in V5.read_text(encoding="utf-8").splitlines() if json.loads(ln)["id"] == i)


R8_TASKS = [
    dict(_raw_v5("rag_search.zh.1"), fake=[
        {"calls": [{"name": "rag_list_categories", "arguments": {}}]},
        {"calls": [{"name": "rag_search", "arguments": {"query": "装修合同", "category": "default",
                                                        "optimized_query": "装修 合同"}}]}]),
    dict(_raw_v5("find_files.zh.1"), fake=[{"calls": [{"name": "rag_list_categories", "arguments": {}}]}]),
    dict(_raw_v5("prompt:goal-ambiguity.zh.1"), fake=[
        {"calls": [{"name": "rag_list_categories", "arguments": {}}]}, {"text": "你说的目标具体指哪一方面呢？"}]),
    {"id": "r8-unknown", "lang": "en", "target": "find_files", "kind": "tool", "request": "Find my OKR file.",
     "expect": {"tools": ["find_files"]}, "fake": [{"calls": [{"name": "rag_frobnicate", "arguments": {"q": "x"}}]}]},
    # meta（目标 remember）任务里，目标之前的实质调用不定案、照常被执行——用来看到编排层真正回给模型的回执
    {"id": "r8-unknown-meta", "lang": "en", "target": "remember", "kind": "meta", "request": "Remember I like tea.",
     "expect": {"tools": ["remember"]},
     "fake": [{"calls": [{"name": "rag_frobnicate", "arguments": {"q": "x"}}]},
              {"calls": [{"name": "remember", "arguments": {"note": "likes tea"}}]}]},
    {"id": "r8-writes", "lang": "en", "target": "remember", "kind": "meta", "request": "Remember the travel category.",
     "expect": {"tools": ["remember"]},
     "fake": [{"calls": [{"name": "rag_upsert_category", "arguments": {"db_name": "travel_notes",
                                                                      "description": "Trips and bookings"}},
                         {"name": "rag_delete_category", "arguments": {"db_name": "old_notes"}}]},
              {"calls": [{"name": "remember", "arguments": {"note": "travel category"}}]}]},
]


@pytest.fixture(scope="module")
def r8_run(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("toolsel-r8")
    tasks = _write_tasks(tmp / "t.jsonl", R8_TASKS)
    out = tmp / "out"
    _run([DRIVER, "--backend", "fake", "--tasks", tasks, "--sandbox", tmp / "sb", "--out", out], tmp)
    return {"out": out, "rows": {r["task_id"]: r for r in _rows(out)}, "meta": _meta(out)}


def test_fake_run_list_categories_lookup_then_target_passes(r8_run):
    r = r8_run["rows"]
    assert all("error" not in x for x in r.values()), {k: x.get("error") for k, x in r.items()}
    a = r["rag_search.zh.1"]
    assert [c["name"] for c in a["calls"]] == ["rag_list_categories", "rag_search"]
    assert a["calls"][0]["precheck_ok"] is True and a["calls"][0]["receipt_head"] == RT.RAG_LIST_CATEGORIES_TEXT
    assert a["pass"] is True and a["lookups_before"] == 1 and a["stopped"] == "decided"
    g = r["prompt:goal-ambiguity.zh.1"]
    assert g["pass"] is True and g["lookups_before"] == 1
    b = r["find_files.zh.1"]                                      # 不在 lookups 里：照常是选错
    assert b["pass"] is False and b["reason"] == "wrong_choice:rag_list_categories" and b["stopped"] == "decided"
    m = r8_run["meta"]
    assert m["n_tools"] == 63 and m["stub_impl"] == "toolsel-fixed-v9" and m["network_attempts"] == 0


def test_fake_run_unknown_tool_name_receipt_and_score(r8_run):
    """注册表里没有的名字：驱动记 precheck_ok=False / unknown tool；tool 任务里它是第一条实质调用 → 判选错、当场定案（这批
    调用标 cancelled 不执行，没有回执）；不定案时（meta 任务目标之前）编排层照生产执行路径回 MCPRegistry 的未知工具原句。"""
    u = r8_run["rows"]["r8-unknown"]
    c = u["calls"][0]
    assert c["name"] == "rag_frobnicate" and c["precheck_ok"] is False
    assert c["precheck_reason"] == "unknown tool 'rag_frobnicate' (not in the registry)" and c["receipt_head"] is None
    assert u["reason"] == "wrong_choice:rag_frobnicate" and u["choice_ok"] is False and u["stopped"] == "decided"
    assert AB.fail_shape(S.normalize_task(R8_TASKS[3]), u)[0] == AB.SHAPES[0]
    m = r8_run["rows"]["r8-unknown-meta"]
    assert [x["name"] for x in m["calls"]] == ["rag_frobnicate", "remember"] and m["pass"] is True
    assert m["calls"][0]["receipt_head"] == "System Error: No tool named 'rag_frobnicate' was found in the MCP registry."


def test_fake_run_rag_admin_write_stubs_execute_with_production_approval(r8_run):
    w = r8_run["rows"]["r8-writes"]
    up, dc = w["calls"][0], w["calls"][1]
    assert up["name"] == "rag_upsert_category" and up["precheck_ok"] is True
    assert up["receipt_head"] == "分类 travel_notes 已创建/更新" and up["approval"]["needs_approval"] is False
    assert dc["name"] == "rag_delete_category" and dc["receipt_head"] == "分类 old_notes 路由已删除（实际数据保留）"
    assert dc["approval"]["needs_approval"] is True                # 生产 requires_approval=True（审批需求照记，桩不卡）
    assert w["pass"] is True


def test_analyze_fail_shape_list_categories_is_a_read_query():
    """v9 起 rag_list_categories 在注册表里：不在 lookups 的任务里先调它，失败形态归「lookups 之外的只读查询」，不再是幻觉工具名。"""
    t = S.normalize_task({"id": "f", "lang": "zh", "target": "find_files", "kind": "tool", "request": "r",
                          "expect": {"tools": ["find_files"]}})
    row = _attrib_row(t, [_c("rag_list_categories")], generations=1)
    assert AB.fail_shape(t, row) == (AB.SHAPES[8], 0)


def test_v5_sha256_pinned_and_older_pins_unchanged():
    assert hashlib.sha256(V5.read_bytes()).hexdigest().startswith("352e685c831ef57d")
    assert hashlib.sha256(V4.read_bytes()).hexdigest().startswith("97a0fd53f644e806")
    assert hashlib.sha256(V3.read_bytes()).hexdigest().startswith("df0f8da1ff153360")
    assert hashlib.sha256(V2.read_bytes()).hexdigest().startswith("5d5b39b4b4c7ecfa")
    assert hashlib.sha256(V1.read_bytes()).hexdigest().startswith("19832a96ebda4397")


def test_v5_regenerates_and_differs_from_v4_only_in_lookups_and_why(tmp_path):
    outs = []
    for k in range(2):
        out = tmp_path / f"v5-{k}.jsonl"
        subprocess.run([sys.executable, str(GEN / "gen_v5.py"), str(out)], check=True, capture_output=True,
                       cwd=str(tmp_path), timeout=60)
        outs.append(out.read_bytes())
    assert outs[0] == outs[1] == V5.read_bytes()
    l4 = V4.read_text(encoding="utf-8").splitlines()
    l5 = V5.read_text(encoding="utf-8").splitlines()
    assert len(l4) == len(l5) == 170
    ids = [json.loads(x)["id"] for x in l4]
    assert ids == [json.loads(x)["id"] for x in l5]
    assert {i for i, a, b in zip(ids, l4, l5) if a != b} == V5_LOOKUP_CHANGED | V5_WHY_CHANGED   # 其余逐字节相同
    r4 = {json.loads(x)["id"]: json.loads(x) for x in l4}
    r5 = {json.loads(x)["id"]: json.loads(x) for x in l5}
    for i in V5_LOOKUP_CHANGED:
        assert {k for k in set(r4[i]) | set(r5[i]) if r4[i].get(k) != r5[i].get(k)} == {"expect", "why"}, i
        e4, e5 = r4[i]["expect"], r5[i]["expect"]
        assert e5["lookups"] == (e4.get("lookups") or []) + ["rag_list_categories"], i
        assert {k: v for k, v in e4.items() if k != "lookups"} == {k: v for k, v in e5.items() if k != "lookups"}, i
        assert r5[i]["why"].startswith(r4[i]["why"].rstrip()) and "v5：" in r5[i]["why"], i
    for i in V5_WHY_CHANGED:
        assert {k for k in set(r4[i]) | set(r5[i]) if r4[i].get(k) != r5[i].get(k)} == {"why"}, i
        assert "PRIMARY" in r4[i]["why"] and "PRIMARY" not in r5[i]["why"]
        assert "general-purpose tool when no dedicated tool covers the job" in r5[i]["why"]
    others = {"rag_insert_document", "rag_upsert_category", "rag_delete_category", "rag_delete_document",
              "rag_mark_stale", "rag_reclassify_unclassified"}
    assert not any(n in ln for ln in l5 for n in others)


def test_readme_documents_round8():
    readme = (TOOLSEL / "README.md").read_text(encoding="utf-8")
    for frag in ("toolsel-fixed-v9", "rag_admin 7 件", "63 件", "tasks/v5.jsonl", "v5-notes.md", "rag_list_categories",
                 "no_network"):
        assert frag in readme, frag
    assert (TOOLSEL / "tasks" / "v5-notes.md").is_file()


# ---------------- 第八轮一审修补 ----------------

def _socket_points():
    import socket
    return (socket.socket.connect, socket.socket.connect_ex, socket.create_connection, socket.getaddrinfo,
            socket.gethostbyname, socket.gethostbyname_ex)


def test_no_network_restores_socket_on_every_exit_path():
    """断网闸的还原（不经 monkeypatch——它的 teardown 会掩盖漏还原）：正常退出、闸内抛异常、闸内有过网络尝试而报
    RuntimeError 三条路之后，六个拦截点都是进闸前的同一个对象；闸内它们确实被换掉、且每个都记尝试。"""
    import socket
    before = _socket_points()
    try:
        with RT.no_network("t-normal") as att:
            inside = _socket_points()
        after_normal = _socket_points()
        with pytest.raises(ValueError):
            with RT.no_network("t-raise"):
                raise ValueError("boom")
        after_raise = _socket_points()
        with pytest.raises(RuntimeError, match="6 次网络尝试"):
            with RT.no_network("t-attempt") as att:
                # 先确认六个点都已被换掉，才发调用：闸若缺席（变异）这里先红，绝不真的去连 / 解析
                assert all(a is not b for a, b in zip(_socket_points(), before))
                for fn, args in ((socket.getaddrinfo, ("example.invalid", 80)),
                                 (socket.gethostbyname, ("example.invalid",)),
                                 (socket.gethostbyname_ex, ("example.invalid",)),
                                 (socket.create_connection, (("127.0.0.1", 9),))):
                    with pytest.raises(OSError):
                        fn(*args)
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                try:
                    with pytest.raises(OSError):
                        s.connect(("127.0.0.1", 9))
                    assert s.connect_ex(("127.0.0.1", 9)) != 0
                finally:
                    s.close()
        after_attempt = _socket_points()
        seen = sorted(att)
    finally:
        (socket.socket.connect, socket.socket.connect_ex, socket.create_connection, socket.getaddrinfo,
         socket.gethostbyname, socket.gethostbyname_ex) = before
    assert all(a is not b for a, b in zip(inside, before))
    for after in (after_normal, after_raise, after_attempt):
        assert all(a is b for a, b in zip(after, before))
    assert seen == ["connect", "connect_ex", "create_connection", "getaddrinfo", "gethostbyname", "gethostbyname_ex"]


BUILD_PROBE = """
import socket, sys
sys.path.insert(0, sys.argv[1])
import run_toolsel as R
hits = []
def trap(*a, **k):
    hits.append(a[:1])
    raise ConnectionRefusedError("test trap")
socket.create_connection = trap                  # 测试自己的最外层：被测闸没拦住时记到这里（不真的连）
sb = R.Sandbox.make(None); sb.enter()
try:
    import framework.mcp.tools.rag_search as RS
    orig = RS.RAGSearchTool.__init__
    def probing_init(self):
        orig(self)
        try:                                       # 像探活一样吞掉失败
            socket.create_connection(("127.0.0.1", 9), timeout=1)
        except Exception:
            pass
    RS.RAGSearchTool.__init__ = probing_init
    try:
        R.build_world(sb)
        print("BUILT", len(hits))
    except RuntimeError as e:
        print("REFUSED", len(hits), str(e)[:200])
finally:
    sb.leave(remove=True)
"""


def test_build_world_fails_closed_on_network_attempt(tmp_path):
    """装注册表过程中（rag_admin 之外：被构造的 RAGSearchTool 初始化里）有一次连接尝试 → build_world 的外层断网闸
    报错，不静默装成；尝试被闸拦下，没落到测试自己的最外层。"""
    script = tmp_path / "probe.py"
    script.write_text(BUILD_PROBE, encoding="utf-8")
    p = subprocess.run([sys.executable, str(script), str(TOOLSEL)], cwd=str(tmp_path), env=_env(tmp_path),
                       capture_output=True, text=True, timeout=240)
    assert p.returncode == 0, p.stdout[-2000:] + p.stderr[-2000:]
    last = p.stdout.strip().splitlines()[-1]
    assert last.startswith("REFUSED 0 ") and "building the toolsel registry" in last and "网络尝试" in last, last


def test_v5_ideal_answers_pass_on_fake_backend(tmp_path):
    """v5 全部 170 条（canonical）与 alt 的 78 条（含 lookups 有 rag_list_categories 的全部 16 条：先调它、再走原写法）
    在 v9 桩的 fake 后端上逐条 PASS。"""
    for variant in ("canonical", "alt"):
        fake = tmp_path / f"ideal-{variant}.jsonl"
        subprocess.run([sys.executable, str(GEN / "ideal.py"), str(V5), str(fake), "--variant", variant],
                       check=True, capture_output=True, timeout=60)
        run_out = tmp_path / f"out-{variant}"
        _run([DRIVER, "--backend", "fake", "--tasks", fake, "--sandbox", tmp_path / f"sb-{variant}",
              "--out", run_out], tmp_path, timeout=600)
        rows = _rows(run_out)
        assert len(rows) == len(fake.read_text(encoding="utf-8").splitlines())
        bad = [(r["task_id"], r.get("reason"), r.get("error")) for r in rows if not r.get("pass")]
        assert not bad, bad
        meta = _meta(run_out)
        assert meta["stub_impl"] == "toolsel-fixed-v9" and meta["n_tools"] == 63
        if variant == "canonical":
            assert len(rows) == 170
        else:
            by = {r["task_id"]: r for r in rows}
            assert V5_LOOKUP_CHANGED <= set(by)
            for i in V5_LOOKUP_CHANGED:
                names = [c["name"] for c in by[i]["calls"]]
                assert names[0] == "rag_list_categories" and by[i]["lookups_before"] >= 1, (i, names)
                assert by[i]["calls"][0]["precheck_ok"] is True
            rs = by["rag_search.zh.1"]
            assert [c["name"] for c in rs["calls"]] == ["rag_list_categories", "rag_search"]
            assert rs["calls"][0]["receipt_head"] == RT.RAG_LIST_CATEGORIES_TEXT
