import json

import pytest
import requests

import importlib

from core import cli, demo_cache
from core.types import GeocodeError, Location

geo_mod = importlib.import_module("core.geocode")
LOC = Location("노원구|상계로|12-0", "노원구|상계동|100-1", "노원구", "11350600", "상계1동", 37.65, 127.07)
ADDR = "서울 노원구 가상로 12 비밀빌딩"
BASE = ["--address", ADDR, "--floor", "1", "--area", "30", "--industry", "호프·치킨"]
FORBIDDEN = ("비밀빌딩", "KAKAO", "KakaoAK", "permit", "open_date", "close_date", "인허가번호")


@pytest.fixture
def env(art_env, monkeypatch):
    monkeypatch.setattr(cli, "load_runtime_keys", lambda *a, **k: ())
    monkeypatch.setattr(cli, "geocode", lambda addr: LOC)
    geo_mod.clear_cache()
    return art_env


def run_cli(argv, capsys):
    code = cli.main(argv)
    out = capsys.readouterr()
    return code, out.out, out.err


def test_report_json(env, capsys):
    code, out, _ = run_cli(["report", *BASE, "--json"], capsys)
    assert code == 0
    data = json.loads(out)
    assert set(data) == {"sections", "tier", "errors"} and data["tier"] == "member"
    keys = [s["key"] for s in data["sections"]]
    assert keys[0] == "cohort" and "history" in keys and "notice" in keys
    assert all(set(s) == {"key", "title", "lines"} for s in data["sections"])
    for bad in FORBIDDEN:
        assert bad not in out


def test_report_text_and_guest(env, capsys):
    code, out, _ = run_cli(["report", *BASE, "--tier", "guest"], capsys)
    assert code == 0 and "[같은 조건 업소의 실제 결과]" in out
    code, out, _ = run_cli(["report", *BASE, "--tier", "guest", "--json"], capsys)
    data = json.loads(out)
    assert data["tier"] == "guest" and "sales" not in [s["key"] for s in data["sections"]]


def test_history_json(env, capsys):
    code, out, _ = run_cli(["history", "--address", ADDR, "--floor", "1", "--area", "30", "--json"], capsys)
    assert code == 0
    data = json.loads(out)
    assert data["level"] == "spot" and data["n_closed"] == 3
    assert set(data["entries"][0]) == {"industry", "open_year", "months"}
    for bad in FORBIDDEN:
        assert bad not in out


@pytest.mark.parametrize("argv", [
    ["report", "--address", ADDR, "--floor", "0", "--area", "30", "--industry", "한식"],
    ["report", "--address", ADDR, "--floor", "1", "--area", "2", "--industry", "한식"],
    ["report", "--address", ADDR, "--floor", "1", "--area", "30", "--industry", "중식당"],
    ["report", "--address", "  ", "--floor", "1", "--area", "30", "--industry", "한식"],
    ["history", "--address", ADDR, "--floor", "1.5", "--area", "30"],
])
def test_input_error_exit_2(env, capsys, argv):
    code, out, err = run_cli(argv + ["--json"], capsys)
    assert code == 2
    assert json.loads(out)["error"]["kind"] == "input"


def test_argparse_error_exit_2(env, capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["report", "--address", ADDR, "--floor", "abc", "--area", "30", "--industry", "한식"])
    assert e.value.code == 2


def test_geocode_error_exit_3(art_env, monkeypatch, capsys):
    monkeypatch.setattr(cli, "load_runtime_keys", lambda *a, **k: ())

    def boom(addr):
        raise GeocodeError("timeout")
    monkeypatch.setattr(cli, "geocode", boom)
    code, out, err = run_cli(["report", *BASE], capsys)
    assert code == 3 and "timeout" in err and "KAKAO" not in err


def test_artifact_error_exit_4(monkeypatch, tmp_path, capsys):
    from core import artifacts
    monkeypatch.setenv("SITE_DATA_DIR", str(tmp_path))
    artifacts._cached.cache_clear()
    monkeypatch.setattr(cli, "load_runtime_keys", lambda *a, **k: ())
    monkeypatch.setattr(cli, "geocode", lambda addr: LOC)
    code, out, err = run_cli(["report", *BASE], capsys)
    artifacts._cached.cache_clear()
    assert code == 4


# ---- demo cache -------------------------------------------------------------

def test_cache_file_has_no_address(tmp_path, monkeypatch):
    monkeypatch.setenv("SITE_DATA_DIR", str(tmp_path))
    p = demo_cache.save(ADDR, LOC)
    text = p.read_text(encoding="utf-8")
    assert "비밀빌딩" not in text and ADDR not in text
    assert p.parent == tmp_path / "demo_cache" and len(p.stem) == 16
    assert demo_cache.load("  " + ADDR.replace(" ", "   ") + " ") == LOC  # whitespace-normalized


def _fail_with(monkeypatch, exc):
    monkeypatch.setenv("KAKAO_REST_KEY", "dummy-not-real")
    geo_mod.clear_cache()

    def get(*a, **k):
        raise exc
    monkeypatch.setattr(geo_mod.requests, "get", get)


def test_fallback_on_timeout(tmp_path, monkeypatch):
    monkeypatch.setenv("SITE_DATA_DIR", str(tmp_path))
    demo_cache.save(ADDR, LOC)
    _fail_with(monkeypatch, requests.Timeout())
    assert geo_mod.geocode(ADDR) == LOC


def test_no_cache_still_raises(tmp_path, monkeypatch):
    monkeypatch.setenv("SITE_DATA_DIR", str(tmp_path))
    _fail_with(monkeypatch, requests.Timeout())
    with pytest.raises(GeocodeError) as e:
        geo_mod.geocode(ADDR)
    assert e.value.code == "timeout" and "dummy-not-real" not in str(e.value)


def test_fallback_on_no_key(tmp_path, monkeypatch):
    monkeypatch.setenv("SITE_DATA_DIR", str(tmp_path))
    demo_cache.save(ADDR, LOC)
    monkeypatch.delenv("KAKAO_REST_KEY", raising=False)
    geo_mod.clear_cache()
    assert geo_mod.geocode(ADDR) == LOC


@pytest.mark.parametrize("code", ["not_found", "outside_seoul"])
def test_no_fallback_for_definitive_errors(tmp_path, monkeypatch, code):
    monkeypatch.setenv("SITE_DATA_DIR", str(tmp_path))
    demo_cache.save(ADDR, LOC)

    def live(addr):
        raise GeocodeError(code)
    monkeypatch.setattr(geo_mod, "geocode_live", live)
    with pytest.raises(GeocodeError) as e:
        geo_mod.geocode(ADDR)
    assert e.value.code == code


def test_input_file_keeps_address_off_command_line(env, capsys, tmp_path):
    f = tmp_path / "in.json"
    f.write_text(json.dumps({"address": ADDR + " $(whoami) `id`", "floor": 1, "area": 30,
                             "industry": "호프·치킨", "franchise": False}), encoding="utf-8")
    code, out, _ = run_cli(["report", "--input-file", str(f), "--json"], capsys)
    assert code == 0 and "sections" in json.loads(out)


def test_input_file_errors_exit_2(env, capsys, tmp_path):
    code, out, _ = run_cli(["report", "--input-file", str(tmp_path / "none.json"), "--json"], capsys)
    assert code == 2 and json.loads(out)["error"]["code"] == "input_file_error"
    bad = tmp_path / "bad.json"
    bad.write_text("[1, 2]", encoding="utf-8")
    code, out, _ = run_cli(["report", "--input-file", str(bad), "--json"], capsys)
    assert code == 2
    code, out, _ = run_cli(["report", "--industry", "카페", "--json"], capsys)
    assert code == 2 and json.loads(out)["error"]["field"] == "address"


def test_history_demo_drops_years(env, capsys):
    argv = ["history", "--address", ADDR, "--floor", "1", "--area", "30", "--json"]
    code, out, _ = run_cli([*argv, "--demo"], capsys)
    data = json.loads(out)
    assert code == 0 and data["operator_years"] is None and data["since_year"] is None
    assert all(e["open_year"] is None and isinstance(e["months"], int) for e in data["entries"])


def test_demo_cache_rejects_bad_values(tmp_path, monkeypatch):
    assert demo_cache._valid({"gu": "노원구", "lat": 37.65, "lng": 127.07})
    assert not demo_cache._valid({"gu": "부산진구x", "lat": 37.65, "lng": 127.07})
    assert not demo_cache._valid({"gu": "노원구", "lat": 35.1, "lng": 129.0})
    assert not demo_cache._valid({"gu": "노원구", "road_key": 5})


def test_fallback_on_auth(tmp_path, monkeypatch):
    monkeypatch.setenv("SITE_DATA_DIR", str(tmp_path))
    demo_cache.save(ADDR, LOC)

    def live(addr):
        raise GeocodeError("auth")
    monkeypatch.setattr(geo_mod, "geocode_live", live)
    assert geo_mod.geocode(ADDR) == LOC


def test_input_file_non_bool_demo_exit_2(env, capsys, tmp_path):
    f = tmp_path / "bad_demo.json"
    f.write_text(json.dumps({"address": "가상로 12", "floor": 1, "area": 30,
                             "industry": "한식", "franchise": False, "demo": "false"}), encoding="utf-8")
    code, out, _ = run_cli(["report", "--input-file", str(f), "--json"], capsys)
    err = json.loads(out)["error"]
    assert code == 2 and err["kind"] == "input" and err["code"] == "bad_demo"


def test_input_file_invalid_tier_exit_2(env, capsys, tmp_path):
    f = tmp_path / "bad_tier.json"
    f.write_text(json.dumps({"address": "가상로 12", "floor": 1, "area": 30,
                             "industry": "한식", "franchise": False, "tier": "admin"}), encoding="utf-8")
    code, out, _ = run_cli(["report", "--input-file", str(f), "--json"], capsys)
    err = json.loads(out)["error"]
    assert code == 2 and err["kind"] == "input" and err["code"] == "bad_tier"


def test_demo_cache_key_normalization(monkeypatch, tmp_path):
    import hashlib
    from core import demo_cache
    monkeypatch.setattr(demo_cache, "cache_dir", lambda: tmp_path)
    demo_cache.save("서울특별시 가상구 가상로 1", LOC)
    for q in ("가상구 가상로 1", "가상구  가상로 1", "서울시 가상구　가상로 1", " 서울 가상구 가상로 1 "):
        assert demo_cache.load(q) == LOC
    assert demo_cache.load("가상구 가상로 2") is None
    # legacy file named by the old whitespace-only key still hits
    old = "서울특별시 예시구 예시로 3"
    (tmp_path / f"{hashlib.sha256(old.encode()).hexdigest()[:16]}.json").write_text(
        __import__("json").dumps({k: getattr(LOC, k) for k in demo_cache._FIELDS}), encoding="utf-8")
    assert demo_cache.load(old) == LOC
    assert demo_cache.load("예시구 예시로 3") == LOC
