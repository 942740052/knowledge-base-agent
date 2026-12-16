<template>
  <!-- 网关调用路由 v1.52.0：KPI 带 + SVG 静态拓扑 + 路由分布条形 + 分段耗时
       数据源 GET /timings/gateway-stats（管理端）；无图表库，纯 CSS/SVG 自绘 -->
  <div class="pg">
    <PageHeader icon="git-branch" title="网关调用路由" sub="网关链路拓扑、路由分布与分段耗时观测">
      <template #actions>
        <div class="gw-win" role="group" aria-label="统计时间窗">
          <button
            v-for="w in WINDOWS" :key="w.value" type="button"
            class="gw-win-btn" :data-active="hours === w.value"
            @click="hours = w.value"
          >{{ w.label }}</button>
        </div>
      </template>
    </PageHeader>

    <!-- 分段计时未开启提示条 -->
    <div v-if="stats && !stats.timing_enabled" class="gw-alert" role="alert">
      <AppIcon name="alert-circle" :size="15" />
      <span>分段计时未开启：分段耗时与首字延迟暂无数据，仅展示路由分布与问答总量（可在后端配置开启 TIMING 后恢复）。</span>
    </div>

    <!-- KPI 数据带 -->
    <section class="pg-kpi" aria-label="核心指标">
      <div class="pg-kpi-seg">
        <div class="pg-kpi-num">{{ stats ? stats.route_total : '—' }}</div>
        <div class="pg-kpi-meta"><span class="pg-kpi-label">问答总量</span><span class="pg-kpi-delta">近 {{ windowLabel }}</span></div>
      </div>
      <div class="pg-kpi-seg">
        <div class="pg-kpi-num">{{ fmtMs(stats?.kpi.ttft_p50) }}</div>
        <div class="pg-kpi-meta"><span class="pg-kpi-label">首字延迟 p50</span><span class="pg-kpi-delta">ms</span></div>
      </div>
      <div class="pg-kpi-seg">
        <div class="pg-kpi-num">{{ fmtMs(stats?.kpi.avg_ms) }}</div>
        <div class="pg-kpi-meta"><span class="pg-kpi-label">平均总耗时</span><span class="pg-kpi-delta">ms</span></div>
      </div>
      <div class="pg-kpi-seg">
        <div class="pg-kpi-num gw-kpi-refuse" :class="{ 'is-bad': refuseRate > 0 }">{{ pct(stats?.kpi.refuse_rate) }}</div>
        <div class="pg-kpi-meta"><span class="pg-kpi-label">拒答率</span><span class="pg-kpi-delta">refuse</span></div>
      </div>
      <div class="pg-kpi-seg">
        <div class="pg-kpi-num">{{ stats ? stats.n_records : '—' }}</div>
        <div class="pg-kpi-meta"><span class="pg-kpi-label">计时样本数</span><span class="pg-kpi-delta">timing</span></div>
      </div>
    </section>

    <!-- 链路拓扑（自绘 SVG，四层） -->
    <section class="pg-card" aria-label="链路拓扑">
      <div class="pg-card-head">
        <h2 class="pg-card-title">调用链路拓扑</h2>
        <span class="gw-topo-note">浏览器 → nginx 接入层 → FastAPI 应用层 → 数据与模型层</span>
      </div>
      <svg :viewBox="`0 0 ${W} ${H}`" class="gw-topo-svg" role="img" aria-label="网关调用链路拓扑图">
        <!-- 主干连线（品牌色） -->
        <line class="gw-trunk" :x1="480" y1="72" :x2="480" y2="102" />
        <line class="gw-trunk" :x1="480" y1="176" :x2="480" y2="206" />
        <!-- 应用层 → 数据与模型层扇出 -->
        <line
          v-for="n in dataNodes" :key="`l-${n.label}`"
          class="gw-branch" :x1="480" y1="282" :x2="n.cx" :y2="n.y"
        />

        <!-- 第一层：浏览器 -->
        <g class="gw-node">
          <rect class="gw-box is-user" :x="480 - 90" y="22" width="180" height="50" :rx="8" />
          <text :x="480" y="43" class="gw-box-title">浏览器</text>
          <text :x="480" y="61" class="gw-box-sub">员工 / 管理端 SPA（Vue 3）</text>
          <title>用户浏览器：发起问答与管理端请求，问答走 SSE 流式</title>
        </g>

        <!-- 第二层：nginx 接入层网关 -->
        <g class="gw-node">
          <rect class="gw-box is-gateway" :x="480 - 210" y="102" width="420" height="74" :rx="8" />
          <text :x="480" y="124" class="gw-box-title">nginx 接入层网关</text>
          <text :x="480" y="143" class="gw-box-sub">:8080 · TLS 终结位预留</text>
          <text :x="480" y="161" class="gw-box-sub">限流 auth 5r/m + api 20r/s · SSE 免缓冲</text>
          <title>nginx 接入层网关：监听 8080；auth 限流 5 次/分钟、api 限流 20 次/秒；SSE 响应免缓冲透传；TLS 终结位预留</title>
        </g>

        <!-- 第三层：FastAPI 应用层网关 -->
        <g class="gw-node">
          <rect class="gw-box is-gateway" :x="480 - 210" y="206" width="420" height="76" :rx="8" />
          <text :x="480" y="228" class="gw-box-title">FastAPI 应用层网关</text>
          <text :x="480" y="247" class="gw-box-sub">:8000 · JWT 鉴权 · CORS · 缓存头</text>
          <text :x="480" y="265" class="gw-box-sub">27 个 router</text>
          <title>FastAPI 应用层网关：监听 8000；JWT 鉴权、CORS、缓存头；挂载 27 个 router</title>
        </g>

        <!-- 第四层：数据与模型层 -->
        <g v-for="n in dataNodes" :key="n.label" class="gw-node">
          <rect class="gw-box is-data" :x="n.cx - 90" :y="n.y" width="180" height="50" :rx="8" />
          <text :x="n.cx" :y="n.y + 22" class="gw-box-title">{{ n.label }}</text>
          <text :x="n.cx" :y="n.y + 40" class="gw-box-sub">{{ n.sub }}</text>
          <title>{{ n.tip }}</title>
        </g>
        <text :x="20" :y="n.y + 30" class="gw-layer-tag" v-for="n in layerTags" :key="n.text">{{ n.text }}</text>
      </svg>
    </section>

    <!-- 路由分布（横向条形） -->
    <section class="pg-card" aria-label="路由分布">
      <div class="pg-card-head">
        <h2 class="pg-card-title">路由分布</h2>
        <span class="gw-topo-note">按次数降序 · 占比为窗口内问答占比</span>
      </div>
      <div class="gw-route-list">
        <div
          v-for="r in routeRows" :key="r.route"
          class="gw-route-row" :class="{ 'is-refuse': r.route === 'refuse' }"
        >
          <span class="pg-route-badge">{{ routeLabel(r.route) }}</span>
          <span class="gw-route-track">
            <span class="gw-route-bar" :style="{ width: routePct(r.count) }"></span>
          </span>
          <span class="gw-route-num">{{ r.count }} 次 · {{ pct(r.ratio) }}</span>
        </div>
        <div v-if="!routeRows.length" class="pg-empty">时间窗内暂无路由调用记录</div>
      </div>
    </section>

    <!-- 分段耗时（七段口径，只画出现的段） -->
    <section class="pg-card" aria-label="分段耗时">
      <div class="pg-card-head">
        <h2 class="pg-card-title">分段耗时</h2>
        <span class="gw-topo-note">p50 / p95 双条对比 · 毫秒 · 仅显示窗口内出现的分段</span>
      </div>
      <div class="gw-seg-list">
        <div v-for="s in segmentRows" :key="s.key" class="gw-seg-row">
          <span class="gw-seg-name">
            {{ s.label }}
            <i class="gw-seg-key">{{ s.key }}</i>
          </span>
          <div class="gw-seg-bars">
            <div class="gw-seg-barline">
              <span class="gw-seg-track">
                <span class="gw-seg-bar is-p50" :style="{ width: segPct(s.p50) }"></span>
              </span>
              <span class="gw-seg-val">p50 {{ fmtMs(s.p50) }}ms</span>
            </div>
            <div class="gw-seg-barline">
              <span class="gw-seg-track">
                <span class="gw-seg-bar is-p95" :style="{ width: segPct(s.p95) }"></span>
              </span>
              <span class="gw-seg-val">p95 {{ fmtMs(s.p95) }}ms</span>
            </div>
          </div>
          <span class="gw-seg-n">n={{ s.n }}</span>
        </div>
        <div v-if="!segmentRows.length" class="pg-empty">时间窗内暂无分段计时样本</div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { gatewayStats, type GatewayStats } from '../../api/client'
import PageHeader from '../../components/PageHeader.vue'
import AppIcon from '../../components/AppIcon.vue'

// ===== 时间窗切换（24h / 72h / 7 天，切换重新请求） =====
const WINDOWS = [
  { label: '24 小时', value: 24 },
  { label: '72 小时', value: 72 },
  { label: '7 天', value: 168 },
]
const hours = ref(24)
const windowLabel = computed(() => WINDOWS.find((w) => w.value === hours.value)?.label || `${hours.value} 小时`)

const stats = ref<GatewayStats | null>(null)

async function load() {
  try {
    const { data } = await gatewayStats(hours.value)
    stats.value = data
  } catch {
    /* 拦截器已提示；页面保留空态 */
  }
}
onMounted(load)
watch(hours, load)

// ===== 数字格式化 =====
function fmtMs(v?: number | null) {
  if (v == null) return '—'
  return v >= 1000 ? (v / 1000).toFixed(2) + 's' : Math.round(v).toString()
}
function pct(v?: number | null) {
  if (v == null) return '—'
  return `${(v * 100).toFixed(1)}%`
}

// ===== KPI：拒答率（>0 用警示色） =====
const refuseRate = computed(() => stats.value?.kpi.refuse_rate ?? 0)

// ===== 路由分布：按 count 降序，refuse 用状态警示色 =====
const ROUTE_LABELS: Record<string, string> = {
  kb: '知识库', catalog: '文档清单', web: '联网', fallback: '兜底', tools: '工具',
  casual: '闲聊', direct: '直答', refuse: '拒答', clarify: '澄清', unknown: '未知',
}
function routeLabel(r: string) { return ROUTE_LABELS[r] || r }

const routeRows = computed(() =>
  [...(stats.value?.route_stats || [])].sort((a, b) => b.count - a.count))
const maxRouteCount = computed(() => Math.max(1, ...routeRows.value.map((r) => r.count)))
function routePct(n: number) { return `${Math.max(2, Math.round((n / maxRouteCount.value) * 100))}%` }

// ===== 分段耗时：七段固定口径，只渲染出现的段 =====
const SEG_ORDER = ['rewrite', 'expand', 'retrieve', 'fuse', 'rerank', 'answerability', 'generate']
const SEG_LABELS: Record<string, string> = {
  rewrite: '查询改写', expand: '查询扩展', retrieve: '向量检索', fuse: '多路融合',
  rerank: '重排', answerability: '可答性判断', generate: '生成',
}

const segmentRows = computed(() => {
  const segs = stats.value?.segment_stats || {}
  return SEG_ORDER
    .filter((k) => segs[k])
    .map((k) => ({ key: k, label: SEG_LABELS[k] || k, ...segs[k] }))
})
const maxSegMs = computed(() => Math.max(1, ...segmentRows.value.map((s) => s.p95)))
function segPct(ms: number) { return `${Math.max(1.5, Math.round((ms / maxSegMs.value) * 100))}%` }

// ===== 拓扑图静态坐标（自绘 SVG，参考 WikiGraph 画法，无图表库） =====
const W = 960
const H = 386
const dataNodes = [
  { label: 'Chroma 向量库', sub: '向量检索', cx: 174, y: 310, tip: 'Chroma：知识切片向量库，承载 kb 路由的向量检索' },
  { label: 'SQLite', sub: '业务数据', cx: 378, y: 310, tip: 'SQLite：用户 / 会话 / 文档 / 日志等业务数据落库' },
  { label: 'DeepSeek', sub: '问答生成', cx: 582, y: 310, tip: 'DeepSeek：问答生成主模型（answer / rewrite 等段）' },
  { label: '硅基流动', sub: '嵌入 / 备用', cx: 786, y: 310, tip: '硅基流动：Embedding 与备用模型通道' },
]
// 层级左侧竖排标注
const layerTags = [
  { text: '终端层', y: 34 },
  { text: '接入层', y: 126 },
  { text: '应用层', y: 230 },
  { text: '数据与模型层', y: 322 },
]
</script>

<style scoped>
/* ---- 页面骨架：与 AdminDashboardView 同体系（pg / pg-kpi / pg-card） ---- */
.pg {
  max-width: 1120px;
  margin: 0 auto;
  width: 100%;
  padding: 0 28px 28px;
  display: flex;
  flex-direction: column;
  gap: 20px;
  font-variant-numeric: tabular-nums;
}

/* ---- KPI 数据带（复用管理总览同款类） ---- */
.pg-kpi {
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  padding: 18px 20px;
  display: flex;
}
.pg-kpi-seg { flex: 1; min-width: 0; }
.pg-kpi-seg + .pg-kpi-seg {
  border-left: 1px solid var(--zhiku-border);
  padding-left: 24px;
}
.pg-kpi-num {
  font-size: 24px;
  font-weight: 600;
  color: var(--zhiku-ink);
  line-height: 1.2;
  font-variant-numeric: tabular-nums;
}
.pg-kpi-meta {
  display: flex;
  align-items: baseline;
  gap: 10px;
  margin-top: 5px;
}
.pg-kpi-label { font-size: 12px; color: var(--zhiku-ink-3); }
.pg-kpi-delta {
  font-family: var(--zhiku-font-mono);
  font-size: 11px;
  color: var(--zhiku-ink-3);
}
.gw-kpi-refuse.is-bad { color: var(--zhiku-state-error); }

/* ---- 卡片（复用管理总览同款类） ---- */
.pg-card {
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  padding: 18px 20px;
  min-width: 0;
}
.pg-card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}
.pg-card-title {
  font-size: 16px;
  font-weight: 600;
  color: var(--zhiku-ink);
  line-height: 1.3;
  margin: 0;
}
.pg-route-badge {
  display: inline-block;
  font-family: var(--zhiku-font-mono);
  font-size: 10px;
  line-height: 1;
  padding: 3px 8px;
  border-radius: 999px;
  background: var(--zhiku-surface-2);
  color: var(--zhiku-ink-2);
  white-space: nowrap;
  flex-shrink: 0;
}
.pg-empty { padding: 16px 0; font-size: 13px; color: var(--zhiku-ink-3); }

/* ---- 时间窗切换（页头右操作区） ---- */
.gw-win {
  display: inline-flex;
  gap: 2px;
  padding: 3px;
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-md);
  background: var(--zhiku-card);
}
.gw-win-btn {
  border: none;
  background: transparent;
  font-family: inherit;
  font-size: 12px;
  line-height: 1;
  padding: 7px 12px;
  border-radius: 6px;
  color: var(--zhiku-ink-2);
  cursor: pointer;
  transition: background-color .15s ease, color .15s ease;
}
.gw-win-btn:hover { background: var(--zhiku-surface-2); color: var(--zhiku-ink); }
.gw-win-btn[data-active="true"] {
  background: var(--zhiku-brand-wash);
  color: var(--zhiku-brand-mid);
  font-weight: 600;
}

/* ---- 分段计时未开启提示条（状态警示语义） ---- */
.gw-alert {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  border: 1px solid var(--zhiku-state-warning);
  border-radius: var(--zhiku-radius-md);
  background: var(--zhiku-card);
  color: var(--zhiku-state-warning);
  font-size: 13px;
}

/* ---- 拓扑图（自绘 SVG） ---- */
.gw-topo-note { font-size: 12px; color: var(--zhiku-ink-3); }
.gw-topo-svg {
  width: 100%;
  height: auto;
  display: block;
}
.gw-trunk {
  stroke: var(--zhiku-brand-mid);
  stroke-width: 2;
}
.gw-branch { stroke: var(--zhiku-border); stroke-width: 1.5; }
.gw-node { cursor: default; }
.gw-box {
  fill: var(--zhiku-card);
  stroke: var(--zhiku-border);
  stroke-width: 1.5;
  transition: stroke .15s ease, fill .15s ease;
}
.gw-box.is-user { stroke-dasharray: 5 3; }
.gw-box.is-gateway { fill: var(--zhiku-brand-wash); stroke: var(--zhiku-brand-mid); }
.gw-node:hover .gw-box { stroke: var(--zhiku-primary); }
.gw-node:hover .gw-box.is-data { fill: var(--zhiku-brand-wash); }
.gw-box-title {
  font-size: 14px;
  font-weight: 600;
  fill: var(--zhiku-ink);
  text-anchor: middle;
}
.gw-box-sub {
  font-size: 11px;
  fill: var(--zhiku-ink-2);
  text-anchor: middle;
  font-family: var(--zhiku-font-mono);
}
.gw-layer-tag {
  font-size: 11px;
  fill: var(--zhiku-ink-3);
  font-family: var(--zhiku-font-mono);
}

/* ---- 路由分布条形 ---- */
.gw-route-list { display: flex; flex-direction: column; gap: 12px; }
.gw-route-row {
  display: grid;
  grid-template-columns: 72px 1fr 150px;
  align-items: center;
  gap: 12px;
  min-width: 0;
}
.gw-route-track {
  height: 12px;
  border-radius: 999px;
  background: var(--zhiku-surface-2);
  overflow: hidden;
}
.gw-route-bar {
  display: block;
  height: 100%;
  border-radius: 999px;
  background: var(--zhiku-brand-mid);
  min-width: 0;
}
.gw-route-row.is-refuse .gw-route-bar { background: var(--zhiku-state-error); }
.gw-route-row.is-refuse .pg-route-badge {
  background: var(--zhiku-state-error);
  color: #fff;
}
.gw-route-num {
  font-family: var(--zhiku-font-mono);
  font-size: 12px;
  color: var(--zhiku-ink-2);
  text-align: right;
  white-space: nowrap;
}

/* ---- 分段耗时（p50 / p95 双条） ---- */
.gw-seg-list { display: flex; flex-direction: column; gap: 14px; }
.gw-seg-row {
  display: grid;
  grid-template-columns: 108px 1fr 64px;
  align-items: center;
  gap: 12px;
  min-width: 0;
}
.gw-seg-name {
  font-size: 13px;
  color: var(--zhiku-ink);
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
}
.gw-seg-key {
  font-style: normal;
  font-family: var(--zhiku-font-mono);
  font-size: 10px;
  color: var(--zhiku-ink-3);
}
.gw-seg-bars { display: flex; flex-direction: column; gap: 4px; min-width: 0; }
.gw-seg-barline {
  display: grid;
  grid-template-columns: 1fr 96px;
  align-items: center;
  gap: 10px;
  min-width: 0;
}
.gw-seg-track {
  height: 8px;
  border-radius: 999px;
  background: var(--zhiku-surface-2);
  overflow: hidden;
}
.gw-seg-bar {
  display: block;
  height: 100%;
  border-radius: 999px;
  min-width: 0;
}
.gw-seg-bar.is-p50 { background: var(--zhiku-brand-dim); }
.gw-seg-bar.is-p95 { background: var(--zhiku-brand-mid); }
.gw-seg-val {
  font-family: var(--zhiku-font-mono);
  font-size: 11px;
  color: var(--zhiku-ink-2);
  white-space: nowrap;
}
.gw-seg-n {
  font-family: var(--zhiku-font-mono);
  font-size: 11px;
  color: var(--zhiku-ink-3);
  text-align: right;
}

@media (max-width: 860px) {
  .pg-kpi { flex-wrap: wrap; gap: 14px 0; }
  .pg-kpi-seg { flex: 1 1 40%; }
  .pg-kpi-seg:nth-child(3) { border-left: none; padding-left: 0; }
  .gw-route-row { grid-template-columns: 72px 1fr 120px; }
}
</style>
