from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlparse

INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
WHITESPACE = re.compile(r"\s+")


def sanitize_filename(value: str, fallback: str = "untitled") -> str:
    text = WHITESPACE.sub(" ", (value or "")).strip()
    text = INVALID_FILENAME_CHARS.sub("_", text).strip(" .")
    return text or fallback


def ensure_directory(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def guess_extension(url: str, content_type: str) -> str:
    suffix = Path(urlparse(url).path).suffix.lower()
    if suffix in {".jpg", ".jpeg", ".png", ".webp", ".gif", ".mp4"}:
        return suffix

    lowered = (content_type or "").lower()
    if "jpeg" in lowered or "jpg" in lowered:
        return ".jpg"
    if "png" in lowered:
        return ".png"
    if "webp" in lowered:
        return ".webp"
    if "gif" in lowered:
        return ".gif"
    if "mp4" in lowered or "video" in lowered:
        return ".mp4"
    return ".bin"
