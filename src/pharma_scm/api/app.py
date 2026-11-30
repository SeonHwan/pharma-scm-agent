"""FastAPI 서버: /ask(에이전트), /health(생존), /ready(준비), DELETE /memory(사용자 메모 삭제), /mcp(MCP 서버, 선택).

- 요청 ID 미들웨어(X-Request-ID), JSON 로그, 단계별(LLM·도구) 소요 시간
- API 키 인증(X-API-Key), 키별 rate limit, 전체 타임아웃, 동시 실행 상한
- 오류는 {"error": {"code", "message", "request_id"}} 형식으로 통일
- 대화 기억(설정 memory_enabled): /ask에 session_id를 주면 같은 세션의 이전 턴을 이어 받고(S2 요약),
  사용자(API 키) 메모를 붙임. session_id가 없으면 기억 없이 동작(기존과 같음)
"""

import asyncio
import hashlib
import hmac
import logging
import os
import re
import time
import uuid
from contextlib import asynccontextmanager

import anthropic
import psycopg
from fastapi import Depends, FastAPI, Header
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from .. import config
from ..agent import tracing
from ..agent.graph import build_graph
from ..agent.observability import TimingCallback
from ..agent.prompt import PROMPT_VERSION
from ..agent.tools import sop_index
from ..agent.run import ask
from .logging_json import request_id_var, setup_logging
from .ratelimit import RateLimiter
from ..typedefs import AgentFn

_RID = re.compile(r"[A-Za-z0-9_-]{1,64}")
log = logging.getLogger("pharma.api")


class ApiError(Exception):
    def __init__(self, status, code, message, headers=None):
        self.status, self.code, self.message, self.headers = status, code, message, headers or {}


class AskRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=1000)
    session_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,64}$")


def default_ready_checks():
    """외부 호출 없이 준비 상태만 확인(DB 연결, API 키 존재)."""
    config.load_env()
    checks = {}
    for name, dsn in (("db_readonly", config.RO_DSN), ("db_ext", config.EXT_DSN)):
        try:
            with psycopg.connect(dsn, connect_timeout=2) as conn:
                conn.execute("SELECT 1")
            checks[name] = "ok"
        except psycopg.Error as e:
            checks[name] = f"error:{type(e).__name__}"
    checks["anthropic_api_key"] = "ok" if os.environ.get("ANTHROPIC_API_KEY") else "error:missing"
    return checks


def make_real_agent(memo_store=None):
    """진짜 에이전트를 만들어 호출 함수 fn(question, callbacks, session_id=None, user_id=None)를 돌려줌.

    규정 검색 색인도 여기서 읽어 둠. 색인이 없거나 문서와 맞지 않으면 첫 요청이 아니라 서버 시작에서 실패.
    memo_store가 있으면(기억 켜짐) 모든 요청에 사용자 메모를 붙임.
    - session_id 없음: 메모만(이전 턴 없음). 기록은 요청이 끝나면 지움
    - session_id 있음: 메모 + 같은 세션의 이전 턴(S2 요약, Postgres 체크포인터)
    """
    sop_index()
    graph = build_graph()
    mem_graph = memo_graph = None
    if memo_store is not None:
        import uuid

        from langgraph.checkpoint.memory import InMemorySaver

        from ..agent.memory import ask_turn, build_memory_graph
        from ..agent.memory_db import open_checkpointer

        saver, _pool = open_checkpointer()  # 서버 수명 동안 열어 둠
        mem_graph = build_memory_graph("S2", memo_store, checkpointer=saver)
        memo_saver = InMemorySaver()
        memo_graph = build_memory_graph("S0", memo_store, checkpointer=memo_saver)

    def fn(q, cb, session_id=None, user_id=None):
        if user_id is not None and mem_graph is not None:
            if session_id is not None:
                # 세션은 API 키별로 나눔: 다른 키가 같은 session_id를 써도 남의 기록을 이어 받지 못함
                return ask_turn(mem_graph, q, f"{user_id}:{session_id}", user_id, callbacks=cb)
            tid = f"{user_id}:once-{uuid.uuid4().hex}"
            try:
                return ask_turn(memo_graph, q, tid, user_id, callbacks=cb)
            finally:
                memo_saver.delete_thread(tid)
        # 요청 ID(contextvar, to_thread로 스레드에 복사됨)로 트레이스 ID를 만들어 로그와 트레이스를 이음.
        return ask(q, graph, callbacks=cb,
                   trace={"name": "api_ask", "external_id": request_id_var.get(), "tags": ["api"],
                          "metadata": {"request_id": request_id_var.get()}})

    return fn


class AgentRunner:
    """에이전트 호출 함수를 만드는 방법(factory)을 들고 있다가 처음 필요할 때 한 번만 만듦.

    호출 함수가 만들어지는 곳은 get() 안의 한 줄뿐.
    """

    def __init__(self, factory):
        self._factory = factory
        self._fn: AgentFn | None = None

    def get(self):
        if self._fn is None:
            self._fn = self._factory()
        return self._fn

    def run(self, question, callbacks, session_id=None, user_id=None):
        if session_id is None and user_id is None:
            return self.get()(question, callbacks)
        return self.get()(question, callbacks, session_id=session_id, user_id=user_id)


def create_app(settings, agent_factory=None, ready_checks=None, memo_store=None):
    """agent_factory() -> fn(question, callbacks[, session_id, user_id]). 기본은 진짜 에이전트, 테스트는 가짜를 주입.

    memory_enabled면 memo_store(기본 Postgres)를 쓰고, 아니면 session_id 요청과 메모 API를 거절함.
    """
    if not settings.api_keys:
        raise RuntimeError("PHARMA_API_KEY가 설정되지 않았다(인증 없이 서버를 띄우지 않는다)")
    setup_logging()
    limiter = RateLimiter(settings.rate_limit_per_min)
    sem = asyncio.Semaphore(settings.max_concurrency)
    if settings.memory_enabled and memo_store is None:
        from ..agent.memory_db import PostgresMemoStore

        memo_store = PostgresMemoStore()
    if not settings.memory_enabled:
        memo_store = None
    agent = AgentRunner(agent_factory or (lambda: make_real_agent(memo_store)))

    mcp = None
    if settings.mcp_enabled:
        from .mcp_server import build_mcp

        def mcp_run(q, user_id):
            ok, _ = limiter.check(user_id)  # MCP는 HTTP 요청이 여러 번이라 도구 호출(ask) 단위로 셈
            if not ok:
                return {"answer": "오류: 요청이 너무 많다. 잠시 뒤 다시 시도", "error": None, "tools_called": []}
            # 서버 세션 기억은 쓰지 않음(session_id 없음). 기억이 켜져 있으면 사용자 메모를 붙임
            return agent.run(q, [], None, user_id if memo_store is not None else None)

        mcp = build_mcp(settings.api_keys, mcp_run, memo_store, settings.ask_timeout_s, sem)
        # stateless: 서버가 MCP 세션 상태를 들지 않음(컨테이너 여러 개에서도 동작). JSON 응답(SSE 없음)
        mcp_routes = mcp.streamable_http_app(streamable_http_path="/mcp", stateless_http=True,
                                             json_response=True).routes

    @asynccontextmanager
    async def lifespan(app):
        agent.get()  # 서버 시작 때 만들어 두면 모델 키가 없을 때 첫 요청이 아니라 시작에서 실패
        if mcp is None:
            yield
        else:
            async with mcp.session_manager.run():
                yield
        tracing.flush()  # 종료 때 보내지 않은 트레이스를 보냄(Langfuse가 꺼져 있으면 아무것도 안 함)

    app = FastAPI(title="pharma-scm-agent", lifespan=lifespan)
    key_bytes = [k.encode() for k in settings.api_keys]
    if mcp is not None:
        app.router.routes.extend(mcp_routes)

        @app.middleware("http")
        async def mcp_auth(request, call_next):
            """/mcp는 FastAPI 의존성(require_key)을 거치지 않으므로 여기서 키를 먼저 검사."""
            if request.url.path.startswith("/mcp"):
                given = (request.headers.get("x-api-key") or "").encode()
                if not given or not any(hmac.compare_digest(given, k) for k in key_bytes):
                    return _error(401, "unauthorized", "API 키가 없거나 올바르지 않다")
            return await call_next(request)

    @app.middleware("http")
    async def request_context(request, call_next):
        rid = request.headers.get("x-request-id", "")
        if not _RID.fullmatch(rid):
            rid = uuid.uuid4().hex
        token = request_id_var.set(rid)
        t0 = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers["X-Request-ID"] = rid
            return response
        finally:
            log.info("request", extra={"method": request.method, "path": request.url.path,
                                       "status": status,
                                       "duration_ms": round((time.perf_counter() - t0) * 1000, 1)})
            request_id_var.reset(token)

    def _error(status, code, message, headers=None):
        return JSONResponse({"error": {"code": code, "message": message,
                                       "request_id": request_id_var.get()}},
                            status_code=status, headers=headers)

    @app.exception_handler(ApiError)
    async def _api_error(request, exc):
        return _error(exc.status, exc.code, exc.message, exc.headers)

    @app.exception_handler(RequestValidationError)
    async def _validation(request, exc):
        fields = sorted({".".join(str(p) for p in e["loc"] if p != "body") for e in exc.errors()})
        return _error(422, "bad_request", f"요청 형식 오류: {', '.join(fields)}")

    @app.exception_handler(StarletteHTTPException)
    async def _http(request, exc):
        return _error(exc.status_code, "not_found" if exc.status_code == 404 else "http_error",
                      str(exc.detail))

    def require_key(x_api_key: str | None = Header(default=None)):
        given = (x_api_key or "").encode()
        if not any(hmac.compare_digest(given, k) for k in key_bytes) or not given:
            raise ApiError(401, "unauthorized", "API 키가 없거나 올바르지 않다")
        key_id = hashlib.sha256(given).hexdigest()[:8]
        ok, retry = limiter.check(key_id)
        if not ok:
            raise ApiError(429, "rate_limited", "요청이 너무 많다", {"Retry-After": str(retry)})
        return key_id

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/ready")
    def ready():
        checks = (ready_checks or default_ready_checks)()
        ok = all(v == "ok" for v in checks.values())
        return JSONResponse({"status": "ready" if ok else "not_ready", "checks": checks},
                            status_code=200 if ok else 503)

    @app.delete("/memory")
    def delete_memory(key_id=Depends(require_key)):
        if memo_store is None:
            raise ApiError(400, "memory_disabled", "대화 기억이 꺼져 있다")
        memo_store.clear(key_id)
        return {"deleted": True}

    @app.post("/ask")
    async def ask_endpoint(body: AskRequest, key_id=Depends(require_key)):
        if body.session_id is not None and memo_store is None:
            raise ApiError(400, "memory_disabled", "대화 기억이 꺼져 있어 session_id를 쓸 수 없다")
        cb = TimingCallback()
        t0 = time.perf_counter()

        async def run():
            async with sem:
                # 기억이 켜져 있으면 사용자(API 키 해시)를 넘겨 메모를 붙임
                uid = key_id if memo_store is not None else None
                return await asyncio.to_thread(agent.run, body.question, [cb], body.session_id, uid)

        try:
            result = await asyncio.wait_for(run(), settings.ask_timeout_s)
        except asyncio.TimeoutError:
            log.warning("ask_timeout", extra={"key_id": key_id, "stages": cb.stages})
            raise ApiError(504, "timeout", f"{settings.ask_timeout_s:g}초 안에 끝나지 않았다")
        except anthropic.RateLimitError:
            raise ApiError(503, "upstream_rate_limited", "모델 서비스가 요청을 제한하고 있다")
        except (anthropic.APIConnectionError, anthropic.APIStatusError) as e:
            log.error("upstream_error", extra={"error_type": type(e).__name__})
            raise ApiError(502, "upstream_error", "모델 서비스 호출에 실패했다")
        except Exception:
            log.exception("internal_error")
            raise ApiError(500, "internal_error", "내부 오류")
        latency_ms = round((time.perf_counter() - t0) * 1000, 1)
        info = {"key_id": key_id, "question_chars": len(body.question), "latency_ms": latency_ms,
                "trace_id": result.get("trace_id"),
                "tools_called": result["tools_called"], "tokens": result["tokens"],
                "stages": cb.stages, "error": result["error"], "api_refusal": result.get("api_refusal", False)}
        if result["error"] == "loop_limit":
            log.warning("ask_loop_limit", extra=info)
            raise ApiError(508, "loop_limit", "도구 호출 횟수 상한에 걸려 답을 만들지 못했다")
        if not (result["answer"] or "").strip():
            log.warning("ask_empty_answer", extra=info)
            raise ApiError(502, "empty_answer", "모델이 빈 답을 돌려줬다")
        log.info("ask", extra={**info, "answer_chars": len(result["answer"])})
        return {"request_id": request_id_var.get(), "session_id": body.session_id, "answer": result["answer"],
                "tools_called": result["tools_called"], "tokens": result["tokens"],
                "latency_ms": latency_ms, "stages": cb.stages, "prompt_version": PROMPT_VERSION,
                "trace_id": result.get("trace_id")}

    return app
