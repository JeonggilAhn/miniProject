import pytest

from core import risk
from core.cohort import area_bin, build_cohort
from core.types import SiteQuery

META = {"coef": [0.5, -0.5, 0.2, -0.2, -0.8, 0.1, -0.6],
        "train_mean_z": [0.5, 0.5, 0.5, 0.5, 0, 0, 0.5],
        "feature_groups": {"industry": [0, 1], "gu": [2, 3], "area": [4], "floor": [5], "franchise": [6]}}
Z = [1, 0, 1, 0, 1.0, -1.0, 0]
XBAR = [1, 0, 0.5, 0.5, 0.5, 0, 1.0]
CUTS = {"low_max": 0.2, "mid_max": 0.3}
Q = SiteQuery("x", 1, 30, "카페", False)


def test_contributions_by_hand():
    c = risk.contributions(Z, META)
    assert c == pytest.approx({"industry": 0.5, "gu": 0.2, "area": -0.8, "floor": -0.1, "franchise": 0.3})


def test_divergence_terms_by_hand():
    d = risk.divergence_terms(Z, XBAR, META)
    assert d == pytest.approx({"area": -0.4, "floor": -0.1, "franchise": 0.6, "gu": 0.2})


def test_assess_factors_top3_and_divergence_up():
    r = risk.assess(Z, META, CUTS, 0.35, "low", XBAR, Q, 0.28)
    assert r.grade == "high"
    assert [f.feature for f in r.factors] == ["area", "industry", "franchise"]
    assert r.factors[0].contribution == pytest.approx(-0.8)
    assert r.divergence.reason_feature == "franchise"
    assert r.divergence.sentence == ("같은 조건 업소의 실제 폐업률은 28.0%입니다. 같은 조건 가게들의 평균 등급은 낮음인데 "
                                     "이 자리는 높음입니다. 차이는 주로 가맹점이 아니라는 조건에서 나옵니다.")


def test_divergence_down_uses_negative_terms():
    r = risk.assess(Z, META, CUTS, 0.1, "high", XBAR, Q, 0.28)
    assert r.grade == "low" and r.divergence.reason_feature == "area"
    assert "평균 등급은 높음인데 이 자리는 낮음" in r.divergence.sentence and "때문" not in r.divergence.sentence


def test_same_grade_none_and_null_cell_none():
    assert risk.assess(Z, META, CUTS, 0.25, "mid", XBAR, Q, 0.2).divergence is None
    assert risk.assess(Z, META, CUTS, 0.35, None, None, Q, 0.2).divergence is None


def test_threshold_fallback():
    d = {"area": -0.4, "floor": 0.05, "franchise": -0.2, "gu": 0.099}
    dv = risk.judge_divergence("high", "low", d, Q, 0.2)
    assert dv.reason_feature is None and "여러 조건이 조금씩 반영된 결과입니다" in dv.sentence
    d["gu"] = 0.1
    assert risk.judge_divergence("high", "low", d, Q, 0.2).reason_feature == "gu"
    # no candidate in the needed direction
    assert risk.judge_divergence("high", "low", {"area": -1, "floor": -1, "franchise": -1, "gu": -1},
                                 Q, 0.2).reason_feature is None


@pytest.mark.parametrize("p,g", [(0.19, "low"), (0.2, "mid"), (0.29, "mid"), (0.3, "high")])
def test_grade_cuts(p, g):
    assert risk.grade_of(p, CUTS) == g


@pytest.mark.parametrize("a,b", [(19.99, "<20"), (20, "20~33"), (32.99, "20~33"), (33.0, "33~50"),
                                 (50, "50~100"), (99.9, "50~100"), (100, "100+")])
def test_area_bin(a, b):
    assert area_bin(a) == b


def test_cohort_timing_hidden_when_few_at_risk():
    row = {"industry": "카페", "area_bin": "<20", "underground": False, "n": 29, "rate_2y": .2,
           "km_12": .9, "km_24": .8, "km_36": .7, "timing": [.05] * 6, "at_risk_36": 99}
    c = build_cohort(row, .235)
    assert c.timing is None and c.small_sample
    c = build_cohort({**row, "at_risk_36": 100, "n": 30}, .235)
    assert len(c.timing) == 6 and not c.small_sample
