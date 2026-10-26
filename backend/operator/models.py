"""Pydantic schemas and data models for JARVIS Desktop Operator."""

import uuid
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field


class OperatorAction(StrEnum):
    WHATSAPP_SEND = "whatsapp_send"
    CREATE_FILE = "create_file"
    NOTEPAD_WRITE_SAVE = "notepad_write_save"
    NOTEPAD_WRITE = "notepad_write"
    OPEN_APP = "open_app"
    WINDOW_CONTROL = "window_control"
    REMINDER_FOLLOW_UP_DELETE = "reminder_follow_up_delete"
    FIND_OPEN_FILE = "find_and_open_file"
    SCREENSHOT_TO_FOLDER = "screenshot_to_folder"
    OPEN_BROWSER_URL = "open_browser_url"
    WEB_SEARCH = "web_search"
    JARVIS_BROWSER_YOUTUBE = "jarvis_browser_youtube"
    SYSTEM_VOLUME = "system_volume"
    GENERAL_COMMAND = "general_command"


class ExtractedSlots(BaseModel):
    """Structured slots extracted from English/Hinglish user commands."""

    action: OperatorAction
    app: str | None = None
    contact: str | None = None
    phone: str | None = None
    message: str | None = None
    file_name: str | None = None
    folder: str | None = None
    content: str | None = None
    time_expr: str | None = None
    window_action: (
        Literal["focus", "minimize", "maximize", "snap_left", "snap_right", "close"] | None
    ) = None
    url: str | None = None
    raw_prompt: str = ""
    missing_slots: list[str] = Field(default_factory=list)
    clarification_question: str | None = None
    confidence: float = 1.0


class TrustGrant(BaseModel):
    """Scoped time-limited trust grant for Turbo+ mode."""

    id: str
    scope_type: Literal["folder", "app"]
    scope_target: str
    max_tier: Literal["T1", "T2"] = "T2"
    granted_at: str
    expires_at: str
    is_revoked: bool = False
    revoked_at: str | None = None
    created_by: str = "user"


class TrustGrantCreate(BaseModel):
    scope_type: Literal["folder", "app"]
    scope_target: str
    duration_hours: float = Field(default=2.0, ge=0.1, le=8.0)
    max_tier: Literal["T1", "T2"] = "T2"


class OperatorContact(BaseModel):
    """Allowlisted contact for WhatsApp and external communications."""

    id: str
    name: str
    aliases: list[str] = Field(default_factory=list)
    phone_e164: str
    notes: str = ""
    created_at: str
    updated_at: str


class OperatorContactCreate(BaseModel):
    name: str
    aliases: list[str] = Field(default_factory=list)
    phone_e164: str
    notes: str = ""


class OperatorArtifact(BaseModel):
    """File or resource created by JARVIS, tracked in SQLite."""

    id: str
    path: str
    canonical_path: str
    sha256_hash: str
    size_bytes: int
    workflow_id: str | None = None
    recipe_name: str | None = None
    status: Literal["active", "pending_delete", "deleted", "restored"] = "active"
    snapshot_path: str | None = None
    created_at: str
    updated_at: str
    meta: dict[str, Any] = Field(default_factory=dict)


class RecipeStep(BaseModel):
    step_id: str
    tool_name: str
    description: str
    risk_tier: Literal["T0", "T1", "T2", "T3", "T4"]
    args_template: dict[str, Any]
    verification_check: str
    on_failure: Literal["abort", "ask_user", "continue"] = "abort"


class WorkflowRecipe(BaseModel):
    recipe_name: str
    description: str
    required_slots: list[str] = Field(default_factory=list)
    steps: list[RecipeStep] = Field(default_factory=list)


class WorkflowRunState(BaseModel):
    id: str
    recipe_name: str
    status: Literal[
        "running",
        "waiting_approval",
        "approved",
        "waiting_user",
        "completed",
        "failed",
        "cancelled",
    ]
    slots: dict[str, Any] = Field(default_factory=dict)
    current_step_idx: int = 0
    step_results: list[dict[str, Any]] = Field(default_factory=list)
    linked_job_id: str | None = None
    linked_artifact_id: str | None = None
    error_message: str | None = None
    created_at: str
    updated_at: str


class WhatsAppRateLimitInfo(BaseModel):
    hourly_count: int
    hourly_limit: int = 10
    daily_count: int
    daily_limit: int = 40
    can_send: bool = True
    cooldown_seconds_remaining: int = 0


class OperatorCommandRequest(BaseModel):
    prompt: str = Field(..., min_length=1)
    task_id: str = Field(default_factory=lambda: str(uuid.uuid4()), min_length=1, max_length=160)


class OperatorFollowUpDoneRequest(BaseModel):
    run_id: str = Field(..., min_length=1)
