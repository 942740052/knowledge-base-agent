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

    <!-- Token 用量卡（v1.10.0，对齐 WeKnora message_usage / chat-history-stats） -->
    <section class="pg-card" aria-label="Token 用量">
      <div class="pg-card-head">
        <h2 class="pg-card-title">Token 用量（近 30 天）</h2>
        <span class="pg-usage-note">token 由上游模型上报，未上报的轮次不计入合计</span>
      </div>
      <div class="pg-usage-kpi">
        <div class="pg-usage-seg">
          <div class="pg-kpi-num">{{ usage.totals.turns }}</div>
          <div class="pg-kpi-meta"><span class="pg-kpi-label">问答轮次</span></div>
        </div>
        <div class="pg-usage-seg">
          <div class="pg-kpi-num">{{ fmtTokens(usage.totals.total_tokens) }}</div>
          <div class="pg-kpi-meta"><span class="pg-kpi-label">总 token</span></div>
        </div>
        <div class="pg-usage-seg">
          <div class="pg-kpi-num">{{ usage.totals.with_tokens }}</div>
          <div class="pg-kpi-meta"><span class="pg-kpi-label">含 token 统计轮次</span></div>
        </div>
        <div class="pg-usage-seg">
          <div class="pg-kpi-num">{{ usage.totals.avg_duration_ms }}ms</div>
          <div class="pg-kpi-meta"><span class="pg-kpi-label">平均耗时</span></div>
        </div>
      </div>
      <div class="pg-usage-days">
        <div v-for="d in usageDays" :key="d.day" class="pg-usage-day">
          <span class="pg-usage-day-label">{{ d.day.slice(5) }}</span>
          <span class="pg-usage-day-track">
            <span class="pg-usage-day-bar" :style="{ width: barWidth(d.total_tokens) }"></span>
          </span>
          <span class="pg-usage-day-num">{{ d.total_tokens || '—' }}</span>
        </div>
      </div>
      <div v-if="usage.by_route.length" class="pg-usage-routes">
        <span v-for="r in usage.by_route" :key="r.route" class="pg-route-badge">{{ r.route }} · {{ r.turns }} 轮</span>
      </div>
    </section>

    <!-- 双栏区 -->
    <div class="pg-grid">
      <section class="pg-card pg-card-sessions">
        <div class="pg-card-head">
          <h2 class="pg-card-title">最近会话</h2>
          <router-link to="/sessions" class="pg-card-more">查看全部</router-link>
        </div>
        <div class="pg-sess">
          <div v-for="s in recentSessions" :key="s.id" class="pg-sess-row">
            <span class="pg-sess-user" :title="s.user_id">{{ s.user_id }}</span>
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

const docs = ref<any[]>([])
const sessions = ref<any[]>([])
const users = ref<any[]>([])
const logs = ref<any[]>([])
// v1.10.0 Token 用量（admin 全量口径，all=true）
const usage = ref<any>({
  totals: { turns: 0, with_tokens: 0, total_tokens: 0, avg_duration_ms: 0 },
  by_route: [], by_day: [],
})

const usageDays = computed(() => usage.value.by_day.slice(-14))
const maxDayTokens = computed(() => Math.max(1, ...usageDays.value.map((d: any) => d.total_tokens || 0)))

function fmtTokens(n: number) {
  return n >= 10000 ? `${(n / 1000).toFixed(1)}k` : String(n || 0)
}

function barWidth(n: number) {
  return `${Math.round(((n || 0) / maxDayTokens.value) * 100)}%`
}

const statDocs = computed(() => docs.value.length)
const statChunks = computed(() => docs.value.reduce((a, d) => a + (d.chunks || 0), 0))
const statSessions = computed(() => sessions.value.length)
const statUsers = computed(() => users.value.length)
const statWeek = computed(() => {
  const weekAgo = Date.now() - 7 * 86400000
  return sessions.value.filter((s) => (parseTime(s.updated_at)?.getTime() ?? 0) >= weekAgo).length
})

// 最近 5 条（接口按时间升序返回，取尾部倒序）
const recentSessions = computed(() => sessions.value.slice(-5).reverse())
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
  const [d, s, u, l, usageResp] = await Promise.all([
    api.get('/docs'),
    api.get('/sessions', { params: { limit: 500 } }),
    api.get('/admin/users'),
    api.get('/admin/logs'),
    // v1.10.0：admin 全量用量（本接口本人/全量双口径，非 admin 传 all 403）
    api.get('/usage/summary', { params: { all: true, days: 30 } }).catch(() => null),
  ])
  docs.value = d.data
  sessions.value = s.data
  users.value = u.data
  logs.value = l.data
  if (usageResp) usage.value = usageResp.data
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
  grid-template-columns: 70px 1fr 64px 90px;
  align-items: center;
  gap: 12px;
  height: 44px;
  font-size: 13px;
}
.pg-sess-row + .pg-sess-row { border-top: 1px solid var(--zhiku-border); }
.pg-sess-user {
  color: var(--zhiku-ink-2);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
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
.pg-usage-note { font-size: 12px; color: var(--zhiku-ink-2); }
.pg-usage-kpi {
  display: flex;
  padding: 14px 0 12px;
  border-bottom: 1px solid var(--zhiku-border);
}
.pg-usage-seg { flex: 1; min-width: 0; }
.pg-usage-seg + .pg-usage-seg { border-left: 1px solid var(--zhiku-border); padding-left: 24px; }
.pg-usage-days {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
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
</style>
