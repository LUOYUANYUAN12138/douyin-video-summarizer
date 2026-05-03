from __future__ import annotations

import shutil
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from PIL import Image

from .douyin_client import DouyinClient, WorkItem
from .exceptions import CancelledError, CookieInvalidError, DownloadError
from .input_parser import ParsedInput, is_user_input, parse_inputs
from .utils import ensure_directory, guess_extension, sanitize_filename


@dataclass
class DownloadResult:
    target_path: Path
    message: str


@dataclass
class ParsedWorkItem:
    item_id: str
    title: str
    author_name: str
    content_type: str
    target_label: str
    cover_url: str | None
    folder_name: str | None
    work_item: WorkItem
    selected: bool = True


class CancellationToken:
    def __init__(self) -> None:
        self._event = threading.Event()

    def cancel(self) -> None:
        self._event.set()

    def raise_if_cancelled(self) -> None:
        if self._event.is_set():
            raise CancelledError("已停止下载")


class DownloadService:
    def __init__(self, client: DouyinClient, save_dir: Path) -> None:
        self.client = client
        self.save_dir = ensure_directory(save_dir)
        self.logger = lambda message: None
        self.temp_root = ensure_directory(self.save_dir / ".tmp")

    def parse_inputs_to_items(self, raw_text: str, token: CancellationToken | None = None) -> list[ParsedWorkItem]:
        parsed = parse_inputs(raw_text)
        results: list[ParsedWorkItem] = []
        for item in parsed:
            if token:
                token.raise_if_cancelled()
            if is_user_input(item):
                user_info, works = self.client.parse_user(item.normalized)
                folder_name = f"{sanitize_filename(user_info.nickname)}_作品"
                results.extend(self._build_parsed_item(work, folder_name) for work in works)
            else:
                work_item = self.client.parse_share_or_detail(item.normalized)
                results.append(self._build_parsed_item(work_item, None))
        return results

    def download_items(self, items: list[ParsedWorkItem], token: CancellationToken) -> list[DownloadResult]:
        results: list[DownloadResult] = []
        for item in items:
            token.raise_if_cancelled()
            base_dir = ensure_directory(self.save_dir / item.folder_name) if item.folder_name else self.save_dir
            self.logger(f"开始下载：{item.title}")
            results.append(self._download_work_item(item.work_item, base_dir, token))
        return results

    def process_inputs(self, raw_text: str, token: CancellationToken) -> list[DownloadResult]:
        items = self.parse_inputs_to_items(raw_text, token)
        if len(items) == 1:
            self.logger("解析成功，开始下载...")
        else:
            self.logger(f"解析成功，开始下载... 共 {len(items)} 个作品")
        return self.download_items(items, token)

    @staticmethod
    def _build_parsed_item(work_item: WorkItem, folder_name: str | None) -> ParsedWorkItem:
        target_label = DownloadService._display_target_label(work_item)
        return ParsedWorkItem(
            item_id=work_item.aweme_id,
            title=work_item.title,
            author_name=work_item.author_name,
            content_type=work_item.content_type,
            target_label=target_label,
            cover_url=work_item.cover_url,
            folder_name=folder_name,
            work_item=work_item,
        )

    @staticmethod
    def _display_target_label(work_item: WorkItem) -> str:
        if work_item.content_type == "album":
            return f"图集 · {len(work_item.media_entries)} 项"
        if work_item.content_type == "video":
            return "视频"
        return "图片"

    def _download_work_item(self, work_item: WorkItem, base_dir: Path, token: CancellationToken) -> DownloadResult:
        title = sanitize_filename(work_item.title, fallback=work_item.aweme_id or "未命名作品")
        if len(work_item.media_entries) > 1:
            target_dir = ensure_directory(base_dir / f"图集_{title}")
            for index, entry in enumerate(work_item.media_entries, start=1):
                token.raise_if_cancelled()
                self._download_file(entry.url, target_dir / f"{index:03d}{entry.extension}", token)
            return DownloadResult(target_dir, f"下载完成：{target_dir}")

        entry = work_item.media_entries[0]
        target_path = self._resolve_target_path(base_dir, title, work_item.aweme_id, entry.extension)
        target_path = self._download_file(entry.url, target_path, token)
        return DownloadResult(target_path, f"下载完成：{target_path}")

    def _resolve_target_path(self, base_dir: Path, title: str, aweme_id: str, extension: str) -> Path:
        target = base_dir / f"{title}{extension}"
        if not target.exists():
            return target
        return base_dir / f"{title}_{aweme_id}{extension}"

    def _download_file(self, url: str, destination: Path, token: CancellationToken) -> Path:
        temp_dir = ensure_directory(self.temp_root / uuid.uuid4().hex)
        temp_file = temp_dir / destination.name
        request = Request(
            url,
            headers={
                "User-Agent": self.client.user_agent,
                "Referer": "https://www.douyin.com/",
            },
        )
        if self.client.cookie:
            request.add_header("Cookie", self.client.cookie)

        try:
            with urlopen(request, timeout=self.client.timeout) as response:
                content_type = response.headers.get("Content-Type", "")
                detected_extension = guess_extension(url, content_type)
                if destination.suffix in {".jpg", ".png", ".webp", ".jpeg"}:
                    destination = destination.with_suffix(detected_extension)
                    temp_file = temp_file.with_suffix(detected_extension)
                with temp_file.open("wb") as handle:
                    while True:
                        token.raise_if_cancelled()
                        chunk = response.read(65536)
                        if not chunk:
                            break
                        handle.write(chunk)
            destination, temp_file = self._post_process_image_file(destination, temp_file)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(temp_file), str(destination))
            shutil.rmtree(temp_dir, ignore_errors=True)
            self.logger(f"下载完成：{destination}")
            return destination
        except CancelledError:
            shutil.rmtree(temp_dir, ignore_errors=True)
            raise
        except HTTPError as exc:
            shutil.rmtree(temp_dir, ignore_errors=True)
            if exc.code in (401, 403):
                raise CookieInvalidError("Cookie 无效，请更新设置") from exc
            raise DownloadError("下载失败：网络错误") from exc
        except URLError as exc:
            shutil.rmtree(temp_dir, ignore_errors=True)
            raise DownloadError("下载失败：网络错误") from exc
        except OSError as exc:
            shutil.rmtree(temp_dir, ignore_errors=True)
            raise DownloadError("下载失败：磁盘错误") from exc

    def _post_process_image_file(self, destination: Path, temp_file: Path) -> tuple[Path, Path]:
        try:
            if temp_file.suffix.lower() not in {".jpg", ".png", ".webp", ".jpeg"}:
                return destination, temp_file
            with Image.open(temp_file) as image:
                if image.mode in ("RGBA", "P"):
                    image = image.convert("RGB")
                converted = temp_file.with_suffix(".jpg")
                image.save(converted, quality=95)
            if converted != temp_file and temp_file.exists():
                temp_file.unlink()
            return destination.with_suffix(".jpg"), converted
        except Exception:
            return destination, temp_file
