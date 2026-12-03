from pathlib import Path
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.client import AIConfigurationError, AIInferenceError, list_nexus_models
from app.ai.transcription import transcribe_audio_file
from app.ai.vision import extract_image_observations
from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.auth import User
from app.models.enums import FileType, HandoverStatus, ProcessingStatus, RoleName
from app.models.handover import Handover, UploadedFile
from app.schemas.handover import TextNoteCreateRequest, UploadedFileRead
from app.services.audit import record_audit_log
from app.services.csv_parser import parse_equipment_csv
from app.services.storage import validate_and_save_upload

router = APIRouter(tags=["Uploads & Multimodal Processing"])


def _get_editable_handover(db: Session, handover_id: uuid.UUID) -> Handover:
    handover = db.scalar(select(Handover).where(Handover.id == handover_id))
    if handover is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Handover not found.")
    if handover.status in {HandoverStatus.SUBMITTED.value, HandoverStatus.ACKNOWLEDGED.value}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot upload or process inputs on an already submitted handover.",
        )
    return handover


@router.post(
    "/handovers/{handover_id}/uploads",
    response_model=UploadedFileRead,
    status_code=status.HTTP_201_CREATED,
)
async def upload_multimodal_file(
    handover_id: uuid.UUID,
    file_type: FileType = Form(...),
    file: UploadFile = File(...),
    current_user: User = Depends(
        require_roles(RoleName.OUTGOING_SUPERVISOR, RoleName.ADMIN)
    ),
    db: Session = Depends(get_db),
) -> UploadedFileRead:
    """Upload an audio recording, logbook/machine image, or equipment alert CSV."""
    _get_editable_handover(db, handover_id)

    safe_name, mime_type, size_bytes, storage_path = await validate_and_save_upload(
        file,
        handover_id=handover_id,
        file_type=file_type,
    )

    record = UploadedFile(
        handover_id=handover_id,
        uploaded_by=current_user.id,
        file_type=file_type.value,
        original_filename=safe_name,
        mime_type=mime_type,
        file_size_bytes=size_bytes,
        storage_path=storage_path,
        processing_status=ProcessingStatus.PENDING.value,
    )
    db.add(record)
    db.flush()

    record_audit_log(
        db,
        entity_type="uploaded_file",
        entity_id=record.id,
        action="file_uploaded",
        user_id=current_user.id,
        details={
            "handover_id": str(handover_id),
            "file_type": file_type.value,
            "filename": safe_name,
            "size_bytes": size_bytes,
        },
    )
    db.commit()
    db.refresh(record)
    return UploadedFileRead.model_validate(record)


@router.post(
    "/handovers/{handover_id}/notes",
    response_model=UploadedFileRead,
    status_code=status.HTTP_201_CREATED,
)
def add_operational_note(
    handover_id: uuid.UUID,
    payload: TextNoteCreateRequest,
    current_user: User = Depends(
        require_roles(RoleName.OUTGOING_SUPERVISOR, RoleName.ADMIN)
    ),
    db: Session = Depends(get_db),
) -> UploadedFileRead:
    """Add a manually entered operational text note to a handover."""
    _get_editable_handover(db, handover_id)

    content_bytes = payload.content.encode("utf-8")
    record = UploadedFile(
        handover_id=handover_id,
        uploaded_by=current_user.id,
        file_type=FileType.TEXT_NOTE.value,
        original_filename=f"{payload.title.strip()}.txt",
        mime_type="text/plain",
        file_size_bytes=len(content_bytes),
        storage_path="inline://text_note",
        processing_status=ProcessingStatus.COMPLETED.value,
        raw_extracted_text=payload.content.strip(),
        extraction_metadata={"title": payload.title.strip(), "source": "manual_note"},
    )
    db.add(record)
    db.flush()

    record_audit_log(
        db,
        entity_type="uploaded_file",
        entity_id=record.id,
        action="text_note_added",
        user_id=current_user.id,
        details={"handover_id": str(handover_id), "title": payload.title.strip()},
    )
    db.commit()
    db.refresh(record)
    return UploadedFileRead.model_validate(record)


@router.post(
    "/handovers/{handover_id}/uploads/{file_id}/process",
    response_model=UploadedFileRead,
)
def process_uploaded_file(
    handover_id: uuid.UUID,
    file_id: uuid.UUID,
    current_user: User = Depends(
        require_roles(RoleName.OUTGOING_SUPERVISOR, RoleName.ADMIN)
    ),
    db: Session = Depends(get_db),
) -> UploadedFileRead:
    """Process an uploaded file (CSV deterministic parser or Nexus AI audio/vision)."""
    _get_editable_handover(db, handover_id)

    record = db.scalar(
        select(UploadedFile).where(
            UploadedFile.id == file_id,
            UploadedFile.handover_id == handover_id,
        )
    )
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Uploaded file not found for this handover.",
        )

    record.processing_status = ProcessingStatus.PROCESSING.value
    record.error_message = None
    db.flush()

    try:
        if record.file_type == FileType.TEXT_NOTE.value:
            record.processing_status = ProcessingStatus.COMPLETED.value
        elif record.file_type == FileType.CSV.value:
            raw_bytes = Path(record.storage_path).read_bytes()
            parsed = parse_equipment_csv(raw_bytes)
            record.raw_extracted_text = parsed["raw_text"]
            record.extraction_metadata = {
                "headers": parsed["headers"],
                "rows": parsed["rows"],
                "malformed_rows": parsed["malformed_rows"],
            }
            record.processing_status = ProcessingStatus.COMPLETED.value
        elif record.file_type == FileType.AUDIO.value:
            result = transcribe_audio_file(record.storage_path)
            record.raw_extracted_text = result["text"]
            record.extraction_metadata = {
                "model": result["model"],
                "source_reference": result["source_reference"],
            }
            record.processing_status = ProcessingStatus.COMPLETED.value
        elif record.file_type in {FileType.LOGBOOK_IMAGE.value, FileType.MACHINE_SCREEN.value}:
            result = extract_image_observations(
                record.storage_path,
                record.mime_type,
                image_kind=record.file_type,
            )
            record.raw_extracted_text = result["extracted_text"]
            record.extraction_metadata = {
                "model": result["model"],
                "machine_ids": result["machine_ids"],
                "alarm_codes": result["alarm_codes"],
                "uncertain_segments": result["uncertain_segments"],
                "confidence": result["confidence"],
            }
            record.processing_status = ProcessingStatus.COMPLETED.value
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported file_type '{record.file_type}'.",
            )
    except (AIConfigurationError, AIInferenceError) as exc:
        record.processing_status = ProcessingStatus.FAILED.value
        record.error_message = str(exc)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except HTTPException:
        raise
    except Exception as exc:
        record.processing_status = ProcessingStatus.FAILED.value
        record.error_message = str(exc)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Processing failed: {exc}",
        ) from exc

    record_audit_log(
        db,
        entity_type="uploaded_file",
        entity_id=record.id,
        action="file_processed",
        user_id=current_user.id,
        details={
            "handover_id": str(handover_id),
            "file_type": record.file_type,
            "processing_status": record.processing_status,
        },
    )
    db.commit()
    db.refresh(record)
    return UploadedFileRead.model_validate(record)


@router.get("/ai/models", tags=["AI Configuration"])
def get_available_nexus_models(
    _: User = Depends(get_current_user),
) -> dict[str, object]:
    """Verify available models on the configured Nexus AI Platform endpoint."""
    try:
        models = list_nexus_models()
        return {"provider": "nexus_ai", "models": models}
    except (AIConfigurationError, AIInferenceError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
