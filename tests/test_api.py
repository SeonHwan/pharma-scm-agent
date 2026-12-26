import io
import json
import logging
import time

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from pharma_scm.agent.graph import build_graph
from pharma_scm.agent.run import ask
from pharma_scm.api.app import create_app
from pharma_scm.api.logging_json import JsonFormatter
from pharma_scm.api.settings import Settings

from .conftest import FakeChat

KEY = {"X-API-Key": "test-key-1"}


def ok_result(answer="근거\n최종 답: 9", tools=("query_db",), error=None):
    return {"answer": answer, "tools_called": list(tools), "error": error,
            "tokens": {"input": 10, "output": 5, "llm_calls": 2}}


def make(ask_fn=None, **kw):
    s = Settings(api_keys=("test-key-1", "test-key-2"), **kw)
    return TestClient(create_app(s, agent_factory=lambda: ask_fn or (lambda q, cb: ok_result()),
                                 ready_checks=kw.pop("ready", lambda: {"db_readonly": "ok"})))


def err(r):
    return r.json()["error"]


def _raise(exc):
    def f(q, cb):
        raise exc
    return f


def test_refuses_to_start_without_api_key():
    with pytest.raises(RuntimeError):
        create_app(Settings(api_keys=()), agent_factory=lambda: (lambda q, cb: ok_result()))


@pytest.mark.parametrize("headers", [{}, {"X-API-Key": "wrong"}, {"X-API-Key": ""}])
def test_ask_requires_valid_key(headers):
    r = make().post("/ask", json={"question": "q"}, headers=headers)
    assert r.status_code == 401 and err(r)["code"] == "unauthorized"


def test_ask_success_shape_and_second_key():
    c = make()
    for k in ("test-key-1", "test-key-2"):
        r = c.post("/ask", json={"question": "  재고는?  "}, headers={"X-API-Key": k})
        assert r.status_code == 200
        b = r.json()
        assert b["answer"].endswith("최종 답: 9") and b["tools_called"] == ["query_db"]
        assert b["prompt_version"] and b["request_id"] == r.headers["X-Request-ID"]


def test_timeout_returns_504():
    c = make(ask_fn=lambda q, cb: time.sleep(1.0) or ok_result(), ask_timeout_s=0.1)
    r = c.post("/ask", json={"question": "q"}, headers=KEY)
    assert r.status_code == 504 and err(r)["code"] == "timeout"


def test_internal_error_does_not_leak_details():
    c = make(ask_fn=_raise(RuntimeError("secret connection string")))
    r = c.post("/ask", json={"question": "q"}, headers=KEY)
    assert r.status_code == 500 and err(r)["code"] == "internal_error"
    assert "secret" not in r.text


def test_rate_limit_per_key_with_retry_after():
    c = make(rate_limit_per_min=2)
    for _ in range(2):
        assert c.post("/ask", json={"question": "q"}, headers=KEY).status_code == 200
    r = c.post("/ask", json={"question": "q"}, headers=KEY)
    assert r.status_code == 429 and err(r)["code"] == "rate_limited" and int(r.headers["Retry-After"]) >= 1
    other = c.post("/ask", json={"question": "q"}, headers={"X-API-Key": "test-key-2"})
    assert other.status_code == 200
    assert c.get("/health").status_code == 200


@pytest.fixture
def log_lines():
    buf = io.StringIO()
    h = logging.StreamHandler(buf)
    h.setFormatter(JsonFormatter())
    lg = logging.getLogger("pharma")
    lg.addHandler(h)
    yield lambda: [json.loads(x) for x in buf.getvalue().splitlines()]
    lg.removeHandler(h)


def test_logs_are_json_with_request_id_status_and_timings(log_lines):
    g = build_graph(FakeChat(script=[AIMessage(content="거절\n최종 답: 거절")]))
    c = make(ask_fn=lambda q, cb: ask(q, g, callbacks=cb))
    r = c.post("/ask", json={"question": "비밀 질문 내용"}, headers={**KEY, "X-Request-ID": "rid-1"})
    assert r.status_code == 200 and r.json()["stages"][0]["stage"] == "llm"
    lines = [x for x in log_lines() if x["request_id"] == "rid-1"]
    msgs = {x["msg"]: x for x in lines}
    assert msgs["request"]["status"] == 200 and msgs["request"]["duration_ms"] >= 0
    assert msgs["ask"]["question_chars"] == 8 and msgs["ask"]["tokens"]["llm_calls"] == 1
    assert msgs["ask"]["stages"][0]["stage"] == "llm"
    assert "비밀 질문 내용" not in json.dumps(lines, ensure_ascii=False)
    assert "test-key-1" not in json.dumps(lines)


def make_mem(memory_enabled=True):
    from pharma_scm.agent.memory import InMemoryMemoStore

    seen, store = [], InMemoryMemoStore()

    def fn(q, cb, session_id=None, user_id=None):
        seen.append((session_id, user_id))
        return ok_result()
    s = Settings(api_keys=("test-key-1", "test-key-2"), memory_enabled=memory_enabled)
    app = create_app(s, agent_factory=lambda: fn, ready_checks=lambda: {"db_readonly": "ok"}, memo_store=store)
    return TestClient(app), seen, store


def test_session_id_passes_key_scoped_user_and_is_echoed():
    c, seen, _ = make_mem()
    r1 = c.post("/ask", json={"question": "q", "session_id": "abc-1"}, headers=KEY)
    c.post("/ask", json={"question": "q", "session_id": "abc-1"}, headers={"X-API-Key": "test-key-2"})
    assert r1.status_code == 200 and r1.json()["session_id"] == "abc-1"
    (s1, u1), (s2, u2) = seen
    assert s1 == s2 == "abc-1" and u1 != u2 and len(u1) == 8


def test_no_session_id_still_passes_user_for_memo():
    c, seen, _ = make_mem()
    assert c.post("/ask", json={"question": "q"}, headers=KEY).status_code == 200
    assert seen[0][0] is None and len(seen[0][1]) == 8


def test_memory_disabled_keeps_old_two_arg_call():
    calls = []
    s = Settings(api_keys=("test-key-1",))
    app = create_app(s, agent_factory=lambda: (lambda q, cb: calls.append(q) or ok_result()),
                     ready_checks=lambda: {"db_readonly": "ok"})
    assert TestClient(app).post("/ask", json={"question": "q"}, headers=KEY).status_code == 200 and calls == ["q"]


def test_bad_session_id_rejected():
    c, _, _ = make_mem()
    r = c.post("/ask", json={"question": "q", "session_id": "../x"}, headers=KEY)
    assert r.status_code == 422


def test_memory_disabled_rejects_session_and_delete():
    c, seen, _ = make_mem(memory_enabled=False)
    assert err(c.post("/ask", json={"question": "q", "session_id": "a"}, headers=KEY))["code"] == "memory_disabled"
    assert err(c.delete("/memory", headers=KEY))["code"] == "memory_disabled" and not seen


def test_delete_memory_clears_only_own_memo():
    c, _, store = make_mem()
    import hashlib
    k1, k2 = (hashlib.sha256(k.encode()).hexdigest()[:8] for k in ("test-key-1", "test-key-2"))
    store.add(k1, "담당 창고 WH-BUS")
    store.add(k2, "담당 창고 WH-DAE")
    assert c.delete("/memory", headers=KEY).json() == {"deleted": True}
    assert store.get(k1) == "" and store.get(k2) == "담당 창고 WH-DAE"
