<template>
  <!-- 任务中心 v1.7 Stage2（对齐 WeKnora 索引任务）：入库 / 重索引 / 删除任务的
       状态与阶段时间线（load → split → embed / delete），失败原因直读 -->
  <div class="tasks-page">
    <PageHeader icon="clock" title="任务中心" sub="文档入库、重新入库与删除任务的执行记录">
      <template #actions>
        <button type="button" class="tk-refresh" @click="load">
          <AppIcon name="refresh-cw" :size="13" />
          刷新
        </button>
      </template>
    </PageHeader>

    <div class="tk-list">
      <div v-for="t in tasks" :key="t.id" class="tk-card">
        <div class="tk-head">
          <span class="tk-status" :class="'is-' + t.status">
            <AppIcon
              :name="t.status === 'done' ? 'check' : t.status === 'failed' ? 'alert-circle' : 'loader'"
              :size="12" :class="{ 'tk-spin': t.status === 'running' }"
            />
          </span>
          <span class="tk-action">{{ actionLabel(t.action) }}</span>
          <span class="tk-source" :title="t.source">{{ fileName(t.source) }}</span>
          <span class="tk-time">{{ shortTime(t.created_at) }}</span>
        </div>
        <div class="tk-stages">
          <template v-for="(s, i) in t.stages" :key="s.stage">
            <span v-if="i" class="tks-line"></span>
            <span class="tks-chip">
              {{ stageLabel(s.stage) }}
              <em v-if="s.chunks != null">{{ s.chunks }} 块</em>
            </span>
          </template>
          <span v-if="!t.stages?.length" class="tks-none">无阶段记录</span>
        </div>
        <div v-if="t.error" class="tk-error" :title="t.error">{{ t.error }}</div>
      </div>
      <div v-if="!tasks.length" class="tk-empty">暂无任务记录——上传或重新入库文档后在此查看</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import api from '../../api/client'
import AppIcon from '../../components/AppIcon.vue'
import PageHeader from '../../components/PageHeader.vue'

const tasks = ref<any[]>([])

const ACTION_LABELS: Record<string, string> = {
  upload: '上传入库',
  reindex: '重新入库',
  delete: '删除文档',
}
const STAGE_LABELS: Record<string, string> = {
  load: '读取文档',
  split: '切分',
  embed: '向量化',
  delete: '清理向量',
}
const actionLabel = (a: string) => ACTION_LABELS[a] || a
const stageLabel = (s: string) => STAGE_LABELS[s] || s
const fileName = (s: string) => s.replace(/^.*[\\/]/, '')
const shortTime = (t: string) => (t || '').replace('T', ' ').slice(0, 16)

async function load() {
  const { data } = await api.get('/tasks')
  tasks.value = data
}

onMounted(load)
</script>

<style scoped>
.tasks-page {
  /* v1.48.0：与其他管理页统一 1120px 内容宽度 */
  max-width: 1120px;
  margin: 0 auto;
  width: 100%;
  padding: 0 28px 28px;
}
.tk-refresh {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  border: 1px solid var(--zhiku-border);
  background: var(--zhiku-card);
  border-radius: var(--zhiku-radius-md);
  padding: 8px 14px;
  font-family: inherit;
  font-size: 12.5px;
  color: var(--zhiku-ink-2);
  cursor: pointer;
}
.tk-refresh:hover { border-color: var(--zhiku-brand-mid); color: var(--zhiku-brand-mid); }

.tk-list { display: flex; flex-direction: column; gap: 10px; }
.tk-card {
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  box-shadow: var(--zhiku-shadow-1);
  padding: 13px 16px;
}
.tk-head {
  display: flex;
  align-items: center;
  gap: 9px;
}
.tk-status {
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 22px;
  height: 22px;
  border-radius: 999px;
  background: var(--zhiku-surface-2);
  color: var(--zhiku-ink-3);
}
.tk-status.is-done { background: var(--zhiku-brand-wash); color: var(--zhiku-brand-mid); }
.tk-status.is-failed { background: var(--zhiku-state-error-bg, #fdecea); color: var(--zhiku-state-error); }
.tk-spin { animation: tkSpin 1s linear infinite; }
@keyframes tkSpin { to { transform: rotate(360deg); } }
.tk-action {
  flex-shrink: 0;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--zhiku-ink);
}
.tk-source {
  flex: 1;
  min-width: 0;
  font-size: 12.5px;
  color: var(--zhiku-ink-2);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.tk-time {
  flex-shrink: 0;
  font-family: var(--zhiku-font-mono);
  font-size: 10.5px;
  color: var(--zhiku-ink-3);
}
.tk-stages {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 10px;
}
.tks-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 9px;
  background: var(--zhiku-surface-2);
  border-radius: 999px;
  font-size: 11px;
  color: var(--zhiku-ink-2);
}
.tks-chip em {
  font-style: normal;
  font-family: var(--zhiku-font-mono);
  font-size: 10px;
  color: var(--zhiku-brand-mid);
}
.tks-line { width: 14px; height: 1px; background: var(--zhiku-border); }
.tks-none { font-size: 11px; color: var(--zhiku-ink-3); }
.tk-error {
  margin-top: 9px;
  padding: 8px 10px;
  background: var(--zhiku-state-error-bg, #fdecea);
  border-radius: 7px;
  font-size: 11.5px;
  line-height: 1.6;
  color: var(--zhiku-state-error);
  word-break: break-all;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.tk-empty {
  padding: 48px 16px;
  text-align: center;
  font-size: 13px;
  color: var(--zhiku-ink-3);
  background: var(--zhiku-card);
  border: 1px dashed var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
}
</style>
