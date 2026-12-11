import os
from pathlib import Path
from functools import lru_cache
from typing import Any
from pydantic import model_validator
from pydantic_core import PydanticUndefined
from pydantic_settings import BaseSettings, SettingsConfigDict


APP_ROOT = Path(__file__).resolve().parents[2]  # Apping space stuff/
BACKEND_ROOT = Path(__file__).resolve().parents[1]  # backend/
MISSION_ROOT = APP_ROOT.parent.parent  # Mission Placements/


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(APP_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @model_validator(mode="before")
    @classmethod
    def _ignore_empty_env_defaults(cls, data: Any) -> Any:
        """Drop empty-string env vars so unset CI secrets fall back to field defaults."""
        if not isinstance(data, dict):
            return data
        cleaned = dict(data)
        for key, val in data.items():
            if isinstance(val, str) and not val.strip():
                field = cls.model_fields.get(key) or cls.model_fields.get(key.lower())
                if field and field.default is not PydanticUndefined and field.default not in (None, ""):
                    cleaned.pop(key, None)
        return cleaned

    app_name: str = "Global Career Radar"
    app_version: str = "1.0.0"

    # Security & Auth
    radar_auth_required: bool = False
    radar_secret_key: str = "global-career-radar-iitb-2027-local-secret-key"
    radar_admin_username: str = "vaibhav"
    radar_admin_password: str = "career-radar-2027"
    radar_cookie_secure: bool = False
    session_cookie_name: str = "gcr_session"
    session_max_age_seconds: int = 60 * 60 * 24 * 14  # 14 days

    # Database
    database_url: str = ""

    # Telegram
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    # Email SMTP
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 465
    smtp_user: str = ""
    smtp_password: str = ""
    email_from: str = ""
    email_to: str = "23b4224@iitb.ac.in"

    # Optional LLM API Keys
    gemini_api_key: str = ""
    openai_api_key: str = ""

    # Monitoring
    enable_scheduler: bool = True
    high_priority_interval_min: int = 10
    normal_priority_interval_min: int = 45
    secondary_feed_interval_min: int = 180
    dubai_finance_interval_min: int = 20
    default_notification_threshold: int = 70

    # Paths to existing read-only Mission Placements assets
    crm_db_path: str = str(APP_ROOT.parent / "crm" / "pipeline.db")
    whistler_excel_path: str = str(MISSION_ROOT / "Apping" / "Placement Prep" / "Whistler_Companies_Above_25LPA.xlsx")

    @property
    def resolved_database_url(self) -> str:
        if self.database_url.strip():
            url = self.database_url.strip()
            if url.startswith("postgres://"):
                url = url.replace("postgres://", "postgresql://", 1)
            return url
        data_dir = APP_ROOT / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{data_dir / 'career_radar.db'}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
