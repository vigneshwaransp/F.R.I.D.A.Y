"""Core configuration and secret-safe settings management for FRIDAY."""

from __future__ import annotations

import logging
import os
import re
import sys
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv, set_key
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

IS_FROZEN = getattr(sys, "frozen", False)
if IS_FROZEN:
    APP_DIR = Path(sys.executable).resolve().parent
    BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", APP_DIR))
    BACKEND_DIR = APP_DIR
    PROJECT_ROOT = BUNDLE_DIR
else:
    BACKEND_DIR = Path(__file__).resolve().parent.parent
    PROJECT_ROOT = BACKEND_DIR.parent
    BUNDLE_DIR = PROJECT_ROOT

ENV_FILE_PATH = BACKEND_DIR / ".env"
if not ENV_FILE_PATH.exists() and IS_FROZEN:
    for candidate in (BUNDLE_DIR / ".env", BUNDLE_DIR / ".env.example"):
        if candidate.exists():
            ENV_FILE_PATH.write_text(candidate.read_text(encoding="utf-8"), encoding="utf-8")
            break

if ENV_FILE_PATH.exists():
    load_dotenv(ENV_FILE_PATH, override=False)


class Settings(BaseSettings):
    """Runtime configuration loaded from backend/.env and environment variables."""

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE_PATH),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Primary LLM Provider ('nvidia' or 'groq')
    LLM_PROVIDER: str = Field(default="nvidia")

    # NVIDIA NIM AI Brain
    NVIDIA_API_KEY: str = Field(default="")
    NVIDIA_BASE_URL: str = Field(default="https://integrate.api.nvidia.com/v1")
    NVIDIA_MODEL: str = Field(default="nvidia/nemotron-3.5-lightning-30b-a3b")
    NVIDIA_VISION_MODEL: str = Field(default="nvidia/nemotron-3.5-super-vl-120b-a12b")

    # Groq AI Brain & Whisper STT
    GROQ_API_KEY: str = Field(default="")
    GROQ_MODEL: str = Field(default="openai/gpt-oss-120b")
    GROQ_VISION_MODEL: str = Field(default="qwen/qwen3.8-27b")
    GROQ_STT_MODEL: str = Field(default="whisper-large-v3")

    # Fish Audio Voice
    FISH_AUDIO_API_KEY: str = Field(default="")
    FISH_AUDIO_VOICE_ID: str = Field(default="5bbd039a382c483fa5f6a1fed89d0b2c")
    FISH_AUDIO_MODEL: str = Field(default="s3-pro")
    FISH_AUDIO_ENDPOINT: str = Field(default="https://api.fish.audio/v1/tts")

    # Server & Security
    FRIDAY_HOST: str = Field(default="127.0.0.1")
    FRIDAY_PORT: int = Field(default=8000)
    FRIDAY_ADMIN_PIN: str = Field(default="")
    FRIDAY_LOG_LEVEL: str = Field(default="INFO")

    # Voice & Playback Preferences
    TTS_SPEED: float = Field(default=1.0)
    TTS_VOLUME: float = Field(default=0.9)
    TTS_ENABLED: bool = Field(default=True)
    VOICE_MODE: str = Field(default="wake_word")  # wake_word | continuous | push_to_talk | text_only
    SCREEN_AWARENESS_AUTHORIZED: bool = Field(default=True)

    @property
    def data_dir(self) -> Path:
        path = BACKEND_DIR / "data"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def audio_cache_dir(self) -> Path:
        path = self.data_dir / "audio_cache"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def screenshots_dir(self) -> Path:
        path = self.data_dir / "screenshots"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def logs_dir(self) -> Path:
        path = self.data_dir / "logs"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def db_path(self) -> Path:
        return self.data_dir / "friday.db"


settings = Settings()


def is_real_key(value: Optional[str]) -> bool:
    """Return True if an API key is populated with a non-placeholder secret."""
    if not value:
        return False
    stripped = value.strip()
    if not stripped:
        return False
    placeholders = (
        "YOUR_NEW_GROQ_API_KEY",
        "YOUR_NEW_FISH_AUDIO_API_KEY",
        "your_",
        "placeholder",
        "changeme",
    )
    return not any(stripped.lower().startswith(p.lower()) for p in placeholders)


def mask_secret(value: Optional[str]) -> str:
    """Mask an API key for safe display without exposing the full credential."""
    if not is_real_key(value):
        return "Not configured"
    assert value is not None
    v = value.strip()
    if len(v) <= 8:
        return "*" * len(v)
    return f"{v[:4]}{'*' * max(4, len(v) - 8)}{v[-4:]}"


def update_env_setting(key: str, value: str) -> None:
    """Persist an updated configuration value to backend/.env and in-memory settings."""
    if not ENV_FILE_PATH.exists():
        ENV_FILE_PATH.write_text("", encoding="utf-8")
    set_key(str(ENV_FILE_PATH), key, value)
    os.environ[key] = value
    if hasattr(settings, key):
        setattr(settings, key, value)


class SecretMaskingFilter(logging.Filter):
    """Ensure API keys never leak into log files or console output."""

    _KEY_PATTERNS = [
        re.compile(r"nvapi-[A-Za-z0-9\-_]{16,}"),
        re.compile(r"gsk_[A-Za-z0-9]{16,}"),
        re.compile(r"sk-fish-[A-Za-z0-9\-_]{12,}"),
        re.compile(r"Bearer\s+[A-Za-z0-9\-_\.]{12,}", re.IGNORECASE),
    ]

    def filter(self, record: logging.LogRecord) -> bool:
        msg = str(record.getMessage())
        for secret in (settings.NVIDIA_API_KEY, settings.GROQ_API_KEY, settings.FISH_AUDIO_API_KEY, settings.FRIDAY_ADMIN_PIN):
            if is_real_key(secret) and secret in msg:
                msg = msg.replace(secret, "[REDACTED]")
        for pat in self._KEY_PATTERNS:
            msg = pat.sub("[REDACTED_TOKEN]", msg)
        record.msg = msg
        record.args = ()
        return True


def configure_logging() -> logging.Logger:
    """Configure console + rotating file logging with secret redaction."""
    logger = logging.getLogger("friday")
    if logger.handlers:
        return logger

    level = getattr(logging, settings.FRIDAY_LOG_LEVEL.upper(), logging.INFO)
    logger.setLevel(level)

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    secret_filter = SecretMaskingFilter()

    if sys.stderr is not None:
        console_handler = logging.StreamHandler()
        console_handler.setLevel(level)
        console_handler.setFormatter(formatter)
        console_handler.addFilter(secret_filter)
        logger.addHandler(console_handler)

    file_handler = logging.FileHandler(settings.logs_dir / "friday.log", encoding="utf-8")
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)
    file_handler.addFilter(secret_filter)
    logger.addHandler(file_handler)

    return logger


logger = configure_logging()
