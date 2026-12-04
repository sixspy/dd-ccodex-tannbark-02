const ViewDashboard = {
  emits: ["msg"],
  data() {
    return { stats: {}, meta: null, f02: null };
  },
  async mounted() {
    await this.reload();
  },
  methods: {
    async reload() {
      try {
        const [d, m, ov] = await Promise.all([
          BarkApi.dashboard(),
          BarkApi.meta(),
          BarkApi.pressOverview().catch(() => null),
        ]);
        this.stats = d.data || {};
        this.meta = m;
        this.f02 = ov ? ov.data : null;
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
  },
  template: `
  <div>
    <div class="flow-chain">
      <span>生皮入池</span><span class="sep">→</span>
      <span>浸酸测值</span><span class="sep">→</span>
      <span>鞣液封存</span><span class="sep">→</span>
      <span>鞣槽结批·蓝湿皮</span><span class="sep">→</span>
      <span>榨水齐套</span><span class="sep">→</span>
      <span>真空干燥</span><span class="sep">→</span>
      <span>厚度检选</span><span class="sep">→</span>
      <span>成革库位</span><span class="sep">→</span>
      <span>裁样发运</span>
    </div>

    <div class="panel" v-if="f02">
      <h3>tannbark-02 榨水 → 真空干燥 · 工序总览与对账</h3>
      <p class="tb-f02-chain">{{ f02.main_chain }}</p>
      <div class="row" style="margin-bottom:10px">
        <span class="tag" :class="f02.reconcile.green ? 'ok' : 'bad'">
          对账{{ f02.reconcile.green ? '绿：正式行均挂齐套回执' : '红：发现无闸正式行' }}
        </span>
        <span class="tag wait">写路径：{{ f02.write_path }}（事务齐套闸）</span>
        <span class="tag bad">争用键：{{ f02.lock_key }}</span>
        <button class="btn btn-ghost" style="margin-left:auto" @click="reload">刷新</button>
      </div>
      <div class="stat-grid">
        <div class="stat-card"><div class="num">{{ f02.counts.press_runs || 0 }}</div><div class="lbl">榨水场次</div></div>
        <div class="stat-card"><div class="num">{{ f02.counts.press_receipts || 0 }}</div><div class="lbl">榨水回执</div></div>
        <div class="stat-card"><div class="num">{{ f02.counts.gate_complete_lots || 0 }}</div><div class="lbl">齐套蓝湿皮</div></div>
        <div class="stat-card"><div class="num">{{ f02.counts.formal_dry_records || 0 }}</div><div class="lbl">正式干燥行</div></div>
        <div class="stat-card"><div class="num" :style="{color: f02.reconcile.green ? 'var(--ok)' : 'var(--danger)'}">
          {{ f02.reconcile.green ? '平' : '红' }}
        </div><div class="lbl">回执-正式对账</div></div>
      </div>
      <div v-if="f02.reconcile.mismatches.length" style="margin-top:10px">
        <p class="msg" style="margin:0 0 6px">对账假绿拦截（与干燥页写口绿标不同构）：</p>
        <table class="data">
          <thead><tr><th>干燥记录</th><th>批次</th><th>问题</th></tr></thead>
          <tbody>
            <tr v-for="m in f02.reconcile.mismatches" :key="m.dry_code">
              <td>{{ m.dry_code }}</td><td>{{ m.lot_code }}</td>
              <td>{{ (m.reasons||[]).join('；') }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-if="f02.reconcile.pending_press.length" style="font-size:0.82rem;color:#c4a574;margin-top:10px">
        未齐套候选（干燥页应为红标禁写）：
        <span v-for="p in f02.reconcile.pending_press" :key="p.lot_id" style="margin-right:12px">
          {{ p.lot_code }}（{{ p.reason }}）
        </span>
      </p>
      <p style="font-size:0.78rem;color:#8a9468;margin-top:8px">{{ f02.reconcile.basis }}</p>
    </div>

    <div class="panel">
      <h3>台账概览</h3>
      <div class="stat-grid">
        <div class="stat-card"><div class="num">{{ stats.hide_lots || 0 }}</div><div class="lbl">生皮批次</div></div>
        <div class="stat-card"><div class="num">{{ stats.pools || 0 }}</div><div class="lbl">入池单</div></div>
        <div class="stat-card"><div class="num">{{ stats.sealed_recipes || 0 }}</div><div class="lbl">已封存配方</div></div>
        <div class="stat-card"><div class="num">{{ stats.formal_batches || 0 }}</div><div class="lbl">正式结批</div></div>
        <div class="stat-card"><div class="num">{{ stats.passed_gauge || 0 }}</div><div class="lbl">合格检厚</div></div>
        <div class="stat-card"><div class="num">{{ stats.cut_orders || 0 }}</div><div class="lbl">发运单</div></div>
      </div>
      <button class="btn" style="margin-top:12px" @click="reload">刷新</button>
    </div>
    <div class="panel" v-if="meta">
      <h3>系统元信息</h3>
      <p style="font-size:0.88rem;line-height:1.7;color:#e8dcc8">
        {{ meta.name }} · {{ meta.domain }} / {{ meta.subdomain }}<br/>
        端口 {{ meta.port }} · 不变量：{{ (meta.invariants||[]).join('；') }}
      </p>
    </div>
  </div>
  `,
};
