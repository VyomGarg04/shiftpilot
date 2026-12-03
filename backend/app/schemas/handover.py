from datetime import date, datetime, time
from typing import Any
import uuid

from pydantic import BaseModel, ConfigDict, Field


class MachineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    production_line_id: uuid.UUID
    asset_code: str
    name: str
    machine_type: str | None = None
    status: str


class ShiftRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    factory_id: uuid.UUID
    name: str
    shift_date: date
    start_time: time
    end_time: time


class HandoverCreateRequest(BaseModel):
    shift_id: uuid.UUID
    notes: str | None = Field(default=None, max_length=5000)


class TextNoteCreateRequest(BaseModel):
    title: str = Field(default="Operational Note", min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=20000)


class UploadedFileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    handover_id: uuid.UUID
    uploaded_by: uuid.UUID
    file_type: str
    original_filename: str
    mime_type: str
    file_size_bytes: int
    processing_status: str
    raw_extracted_text: str | None = None
    extraction_metadata: dict[str, Any] | None = None
    error_message: str | None = None
    created_at: datetime


class HandoverRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    shift_id: uuid.UUID
    outgoing_supervisor_id: uuid.UUID
    incoming_supervisor_id: uuid.UUID | None = None
    status: str
    notes: str | None = None
    submitted_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    shift: ShiftRead | None = None
    uploaded_files: list[UploadedFileRead] = []
