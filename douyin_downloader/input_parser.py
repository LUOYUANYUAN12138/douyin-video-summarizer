from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable
from urllib.parse import urlsplit, urlunsplit

from .exceptions import InvalidInputError

SHORT_LINK_RE = re.compile(r"https?://v\.douyin\.com/[A-Za-z0-9/_-]+", re.IGNORECASE)
DETAIL_LINK_RE = re.compile(r"https?://www\.douyin\.com/(?:(?:video|note|aweme/detail)/\d+)", re.IGNORECASE)
USER_LINK_RE = re.compile(r"https?://www\.douyin\.com/user/[A-Za-z0-9._-]+", re.IGNORECASE)
ANY_URL_RE = re.compile(r"https?://[^\s,]+", re.IGNORECASE)


@dataclass
class ParsedInput:
    original: str
    normalized: str
    kind: str


def split_raw_inputs(raw_text: str) -> list[str]:
    items: list[str] = []
    for part in raw_text.replace("\r", "\n").split("\n"):
        for piece in part.split(","):
            text = piece.strip()
            if text:
                items.append(text)
    return items


def extract_first_supported_url(raw_text: str) -> str | None:
    for pattern in (SHORT_LINK_RE, DETAIL_LINK_RE, USER_LINK_RE, ANY_URL_RE):
        match = pattern.search(raw_text)
        if match:
            return match.group(0)
    return None


def clean_user_url(url: str) -> str:
    parsed = urlsplit(url)
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))


def parse_single(raw_text: str) -> ParsedInput:
    url = extract_first_supported_url(raw_text)
    if not url:
        raise InvalidInputError("链接无效，请检查")
    if SHORT_LINK_RE.search(url):
        return ParsedInput(original=raw_text, normalized=SHORT_LINK_RE.search(url).group(0), kind="short")
    if DETAIL_LINK_RE.search(url):
        return ParsedInput(original=raw_text, normalized=DETAIL_LINK_RE.search(url).group(0), kind="detail")
    if USER_LINK_RE.search(url):
        return ParsedInput(original=raw_text, normalized=clean_user_url(USER_LINK_RE.search(url).group(0)), kind="user")
    raise InvalidInputError("链接无效，请检查")


def parse_inputs(raw_text: str) -> list[ParsedInput]:
    results: list[ParsedInput] = []
    for item in split_raw_inputs(raw_text):
        results.append(parse_single(item))
    return results


def is_user_input(item: ParsedInput) -> bool:
    return item.kind == "user"


def iter_normalized(items: Iterable[ParsedInput]) -> list[str]:
    return [item.normalized for item in items]
