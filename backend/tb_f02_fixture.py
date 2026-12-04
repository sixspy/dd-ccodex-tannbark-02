"""tannbark-02 事故夹具（线上栈/并发脚本共用，幂等）。

经 ``POST /api/press/fixture/tannbark-02`` 或 race_tb_f02_press.py 调用，
在当前部署库（默认 data/tannbark.db，可用 TANNBARK_DB 覆盖）中确保存在
交班笔录所述专属场景：

    乙班蓝湿皮 LOT-F02-0202（铬鞣正式结批 TAN-F02-0202）
    —— 没有任何榨水回执，即「未榨水」，却被打开真空干燥写口。

与 tests/tb_f02_kit.py 的构造保持同一编号口径；不触碰既有种子行与登录栈。
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any

LOT_CODE = "LOT-F02-0202"
POOL_CODE = "POOL-F02-0202"
BATCH_CODE = "TAN-F02-0202"
FIXTURE_MARK = "tannbark-02"


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def ensure_incident(conn: sqlite3.Connection) -> dict[str, Any]:
    """幂等确保事故夹具存在；返回 lot/batch id 与当前闸状态。"""
    now = _now()
    lot = conn.execute("SELECT id FROM hide_lots WHERE lot_code=?", (LOT_CODE,)).fetchone()
    if lot is None:
        cur = conn.execute(
            """
            INSERT INTO hide_lots
              (lot_code, species_id, supplier, head_count, gross_area_m2,
               remain_area_m2, grade_hint, status, locked, created_at)
            VALUES (?, 1, '乙班交班夹具', 24, 96.0, 96.0, '蓝湿皮', '已鞣制', 1, ?)
            """,
            (LOT_CODE, now),
        )
        lot_id = int(cur.lastrowid)
        conn.execute(
            """
            INSERT INTO pool_entries
              (entry_code, lot_id, vat_id, soak_hours, operator, status, entered_at, note)
            VALUES (?, ?, 4, 10.0, '鞣制工', '已出池', ?, 'tannbark-02 乙班蓝湿皮入池')
            """,
            (POOL_CODE, lot_id, now),
        )
        pool_id = int(
            conn.execute("SELECT id FROM pool_entries WHERE entry_code=?", (POOL_CODE,)).fetchone()["id"]
        )
        conn.execute(
            """
            INSERT INTO tan_batches
              (batch_code, vat_id, recipe_id, pool_id, head_in, status,
               formal_close, close_mode, operator, started_at, closed_at, note)
            VALUES (?, 3, 3, ?, 24, '正式结批', 1, 'formal', '鞣制工', ?, ?,
                    'tannbark-02 乙班铬鞣蓝湿皮（事故夹具：未过榨水）')
            """,
            (BATCH_CODE, pool_id, now, now),
        )
        conn.commit()
    else:
        lot_id = int(lot["id"])
    batch = conn.execute("SELECT id FROM tan_batches WHERE batch_code=?", (BATCH_CODE,)).fetchone()
    batch_id = int(batch["id"]) if batch else None

    from backend import press_flow

    gate = press_flow.completeness_gate(conn, lot_id)
    return {
        "ok": True,
        "incident_id": FIXTURE_MARK,
        "lot_id": lot_id,
        "lot_code": LOT_CODE,
        "batch_id": batch_id,
        "batch_code": BATCH_CODE,
        "gate_complete": bool(gate["complete"]),
        "gate_reason": gate["reason"],
        "note": "夹具为未榨水状态（无榨水回执）；不得借邻题夹具代过",
    }
