import importlib

geo = importlib.import_module("core.geocode")


def test_trim_address_tail():
    f = geo.trim_address_tail
    assert f("가상구 예시길 42, 1층 (예시동)") == "가상구 예시길 42"
    assert f("가상구 예시길29가길 5-1, 1층 101호 (서교동)") == "가상구 예시길29가길 5-1"
    assert f("가상구 가상로 12 (샘플동, 어떤빌딩)") == "가상구 가상로 12"
    assert f("가상구 가상로 12") == "가상구 가상로 12"


def test_not_found_retries_once_with_trimmed_query(monkeypatch):
    calls = []

    def fake_get(path, params, key, deadline):
        calls.append(params.get("query"))
        if path == "search/address.json":
            return {"documents": []}
        raise AssertionError(path)

    monkeypatch.setenv("KAKAO_REST_KEY", "test")
    monkeypatch.setattr(geo, "_get", fake_get)
    geo._cache.clear()
    try:
        geo.geocode_live("가상구 샘플로64길 9, 1층 (등촌동)")
    except geo.GeocodeError as e:
        assert e.code == "not_found"
    assert calls == ["가상구 샘플로64길 9, 1층 (등촌동)", "가상구 샘플로64길 9"]
    calls.clear()
    try:
        geo.geocode_live("가상구 샘플로64길 9")
    except geo.GeocodeError:
        pass
    assert calls == ["가상구 샘플로64길 9"]  # nothing to trim: no retry
