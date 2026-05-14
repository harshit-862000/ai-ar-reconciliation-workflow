from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class SubmitRequest(BaseModel):
    record: dict[str, Any]
    idempotency_key: str | None = None
    process_now: bool = True


class BatchSubmitRequest(BaseModel):
    records: list[dict[str, Any]] = Field(min_length=1)
    process_now: bool = True


class WorkflowResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    idempotency_key: str
    status: str
    current_stage: str
    completed_stages: list[str]
    retry_counts: dict[str, int]
    input_record: dict[str, Any]
    normalized_record: dict[str, Any] | None
    stage_results: dict[str, Any]
    decision: str | None
    error: str | None
    created_at: datetime
    updated_at: datetime


class SummaryResponse(BaseModel):
    total: int
    by_status: dict[str, int]
    by_decision: dict[str, int]

