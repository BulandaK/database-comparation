"""Ustawienia połączeń i ścieżek. Wartości można nadpisać zmiennymi środowiskowymi lub plikiem .env."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
CATALOG_DIR = ROOT / "catalogs"
RESULTS_DIR = ROOT / "results"


def _load_dotenv() -> None:
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


_load_dotenv()


def _env(name: str, default: str) -> str:
    return os.environ.get(f"CARDBENCH_{name}", default)


@dataclass(frozen=True)
class PostgresConfig:
    host: str = field(default_factory=lambda: _env("PG_HOST", "localhost"))
    port: int = field(default_factory=lambda: int(_env("PG_PORT", "5433")))
    user: str = field(default_factory=lambda: _env("PG_USER", "cardbench"))
    password: str = field(default_factory=lambda: _env("PG_PASSWORD", "cardbench"))
    database: str = field(default_factory=lambda: _env("PG_DB", "cardbench"))

    def dsn(self, database: str | None = None) -> str:
        db = database or self.database
        return f"host={self.host} port={self.port} user={self.user} password={self.password} dbname={db}"


@dataclass(frozen=True)
class RedisConfig:
    url: str = field(default_factory=lambda: _env("REDIS_URL", "redis://localhost:6379/0"))
