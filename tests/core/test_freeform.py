import json

import pytest
import requests

from core import freeform
from core.freeform import FreeformError, FormFill, parse_freeform, to_fill

SECRET_SENTENCE = "비밀문장 서울 가상구 가상로 12 2층 20평 카페"


class Resp:
    def __init__(self, status=200, content=None, raw=None):
        self.status_code = status
        self._raw = raw if raw is not None else {"choices": [{"message": {"content": content}}]}

    def json(self):
        if isinstance(self._raw, Exception):
            raise self._raw
        return self._raw


def make_post(resp=None, exc=None, calls=None):
    def post(url, **kw):
        if calls is not None:
            calls.append((url, kw))
        if exc:
            raise exc
        return resp
    return post


@pytest.fixture(autouse=True)
def key(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_TESTKEY123")
    monkeypatch.delenv("GROQ_MODEL", raising=False)


def test_pyeong_conversion():
    f = to_fill({"address": "가상구 가상로 12", "floor": 2, "area_value": 20, "area_unit": "pyeong",
                 "industry": "카페", "industry_exact": True, "franchise": False})
    assert f.area == 66.1
    assert f.floor == 2 and f.industry == "카페" and f.franchise is False
    assert f.notes == ("20평을 66.1㎡로 바꿨어요.",)


def test_m2_passthrough():
    f = to_fill({"area_value": 33.5, "area_unit": "m2"})
    assert f.area == 33.5
    assert not any("바꿨" in n for n in f.notes)


def test_semi_basement():
    f = to_fill({"floor": 2, "semi_basement": True})
    assert f.floor == -1
    assert "반지하는 지하 1층으로 봤어요." in f.notes


def test_closest_industry_particle():
    f = to_fill({"industry": "카페", "industry_exact": False})
    assert "업종은 딱 맞는 것이 없어 가장 가까운 카페로 골랐어요." in f.notes
    f = to_fill({"industry": "경양식", "industry_exact": False})
    assert "업종은 딱 맞는 것이 없어 가장 가까운 경양식으로 골랐어요." in f.notes


def test_brand_franchise_note():
    f = to_fill({"franchise": True, "franchise_by_brand": True})
    assert f.franchise is True
    assert "체인 이름이 있어 가맹점으로 봤어요." in f.notes
    f = to_fill({"franchise": True, "franchise_by_brand": False})
    assert "체인 이름이 있어 가맹점으로 봤어요." not in f.notes


def test_missing_note():
    f = to_fill({"address": "가상구 가상로 12", "industry": "한식", "franchise": False})
    assert f.floor is None and f.area is None
    assert f.notes[-1] == "문장에 없어 비워 둔 칸: 층, 면적. 직접 골라 주세요."


def test_all_filled_has_no_blank_note():
    f = to_fill({"address": "a", "floor": 1, "area_value": 30, "area_unit": "m2", "industry": "한식",
                 "franchise": True})
    assert f.notes == ()


def test_out_of_range_dropped():
    f = to_fill({"floor": 30, "area_value": 2, "area_unit": "m2"})
    assert f.floor is None and f.area is None
    f = to_fill({"floor": 0, "area_value": 5000, "area_unit": "pyeong"})
    assert f.floor is None and f.area is None
    assert not any("바꿨" in n for n in f.notes)


def test_wrong_types():
    f = to_fill({"address": 5, "floor": "3", "semi_basement": "yes", "area_value": "20", "area_unit": "pyeong",
                 "industry": ["한식"], "franchise": "true", "unknown": 1})
    assert f == FormFill(None, None, None, None, None, (f.notes[0],))
    assert f.notes[0].startswith("문장에 없어 비워 둔 칸: 주소, 층, 면적, 업종, 가맹")
    assert to_fill("not a dict").address is None
    assert to_fill({"floor": True}).floor is None
    assert to_fill({"industry": "피자집"}).industry is None


def test_parse_ok_and_request_shape():
    content = json.dumps({"address": "가상구 가상로 12", "floor": 2, "area_value": 20, "area_unit": "pyeong",
                          "industry": "카페", "franchise": None})
    calls = []
    f = parse_freeform(SECRET_SENTENCE, post=make_post(Resp(content=content), calls=calls))
    assert f.area == 66.1
    url, kw = calls[0]
    assert url == freeform.ENDPOINT
    assert kw["json"]["model"] == freeform.DEFAULT_MODEL
    assert kw["json"]["temperature"] == 0
    assert kw["json"]["response_format"] == {"type": "json_object"}
    assert kw["timeout"] == 10


def test_model_env_override(monkeypatch):
    monkeypatch.setenv("GROQ_MODEL", "other-model")
    calls = []
    parse_freeform("x", post=make_post(Resp(content="{}"), calls=calls))
    assert calls[0][1]["json"]["model"] == "other-model"


@pytest.mark.parametrize("text,code", [("", "empty"), ("  \n\t ", "empty"), (None, "empty"), ("가" * 201, "too_long")])
def test_bad_text(text, code):
    with pytest.raises(FreeformError) as e:
        parse_freeform(text, post=make_post(Resp(content="{}")))
    assert e.value.code == code


@pytest.mark.parametrize("status,code", [(401, "auth"), (403, "auth"), (429, "quota"), (404, "model"),
                                         (400, "bad_request"), (500, "error")])
def test_http_errors(status, code):
    with pytest.raises(FreeformError) as e:
        parse_freeform(SECRET_SENTENCE, post=make_post(Resp(status=status, raw={"error": "gsk_TESTKEY123"})))
    assert e.value.code == code
    assert SECRET_SENTENCE not in str(e.value) and "gsk_TESTKEY123" not in str(e.value)


def test_timeout_and_connection():
    with pytest.raises(FreeformError) as e:
        parse_freeform(SECRET_SENTENCE, post=make_post(exc=requests.Timeout("gsk_TESTKEY123 " + SECRET_SENTENCE)))
    assert e.value.code == "timeout"
    assert "gsk_TESTKEY123" not in str(e.value) and SECRET_SENTENCE not in str(e.value)
    with pytest.raises(FreeformError) as e:
        parse_freeform("x", post=make_post(exc=requests.ConnectionError("boom")))
    assert e.value.code == "error"


@pytest.mark.parametrize("resp", [
    Resp(content="not json"),
    Resp(content="[1, 2]"),
    Resp(content=None),
    Resp(raw={"unexpected": 1}),
    Resp(raw=ValueError("bad")),
])
def test_bad_response(resp):
    with pytest.raises(FreeformError) as e:
        parse_freeform(SECRET_SENTENCE, post=make_post(resp))
    assert e.value.code == "bad_response"
    assert SECRET_SENTENCE not in str(e.value)


def test_no_key(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY")
    with pytest.raises(FreeformError) as e:
        parse_freeform("x", post=make_post(Resp(content="{}")))
    assert e.value.code == "no_key"


def test_available(monkeypatch):
    assert freeform.freeform_available() is True
    monkeypatch.setenv("GROQ_API_KEY", "  ")
    assert freeform.freeform_available() is False
    monkeypatch.delenv("GROQ_API_KEY")
    assert freeform.freeform_available() is False


def test_models_lists_ids_only(monkeypatch, capsys):
    monkeypatch.setattr("core.keyfile.load_runtime_keys", lambda *a, **k: ())
    monkeypatch.setenv("GROQ_API_KEY", "k-secret")

    class R:
        status_code = 200

        def json(self):
            return {"data": [{"id": "b-model", "owned_by": "x"}, {"id": "a-model"}]}

    assert freeform._models(get=lambda *a, **k: R()) == 0
    out = capsys.readouterr().out
    assert out.split() == ["a-model", "b-model"] and "k-secret" not in out


# ---- 12/23 review: masking, grounding, area note, eval scorer ----
def _ok(data):
    return Resp(200, json.dumps(data, ensure_ascii=False))


def test_phone_and_email_masked_before_sending():
    for raw in ("010-1234-5678", "010 1234 5678", "010.1234.5678", "01012345678", "02-123-4567", "031 123 4567"):
        calls = []
        parse_freeform(f"가상로 12 1층 {raw} 카페", post=make_post(_ok({"address": "가상로 12"}), calls=calls))
        sent = calls[0][1]["json"]["messages"][1]["content"]
        assert "[연락처]" in sent and raw not in sent
    calls = []
    parse_freeform("a.b@example.com 가상로 12", post=make_post(_ok({}), calls=calls))
    assert "@" not in calls[0][1]["json"]["messages"][1]["content"]
    calls = []
    parse_freeform("가상로 12 1층 20평 카페", post=make_post(_ok({}), calls=calls))
    assert calls[0][1]["json"]["messages"][1]["content"] == "가상로 12 1층 20평 카페"  # nothing to mask


def test_address_must_appear_in_text():
    data = {"address": "가상구 가상로 12", "industry": "카페"}
    assert parse_freeform("가상로 12 카페", post=make_post(_ok(data))).address == "가상구 가상로 12"
    assert parse_freeform("가상로12 카페", post=make_post(_ok(data))).address == "가상구 가상로 12"
    assert parse_freeform("예시길 5 카페", post=make_post(_ok(data))).address is None  # invented
    assert parse_freeform("가상로 99 카페", post=make_post(_ok(data))).address is None  # other number
    lot = {"address": "가상구 샘플동 123-4"}
    assert parse_freeform("샘플동 123-4 1층", post=make_post(_ok(lot))).address == "가상구 샘플동 123-4"
    assert parse_freeform("샘플동 123 1층", post=make_post(_ok(lot))).address is None


def test_area_number_must_appear_and_note():
    ok = {"area_value": 20, "area_unit": "pyeong"}
    f = parse_freeform("가상로 12 20평", post=make_post(_ok(ok)))
    assert f.area == 66.1 and "면적을 확인하지 못했어요. 직접 입력해 주세요." not in f.notes
    f = parse_freeform("가상로 12 넓은 편", post=make_post(_ok(ok)))  # invented number, no unit in text: plain blank
    assert f.area is None and "면적을 확인하지 못했어요. 직접 입력해 주세요." not in f.notes
    f = parse_freeform("가상로 12 30㎡ 카페", post=make_post(_ok(ok)))  # unit number exists but differs: note
    assert f.area is None and "면적을 확인하지 못했어요. 직접 입력해 주세요." in f.notes
    f = parse_freeform("가상로 12 5000㎡", post=make_post(_ok({"area_value": 5000, "area_unit": "m2"})))
    assert f.area is None and "면적을 확인하지 못했어요. 직접 입력해 주세요." in f.notes  # out of range
    f = parse_freeform("가상로 12 30 정도", post=make_post(_ok({"area_value": 30, "area_unit": None})))
    assert f.area is None and "면적을 확인하지 못했어요. 직접 입력해 주세요." not in f.notes  # no unit: not mentioned
    f = parse_freeform("가상로 12 카페", post=make_post(_ok({})))  # never mentioned: plain blank note
    assert "면적을 확인하지 못했어요. 직접 입력해 주세요." not in f.notes
    assert any("비워 둔 칸" in n and "면적" in n for n in f.notes)


def test_area_needs_adjacent_unit():
    p20 = {"area_value": 20, "area_unit": "pyeong"}
    f = to_fill(p20, "가상로 20 1층 카페")
    assert f.area is None and freeform.AREA_UNCERTAIN_NOTE not in f.notes
    assert to_fill(p20, "가상로 20 1층 20평 카페").area == 66.1
    assert to_fill(p20, "가상로 20 1층 20 평 카페").area == 66.1
    assert to_fill({"area_value": 33, "area_unit": "m2"}, "가상로 20 1층 33㎡ 카페").area == 33.0
    assert to_fill({"area_value": 33, "area_unit": "m2"}, "가상로 20 1층 33 m2 카페").area == 33.0
    assert to_fill({"area_value": 33, "area_unit": "m2"}, "가상로 20 1층 33m² 카페").area == 33.0
    assert to_fill({"area_value": 33, "area_unit": "m2"}, "가상로 20 1층 33 제곱 미터 카페").area == 33.0
    assert to_fill({"area_value": 33, "area_unit": "m2"}, "가상로 20 1층 33제곱미터").area == 33.0


def test_score_cases_with_fake_post():
    cases = [
        {"text": "가상로 12 1층 20평 카페", "expect": {"address": "가상로 12", "floor": 1, "area": 66.1,
                                                      "industry": "카페", "franchise": None}},
        {"text": "예시길 3 2층 30㎡ 한식", "expect": {"address": "예시길 3", "floor": 2, "area": 30.0,
                                                    "industry": "한식", "franchise": False}},
        {"text": "x", "expect": {"address": None, "floor": None, "area": None, "industry": None, "franchise": None}},
    ]
    answers = iter([
        {"address": "가상구 가상로 12", "floor": 1, "area_value": 20, "area_unit": "pyeong", "industry": "카페"},
        {"address": "예시길 3", "floor": 1, "area_value": 30, "area_unit": "m2", "industry": "한식", "franchise": False},
        None,
    ])

    def post(url, **kw):
        a = next(answers)
        return Resp(500) if a is None else _ok(a)
    res = freeform.score_cases(cases, post=post)
    assert res["n"] == 3 and res["valid"] == 2
    assert res["hits"] == {"address": 2, "floor": 1, "area": 2, "industry": 2, "franchise": 2}


def test_cases_file_shape_and_fictional():
    import pathlib
    cases = json.loads(pathlib.Path(freeform.CASES_FILE).read_text(encoding="utf-8"))
    assert len(cases) == 20
    for c in cases:
        assert set(c["expect"]) == set(freeform.EVAL_FIELDS)
        assert any(w in c["text"] for w in ("가상로", "예시길", "샘플대로"))


def test_score_cases_counts_failures_by_code_and_retries_quota(monkeypatch):
    from core import freeform as ff

    monkeypatch.setenv("GROQ_API_KEY", "test-not-a-key")
    calls = {"n": 0}

    class Resp:
        status_code = 429

        def json(self):
            return {}

    def post(*a, **k):
        calls["n"] += 1
        return Resp()

    cases = [{"text": "가상로 12 1층 카페", "expect": {"address": "가상로 12"}}]
    res = ff.score_cases(cases, post=post, pause=0.01, sleep=lambda s: None)
    assert res["valid"] == 0 and res["errors"] == {"quota": 1}
    assert calls["n"] == 2  # one retry after a quota error


def test_non_finite_area_ignored_and_decimal_not_truncated():
    f_nan = to_fill({"area_value": float("nan"), "area_unit": "m2"}, "가상로 12 카페")
    f_inf = to_fill({"area_value": float("inf"), "area_unit": "m2"}, "가상로 12 카페")
    assert f_nan.area is None and freeform.AREA_UNCERTAIN_NOTE not in f_nan.notes
    assert f_inf.area is None and freeform.AREA_UNCERTAIN_NOTE not in f_inf.notes
    f_part = to_fill({"area_value": 20, "area_unit": "pyeong"}, "가상로 12 20.5평 카페")
    assert f_part.area is None and freeform.AREA_UNCERTAIN_NOTE in f_part.notes
    f_exact = to_fill({"area_value": 20.5, "area_unit": "pyeong"}, "가상로 12 20.5평 카페")
    assert f_exact.area == 67.8


def test_rejected_values_listed_as_blank():
    from core.freeform import to_fill
    for data in ({"area_value": 0, "area_unit": "m2"}, {"area_value": 9999, "area_unit": "m2"}):
        f = to_fill(data)
        assert f.area is None
        assert "면적" in [n for n in f.notes if "비워 둔 칸" in n][0]
    f = to_fill({"floor": 99})
    assert f.floor is None and "층" in [n for n in f.notes if "비워 둔 칸" in n][0]
