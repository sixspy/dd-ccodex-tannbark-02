"""tannbark-02 · 真空干燥服务（正式干燥写口 · 本班唯一写路径：甲）。

甲路径（取舍定稿，禁止与乙路径并用）：
    把「榨水齐套闸」校验与「正式干燥区 INSERT」放进同一数据库事务：
      1. 事务内先取 ``榨水干燥锁``（与榨水回执落账互斥）；
      2. 过榨水齐套闸 ``press_flow.require_press_complete``（必须有已落地齐套回执）；
      3. 向正式区 ``vacuum_dry_records`` 增行；
      4. 释放锁并一次 commit。
    任一步失败 → rollback：未齐套时正式区绝不增行，锁行一并回滚。

干燥页读模型 :func:`dry_board` 的 ``writable/green/tag_class`` 只由上述回执闸派生，
不接受任何客户端传入的可写状态（防「写口假绿」）。
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any

from backend import identity, policy, press_dry_lock, press_flow


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


WRITE_PATH_JIA = "甲·事务齐套闸"


def list_dry_records(conn: sqlite3.Connection, lot_id: int | None = None) -> list[dict]:
    if lot_id is not None:
        rows = conn.execute(
            """
            SELECT v.*, l.lot_code
            FROM vacuum_dry_records v
            JOIN hide_lots l ON l.id = v.lot_id
            WHERE v.lot_id=?
            ORDER BY v.id DESC
            """,
            (int(lot_id),),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT v.*, l.lot_code
            FROM vacuum_dry_records v
            JOIN hide_lots l ON l.id = v.lot_id
            ORDER BY v.id DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


def _formal_batch_for_lot(conn: sqlite3.Connection, lot_id: int) -> int | None:
    row = conn.execute(
        """
        SELECT b.id AS bid
        FROM tan_batches b
        JOIN pool_entries p ON p.id = b.pool_id
        WHERE p.lot_id=? AND b.formal_close=1
        ORDER BY b.id DESC
        LIMIT 1
        """,
        (int(lot_id),),
    ).fetchone()
    return int(row["bid"]) if row else None


def candidate_lots(conn: sqlite3.Connection) -> list[dict]:
    """蓝湿皮候选：有正式铬鞣结批链、或已进入榨水/干燥环节的皮批次。"""
    rows = conn.execute(
        """
        SELECT l.*, s.name AS species_name,
               (SELECT b.batch_code
                  FROM tan_batches b
                  JOIN pool_entries p ON p.id = b.pool_id
                 WHERE p.lot_id = l.id AND b.formal_close = 1
                 ORDER BY b.id DESC LIMIT 1) AS formal_batch_code,
               (SELECT b.id
                  FROM tan_batches b
                  JOIN pool_entries p ON p.id = b.pool_id
                 WHERE p.lot_id = l.id AND b.formal_close = 1
                 ORDER BY b.id DESC LIMIT 1) AS formal_batch_id
        FROM hide_lots l
        JOIN hide_species s ON s.id = l.species_id
        WHERE EXISTS (
                SELECT 1 FROM tan_batches b
                JOIN pool_entries p ON p.id = b.pool_id
                WHERE p.lot_id = l.id AND b.formal_close = 1
              )
           OR EXISTS (SELECT 1 FROM press_runs pr WHERE pr.lot_id = l.id)
           OR EXISTS (SELECT 1 FROM vacuum_dry_records v WHERE v.lot_id = l.id)
        ORDER BY l.id
        """
    ).fetchall()
    return [dict(r) for r in rows]


def dry_board(conn: sqlite3.Connection) -> list[dict]:
    """干燥页读模型：逐蓝湿皮给出口径化写口状态。

    ``writable`` / ``green`` 是「可写绿标」的唯一来源，只认齐套榨水回执；
    与工序总览的对账（process_overview_flow.reconcile_press_dry）是两套独立查询。
    """
    board: list[dict] = []
    for lot in candidate_lots(conn):
        lot_id = int(lot["id"])
        gate = press_flow.completeness_gate(conn, lot_id)
        latest_dry = conn.execute(
            "SELECT * FROM vacuum_dry_records WHERE lot_id=? ORDER BY id DESC LIMIT 1",
            (lot_id,),
        ).fetchone()
        latest_press = conn.execute(
            "SELECT shift FROM press_runs WHERE lot_id=? ORDER BY id DESC LIMIT 1",
            (lot_id,),
        ).fetchone()
        formal_count = int(
            conn.execute(
                "SELECT COUNT(*) FROM vacuum_dry_records WHERE lot_id=?", (lot_id,)
            ).fetchone()[0]
        )

        receipt = gate["receipt"]
        receipt_code = str(receipt["receipt_code"]) if receipt else ""
        moisture = float(receipt["moisture_pct"]) if receipt else None

        # 当前最新回执是否已经写入正式干燥（回执:正式行 1:1）
        dried_for_latest = False
        if gate["complete"] and receipt is not None:
            dried_for_latest = conn.execute(
                "SELECT 1 FROM vacuum_dry_records WHERE press_receipt_id=? LIMIT 1",
                (int(receipt["id"]),),
            ).fetchone() is not None

        if not gate["complete"]:
            writable, green, tag_class = False, False, "bad"
            write_state = "未榨水·禁写"
        elif dried_for_latest:
            writable, green, tag_class = False, True, "wait"
            write_state = "已正式干燥"
        else:
            writable, green, tag_class = True, True, "ok"
            write_state = "可写·待真空干燥"

        board.append(
            {
                "lot_id": lot_id,
                "lot_code": lot["lot_code"],
                "species_name": lot["species_name"],
                "supplier": lot["supplier"],
                "shift": (latest_press["shift"] if latest_press else "乙班"),
                "formal_batch_code": lot["formal_batch_code"],
                "formal_batch_id": lot["formal_batch_id"],
                "gate_complete": bool(gate["complete"]),
                "gate_reason": gate["reason"],
                "gate_command": policy.PRESS_GATE_COMMAND,
                "receipt_code": receipt_code,
                "moisture_pct": moisture,
                "writable": writable,
                "green": green,
                "tag_class": tag_class,
                "write_state": write_state,
                "formal_count": formal_count,
                "formal_dry_code": latest_dry["dry_code"] if latest_dry else "",
                "formal_written_at": latest_dry["written_at"] if latest_dry else "",
                "lock_key": policy.TB_F02_LOCK_KIND,
                "write_path": policy.TB_F02_WRITE_PATH,
            }
        )
    return board


def write_formal_dry(
    conn: sqlite3.Connection,
    user: dict,
    *,
    dry_code: str,
    lot_id: int,
    batch_id: int | None = None,
    dryer_code: str = "VD-01",
    temp_c: float = 60.0,
    vacuum_kpa: float = -80.0,
    duration_min: int = 120,
    note: str = "",
) -> dict[str, Any]:
    """甲路径唯一正式干燥写口：齐套闸 + 正式插入同一事务。"""
    dry_code = policy.require_text(dry_code, "真空干燥记录号")
    dryer_code = policy.require_text(dryer_code, "真空干燥机编号", min_len=1, max_len=40)
    lot_id = int(policy.require_positive(lot_id, "蓝湿皮批次"))
    temp_c = float(policy.require_non_negative(temp_c, "干燥温度"))
    if temp_c > 200:
        raise policy.RuleError("干燥温度超出演示上限 200℃")
    vacuum_kpa = float(vacuum_kpa)
    if vacuum_kpa > 0 or vacuum_kpa < -100:
        raise policy.RuleError("真空度须在 -100~0 kPa（表压）区间")
    duration_min = int(policy.require_positive(duration_min, "干燥时长(分钟)"))

    lot = conn.execute("SELECT * FROM hide_lots WHERE id=?", (lot_id,)).fetchone()
    if not lot:
        raise policy.RuleError("蓝湿皮批次不存在")
    if batch_id is None:
        batch_id = _formal_batch_for_lot(conn, lot_id)
    else:
        batch_id = int(batch_id)
        if not conn.execute("SELECT 1 FROM tan_batches WHERE id=?", (batch_id,)).fetchone():
            raise policy.RuleError("鞣制批次不存在")
    if conn.execute("SELECT 1 FROM vacuum_dry_records WHERE dry_code=?", (dry_code,)).fetchone():
        raise policy.RuleError("真空干燥记录号重复")

    holder = (user.get("username") or user.get("display_name") or "工段长").strip()

    # —— 甲：锁 + 齐套闸 + 正式写入 同一事务；任一失败整体回滚 ——
    gate: dict[str, Any] | None = None
    dry_id: int | None = None
    try:
        press_dry_lock.acquire(conn, lot_id, holder, commit=False)
        gate = press_flow.require_press_complete(conn, lot_id)
        receipt = gate["receipt"]
        assert receipt is not None
        if conn.execute(
            "SELECT 1 FROM vacuum_dry_records WHERE press_receipt_id=?",
            (int(receipt["id"]),),
        ).fetchone():
            raise policy.RuleError("该榨水回执已写入正式干燥，禁止重复写口")
        if conn.execute(
            "SELECT 1 FROM vacuum_dry_records WHERE dry_code=?", (dry_code,)
        ).fetchone():
            raise policy.RuleError("真空干燥记录号重复")

        cur = conn.execute(
            """
            INSERT INTO vacuum_dry_records
              (dry_code, lot_id, batch_id, press_receipt_id, receipt_code,
               dryer_code, temp_c, vacuum_kpa, duration_min, write_path,
               gate_command, operator, status, written_at, note)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '正式写入', ?, ?)
            """,
            (
                dry_code,
                lot_id,
                batch_id,
                int(receipt["id"]),
                str(receipt["receipt_code"]),
                dryer_code,
                temp_c,
                vacuum_kpa,
                duration_min,
                WRITE_PATH_JIA,
                policy.PRESS_GATE_COMMAND,
                user.get("display_name", holder),
                _now(),
                note or "",
            ),
        )
        dry_id = int(cur.lastrowid)
        press_dry_lock.release(conn, lot_id, holder, commit=False)
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    identity.audit(
        conn,
        user["username"],
        "真空干燥正式写入（甲·事务齐套闸）",
        f"{dry_code} lot={lot_id} receipt={gate['receipt']['receipt_code']}",
    )
    record = dict(
        conn.execute("SELECT * FROM vacuum_dry_records WHERE id=?", (dry_id,)).fetchone()
    )
    record["gate"] = gate
    return record
