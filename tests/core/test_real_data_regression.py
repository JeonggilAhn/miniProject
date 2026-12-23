"""Local-only regression on real artifacts. Cases live in data/processed/regression_cases.json (never committed).

Skipped when artifacts or the case file are absent (e.g. CI). Model numbers are checked by `python -m analysis.reproduce`.
Case keys: address, floor, area, industry, franchise, n_operator_changes, n_operator_years.
"""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PROCESSED = ROOT / "data" / "processed"
CASES = PROCESSED / "regression_cases.json"
pytestmark = pytest.mark.skipif(
    not ((PROCESSED / "spots.parquet").exists() and CASES.exists()), reason="real artifacts or cases not present")


def _cases():
    return json.loads(CASES.read_text(encoding="utf-8")) if CASES.exists() else []


@pytest.mark.parametrize("case", _cases())
def test_operator_chain(monkeypatch, case):
    from core import demo_cache
    from core.artifacts import get_artifacts
    from core.pipeline import run
    from core.validate import validate_input
    monkeypatch.delenv("SITE_DATA_DIR", raising=False)
    loc = demo_cache.load(case["address"])
    if loc is None:
        pytest.skip("demo cache not built")
    q = validate_input({k: case[k] for k in ("address", "floor", "area", "industry", "franchise")} | {"tier": "member"})
    get_artifacts()
    h = run(q, loc).history
    assert h.n_operator_changes == case["n_operator_changes"]
    assert len(h.operator_years) == case["n_operator_years"]
