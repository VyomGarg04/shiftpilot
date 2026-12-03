from pathlib import Path
import re
import uuid

from fastapi import HTTPException, UploadFile, status

from app.core.config import get_settings
from app.models.enums import FileType

ALLOWED_EXTENSIONS: dict[FileType, set[str]] = {
    FileType.AUDIO: {".mp3", ".wav", ".m4a"},
    FileType.LOGBOOK_IMAGE: {".png", ".jpg", ".jpeg"},
    FileType.MACHINE_SCREEN: {".png", ".jpg", ".jpeg"},
    FileType.CSV: {".csv"},
}

ALLOWED_MIME_PREFIXES: dict[FileType, set[str]] = {
    FileType.AUDIO: {"audio/mpeg", "audio/mp3", "audio/wav", "audio/x-wav", "audio/mp4", "audio/m4a", "audio/x-m4a", "application/octet-stream"},
    FileType.LOGBOOK_IMAGE: {"image/png", "image/jpeg", "image/jpg"},
    FileType.MACHINE_SCREEN: {"image/png", "image/jpeg", "image/jpg"},
    FileType.CSV: {"text/csv", "application/csv", "text/plain", "application/vnd.ms-excel"},
}


def sanitize_filename(filename: str) -> str:
    """Strip path components and unsafe characters from an uploaded filename."""
    base = Path(filename).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return cleaned or "upload.bin"


def validate_magic_bytes(file_type: FileType, ext: str, data: bytes) -> None:
    """Perform lightweight magic-byte verification to block disguised executables/payloads."""
    if len(data) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    if file_type in {FileType.LOGBOOK_IMAGE, FileType.MACHINE_SCREEN}:
        is_png = data.startswith(b"\x89PNG\r\n\x1a\n")
        is_jpeg = data.startswith(b"\xff\xd8\xff")
        if ext == ".png" and not is_png:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File extension is .png but content is not a valid PNG image.",
            )
        if ext in {".jpg", ".jpeg"} and not is_jpeg:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File extension is JPEG but content is not a valid JPEG image.",
            )
    elif file_type == FileType.AUDIO:
        if ext == ".wav" and not (data.startswith(b"RIFF") and b"WAVE" in data[:16]):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File extension is .wav but content is not a valid WAV audio file.",
            )
        if ext == ".mp3" and not (data.startswith(b"ID3") or data[:2] in {b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"}):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File extension is .mp3 but content does not match MP3 header.",
            )
        if ext == ".m4a" and b"ftyp" not in data[:16]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File extension is .m4a but content does not match M4A container header.",
            )
    elif file_type == FileType.CSV:
        if b"\x00" in data[:1024]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="CSV file appears to contain binary data.",
            )


async def validate_and_save_upload(
    upload: UploadFile,
    *,
    handover_id: uuid.UUID,
    file_type: FileType,
    upload_dir_override: str | None = None,
) -> tuple[str, str, int, str]:
    """Validate extension, MIME type, magic bytes, and size, then store safely on disk.

    Returns (sanitized_filename, mime_type, size_bytes, storage_path).
    """
    if file_type == FileType.TEXT_NOTE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Use the /notes endpoint for typed operational notes.",
        )

    settings = get_settings()
    safe_name = sanitize_filename(upload.filename or "file")
    ext = Path(safe_name).suffix.lower()

    allowed_exts = ALLOWED_EXTENSIONS.get(file_type, set())
    if ext not in allowed_exts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file extension '{ext}' for {file_type.value}. Allowed: {sorted(allowed_exts)}",
        )

    mime_type = (upload.content_type or "application/octet-stream").lower().split(";")[0].strip()
    allowed_mimes = ALLOWED_MIME_PREFIXES.get(file_type, set())
    if mime_type not in allowed_mimes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported MIME type '{mime_type}' for {file_type.value}.",
        )

    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    data = await upload.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
        )

    validate_magic_bytes(file_type, ext, data)

    base_dir = Path(upload_dir_override or settings.UPLOAD_DIR).resolve()
    target_dir = (base_dir / str(handover_id)).resolve()
    if not str(target_dir).startswith(str(base_dir)):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid storage path.",
        )
    target_dir.mkdir(parents=True, exist_ok=True)

    stored_name = f"{uuid.uuid4().hex}_{safe_name}"
    target_path = target_dir / stored_name
    target_path.write_bytes(data)

    return safe_name, mime_type, len(data), str(target_path)
