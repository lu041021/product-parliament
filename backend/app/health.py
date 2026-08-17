from __future__ import annotations

import os

from .config import Settings
from .env_helpers import is_placeholder_api_key


def build_health_payload(settings: Settings) -> dict[str, object]:
    checks = {
        "api_key": bool(settings.api_key) and not is_placeholder_api_key(settings.api_key),
        "base_url": bool(settings.base_url),
        "model": bool(settings.model),
        "storage_writable": os.access(settings.storage_path.parent, os.W_OK),
    }
    if all(checks.values()):
        return {"status": "ok"}
    return {"status": "degraded", "checks": checks}
