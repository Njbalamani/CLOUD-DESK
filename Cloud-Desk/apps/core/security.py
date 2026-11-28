"""Upload validation and filename hardening."""

from __future__ import annotations

import hashlib
import mimetypes
import re
import unicodedata

from django.conf import settings
from django.core.exceptions import ValidationError

_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
_RESERVED_NAMES = {
    "con",
    "prn",
    "aux",
    "nul",
    "com1",
    "com2",
    "com3",
    "com4",
    "com5",
    "com6",
    "com7",
    "com8",
    "com9",
    "lpt1",
    "lpt2",
    "lpt3",
    "lpt4",
    "lpt5",
    "lpt6",
    "lpt7",
    "lpt8",
    "lpt9",
}
_CONTAINER_EXTENSIONS = {".zip", ".docx", ".xlsx", ".pptx"}
_MAGIC_SIGNATURES = {
    ".pdf": (b"%PDF-",),
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".gif": (b"GIF87a", b"GIF89a"),
    ".gz": (b"\x1f\x8b",),
    ".bmp": (b"BM",),
}


def sanitize_filename(raw_name: str) -> str:
    """Return a flat, cross-platform-safe display name.

    User supplied paths are never used as storage keys; this only protects
    the display name and metadata from traversal and control characters.
    """
    if not raw_name:
        raise ValidationError("A filename is required")
    name = unicodedata.normalize("NFKC", str(raw_name))
    name = name.replace("\\", "/").split("/")[-1]
    name = _CONTROL_CHARS.sub("", name).strip().strip(".")
    if not name or name in {".", ".."}:
        raise ValidationError("Invalid filename")
    if name.split(".")[0].lower() in _RESERVED_NAMES:
        name = f"_{name}"
    if len(name) > 180:
        stem, dot, suffix = name.rpartition(".")
        name = (stem[: 180 - len(suffix) - 1] + dot + suffix) if dot else name[:180]
    return name


def split_extension(filename: str) -> str:
    return "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""


def validate_signature(head: bytes, extension: str) -> None:
    """Check file headers so filenames cannot disguise unsafe content."""
    signatures = _MAGIC_SIGNATURES.get(extension)
    if signatures and not any(head.startswith(signature) for signature in signatures):
        raise ValidationError(f"File contents do not match the '{extension}' extension")
    if extension in _CONTAINER_EXTENSIONS and not head.startswith(b"PK\x03\x04"):
        raise ValidationError(f"File contents do not match the '{extension}' extension")
    if extension == ".webp" and not (head.startswith(b"RIFF") and head[8:12] == b"WEBP"):
        raise ValidationError("File contents do not match the '.webp' extension")


def validate_upload(uploaded, declared_name: str | None = None) -> dict:
    """Validate size, extension, signature and MIME type before anything is persisted."""
    name = sanitize_filename(declared_name or uploaded.name or "")
    extension = split_extension(name)
    if extension not in settings.ALLOWED_EXTENSIONS:
        raise ValidationError(
            f"File type '{extension or 'unknown'}' is not allowed. "
            f"Allowed: {', '.join(sorted(settings.ALLOWED_EXTENSIONS))}"
        )
    size = int(getattr(uploaded, "size", 0) or 0)
    if size <= 0:
        raise ValidationError("File is empty")
    if size > settings.MAX_UPLOAD_BYTES:
        raise ValidationError(f"File exceeds the {settings.MAX_UPLOAD_BYTES // (1024 * 1024)} MB upload limit")
    try:
        head = uploaded.read(512)
        uploaded.seek(0)
    except (AttributeError, OSError, ValueError):
        head = b""
    if head:
        validate_signature(head, extension)
    guessed, _ = mimetypes.guess_type(name)
    mime = guessed or "application/octet-stream"
    if extension == ".pdf":
        mime = "application/pdf"
    elif extension in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg"}:
        mime = guessed or "image/png"
    elif extension in settings.TEXT_EXTENSIONS:
        mime = guessed or "text/plain"
    return {
        "name": name,
        "extension": extension,
        "size": size,
        "mime_type": mime,
    }


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def secure_token(length: int | None = None) -> str:
    import secrets

    return secrets.token_urlsafe(length or settings.SHARE_TOKEN_LENGTH)


def checksum_of_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
