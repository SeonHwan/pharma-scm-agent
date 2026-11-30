"""대화 기억의 Postgres 저장소(API용). 평가는 메모리 내 저장소를 씀(agent/memory.py).

- 스키마 agent_memory, 쓰기 계정 pharma_mem. 에이전트 조회용 읽기 전용 계정(pharma_ro, pharma_ext)과 분리
- 세션 기록: langgraph-checkpoint-postgres의 PostgresSaver(테이블은 setup()이 agent_memory에 만듦)
- 메모 문서: agent_memory.user_memo(user_id, body, updated_at). 사용자당 한 행
- 데이터 재구축(build.py)과 따로 둠: 재구축해도 기억은 지워지지 않음

준비(관리자 DSN으로 한 번): uv run python -m pharma_scm.agent.memory_db setup
관리자 조회:
  uv run python -m pharma_scm.agent.memory_db keyid                 # .env의 API 키별 user_id(키 해시 8자)
  uv run python -m pharma_scm.agent.memory_db show                  # 사용자 메모 전체, 세션 목록
  uv run python -m pharma_scm.agent.memory_db show --user <user_id> # 그 사용자의 메모와 세션만
  uv run python -m pharma_scm.agent.memory_db show --session <user_id:session_id>  # 세션 대화 내용
"""

import argparse
import json

import psycopg
from psycopg import sql

from .. import config
from .memory import MEMO_MAX_CHARS

SCHEMA = "agent_memory"
ROLE = "pharma_mem"

SETUP_SQL = f"""
DO $$ BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{ROLE}') THEN
        CREATE ROLE {ROLE} LOGIN PASSWORD %(pw)s;
    END IF;
END $$;
CREATE SCHEMA IF NOT EXISTS {SCHEMA} AUTHORIZATION {ROLE};
ALTER ROLE {ROLE} SET search_path = {SCHEMA};
ALTER ROLE {ROLE} SET statement_timeout = '5s';
"""

MEMO_TABLE = f"""
CREATE TABLE IF NOT EXISTS {SCHEMA}.user_memo (
    user_id    text PRIMARY KEY,
    body       text NOT NULL DEFAULT '',
    updated_at timestamptz NOT NULL DEFAULT now()
)"""


def setup(admin_dsn=None, mem_dsn=None, password="local-dev-only"):
    """역할·스키마(관리자), 메모 테이블과 체크포인터 테이블(기억 계정). 여러 번 실행해도 됨."""
    with psycopg.connect(admin_dsn or config.ADMIN_DSN, autocommit=True) as conn:
        # DO 블록 안에는 바인드 변수를 못 쓰므로 비밀번호는 리터럴로 안전하게 넣음
        conn.execute(SETUP_SQL.replace("%(pw)s", sql.Literal(password).as_string(conn)))
    with psycopg.connect(mem_dsn or config.MEM_DSN, autocommit=True) as conn:
        conn.execute(MEMO_TABLE)
    with checkpointer(mem_dsn) as saver:
        saver.setup()


def checkpointer(mem_dsn=None):
    """with checkpointer() as saver: ... (연결 풀을 열고 닫음)."""
    from contextlib import contextmanager

    from langgraph.checkpoint.postgres import PostgresSaver
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool

    @contextmanager
    def _cm():
        with ConnectionPool(mem_dsn or config.MEM_DSN, max_size=8, open=True,
                            kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row}) as pool:
            yield PostgresSaver(pool)

    return _cm()


def open_checkpointer(mem_dsn=None):
    """서버 수명 동안 쓰는 체크포인터(연결 풀을 열어 둠). 반환: (saver, pool). 종료 때 pool.close()."""
    from langgraph.checkpoint.postgres import PostgresSaver
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool

    pool = ConnectionPool(mem_dsn or config.MEM_DSN, max_size=8, open=True,
                          kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row})
    return PostgresSaver(pool), pool


class PostgresMemoStore:
    """InMemoryMemoStore와 같은 인터페이스. 행 잠금(SELECT ... FOR UPDATE)으로 동시 수정을 막음."""

    def __init__(self, dsn=None):
        self.dsn = dsn or config.MEM_DSN

    def _lines(self, conn, uid, lock=False):
        row = conn.execute(f"SELECT body FROM {SCHEMA}.user_memo WHERE user_id = %s"
                           + (" FOR UPDATE" if lock else ""), (uid,)).fetchone()
        return [x for x in (row[0].split("\n") if row and row[0] else []) if x]

    def _save(self, conn, uid, lines):
        conn.execute(f"INSERT INTO {SCHEMA}.user_memo (user_id, body, updated_at) VALUES (%s, %s, now()) "
                     "ON CONFLICT (user_id) DO UPDATE SET body = EXCLUDED.body, updated_at = now()",
                     (uid, "\n".join(lines)))

    def get(self, user_id):
        with psycopg.connect(self.dsn) as conn:
            return "\n".join(self._lines(conn, user_id))

    def add(self, user_id, line):
        line = line.strip()
        with psycopg.connect(self.dsn) as conn, conn.transaction():
            conn.execute(f"INSERT INTO {SCHEMA}.user_memo (user_id) VALUES (%s) ON CONFLICT DO NOTHING", (user_id,))
            lines = self._lines(conn, user_id, lock=True)
            if line in lines:
                return "이미 있음"
            if len("\n".join([*lines, line])) > MEMO_MAX_CHARS:
                return f"오류: 메모가 {MEMO_MAX_CHARS}자를 넘음. 지울 줄을 골라 remove한 뒤 다시 추가"
            self._save(conn, user_id, [*lines, line])
        return "저장함"

    def remove(self, user_id, line):
        with psycopg.connect(self.dsn) as conn, conn.transaction():
            lines = self._lines(conn, user_id, lock=True)
            if line.strip() not in lines:
                return "오류: 그런 줄이 없음"
            lines.remove(line.strip())
            self._save(conn, user_id, lines)
        return "삭제함"

    def clear(self, user_id):
        with psycopg.connect(self.dsn) as conn:
            conn.execute(f"DELETE FROM {SCHEMA}.user_memo WHERE user_id = %s", (user_id,))


def key_ids():
    """[(가린 키, user_id)]. API의 require_key와 같은 방식(sha256 앞 8자)."""
    import hashlib
    import os

    keys = [k.strip() for k in os.environ.get("PHARMA_API_KEY", "").split(",") if k.strip()]
    return [(k[:4] + "…", hashlib.sha256(k.encode()).hexdigest()[:8]) for k in keys]


def list_memos(conn, user=None):
    return conn.execute(f"SELECT user_id, body, updated_at FROM {SCHEMA}.user_memo"
                        + (" WHERE user_id = %s" if user else "") + " ORDER BY updated_at DESC",
                        (user,) if user else ()).fetchall()


def list_sessions(conn, user=None):
    """[(thread_id, 체크포인트 수, 마지막 시각)]. thread_id = user_id:session_id."""
    return conn.execute(f"SELECT thread_id, count(*), max(checkpoint->>'ts') FROM {SCHEMA}.checkpoints"
                        + (" WHERE thread_id LIKE %s" if user else "") + " GROUP BY 1 ORDER BY 3 DESC",
                        (f"{user}:%",) if user else ()).fetchall()


def show_session(thread_id):
    from .memory import _text

    with checkpointer() as saver:
        t = saver.get_tuple({"configurable": {"thread_id": thread_id}})
    if t is None:
        print(f"세션 없음: {thread_id}")
        return
    vals = t.checkpoint["channel_values"]
    if vals.get("summary"):
        print(f"[요약]\n{vals['summary']}\n")
    for m in vals.get("messages", []):
        calls = getattr(m, "tool_calls", None)
        body = _text(m.content)
        if calls:
            body = (body + " " if body else "") + "도구 호출: " + ", ".join(
                f"{c['name']}({json.dumps(c['args'], ensure_ascii=False)[:120]})" for c in calls)
        print(f"[{m.type}] {body[:400]}")


def show(user=None, session=None):
    if session:
        show_session(session)
        return
    with psycopg.connect(config.MEM_DSN) as conn:
        memos, sessions = list_memos(conn, user), list_sessions(conn, user)
    print(f"사용자 메모 {len(memos)}개")
    for uid, body, ts in memos:
        print(f"  {uid} ({ts:%Y-%m-%d %H:%M}): " + (body.replace(chr(10), " | ") or "(빈 메모)"))
    print(f"세션 {len(sessions)}개(user_id:session_id, 체크포인트 수, 마지막 시각)")
    for tid, n, ts in sessions:
        print(f"  {tid}  {n}  {ts}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["setup", "show", "keyid"])
    ap.add_argument("--user")
    ap.add_argument("--session")
    a = ap.parse_args()
    config.load_env()
    if a.cmd == "setup":
        setup()
        print(f"{SCHEMA} 스키마, {ROLE} 계정, 메모·체크포인터 테이블 준비 완료")
    elif a.cmd == "keyid":
        for masked, uid in key_ids():
            print(f"{masked}  →  user_id {uid}")
    else:
        show(a.user, a.session)


if __name__ == "__main__":
    main()
