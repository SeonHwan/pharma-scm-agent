"""MCP 서버(A안) 시험. 가짜 에이전트, 실제 HTTP 서버(uvicorn 스레드)와 공식 MCP 클라이언트로 전 경로 확인."""

import socket
import threading
import time

import anyio
import pytest
import uvicorn
from fastapi.testclient import TestClient
from mcp.client.client import Client
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

from pharma_scm.agent.memory import InMemoryMemoStore
from pharma_scm.api.app import create_app
from pharma_scm.api.mcp_server import MEMO_INSTRUCTIONS, build_mcp, key_id_of
from pharma_scm.api.settings import Settings

K1, K2 = "test-key-1", "test-key-2"


def make_app(memory=True):
    seen, store = [], InMemoryMemoStore()

    def fn(q, cb, session_id=None, user_id=None):
        seen.append((q, session_id, user_id))
        return {"answer": f"근거\n최종 답: {len(seen)}", "tools_called": ["query_db"], "error": None,
                "tokens": {"input": 1, "output": 1, "llm_calls": 1}}
    s = Settings(api_keys=(K1, K2), memory_enabled=memory, mcp_enabled=True)
    app = create_app(s, agent_factory=lambda: fn, ready_checks=lambda: {"db_readonly": "ok"}, memo_store=store)
    return app, seen, store


@pytest.fixture
def server(request):
    app, seen, store = make_app(memory=getattr(request, "param", True))
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    for _ in range(100):
        if srv.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}/mcp", seen, store
    srv.should_exit = True
    t.join(5)


def run(url, key, fn):
    async def main():
        transport = streamable_http_client(url, http_client=create_mcp_http_client(headers={"X-API-Key": key}))
        async with Client(transport) as c:
            return await fn(c)
    return anyio.run(main)


async def tool_names(c):
    return sorted(t.name for t in (await c.list_tools()).tools)


def text(res):
    return res.content[0].text


def test_mcp_requires_api_key():
    app, seen, _ = make_app()
    with TestClient(app) as c:
        for h in ({}, {"X-API-Key": "wrong"}):
            r = c.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, headers=h)
            assert r.status_code == 401 and r.json()["error"]["code"] == "unauthorized"
    assert not seen


def test_mcp_disabled_has_no_route():
    s = Settings(api_keys=(K1,))
    app = create_app(s, agent_factory=lambda: (lambda q, cb: {}), ready_checks=lambda: {"db_readonly": "ok"})
    with TestClient(app) as c:
        assert c.post("/mcp", json={}, headers={"X-API-Key": K1}).status_code == 404


def test_mcp_ask_passes_user_and_no_session(server):
    url, seen, _ = server
    assert run(url, K1, tool_names) == ["ask", "clear_user_memo", "get_user_memo", "save_user_memo"]
    out = run(url, K1, lambda c: c.call_tool("ask", {"question": "SKU-019 성분의 결품 상태는?"}))
    assert text(out).endswith("최종 답: 1")
    assert seen == [("SKU-019 성분의 결품 상태는?", None, key_id_of(K1))]


def test_mcp_memo_tools_are_per_key(server):
    url, _, store = server
    store.add(key_id_of(K1), "담당 창고 WH-BUS")
    store.add(key_id_of(K2), "담당 창고 WH-DAE")
    assert text(run(url, K1, lambda c: c.call_tool("get_user_memo", {}))) == "담당 창고 WH-BUS"
    assert text(run(url, K1, lambda c: c.call_tool("clear_user_memo", {}))) == "메모를 지웠다"
    assert text(run(url, K1, lambda c: c.call_tool("get_user_memo", {}))) == "(메모 없음)"
    assert store.get(key_id_of(K2)) == "담당 창고 WH-DAE"


@pytest.mark.parametrize("server", [False], indirect=True)
def test_mcp_without_memory_exposes_only_ask_and_no_user(server):
    url, seen, _ = server
    assert run(url, K1, tool_names) == ["ask"]
    run(url, K1, lambda c: c.call_tool("ask", {"question": "q"}))
    assert seen == [("q", None, None)]


def test_mcp_rejects_empty_question(server):
    url, seen, _ = server
    assert text(run(url, K1, lambda c: c.call_tool("ask", {"question": "  "}))).startswith("오류")
    assert not seen


def test_mcp_save_user_memo_checks_and_is_per_key(server):
    url, seen, store = server
    ok = "담당 창고는 WH-INC. 창고를 말하지 않으면 WH-INC 기준"
    assert text(run(url, K1, lambda c: c.call_tool("save_user_memo", {"line": ok}))) == "저장함"
    assert text(run(url, K1, lambda c: c.call_tool("save_user_memo", {"line": ok}))) == "이미 있음"
    for bad in ("SKU-034의 가용 재고는 0이야", "SKU-019 성분은 결품 중", "SKU-020 재고 17507"):
        assert text(run(url, K1, lambda c: c.call_tool("save_user_memo", {"line": bad}))).startswith("거절")
    assert store.get(key_id_of(K1)) == ok
    assert store.get(key_id_of(K2)) == ""
    assert not seen  # 서버 에이전트(LLM)를 거치지 않음


def test_mcp_memo_instructions_only_with_memory():
    fn = lambda q, uid: {"answer": "x"}  # noqa: E731
    assert build_mcp([K1], fn, InMemoryMemoStore()).instructions.endswith(MEMO_INSTRUCTIONS)
    assert "save_user_memo" not in build_mcp([K1], fn).instructions
