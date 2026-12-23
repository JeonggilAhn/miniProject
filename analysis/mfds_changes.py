"""Collect MFDS restaurant licence-change history (data.go.kr 15145167), Seoul rows only.

Offline only. Reads the key from os.environ["DATA_GO_KR_KEY"]; never prints it.
Never stores before/after contents: only a change kind (rep / name / address / area / other).
Representative names come masked from the API and are not kept.

Resumable: each page is saved under data/raw/mfds_changes/pages/, finished pages are skipped.

    python -m analysis.mfds_changes --limit-pages 3   # quick check
    python -m analysis.mfds_changes                   # full run, then merge
"""
from __future__ import annotations

import argparse
import logging
import math
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import unquote

import pandas as pd
import requests

URL = "https://apis.data.go.kr/1471000/FoodRstrtLcnsChgInfo01/getFoodRstrtLcnsChgInfo01"
ROOT = Path(__file__).resolve().parent.parent
PAGES = ROOT / "data" / "raw" / "mfds_changes" / "pages"
OUT = ROOT / "data" / "raw" / "mfds_changes" / "mfds_changes_seoul.parquet"
ROWS = 500
COLS = ["prmt_no", "bssh_nm", "industry", "gu", "chng_dt", "reason", "kind"]


class QuotaExceeded(Exception):
    pass


def _key() -> str:
    key = os.environ.get("DATA_GO_KR_KEY", "").strip()
    if not key:
        sys.exit("DATA_GO_KR_KEY missing in environment")
    return unquote(key) if "%" in key else key


def change_kind(bf, af) -> str:
    s = f"{bf or ''} {af or ''}"
    if "*" in s:
        return "rep"
    if re.search(r"㎡|m2|^\s*\d+(\.\d+)?\s+\d+(\.\d+)?\s*$", s):
        return "area"
    if re.search(r"(시|구|동|로|길)\s?\d", s):
        return "address"
    if s.strip():
        return "name"
    return "other"


def fetch(key: str, page: int, timeout: int = 120, tries: int = 4) -> tuple[int, list[dict]]:
    params = {"serviceKey": key, "pageNo": page, "numOfRows": ROWS, "type": "json"}
    last = None
    for attempt in range(tries):
        try:
            r = requests.get(URL, params=params, timeout=timeout)
            if "LIMITED_NUMBER_OF_SERVICE_REQUESTS" in r.text:
                raise QuotaExceeded()
            d = r.json()
            header = d.get("header") or {}
            code = str(header.get("resultCode", ""))
            if code == "22" or "LIMITED" in str(header.get("resultMsg", "")):
                raise QuotaExceeded()
            if code != "00":
                raise RuntimeError(f"resultCode {code}")
            body = d.get("body") or {}
            items = body.get("items") or []
            if isinstance(items, dict):
                items = items.get("item", [])
            return int(body.get("totalCount") or 0), [i.get("item", i) for i in items]
        except QuotaExceeded:
            raise
        except Exception as e:  # never print the URL (it carries the key)
            last = type(e).__name__
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"page {page} failed: {last}")


def to_frame(items: list[dict]) -> pd.DataFrame:
    rows = []
    for it in items:
        addr = str(it.get("BSN_LCTN_ADDR") or "")
        if not addr.startswith("서울"):
            continue
        m = re.search(r"서울특별시\s+(\S+구)", addr)
        rows.append({
            "prmt_no": str(it.get("PRMT_NO") or ""),
            "bssh_nm": str(it.get("BSSH_NM") or ""),
            "industry": str(it.get("INDUTY_CD_NM") or ""),
            "gu": m.group(1) if m else "",
            "chng_dt": str(it.get("CHNG_DT") or ""),
            "reason": str(it.get("CHNG_PRVNS") or ""),
            "kind": change_kind(it.get("CHNG_BF_CN"), it.get("CHNG_AF_CN")),
        })
    return pd.DataFrame(rows, columns=COLS)


def page_path(n: int) -> Path:
    return PAGES / f"page_{n:05d}.parquet"


def save_page(n: int, items: list[dict]) -> int:
    df = to_frame(items)
    tmp = page_path(n).with_suffix(".tmp")
    df.to_parquet(tmp, index=False)
    tmp.replace(page_path(n))
    return len(df)


def merge() -> None:
    files = sorted(PAGES.glob("page_*.parquet"))
    df = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True).drop_duplicates()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUT, index=False)
    print(f"merged {len(files)} pages -> {OUT.relative_to(ROOT)} ({len(df):,} Seoul rows, {df.prmt_no.nunique():,} licences)")
    print("kind:", df.kind.value_counts().to_dict())
    print("industry:", df.industry.value_counts().head(6).to_dict())


def _fingerprint(items: list[dict]) -> set[int]:
    # In-memory only: a hash per row so pages can be compared without storing contents.
    keys = ("PRMT_NO", "CHNG_DT", "CHNG_PRVNS", "CHNG_BF_CN", "CHNG_AF_CN", "BSN_LCTN_ADDR")
    return {hash(tuple(str(it.get(k) or "") for k in keys)) for it in items}


def verify(key: str, n: int, seed: int = 0) -> None:
    """Refetch n random pages twice: is paging stable, and does the saved Seoul page match?"""
    import random
    files = sorted(PAGES.glob("page_*.parquet"))
    pages = random.Random(seed).sample([int(f.stem[5:]) for f in files], n)
    stable = same_saved = 0
    overlap = []
    for p in pages:
        _, a = fetch(key, p)
        _, b = fetch(key, p)
        fa, fb = _fingerprint(a), _fingerprint(b)
        stable += fa == fb
        overlap.append(len(fa & fb) / max(len(fa), 1))
        saved = pd.read_parquet(page_path(p))
        now = to_frame(a)
        cmp = lambda d: sorted(map(tuple, d.astype(str).values.tolist()))
        same_saved += cmp(saved) == cmp(now)
    print(f"verify {n} pages: identical on back-to-back fetch {stable}/{n}, "
          f"mean row overlap {sum(overlap) / n:.3f}; saved Seoul rows still match {same_saved}/{n}")


INDUSTRY_NAMES = frozenset((
    "간이주점", "감성주점", "경양식", "과자점", "기타", "기타 휴게음식점", "김밥(도시락)", "까페", "냉면집", "다방",
    "떡카페", "라이브카페", "복어취급", "분식", "뷔페식", "식육(숯불구이)", "아이스크림", "외국음식전문점(인도,태국등)",
    "일반조리판매", "일식", "전통찻집", "정종/대포집/소주방", "중국식", "커피숍", "키즈카페", "탕류(보신용)",
    "통닭(치킨)", "패밀리레스트랑", "패스트푸드", "푸드트럭", "한식", "호프/통닭", "횟집"))


def probe_industry(key: str, n: int, seed: int = 0) -> None:
    """Fetch n random pages (all regions) and count changes whose before/after is an industry name.

    Prints counts and industry-name pairs only (category names, not personal data). Nothing is saved.
    """
    import random
    from collections import Counter
    t0 = time.time()
    print("probe: first call...", flush=True)
    total, _ = fetch(key, 1, timeout=30, tries=2)
    print(f"probe: first call ok {time.time() - t0:.1f}s, {total:,} rows", flush=True)
    pages = random.Random(seed).sample(range(1, math.ceil(total / ROWS) + 1), n)
    rows = hit = 0
    pairs, reasons = Counter(), Counter()
    for i, p in enumerate(pages, 1):
        try:
            _, items = fetch(key, p, timeout=30, tries=2)
        except Exception as e:
            print(f"  page {i}/{n} failed: {type(e).__name__}", flush=True)
            continue
        print(f"  page {i}/{n} ok ({time.time() - t0:.0f}s)", flush=True)
        for it in items:
            rows += 1
            bf, af = str(it.get("CHNG_BF_CN") or "").strip(), str(it.get("CHNG_AF_CN") or "").strip()
            if bf in INDUSTRY_NAMES or af in INDUSTRY_NAMES:
                hit += 1
                pairs[(bf if bf in INDUSTRY_NAMES else "?", af if af in INDUSTRY_NAMES else "?")] += 1
                reasons[str(it.get("CHNG_PRVNS") or "")[:10]] += 1
    print(f"probe {n} pages: {rows:,} rows, industry-name changes {hit:,} ({hit / max(rows, 1):.2%})")
    print("top pairs:", pairs.most_common(12))
    print("reasons:", reasons.most_common(5))


def main() -> int:
    for name in ("urllib3", "requests"):  # retry logs would carry the key-bearing URL
        logging.getLogger(name).setLevel(logging.ERROR)
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--limit-pages", type=int, default=0)
    ap.add_argument("--merge-only", action="store_true")
    ap.add_argument("--verify", type=int, default=0, help="refetch N random pages and compare")
    ap.add_argument("--probe-industry", type=int, default=0, help="count industry-name changes on N random pages")
    a = ap.parse_args()
    PAGES.mkdir(parents=True, exist_ok=True)
    if a.merge_only:
        merge()
        return 0

    key = _key()
    if a.verify:
        verify(key, a.verify)
        return 0
    if a.probe_industry:
        probe_industry(key, a.probe_industry)
        return 0
    t0 = time.time()
    total, first = fetch(key, 1)
    if not page_path(1).exists():
        save_page(1, first)
    n_pages = math.ceil(total / ROWS)
    last_page = min(n_pages, a.limit_pages) if a.limit_pages else n_pages
    todo = [p for p in range(2, last_page + 1) if not page_path(p).exists()]
    print(f"total {total:,} rows, {n_pages:,} pages; first call {time.time() - t0:.1f}s; to fetch {len(todo):,}", flush=True)

    done, seoul, failed = 0, 0, []
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = {ex.submit(fetch, key, p): p for p in todo}
        try:
            for f in as_completed(futs):
                p = futs[f]
                try:
                    _, items = f.result()
                    seoul += save_page(p, items)
                except QuotaExceeded:
                    print("daily quota exceeded: stop and rerun tomorrow (finished pages are kept)", flush=True)
                    ex.shutdown(wait=False, cancel_futures=True)
                    return 2
                except Exception as e:
                    failed.append(p)
                    print(f"  {e}", flush=True)
                done += 1
                if done % 100 == 0 or done == len(todo):
                    el = time.time() - t0
                    eta = el / done * (len(todo) - done)
                    print(f"  {done:,}/{len(todo):,} pages, Seoul rows +{seoul:,}, {el / 60:.1f} min, ETA {eta / 60:.0f} min", flush=True)
        except KeyboardInterrupt:
            ex.shutdown(wait=False, cancel_futures=True)
            print("interrupted: rerun to resume", flush=True)
            return 1

    if failed:
        print(f"{len(failed)} pages failed: rerun to retry them", flush=True)
        return 1
    if not a.limit_pages:
        merge()
    return 0


if __name__ == "__main__":
    sys.exit(main())
