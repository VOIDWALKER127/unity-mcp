"""
Resource to list all registered AI agents and their roles.
"""
from typing import Any

from fastmcp import Context

from services.agent_registry import get_agent_registry
from services.registry import mcp_for_unity_resource


@mcp_for_unity_resource(
    uri="mcpforunity://agents",
    name="agents",
    description=(
        "Lists all AI agents registered on this server with their roles, "
        "status, and recent activity. Agents register via the manage_agents tool."
        "\n\nURI: mcpforunity://agents"
    ),
)
async def agents(ctx: Context) -> dict[str, Any]:
    await ctx.info("Listing registered agents")
    agent_list = [agent.to_dict()
                  for agent in get_agent_registry().list_agents()]
    return {
        "success": True,
        "agent_count": len(agent_list),
        "agents": agent_list,
    }
