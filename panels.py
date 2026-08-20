"""Panel UI -- connections list/connect form + Bots list.

SIDEBAR CONTENT -- NO CARDS ANYWHERE, per ~/UI_INTERFACE_STANDARD.md's
"left sidebar, no decorated cards" rule (same convention as UiPath
Connector's / MuleSoft Connector's panels.py).

Every section (connections, connect form, bots) is a plain ui.Stack,
content stacked vertically and left-aligned, sections separated by
ui.Divider() -- no Card border/background/shadow anywhere in this slot.
Disconnect lives only in the "App settings" screen (panels_settings.py).
The one secondary "App settings" button is always the LAST element at the
bottom of the sidebar.

WHY A FULL FORM, NOT A TOKEN LIKE n8n/Make.com/Slack.

Automation Anywhere's Control Room auth needs control_room_url + username +
api_key -- see app.py's module docstring for the full reasoning (Control
Room's own authentication endpoint). The form therefore asks for those
three required fields plus an optional default device pool and label, with
a help panel (opened via ui.Call("__panel__aa_connect_help")) explaining
where to find each one -- the same shape as UiPath Connector's 5-field
form. No intro heading/description text lives in the sidebar itself --
that walkthrough lives ONLY in the help panel's content, per
UI_INTERFACE_STANDARD.md's "no sidebar instructions duplicating the
modal" rule.

CENTER SLOT -- per ~/UI_INTERFACE_STANDARD.md, an app with no dedicated
center content needs a base (non-overlay) center panel with the canonical
"Nothing to show here" text, registered with center_overlay=True so the
session-init batch actually picks it up (same lesson learned and recorded
for UiPath/MuleSoft/Make.com/n8n/Power Automate Connector).
"""
from __future__ import annotations

from imperal_sdk import ui

import aa_client as ac
from app import ext
import handlers as h


def _settings_button() -> ui.UINode:
    """The one required secondary entry point into the settings screen --
    always the last element at the bottom of the sidebar."""
    return ui.Button(
        "App settings", variant="secondary", size="sm", full_width=True,
        icon="settings", on_click=ui.Call("__panel__aa_settings"),
    )


def _connection_row(c: dict) -> ui.UINode:
    label = c.get("title") or c.get("detail", "")
    return ui.Stack(direction="v", gap=1, align="start", children=[
        ui.Text(label, variant="body"),
        ui.Text(c.get("detail", ""), variant="caption"),
    ])


def _connections_section(connections: list[dict]) -> ui.UINode:
    if not connections:
        return ui.Stack(direction="v", gap=1, children=[])
    children: list[ui.UINode] = [ui.Text("Connected Control Rooms", variant="subtitle")]
    for i, c in enumerate(connections):
        if i > 0:
            children.append(ui.Divider())
        children.append(_connection_row(c))
    return ui.Stack(direction="v", gap=2, align="start", children=children)


def _bot_row(b) -> ui.UINode:
    return ui.Stack(direction="v", gap=0, align="start", children=[
        ui.Text(b.title, variant="body"),
        ui.Text(b.path or b.type or "", variant="caption"),
    ])


def _bots_section(bots: list) -> ui.UINode:
    if not bots:
        return ui.Stack(direction="v", gap=1, children=[
            ui.Text("Bots", variant="subtitle"),
            ui.Text("No bots found yet.", variant="caption"),
        ])
    children: list[ui.UINode] = [ui.Text("Bots", variant="subtitle")]
    for i, b in enumerate(bots):
        if i > 0:
            children.append(ui.Divider())
        children.append(_bot_row(b))
    return ui.Stack(direction="v", gap=2, align="start", children=children)


def _connect_section() -> ui.UINode:
    """Plain content, no Card wrapper. Stretched full-width per
    UI_INTERFACE_STANDARD.md. No intro heading/description text here --
    the Control Room walkthrough lives ONLY in aa_connect_help's panel
    (button below opens it); repeating it here would duplicate that
    instruction."""
    return ui.Stack(direction="v", gap=3, align="stretch", children=[
        ui.Button("How do I set this up?", variant="ghost", size="sm",
                  icon="HelpCircle",
                  on_click=ui.Call("__panel__aa_connect_help")),
        ui.Form(
            action="connect_automation_anywhere",
            submit_label="Verify and connect",
            children=[
                ui.Stack(direction="v", gap=1, children=[
                    ui.Text("Control Room URL", variant="caption"),
                    ui.Input(param_name="control_room_url", placeholder="https://yourtenant.my.automationanywhere.digital"),
                ]),
                ui.Stack(direction="v", gap=1, children=[
                    ui.Text("Username", variant="caption"),
                    ui.Input(param_name="username", placeholder="Control Room username"),
                ]),
                ui.Stack(direction="v", gap=1, children=[
                    ui.Text("API key", variant="caption"),
                    ui.Password(param_name="api_key", placeholder="Control Room API key"),
                ]),
                ui.Stack(direction="v", gap=1, children=[
                    ui.Text("Default device pool (optional)", variant="caption"),
                    ui.Input(param_name="default_device_pool", placeholder="e.g. Finance Bot Runners"),
                ]),
                ui.Stack(direction="v", gap=1, children=[
                    ui.Text("Label (optional)", variant="caption"),
                    ui.Input(param_name="label", placeholder="e.g. Production"),
                ]),
            ],
        ),
    ])


@ext.panel("aa_connect", slot="left", title="Automation Anywhere", icon="🤖",
           default_width=320, min_width=260, max_width=420)
async def aa_connect_panel(ctx, **kwargs) -> object:
    connections = await h._load_connections(ctx)
    connected = bool(connections)

    header = ui.Header(text="Automation Anywhere", level=2,
                        subtitle="Manage your Control Room bots, devices, and activities from Imperal")

    if not connected:
        return ui.Stack(direction="v", gap=4, align="stretch", children=[
            header,
            _connect_section(),
            ui.Divider(),
            _settings_button(),
        ])

    bots: list = []
    first = connections[0]
    try:
        tok = await ac.get_auth_token(ctx, first["control_room_url"], first["username"], first["api_key"])
        if tok.get("ok"):
            raw = await ac.list_bots(ctx, tok["token"], first["control_room_url"])
            from schemas import Bot
            bots = [
                Bot(id=str(b.get("id", "")), title=b.get("name", ""), path=b.get("path", "") or "",
                    description=b.get("description", "") or "", type=b.get("type", "") or "")
                for b in raw
            ]
    except ac.ClientFail:
        bots = []

    return ui.Stack(direction="v", gap=4, align="stretch", children=[
        header,
        _connections_section(connections),
        ui.Divider(),
        _connect_section(),
        ui.Divider(),
        _bots_section(bots),
        ui.Divider(),
        _settings_button(),
    ])


@ext.panel("aa_connect_help", slot="center", title="Connecting Automation Anywhere")
async def aa_connect_help(ctx, **kwargs) -> ui.UINode:
    return ui.Stack(direction="v", gap=3, align="stretch", children=[
        ui.Header(text="Connecting Automation Anywhere", level=2),
        ui.Text(
            "1. In Control Room, go to your profile menu -> My Profile -> API Key, "
            "and generate (or copy) your API key.",
            variant="body",
        ),
        ui.Text(
            "2. Your Control Room URL is the base address you use to log in, e.g. "
            "https://yourtenant.my.automationanywhere.digital (no trailing path).",
            variant="body",
        ),
        ui.Text(
            "3. Paste the Control Room URL, your username, and the API key into the "
            "form in the sidebar, then press \"Verify and connect\".",
            variant="body",
        ),
        ui.Text(
            "Note: this connector manages Bots, Devices, Activities, Work Queues and "
            "Credential Vault metadata only -- Bot Creator (the visual designer) and "
            "IQ Bot document automation are out of scope.",
            variant="caption",
        ),
    ])


@ext.panel("aa_center", slot="center", title="Automation Anywhere", icon="🤖", center_overlay=True)
async def aa_center_panel(ctx, **kwargs) -> ui.UINode:
    return ui.Stack(direction="v", gap=2, align="center", children=[
        ui.Text(
            "Nothing to show here -- this app is managed entirely from the sidebar.",
            variant="body",
        ),
    ])
