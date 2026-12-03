from datetime import datetime
from typing import Any
import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import IssueCategory, IssuePriority


class DuplicateIssueBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    issue_code: str
    title: str
    description: str
    machine_asset_raw: str | None = None
    category: str
    priority: str
    status: str


class DuplicateSuggestionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    primary_issue_id: uuid.UUID
    duplicate_issue_id: uuid.UUID
    similarity_score: float
    match_reasons: dict[str, Any]
    status: str
    reviewed_by: uuid.UUID | None = None
    reviewed_at: datetime | None = None
    created_at: datetime
    primary_issue: DuplicateIssueBrief | None = None
    duplicate_issue: DuplicateIssueBrief | None = None


class PriorityRulesUpdateRequest(BaseModel):
    rules: dict[IssueCategory, IssuePriority]


class DuplicateConfigUpdateRequest(BaseModel):
    time_window_hours: int = Field(ge=1, le=168)
    min_similarity_threshold: float = Field(ge=0.1, le=0.99)
    use_ai_semantic_similarity: bool = True
