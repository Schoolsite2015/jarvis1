"""Opt-in phone app control: device-bound grants, short sessions, one-use leases.

No shell, coordinates, messaging, calls, settings changes, or automatic replay.
Phone observations are device attestations, never fabricated desktop observations.
"""

import asyncio
import hashlib
import json
import sqlite3
import threading
import time
import uuid
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.companion import companion_service
from backend.core.config import get_settings
from backend.storage.database import DatabaseManager

PhoneActionName = Literal["launch_app", "list_apps", "navigate_home", "navigate_back"]
BASE_ACTIONS: tuple[PhoneActionName, ...] = ("list_apps", "launch_app", "navigate_home")
ALL_ACTIONS: tuple[PhoneActionName, ...] = (*BASE_ACTIONS, "navigate_back")


def normalized_actions(actions: list[PhoneActionName] | None) -> list[PhoneActionName]:
    requested = list(BASE_ACTIONS) if actions is None else actions
    if not requested or any(action not in ALL_ACTIONS for action in requested):
        raise ValueError("Only the reviewed finite phone actions are supported")
    return [action for action in ALL_ACTIONS if action in requested]


class PhoneAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    device_id: str = Field(min_length=1, max_length=64)
    session_id: str = Field(min_length=1, max_length=64)
    grant_revision: str = Field(min_length=1, max_length=64)
    task_id: str = Field(min_length=1, max_length=160)
    action: PhoneActionName
    query: str = Field(default="", max_length=100)


class PhoneControl:
    def __init__(self, database: DatabaseManager | None = None) -> None:
        self.db = database or DatabaseManager(get_settings().paths.data_dir / "phone_control.sqlite3", auto_migrate=False)
        self.sessions: dict[str, dict[str, Any]] = {}
        self.lock = threading.RLock()

    def initialize(self) -> None:
        with self.lock:
            con = self.db.get_connection()
            try:
                legacy = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='grants'").fetchone()
                scoped = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='grant_actions'").fetchone()
                if legacy and not scoped:
                    backup = self.db.db_path.parent / "backups" / f"phone_control_before_scopes_{uuid.uuid4().hex}.sqlite3"
                    with backup.open("xb"):
                        pass
                    with sqlite3.connect(backup) as target:
                        con.backup(target)
                con.execute("CREATE TABLE IF NOT EXISTS grants (device_id TEXT PRIMARY KEY, revision TEXT NOT NULL, enabled INTEGER NOT NULL)")
                con.execute("CREATE TABLE IF NOT EXISTS grant_actions (device_id TEXT PRIMARY KEY, actions TEXT NOT NULL)")
                con.execute("""CREATE TABLE IF NOT EXISTS tasks (
                    id TEXT PRIMARY KEY, device_id TEXT NOT NULL, session_id TEXT NOT NULL,
                    digest TEXT NOT NULL, action TEXT NOT NULL, query TEXT NOT NULL,
                    status TEXT NOT NULL, created REAL NOT NULL, deadline REAL NOT NULL,
                    lease TEXT, result TEXT)""")
                con.commit()
            finally:
                con.close()

    def grant(self, device_id: str) -> dict[str, Any]:
        self.initialize()
        con = self.db.get_connection()
        try:
            row = con.execute("SELECT * FROM grants WHERE device_id=?", (device_id,)).fetchone()
            result = dict(row) if row else {"device_id": device_id, "revision": "none", "enabled": False}
            scope = con.execute("SELECT actions FROM grant_actions WHERE device_id=?", (device_id,)).fetchone()
            # Existing grants retain their original three actions; unknown stored
            # scopes fail closed rather than silently acquiring new capabilities.
            actions: list[PhoneActionName] = list(BASE_ACTIONS)
            if scope:
                try:
                    saved = json.loads(scope["actions"])
                    if not isinstance(saved, list):
                        raise ValueError("Invalid phone grant scope")
                    actions = normalized_actions(saved)
                except (ValueError, TypeError):
                    actions = []
            result["actions"] = actions
            result["enabled"] = bool(result["enabled"]) and bool(actions)
            return result
        finally:
            con.close()

    async def set_grant(self, device_id: str, enabled: bool, expected: str,
                        actions: list[PhoneActionName] | None = None) -> None:
        scope = normalized_actions(actions)
        self.initialize()
        await self.db.create_backup()
        await asyncio.to_thread(self._set_grant, device_id, enabled, expected, scope)
        await self.cancel(device_id)

    def _set_grant(self, device_id: str, enabled: bool, expected: str, actions: list[PhoneActionName]) -> None:
        with self.lock:
            con = self.db.get_connection()
            try:
                con.execute("BEGIN IMMEDIATE")
                row = con.execute("SELECT revision FROM grants WHERE device_id=?", (device_id,)).fetchone()
                if (row["revision"] if row else "none") != expected:
                    raise PermissionError("Phone grant changed; review it again")
                con.execute("INSERT OR REPLACE INTO grants(device_id,revision,enabled) VALUES(?,?,?)",
                            (device_id, uuid.uuid4().hex, int(enabled)))
                con.execute("INSERT OR REPLACE INTO grant_actions(device_id,actions) VALUES(?,?)",
                            (device_id, json.dumps(actions)))
                con.commit()
            finally:
                con.close()

    async def cancel(self, device_id: str | None = None) -> None:
        self.initialize()
        if device_id:
            self.sessions.pop(device_id, None)
        else:
            self.sessions.clear()
        suffix, args = (" AND device_id=?", (device_id,)) if device_id else ("", ())
        await self.db.execute_query("UPDATE tasks SET status=CASE WHEN status='leased' THEN 'uncertain' ELSE 'cancelled' END WHERE status IN ('queued','leased')" + suffix, args)

    async def status(self) -> list[dict[str, Any]]:
        result = []
        for device in await companion_service.devices():
            if device["revoked_at"]:
                continue
            grant = self.grant(device["id"])
            session = self.sessions.get(device["id"])
            active = bool(session and session["expires"] > time.monotonic() and session["seen"] > time.monotonic()-8)
            tasks = await self.db.fetch_all("SELECT id,status,action,query,result FROM tasks WHERE device_id=? ORDER BY created DESC LIMIT 3", (device["id"],))
            result.append({"device_id": device["id"], "name": device["name"], "enabled": bool(grant["enabled"]),
                           "revision": grant["revision"], "active": active,
                           "actions": grant["actions"],
                           "supported_actions": session.get("supported_actions", list(BASE_ACTIONS)) if active and session else [],
                           "session_id": session["id"] if active and session else None, "tasks": tasks})
        return result

    async def arguments(self, device_id: str, action: PhoneActionName, query: str, task_id: str) -> dict[str, Any]:
        device = next((d for d in await self.status() if d["device_id"] == device_id), None)
        if not device or not device["enabled"]:
            raise PermissionError("Review and approve this phone's app-control grant on the desktop first")
        if not device["active"]:
            raise PermissionError("Start a visible control session in JARVIS Mobile first")
        if action not in device["actions"]:
            raise PermissionError("This action is outside the phone grant. Review its exact scope on the desktop first")
        if action not in device["supported_actions"]:
            raise PermissionError("The current phone app/session does not support this action. Update it and start a fresh session")
        return PhoneAction(device_id=device_id, session_id=device["session_id"], grant_revision=device["revision"],
                           task_id=task_id, action=action, query=query).model_dump()

    async def queue(self, request: PhoneAction) -> dict[str, Any]:
        # Also enforced inside the tool: direct/model calls cannot skip consent.
        current = await self.arguments(request.device_id, request.action, request.query, request.task_id)
        if current != request.model_dump():
            raise PermissionError("Phone session or grant changed; no action queued")
        if get_settings().security.kill_switch_active:
            raise PermissionError("Emergency stop is active")
        return await asyncio.to_thread(self._queue, request)

    def _queue(self, request: PhoneAction) -> dict[str, Any]:
        payload = request.model_dump_json()
        digest = hashlib.sha256(payload.encode()).hexdigest()
        with self.lock:
            con = self.db.get_connection()
            try:
                con.execute("BEGIN IMMEDIATE")
                grant = con.execute("SELECT revision,enabled FROM grants WHERE device_id=?", (request.device_id,)).fetchone()
                session = self.sessions.get(request.device_id)
                if not grant or not grant["enabled"] or grant["revision"] != request.grant_revision or not session or session["id"] != request.session_id or session["expires"] <= time.monotonic() or session["seen"] <= time.monotonic()-8 or get_settings().security.kill_switch_active:
                    raise PermissionError("Phone session/grant was stopped before queuing")
                old = con.execute("SELECT * FROM tasks WHERE id=?", (request.task_id,)).fetchone()
                if old:
                    if old["digest"] != digest:
                        raise ValueError("Task ID reused with different phone content/session")
                    return {"status": old["status"], "task_id": request.task_id, "device": "android", "duplicate": True}
                self._expire(con)
                if con.execute("SELECT 1 FROM tasks WHERE device_id=? AND status IN ('queued','leased')", (request.device_id,)).fetchone():
                    raise ValueError("Another phone task is pending; wait or Stop before issuing another")
                now = time.time()
                con.execute("INSERT INTO tasks(id,device_id,session_id,digest,action,query,status,created,deadline) VALUES(?,?,?,?,?,?,'queued',?,?)",
                            (request.task_id, request.device_id, request.session_id, digest, request.action, request.query, now, now+20))
                con.commit()
                return {"status": "queued", "device": "android", "task_id": request.task_id,
                        "message": "Queued for the phone; awaiting device verification."}
            finally:
                con.close()

    @staticmethod
    def _expire(con: Any) -> None:
        con.execute("UPDATE tasks SET status=CASE WHEN status='leased' THEN 'uncertain' ELSE 'expired' END WHERE deadline<? AND status IN ('queued','leased')", (time.time(),))

    async def poll(self, device_id: str, session_id: str, start: bool, ready: bool,
                   receipt: dict[str, Any] | None,
                   supported_actions: list[PhoneActionName] | None = None) -> dict[str, Any]:
        self.initialize()
        grant = self.grant(device_id)
        if get_settings().security.kill_switch_active:
            await self.cancel(device_id)
            return {"active": False, "message": "Desktop emergency Stop is active. Review it on the desktop first"}
        if not grant["enabled"]:
            await self.cancel(device_id)
            return {"active": False, "message": "Desktop app-control approval is missing for this pairing. Review this phone on the desktop"}
        if not ready:
            if self.sessions.get(device_id, {}).get("id") == session_id:
                await self.cancel(device_id)
            return {"active": False, "message": "Phone session stopped"}
        now = time.monotonic()
        supported = normalized_actions(supported_actions)
        session = self.sessions.get(device_id)
        if start:
            if session and session["id"] == session_id:
                # A repeated start does not extend a timed session.
                pass
            else:
                if device_id not in self.sessions and len(self.sessions) >= 16:
                    return {"active": False, "message": "Too many active phone sessions"}
                await self.cancel(device_id)
                session = {"id": session_id, "expires": now+900, "seen": now, "revision": grant["revision"],
                           "supported_actions": supported}
                self.sessions[device_id] = session
        if not session or session["id"] != session_id or session["expires"] <= now or session["revision"] != grant["revision"]:
            return {"active": False, "message": "Tap Start on the phone to create a fresh session"}
        if session.get("supported_actions", list(BASE_ACTIONS)) != supported:
            await self.cancel(device_id)
            return {"active": False, "message": "Phone capabilities changed. Tap Start to review a fresh session"}
        session["seen"] = now
        result = await asyncio.to_thread(self._poll, device_id, session_id, receipt)
        return {"active": not result.pop("halted", False), "remaining_ms": int((session["expires"]-now)*1000), **result}

    def _poll(self, device_id: str, session_id: str, receipt: dict[str, Any] | None) -> dict[str, Any]:
        with self.lock:
            con = self.db.get_connection()
            try:
                con.execute("BEGIN IMMEDIATE")
                grant = con.execute("SELECT revision,enabled FROM grants WHERE device_id=?", (device_id,)).fetchone()
                session = self.sessions.get(device_id)
                if not grant or not grant["enabled"] or not session or session["id"] != session_id or session["revision"] != grant["revision"] or session["expires"] <= time.monotonic() or get_settings().security.kill_switch_active:
                    return {"halted": True}
                completed = None
                if receipt:
                    row = con.execute("SELECT * FROM tasks WHERE id=? AND device_id=? AND session_id=? AND lease=?",
                                      (receipt["task_id"], device_id, session_id, receipt["lease"])).fetchone()
                    if not row:
                        raise PermissionError("Receipt is not for this device/session/lease")
                    if row["status"] == "leased":
                        status = receipt["status"]
                        if status == "completed" and not receipt["verified"]:
                            status = "uncertain"
                        con.execute("UPDATE tasks SET status=?,result=? WHERE id=?", (status, json.dumps(receipt), row["id"]))
                        completed = {"device": "android", "task_id": row["id"], "status": status,
                                     "message": receipt["detail"], "verification_source": "phone_accessibility"}
                self._expire(con)
                # A lease is delivered once, including when its HTTP reply is lost.
                row = con.execute("SELECT * FROM tasks WHERE device_id=? AND session_id=? AND status='queued' ORDER BY created LIMIT 1", (device_id, session_id)).fetchone()
                task = None
                if row:
                    lease = uuid.uuid4().hex
                    con.execute("UPDATE tasks SET status='leased',lease=?,deadline=? WHERE id=?", (lease, time.time()+12, row["id"]))
                    task = {"task_id": row["id"], "lease": lease, "action": row["action"], "query": row["query"]}
                con.commit()
                return {"task": task, "completed": completed}
            finally:
                con.close()


phone_control = PhoneControl()


async def route_phone_prompt(prompt: str, action: str, task_id: str) -> dict[str, Any]:
    import re

    from backend.api.phone_control import CommandRequest, execute_phone_action

    if action == "phone_system_control":
        return {"device": "android", "task_id": task_id, "status": "unsupported",
                "message": "Phone power, lock and system-setting controls are unavailable in this build. No phone or PC action was executed."}
    supported: dict[str, PhoneActionName] = {name: name for name in ALL_ACTIONS}
    if action not in supported:
        return {"device": "android", "task_id": task_id, "status": "unsupported",
                "message": "This phone action is not implemented yet. Supported with the matching grant/app: discover apps, open an app, Home and Back."}
    devices = [d for d in await phone_control.status() if d["enabled"]]
    if len(devices) != 1:
        return {"device": "android", "task_id": task_id, "status": "permission_required",
                "message": "Review the phone app-control grant in Settings → Android companion first. No PC action was executed."}
    query = ""
    if action == "launch_app":
        query = re.sub(r"^(?:please\s+)?(?:open|launch|start)\s+", "", prompt, flags=re.I)
        query = re.sub(r"\s+(?:kholo|khol do|खोलो|खोल दो)$", "", query, flags=re.I).strip(" .!?")
    return await execute_phone_action(CommandRequest(device_id=devices[0]["device_id"], action=supported[action],
                                                       query=query, task_id=task_id))
