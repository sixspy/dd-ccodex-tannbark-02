/* tannbark-02 · 榨水页（主链起手页）
 * 蓝湿皮未过榨水禁进真空干燥写口。
 * 本页负责开榨水场次、落榨水回执（过榨水齐套闸，口令 PRESS-GATE-齐套），
 * 并展示争用键「榨水干燥锁」下的回执状态。
 */
const ViewPress = {
  props: { canWrite: Boolean },
  emits: ["msg"],
  data() {
    return {
      incident: null,
      runs: [],
      receipts: [],
      lots: [],
      batches: [],
      locks: [],
      runForm: {
        press_code: "",
        lot_id: null,
        batch_id: null,
        shift: "乙班",
        press_cycles: 2,
        target_moisture_max: 55.0,
        note: "",
      },
      receiptForm: {
        press_id: null,
        receipt_code: "",
        moisture_pct: 48.0,
        press_cycles: null,
        memo: "",
      },
    };
  },
  async mounted() {
    await this.reload();
  },
  computed: {
    openRuns() {
      return this.runs.filter((r) => r.status !== "齐套");
    },
  },
  methods: {
    async reload() {
      try {
        const [ov, runs, receipts, lots, batches, locks] = await Promise.all([
          BarkApi.pressOverview().catch(() => null),
          BarkApi.pressRuns(),
          BarkApi.pressReceipts(),
          BarkApi.lots(),
          BarkApi.batches(),
          BarkApi.pressLocks().catch(() => ({ items: [] })),
        ]);
        this.incident = ov ? ov.data : null;
        this.runs = runs.items || [];
        this.receipts = receipts.items || [];
        this.lots = lots.items || [];
        this.batches = batches.items || [];
        this.locks = locks.items || [];
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
    async ensureFixture() {
      try {
        const r = await BarkApi.pressFixtureTannbark02();
        this.$emit("msg", `事故夹具就绪：${r.fixture.lot_code}（${r.fixture.gate_reason}）`);
        await this.reload();
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
    async createRun() {
      try {
        await BarkApi.pressCreate({
          ...this.runForm,
          lot_id: Number(this.runForm.lot_id),
          batch_id: this.runForm.batch_id ? Number(this.runForm.batch_id) : null,
          press_cycles: Number(this.runForm.press_cycles),
          target_moisture_max: Number(this.runForm.target_moisture_max),
        });
        this.$emit("msg", "榨水场次已开（尚未落回执，不等于齐套）");
        this.runForm.press_code = "";
        await this.reload();
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
    async landReceipt() {
      try {
        const r = await BarkApi.pressReceipt(this.receiptForm.press_id, {
          receipt_code: this.receiptForm.receipt_code,
          moisture_pct: Number(this.receiptForm.moisture_pct),
          press_cycles:
            this.receiptForm.press_cycles === null || this.receiptForm.press_cycles === ""
              ? null
              : Number(this.receiptForm.press_cycles),
          memo: this.receiptForm.memo,
        });
        this.$emit(
          "msg",
          r.gate && r.gate.complete
            ? `榨水回执 ${r.receipt.receipt_code} 已落地，齐套闸通过（PRESS-GATE-齐套）`
            : "回执已处理但齐套闸未过",
        );
        this.receiptForm.receipt_code = "";
        this.receiptForm.memo = "";
        await this.reload();
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
  },
  template: `
  <div>
    <div class="panel tb-f02-banner">
      <h3>榨水页 · tannbark-02 交班事故链起手</h3>
      <p class="tb-f02-chain">主链路（写死）：蓝湿皮未过榨水禁进真空干燥写口</p>
      <div class="row" style="margin-bottom:6px">
        <span class="tag bad">事故口径：未榨水却开真空干燥写口</span>
        <span class="tag wait">争用键：榨水干燥锁</span>
        <span class="tag ok">本班写路径：甲 · 事务齐套闸</span>
        <button class="btn btn-ghost" style="margin-left:auto" @click="ensureFixture">
          载入/核对 tannbark-02 事故夹具
        </button>
      </div>
      <p style="font-size:0.82rem;color:#c4a574;line-height:1.7;margin:6px 0 0">
        榨水场次开单只代表任务下达；只有落「榨水回执」且含水率/次数过齐套闸，
        干燥页才会出现可写绿标。回执未落，干燥写口必须拒写。
      </p>
    </div>

    <div class="panel">
      <h3>榨水场次</h3>
      <table class="data">
        <thead><tr>
          <th>榨水单号</th><th>蓝湿皮批次</th><th>鞣制批次</th><th>班次</th>
          <th>次数</th><th>含水率实测</th><th>上限</th><th>状态</th><th>回执号</th>
        </tr></thead>
        <tbody>
          <tr v-for="r in runs" :key="r.id">
            <td>{{ r.press_code }}</td>
            <td>{{ r.lot_code }}</td>
            <td>{{ r.batch_id }}</td>
            <td>{{ r.shift }}</td>
            <td>{{ r.press_cycles }}</td>
            <td>{{ r.moisture_pct ? r.moisture_pct + '%' : '未测' }}</td>
            <td>{{ r.target_moisture_max }}%</td>
            <td>
              <span class="tag" :class="r.status==='齐套'?'ok':'wait'">{{ r.status }}</span>
            </td>
            <td>{{ r.receipt_code || '—' }}</td>
          </tr>
          <tr v-if="!runs.length"><td colspan="9" style="text-align:center;color:#8a9468">
            暂无榨水场次，请先开单（或载入事故夹具后开单）
          </td></tr>
        </tbody>
      </table>
    </div>

    <div class="panel">
      <h3>榨水回执（齐套闸凭证）</h3>
      <table class="data">
        <thead><tr>
          <th>回执号</th><th>榨水单</th><th>蓝湿皮</th><th>含水率</th>
          <th>次数</th><th>口令</th><th>落地人</th><th>落地时间</th>
        </tr></thead>
        <tbody>
          <tr v-for="rc in receipts" :key="rc.id">
            <td>{{ rc.receipt_code }}</td>
            <td>{{ rc.press_code }}</td>
            <td>{{ rc.lot_code }}</td>
            <td>{{ rc.moisture_pct }}%</td>
            <td>{{ rc.cycles }}</td>
            <td><span class="tag ok">{{ rc.gate_command }}</span></td>
            <td>{{ rc.landed_by }}</td>
            <td>{{ rc.landed_at }}</td>
          </tr>
          <tr v-if="!receipts.length"><td colspan="8" style="text-align:center;color:#b85c4a">
            榨水回执未落：蓝湿皮处于「未过榨水」状态，真空干燥写口将被拒写
          </td></tr>
        </tbody>
      </table>
      <p v-if="locks.length" style="font-size:0.8rem;color:#8a9468;margin-top:8px">
        当前榨水干燥锁持有：
        <span v-for="l in locks" :key="l.id" style="margin-right:10px">
          {{ l.kind }}·ref={{ l.ref_id }}·{{ l.holder }}
        </span>
      </p>
    </div>

    <div class="panel" v-if="canWrite">
      <h3>开榨水场次</h3>
      <div class="row">
        <label>榨水单号<input v-model="runForm.press_code" placeholder="PRS-F02-xxx"/></label>
        <label>蓝湿皮批次
          <select v-model="runForm.lot_id"><option :value="null">选择批次</option>
            <option v-for="l in lots" :key="l.id" :value="l.id">{{ l.lot_code }}（{{ l.grade_hint || l.status }}）</option>
          </select>
        </label>
        <label>鞣制批次
          <select v-model="runForm.batch_id"><option :value="null">可选</option>
            <option v-for="b in batches" :key="b.id" :value="b.id">{{ b.batch_code }}</option>
          </select>
        </label>
        <label>班次<input v-model="runForm.shift"/></label>
        <label>榨水次数<input type="number" min="1" v-model.number="runForm.press_cycles"/></label>
        <label>含水率上限%<input type="number" step="0.1" v-model.number="runForm.target_moisture_max"/></label>
        <button class="btn" @click="createRun">开榨水单</button>
      </div>
      <div class="row">
        <label style="flex:1">备注<input v-model="runForm.note"/></label>
      </div>
    </div>

    <div class="panel" v-if="canWrite">
      <h3>落榨水回执 · 过齐套闸（口令 PRESS-GATE-齐套）</h3>
      <div class="row">
        <label>榨水场次
          <select v-model="receiptForm.press_id"><option :value="null">选择未齐套场次</option>
            <option v-for="r in openRuns" :key="r.id" :value="r.id">
              {{ r.press_code }} / {{ r.lot_code }}（上限 {{ r.target_moisture_max }}%）
            </option>
          </select>
        </label>
        <label>回执号<input v-model="receiptForm.receipt_code" placeholder="RCP-F02-xxx"/></label>
        <label>实测含水率%<input type="number" step="0.1" v-model.number="receiptForm.moisture_pct"/></label>
        <label>榨水次数<input type="number" min="1" placeholder="沿用场次" v-model.number="receiptForm.press_cycles"/></label>
        <button class="btn" @click="landReceipt">落回执·过闸</button>
      </div>
      <p class="msg" style="margin-top:6px">
        含水率超过上限或次数不足时，回执拒绝落地；这是甲路径事务闸的第一道凭证。
      </p>
    </div>
  </div>
  `,
};
