import pandas as pd

from analysis.spot_check import floor_group, pick_sites, summarize, wilson, COLS, check_old_empty


def _site(gu, **flags):
    return {"gu": gu, "flags": {"동시영업": False, "층·호실다름": False, "반복폐업": False, **flags}}


def test_floor_group():
    assert [floor_group(x) for x in (1, -1, 2, 5)] == ["1층", "지하", "2층 이상", "2층 이상"]


def test_pick_priority_and_quota():
    sites = [_site("A", 반복폐업=True, 동시영업=True), _site("B", 동시영업=True), _site("C", 동시영업=True)]
    p = pick_sites(sites, {"동시영업": 1, "층·호실다름": 1, "반복폐업": 1})
    assert len(p["반복폐업"]) == 1 and p["반복폐업"][0]["gu"] == "A"   # 드문 층위 우선
    assert len(p["동시영업"]) == 1 and p["동시영업"][0]["gu"] == "B"
    assert p["층·호실다름"] == []                                       # 후보 없으면 모자란 채로


def test_pick_gu_cap():
    sites = [_site("A", 동시영업=True)] * 3 + [_site("B", 동시영업=True)]
    p = pick_sites(sites, {"동시영업": 3}, per_gu=2)
    assert [x["gu"] for x in p["동시영업"]] == ["A", "A", "B"]


def test_wilson():
    lo, hi = wilson(26, 30)
    assert 0.70 < lo < 0.72 and 0.93 < hi < 0.95
    assert wilson(0, 0)[0] != wilson(0, 0)[0]  # nan


def _ws(rows):
    d = pd.DataFrame(rows, columns=["표본층", "예비", "층그룹", "일치(호실)", "일치(층)", "판정불가"])
    return d


def test_summarize(tmp_path):
    rows = [("동시영업", "", "1층", "O", "X", ""), ("동시영업", "", "지하", "O", "O", ""),
            ("반복폐업", "", "1층", "", "", "O"),            # 판정불가 -> 예비로 대체
            ("반복폐업", "Y", "1층", "X", "X", ""),           # 예비 사용
            ("반복폐업", "Y", "1층", "O", "O", "")]           # 필요 없음(target=3)
    p = tmp_path / "w.csv"
    _ws(rows).to_csv(p, index=False, encoding="utf-8-sig")
    r = summarize(p, target=3)
    assert r["n_undetermined_main"] == 1 and r["n_reserve_used"] == 1 and r["n_valid"] == 3
    assert r["호실"]["k"] == 2 and r["호실"]["n"] == 3 and r["층"]["k"] == 1
    assert r["층그룹"]["1층"]["호실"] == (1, 2)


def test_check_old_empty(tmp_path):
    p = tmp_path / "o.csv"
    pd.DataFrame({"번호": [1], "일치여부": [""], "메모": [""]}).to_csv(p, index=False, encoding="utf-8-sig")
    assert check_old_empty(p)
    pd.DataFrame({"번호": [1], "일치여부": ["O"], "메모": [""]}).to_csv(p, index=False, encoding="utf-8-sig")
    assert not check_old_empty(p)
    assert "상호" not in COLS


def test_floor_minimum():
    from analysis.spot_check import split_main_reserve
    sites = [{**_site(f"G{i}", 동시영업=True), "fg": "1층"} for i in range(6)]
    sites += [{**_site(f"U{i}", 동시영업=True), "fg": "지하"} for i in range(3)]
    p = pick_sites(sites, {"동시영업": 5}, per_gu=2, floor_min={"지하": (2, 1)})
    mains, ress = split_main_reserve(p["동시영업"], 3)
    assert len(mains) == 3 and len(ress) == 2
    assert sum(x["fg"] == "지하" for x in mains) == 2 and sum(x["fg"] == "지하" for x in ress) == 1


def test_floor_minimum_short_supply():
    sites = [{**_site("A", 동시영업=True), "fg": "1층"} for _ in range(3)] + [{**_site("B", 반복폐업=True), "fg": "지하"}]
    p = pick_sites(sites, {"동시영업": 2, "반복폐업": 1}, per_gu=1, floor_min={"지하": (3, 1)})
    assert sum(x["fg"] == "지하" for v in p.values() for x in v) == 1   # 공급 부족이면 있는 만큼
