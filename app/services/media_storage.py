import os
import secrets
from pathlib import Path
from typing import Tuple
import httpx
from fastapi import HTTPException, UploadFile, status

from app.core.config import get_settings

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
ALLOWED_VIDEO_TYPES = {"video/mp4", "video/webm", "video/quicktime"}
MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_VIDEO_BYTES = 50 * 1024 * 1024  # 50 MB


async def store_media_file(file: UploadFile, folder: str = "trips") -> Tuple[str, str, str, int, str]:
    """Validate and persist uploaded media to local disk or Supabase Storage.

    Returns: (file_name, storage_provider, storage_path, size_bytes, public_url)
    """
    settings = get_settings()
    content_type = (file.content_type or "application/octet-stream").lower()

    if content_type not in ALLOWED_IMAGE_TYPES and content_type not in ALLOWED_VIDEO_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported media MIME type: {content_type}",
        )

    raw_bytes = await file.read()
    size_bytes = len(raw_bytes)
    max_limit = MAX_VIDEO_BYTES if content_type in ALLOWED_VIDEO_TYPES else MAX_IMAGE_BYTES
    if size_bytes == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty")
    if size_bytes > max_limit:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File size exceeds limit ({max_limit // (1024 * 1024)} MB)",
        )

    safe_folder = "".join(c for c in folder if c.isalnum() or c in ("-", "_")) or "trips"
    ext = Path(file.filename or "asset.bin").suffix.lower() or ".bin"
    generated_name = f"{secrets.token_hex(12)}{ext}"

    if (
        settings.MEDIA_STORAGE_PROVIDER.lower() == "supabase"
        and settings.SUPABASE_URL
        and settings.SUPABASE_SERVICE_KEY
    ):
        object_path = f"{safe_folder}/{generated_name}"
        upload_url = (
            f"{settings.SUPABASE_URL.rstrip('/')}/storage/v1/object/"
            f"{settings.SUPABASE_STORAGE_BUCKET}/{object_path}"
        )
        headers = {
            "Authorization": f"Bearer {settings.SUPABASE_SERVICE_KEY}",
            "apikey": settings.SUPABASE_SERVICE_KEY,
            "Content-Type": content_type,
            "x-upsert": "true",
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(upload_url, content=raw_bytes, headers=headers)
            if resp.status_code not in (200, 201):
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail=f"Supabase storage upload failed: {resp.text}",
                )
        public_url = (
            f"{settings.SUPABASE_URL.rstrip('/')}/storage/v1/object/public/"
            f"{settings.SUPABASE_STORAGE_BUCKET}/{object_path}"
        )
        return generated_name, "supabase", object_path, size_bytes, public_url

    base_dir = Path(settings.LOCAL_UPLOAD_DIR).resolve()
    target_dir = base_dir / safe_folder
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / generated_name
    target_path.write_bytes(raw_bytes)

    rel_path = f"{safe_folder}/{generated_name}"
    public_url = f"{settings.PUBLIC_BASE_URL.rstrip('/')}/uploads/{rel_path}"
    return generated_name, "local", os.path.join(settings.LOCAL_UPLOAD_DIR, rel_path), size_bytes, public_url
