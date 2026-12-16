"""Attachment storage on a local volume. Swap this module to move to object storage."""

import uuid
from pathlib import Path

from app.core.config import get_settings
from app.core.errors import NotFound, Unprocessable

# Extension and MIME type come from the file's leading bytes, never from the client.
_SIGNATURES = [
    (b"%PDF-", "application/pdf", ".pdf"),
    (b"\x89PNG\r\n\x1a\n", "image/png", ".png"),
    (b"\xff\xd8\xff", "image/jpeg", ".jpg"),
]


def detect(content: bytes) -> tuple[str, str]:
    for signature, mime, extension in _SIGNATURES:
        if content.startswith(signature):
            return mime, extension
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp", ".webp"
    raise Unprocessable("Upload a PDF, PNG, JPEG or WEBP file.", code="unsupported_file")


def save(org_id: uuid.UUID, content: bytes) -> str:
    key = f"{org_id}/{uuid.uuid4()}"
    path = Path(get_settings().storage_dir) / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return key


def path_of(key: str) -> Path:
    path = Path(get_settings().storage_dir) / key
    if not path.is_file():
        raise NotFound("The file is no longer available.")
    return path
