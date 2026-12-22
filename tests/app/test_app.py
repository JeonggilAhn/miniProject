import re

from streamlit.testing.v1 import AppTest

from app import backend_adapter
from app.screens import esc


def _run(address, floor=1, area=30.0, industry="호프·치킨"):
    at = AppTest.from_file("app/main.py", default_timeout=30).run()
    assert not at.exception
    at.text_input[0].set_value(address)
    at.number_input[0].set_value(floor)
    at.number_input[1].set_value(area)
    at.selectbox[0].set_value(industry)
    at.button[0].click().run()
    return at


def _text(at):
    parts = [m.value for m in at.markdown] + [c.value for c in at.caption]
    parts += [w.value for w in at.warning] + [i.value for i in at.info] + [e.value for e in at.error]
    return "\n".join(parts)


def test_first_screen():
    at = AppTest.from_file("app/main.py", default_timeout=30).run()
    assert not at.exception
    assert "카카오로 전송" in _text(at)


def test_normal():
    at = _run("노원로 1")
    assert not at.exception
    t = _text(at)
    assert "2,039곳" in t and "등급: 높음" in t
    assert len(at.get("vega_lite_chart")) == 2
    assert "업소 A" in t and "과거 통계" in t
    assert "매출" not in t


def test_no_history():
    at = _run("노원로 이력없음")
    assert not at.exception
    assert "기록된 음식점·카페 이력이 없습니다" in _text(at)
    assert "2,039" in _text(at)


def test_partial_failure():
    at = _run("노원로 부분실패")
    assert not at.exception
    t = _text(at)
    assert "위험 등급을 불러오지 못했습니다" in t
    assert "2,039" in t


def test_not_found_and_bad_input():
    at = _run("노원로 못찾음")
    assert not at.exception and "주소를 찾지 못했습니다" in _text(at)
    at = _run("노원로 서울밖")
    assert "서울 밖" in _text(at)
    at = _run("")
    assert "주소를 입력" in _text(at)
    at = _run("노원로 1", floor=0)
    assert "층은" in _text(at)


def test_artifact_error():
    at = _run("노원로 빌드안함")
    assert not at.exception and "analysis.build" in _text(at)


def test_small_sample():
    at = _run("노원로 표본")
    assert "참고용(표본 부족)" in _text(at)


def test_adapter_never_raises():
    o = backend_adapter.analyze({"address": "x" * 500})
    assert o.status == "input_error"
    assert backend_adapter.analyze({}).status == "input_error"


def test_escape():
    assert "<" not in re.sub(r"\<", "", esc("<script>*a*</script>"))
