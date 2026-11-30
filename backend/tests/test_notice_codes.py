"""护栏终止说明 / 步骤失败原因的稳定代号金测试（build 87 S7：跟随 app 界面语言）。

本文件钉死五件事：
1. **中文逐字节不变**——每个代号的渲染与改动前源码里 f-string 的展开值相同（GOLDEN_* 逐字抄写，
   不由模板反推）；`step.iteration_budget` 是唯一刻意改了文本的一项（原英文 reason 改中文，见该处注释）；
2. **每个发送点**都带 notice / code，其 args 填满模板，content / reason 就是按代号表渲染的结果；
3. notice 随消息落盘、经 turn_ended 与历史接口下发、冷启动重放回内存后仍在；
4. notice **永不进模型 prompt**：两个方言的 prompt_builder 对带 / 不带 notice 的同一段历史渲染逐字节相同；
5. 跨语言一致：后端代号表 == app 侧 StepText.noticeTemplates，L10n.table 有 ja/en 且占位符一致。
"""
import re

import pytest

from framework.agents import notice_codes
from framework.agents.notice_codes import (NOTICE_JOINER, NOTICE_TEMPLATES, notice_item,
                                           render, render_notice, step_failure)
from framework.dialects.gemma4.prompt_builder import PromptBuilder
from framework.dialects.qwen35.prompt_builder import Qwen35PromptBuilder
from framework.memory.session import ChatSession, SessionManager

from .fake_engine import FakeEngine, FakeRegistry, FakeTool, bad_call, call
from .test_forced_answer import (FORCED_FAILURES, ResearchRegistry, _events, _last_assistant,
                                 _probe, _research, _runner, _start, _turn_ended_response)
from .test_orchestrator_lifecycles import GEN, begin_turn, make_orch, ring_of, run
from .test_progress_codes import (SWIFT_L10N, SWIFT_STEPTEXT, _l10n_table, _placeholders,
                                  _swift_string_dict)
from .test_turn_runner import history_lines, submit

# ==========================================================================
# 1. golden：改动前源码的展开值（orchestrator.py / retrieval_evidence.py，S7 之前的工作树）
# ==========================================================================

GOLDEN_RETRIEVAL = ("知识库检索尚未完成，未取得所需资料的有效证据，因此暂时无法根据你的资料回答。"
                    "请稍后重试或检查知识库与计算端连接；本轮未用模拟数据补答。")

# (code, args, 改动前的文本)
GOLDEN = [
    ("abort.context_ceiling", {"tokens": "60,000", "limit": "65,536", "reserve": "12,288"},
     "上下文已达模型上限（60,000 / 上限 65,536 token，生成预留 12,288），本轮已停止。可以试试：①新开会话继续；"
     "②把任务拆小分别发起；③减少大输出工具的连续调用。"),
    ("abort.retrieval_incomplete", {}, GOLDEN_RETRIEVAL),
    ("abort.sub_generations_reached", {"max": 14, "iterations": 2, "sub_generations": 14},
     "子调研生成已达预算上限（14 次），任务终止。本轮主循环 2 次、子调研生成 14 次。"
     "可以试试：①减少调研类工具的连续调用；②把任务拆小分别发起。"),
    ("abort.sub_generations_near", {"max": 80, "iterations": 12, "sub_generations": 77},
     "子调研生成接近预算上限（80 次），且未能据已收集的材料作答，任务终止。本轮主循环 12 次、子调研生成 77 次。"
     "可以试试：①减少调研类工具的连续调用；②把任务拆小分别发起。"),
    ("abort.repetition", {}, "模型连续两次陷入重复输出，本轮已停止。"),
    ("abort.runaway_call", {},
     "多次生成工具调用参数失控（超长复读），已终止本次任务。可以试试：①把需求拆成几件更小的事分别发起；"
     "②如果涉及长文本，让我分段处理。"),
    ("abort.parse_loop", {},
     "多次未能解析要调用的工具格式，已终止本次任务。可以试试：①原样重发一次；②把需求说得更简单具体些；"
     "③把任务拆成几个更小的步骤分别提出。"),
    ("abort.max_iterations", {"max": 3},
     "任务在 3 次主循环迭代内未能收敛，已终止。可以试试：①把任务拆成几个更小的目标分别发起；"
     "②缩小范围（只处理一部分）；③告诉我可以跳过哪些环节。"),
    ("abort.max_iterations_sub_generations", {"max": 3, "sub_generations": 21},
     "任务在 3 次主循环迭代内未能收敛（期间另有子调研生成 21 次），已终止。可以试试：①把任务拆成几个更小的目标分别发起；"
     "②缩小范围（只处理一部分）；③告诉我可以跳过哪些环节。"),
    ("note.retrieval_incomplete", {}, GOLDEN_RETRIEVAL),
    # 改动前是英文 "iteration budget exhausted (4)"——不分界面语言一律英文，正是 S7 要修的现象；
    # 代号化后 reason 由中文模板渲染（与其余后端文案同为中文），app 按界面语言重渲染。
    ("step.iteration_budget", {"max": 4}, "本步在 4 次迭代内未完成"),
]


def test_golden_covers_every_code_exactly_once():
    assert sorted(c for c, _, _ in GOLDEN) == sorted(NOTICE_TEMPLATES)


@pytest.mark.parametrize("code, args, text", GOLDEN, ids=[g[0] for g in GOLDEN])
def test_render_is_byte_identical_to_pre_s7_text(code, args, text):
    assert render(code, args) == text
    assert render_notice([notice_item(code, **args)]) == text


def test_retrieval_note_is_appended_with_the_old_separator():
    head = render("abort.parse_loop")
    items = [notice_item("abort.parse_loop"), notice_item("note.retrieval_incomplete")]
    assert render_notice(items) == head + "\n\n" + GOLDEN_RETRIEVAL
    assert NOTICE_JOINER == "\n\n"
    from framework.core.retrieval_evidence import RetrievalEvidence
    assert RetrievalEvidence().explanation() == GOLDEN_RETRIEVAL


def test_codes_are_dotted_lowercase_and_placeholders_are_plain():
    for code, tpl in NOTICE_TEMPLATES.items():
        assert re.fullmatch(r"(abort|note|step)\.[a-z_]+", code), code
        # 只准 {name} 占位（不带格式说明），不准字面花括号——客户端单遍替换的前提
        rest = re.sub(r"\{[a-z_]+\}", "", tpl)
        assert "{" not in rest and "}" not in rest, tpl


def test_missing_or_unknown_args_fail_loudly_at_the_emit_site():
    with pytest.raises(KeyError):
        notice_item("abort.max_iterations")                       # 缺 max
    with pytest.raises(KeyError):
        notice_item("abort.max_iterations", max=True)             # bool 被清洗掉 = 缺参
    with pytest.raises(KeyError):
        notice_item("abort.no_such_code")
    with pytest.raises(KeyError):
        step_failure("step.iteration_budget")
    assert notice_item("abort.max_iterations", max=3, extra=1.5) == {
        "code": "abort.max_iterations", "args": {"max": 3}}      # 非 str/int 的多余参数丢弃


# ==========================================================================
# 2. 每个发送点：notice / code 与 content / reason 同源
# ==========================================================================

def _assert_notice_renders_content(msg, codes):
    """消息带 notice、代号序列如期、每项 args 填满模板、content 就是按序渲染的结果。"""
    notice = msg.get("notice")
    assert isinstance(notice, list) and [i["code"] for i in notice] == codes, notice
    for item in notice:
        assert set(item) == {"code", "args"}
        assert set(_placeholders(NOTICE_TEMPLATES[item["code"]])) <= set(item["args"]), item
        assert all(isinstance(v, (str, int)) and not isinstance(v, bool)
                   for v in item["args"].values()), item
    assert msg["content"] == render_notice(notice)


def _sub_reached(make_session):
    engine = FakeEngine([_research(1), _research(2), {"text": "不该被生成"}])
    orch = make_orch(engine, ResearchRegistry(per_call=7), max_sub_generations=14,
                     forced_answer_sub_reserve=0)
    session, start = _start(make_session)
    return run(orch.run_turn(session, journal=session.journal, **GEN)), session, start


def _sub_near(make_session):
    engine = FakeEngine([_research(i) for i in range(11)] + [FORCED_FAILURES["tool_call"]])
    orch = make_orch(engine, ResearchRegistry(per_call=7), max_total_iterations=40,
                     max_sub_generations=80)
    session, start = _start(make_session)
    return run(orch.run_turn(session, journal=session.journal, **GEN)), session, start


def _max_iterations(make_session):
    engine = FakeEngine([_probe(1), _probe(2), _probe(3)])
    orch = make_orch(engine, ResearchRegistry(), max_total_iterations=3, forced_answer=False)
    session, start = _start(make_session)
    return run(orch.run_turn(session, journal=session.journal, **GEN)), session, start


def _max_iterations_sub(make_session):
    engine = FakeEngine([_research(1), _research(2), _research(3)])
    orch = make_orch(engine, ResearchRegistry(per_call=7), max_total_iterations=3,
                     forced_answer=False)
    session, start = _start(make_session)
    return run(orch.run_turn(session, journal=session.journal, **GEN)), session, start


def _runaway(make_session):
    runaway = {"text": "", "truncated": True,
               "metrics": {"prompt_tokens": 100, "generation_tokens": 4096,
                           "generation_tps": 50.0, "constrained_steps": 3000}}
    engine = FakeEngine([dict(runaway), dict(runaway), dict(runaway)])
    orch = make_orch(engine, ResearchRegistry(), max_parse_retries=3)
    session, start = _start(make_session)
    return run(orch.run_turn(session, journal=session.journal, **GEN)), session, start


def _parse_loop(make_session):
    engine = FakeEngine([{"tool_calls": [bad_call()]}] * 3)
    orch = make_orch(engine, ResearchRegistry(), max_parse_retries=3)
    session, start = _start(make_session)
    return run(orch.run_turn(session, journal=session.journal, **GEN)), session, start


def _repetition(make_session):
    rep = {"channel": "content", "reason": "ngram_dup"}
    engine = FakeEngine([{"repetition_guard": rep}, {"repetition_guard": rep}, {"text": "x"}])
    orch = make_orch(engine, FakeRegistry([FakeTool("read_thing")]))
    session, start = _start(make_session)
    return run(orch.run_turn(session, journal=session.journal, **GEN)), session, start


def _ceiling(make_session):
    engine = FakeEngine([_probe(1), {"text": "不该生成"}])
    engine.measure_script = [100, 60000]
    orch = make_orch(engine, ResearchRegistry(), max_total_iterations=2)
    orch.bind_context_limit()
    session, start = _start(make_session)
    return run(orch.run_turn(session, journal=session.journal, **GEN)), session, start


class _RagRegistry(FakeRegistry):
    """rag_search 一律失败（检索未完成）；其余工具照常。"""

    def __init__(self):
        super().__init__([FakeTool("rag_search"), FakeTool("read_thing")])

    def execute_tool(self, name, arguments):
        if name == "rag_search":
            self.executed.append({"name": name, "args": dict(arguments)})
            return "System Error: read timeout", None
        return super().execute_tool(name, arguments)


_SEARCH = dict(query="青瓷验收", category="sales", optimized_query="青瓷")
_FAKE = "模拟结果：青瓷1250，墨色840。"


def _retrieval_incomplete(make_session):
    engine = FakeEngine([{"tool_calls": [call("rag_search", **_SEARCH)]},
                         {"text": _FAKE}, {"text": _FAKE}])
    orch = make_orch(engine, _RagRegistry())
    session, start = _start(make_session, "根据知识库的青瓷验收资料列出数值，不要模拟。")
    return run(orch.run_turn(session, journal=session.journal, **GEN)), session, start


def _max_iterations_with_retrieval_note(make_session):
    engine = FakeEngine([{"tool_calls": [call("rag_search", **_SEARCH)]}])
    orch = make_orch(engine, _RagRegistry(), max_total_iterations=1)
    session, start = _start(make_session, "根据知识库的青瓷验收资料列出数值，不要模拟。")
    return run(orch.run_turn(session, journal=session.journal, **GEN)), session, start


# (场景, 期望的 notice 代号序列, 期望 args（None = 不核对具体值）, 返回值 response 是否等于 content)
EXITS = {
    "context_ceiling": (_ceiling, ["abort.context_ceiling"],
                        [{"tokens": "60,000", "limit": "65,536", "reserve": "12,288"}], True),
    "sub_generations_reached": (_sub_reached, ["abort.sub_generations_reached"],
                                [{"max": 14, "iterations": 2, "sub_generations": 14}], True),
    "sub_generations_near": (_sub_near, ["abort.sub_generations_near"],
                             [{"max": 80, "iterations": 12, "sub_generations": 77}], True),
    "max_iterations": (_max_iterations, ["abort.max_iterations"], [{"max": 3}], True),
    "max_iterations_sub_generations": (_max_iterations_sub, ["abort.max_iterations_sub_generations"],
                                       [{"max": 3, "sub_generations": 21}], True),
    "runaway_call": (_runaway, ["abort.runaway_call"], [{}], True),
    "parse_loop": (_parse_loop, ["abort.parse_loop"], [{}], True),
    "repetition": (_repetition, ["abort.repetition"], [{}], True),
    "retrieval_incomplete": (_retrieval_incomplete, ["abort.retrieval_incomplete"], [{}], True),
    "max_iterations+retrieval_note": (_max_iterations_with_retrieval_note,
                                      ["abort.max_iterations", "note.retrieval_incomplete"],
                                      [{"max": 1}, {}], True),
}


@pytest.mark.parametrize("name", sorted(EXITS))
def test_every_exit_sends_notice_that_renders_content(make_session, name):
    scenario, codes, args, response_is_content = EXITS[name]
    result, session, start = scenario(make_session)
    assert result["status"] == "warning", result
    last = _last_assistant(session.persistable_messages(start))
    _assert_notice_renders_content(last, codes)
    assert [i["args"] for i in last["notice"]] == args
    if response_is_content:
        assert result["response"] == last["content"]


def test_exits_cover_every_abort_and_note_code():
    sent = {c for _, codes, _, _ in EXITS.values() for c in codes}
    assert sent == {c for c in NOTICE_TEMPLATES if not c.startswith("step.")}


def test_step_failed_carries_code_and_reason_from_the_table(make_session):
    engine = FakeEngine([
        {"tool_calls": [call("update_plan", op="replace", steps=["读完全部日志"])]},
        {"tool_calls": [call("probe", i=1)]},
        {"tool_calls": [call("probe", i=2)]},
        {"tool_calls": [call("probe", i=3)]},
        {"tool_calls": [call("probe", i=4)]},
        {"text": "步骤受阻，我拆小重试。"},
    ])
    orch = make_orch(engine, FakeRegistry([FakeTool("probe")]))
    session = make_session()
    session.add_user_message("读日志")
    begin_turn(session)
    run(orch.run_turn(session, journal=session.journal, **GEN))
    fails = ring_of(session, "step_failed")
    assert len(fails) == 1
    ev = fails[0]
    assert set(ev) == {"title", "reason", "code", "args"}
    assert ev["code"] == "step.iteration_budget" and ev["args"] == {"max": 4}
    assert ev["reason"] == render(ev["code"], ev["args"]) == "本步在 4 次迭代内未完成"


def test_plain_answers_carry_no_notice(make_session):
    engine = FakeEngine([{"text": "你好。"}])
    orch = make_orch(engine, FakeRegistry([FakeTool("probe")]))
    session, start = _start(make_session)
    run(orch.run_turn(session, journal=session.journal, **GEN))
    assert "notice" not in _last_assistant(session.persistable_messages(start))
    # 没有 content 的 notice 不单独成消息（notice 只描述 content，不能脱离它存在）
    n = len(session.history)
    session.add_assistant_message(content="", notice=[notice_item("abort.parse_loop")])
    assert len(session.history) == n


# ==========================================================================
# 3. 落盘 / 下发 / 历史 / 冷启动重放
# ==========================================================================

def test_notice_survives_disk_turn_ended_history_and_reload(make_session, tmp_path):
    engine = FakeEngine([_probe(1), _probe(2), FORCED_FAILURES["tool_call"]])
    runner = _runner(engine, ResearchRegistry(), max_total_iterations=3)
    session = make_session()

    _, rd = run(submit(runner, session, session.session_id, prompt="做点事"))

    def _noticed(messages):
        return [m for m in messages if m.get("role") == "assistant" and m.get("notice")]

    live = _noticed(rd["response"])
    assert len(live) == 1
    _assert_notice_renders_content(live[0], ["abort.max_iterations"])
    landed = _noticed(history_lines(session)[0]["response"])
    sent = _noticed(_turn_ended_response(session))
    served = _noticed(SessionManager(tmp_path / "sessions").get_history(session.session_id)[0]["response"])
    assert landed == sent == served == live
    # 冷启动：从 history.jsonl 重放回内存，notice 原样跟着消息（构造本身不重放，
    # restore_from_disk / rebuild_from_log 才重放——两条路共用 _replay_history_log）
    reloaded = ChatSession(session.session_id, tmp_path / "sessions", "你是测试助手。")
    assert _noticed(reloaded.history) == []
    reloaded.rebuild_from_log()
    assert _noticed(reloaded.history) == live


# ==========================================================================
# 4. notice 永不进模型 prompt
# ==========================================================================

class _FakeTok:
    special_tokens_map = {}

    def encode(self, s, add_special_tokens=False):
        return list(range(len(s)))


class _FakeProcessor:
    tokenizer = _FakeTok()


_ENV_OFF = {"inject_machine": False, "inject_timezone": False, "inject_locale": False}


def _history(with_notice: bool):
    items = [notice_item("abort.max_iterations", max=3), notice_item("note.retrieval_incomplete")]
    abort = {"role": "assistant", "content": render_notice(items)}
    if with_notice:
        abort["notice"] = items
    return [
        {"role": "system", "content": "你是测试助手。"},
        {"role": "user", "content": "做点事"},
        {"role": "assistant", "tool_calls": [{"name": "probe", "arguments": {"i": 1}}]},
        {"role": "tool", "tool_responses": [{"name": "probe", "response": "ok"}]},
        abort,
        {"role": "user", "content": "继续"},
    ]


@pytest.mark.parametrize("builder", [
    lambda: PromptBuilder(_FakeProcessor(), env=_ENV_OFF),
    lambda: PromptBuilder(_FakeProcessor(), suppress_ghost_thinking=True, env=_ENV_OFF),
    lambda: Qwen35PromptBuilder(_FakeProcessor(), env=_ENV_OFF),
], ids=["gemma4", "gemma4-suppress", "qwen35"])
def test_notice_never_reaches_the_model_prompt(builder):
    with_notice = builder().build(_history(True))
    without = builder().build(_history(False))
    assert with_notice == without
    assert "abort.max_iterations" not in with_notice and "notice" not in with_notice
    assert render("abort.max_iterations", {"max": 3}) in with_notice   # content 照旧进 prompt


# ==========================================================================
# 5. 跨语言一致性：后端代号表 ↔ app 侧 StepText.noticeTemplates ↔ L10n.table
# ==========================================================================

def test_swift_notice_templates_match_backend():
    src = SWIFT_STEPTEXT.read_text()
    swift = _swift_string_dict(src, "noticeTemplates")
    assert swift == NOTICE_TEMPLATES
    assert 'static let noticeJoiner = "\\n\\n"' in src


def test_notice_templates_have_ja_en_with_same_placeholders():
    table = _l10n_table()
    for code, zh in NOTICE_TEMPLATES.items():
        assert zh in table, f"L10n.table lacks notice template {zh!r} ({code})"
        ja, en = table[zh]
        assert ja and en and ja != zh and en != zh, code
        assert _placeholders(ja) == _placeholders(zh) == _placeholders(en), code
    assert SWIFT_L10N.exists()


def test_protocol_fixture_020_is_consistent_with_the_table():
    """夹具 020 是录制的（FakeEngine + 真 TurnRunner）；代号表改了而夹具没重录时这里先红。"""
    import json
    from pathlib import Path
    path = Path(__file__).resolve().parents[2] / "protocol/fixtures/020-guardrail-notice-code.events.jsonl"
    evs = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    noticed = [m for e in evs if e["type"] == "turn_ended"
               for m in e["data"]["response"] if m.get("notice")]
    assert len(noticed) == 1
    _assert_notice_renders_content(noticed[0], ["abort.max_iterations", "note.retrieval_incomplete"])
    fails = [e["data"] for e in evs if e["type"] == "step_failed"]
    assert len(fails) == 1 and fails[0]["reason"] == render(fails[0]["code"], fails[0]["args"])


def test_module_docstring_names_the_swift_table():
    assert "StepText.noticeTemplates" in (notice_codes.__doc__ or "")
