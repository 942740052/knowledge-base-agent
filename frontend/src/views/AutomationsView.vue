<template>
  <!-- 自动化任务 v1.12：对齐 WeKnora automations——定时执行智能体，运行产物即普通会话 -->
  <div class="auto-page">
    <PageHeader icon="zap" title="自动化任务" sub="定时执行智能体，运行结果沉淀为会话并推送通知">
      <template #actions>
        <button type="button" class="au-add" @click="openForm()">
          <AppIcon name="plus" :size="14" />
          <span>新建自动化</span>
        </button>
      </template>
    </PageHeader>

    <!-- 列表卡 -->
    <div class="au-table-card">
      <div class="au-thead">
        <div>名称</div>
        <div>计划</div>
        <div>最近运行</div>
        <div>状态</div>
        <div class="au-col-action">操作</div>
      </div>
      <div v-for="a in rows" :key="a.id" class="au-row">
        <div class="au-name">
          <AppIcon name="zap" :size="14" class="au-name-ic" />
          <span :title="a.question">{{ a.name }}</span>
        </div>
        <div class="au-schedule">{{ scheduleText(a) }}</div>
        <div class="au-lastrun">
          <template v-if="a.last_run_at">
            {{ fmtTime(a.last_run_at) }}
            <span class="au-badge" :class="'is-' + (a.last_status || 'failed')">{{ statusText(a.last_status) }}</span>
          </template>
          <span v-else class="au-muted">未运行</span>
        </div>
        <div>
          <button
            type="button" role="switch" :aria-checked="!!a.enabled"
            :class="['au-switch', { on: a.enabled }]" @click="toggle(a)"
          ><i></i></button>
        </div>
        <div class="au-actions">
          <a href="javascript:void(0)" class="au-act is-primary" @click="runNow(a)">
            {{ runningId === a.id ? '执行中…' : '立即执行' }}
          </a>
          <a href="javascript:void(0)" class="au-act" @click="openRuns(a)">运行历史</a>
          <a href="javascript:void(0)" class="au-act" @click="openForm(a)">编辑</a>
          <a href="javascript:void(0)" class="au-act is-danger" @click="del(a)">删除</a>
        </div>
      </div>
      <div v-if="!rows.length" class="au-empty">
        还没有自动化任务——让智能体每天早上自动为你巡检知识库
      </div>
    </div>

    <!-- 新建/编辑对话框 -->
    <div v-if="formOpen" class="au-mask" @click.self="formOpen = false">
      <div class="au-card">
        <div class="au-card-title">{{ editing ? '编辑自动化' : '新建自动化' }}</div>
        <label class="au-field">
          <span>名称</span>
          <input v-model.trim="form.name" class="au-input" placeholder="如 每日知识库巡检" />
        </label>
        <label class="au-field">
          <span>执行问题（每次运行投递给智能体的问题）</span>
          <textarea v-model="form.question" class="au-input au-textarea" rows="3"
                    placeholder="如：请总结知识库中最近的文档要点，并指出可能过时的内容"></textarea>
        </label>
        <label class="au-field">
          <span>使用智能体（留空 = 默认链路）</span>
          <select v-model="form.agent_id" class="au-input">
            <option :value="null">默认（先库后网）</option>
            <option v-for="a in agents" :key="a.id" :value="a.id">{{ a.name }}</option>
          </select>
        </label>
        <div class="au-field">
          <span>计划</span>
          <div class="au-seg">
            <button type="button" class="au-seg-btn" :class="{ on: form.schedule_type === 'daily' }"
                    @click="form.schedule_type = 'daily'">每天</button>
            <button type="button" class="au-seg-btn" :class="{ on: form.schedule_type === 'interval' }"
                    @click="form.schedule_type = 'interval'">每 N 分钟</button>
          </div>
          <input
            v-if="form.schedule_type === 'daily'" v-model="form.daily_time"
            class="au-input au-time" type="time"
          >
          <input
            v-else v-model.number="form.interval_minutes" type="number" min="5" max="1440"
            class="au-input au-time" placeholder="5 - 1440"
          >
        </div>
        <div class="au-bar">
          <button type="button" class="au-btn is-primary" :disabled="saving" @click="save">
            {{ saving ? '保存中…' : '保存' }}
          </button>
          <button type="button" class="au-btn" @click="formOpen = false">取消</button>
        </div>
      </div>
    </div>

    <!-- 运行历史抽屉 -->
    <el-drawer v-model="runsOpen" :title="`运行历史 · ${runsOf?.name || ''}`" size="520px" :append-to-body="true">
      <div class="au-runs">
        <div v-for="r in runRows" :key="r.id" class="au-run">
          <div class="au-run-head">
            <span class="au-badge" :class="'is-' + r.status">{{ statusText(r.status) }}</span>
            <span v-if="r.route" class="au-badge is-route">{{ r.route }}</span>
            <span class="au-run-time">{{ fmtTime(r.started_at) }}</span>
            <span v-if="r.duration_ms != null" class="au-run-dur">{{ (r.duration_ms / 1000).toFixed(1) }}s</span>
          </div>
          <div v-if="r.answer_preview" class="au-run-answer">{{ r.answer_preview }}</div>
          <div v-if="r.error" class="au-run-err">{{ r.error }}</div>
          <a
            v-if="r.session_id" href="javascript:void(0)" class="au-act"
            @click="openSession(r.session_id)"
          >查看会话 →</a>
        </div>
        <div v-if="!runRows.length" class="au-empty">还没有运行记录</div>
      </div>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import api from '../api/client'
import AppIcon from '../components/AppIcon.vue'
import PageHeader from '../components/PageHeader.vue'

interface AutoRow {
  id: number
  name: string
  agent_id: number | null
  question: string
  schedule_type: string
  daily_time: string | null
  interval_minutes: number
  enabled: number
  last_run_at: string | null
  last_status: string | null
  runs: number
}

const router = useRouter()
const rows = ref<AutoRow[]>([])
const agents = ref<any[]>([])
const formOpen = ref(false)
const editing = ref<AutoRow | null>(null)
const saving = ref(false)
const runningId = ref<number | null>(null)
const form = ref<any>({})

const runsOpen = ref(false)
const runsOf = ref<AutoRow | null>(null)
const runRows = ref<any[]>([])

function scheduleText(a: AutoRow) {
  return a.schedule_type === 'daily'
    ? `每天 ${a.daily_time || '--:--'}`
    : `每 ${a.interval_minutes} 分钟`
}

const STATUS_LABELS: Record<string, string> = {
  done: '完成', failed: '失败', running: '运行中',
}
const statusText = (s: string | null) => STATUS_LABELS[s || ''] || s || '—'

function fmtTime(v?: string | null) {
  if (!v) return '—'
  return v.replace('T', ' ').slice(5, 16)
}

async function load() {
  try {
    const [{ data: autos }, { data: ags }] = await Promise.all([
      api.get('/automations'),
      api.get('/agents').catch(() => ({ data: [] })),
    ])
    rows.value = autos
    agents.value = (ags || []).filter((a: any) => a.enabled)
  } catch {
    /* 拦截器已提示 */
  }
}

function openForm(a?: AutoRow) {
  editing.value = a || null
  form.value = a ? {
    name: a.name, agent_id: a.agent_id, question: a.question,
    schedule_type: a.schedule_type, daily_time: a.daily_time || '09:00',
    interval_minutes: a.interval_minutes,
  } : {
    name: '', agent_id: null, question: '',
    schedule_type: 'daily', daily_time: '09:00', interval_minutes: 30,
  }
  formOpen.value = true
}

async function save() {
  saving.value = true
  try {
    if (editing.value) {
      await api.patch(`/automations/${editing.value.id}`, form.value)
    } else {
      await api.post('/automations', form.value)
    }
    ElMessage.success(editing.value ? '已更新' : '已创建')
    formOpen.value = false
    load()
  } catch {
    /* 拦截器已提示 */
  } finally {
    saving.value = false
  }
}

async function toggle(a: AutoRow) {
  try {
    await api.patch(`/automations/${a.id}`, { ...a, enabled: !a.enabled })
    a.enabled = a.enabled ? 0 : 1
  } catch {
    /* 拦截器已提示 */
  }
}

async function runNow(a: AutoRow) {
  runningId.value = a.id
  try {
    const { data } = await api.post(`/automations/${a.id}/run`)
    ElMessage.success(`执行完成（route=${data.route || '—'}），结果已沉淀为会话`)
    load()
  } catch {
    /* 拦截器已提示 */
  } finally {
    runningId.value = null
  }
}

async function del(a: AutoRow) {
  try {
    await ElMessageBox.confirm(
      `删除自动化「${a.name}」及其全部运行记录？`, '删除确认', { type: 'warning' })
  } catch {
    return
  }
  await api.delete(`/automations/${a.id}`)
  ElMessage.success('已删除')
  load()
}

async function openRuns(a: AutoRow) {
  runsOf.value = a
  runsOpen.value = true
  try {
    const { data } = await api.get(`/automations/${a.id}/runs`)
    runRows.value = data
  } catch {
    runRows.value = []
  }
}

function openSession(sessionId: string) {
  localStorage.setItem('zhiku_thread', sessionId)
  router.push('/')
}

onMounted(load)
</script>

<style scoped>
.auto-page { max-width: 1120px; margin: 0 auto; width: 100%; padding: 0 28px 28px; }

.au-add {
  display: inline-flex; align-items: center; gap: 6px;
  background: var(--zhiku-brand-mid); color: var(--zhiku-primary-foreground);
  font-family: inherit; font-size: 13px; font-weight: 600;
  border: none; padding: 9px 18px; border-radius: var(--zhiku-radius-md); cursor: pointer;
}
.au-add:hover { background: var(--zhiku-brand-deep); }

.au-table-card {
  background: var(--zhiku-card); border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg); overflow: hidden;
  box-shadow: var(--zhiku-shadow-1); font-variant-numeric: tabular-nums;
}
.au-thead, .au-row {
  display: grid; grid-template-columns: 1fr 130px 170px 70px 230px;
  align-items: center; padding: 0 16px;
}
.au-thead {
  padding-top: 10px; padding-bottom: 10px; background: var(--zhiku-surface-2);
  font-size: 12px; color: var(--zhiku-ink-2);
}
.au-row { height: 52px; border-top: 1px solid var(--zhiku-border); font-size: 13px; }
.au-row:hover { background: var(--zhiku-surface-2); }
.au-name { display: flex; align-items: center; gap: 8px; min-width: 0; color: var(--zhiku-ink); }
.au-name span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.au-name-ic { color: var(--zhiku-brand-mid); flex-shrink: 0; }
.au-schedule, .au-lastrun {
  font-family: var(--zhiku-font-mono); font-size: 12px; color: var(--zhiku-ink-2);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.au-muted { color: var(--zhiku-ink-3); }
.au-badge {
  display: inline-block; font-family: var(--zhiku-font-mono); font-size: 10px;
  line-height: 1; padding: 2px 8px; border-radius: 999px;
  background: var(--zhiku-surface-2); color: var(--zhiku-ink-2);
}
.au-badge.is-done { background: var(--zhiku-brand-wash); color: var(--zhiku-brand-mid); }
.au-badge.is-failed { background: var(--zhiku-state-error-bg, #fdecea); color: var(--zhiku-state-error); }
.au-badge.is-route { background: transparent; border: 1px solid var(--zhiku-border); }
.au-switch {
  width: 34px; height: 19px; border: none; border-radius: 999px; position: relative;
  background: var(--zhiku-border); cursor: pointer; transition: background .15s;
}
.au-switch i {
  position: absolute; top: 2px; left: 2px; width: 15px; height: 15px;
  border-radius: 50%; background: var(--zhiku-card);
  box-shadow: 0 1px 2px rgba(0, 0, 0, .15); transition: transform .15s;
}
.au-switch.on { background: var(--zhiku-brand-mid); }
.au-switch.on i { transform: translateX(15px); }
.au-actions { display: flex; justify-content: flex-end; gap: 10px; }
.au-col-action { text-align: right; }
.au-act { font-size: 12px; color: var(--zhiku-ink-2); text-decoration: none; }
.au-act:hover { text-decoration: underline; }
.au-act.is-primary { color: var(--zhiku-brand-mid); }
.au-act.is-danger { color: var(--zhiku-state-error); }
.au-empty { padding: 36px 16px; text-align: center; font-size: 13px; color: var(--zhiku-ink-3); }

.au-mask {
  position: fixed; inset: 0; z-index: 3000;
  background: rgba(20, 26, 23, .4);
  display: flex; align-items: center; justify-content: center;
}
.au-card {
  width: 480px; background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border); border-radius: var(--zhiku-radius-lg);
  box-shadow: var(--zhiku-shadow-2); padding: 18px;
}
.au-card-title { font-size: 13.5px; font-weight: 600; color: var(--zhiku-ink); margin-bottom: 14px; }
.au-field { display: flex; flex-direction: column; gap: 6px; margin-bottom: 12px; font-size: 12px; color: var(--zhiku-ink-2); }
.au-input {
  height: 36px; padding: 0 10px; border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-md); background: var(--zhiku-card);
  font-family: inherit; font-size: 13px; color: var(--zhiku-ink); outline: none; width: 100%;
  box-sizing: border-box;
}
.au-input:focus { border-color: var(--zhiku-ring); }
textarea.au-textarea { height: auto; padding: 8px 10px; resize: vertical; line-height: 1.6; }
.au-time { width: 160px; }
.au-seg { display: inline-flex; gap: 2px; height: 34px; padding: 3px; background: var(--zhiku-surface-2); border-radius: var(--zhiku-radius-md); }
.au-seg-btn {
  height: 28px; padding: 0 14px; border: none; background: transparent;
  border-radius: 6px; font-family: inherit; font-size: 12.5px;
  color: var(--zhiku-ink-2); cursor: pointer;
}
.au-seg-btn.on { background: var(--zhiku-card); color: var(--zhiku-ink); font-weight: 500; }
.au-bar { display: flex; gap: 8px; margin-top: 16px; }
.au-btn {
  border: 1px solid var(--zhiku-border); background: var(--zhiku-card);
  border-radius: 7px; padding: 8px 16px; font-family: inherit; font-size: 12.5px;
  color: var(--zhiku-ink-2); cursor: pointer;
}
.au-btn.is-primary {
  background: var(--zhiku-brand-mid); border-color: var(--zhiku-brand-mid);
  color: var(--zhiku-primary-foreground);
}
.au-btn:disabled { opacity: .6; cursor: not-allowed; }

.au-runs { display: flex; flex-direction: column; gap: 10px; }
.au-run { border: 1px solid var(--zhiku-border); border-radius: var(--zhiku-radius-md); padding: 10px 12px; }
.au-run-head { display: flex; align-items: center; gap: 8px; margin-bottom: 6px; }
.au-run-time { font-family: var(--zhiku-font-mono); font-size: 11px; color: var(--zhiku-ink-3); margin-left: auto; }
.au-run-dur { font-family: var(--zhiku-font-mono); font-size: 11px; color: var(--zhiku-ink-3); }
.au-run-answer { font-size: 12.5px; line-height: 1.7; color: var(--zhiku-ink-2); margin-bottom: 6px; }
.au-run-err {
  font-size: 11.5px; line-height: 1.6; color: var(--zhiku-state-error);
  background: var(--zhiku-state-error-bg, #fdecea); border-radius: 6px; padding: 6px 8px;
  margin-bottom: 6px; word-break: break-word;
}
</style>
