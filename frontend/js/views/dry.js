/* tannbark-02 · 真空干燥页（干燥页）
 * 守护「写口假绿」：可写绿标只能来自 /api/dry/board 的 row.writable
 * （服务端由已落地榨水回执 + 齐套闸派生），前端不得把未榨水行刷成可写。
 * 本班写路径择甲：提交 /api/dry/formal，服务端同事务过闸+写正式区，失败回滚零增行。
 */
const ViewDry = {
  props: { canWrite: Boolean },
  emits: ["msg"],
  data() {
    return {
      board: [],
      records: [],
      overview: null,
      form: {
        dry_code: "",
        lot_id: null,
        dryer_code: "VD-01",
        temp_c: 60,
        vacuum_kpa: -80,
        duration_min: 120,
        note: "",
      },
    };
  },
  async mounted() {
    await this.reload();
  },
  computed: {
    selected() {
      if (this.form.lot_id === null || this.form.lot_id === "") return null;
      const id = Number(this.form.lot_id);
      return this.board.find((r) => r.lot_id === id) || null;
    },
  },
  methods: {
    async reload() {
      try {
        const [b, recs, ov] = await Promise.all([
          BarkApi.dryBoard(),
          BarkApi.dryRecords().catch(() => ({ items: [] })),
          BarkApi.pressOverview().catch(() => null),
        ]);
        this.board = b.items || [];
        this.records = recs.items || [];
        this.overview = ov ? ov.data : null;
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
    async submitFormal() {
      if (!this.selected || !this.selected.writable) {
        this.$emit("msg", "未过榨水齐套闸：干燥写口拒写（不得刷绿）");
        return;
      }
      try {
        await BarkApi.dryFormal({
          ...this.form,
          lot_id: Number(this.form.lot_id),
          temp_c: Number(this.form.temp_c),
          vacuum_kpa: Number(this.form.vacuum_kpa),
          duration_min: Number(this.form.duration_min),
        });
        this.$emit("msg", "真空干燥已写入正式区（甲事务已提交，正式区增行）");
        this.form.dry_code = "";
        await this.reload();
      } catch (e) {
        // 服务端甲事务回滚：未榨水/回执未齐时返回 400，正式区不增行
        this.$emit("msg", e.message);
        await this.reload();
      }
    },
  },
  template: `
  <div>
    <div class="panel tb-f02-banner">
      <h3>真空干燥页 · tannbark-02 正式干燥写口</h3>
      <p class="tb-f02-chain">蓝湿皮未过榨水禁进真空干燥写口（本班路径：甲 · 事务齐套闸）</p>
      <p style="font-size:0.82rem;color:#c4a574;line-height:1.7;margin:6px 0 0">
        防写口假绿：下表「写口状态」绿标只认榨水回执齐套闸返回的
        <code>writable</code>；未榨水行一律红标「未榨水·禁写」，写按钮禁用，
        即使绕过页面直调写口，服务端同一事务也会拒写并回滚。
      </p>
      <div class="row" style="margin-top:8px" v-if="overview">
        <span class="tag" :class="overview.reconcile.green ? 'ok' : 'bad'">
          工序总览对账：{{ overview.reconcile.green ? '绿（正式行均有齐套回执）' : '红（存在无闸正式行）' }}
        </span>
        <span class="tag wait">争用键：{{ overview.lock_key }}</span>
      </div>
    </div>

    <div class="panel">
      <h3>干燥页 · 蓝湿皮写口状态（按榨水页起手核对）</h3>
      <table class="data">
        <thead><tr>
          <th>蓝湿皮批次</th><th>鞣制批次</th><th>班次</th>
          <th>榨水回执</th><th>含水率</th><th>齐套闸</th>
          <th>写口状态（writable）</th><th>正式干燥记录</th>
        </tr></thead>
        <tbody>
          <tr v-for="row in board" :key="row.lot_id">
            <td>{{ row.lot_code }}</td>
            <td>{{ row.formal_batch_code || '—' }}</td>
            <td>{{ row.shift }}</td>
            <td>{{ row.receipt_code || '回执未落' }}</td>
            <td>{{ row.moisture_pct != null ? row.moisture_pct + '%' : '—' }}</td>
            <td>
              <span class="tag" :class="row.gate_complete ? 'ok' : 'bad'" :title="row.gate_reason">
                {{ row.gate_complete ? '齐套' : '未齐套' }}
              </span>
            </td>
            <td>
              <!-- 绿标严格绑定服务端 writable / tag_class，禁止本地刷成可写假绿 -->
              <span class="tag" :class="'tag ' + row.tag_class">
                {{ row.write_state }}
              </span>
              <span v-if="row.writable" class="flash-ok">（可写）</span>
            </td>
            <td>{{ row.formal_dry_code || '—' }}</td>
          </tr>
          <tr v-if="!board.length"><td colspan="8" style="text-align:center;color:#8a9468">
            暂无蓝湿皮候选
          </td></tr>
        </tbody>
      </table>
    </div>

    <div class="panel">
      <h3>正式干燥记录区（vacuum_dry_records）</h3>
      <table class="data">
        <thead><tr>
          <th>干燥记录号</th><th>蓝湿皮</th><th>榨水回执</th><th>干燥机</th>
          <th>温度℃</th><th>真空kPa</th><th>时长min</th><th>写路径</th>
          <th>操作人</th><th>写入时间</th>
        </tr></thead>
        <tbody>
          <tr v-for="r in records" :key="r.id">
            <td>{{ r.dry_code }}</td><td>{{ r.lot_code }}</td>
            <td>{{ r.receipt_code }}</td><td>{{ r.dryer_code }}</td>
            <td>{{ r.temp_c }}</td><td>{{ r.vacuum_kpa }}</td>
            <td>{{ r.duration_min }}</td>
            <td><span class="tag ok">{{ r.write_path }}</span></td>
            <td>{{ r.operator }}</td><td>{{ r.written_at }}</td>
          </tr>
          <tr v-if="!records.length"><td colspan="10" style="text-align:center;color:#8a9468">
            正式区暂无记录（未齐套写入将被事务回滚，不增行）
          </td></tr>
        </tbody>
      </table>
    </div>

    <div class="panel" v-if="canWrite">
      <h3>开真空干燥正式写口（口令 VAC-DRY-正式写口 · 甲事务）</h3>
      <div class="row">
        <label>干燥记录号<input v-model="form.dry_code" placeholder="DRY-F02-xxx"/></label>
        <label>蓝湿皮批次
          <select v-model="form.lot_id">
            <option :value="null">选择批次</option>
            <option v-for="row in board" :key="row.lot_id" :value="row.lot_id"
                    :disabled="!row.writable && row.tag_class !== 'wait'">
              {{ row.lot_code }} · {{ row.write_state }}
            </option>
          </select>
        </label>
        <label>干燥机<input v-model="form.dryer_code"/></label>
        <label>温度℃<input type="number" v-model.number="form.temp_c"/></label>
        <label>真空kPa<input type="number" step="1" v-model.number="form.vacuum_kpa"/></label>
        <label>时长min<input type="number" v-model.number="form.duration_min"/></label>
        <button class="btn"
                :disabled="!selected || !selected.writable"
                @click="submitFormal">
          写入正式干燥
        </button>
      </div>
      <div class="row">
        <label style="flex:1">备注<input v-model="form.note"/></label>
      </div>
      <p class="msg" v-if="selected && !selected.writable && selected.tag_class==='bad'">
        该批未过榨水（{{ selected.gate_reason }}）：按钮已禁用；服务端写口同样拒写。
      </p>
      <p class="msg" v-else-if="selected && selected.tag_class==='wait'">
        该批最新回执已写入正式干燥，请勿重复写口。
      </p>
    </div>
  </div>
  `,
};
