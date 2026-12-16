"""Protected file vault and shared upload validator (`/api/files/...`)."""

from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile, status
from fastapi.responses import FileResponse

from security import get_current_owner

router = APIRouter(prefix="/files", tags=["Files"])

PROJECT_ROOT = Path(__file__).resolve().parent.parent
UPLOADS_ROOT = PROJECT_ROOT / "uploads"

ALLOWED_CATEGORIES = {"receipts", "contracts", "legal"}
ALLOWED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".webp"}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB


async def save_validated_upload(
    file: UploadFile,
    category: str,
    allowed_extensions: set[str] | None = None,
) -> str:
    """Validate extension and size (<= 10 MB), save with UUID name, and return relative path."""
    if category not in ALLOWED_CATEGORIES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid upload category",
        )

    ext = Path(file.filename or "").suffix.lower()
    valid_exts = allowed_extensions if allowed_extensions is not None else ALLOWED_EXTENSIONS
    if not ext or ext not in valid_exts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type. Allowed: {', '.join(sorted(valid_exts))}",
        )

    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty",
        )
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="File exceeds maximum allowed size of 10 MB",
        )

    target_dir = (UPLOADS_ROOT / category).resolve()
    target_dir.mkdir(parents=True, exist_ok=True)

    unique_name = f"{uuid.uuid4().hex}{ext}"
    target_path = (target_dir / unique_name).resolve()
    if not target_path.is_relative_to(target_dir):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid file destination",
        )

    target_path.write_bytes(content)
    return f"{category}/{unique_name}"


def delete_stored_upload(rel_path: str | None) -> bool:
    """Safely delete a previously stored upload inside UPLOADS_ROOT if it exists."""
    if not rel_path or not isinstance(rel_path, str):
        return False

    parts = rel_path.replace("\\", "/").split("/")
    if len(parts) != 2:
        return False

    category, filename = parts
    if (
        category not in ALLOWED_CATEGORIES
        or not filename
        or Path(filename).name != filename
        or ".." in filename
    ):
        return False

    category_dir = (UPLOADS_ROOT / category).resolve()
    target_path = (category_dir / filename).resolve()
    if not target_path.is_relative_to(category_dir):
        return False

    if target_path.is_file():
        target_path.unlink(missing_ok=True)
        return True
    return False


@router.get("/{category}/{filename}")
def download_protected_file(
    category: str,
    filename: str,
    _owner: str = Depends(get_current_owner),
) -> FileResponse:
    if category not in ALLOWED_CATEGORIES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid file category",
        )

    if (
        not filename
        or Path(filename).name != filename
        or ".." in filename
        or "/" in filename
        or "\\" in filename
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid filename",
        )

    category_dir = (UPLOADS_ROOT / category).resolve()
    target_path = (category_dir / filename).resolve()
    if not target_path.is_relative_to(category_dir):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Access denied",
        )

    if not target_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="File not found",
        )

    return FileResponse(path=target_path, filename=target_path.name)
