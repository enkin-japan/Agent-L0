"""Record fixture 019 from the real TurnRunner + FakeEngine (CPU only, no model, no mail settings).
One turn: the model asks for two approval-gated calls in one batch --
  send_email (FakeTool with approval_card_only=True and a fixed approval_preview hook --
    this is a FakeTool standing in for the real send_email tool, not the real send_email tool itself)
  write_file (plain approval tool, no preview hook)
-> awaiting_approval {pending_tools: [{..., preview, card_only: true}, {...}]}.
The card approves with card_ack=True, both calls execute, the model answers, turn_ended success.
The full recording is written to argv[2] (proof that the approve-and-finish path runs);
the fixture (argv[1]) is cut right after awaiting_approval: resumed / turn_ended clear
pending_tools in both reducers, so an end state after the finish could not show a lost key.
seq/ts renumbered like record_fixture.py's default; call_ids renumbered.

Run from the repo root:
  python3 protocol/fixtures/gen/gen_fixture_019.py \\
      protocol/fixtures/019-approval-preview-card-only.events.jsonl /tmp/fixture_019_full.jsonl
argv[1] is the fixture file (checked in); argv[2] is the full recording (proof only, not checked in).
"""
import json, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "backend"))
from framework.core import events, approval_policy
tmp = Path(tempfile.mkdtemp())
events.set_path(tmp / "guardrail_events.jsonl")
approval_policy.replace(approval_policy.DEFAULT)
from framework.memory.session import ChatSession
from tests.fake_engine import FakeEngine, FakeRegistry, FakeTool, call
from tests.test_turn_runner import make_runner, submit, run

BODY = "各位好：\n\n本周进展已整理在附件里。\n\t——发件人"
ARGS = dict(to="recipient@example.com", subject="本周进展", body=BODY)
mail = FakeTool("send_email", result="已发送", approval=True, read_only=False, concurrency_safe=False)
mail.approval_card_only = True
mail.approval_preview = lambda a: [
    {"key": "to", "value": "收件人 <" + a["to"] + ">"},
    {"key": "subject", "value": a["subject"]},
    {"key": "body", "value": a["body"]},
]
write = FakeTool("write_file", result="已写入", approval=True, read_only=False, concurrency_safe=False)
registry = FakeRegistry([mail, write])
engine = FakeEngine([
    {"tool_calls": [call("send_email", **ARGS), call("write_file", path="/tmp/example/notes.txt", content="已发周报")]},
    {"text": "邮件已发出，记录也写好了。"},
])
runner = make_runner(engine, registry)
session = ChatSession("fx-019", tmp / "sessions", "你是测试助手。")
seen = []
orig_emit = session.journal.emit
def tap(etype, data, **kw):
    ev = orig_emit(etype, data, **kw)
    seen.append(json.loads(json.dumps(ev, ensure_ascii=False)))
    return ev
session.journal.emit = tap

async def scenario():
    await submit(runner, session, session.session_id, prompt="把本周进展发给收件人，再记一笔。")
    assert session.journal.turn_state == "awaiting_approval"
    await runner.accept_approval(session, session.session_id, True, card_ack=True)
    await runner.run_approval(session, session.session_id, True)
run(scenario())
assert [e["name"] for e in registry.executed] == ["send_email", "write_file"], registry.executed
types = [e["type"] for e in seen]
assert types[-1] == "turn_ended" and seen[-1]["data"].get("status") == "success", types

ids, turn_ids = {}, {}
def cid(v):
    return ids.setdefault(v, "c19" + "abcdefghij"[len(ids)])
def walk(o):
    if isinstance(o, dict):
        for k, v in list(o.items()):
            if k == "call_id" and isinstance(v, str):
                o[k] = cid(v)
            elif k in ("created_at",) and isinstance(v, (int, float)):
                o[k] = 1783900005.0
            elif k == "timestamp" and isinstance(v, (int, float)):
                o[k] = 1783900003.5
            else:
                walk(v)
    elif isinstance(o, list):
        for x in o: walk(x)
for i, ev in enumerate(seen, 1):
    tid = turn_ids.setdefault(ev["turn_id"], f"t_9f3c2a00019{len(turn_ids)}")
    ev["seq"], ev["turn_id"], ev["ts"] = i, tid, round(1783900000.0 + i * 0.5, 1)
    walk(ev["data"])
cut = types.index("awaiting_approval") + 1
Path(sys.argv[2]).write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in seen), encoding="utf-8")
Path(sys.argv[1]).write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in seen[:cut]), encoding="utf-8")
print("full:", types)
print("fixture:", types[:cut])
