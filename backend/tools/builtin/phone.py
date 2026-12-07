"""Finite phone actions use the same confirmation/taint executor as desktop tools."""

from typing import Any

from backend.phone_control import PhoneAction, phone_control
from backend.security.permissions import PermissionTier
from backend.tools.base import BaseTool


class PhoneActionTool(BaseTool):
    name = "phone_app_action"
    description = "Discover or launch phone apps, return Home, or navigate Back only within this device's exact approved scope and timed session. No calls, messages or settings changes."
    tier = PermissionTier.T1
    parameters_schema = PhoneAction.model_json_schema()
    redacted_parameters = frozenset({"query"})

    async def execute(self, **kwargs: Any) -> dict[str, Any]:
        return await phone_control.queue(PhoneAction.model_validate(kwargs))

    async def dry_run(self, **kwargs: Any) -> dict[str, Any]:
        return {"device": "android", "action": kwargs.get("action"), "app_query": kwargs.get("query"),
                "device_id": kwargs.get("device_id"), "task_id": kwargs.get("task_id"),
                "description": "Only this phone action in the current timed session; no messages/calls."}
