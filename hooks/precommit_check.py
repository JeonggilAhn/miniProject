"""pre-commit check (docs/기획서.md 5.6).

Blocks a commit when staged files include secrets, data or model files, or
when staged content contains key-shaped strings or the actual key values from .env.
Prints only file paths and rule names, never key values.
"""
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote, unquote

BLOCKED_NAMES = [
    (re.compile(r"(^|/)\.env$|(^|/)\.env\.(?!example$)[^/]+$"), ".env file"),
    (re.compile(r"^data/"), "data/ (raw or processed data)"),
    (re.compile(r"\.joblib$"), "model file (*.joblib)"),
    (re.compile(r"\.parquet$"), "data file (*.parquet)"),
    (re.compile(r"(^|/)demo_cache/"), "demo cache"),
    (re.compile(r"(^|/)secrets\.toml$"), "secrets.toml"),
]
KEY_PATTERNS = [
    (re.compile(rb"gsk_[A-Za-z0-9]{20,}"), "Groq key pattern (gsk_)"),
    (re.compile(rb"KakaoAK\s+[0-9a-fA-F]{20,}"), "Kakao key pattern (KakaoAK)"),
    (re.compile(rb"serviceKey[\"']?\s*[:=]\s*[\"']?[A-Za-z0-9%+/=]{20,}"), "data.go.kr key pattern (serviceKey)"),
]


def git(*args: str) -> bytes:
    return subprocess.run(["git", *args], capture_output=True, check=True).stdout


def env_values(root: Path) -> list[bytes]:
    env = root / ".env"
    if not env.is_file():
        return []
    vals = []
    for line in env.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        v = line.split("=", 1)[1].strip().strip('"').strip("'")
        if len(v) >= 8:
             for form in {v, quote(v, safe=""), unquote(v)}:
                if len(form) >= 8:
                    vals.append(form.encode())
    return vals


def main() -> int:
    root = Path(git("rev-parse", "--show-toplevel").decode().strip())
    names = [n for n in git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z").decode().split("\0") if n]
    secrets = env_values(root)
    problems = []
    for name in names:
        posix = name.replace("\\", "/")
        for rx, why in BLOCKED_NAMES:
            if rx.search(posix.lower()):
                problems.append(f"{name}: {why}")
        try:
            blob = git("show", f":{name}")
        except subprocess.CalledProcessError:
            continue
        for rx, why in KEY_PATTERNS:
            if rx.search(blob):
                problems.append(f"{name}: {why}")
        if any(v in blob for v in secrets):
            problems.append(f"{name}: contains an actual key value from .env")
    if problems:
        sys.stderr.write("pre-commit blocked:\n" + "\n".join(f"  - {p}" for p in problems) + "\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
