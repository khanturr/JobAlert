from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _bool_env(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True, slots=True)
class Settings:
    database_path: Path
    seed_companies_path: Path
    poll_interval_seconds: int
    request_timeout_seconds: float
    user_agent: str
    openai_api_key: str | None
    openai_model: str
    llm_score_threshold: int
    llm_enabled: bool
    telegram_bot_token: str | None
    telegram_chat_id: str | None
    notify_enabled: bool
    max_description_chars: int
    only_notify_if_posted_within_hours: int | None
    max_required_years_experience: int | None
    us_only_locations: bool


def load_dotenv(path: Path | None = None) -> None:
    env_path = path or Path(os.getenv("JOB_MONITOR_ENV_FILE", PROJECT_ROOT / ".env"))
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = _clean_env_value(value.strip())
        if key and key not in os.environ:
            os.environ[key] = value


def load_settings(env_file: Path | None = None) -> Settings:
    load_dotenv(env_file)
    package_dir = Path(__file__).resolve().parent
    return Settings(
        database_path=Path(os.getenv("JOB_MONITOR_DB", package_dir / "jobs.sqlite3")),
        seed_companies_path=Path(
            os.getenv("JOB_MONITOR_SEED_CSV", package_dir / "seed_companies.csv")
        ),
        poll_interval_seconds=int(os.getenv("POLL_INTERVAL_SECONDS", "3600")),
        request_timeout_seconds=float(os.getenv("REQUEST_TIMEOUT_SECONDS", "20")),
        user_agent=os.getenv(
            "JOB_MONITOR_USER_AGENT",
            "NewGradRoleTracker/0.1 (+https://example.com; respectful job monitor)",
        ),
        openai_api_key=os.getenv("OPENAI_API_KEY"),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
        llm_score_threshold=int(os.getenv("LLM_SCORE_THRESHOLD", "4")),
        llm_enabled=_bool_env("LLM_ENABLED", True),
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN"),
        telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID"),
        notify_enabled=_bool_env("NOTIFY_ENABLED", True),
        max_description_chars=int(os.getenv("MAX_DESCRIPTION_CHARS", "3000")),
        only_notify_if_posted_within_hours=_optional_int_env(
            "ONLY_NOTIFY_IF_POSTED_WITHIN_HOURS"
        ),
        max_required_years_experience=_optional_int_env("MAX_REQUIRED_YEARS_EXPERIENCE"),
        us_only_locations=_bool_env("US_ONLY_LOCATIONS", False),
    )


def _clean_env_value(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


def _optional_int_env(name: str) -> int | None:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return None
    parsed = int(value)
    return parsed if parsed > 0 else None
