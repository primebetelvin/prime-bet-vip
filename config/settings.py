import os
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import field_validator

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    bot_token: str = "dummy"
    channel_id: int = 0
    database_url: str = "sqlite+aiosqlite:///./primebet.db"
    support_username: str = "support"
    payment_card: str = ""
    payment_cardholder: str = ""
    timezone: str = "Asia/Baku"
    web_admin_username: str = "admin"
    web_admin_password_hash: str = ""
    app_secret_key: str = "dev-secret-change-me-32-chars-long!!"
    web_port: int = 8080
    invite_link_expire_hours: int = 48
    price_azn: float = 50
    subscription_days: int = 30

    @field_validator("database_url", mode="before")
    @classmethod
    def fix_db(cls, v):
        if isinstance(v, str):
            if v.startswith("postgresql://"):
                return v.replace("postgresql://", "postgresql+asyncpg://", 1)
            if v.startswith("postgres://"):
                return v.replace("postgres://", "postgresql+asyncpg://", 1)
        return v

    @property
    def admin_ids(self) -> list[int]:
        raw = os.getenv("ADMIN_IDS", "")
        return [int(x.strip()) for x in raw.split(",") if x.strip()]

@lru_cache
def get_settings() -> Settings:
    s = Settings()
    port = os.getenv("PORT")
    if port:
        try:
            object.__setattr__(s, "web_port", int(port))
        except Exception:
            pass
    return s

settings = get_settings()
