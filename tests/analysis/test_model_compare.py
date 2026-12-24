import numpy as np

from analysis.model_compare import bootstrap_aucs, calibration_bins, ci, tier_rates


def _data(n=3000, seed=1):
    rng = np.random.default_rng(seed)
    p = rng.uniform(0.05, 0.6, n)
    y = (rng.uniform(size=n) < p).astype(int)
    return y, p


def test_bootstrap_ci_contains_point_and_is_reproducible():
    y, p = _data()
    a = bootstrap_aucs(y, {"m": p}, n_boot=200, seed=3)["m"]
    b = bootstrap_aucs(y, {"m": p}, n_boot=200, seed=3)["m"]
    assert np.array_equal(a, b)
    lo, hi = ci(a)
    assert lo < hi and 0.5 < lo and hi < 1


def test_paired_diff_zero_for_identical_models():
    y, p = _data()
    r = bootstrap_aucs(y, {"a": p, "b": p}, n_boot=100)
    assert np.allclose(r["a"], r["b"])


def test_tier_rates_monotone_on_informative_score():
    y, p = _data(6000)
    t = tier_rates(p, p, y)
    assert t["rate"][0] < t["rate"][1] < t["rate"][2]
    assert sum(t["n"]) == len(y) and t["high_low_ratio"] > 1


def test_calibration_bins_counts_and_means():
    y, p = _data()
    bins = calibration_bins(y, p, 10)
    assert len(bins) == 10 and sum(b["n"] for b in bins) == len(y)
    assert all(abs(b["pred"] - b["obs"]) < 0.1 for b in bins)
