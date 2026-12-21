from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "TermLens API"
    app_version: str = "1.0.0"
    environment: str = "development"
    debug: bool = False

    # Security
    jwt_secret_key: str = "dev-insecure-change-me-in-production-termlens-secret-key"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24
    enable_demo_login: bool | None = None
    trust_proxy_headers: bool = False

    # Database (defaults to SQLite locally; Postgres in Docker/production)
    database_url: str = "sqlite:///./termlens.db"
    redis_url: str = ""

    # Object Storage (local disk by default; S3/MinIO when endpoint is set)
    s3_endpoint_url: str = ""
    s3_bucket: str = "termlens-agreements"
    s3_access_key: str = ""
    s3_secret_key: str = ""

    # File uploads
    upload_dir: str = "./uploads"
    max_upload_bytes: int = 15 * 1024 * 1024  # 15 MB

    # CORS
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Pluggable AI provider: "auto" | "gemini" | "openai" | "ollama" | "deterministic"
    ai_provider: str = "auto"
    ai_timeout_seconds: float = 30.0
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.1:8b"

    # Rate limiting (requests per minute per IP on auth/upload)
    rate_limit_auth_per_min: int = 30
    rate_limit_upload_per_min: int = 20

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def demo_login_enabled(self) -> bool:
        if self.enable_demo_login is not None:
            return self.enable_demo_login
        return self.environment.lower() != "production"

    def validate_runtime_settings(self) -> None:
        if self.environment.lower() == "production":
            insecure_defaults = {
                "dev-insecure-change-me-in-production-termlens-secret-key",
                "change-me-to-a-long-random-secret-in-prod",
                "replace-with-a-strong-random-secret-key",
            }
            if self.jwt_secret_key in insecure_defaults or len(self.jwt_secret_key) < 32:
                raise ValueError(
                    "JWT_SECRET_KEY must be set to a strong random secret (>= 32 chars) in production."
                )


@lru_cache
def get_settings() -> Settings:
    return Settings()
