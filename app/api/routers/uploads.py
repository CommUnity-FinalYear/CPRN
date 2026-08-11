from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, status
from app.schemas.upload import UploadResponse
from app.services.storage_service import storage_service
from app.dependencies.auth import get_current_active_user
from app.models import User

router = APIRouter(prefix="/upload", tags=["Uploads"])

ALLOWED_IMAGE_TYPES = ["image/jpeg", "image/png", "image/gif"]
ALLOWED_DOC_TYPES = ["application/pdf", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "application/vnd.openxmlformats-officedocument.presentationml.presentation"]
MAX_FILE_SIZE = 10 * 1024 * 1024 # 10 MB

@router.post("", response_model=UploadResponse)
async def upload_file(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_active_user)
):
    # Validate MIME type (basic validation)
    if file.content_type not in ALLOWED_IMAGE_TYPES and file.content_type not in ALLOWED_DOC_TYPES:
        raise HTTPException(status_code=400, detail="Invalid file type. Only images (PNG, JPG, GIF) and documents (PDF, DOCX, PPTX) are allowed.")
        
    # Read file size
    file.file.seek(0, 2)
    file_size = file.file.tell()
    file.file.seek(0)
    
    if file_size > MAX_FILE_SIZE:
        raise HTTPException(status_code=400, detail="File size exceeds maximum limit of 10MB.")
        
    url = await storage_service.save_file(file)
    return {"url": url}
