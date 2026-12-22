"""Load only the runtime API keys from the project key file (docs/기획서.md 5.6).

Reads exactly KAKAO_REST_KEY and GROQ_API_KEY by name. Other entries (e.g. the
offline-only data.go.kr key) are never put into the process environment.
Existing environment values win. Values are never logged or returned.
"""
from __future__ import annotations

import os
from pathlib import Path

RUNTIME_KEYS = ("KAKAO_REST_KEY", "GROQ_API_KEY")
DEFAULT_FILE = Path(__file__).resolve().parent.parent / ".env"


def load_runtime_keys(path: Path | None = None) -> tuple[str, ...]:
    """Set missing runtime keys from the key file. Returns the names that were set."""
    p = Path(path) if path is not None else DEFAULT_FILE
    if not p.is_file():
        return ()
    loaded = []
    for line in p.read_text(encoding="utf-8-sig", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        name = name.strip().removeprefix("export ").strip()
        if name not in RUNTIME_KEYS or os.environ.get(name):
            continue
        value = value.strip().strip('"').strip("'")
        if value:
            os.environ.setdefault(name, value)
            loaded.append(name)
    return tuple(loaded)
