"""Local-only regression on real artifacts (skipped when data/processed is absent, e.g. CI).

Pins the demo address (북촌로2길 14 operator chain, matches Seoul store history: 6 operators). Model numbers are checked by
`python -m analysis.reproduce` (not stored in artifacts).
"""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PROCESSED = ROOT / "data" / "processed"
pytestmark = pytest.mark.skipif(not (PROCESSED / "spots.parquet").exists(), reason="real artifacts not present")


def test_bukchon_operator_chain(monkeypatch):
    from core import demo_cache, history as hist_mod  # noqa: F401
    from core.artifacts import get_artifacts
    from core.pipeline import run
    from core.validate import validate_input
    monkeypatch.delenv("SITE_DATA_DIR", raising=False)
    loc = demo_cache.load("종로구 북촌로2길 14")
    if loc is None:
        pytest.skip("demo cache not built")
    q = validate_input({"address": "종로구 북촌로2길 14", "floor": 1, "area": 30, "industry": "일식",
                        "franchise": False, "tier": "member"})
    get_artifacts()
    h = run(q, loc).history
    assert h.n_operator_changes == 5 and len(h.operator_years) == 6

