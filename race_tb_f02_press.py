#!/usr/bin/env python3
"""race_tb_f02_press — tannbark-02「榨水干燥锁」并发双请求脚本。

交班任务要求的并发双请求脚本（编号 tannbark-02，争用键逐字：榨水干燥锁）。

它做两件事：
  A. 争用段：两个线程同时向 POST /api/press/locks/acquire 发起双请求，
     对同一 ref（tannbark-02 事故夹具蓝湿皮 lot_id）争抢「榨水干燥锁」。
     正确行为 = 恰有一个请求获锁（200），另一个被拒（400，榨水干燥锁争用失败）。
     若两个都获锁 = 「双成」，脚本打印 RESULT=RED 并以退出码 1 失败（双成须红）。
  B. 事故复现：核对干燥页 /api/dry/board 把未榨水夹具标为 writable=false，
     且 POST /api/dry/formal 被甲路径事务拒绝（400 + 榨水），正式区不增行。

用法：
    python race_tb_f02_press.py [BASE_URL]
默认 BASE_URL=http://127.0.0.1:13240
前置起栈（仓库根）：
    TANNBARK_DB=data/tannbark.db .venv/bin/uvicorn app:app --port 13240
（系统 python 亦可：python3 -m uvicorn app:app --port 13240，需已装 requirements）

本脚本仅用 Python 标准库。退出码：0 = 全部口径成立（RESULT=GREEN）；1 = 发现双成/假绿/写口未拒。
"""
from __future__ import annotations

import json
import sys
import threading
import time
import urllib.error
import urllib.request

LOCK_KEY = "榨水干燥锁"
DEFAULT_BASE = "http://127.0.0.1:13240"
USERNAME = "tanner"
PASSWORD = "bark-demo"


def call(method: str, path: str, token: str | None = None, body: dict | None = None,
         base: str = DEFAULT_BASE, timeout: float = 20.0):
    url = base.rstrip("/") + path
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json; charset=utf-8"}
    if token:
        headers["X-Token"] = token
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")
        try:
            return e.code, json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            return e.code, {"error": raw}
    except Exception as e:  # noqa: BLE001
        return -1, {"error": f"{type(e).__name__}: {e}"}


def login(base: str) -> str:
    status, data = call("POST", "/api/login", body={"username": USERNAME, "password": PASSWORD}, base=base)
    if status != 200 or not data.get("token"):
        raise RuntimeError(f"登录失败 status={status} data={data}")
    print(f"[login] {USERNAME} 登录成功")
    return data["token"]


def ensure_fixture(base: str, token: str) -> int:
    status, data = call("POST", "/api/press/fixture/tannbark-02", token=token, body={}, base=base)
    if status != 200:
        raise RuntimeError(f"事故夹具准备失败 status={status} data={data}")
    fx = data["fixture"]
    print(f"[fixture] {fx['lot_code']} lot_id={fx['lot_id']} gate_complete={fx['gate_complete']} "
          f"（{fx['gate_reason']}）")
    return int(fx["lot_id"])


def race_lock(base: str, token: str, ref_id: int) -> bool:
    """并发双请求抢锁；返回 True 表示恰一成一败（互斥正确）。"""
    results: dict[str, tuple[int, dict]] = {}
    barrier = threading.Barrier(2)

    def one(holder: str) -> None:
        barrier.wait(timeout=15)
        status, data = call(
            "POST", "/api/press/locks/acquire", token=token,
            body={"ref_id": ref_id, "holder": holder}, base=base,
        )
        results[holder] = (status, data)
        print(f"[race] {holder} -> HTTP {status} {json.dumps(data, ensure_ascii=False)[:160]}")

    t_a = threading.Thread(target=one, args=("race-A",), name="race-A")
    t_b = threading.Thread(target=one, args=("race-B",), name="race-B")
    t_a.start(); t_b.start()
    t_a.join(timeout=40); t_b.join(timeout=40)

    winners = [h for h, (st, _) in results.items() if st == 200]
    rejected = [h for h, (st, d) in results.items() if st != 200]

    ok_exclusion = len(winners) == 1 and len(rejected) == 1
    if ok_exclusion:
        loser_data = results[rejected[0]][1]
        if LOCK_KEY not in json.dumps(loser_data, ensure_ascii=False):
            print(f"[race] 警告：失败方错误信息未含互斥名「{LOCK_KEY}」：{loser_data}")
        print(f"[race] 锁互斥正确：仅 {winners[0]} 获锁，{rejected[0]} 被拒"
              f"（{LOCK_KEY} 双成被红）")
        # 释放胜者持有的锁，避免污染后续
        st, _ = call("POST", "/api/press/locks/release", token=token,
                     body={"ref_id": ref_id, "holder": winners[0]}, base=base)
        print(f"[race] 释放胜者锁 -> HTTP {st}")
    else:
        print(f"[race] !! 双成/异常：winners={winners} results={results}")
    return ok_exclusion


def check_incident(base: str, token: str, ref_id: int) -> bool:
    """事故复现：页面不得假绿，写口必须拒写且正式区不增行。"""
    ok = True
    status, board = call("GET", "/api/dry/board", token=token, base=base)
    if status != 200:
        print(f"[incident] 干燥页读取失败 HTTP {status} {board}")
        return False
    row = next((x for x in board.get("items", []) if int(x.get("lot_id", -1)) == ref_id), None)
    if row is None:
        print(f"[incident] 干燥页未见夹具 lot_id={ref_id}")
        return False
    print(f"[incident] 干燥页行：{row.get('lot_code')} state={row.get('write_state')} "
          f"writable={row.get('writable')} tag_class={row.get('tag_class')}")
    if row.get("writable") is True or row.get("tag_class") == "ok" and not row.get("gate_complete"):
        print("[incident] !! 写口假绿：未榨水被刷成可写绿标")
        ok = False
    else:
        print("[incident] 干燥页未把未榨水刷成可写假绿（红标禁写）")

    dry_code = f"DRY-RACE-{int(time.time())}"
    status, data = call("POST", "/api/dry/formal", token=token,
                        body={"dry_code": dry_code, "lot_id": ref_id}, base=base)
    err = str(data.get("error", ""))
    print(f"[incident] 未榨水开正式写口 {dry_code} -> HTTP {status} {err[:120]}")
    if status == 400 and "榨水" in err:
        print("[incident] 甲路径事务拒写正确（齐套闸不过，正式区零增行）")
    else:
        print(f"[incident] !! 写口未按口径拒写（期望 400 含『榨水』）")
        ok = False

    status2, board2 = call("GET", "/api/dry/board", token=token, base=base)
    row2 = next((x for x in board2.get("items", []) if int(x.get("lot_id", -1)) == ref_id), None)
    if row2 and row2.get("writable") is not False:
        print("[incident] !! 拒写后干燥页状态发生异常翻绿")
        ok = False
    return ok


def main() -> int:
    base = sys.argv[1] if len(sys.argv) > 1 else __import__("os").environ.get("BASE_URL", DEFAULT_BASE)
    print(f"=== race_tb_f02_press · {LOCK_KEY} 并发双请求 · base={base} ===")
    try:
        token = login(base)
        ref_id = ensure_fixture(base, token)
        race_ok = race_lock(base, token, ref_id)
        incident_ok = check_incident(base, token, ref_id)
    except Exception as e:  # noqa: BLE001
        print(f"[fatal] {type(e).__name__}: {e}")
        print("RESULT=RED")
        return 1

    if race_ok and incident_ok:
        print("RESULT=GREEN：榨水干燥锁无双成；未榨水写口拒写、页面无假绿。")
        return 0
    print("RESULT=RED：存在锁双成或事故口径失效，按任务要求判红。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
