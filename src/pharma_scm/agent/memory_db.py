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
    with psycopg.connect(admin_dsn or config.ADMIN_DSN, autocommit=True) as conn:
        conn.execute(SETUP_SQL.replace("%(pw)s", sql.Literal(password).as_string(conn)))
    with psycopg.connect(mem_dsn or config.MEM_DSN, autocommit=True) as conn:
        conn.execute(MEMO_TABLE)
    with checkpointer(mem_dsn) as saver:
        saver.setup()


def checkpointer(mem_dsn=None):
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
    from langgraph.checkpoint.postgres import PostgresSaver
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool

    pool = ConnectionPool(mem_dsn or config.MEM_DSN, max_size=8, open=True,
                          kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row})
    return PostgresSaver(pool), pool


class PostgresMemoStore:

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
    import hashlib
    import os

    keys = [k.strip() for k in os.environ.get("PHARMA_API_KEY", "").split(",") if k.strip()]
    return [(k[:4] + "…", hashlib.sha256(k.encode()).hexdigest()[:8]) for k in keys]


def list_memos(conn, user=None):
    return conn.execute(f"SELECT user_id, body, updated_at FROM {SCHEMA}.user_memo"
                        + (" WHERE user_id = %s" if user else "") + " ORDER BY updated_at DESC",
                        (user,) if user else ()).fetchall()


def list_sessions(conn, user=None):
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
