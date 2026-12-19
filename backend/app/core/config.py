import os
import secrets
from functools import lru_cache
from pathlib import Path
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _load_or_create_secret_key(db_path: str) -> str:
    key_file = Path(db_path).parent / ".secret_key"
    try:
        if key_file.exists():
            stored = key_file.read_text(encoding="utf-8").strip()
            if len(stored) >= 32:
                return stored
        key_file.parent.mkdir(parents=True, exist_ok=True)
        generated = secrets.token_hex(32)
        key_file.write_text(generated, encoding="utf-8")
        try:
            os.chmod(key_file, 0o600)
        except OSError:
            pass
        return generated
    except OSError:
        return secrets.token_hex(32)


class Settings(BaseSettings):
    app_name: str = "LAN Scanner"
    app_env: str = "development"
    app_debug: bool = False

    db_path: str = "../data/final_scanner.duckdb"
    db_schema_path: str = "app/schema.sql"
    db_init_mode: str = "create"  # create | recreate
    duckdb_threads: int = 1
    duckdb_memory_limit: str = "1GB"
    duckdb_dns_memory_limit: str = "512MB"

    max_concurrent_scans: int = 4
    default_subnet: str = "192.168.1.0/24"

    # Auth settings
    secret_key: str = ""
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24 * 7  # 7 days

    # CORS settings (comma-separated origins)
    cors_origins: str = "http://localhost,http://localhost:5173,http://127.0.0.1,http://127.0.0.1:5173"

    # Assets settings
    assets_dir: str = "../data/assets"

    model_config = SettingsConfigDict(env_file=".env")

    @field_validator("secret_key", mode="after")
    @classmethod
    def ensure_secret_key(cls, v: str, info) -> str:
        if not v or v == "supersecretkey":
            db_path = info.data.get("db_path", "../data/final_scanner.duckdb")
            return _load_or_create_secret_key(db_path)
        return v

    def get_cors_origins(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
