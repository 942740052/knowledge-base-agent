<template>
  <!-- 审计日志 v1.53：与设计稿 page-admin-logs 同源（过滤行 + mono 审计表卡） -->
  <div class="pg">
    <PageHeader icon="shield-check" title="审计日志" sub="管理操作审计流水">
      <template #actions>
        <div class="au-filters">
          <input v-model.trim="username" type="text" class="au-input" placeholder="用户名" @keyup.enter="load">
          <input v-model.trim="action" type="text" class="au-input" placeholder="操作类型" @keyup.enter="load">
          <select v-model.number="limit" class="au-select" @change="load">
            <option :value="100">100 条</option>
            <option :value="200">200 条</option>
            <option :value="500">500 条</option>
          </select>
          <button type="button" class="au-search" @click="load">
            <AppIcon name="search" :size="13" /> 查询
          </button>
        </div>
      </template>
    </PageHeader>

    <div class="pg-stats">
      <span>共 {{ rows.length }} 条记录</span>
    </div>

    <!-- 表格卡 -->
    <div class="pg-card">
      <div class="au-tr au-thead">
        <span>时间</span>
        <span>用户名</span>
        <span>IP</span>
        <span>操作</span>
        <span>资源</span>
        <span>变更前</span>
        <span>变更后</span>
      </div>
      <template v-for="(r, i) in rows" :key="i">
        <div class="au-tr au-row">
          <span class="au-mono au-dim">{{ r.ts_utc }}</span>
          <span class="au-mono">{{ r.username }}</span>
          <span class="au-mono au-dim">{{ r.ip || '—' }}</span>
          <span class="au-mono">{{ r.action }}</span>
          <span class="au-mono au-dim au-res" :title="r.resource">{{ r.resource || '—' }}</span>
          <span class="au-json" :title="r.before_json" @click="toggle(i, 'before')">
            {{ truncated(r.before_json) }}<span v-if="isTruncated(r.before_json)" class="au-more">展开</span>
          </span>
          <span class="au-json" :title="r.after_json" @click="toggle(i, 'after')">
            {{ truncated(r.after_json) }}<span v-if="isTruncated(r.after_json)" class="au-more">展开</span>
          </span>
        </div>
        <div v-if="expanded[i]?.before" class="au-detail">
          <span class="au-detail-k">before_json</span>
          <pre class="au-pre">{{ pretty(r.before_json) }}</pre>
        </div>
        <div v-if="expanded[i]?.after" class="au-detail">
          <span class="au-detail-k">after_json</span>
          <pre class="au-pre">{{ pretty(r.after_json) }}</pre>
        </div>
      </template>
      <div v-if="!rows.length" class="pg-empty">暂无审计记录</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import api from '../../api/client'
import AppIcon from '../../components/AppIcon.vue'
import PageHeader from '../../components/PageHeader.vue'

const rows = ref<any[]>([])
const username = ref('')
const action = ref('')
const limit = ref(100)

// 展开状态：per-row per-field
const expanded = ref<Record<number, Record<string, boolean>>>({})

const CUT = 42

function isTruncated(v?: string) {
  return !!v && v.length > CUT
}
function truncated(v?: string) {
  if (!v) return '—'
  return v.length > CUT ? v.slice(0, CUT) + '…' : v
}
function pretty(v?: string) {
  if (!v) return '—'
  try { return JSON.stringify(JSON.parse(v), null, 2) } catch { return v }
}
function toggle(i: number, field: 'before' | 'after') {
  if (!expanded.value[i]) expanded.value[i] = {}
  expanded.value[i][field] = !expanded.value[i][field]
}

async function load() {
  const { data } = await api.get('/admin/audit', {
    params: {
      username: username.value || undefined,
      action: action.value || undefined,
      limit: limit.value,
    },
  })
  rows.value = data
  expanded.value = {}
}

onMounted(load)
</script>

<style scoped>
/* ---- 页面：审计日志 ---- */
.pg { max-width: 1120px; margin: 0 auto; width: 100%; padding: 0 28px 28px; }

/* 过滤行 */
.au-filters {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}
.au-input, .au-select {
  height: 34px;
  padding: 0 10px;
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-md);
  background: var(--zhiku-card);
  font-family: inherit;
  font-size: 13px;
  color: var(--zhiku-ink);
  outline: none;
}
.au-input:focus, .au-select:focus { border-color: var(--zhiku-brand-mid); }
.au-search {
  height: 34px;
  display: inline-flex; align-items: center; gap: 5px;
  border: 1px solid var(--zhiku-border); background: var(--zhiku-card);
  border-radius: var(--zhiku-radius-md); padding: 0 12px;
  font-family: inherit; font-size: 13px; color: var(--zhiku-ink);
  cursor: pointer; transition: border-color .15s ease, color .15s ease;
}
.au-search:hover { border-color: var(--zhiku-brand-mid); color: var(--zhiku-brand-mid); }

/* 统计行 */
.pg-stats {
  display: flex;
  align-items: center;
  gap: 24px;
  margin-bottom: 14px;
  font-family: var(--zhiku-font-mono);
  font-size: 12px;
  color: var(--zhiku-ink-3);
  font-variant-numeric: tabular-nums;
}

/* 表格卡 */
.pg-card {
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  overflow: hidden;
  font-variant-numeric: tabular-nums;
}
.au-tr {
  display: grid;
  grid-template-columns: 150px 110px 120px 140px 160px 1fr 1fr;
  align-items: center;
  padding: 0 16px;
}
.au-thead {
  background: var(--zhiku-surface-2);
  padding-top: 10px;
  padding-bottom: 10px;
  font-family: var(--zhiku-font-mono);
  font-size: 12px;
  color: var(--zhiku-ink-2);
}
.au-row {
  min-height: 40px;
  border-top: 1px solid var(--zhiku-border);
  font-size: 12px;
  color: var(--zhiku-ink);
}
.au-row:hover { background: var(--zhiku-surface-2); }
.au-mono { font-family: var(--zhiku-font-mono); word-break: break-all; }
.au-dim { color: var(--zhiku-ink-2); }
.au-res { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

/* before/after 截断 + 展开 */
.au-json {
  font-family: var(--zhiku-font-mono);
  color: var(--zhiku-ink-2);
  word-break: break-all;
  cursor: pointer;
  padding: 8px 0;
}
.au-more {
  margin-left: 6px;
  color: var(--zhiku-brand-mid);
  font-size: 11px;
  white-space: nowrap;
}

/* 展开详情块 */
.au-detail {
  border-top: 1px dashed var(--zhiku-border);
  background: var(--zhiku-surface-2);
  padding: 10px 16px;
}
.au-detail-k {
  display: block;
  font-family: var(--zhiku-font-mono);
  font-size: 11px;
  color: var(--zhiku-ink-3);
  margin-bottom: 6px;
}
.au-pre {
  margin: 0;
  font-family: var(--zhiku-font-mono);
  font-size: 12px;
  line-height: 1.6;
  color: var(--zhiku-ink-2);
  white-space: pre-wrap;
  word-break: break-all;
}

.pg-empty {
  padding: 36px 16px;
  text-align: center;
  font-size: 13px;
  color: var(--zhiku-ink-3);
  border-top: 1px solid var(--zhiku-border);
}
</style>
