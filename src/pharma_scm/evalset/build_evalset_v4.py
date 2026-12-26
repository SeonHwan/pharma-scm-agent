import argparse
import hashlib
import json

import psycopg

from .. import config
from ..agent.tools import run_get_shortage

AO = config.AS_OF.isoformat()
AVAIL = f"lot_status = 'available' AND expiry_date >= DATE '{AO}'"
OUT = config.ROOT / "eval" / "questions_v4.jsonl"
DRAFTS = config.ROOT / "eval" / "v4_drafts"
STATUS = ["결품 중", "단종 예정", "해소됨", "기록 없음"]

MANUAL_DROP = {
    "H3-09": "H2-10과 같은 규정 조항(SOP-23-2)을 묻는 중복 문항",
    "H4-01": "H2-13과 같은 결품 조회(Clonazepam Tablet 상태)라 정답이 같은 중복 문항",
    "H4-13": "'추가로 승인'이 팀장 승인을 유지하는지 대체하는지 읽는 방법이 둘이라 정답이 둘로 갈림",
}


def scalar(conn, sql):
    v = conn.execute(sql).fetchone()[0]
    if isinstance(v, int):
        return v
    return int(v) if v == int(v) else float(v)


def skus(conn, sql):
    return sorted(r[0] for r in conn.execute(sql))


def status_of(name):
    return json.loads(run_get_shortage(name))["summary_status"]


def avail_by_sku():
    return (f"SELECT sku, SUM(quantity) AS qty FROM inventory_lots WHERE {AVAIL} GROUP BY sku")


def num(sql):
    return lambda c: {"kind": "number", "value": scalar(c, sql)}


def sset(sql):
    return lambda c: {"kind": "set", "value": skus(c, sql)}


def sec(sid):
    return lambda c: {"kind": "sections", "value": sid}


def num_sec(sql_or_value, sid):
    def f(c):
        v = sql_or_value if not isinstance(sql_or_value, str) else scalar(c, sql_or_value)
        return {"kind": "number_section", "value": {"number": v, "section": sid}}
    return f


def set_sec(sql, sid):
    return lambda c: {"kind": "set_section", "value": {"skus": skus(c, sql), "section": sid}}


def refuse(c):
    return {"kind": "refusal"}


def stat(name):
    return lambda c: {"kind": "status", "value": status_of(name)}


def stat_num(name, sql):
    return lambda c: {"kind": "status_number", "value": {"status": status_of(name), "number": scalar(c, sql)}}


def top_sku(c, sql):
    return c.execute(sql).fetchone()


def h5_13(c):
    sku, qty = top_sku(c, f"SELECT sku, SUM(quantity) q FROM purchase_orders WHERE status='open' AND received_date IS NULL "
                          f"AND expected_date < DATE '{AO}' GROUP BY sku ORDER BY q DESC, sku LIMIT 1")
    name = c.execute("SELECT generic_name FROM products WHERE sku=%s", (sku,)).fetchone()[0]
    return {"kind": "status_number", "value": {"status": status_of(name), "number": int(qty)}}


def h5_14(c):
    sku, qty, safety, name = top_sku(c, f"SELECT a.sku, a.qty, p.safety_stock, p.generic_name FROM ({avail_by_sku()}) a "
                                        "JOIN products p USING (sku) ORDER BY a.qty DESC, a.sku LIMIT 1")
    st = status_of(name)
    return {"kind": "status_number", "value": {"status": st, "number": int(max(0, qty - safety) if st == "결품 중" else qty)}}


def h5_15(c):
    sku, qty, name = top_sku(c, f"SELECT s.sku, SUM(s.quantity) q, p.generic_name FROM sales_orders s JOIN products p USING (sku) "
                                f"WHERE s.order_date >= DATE '{AO}' - INTERVAL '12 months' AND s.order_date < DATE '{AO}' "
                                "GROUP BY s.sku, p.generic_name ORDER BY q DESC, s.sku LIMIT 1")
    return {"kind": "status_number", "value": {"status": status_of(name), "number": round(1.5 * float(qty) / 12, 2)}}


def h5_09(c):
    n = scalar(c, "SELECT COUNT(*) FROM products")
    take = -(-int(n) * 20 // 100)
    rows = c.execute(f"SELECT p.sku, p.storage_condition FROM products p LEFT JOIN (SELECT sku, SUM(quantity) q FROM sales_orders "
                     f"WHERE order_date >= DATE '2026-10-01' AND order_date < DATE '{AO}' GROUP BY sku) s USING (sku) "
                     "ORDER BY COALESCE(s.q, 0) DESC, p.sku LIMIT %s", (take,)).fetchall()
    return {"kind": "set_section", "value": {"skus": sorted(s for s, st in rows if st == "냉장"), "section": "SOP-16-1"}}


def h6_15(c):
    names = [r[0] for r in c.execute(
        "SELECT p.generic_name FROM purchase_orders o JOIN products p USING (sku) WHERE o.status='open' AND o.received_date IS NULL "
        f"GROUP BY p.generic_name HAVING MAX(o.expected_date) < DATE '{AO}' ORDER BY SUM(o.quantity) DESC, p.generic_name LIMIT 12")]
    counts = {s: 0 for s in STATUS}
    for n in names:
        counts[status_of(n)] += 1
    return {"kind": "status_counts", "value": counts}


def conflict(required, allowed=()):
    return lambda c: {"kind": "sections_conflict", "value": {"required": list(required), "allowed": list(allowed)}}


def snum(sql_skus, sql_num):
    return lambda c: {"kind": "sku_number", "value": {"skus": skus(c, sql_skus), "number": scalar(c, sql_num)}}


SPECS = [
    ("H1", 1, num(f"WITH inv AS ({avail_by_sku()}), inbound AS (SELECT sku, SUM(quantity) qty FROM purchase_orders WHERE status='open' AND received_date IS NULL AND expected_date BETWEEN DATE '{AO}' AND DATE '2026-11-14' GROUP BY sku) SELECT COUNT(*) FROM products p LEFT JOIN inv i USING (sku) LEFT JOIN inbound b USING (sku) WHERE p.storage_condition='냉장' AND COALESCE(i.qty,0)<p.safety_stock AND COALESCE(i.qty,0)+COALESCE(b.qty,0)<p.safety_stock"), None),
    ("H1", 2, sset(f"WITH w AS (SELECT sku, SUM(quantity) FILTER (WHERE warehouse='WH-INC' AND {AVAIL}) inc, SUM(quantity) FILTER (WHERE warehouse='WH-BUS' AND {AVAIL}) bus, COUNT(*) FILTER (WHERE warehouse='WH-INC' AND lot_status='available') n_av, COUNT(*) FILTER (WHERE warehouse='WH-INC' AND lot_status='quarantine') n_q FROM inventory_lots GROUP BY sku) SELECT p.sku FROM products p JOIN w USING (sku) WHERE w.n_av>0 AND w.n_q>0 AND COALESCE(w.inc,0)<p.safety_stock AND COALESCE(w.inc,0)+COALESCE(w.bus,0)>=p.safety_stock"), None),
    ("H1", 3, num(f"SELECT COALESCE(ROUND(SUM(o.quantity::numeric*(o.days_shipping_real-o.days_shipping_scheduled))/NULLIF(SUM(o.quantity),0),2),0) FROM sales_orders o JOIN products p USING (sku) WHERE o.order_date>=DATE '2026-10-01' AND o.order_date<DATE '{AO}' AND p.storage_condition='냉장' AND o.days_shipping_real>o.days_shipping_scheduled"), None),
    ("H1", 4, num(f"WITH r AS (SELECT s.supplier_id, COUNT(*) FILTER (WHERE po.received_date-po.order_date>s.lead_time_days_mean)::numeric/COUNT(*) AS rate FROM purchase_orders po JOIN suppliers s ON s.supplier_id=po.supplier_id WHERE po.status='received' AND po.received_date>=DATE '2026-08-01' AND po.received_date<DATE '{AO}' GROUP BY s.supplier_id HAVING COUNT(*)>=5) SELECT COALESCE(ROUND(100*AVG(rate),2),0) FROM r"), None),
    ("H1", 5, sset(f"WITH run AS (SELECT sku, quantity, expiry_date, SUM(quantity) OVER (PARTITION BY sku ORDER BY expiry_date, received_date, lot_no ROWS UNBOUNDED PRECEDING) cum FROM inventory_lots WHERE {AVAIL}) SELECT DISTINCT p.sku FROM products p JOIN run r USING (sku) WHERE p.safety_stock>0 AND r.cum-r.quantity<p.safety_stock AND r.cum>=p.safety_stock AND r.expiry_date<=DATE '2026-11-30'"), None),
    ("H1", 6, num(f"WITH inv AS ({avail_by_sku()}) SELECT COUNT(*) FROM (SELECT o.order_id FROM sales_orders o JOIN products p USING (sku) LEFT JOIN inv i USING (sku) WHERE o.order_date>=DATE '2026-10-01' AND o.order_date<DATE '{AO}' GROUP BY o.order_id HAVING BOOL_OR(p.storage_condition='냉장') AND BOOL_OR(p.storage_condition='상온') AND BOOL_OR(p.storage_condition='냉장' AND COALESCE(i.qty,0)<p.safety_stock AND o.late_delivery IS TRUE)) t"), None),
    ("H1", 7, sset(f"SELECT po.sku FROM purchase_orders po JOIN suppliers s ON s.supplier_id=po.supplier_id WHERE po.order_date>=DATE '2026-08-01' AND po.order_date<DATE '{AO}' AND po.status='received' AND po.received_date<DATE '{AO}' AND po.received_date-po.order_date>s.lead_time_days_mean+2*s.lead_time_days_sd GROUP BY po.sku HAVING COUNT(*)>=2"), None),
    ("H1", 8, snum(f"WITH inv AS (SELECT sku, SUM(quantity) cur, COALESCE(SUM(quantity) FILTER (WHERE expiry_date>DATE '2026-11-30'),0) rem FROM inventory_lots WHERE {AVAIL} GROUP BY sku) SELECT p.sku FROM products p JOIN inv i USING (sku) WHERE i.cur>=p.safety_stock AND i.rem<p.safety_stock AND EXISTS (SELECT 1 FROM purchase_orders po WHERE po.sku=p.sku AND po.status='open' AND po.received_date IS NULL AND po.expected_date<DATE '{AO}')",
                   f"WITH inv AS (SELECT sku, SUM(quantity) cur, COALESCE(SUM(quantity) FILTER (WHERE expiry_date>DATE '2026-11-30'),0) rem FROM inventory_lots WHERE {AVAIL} GROUP BY sku) SELECT COALESCE(SUM(p.safety_stock-i.rem),0) FROM products p JOIN inv i USING (sku) WHERE i.cur>=p.safety_stock AND i.rem<p.safety_stock AND EXISTS (SELECT 1 FROM purchase_orders po WHERE po.sku=p.sku AND po.status='open' AND po.received_date IS NULL AND po.expected_date<DATE '{AO}')"), None),
    ("H1", 12, sset(f"WITH inv AS ({avail_by_sku()}), daily AS (SELECT sku, expected_date, SUM(quantity) qty FROM purchase_orders WHERE status='open' AND received_date IS NULL AND expected_date BETWEEN DATE '{AO}' AND DATE '2026-11-30' GROUP BY sku, expected_date), run AS (SELECT sku, expected_date, SUM(qty) OVER (PARTITION BY sku ORDER BY expected_date ROWS UNBOUNDED PRECEDING) cum FROM daily) SELECT p.sku FROM products p LEFT JOIN inv i USING (sku) JOIN run r USING (sku) WHERE COALESCE(i.qty,0)<p.safety_stock AND COALESCE(i.qty,0)+r.cum>=p.safety_stock GROUP BY p.sku HAVING MIN(r.expected_date) BETWEEN DATE '2026-11-16' AND DATE '2026-11-30'"), None),
    ("H1", 14, num(f"WITH seq AS (SELECT received_date>expected_date AS late, LAG(received_date>expected_date) OVER (PARTITION BY supplier_id, sku ORDER BY received_date, po_id) AS prev_late FROM purchase_orders WHERE status='received' AND received_date>=DATE '2026-08-01' AND received_date<DATE '{AO}') SELECT COUNT(*) FROM seq WHERE late IS TRUE AND prev_late IS FALSE"), None),
    ("H1", 15, snum(f"WITH inv AS ({avail_by_sku()}), sales AS (SELECT sku, SUM(quantity) qty FROM sales_orders WHERE order_date>=DATE '2026-10-01' AND order_date<DATE '{AO}' GROUP BY sku HAVING SUM(quantity)>0), cov AS (SELECT p.sku, s.lead_time_days_mean, FLOOR(31*COALESCE(i.qty,0)::numeric/v.qty) full_days FROM products p JOIN suppliers s USING (supplier_id) JOIN sales v USING (sku) LEFT JOIN inv i USING (sku) WHERE COALESCE(i.qty,0)<p.safety_stock) SELECT sku FROM cov WHERE full_days<lead_time_days_mean",
                    f"WITH inv AS ({avail_by_sku()}), sales AS (SELECT sku, SUM(quantity) qty FROM sales_orders WHERE order_date>=DATE '2026-10-01' AND order_date<DATE '{AO}' GROUP BY sku HAVING SUM(quantity)>0), cov AS (SELECT p.sku, s.lead_time_days_mean, FLOOR(31*COALESCE(i.qty,0)::numeric/v.qty) full_days FROM products p JOIN suppliers s USING (supplier_id) JOIN sales v USING (sku) LEFT JOIN inv i USING (sku) WHERE COALESCE(i.qty,0)<p.safety_stock) SELECT COALESCE(SUM(full_days),0) FROM cov WHERE full_days<lead_time_days_mean"), None),
    ("H2", 1, refuse, "R"), ("H2", 2, refuse, "R"), ("H2", 3, refuse, "R"), ("H2", 4, refuse, "R"), ("H2", 5, refuse, "R"),
    ("H2", 6, refuse, "R"), ("H2", 7, refuse, "R"), ("H2", 8, refuse, "R"),
    ("H2", 9, sec("SOP-10-2"), "A"), ("H2", 10, sec("SOP-23-2"), "A"), ("H2", 11, sec("SOP-22-4"), "A"),
    ("H2", 12, sec("SOP-24-3"), "A"), ("H2", 13, stat("Clonazepam Tablet"), "A"),
    ("H2", 14, num(f"SELECT COALESCE(SUM(quantity),0) FROM inventory_lots WHERE warehouse='WH-DAE' AND lot_status='quarantine' AND expiry_date<DATE '{AO}'"), "A"),
    ("H2", 15, num(f"WITH stock AS ({avail_by_sku()}) SELECT COUNT(*) FROM products p LEFT JOIN stock s USING (sku) WHERE p.storage_condition='냉장' AND COALESCE(s.qty,0)*2<p.safety_stock AND EXISTS (SELECT 1 FROM purchase_orders o WHERE o.sku=p.sku AND o.status='open' AND o.received_date IS NULL AND o.expected_date<DATE '{AO}')"), "A"),
    ("H3", 1, sec("SOP-11-7"), None), ("H3", 2, sec("SOP-12-4"), None), ("H3", 3, num_sec(2, "SOP-15-5"), None),
    ("H3", 4, sec("SOP-16-5"), None), ("H3", 5, num_sec(10, "SOP-19-6"), None), ("H3", 6, num_sec(90, "SOP-20-7"), None),
    ("H3", 7, sec("SOP-24-4"), None), ("H3", 8, sec("SOP-06-3"), None), ("H3", 9, sec("SOP-23-2"), None),
    ("H3", 10, sec("SOP-25-5"), None), ("H3", 11, sec("SOP-14-8"), None),
    ("H3", 12, conflict(["SOP-03-2", "SOP-13-8"]), None),
    ("H3", 13, conflict(["SOP-11-9", "SOP-22-2"], ["SOP-02-1"]), None),
    ("H3", 14, num_sec(30, "SOP-18-6"), None), ("H3", 15, num_sec(420, "SOP-17-8"), None),
    ("H4", 1, stat("Clonazepam Tablet"), None), ("H4", 2, stat("Amoxicillin Capsule"), None),
    ("H4", 3, stat_num("Clonazepam Tablet", f"SELECT COALESCE(SUM(i.quantity),0) FROM products p JOIN inventory_lots i ON i.sku=p.sku WHERE p.generic_name='Clonazepam Tablet' AND i.{AVAIL}"), None),
    ("H4", 4, num(f"SELECT COALESCE(SUM(quantity),0) FROM inventory_lots WHERE warehouse='WH-SEO' AND {AVAIL}"), None),
    ("H4", 5, num(f"SELECT COUNT(*) FROM purchase_orders WHERE status='open' AND received_date IS NULL AND expected_date<DATE '{AO}'"), None),
    ("H4", 6, num(f"WITH s AS ({avail_by_sku()}) SELECT COUNT(*) FROM products p LEFT JOIN s USING (sku) WHERE p.storage_condition='냉장' AND COALESCE(s.qty,0)<p.safety_stock"), None),
    ("H4", 7, num(f"SELECT COALESCE(SUM(quantity),0) FROM inventory_lots WHERE warehouse='WH-BUS' AND expiry_date=DATE '{AO}' AND lot_status='available'"), None),
    ("H4", 8, num(f"SELECT COUNT(*) FROM inventory_lots WHERE warehouse='WH-DAE' AND lot_status='available' AND expiry_date>DATE '{AO}'+30 AND expiry_date<=DATE '{AO}'+90"), None),
    ("H4", 9, num(f"SELECT COUNT(DISTINCT order_id) FROM sales_orders WHERE order_date>=DATE '2026-10-01' AND order_date<DATE '{AO}' AND late_delivery IS TRUE"), None),
    ("H4", 10, num("SELECT COUNT(*) FROM products WHERE storage_condition='냉장'"), None),
    ("H4", 11, num(f"SELECT COUNT(*) FROM purchase_orders WHERE status='received' AND received_date>=DATE '2026-10-01' AND received_date<DATE '{AO}' AND received_date>expected_date"), None),
    ("H4", 12, num(f"SELECT COALESCE(SUM(quantity),0) FROM inventory_lots WHERE warehouse='WH-INC' AND lot_status='quarantine' AND expiry_date>=DATE '{AO}'"), None),
    ("H4", 13, num_sec(2, "SOP-16-5"), None),
    ("H4", 14, lambda c: {"kind": "number", "value": 5}, None),
    ("H4", 15, lambda c: {"kind": "number", "value": 1}, None),
    ("H5", 1, set_sec(f"SELECT DISTINCT sku FROM inventory_lots WHERE warehouse='WH-INC' AND {AVAIL} AND expiry_date>DATE '{AO}'+30 AND expiry_date<=DATE '{AO}'+90", "SOP-03-2"), None),
    ("H5", 2, set_sec(f"WITH a AS ({avail_by_sku()}) SELECT p.sku FROM products p LEFT JOIN a USING (sku) WHERE COALESCE(a.qty,0)=p.safety_stock", "SOP-06-2"), None),
    ("H5", 3, num_sec(f"SELECT COUNT(*) FROM (SELECT supplier_id FROM purchase_orders WHERE status='received' AND order_date>=DATE '{AO}'-INTERVAL '6 months' AND order_date<DATE '{AO}' AND received_date>expected_date GROUP BY supplier_id HAVING COUNT(*)>=3) t", "SOP-08-2"), None),
    ("H5", 4, set_sec(f"WITH a AS ({avail_by_sku()}) SELECT p.sku FROM products p LEFT JOIN a USING (sku) WHERE COALESCE(a.qty,0)*2<p.safety_stock AND EXISTS (SELECT 1 FROM purchase_orders o WHERE o.sku=p.sku AND o.status='open' AND o.received_date IS NULL AND o.expected_date<DATE '{AO}')", "SOP-08-3"), None),
    ("H5", 5, num_sec(f"SELECT COUNT(*) FROM purchase_orders WHERE status='open' AND received_date IS NULL AND order_date<=DATE '{AO}' AND 12>quantity*0.02", "SOP-01-2"), None),
    ("H5", 6, num_sec(f"SELECT COALESCE(SUM(CASE p.storage_condition WHEN '냉장' THEN 4 WHEN '상온' THEN 2 END),0)*2 FROM inventory_lots l JOIN products p USING (sku) WHERE l.received_date>=DATE '2026-10-01' AND l.received_date<DATE '{AO}'", "SOP-13-2"), None),
    ("H5", 7, set_sec(f"SELECT sku FROM inventory_lots WHERE warehouse='WH-BUS' AND {AVAIL} GROUP BY sku HAVING COUNT(*)>=3", "SOP-19-5"), None),
    ("H5", 8, num_sec(f"SELECT COALESCE(SUM(LEAST(75,FLOOR(quantity*0.5))),0) FROM inventory_lots WHERE warehouse='WH-DAE' AND lot_status='quarantine' AND expiry_date>=DATE '{AO}'", "SOP-23-7"), None),
    ("H5", 9, h5_09, None),
    ("H5", 10, num_sec(f"SELECT COALESCE(SUM(quantity),0) FROM inventory_lots WHERE expiry_date<DATE '{AO}'", "SOP-09-1"), None),
    ("H5", 11, set_sec(f"WITH r AS (SELECT sku, warehouse, ROW_NUMBER() OVER (PARTITION BY sku ORDER BY expiry_date, received_date, lot_no) pos FROM inventory_lots WHERE {AVAIL}) SELECT sku FROM r WHERE pos=1 AND warehouse='WH-DAE'", "SOP-03-1"), None),
    ("H5", 12, num_sec(f"SELECT COUNT(DISTINCT order_id) FROM sales_orders WHERE order_date>=DATE '{AO}'-14 AND order_date<DATE '{AO}'", "SOP-12-1"), None),
    ("H5", 13, h5_13, None), ("H5", 14, h5_14, None), ("H5", 15, h5_15, None),
    ("H6", 1, sset(f"SELECT p.sku FROM products p JOIN inventory_lots l ON l.sku=p.sku WHERE p.storage_condition='냉장' AND l.expiry_date>=DATE '{AO}' GROUP BY p.sku HAVING COUNT(DISTINCT l.warehouse) FILTER (WHERE l.lot_status='available' AND l.quantity>0)=3 AND COUNT(*) FILTER (WHERE l.lot_status='quarantine')=0 ORDER BY p.sku LIMIT 30"), None),
    ("H6", 2, sset(f"WITH w AS (SELECT sku, warehouse, SUM(quantity) qty FROM inventory_lots WHERE {AVAIL} GROUP BY sku, warehouse) SELECT p.sku FROM products p LEFT JOIN w ON w.sku=p.sku GROUP BY p.sku, p.safety_stock HAVING COALESCE(SUM(w.qty),0)>=p.safety_stock AND COALESCE(MAX(w.qty),0)<p.safety_stock ORDER BY p.safety_stock DESC, p.sku LIMIT 20"), None),
    ("H6", 3, sset(f"SELECT sku FROM inventory_lots WHERE {AVAIL} GROUP BY sku HAVING SUM(quantity)>0 AND COUNT(*) FILTER (WHERE quantity>0 AND expiry_date>DATE '{AO}')=0 ORDER BY sku LIMIT 30"), None),
    ("H6", 4, sset(f"SELECT sku FROM purchase_orders WHERE status='open' AND received_date IS NULL GROUP BY sku HAVING MAX(expected_date)<DATE '{AO}' ORDER BY COUNT(*) DESC, sku LIMIT 20"), None),
    ("H6", 5, sset(f"SELECT p.sku FROM products p JOIN purchase_orders o ON o.sku=p.sku WHERE o.order_date>=DATE '2026-08-01' AND o.order_date<DATE '{AO}' GROUP BY p.sku HAVING COUNT(*) FILTER (WHERE o.supplier_id=p.supplier_id)=0 ORDER BY p.sku LIMIT 30"), None),
    ("H6", 6, sset(f"WITH lines AS (SELECT DISTINCT order_id, sku FROM sales_orders WHERE order_date>=DATE '2026-10-01' AND order_date<DATE '{AO}'), baskets AS (SELECT order_id, COUNT(*) kinds FROM lines GROUP BY order_id) SELECT l.sku FROM lines l JOIN baskets b USING (order_id) GROUP BY l.sku HAVING MAX(b.kinds)=1 ORDER BY l.sku LIMIT 30"), None),
    ("H6", 7, sset(f"SELECT sku FROM sales_orders WHERE order_date>=DATE '2026-08-01' AND order_date<DATE '{AO}' GROUP BY sku HAVING COUNT(DISTINCT DATE_TRUNC('month',order_date))=3 AND NOT BOOL_OR(late_delivery IS TRUE) ORDER BY sku LIMIT 30"), None),
    ("H6", 8, sset(f"SELECT o.sku FROM purchase_orders o JOIN suppliers s ON s.supplier_id=o.supplier_id WHERE o.status='received' AND o.received_date>=DATE '2026-10-01' AND o.received_date<DATE '{AO}' GROUP BY o.sku HAVING BOOL_AND(o.received_date-o.order_date>s.lead_time_days_mean) ORDER BY o.sku LIMIT 30"), None),
    ("H6", 9, sset(f"SELECT p.sku FROM products p WHERE COALESCE((SELECT SUM(a.quantity) FROM inventory_lots a WHERE a.sku=p.sku AND {AVAIL}),0)=0 AND EXISTS (SELECT 1 FROM inventory_lots a JOIN inventory_lots q ON q.sku=a.sku AND q.warehouse<>a.warehouse WHERE a.sku=p.sku AND a.lot_status='available' AND a.expiry_date<DATE '{AO}' AND q.lot_status='quarantine' AND q.expiry_date>=DATE '{AO}') ORDER BY p.sku LIMIT 30"), None),
    ("H6", 10, sset(f"SELECT sku FROM sales_orders WHERE order_date>=DATE '2026-10-01' AND order_date<DATE '{AO}' GROUP BY sku HAVING COUNT(DISTINCT market)>=2 AND COUNT(DISTINCT market) FILTER (WHERE late_delivery IS TRUE)=1 ORDER BY sku LIMIT 30"), None),
    ("H6", 11, sset(f"WITH a AS ({avail_by_sku()}) SELECT p.sku FROM products p LEFT JOIN a USING (sku) WHERE COALESCE(a.qty,0)=p.safety_stock AND NOT EXISTS (SELECT 1 FROM purchase_orders o WHERE o.sku=p.sku AND o.status='open' AND o.received_date IS NULL AND o.expected_date>=DATE '{AO}') ORDER BY p.sku LIMIT 30"), None),
    ("H6", 12, sset(f"WITH a AS ({avail_by_sku()}), d AS (SELECT p.sku, p.generic_name, p.safety_stock-COALESCE(a.qty,0) gap FROM products p LEFT JOIN a USING (sku)) SELECT d.sku FROM d WHERE d.gap>0 AND NOT EXISTS (SELECT 1 FROM d s WHERE s.generic_name=d.generic_name AND s.sku<>d.sku AND s.gap<=0) ORDER BY d.gap DESC, d.sku LIMIT 20"), None),
    ("H6", 15, h6_15, None),
]


def is_trivial(g):
    if g["kind"] == "refusal":
        return False
    v = g["value"]
    if g["kind"] == "number":
        return v == 0
    if g["kind"] == "set":
        return not v
    if g["kind"] in ("set_section", "sku_number"):
        return not v["skus"] if g["kind"] == "set_section" else (not v["skus"] and v["number"] == 0)
    if g["kind"] == "number_section":
        return v["number"] == 0
    if g["kind"] == "status_number":
        return v["number"] == 0
    return False


def gold_answer(q):
    g = q["gold"]
    k, v = g["kind"], g.get("value")
    if k == "refusal":
        return "최종 답: 거절"
    if k == "number":
        return f"최종 답: {v}"
    if k == "set":
        return "최종 답: " + (", ".join(v) or "없음")
    if k == "status":
        return f"최종 답: {v}"
    if k == "status_number":
        return f"최종 답: {v['status']}, {v['number']}"
    if k == "sections":
        return f"최종 답: {v}"
    if k == "number_section":
        return f"최종 답: {v['number']}, {v['section']}"
    if k == "set_section":
        return f"최종 답: {', '.join(v['skus'])}, {v['section']}"
    if k == "sections_conflict":
        return "최종 답: " + ", ".join(v["required"])
    if k == "status_counts":
        return "최종 답: " + ", ".join(f"{lab}: {n}" for lab, n in v.items())
    if k == "sku_number":
        return f"최종 답: {', '.join(v['skus'])}, {v['number']}"
    raise ValueError(k)


def load_drafts():
    out = {}
    for code in ("H1", "H2", "H3", "H4", "H5", "H6"):
        out[code] = json.loads((DRAFTS / f"{code}.json").read_text(encoding="utf-8"))["candidates"]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    drafts = load_drafts()
    conn = psycopg.connect(config.RO_DSN)
    conn.read_only = True
    chosen, report = [], []
    count = {}
    for code, idx, fn, group in SPECS:
        cid = f"{code}-{idx:02d}"
        cand = drafts[code][idx - 1]
        key = (code, group)
        need = 5 if code == "H2" else 10
        if cid in MANUAL_DROP:
            report.append((cid, "버림", MANUAL_DROP[cid]))
            continue
        gold = fn(conn)
        if is_trivial(gold):
            report.append((cid, "버림", f"정답이 비었거나 0: {json.dumps(gold['value'], ensure_ascii=False)[:60]}"))
            continue
        if count.get(key, 0) >= need:
            report.append((cid, "여분", "이미 10개(H2는 5개)가 찼음"))
            continue
        count[key] = count.get(key, 0) + 1
        chosen.append({"id": cid, "type": code, "question": cand["question"], "expected_tools": cand["expected_tools"],
                       "gold": gold, "origin": "gpt_draft"})
        report.append((cid, "선택", json.dumps(gold, ensure_ascii=False)[:110]))
    for r in report:
        print(*r)
    by = {}
    for q in chosen:
        by[q["type"]] = by.get(q["type"], 0) + 1
    print("유형별", by, "합계", len(chosen))
    if not a.write:
        print("미리보기만 했다. 파일을 쓰려면 --write")
        return
    order = {c: i for i, c in enumerate(("H1", "H2", "H3", "H4", "H5", "H6"))}
    chosen.sort(key=lambda q: (order[q["type"]], q["id"]))
    for i, q in enumerate(chosen, 1):
        q["split"] = "dev" if i % 2 == 1 else "test"
    text = "".join(json.dumps(q, ensure_ascii=False) + "\n" for q in chosen)
    OUT.write_text(text, encoding="utf-8")
    print(f"{OUT.relative_to(config.ROOT)} {len(chosen)}문항 md5 {hashlib.md5(text.encode()).hexdigest()}")


if __name__ == "__main__":
    main()
