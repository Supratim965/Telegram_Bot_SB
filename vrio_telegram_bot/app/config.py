from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


ROOT_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT_DIR / ".env"

load_dotenv(ENV_FILE)


@dataclass(slots=True)
class Settings:
    telegram_bot_token: str
    vrio_api_key: str
    vrio_api_base_url: str
    telegram_allowed_chat_ids: set[int]


def _parse_chat_ids(raw_value: str | None) -> set[int]:
    if not raw_value:
        return set()

    chat_ids: set[int] = set()
    for chunk in raw_value.split(","):
        value = chunk.strip()
        if not value:
            continue
        chat_ids.add(int(value))
    return chat_ids


def load_settings() -> Settings:
    telegram_bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    vrio_api_key = os.getenv("VRIO_API_KEY", "").strip()
    vrio_api_base_url = os.getenv("VRIO_API_BASE_URL", "https://api.vrio.app").strip()

    missing = [
        name
        for name, value in (
            ("TELEGRAM_BOT_TOKEN", telegram_bot_token),
            ("VRIO_API_KEY", vrio_api_key),
        )
        if not value
    ]
    if missing:
        joined = ", ".join(missing)
        raise RuntimeError(f"Missing required environment variables: {joined}")

    return Settings(
        telegram_bot_token=telegram_bot_token,
        vrio_api_key=vrio_api_key,
        vrio_api_base_url=vrio_api_base_url.rstrip("/"),
        telegram_allowed_chat_ids=_parse_chat_ids(os.getenv("TELEGRAM_ALLOWED_CHAT_IDS")),
    )

