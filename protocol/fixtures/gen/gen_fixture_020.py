"""Record fixture 020 from the real TurnRunner + FakeEngine (CPU only, no model).
Turn 1: rag_search fails, main loop hits max_total_iterations -> abort message with notice
        [abort.max_iterations, note.retrieval_incomplete].
Turn 2: plan step exhausts react_max_steps -> step_failed {title, reason, code, args};
        stream cut right after step_failed (turn still running, so the step stays in preview).
seq/ts renumbered like record_fixture.py's default.

Not byte-reproducible: a fresh run differs from the checked-in fixture in the random call_id values (the fixture
has them renumbered to c20a…c20e), the wall-clock fields (execution_receipts.items[].ts, the turn's data.timestamp,
task.created_at) and turn_ref. Those were normalised by hand when the fixture was checked in (verified 2026-11-30:
every other field of all 29 events is identical). After re-recording, apply the same normalisation or diff
semantically; do not expect `cmp` to pass.

Runs outside pytest, so backend/tests/conftest.py's autouse isolation does not apply; the script sets the
equivalent itself before anything reads state: HOME and AGENT_DATA_DIR point at a fresh temp dir (the user's
real data root is never read or written), the approval policy holder is pinned to approval_policy.DEFAULT,
the search-provider root / latch, mail settings (in-memory secrets) and publish settings are redirected into
the temp dir. The temp dir is removed on exit.

Run from the repo root:
  backend/.venv/bin/python protocol/fixtures/gen/gen_fixture_020.py \\
      protocol/fixtures/020-guardrail-notice-code.events.jsonl
argv[1] is the fixture file (checked in); there is no second, full-recording output for this one.
"""
import atexit, json, os, shutil, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "backend"))
tmp = Path(tempfile.mkdtemp(prefix="fixture020-"))
atexit.register(shutil.rmtree, tmp, ignore_errors=True)
# conftest.py 的自动隔离在 pytest 之外不生效：先把数据根与 HOME 指到临时目录，再 import framework
for _k, _sub in (("HOME", "home"), ("AGENT_DATA_DIR", "data")):
    (tmp / _sub).mkdir()
    os.environ[_k] = str(tmp / _sub)
from framework.core import events, approval_policy
events.set_path(tmp / "guardrail_events.jsonl")
approval_policy.replace(approval_policy.DEFAULT)          # = conftest._isolate_approval_policy
from framework.agents import search_providers, web_tools  # = conftest._isolate_search_latch
web_tools.reset_search_latch()
search_providers.reset_state()
search_providers._root_override = tmp / "search-providers-isolated"
from framework.mail import settings as mail_settings      # = conftest._isolate_mail_settings
class _MemorySecrets:
    def __init__(self):
        self.values = {}
    def read_secret(self, env_name):
        return self.values.get(env_name, "")
    def write_secret(self, env_name, value):
        self.values[env_name] = value
    def delete_secret(self, env_name):
        self.values.pop(env_name, None)
_shim = _MemorySecrets()
mail_settings._root_override = tmp / "mail-settings-isolated"
mail_settings._factory = lambda: _shim
from framework.publish import settings as publish_settings  # = conftest._isolate_publish_settings
publish_settings._root_override = tmp / "publish-settings-isolated"
from framework.memory.session import ChatSession
from tests.fake_engine import FakeEngine, FakeRegistry, FakeTool, call
from tests.test_forced_answer import _runner
from tests.test_turn_runner import submit, run

class Rag(FakeRegistry):
    def __init__(self):
        super().__init__([FakeTool("rag_search"), FakeTool("probe")])
    def execute_tool(self, name, arguments):
        if name == "rag_search":
            self.executed.append({"name": name, "args": dict(arguments)})
            return "System Error: read timeout", None
        return super().execute_tool(name, arguments)

search = dict(query="青瓷验收", category="sales", optimized_query="青瓷")
engine = FakeEngine([
    {"tool_calls": [call("rag_search", **search)]},
    # turn 2
    {"tool_calls": [call("update_plan", op="replace", steps=["读完全部日志"])]},
    {"tool_calls": [call("probe", i=1)]}, {"tool_calls": [call("probe", i=2)]},
    {"tool_calls": [call("probe", i=3)]}, {"tool_calls": [call("probe", i=4)]},
    {"text": "这一步受阻，我换个办法。"},
])
runner = _runner(engine, Rag(), max_total_iterations=1, forced_answer=False)
session = ChatSession("fx-020", tmp / "sessions", "你是测试助手。")
seen = []
orig_emit = session.journal.emit
def tap(etype, data, **kw):
    ev = orig_emit(etype, data, **kw)
    seen.append(json.loads(json.dumps(ev if isinstance(ev, dict) else {"type": etype, "data": data}, ensure_ascii=False)))
    return ev
session.journal.emit = tap
run(submit(runner, session, session.session_id, prompt="根据知识库的青瓷验收资料列出数值，不要模拟。"))
runner.orchestrator.max_total_iterations = 12
run(submit(runner, session, session.session_id, prompt="读一下日志，按计划一步一步来。"))
out, cut = [], False
turn_ids = {}
for ev in seen:
    if "seq" not in ev:
        raise SystemExit("emit did not return the envelope: " + json.dumps(ev, ensure_ascii=False)[:200])
    out.append(ev)
    if ev["type"] == "step_failed":
        cut = True
        break
assert cut, [e["type"] for e in seen]
for i, ev in enumerate(out, 1):
    tid = turn_ids.setdefault(ev["turn_id"], f"t_9f3c2a00002{len(turn_ids)}")
    ev["seq"], ev["turn_id"], ev["ts"] = i, tid, round(1783800000.0 + i * 0.5, 1)
dest = Path(sys.argv[1])
dest.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in out), encoding="utf-8")
print([e["type"] for e in out])
