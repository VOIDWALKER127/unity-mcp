"""Agents CLI commands - view the AI agents registered on the server."""

import click

from cli.utils.config import get_config
from cli.utils.connection import run_list_agents, handle_unity_errors
from cli.utils.output import print_info


@click.group()
def agents():
    """AI agents dashboard - list registered agents and their roles."""
    pass


@agents.command("list")
@handle_unity_errors
def list_registered_agents():
    """List AI agents registered on the MCP server.

    \\b
    Examples:
        unity-mcp agents list
    """
    config = get_config()

    result = run_list_agents(config)
    agent_list = result.get("agents", []) if isinstance(result, dict) else []

    if not agent_list:
        print_info("No agents registered. Agents join via the manage_agents tool.")
        return

    click.echo(f"Registered agents ({len(agent_list)}):")
    for agent in agent_list:
        name = agent.get("name", "Unknown")
        role = agent.get("role", "?")
        presence = agent.get("presence", "away")
        status = agent.get("status", "")
        count = agent.get("activity_count", 0)
        last_tool = agent.get("last_activity")

        click.echo(f"  • {name} — {role} [{presence}/{status}]")
        detail = f"    actions: {count}"
        if last_tool:
            detail += f", last tool: {last_tool}"
        unity_instance = agent.get("unity_instance")
        if unity_instance:
            detail += f", unity: {unity_instance}"
        click.echo(detail)


@agents.command("dashboard")
def dashboard_url():
    """Print the URL of the live agents dashboard.

    \\b
    Examples:
        unity-mcp agents dashboard
    """
    config = get_config()
    click.echo(f"http://{config.host}:{config.port}/dashboard/agents")
