"""Chat functions for Automation Anywhere Connector: connection management,
Bots, Devices, Activities (bot runs), Work Queues/queue items, Credential
Vault metadata, and bulk operations + device pool audit (value-add). Built
on aa_client.py / schemas.py, following the same shape as UiPath
Connector's / MuleSoft Connector's handlers.py.
"""
from __future__ import annotations

import uuid

from imperal_sdk import ActionResult

import aa_client as ac
from app import ext, chat
from schemas import (
    NoParams,
    ConnectAutomationAnywhereParams, ProviderConnection, ProviderConnectionList,
    DisconnectAutomationAnywhereParams, DeleteResult,
    ListBotsParams, Bot, BotList,
    GetBotParams,
    ListDevicesParams, Device, DeviceList,
    ListActivitiesParams, Activity, ActivityList,
    GetActivityParams,
    DeployBotParams, StopActivityParams, ActivityActionResult,
    ListWorkQueuesParams, WorkQueue, WorkQueueList,
    ListQueueItemsParams, QueueItem, QueueItemList,
    CreateQueueItemParams, UpdateQueueItemStatusParams,
    ListCredentialsParams, Credential, CredentialList,
    BulkActivityResultItem, BulkActivityResult, BulkActivityIdsParams,
    AuditDevicePoolParams, DevicePoolAuditRow, DevicePoolAuditReport,
)

_SECRET_NAME = "aa_connections"


# ──────────────────────────────────────────────────────────────────────────
# Connection management
# ──────────────────────────────────────────────────────────────────────────


async def _load_connections(ctx) -> list[dict]:
    import json
    raw = await ctx.secrets.get(_SECRET_NAME)
    try:
        return json.loads(raw) if raw else []
    except Exception:
        return []


async def _save_connections(ctx, connections: list[dict]) -> None:
    import json
    await ctx.secrets.set(_SECRET_NAME, json.dumps(connections))


def _to_provider_connection(c: dict) -> ProviderConnection:
    detail = f"{c.get('control_room_url', '')} -- {c.get('username', '')}"
    return ProviderConnection(
        id=c.get("id", ""), title=c.get("label") or c.get("control_room_url", ""),
        connected=True, detail=detail,
        control_room_url=c.get("control_room_url", ""),
        username=c.get("username", ""),
        default_device_pool=c.get("default_device_pool", ""),
    )


async def _resolve_connection(ctx, connection_id: str) -> dict | None:
    connections = await _load_connections(ctx)
    if not connections:
        return None
    if not connection_id:
        return connections[0]
    return next((c for c in connections if c.get("id") == connection_id), None)


_TOKEN_CACHE = "automation_anywhere_token_cache"
_TOKEN_CACHE_TTL_SECONDS = 1500  # 25 min: Control Room's /v1/authentication response does not
# return an expiry, so there is no provider-stated TTL to trust. This conservative fixed window
# avoids re-authenticating on every single tool call (AUTH_AND_CREDENTIALS_STANDARD.md Part B3)
# while staying safely under Control Room's typical default token lifetime.


async def _cached_token(ctx, conn_id: str) -> str:
    import time as _time
    if not conn_id:
        return ""
    page = await ctx.store.query(_TOKEN_CACHE, where={"connection_id": conn_id}, limit=1)
    if not page.data:
        return ""
    doc = page.data[0].data
    if int(doc.get("expires_at", 0)) <= int(_time.time()):
        return ""
    return doc.get("token", "")


async def _store_token(ctx, conn_id: str, token: str) -> None:
    import time as _time
    if not conn_id:
        return
    page = await ctx.store.query(_TOKEN_CACHE, where={"connection_id": conn_id}, limit=1)
    doc = {
        "connection_id": conn_id,
        "token": token,
        "expires_at": int(_time.time()) + _TOKEN_CACHE_TTL_SECONDS,
    }
    if page.data:
        await ctx.store.update(_TOKEN_CACHE, page.data[0].id, doc)
    else:
        await ctx.store.create(_TOKEN_CACHE, doc)


async def _get_token_and_conn(ctx, connection_id: str):
    """Reuse a cached auth token when still fresh (see
    AUTH_AND_CREDENTIALS_STANDARD.md Part B3) instead of re-authenticating
    against Control Room on every single tool call."""
    conn = await _resolve_connection(ctx, connection_id)
    if not conn:
        return ActionResult.error(
            "No Automation Anywhere Control Room connected yet. Use connect_automation_anywhere first.",
            code="AA_NOT_CONNECTED",
        )
    conn_id = conn.get("id", "")
    cached = await _cached_token(ctx, conn_id) if conn_id else ""
    if cached:
        return conn, cached
    tok = await ac.get_auth_token(ctx, conn["control_room_url"], conn["username"], conn["api_key"])
    if not tok.get("ok"):
        return ActionResult.error(tok.get("error", "Could not authenticate with Control Room."), code=tok.get("error_code", "AA_AUTH_FAILED"))
    if conn_id:
        await _store_token(ctx, conn_id, tok["token"])
    return conn, tok["token"]


@chat.function(
    "connect_automation_anywhere",
    "Connect your Automation Anywhere Control Room by saving its base URL, your "
    "username, and your API key, after checking they actually work together. "
    "You'll need: your Control Room URL and an API key (Control Room > My Profile "
    "> API Key). Note: this manages Bots, Devices, Activities, Work Queues and "
    "Credential Vault metadata only -- Bot Creator (the visual designer) and IQ "
    "Bot document automation are out of scope here.",
    action_type="write",
    chain_callable=True,
    data_model=ProviderConnection,
    event="automation-anywhere-connector.connect_automation_anywhere",
    effects=["automation_anywhere.provider.connected"],
)
async def connect_automation_anywhere(ctx, params: ConnectAutomationAnywhereParams) -> ActionResult:
    """Connect a Control Room tenant via username + API key."""
    control_room_url = params.control_room_url.strip().rstrip("/")
    username = params.username.strip()
    api_key = params.api_key.strip()
    missing = [
        n for n, v in [
            ("control_room_url", control_room_url), ("username", username),
            ("api_key", api_key),
        ] if not v
    ]
    if missing:
        return ActionResult.error(
            f"Please provide: {', '.join(missing)}.",
            code="AA_MISSING_FIELD",
        )
    check = await ac.get_auth_token(ctx, control_room_url, username, api_key)
    if not check.get("ok"):
        return ActionResult.error(check.get("error", "Could not verify these credentials."), code=check.get("error_code", "AA_CONNECT_FAILED"))

    connections = await _load_connections(ctx)
    existing = next((c for c in connections if c.get("control_room_url") == control_room_url and c.get("username") == username), None)
    if existing:
        existing.update({
            "api_key": api_key,
            "default_device_pool": params.default_device_pool.strip() or existing.get("default_device_pool", ""),
            "label": params.label.strip() or existing.get("label", ""),
        })
        record = existing
    else:
        record = {
            "id": str(uuid.uuid4()),
            "control_room_url": control_room_url, "username": username, "api_key": api_key,
            "default_device_pool": params.default_device_pool.strip(),
            "label": params.label.strip(),
        }
        connections.append(record)
    await _save_connections(ctx, connections)
    return ActionResult.success(_to_provider_connection(record), message=f"Connected to Control Room at {control_room_url}.", summary="Automation anywhere connected.")


@chat.function(
    "list_connections",
    "List the connected Automation Anywhere Control Room tenants.",
    action_type="read",
    chain_callable=True,
    data_model=ProviderConnectionList,
    event="automation-anywhere-connector.list_connections",
)
async def list_connections(ctx, params: NoParams) -> ActionResult:
    """List connected Control Room tenants."""
    connections = await _load_connections(ctx)
    items = [_to_provider_connection(c) for c in connections]
    return ActionResult.success(ProviderConnectionList(title="Connected Control Rooms", items=items), summary="Connections listed.")


@chat.function(
    "disconnect_automation_anywhere",
    "Disconnect one Automation Anywhere Control Room tenant. Nothing in Control "
    "Room is changed; the saved username/API key are deleted here.",
    action_type="write",
    chain_callable=True,
    data_model=DeleteResult,
    event="automation-anywhere-connector.disconnect_automation_anywhere",
    effects=["automation_anywhere.provider.disconnected"],
)
async def disconnect_automation_anywhere(ctx, params: DisconnectAutomationAnywhereParams) -> ActionResult:
    """Disconnect one Control Room tenant."""
    connections = await _load_connections(ctx)
    remaining = [c for c in connections if c.get("id") != params.connection_id]
    if len(remaining) == len(connections):
        return ActionResult.error("Connection not found.", code="AA_CONNECTION_NOT_FOUND")
    await _save_connections(ctx, remaining)
    return ActionResult.success(DeleteResult(id=params.connection_id, title="Disconnected", ok=True), message="Disconnected from Control Room.", summary="Automation anywhere disconnected.")


# ──────────────────────────────────────────────────────────────────────────
# Bots
# ──────────────────────────────────────────────────────────────────────────


@chat.function(
    "list_bots",
    "List Bots (TaskBots) available in the connected Control Room, optionally "
    "filtered by a name substring.",
    action_type="read",
    chain_callable=True,
    data_model=BotList,
    event="automation-anywhere-connector.list_bots",
)
async def list_bots(ctx, params: ListBotsParams) -> ActionResult:
    """List Bots in Control Room."""
    resolved = await _get_token_and_conn(ctx, params.connection_id)
    if isinstance(resolved, ActionResult):
        return resolved
    conn, token = resolved
    try:
        raw = await ac.list_bots(ctx, token, conn["control_room_url"], search=params.search)
    except ac.ClientFail as e:
        return ActionResult.error(e.payload.get("error", "Failed to list bots."), code=e.payload.get("error_code", "AA_ERROR"))
    items = [
        Bot(id=str(b.get("id", "")), title=b.get("name", ""), path=b.get("path", "") or "",
            description=b.get("description", "") or "", type=b.get("type", "") or "")
        for b in raw
    ]
    return ActionResult.success(BotList(title="Bots", items=items), summary="Bots listed.")


@chat.function(
    "get_bot",
    "Read one Bot in full.",
    action_type="read",
    chain_callable=True,
    data_model=Bot,
    event="automation-anywhere-connector.get_bot",
)
async def get_bot(ctx, params: GetBotParams) -> ActionResult:
    """Read one Bot in full."""
    resolved = await _get_token_and_conn(ctx, params.connection_id)
    if isinstance(resolved, ActionResult):
        return resolved
    conn, token = resolved
    try:
        b = await ac.get_bot(ctx, token, conn["control_room_url"], params.bot_id)
    except ac.ClientFail as e:
        return ActionResult.error(e.payload.get("error", "Failed to read bot."), code=e.payload.get("error_code", "AA_ERROR"))
    return ActionResult.success(Bot(
        id=str(b.get("id", "")), title=b.get("name", ""), path=b.get("path", "") or "",
        description=b.get("description", "") or "", type=b.get("type", "") or "",
    ), summary="Bot retrieved.")


# ──────────────────────────────────────────────────────────────────────────
# Devices (Bot Runners)
# ──────────────────────────────────────────────────────────────────────────


@chat.function(
    "list_devices",
    "List registered Devices (Bot Runners) in the connected Control Room -- "
    "their name, host, and connection status.",
    action_type="read",
    chain_callable=True,
    data_model=DeviceList,
    event="automation-anywhere-connector.list_devices",
)
async def list_devices(ctx, params: ListDevicesParams) -> ActionResult:
    """List Devices (Bot Runners)."""
    resolved = await _get_token_and_conn(ctx, params.connection_id)
    if isinstance(resolved, ActionResult):
        return resolved
    conn, token = resolved
    try:
        raw = await ac.list_devices(ctx, token, conn["control_room_url"])
    except ac.ClientFail as e:
        return ActionResult.error(e.payload.get("error", "Failed to list devices."), code=e.payload.get("error_code", "AA_ERROR"))
    items = [
        Device(id=str(d.get("id", "")), title=d.get("hostName", "") or d.get("nickname", ""),
               status=d.get("status", "") or "", type=d.get("type", "") or "",
               user_name=d.get("botAgentVersion", "") or "")
        for d in raw
    ]
    return ActionResult.success(DeviceList(title="Devices", items=items), summary="Devices listed.")


# ──────────────────────────────────────────────────────────────────────────
# Activities (bot runs)
# ──────────────────────────────────────────────────────────────────────────


@chat.function(
    "list_activities",
    "List recent Activities (bot runs) in the connected Control Room, most "
    "recent first, optionally filtered by status.",
    action_type="read",
    chain_callable=True,
    data_model=ActivityList,
    event="automation-anywhere-connector.list_activities",
)
async def list_activities(ctx, params: ListActivitiesParams) -> ActionResult:
    """List recent Activities (bot runs)."""
    resolved = await _get_token_and_conn(ctx, params.connection_id)
    if isinstance(resolved, ActionResult):
        return resolved
    conn, token = resolved
    try:
        raw = await ac.list_activities(ctx, token, conn["control_room_url"], status=params.status)
    except ac.ClientFail as e:
        return ActionResult.error(e.payload.get("error", "Failed to list activities."), code=e.payload.get("error_code", "AA_ERROR"))
    items = [
        Activity(
            id=str(a.get("id", "")), title=a.get("name", "") or str(a.get("id", "")),
            status=a.get("status", ""), bot_name=a.get("botName", "") or "",
            device_name=a.get("deviceName", "") or "", user_name=a.get("userName", "") or "",
            start_datetime=a.get("startDateTime", "") or "", end_datetime=a.get("endDateTime", "") or "",
        )
        for a in raw
    ]
    return ActionResult.success(ActivityList(title="Activities", items=items), summary="Activities listed.")


@chat.function(
    "get_activity",
    "Read one Activity (bot run) in full -- status, timing, device/user, and any "
    "error info.",
    action_type="read",
    chain_callable=True,
    data_model=Activity,
    event="automation-anywhere-connector.get_activity",
)
async def get_activity(ctx, params: GetActivityParams) -> ActionResult:
    """Read one Activity in full."""
    resolved = await _get_token_and_conn(ctx, params.connection_id)
    if isinstance(resolved, ActionResult):
        return resolved
    conn, token = resolved
    try:
        a = await ac.get_activity(ctx, token, conn["control_room_url"], params.activity_id)
    except ac.ClientFail as e:
        return ActionResult.error(e.payload.get("error", "Failed to read activity."), code=e.payload.get("error_code", "AA_ERROR"))
    return ActionResult.success(Activity(
        id=str(a.get("id", "")), title=a.get("name", "") or str(a.get("id", "")),
        status=a.get("status", ""), bot_name=a.get("botName", "") or "",
        device_name=a.get("deviceName", "") or "", user_name=a.get("userName", "") or "",
        start_datetime=a.get("startDateTime", "") or "", end_datetime=a.get("endDateTime", "") or "",
        message=a.get("message", "") or "",
    ), summary="Activity retrieved.")


@chat.function(
    "deploy_bot",
    "Deploy (run) a Bot now, on explicit device ids or by runAsUserIds, with "
    "optional input parameters.",
    action_type="write",
    chain_callable=True,
    data_model=ActivityActionResult,
    event="automation-anywhere-connector.deploy_bot",
    effects=["automation_anywhere.bot.deployed"],
)
async def deploy_bot(ctx, params: DeployBotParams) -> ActionResult:
    """Deploy (run) a Bot now."""
    resolved = await _get_token_and_conn(ctx, params.connection_id)
    if isinstance(resolved, ActionResult):
        return resolved
    conn, token = resolved
    try:
        result = await ac.deploy_bot(
            ctx, token, conn["control_room_url"], bot_id=params.bot_id,
            device_ids=params.device_ids, run_as_user_ids=params.run_as_user_ids,
            input_parameters=params.input_parameters,
        )
    except ac.ClientFail as e:
        return ActionResult.error(e.payload.get("error", "Failed to deploy bot."), code=e.payload.get("error_code", "AA_ERROR"))
    deployment_id = str(result.get("deploymentId", ""))
    return ActionResult.success(
        ActivityActionResult(id=deployment_id, title="Bot deployed", ok=True, detail="deployed"),
        message=f"Deployed bot {params.bot_id} (deployment {deployment_id}).", summary="Deploy bot done."
    )


@chat.function(
    "stop_activity",
    "Stop or pause a currently running Activity.",
    action_type="write",
    chain_callable=True,
    data_model=ActivityActionResult,
    event="automation-anywhere-connector.stop_activity",
    effects=["automation_anywhere.activity.stopped"],
)
async def stop_activity(ctx, params: StopActivityParams) -> ActionResult:
    """Stop or pause a running Activity."""
    resolved = await _get_token_and_conn(ctx, params.connection_id)
    if isinstance(resolved, ActionResult):
        return resolved
    conn, token = resolved
    try:
        await ac.stop_activity(ctx, token, conn["control_room_url"], params.activity_id, action=params.action)
    except ac.ClientFail as e:
        return ActionResult.error(e.payload.get("error", "Failed to stop activity."), code=e.payload.get("error_code", "AA_ERROR"))
    return ActionResult.success(
        ActivityActionResult(id=params.activity_id, title=f"Activity {params.action} requested", ok=True, detail=params.action),
        message=f"Requested {params.action} for activity {params.activity_id}.", summary="Activity stop requested."
    )


# ──────────────────────────────────────────────────────────────────────────
# Work Queues + queue items
# ──────────────────────────────────────────────────────────────────────────


@chat.function(
    "list_work_queues",
    "List Work Queues configured in the connected Control Room -- the queue/"
    "queue-item pattern used for high-volume unattended work.",
    action_type="read",
    chain_callable=True,
    data_model=WorkQueueList,
    event="automation-anywhere-connector.list_work_queues",
)
async def list_work_queues(ctx, params: ListWorkQueuesParams) -> ActionResult:
    """List Work Queues."""
    resolved = await _get_token_and_conn(ctx, params.connection_id)
    if isinstance(resolved, ActionResult):
        return resolved
    conn, token = resolved
    try:
        raw = await ac.list_work_queues(ctx, token, conn["control_room_url"])
    except ac.ClientFail as e:
        return ActionResult.error(e.payload.get("error", "Failed to list work queues."), code=e.payload.get("error_code", "AA_ERROR"))
    items = [
        WorkQueue(id=str(q.get("id", "")), title=q.get("name", ""), description=q.get("description", "") or "")
        for q in raw
    ]
    return ActionResult.success(WorkQueueList(title="Work queues", items=items), summary="Work queues listed.")


@chat.function(
    "list_queue_items",
    "List items in a Work Queue, optionally filtered by status "
    "('QUEUED', 'IN_PROGRESS', 'COMPLETED', 'FAILED').",
    action_type="read",
    chain_callable=True,
    data_model=QueueItemList,
    event="automation-anywhere-connector.list_queue_items",
)
async def list_queue_items(ctx, params: ListQueueItemsParams) -> ActionResult:
    """List Work Queue items."""
    resolved = await _get_token_and_conn(ctx, params.connection_id)
    if isinstance(resolved, ActionResult):
        return resolved
    conn, token = resolved
    try:
        raw = await ac.list_queue_items(ctx, token, conn["control_room_url"], params.queue_id, status=params.status)
    except ac.ClientFail as e:
        return ActionResult.error(e.payload.get("error", "Failed to list queue items."), code=e.payload.get("error_code", "AA_ERROR"))
    items = [
        QueueItem(id=str(i.get("id", "")), title=str(i.get("id", "")), queue_id=params.queue_id,
                  status=i.get("status", ""), priority=i.get("priority", 0) or 0,
                  retry_count=i.get("retryCount", 0) or 0)
        for i in raw
    ]
    return ActionResult.success(QueueItemList(title=f"Queue items -- {params.queue_id}", items=items), summary="Queue items listed.")


@chat.function(
    "create_queue_item",
    "Add a new work item to a Work Queue -- the payload a bot will pick up "
    "and process.",
    action_type="write",
    chain_callable=True,
    data_model=QueueItem,
    event="automation-anywhere-connector.create_queue_item",
    effects=["automation_anywhere.queue_item.created"],
)
async def create_queue_item(ctx, params: CreateQueueItemParams) -> ActionResult:
    """Add a new item to a Work Queue."""
    resolved = await _get_token_and_conn(ctx, params.connection_id)
    if isinstance(resolved, ActionResult):
        return resolved
    conn, token = resolved
    try:
        result = await ac.create_queue_item(ctx, token, conn["control_room_url"], params.queue_id, json_input=params.json_input, priority=params.priority)
    except ac.ClientFail as e:
        return ActionResult.error(e.payload.get("error", "Failed to create queue item."), code=e.payload.get("error_code", "AA_ERROR"))
    item_id = str(result.get("id", ""))
    return ActionResult.success(
        QueueItem(id=item_id, title=item_id, queue_id=params.queue_id, status=result.get("status", "QUEUED"), priority=params.priority, retry_count=0),
        message=f"Added item to work queue {params.queue_id}.", summary="Queue item created."
    )


@chat.function(
    "update_queue_item_status",
    "Manually set a Work Queue item's outcome to 'COMPLETED' or 'FAILED'.",
    action_type="write",
    chain_callable=True,
    data_model=DeleteResult,
    event="automation-anywhere-connector.update_queue_item_status",
    effects=["automation_anywhere.queue_item.status_updated"],
)
async def update_queue_item_status(ctx, params: UpdateQueueItemStatusParams) -> ActionResult:
    """Set a queue item's status manually."""
    resolved = await _get_token_and_conn(ctx, params.connection_id)
    if isinstance(resolved, ActionResult):
        return resolved
    conn, token = resolved
    try:
        await ac.update_queue_item_status(ctx, token, conn["control_room_url"], params.item_id, status=params.status)
    except ac.ClientFail as e:
        return ActionResult.error(e.payload.get("error", "Failed to update queue item."), code=e.payload.get("error_code", "AA_ERROR"))
    return ActionResult.success(DeleteResult(id=params.item_id, title=f"Set to {params.status}", ok=True), message=f"Queue item {params.item_id} set to {params.status}.", summary="Queue item status updated.")


# ──────────────────────────────────────────────────────────────────────────
# Credential Vault (metadata only -- never secret values)
# ──────────────────────────────────────────────────────────────────────────


@chat.function(
    "list_credentials",
    "List Credential Vault entries in the connected Control Room -- name and "
    "owner metadata only, never the secret values themselves.",
    action_type="read",
    chain_callable=True,
    data_model=CredentialList,
    event="automation-anywhere-connector.list_credentials",
)
async def list_credentials(ctx, params: ListCredentialsParams) -> ActionResult:
    """List Credential Vault entries (metadata only)."""
    resolved = await _get_token_and_conn(ctx, params.connection_id)
    if isinstance(resolved, ActionResult):
        return resolved
    conn, token = resolved
    try:
        raw = await ac.list_credentials(ctx, token, conn["control_room_url"])
    except ac.ClientFail as e:
        return ActionResult.error(e.payload.get("error", "Failed to list credentials."), code=e.payload.get("error_code", "AA_ERROR"))
    items = [
        Credential(id=str(c.get("id", "")), title=c.get("name", ""), owner=c.get("owner", "") or "", description=c.get("description", "") or "")
        for c in raw
    ]
    return ActionResult.success(CredentialList(title="Credential Vault entries", items=items), summary="Credentials listed.")


# ──────────────────────────────────────────────────────────────────────────
# Bulk operations + value-add device pool audit
# ──────────────────────────────────────────────────────────────────────────


@chat.function(
    "bulk_stop_activities",
    "Stop several running Activities in one call, by explicit activity ids. "
    "Continues past per-item failures and reports each outcome.",
    action_type="write",
    chain_callable=True,
    data_model=BulkActivityResult,
    event="automation-anywhere-connector.bulk_stop_activities",
    effects=["automation_anywhere.activity.stopped"],
)
async def bulk_stop_activities(ctx, params: BulkActivityIdsParams) -> ActionResult:
    """Stop several running Activities at once."""
    resolved = await _get_token_and_conn(ctx, params.connection_id)
    if isinstance(resolved, ActionResult):
        return resolved
    conn, token = resolved
    results: list[BulkActivityResultItem] = []
    for activity_id in params.activity_ids:
        try:
            await ac.stop_activity(ctx, token, conn["control_room_url"], activity_id, action="stop")
            results.append(BulkActivityResultItem(id=activity_id, title=activity_id, ok=True, detail="stopped"))
        except ac.ClientFail as e:
            results.append(BulkActivityResultItem(id=activity_id, title=activity_id, ok=False, detail=e.payload.get("error", "failed")))
    ok_count = sum(1 for r in results if r.ok)
    return ActionResult.success(BulkActivityResult(title="Bulk stop activities", items=results), message=f"Stopped {ok_count}/{len(results)} activities.", summary="Bulk stop activities done.")


@chat.function(
    "audit_device_pool",
    "Build one aggregated health report across every Device in the connected "
    "Control Room: connection status, busy/idle state, and any device flagged "
    "offline or disconnected -- a value-add snapshot Control Room itself does "
    "not surface as a single report.",
    action_type="read",
    chain_callable=True,
    data_model=DevicePoolAuditReport,
    event="automation-anywhere-connector.audit_device_pool",
)
async def audit_device_pool(ctx, params: AuditDevicePoolParams) -> ActionResult:
    """Aggregate device pool health across the connected Control Room."""
    resolved = await _get_token_and_conn(ctx, params.connection_id)
    if isinstance(resolved, ActionResult):
        return resolved
    conn, token = resolved
    try:
        devices = await ac.list_devices(ctx, token, conn["control_room_url"])
    except ac.ClientFail as e:
        return ActionResult.error(e.payload.get("error", "Failed to audit device pool."), code=e.payload.get("error_code", "AA_ERROR"))
    rows: list[DevicePoolAuditRow] = []
    offline_count = 0
    busy_count = 0
    for d in devices:
        status = (d.get("status", "") or "").upper()
        is_offline = status not in ("CONNECTED", "ONLINE")
        if is_offline:
            offline_count += 1
        is_busy = status == "BUSY"
        if is_busy:
            busy_count += 1
        rows.append(DevicePoolAuditRow(
            id=str(d.get("id", "")), title=d.get("hostName", "") or d.get("nickname", ""),
            status=status, is_offline=is_offline, is_busy=is_busy,
        ))
    return ActionResult.success(
        DevicePoolAuditReport(title="Device pool audit", rows=rows, total_devices=len(rows), offline_count=offline_count, busy_count=busy_count),
        message=f"Audited {len(rows)} devices -- {offline_count} offline, {busy_count} busy.", summary="Device pool audit ready."
    )
