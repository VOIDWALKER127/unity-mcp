from typing import Annotated, Any, Literal

from fastmcp import Context
from mcp.types import ToolAnnotations

from services.agent_registry import get_agent_registry, get_agent_session_key
from services.registry import mcp_for_unity_tool


@mcp_for_unity_tool(
    unity_target=None,
    group=None,
    description=(
        "Manage the AI agents dashboard. Register this agent with a name and role "
        "('Level Designer', 'Gameplay Programmer', 'QA', ...) so it appears on the "
        "live dashboard (/dashboard/agents in HTTP mode) alongside other agents. "
        "Actions: register (name + role required), update (change name/role/"
        "description/status), unregister, list (all registered agents)."
    ),
    annotations=ToolAnnotations(
        title="Manage Agents",
    ),
)
async def manage_agents(
    ctx: Context,
    action: Annotated[Literal["register", "update", "unregister", "list"], "Action to perform"],
    name: Annotated[str | None, "Agent display name, e.g. 'Claude — Level Design'"] = None,
    role: Annotated[str | None, "Agent's role, e.g. 'Level Designer'"] = None,
    description: Annotated[str | None, "What this agent is responsible for"] = None,
    status: Annotated[Literal["active", "busy", "idle", "blocked", "offline"] | None,
                      "Self-declared status (update only)"] = None,
) -> dict[str, Any]:
    registry = get_agent_registry()
    agent_id = get_agent_session_key(ctx)

    if action == "list":
        agents = [agent.to_dict() for agent in registry.list_agents()]
        return {
            "success": True,
            "message": f"{len(agents)} agent(s) registered.",
            "data": {"agent_count": len(agents), "agents": agents},
        }

    if action == "register":
        name_value = (name or "").strip()
        role_value = (role or "").strip()
        if not name_value or not role_value:
            return {
                "success": False,
                "error": "Both 'name' and 'role' are required to register an agent.",
            }
        agent = registry.register(
            agent_id, name_value, role_value, description)
        return {
            "success": True,
            "message": f"Registered agent '{agent.name}' as {agent.role}.",
            "data": {"agent": agent.to_dict()},
        }

    if action == "update":
        if name is None and role is None and description is None and status is None:
            return {
                "success": False,
                "error": "Provide at least one of 'name', 'role', 'description', or 'status' to update.",
            }
        agent = registry.update(
            agent_id, name=name, role=role, description=description, status=status)
        if agent is None:
            return {
                "success": False,
                "error": "This session has no registered agent. Call manage_agents with action='register' first.",
            }
        return {
            "success": True,
            "message": f"Updated agent '{agent.name}'.",
            "data": {"agent": agent.to_dict()},
        }

    # action == "unregister"
    if registry.unregister(agent_id):
        return {"success": True, "message": "Agent unregistered."}
    return {
        "success": False,
        "error": "This session has no registered agent to unregister.",
    }
