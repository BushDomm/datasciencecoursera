"""Application configuration, loaded from environment variables (see .env.example)."""
import os
from pathlib import Path
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")


def _bool(name: str, default: bool) -> bool:
    val = os.environ.get(name)
    if val is None:
        return default
    return val.strip().lower() in ("1", "true", "yes", "on")


class Config:
    # Core
    DATA_DIR = Path(os.environ.get("DATA_DIR", "/data"))
    DB_PATH = Path(os.environ.get("DB_PATH", "")) if os.environ.get("DB_PATH") else None
    BASE_URL = os.environ.get("BASE_URL", "http://localhost:8000")

    # Safety: simulated orders until the user explicitly flips this off.
    DRY_RUN = _bool("DRY_RUN", True)

    # Web auth (single user)
    APP_PASSWORD = os.environ.get("APP_PASSWORD", "")
    SECRET_KEY = os.environ.get("SECRET_KEY", "")

    # Robinhood Agentic Trading MCP (official, OAuth — no password stored)
    RH_MCP_URL = os.environ.get("RH_MCP_URL", "https://agent.robinhood.com/mcp/trading")

    # Optional news/sentiment (free tier key from finnhub.io)
    FINNHUB_API_KEY = os.environ.get("FINNHUB_API_KEY", "")

    # Optional morning email
    SMTP_HOST = os.environ.get("SMTP_HOST", "")
    SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
    SMTP_USER = os.environ.get("SMTP_USER", "")
    SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
    EMAIL_TO = os.environ.get("EMAIL_TO", "")

    # Scheduler switches (useful for local dev)
    SCHEDULER_ENABLED = _bool("SCHEDULER_ENABLED", True)

    @classmethod
    def db_path(cls) -> Path:
        if cls.DB_PATH:
            return cls.DB_PATH
        cls.DATA_DIR.mkdir(parents=True, exist_ok=True)
        return cls.DATA_DIR / "trader.db"

    @classmethod
    def token_path(cls) -> Path:
        cls.DATA_DIR.mkdir(parents=True, exist_ok=True)
        return cls.DATA_DIR / "rh_tokens.json"

    @classmethod
    def validate(cls) -> list[str]:
        problems = []
        if not cls.APP_PASSWORD:
            problems.append("APP_PASSWORD is not set — the web UI cannot be secured.")
        if not cls.SECRET_KEY:
            problems.append("SECRET_KEY is not set — sessions cannot be signed.")
        return problems


config = Config
