"""tannbark-02 · 工序总览服务（榨水→真空干燥 链路上的总览与对账）。

对账口径与干燥页写口绿标【不同构】：
- 干燥页 ``dry_board.writable`` 是逐 lot 的读模型标志，派生自齐套闸；
- 本模块 ``reconcile_press_dry`` 用正式干燥行 ↔ 榨水回执/场次的逐行反连核对，
  专门捕获「绕过写口的脏正式行 / 回执依据被破坏」这类对账假绿。
  即使页面绿标或某个计数开关被刷成绿色，只要存在无齐套回执支撑的正式行，
  ``reconcile.green`` 即为 False 并列出 mismatch。
"""
from __future__ import annotations

import sqlite3
from typing import Any

from backend import dry_flow, policy, press_flow


def reconcile_press_dry(conn: sqlite3.Connection) -> dict[str, Any]:
    """逐行核对正式干燥区：每条正式行必须挂接齐套榨水回执。"""
    mismatches: list[dict[str, Any]] = []
    rows = conn.execute(
        """
        SELECT v.id AS vid, v.dry_code, v.lot_id, l.lot_code, v.receipt_code,
               v.press_receipt_id, r.id AS rid, r.moisture_pct,
               p.status AS press_status, p.target_moisture_max
        FROM vacuum_dry_records v
        JOIN hide_lots l ON l.id = v.lot_id
        LEFT JOIN press_receipts r ON r.id = v.press_receipt_id
        LEFT JOIN press_runs p ON p.id = r.press_id
        ORDER BY v.id
        """
    ).fetchall()
    for row in rows:
        reasons: list[str] = []
        if row["rid"] is None:
            reasons.append("正式干燥行未挂接榨水回执（疑似未榨水写入正式口）")
        else:
            if row["press_status"] != "齐套":
                reasons.append(f"回执对应榨水场次状态为「{row['press_status']}」，非齐套")
            if (
                row["moisture_pct"] is not None
                and row["target_moisture_max"] is not None
                and float(row["moisture_pct"]) > float(row["target_moisture_max"]) + 1e-9
            ):
                reasons.append("榨后含水率超过齐套上限")
        if reasons:
            mismatches.append(
                {
                    "kind": "ungated_formal_dry",
                    "dry_code": row["dry_code"],
                    "lot_id": row["lot_id"],
                    "lot_code": row["lot_code"],
                    "receipt_code": row["receipt_code"],
                    "reasons": reasons,
                }
            )

    # 已齐套但尚无正式干燥行：正常在制待干，不计对账红
    awaiting_dry = [
        dict(r)
        for r in conn.execute(
            """
            SELECT r.receipt_code, r.lot_id, l.lot_code
            FROM press_receipts r
            JOIN hide_lots l ON l.id = r.lot_id
            JOIN press_runs p ON p.id = r.press_id
            WHERE p.status='齐套'
              AND NOT EXISTS (
                    SELECT 1 FROM vacuum_dry_records v
                    WHERE v.press_receipt_id = r.id
                  )
            ORDER BY r.id
            """
        ).fetchall()
    ]

    # 蓝湿皮候选中仍未齐套（未榨水/回执未落）
    pending_press = [
        {
            "lot_id": b["lot_id"],
            "lot_code": b["lot_code"],
            "reason": b["gate_reason"],
        }
        for b in dry_flow.dry_board(conn)
        if not b["gate_complete"]
    ]

    green = not mismatches
    return {
        "green": green,
        "balanced": green,
        "mismatches": mismatches,
        "awaiting_dry": awaiting_dry,
        "pending_press": pending_press,
        "basis": (
            "对账以正式干燥行逐行反连齐套榨水回执为准；"
            "行数相等或页面绿标均不得替代回执核对（防对账假绿）"
        ),
    }


def press_dry_overview(conn: sqlite3.Connection) -> dict[str, Any]:
    board = dry_flow.dry_board(conn)
    reconcile = reconcile_press_dry(conn)
    counts = {
        "press_runs": int(conn.execute("SELECT COUNT(*) FROM press_runs").fetchone()[0]),
        "press_receipts": int(conn.execute("SELECT COUNT(*) FROM press_receipts").fetchone()[0]),
        "formal_dry_records": int(
            conn.execute("SELECT COUNT(*) FROM vacuum_dry_records").fetchone()[0]
        ),
        "gate_complete_lots": sum(1 for b in board if b["gate_complete"]),
        "writable_lots": sum(1 for b in board if b["writable"]),
    }
    return {
        "id": policy.TB_F02_ID,
        "incident_id": policy.TB_F02_ID,
        "title": "tannbark-02 榨水→真空干燥 工序总览（交班收束）",
        "incident_phrase": policy.TB_F02_INCIDENT_PHRASE,
        "main_chain": policy.TB_F02_MAIN_CHAIN,
        "write_path": policy.TB_F02_WRITE_PATH,
        "path_doctrine": (
            "择甲：榨水齐套闸与正式干燥写入同一数据库事务，未齐套回滚、正式区零增行；"
            "乙（影子干燥匣）仅存对照口令，本班不启用。"
        ),
        "correctness": policy.TB_F02_CORRECTNESS,
        "lock_key": policy.TB_F02_LOCK_KIND,
        "commands": {
            "榨水齐套闸": policy.PRESS_GATE_COMMAND,
            "正式干燥": policy.FORMAL_DRY_COMMAND,
            "影子干燥匣": policy.SHADOW_DRY_BOX_COMMAND,
            "榨水干燥锁": policy.PRESS_DRY_LOCK_COMMAND,
        },
        "counts": counts,
        "board": board,
        "reconcile": reconcile,
    }
