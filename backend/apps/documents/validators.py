"""Strict server-side validation, sanitization, and hashing for uploaded documents."""

import hashlib
import io
import os
import re
import zipfile
from dataclasses import dataclass

from django.conf import settings
from rest_framework.exceptions import ValidationError

EXECUTABLE_EXTENSIONS = {
    ".exe",
    ".dll",
    ".bat",
    ".cmd",
    ".sh",
    ".bash",
    ".ps1",
    ".msi",
    ".com",
    ".scr",
    ".pif",
    ".vbs",
    ".vbe",
    ".js",
    ".jse",
    ".mjs",
    ".jar",
    ".app",
    ".deb",
    ".rpm",
    ".php",
    ".py",
    ".rb",
    ".pl",
    ".cgi",
    ".html",
    ".htm",
    ".svg",
}

ALLOWED_FORMATS = {
    ".pdf": {
        "canonical_mime": "application/pdf",
        "accepted_mimes": {"application/pdf"},
        "inline_safe": True,
    },
    ".docx": {
        "canonical_mime": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "accepted_mimes": {
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        },
        "inline_safe": False,
    },
    ".txt": {
        "canonical_mime": "text/plain",
        "accepted_mimes": {"text/plain"},
        "inline_safe": True,
    },
    ".png": {
        "canonical_mime": "image/png",
        "accepted_mimes": {"image/png"},
        "inline_safe": True,
    },
    ".jpg": {
        "canonical_mime": "image/jpeg",
        "accepted_mimes": {"image/jpeg", "image/pjpeg"},
        "inline_safe": True,
    },
    ".jpeg": {
        "canonical_mime": "image/jpeg",
        "accepted_mimes": {"image/jpeg", "image/pjpeg"},
        "inline_safe": True,
    },
}

INLINE_SAFE_MIME_TYPES = {
    spec["canonical_mime"] for spec in ALLOWED_FORMATS.values() if spec["inline_safe"]
}

BINARY_SIGNATURES_FORBIDDEN_IN_TXT = (
    b"MZ",  # PE/Windows executable
    b"\x7fELF",  # ELF executable
    b"\xca\xfe\xba\xbe",  # Mach-O / Java class
    b"\xcf\xfa\xed\xfe",  # Mach-O
    b"%PDF-",
    b"\x89PNG\r\n\x1a\n",
    b"\xff\xd8\xff",
    b"PK\x03\x04",
)


@dataclass(frozen=True)
class ValidatedUpload:
    """Validated upload payload ready for private storage and DB persistence."""

    original_filename: str
    extension: str
    canonical_mime: str
    file_size: int
    sha256_hash: str
    content_bytes: bytes


def sanitize_filename(raw_name: str) -> str:
    """Strip paths, control chars, and unsafe characters from a user-provided filename."""
    if not raw_name:
        raise ValidationError({"file": ["A valid filename is required."]})

    # Split on both POSIX and Windows separators to defeat path traversal payloads
    base = raw_name.replace("\\", "/").split("/")[-1]
    # Remove ASCII control characters, quotes, and path-like chars
    cleaned = re.sub(r'[\x00-\x1f\x7f"<>|:*?/\\;]', "_", base).strip(" .")
    if not cleaned or cleaned in {".", ".."}:
        raise ValidationError({"file": ["Invalid filename."]})

    if len(cleaned) > 255:
        stem, ext = os.path.splitext(cleaned)
        cleaned = f"{stem[: 255 - len(ext)]}{ext}"
    return cleaned


def sanitize_header_filename(filename: str) -> str:
    """Produce an ASCII-safe filename suitable for Content-Disposition headers."""
    ascii_name = filename.encode("ascii", "ignore").decode("ascii")
    ascii_name = re.sub(r'[^A-Za-z0-9._ -]', "_", ascii_name).strip(" .")
    return ascii_name or "document"


def _verify_pdf_signature(data: bytes) -> None:
    if not data.startswith(b"%PDF-"):
        raise ValidationError({"file": ["File content does not match a valid PDF signature."]})


def _verify_png_signature(data: bytes) -> None:
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValidationError({"file": ["File content does not match a valid PNG signature."]})


def _verify_jpeg_signature(data: bytes) -> None:
    if not data.startswith(b"\xff\xd8\xff"):
        raise ValidationError({"file": ["File content does not match a valid JPEG signature."]})


def _verify_docx_signature(data: bytes) -> None:
    if not (data.startswith(b"PK\x03\x04") or data.startswith(b"PK\x05\x06")):
        raise ValidationError({"file": ["File content does not match a valid DOCX archive signature."]})

    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = set(archive.namelist())
            if "[Content_Types].xml" not in names or not any(
                name.startswith("word/") for name in names
            ):
                raise ValidationError(
                    {"file": ["Archive does not contain a valid DOCX document structure."]}
                )
    except ValidationError:
        raise
    except (zipfile.BadZipFile, OSError):
        raise ValidationError({"file": ["Corrupted or invalid DOCX archive."]})


def _verify_txt_signature(data: bytes) -> None:
    if b"\x00" in data:
        raise ValidationError({"file": ["Binary content is not allowed in plain text files."]})
    for sig in BINARY_SIGNATURES_FORBIDDEN_IN_TXT:
        if data.startswith(sig):
            raise ValidationError({"file": ["File signature does not match plain text."]})
    try:
        data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValidationError({"file": ["Plain text files must be valid UTF-8 text."]}) from exc


_SIGNATURE_VALIDATORS = {
    ".pdf": _verify_pdf_signature,
    ".png": _verify_png_signature,
    ".jpg": _verify_jpeg_signature,
    ".jpeg": _verify_jpeg_signature,
    ".docx": _verify_docx_signature,
    ".txt": _verify_txt_signature,
}


def validate_and_hash_upload(uploaded_file) -> ValidatedUpload:
    """Validate uploaded file extension, size, MIME type, magic bytes, and compute SHA-256."""
    if uploaded_file is None:
        raise ValidationError({"file": ["No file was provided."]})

    max_size = int(getattr(settings, "MAX_UPLOAD_SIZE_BYTES", 25 * 1024 * 1024))
    reported_size = getattr(uploaded_file, "size", None)
    if reported_size is not None and reported_size == 0:
        raise ValidationError({"file": ["Uploaded file cannot be empty."]})
    if reported_size is not None and reported_size > max_size:
        max_mb = max_size // (1024 * 1024)
        raise ValidationError({"file": [f"File exceeds the maximum allowed size of {max_mb} MB."]})

    sanitized_name = sanitize_filename(getattr(uploaded_file, "name", ""))
    _, raw_ext = os.path.splitext(sanitized_name)
    ext = raw_ext.lower()

    if ext in EXECUTABLE_EXTENSIONS or ext not in ALLOWED_FORMATS:
        raise ValidationError(
            {"file": ["Unsupported file type. Allowed formats: PDF, DOCX, TXT, PNG, JPG, JPEG."]}
        )

    format_spec = ALLOWED_FORMATS[ext]
    supplied_mime = (getattr(uploaded_file, "content_type", "") or "").split(";")[0].strip().lower()
    if supplied_mime not in format_spec["accepted_mimes"]:
        raise ValidationError(
            {"file": ["Uploaded MIME type does not match the file extension."]}
        )

    hasher = hashlib.sha256()
    buffer = bytearray()
    total_size = 0

    for chunk in uploaded_file.chunks():
        total_size += len(chunk)
        if total_size > max_size:
            max_mb = max_size // (1024 * 1024)
            raise ValidationError(
                {"file": [f"File exceeds the maximum allowed size of {max_mb} MB."]}
            )
        hasher.update(chunk)
        buffer.extend(chunk)

    if total_size == 0:
        raise ValidationError({"file": ["Uploaded file cannot be empty."]})

    raw_bytes = bytes(buffer)
    _SIGNATURE_VALIDATORS[ext](raw_bytes)

    return ValidatedUpload(
        original_filename=sanitized_name,
        extension=ext,
        canonical_mime=format_spec["canonical_mime"],
        file_size=total_size,
        sha256_hash=hasher.hexdigest(),
        content_bytes=raw_bytes,
    )
