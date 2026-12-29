"""Runtime configuration shared by the API and migration environment."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    database_url: str = "postgresql+psycopg2://postgres:postgres@localhost:5432/genai_stack"
    celery_broker_url: str = "redis://localhost:6379/0"
    environment: str = "development"
    log_level: str = "INFO"
    cors_origins_raw: str = "http://localhost:3000"
    upload_directory: str = "./uploads"
    storage_backend: str = "local"
    s3_bucket: str | None = None
    aws_region: str = "ap-south-1"
    max_file_size: int = 10 * 1024 * 1024
    max_document_pages: int = 200
    max_document_chunks: int = 500
    chunk_size: int = 1000
    chunk_overlap: int = 200
    secret_key: str | None = None
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    cookie_secure: bool = False
    cookie_samesite: str = "lax"
    cookie_domain: str | None = None
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.1-flash-lite"
    gemini_embedding_model: str = "gemini-embedding-001"
    sentry_dsn: str | None = None
    otel_exporter_otlp_endpoint: str | None = None

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins_raw.split(",") if origin.strip()]


settings = Settings()
