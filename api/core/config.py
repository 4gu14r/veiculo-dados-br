from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    DATABASE_URL: str
    ENVIRONMENT: str = "production"
    CORS_ORIGINS: list[str] = ["*"]
    RATE_LIMIT_DEFAULT: str = "120/minute"
    DETAIL_REFRESH_DAYS: int = 90
    MAX_EXISTING_REFRESH_PER_RUN: int = 250
    SCRAPER_REQUEST_DELAY: float = 1.5
    FICHACOMPLETA_SCRAPER_APPROVED: bool = False
    HTTP_CACHE_MAX_AGE_SECONDS: int = 60

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
