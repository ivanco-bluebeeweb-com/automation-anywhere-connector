"""Automation Anywhere Control Room HTTP client -- username/API-key auth,
thin wrappers around the Control Room REST API (bots/devices/activities/
work queues/credential vault).

WHY USERNAME + API KEY, NOT DELEGATED USER OAUTH -- see app.py module
docstring for the full architectural reasoning. Auth token is requested
against the tenant's own Control Room
(`POST {control_room_url}/v3/authentication` with username + apiKey/
password) and returned as a short-lived bearer token that must be sent as
`X-Authorization` on every subsequent call
(docs.automationanywhere.com/bundle/enterprise-v2019/page/control-room-
authentication.html, confirmed 2026-08-20).

WHY BOTS/DEVICES/ACTIVITIES/WORK-QUEUES AS THE PRIMARY SURFACE.

Control Room exposes these as separate REST resource families under
`/v2/*` and `/v3/*` (Bots -- file/deploy management, Activities -- bot
run history and control, Devices -- Bot Runner inventory, Work Queues --
the queue/queue-item pattern used for high-volume unattended work).

WHY 401 vs 403 ARE HANDLED DIFFERENTLY, SAME PRINCIPLE AS UiPath/MuleSoft/
n8n/Make.com/Power Automate CONNECTOR's clients.

A 401 means the username/API key pair is not accepted at all (wrong
credentials, or the auth call itself failed). A 403 means the token was
issued fine, but the caller lacks the Control Room role/permission for
this specific operation (e.g. "Bots > Run" or a specific folder's ACL) --
a materially different, more specific and more fixable cause (the fix is
granting a role/permission in Control Room, not re-entering credentials)
that must not be reported as "wrong credentials".
"""
from __future__ import annotations

TOKEN_REJECTED = "AA_TOKEN_REJECTED"
PERMISSION_DENIED = "AA_PERMISSION_DENIED"
NOT_FOUND = "AA_NOT_FOUND"
RATE_LIMITED = "AA_RATE_LIMITED"
BACKEND_5XX = "AA_BACKEND_ERROR"
VALIDATION_FAILED = "AA_VALIDATION_FAILED"
RESPONSE_UNEXPECTED = "AA_UNEXPECTED_RESPONSE"


class ClientFail(Exception):
    def __init__(self, payload: dict):
        self.payload = payload
        super().__init__(payload.get("error", "Automation Anywhere API call failed."))


def fail(code: str, detail: str = "") -> dict:
    messages = {
        TOKEN_REJECTED: "Your Control Room credentials were rejected. Please reconnect with a valid username and API key.",
        PERMISSION_DENIED: "Your Control Room account does not have permission for this operation.",
        NOT_FOUND: "That item was not found in Control Room.",
        RATE_LIMITED: "Control Room rate-limited this request. Please try again shortly.",
        BACKEND_5XX: "Control Room returned a server error. Please try again shortly.",
        VALIDATION_FAILED: "Control Room rejected the request as invalid.",
    }
    msg = messages.get(code, "Automation Anywhere API call failed.")
    if detail:
        msg = f"{msg} ({detail})"
    return {"ok": False, "error": msg, "error_code": code}


def _base(control_room_url: str) -> str:
    return control_room_url.rstrip("/")


async def check_connection(ctx, control_room_url: str, username: str, api_key: str) -> dict:
    tok = await get_auth_token(ctx, control_room_url, username, api_key)
    if not tok.get("ok"):
        return tok
    return {"ok": True}


async def get_auth_token(ctx, control_room_url: str, username: str, api_key: str) -> dict:
    url = f"{_base(control_room_url)}/v1/authentication"
    resp = await ctx.http.post(url, json={"username": username, "apiKey": api_key}, timeout=20)
    if resp.status_code == 401 or resp.status_code == 403:
        return fail(TOKEN_REJECTED, f"authentication returned {resp.status_code}")
    if resp.status_code >= 500:
        return fail(BACKEND_5XX, "authentication endpoint")
    if resp.status_code not in (200, 201):
        return fail(RESPONSE_UNEXPECTED, f"authentication returned {resp.status_code}")
    body = resp.body if isinstance(resp.body, dict) else {}
    token = body.get("token")
    if not token:
        return fail(RESPONSE_UNEXPECTED, "authentication response had no token")
    return {"ok": True, "token": token}


def _headers(token: str) -> dict:
    return {
        "X-Authorization": token,
        "Accept": "application/json",
        "Content-Type": "application/json",
    }


def _check_status(resp, action: str) -> dict | list:
    if resp.status_code in (200, 201, 202, 204):
        if resp.status_code == 204:
            return {}
        return resp.body if isinstance(resp.body, (dict, list)) else {}
    if resp.status_code == 401:
        raise ClientFail(fail(TOKEN_REJECTED, action))
    if resp.status_code == 403:
        raise ClientFail(fail(PERMISSION_DENIED, action))
    if resp.status_code == 404:
        raise ClientFail(fail(NOT_FOUND, action))
    if resp.status_code == 429:
        raise ClientFail(fail(RATE_LIMITED, action))
    if resp.status_code >= 500:
        raise ClientFail(fail(BACKEND_5XX, action))
    if resp.status_code == 400:
        raise ClientFail(fail(VALIDATION_FAILED, action))
    raise ClientFail(fail(RESPONSE_UNEXPECTED, f"{action}: HTTP {resp.status_code}"))


async def list_bots(ctx, control_room_url: str, token: str, search: str | None = None) -> list[dict]:
    url = f"{_base(control_room_url)}/v2/repository/files/list"
    payload: dict = {"filter": {"operator": "substring", "field": "name", "value": search}} if search else {}
    resp = await ctx.http.post(url, json=payload, headers=_headers(token), timeout=20)
    body = _check_status(resp, "list_bots")
    return body.get("list", []) if isinstance(body, dict) else []


async def get_bot(ctx, control_room_url: str, token: str, bot_id: str) -> dict:
    url = f"{_base(control_room_url)}/v2/repository/files/{bot_id}"
    resp = await ctx.http.get(url, headers=_headers(token), timeout=20)
    return _check_status(resp, "get_bot")


async def list_devices(ctx, control_room_url: str, token: str) -> list[dict]:
    url = f"{_base(control_room_url)}/v2/devices/list"
    resp = await ctx.http.post(url, json={}, headers=_headers(token), timeout=20)
    body = _check_status(resp, "list_devices")
    return body.get("list", []) if isinstance(body, dict) else []


async def list_activities(ctx, control_room_url: str, token: str, status: str | None = None) -> list[dict]:
    url = f"{_base(control_room_url)}/v3/activity/list"
    payload: dict = {"filter": {"operator": "eq", "field": "status", "value": status}} if status else {}
    resp = await ctx.http.post(url, json=payload, headers=_headers(token), timeout=20)
    body = _check_status(resp, "list_activities")
    return body.get("list", []) if isinstance(body, dict) else []


async def get_activity(ctx, control_room_url: str, token: str, activity_id: str) -> dict:
    url = f"{_base(control_room_url)}/v3/activity/{activity_id}"
    resp = await ctx.http.get(url, headers=_headers(token), timeout=20)
    return _check_status(resp, "get_activity")


async def deploy_bot(ctx, control_room_url: str, token: str, bot_id: str, device_ids: list[str] | None, run_as_user_ids: list[str] | None) -> dict:
    url = f"{_base(control_room_url)}/v3/automations/deploy"
    payload: dict = {"fileId": bot_id}
    if device_ids:
        payload["botRunnerRequest"] = {"resourceIds": device_ids}
    if run_as_user_ids:
        payload["botRunnerRequest"] = payload.get("botRunnerRequest", {})
        payload["botRunnerRequest"]["runAsUserIds"] = run_as_user_ids
    resp = await ctx.http.post(url, json=payload, headers=_headers(token), timeout=30)
    return _check_status(resp, "deploy_bot")


async def stop_activity(ctx, control_room_url: str, token: str, activity_id: str) -> dict:
    url = f"{_base(control_room_url)}/v3/activity/{activity_id}/stop"
    resp = await ctx.http.post(url, json={}, headers=_headers(token), timeout=20)
    return _check_status(resp, "stop_activity")


async def bulk_stop_activities(ctx, control_room_url: str, token: str, activity_ids: list[str]) -> dict:
    results = []
    for aid in activity_ids:
        try:
            await stop_activity(ctx, control_room_url, token, aid)
            results.append({"id": aid, "ok": True, "detail": "stopped"})
        except ClientFail as e:
            results.append({"id": aid, "ok": False, "detail": e.payload.get("error", "failed")})
    return {"items": results}


async def list_queues(ctx, control_room_url: str, token: str) -> list[dict]:
    url = f"{_base(control_room_url)}/v3/wlm/queues/list"
    resp = await ctx.http.post(url, json={}, headers=_headers(token), timeout=20)
    body = _check_status(resp, "list_queues")
    return body.get("list", []) if isinstance(body, dict) else []


async def list_queue_items(ctx, control_room_url: str, token: str, queue_id: str, status: str | None = None) -> list[dict]:
    url = f"{_base(control_room_url)}/v3/wlm/queues/{queue_id}/workitems/list"
    payload: dict = {"filter": {"operator": "eq", "field": "status", "value": status}} if status else {}
    resp = await ctx.http.post(url, json=payload, headers=_headers(token), timeout=20)
    body = _check_status(resp, "list_queue_items")
    return body.get("list", []) if isinstance(body, dict) else []


async def add_queue_item(ctx, control_room_url: str, token: str, queue_id: str, json_input: dict) -> dict:
    url = f"{_base(control_room_url)}/v3/wlm/queues/{queue_id}/workitems"
    resp = await ctx.http.post(url, json={"jsonInput": json_input}, headers=_headers(token), timeout=20)
    return _check_status(resp, "add_queue_item")


async def set_queue_item_status(ctx, control_room_url: str, token: str, queue_id: str, item_id: str, status: str) -> dict:
    url = f"{_base(control_room_url)}/v3/wlm/queues/{queue_id}/workitems/{item_id}/status"
    resp = await ctx.http.put(url, json={"status": status}, headers=_headers(token), timeout=20)
    return _check_status(resp, "set_queue_item_status")


async def list_credentials(ctx, control_room_url: str, token: str) -> list[dict]:
    url = f"{_base(control_room_url)}/v2/credentialvault/credentials/list"
    resp = await ctx.http.post(url, json={}, headers=_headers(token), timeout=20)
    body = _check_status(resp, "list_credentials")
    return body.get("list", []) if isinstance(body, dict) else []
