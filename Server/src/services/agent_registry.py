"""
In-memory registry of AI agents connected to the MCP server.

Each MCP client session (an AI agent) can register itself with a name and a
role ("Level Designer", "Gameplay Programmer", "QA", ...). The registry powers
the manage_agents tool, the mcpforunity://agents resource, and the live agents
dashboard served at /dashboard/agents in HTTP transport mode.

Agents are keyed by the same session key the Unity instance middleware uses
(client_id in HTTP mode), so activity recorded per tool call lands on the
right agent automatically.
"""
import time
from dataclasses import dataclass, field
from threading import RLock

# Presence is derived from last_seen at read time; agents don't need to
# heartbeat explicitly — every tool call refreshes last_seen via middleware.
PRESENCE_ACTIVE_SECONDS = 120.0
PRESENCE_IDLE_SECONDS = 600.0

AGENT_STATUSES = ("active", "busy", "idle", "blocked", "offline")


@dataclass
class AgentInfo:
    """A registered AI agent and its live activity state."""
    agent_id: str
    name: str
    role: str
    description: str | None = None
    status: str = "active"
    registered_at: float = field(default_factory=time.time)
    last_seen: float = field(default_factory=time.time)
    last_activity: str | None = None
    activity_count: int = 0
    unity_instance: str | None = None

    def presence(self, now: float | None = None) -> str:
        """Derived liveness: 'active', 'idle', or 'away' based on last_seen."""
        now = time.time() if now is None else now
        elapsed = now - self.last_seen
        if elapsed <= PRESENCE_ACTIVE_SECONDS:
            return "active"
        if elapsed <= PRESENCE_IDLE_SECONDS:
            return "idle"
        return "away"

    def to_dict(self, now: float | None = None) -> dict:
        now = time.time() if now is None else now
        return {
            "agent_id": self.agent_id,
            "name": self.name,
            "role": self.role,
            "description": self.description,
            "status": self.status,
            "presence": self.presence(now),
            "registered_at": self.registered_at,
            "last_seen": self.last_seen,
            "seconds_since_seen": max(0.0, now - self.last_seen),
            "last_activity": self.last_activity,
            "activity_count": self.activity_count,
            "unity_instance": self.unity_instance,
        }


class AgentRegistry:
    """Thread-safe registry of agents, keyed by session key."""

    def __init__(self):
        self._agents: dict[str, AgentInfo] = {}
        self._lock = RLock()

    def register(
        self,
        agent_id: str,
        name: str,
        role: str,
        description: str | None = None,
    ) -> AgentInfo:
        """Register or re-register an agent. Re-registering the same session
        keeps its registration time and activity counters."""
        with self._lock:
            existing = self._agents.get(agent_id)
            if existing:
                existing.name = name
                existing.role = role
                existing.description = description
                existing.status = "active"
                existing.last_seen = time.time()
                return existing
            agent = AgentInfo(agent_id=agent_id, name=name,
                              role=role, description=description)
            self._agents[agent_id] = agent
            return agent

    def update(
        self,
        agent_id: str,
        name: str | None = None,
        role: str | None = None,
        description: str | None = None,
        status: str | None = None,
    ) -> AgentInfo | None:
        """Update fields on a registered agent. Returns None if not registered."""
        with self._lock:
            agent = self._agents.get(agent_id)
            if agent is None:
                return None
            if name is not None:
                agent.name = name
            if role is not None:
                agent.role = role
            if description is not None:
                agent.description = description
            if status is not None:
                agent.status = status
            agent.last_seen = time.time()
            return agent

    def unregister(self, agent_id: str) -> bool:
        with self._lock:
            return self._agents.pop(agent_id, None) is not None

    def get(self, agent_id: str) -> AgentInfo | None:
        with self._lock:
            return self._agents.get(agent_id)

    def list_agents(self) -> list[AgentInfo]:
        """All registered agents, oldest registration first."""
        with self._lock:
            return sorted(self._agents.values(), key=lambda a: a.registered_at)

    def record_activity(
        self,
        agent_id: str,
        tool_name: str | None,
        unity_instance: str | None = None,
    ) -> None:
        """Record a tool call for a registered agent. No-op for unregistered
        sessions — agents opt in to the dashboard by registering."""
        with self._lock:
            agent = self._agents.get(agent_id)
            if agent is None:
                return
            agent.last_seen = time.time()
            agent.activity_count += 1
            if tool_name:
                agent.last_activity = tool_name
            if unity_instance:
                agent.unity_instance = unity_instance


def get_agent_session_key(ctx) -> str:
    """
    Derive a stable per-agent key for the calling MCP session.

    Prefers client_id (explicit, survives reconnects), then the MCP session id
    (stable per connection — distinguishes concurrent agents in HTTP mode where
    clients rarely send a client_id), then 'global' (single-agent stdio mode).
    """
    client_id = getattr(ctx, "client_id", None)
    if isinstance(client_id, str) and client_id:
        return client_id
    try:
        session_id = ctx.session_id
        if isinstance(session_id, str) and session_id:
            return session_id
    except Exception:
        pass
    return "global"


_agent_registry: AgentRegistry | None = None
_registry_lock = RLock()


def get_agent_registry() -> AgentRegistry:
    """Get the global agent registry (lazy singleton)."""
    global _agent_registry
    if _agent_registry is None:
        with _registry_lock:
            if _agent_registry is None:
                _agent_registry = AgentRegistry()
    return _agent_registry


def reset_agent_registry() -> None:
    """Replace the global registry with a fresh one (test seam)."""
    global _agent_registry
    with _registry_lock:
        _agent_registry = AgentRegistry()
