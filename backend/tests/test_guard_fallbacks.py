"""只认卡判定的 except 兜底（build 87 S9）：判不了 = 按更严的一侧（当作只认卡）。

三处各自独立 fail-closed，各钉一个测试：
- MCPRegistry.is_card_only：工具的 approval_card_only 读取抛异常 → True；
- Orchestrator._card_only：注册表 is_card_only 抛异常 → True（预览出不来就不出卡、打回模型）；
- TurnRunner._batch_card_only：挂起时没记 card_only、此刻注册表判不了 → 批准须带 card_ack（409）。
"""
import asyncio

import pytest

from framework.mcp.registry import MCPRegistry


def _boom(_name):
    raise RuntimeError("registry cannot decide")


def _write_tool(name="danger_op"):
    from .fake_engine import FakeTool
    return FakeTool(name, approval=True, read_only=False, concurrency_safe=False)


# ── MCPRegistry.is_card_only ───────────────────────────────────────────────────

def test_registry_is_card_only_is_true_when_the_flag_cannot_be_read(tmp_path):
    from .fake_engine import FakeTool

    class Exploding(FakeTool):
        @property
        def approval_card_only(self):
            raise RuntimeError("attribute broke")

    tools_dir = tmp_path / "tools"
    tools_dir.mkdir()
    registry = MCPRegistry(tools_dir)                 # 空目录：不加载任何真实工具
    registry._tools["send_email"] = Exploding("send_email", approval=True, read_only=False)
    registry._tools["danger_op"] = _write_tool()
    assert registry.is_card_only("send_email") is True
    # 对照：读得出来的照常判（没有 approval_card_only = 不是只认卡；未注册名 = 不是）
    assert registry.is_card_only("danger_op") is False
    assert registry.is_card_only("nope") is False


# ── Orchestrator._card_only ────────────────────────────────────────────────────

def test_orchestrator_treats_an_undecidable_tool_as_card_only(make_session):
    """无预览钩子的需审批调用：判得出「不是只认卡」时照常出卡；判不了时按只认卡 fail-closed——
    预览出不来 → 不出卡、不执行、以 System Error 打回模型。"""
    from framework.core.orchestrator import Orchestrator
    from .fake_engine import FakeEngine, FakeRegistry, call
    from .test_orchestrator_lifecycles import GEN, begin_turn
    registry = FakeRegistry([_write_tool()])
    registry.is_card_only = _boom
    orch = Orchestrator(FakeEngine([{"tool_calls": [call("danger_op", target="A")]}]
                                   + [{"text": "done"}] * 3),
                        registry, {"react_max_steps": 4, "max_total_iterations": 12})
    session = make_session()
    session.add_user_message("go")
    begin_turn(session)
    result = asyncio.run(orch.run_turn(session, journal=session.journal, **GEN))
    assert result["status"] != "pending_approval"
    assert registry.executed == []
    assert "approval card could not be prepared" in str(session.history)


# ── TurnRunner._batch_card_only ────────────────────────────────────────────────

def test_turn_runner_requires_card_ack_when_the_registry_cannot_decide(make_session):
    from framework.core.turn_runner import CARD_CONFIRMATION_REQUIRED, TurnConflict
    from .fake_engine import FakeEngine, FakeRegistry, call
    from .test_turn_runner import make_runner, submit
    registry = FakeRegistry([_write_tool()])
    runner = make_runner(FakeEngine([{"tool_calls": [call("danger_op", target="A")]},
                                     {"text": "done"}]), registry)
    session = make_session()

    async def scenario():
        await submit(runner, session, "s")
        assert session.journal.turn_state == "awaiting_approval"
        # 挂起时记下的是「不是只认卡」：只剩此刻注册表的判定这一条路
        assert session.pending_card_meta and not any(
            m.get("card_only") for m in session.pending_card_meta)
        registry.is_card_only = _boom
        before = session.journal.turn_snapshot()
        with pytest.raises(TurnConflict, match=CARD_CONFIRMATION_REQUIRED):
            await runner.accept_approval(session, "s", True)
        assert session.journal.turn_snapshot() == before
        assert session.journal.turn_state == "awaiting_approval"
        assert registry.executed == []
        await runner.accept_approval(session, "s", True, card_ack=True)
        await runner.run_approval(session, "s", True)

    asyncio.run(scenario())
    assert registry.executed == [{"name": "danger_op", "args": {"target": "A"}}]
