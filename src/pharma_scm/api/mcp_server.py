"""MCP 서버(A안): 에이전트 전체를 도구 `ask` 하나로 노출. 사용자 Claude가 이 서버를 거쳐 데이터에 접근함.

- 전송: Streamable HTTP(`/mcp`), stateless(서버가 MCP 세션 상태를 들지 않음, 컨테이너 여러 개에서도 동작), JSON 응답
- 인증: `/ask`와 같은 X-API-Key. 키 해시(key_id)가 user_id. 인증·rate limit은 FastAPI 미들웨어(app.py)에서 먼저 검사
- 도구: ask(question). 기억이 켜져 있으면 save_user_memo, get_user_memo, clear_user_memo도 노출
  - 메모 저장은 save_user_memo(코드 검사 후 저장)로 클라이언트가 직접 함. ask 안에서 서버 에이전트가 저장하는 경로도 남음
  - 메모 안내는 instructions에도 넣음: Claude Code는 MCP 도구 설명을 필요할 때만 읽지만 instructions는 항상 읽음
- 서버 세션 기억은 노출하지 않음: 대화 맥락은 사용자 Claude가 들고, ask에는 완결된 질문을 넘김
"""

import asyncio
import hashlib
import hmac
import logging

from mcp.server.mcpserver import Context, MCPServer

from ..agent.memory import check_memo_line

log = logging.getLogger("pharma.mcp")

INSTRUCTIONS = ("제약 SCM 재고·결품·SOP 질의 서버. 데이터(합성, 기준일 2026-11-01)는 이 서버만 조회할 수 있다. "
                "재고·발주·판매 수치, 외부 결품 상태, SOP 규정 질문은 ask 도구로 묻는다.")
MEMO_INSTRUCTIONS = ("\n\n사용자 메모: 사용자가 담당 창고·담당 SKU처럼 앞으로 계속 적용할 조회 범위를 기억해 달라고 하면 "
                     "save_user_memo로 이 서버에 저장한다. 서버 메모는 이 사용자의 모든 클라이언트에서 서버가 조회 조건으로 "
                     "적용한다. 재고 수치·결품 상태 같은 데이터 값은 저장하지 않는다(서버가 거절한다).")

ASK_DESC = """제약 SCM 데이터 질의 에이전트에 질문 하나를 보내 답을 받는다.
재고·발주·판매·리드타임 수치, 성분별 외부 결품 상태(openFDA 스냅샷), 물류센터 SOP 규정을 답한다.
서버 에이전트가 읽기 전용 DB와 규정 검색으로 조회해 근거와 함께 답하고, 마지막 줄은 `최종 답: ...`이다.
- question은 이 도구만 보고 이해되는 **완결된 문장**으로 쓴다. 서버는 이전 대화를 모른다.
  "그 품목", "그중" 같은 말은 앞 대화의 SKU·성분명·조건으로 바꿔 쓴다(예: "그 품목의 결품 상태는?" → "SKU-019 성분의 결품 상태는?").
- 앞 답에서 나온 목록을 조건으로 쓰면 그 목록을 질문에 그대로 넣는다.
- 사용자가 "기억해 줘"라고 하는 조회 범위(예: 담당 창고)는 이 도구가 아니라 save_user_memo로 저장한다(기억이 켜진 서버).
- 수치·상태는 이 도구의 답을 그대로 쓰고 바꾸지 않는다."""


def key_id_of(key):
    return hashlib.sha256(key.encode()).hexdigest()[:8]


def build_mcp(api_keys, agent_run, memo_store=None, timeout_s=60.0, semaphore=None):
    """agent_run(question, user_id) -> ask 결과 dict(run.ask 형식). rate limit과 메모 적용 여부는 호출하는 쪽(app)이 정함."""
    keys = [k.encode() for k in api_keys]
    sem = semaphore or asyncio.Semaphore(8)
    mcp = MCPServer(name="pharma-scm", instructions=INSTRUCTIONS + (MEMO_INSTRUCTIONS if memo_store is not None else ""))

    def user_of(ctx):
        """미들웨어가 이미 검사했지만, 도구 안에서도 키를 다시 확인함(헤더만 믿지 않음)."""
        given = ((ctx.headers or {}).get("x-api-key") or "").encode()
        if not given or not any(hmac.compare_digest(given, k) for k in keys):
            raise PermissionError("API 키가 없거나 올바르지 않다")
        return key_id_of(given.decode())

    @mcp.tool(description=ASK_DESC)
    async def ask(question: str, ctx: Context) -> str:
        uid = user_of(ctx)
        q = (question or "").strip()
        if not q or len(q) > 1000:
            return "오류: question은 1~1000자여야 한다"
        try:
            async with sem:
                r = await asyncio.wait_for(asyncio.to_thread(agent_run, q, uid), timeout_s)
        except asyncio.TimeoutError:
            log.warning("mcp_ask_timeout", extra={"key_id": uid})
            return f"오류: {timeout_s:g}초 안에 끝나지 않았다"
        log.info("mcp_ask", extra={"key_id": uid, "question_chars": len(q), "tools_called": r.get("tools_called"),
                                   "tokens": r.get("tokens"), "error": r.get("error"),
                                   "api_refusal": r.get("api_refusal", False)})
        if r.get("error") == "loop_limit":
            return "오류: 도구 호출 횟수 상한에 걸려 답을 만들지 못했다"
        return r.get("answer") or "오류: 빈 답"

    if memo_store is not None:
        @mcp.tool(description="이 사용자(API 키)의 서버 메모에 한 줄 저장한다. 담당 창고·담당 SKU처럼 앞으로 계속 적용할 조회 "
                              "범위를 사용자가 기억해 달라고 할 때 쓴다. 예: '담당 창고는 WH-INC. 창고를 말하지 않으면 WH-INC 기준'. "
                              "재고 수치·결품 상태 같은 데이터 값은 거절된다.")
        async def save_user_memo(line: str, ctx: Context) -> str:
            uid = user_of(ctx)
            why = check_memo_line(line)  # 서버 에이전트의 update_memory와 같은 코드 검사(LLM 판단 없이 데이터 값 거절)
            res = f"거절: {why}" if why else await asyncio.to_thread(memo_store.add, uid, line)
            log.info("mcp_save_user_memo", extra={"key_id": uid, "result": res[:20]})
            return res

        @mcp.tool(description="이 사용자(API 키)의 서버 메모(담당 창고 같은 범위·선호)를 보여 준다. 비어 있으면 '(메모 없음)'.")
        async def get_user_memo(ctx: Context) -> str:
            return await asyncio.to_thread(memo_store.get, user_of(ctx)) or "(메모 없음)"

        @mcp.tool(description="이 사용자(API 키)의 서버 메모를 모두 지운다. 사용자가 메모 삭제를 요청할 때만 쓴다.")
        async def clear_user_memo(ctx: Context) -> str:
            await asyncio.to_thread(memo_store.clear, user_of(ctx))
            return "메모를 지웠다"

    return mcp
