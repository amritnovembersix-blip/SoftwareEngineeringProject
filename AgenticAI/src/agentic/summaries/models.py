"""Saved rows of the V12 summary tables."""
from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class AssignmentSummaryRow(BaseModel):
    id: UUID | None = None
    submission_id: UUID
    student_id: str
    classroom_id: str
    assignment_id: str
    audience: Literal["teacher", "student"]
    body: str
    citations: list[str] = Field(default_factory=list)
    injection_suspected: bool = False
    injection_segment: int | None = None
    released_at: datetime | None = None
    based_on_id: UUID | None = None
    prompt_version: str
    model: str | None = None
    created_at: datetime | None = None


class OverviewRow(BaseModel):
    id: UUID | None = None
    student_id: str
    classroom_id: str
    body: str
    citations: list[str] = Field(default_factory=list)
    source: Literal["auto", "teacher_reviewed", "not_reviewed"]
    mode: Literal["rewrite", "update"]
    based_on_id: UUID | None = None
    report_id: UUID | None = None
    created_at: datetime | None = None


class CommentRow(BaseModel):
    id: UUID | None = None
    target_type: Literal["assignment_summary", "student_overview"]
    target_id: UUID
    author_role: Literal["teacher", "student"]
    author_id: str
    body: str
    for_student: bool = False
    via: Literal["ui", "analyst"] = "ui"
    created_at: datetime | None = None
