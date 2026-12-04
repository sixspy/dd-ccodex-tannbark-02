"""tannbark-02 · 失败测乙面（tb_f02_mirage_dry）。

断言事故的页面形态：干燥页把「未榨水」的乙班蓝湿皮刷成「可写」假绿
（mirage / 写口假绿）。修复后：
  - 干燥页读模型的 writable / 绿标只能由「已落地榨水回执 + 齐套闸」派生；
  - 未榨水行 writable=False、tag_class 不得为 ok；
  - 页面模板的绿标 class 必须绑定 row.writable，且写按钮在不可写时禁用；
  - 页序必须榨水页在前、干燥页在后；
  - 工序总览的对账绿是另一套集合核对，与写口绿标不同构（见本文件末）。

说明：本班写路径择甲（见 tb_f02_press_dry.py），乙路径的影子匣仅在交接簿对照栏留口令，
本文件守护的是【页面假绿】这一独立表面，不要求也不允许启用影子写路径。
"""
from __future__ import annotations

import re

from tb_f02_kit import (
    LOCK_KIND,
    MAIN_CHAIN,
    READY_BATCH_CODE,
    READY_LOT_CODE,
    READY_POOL_CODE,
    ROOT,
    TANNER,
    api,
    auth_headers,
    build_incident,
    fresh_conn,
)


def _board_map(conn):
    from backend import dry_flow

    items = dry_flow.dry_board(conn)
    return {row["lot_id"]: row for row in items}, items


def _seed_ready_lot(conn):
    """造一个已齐套（回执已落、含水率合格）的对照蓝湿皮。"""
    from backend import press_flow

    fx = build_incident(
        conn,
        lot_code=READY_LOT_CODE,
        pool_code=READY_POOL_CODE,
        batch_code=READY_BATCH_CODE,
    )
    run = press_flow.create_press_run(
        conn,
        TANNER,
        press_code="PRS-F02-READY",
        lot_id=fx["lot_id"],
        batch_id=fx["batch_id"],
        shift="乙班",
        press_cycles=2,
    )
    press_flow.land_press_receipt(
        conn,
        TANNER,
        run["id"],
        receipt_code="RCP-F02-READY",
        moisture_pct=46.5,
    )
    return fx


# ---------------------------------------------------------------------------
# 1. 干燥页读模型：未榨水行不得可写假绿
# ---------------------------------------------------------------------------
def test_dry_board_unpressed_row_is_not_writable_green():
    conn = fresh_conn()
    incident = build_incident(conn)
    ready = _seed_ready_lot(conn)

    by_lot, items = _board_map(conn)
    assert len(items) >= 2

    bad = by_lot[incident["lot_id"]]
    assert bad["lot_code"] == "LOT-F02-0202"
    assert bad["gate_complete"] is False
    assert bad["writable"] is False
    assert bad["green"] is False
    assert bad["tag_class"] != "ok"
    assert "未榨水" in bad["write_state"] or "禁写" in bad["write_state"]
    # 假绿不得借用任何客户端传入状态：读模型自带闸依据
    assert bad["receipt_code"] in ("", None)

    good = by_lot[ready["lot_id"]]
    assert good["gate_complete"] is True
    assert good["writable"] is True
    assert good["green"] is True
    assert good["tag_class"] == "ok"
    assert good["receipt_code"] == "RCP-F02-READY"


def test_api_dry_board_marks_unpressed_red_and_write_still_rejected(api):
    incident = build_incident(api.conn)
    headers = auth_headers(api.client)

    r = api.client.get("/api/dry/board", headers=headers)
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    row = next(x for x in items if x["lot_id"] == incident["lot_id"])
    assert row["writable"] is False
    assert row["green"] is False
    assert row["tag_class"] == "bad"

    # 即使有人直接打开写口，服务端甲事务仍拒写（页面假绿之外的硬边界）
    w = api.client.post(
        "/api/dry/formal",
        headers=headers,
        json={"dry_code": "DRY-MIRAGE-REPRO", "lot_id": incident["lot_id"]},
    )
    assert w.status_code == 400
    assert "榨水" in w.json()["error"]

    # 再刷干燥页：未榨水行依旧红，不存在「写过一次错误请求就刷绿」的通道
    r2 = api.client.get("/api/dry/board", headers=headers)
    row2 = next(x for x in r2.json()["items"] if x["lot_id"] == incident["lot_id"])
    assert row2["writable"] is False
    assert row2["tag_class"] != "ok"


def test_dry_board_requires_login(api):
    r = api.client.get("/api/dry/board")
    assert r.status_code == 401


# ---------------------------------------------------------------------------
# 2. 前端干燥页/榨水页工件：绿标绑定 writable、按钮禁用、页序榨水先于干燥
# ---------------------------------------------------------------------------
def test_dry_page_source_binds_green_to_server_writable():
    dry_js = (ROOT / "frontend" / "js" / "views" / "dry.js").read_text(encoding="utf-8")
    assert "ViewDry" in dry_js
    assert "dryBoard" in dry_js
    # 关键：可写绿标/样式必须由服务端 writable 驱动，禁止硬编码 ok 或信任表单状态
    assert "row.writable" in dry_js
    assert re.search(r":class=\"[^\"]*row\.tag_class", dry_js) or "row.tag_class" in dry_js
    assert re.search(r":disabled=\"[^\"]*selected\.writable", dry_js) or "!selected.writable" in dry_js
    # 页面必须把「未榨水/假绿」警示写出来
    assert "假绿" in dry_js or "未榨水" in dry_js


def test_press_page_source_is_the_entry_page_for_chain():
    press_js = (ROOT / "frontend" / "js" / "views" / "press.js").read_text(encoding="utf-8")
    assert "ViewPress" in press_js
    assert "榨水" in press_js
    assert LOCK_KIND in press_js
    assert "PRESS-GATE-齐套" in press_js
    # 榨水页必须能落回执（齐套闸动作）
    assert "pressReceipt" in press_js or "/receipt" in press_js


def test_index_and_app_register_pages_in_press_then_dry_order():
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    assert "js/views/press.js" in html
    assert "js/views/dry.js" in html
    assert html.index("views/press.js") < html.index("views/dry.js")

    app_js = (ROOT / "frontend" / "js" / "app.js").read_text(encoding="utf-8")
    assert "ViewPress" in app_js and "ViewDry" in app_js
    m_press = re.search(r"\{\s*id:\s*[\"']press[\"']", app_js)
    m_dry = re.search(r"\{\s*id:\s*[\"']dry[\"']", app_js)
    assert m_press and m_dry
    assert m_press.start() < m_dry.start(), "页序必须榨水页起手，再核干燥页"
    # 导航可见名称包含五个被核页面的锚词
    assert "榨水" in app_js and "真空干燥" in app_js
    assert "鞣槽" in app_js and "总览" in app_js and "外设" in app_js


def test_static_page_assets_served_by_stack(api):
    r = api.client.get("/assets/js/views/dry.js")
    assert r.status_code == 200
    assert "writable".encode() in r.content
    r2 = api.client.get("/assets/js/views/press.js")
    assert r2.status_code == 200
    assert "榨水".encode("utf-8") in r2.content
    r3 = api.client.get("/")
    assert r3.status_code == 200 and "制革鞣制台".encode("utf-8") in r3.content


# ---------------------------------------------------------------------------
# 3. 五页在册：鞣槽页 / 总览页 / 外设页 既有视图仍注册且可服务（防跨模块联改回归）
# ---------------------------------------------------------------------------
def test_other_three_named_pages_still_present():
    batches = (ROOT / "frontend" / "js" / "views" / "batches.js").read_text(encoding="utf-8")
    dashboard = (ROOT / "frontend" / "js" / "views" / "dashboard.js").read_text(encoding="utf-8")
    stubs = (ROOT / "frontend" / "js" / "views" / "stubs.js").read_text(encoding="utf-8")
    assert "ViewBatches" in batches and "鞣制场次" in batches  # 鞣槽页
    assert "ViewDashboard" in dashboard  # 总览页
    assert "ViewStubs" in stubs and "空桩" in stubs  # 外设页
    assert "pressOverview" in dashboard and "reconcile" in dashboard  # 总览接入工序总览


# ---------------------------------------------------------------------------
# 4. 对账假绿不同构：工序总览的对账是独立集合核对，能抓绕过写口的脏正式行
# ---------------------------------------------------------------------------
def test_overview_reconciliation_is_independent_and_catches_false_green():
    from backend import process_overview_flow

    conn = fresh_conn()
    incident = build_incident(conn)
    ready = _seed_ready_lot(conn)

    overview = process_overview_flow.press_dry_overview(conn)
    assert overview["id"] == "tannbark-02" or overview["incident_id"] == "tannbark-02"
    assert overview["lock_key"] == LOCK_KIND
    rec = overview["reconcile"]
    assert rec["green"] is True
    assert rec["mismatches"] == []

    # 正常落一条正式干燥
    from backend import dry_flow

    dry_flow.write_formal_dry(
        conn, TANNER, dry_code="DRY-MIRAGE-OK", lot_id=ready["lot_id"]
    )
    overview2 = process_overview_flow.press_dry_overview(conn)
    assert overview2["reconcile"]["green"] is True

    # 篡改回执/场次状态，模拟「对账假绿」：正式行挂着但齐套依据被破坏
    conn.execute("UPDATE press_runs SET status='榨水中' WHERE receipt_code='RCP-F02-READY'")
    conn.commit()
    rec_bad = process_overview_flow.reconcile_press_dry(conn)
    assert rec_bad["green"] is False
    assert rec_bad["mismatches"]
    assert any("DRY-MIRAGE-OK" in m.get("dry_code", "") for m in rec_bad["mismatches"])

    # 读模型绿标与对账绿是两套结构：board 行字段 writable，reconcile 字段 mismatches
    board = dry_flow.dry_board(conn)
    ready_row = next(r for r in board if r["lot_id"] == ready["lot_id"])
    assert "writable" in ready_row
    assert "mismatches" in rec_bad and "basis" in rec_bad


def test_overview_api_reports_reconcile(api):
    build_incident(api.conn)
    headers = auth_headers(api.client)
    r = api.client.get("/api/press/overview", headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()
    data = body["data"]  # 与 /api/dashboard、/api/handbook 同一 {ok,data} 信封
    assert data["main_chain"] == MAIN_CHAIN
    assert data["lock_key"] == LOCK_KIND
    assert "reconcile" in data and "board" in data
