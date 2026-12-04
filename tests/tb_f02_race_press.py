"""tannbark-02 · 争用失败测（tb_f02_race_press）。

互斥名逐字固定为「榨水干燥锁」。断言：同一 ref（蓝湿皮 lot）上两个持有者并发
获取该锁时，【不得双成】——恰有一个成功，另一个必须失败（红的对象是「双成」本身：
若锁失效导致双成，本测即红）。

另含：
  - 经由既有 backend.mutex 用逐字键的跨连接并发核对（兼容锁争用服务口径）；
  - HTTP 锁端点的串行第二持有者拒绝；
  - 仓库根并发双请求脚本 race_tb_f02_press.py 的端到端实跑（起 uvicorn 子进程）。
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from tb_f02_kit import LOCK_KIND, ROOT, api, auth_headers, build_incident, make_db


def _wait_health(base: str, timeout: float = 45.0) -> None:
    deadline = time.time() + timeout
    last = ""
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(base + "/api/health", timeout=3) as r:
                if r.status == 200:
                    return
        except Exception as e:  # noqa: BLE001
            last = str(e)
            time.sleep(0.5)
    raise RuntimeError(f"server not ready: {last}")


def _free_port() -> int:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = int(s.getsockname()[1])
    s.close()
    return port


# ---------------------------------------------------------------------------
# 1. 锁键逐字固定
# ---------------------------------------------------------------------------
def test_lock_key_is_exact_chinese_name():
    from backend import policy, press_dry_lock

    assert press_dry_lock.LOCK_KIND == "榨水干燥锁"
    assert policy.TB_F02_LOCK_KIND == "榨水干燥锁"
    assert LOCK_KIND == "榨水干燥锁"


# ---------------------------------------------------------------------------
# 2. 跨连接真并发：双 acquire 不得双成
# ---------------------------------------------------------------------------
def test_concurrent_acquire_of_press_dry_lock_never_double_wins(tmp_path):
    from backend import press_dry_lock
    from backend.store import connect

    db_path, seed_conn = make_db(tmp_path, name="race_lock.db")
    fx = build_incident(seed_conn)
    ref_id = fx["lot_id"]
    seed_conn.close()

    outcomes: dict[str, str] = {}
    errors: dict[str, str] = {}
    barrier = threading.Barrier(2)

    def worker(holder: str) -> None:
        conn = connect(db_path)
        try:
            barrier.wait(timeout=10)
            press_dry_lock.acquire(conn, ref_id, holder, commit=True)
            outcomes[holder] = "acquired"
        except Exception as e:  # noqa: BLE001
            errors[holder] = f"{type(e).__name__}: {e}"
            outcomes[holder] = "rejected"
            try:
                conn.rollback()
            except Exception:  # noqa: BLE001
                pass
        finally:
            conn.close()

    t_a = threading.Thread(target=worker, args=("race-holder-A",))
    t_b = threading.Thread(target=worker, args=("race-holder-B",))
    t_a.start()
    t_b.start()
    t_a.join(timeout=30)
    t_b.join(timeout=30)
    assert not t_a.is_alive() and not t_b.is_alive(), "并发线程超时"

    winners = [h for h, v in outcomes.items() if v == "acquired"]
    losers = [h for h, v in outcomes.items() if v == "rejected"]
    # —— 「榨水干燥锁双成须红」：双成（两个都 acquired）直接判失败 ——
    assert len(winners) == 1, f"锁双成！outcomes={outcomes} errors={errors}"
    assert len(losers) == 1, f"应有一个争用失败者：{outcomes}"
    assert any("榨水干燥锁" in msg for msg in errors.values()), errors

    # 锁表中该键只有一行，持有方即胜者
    check = connect(db_path)
    try:
        rows = check.execute(
            "SELECT holder FROM mutex_locks WHERE kind=? AND ref_id=?",
            (LOCK_KIND, ref_id),
        ).fetchall()
        assert len(rows) == 1
        assert rows[0]["holder"] == winners[0]
    finally:
        check.close()


def test_legacy_mutex_with_literal_key_also_excludes_second_holder(tmp_path):
    """锁争用服务若复用 backend.mutex，逐字键同样必须互斥。"""
    from backend import mutex
    from backend.store import connect

    db_path, conn_a = make_db(tmp_path, name="race_legacy.db")
    fx = build_incident(conn_a)
    ref_id = fx["lot_id"]

    mutex.acquire(conn_a, LOCK_KIND, ref_id, "legacy-A")
    conn_b = connect(db_path)
    try:
        with pytest.raises(PermissionError):
            mutex.acquire(conn_b, LOCK_KIND, ref_id, "legacy-B")
    finally:
        conn_b.close()
        mutex.release(conn_a, LOCK_KIND, ref_id, "legacy-A")
        conn_a.close()


# ---------------------------------------------------------------------------
# 3. HTTP 锁端点：串行第二持有者被拒，释放后可再获
# ---------------------------------------------------------------------------
def test_lock_http_endpoint_enforces_exclusion_and_release(api):
    fx = build_incident(api.conn)
    headers = auth_headers(api.client)
    ref = fx["lot_id"]

    r1 = api.client.post(
        "/api/press/locks/acquire", headers=headers, json={"ref_id": ref, "holder": "http-A"}
    )
    assert r1.status_code == 200, r1.text
    assert r1.json()["ok"] is True

    r2 = api.client.post(
        "/api/press/locks/acquire", headers=headers, json={"ref_id": ref, "holder": "http-B"}
    )
    assert r2.status_code == 400, r2.text
    assert "榨水干燥锁" in r2.json()["error"]

    rl = api.client.post(
        "/api/press/locks/release", headers=headers, json={"ref_id": ref, "holder": "http-A"}
    )
    assert rl.status_code == 200, rl.text

    r3 = api.client.post(
        "/api/press/locks/acquire", headers=headers, json={"ref_id": ref, "holder": "http-B"}
    )
    assert r3.status_code == 200, r3.text
    api.client.post(
        "/api/press/locks/release", headers=headers, json={"ref_id": ref, "holder": "http-B"}
    )

    locks = api.client.get("/api/press/locks", headers=headers).json()["items"]
    assert all(not (x["kind"] == LOCK_KIND and x["ref_id"] == ref) for x in locks)


# ---------------------------------------------------------------------------
# 4. 并发双请求脚本 race_tb_f02_press：端到端实跑
# ---------------------------------------------------------------------------
def test_race_script_file_contract():
    script = ROOT / "race_tb_f02_press.py"
    assert script.is_file(), "缺少并发双请求脚本 race_tb_f02_press.py"
    src = script.read_text(encoding="utf-8")
    assert LOCK_KIND in src
    assert "Thread" in src or "threading" in src
    assert "/api/press/locks/acquire" in src
    # 脚本自身的红绿判据：双成必须以非零退出/RESULT=RED 暴露
    assert "RESULT=GREEN" in src and "RESULT=RED" in src


def test_race_script_end_to_end_against_uvicorn(tmp_path):
    script = ROOT / "race_tb_f02_press.py"
    if not script.is_file():
        pytest.skip("race script not present yet")

    port = _free_port()
    db_path = tmp_path / "race_e2e.db"
    log_path = tmp_path / "uvicorn.log"
    env = os.environ.copy()
    env["TANNBARK_DB"] = str(db_path)
    env["PYTHONPATH"] = str(ROOT)

    log_f = open(log_path, "wb")  # noqa: SIM115
    server = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=str(ROOT),
        env=env,
        stdout=log_f,
        stderr=subprocess.STDOUT,
    )
    base = f"http://127.0.0.1:{port}"
    try:
        _wait_health(base)
        proc = subprocess.run(
            [sys.executable, str(script), base],
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if proc.returncode != 0 or "RESULT=GREEN" not in proc.stdout:
            tail = log_path.read_text(encoding="utf-8", errors="replace")[-4000:]
            pytest.fail(
                f"race script failed rc={proc.returncode}\n"
                f"--- stdout ---\n{proc.stdout}\n--- stderr ---\n{proc.stderr}\n"
                f"--- server log tail ---\n{tail}"
            )
        assert "双成" in proc.stdout or "仅" in proc.stdout
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
        log_f.close()
