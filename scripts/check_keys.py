"""Check that API keys in .env work. Prints only OK/FAIL, never the key values."""
import os
import sys
from pathlib import Path

import requests

sys.stdout.reconfigure(encoding="utf-8")
ENV_PATH = Path(__file__).resolve().parent.parent / ".env"


def load_env(path: Path) -> None:
    if not path.exists():
        sys.exit(f".env not found: {path}")
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        os.environ.setdefault(name.strip(), value.strip().strip('"').strip("'"))


def mask(text: str, secrets: list[str]) -> str:
    for s in secrets:
        if s:
            text = text.replace(s, "***")
    return text[:200]


def check_data_go_kr(key: str) -> tuple[bool, str]:
    r = requests.get(
        "https://apis.data.go.kr/B553077/api/open/sdsc2/storeListInRadius",
        params={"serviceKey": key, "radius": 100, "cx": 126.9780, "cy": 37.5665,
                "type": "json", "numOfRows": 1, "pageNo": 1},
        timeout=15,
    )
    try:
        code = r.json()["header"]["resultCode"]
        return code == "00", f"HTTP {r.status_code}, resultCode {code}"
    except (ValueError, KeyError):
        return False, f"HTTP {r.status_code}, {r.text}"


def check_kakao(key: str) -> tuple[bool, str]:
    r = requests.get(
        "https://dapi.kakao.com/v2/local/search/address.json",
        params={"query": "서울 중구 세종대로 110"},
        headers={"Authorization": f"KakaoAK {key}"},
        timeout=15,
    )
    if r.ok:
        docs = r.json().get("documents", [])
        return bool(docs), f"HTTP {r.status_code}, 결과 {len(docs)}건"
    return False, f"HTTP {r.status_code}, {r.text}"


def check_groq(key: str) -> tuple[bool, str]:
    r = requests.get(
        "https://api.groq.com/openai/v1/models",
        headers={"Authorization": f"Bearer {key}"},
        timeout=15,
    )
    return r.ok, f"HTTP {r.status_code}" + ("" if r.ok else f", {r.text}")


CHECKS = [
    ("공공데이터포털 (상가정보)", "DATA_GO_KR_KEY", check_data_go_kr),
    ("카카오 로컬", "KAKAO_REST_KEY", check_kakao),
    ("Groq", "GROQ_API_KEY", check_groq),
]


def main() -> None:
    load_env(ENV_PATH)
    secrets = [os.environ.get(var, "") for _, var, _ in CHECKS]
    all_ok = True
    for label, var, fn in CHECKS:
        key = os.environ.get(var, "")
        if not key:
            print(f"[MISSING] {label}: .env에 {var} 없음")
            all_ok = False
            continue
        try:
            ok, detail = fn(key)
        except requests.RequestException as e:
            ok, detail = False, type(e).__name__
        all_ok &= ok
        print(f"[{'OK' if ok else 'FAIL'}] {label}: {mask(detail, secrets)}")
    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()
