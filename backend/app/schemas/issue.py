from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import IssueCategory, IssueStatus


class IssueSourceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    issue_id: uuid.UUID
    uploaded_file_id: uuid.UUID | None = None
    source_type: str
    source_reference: str
    raw_excerpt: str | None = None
    created_at: datetime


class IssueCommentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    issue_id: uuid.UUID
    user_id: uuid.UUID
    comment: str
    created_at: datetime


class IssueStatusHistoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    issue_id: uuid.UUID
    old_status: str | None = None
    new_status: str
    changed_by: uuid.UUID
    reason: str | None = None
    changed_at: datetime


class IssueAssignmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    issue_id: uuid.UUID
    assigned_to_name: str
    assigned_by: uuid.UUID
    is_active: bool
    assigned_at: datetime


class IssueAcknowledgementRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    issue_id: uuid.UUID
    handover_id: uuid.UUID
    supervisor_id: uuid.UUID | None = None
    status: str
    comments: str | None = None
    acknowledged_at: datetime | None = None
    created_at: datetime


class ExtractedIssueRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    issue_code: str
    origin_handover_id: uuid.UUID
    current_handover_id: uuid.UUID
    origin_shift_id: uuid.UUID
    machine_id: uuid.UUID | None = None
    machine_asset_raw: str | None = None
    title: str
    description: str
    category: str
    priority: str
    status: str
    production_batch: str | None = None
    detection_timestamp: datetime | None = None
    confidence_score: float
    is_uncertain: bool
    uncertain_fields: list[str] | None = None
    is_carried_over: bool
    carried_over_count: int
    unresolved_hours: float = 0.0
    resolution_notes: str | None = None
    resolved_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    sources: list[IssueSourceRead] = []
    comments: list[IssueCommentRead] = []
    status_history: list[IssueStatusHistoryRead] = []
    assignments: list[IssueAssignmentRead] = []
    acknowledgements: list[IssueAcknowledgementRead] = []


class IssueCreateManualRequest(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    description: str = Field(min_length=3, max_length=5000)
    machine_asset_raw: str | None = Field(default=None, max_length=100)
    category: IssueCategory = IssueCategory.OTHER
    production_batch: str | None = Field(default=None, max_length=100)
    detection_timestamp: datetime | None = None


class IssueUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=255)
    description: str | None = Field(default=None, min_length=3, max_length=5000)
    machine_asset_raw: str | None = Field(default=None, max_length=100)
    category: IssueCategory | None = None
    production_batch: str | None = Field(default=None, max_length=100)
    detection_timestamp: datetime | None = None
    mark_verified: bool = False


class IssueAcknowledgeRequest(BaseModel):
    comments: str | None = Field(default=None, max_length=2000)


class IssueAssignRequest(BaseModel):
    assigned_to_name: str = Field(min_length=2, max_length=150)


class IssueCommentCreateRequest(BaseModel):
    comment: str = Field(min_length=1, max_length=3000)


class IssueStatusUpdateRequest(BaseModel):
    status: IssueStatus
    reason: str | None = Field(default=None, max_length=2000)
    resolution_notes: str | None = Field(default=None, max_length=4000)


class PendingAcknowledgementRead(BaseModel):
    id: uuid.UUID
    issue_id: uuid.UUID
    handover_id: uuid.UUID
    status: str
    issue_code: str
    title: str
    category: str
    priority: str
    machine_asset_raw: str | None = None
    created_at: datetime
