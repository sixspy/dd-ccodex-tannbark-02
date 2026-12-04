"""制革工艺参考表与换算（手册页调用）。"""
from __future__ import annotations

from typing import Any

from backend import policy

TAN_PROCESS_STEPS = [
    {"step": 1, "name": "生皮分选", "desc": "按原皮瑕疵与规格分档，登记头数与毛面积。"},
    {"step": 2, "name": "清水浸水", "desc": "控制水温与时间，使原皮充分回水。"},
    {"step": 3, "name": "浸灰脱毛", "desc": "碱性工序，除去毛发，须控制膨胀度。"},
    {"step": 4, "name": "浸酸", "desc": "降低 pH，为鞣剂渗透创造条件，须连续测值。"},
    {"step": 5, "name": "鞣液配制", "desc": "按配方称量鞣剂、盐、加脂剂，双人复核。"},
    {"step": 6, "name": "配方封存", "desc": "封存后生成校验摘要，正式批次仅引用已封存配方。"},
    {"step": 7, "name": "鞣制循环", "desc": "控制浴比、温度与翻动，记录进出场次；铬鞣出场即蓝湿皮。"},
    {"step": 8, "name": "榨水齐套", "desc": "蓝湿皮榨水压水，含水率达标并落榨水回执（tannbark-02 齐套闸）。"},
    {"step": 9, "name": "真空干燥", "desc": "凭齐套榨水回执开正式干燥写口；未过榨水禁进正式区。"},
    {"step": 10, "name": "厚度检选", "desc": "按样片测厚，不合格不得进入裁样发运扣面积。"},
    {"step": 11, "name": "成革入库", "desc": "按库位容量平方米计量上架。"},
    {"step": 12, "name": "裁样发运", "desc": "裁切样片发运，同步扣减原皮面积台账。"},
]

SPECIES_GRADE_TABLE: list[dict[str, Any]] = [
    {"species": "黄牛皮", "grade": "A", "min_area_m2": 4.2, "defect_max": 2},
    {"species": "黄牛皮", "grade": "B", "min_area_m2": 3.6, "defect_max": 5},
    {"species": "黄牛皮", "grade": "C", "min_area_m2": 3.0, "defect_max": 8},
    {"species": "绵羊皮", "grade": "A", "min_area_m2": 0.9, "defect_max": 3},
    {"species": "绵羊皮", "grade": "B", "min_area_m2": 0.75, "defect_max": 6},
    {"species": "山羊皮", "grade": "A", "min_area_m2": 0.65, "defect_max": 3},
    {"species": "猪皮", "grade": "A", "min_area_m2": 1.1, "defect_max": 4},
    {"species": "猪皮", "grade": "B", "min_area_m2": 0.9, "defect_max": 7},
]

TANNIN_TYPES = [
    {"code": "QT", "name": "栲胶", "ph_range": "3.8-4.5", "note": "植物鞣，收缩少"},
    {"code": "WT", "name": "白鞣", "ph_range": "3.2-4.0", "note": "浅色胚革"},
    {"code": "CH", "name": "铬鞣", "ph_range": "3.5-4.2", "note": "湿蓝，渗透快"},
    {"code": "AL", "name": "铝鞣", "ph_range": "3.0-3.8", "note": "航空航天软革"},
    {"code": "SY", "name": "合成鞣", "ph_range": "3.3-4.3", "note": "匀染助渗"},
]

DEFECT_CODES = [
    {"code": "L01", "name": "刀伤", "action": "降级或转工业革"},
    {"code": "L02", "name": "虫斑", "action": "分拣另处"},
    {"code": "L03", "name": "厚度不匀", "action": "返揉或挑厚检"},
    {"code": "L04", "name": "颜色发花", "action": "禁止高档发运"},
    {"code": "L05", "name": "松面", "action": "加脂返工"},
    {"code": "L06", "name": "粒纹损伤", "action": "降级"},
    {"code": "L07", "name": "含油过高", "action": "脱脂再鞣"},
    {"code": "L08", "name": "面积虚高", "action": "复核皮面积台账"},
]

VAT_TEMP_PROFILE = [
    {"phase": "浸水", "temp_c": 18, "tolerance": 2},
    {"phase": "浸酸", "temp_c": 20, "tolerance": 1},
    {"phase": "初鞣", "temp_c": 28, "tolerance": 2},
    {"phase": "复鞣", "temp_c": 35, "tolerance": 2},
    {"phase": "中和", "temp_c": 32, "tolerance": 2},
    {"phase": "加脂", "temp_c": 38, "tolerance": 3},
]

THICKNESS_BY_USE = [
    {"use": "鞋面革", "mm_min": 1.0, "mm_max": 1.4},
    {"use": "皮带革", "mm_min": 3.0, "mm_max": 3.8},
    {"use": "沙发革", "mm_min": 1.1, "mm_max": 1.6},
    {"use": "手套革", "mm_min": 0.6, "mm_max": 0.9},
    {"use": "汽车座垫", "mm_min": 1.2, "mm_max": 1.5},
]

CUSTOMER_SEGMENTS = [
    {"seg": "高端箱包", "species": ["黄牛皮"], "thick_mm": 1.2, "note": "粒面完整"},
    {"seg": "劳保鞋", "species": ["黄牛皮", "猪皮"], "thick_mm": 1.3, "note": "耐磨"},
    {"seg": "裘皮辅料", "species": ["绵羊皮"], "thick_mm": 0.8, "note": "轻软"},
    {"seg": "工业垫片", "species": ["猪皮", "山羊皮"], "thick_mm": 1.0, "note": "强度优先"},
]


def suggest_pick_ph(species_name: str) -> float:
    key = (species_name or "").strip()
    if "牛" in key:
        return 2.8
    if "羊" in key:
        return 2.6
    if "猪" in key:
        return 2.9
    return 2.7


def area_per_head(species_name: str, grade: str = "B") -> float | None:
    for row in SPECIES_GRADE_TABLE:
        if row["species"] == species_name and row["grade"] == grade:
            return float(row["min_area_m2"])
    return None


def tannin_dose_kg(area_m2: float, tannin_pct: float, bath_ratio: float = 1.2) -> float:
    """按面积与浴比估算鞣剂用量（演示）。"""
    base = max(area_m2, 0.1) * bath_ratio * 12.0
    return round(base * float(tannin_pct) / 100.0, 2)


def shrink_estimate(soak_hours: float, acid_ph: float) -> float:
    """收缩率粗算（演示，非标准）。"""
    h = max(soak_hours, 1.0)
    return round(0.08 + 0.01 * max(0.0, 3.0 - acid_ph) + 0.002 * h, 4)


def handbook() -> dict[str, Any]:
    return {
        "steps": TAN_PROCESS_STEPS,
        "species_grades": SPECIES_GRADE_TABLE,
        "tannins": TANNIN_TYPES,
        "defects": DEFECT_CODES,
        "vat_temps": VAT_TEMP_PROFILE,
        "thickness_uses": THICKNESS_BY_USE,
        "customers": CUSTOMER_SEGMENTS,
        "handover_tannbark02": TANNBARK02_HANDOVER,
    }


# ===========================================================================
# tannbark-02 交班交接簿：事故另抄 + 争用键 + 取舍段 + 甲乙对照栏（分栏）
# ===========================================================================
TANNBARK02_HANDOVER: dict[str, Any] = {
    "id": policy.TB_F02_ID,
    "title": "交班口述笔录 · 卸任工段长复述：乙班蓝湿皮未过榨水却写入真空干燥正式口",
    "source": "交班口述笔录（编号 tannbark-02）",
    "shift": "乙班",
    "incident_phrase": policy.TB_F02_INCIDENT_PHRASE,
    "main_chain": policy.TB_F02_MAIN_CHAIN,
    "lock_key": policy.TB_F02_LOCK_KIND,
    "chosen_path": policy.TB_F02_WRITE_PATH,
    "chosen_path_name": "甲 · 榨水齐套闸与正式干燥写入放进同一数据库事务",
    "rejected_path": "乙 · 影子干燥匣承载请求（仅存对照口令，本班禁止两路并用）",
    "correctness": policy.TB_F02_CORRECTNESS,
    "tradeoff": {
        "decision": "择甲",
        "why": (
            "甲把齐套闸与正式区增行锁在同一事务，落库边界可直接断言"
            "（未齐套则 rollback，vacuum_dry_records 零增行），最贴合"
            "「落库边界必须可断言」的收束要求；乙的影子匣会引入第二写区，"
            "与「写路径只能定一路」冲突，故乙只在对照栏保留口令。"
        ),
        "forbidden": "禁止甲乙两路并用；禁止用单个开关单点救齐三个红测；"
        "写口假绿与对账假绿不得同构。",
    },
    "commands": [
        {
            "slot": "榨水齐套闸",
            "command": policy.PRESS_GATE_COMMAND,
            "column": "甲栏（采用）",
            "say": "回执落地且含水率达标，齐套闸才放行干燥写口。",
        },
        {
            "slot": "正式干燥",
            "command": policy.FORMAL_DRY_COMMAND,
            "column": "甲栏（采用）",
            "say": "同一事务内校验齐套闸并写入正式干燥区，失败整体回滚。",
        },
        {
            "slot": "影子干燥匣",
            "command": policy.SHADOW_DRY_BOX_COMMAND,
            "column": "乙栏（未采用·对照）",
            "say": "乙路径口令：请求先入影子匣，正式栏升正前冻结，齐套后原子迁入。",
        },
        {
            "slot": "榨水干燥锁",
            "command": policy.PRESS_DRY_LOCK_COMMAND,
            "column": "争用段",
            "say": "互斥名逐字「榨水干燥锁」，按蓝湿皮 lot_id 双请求互斥，双成即红。",
        },
    ],
    # 对照栏：甲 / 乙 / 争用段 必须分栏承载，逐行对照、不得混口径
    "comparison": [
        {
            "item": "红测症状分栏（甲测/乙测各管一面，不得互借口径）",
            "jia": (
                "甲测 tests/tb_f02_press_dry.py 锁定落库边界：事故现象「未榨水仍增正式干燥行」"
                "必须被掐死——未榨水调正式写口即 400/RuleError，甲事务回滚，"
                "vacuum_dry_records 正式区 COUNT 前后均为 0。"
            ),
            "yi": (
                "乙测 tests/tb_f02_mirage_dry.py 锁定页面假象：事故现象「干燥页把未榨水刷成可写假绿」"
                "必须被掐死——/api/dry/board 对未榨水行返回 writable=false、green=false、tag_class=bad，"
                "前端绿标 :class 绑定 row.tag_class、写按钮 :disabled 绑定 selected.writable。"
            ),
            "race": (
                "争用测 tests/tb_f02_race_press.py 锁定争用段：「榨水干燥锁双成须红」——"
                "两独立连接并发 acquire 同一 (榨水干燥锁, lot_id) 恰一成一败；"
                "根目录 race_tb_f02_press.py 端到端实跑输出 RESULT=GREEN。"
            ),
        },
        {
            "item": "写路径定稿",
            "jia": "甲：榨水齐套闸与正式干燥写入同一数据库事务，一次 commit；本班唯一写路径。",
            "yi": "乙：影子干燥匣承载请求，正式干燥栏升正前冻结不动，齐套后原子迁入正式区。",
            "race": "争用段另起：互斥名「榨水干燥锁」，ref=蓝湿皮 lot_id。",
        },
        {
            "item": "未榨水时行为",
            "jia": "齐套闸不过 → 事务失败回滚，写口拒写（HTTP 400 RuleError），正式干燥区零增行。",
            "yi": "请求只进影子干燥匣、正式栏不增行，待榨水齐套后原子迁入。",
            "race": "榨水回执落账与正式干燥写口争抢同一把锁，并发双成必须失败。",
        },
        {
            "item": "假绿防护",
            "jia": "干燥页 writable/可写绿标只由已落地榨水回执派生；不可写时按钮禁用，服务端再硬拒。",
            "yi": "影子匣/待升正状态不得把未榨水请求刷成「可写」假绿。",
            "race": "并发双请求恰一成一败，mutex_locks 仅留胜者一行。",
        },
        {
            "item": "对账口径",
            "jia": "工序总览对账把每条正式行与齐套回执逐行反连，脏正式行即红灯；与页面绿标不同构。",
            "yi": "影子匣与正式区分账计数，迁入动作原子且可核对。",
            "race": "锁持有可经 GET /api/press/locks 与 /api/mutex/locks 核查。",
        },
    ],
    "acceptance_order": ["榨水页起手", "再核干燥页", "鞣槽页", "总览页", "外设页"],
    "red_tests": [
        {
            "file": "tests/tb_f02_press_dry.py",
            "label": "失败测甲",
            "assertion": "未榨水仍增正式干燥行（修复后断言正式区零增行、写口 400）",
            "surface": "数据库落库边界（甲事务）",
        },
        {
            "file": "tests/tb_f02_mirage_dry.py",
            "label": "失败测乙",
            "assertion": "干燥页把未榨水刷成可写假绿（修复后 writable=false 红标）",
            "surface": "干燥页读模型/写口绿标",
        },
        {
            "file": "tests/tb_f02_race_press.py",
            "label": "争用失败测",
            "assertion": "榨水干燥锁双成须红（并发双 acquire 恰一成一败）",
            "surface": "锁争用服务 + race_tb_f02_press.py",
        },
    ],
    "red_run_evidence": "首轮 pytest 三文件：15 failed, 1 passed, 1 skipped, 8 errors（退出码 1），见红后才改实现。",
}


LONG_GLOSSARY: list[dict[str, str]] = [
    {"term": "浸酸", "defn": "用酸降低皮坯 pH，打开纤维便于鞣剂结合。"},
    {"term": "鞣液", "defn": "含鞣剂、盐及助剂的浴液，配方须封存后才用于正式结批。"},
    {"term": "结批", "defn": "一场鞣制结束关账；正式结批绑定已封存配方。"},
    {"term": "厚度检", "defn": "对成革样片测厚，判定可否进入裁样发运。"},
    {"term": "库位", "defn": "成革按平方米计量的立体货架单元。"},
    {"term": "扣皮面积", "defn": "裁样发运时从原皮批次剩余面积中扣减。"},
    {"term": "浴比", "defn": "鞣液体积或质量与生皮质量之比。"},
    {"term": "粒面", "defn": "天然表皮纹理层，高档革须保持完整。"},
    {"term": "加脂", "defn": "向皮纤维填充油脂以改善柔软度。"},
    {"term": "空桩", "defn": "预留接口但尚未对接外设驱动的模块。"},
    {"term": "榨水", "defn": "铬鞣后的蓝湿皮经榨水机压除多余水分；含水率达标并落榨水回执才算齐套。"},
    {"term": "榨水回执", "defn": "榨水完成后落地的回执单（RCP 号），是真空干燥正式写入的硬依据；回执未落视同未过榨水。"},
    {"term": "榨水齐套闸", "defn": "以已落地榨水回执、场次齐套、含水率达标为唯一放行条件；未齐套禁止开真空干燥正式写口（口令 PRESS-GATE-齐套）。"},
    {"term": "真空干燥", "defn": "对榨水后蓝湿皮在真空干燥机中低温干燥；正式记录写入 vacuum_dry_records 正式区（口令 VAC-DRY-正式写口）。"},
    {"term": "榨水干燥锁", "defn": "tannbark-02 争用段互斥键，kind 逐字为「榨水干燥锁」，按蓝湿皮 lot_id 串行化回执落账与正式干燥写入，双成即红。"},
    {"term": "影子干燥匣", "defn": "乙路径候选承载区（口令 SHADOW-DRY-BOX）：未齐套请求先入匣、正式栏冻结，齐套后原子迁入；本班择甲，仅作对照不启用。"},
]
for i in range(1, 41):
    LONG_GLOSSARY.append(
        {
            "term": f"工序备忘{i:02d}",
            "defn": f"车间口述规范条目{i:02d}：交接班时核对槽温、pH 与头数，不得以口头变更替代封存配方。",
        }
    )


def glossary() -> list[dict[str, str]]:
    return LONG_GLOSSARY