"""PreToolUse security hook (docs/기획서.md 5.3, 5.6).

Blocks (exit 2) tool calls that would read/write secret files, edit the locked
security config, or bypass git protections. Paths are compared after
lowercasing and unifying separators. False positives are accepted.
Fails closed: if the payload cannot be parsed, the call is blocked.
"""
import json
import re
import sys

SECRET_PATH = [
    (re.compile(r"(^|/)\.env$"), ".env"),
    (re.compile(r"(^|/)\.env\.(?!example$)[^/]+$"), ".env.*"),
    (re.compile(r"(^|/)secrets\.toml$"), "secrets.toml"),
    (re.compile(r"(^|/)secrets(/|$)"), "secrets/"),
    (re.compile(r"(^|/)\.ssh(/|$)"), "~/.ssh"),
    (re.compile(r"(^|/)\.aws(/|$)"), "~/.aws"),
]
LOCKED_WRITE = [
    (re.compile(r"(^|/)\.claude/settings[^/]*\.json$"), ".claude/settings*.json"),
    (re.compile(r"(^|/)hooks/"), "hooks/"),
    (re.compile(r"(^|/)scripts/check_keys\.py$"), "scripts/check_keys.py"),
]
GLOB_SECRET = re.compile(r"\.env(?!\.example)|secrets|\.ssh|\.aws")
CMD_RULES = [
    (re.compile(r"\.env(?![\w.])|\.env\.(?!example\b)\w+"), ".env token"),
    (re.compile(r"secrets(\.toml|[/\\])"), "secrets path"),
    (re.compile(r"[/\\~]\.ssh\b|[/\\~]\.aws\b"), "~/.ssh or ~/.aws"),
    (re.compile(r"\bgit\b[^\n;&|]*\bpush\b"), "git push (user pushes manually)"),
    (re.compile(r"\bgit\b[^\n;&|]*\badd\b[^\n;&|]*(\s-f\b|--force)"), "git add -f"),
    (re.compile(r"--no-verify"), "--no-verify"),
    (re.compile(r"core\.hookspath"), "core.hooksPath change"),
    (re.compile(r"\.claude[/\\]settings|disableallhooks"), "Claude settings"),
    (re.compile(r"hooks[/\\](guard\.py|pre-commit|precommit_check\.py)"), "security hook files"),
    (re.compile(r"scripts[/\\]check_keys\.py"), "check_keys.py"),
]
PATH_KEYS = ("file_path", "path", "notebook_path")


def norm(p: str) -> str:
    return p.replace("\\", "/").lower().rstrip("/")


def block(reason: str) -> None:
    sys.stderr.write(f"Blocked by security hook: {reason}. See docs/기획서.md 5.6.\n")
    sys.exit(2)


def main() -> None:
    try:
        data = json.loads(sys.stdin.read() or "{}")
        tool = data.get("tool_name", "")
        inp = data.get("tool_input") or {}
    except Exception:
        block("unreadable hook payload")
        return

    if tool in ("Bash", "PowerShell"):
        cmd = str(inp.get("command", "")).lower()
        for rx, why in CMD_RULES:
            if rx.search(cmd):
                block(why)
        return

    paths = [norm(str(inp[k])) for k in PATH_KEYS if inp.get(k)]
    for p in paths:
        for rx, why in SECRET_PATH:
            if rx.search(p):
                block(why)
    if tool in ("Edit", "Write", "NotebookEdit", "MultiEdit"):
        for p in paths:
            for rx, why in LOCKED_WRITE:
                if rx.search(p):
                    block(f"{why} is locked; edit it yourself")
    if tool in ("Glob", "Grep"):
        for k in ("pattern", "glob"):
            v = inp.get(k)
            if v and (tool == "Glob" or k == "glob") and GLOB_SECRET.search(norm(str(v))):
                block("secret file pattern")


if __name__ == "__main__":
    main()
