"""Authenticated review-only form API. No external form write or submission route."""

import json
import uuid
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.core.config import get_settings
from backend.forms.review import form_reviews
from backend.operator.execution import execute_once
from backend.security.permissions import AutonomyLevel
from backend.tools.executor import tool_executor

router = APIRouter(prefix="/forms")


class InspectRequest(BaseModel):
    mode: Literal["browser", "pasted"]
    markup: str = Field(default="", max_length=32_000)
    form_index: int = Field(default=0, ge=0, le=9)


async def run_form_tool(name: str, arguments: dict[str, Any], approval_id: str | None = None) -> dict[str, Any]:
    try:
        result = await tool_executor.execute_tool(name, arguments, approval_id=approval_id,
            autonomy_level=AutonomyLevel(get_settings().security.autonomy_level), caller="form_review")
        return result.model_dump(mode="json")
    except (ValueError, LookupError) as exc:
        # Service errors use fixed messages; validation input is stripped by prepare().
        return {"success": False, "error": str(exc)}
    except OSError:
        return {"success": False, "error": "Review source unavailable; inspect it again"}


@router.post("/inspect")
async def inspect_form(request: InspectRequest) -> dict[str, Any]:
    return await run_form_tool("inspect_form_fields", request.model_dump())


class SourcesRequest(BaseModel):
    query: str = Field(min_length=1, max_length=200)


@router.post("/sources")
async def form_sources(request: SourcesRequest) -> dict[str, Any]:
    return await run_form_tool("find_form_sources", request.model_dump())


class SaveReviewRequest(BaseModel):
    inspection_id: str = Field(min_length=1, max_length=64)
    mappings: list[dict[str, Any]] = Field(min_length=1, max_length=20)
    task_id: str = Field(default_factory=lambda: uuid.uuid4().hex, min_length=1, max_length=64)
    approval_id: str | None = Field(default=None, max_length=64)


@router.post("/reviews")
async def save_review(request: SaveReviewRequest) -> dict[str, Any]:
    arguments = {"inspection_id": request.inspection_id, "mappings": request.mappings}
    payload = json.dumps(arguments, sort_keys=True)
    if len(payload) > 24_000:
        raise HTTPException(400, "Review payload exceeds the size limit")

    async def execute() -> dict[str, Any]:
        return await run_form_tool("save_form_review", arguments, request.approval_id)

    return await execute_once("form-review:" + request.task_id + ":" + (request.approval_id or "preview"), payload, execute)


@router.get("/reviews")
async def list_reviews() -> list[dict[str, Any]]:
    return await form_reviews.list_reviews()


@router.post("/reviews/{review_id}/revise")
async def revise_review(review_id: str) -> dict[str, Any]:
    return await run_form_tool("revise_form_review", {"review_id": review_id})


@router.get("/reviews/{review_id}")
async def get_review(review_id: str, verify: bool = False) -> dict[str, Any]:
    try:
        return await form_reviews.get(review_id, verify)
    except LookupError as exc:
        raise HTTPException(404, "Saved review unavailable") from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
