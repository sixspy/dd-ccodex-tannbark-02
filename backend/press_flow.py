"""tannbark-02 · 榨水服务（榨水场次 + 榨水回执 + 榨水齐套闸）。

业务定位：乙班铬鞣后的蓝湿皮先经榨水机压水，榨水完成并落【榨水回执】后，
齐套闸才放行真空干燥正式写口。事故「未榨水却开真空干燥写口」的根因就是
干燥侧曾不校验回执。

齐套闸口径（写死在 backend.policy.TB_F02_CORRECTNESS）：
  1. 存在该 lot 的榨水回执（receipts 行已落地）；
  2. 对应榨水场次状态为「齐套」；
  3. 实测榨后含水率 <= 场次上限（默认 55%）且榨水次数 >= 1。
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any

from backend import identity, policy, press_dry_lock


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def list_press_runs(conn: sqlite3.Connection, lot_id: int | None = None) -> list[dict]:
    if lot_id:
        rows = conn.execute(
            """
            SELECT p.*, l.lot_code, s.name AS species_name
            FROM press_runs p
            JOIN hide_lots l ON l.id = p.lot_id
            JOIN hide_species s ON s.id = l.species_id
            WHERE p.lot_id=?
            ORDER BY p.id DESC
            """,
            (lot_id,),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT p.*, l.lot_code, s.name AS species_name
            FROM press_runs p
            JOIN hide_lots l ON l.id = p.lot_id
            JOIN hide_species s ON s.id = l.species_id
            ORDER BY p.id DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


def list_receipts(conn: sqlite3.Connection, lot_id: int | None = None) -> list[dict]:
    if lot_id:
        rows = conn.execute(
            """
            SELECT r.*, p.press_code, l.lot_code
            FROM press_receipts r
            JOIN press_runs p ON p.id = r.press_id
            JOIN hide_lots l ON l.id = r.lot_id
            WHERE r.lot_id=?
            ORDER BY r.id DESC
            """,
            (lot_id,),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT r.*, p.press_code, l.lot_code
            FROM press_receipts r
            JOIN press_runs p ON p.id = r.press_id
            JOIN hide_lots l ON l.id = r.lot_id
            ORDER BY r.id DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


def create_press_run(
    conn: sqlite3.Connection,
    user: dict,
    *,
    press_code: str,
    lot_id: int,
    batch_id: int | None = None,
    shift: str = "乙班",
    press_cycles: int = 1,
    target_moisture_max: float = policy.PRESS_MOISTURE_MAX_PCT,
    note: str = "",
) -> dict[str, Any]:
    """开榨水场次（此时只有榨水任务，尚无回执，不等于齐套）。"""
    press_code = policy.require_text(press_code, "榨水单号")
    shift = policy.require_text(shift or "乙班", "班次", min_len=1, max_len=20)
    lot_id = int(policy.require_positive(lot_id, "蓝湿皮批次"))
    cycles = int(policy.require_positive(press_cycles, "榨水次数"))
    target_max = float(policy.require_positive(target_moisture_max, "含水率上限"))
    if target_max > 100:
        raise policy.RuleError("含水率上限不能超过 100%")
    lot = conn.execute("SELECT * FROM hide_lots WHERE id=?", (lot_id,)).fetchone()
    if not lot:
        raise policy.RuleError("蓝湿皮批次不存在")
    if batch_id is not None:
        batch = conn.execute("SELECT id FROM tan_batches WHERE id=?", (int(batch_id),)).fetchone()
        if not batch:
            raise policy.RuleError("鞣制批次不存在")
    if conn.execute("SELECT id FROM press_runs WHERE press_code=?", (press_code,)).fetchone():
        raise policy.RuleError("榨水单号重复")

    cur = conn.execute(
        """
        INSERT INTO press_runs
          (press_code, lot_id, batch_id, shift, press_cycles, moisture_pct,
           target_moisture_max, status, gate_command, operator, note, created_at, receipt_code)
        VALUES (?, ?, ?, ?, ?, 0, ?, '待榨', ?, ?, ?, ?, '')
        """,
        (
            press_code,
            lot_id,
            int(batch_id) if batch_id is not None else None,
            shift,
            cycles,
            target_max,
            policy.PRESS_GATE_COMMAND,
            user["display_name"],
            note or "",
            _now(),
        ),
    )
    conn.commit()
    identity.audit(conn, user["username"], "开榨水场次", press_code)
    pid = int(cur.lastrowid)
    return dict(conn.execute("SELECT * FROM press_runs WHERE id=?", (pid,)).fetchone())


def land_press_receipt(
    conn: sqlite3.Connection,
    user: dict,
    press_id: int,
    *,
    receipt_code: str,
    moisture_pct: float,
    press_cycles: int | None = None,
    memo: str = "",
) -> dict[str, Any]:
    """落榨水回执并过榨水齐套闸。

    与真空干燥写口共用 ``榨水干燥锁``（按 lot_id），保证回执落账与干燥写入串行。
    含水率/次数不达闸则拒绝落回执（回执不落地）。
    """
    receipt_code = policy.require_text(receipt_code, "榨水回执号")
    moisture = float(policy.require_non_negative(moisture_pct, "榨后含水率"))
    if moisture <= 0 or moisture >= 100:
        raise policy.RuleError("榨后含水率须在 0~100% 之间")
    if conn.execute(
        "SELECT id FROM press_receipts WHERE receipt_code=?", (receipt_code,)
    ).fetchone():
        raise policy.RuleError("榨水回执号重复")

    run0 = conn.execute("SELECT * FROM press_runs WHERE id=?", (int(press_id),)).fetchone()
    if not run0:
        raise policy.RuleError("榨水场次不存在")
    if run0["status"] == "齐套" or run0["receipt_code"]:
        raise policy.RuleError("该榨水场次回执已落地，禁止重复落回执")

    cycles = int(press_cycles) if press_cycles is not None else int(run0["press_cycles"])
    if cycles < policy.PRESS_MIN_CYCLES:
        raise policy.RuleError(f"榨水次数不足 {policy.PRESS_MIN_CYCLES}，齐套闸不通过")

    lot_id = int(run0["lot_id"])
    with press_dry_lock.chain_lock(conn, lot_id, user["username"]):
        run = conn.execute("SELECT * FROM press_runs WHERE id=?", (int(press_id),)).fetchone()
        if not run or run["status"] == "齐套" or run["receipt_code"]:
            raise policy.RuleError("榨水场次已齐套或不存在，禁止重复落回执")
        target_max = float(run["target_moisture_max"])
        if moisture > target_max + 1e-9:
            raise policy.RuleError(
                f"榨后含水率 {moisture:.1f}% 超过齐套上限 {target_max:.1f}%，"
                f"榨水齐套闸不通过，榨水回执不得落地（口令 {policy.PRESS_GATE_COMMAND}）"
            )
        landed_at = _now()
        cur = conn.execute(
            """
            INSERT INTO press_receipts
              (receipt_code, press_id, lot_id, batch_id, moisture_pct, cycles,
               gate_command, landed_by, landed_at, memo)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                receipt_code,
                int(press_id),
                lot_id,
                run["batch_id"],
                round(moisture, 2),
                cycles,
                policy.PRESS_GATE_COMMAND,
                user["display_name"],
                landed_at,
                memo or "",
            ),
        )
        rid = int(cur.lastrowid)
        conn.execute(
            """
            UPDATE press_runs
               SET status='齐套', moisture_pct=?, press_cycles=?, receipt_code=?
             WHERE id=?
            """,
            (round(moisture, 2), cycles, receipt_code, int(press_id)),
        )
        conn.commit()
        identity.audit(
            conn,
            user["username"],
            "落榨水回执·齐套闸通过",
            f"{receipt_code} lot={lot_id} moisture={moisture:.1f}%",
        )
        receipt = dict(conn.execute("SELECT * FROM press_receipts WHERE id=?", (rid,)).fetchone())
        press = dict(conn.execute("SELECT * FROM press_runs WHERE id=?", (int(press_id),)).fetchone())

    gate = completeness_gate(conn, lot_id)
    return {"receipt": receipt, "press": press, "gate": gate}


def completeness_gate(conn: sqlite3.Connection, lot_id: int) -> dict[str, Any]:
    """榨水齐套闸（读模型唯一判据）：返回是否齐套与原因。

    干燥写口事务、干燥页 writable、工序总览对账都以本函数/同一回执事实为依据，
    但各自走独立查询表面（见 dry_flow.dry_board 与 process_overview_flow）。
    """
    lot_id = int(lot_id)
    receipt = conn.execute(
        """
        SELECT r.*, p.press_code, p.status AS press_status,
               p.target_moisture_max, p.press_cycles AS run_cycles
        FROM press_receipts r
        JOIN press_runs p ON p.id = r.press_id
        WHERE r.lot_id=?
        ORDER BY r.id DESC
        LIMIT 1
        """,
        (lot_id,),
    ).fetchone()
    base = {
        "lot_id": lot_id,
        "gate_command": policy.PRESS_GATE_COMMAND,
        "complete": False,
        "reason": "",
        "receipt": dict(receipt) if receipt else None,
        "press": None,
    }
    if receipt is None:
        base["reason"] = "榨水回执未落：蓝湿皮未过榨水，榨水齐套闸不放行"
        return base
    base["press"] = {
        "press_code": receipt["press_code"],
        "status": receipt["press_status"],
        "target_moisture_max": receipt["target_moisture_max"],
    }
    if receipt["press_status"] != "齐套":
        base["reason"] = f"榨水场次状态为「{receipt['press_status']}」，未齐套"
        return base
    if int(receipt["cycles"]) < policy.PRESS_MIN_CYCLES:
        base["reason"] = f"榨水次数不足 {policy.PRESS_MIN_CYCLES}"
        return base
    if float(receipt["moisture_pct"]) > float(receipt["target_moisture_max"]) + 1e-9:
        base["reason"] = (
            f"含水率 {receipt['moisture_pct']}% 超上限 "
            f"{receipt['target_moisture_max']}%，齐套闸不通过"
        )
        return base
    base["complete"] = True
    base["reason"] = "榨水回执已落且齐套"
    return base


def require_press_complete(conn: sqlite3.Connection, lot_id: int) -> dict[str, Any]:
    """干燥写口调用的硬闸：不齐套即抛 RuleError（甲事务内抛出→回滚→正式区零增行）。"""
    gate = completeness_gate(conn, lot_id)
    if not gate["complete"]:
        raise policy.RuleError(
            f"蓝湿皮未过榨水（{gate['reason']}），禁止开真空干燥正式写口"
            f"（主链路：{policy.TB_F02_MAIN_CHAIN}）"
        )
    return gate
