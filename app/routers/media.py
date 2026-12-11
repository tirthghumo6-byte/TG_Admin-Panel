from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_admin
from app.models.admin import AdminUser, MediaAsset
from app.services.media_storage import store_media_file

router = APIRouter(prefix="/media", tags=["Media"])


@router.post("/upload")
async def upload_media(
    file: UploadFile = File(...),
    folder: str = Form("trips"),
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    """Upload cover, gallery image, or video asset and return storage metadata."""
    file_name, provider, storage_path, size_bytes, public_url = await store_media_file(file, folder=folder)

    asset = MediaAsset(
        file_name=file_name,
        original_name=file.filename or file_name,
        mime_type=file.content_type or "application/octet-stream",
        size_bytes=size_bytes,
        storage_provider=provider,
        storage_path=storage_path,
        url=public_url,
        folder=folder,
        uploaded_by_id=current_admin.id,
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)

    return {
        "id": asset.id,
        "url": asset.url,
        "fileName": asset.original_name,
        "storedFileName": asset.file_name,
        "sizeBytes": asset.size_bytes,
        "mimeType": asset.mime_type,
        "storageProvider": asset.storage_provider,
    }
