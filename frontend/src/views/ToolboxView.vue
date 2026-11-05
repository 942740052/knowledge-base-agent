<template>
  <!-- 工具箱 v1.6：与设计稿 page-toolbox 同源——MCP 服务与本地工具注册状态
       数据来自 GET /api/tools（读 tools.py 注册表 + config.tools_enabled / mcp_command） -->
  <div class="tbv-root">
    <PageHeader icon="wrench" title="工具箱" sub="MCP 服务与本地工具的注册状态一览" />

    <div class="tbv-tabs">
      <button
        v-for="t in tabs" :key="t.key"
        type="button" class="tbv-tab" :class="{ 'is-on': tab === t.key }"
        @click="tab = t.key"
      >{{ t.label }}</button>
    </div>

    <!-- MCP 服务 / 本地工具 -->
    <div v-if="tab === 'mcp'" class="tbv-list">
      <!-- v1.19.3：MCP 外接注册表实况（数据源 = 集成中心 /api/mcp-services）。
           原「MCP Server」卡读 v1.8.2 遗留全局 config.mcp_command，
           注册表里有在跑的服务也显示「未启用」——误导管理员，已替换 -->
      <div class="tbv-card">
        <div class="tbv-card-top">
          <div class="tbv-badge" aria-hidden="true"><AppIcon name="plug" :size="16" /></div>
          <div class="tbv-name">MCP 外接服务（集成中心注册表）</div>
          <span class="tbv-state" :class="registryEnabled ? 'on' : 'off'">{{ registryEnabled ? `已接入 ${registry.length} 个服务` : '未接入服务' }}</span>
        </div>
        <p class="tbv-desc">外部服务经 MCP 协议接入（stdio 本地进程 / SSE·HTTP 远程），在「集成中心」注册、检测、启停，智能体按引用绑定</p>
        <div class="tbv-tools">
          <span v-for="s in registry" :key="s.id" class="tbv-tool" :title="`${s.transport} · 最近检测 ${s.last_status || '—'}`">
            {{ s.name }}（{{ s.transport === 'stdio' ? 'stdio' : '远程' }}{{ s.enabled ? '' : ' · 已停用' }}）
          </span>
          <span v-if="!registry.length" class="tbv-tool-none">集成中心尚未接入 MCP 服务</span>
        </div>
        <router-link to="/integrations" class="tbv-link">
          前往集成中心管理 <AppIcon name="arrow-right" :size="12" />
        </router-link>
      </div>
      <div v-if="!localGroups.length" class="tbv-empty">工具注册表为空</div>
      <div v-for="g in localGroups" :key="g.key" class="tbv-card">
        <div class="tbv-card-top">
          <div class="tbv-badge" aria-hidden="true"><AppIcon name="zap" :size="16" /></div>
          <div class="tbv-name">{{ g.name }}</div>
          <span class="tbv-state" :class="g.enabled ? 'on' : 'off'">{{ g.enabled ? '已启用' : '未启用' }}</span>
        </div>
        <p class="tbv-desc">{{ g.desc }}</p>
        <div class="tbv-tools">
          <span v-for="t in g.tools" :key="t.name" class="tbv-tool" :title="t.desc">
            <AppIcon name="wrench" :size="11" />{{ t.name }}
          </span>
          <span v-if="!g.tools.length" class="tbv-tool-none">未装载工具</span>
        </div>
      </div>
    </div>

    <!-- 技能管理（v1.8.2 / v1.19.4）：内置 + 自定义（管理员可增删），智能体配置面板可勾选 -->
    <div v-else-if="tab === 'skills'" class="tbv-list">
      <div class="tbv-card">
        <div class="tbv-card-top">
          <div class="tbv-badge" aria-hidden="true"><AppIcon name="zap" :size="16" /></div>
          <div class="tbv-name">技能注册表</div>
          <span class="tbv-state on">{{ skills.length }} 个技能（内置 {{ builtinCount }} · 自定义 {{ skills.length - builtinCount }}）</span>
        </div>
        <p class="tbv-desc">技能 = 注入智能体 system 提示词的行为规范模块。在「智能体 → 编辑 → 技能」中按需勾选即生效</p>
        <button type="button" class="tbv-add" @click="openSkillForm">
          <AppIcon name="plus" :size="12" /> 新增自定义技能
        </button>
      </div>
      <div v-for="s in skills" :key="s.id" class="tbv-card">
        <div class="tbv-card-top">
          <div class="tbv-badge" aria-hidden="true"><AppIcon name="zap" :size="14" /></div>
          <div class="tbv-name">{{ s.name }} <span class="tbv-skid">{{ s.id }}</span></div>
          <span class="tbv-state" :class="s.builtin ? 'on' : 'off'">{{ s.builtin ? '内置' : '自定义' }}</span>
          <button
            v-if="!s.builtin" type="button" class="tbv-del"
            title="删除该自定义技能" @click="removeSkill(s)"
          >删除</button>
        </div>
        <p class="tbv-desc">{{ s.desc }}</p>
        <div class="tbv-prompt">{{ s.prompt }}</div>
      </div>
      <div v-if="!skills.length" class="tbv-empty">暂无技能模块</div>
    </div>

    <!-- 评测集管理（v1.22.0，FR-039）：CRUD + 导入导出 + 触发评测 -->
    <div v-else class="tbv-list">
      <div class="tbv-card">
        <div class="tbv-card-top">
          <div class="tbv-badge" aria-hidden="true"><AppIcon name="bar-chart-3" :size="16" /></div>
          <div class="tbv-name">评测集</div>
          <span class="tbv-state on">{{ evalSets.length }} 个评测集</span>
        </div>
        <p class="tbv-desc">维护检索评测题（正向题标注预期节标题，拒答题留空），一键跑分查看命中率。评测逻辑与 CLI <code>eval</code> 同源</p>
        <div class="tbv-eval-actions">
          <button type="button" class="tbv-add" @click="openEvalForm(null)">
            <AppIcon name="plus" :size="12" /> 新建评测集
          </button>
          <button type="button" class="tbv-add" @click="pickImport">
            <AppIcon name="upload" :size="12" /> 导入评测集
          </button>
          <input ref="importInput" type="file" accept=".json,application/json" class="tbv-hidden-file" @change="onImportFile">
        </div>
      </div>

      <div v-for="s in evalSets" :key="s.id" class="tbv-card">
        <div class="tbv-card-top">
          <div class="tbv-badge" aria-hidden="true"><AppIcon name="bar-chart-3" :size="14" /></div>
          <div class="tbv-name">{{ s.name }}</div>
          <span class="tbv-state on">{{ s.item_count }} 题</span>
        </div>
        <p class="tbv-desc">{{ s.description || '暂无描述' }}</p>
        <div class="tbv-eval-btns">
          <button type="button" class="tbv-btn is-primary" :disabled="runningId === s.id" @click="runEvalSet(s)">
            {{ runningId === s.id ? '评测中…' : '运行评测' }}
          </button>
          <button type="button" class="tbv-btn" @click="openEvalForm(s)">编辑</button>
          <button type="button" class="tbv-btn" @click="exportEvalSet(s)">导出</button>
          <button type="button" class="tbv-btn is-danger" @click="removeEvalSet(s)">删除</button>
        </div>
        <div class="tbv-eval-time">最近更新 {{ s.updated_at }}</div>
      </div>
      <div v-if="!evalSets.length" class="tbv-empty">暂无评测集</div>

      <!-- 评测结果（只展示当次，不落库） -->
      <div v-if="evalResult" class="tbv-card tbv-eval-result">
        <div class="tbv-card-top">
          <div class="tbv-badge" aria-hidden="true"><AppIcon name="table" :size="16" /></div>
          <div class="tbv-name">评测结果 · {{ evalResult.setName }}</div>
          <span class="tbv-state on">{{ evalResult.total }} 题</span>
        </div>
        <div class="tbv-eval-metrics">
          <div class="tbv-metric">
            <span class="tbv-metric-label">正向命中率</span>
            <strong>{{ (evalResult.hit_rate * 100).toFixed(1) }}%</strong>
          </div>
          <div class="tbv-metric">
            <span class="tbv-metric-label">拒答正确率</span>
            <strong>{{ (evalResult.refusal_accuracy * 100).toFixed(1) }}%</strong>
          </div>
        </div>
        <div class="tbv-eval-table-wrap">
          <table class="tbv-eval-table">
            <thead>
              <tr><th>结果</th><th>题目</th><th>预期</th><th>最高分</th><th>拒答</th></tr>
            </thead>
            <tbody>
              <tr v-for="(d, i) in evalResult.details" :key="i">
                <td><span class="tbv-pass" :class="d.passed ? 'ok' : 'bad'">{{ d.passed ? 'PASS' : 'FAIL' }}</span></td>
                <td>{{ d.question }}</td>
                <td>{{ d.expect_refusal ? '应拒答' : d.expected_section }}</td>
                <td>{{ d.max_score }}</td>
                <td>{{ d.refused ? '已拒答' : '未拒答' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <button type="button" class="tbv-btn" @click="evalResult = null">收起结果</button>
      </div>
    </div>

    <!-- 新增/编辑评测集对话框 -->
    <div v-if="evalFormOpen" class="tbv-mask" @click.self="evalFormOpen = false">
      <div class="tbv-dlg tbv-dlg-wide">
        <div class="tbv-dlg-head">
          <span>{{ evalForm.id ? '编辑评测集' : '新建评测集' }}</span>
          <button type="button" class="tbv-x" @click="evalFormOpen = false">×</button>
        </div>
        <div class="tbv-eval-two">
          <label class="tbv-f">名称 *（1–64 字符，全局唯一）
            <input v-model.trim="evalForm.name" type="text" maxlength="64" placeholder="如 检索回归集">
          </label>
          <label class="tbv-f">描述
            <input v-model.trim="evalForm.description" type="text" maxlength="200" placeholder="可选">
          </label>
        </div>
        <div class="tbv-eval-items-head">
          <span>评测题（{{ evalForm.items.length }} 条）</span>
          <button type="button" class="tbv-add" @click="addEvalItem">
            <AppIcon name="plus" :size="12" /> 添加题目
          </button>
        </div>
        <div class="tbv-eval-items">
          <div v-for="(it, i) in evalForm.items" :key="i" class="tbv-eval-item">
            <div class="tbv-eval-item-top">
              <span class="tbv-eval-idx">#{{ i + 1 }}</span>
              <label class="tbv-eval-check">
                <input v-model="it.expect_refusal" type="checkbox"> 拒答题
              </label>
              <button type="button" class="tbv-del" @click="evalForm.items.splice(i, 1)">删除</button>
            </div>
            <input v-model.trim="it.question" type="text" maxlength="500" placeholder="问题（≤500 字符）">
            <input
              v-model.trim="it.expected_section" type="text" maxlength="100"
              :disabled="it.expect_refusal"
              :placeholder="it.expect_refusal ? '拒答题无需预期节标题' : '预期命中的节标题（正向题必填）'"
            >
          </div>
          <div v-if="!evalForm.items.length" class="tbv-tool-none">还没有题目，点击「添加题目」</div>
        </div>
        <div class="tbv-dlg-foot">
          <button type="button" class="tbv-btn" @click="evalFormOpen = false">取消</button>
          <button type="button" class="tbv-btn is-primary" @click="submitEvalForm">保存</button>
        </div>
      </div>
    </div>

    <!-- 新增自定义技能对话框 -->
    <div v-if="skillFormOpen" class="tbv-mask" @click.self="skillFormOpen = false">
      <div class="tbv-dlg">
        <div class="tbv-dlg-head">
          <span>新增自定义技能</span>
          <button type="button" class="tbv-x" @click="skillFormOpen = false">×</button>
        </div>
        <label class="tbv-f">技能标识 *（小写字母/数字/下划线，存入智能体 skills 字段）
          <input v-model.trim="sf.skill_id" type="text" placeholder="如 risk_review">
        </label>
        <label class="tbv-f">名称 *
          <input v-model.trim="sf.name" type="text" placeholder="如 风险审查">
        </label>
        <label class="tbv-f">一句话描述
          <input v-model.trim="sf.desc" type="text" placeholder="展示在勾选列表中">
        </label>
        <label class="tbv-f">提示词 *（注入 system 的行为规范）
          <textarea v-model="sf.prompt" rows="4" placeholder="【技能·xxx】回答时……"></textarea>
        </label>
        <div class="tbv-dlg-foot">
          <button type="button" class="tbv-btn" @click="skillFormOpen = false">取消</button>
          <button type="button" class="tbv-btn is-primary" @click="submitSkill">创建</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api from '../api/client'
import AppIcon from '../components/AppIcon.vue'
import PageHeader from '../components/PageHeader.vue'

interface ToolGroup {
  key: string
  name: string
  desc: string
  enabled: boolean
  tools: Array<{ name: string; desc: string }>
}

const tabs = [
  { key: 'mcp', label: 'MCP 服务' },
  { key: 'skills', label: '技能管理' },
  { key: 'eval', label: '评测集' },
]
const tab = ref('mcp')
const groups = ref<ToolGroup[]>([])
// v1.19.3：MCP 外接注册表实况（集成中心 /api/mcp-services，本页已 admin-only）
interface McpSvc {
  id: number
  name: string
  transport: string
  enabled: boolean
  last_status?: string
  tool_names?: string[]
}
const registry = ref<McpSvc[]>([])
const registryEnabled = computed(() => registry.value.some((s) => s.enabled))
// v1.19.4：技能注册表（内置 + 自定义，/api/skills）
interface SkillRow {
  id: string
  name: string
  desc: string
  prompt: string
  builtin: boolean
}
const skills = ref<SkillRow[]>([])
const builtinCount = computed(() => skills.value.filter((s) => s.builtin).length)
const skillFormOpen = ref(false)
const sf = ref({ skill_id: '', name: '', desc: '', prompt: '' })

// v1.22.0 评测集（FR-039）：/api/eval-sets 8 接口，仅管理端可见
interface EvalItem {
  question: string
  expected_section: string
  expect_refusal: boolean
}
interface EvalSetMeta {
  id: number
  name: string
  description: string
  item_count: number
  updated_at: string
}
interface EvalSetDetail extends EvalSetMeta {
  items: EvalItem[]
  created_at: string
}
interface EvalRunResult {
  setName: string
  hit_rate: number
  refusal_accuracy: number
  total: number
  details: Array<{
    question: string
    expect_refusal: boolean
    expected_section: string
    metric: string
    max_score: number
    refused: boolean
    passed: boolean
  }>
}
const evalSets = ref<EvalSetMeta[]>([])
const evalFormOpen = ref(false)
const evalForm = ref<{ id: number | null; name: string; description: string; items: EvalItem[] }>({
  id: null, name: '', description: '', items: [],
})
const importInput = ref<HTMLInputElement | null>(null)
const runningId = ref<number | null>(null)
const evalResult = ref<EvalRunResult | null>(null)

async function loadEvalSets() {
  try {
    const { data } = await api.get('/eval-sets')
    evalSets.value = data.items
  } catch { /* 拦截器已提示 */ }
}

async function openEvalForm(s: EvalSetMeta | null) {
  if (!s) {
    evalForm.value = { id: null, name: '', description: '', items: [newEvalItem()] }
  } else {
    try {
      const { data } = await api.get<EvalSetDetail>(`/eval-sets/${s.id}`)
      evalForm.value = {
        id: data.id,
        name: data.name,
        description: data.description,
        items: data.items.map((it) => ({ ...it })),
      }
    } catch { return }
  }
  evalFormOpen.value = true
}

function newEvalItem(): EvalItem {
  return { question: '', expected_section: '', expect_refusal: false }
}

function addEvalItem() {
  evalForm.value.items.push(newEvalItem())
}

async function submitEvalForm() {
  const f = evalForm.value
  if (!f.name) {
    ElMessage.warning('评测集名称不能为空')
    return
  }
  for (let i = 0; i < f.items.length; i += 1) {
    const it = f.items[i]
    if (!it.question) {
      ElMessage.warning(`第 ${i + 1} 题：问题不能为空`)
      return
    }
    if (!it.expect_refusal && !it.expected_section) {
      ElMessage.warning(`第 ${i + 1} 题：正向题必须填写预期节标题`)
      return
    }
  }
  const body = {
    name: f.name,
    description: f.description,
    items: f.items.map((it) => ({
      question: it.question,
      expected_section: it.expect_refusal ? '' : it.expected_section,
      expect_refusal: it.expect_refusal,
    })),
  }
  try {
    if (f.id) {
      await api.patch(`/eval-sets/${f.id}`, body)
      ElMessage.success('评测集已更新')
    } else {
      await api.post('/eval-sets', body)
      ElMessage.success('评测集已创建')
    }
    evalFormOpen.value = false
    await loadEvalSets()
  } catch { /* 拦截器已提示 */ }
}

function pickImport() {
  importInput.value?.click()
}

async function onImportFile(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  const fd = new FormData()
  fd.append('file', file)
  fd.append('name', file.name.replace(/\.json$/i, ''))
  try {
    const { data } = await api.post('/eval-sets/import', fd)
    ElMessage.success(`已导入「${data.name}」（${data.item_count} 题）`)
    await loadEvalSets()
  } catch { /* 拦截器已提示 */ } finally {
    input.value = ''
  }
}

async function exportEvalSet(s: EvalSetMeta) {
  try {
    const { data } = await api.get(`/eval-sets/${s.id}/export`, { responseType: 'blob' })
    const url = URL.createObjectURL(new Blob([data], { type: 'application/json' }))
    const a = document.createElement('a')
    a.href = url
    a.download = `${s.name}.json`
    a.click()
    URL.revokeObjectURL(url)
  } catch { /* 拦截器已提示 */ }
}

async function removeEvalSet(s: EvalSetMeta) {
  if (!confirm(`确认删除评测集「${s.name}」？删除后不可恢复。`)) return
  try {
    await api.delete(`/eval-sets/${s.id}`)
    ElMessage.success('已删除')
    if (evalResult.value?.setName === s.name) evalResult.value = null
    await loadEvalSets()
  } catch { /* 拦截器已提示 */ }
}

async function runEvalSet(s: EvalSetMeta) {
  runningId.value = s.id
  try {
    const { data } = await api.post(`/eval-sets/${s.id}/run`, { kb_id: null })
    evalResult.value = { setName: s.name, ...data }
    ElMessage.success(`评测完成：${data.total} 题`)
  } catch { /* 拦截器已提示 */ } finally {
    runningId.value = null
  }
}
// 技能组由 /api/tools 一并下发（v1.8.2 与 agent/skills.py 同源）
const localGroups = computed(() => groups.value.filter((g) => g.key !== 'skills' && g.key !== 'mcp'))

function openSkillForm() {
  sf.value = { skill_id: '', name: '', desc: '', prompt: '' }
  skillFormOpen.value = true
}

async function submitSkill() {
  if (!sf.value.skill_id || !sf.value.name || !sf.value.prompt) {
    ElMessage.warning('标识 / 名称 / 提示词不能为空')
    return
  }
  try {
    await api.post('/skills', sf.value)
    ElMessage.success(`技能「${sf.value.name}」已创建，可在智能体编辑中勾选`)
    skillFormOpen.value = false
    await loadSkills()
  } catch { /* 拦截器已提示 */ }
}

async function removeSkill(s: SkillRow) {
  if (!confirm(`确认删除自定义技能「${s.name}」？已绑定它的智能体将不再注入该技能。`)) return
  try {
    await api.delete(`/skills/${s.id}`)
    ElMessage.success('已删除')
    await loadSkills()
  } catch { /* 拦截器已提示 */ }
}

async function loadSkills() {
  try {
    const { data } = await api.get('/skills')
    skills.value = data
  } catch { /* 拦截器已提示 */ }
}

onMounted(async () => {
  try {
    const { data } = await api.get('/tools')
    groups.value = data.groups
  } catch {
    /* 错误已由 client.ts 拦截器统一提示 */
  }
  try {
    const { data } = await api.get('/mcp-services')
    registry.value = data
  } catch {
    /* 错误已由 client.ts 拦截器统一提示 */
  }
  await loadSkills()
  await loadEvalSets()
})
</script>

<style scoped>
.tbv-root { display: flex; flex-direction: column; padding: 0 28px 28px; }
.tbv-tabs {
  display: flex; gap: 6px;
  padding: 0 0 16px;
}
.tbv-tab {
  border: 1px solid var(--zhiku-border); background: var(--zhiku-card);
  border-radius: 999px; padding: 5px 13px;
  font-family: inherit; font-size: 12.5px; color: var(--zhiku-ink-2);
  cursor: pointer; transition: all .15s ease;
}
.tbv-tab:hover { background: var(--zhiku-surface-2); }
.tbv-tab.is-on { background: var(--zhiku-brand-wash); border-color: transparent; color: var(--zhiku-brand-mid); font-weight: 600; }

.tbv-list {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: 14px;
}
.tbv-card {
  display: flex; flex-direction: column; gap: 10px;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  padding: 16px;
}
.tbv-card-top { display: flex; align-items: center; gap: 10px; }
.tbv-badge {
  width: 32px; height: 32px; flex-shrink: 0;
  border-radius: var(--zhiku-radius-md);
  background: var(--zhiku-brand-wash);
  color: var(--zhiku-brand-mid);
  display: flex; align-items: center; justify-content: center;
}
.tbv-name { font-size: 14.5px; font-weight: 600; color: var(--zhiku-ink); flex: 1; min-width: 0; }
.tbv-state {
  flex-shrink: 0; white-space: nowrap;
  font-family: var(--zhiku-font-mono); font-size: 10px; letter-spacing: .04em;
  border-radius: 999px; padding: 2px 8px;
}
.tbv-state.on { color: var(--zhiku-state-success); background: rgba(5, 150, 105, .10); }
.tbv-state.off { color: var(--zhiku-ink-3); background: var(--zhiku-surface-2); }
.tbv-desc { margin: 0; font-size: 13px; line-height: 1.65; color: var(--zhiku-ink-2); }
.tbv-link {
  display: inline-flex; align-items: center; gap: 4px; margin-top: 10px;
  font-size: 12px; color: var(--zhiku-brand-mid); text-decoration: none;
}
.tbv-link:hover { text-decoration: underline; }
/* v1.19.4 技能管理 */
.tbv-add {
  margin-top: 10px; display: inline-flex; align-items: center; gap: 5px;
  border: 1px solid var(--zhiku-border); background: var(--zhiku-card);
  border-radius: 8px; padding: 6px 12px;
  font-family: inherit; font-size: 12.5px; color: var(--zhiku-ink); cursor: pointer;
}
.tbv-add:hover { border-color: var(--zhiku-brand-mid); color: var(--zhiku-brand-mid); }
.tbv-skid {
  font-family: var(--zhiku-font-mono); font-size: 10px; color: var(--zhiku-ink-3);
  margin-left: 6px;
}
.tbv-del {
  border: 1px solid var(--zhiku-border); background: transparent;
  border-radius: 6px; padding: 3px 9px;
  font-family: inherit; font-size: 12px; color: var(--zhiku-ink-2); cursor: pointer;
}
.tbv-del:hover { color: var(--zhiku-state-error); border-color: var(--zhiku-state-error); }
.tbv-prompt {
  margin-top: 8px; padding: 8px 10px;
  background: var(--zhiku-surface-2); border-radius: 8px;
  font-size: 11.5px; line-height: 1.6; color: var(--zhiku-ink-3); word-break: break-all;
}
.tbv-mask {
  position: fixed; inset: 0; z-index: 2100;
  background: rgba(15, 22, 18, .42);
  display: flex; align-items: center; justify-content: center;
}
.tbv-dlg {
  width: 440px; max-width: calc(100vw - 40px);
  background: var(--zhiku-card);
  border-radius: var(--zhiku-radius-lg);
  box-shadow: var(--zhiku-shadow-2);
  padding: 16px 18px 14px;
}
.tbv-dlg-head {
  display: flex; align-items: center; justify-content: space-between;
  font-size: 14.5px; font-weight: 600; color: var(--zhiku-ink);
  margin-bottom: 12px;
}
.tbv-x { border: none; background: transparent; font-size: 16px; color: var(--zhiku-ink-3); cursor: pointer; }
.tbv-f { display: flex; flex-direction: column; gap: 5px; font-size: 12px; color: var(--zhiku-ink-2); margin-bottom: 10px; }
.tbv-f input, .tbv-f textarea {
  border: 1px solid var(--zhiku-border); border-radius: 8px;
  padding: 8px 10px; font-family: inherit; font-size: 13px; color: var(--zhiku-ink);
  background: var(--zhiku-card); outline: none; resize: vertical;
}
.tbv-f input:focus, .tbv-f textarea:focus { border-color: var(--zhiku-brand-mid); }
.tbv-dlg-foot { display: flex; justify-content: flex-end; gap: 8px; margin-top: 4px; }
.tbv-btn {
  border: 1px solid var(--zhiku-border); background: var(--zhiku-card);
  border-radius: 8px; padding: 7px 14px;
  font-family: inherit; font-size: 13px; color: var(--zhiku-ink); cursor: pointer;
}
.tbv-btn.is-primary { background: var(--zhiku-primary); border-color: var(--zhiku-primary); color: var(--zhiku-primary-foreground); }
.tbv-tools { display: flex; flex-wrap: wrap; gap: 6px; }
.tbv-tool {
  display: inline-flex; align-items: center; gap: 4px;
  font-family: var(--zhiku-font-mono); font-size: 11px;
  color: var(--zhiku-ink-2);
  border: 1px solid var(--zhiku-border);
  border-radius: 999px;
  padding: 2.5px 9px;
  max-width: 100%;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.tbv-tool :deep(svg) { color: var(--zhiku-ink-3); }
.tbv-tool-none { font-size: 11.5px; color: var(--zhiku-ink-3); }

/* v1.22.0 评测集 */
.tbv-eval-actions { display: flex; flex-wrap: wrap; gap: 8px; }
.tbv-hidden-file { display: none; }
.tbv-eval-btns { display: flex; flex-wrap: wrap; gap: 8px; }
.tbv-btn.is-danger { color: var(--zhiku-state-error); }
.tbv-btn.is-danger:hover { border-color: var(--zhiku-state-error); }
.tbv-btn:disabled { opacity: .55; cursor: not-allowed; }
.tbv-eval-time { font-size: 11px; color: var(--zhiku-ink-3); font-family: var(--zhiku-font-mono); }
.tbv-eval-result { grid-column: 1 / -1; }
.tbv-eval-metrics { display: flex; gap: 28px; }
.tbv-metric { display: flex; flex-direction: column; gap: 2px; }
.tbv-metric-label { font-size: 11.5px; color: var(--zhiku-ink-3); }
.tbv-metric strong { font-size: 20px; font-weight: 600; color: var(--zhiku-brand-mid); }
.tbv-eval-table-wrap { overflow: auto; max-height: 360px; border: 1px solid var(--zhiku-border); border-radius: 10px; }
.tbv-eval-table { width: 100%; border-collapse: collapse; font-size: 12px; }
.tbv-eval-table th, .tbv-eval-table td {
  padding: 7px 10px; text-align: left; border-bottom: 1px solid var(--zhiku-border);
  color: var(--zhiku-ink-2); white-space: nowrap;
}
.tbv-eval-table th { position: sticky; top: 0; background: var(--zhiku-surface-2); font-weight: 600; color: var(--zhiku-ink); }
.tbv-eval-table td:nth-child(2) { white-space: normal; min-width: 220px; }
.tbv-pass { font-family: var(--zhiku-font-mono); font-size: 10.5px; border-radius: 999px; padding: 1.5px 7px; }
.tbv-pass.ok { color: var(--zhiku-state-success); background: rgba(5, 150, 105, .10); }
.tbv-pass.bad { color: var(--zhiku-state-error); background: rgba(220, 38, 38, .08); }
.tbv-dlg-wide { width: 680px; max-height: calc(100vh - 80px); overflow: auto; }
.tbv-eval-two { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.tbv-eval-items-head {
  display: flex; align-items: center; justify-content: space-between;
  font-size: 12.5px; color: var(--zhiku-ink-2); margin: 4px 0 8px;
}
.tbv-eval-items { display: flex; flex-direction: column; gap: 10px; max-height: 46vh; overflow: auto; }
.tbv-eval-item {
  display: flex; flex-direction: column; gap: 6px;
  border: 1px solid var(--zhiku-border); border-radius: 10px; padding: 10px;
}
.tbv-eval-item input[type="text"] {
  border: 1px solid var(--zhiku-border); border-radius: 8px;
  padding: 7px 9px; font-family: inherit; font-size: 12.5px; color: var(--zhiku-ink);
  background: var(--zhiku-card); outline: none;
}
.tbv-eval-item input[type="text"]:focus { border-color: var(--zhiku-brand-mid); }
.tbv-eval-item input[type="text"]:disabled { background: var(--zhiku-surface-2); color: var(--zhiku-ink-3); }
.tbv-eval-item-top { display: flex; align-items: center; gap: 10px; }
.tbv-eval-idx { font-family: var(--zhiku-font-mono); font-size: 11px; color: var(--zhiku-ink-3); }
.tbv-eval-check { display: inline-flex; align-items: center; gap: 5px; font-size: 12px; color: var(--zhiku-ink-2); flex: 1; }

.tbv-empty {
  margin: 40px 0;
  border: 1px dashed var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  padding: 40px 20px;
  text-align: center;
  font-size: 13px;
  color: var(--zhiku-ink-3);
}
</style>
