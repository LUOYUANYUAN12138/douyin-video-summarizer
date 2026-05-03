# douyin-video-summarizer

抖音视频下载 + 语音转写总结工具。基于反编译的 DouyinDownloader 源码，支持无水印原画下载和中文语音识别。

## 功能

- 🔗 支持短链接、视频页面、用户主页
- 🎬 无水印原画视频下载
- 🎤 中文语音转写 (faster-whisper)
- 🧹 自动清理临时文件

## 安装

```bash
git clone https://github.com/LUOYUANYUAN12138/douyin-video-summarizer.git
cd douyin-video-summarizer
pip install -r requirements.txt
```

系统依赖:
- Python 3.10+
- ffmpeg (`apt install ffmpeg` 或 `scoop install ffmpeg`)

## 使用

### 仅下载视频

```bash
python3 dl.py "https://v.douyin.com/xxx"
```

### 下载 + 语音转写

```bash
python3 summarize.py "https://v.douyin.com/xxx" --cookie /path/to/config.json
```

### 批量下载用户主页

```bash
python3 dl.py "https://www.douyin.com/user/xxx"
```

### 清理临时文件

```bash
python3 dl.py --cleanup
python3 summarize.py --cleanup
```

### 参数说明

| 参数 | 说明 |
|------|------|
| `--cookie` | cookie 配置文件路径 (JSON 格式，需包含 `cookie` 字段) |
| `--model` | whisper 模型: tiny/base/small/medium (默认 base) |
| `--temp-dir` | 临时文件目录 |
| `--keep` | 保留下载的视频，不自动删除 |
| `--cleanup` | 清理临时目录 |

## Cookie 获取

1. 浏览器登录 [douyin.com](https://www.douyin.com)
2. F12 → Application → Cookies → 复制全部
3. 保存到 `config.json`:
   ```json
   {
     "cookie": "your_cookie_string_here"
   }
   ```

## 技术细节

- **签名算法**: A-Bogus (SM3 + RC4) + X-Bogus，从 DouyinDownloader.exe 反编译获得
- **ttwid**: 每次请求自动获取临时访问令牌
- **语音识别**: faster-whisper (OpenAI Whisper 的 CTranslate2 实现)

## 项目结构

```
├── summarize.py          # 主入口：下载 + 转写
├── dl.py                 # 仅下载
├── douyin_downloader/    # 核心模块 (反编译自 DouyinDownloader)
│   ├── abogus.py         # A-Bogus 签名
│   ├── xbogus.py         # X-Bogus 签名
│   ├── douyin_client.py  # API 客户端
│   ├── download_service.py
│   └── ...
├── requirements.txt
└── .gitignore
```

## License

MIT
