from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    api_key: str | None
    base_url: str
    model: str
    timeout_seconds: float
    allowed_origins: tuple[str, ...]
    storage_path: Path
    runs_path: Path | None = None


_DEFAULT_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
)


def _split_origins(raw: str | None) -> tuple[str, ...]:
    if not raw:
        return _DEFAULT_ORIGINS
    parsed = tuple(origin.strip() for origin in raw.split(",") if origin.strip())
    # 值全为空白/逗号时 parsed 为空，若放行会在 main.py 触发 `or ["*"]` 回退成允许所有源
    return parsed or _DEFAULT_ORIGINS


def get_settings() -> Settings:
    project_root = Path(__file__).resolve().parents[2]
    default_storage_path = project_root / "backend" / "data" / "product_parliament.sqlite3"
    storage_path = Path(os.getenv("PRODUCT_PARLIAMENT_DB_PATH", str(default_storage_path)))
    default_runs_path = storage_path.parent.parent / "runs"
    return Settings(
        api_key=os.getenv("LLM_API_KEY"),
        base_url=os.getenv("LLM_BASE_URL", "https://api.openai.com/v1"),
        model=os.getenv("LLM_MODEL", "gpt-4o-mini"),
        timeout_seconds=float(os.getenv("LLM_TIMEOUT_SECONDS", "60")),
        allowed_origins=_split_origins(os.getenv("FRONTEND_ORIGINS")),
        storage_path=storage_path,
        runs_path=Path(os.getenv("PRODUCT_PARLIAMENT_RUNS_PATH", str(default_runs_path))),
    )
