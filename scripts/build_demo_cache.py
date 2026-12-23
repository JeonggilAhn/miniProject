"""Build demo address cache: python scripts/build_demo_cache.py --addresses data/demo_addresses.txt

One address per line (file under data/, not committed). Calls Kakao once per address and stores only
Location-derived values to data/processed/demo_cache/<sha256(normalized address)[:16]>.json.
Needs KAKAO_REST_KEY (loaded via core.load_runtime_keys). Prints codes only, never addresses or keys.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core import GeocodeError, demo_cache, load_runtime_keys  # noqa: E402
from core.geocode import geocode_live  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--addresses", required=True, help="주소 한 줄씩 담은 파일(data/ 아래)")
    args = ap.parse_args(argv)

    path = Path(args.addresses).resolve()
    data_root = (ROOT / "data").resolve()
    if data_root not in path.parents:
        print("오류: 주소 파일은 data/ 아래에 두세요.", file=sys.stderr)
        return 2
    if not path.is_file():
        print("오류: 주소 파일이 없습니다.", file=sys.stderr)
        return 2
    lines = [demo_cache.normalize_address(x) for x in path.read_text(encoding="utf-8-sig").splitlines()]
    addresses = [x for x in lines if x and not x.startswith("#")]
    if not addresses:
        print("오류: 주소가 없습니다.", file=sys.stderr)
        return 2
    if len(addresses) > 5:
        print("오류: 데모 캐시는 5건까지입니다.", file=sys.stderr)
        return 2

    load_runtime_keys()
    ok = 0
    for i, addr in enumerate(addresses, 1):
        try:
            loc = geocode_live(addr)
            p = demo_cache.save(addr, loc)
            print(f"{i}: 저장 {p.name}")
            ok += 1
        except GeocodeError as exc:
            print(f"{i}: 실패 {exc.code}")
    print(f"{ok}/{len(addresses)}건 저장")
    return 0 if ok == len(addresses) else 3


if __name__ == "__main__":
    sys.exit(main())
