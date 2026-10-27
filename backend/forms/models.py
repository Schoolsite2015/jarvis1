"""Strict local-review payloads; no browser write, upload, or submit operation."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Mapping(BaseModel):
    model_config = ConfigDict(extra="forbid")
    field_id: str = Field(min_length=1, max_length=12)
    kind: Literal["memory", "document", "manual"]
    quote: str = Field(min_length=1, max_length=250)
    source_id: str = Field(default="", max_length=64)
    source_hash: str = Field(default="", max_length=64)


class ReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    inspection_id: str = Field(min_length=1, max_length=64)
    mappings: list[Mapping] = Field(min_length=1, max_length=20)
