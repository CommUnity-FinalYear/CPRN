from fastapi import APIRouter, Depends, UploadFile, File
from app.schemas.upload import UploadResponse
from app.services.storage_service import storage_service
from app.dependencies.auth import get_verified_user
from app.core.rate_limit import rate_limit
from app.models import User

router = APIRouter(prefix="/upload", tags=["Uploads"])


@router.post("", response_model=UploadResponse, dependencies=[Depends(rate_limit("upload", 40, 3600))])
async def upload_file(
    file: UploadFile = File(...),
    current_user: User = Depends(get_verified_user),
):
    """Upload an image (PNG/JPG/GIF) or document (PDF/DOCX/PPTX), max UPLOAD_MAX_BYTES.

    The type is determined from the file's content signature, not from the Content-Type header or file name,
    and the stored extension comes from that detection. No malware scanning is performed."""
    url = await storage_service.save_upload(file)
    return {"url": url}
