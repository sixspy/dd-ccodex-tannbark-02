"""tannbark-02 · 失败测甲（tb_f02_press_dry）。

事故夹具：「未榨水却开真空干燥写口」——乙班蓝湿皮（专属 LOT-F02-0202 / TAN-F02-0202，
铬鞣正式结批）没有任何已落地榨水回执。

本班写路径【择甲】：把「榨水齐套闸」与「正式干燥写入」放进同一数据库事务；
未齐套则事务失败（回滚），正式干燥区（vacuum_dry_records）不增行。

红期约定：实现落地前本文件按用例名复现事故——
  test_jia_unpressed_formal_dry_adds_no_row 断言「未榨水仍增正式干燥行」不成立；
  缺模块/缺表时 pytest 先红，见红后才准改实现。
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from tb_f02_kit import (
    INCIDENT_LOT_CODE,
    LOCK_KIND,
    MAIN_CHAIN,
    ROOT,
    TANNER,
    api,
    auth_headers,
    build_incident,
    fresh_conn,
)


def _formal_count(conn, lot_id: int | None = None) -> int:
    if lot_id is None:
        return int(conn.execute("SELECT COUNT(*) FROM vacuum_dry_records").fetchone()[0])
    return int(
        conn.execute(
            "SELECT COUNT(*) FROM vacuum_dry_records WHERE lot_id=?", (lot_id,)
        ).fetchone()[0]
    )


# ---------------------------------------------------------------------------
# 0. 夹具独立性：f02 必须用自己的夹具，不得借邻题（封存配方/厚度检）口径代过
# ---------------------------------------------------------------------------
def test_incident_fixture_is_tannbark02_own_chain():
    from backend import press_flow, policy

    conn = fresh_conn()
    fx = build_incident(conn)
    gate = press_flow.completeness_gate(conn, fx["lot_id"])
    assert gate["complete"] is False
    assert "回执" in gate["reason"] or "榨水" in gate["reason"]
    # 专属编号，不是母题种子里的 LOT-24-0902 / TAN-241125 / CUT-FAIL
    assert fx["lot_code"] == INCIDENT_LOT_CODE
    assert policy.TB_F02_MAIN_CHAIN == MAIN_CHAIN
    assert policy.TB_F02_LOCK_KIND == LOCK_KIND == "榨水干燥锁"


# ---------------------------------------------------------------------------
# 1. 甲路径核心边界：未榨水 → 正式干燥写口必须失败，正式区零增行
# ---------------------------------------------------------------------------
def test_jia_unpressed_formal_dry_adds_no_formal_row():
    from backend import dry_flow, policy

    conn = fresh_conn()
    fx = build_incident(conn)

    before_all = _formal_count(conn)
    before_lot = _formal_count(conn, fx["lot_id"])

    with pytest.raises(policy.RuleError) as exc:
        dry_flow.write_formal_dry(
            conn,
            TANNER,
            dry_code="DRY-F02-JIA-REPRO",
            lot_id=fx["lot_id"],
            note="复现：未榨水却开真空干燥写口",
        )
    # 拒绝口径必须点明榨水齐套闸/回执
    assert "榨水" in str(exc.value)
    assert "真空干燥" in str(exc.value) or "正式" in str(exc.value)

    # —— 落库边界可断言：正式区不增行（事故现象「未榨水仍增正式干燥行」被掐死）——
    assert _formal_count(conn) == before_all == 0
    assert _formal_count(conn, fx["lot_id"]) == before_lot == 0

    # 失败事务回滚后，争用锁不得残留（锁在同一事务内获取/释放）
    lock_left = conn.execute(
        "SELECT COUNT(*) FROM mutex_locks WHERE kind=? AND ref_id=?",
        (LOCK_KIND, fx["lot_id"]),
    ).fetchone()[0]
    assert int(lock_left) == 0

    # 正式区表结构边界
    cols = {r[1] for r in conn.execute("PRAGMA table_info(vacuum_dry_records)")}
    assert {"dry_code", "lot_id", "press_receipt_id", "write_path", "status"} <= cols


def test_jia_rejection_via_http_is_400_and_lands_nothing(api):
    from backend import policy  # noqa: F401

    fx = build_incident(api.conn)
    headers = auth_headers(api.client)
    r = api.client.post(
        "/api/dry/formal",
        headers=headers,
        json={
            "dry_code": "DRY-F02-JIA-HTTP-REPRO",
            "lot_id": fx["lot_id"],
            "dryer_code": "VD-01",
        },
    )
    assert r.status_code == 400, r.text
    body = r.json()
    assert body["ok"] is False
    assert "榨水" in body["error"]
    assert _formal_count(api.conn, fx["lot_id"]) == 0

    # 别名写口 /api/dry/vacuum 同一口径
    r2 = api.client.post(
        "/api/dry/vacuum",
        headers=headers,
        json={"dry_code": "DRY-F02-JIA-HTTP-ALIAS", "lot_id": fx["lot_id"]},
    )
    assert r2.status_code == 400
    assert _formal_count(api.conn, fx["lot_id"]) == 0


def test_viewer_cannot_open_formal_dry_write(api):
    fx = build_incident(api.conn)
    headers = auth_headers(api.client, "viewer", "bark-demo")
    r = api.client.post(
        "/api/dry/formal",
        headers=headers,
        json={"dry_code": "DRY-F02-VIEWER", "lot_id": fx["lot_id"]},
    )
    assert r.status_code == 401


# ---------------------------------------------------------------------------
# 2. 正向联调：榨水服务落齐套回执 → 真空干燥服务甲事务写入正式区（跨模块一笔通）
# ---------------------------------------------------------------------------
def test_jia_complete_press_receipt_then_formal_dry_lands_exactly_one_row():
    from backend import dry_flow, press_flow

    conn = fresh_conn()
    fx = build_incident(conn)

    run = press_flow.create_press_run(
        conn,
        TANNER,
        press_code="PRS-F02-JIA-OK",
        lot_id=fx["lot_id"],
        batch_id=fx["batch_id"],
        shift="乙班",
        press_cycles=2,
        note="乙班榨水",
    )
    assert run["status"] == "待榨"

    receipt = press_flow.land_press_receipt(
        conn,
        TANNER,
        run["id"],
        receipt_code="RCP-F02-JIA-OK",
        moisture_pct=48.0,  # 低于齐套上限 55%
        memo="榨水回执落地",
    )
    assert receipt["gate"]["complete"] is True
    assert receipt["receipt"]["receipt_code"] == "RCP-F02-JIA-OK"

    rec = dry_flow.write_formal_dry(
        conn,
        TANNER,
        dry_code="DRY-F02-JIA-OK",
        lot_id=fx["lot_id"],
        batch_id=fx["batch_id"],
        dryer_code="VD-01",
        temp_c=62.0,
        vacuum_kpa=-82.0,
        duration_min=150,
    )
    assert rec["status"] == "正式写入"
    assert str(rec["write_path"]).startswith("甲")
    assert rec["press_receipt_id"] == receipt["receipt"]["id"]

    rows = conn.execute(
        "SELECT * FROM vacuum_dry_records WHERE lot_id=? ORDER BY id", (fx["lot_id"],)
    ).fetchall()
    assert len(rows) == 1
    assert rows[0]["dry_code"] == "DRY-F02-JIA-OK"

    # 同一回执不得重复写正式干燥
    with pytest.raises(Exception):
        dry_flow.write_formal_dry(
            conn,
            TANNER,
            dry_code="DRY-F02-JIA-DUP",
            lot_id=fx["lot_id"],
        )
    assert _formal_count(conn, fx["lot_id"]) == 1


def test_press_moisture_over_limit_blocks_receipt_gate():
    from backend import press_flow, policy

    conn = fresh_conn()
    fx = build_incident(conn)
    run = press_flow.create_press_run(
        conn, TANNER, press_code="PRS-F02-WET", lot_id=fx["lot_id"], press_cycles=1
    )
    with pytest.raises(policy.RuleError) as exc:
        press_flow.land_press_receipt(
            conn, TANNER, run["id"], receipt_code="RCP-F02-WET", moisture_pct=71.0
        )
    assert "含水率" in str(exc.value) or "齐套" in str(exc.value)
    assert conn.execute("SELECT COUNT(*) FROM press_receipts").fetchone()[0] == 0
    gate = press_flow.completeness_gate(conn, fx["lot_id"])
    assert gate["complete"] is False


# ---------------------------------------------------------------------------
# 3. 交接簿 / 对照栏：事故另抄、争用键、甲乙分栏与三口令
# ---------------------------------------------------------------------------
def test_handbook_api_carries_incident_lock_key_and_separated_columns(api):
    headers = auth_headers(api.client)
    r = api.client.get("/api/handbook", headers=headers)
    assert r.status_code == 200
    handover = r.json()["data"]["handover_tannbark02"]

    assert handover["id"] == "tannbark-02"
    assert handover["incident_phrase"] == "未榨水却开真空干燥写口"
    assert handover["lock_key"] == "榨水干燥锁"
    assert handover["main_chain"] == MAIN_CHAIN
    assert handover["chosen_path"] == "甲"
    assert "事务" in handover["chosen_path_name"]

    blob = json.dumps(handover, ensure_ascii=False)
    for anchor in (
        "榨水齐套闸",
        "正式干燥",
        "影子干燥匣",
        "PRESS-GATE-齐套",
        "VAC-DRY-正式写口",
        "SHADOW-DRY-BOX",
    ):
        assert anchor in blob, f"对照栏缺口令/术语：{anchor}"

    rows = {row["item"]: row for row in handover["comparison"]}
    assert "未榨水时行为" in rows
    jia_cell = rows["未榨水时行为"]["jia"]
    yi_cell = rows["未榨水时行为"]["yi"]
    assert jia_cell != yi_cell
    assert "回滚" in jia_cell or "拒写" in jia_cell
    assert "影子" in yi_cell and ("匣" in yi_cell)
    # 甲栏与乙栏必须分栏承载，不得同一句口径混用
    for row in handover["comparison"]:
        assert row["jia"] and row["yi"] and row["race"]


def test_handover_markdown_book_copies_incident_and_lock_key():
    p = ROOT / "docs" / "HANDOVER-tannbark-02.md"
    assert p.is_file(), "交接簿（docs/HANDOVER-tannbark-02.md）缺失"
    txt = p.read_text(encoding="utf-8")
    assert "tannbark-02" in txt
    assert "未榨水却开真空干燥写口" in txt
    assert "榨水干燥锁" in txt
    for anchor in ("榨水齐套闸", "正式干燥", "影子干燥匣", "甲", "乙"):
        assert anchor in txt


def test_write_path_is_jia_only_no_shadow_write_path_in_code():
    """禁止两路并用：甲为唯一写路径；干燥服务与建表 schema 中不得出现影子匣写路径。"""
    dry_src = (ROOT / "backend" / "dry_flow.py").read_text(encoding="utf-8").lower()
    schema_src = (ROOT / "backend" / "store.py").read_text(encoding="utf-8").lower()
    assert "shadow_dry" not in dry_src
    assert "shadow_dry_box" not in schema_src
    # 取舍口径必须写死在 policy
    from backend import policy

    assert policy.TB_F02_WRITE_PATH == "甲"
    assert "未过榨水" in policy.TB_F02_CORRECTNESS and "事务" in policy.TB_F02_CORRECTNESS
