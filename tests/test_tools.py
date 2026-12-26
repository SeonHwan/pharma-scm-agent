import json

from pharma_scm.agent import tools as T


def test_query_db_rejected_without_touching_db():
    assert T.run_query_db("DROP TABLE products").startswith("오류(거부됨)")


def test_query_db_returns_rows(needs_db):
    d = json.loads(T.run_query_db("SELECT count(*) AS n FROM products"))
    assert d["rows"] == [[90]] and d["columns"] == ["n"] and d["truncated"] is False


def test_query_db_truncates_at_200_rows(needs_db):
    d = json.loads(T.run_query_db("SELECT order_item_id FROM sales_orders"))
    assert d["row_count"] == 200 and d["truncated"] is True


def test_get_shortage_current(needs_db):
    d = json.loads(T.run_get_shortage("Clonazepam Tablet"))
    assert d["found"] and d["summary_status"] == "결품 중" and d["record_count"] == 40


def test_get_shortage_no_record(needs_db):
    d = json.loads(T.run_get_shortage("Gabapentin Capsule"))
    assert d["found"] is False and d["summary_status"] == "기록 없음"
