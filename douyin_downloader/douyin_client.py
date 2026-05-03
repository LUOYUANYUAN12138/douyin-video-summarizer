from __future__ import annotations

import json
import ssl
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPSHandler, Request, build_opener

from .abogus import ABogus
from .exceptions import CookieInvalidError, InvalidInputError, ParseError
from .input_parser import clean_user_url
from .xbogus import XBogus

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
)


@dataclass
class MediaEntry:
    url: str
    extension: str
    is_video: bool


@dataclass
class WorkItem:
    aweme_id: str
    title: str
    author_name: str
    author_sec_uid: str
    content_type: str
    cover_url: str | None
    media_entries: list[MediaEntry]


@dataclass
class UserInfo:
    sec_uid: str
    nickname: str


class DouyinClient:
    DEFAULT_USER_AGENT = DEFAULT_USER_AGENT

    def __init__(self, cookie: str = "", user_agent: str = DEFAULT_USER_AGENT, timeout: int = 20) -> None:
        self.cookie = (cookie or "").strip()
        self.user_agent = user_agent
        self.timeout = timeout
        context = ssl.create_default_context()
        self.opener = build_opener(HTTPSHandler(context=context))

    def set_cookie(self, cookie: str) -> None:
        self.cookie = (cookie or "").strip()

    def resolve_short_link(self, url: str) -> str:
        return self._open(url, "https://www.douyin.com/").geturl()

    def parse_share_or_detail(self, url: str) -> WorkItem:
        if "v.douyin.com" in url:
            url = self.resolve_short_link(url)
        aweme_id = self._extract_aweme_id(url)
        if not aweme_id:
            raise InvalidInputError("链接无效，请检查")
        try:
            return self._build_work_item(self.fetch_aweme_detail(aweme_id, url))
        except ParseError:
            return self._build_work_item(self.fetch_aweme_detail_from_share_page(aweme_id))

    def parse_user(self, url: str) -> tuple[UserInfo, list[WorkItem]]:
        sec_uid = self._extract_sec_uid(clean_user_url(url))
        if not sec_uid:
            raise InvalidInputError("链接无效，请检查")
        items = self.fetch_user_posts(sec_uid)
        nickname = next((item.author_name for item in items if item.author_name), sec_uid)
        return UserInfo(sec_uid=sec_uid, nickname=nickname), items

    def fetch_aweme_detail(self, aweme_id: str, original_url: str) -> dict[str, Any]:
        params = self._base_params()
        params["aweme_id"] = aweme_id
        self._apply_signature(params)
        referer = f"https://www.douyin.com/note/{aweme_id}" if "/note/" in original_url else f"https://www.douyin.com/video/{aweme_id}"
        data = self._request_json("https://www.douyin.com/aweme/v1/web/aweme/detail/", params, referer)
        if not data.get("aweme_detail"):
            self._handle_api_error(data)
            raise ParseError("解析失败")
        return data

    def fetch_aweme_detail_from_share_page(self, aweme_id: str) -> dict[str, Any]:
        mobile_user_agent = (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 "
            "Mobile/15E148 Safari/604.1"
        )
        original_user_agent = self.user_agent
        self.user_agent = mobile_user_agent
        try:
            response = self._open(
                f"https://www.iesdouyin.com/share/video/{aweme_id}/",
                "https://www.iesdouyin.com/",
                accept_html=True,
            )
            html = response.read().decode("utf-8", errors="replace")
        finally:
            self.user_agent = original_user_agent

        payload = self._extract_embedded_json_block(html, '"videoInfoRes":')
        item_list = payload.get("item_list") or []
        if not item_list:
            raise ParseError("解析失败")
        return {"aweme_detail": item_list[0]}

    def fetch_user_posts(self, sec_uid: str) -> list[WorkItem]:
        max_cursor = 0
        results: list[WorkItem] = []
        seen: set[str] = set()
        while True:
            params = self._base_params()
            params.update(
                {
                    "sec_user_id": sec_uid,
                    "max_cursor": str(max_cursor),
                    "count": "18",
                    "locate_query": "false",
                    "show_live_replay_strategy": "1",
                    "need_time_list": "1",
                    "time_list_query": "0",
                    "whale_cut_token": "",
                    "cut_version": "1",
                    "publish_video_strategy_type": "2",
                    "screen_width": "1920",
                    "screen_height": "1080",
                    "cpu_core_num": "8",
                    "device_memory": "8",
                    "downlink": "10",
                    "effective_type": "4g",
                    "round_trip_time": "50",
                }
            )
            self._apply_signature(params)
            data = self._request_json("https://www.douyin.com/aweme/v1/web/aweme/post/", params, "https://www.douyin.com/")
            aweme_list = data.get("aweme_list") or []
            if not aweme_list and not results:
                self._handle_api_error(data)
                raise ParseError("主页解析失败")
            for aweme in aweme_list:
                aweme_id = str(aweme.get("aweme_id") or "")
                if not aweme_id or aweme_id in seen:
                    continue
                seen.add(aweme_id)
                results.append(self._build_work_item({"aweme_detail": aweme}))
            if not data.get("has_more"):
                break
            max_cursor = int(data.get("max_cursor") or 0)
        return results

    def _base_params(self) -> dict[str, str]:
        return {
            "device_platform": "webapp",
            "aid": "6383",
            "channel": "channel_pc_web",
            "pc_client_type": "1",
            "version_code": "290100",
            "version_name": "29.1.0",
            "cookie_enabled": "true",
            "browser_language": "zh-CN",
            "browser_platform": "Win32",
            "browser_name": "Chrome",
            "browser_version": "130.0.0.0",
            "browser_online": "true",
            "engine_name": "Blink",
            "engine_version": "130.0.0.0",
            "os_name": "Windows",
            "os_version": "10",
        }

    def _apply_signature(self, params: dict[str, str]) -> None:
        try:
            params["a_bogus"] = ABogus().get_value(params)
        except Exception:
            pass
        try:
            query = urlencode(params, quote_via=quote)
            params["X-Bogus"] = XBogus(self.user_agent).get_xbogus(query)
        except Exception:
            pass

    def _request_json(self, base_url: str, params: dict[str, str], referer: str) -> dict[str, Any]:
        query = urlencode(params)
        url = f"{base_url}?{query}"
        if "X-Bogus" not in params:
            xbogus = quote(XBogus(self.user_agent).get_xbogus(query), safe="")
            url = f"{url}&X-Bogus={xbogus}"
        response = self._open(url, referer, accept_html=False)
        raw = response.read()
        if not raw:
            if "aweme/post" in base_url and self.cookie:
                raise CookieInvalidError("Cookie 无效，请更新设置")
            raise ParseError("解析失败")
        try:
            return json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise ParseError("解析失败") from exc

    def _open(self, url: str, referer: str, accept_html: bool = False):
        headers = {
            "User-Agent": self.user_agent,
            "Referer": referer,
            "Accept": "text/html,*/*" if accept_html else "application/json, text/plain, */*",
            "Accept-Language": "zh-CN,zh;q=0.9",
        }
        request = Request(url, headers=headers)
        if self.cookie:
            request.add_header("Cookie", self.cookie)
        try:
            return self.opener.open(request, timeout=self.timeout)
        except HTTPError as exc:
            if exc.code in (401, 403):
                raise CookieInvalidError("Cookie 无效，请更新设置") from exc
            raise ParseError("解析失败") from exc
        except URLError as exc:
            raise ParseError("下载失败：网络错误") from exc

    @staticmethod
    def _extract_aweme_id(url: str) -> str:
        for marker in ("/video/", "/note/", "/aweme/detail/"):
            if marker in url:
                return url.split(marker, 1)[1].split("?", 1)[0].split("/", 1)[0]
        return ""

    @staticmethod
    def _extract_sec_uid(url: str) -> str:
        path = urlsplit(url).path
        if "/user/" not in path:
            return ""
        return path.split("/user/", 1)[1].split("/", 1)[0]

    @staticmethod
    def _handle_api_error(data: dict[str, Any]) -> None:
        if data.get("status_code") not in (0, None):
            raise CookieInvalidError("Cookie 无效，请更新设置")

    @staticmethod
    def _extract_embedded_json_block(html: str, marker: str) -> dict[str, Any]:
        start = html.find(marker)
        if start < 0:
            raise ParseError("解析失败")
        start = html.find("{", start)
        if start < 0:
            raise ParseError("解析失败")
        depth = 0
        in_string = False
        escape = False
        for index in range(start, len(html)):
            char = html[index]
            if in_string:
                if escape:
                    escape = False
                elif char == "\\":
                    escape = True
                elif char == '"':
                    in_string = False
                continue
            if char == '"':
                in_string = True
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(html[start : index + 1])
                    except json.JSONDecodeError as exc:
                        raise ParseError("解析失败") from exc
        raise ParseError("解析失败")

    def _build_work_item(self, data: dict[str, Any]) -> WorkItem:
        aweme = data.get("aweme_detail") or {}
        author = aweme.get("author") or {}
        desc = (aweme.get("desc") or "").strip() or aweme.get("aweme_id") or "未命名作品"
        media_entries = self._extract_media_entries(aweme)
        if not media_entries:
            raise ParseError("解析失败")
        if len(media_entries) > 1:
            content_type = "album"
        elif media_entries[0].is_video:
            content_type = "video"
        else:
            content_type = "image"
        return WorkItem(
            aweme_id=str(aweme.get("aweme_id") or ""),
            title=desc,
            author_name=str(author.get("nickname") or ""),
            author_sec_uid=str(author.get("sec_uid") or ""),
            content_type=content_type,
            cover_url=self._extract_cover_url(aweme),
            media_entries=media_entries,
        )

    @staticmethod
    def _pick_first_url(asset: dict[str, Any] | None) -> str | None:
        if not isinstance(asset, dict):
            return None
        urls = asset.get("url_list") or []
        return str(urls[0]) if urls else None

    def _extract_cover_url(self, aweme: dict[str, Any]) -> str | None:
        images = aweme.get("images") or []
        if images:
            first = images[0] if isinstance(images[0], dict) else {}
            return self._pick_first_url(first.get("url_list") and {"url_list": first.get("url_list")}) or self._pick_first_url(first)
        video = aweme.get("video") or {}
        for key in ("origin_cover", "cover", "dynamic_cover"):
            value = self._pick_first_url(video.get(key))
            if value:
                return value
        return None

    @staticmethod
    def _extract_media_entries(aweme: dict[str, Any]) -> list[MediaEntry]:
        images = aweme.get("images") or []
        if images:
            entries: list[MediaEntry] = []
            for image in images:
                video = image.get("video") or {}
                play_addr = video.get("play_addr") or {}
                play_list = play_addr.get("url_list") or []
                if play_list:
                    entries.append(MediaEntry(play_list[0].split("&watermark=")[0], ".mp4", True))
                    continue
                animated = image.get("animated_url_list") or image.get("gif_url_list") or []
                if animated:
                    entries.append(MediaEntry(animated[0], ".gif", False))
                    continue
                url_list = image.get("url_list") or image.get("download_url_list") or []
                if url_list:
                    entries.append(MediaEntry(url_list[0], ".jpg", False))
            return entries

        video = aweme.get("video") or {}
        play_addr = video.get("play_addr") or {}
        candidates = list(play_addr.get("url_list") or [])
        bit_rates = video.get("bit_rate") or []
        bit_rates.sort(key=lambda item: int(item.get("bit_rate") or 0), reverse=True)
        for item in bit_rates:
            candidates.extend(item.get("play_addr", {}).get("url_list") or [])
        for url in candidates:
            if "playwm" in url:
                url = url.replace("playwm", "play")
            return [MediaEntry(url.split("&watermark=")[0], ".mp4", True)]
        return []
