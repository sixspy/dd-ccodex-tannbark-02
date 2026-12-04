# 交接簿 · tannbark-02

> 交班口述笔录（卸任工段长复述）· 本班独核收束件
> 归档时间：2026-12-04 · 项目：制革鞣制台（tannbark）· 编号：**tannbark-02**

## 一、事故另抄（不得只改角标交差）

- **事故名称（逐字）**：**「未榨水却开真空干燥写口」**
- **班次**：乙班
- **涉事皮**：乙班铬鞣后的**蓝湿皮**（专属夹具批次 `LOT-F02-0202` / 铬鞣正式结批 `TAN-F02-0202`；种子链上对应 `LOT-24-0915` / `TAN-241120`）。
- **事故经过**：蓝湿皮**未过榨水**、**榨水回执未落**，真空干燥正式口却被打开，正式干燥区被写入记录（旧写口不校验榨水齐套闸）。
- **主链路（写死）**：**蓝湿皮未过榨水禁进真空干燥写口。**
- **争用键 / 互斥名（逐字）**：**「榨水干燥锁」**（落 `mutex_locks.kind`，`ref_id = 蓝湿皮 lot_id`）。
- **纪律**：本事故使用 tannbark-02 自有夹具，**不得借邻题口径代过**
  （邻题母题是「未封存鞣液配方禁正式结批」「未合格厚度检禁裁样发运」，夹具编号 `LOT-24-0902` / `CUT-FAIL-*` 与本事故无关）。

## 二、正确性口径（取舍段写死，任何绿标/对账不得放宽）

> 蓝湿皮未过榨水禁进真空干燥写口。蓝湿皮必须持有**已落地且齐套的榨水回执**，
> 真空干燥**正式区**才允许增行；**榨水齐套闸校验与正式干燥写入在同一数据库事务内完成**，
> 未齐套一律回滚，`vacuum_dry_records` 正式表**零增行**。
> 干燥页「可写」绿标只由榨水回执齐套闸派生；工序总览对账绿只由
> 正式行—回执逐行反连核对派生；**写口假绿与对账假绿不得同构**，
> **禁止单点救齐三红**（不得用一个开关/一个标志同时糊弄三个测试面）。

## 三、写路径取舍：择甲，禁止两路并用

本班在甲、乙两路中**择定甲路径为唯一写路径**，乙路径仅保留为对照口径：

| 栏位 | 甲栏（本班采用） | 乙栏（未采用 · 仅对照） |
| --- | --- | --- |
| 路径名 | **甲 · 榨水齐套闸 + 正式干燥写入同一数据库事务** | **乙 · 影子干燥匣承载请求** |
| 机制 | 事务内依次：取「榨水干燥锁」→ 过榨水齐套闸 → 插正式区 `vacuum_dry_records` → 释放锁 → 一次 commit；失败 rollback | 请求先进**影子干燥匣**；正式干燥栏升正前冻结不动；榨水齐套后**原子迁入**正式区 |
| 未榨水时 | **拒写**（HTTP 400 / `RuleError`），事务回滚，正式区零增行、锁行一并回滚 | 请求只进影子匣，正式栏不增行，齐套后再迁移 |
| 落库边界 | 可直接断言：失败前后 `SELECT COUNT(*) FROM vacuum_dry_records WHERE lot_id=?` 不变 | 边界在影子表与迁入事务，需额外断言影子/正式两表 |
| 口令 | `PRESS-GATE-齐套`（榨水齐套闸）<br>`VAC-DRY-正式写口`（正式干燥） | `SHADOW-DRY-BOX`（影子干燥匣口令，**不启用**） |
| 争用段 | 互斥名 **「榨水干燥锁」**，口令 `LOCK-PRESS-DRY`；回执落账与正式写口按同一 `lot_id` 互斥，**双成须红** | 同左（争用段另起，不与写路径选型混用） |

> 说明：代码中不存在影子干燥匣写表/写路径（`store.py` 与 `dry_flow.py` 无 `shadow_dry` 写路径），
> 影子干燥匣仅作为乙栏口令与对照文字保存在本交接簿与 `/api/handbook` 的 `handover_tannbark02` 中。

### 三·补、两红症状分栏（甲测 / 乙测 / 争用测，不得同构、不得互借口径）

| 分栏 | 测试文件 | 红期断言的事故现象（逐字口径） | 修复后可断言口径 |
| --- | --- | --- | --- |
| **甲栏 · 落库边界** | `tests/tb_f02_press_dry.py` | 「**未榨水仍增正式干燥行**」 | 未榨水调 `/api/dry/formal`（及 `/api/dry/vacuum`）→ 400 `RuleError`；甲事务 rollback；`SELECT COUNT(*) FROM vacuum_dry_records WHERE lot_id=?` 前后均为 0；`mutex_locks` 无「榨水干燥锁」残行 |
| **乙栏 · 页面假绿** | `tests/tb_f02_mirage_dry.py` | 「**干燥页把未榨水刷成可写假绿**」 | `/api/dry/board` 未榨水行 `writable=false、green=false、tag_class=bad、write_state=未榨水·禁写`；`dry.js` 绿标绑定 `row.tag_class`、按钮 `:disabled="!selected \|\| !selected.writable"`；刷新不翻绿 |
| **争用栏 · 锁双成** | `tests/tb_f02_race_press.py` + `race_tb_f02_press.py` | 「**榨水干燥锁双成须红**」 | 两独立连接/两个 HTTP 并发请求抢同一 `(榨水干燥锁, lot_id)`：恰一个 200、一个 400；锁表仅胜者一行；脚本 `RESULT=GREEN` 退出 0，双成时 `RESULT=RED` 退出 1 |

> 三个红面对应三套独立机制（事务边界 / 页面读模型 / 锁争用），由跨模块联改分别收口；
> 总览对账 `reconcile_press_dry` 是第四套独立集合核对，专抓「对账假绿」，与页面绿标不同构。

## 四、对照栏口令补记（逐字）

| 对照栏术语 | 口令 | 落点 |
| --- | --- | --- |
| 榨水齐套闸 | `PRESS-GATE-齐套` | `backend/policy.py` · `press_flow.completeness_gate` |
| 正式干燥 | `VAC-DRY-正式写口` | `backend/dry_flow.write_formal_dry`（`POST /api/dry/formal`、`POST /api/dry/vacuum`） |
| 影子干燥匣 | `SHADOW-DRY-BOX` | 仅本簿与工艺手册对照栏（乙路径，未启用） |
| 榨水干燥锁 | `LOCK-PRESS-DRY` / 互斥名 `榨水干燥锁` | `backend/press_dry_lock.py` · `POST /api/press/locks/acquire` |

## 五、红→绿 ritual 与测试台账

1. 先写失败测并运行 `pytest`，**先红**（红日志：`/tmp/tb_f02_red.log`，
   首轮 `15 failed, 1 passed, 1 skipped, 8 errors`，退出码 1）。
2. 见红后才改；改前按序通读既有榨水/干燥/锁/总览相关服务与页面约定，
   并按 **榨水服务 → 真空干燥服务 → 榨水页** 的顺序落新代码。
3. 三份指定测试（逐字文件名）：
   - `tests/tb_f02_press_dry.py` —— **失败测甲**：断言「未榨水仍增正式干燥行」不成立
     （未榨水调正式写口必须 400/RuleError 且正式区零增行、锁无残留）；含交接簿与甲唯一路径断言。
   - `tests/tb_f02_mirage_dry.py` —— **失败测乙面**：干燥页不得把未榨水刷成可写假绿
     （`writable/green/tag_class` 服务端派生；前端绿标绑定 `row.writable`、按钮 `:disabled`；
     页序榨水先于干燥；总览对账独立反连、能抓篡改脏行）。
   - `tests/tb_f02_race_press.py` —— **争用失败测**：「榨水干燥锁」跨连接真并发双 acquire
     恰一成一败（双成即红）；HTTP 锁端点串行互斥；并端到端实跑根目录并发双请求脚本
     `race_tb_f02_press.py`（起 uvicorn 子进程）。
4. 并发双请求脚本：**`race_tb_f02_press.py`**（stdlib，无第三方依赖）。
   用法：先起栈 `TANNBARK_DB=data/tannbark.db .venv/bin/uvicorn app:app --port 13240`，
   再 `python race_tb_f02_press.py http://127.0.0.1:13240`；
   输出 `RESULT=GREEN` 表示锁互斥正确且事故写口被拒，`RESULT=RED`（双成）退出码 1。

## 六、五页核对页序（按口述要求）

**榨水页（`frontend/js/views/press.js`，导航第 5 项）起手**
→ **干燥页（`frontend/js/views/dry.js`，导航第 6 项）再核**
→ 鞣槽页（`views/batches.js`，导航「鞣槽·鞣制结批」，蓝湿皮来源批次）
→ 总览页（`views/dashboard.js`，tannbark-02 对账面板）
→ 外设页（`views/stubs.js`，pH 计/浴温探头具名空桩，原部署不变）。

## 七、部署边界（保持原部署）

- 登录栈不变：`POST /api/login`、`users/sessions` 表、`tanner/bark-demo`（工段长）、
  `viewer/bark-demo`（只读）与角色写权限判定原样保留。
- 数据文件保持原部署：仍使用 `data/tannbark.db`（`TANNBARK_DB` 可覆盖）；
  新表仅经 `store.SCHEMA` 的 `CREATE TABLE IF NOT EXISTS` 增量建立，不删不改既有表与种子。
- 一键起栈方式（README/Dockerfile/docker-compose）未改。

## 八、本班独核收束结论

- [x] 夹具「未榨水却开真空干燥写口」先复现（红），后修复（绿）。
- [x] 甲路径跨模块联改：榨水服务 `backend/press_flow.py` × 真空干燥服务 `backend/dry_flow.py`
      × 锁争用服务 `backend/press_dry_lock.py` × 工序总览 `backend/process_overview_flow.py`
      × `app.py` 路由 × 榨水页/干燥页/总览页/交接簿页。
- [x] 榨水回执未落，干燥写口拒写（甲事务回滚，正式区零增行）。
- [x] 「榨水干燥锁」双成被红；并发脚本可复跑。
- [x] 写口假绿（干燥页 writable）与对账假绿（总览 reconcile 反连）两套结构，不同构。
- [x] 交接簿另抄事故原句与争用键；对照栏补记榨水齐套闸、正式干燥、影子干燥匣口令；甲乙分栏。
- [x] 页序榨水页起手再核干燥页；五页在册可服务。
