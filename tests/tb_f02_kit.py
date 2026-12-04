"""tannbark-02（tb_f02）测试共享夹具与公共构造。

本模块只构造「未榨水却开真空干燥写口」事故夹具与临时库，
不依赖任何 tb_f02 新服务模块是否已实现——红测阶段即可被收集运行。

主链路（写死）：蓝湿皮未过榨水禁进真空干燥写口。
互斥键（逐字）：榨水干燥锁。
"""
from __future__ import annotations

import sys
import tempfile
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from backend.store import bootstrap, connect  # noqa: E402

# —— 与 backend.policy / backend.press_dry_lock 约定的逐字锚点 ——
LOCK_KIND = "榨水干燥锁"
INCIDENT_PHRASE = "未榨水却开真空干燥写口"
MAIN_CHAIN = "蓝湿皮未过榨水禁进真空干燥写口"
ID = "tannbark-02"

INCIDENT_LOT_CODE = "LOT-F02-0202"
INCIDENT_POOL_CODE = "POOL-F02-0202"
INCIDENT_BATCH_CODE = "TAN-F02-0202"

# 对照（齐套）夹具，编号独立，禁止借用母题 LOT-24-0902 / CUT-FAIL / batch-2 口径
READY_LOT_CODE = "LOT-F02-0203"
READY_POOL_CODE = "POOL-F02-0203"
READY_BATCH_CODE = "TAN-F02-0203"

TANNER = {"id": 1, "username": "tanner", "display_name": "鞣制工", "role": "工段长"}


def make_db(tmpdir: str | Path | None = None, name: str = "tb_f02.db"):
    """创建临时库并完成建表+种子；返回 (db_path, conn)。"""
    d = Path(tmpdir) if tmpdir else Path(tempfile.mkdtemp(prefix="tb_f02_"))
    d.mkdir(parents=True, exist_ok=True)
    path = d / name
    conn = connect(path)
    bootstrap(conn)
    return path, conn


def fresh_conn(tmp_path=None):
    _, conn = make_db(tmp_path)
    return conn


def build_incident(
    conn,
    *,
    lot_code: str = INCIDENT_LOT_CODE,
    pool_code: str = INCIDENT_POOL_CODE,
    batch_code: str = INCIDENT_BATCH_CODE,
    created_at: str = "2026-12-04T01:51:00+00:00",
) -> dict:
    """构造 tannbark-02 专属事故夹具：乙班铬鞣蓝湿皮（正式铬鞣批次已结批）。

    关键状态：该蓝湿皮【没有任何榨水回执】，即「未过榨水」。
    这正是交班笔录所述「未榨水却开真空干燥写口」的起点。
    """
    lot = conn.execute("SELECT id FROM hide_lots WHERE lot_code=?", (lot_code,)).fetchone()
    if lot is None:
        cur = conn.execute(
            """
            INSERT INTO hide_lots
              (lot_code, species_id, supplier, head_count, gross_area_m2,
               remain_area_m2, grade_hint, status, locked, created_at)
            VALUES (?, 1, '乙班交班夹具', 24, 96.0, 96.0, '蓝湿皮', '已鞣制', 1, ?)
            """,
            (lot_code, created_at),
        )
        lot_id = int(cur.lastrowid)
        conn.execute(
            """
            INSERT INTO pool_entries
              (entry_code, lot_id, vat_id, soak_hours, operator, status, entered_at, note)
            VALUES (?, ?, 4, 10.0, '鞣制工', '已出池', ?, 'tannbark-02 乙班蓝湿皮入池')
            """,
            (pool_code, lot_id, created_at),
        )
        pool_id = int(
            conn.execute("SELECT id FROM pool_entries WHERE entry_code=?", (pool_code,)).fetchone()["id"]
        )
        conn.execute(
            """
            INSERT INTO tan_batches
              (batch_code, vat_id, recipe_id, pool_id, head_in, status,
               formal_close, close_mode, operator, started_at, closed_at, note)
            VALUES (?, 3, 3, ?, 24, '正式结批', 1, 'formal', '鞣制工', ?, ?,
                    'tannbark-02 乙班铬鞣蓝湿皮（事故夹具：未过榨水）')
            """,
            (batch_code, pool_id, created_at, created_at),
        )
    else:
        lot_id = int(lot["id"])
    batch_id = int(
        conn.execute("SELECT id FROM tan_batches WHERE batch_code=?", (batch_code,)).fetchone()["id"]
    )
    conn.commit()
    return {"lot_id": lot_id, "batch_id": batch_id, "lot_code": lot_code, "batch_code": batch_code}


@pytest.fixture
def api(tmp_path, monkeypatch):
    """TestClient + 指向临时库的 app 全局连接；同时固定 TANNBARK_DB，
    使锁端点的独立短连接也落在同一临时库。"""
    from fastapi.testclient import TestClient

    import app as appmod

    _path, conn = make_db(tmp_path)
    monkeypatch.setenv("TANNBARK_DB", str(_path))
    old_conn = appmod._conn
    appmod._conn = conn
    try:
        with TestClient(appmod.app) as client:
            yield types.SimpleNamespace(client=client, conn=conn, db_path=_path)
    finally:
        appmod._conn = old_conn
        conn.close()


def auth_headers(client, username: str = "tanner", password: str = "bark-demo") -> dict:
    r = client.post("/api/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"X-Token": r.json()["token"]}
