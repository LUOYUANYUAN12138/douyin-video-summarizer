#!/usr/bin/env python3
"""
抖音视频下载 + 总结工具
下载视频 → 提取音频 → whisper 转写 → 删除视频
"""
import sys
import json
import re
import httpx
import asyncio
import subprocess
import os
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from douyin_downloader.douyin_client import DouyinClient
from douyin_downloader.download_service import DownloadService, CancellationToken
from douyin_downloader.exceptions import DouyinError

CONFIG_PATH = Path("/mnt/d/DouyinDownloader/config.json")
SAVE_DIR = Path("/mnt/g/douyin_temp")


def load_cookie() -> str:
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8")).get("cookie", "")
    return ""


def fetch_ttwid() -> str:
    try:
        resp = httpx.post(
            "https://ttwid.bytedance.com/ttwid/union/register/",
            content=json.dumps({
                "region": "cn", "aid": 1768, "needFid": False,
                "service": "www.ixigua.com",
                "migrate_info": {"ticket": "", "source": "node"},
                "cbUrlProtocol": "https", "union": True
            }),
            headers={"Content-Type": "application/json"},
            timeout=10,
        )
        m = re.search(r"ttwid=([^;]+)", resp.headers.get("set-cookie", ""))
        return m.group(1) if m else ""
    except Exception:
        return ""


def download_video(url: str, save_dir: Path = SAVE_DIR) -> Path | None:
    """下载视频，返回文件路径"""
    cookie = load_cookie()
    if not cookie:
        print("[✗] 未找到 cookie")
        return None

    ttwid = fetch_ttwid()
    if ttwid:
        cookie = f"ttwid={ttwid}; {cookie}"

    client = DouyinClient(cookie=cookie)
    print(f"[*] 解析: {url}")

    try:
        work_item = client.parse_share_or_detail(url)
    except DouyinError as e:
        print(f"[✗] {e}")
        return None

    print(f"[✓] {work_item.title}")
    print(f"    作者: {work_item.author_name} | 类型: {work_item.content_type}")

    if not work_item.media_entries:
        print("[✗] 未找到媒体资源")
        return None

    service = DownloadService(client, save_dir)
    service.logger = lambda msg: print(f"    {msg}")
    token = CancellationToken()

    from douyin_downloader.download_service import ParsedWorkItem
    item = ParsedWorkItem(
        item_id=work_item.aweme_id, title=work_item.title,
        author_name=work_item.author_name, content_type=work_item.content_type,
        target_label="视频", cover_url=work_item.cover_url,
        folder_name=None, work_item=work_item,
    )

    print("[*] 下载中...")
    try:
        results = service.download_items([item], token)
        for r in results:
            print(f"[✓] {r.message}")
            return r.target_path
    except DouyinError as e:
        print(f"[✗] {e}")
    return None


def cleanup_dir(save_dir: Path = SAVE_DIR):
    """清理临时目录"""
    if not save_dir.exists():
        return
    count = 0
    size = 0
    for f in save_dir.iterdir():
        if f.is_file():
            size += f.stat().st_size
            f.unlink()
            count += 1
    if count:
        print(f"[✓] 清理 {count} 个文件, 释放 {size/1024/1024:.1f}MB")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python3 dl.py <抖音URL>")
        print("      python3 dl.py --cleanup  (清理临时目录)")
        sys.exit(1)

    if sys.argv[1] == "--cleanup":
        cleanup_dir()
        sys.exit(0)

    path = download_video(sys.argv[1])
    if path:
        print(f"\n[✓] 文件: {path}")
    else:
        sys.exit(1)
