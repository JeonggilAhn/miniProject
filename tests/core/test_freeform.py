import json

import pytest
import requests

from core import freeform
from core.freeform import FreeformError, FormFill, parse_freeform, to_fill

SECRET_SENTENCE = "비밀문장 서울 종로구 북촌로2길 14 2층 20평 카페"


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
    f = to_fill({"address": "종로구 북촌로2길 14", "floor": 2, "area_value": 20, "area_unit": "pyeong",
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
    f = to_fill({"address": "종로구 북촌로2길 14", "industry": "한식", "franchise": False})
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
    content = json.dumps({"address": "종로구 북촌로2길 14", "floor": 2, "area_value": 20, "area_unit": "pyeong",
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
                                         (400, "model"), (500, "error")])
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
