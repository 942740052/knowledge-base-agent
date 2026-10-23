<template>
  <!-- 运行日志 v1.5：与设计稿 page-admin-logs 同源（级别段控 + mono 日志表卡） -->
  <div class="logs-page">
    <PageHeader icon="scroll-text" title="运行日志" sub="系统运行事件流水">
      <template #actions>
        <div class="logs-filters">
          <div class="seg" role="group" aria-label="日志级别筛选">
            <button
              v-for="lv in levels" :key="lv" type="button"
              :class="['seg-btn', { 'is-active': level === lv }]"
              @click="level = lv"
            >{{ lv }}</button>
          </div>
        </div>
      </template>
    </PageHeader>

    <section class="logs-card">
      <div class="log-grid log-head">
        <span>时间</span>
        <span>级别</span>
        <span>事件</span>
      </div>
      <div v-for="(l, i) in filtered" :key="i" class="log-grid log-row">
        <span class="log-time">{{ l.time }}</span>
        <span :class="['log-level', `is-${(l.level || 'info').toLowerCase()}`]">{{ l.level }}</span>
        <span class="log-event">
          <span v-if="l.module" class="log-mod">{{ l.module }}</span>{{ l.message }}
        </span>
      </div>
      <div v-if="!filtered.length" class="logs-empty">暂无匹配日志</div>
      <div class="logs-foot">当前展示最近 {{ filtered.length }} 条（服务端保留最近 300 条）</div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import api from '../../api/client'
import PageHeader from '../../components/PageHeader.vue'

const logs = ref<any[]>([])
const level = ref('全部')
const levels = ['全部', 'INFO', 'WARN', 'ERROR']

// 级别段控为前端过滤；后端已按时间序返回最近 300 条
const filtered = computed(() => {
  if (level.value === '全部') return logs.value
  return logs.value.filter((l) => (l.level || '').toUpperCase() === level.value)
})

onMounted(async () => {
  const { data } = await api.get('/admin/logs')
  logs.value = data
})
</script>

<style scoped>
/* ---- 运行日志页 ---- */
.logs-page { max-width: 1120px; margin: 0 auto; width: 100%; padding: 0 28px 28px; }

/* 页头 */
.logs-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 16px;
}
.logs-crumb {
  font-family: var(--zhiku-font-mono);
  font-size: 11px;
  color: var(--zhiku-ink-3);
  margin-bottom: 8px;
}
.logs-title {
  font-size: 20px;
  font-weight: 600;
  color: var(--zhiku-ink);
  margin: 0 0 4px;
}
.logs-sub {
  font-size: 13px;
  color: var(--zhiku-ink-2);
  margin: 0;
}
.logs-filters {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
}

/* 级别段控 */
.seg {
  display: flex;
  align-items: center;
  height: 36px;
  padding: 3px;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-md);
}
.seg-btn {
  height: 28px;
  padding: 0 12px;
  border: 0;
  background: transparent;
  border-radius: var(--zhiku-radius-sm);
  font-family: inherit;
  font-size: 13px;
  color: var(--zhiku-ink-2);
  cursor: pointer;
}
.seg-btn:hover { color: var(--zhiku-ink); }
.seg-btn.is-active {
  background: var(--zhiku-surface-2);
  color: var(--zhiku-ink);
  font-weight: 600;
}

/* 日志卡 */
.logs-card {
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  overflow: hidden;
  box-shadow: var(--zhiku-shadow-1);
}
.log-grid {
  display: grid;
  grid-template-columns: 150px 80px 1fr;
  align-items: center;
  padding-left: 16px;
  padding-right: 16px;
}
.log-head {
  background: var(--zhiku-surface-2);
  padding-top: 10px;
  padding-bottom: 10px;
  font-family: var(--zhiku-font-mono);
  font-size: 12px;
  color: var(--zhiku-ink-2);
}
.log-row {
  min-height: 36px;
  border-top: 1px solid var(--zhiku-border);
  font-family: var(--zhiku-font-mono);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}
.log-row:hover { background: var(--zhiku-surface-2); }
.log-time { color: var(--zhiku-ink-3); }
.log-level.is-info { color: var(--zhiku-ink-2); }
.log-level.is-warn { color: var(--zhiku-state-warning); }
.log-level.is-error { color: var(--zhiku-state-error); }
.log-level.is-raw { color: var(--zhiku-ink-3); }
.log-event { color: var(--zhiku-ink-2); word-break: break-all; padding: 8px 0; }
.log-mod {
  margin-right: 8px;
  color: var(--zhiku-ink);
}
.logs-empty {
  padding: 36px 16px;
  text-align: center;
  font-size: 13px;
  color: var(--zhiku-ink-3);
  border-top: 1px solid var(--zhiku-border);
}
.logs-foot {
  border-top: 1px solid var(--zhiku-border);
  padding: 12px 16px;
  font-family: var(--zhiku-font-mono);
  font-size: 11px;
  font-variant-numeric: tabular-nums;
  color: var(--zhiku-ink-3);
}
</style>
