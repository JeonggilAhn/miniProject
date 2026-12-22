import pytest
import requests

from core import GeocodeError, geocode
from core import geocode as gmod  # noqa: F401  (function re-exported; module via sys.modules)
import sys

G = sys.modules["core.geocode"]
SECRET = "SECRETKEY123"

DOC = {"x": "127.0", "y": "37.6",
       "address": {"region_1depth_name": "서울", "region_2depth_name": "노원구", "region_3depth_name": "상계동",
                   "region_3depth_h_name": "상계1동", "main_address_no": "100", "sub_address_no": "1",
                   "h_code": "1135060000"},
       "road_address": {"region_1depth_name": "서울", "region_2depth_name": "노원구", "road_name": "상계로 12길",
                        "main_building_no": "12", "sub_building_no": ""}}


class Resp:
    def __init__(self, status=200, data=None):
        self.status_code, self._d = status, data

    def json(self):
        return self._d


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv("KAKAO_REST_KEY", SECRET)
    G.clear_cache()


def patch(monkeypatch, fn):
    monkeypatch.setattr(G.requests, "get", fn)


def test_ok_and_cache(monkeypatch):
    calls = []

    def fake(url, **kw):
        calls.append(url)
        return Resp(200, {"documents": [DOC]})
    patch(monkeypatch, fake)
    loc = geocode("노원구 상계로 12길 12")
    assert (loc.road_key, loc.jibun_key, loc.gu, loc.dong_code, loc.dong_name) == (
        "노원구|상계로12길|12-0", "노원구|상계동|100-1", "노원구", "11350600", "상계1동")
    geocode("노원구 상계로 12길 12")
    assert len(calls) == 1


def test_coord_fallback(monkeypatch):
    doc = {**DOC, "address": {**DOC["address"], "h_code": ""}}

    def fake(url, **kw):
        if "coord2regioncode" in url:
            return Resp(200, {"documents": [{"region_type": "B", "code": "1"},
                                            {"region_type": "H", "code": "1135060000", "region_3depth_name": "상계1동"}]})
        return Resp(200, {"documents": [{**doc, "address": {**doc["address"], "region_3depth_h_name": ""}}]})
    patch(monkeypatch, fake)
    loc = geocode("a")
    assert loc.dong_code == "11350600" and loc.dong_name == "상계1동"


def test_outside_seoul_and_not_found(monkeypatch):
    d = {**DOC, "road_address": {**DOC["road_address"], "region_1depth_name": "경기"},
         "address": {**DOC["address"], "region_1depth_name": "경기"}}
    patch(monkeypatch, lambda u, **k: Resp(200, {"documents": [d]}))
    with pytest.raises(GeocodeError) as e:
        geocode("수원")
    assert e.value.code == "outside_seoul"
    patch(monkeypatch, lambda u, **k: Resp(200, {"documents": []}))
    with pytest.raises(GeocodeError) as e:
        geocode("없는주소")
    assert e.value.code == "not_found"


def test_failures_have_codes_and_no_key(monkeypatch):
    def timeout(u, **k):
        raise requests.Timeout(f"boom {SECRET}")

    def boom(u, **k):
        raise requests.ConnectionError(f"url with {SECRET}")
    for fn, status, code in [(timeout, None, "timeout"), (boom, None, "error"),
                             (lambda u, **k: Resp(429, {}), None, "quota"),
                             (lambda u, **k: Resp(401, {}), None, "auth")]:
        G.clear_cache()
        patch(monkeypatch, fn)
        with pytest.raises(GeocodeError) as e:
            geocode("x")
        assert e.value.code == code
        assert SECRET not in repr(e.value) and SECRET not in str(e.value.__cause__)
        assert e.value.__context__ is None or e.value.__suppress_context__


def test_no_key(monkeypatch):
    monkeypatch.delenv("KAKAO_REST_KEY")
    with pytest.raises(GeocodeError) as e:
        geocode("x")
    assert e.value.code == "no_key"


def test_timeout_arg_and_header(monkeypatch):
    seen = {}

    def fake(url, **kw):
        seen.update(kw)
        return Resp(200, {"documents": [DOC]})
    patch(monkeypatch, fake)
    geocode("x")
    assert seen["timeout"] <= 2.0 and seen["headers"]["Authorization"] == f"KakaoAK {SECRET}"


def test_load_runtime_keys_only_allowed(tmp_path, monkeypatch):
    from core.keyfile import load_runtime_keys
    for n in ("KAKAO_REST_KEY", "GROQ_API_KEY", "DATA_GO_KR_KEY"):
        monkeypatch.delenv(n, raising=False)
    f = tmp_path / "keys.txt"
    f.write_text('# c\nKAKAO_REST_KEY="k1"\nexport GROQ_API_KEY=k2\nDATA_GO_KR_KEY=k3\nOTHER=x\n', encoding="utf-8")
    assert load_runtime_keys(f) == ("KAKAO_REST_KEY", "GROQ_API_KEY")
    import os
    assert os.environ["KAKAO_REST_KEY"] == "k1" and os.environ["GROQ_API_KEY"] == "k2"
    assert "DATA_GO_KR_KEY" not in os.environ and "OTHER" not in os.environ


def test_load_runtime_keys_existing_wins(tmp_path, monkeypatch):
    from core.keyfile import load_runtime_keys
    monkeypatch.setenv("KAKAO_REST_KEY", "old")
    f = tmp_path / "keys.txt"
    f.write_text("KAKAO_REST_KEY=new\n", encoding="utf-8")
    assert load_runtime_keys(f) == ()
    import os
    assert os.environ["KAKAO_REST_KEY"] == "old"
    assert load_runtime_keys(tmp_path / "missing") == ()
