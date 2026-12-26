from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

Role = Literal["admin", "reviewer", "operator"]
Decision = Literal["pass", "review", "reject"]


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    id: uuid.UUID
    username: str
    role: Role
    is_active: bool

    model_config = {"from_attributes": True}


class ThresholdProfileOut(BaseModel):
    id: uuid.UUID
    name: str
    version: int
    is_active: bool
    thresholds: dict[str, Any]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ThresholdProfileUpdate(BaseModel):
    thresholds: dict[str, Any]
    name: str | None = Field(default=None, max_length=128)


class QualityResultOut(BaseModel):
    metric: str
    score: float
    threshold: dict[str, Any]
    outcome: Decision
    reason: str
    details: dict[str, Any]

    model_config = {"from_attributes": True}


class ReviewOut(BaseModel):
    id: uuid.UUID
    reviewer_id: uuid.UUID
    previous_decision: str | None
    new_decision: Decision
    comment: str
    created_at: datetime

    model_config = {"from_attributes": True}


class PageSummaryOut(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    batch_id: uuid.UUID
    page_number: int
    width: int
    height: int
    machine_decision: str | None
    final_decision: str | None
    status: str
    original_filename: str | None = None

    model_config = {"from_attributes": True}


class PageDetailOut(PageSummaryOut):
    dhash: str | None
    ahash: str | None
    quality_results: list[QualityResultOut]
    reviews: list[ReviewOut]


class ReviewRequest(BaseModel):
    decision: Decision
    comment: str = Field(min_length=3, max_length=2000)

    @field_validator("comment")
    @classmethod
    def strip_comment(cls, value: str) -> str:
        stripped = value.strip()
        if len(stripped) < 3:
            raise ValueError("comment must be at least 3 characters")
        return stripped


class DocumentOut(BaseModel):
    id: uuid.UUID
    original_filename: str
    content_type: str
    byte_size: int
    page_count: int
    sha256: str

    model_config = {"from_attributes": True}


class JobOut(BaseModel):
    id: uuid.UUID
    status: str
    attempts: int
    max_attempts: int
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None

    model_config = {"from_attributes": True}


class BatchOut(BaseModel):
    id: uuid.UUID
    name: str
    status: str
    page_count: int
    processed_count: int
    error_message: str | None
    created_at: datetime
    completed_at: datetime | None
    created_by_id: uuid.UUID
    threshold_profile_id: uuid.UUID

    model_config = {"from_attributes": True}


class BatchDetailOut(BatchOut):
    documents: list[DocumentOut]
    pages: list[PageSummaryOut]
    jobs: list[JobOut]
    threshold_snapshot: dict[str, Any]


class BatchEventOut(BaseModel):
    batch_id: uuid.UUID
    status: str
    page_count: int
    processed_count: int
    job_status: str | None
    pages: list[PageSummaryOut]


class AuditEventOut(BaseModel):
    id: uuid.UUID
    actor_id: uuid.UUID | None
    actor_username: str | None = None
    action: str
    resource_type: str
    resource_id: str | None
    details: dict[str, Any]
    ip_address: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class HealthOut(BaseModel):
    status: str
    database: str
    version: str
