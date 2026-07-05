"""Tests for the AI agents dashboard: registry, manage_agents tool, resource, and page."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from services.agent_registry import (
    PRESENCE_ACTIVE_SECONDS,
    PRESENCE_IDLE_SECONDS,
    AgentRegistry,
    get_agent_registry,
    get_agent_session_key,
    reset_agent_registry,
)
from services.agent_dashboard import render_dashboard_html
from services.tools.manage_agents import manage_agents

# ── Fixtures ─────────────────────────────────────────────────────────


@pytest.fixture(autouse=True)
def fresh_registry():
    reset_agent_registry()
    yield
    reset_agent_registry()


def run_tool(**kwargs):
    ctx = SimpleNamespace(client_id="client-1")
    return asyncio.run(manage_agents(ctx, **kwargs))


# ── Registry ─────────────────────────────────────────────────────────


def test_register_and_list():
    registry = AgentRegistry()
    registry.register("a", "Claude", "Level Designer", "Builds levels")
    registry.register("b", "GPT", "QA")
    agents = registry.list_agents()
    assert [agent.agent_id for agent in agents] == ["a", "b"]
    assert agents[0].role == "Level Designer"
    assert agents[0].description == "Builds levels"


def test_reregister_keeps_registration_and_activity():
    registry = AgentRegistry()
    first = registry.register("a", "Claude", "QA")
    registry.record_activity("a", "manage_scene")
    again = registry.register("a", "Claude v2", "Level Designer")
    assert again is first
    assert again.name == "Claude v2"
    assert again.role == "Level Designer"
    assert again.activity_count == 1
    assert again.registered_at == first.registered_at


def test_update_fields_and_missing_agent():
    registry = AgentRegistry()
    assert registry.update("ghost", name="X") is None
    registry.register("a", "Claude", "QA")
    updated = registry.update("a", role="Tester", status="busy")
    assert updated.role == "Tester"
    assert updated.status == "busy"
    assert updated.name == "Claude"  # untouched fields preserved


def test_unregister():
    registry = AgentRegistry()
    registry.register("a", "Claude", "QA")
    assert registry.unregister("a") is True
    assert registry.unregister("a") is False
    assert registry.list_agents() == []


def test_record_activity_updates_registered_agent_only():
    registry = AgentRegistry()
    registry.record_activity("ghost", "manage_scene")  # no-op, no ghost entry
    assert registry.list_agents() == []

    registry.register("a", "Claude", "QA")
    registry.record_activity("a", "manage_scene", "MyGame@abc123")
    agent = registry.get("a")
    assert agent.activity_count == 1
    assert agent.last_activity == "manage_scene"
    assert agent.unity_instance == "MyGame@abc123"


def test_presence_thresholds():
    registry = AgentRegistry()
    agent = registry.register("a", "Claude", "QA")
    now = agent.last_seen
    assert agent.presence(now) == "active"
    assert agent.presence(now + PRESENCE_ACTIVE_SECONDS + 1) == "idle"
    assert agent.presence(now + PRESENCE_IDLE_SECONDS + 1) == "away"


def test_to_dict_shape():
    registry = AgentRegistry()
    agent = registry.register("a", "Claude", "QA")
    payload = agent.to_dict(now=agent.last_seen + 10)
    assert payload["agent_id"] == "a"
    assert payload["presence"] == "active"
    assert payload["seconds_since_seen"] == pytest.approx(10, abs=0.5)


def test_global_singleton_reset():
    registry = get_agent_registry()
    registry.register("a", "Claude", "QA")
    reset_agent_registry()
    assert get_agent_registry().list_agents() == []


# ── manage_agents tool ───────────────────────────────────────────────


def test_tool_register_requires_name_and_role():
    result = run_tool(action="register", name="Claude")
    assert result["success"] is False
    result = run_tool(action="register", role="QA")
    assert result["success"] is False


def test_tool_register_and_list():
    result = run_tool(action="register", name="Claude",
                      role="Level Designer", description="Builds levels")
    assert result["success"] is True
    assert result["data"]["agent"]["agent_id"] == "client-1"

    listed = run_tool(action="list")
    assert listed["success"] is True
    assert listed["data"]["agent_count"] == 1
    assert listed["data"]["agents"][0]["role"] == "Level Designer"


def test_tool_update():
    run_tool(action="register", name="Claude", role="QA")
    result = run_tool(action="update", status="busy", role="Tester")
    assert result["success"] is True
    assert result["data"]["agent"]["status"] == "busy"
    assert result["data"]["agent"]["role"] == "Tester"


def test_tool_update_requires_registration():
    result = run_tool(action="update", status="busy")
    assert result["success"] is False
    assert "register" in result["error"]


def test_tool_update_requires_a_field():
    run_tool(action="register", name="Claude", role="QA")
    result = run_tool(action="update")
    assert result["success"] is False


def test_tool_unregister():
    run_tool(action="register", name="Claude", role="QA")
    assert run_tool(action="unregister")["success"] is True
    assert run_tool(action="unregister")["success"] is False


# ── Session key derivation ───────────────────────────────────────────


def test_agent_session_key_prefers_client_id():
    ctx = SimpleNamespace(client_id="client-1", session_id="sess-1")
    assert get_agent_session_key(ctx) == "client-1"


def test_agent_session_key_falls_back_to_session_id():
    ctx = SimpleNamespace(client_id=None, session_id="sess-1")
    assert get_agent_session_key(ctx) == "sess-1"


def test_agent_session_key_global_fallback():
    class Ctx:
        client_id = None

        @property
        def session_id(self):
            raise RuntimeError("no session")

    assert get_agent_session_key(Ctx()) == "global"


# ── Resource ─────────────────────────────────────────────────────────


def test_agents_resource_lists_registry():
    from services.resources.agents import agents as agents_resource

    get_agent_registry().register("a", "Claude", "QA")
    ctx = SimpleNamespace(info=AsyncMock())
    result = asyncio.run(agents_resource(ctx))
    assert result["success"] is True
    assert result["agent_count"] == 1
    assert result["agents"][0]["name"] == "Claude"


# ── Middleware activity hook ─────────────────────────────────────────


def test_middleware_records_activity_for_registered_agent():
    from fastmcp.server.middleware import MiddlewareContext  # noqa: F401 (import guard)
    from transport.unity_instance_middleware import UnityInstanceMiddleware

    get_agent_registry().register("client-9", "Claude", "QA")

    middleware = UnityInstanceMiddleware()
    ctx = SimpleNamespace(
        client_id="client-9",
        get_state=AsyncMock(return_value="MyGame@abc123"),
    )
    context = SimpleNamespace(
        fastmcp_context=ctx,
        message=SimpleNamespace(name="manage_scene"),
    )
    asyncio.run(middleware._record_agent_activity(context))

    agent = get_agent_registry().get("client-9")
    assert agent.activity_count == 1
    assert agent.last_activity == "manage_scene"
    assert agent.unity_instance == "MyGame@abc123"


# ── Dashboard page ───────────────────────────────────────────────────


def test_dashboard_html_is_self_contained():
    html = render_dashboard_html()
    assert "/api/agents" in html
    assert "manage_agents" in html
    assert "<script>" in html
    # No external assets — the page must work behind a strict CSP / offline.
    assert "http://" not in html
    assert "https://" not in html
