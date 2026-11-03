<template>
  <!-- 知识库 Wiki v1.7 Stage4（对齐 WeKnora Wiki）：双栏——左页面列表 + 右阅读区
       阅读区底部内嵌知识图谱（自绘 SVG）；admin 可生成 / 重试 / 删除页面 -->
  <div class="wiki-page">
    <PageHeader icon="book-open" title="知识库 Wiki" sub="从知识库文档生成的百科页面与关联图谱">
      <template #actions>
        <button v-if="isAdmin" type="button" class="wiki-gen-btn" @click="openGenerate">
          <AppIcon name="sparkles" :size="14" />
          生成页面
        </button>
      </template>
    </PageHeader>

    <div class="wiki-body">
      <!-- ===== 左栏：页面列表 ===== -->
      <aside class="wiki-side">
        <div class="ws-head"><span class="ws-title">页面 · {{ pages.length }}</span></div>
        <button
          v-for="p in pages" :key="p.id" type="button"
          class="ws-item" :class="{ 'is-active': currentId === p.id }"
          @click="selectPage(p.id)"
        >
          <span class="ws-item-top">
            <span class="ws-item-title">{{ p.title }}</span>
            <span class="ws-badge" :class="'is-' + p.status">{{ statusLabel(p.status) }}</span>
          </span>
          <span class="ws-item-meta">{{ p.links }} 条关联 · {{ shortTime(p.created_at) }}</span>
        </button>
        <div v-if="!pages.length" class="ws-empty">暂无页面，点击右上角「生成页面」创建</div>
      </aside>

      <!-- ===== 右栏：阅读区 + 图谱 ===== -->
      <div class="wiki-main">
        <template v-if="current">
          <div class="wm-head">
            <h2 class="wm-title">{{ current.title }}</h2>
            <div class="wm-meta">
              <span class="wm-badge" :class="'is-' + current.status">{{ statusLabel(current.status) }}</span>
              <span>生成于 {{ shortTime(current.created_at) }}</span>
              <span v-if="current.sources?.length" class="wm-src" :title="current.sources.join('\n')">
                源文档 {{ current.sources.length }} 篇
              </span>
            </div>
            <div v-if="isAdmin" class="wm-acts">
              <a
                v-if="current.status === 'failed'" href="javascript:void(0)"
                class="wm-act" @click="retryPage(current)"
              >重试生成</a>
              <a href="javascript:void(0)" class="wm-act is-del" @click="deletePage(current)">删除</a>
            </div>
          </div>

          <div v-if="current.status === 'failed'" class="wm-error">
            {{ current.error || '生成失败' }}
          </div>
          <div v-else-if="current.status === 'generating'" class="wm-loading">
            <AppIcon name="loader" :size="16" class="wm-spin" />
            正在生成页面内容…
          </div>
          <!-- 阅读区：mini Markdown 渲染 + [[页面标题]] 内部跳转 -->
          <div v-else class="wm-body" @click="onBodyClick" v-html="html"></div>

          <details class="wm-graph" open>
            <summary class="wm-graph-sum">关联图谱</summary>
            <WikiGraph
              :nodes="graphNodes" :edges="graphEdges" :selected-id="currentId"
              @select="selectPage"
            />
            <div v-if="graphNodes.length && !graphEdges.length" class="wm-graph-hint">
              页面间暂无 [[关联]] 连线——将页面删除后重新生成，会按内容相关性自动建立关联
            </div>
          </details>
        </template>
        <div v-else class="wm-placeholder">
          <AppIcon name="book-open" :size="28" />
          <p>从左侧选择一个页面开始阅读</p>
        </div>
      </div>
    </div>

    <!-- ===== 生成对话框 ===== -->
    <div v-if="genOpen" class="gen-mask" @click.self="genOpen = false">
      <div class="gen-card">
        <div class="gen-title">生成 Wiki 页面</div>
        <input v-model="genTitle" type="text" class="gen-input" placeholder="页面标题，如「知识库问答指南」">
        <div class="gen-sub">选择源文档（切片内容将交给模型撰写）</div>
        <div class="gen-docs">
          <label v-for="d in docOptions" :key="d" class="gen-doc">
            <input v-model="genSources" type="checkbox" :value="d">
            <span>{{ fileName(d) }}</span>
          </label>
          <div v-if="!docOptions.length" class="gen-nodocs">暂无已入库文档，请先在「文档管理」上传</div>
        </div>
        <div class="gen-bar">
          <button
            type="button" class="gen-btn is-primary"
            :disabled="!genTitle.trim() || !genSources.length || creating"
            @click="submitGenerate"
          >
            <AppIcon name="sparkles" :size="13" />
            开始生成
          </button>
          <button type="button" class="gen-btn" @click="genOpen = false">取消</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api from '../api/client'
import AppIcon from '../components/AppIcon.vue'
import PageHeader from '../components/PageHeader.vue'
import WikiGraph from '../components/WikiGraph.vue'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const isAdmin = auth.isAdmin

interface WikiPage {
  id: number
  title: string
  slug: string
  status: 'generating' | 'ready' | 'failed'
  sources: string[]
  error?: string
  links?: number
  content_md?: string
  created_at: string
}

const pages = ref<WikiPage[]>([])
const currentId = ref<number | null>(null)
const current = ref<WikiPage | null>(null)
const graphNodes = ref<Array<{ id: number; title: string; status: string }>>([])
const graphEdges = ref<any[]>([])
let pollTimer: number | null = null
// 生成状态迁移探测：generating → ready 时通知 Trae 办公室（巡检宝联动真实生成事件）
const wikiWasGenerating = new Set<number>()

const STATUS_LABELS: Record<string, string> = {
  generating: '生成中',
  ready: '就绪',
  failed: '失败',
}
const statusLabel = (s: string) => STATUS_LABELS[s] || s
const fileName = (s: string) => s.replace(/^.*[\\/]/, '')
const shortTime = (t: string) => (t || '').replace('T', ' ').slice(0, 16)

// ===== mini Markdown 渲染（标题/粗体/行内代码/代码块/列表/[[链接]]），esc 先行防注入 =====
function esc(s: string): string {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}

function renderWiki(md: string): string {
  let s = esc(md)
  const codes: string[] = []
  s = s.replace(/```([\s\S]*?)```/g, (_, c) => {
    codes.push(c.trim())
    return `\u0000${codes.length - 1}\u0000`
  })
  s = s.replace(/^### (.*)$/gm, '<h4>$1</h4>')
  s = s.replace(/^## (.*)$/gm, '<h3>$1</h3>')
  s = s.replace(/^# (.*)$/gm, '<h2>$1</h2>')
  s = s.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
  s = s.replace(/`([^`]+)`/g, '<code class="wk-inline">$1</code>')
  s = s.replace(/\[\[([^\]]+)\]\]/g, '<a class="wk-link" data-title="$1">$1</a>')
  s = s.replace(/(?:^|\n)((?:[-*][ ].*(?:\n|$))+)/g, (_, block: string) =>
    `\n<ul class="wk-ul">${block.trim().split('\n')
      .map((l) => `<li>${l.replace(/^[-*][ ]/, '')}</li>`).join('')}</ul>`)
  s = s.split(/\n{2,}/)
    .map((p) => {
      const t = p.trim()
      if (!t) return ''
      return /^<(h\d|ul|pre)/.test(t) ? t : `<p>${t.replace(/\n/g, '<br>')}</p>`
    })
    .join('')
  return s.replace(/\u0000(\d+)\u0000/g, (_, i) => `<pre class="wk-pre"><code>${codes[Number(i)]}</code></pre>`)
}

const html = computed(() =>
  current.value?.content_md ? renderWiki(current.value.content_md) : '',
)

// [[页面标题]] 点击 → 跳转站内页面
function onBodyClick(e: MouseEvent) {
  const el = (e.target as HTMLElement).closest<HTMLElement>('.wk-link')
  if (!el) return
  const target = pages.value.find((p) => p.title === el.dataset.title)
  if (target) selectPage(target.id)
  else ElMessage.info(`「${el.dataset.title}」页面尚未生成`)
}

// ===== 数据加载 =====
async function load(keepCurrent = true) {
  const [{ data: list }, { data: g }] = await Promise.all([
    api.get('/wiki/pages'),
    api.get('/wiki/graph'),
  ])
  pages.value = list
  for (const p of list) {
    if (p.status === 'ready' && wikiWasGenerating.has(p.id)) {
      wikiWasGenerating.delete(p.id)
      window.dispatchEvent(new CustomEvent('zhiku:wiki-generated', { detail: { title: p.title } }))
    } else if (p.status === 'generating') {
      wikiWasGenerating.add(p.id)
    }
  }
  graphNodes.value = g.nodes
  graphEdges.value = g.edges
  if (keepCurrent && currentId.value != null) {
    const fresh = list.find((p: WikiPage) => p.id === currentId.value)
    if (fresh) current.value = fresh
  }
  // 有生成中页面时轮询；全部收口后停止
  const busy = list.some((p: WikiPage) => p.status === 'generating')
  if (busy && pollTimer == null) {
    pollTimer = window.setInterval(() => void load(), 3000)
  } else if (!busy && pollTimer != null) {
    clearInterval(pollTimer)
    pollTimer = null
  }
}

async function selectPage(id: number) {
  currentId.value = id
  const { data } = await api.get(`/wiki/pages/${id}`)
  current.value = data
}

// ===== 生成 / 重试 / 删除（admin）=====
const genOpen = ref(false)
const genTitle = ref('')
const genSources = ref<string[]>([])
const creating = ref(false)
const docOptions = ref<string[]>([])

async function openGenerate() {
  genTitle.value = ''
  genSources.value = []
  genOpen.value = true
  const { data } = await api.get('/docs')
  docOptions.value = data.map((d: any) => d.source)
}

async function submitGenerate() {
  creating.value = true
  try {
    await api.post('/wiki/generate', {
      title: genTitle.value.trim(), sources: genSources.value,
    })
    genOpen.value = false
    ElMessage.success('已加入生成队列，页面就绪后自动展示')
    await load(false)
  } catch {
    /* 拦截器已提示 */
  } finally {
    creating.value = false
  }
}

async function retryPage(p: WikiPage) {
  await api.post(`/wiki/pages/${p.id}/retry`)
  ElMessage.success('已重新加入生成队列')
  load()
}

async function deletePage(p: WikiPage) {
  try {
    await ElMessageBox.confirm(`删除页面「${p.title}」？`, '删除确认', { type: 'warning' })
  } catch {
    return
  }
  await api.delete(`/wiki/pages/${p.id}`)
  if (currentId.value === p.id) {
    currentId.value = null
    current.value = null
  }
  ElMessage.success('已删除')
  load(false)
}

onMounted(() => void load())
onBeforeUnmount(() => {
  if (pollTimer != null) clearInterval(pollTimer)
})
</script>

<style scoped>
.wiki-page {
  max-width: 1240px;
  margin: 0 auto;
  width: 100%;
  padding: 0 28px 28px;
}
.wiki-gen-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  background: var(--zhiku-brand-mid);
  color: var(--zhiku-primary-foreground);
  font-family: inherit;
  font-size: 13px;
  font-weight: 600;
  border: none;
  padding: 9px 18px;
  border-radius: var(--zhiku-radius-md);
  cursor: pointer;
}
.wiki-gen-btn:hover { background: var(--zhiku-brand-deep); }

.wiki-body {
  display: grid;
  grid-template-columns: 290px 1fr;
  gap: 18px;
  align-items: start;
}
@media (max-width: 960px) { .wiki-body { grid-template-columns: 1fr; } }

/* ---- 左栏列表 ---- */
.wiki-side {
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  box-shadow: var(--zhiku-shadow-1);
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 3px;
  max-height: 72vh;
  overflow-y: auto;
}
.ws-head { padding: 0 4px 8px; }
.ws-title {
  font-size: 11px;
  font-family: var(--zhiku-font-mono);
  color: var(--zhiku-ink-3);
  letter-spacing: .08em;
}
.ws-item {
  display: flex;
  flex-direction: column;
  gap: 3px;
  width: 100%;
  padding: 9px 10px;
  border: none;
  background: transparent;
  border-radius: var(--zhiku-radius-md);
  font-family: inherit;
  text-align: left;
  cursor: pointer;
}
.ws-item:hover { background: var(--zhiku-surface-2); }
.ws-item.is-active { background: var(--zhiku-brand-wash); }
.ws-item-top { display: flex; align-items: center; gap: 7px; min-width: 0; }
.ws-item-title {
  flex: 1;
  min-width: 0;
  font-size: 13px;
  font-weight: 500;
  color: var(--zhiku-ink);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.ws-item.is-active .ws-item-title { color: var(--zhiku-brand-mid); }
.ws-badge {
  flex-shrink: 0;
  font-family: var(--zhiku-font-mono);
  font-size: 9.5px;
  line-height: 1;
  padding: 2px 7px;
  border-radius: 999px;
  background: var(--zhiku-surface-2);
  color: var(--zhiku-ink-2);
}
.ws-badge.is-ready { background: var(--zhiku-brand-wash); color: var(--zhiku-brand-mid); }
.ws-badge.is-failed { background: var(--zhiku-state-error-bg, #fdecea); color: var(--zhiku-state-error); }
.ws-item-meta { font-size: 11px; color: var(--zhiku-ink-3); }
.ws-empty { padding: 28px 10px; text-align: center; font-size: 12.5px; color: var(--zhiku-ink-3); }

/* ---- 右栏阅读区 ---- */
.wiki-main {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.wm-head {
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  box-shadow: var(--zhiku-shadow-1);
  padding: 16px 20px;
}
.wm-title { margin: 0; font-size: 19px; font-weight: 600; color: var(--zhiku-ink); }
.wm-meta {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 7px;
  font-size: 12px;
  color: var(--zhiku-ink-3);
}
.wm-badge {
  font-family: var(--zhiku-font-mono);
  font-size: 10px;
  line-height: 1;
  padding: 3px 8px;
  border-radius: 999px;
  background: var(--zhiku-surface-2);
  color: var(--zhiku-ink-2);
}
.wm-badge.is-ready { background: var(--zhiku-brand-wash); color: var(--zhiku-brand-mid); }
.wm-badge.is-failed { background: var(--zhiku-state-error-bg, #fdecea); color: var(--zhiku-state-error); }
.wm-src { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 320px; }
.wm-acts { display: flex; gap: 12px; margin-top: 8px; }
.wm-act { font-size: 12px; text-decoration: none; color: var(--zhiku-ink-2); }
.wm-act:hover { color: var(--zhiku-brand-mid); }
.wm-act.is-del { color: var(--zhiku-state-error); }
.wm-error {
  padding: 12px 16px;
  background: var(--zhiku-state-error-bg, #fdecea);
  border-radius: var(--zhiku-radius-md);
  font-size: 12.5px;
  color: var(--zhiku-state-error);
  word-break: break-all;
}
.wm-loading {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 20px;
  color: var(--zhiku-ink-3);
  font-size: 13px;
}
.wm-spin { animation: wmSpin 1s linear infinite; }
@keyframes wmSpin { to { transform: rotate(360deg); } }

.wm-body {
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  box-shadow: var(--zhiku-shadow-1);
  padding: 20px 24px;
  font-size: 13.5px;
  line-height: 1.85;
  color: var(--zhiku-ink-2);
}
.wm-body :deep(h2) { margin: 4px 0 10px; font-size: 17px; color: var(--zhiku-ink); }
.wm-body :deep(h3) { margin: 18px 0 8px; font-size: 15px; color: var(--zhiku-ink); }
.wm-body :deep(h4) { margin: 14px 0 6px; font-size: 13.5px; color: var(--zhiku-ink); }
.wm-body :deep(p) { margin: 0 0 10px; }
.wm-body :deep(.wk-ul) { margin: 0 0 12px; padding-left: 20px; }
.wm-body :deep(.wk-ul li) { margin: 3px 0; }
.wm-body :deep(.wk-link) {
  color: var(--zhiku-brand-mid);
  font-weight: 500;
  cursor: pointer;
  text-decoration: none;
  border-bottom: 1px dashed var(--zhiku-brand-mid);
}
.wm-body :deep(.wk-link:hover) { opacity: .8; }
.wm-body :deep(.wk-inline) {
  font-family: var(--zhiku-font-mono);
  font-size: 12px;
  background: var(--zhiku-surface-2);
  border-radius: 5px;
  padding: 1px 5px;
}
.wm-body :deep(.wk-pre) {
  background: var(--zhiku-surface-2);
  border-radius: var(--zhiku-radius-md);
  padding: 12px 14px;
  overflow-x: auto;
  margin: 0 0 12px;
}
.wm-body :deep(.wk-pre code) {
  font-family: var(--zhiku-font-mono);
  font-size: 12px;
  color: var(--zhiku-ink-2);
}

.wm-graph { background: transparent; }
.wm-graph-hint {
  margin-top: 8px;
  font-size: 12px;
  line-height: 1.6;
  color: var(--zhiku-ink-3);
  padding: 8px 12px;
  border: 1px dashed var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  background: var(--zhiku-card);
}
.wm-graph-sum {
  cursor: pointer;
  font-size: 12px;
  font-family: var(--zhiku-font-mono);
  color: var(--zhiku-ink-3);
  letter-spacing: .06em;
  margin-bottom: 8px;
  user-select: none;
}
.wm-placeholder {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding: 80px 20px;
  color: var(--zhiku-ink-3);
  background: var(--zhiku-card);
  border: 1px dashed var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  font-size: 13px;
}

/* ---- 生成对话框 ---- */
.gen-mask {
  position: fixed;
  inset: 0;
  z-index: 3000;
  background: rgba(20, 26, 23, .4);
  display: flex;
  align-items: center;
  justify-content: center;
}
.gen-card {
  width: 440px;
  max-width: calc(100vw - 32px);
  max-height: 80vh;
  overflow-y: auto;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  box-shadow: var(--zhiku-shadow-2);
  padding: 18px;
}
.gen-title { font-size: 14.5px; font-weight: 600; color: var(--zhiku-ink); margin-bottom: 12px; }
.gen-input {
  width: 100%;
  height: 38px;
  padding: 0 12px;
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-md);
  background: var(--zhiku-card);
  font-family: inherit;
  font-size: 13.5px;
  color: var(--zhiku-ink);
  outline: none;
  box-sizing: border-box;
}
.gen-input:focus { border-color: var(--zhiku-ring); }
.gen-sub { margin: 12px 0 8px; font-size: 12px; color: var(--zhiku-ink-3); }
.gen-docs {
  display: flex;
  flex-direction: column;
  gap: 4px;
  max-height: 200px;
  overflow-y: auto;
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-md);
  padding: 8px;
}
.gen-doc {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12.5px;
  color: var(--zhiku-ink-2);
  cursor: pointer;
  padding: 3px 4px;
  border-radius: 5px;
}
.gen-doc:hover { background: var(--zhiku-surface-2); }
.gen-doc span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.gen-doc input { accent-color: var(--zhiku-brand-mid); }
.gen-nodocs { padding: 14px; text-align: center; font-size: 12px; color: var(--zhiku-ink-3); }
.gen-bar { display: flex; gap: 8px; margin-top: 14px; }
.gen-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  border: 1px solid var(--zhiku-border);
  background: var(--zhiku-card);
  border-radius: var(--zhiku-radius-md);
  padding: 8px 14px;
  font-family: inherit;
  font-size: 12.5px;
  color: var(--zhiku-ink-2);
  cursor: pointer;
}
.gen-btn:hover { border-color: var(--zhiku-brand-mid); color: var(--zhiku-brand-mid); }
.gen-btn.is-primary {
  background: var(--zhiku-brand-mid);
  border-color: var(--zhiku-brand-mid);
  color: var(--zhiku-primary-foreground);
}
.gen-btn.is-primary:hover { background: var(--zhiku-brand-deep); }
.gen-btn:disabled { opacity: .55; cursor: not-allowed; }
</style>
