<template>
  <!-- 管理总览 v1.5：与设计稿 page-admin-dashboard 同源（KPI 带 + 最近会话 + 最近日志） -->
  <div class="pg">
    <PageHeader icon="layout-dashboard" title="管理总览" sub="知识库运行状态与近期动态一览" />

    <!-- KPI 数据带 -->
    <section class="pg-kpi" aria-label="核心指标">
      <div class="pg-kpi-seg">
        <div class="pg-kpi-num">{{ statDocs }}</div>
        <div class="pg-kpi-meta"><span class="pg-kpi-label">文档</span><span class="pg-kpi-delta">—</span></div>
      </div>
      <div class="pg-kpi-seg">
        <div class="pg-kpi-num">{{ statChunks }}</div>
        <div class="pg-kpi-meta"><span class="pg-kpi-label">切块</span><span class="pg-kpi-delta">—</span></div>
      </div>
      <div class="pg-kpi-seg">
        <div class="pg-kpi-num">{{ statSessions }}</div>
        <div class="pg-kpi-meta"><span class="pg-kpi-label">会话</span><span class="pg-kpi-delta">+{{ statWeek }} 本周</span></div>
      </div>
      <div class="pg-kpi-seg">
        <div class="pg-kpi-num">{{ statUsers }}</div>
        <div class="pg-kpi-meta"><span class="pg-kpi-label">用户</span><span class="pg-kpi-delta">—</span></div>
      </div>
    </section>

    <!-- v1.48.0 数据可视化：文档状态环图 + 会话趋势柱状图（纯 CSS 实现） -->
    <section class="pg-charts" aria-label="数据图表">
      <div class="pg-card">
        <div class="pg-card-head">
          <h2 class="pg-card-title">文档状态分布</h2>
          <span v-if="unsortedCount > 0" class="pg-donut-warn">未分类 {{ unsortedCount }} 篇</span>
        </div>
        <div class="pg-donut-wrap">
          <div class="pg-donut" :style="{ background: donutStyle }">
            <span class="pg-donut-hole"><b>{{ statDocs }}</b><i>文档</i></span>
          </div>
          <div class="pg-donut-legend">
            <div v-for="(n, k) in docStatusSegs" :key="k" class="pg-legend-row" :class="{ 'is-zero': !n }">
              <span class="pg-legend-dot" :class="'is-' + k"></span>
              <span class="pg-legend-label">{{ statusLabel(String(k)) }}</span>
              <span class="pg-legend-num">{{ n }}</span>
            </div>
            <div class="pg-legend-row is-unsorted">
              <span class="pg-legend-dot is-unsorted-dot"></span>
              <span class="pg-legend-label">未分类</span>
              <span class="pg-legend-num">{{ unsortedCount }}</span>
            </div>
          </div>
        </div>
      </div>
      <div class="pg-card">
        <div class="pg-card-head">
          <h2 class="pg-card-title">会话趋势（近 14 天）</h2>
          <span class="pg-trend-sum">共 {{ trendTotal }} 个会话</span>
        </div>
        <div class="pg-trend">
          <div v-for="d in sessionTrend" :key="d.day" class="pg-trend-col" :title="`${d.label} · ${d.n} 个会话`">
            <span class="pg-trend-bar" :style="{ height: trendBar(d.n) }"></span>
            <span class="pg-trend-label">{{ d.label }}</span>
          </div>
        </div>
      </div>
    </section>

    <!-- v1.46.0 核心功能入口：管理端高频页面直达（仪表盘整合诉求） -->
    <section class="pg-card" aria-label="核心功能入口">
      <div class="pg-card-head">
        <h2 class="pg-card-title">核心功能入口</h2>
      </div>
      <div class="pg-quick">
        <router-link v-for="q in quickLinks" :key="q.to" :to="q.to" class="pg-quick-item">
          <span class="pg-quick-ic"><AppIcon :name="q.icon" :size="15" /></span>
          <span class="pg-quick-txt">
            <span class="pg-quick-name">{{ q.name }}</span>
            <span class="pg-quick-desc">{{ q.desc }}</span>
          </span>
        </router-link>
      </div>
    </section>

    <!-- v1.46.0 系统状态概览：服务健康 + 运行模式（数据源 /api/health） -->
    <section class="pg-card pg-status" aria-label="系统状态">
      <div class="pg-status-item">
        <span class="pg-status-dot" :class="healthOk ? 'is-ok' : 'is-bad'"></span>
        <span class="pg-status-label">服务状态</span>
        <span class="pg-status-value">{{ healthOk ? '正常' : '不可达' }}</span>
      </div>
      <div class="pg-status-item">
        <span class="pg-status-label">运行模式</span>
        <span class="pg-status-value">{{ healthOk ? (health.offline ? '离线演示' : '在线') : '—' }}</span>
      </div>
    </section>

    <!-- Token 用量卡（v1.10.0，对齐 WeKnora message_usage / chat-history-stats） -->
    <section class="pg-card" aria-label="Token 用量">
      <div class="pg-card-head">
        <h2 class="pg-card-title">作答 Token 用量</h2>
        <select v-model.number="usagePeriod" class="pg-period" aria-label="用量统计区间" @change="loadUsage">
          <option v-for="days in [7, 14, 30]" :key="days" :value="days">近 {{ days }} 天</option>
        </select>
      </div>
      <p class="pg-usage-note">汇总已完成问答中作答模型上报的用量。查目录等直接回答也计入问答轮次。</p>
      <div v-if="usageLoading" class="pg-empty" role="status">正在加载用量…</div>
      <div v-else-if="!usage" class="pg-empty">
        <span role="status">用量加载失败</span>
        <el-button @click="loadUsage">重试</el-button>
      </div>
      <template v-else>
      <p class="pg-usage-note">{{ usage.window.start_day }} 至 {{ usage.window.end_day }} · 服务端日期</p>
      <div class="pg-usage-kpi">
        <div class="pg-usage-seg">
          <div class="pg-kpi-num">{{ usage.totals.turns }}</div>
          <div class="pg-kpi-meta"><span class="pg-kpi-label">问答轮次</span></div>
        </div>
        <div class="pg-usage-seg">
          <div class="pg-kpi-num">{{ usage.totals.with_tokens ? fmtTokens(usage.totals.total_tokens) : '—' }}</div>
          <div class="pg-kpi-meta"><span class="pg-kpi-label">已上报 Token</span></div>
        </div>
        <div class="pg-usage-seg">
          <div class="pg-kpi-num">{{ usage.totals.with_tokens }}</div>
          <div class="pg-kpi-meta"><span class="pg-kpi-label">有用量记录的轮次</span></div>
        </div>
        <div class="pg-usage-seg">
          <div class="pg-kpi-num">{{ usage.totals.turns ? usage.totals.avg_duration_ms + ' ms' : '—' }}</div>
          <div class="pg-kpi-meta"><span class="pg-kpi-label">平均答复耗时</span></div>
        </div>
      </div>
      <p v-if="!usage.totals.with_tokens" class="pg-usage-note">该区间暂无 Token 上报记录。</p>
      <div v-else class="pg-usage-days">
        <div v-for="d in usageDays" :key="d.day" class="pg-usage-day">
          <span class="pg-usage-day-label">{{ d.day.slice(5) }}</span>
          <span class="pg-usage-day-track">
            <span class="pg-usage-day-bar" :style="{ width: barWidth(d.total_tokens) }"></span>
          </span>
          <span class="pg-usage-day-num" :title="d.with_tokens ? '已上报' : '无上报'">{{ d.with_tokens ? fmtTokens(d.total_tokens) : '—' }}</span>
        </div>
      </div>
      <div v-if="usage.by_route.length" class="pg-usage-routes">
        <span v-for="r in usage.by_route" :key="r.route" class="pg-route-badge">{{ routeLabel(r.route) }} · {{ r.turns }} 轮</span>
      </div>
      </template>
    </section>

    <!-- 双栏区 -->
    <div class="pg-grid">
      <section class="pg-card pg-card-sessions">
        <div class="pg-card-head">
          <h2 class="pg-card-title">最近会话</h2>
        </div>
        <div class="pg-sess">
          <div v-for="s in recentSessions" :key="s.id" class="pg-sess-row">
            <span class="pg-sess-q" :title="s.title">{{ s.title || '（无标题）' }}</span>
            <span class="pg-sess-route"><span class="pg-route-badge">{{ s.turns }} 轮</span></span>
            <span class="pg-sess-time">{{ fmtTime(s.updated_at) }}</span>
          </div>
          <div v-if="!recentSessions.length" class="pg-empty">暂无会话</div>
        </div>
      </section>

      <aside class="pg-card pg-card-logs">
        <div class="pg-card-head">
          <h2 class="pg-card-title">最近日志</h2>
          <router-link to="/admin/logs" class="pg-card-more">查看全部</router-link>
        </div>
        <div class="pg-logs">
          <div v-for="(l, i) in recentLogs" :key="i" class="pg-log-line">
            <span class="pg-log-time">{{ fmtClock(l.time) }}</span>
            <span :class="['pg-log-level', `is-${(l.level || 'info').toLowerCase()}`]">{{ l.level }}</span>
            <span class="pg-log-msg" :title="`${l.module} ${l.message}`">{{ l.message }}</span>
          </div>
          <div v-if="!recentLogs.length" class="pg-empty">暂无日志</div>
        </div>
      </aside>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import api from '../../api/client'
import PageHeader from '../../components/PageHeader.vue'
import AppIcon from '../../components/AppIcon.vue'

const docs = ref<any[]>([])
// v1.49.0 会话数据源收敛：总览页不再拉全量会话（limit=500 有截断失真），
// 趋势/总数走服务端聚合 /stats/session-trend；sessions 仅存最近 5 条用于
// 「最近会话」卡片
const sessions = ref<any[]>([])
const trend = ref<any>({ total: 0, days: [] })
const users = ref<any[]>([])
const logs = ref<any[]>([])
interface UsageSummary {
  window: { start_day: string; end_day: string }
  totals: { turns: number; with_tokens: number; total_tokens: number; avg_duration_ms: number }
  by_route: Array<{ route: string; turns: number }>
  by_day: Array<{ day: string; turns: number; with_tokens: number; total_tokens: number }>
}
const usage = ref<UsageSummary | null>(null)
const usagePeriod = ref(30)
const usageLoading = ref(true)
let usageVersion = 0
async function loadUsage() {
  const version = ++usageVersion
  usageLoading.value = true
  try {
    const { data } = await api.get<UsageSummary>('/usage/summary', {
      params: { all: true, days: usagePeriod.value },
    })
    if (version === usageVersion) usage.value = data
  } catch {
    if (version === usageVersion) usage.value = null
  } finally {
    if (version === usageVersion) usageLoading.value = false
  }
}

// v1.46.0 仪表盘增强：核心功能入口（复用现有管理端路由）+ 系统状态概览
const health = ref<any>(null)
const healthOk = computed(() => !!health.value)
const quickLinks = [
  { to: '/admin/docs', icon: 'file-text', name: '文档管理', desc: '上传入库与切块维护' },
  { to: '/admin/tasks', icon: 'inbox', name: '任务队列', desc: '解析任务进度监控' },
  { to: '/admin/users', icon: 'users', name: '用户管理', desc: '账号与角色维护' },
  { to: '/admin/spaces', icon: 'shield-check', name: '空间权限', desc: '知识空间与成员' },
  { to: '/admin/logs', icon: 'scroll-text', name: '系统日志', desc: '运行日志检索' },
  { to: '/models', icon: 'cpu', name: '模型管理', desc: '系统默认模型配置' },
  { to: '/automations', icon: 'zap', name: '自动化', desc: '定时任务与规则' },
  { to: '/integrations', icon: 'plug', name: '集成中心', desc: 'MCP 与搜索源' },
]

const usageDays = computed(() => usage.value?.by_day ?? [])
const maxDayTokens = computed(() => Math.max(1, ...usageDays.value.map((d) => d.total_tokens)))
const routeNames: Record<string, string> = {
  kb: '知识库作答', catalog: '文档清单', web: '联网', tools: '工具',
  casual: '对话', direct: '直答', fallback: '通用回答', refuse: '未作答', clarify: '澄清',
}
const routeLabel = (route: string) => routeNames[route] || '其他'

function fmtTokens(n: number) {
  return n.toLocaleString('zh-CN')
}

function barWidth(n: number) {
  return `${Math.round(((n || 0) / maxDayTokens.value) * 100)}%`
}

const statDocs = computed(() => docs.value.length)
const statChunks = computed(() => docs.value.reduce((a, d) => a + (d.chunks || 0), 0))
const statSessions = computed(() => trend.value.total || 0)
const statUsers = computed(() => users.value.length)

// ===== v1.48.0 数据可视化 =====
const STATUS_LABELS: Record<string, string> = {
  indexed: '已入库', pending: '待处理', indexing: '处理中', failed: '失败',
}
function statusLabel(s: string) { return STATUS_LABELS[s] || s }

// 文档状态计数（环图数据源）
const docStatusSegs = computed<Record<string, number>>(() => {
  const c: Record<string, number> = { indexed: 0, pending: 0, indexing: 0, failed: 0 }
  docs.value.forEach((d) => { c[d.status] = (c[d.status] || 0) + 1 })
  return c
})
const unsortedCount = computed(() => docs.value.filter((d) => !d.folder_id).length)

// conic-gradient 环图（按状态占比顺时针铺开；无文档时灰环占位）
const donutStyle = computed(() => {
  const colors: Record<string, string> = {
    indexed: 'var(--zhiku-brand-mid, #4a6df0)',
    pending: 'var(--zhiku-state-warning, #f59e0b)',
    indexing: '#8b5cf6',
    failed: 'var(--zhiku-state-error, #ef4444)',
  }
  const total = docs.value.length
  const entries = Object.entries(docStatusSegs.value).filter(([, n]) => n > 0)
  if (!total || !entries.length) return 'conic-gradient(var(--zhiku-surface-2) 0 100%)'
  let acc = 0
  const stops = entries.map(([k, n]) => {
    const from = (acc / total) * 360
    acc += n
    const to = (acc / total) * 360
    return `${colors[k]} ${from.toFixed(1)}deg ${to.toFixed(1)}deg`
  })
  return `conic-gradient(${stops.join(', ')})`
})

// 会话趋势（近 14 天，按 updated_at 落日）—— v1.49.0 改为服务端聚合
// （/stats/session-trend，SQL GROUP BY + 零填充），前端只做展示
const sessionTrend = computed<{ day: string; label: string; n: number }[]>(
  () => trend.value.days || [])
const maxTrend = computed(() => Math.max(1, ...sessionTrend.value.map((d) => d.n)))
const trendTotal = computed(() =>
  sessionTrend.value.reduce((a: number, d: { n: number }) => a + d.n, 0))
function trendBar(n: number) { return `${Math.max(2, Math.round((n / maxTrend.value) * 100))}%` }
// 近 7 天活跃 = 趋势序列最后 7 个桶求和（v1.49.0 前为全量会话前端过滤）
const statWeek = computed(() =>
  sessionTrend.value.slice(-7).reduce((a: number, d: { n: number }) => a + d.n, 0))

// 最近 5 条（接口按 pinned + updated_at 倒序返回，取前 5）
const recentSessions = computed(() => sessions.value.slice(0, 5))
const recentLogs = computed(() => logs.value.slice(-5).reverse())

function parseTime(v?: string) {
  if (!v) return null
  const d = new Date(v.replace(' ', 'T'))
  return isNaN(d.getTime()) ? null : d
}

// 会话行时间：今天 HH:MM / 昨天 HH:MM / MM-DD
function fmtTime(v?: string) {
  const d = parseTime(v)
  if (!d) return '—'
  const now = new Date()
  const p = (n: number) => String(n).padStart(2, '0')
  const hm = `${p(d.getHours())}:${p(d.getMinutes())}`
  const dayStart = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime()
  if (d.getTime() >= dayStart) return `今天 ${hm}`
  if (d.getTime() >= dayStart - 86400000) return `昨天 ${hm}`
  return `${p(d.getMonth() + 1)}-${p(d.getDate())}`
}

// 日志行只取 HH:MM
function fmtClock(v?: string) {
  if (!v) return '—'
  const s = v.includes(' ') ? v.split(' ')[1] : v
  return s.slice(0, 5)
}

onMounted(async () => {
  // v1.49.0：会话趋势/总数走服务端聚合端点（~200B），会话列表仅取最近 5 条
  void loadUsage()
  const [d, t, s, u, l, healthResp] = await Promise.allSettled([
    api.get('/docs'),
    api.get('/stats/session-trend', { params: { days: 14 } }),
    api.get('/sessions', { params: { limit: 5 } }),
    api.get('/admin/users'),
    api.get('/admin/logs'),
    // v1.46.0：系统状态概览（服务健康 + 离线模式标识）
    api.get('/health'),
  ])
  if (d.status === 'fulfilled') docs.value = d.value.data
  if (t.status === 'fulfilled') trend.value = t.value.data
  if (s.status === 'fulfilled') sessions.value = s.value.data
  if (u.status === 'fulfilled') users.value = u.value.data
  if (l.status === 'fulfilled') logs.value = l.value.data
  if (healthResp.status === 'fulfilled') health.value = healthResp.value.data
})
</script>

<style scoped>
/* ---- 管理总览 ---- */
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

/* ---- 页头 ---- */
.pg-crumb {
  font-family: var(--zhiku-font-mono);
  font-size: 11px;
  color: var(--zhiku-ink-3);
  margin-bottom: 10px;
}
.pg-title {
  font-size: 20px;
  font-weight: 600;
  color: var(--zhiku-ink);
  line-height: 1.3;
  margin: 0 0 6px;
}
.pg-subtitle {
  font-size: 13px;
  color: var(--zhiku-ink-2);
  line-height: 1.5;
  margin: 0;
}

/* ---- KPI 数据带 ---- */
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

/* ---- 双栏区 ---- */
.pg-grid {
  display: grid;
  grid-template-columns: 1fr 360px;
  gap: 20px;
  align-items: start;
}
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
  margin-bottom: 10px;
}
.pg-card-title {
  font-size: 16px;
  font-weight: 600;
  color: var(--zhiku-ink);
  line-height: 1.3;
  margin: 0;
}
.pg-card-more {
  font-size: 12px;
  color: var(--zhiku-brand-mid);
  text-decoration: none;
}
.pg-card-more:hover { text-decoration: underline; }

/* ---- 最近会话表 ---- */
.pg-sess { display: flex; flex-direction: column; }
.pg-sess-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto auto;
  align-items: center;
  gap: 12px;
  height: 44px;
  font-size: 13px;
}
.pg-sess-row + .pg-sess-row { border-top: 1px solid var(--zhiku-border); }
.pg-sess-q {
  color: var(--zhiku-ink);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.pg-sess-route {
  display: flex;
  align-items: center;
  min-width: 0;
}
.pg-sess-time {
  color: var(--zhiku-ink-3);
  font-size: 12px;
  text-align: right;
  font-variant-numeric: tabular-nums;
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
}

/* ---- 最近日志 ---- */
.pg-logs {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.pg-log-line {
  font-family: var(--zhiku-font-mono);
  font-size: 12px;
  display: flex;
  align-items: baseline;
  gap: 10px;
  min-width: 0;
}
.pg-log-time { color: var(--zhiku-ink-3); flex-shrink: 0; }
.pg-log-level { flex-shrink: 0; }
.pg-log-level.is-info { color: var(--zhiku-ink-2); }
.pg-log-level.is-warn { color: var(--zhiku-state-warning); }
.pg-log-level.is-error { color: var(--zhiku-state-error); }
.pg-log-msg {
  color: var(--zhiku-ink-2);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.pg-empty { padding: 16px 0; font-size: 13px; color: var(--zhiku-ink-3); }

/* ---- v1.10.0 Token 用量卡 ---- */
.pg-usage-note { font-size: 12px; color: var(--zhiku-ink-2); margin: 8px 0; }
.pg-period { border: 1px solid var(--zhiku-border); background: var(--zhiku-card); color: var(--zhiku-ink); border-radius: var(--radius-comp); padding: 6px 8px; }
.pg-period:focus-visible { outline: 2px solid var(--zhiku-ring); }
.pg-usage-kpi {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(135px, 1fr));
  gap: 12px;
  padding: 14px 0 12px;
  border-bottom: 1px solid var(--zhiku-border);
}
.pg-usage-seg { flex: 1; min-width: 0; }
.pg-usage-days {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(124px, 1fr));
  gap: 8px 18px;
  padding: 14px 0 4px;
}
.pg-usage-day {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.pg-usage-day-label {
  flex-shrink: 0;
  width: 36px;
  font-family: var(--zhiku-font-mono);
  font-size: 11px;
  color: var(--zhiku-ink-3);
}
.pg-usage-day-track {
  flex: 1;
  height: 8px;
  border-radius: 999px;
  background: var(--zhiku-surface-2);
  overflow: hidden;
}
.pg-usage-day-bar {
  display: block;
  height: 100%;
  border-radius: 999px;
  background: var(--zhiku-brand-mid);
  min-width: 0;
}
.pg-usage-day-num {
  flex-shrink: 0;
  min-width: 44px;
  text-align: right;
  font-family: var(--zhiku-font-mono);
  font-size: 11px;
  color: var(--zhiku-ink-2);
}
.pg-usage-routes {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding-top: 10px;
  border-top: 1px solid var(--zhiku-border);
}
.pg-usage-routes:empty { display: none; }

/* ---- v1.48.0 数据图表区 ---- */
.pg-charts {
  display: grid;
  grid-template-columns: 5fr 7fr;
  gap: 20px;
  align-items: start;
}
.pg-donut-wrap {
  display: flex;
  align-items: center;
  gap: 28px;
  padding: 6px 0;
}
.pg-donut {
  flex-shrink: 0;
  width: 132px;
  height: 132px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
}
.pg-donut-hole {
  width: 88px;
  height: 88px;
  border-radius: 50%;
  background: var(--zhiku-card);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2px;
}
.pg-donut-hole b {
  font-size: 22px;
  font-weight: 600;
  color: var(--zhiku-ink);
  line-height: 1.1;
  font-variant-numeric: tabular-nums;
}
.pg-donut-hole i {
  font-style: normal;
  font-size: 11px;
  color: var(--zhiku-ink-3);
}
.pg-donut-warn {
  font-size: 12px;
  color: var(--zhiku-state-warning);
  font-weight: 500;
}
.pg-donut-legend {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-width: 0;
  flex: 1;
}
.pg-legend-row {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
}
.pg-legend-row.is-zero { opacity: .45; }
.pg-legend-dot {
  flex-shrink: 0;
  width: 10px;
  height: 10px;
  border-radius: 3px;
  background: var(--zhiku-surface-2);
}
.pg-legend-dot.is-indexed { background: var(--zhiku-brand-mid, #4a6df0); }
.pg-legend-dot.is-pending { background: var(--zhiku-state-warning, #f59e0b); }
.pg-legend-dot.is-indexing { background: #8b5cf6; }
.pg-legend-dot.is-failed { background: var(--zhiku-state-error, #ef4444); }
.pg-legend-dot.is-unsorted-dot {
  background: var(--zhiku-surface-2);
  border: 1px dashed var(--zhiku-ink-3);
}
.pg-legend-label { color: var(--zhiku-ink-2); flex: 1; min-width: 0; }
.pg-legend-num {
  font-family: var(--zhiku-font-mono);
  font-size: 12px;
  color: var(--zhiku-ink);
  font-variant-numeric: tabular-nums;
}
.pg-trend-sum { font-size: 12px; color: var(--zhiku-ink-3); }
.pg-trend {
  display: flex;
  align-items: flex-end;
  gap: 6px;
  height: 168px;
  padding: 10px 4px 0;
}
.pg-trend-col {
  flex: 1;
  min-width: 0;
  height: 100%;
  display: flex;
  flex-direction: column;
  justify-content: flex-end;
  gap: 6px;
}
.pg-trend-bar {
  display: block;
  width: 100%;
  min-height: 2px;
  border-radius: 4px 4px 0 0;
  background: var(--zhiku-brand-mid);
  opacity: .85;
  transition: opacity .15s;
}
.pg-trend-col:hover .pg-trend-bar { opacity: 1; }
.pg-trend-label {
  flex-shrink: 0;
  font-family: var(--zhiku-font-mono);
  font-size: 10px;
  color: var(--zhiku-ink-3);
  text-align: center;
  white-space: nowrap;
  overflow: hidden;
}

/* ---- v1.46.0 核心功能入口宫格 ---- */
.pg-quick {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
}
.pg-quick-item {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 12px;
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  background: var(--zhiku-card);
  text-decoration: none;
  transition: border-color 0.15s, background 0.15s;
}
.pg-quick-item:hover {
  border-color: var(--zhiku-brand-mid);
  background: var(--zhiku-brand-wash);
}
.pg-quick-ic {
  flex-shrink: 0;
  width: 28px;
  height: 28px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 8px;
  background: var(--zhiku-surface-2);
  color: var(--zhiku-brand-mid);
}
.pg-quick-txt {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.pg-quick-name {
  font-size: 13px;
  font-weight: 500;
  color: var(--zhiku-ink);
}
.pg-quick-desc {
  font-size: 11px;
  color: var(--zhiku-ink-3);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
@media (max-width: 860px) {
  .pg-quick { grid-template-columns: repeat(2, 1fr); }
  .pg-charts { grid-template-columns: 1fr; }
}

/* ---- v1.46.0 系统状态概览 ---- */
.pg-status {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px 48px;
  padding: 14px 20px;
}
.pg-status-item {
  display: flex;
  align-items: center;
  gap: 8px;
}
.pg-status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--zhiku-state-success); /* v1.46.0 状态成功色令牌 */
}
.pg-status-dot.is-bad { background: var(--zhiku-state-error); }
.pg-status-label { font-size: 12px; color: var(--zhiku-ink-3); }
.pg-status-value {
  font-size: 13px;
  font-weight: 500;
  color: var(--zhiku-ink);
}
</style>
