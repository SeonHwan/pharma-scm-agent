"""기억 Postgres 저장소 시험(Postgres가 있을 때만). LLM은 가짜."""

import uuid

import psycopg
import pytest
from langchain_core.messages import HumanMessage

from pharma_scm import config
from pharma_scm.agent import memory as mem
from pharma_scm.agent import memory_db

from .test_memory import FakeLLM, lookup


@pytest.fixture
def store(needs_db):
    memory_db.setup()
    s = memory_db.PostgresMemoStore()
    uid = f"test-{uuid.uuid4().hex[:8]}"
    yield s, uid
    s.clear(uid)


def test_pg_memo_add_remove_clear(store):
    s, uid = store
    assert s.add(uid, "담당 창고 WH-BUS") == "저장함" and s.add(uid, "담당 창고 WH-BUS") == "이미 있음"
    s.add(uid, "담당 SKU: SKU-010")
    assert s.get(uid) == "담당 창고 WH-BUS\n담당 SKU: SKU-010" and s.get(uid + "x") == ""
    assert s.remove(uid, "담당 SKU: SKU-010") == "삭제함" and s.get(uid) == "담당 창고 WH-BUS"


@pytest.mark.parametrize("dsn,sql", [
    (config.MEM_DSN, "SELECT count(*) FROM public.products"),
    (config.RO_DSN, "SELECT count(*) FROM agent_memory.user_memo"),
])
def test_memory_and_query_accounts_are_separated(store, dsn, sql):
    with psycopg.connect(dsn) as conn, pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute(sql)


def test_pg_session_survives_graph_rebuild(store):
    s, uid = store
    sid = f"{uid}:sess"
    saver, pool = memory_db.open_checkpointer()
    try:
        for k in (1, 2):  # 서버 재시작처럼 그래프를 새로 만들어도 이전 턴을 이어 받음
            llm = FakeLLM()
            g = mem.build_memory_graph("S1", s, llm=llm, checkpointer=saver, tools=[lookup])
            mem.ask_turn(g, f"ask: SKU-00{k}", sid, uid)
        assert [m.content for m in llm.seen[-1] if isinstance(m, HumanMessage)] == ["ask: SKU-001", "ask: SKU-002"]
    finally:
        saver.delete_thread(sid)
        pool.close()
