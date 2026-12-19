from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "MEDIOPS"
    APP_ENV: str = "development"
    SECRET_KEY: str = "mediops-dev-secret-change-in-production-9f8e7d6c5b4a"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 720

    DATABASE_URL: str = "postgresql+psycopg2://mediops:mediops@localhost:5432/mediops"
    ALLOW_SQLITE_DEV_FALLBACK: bool = True
    SQLITE_DEV_PATH: str = "./mediops_dev.db"

    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.2"

    OPENROUTER_API_KEY: str = ""
    OPENROUTER_BASE_URL: str = "https://openrouter.ai/api/v1"
    OPENROUTER_MODEL: str = "openai/gpt-4o-mini"

    NEO4J_URI: str = "bolt://localhost:7687"
    NEO4J_USER: str = "neo4j"
    NEO4J_PASSWORD: str = "mediops123"

    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"
    UPLOAD_DIR: str = "../documents/uploads"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    BREVO_API_KEY: str = ""
    BREVO_SENDER_EMAIL: str = "anudeepnagula999@gmail.com"
    BREVO_SENDER_NAME: str = "MEDIOPS"
    OTP_EXPIRE_MINUTES: int = 10
    HOSPITAL_TIMEZONE: str = "Asia/Kolkata"

    model_config = SettingsConfigDict(
        env_file=str(Path(__file__).resolve().parent.parent / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def resolved_upload_dir(self) -> Path:
        base = Path(__file__).resolve().parent.parent
        path = (base / self.UPLOAD_DIR).resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache
def get_settings() -> Settings:
    return Settings()
