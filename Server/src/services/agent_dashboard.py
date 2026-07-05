"""
HTML for the live AI agents dashboard, served at /dashboard/agents.

The page is fully self-contained (inline CSS/JS, no external assets) and polls
/api/agents for the registry state exposed by services.agent_registry.
"""

AGENTS_DASHBOARD_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MCP for Unity — Agents</title>
<style>
  :root {
    --page: #f9f9f7;
    --surface: #fcfcfb;
    --ink: #0b0b0b;
    --ink-2: #52514e;
    --muted: #898781;
    --hairline: #e1e0d9;
    --ring: rgba(11, 11, 11, 0.10);
    --good: #0ca30c;
    --warning: #fab219;
    --critical: #d03b3b;
    --slot-1: #2a78d6;
    --slot-2: #1baf7a;
    --slot-3: #eda100;
    --slot-4: #008300;
    --slot-5: #4a3aa7;
    --slot-6: #e34948;
    --slot-7: #e87ba4;
    --slot-8: #eb6834;
  }
  @media (prefers-color-scheme: dark) {
    :root {
      --page: #0d0d0d;
      --surface: #1a1a19;
      --ink: #ffffff;
      --ink-2: #c3c2b7;
      --muted: #898781;
      --hairline: #2c2c2a;
      --ring: rgba(255, 255, 255, 0.10);
      --slot-1: #3987e5;
      --slot-2: #199e70;
      --slot-3: #c98500;
      --slot-4: #008300;
      --slot-5: #9085e9;
      --slot-6: #e66767;
      --slot-7: #d55181;
      --slot-8: #d95926;
    }
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    background: var(--page);
    color: var(--ink);
    font: 15px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif;
  }
  .wrap { max-width: 1080px; margin: 0 auto; padding: 28px 20px 48px; }
  header { display: flex; align-items: baseline; gap: 12px; flex-wrap: wrap; }
  h1 { font-size: 20px; margin: 0; }
  .conn { font-size: 13px; color: var(--muted); margin-left: auto; }
  .conn.err { color: var(--critical); }

  .tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; margin: 20px 0; }
  .tile {
    background: var(--surface); border: 1px solid var(--ring); border-radius: 10px;
    padding: 14px 16px;
  }
  .tile .k { font-size: 12px; color: var(--ink-2); letter-spacing: 0.02em; }
  .tile .v { font-size: 28px; font-weight: 650; margin-top: 2px; }

  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 14px; }
  .card {
    background: var(--surface); border: 1px solid var(--ring); border-radius: 12px;
    padding: 16px; display: flex; flex-direction: column; gap: 10px;
  }
  .card-head { display: flex; align-items: flex-start; gap: 10px; }
  .avatar {
    width: 38px; height: 38px; border-radius: 10px; flex: none;
    display: flex; align-items: center; justify-content: center;
    color: #fff; font-weight: 700; font-size: 15px;
  }
  .who { min-width: 0; }
  .who .name { font-weight: 650; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .role-chip {
    display: inline-flex; align-items: center; gap: 6px;
    font-size: 12.5px; color: var(--ink-2);
    border: 1px solid var(--hairline); border-radius: 999px;
    padding: 1px 9px; margin-top: 3px; max-width: 100%;
  }
  .role-chip .dot { width: 8px; height: 8px; border-radius: 50%; flex: none; }
  .presence { margin-left: auto; flex: none; font-size: 12.5px; display: flex; align-items: center; gap: 5px; }
  .presence .p-ico { font-size: 11px; }
  .p-active { color: var(--good); }
  .p-idle { color: var(--warning); }
  .p-away { color: var(--muted); }
  .desc { font-size: 13.5px; color: var(--ink-2); margin: 0; }
  .meta { border-top: 1px solid var(--hairline); padding-top: 10px; font-size: 12.5px; color: var(--muted); display: grid; gap: 3px; }
  .meta b { color: var(--ink-2); font-weight: 550; }
  .meta .num { font-variant-numeric: tabular-nums; }

  .empty {
    background: var(--surface); border: 1px dashed var(--hairline); border-radius: 12px;
    padding: 36px 24px; text-align: center; color: var(--ink-2);
  }
  .empty h2 { color: var(--ink); font-size: 16px; margin: 0 0 8px; }
  .empty code {
    background: var(--page); border: 1px solid var(--hairline); border-radius: 6px;
    padding: 2px 6px; font-size: 12.5px;
  }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>AI Agents</h1>
    <span style="color: var(--muted); font-size: 13px;">MCP for Unity</span>
    <span class="conn" id="conn">connecting…</span>
  </header>
  <div class="tiles" id="tiles"></div>
  <div id="content"></div>
</div>
<script>
(function () {
  "use strict";
  var SLOTS = ["--slot-1", "--slot-2", "--slot-3", "--slot-4", "--slot-5", "--slot-6", "--slot-7", "--slot-8"];
  // Color follows the role, assigned in fixed order as roles first appear and
  // never reassigned while the page is open — survivors keep their hue.
  var roleSlots = {};
  var roleCount = 0;

  function roleColor(role) {
    if (!(role in roleSlots)) {
      roleSlots[role] = SLOTS[roleCount % SLOTS.length];
      roleCount += 1;
    }
    return "var(" + roleSlots[role] + ")";
  }

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function ago(seconds) {
    if (seconds < 5) return "just now";
    if (seconds < 60) return Math.floor(seconds) + "s ago";
    if (seconds < 3600) return Math.floor(seconds / 60) + "m ago";
    if (seconds < 86400) return Math.floor(seconds / 3600) + "h ago";
    return Math.floor(seconds / 86400) + "d ago";
  }

  var PRESENCE = {
    active: { ico: "\\u25CF", label: "Active", cls: "p-active" },
    idle:   { ico: "\\u25D0", label: "Idle",   cls: "p-idle" },
    away:   { ico: "\\u25CB", label: "Away",   cls: "p-away" }
  };

  function tile(label, value) {
    return '<div class="tile"><div class="k">' + esc(label) + '</div><div class="v">' + esc(value) + "</div></div>";
  }

  function card(a) {
    var color = roleColor(a.role);
    var initial = (a.name || "?").trim().charAt(0).toUpperCase();
    var p = PRESENCE[a.presence] || PRESENCE.away;
    var html = '<div class="card">';
    html += '<div class="card-head">';
    html += '<div class="avatar" style="background:' + color + '">' + esc(initial) + "</div>";
    html += '<div class="who"><div class="name" title="' + esc(a.agent_id) + '">' + esc(a.name) + "</div>";
    html += '<span class="role-chip"><span class="dot" style="background:' + color + '"></span>' + esc(a.role) + "</span></div>";
    html += '<span class="presence ' + p.cls + '"><span class="p-ico">' + p.ico + "</span>" + p.label + "</span>";
    html += "</div>";
    if (a.description) html += '<p class="desc">' + esc(a.description) + "</p>";
    html += '<div class="meta">';
    html += "<span><b>Status:</b> " + esc(a.status) + "</span>";
    if (a.last_activity) html += "<span><b>Last tool:</b> " + esc(a.last_activity) + " · " + esc(ago(a.seconds_since_seen)) + "</span>";
    else html += "<span><b>Last seen:</b> " + esc(ago(a.seconds_since_seen)) + "</span>";
    html += '<span><b>Actions:</b> <span class="num">' + esc(a.activity_count) + "</span></span>";
    if (a.unity_instance) html += "<span><b>Unity:</b> " + esc(a.unity_instance) + "</span>";
    html += "</div></div>";
    return html;
  }

  var EMPTY =
    '<div class="empty"><h2>No agents registered yet</h2>' +
    "<p>Each AI agent joins the dashboard by calling the <code>manage_agents</code> tool:<br>" +
    '<code>manage_agents(action="register", name="Claude — Level Design", role="Level Designer")</code></p></div>';

  function render(agents) {
    var active = agents.filter(function (a) { return a.presence === "active"; }).length;
    var roles = {};
    var actions = 0;
    agents.forEach(function (a) { roles[a.role] = true; actions += a.activity_count; });
    document.getElementById("tiles").innerHTML =
      tile("Agents", agents.length) +
      tile("Active now", active) +
      tile("Roles", Object.keys(roles).length) +
      tile("Actions taken", actions);
    document.getElementById("content").innerHTML = agents.length
      ? '<div class="grid">' + agents.map(card).join("") + "</div>"
      : EMPTY;
  }

  function poll() {
    fetch("/api/agents").then(function (r) { return r.json(); }).then(function (data) {
      var conn = document.getElementById("conn");
      conn.textContent = "live · updated " + new Date().toLocaleTimeString();
      conn.classList.remove("err");
      render(data.agents || []);
    }).catch(function () {
      var conn = document.getElementById("conn");
      conn.textContent = "server unreachable — retrying…";
      conn.classList.add("err");
    });
  }

  poll();
  setInterval(poll, 2000);
})();
</script>
</body>
</html>
"""


def render_dashboard_html() -> str:
    """Return the self-contained agents dashboard page."""
    return AGENTS_DASHBOARD_HTML
