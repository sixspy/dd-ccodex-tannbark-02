"""业务不变量与校验。"""
from __future__ import annotations


class RuleError(Exception):
    """可预期业务拒绝。"""


class PermError(PermissionError):
  pass


def require_text(value: str, label: str, min_len: int = 1, max_len: int = 120) -> str:
    v = (value or "").strip()
    if len(v) < min_len:
        raise RuleError(f"{label}不能为空")
    if len(v) > max_len:
        raise RuleError(f"{label}过长")
    return v


def require_positive(n: float, label: str) -> float:
    try:
        x = float(n)
    except (TypeError, ValueError) as exc:
        raise RuleError(f"{label}须为数字") from exc
    if x <= 0:
        raise RuleError(f"{label}须大于零")
    return x


def require_non_negative(n: float, label: str) -> float:
    try:
        x = float(n)
    except (TypeError, ValueError) as exc:
        raise RuleError(f"{label}须为数字") from exc
    if x < 0:
        raise RuleError(f"{label}不能为负")
    return x


# 浸酸 pH 合理区间（演示口径）
PICKLE_PH_MIN = 1.8
PICKLE_PH_MAX = 3.2

# 厚度检选合格带（毫米）
GAUGE_THICK_MIN = 0.9
GAUGE_THICK_MAX = 1.6

# 未封存鞣液禁止正式结批
LIQUOR_MUST_SEAL_FOR_FORMAL = True

# 厚度不合格禁止裁样发运扣面积
GAUGE_MUST_PASS_FOR_CUT = True

# ===========================================================================
# tannbark-02 · 交班事故「未榨水却开真空干燥写口」
# 主链路（写死）：蓝湿皮未过榨水禁进真空干燥写口
# 本班写路径【择甲】，禁止甲乙两路并用：
#   甲 = 榨水齐套闸与正式干燥写入放进同一数据库事务，未齐套则事务失败、正式区零增行。
# 乙（影子干燥匣）仅在交接簿对照栏保留口令，不作为本班写路径启用。
# ===========================================================================
TB_F02_ID = "tannbark-02"
TB_F02_INCIDENT_PHRASE = "未榨水却开真空干燥写口"
TB_F02_MAIN_CHAIN = "蓝湿皮未过榨水禁进真空干燥写口"
TB_F02_LOCK_KIND = "榨水干燥锁"  # 争用段互斥名，逐字固定，禁止改写
TB_F02_WRITE_PATH = "甲"

# 正确性口径（取舍段写死，任何页面绿标/对账绿都不得放宽）：
TB_F02_CORRECTNESS = (
    "正确性口径写死：蓝湿皮未过榨水禁进真空干燥写口。"
    "蓝湿皮必须持有已落地且齐套的榨水回执，真空干燥正式区才允许增行；"
    "榨水齐套闸校验与正式干燥写入在同一数据库事务内完成，未齐套一律回滚，"
    "正式干燥表零增行。干燥页可写绿标只由榨水回执齐套闸派生，"
    "工序总览对账绿只由正式行-回执逐行反连核对派生，二者不同构，"
    "禁止用单个开关/单点救齐写口假绿与对账假绿。"
)

# 榨水齐套闸演示口径：榨后含水率上限（%）与最少榨水次数
PRESS_MOISTURE_MAX_PCT = 55.0
PRESS_MIN_CYCLES = 1

# 对照栏口令（逐字）
PRESS_GATE_COMMAND = "PRESS-GATE-齐套"        # 榨水齐套闸口令（甲）
FORMAL_DRY_COMMAND = "VAC-DRY-正式写口"       # 正式干燥写口口令（甲）
SHADOW_DRY_BOX_COMMAND = "SHADOW-DRY-BOX"     # 影子干燥匣口令（乙，仅对照，不启用）
PRESS_DRY_LOCK_COMMAND = "LOCK-PRESS-DRY"    # 榨水干燥锁争用口令