<template>
  <!-- 智能体 v1.8 StageB（对齐 WeKnora 智能体管理）：后端 /api/agents 驱动
       内置 4 智能体 + admin 自定义 CRUD（prompt 人设 / 绑定文档限定检索）；
       点击卡片带开场白进入问答 -->
  <div class="agv-root">
    <PageHeader icon="bot" title="智能体" sub="内置预设与自定义智能体；绑定了文档的智能体只在绑定范围内检索作答">
      <template #actions>
        <button v-if="isAdmin" type="button" class="agv-add" @click="openForm()">
          <AppIcon name="plus" :size="14" />
          新建智能体
        </button>
      </template>
    </PageHeader>

    <div class="agv-grid">
      <div v-for="a in agents" :key="a.id" class="agv-card-wrap">
        <button type="button" class="agv-card" @click="start(a)">
          <div class="agv-top">
            <div class="agv-badge" aria-hidden="true"><AppIcon :name="a.icon" :size="18" /></div>
            <div class="agv-name">{{ a.name }}</div>
            <span v-if="a.is_builtin" class="agv-builtin">内置</span>
          </div>
          <p class="agv-desc">{{ a.description }}</p>
          <div class="agv-caps">
            <span v-if="a.prompt" class="agv-cap"><AppIcon name="quote" :size="11" />自定义人设</span>
            <span v-if="a.bindings.length" class="agv-cap">
              <AppIcon name="file-text" :size="11" />绑定 {{ a.bindings.length }} 篇文档
            </span>
          </div>
          <div class="agv-cta">
            <span>开始对话</span>
            <AppIcon name="arrow-up-right" :size="13" />
          </div>
        </button>
        <div v-if="isAdmin" class="agv-acts">
          <button type="button" class="agv-btn" @click.stop="openForm(a)">编辑</button>
          <button
            v-if="!a.is_builtin" type="button" class="agv-btn is-danger"
            @click.stop="removeAgent(a)"
          >删除</button>
        </div>
      </div>
    </div>

    <!-- 新建 / 编辑对话框（内置行仅可改人设/描述/图标，不可改名删除由后端保护） -->
    <div v-if="formOpen" class="agv-mask" @click.self="formOpen = false">
      <div class="agv-dialog">
        <div class="agv-dialog-head">
          <span>{{ editing ? (editing.is_builtin ? '编辑内置智能体' : '编辑智能体') : '新建智能体' }}</span>
          <button type="button" class="agv-btn" @click="formOpen = false">关闭</button>
        </div>
        <div class="agv-form">
          <label class="agv-field">
            <span>名称 *</span>
            <input v-model.trim="form.name" :disabled="!!editing?.is_builtin" placeholder="如 合同审查助手" />
          </label>
          <label class="agv-field">
            <span>描述</span>
            <input v-model.trim="form.description" placeholder="一句话说明适用场景" />
          </label>
          <div class="agv-icons">
            <span class="agv-icons-label">图标</span>
            <button
              v-for="ic in ICONS" :key="ic" type="button"
              class="agv-icon" :class="{ on: form.icon === ic }"
              @click="form.icon = ic"
            ><AppIcon :name="ic" :size="15" /></button>
          </div>
          <label class="agv-field">
            <span>人设提示词（约束回答风格与范围）</span>
            <textarea v-model="form.prompt" rows="4" placeholder="如：只输出风险清单，每条一行，不展开解释。" />
          </label>
          <div class="agv-field">
            <span>绑定知识库文档（不选 = 全库检索）</span>
            <div class="agv-bind-list">
              <label v-for="d in docs" :key="d.source" class="agv-bind">
                <input
                  type="checkbox"
                  :checked="form.bindings.includes(d.source)"
                  @change="toggleBind(d.source, $event)"
                />
                <span class="agv-bind-name">{{ fileName(d.source) }}</span>
              </label>
              <div v-if="!docs.length" class="agv-bind-empty">暂无文档，先到「知识库」上传</div>
            </div>
          </div>
        </div>
        <div class="agv-dialog-foot">
          <button type="button" class="agv-btn" @click="formOpen = false">取消</button>
          <button type="button" class="agv-btn is-primary" :disabled="saving" @click="save">
            {{ saving ? '保存中…' : '保存' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import api from '../api/client'
import AppIcon from '../components/AppIcon.vue'
import PageHeader from '../components/PageHeader.vue'

const router = useRouter()

interface AgentRow {
  id: number
  name: string
  description: string
  icon: string
  prompt: string
  bindings: string[]
  is_builtin: boolean
}

const agents = ref<AgentRow[]>([])
const docs = ref<any[]>([])
const isAdmin = (() => {
  try { return JSON.parse(localStorage.getItem('zhiku_user') || '{}')?.role === 'admin' }
  catch { return false }
})()

const ICONS = ['bot', 'zap', 'brain', 'library', 'bar-chart-3', 'file-text', 'users', 'wrench']

const formOpen = ref(false)
const editing = ref<AgentRow | null>(null)
const saving = ref(false)
const form = ref<any>({})

const fileName = (s: string) => s.replace(/^.*[\\/]/, '')

async function loadAgents() {
  const { data } = await api.get('/agents')
  agents.value = data
}

async function loadDocs() {
  try {
    const { data } = await api.get('/docs')
    docs.value = data || []
  } catch { /* 无文档时留空 */ }
}

function start(a: AgentRow) {
  router.push({ name: 'chat', query: { agent: String(a.id) } })
}

function openForm(a?: AgentRow) {
  editing.value = a || null
  form.value = a
    ? { name: a.name, description: a.description, icon: a.icon,
        prompt: a.prompt, bindings: [...a.bindings] }
    : { name: '', description: '', icon: 'bot', prompt: '', bindings: [] }
  formOpen.value = true
  if (!docs.value.length) loadDocs()
}

function toggleBind(source: string, e: Event) {
  const on = (e.target as HTMLInputElement).checked
  const list = new Set<string>(form.value.bindings)
  if (on) list.add(source)
  else list.delete(source)
  form.value.bindings = [...list]
}

async function save() {
  if (!form.value.name) {
    ElMessage.warning('名称必填')
    return
  }
  saving.value = true
  try {
    if (editing.value) {
      await api.patch(`/agents/${editing.value.id}`, form.value)
    } else {
      await api.post('/agents', form.value)
    }
    ElMessage.success('已保存')
    formOpen.value = false
    await loadAgents()
  } finally {
    saving.value = false
  }
}

async function removeAgent(a: AgentRow) {
  if (!confirm(`确认删除智能体「${a.name}」？`)) return
  await api.delete(`/agents/${a.id}`)
  ElMessage.success('已删除')
  await loadAgents()
}

onMounted(loadAgents)
</script>

<style scoped>
.agv-root { display: flex; flex-direction: column; padding: 0 28px 28px; }
.agv-add {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 12.5px;
  font-weight: 500;
  color: var(--zhiku-brand-mid);
  background: var(--zhiku-brand-wash);
  border: 1px solid transparent;
  border-radius: var(--zhiku-radius-md);
  padding: 7px 13px;
  cursor: pointer;
}
.agv-add:hover { filter: brightness(0.97); }
.agv-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: 16px;
}
.agv-card-wrap { display: flex; flex-direction: column; gap: 6px; }
.agv-card {
  display: flex; flex-direction: column; gap: 10px;
  flex: 1;
  text-align: left;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  padding: 18px;
  font-family: inherit;
  cursor: pointer;
  transition: border-color .15s ease, box-shadow .15s ease, transform .15s ease;
}
.agv-card:hover {
  border-color: var(--zhiku-brand-mid);
  box-shadow: var(--zhiku-shadow-2);
  transform: translateY(-2px);
}
.agv-top { display: flex; align-items: center; gap: 11px; }
.agv-badge {
  width: 36px; height: 36px; flex-shrink: 0;
  border-radius: var(--zhiku-radius-md);
  background: var(--zhiku-brand-wash);
  color: var(--zhiku-brand-mid);
  display: flex; align-items: center; justify-content: center;
}
.agv-name { font-size: 15px; font-weight: 600; color: var(--zhiku-ink); flex: 1; min-width: 0; }
.agv-builtin {
  flex-shrink: 0;
  font-size: 10px; line-height: 1;
  padding: 3px 8px;
  border-radius: 999px;
  background: var(--zhiku-surface-2);
  color: var(--zhiku-ink-3);
}
.agv-desc { margin: 0; font-size: 13px; line-height: 1.65; color: var(--zhiku-ink-2); flex: 1; }
.agv-caps { display: flex; flex-wrap: wrap; gap: 6px; min-height: 20px; }
.agv-cap {
  display: inline-flex; align-items: center; gap: 4px;
  font-size: 11px; color: var(--zhiku-ink-3);
  border: 1px solid var(--zhiku-border);
  border-radius: 999px;
  padding: 2px 9px;
}
.agv-cta {
  display: inline-flex; align-items: center; gap: 4px;
  font-size: 12.5px; font-weight: 500;
  color: var(--zhiku-brand-mid);
}
.agv-acts { display: flex; gap: 6px; }
.agv-btn {
  font-size: 11.5px;
  color: var(--zhiku-ink-2);
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-sm, 6px);
  padding: 4px 10px;
  cursor: pointer;
}
.agv-btn:hover { color: var(--zhiku-brand-mid); border-color: var(--zhiku-brand-mid); }
.agv-btn.is-danger:hover { color: #b91c1c; border-color: #b91c1c; }
.agv-btn.is-primary { color: #fff; background: var(--zhiku-brand-mid); border-color: var(--zhiku-brand-mid); }
.agv-btn.is-primary:hover { color: #fff; filter: brightness(1.05); }
.agv-btn:disabled { opacity: 0.55; cursor: default; }
/* ---- 对话框 ---- */
.agv-mask {
  position: fixed;
  inset: 0;
  z-index: 90;
  display: flex;
  align-items: center;
  justify-content: center;
  background: color-mix(in srgb, #0b1f17 45%, transparent);
}
.agv-dialog {
  width: min(480px, calc(100vw - 32px));
  max-height: calc(100vh - 48px);
  overflow-y: auto;
  background: var(--zhiku-card);
  border-radius: var(--zhiku-radius-lg);
  box-shadow: var(--zhiku-shadow-2, 0 12px 32px rgb(0 0 0 / 18%));
  padding: 18px;
}
.agv-dialog-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 14px;
  font-weight: 600;
  color: var(--zhiku-ink);
  margin-bottom: 14px;
}
.agv-form { display: flex; flex-direction: column; gap: 11px; }
.agv-field { display: flex; flex-direction: column; gap: 5px; font-size: 12px; color: var(--zhiku-ink-2); }
.agv-field input,
.agv-field textarea {
  font-family: inherit;
  font-size: 13px;
  color: var(--zhiku-ink);
  background: var(--zhiku-surface-2);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-sm, 6px);
  padding: 8px 11px;
  outline: none;
  resize: vertical;
}
.agv-field input:focus,
.agv-field textarea:focus { border-color: var(--zhiku-brand-mid); }
.agv-field input:disabled { opacity: 0.6; cursor: not-allowed; }
.agv-icons { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.agv-icons-label { font-size: 12px; color: var(--zhiku-ink-2); margin-right: 2px; }
.agv-icon {
  width: 30px; height: 30px;
  display: inline-flex; align-items: center; justify-content: center;
  background: var(--zhiku-surface-2);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-sm, 6px);
  color: var(--zhiku-ink-3);
  cursor: pointer;
}
.agv-icon.on {
  color: var(--zhiku-brand-mid);
  border-color: var(--zhiku-brand-mid);
  background: var(--zhiku-brand-wash);
}
.agv-bind-list {
  display: flex; flex-direction: column; gap: 4px;
  max-height: 150px; overflow-y: auto;
  background: var(--zhiku-surface-2);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-sm, 6px);
  padding: 8px 10px;
}
.agv-bind { display: flex; align-items: center; gap: 8px; font-size: 12.5px; color: var(--zhiku-ink-2); cursor: pointer; }
.agv-bind input { width: 14px; height: 14px; flex-shrink: 0; }
.agv-bind-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.agv-bind-empty { font-size: 12px; color: var(--zhiku-ink-3); padding: 4px 0; }
.agv-dialog-foot { display: flex; justify-content: flex-end; gap: 8px; margin-top: 16px; }
</style>
