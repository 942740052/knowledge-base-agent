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
  const [d, s, u, l] = await Promise.all([
    api.get('/docs'),
    api.get('/sessions', { params: { limit: 500 } }),
    api.get('/admin/users'),
    api.get('/admin/logs'),
  ])
  docs.value = d.data
  sessions.value = s.data
  users.value = u.data
  logs.value = l.data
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
</style>
