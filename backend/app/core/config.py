from functools import lru_cache
from typing import List
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "PARKFLOW"
    APP_ENV: str = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"

    SECRET_KEY: str = "dev-secret-key-change-in-production-64-chars-minimum-entropy"
    QR_HMAC_SECRET: str = "dev-qr-hmac-secret-change-in-production-64-chars-minimum"

    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    ALLOWED_ORIGINS: str = "http://localhost:5173,http://localhost:3000,http://localhost"

    DATABASE_URL: str = "sqlite+aiosqlite:///./parkflow_dev.db"
    SYNC_DATABASE_URL: str = "sqlite:///./parkflow_dev.db"

    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/2"

    DEFAULT_HOLD_TTL_MINUTES: int = 10
    DEFAULT_GRACE_PERIOD_MINUTES: int = 15
    DEFAULT_NO_SHOW_MINUTES: int = 60

    SSLCOMMERZ_STORE_ID: str = ""
    SSLCOMMERZ_STORE_PASSWD: str = ""
    SSLCOMMERZ_SANDBOX: bool = True
    SSLCOMMERZ_MOCK_MODE: bool = True
    PAYMENT_CALLBACK_BASE_URL: str = "http://localhost:8000/api/v1/payments/sslcommerz"
    FRONTEND_BASE_URL: str = "http://localhost:5173"

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]

    @model_validator(mode="after")
    def validate_production_secrets(self) -> "Settings":
        if self.APP_ENV.lower() == "production":
            if self.SECRET_KEY.startswith("dev-") or len(self.SECRET_KEY) < 32:
                raise ValueError("Production SECRET_KEY must be a strong non-default secret (>= 32 chars)")
            if self.QR_HMAC_SECRET.startswith("dev-") or len(self.QR_HMAC_SECRET) < 32:
                raise ValueError("Production QR_HMAC_SECRET must be a strong non-default secret (>= 32 chars)")
            if self.DEBUG:
                raise ValueError("DEBUG must be false in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
