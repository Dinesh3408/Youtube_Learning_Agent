"""Application settings, read from environment variables and an optional .env file."""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Typed configuration. Secrets are never hardcoded; they come from the environment."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    # Secrets
    gemini_api_key: SecretStr = SecretStr("")
    youtube_api_key: SecretStr = SecretStr("")

    # Model
    gemini_model: str = "gemini-3.8-flash"
    gemini_temperature: float = 0.3
    llm_max_retries: int = 3

    # Content limits
    max_videos: int = 5
    max_transcript_chars_per_video: int = 15000
    quiz_question_count: int = 10

    # HTTP / retry behaviour
    http_timeout_seconds: float = 15.0
    http_max_attempts: int = 3
    transcript_attempts_per_call: int = 2
    max_transcript_retries: int = 2
    retry_backoff_seconds: float = 1.0

    # Memory
    memory_path: Path = PROJECT_ROOT / "data" / "memory.json"
    memory_ttl_days: int = 7

    # Logging
    log_dir: Path = PROJECT_ROOT / "logs"
    log_level: str = "INFO"

    # LangSmith observability
    langsmith_tracing: bool = False
    langsmith_api_key: SecretStr = SecretStr("")
    langsmith_project: str = "youtube-learning-agent"
    langsmith_endpoint: str = "https://api.smith.langchain.com"

    @property
    def has_gemini_key(self) -> bool:
        return bool(self.gemini_api_key.get_secret_value().strip())

    @property
    def has_youtube_key(self) -> bool:
        return bool(self.youtube_api_key.get_secret_value().strip())

    def missing_keys(self) -> list[str]:
        missing = []
        if not self.has_gemini_key:
            missing.append("GEMINI_API_KEY")
        if not self.has_youtube_key:
            missing.append("YOUTUBE_API_KEY")
        return missing


@lru_cache
def get_settings() -> Settings:
    return Settings()
