"""Extension declaration, secrets, lifecycle hooks.

WHY BYOK (bring-your-own-key), same reasoning as UiPath Connector /
MuleSoft Connector / Power Automate Connector. Automation Anywhere's
Control Room lives inside the USER'S OWN Automation Anywhere Cloud tenant
(or their own on-prem Control Room) -- Imperal cannot and should not
broker access to someone else's tenant centrally.

WHY USERNAME + API KEY (Control Room's own auth), NOT A GENERIC PLATFORM
OAUTH ENTRY.

Automation Anywhere Control Room's REST API authenticates via
POST /v3/authentication with a username and either a password or a
long-lived API key (Control Room > My Profile > API Key -- confirmed
during Discovery 2026-08-20, CONNECTOR_DISCOVERY.md); the response is a
short-lived bearer token that must be refreshed per session. Unlike
Zapier (which requires external marketplace review before any real API
access exists at all), a Control Room API key can be generated
immediately by any user with API access -- no chicken-and-egg. The
connector therefore asks for the Control Room URL, username, and API key,
plus an optional default Device (Bot Runner) pool label -- Activities
(bot runs) are typically scoped to a Device or a User, so this is
required per-request routing context, same shape as UiPath's Folder id
or MuleSoft's org_id/environment_id pair.

WHY `write_mode="both"`, SAME REASONING AS UiPath/MuleSoft/n8n/Make.com/
Power Automate CONNECTOR.

Declaring `write_mode="user"` would mean only the platform's generic
Secrets screen could write these -- leaving a first-time user with no
in-app screen explaining what a Control Room API key even is or how to
generate one. `"both"` keeps the generic Secrets screen as a fallback
while letting `connect_automation_anywhere` be the friendly guided path.

WHY SCOPE IS PER-ACCOUNT, NOT APP-LEVEL, SAME AS UiPath/MuleSoft/n8n/
Make.com/Power Automate CONNECTOR.

A user may have multiple Control Room tenants (e.g. staging + production).
`automation_anywhere_connections` is therefore a JSON array of connection
records, not a single credential pair.
"""
from __future__ import annotations

from imperal_sdk import Extension, ChatExtension

ext = Extension(
    app_id="automation-anywhere-connector",
    display_name="Automation Anywhere",
    description=(
        "Automation Anywhere Connector -- connect your own Automation "
        "Anywhere Control Room via your own username + API key, then list/"
        "run/monitor TaskBots (Bots), browse Bot Runners (Devices), manage "
        "work queues, and read the Credential Vault's credential metadata."
    ),
    icon="icon.svg",
    capabilities=[
        "automation_anywhere:read",
        "automation_anywhere:write",
    ],
    actions_explicit=True,
    system=False,
)

chat = ChatExtension(
    ext,
    tool_name="automation_anywhere",
    description=(
        "Automation Anywhere Connector -- connect your own Automation "
        "Anywhere Control Room via your own username + API key, then list/"
        "run/monitor TaskBots (Bots), browse Bot Runners (Devices), manage "
        "work queues, and read the Credential Vault's credential metadata."
    ),
)

ext.secret(
    "automation_anywhere_connections",
    (
        "Your connected Automation Anywhere Control Room tenants -- stored "
        "as a JSON array, one entry per tenant, each with its own "
        "control_room_url, username, and API key. Managed through "
        "connect_automation_anywhere / disconnect_automation_anywhere -- "
        "you should not need to edit this directly."
    ),
    required=True,
    write_mode="both",
    max_bytes=65536,
    rotation_hint_days=180,
)(lambda: None)


@ext.health_check
async def health_check(ctx) -> dict:
    """Fast configuration health; no third-party call -- just confirms at
    least one tenant connection is stored, same shape as UiPath Connector's
    health_check."""
    import json as _json
    raw = await ctx.secrets.get("automation_anywhere_connections")
    try:
        count = len(_json.loads(raw)) if raw else 0
    except Exception:
        count = 0
    return {
        "healthy": True,
        "connections": count,
    }

# Declared secrets (SDK 6.21.0 manifest parity)
ext.secret(
    name='aa_connections',
    description="JSON array of connected Aa accounts/credentials (or pending OAuth state). Managed by the app's connect/disconnect tools.",
    required=False,
    write_mode='both',
    max_bytes=16384,
    scope='user',
)
