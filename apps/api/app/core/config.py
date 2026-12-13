# apps/api/app/core/config.py
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+asyncpg://app:app@localhost:5432/fleet_db"
    redis_url: str = "redis://localhost:6379/0"


settings = Settings()