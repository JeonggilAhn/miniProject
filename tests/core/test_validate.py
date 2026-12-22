import pytest

from core import InputError, validate_input

OK = {"address": "노원구 상계로 12", "floor": 1, "area": 30, "industry": "카페", "franchise": False}


def code(**kw):
    with pytest.raises(InputError) as e:
        validate_input({**OK, **kw})
    return e.value.code


def test_ok_and_defaults():
    q = validate_input(OK)
    assert q.tier == "guest" and q.floor == 1 and q.area == 30.0


def test_address():
    assert len(validate_input({**OK, "address": "가" * 100}).address) == 100
    assert code(address="가" * 101) == "address_too_long"
    assert code(address="  ") == "address_empty"
    assert code(address="\x00\x01") == "address_empty"
    assert validate_input({**OK, "address": "a\x00b\n c"}).address == "ab  c"


@pytest.mark.parametrize("v,ok", [(-3, True), (-4, False), (0, False), (50, True), (51, False), (1.5, False), (True, False)])
def test_floor(v, ok):
    if ok:
        assert validate_input({**OK, "floor": v}).floor == v
    else:
        assert code(floor=v) == "floor_out_of_range"


@pytest.mark.parametrize("v,ok", [(5, True), (4.99, False), (1000, True), (1000.1, False), (float("nan"), False)])
def test_area(v, ok):
    if ok:
        assert validate_input({**OK, "area": v}).area == v
    else:
        assert code(area=v) == "area_out_of_range"


def test_enums():
    assert code(industry="피자") == "unknown_industry"
    assert code(franchise="예") == "bad_franchise"
    assert code(tier="admin") == "bad_tier"
    assert validate_input({**OK, "tier": "member"}).tier == "member"
