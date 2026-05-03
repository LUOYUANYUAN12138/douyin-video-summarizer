#!/usr/bin/env python3
"""
抖音视频下载 + 总结工具

功能: 下载抖音视频 → 提取音频 → 语音转写 → 输出文字总结
用法: python3 summarize.py <抖音URL>

示例:
  python3 summarize.py https://v.douyin.com/xxx
  python3 summarize.py https://www.douyin.com/video/xxx
  python3 summarize.py --cleanup  # 清理临时文件
"""
import sys
import json
import re
import subprocess
import argparse
from pathlib import Path

import httpx

from douyin_downloader.douyin_client import DouyinClient
from douyin_downloader.download_service import DownloadService, CancellationToken, ParsedWorkItem
from douyin_downloader.exceptions import DouyinError

DEFAULT_TEMP_DIR = Path(__file__).parent / ".tmp"


def load_cookie(cookie_path: str = "") -> str:
    """从配置文件加载 cookie"""
    if cookie_path and Path(cookie_path).exists():
        return json.loads(Path(cookie_path).read_text(encoding="utf-8")).get("cookie", "")
    return ""


def fetch_ttwid() -> str:
    """获取 ttwid 访问令牌"""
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


def download_video(url: str, cookie: str, save_dir: Path) -> Path | None:
    """下载抖音视频，返回文件路径"""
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

    save_dir.mkdir(parents=True, exist_ok=True)
    service = DownloadService(client, save_dir)
    service.logger = lambda msg: print(f"    {msg}")
    token = CancellationToken()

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
            print(f"[✓] 已下载")
            return r.target_path
    except DouyinError as e:
        print(f"[✗] {e}")
    return None


def extract_audio(video_path: Path) -> Path:
    """从视频提取音频"""
    audio_path = video_path.with_suffix(".mp3")
    subprocess.run(
        ["ffmpeg", "-i", str(video_path), "-vn", "-acodec", "libmp3lame", "-q:a", "4", str(audio_path), "-y"],
        capture_output=True, timeout=120
    )
    return audio_path


def transcribe(audio_path: Path, model_size: str = "base") -> str:
    """语音转写"""
    from faster_whisper import WhisperModel
    print(f"[*] 转写中 (模型: {model_size})...")
    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments, info = model.transcribe(str(audio_path), language="zh", beam_size=3)
    lines = []
    for seg in segments:
        lines.append(seg.text.strip())
    return "\n".join(lines)


def cleanup(temp_dir: Path):
    """清理临时文件"""
    if not temp_dir.exists():
        print("[✓] 临时目录为空")
        return
    count = 0
    size = 0
    for f in temp_dir.iterdir():
        if f.is_file():
            size += f.stat().st_size
            f.unlink()
            count += 1
    print(f"[✓] 清理 {count} 个文件, 释放 {size / 1024 / 1024:.1f}MB")


def main():
    parser = argparse.ArgumentParser(description="抖音视频下载 + 语音转写")
    parser.add_argument("url", nargs="?", help="抖音视频链接")
    parser.add_argument("--cookie", default="", help="cookie 配置文件路径")
    parser.add_argument("--temp-dir", default=str(DEFAULT_TEMP_DIR), help="临时目录")
    parser.add_argument("--model", default="base", choices=["tiny", "base", "small", "medium"], help="whisper 模型")
    parser.add_argument("--cleanup", action="store_true", help="清理临时文件")
    parser.add_argument("--keep", action="store_true", help="保留下载的视频文件")
    args = parser.parse_args()

    temp_dir = Path(args.temp_dir)

    if args.cleanup:
        cleanup(temp_dir)
        return

    if not args.url:
        parser.print_help()
        return

    # 加载 cookie
    cookie = load_cookie(args.cookie)
    if not cookie:
        print("[✗] 未提供 cookie，请用 --cookie 指定配置文件路径")
        sys.exit(1)

    # 下载
    video_path = download_video(args.url, cookie, temp_dir)
    if not video_path:
        sys.exit(1)

    # 提取音频
    audio_path = extract_audio(video_path)

    # 转写
    text = transcribe(audio_path, args.model)

    # 输出
    print("\n" + "=" * 50)
    print("📝 转写结果:")
    print("=" * 50)
    print(text)
    print("=" * 50)

    # 清理
    if not args.keep:
        video_path.unlink(missing_ok=True)
        audio_path.unlink(missing_ok=True)
        print("[✓] 已清理临时文件")
    else:
        print(f"[✓] 视频已保留: {video_path}")


if __name__ == "__main__":
    main()
