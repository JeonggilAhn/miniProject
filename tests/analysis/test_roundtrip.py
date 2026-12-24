import pandas as pd

from analysis.roundtrip import compare_keys, sample_addresses, summarize


def test_compare_keys_types():
    k = "가상구|예시로|12-0"
    assert compare_keys(k, k) == "match"
    assert compare_keys(k, "가상구|예시로|12-3") == "sub_no"
    assert compare_keys(k, "가상구|예시로|13-0") == "main_no"
    assert compare_keys(k, "가상구|예시로2길|12-0") == "name"
    assert compare_keys(k, "가나구|예시로|12-0") == "gu"
    assert compare_keys(k, "") == "no_theirs"
    assert compare_keys(None, k) == "no_ours"


def test_summarize():
    rows = [
        {"road_result": "match", "jibun_result": "match", "error": ""},
        {"road_result": "name", "jibun_result": "match", "error": ""},
        {"road_result": "", "jibun_result": "", "error": "not_found"},
        {"road_result": "sub_no", "jibun_result": "main_no", "error": ""},
    ]
    s = summarize(rows)
    assert (s["road_match"], s["jibun_match"], s["either_match"]) == (1, 2, 2)
    assert s["errors"] == {"not_found": 1}
    assert s["either_rate"] == 0.5


def test_sample_stratified_and_seeded():
    d = pd.DataFrame({"gu": ["가구"] * 60 + ["나구"] * 40, "road_key": ["x"] * 100,
                      "도로명주소": ["a"] * 100})
    a = sample_addresses(d, 10, 1)
    b = sample_addresses(d, 10, 1)
    assert len(a) == 10 and list(a.index) == list(b.index)
    assert (a["gu"] == "가구").sum() == 6
