import re
import shutil
from dataclasses import fields, is_dataclass
from pathlib import Path

import pytest

from core import apply_tier, render_report, run
from core import artifacts
from core.types import ArtifactError, Location, SiteQuery

LOC = Location("노원구|상계로|12-0", "노원구|상계동|100-1", "노원구", "11350600", "상계1동")
Q = SiteQuery("서울 노원구 가상로 12 비밀빌딩", 1, 30.0, "호프·치킨", False, "member")


def flat(obj, out=None):
    out = [] if out is None else out
    if is_dataclass(obj):
        for f in fields(obj):
            flat(getattr(obj, f.name), out)
    elif isinstance(obj, (tuple, list)):
        for x in obj:
            flat(x, out)
    elif isinstance(obj, dict):
        for v in obj.values():
            flat(v, out)
    else:
        out.append(obj)
    return out


def text_of(report):
    return "\n".join(l for s in report.sections for l in s.lines)


def test_run_dummy(art_env):
    r = run(Q, LOC)
    assert r.errors == () and r.tier == "member"
    assert r.history.level == "spot" and r.history.n_closed == 3 and r.history.has_open_business
    assert [q.rule for q in r.questions] == [1, 2, 3, 4]
    assert r.cohort.area_bin == "20~33" and not r.cohort.underground
    assert r.risk.grade in ("low", "mid", "high") and len(r.risk.factors) == 3
    assert r.sales.status == "ok" and r.sales.dong_name == "상계1동"


LOC_NO_TRDAR = Location("노원구|상계로|99-0", "노원구|상계동|100-1", "노원구", "11350600", "상계1동")  # 상권 밖


def test_sales_statuses(art_env):
    q = SiteQuery("x", 1, 30.0, "중국식", False, "member")
    assert run(q, LOC_NO_TRDAR).sales.status == "too_few"
    assert run(Q, Location(LOC_NO_TRDAR.road_key, LOC.jibun_key, "노원구", None, None)).sales.status == "unmapped"
    assert run(Q, Location(LOC_NO_TRDAR.road_key, LOC.jibun_key, "노원구", "99999999", None)).sales.status == "no_sales"


def test_apply_tier_guest_hides_and_numbers_same(art_env):
    full = run(Q, LOC)
    g = apply_tier(full, "guest")
    assert g.tier == "guest" and apply_tier(full, "member").tier == "member"
    assert g.cohort.survival is None and g.cohort.timing is None
    assert g.risk.factors is None and g.history.entries is None and g.sales is None
    assert len(g.questions) == 1 and g.questions[0] == full.questions[0]
    assert (g.cohort.n, g.cohort.rate_2y, g.cohort.overall_rate_2y) == \
        (full.cohort.n, full.cohort.rate_2y, full.cohort.overall_rate_2y)
    assert g.risk.grade == full.risk.grade and g.risk.divergence == full.risk.divergence
    h, f = g.history, full.history
    assert (h.level, h.n_closed, h.mean_months, h.baseline_months, h.since_year, h.has_open_business) == \
        (f.level, f.n_closed, f.mean_months, f.baseline_months, f.since_year, f.has_open_business)
    assert full.history.entries is not None  # input untouched (pure)
    with pytest.raises(ValueError):
        apply_tier(full, "root")


def test_report_member_vs_guest_and_demo(art_env):
    full = run(Q, LOC)
    m = render_report(apply_tier(full, "member"))
    g = render_report(apply_tier(full, "guest"))
    assert m.downloadable and not g.downloadable
    assert [s.key for s in m.sections] == ["cohort", "risk", "by_industry", "history", "questions", "sales",
                                           "links", "notice"]
    assert "by_industry" not in [s.key for s in g.sections]
    assert "sales" not in [s.key for s in g.sections]
    hist = next(s for s in m.sections if s.key == "history")
    assert "폐업 3곳" in hist.lines[0]
    assert any("운영자가 4번(확실 3번) 바뀌었습니다" in l for l in hist.lines[1:])
    assert any("구분하지 못합니다" in l for l in hist.lines[1:])
    assert "https://golmok.seoul.go.kr" in text_of(m) and "상계1동" in text_of(m)
    demo = text_of(render_report(apply_tier(full, "member"), True))
    assert "상계1동" not in demo and "노원구의 이 동" in demo
    assert "노원구 상계로, 1층" in demo


def test_guest_hidden_fields_exact(art_env):
    from dataclasses import replace
    full = run(Q, LOC)
    full = replace(full, history=replace(full.history, operator_sure=(True, False), n_operator_changes_sure=1,
                                         operator_years=(2010, 2015, 2020), n_operator_changes=2))
    g = apply_tier(full, "guest")

    def none_fields(obj):
        return {f.name for f in fields(obj) if getattr(obj, f.name) is None}

    for name in ("cohort", "risk", "history"):
        newly = none_fields(getattr(g, name)) - none_fields(getattr(full, name))
        expect = {"cohort": {"survival", "timing", "by_area", "by_industry"}, "risk": {"factors"},
                  "history": {"entries", "operator_sure", "n_operator_changes_sure"}}[name]
        # only fields that were populated in full can become newly hidden
        assert newly <= expect
        for f in expect:
            assert getattr(g, name).__dict__[f] is None
    assert full.history.operator_sure is not None
    for f in ("n_operator_changes", "operator_years", "operator_tenures",
              "operator_short_share", "open_industry"):
        assert getattr(g.history, f) == getattr(full.history, f)
    assert (g.cohort.rate_2y, g.risk.grade) == (full.cohort.rate_2y, full.risk.grade)
    assert g.sales is None and len(g.questions) == 1


def test_guest_report_minimal(art_env):
    full = run(Q, LOC)
    g = render_report(apply_tier(full, "guest"))
    keys = [s.key for s in g.sections]
    assert "sales" not in keys
    assert len(next(s for s in g.sections if s.key == "questions").lines) == 2  # 질문 1개 + 고정 안내
    assert len(next(s for s in g.sections if s.key == "history").lines) == 1
    assert not g.downloadable


def test_demo_address_no_lot_or_dong(art_env):
    full = run(Q, LOC)
    for tier in ("member", "guest"):
        demo = text_of(render_report(apply_tier(full, tier), True))
        assert "노원구 상계로, 1층" in demo
        assert "가상로 12" not in demo and "상계1동" not in demo and "상계동" not in demo
    assert "노원구의 이 동" in text_of(render_report(apply_tier(full, "member"), True))


def test_no_business_name_or_raw_address(art_env):
    full = run(Q, LOC)
    out = text_of(render_report(full)) + "\n".join(str(x) for x in flat(full)[3:])
    assert "비밀빌딩" not in out
    cols = set(artifacts.get_artifacts().spots.columns)
    assert cols.isdisjoint({"name", "biz_name", "상호", "address", "사업장명"})


def test_no_causal_phrases(art_env):
    out = text_of(render_report(run(Q, LOC)))
    for bad in ("계약하지 마세요", "줄어", "때문에 폐업"):
        assert bad not in out


def _broken_copy(src, tmp_path, monkeypatch, victim=None, remove=False):
    d = tmp_path / "d"
    shutil.copytree(src, d)
    if victim and remove:
        (d / victim).unlink()
    elif victim:
        (d / victim).write_bytes(b"tampered")
    monkeypatch.setenv("SITE_DATA_DIR", str(d))
    artifacts._cached.cache_clear()


def test_model_failure_partial(art_env, tmp_path, monkeypatch):
    _broken_copy(art_env, tmp_path, monkeypatch, "closure_model.joblib")
    r = run(Q, LOC)
    assert r.risk is None and "model_load_failed" in r.errors and r.cohort and r.history
    assert "위험 등급을 불러오지 못했습니다" in "".join(render_report(r).sections[1].lines)


def test_sales_failure_partial(art_env, tmp_path, monkeypatch):
    _broken_copy(art_env, tmp_path, monkeypatch, "sales_dong.parquet", remove=True)
    r = run(Q, LOC_NO_TRDAR)
    assert r.sales.status == "error" and r.risk is not None and "sales_load_failed" in r.errors


@pytest.mark.parametrize("victim", ["model_meta.json", "grade_cuts.json"])
def test_tampered_model_json_is_model_load_failed(art_env, tmp_path, monkeypatch, victim):
    import json
    m = json.loads((art_env / "manifest.json").read_text(encoding="utf-8"))
    assert victim in m["files"]
    _broken_copy(art_env, tmp_path, monkeypatch)
    p = tmp_path / "d" / victim
    p.write_text(p.read_text(encoding="utf-8") + " ", encoding="utf-8")  # valid JSON, hash differs
    a = artifacts.load_artifacts(tmp_path / "d")
    assert "model_load_failed" in a.errors and a.model is None


@pytest.mark.parametrize("victim", ["spots.parquet", "cohort_table.parquet"])
def test_core_artifact_failure_raises(art_env, tmp_path, monkeypatch, victim):
    _broken_copy(art_env, tmp_path, monkeypatch, victim)
    with pytest.raises(ArtifactError):
        run(Q, LOC)


def test_env_vars_whitelist():
    allowed = {"KAKAO_REST_KEY", "GROQ_API_KEY", "KAKAO_JS_KEY", "SITE_DATA_DIR", "GROQ_MODEL"}
    src = "\n".join(p.read_text(encoding="utf-8") for p in Path(artifacts.__file__).parent.glob("*.py"))
    names = set(re.findall(r"environ(?:\.get)?[\[\(]\s*[\"']([A-Za-z_]+)[\"']", src))
    names |= set(re.findall(r"getenv\(\s*[\"']([A-Za-z_]+)[\"']", src))
    assert names and names <= allowed
    assert "dotenv" not in src
    assert not re.search(r"dict\(os\.environ|environ\.(items|copy|update)", src)


def test_by_area_run_and_guest(art_env):
    r = run(Q, LOC)
    ba = r.cohort.by_area
    assert [a.area_bin for a in ba] == ["<20", "20~33", "33~50", "50~100", "100+"]
    assert sum(a.is_mine for a in ba) == 1 and ba[1].is_mine
    assert all((a.rate_2y is None) == (a.n < 30) for a in ba)
    assert apply_tier(r, "guest").cohort.by_area is None
    assert apply_tier(r, "member").cohort.by_area == ba


def test_by_area_small_empty_underground():
    import pandas as pd
    from core.cohort import build_by_area
    t = pd.DataFrame([
        {"industry": "한식", "area_bin": "<20", "underground": False, "n": 10, "rate_2y": 0.5},
        {"industry": "한식", "area_bin": "20~33", "underground": False, "n": 100, "rate_2y": 0.3},
        {"industry": "한식", "area_bin": "20~33", "underground": True, "n": 40, "rate_2y": 0.9}])
    a = build_by_area(t, "한식", 25.0, 1)
    assert [(x.n, x.rate_2y) for x in a] == [(10, None), (100, 0.3), (0, None), (0, None), (0, None)]
    assert a[1].is_mine
    u = build_by_area(t, "한식", 25.0, -1)
    assert u[1].rate_2y == 0.9 and u[0].n == 0


def test_by_industry_run_guest_report(art_env):
    r = run(Q, LOC)
    bi = r.cohort.by_industry
    from core.types import INDUSTRIES
    assert [x.industry for x in bi] == list(INDUSTRIES)
    assert [x.industry for x in bi if x.is_mine] == ["호프·치킨"]
    assert all((x.rate_2y is None) == (x.n < 30) for x in bi)
    assert apply_tier(r, "guest").cohort.by_industry is None
    assert apply_tier(r, "member").cohort.by_industry == bi
    sec = next(s for s in render_report(apply_tier(r, "member")).sections if s.key == "by_industry")
    assert sec.title == "같은 면적·지상/지하 업소의 업종별 과거 기록" and len(sec.lines) == 8
    assert sum("← 선택한 업종" in l for l in sec.lines) == 1
    assert sec.lines[-1].startswith("업종별 과거 2년 내 폐업률이며, 다른 업종을 골랐을 때의 예측이 아닙니다.")
    assert all(x.industry in l for x, l in zip(bi, sec.lines))
    assert "by_industry" not in [s.key for s in render_report(apply_tier(r, "guest")).sections]


def test_by_industry_small_and_sentences():
    import pandas as pd
    from core.cohort import build_by_industry
    from core.types import Cohort, IndustryRate
    from dataclasses import replace
    t = pd.DataFrame([
        {"industry": "한식", "area_bin": "20~33", "underground": False, "n": 1200, "rate_2y": 0.3},
        {"industry": "카페", "area_bin": "20~33", "underground": False, "n": 12, "rate_2y": 0.9},
        {"industry": "한식", "area_bin": "20~33", "underground": True, "n": 50, "rate_2y": 0.5}])
    a = build_by_industry(t, "한식", 25.0, 1)
    assert len(a) == 7 and a[0].industry == "한식" and a[0].n == 1200 and a[0].rate_2y == 0.3 and a[0].is_mine
    assert a[0].ci_lo < 0.3 < a[0].ci_hi and 0.27 < a[0].ci_lo and a[0].ci_hi < 0.33
    assert all(x.ci_lo is None and x.ci_hi is None for x in a if x.rate_2y is None)
    assert [(x.n, x.rate_2y) for x in a if x.industry == "카페"] == [(12, None)]
    assert [x.n for x in a if x.industry == "분식"] == [0]
    assert build_by_industry(t, "한식", 25.0, -1)[0].rate_2y == 0.5


def test_by_industry_report_sentences(art_env):
    r = run(Q, LOC)
    from core.types import IndustryRate
    ind = (IndustryRate("한식", 1234, 0.2351, True, 0.2123, 0.2594),
           IndustryRate("카페", 7, None, False), IndustryRate("분식", 2, None, False),
           IndustryRate("일식", 0, None, False))
    from dataclasses import replace
    r = replace(r, cohort=replace(r.cohort, by_industry=ind))
    sec = next(s for s in render_report(r).sections if s.key == "by_industry")
    assert sec.lines[0] == "한식 23.5% (1,234곳, 95% 구간 21~26%) ← 선택한 업종"
    assert sec.lines[1] == "카페 표본 부족 (7곳)"
    assert sec.lines[2] == "분식 3곳 미만" and sec.lines[3] == "일식 3곳 미만"
    assert "(2곳)" not in "".join(sec.lines) and "(0곳)" not in "".join(sec.lines)
    assert sec.lines[4] == ("업종별 과거 2년 내 폐업률이며, 다른 업종을 골랐을 때의 예측이 아닙니다. "
                            "구간이 겹치는 업종끼리는 차이가 있다고 보기 어렵습니다.")


def test_report_has_no_label(art_env):
    t = text_of(render_report(run(Q, LOC)))
    assert "업소 A" not in t and "업소 B" not in t


def test_sales_seoul_compare_and_few_stores():
    import pandas as pd
    from core import sales as sm
    from core.pipeline import seoul_compare
    df = pd.DataFrame({"dong_code": ["a", "b", "c", "d"], "dong_name": ["가", "나", "다", "라"],
                       "industry": ["일식"] * 4, "monthly_sales_per_store": [10e6, 20e6, 30e6, 40e6],
                       "min_stores": [4, 10, 10, 2], "period": ["2025Q3~2026Q2"] * 4})
    s = sm.lookup(df, "c", "다", "일식")
    assert s.status == "ok" and s.n_stores == 10 and s.seoul_median == 20e6 and (s.seoul_rank, s.seoul_n) == (1, 3)
    assert seoul_compare(s, "일식") == "서울 일식 동네 중간값은 약 2,000만 원이고, 이 동은 상위 33%입니다."
    few = sm.lookup(df, "a", "가", "일식")
    assert few.status == "ok" and few.n_stores == 4
    assert seoul_compare(few, "일식").endswith("하위 33%입니다.")  # lowest of 3
    assert sm.lookup(df, "d", "라", "일식").status == "too_few"


def test_trdar_unavailable_in_errors(art_env, tmp_path, monkeypatch):
    _broken_copy(art_env, tmp_path, monkeypatch, "sales_trdar.parquet", remove=True)
    r = run(Q, LOC)
    assert "trdar_unavailable" in r.errors and r.sales.unit == "dong" and r.risk is not None


def test_sklearn_version_mismatch_is_model_load_failed(art_env, monkeypatch, caplog):
    import json
    import sklearn
    d = art_env
    meta = json.loads((d / "model_meta.json").read_text(encoding="utf-8"))
    major, minor = sklearn.__version__.split(".")[:2]

    def write_meta():
        (d / "model_meta.json").write_text(json.dumps(meta), encoding="utf-8")
        mf = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
        mf["files"]["model_meta.json"]["sha256"] = artifacts._sha256(d / "model_meta.json")
        (d / "manifest.json").write_text(json.dumps(mf), encoding="utf-8")

    meta["sklearn_version"] = f"{major}.{int(minor) + 1}.0"
    write_meta()
    artifacts._cached.cache_clear()
    with caplog.at_level("WARNING"):
        a = artifacts.load_artifacts(d)
    assert "model_load_failed" in a.errors and a.model is None
    assert meta["sklearn_version"] in caplog.text and sklearn.__version__ in caplog.text
    # patch version difference only is fine
    meta["sklearn_version"] = f"{major}.{minor}.99"
    write_meta()
    assert "model_load_failed" not in artifacts.load_artifacts(d).errors


def test_sales_lookup_exception_becomes_partial_error(art_env, monkeypatch):
    from core import sales as sales_mod

    def boom(*a, **k):
        raise ValueError("corrupt")

    monkeypatch.setattr(sales_mod, "lookup_area", boom)
    r = run(Q, LOC)
    assert r.sales.status == "error" and "sales_error" in r.errors and r.cohort is not None


def test_render_report_zero_cohort_no_nan(art_env):
    from dataclasses import replace
    full = run(Q, LOC)
    empty = replace(full, cohort=replace(full.cohort, n=0, rate_2y=float("nan"), small_sample=True))
    out = text_of(render_report(empty))
    assert "nan%" not in out and "업소 기록이 없습니다" in out


def test_no_floor_sentence_member_guest_and_cli(art_env):
    from dataclasses import replace
    from core.cli import _history_dict
    full = run(Q, LOC)
    assert "층 정보가 없는" not in text_of(render_report(full))  # None -> no sentence
    full = replace(full, history=replace(full.history, no_floor_closed=4, no_floor_closed_before_2010=3))
    want = ("이 건물에 층 정보가 없는 폐업 기록 4곳(그중 2010년 이전 개업 3곳)은 "
            "호실·층 수에 넣지 않았습니다.")
    for tier in ("member", "guest"):
        t = apply_tier(full, tier)
        assert t.history.no_floor_closed == 4 and t.history.no_floor_closed_before_2010 == 3
        hist = [s for s in render_report(t).sections if s.key == "history"][0]
        assert hist.lines[-1] == want
    d = _history_dict(full.history)
    assert d["no_floor_closed"] == 4 and d["no_floor_closed_before_2010"] == 3


def test_screen_uses_core_sure_note():
    from app.screens import sure_note as screen_note
    from core.pipeline import sure_note

    assert screen_note is sure_note
    assert sure_note(3, 0) == "(모두 추정)" and sure_note(0, 0) == "" and sure_note(3, 2) == "(확실 2번)"
