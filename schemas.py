"""Pydantic params models + SDL entity contracts for Automation Anywhere
Connector.

All params models are module-scope (V17 federal invariant, same rule as
UiPath Connector / MuleSoft Connector / Power Automate Connector's
schemas.py).
"""
from __future__ import annotations

from pydantic import BaseModel, Field
from imperal_sdk import sdl


class NoParams(BaseModel):
    """Explicit empty params model -- V17 disallows untyped handlers."""
    pass


# ──────────────────────────────────────────────────────────────────────────
# Connection
# ──────────────────────────────────────────────────────────────────────────


class ConnectAutomationAnywhereParams(BaseModel):
    control_room_url: str = Field(
        "",
        description="Your Control Room base URL, e.g. https://yourtenant.my.automationanywhere.digital",
    )
    username: str = Field("", description="Your Automation Anywhere Control Room username.")
    api_key: str = Field(
        "",
        description="Your Control Room API key (My Profile > API Key) or password.",
    )
    default_device_pool: str = Field(
        "",
        description="Optional default Device/Bot Runner pool label to scope activities to.",
    )
    label: str = Field("", description="Optional friendly name for this Control Room connection.")


class ProviderConnection(sdl.Entity):
    id: str = ""
    title: str = ""
    connected: bool = False
    detail: str = ""
    control_room_url: str = ""
    username: str = ""
    default_device_pool: str = ""


class ProviderConnectionList(sdl.Entity):
    id: str = "provider_connection_list"
    title: str = ""
    items: list[ProviderConnection] = Field(default_factory=list)


class DisconnectAutomationAnywhereParams(BaseModel):
    connection_id: str = Field(..., description="Connection id to disconnect, from list_connections.")


class DeleteResult(sdl.Entity):
    id: str = ""
    title: str = ""
    ok: bool = True


# ──────────────────────────────────────────────────────────────────────────
# Bots (TaskBots)
# ──────────────────────────────────────────────────────────────────────────


class ListBotsParams(BaseModel):
    connection_id: str = Field("", description="Which connected tenant to use. Omit if only one is connected.")
    search: str | None = Field(None, description="Optional bot name substring filter.")


class Bot(sdl.Entity):
    id: str = ""
    title: str = ""
    file_id: str = ""
    path: str = ""
    description: str = ""
    type: str = ""


class BotList(sdl.Entity):
    id: str = "bot_list"
    title: str = ""
    items: list[Bot] = Field(default_factory=list)


class GetBotParams(BaseModel):
    connection_id: str = Field("", description="Which connected tenant to use. Omit if only one is connected.")
    bot_id: str = Field(..., description="Bot (file) id, from list_bots.")


# ──────────────────────────────────────────────────────────────────────────
# Devices (Bot Runners)
# ──────────────────────────────────────────────────────────────────────────


class ListDevicesParams(BaseModel):
    connection_id: str = Field("", description="Which connected tenant to use. Omit if only one is connected.")


class Device(sdl.Entity):
    id: str = ""
    title: str = ""
    host_name: str = ""
    status: str | None = None
    type: str = ""
    user_name: str = ""


class DeviceList(sdl.Entity):
    id: str = "device_list"
    title: str = ""
    items: list[Device] = Field(default_factory=list)


# ──────────────────────────────────────────────────────────────────────────
# Activities (bot runs)
# ──────────────────────────────────────────────────────────────────────────


class ListActivitiesParams(BaseModel):
    connection_id: str = Field("", description="Which connected tenant to use. Omit if only one is connected.")
    status: str | None = Field(None, description="Optional activity status filter, e.g. 'RUNNING', 'COMPLETED', 'FAILED'.")


class Activity(sdl.Entity):
    id: str = ""
    title: str = ""
    status: str | None = None
    bot_name: str = ""
    device_name: str = ""
    user_name: str = ""
    start_datetime: str = ""
    end_datetime: str = ""
    message: str = ""


class ActivityList(sdl.Entity):
    id: str = "activity_list"
    title: str = ""
    items: list[Activity] = Field(default_factory=list)


class GetActivityParams(BaseModel):
    connection_id: str = Field("", description="Which connected tenant to use. Omit if only one is connected.")
    activity_id: str = Field(..., description="Activity (deployment) id, from list_activities.")


class DeployBotParams(BaseModel):
    connection_id: str = Field("", description="Which connected tenant to use. Omit if only one is connected.")
    bot_id: str = Field(..., description="Bot (file) id to run, from list_bots.")
    device_ids: list[str] | None = Field(None, description="Explicit device ids to run on. Omit to use the connection's default device pool.")
    run_as_user_ids: list[str] | None = Field(None, description="Explicit run-as user ids, if running by user rather than device.")
    input_parameters: dict | None = Field(None, description="Input parameters to pass to the bot, as key/value pairs.")


class StopActivityParams(BaseModel):
    connection_id: str = Field("", description="Which connected tenant to use. Omit if only one is connected.")
    activity_id: str = Field(..., description="Activity (deployment) id to stop, from list_activities.")
    action: str = Field("stop", description="'stop' for immediate termination, or 'pause' to pause it.")


class ActivityActionResult(sdl.Entity):
    id: str = ""
    title: str = ""
    ok: bool = True
    detail: str = ""


# ──────────────────────────────────────────────────────────────────────────
# Work queues
# ──────────────────────────────────────────────────────────────────────────


class ListWorkQueuesParams(BaseModel):
    connection_id: str = Field("", description="Which connected tenant to use. Omit if only one is connected.")


class WorkQueue(sdl.Entity):
    id: str = ""
    title: str = ""
    description: str = ""
    item_count: int = 0


class WorkQueueList(sdl.Entity):
    id: str = "work_queue_list"
    title: str = ""
    items: list[WorkQueue] = Field(default_factory=list)


class ListQueueItemsParams(BaseModel):
    connection_id: str = Field("", description="Which connected tenant to use. Omit if only one is connected.")
    queue_id: str = Field(..., description="Work queue id, from list_work_queues.")
    status: str | None = Field(None, description="Optional item status filter, e.g. 'QUEUED', 'IN_PROGRESS', 'COMPLETED'.")


class QueueItem(sdl.Entity):
    id: str = ""
    title: str = ""
    queue_id: str = ""
    status: str = ""
    priority: int | None = None
    retry_count: int = 0


class QueueItemList(sdl.Entity):
    id: str = "queue_item_list"
    title: str = ""
    items: list[QueueItem] = Field(default_factory=list)


class CreateQueueItemParams(BaseModel):
    connection_id: str = Field("", description="Which connected tenant to use. Omit if only one is connected.")
    queue_id: str = Field(..., description="Work queue id to add the item to, from list_work_queues.")
    json_input: dict = Field(..., description="The item's payload, as key/value pairs a bot will process.")
    priority: int = Field(0, description="Item priority, higher runs first.")


class UpdateQueueItemStatusParams(BaseModel):
    connection_id: str = Field("", description="Which connected tenant to use. Omit if only one is connected.")
    item_id: str = Field(..., description="Queue item id, from list_queue_items.")
    status: str = Field(..., description="New status: 'COMPLETED' or 'FAILED'.")


# ──────────────────────────────────────────────────────────────────────────
# Credential Vault (metadata only -- never secret values)
# ──────────────────────────────────────────────────────────────────────────


class ListCredentialsParams(BaseModel):
    connection_id: str = Field("", description="Which connected tenant to use. Omit if only one is connected.")


class Credential(sdl.Entity):
    id: str = ""
    title: str = ""
    description: str = ""
    owner: str = ""


class CredentialList(sdl.Entity):
    id: str = "credential_list"
    title: str = ""
    items: list[Credential] = Field(default_factory=list)


# ──────────────────────────────────────────────────────────────────────────
# Bulk operations + audit (Ярус 3 value-add)
# ──────────────────────────────────────────────────────────────────────────


class BulkActivityResultItem(sdl.Entity):
    id: str = ""
    title: str = ""
    ok: bool = True
    detail: str = ""


class BulkActivityResult(sdl.Entity):
    id: str = "bulk_activity_result"
    title: str = ""
    items: list[BulkActivityResultItem] = Field(default_factory=list)


class BulkActivityIdsParams(BaseModel):
    connection_id: str = Field("", description="Which connected tenant to use. Omit if only one is connected.")
    activity_ids: list[str] = Field(..., description="Explicit activity ids to act on.")


class AuditDevicePoolParams(BaseModel):
    connection_id: str = Field("", description="Which connected tenant to use. Omit if only one is connected.")


class DevicePoolAuditRow(sdl.Entity):
    id: str = ""
    title: str = ""
    status: str = ""
    is_offline: bool = False
    is_busy: bool = False


class DevicePoolAuditReport(sdl.Entity):
    id: str = "device_pool_audit_report"
    title: str = ""
    rows: list[DevicePoolAuditRow] = Field(default_factory=list)
    total_devices: int = 0
    offline_count: int = 0
    busy_count: int = 0
