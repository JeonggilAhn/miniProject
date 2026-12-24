import os
import shutil
import socket

import pytest

from core import demo_cache, rehearsal
from core.types import Location

LOC = Location("노원구|상계로|12-0", "노원구|상계동|100-1", "노원구", "11350600", "상계1동", 37.65, 127.07)
ADDR = "노원구 가상로 12"


@pytest.fixture
def env(dummy_dir, tmp_path, monkeypatch):
    from core import artifacts
    data = tmp_path / "data"
    shutil.copytree(dummy_dir, data / "processed")
    monkeypatch.setenv("SITE_DATA_DIR", str(data / "processed"))
    monkeypatch.setattr(rehearsal, "ROOT", tmp_path)
    monkeypatch.setattr(rehearsal, "DEFAULT_ADDRESSES", data / "demo_addresses.txt")
    artifacts._cached.cache_clear()
    demo_cache.save(ADDR, LOC)
    yield data
    artifacts._cached.cache_clear()


ARGS = ["--industry", "호프·치킨"]


def test_ok_with_address_file(env, monkeypatch, capsys):
    monkeypatch.setenv("KAKAO_REST_KEY", "secret-kakao")
    monkeypatch.setenv("GROQ_API_KEY", "secret-groq")
    (env / "demo_addresses.txt").write_text(ADDR + "\n", encoding="utf-8")
    assert rehearsal.main(ARGS) == 0
    out = capsys.readouterr().out
    assert "데모 1: OK" in out and "FAIL 0건" in out and "네트워크 시도 0회" in out
    assert ADDR not in out and "secret" not in out
    assert os.environ["KAKAO_REST_KEY"] == "secret-kakao"  # 끝나면 복원


def test_fallback_to_cache_entries(env, capsys):
    assert rehearsal.main(ARGS) == 0  # 주소 파일 없음 -> 캐시 파일에서 직접
    out = capsys.readouterr().out
    assert "데모 캐시 파일" in out and "데모 1: OK" in out


def test_uncached_address_fails(env, capsys):
    (env / "demo_addresses.txt").write_text("노원구 없는로 99\n", encoding="utf-8")
    assert rehearsal.main(ARGS) == 1
    out = capsys.readouterr().out
    assert "데모 1: FAIL no_key" in out and "없는로" not in out


def test_bad_input_fails(env, capsys):
    assert rehearsal.main(ARGS + ["--floor", "0"]) == 1
    assert "FAIL floor_out_of_range" in capsys.readouterr().out


def test_address_file_outside_data_rejected(env, tmp_path, capsys):
    f = tmp_path / "x.txt"
    f.write_text(ADDR, encoding="utf-8")
    assert rehearsal.main(["--addresses", str(f)]) == 2


def test_missing_artifacts_fail(env, monkeypatch, capsys):
    from core import artifacts
    monkeypatch.setenv("SITE_DATA_DIR", str(env / "nope"))
    artifacts._cached.cache_clear()
    (env / "demo_addresses.txt").write_text(ADDR + "\n", encoding="utf-8")
    assert rehearsal.main(ARGS) == 1
    assert "산출물·모델: FAIL" in capsys.readouterr().out


def test_network_blocked_and_counted(monkeypatch):
    import requests
    monkeypatch.setenv("KAKAO_REST_KEY", "k")
    orig = socket.getaddrinfo
    with rehearsal.offline_env() as g:
        assert "KAKAO_REST_KEY" not in os.environ
        with pytest.raises(rehearsal.NetworkBlocked):
            requests.get("http://example.invalid/", timeout=1)
        with pytest.raises(rehearsal.NetworkBlocked):
            socket.getaddrinfo("example.invalid", 80)
        assert g.attempts == 2
    assert socket.getaddrinfo is orig and os.environ["KAKAO_REST_KEY"] == "k"


def test_text_problems_detect_leaks():
    assert rehearsal._text_problems("a KAKAO_REST_KEY b", "t")
    assert rehearsal._text_problems("OO상호", "t")
    assert not rehearsal._text_problems("정상 문장", "t")
