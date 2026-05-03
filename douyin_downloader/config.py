from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

CONFIG_PATH = Path("config.json")


@dataclass
class AppConfig:
    cookie: str = ""
    save_dir: str = ""
    window_size: str = "860x620"


def load_config(path: Path = CONFIG_PATH) -> AppConfig:
    if not path.exists():
        return AppConfig()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return AppConfig()
    return AppConfig(
        cookie=str(data.get("cookie", "")),
        save_dir=str(data.get("save_dir", "")),
        window_size=str(data.get("window_size", "860x620")),
    )


def save_config(config: AppConfig, path: Path = CONFIG_PATH) -> None:
    path.write_text(
        json.dumps(asdict(config), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
