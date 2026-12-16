import io
import os
import uuid
import zipfile
from dataclasses import dataclass

from fastapi import HTTPException, UploadFile

from app.core.config import settings

_CHUNK = 1024 * 1024


@dataclass(frozen=True)
class DetectedFile:
    extension: str
    mime: str
    is_image: bool


def _is_ooxml(data: bytes, required_member: str) -> bool:
    """A .docx / .pptx is a ZIP that contains a specific main part. Nothing is extracted."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            names = set(zf.namelist())
            if "[Content_Types].xml" not in names or required_member not in names:
                return False
            # cheap zip-bomb guard: declared uncompressed size must stay reasonable
            return sum(i.file_size for i in zf.infolist()) <= 200 * 1024 * 1024
    except (zipfile.BadZipFile, OSError):
        return False


def detect_file(data: bytes) -> DetectedFile | None:
    """Identify an allowed file type from its *content signature*. The client-supplied Content-Type header and
    file name are NOT trusted. Returns None for anything not on the allow-list (HTML, SVG, scripts, executables…).

    This is a format check only. It is not malware scanning: a well-formed PDF/Office file can still be harmful."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return DetectedFile("png", "image/png", True)
    if data.startswith(b"\xff\xd8\xff"):
        return DetectedFile("jpg", "image/jpeg", True)
    if data.startswith((b"GIF87a", b"GIF89a")):
        return DetectedFile("gif", "image/gif", True)
    if data.startswith(b"%PDF-"):
        return DetectedFile("pdf", "application/pdf", False)
    if data.startswith(b"PK\x03\x04"):
        if _is_ooxml(data, "word/document.xml"):
            return DetectedFile(
                "docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", False
            )
        if _is_ooxml(data, "ppt/presentation.xml"):
            return DetectedFile(
                "pptx", "application/vnd.openxmlformats-officedocument.presentationml.presentation", False
            )
    return None


async def read_limited(file: UploadFile, max_bytes: int) -> bytes:
    """Read the upload in chunks and stop as soon as it exceeds the limit (does not trust any size header)."""
    buf = bytearray()
    while True:
        chunk = await file.read(_CHUNK)
        if not chunk:
            break
        buf.extend(chunk)
        if len(buf) > max_bytes:
            raise HTTPException(status_code=413, detail=f"File size exceeds maximum limit of {max_bytes // (1024 * 1024)}MB.")
    return bytes(buf)


class StorageService:
    def __init__(self):
        self.storage_type = settings.STORAGE_TYPE
        if self.storage_type == "local":
            os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

    async def save_upload(self, file: UploadFile) -> str:
        data = await read_limited(file, settings.UPLOAD_MAX_BYTES)
        if not data:
            raise HTTPException(status_code=400, detail="Empty file.")
        detected = detect_file(data)
        if detected is None:
            raise HTTPException(
                status_code=400,
                detail="Invalid file type. Only images (PNG, JPG, GIF) and documents (PDF, DOCX, PPTX) are allowed.",
            )
        if self.storage_type != "local":
            raise NotImplementedError(f"Storage type {self.storage_type} not implemented")

        # server-generated name + extension derived from the detected type (never from the client's file name)
        safe_filename = f"{uuid.uuid4().hex}.{detected.extension}"
        os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
        with open(os.path.join(settings.UPLOAD_DIR, safe_filename), "wb") as buffer:
            buffer.write(data)
        return f"/uploads/{safe_filename}"


storage_service = StorageService()
