"""Load only the runtime API keys from the project key file (docs/기획서.md 5.6).

Reads exactly KAKAO_REST_KEY, GROQ_API_KEY and KAKAO_JS_KEY (browser map key) by name. Other entries (e.g. the
offline-only data.go.kr key) are never put into the process environment.
Existing environment values win. Values are never logged or returned.
"""
from __future__ import annotations

import os
from pathlib import Path

RUNTIME_KEYS = ("KAKAO_REST_KEY", "GROQ_API_KEY", "KAKAO_JS_KEY")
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


def map_js_key() -> str | None:
    """Kakao JavaScript key for the map widget, or None when unset/blank."""
    value = os.environ.get("KAKAO_JS_KEY", "").strip()
    return value or None
