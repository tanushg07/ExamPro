"""Runtime configuration for ExamPro.

All settings are read from environment variables so the same image can run in
development, test, and production without code changes. See ``.env.example``
for the full list.
"""

from __future__ import annotations

import logging
import os
import secrets
from datetime import timedelta

logger = logging.getLogger(__name__)


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _resolve_secret_key() -> str:
    """Return the configured SECRET_KEY.

    In production a key must be supplied; otherwise sessions would be invalid
    across restarts and across worker processes. In development a random key
    is generated with a warning so local runs still work.
    """
    key = os.environ.get("SECRET_KEY")
    if key:
        return key
    if os.environ.get("APP_ENV", "development") == "production":
        raise RuntimeError("SECRET_KEY must be set when APP_ENV=production.")
    logger.warning(
        "SECRET_KEY not set; using a random key. Sessions will not survive restarts."
    )
    return secrets.token_hex(32)


class Config:
    APP_ENV = os.environ.get("APP_ENV", "development")

    # Security
    SECRET_KEY = _resolve_secret_key()

    # Database
    SQLALCHEMY_DATABASE_URI = (
        os.environ.get("DATABASE_URL") or "sqlite:///exampro_dev.db"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    if SQLALCHEMY_DATABASE_URI.startswith("sqlite"):
        SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
    else:
        SQLALCHEMY_ENGINE_OPTIONS = {
            "pool_size": int(os.environ.get("DB_POOL_SIZE", 10)),
            "pool_recycle": 3600,
            "pool_pre_ping": True,
        }

    # Sessions and cookies
    PERMANENT_SESSION_LIFETIME = timedelta(hours=2)
    SESSION_COOKIE_SECURE = _env_bool("SESSION_COOKIE_SECURE", True)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = os.environ.get("SESSION_COOKIE_SAMESITE", "Lax")

    # CSRF
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = 3600

    # Mail
    MAIL_SERVER = os.environ.get("MAIL_SERVER")
    MAIL_PORT = int(os.environ.get("MAIL_PORT", 587))
    MAIL_USE_TLS = _env_bool("MAIL_USE_TLS", True)
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD")
    MAIL_DEFAULT_SENDER = os.environ.get("MAIL_DEFAULT_SENDER")

    # Background scheduler (deadline notifications). Enable in exactly one
    # process; with multiple gunicorn workers, run scripts/scheduler.py instead.
    ENABLE_SCHEDULER = _env_bool("ENABLE_SCHEDULER", True)

    # Application
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16 MB upload limit
    ITEMS_PER_PAGE = 10
