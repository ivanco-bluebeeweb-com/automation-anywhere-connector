"""The single 'App settings' screen (center slot) -- connection management
(disconnect per Control Room tenant) for Automation Anywhere Connector.
Split out of panels.py per the same convention as UiPath's / MuleSoft's /
n8n's / Make.com Connector's / Power Automate Connector's
panels_settings.py.

Per ~/UI_INTERFACE_STANDARD.md: the left sidebar never wraps the connect
form in a Card, and disconnect (never exposed in the sidebar itself) lives
here, one row per connected Control Room tenant. The one secondary
"App settings" button sits LAST at the bottom of the sidebar.
"""
from __future__ import annotations

from imperal_sdk import ui

from app import ext
import handlers as h


def _connection_row(c: dict) -> ui.UINode:
    label = c.get("title") or c.get("detail", "")
    return ui.Stack(direction="v", gap=1, align="start", children=[
        ui.Text(label, variant="body"),
        ui.Text(c.get("detail", ""), variant="caption"),
        ui.Button(
            "Disconnect", variant="danger", size="sm",
            on_click=ui.Call("disconnect_automation_anywhere", {"connection_id": c.get("id")}),
        ),
    ])


def _connections_section(connections: list[dict]) -> ui.UINode:
    if not connections:
        return ui.Stack(direction="v", gap=1, children=[
            ui.Text("Connections", variant="heading"),
            ui.Text("No Control Rooms connected yet.", variant="caption"),
        ])
    children: list[ui.UINode] = [ui.Text("Connections", variant="heading")]
    for i, c in enumerate(connections):
        if i > 0:
            children.append(ui.Divider())
        children.append(_connection_row(c))
    return ui.Stack(direction="v", gap=2, align="start", children=children)


@ext.panel("aa_settings", slot="center", title="Automation Anywhere -- App settings")
async def aa_settings_panel(ctx, **kwargs) -> ui.UINode:
    result = await h.list_connections(ctx, h.NoParams())
    connections = [item.dict() if hasattr(item, "dict") else item for item in (result.data.items if result.ok else [])]
    return ui.Stack(direction="v", gap=3, align="stretch", children=[
        ui.Header(text="App settings", level=2),
        _connections_section(connections),
    ])
