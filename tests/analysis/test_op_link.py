import pandas as pd

from analysis import op_link as O
from analysis.build import make_spots


def _m(rows):
    return pd.DataFrame(rows, columns=["prmt_no", "bssh_nm", "industry", "gu", "chng_dt", "reason", "kind"])


def test_same_day_counts_once_and_sure_vs_guess():
    m = _m([
        ["20150000001", "가게", "일반음식점", "강남구", "20180101", "변경민원", "rep"],
        ["20150000001", "가게", "일반음식점", "강남구", "20180101", "변경민원", "rep"],   # 중복 행
        ["20150000001", "가게", "일반음식점", "강남구", "20180101", "변경민원", "name"],  # 같은 날 상호 변경 -> 확실
        ["20150000001", "가게", "일반음식점", "강남구", "20190601", "변경민원", "rep"],   # 대표자만 -> 추정
        ["20150000001", "가게", "일반음식점", "강남구", "20190601", "초기자료등록", "rep"],  # 이관 기록은 안 셈
        ["20150000001", "가게", "일반음식점", "강남구", "20200101", "변경민원", "address"],  # 대표자 아님
    ])
    r = O.replacements(m)
    assert len(r) == 2
    assert r.sort_values("dt")["sure"].tolist() == [True, False]


def test_succession_reason_counts_and_is_sure():
    m = _m([
        ["20150000002", "가게", "일반음식점", "강남구", "20180101", "변경민원(지위승계 : 양도.양수)", "rep"],  # 지위승계만 = 확실 1회
        ["20150000002", "가게", "일반음식점", "강남구", "20190101", "변경민원(지위승계 : 양도.양수)", "rep"],
        ["20150000002", "가게", "일반음식점", "강남구", "20190101", "변경민원", "rep"],  # 같은 날 합쳐 1회
        ["20150000002", "가게", "일반음식점", "강남구", "20200101", "변경민원", "rep"],  # 추정
        ["20150000002", "가게", "일반음식점", "강남구", "20210101", "신규민원", "rep"],  # 안 셈
    ])
    r = O.replacements(m).sort_values("dt")
    assert len(r) == 3
    assert r["sure"].tolist() == [True, True, False]


def test_tenure_only_with_three_or_more():
    d = pd.to_datetime(["2018-01-01", "2018-06-01"])
    assert O.tenure_bin(d) is None
    assert O.tenure_bin(pd.to_datetime(["2018-01-01", "2018-06-01", "2018-12-01"])) == "lt1y"
    assert O.tenure_bin(pd.to_datetime(["2015-01-01", "2017-01-01", "2019-01-01"])) == "1to3y"
    assert O.tenure_bin(pd.to_datetime(["2010-01-01", "2014-01-01", "2018-01-01"])) == "ge3y"


def _ours(rows):
    return pd.DataFrame(rows, columns=["관리번호", "사업장명", "sec", "gu", "nname", "year", "open"])


def _theirs(rows):
    return pd.DataFrame(rows, columns=["prmt_no", "bssh_nm", "gu", "sec", "nname", "year"])


def test_link_only_one_to_one():
    ours = _ours([["A", "x", "일반", "강남구", "가가", 2015, pd.Timestamp("2015-03-01")],
                  ["B", "x", "일반", "강남구", "나나", 2015, pd.Timestamp("2015-03-01")],
                  ["C", "x", "일반", "강남구", "나나", 2015, pd.Timestamp("2015-04-01")],   # 우리 쪽 다대일
                  ["D", "x", "일반", "강남구", "다다", 2015, pd.Timestamp("2015-03-01")],
                  ["E", "x", "일반", "강남구", "라라", 2015, pd.Timestamp("2015-03-01")]])
    th = _theirs([["P1", "가가", "강남구", "일반", "가가", 2015],
                  ["P2", "나나", "강남구", "일반", "나나", 2015],
                  ["P3", "다다", "강남구", "일반", "다다", 2015],
                  ["P4", "다다", "강남구", "일반", "다다", 2015]])                         # 식약처 쪽 일대다
    r = O.link(ours, th).set_index("관리번호")
    assert r.loc["A", "op_info"] == "matched" and r.loc["A", "prmt_no"] == "P1"
    assert r.loc["B", "op_info"] == "ambiguous" and pd.isna(r.loc["B", "prmt_no"])
    assert r.loc["D", "op_info"] == "ambiguous"
    assert r.loc["E", "op_info"] == "none"
    assert len(r) == 5


def test_norm_name():
    assert O.norm_name("(주) 맛있는 집(강남점)") == "맛있는집"
    assert O.norm_name("A&B Cafe") == "abcafe"
    assert O.norm_name("()") is None


def test_defaults_without_mfds_file(tmp_path):
    spots = pd.DataFrame({"is_open": [True, False]})
    out, info = O.add_operator_columns(spots, pd.DataFrame({"관리번호": ["a", "b"]}), pd.DataFrame(), tmp_path)
    assert info["mfds"] is False
    assert out["op_info"].tolist() == ["none", "none"]
    assert out["op_changes"].isna().all() and out["op_tenure_bin"].isna().all()


def test_spots_has_no_name_or_licence_columns(tmp_path):
    (tmp_path / "mfds_changes").mkdir()
    m = _m([["20150000001", "가가", "일반음식점", "강남구", "20180101", "변경민원", "rep"],
            ["20150000001", "가가", "일반음식점", "강남구", "20180101", "변경민원", "name"]])
    m.to_parquet(tmp_path / O.MFDS_FILE)
    raw = pd.DataFrame({"관리번호": ["A", "B"], "사업장명": ["가가", "가가"], "src": ["일반", "일반"],
                        "지번주소": ["서울특별시 강남구 가나동 1", "서울특별시 강남구 가나동 2"],
                        "open": pd.to_datetime(["2015-03-01", "2010-03-01"]), "closed": [False, True]})
    d = pd.DataFrame({"관리번호": ["A", "B"], "road_key": ["a", "b"], "jibun_key": ["a", "b"],
                      "floors": [[1], [1]], "area": [10, 10], "industry": ["한식", "한식"],
                      "open": raw["open"], "close": pd.to_datetime([None, "2012-01-01"]), "closed": [False, True]})
    spots, info = O.add_operator_columns(make_spots(d), d, raw, tmp_path)
    assert spots.loc[0, "op_info"] == "matched" and spots.loc[0, "op_changes"] == 1 and spots.loc[0, "op_changes_sure"] == 1
    assert spots.loc[1, "op_info"] == "none" and pd.isna(spots.loc[1, "op_changes"])  # 폐업은 대상 아님
    assert pd.isna(spots.loc[0, "op_tenure_bin"])  # 교체 1번이라 구간 없음
    banned = {"사업장명", "bssh_nm", "prmt_no", "chng_dt", "관리번호", "mfds_name"}
    assert not banned & set(spots.columns)
    assert list(spots.columns)[-7:] == O.OP_COLS


def test_tenure_seq_from_open_date_in_order():
    d = pd.to_datetime(["2005-01-01", "2005-06-01", "2007-01-01"])
    assert O.tenure_seq(pd.Timestamp("2000-01-01"), d) == "ge3y,lt1y,1to3y"
    assert O.tenure_seq(pd.Timestamp("2000-01-01"), []) is None
    assert O.tenure_seq(pd.Timestamp("2006-01-01"), pd.to_datetime(["2005-01-01"])) == "lt1y"  # before open -> 0


def test_short_share_by_industry():
    s = pd.DataFrame({"industry": ["한식", "한식", "카페"],
                      "op_tenures": ["lt1y,ge3y", "lt1y", None]})
    assert O.short_share(s) == {"한식": {"share": round(2 / 3, 4), "n": 3}}


def test_year_and_sure_seq():
    d = pd.to_datetime(["2005-03-01", "2003-01-01"])
    assert O.year_seq(pd.Timestamp("1997-09-23"), d) == "1997,2003,2005"
    r = pd.DataFrame({"dt": d, "sure": [False, True]})
    assert O.sure_seq(r) == "1,0"
    assert O.year_seq(pd.Timestamp("1997-09-23"), []) is None and O.sure_seq(None) is None
