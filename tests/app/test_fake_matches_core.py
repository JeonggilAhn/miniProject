"""Fake backend dataclasses must carry the same field names as core/types.py (12/23 CTO review)."""
import dataclasses

import pytest

from app import fake_result as fk
from core import types as ct


def _pairs():
    for name in dir(fk):
        f, c = getattr(fk, name), getattr(ct, name, None)
        if dataclasses.is_dataclass(f) and isinstance(f, type) and c is not None and dataclasses.is_dataclass(c):
            yield name, f, c


@pytest.mark.parametrize("name,fake,real", list(_pairs()))
def test_fake_fields_match_core(name, fake, real):
    assert {x.name for x in dataclasses.fields(fake)} == {x.name for x in dataclasses.fields(real)}, name


def test_pairs_found():
    assert len(list(_pairs())) >= 8
