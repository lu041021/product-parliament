from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path


def mask_api_key(key: str) -> str:
    if not key or len(key) < 8:
        return "sk-...****"
    return f"{key[:3]}...{key[-4:]}"


def is_placeholder_api_key(key: str | None) -> bool:
    if not key:
        return True
    placeholder_patterns = [
        "your-api-key",
        "your_api_key",
        "sk-xxxx",
        "sk-your",
        "placeholder",
        "changeme",
        "todo",
        "<api",
        "api-key-here",
    ]
    lower = key.lower().strip()
    return any(p in lower for p in placeholder_patterns)


def read_env_file(path: Path) -> list[str]:
    if not path.exists():
        return []
    return path.read_text(encoding="utf-8").splitlines(keepends=True)


def update_env_file(path: Path, updates: dict[str, str]) -> None:
    lines = read_env_file(path)
    remaining = dict(updates)
    new_lines: list[str] = []

    for line in lines:
        stripped = line.rstrip("\r\n")
        match = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*=", stripped)
        if match:
            key = match.group(1)
            if key in remaining:
                new_lines.append(f"{key}={remaining.pop(key)}\n")
                continue
        new_lines.append(line if line.endswith("\n") else line + "\n")

    for key, value in remaining.items():
        new_lines.append(f"{key}={value}\n")

    _atomic_write(path, "".join(new_lines))


def _atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise
