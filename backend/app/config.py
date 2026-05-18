from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    app_name: str = "ViceMe"
    environment: str = "local"
    database_url: str = "sqlite:///./viceme.db"
    llm_provider: str = "ollama"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b"
    voice_provider: str = "mock"
    openai_api_key: str | None = None
    openai_model: str = "gpt-5-mini"
    deepseek_api_key: str | None = None
    deepseek_model: str = "deepseek-chat"
    claude_api_key: str | None = None
    claude_model: str = "claude-3-5-sonnet-latest"
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-1.5-flash"
    whisper_model: str = "whisper-1"
    chroma_path: str = "./data/chroma"
    google_client_id: str | None = None
    google_client_secret: str | None = None
    google_redirect_uri: str = "http://localhost:8000/calendar/callback"
    google_calendar_id: str = "primary"
    google_holiday_calendar_id: str = "en.kazakhstani#holiday@group.v.calendar.google.com"
    autonomous_scheduler_enabled: bool = False
    autonomous_scheduler_user_ids: str = "demo-user"
    autonomous_scheduler_timezone: str = "Asia/Qyzylorda"

    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", ".env"),
        env_file_encoding="utf-8",
    )

    @property
    def project_root(self) -> Path:
        return REPO_ROOT

    @property
    def scheduler_user_ids(self) -> list[str]:
        return [item.strip() for item in self.autonomous_scheduler_user_ids.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
