import os
import shutil
import uuid
from fastapi import UploadFile, HTTPException
from app.core.config import settings

class StorageService:
    def __init__(self):
        self.storage_type = settings.STORAGE_TYPE
        if self.storage_type == "local":
            os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

    def generate_safe_filename(self, original_filename: str) -> str:
        # Prevent path traversal and create unique name
        ext = original_filename.split(".")[-1] if "." in original_filename else ""
        safe_name = f"{uuid.uuid4().hex}.{ext}"
        return safe_name

    async def save_file(self, file: UploadFile) -> str:
        safe_filename = self.generate_safe_filename(file.filename)
        
        if self.storage_type == "local":
            file_path = os.path.join(settings.UPLOAD_DIR, safe_filename)
            with open(file_path, "wb") as buffer:
                shutil.copyfileobj(file.file, buffer)
            # Assuming backend is served at root, and uploads is mounted
            return f"/uploads/{safe_filename}"
        else:
            raise NotImplementedError(f"Storage type {self.storage_type} not implemented")

storage_service = StorageService()
