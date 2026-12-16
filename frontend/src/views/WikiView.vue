<template>
  <!-- 知识库 Wiki v1.7 Stage4（对齐 WeKnora Wiki）：双栏——左页面列表 + 右阅读区
       阅读区底部内嵌知识图谱（自绘 SVG）；admin 可生成 / 重试 / 删除页面 -->
  <div class="wiki-page">
    <PageHeader icon="book-open" title="知识库 Wiki" sub="基于源文档生成的页面与关联图谱">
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
          :aria-current="currentId === p.id ? 'page' : undefined"
          @click="selectPage(p.id)"
        >
          <span class="ws-item-top">
            <span class="ws-item-title">{{ p.title }}</span>
            <span class="ws-badge" :class="'is-' + p.status">{{ statusLabel(p.status) }}</span>
          </span>
          <span class="ws-item-meta">{{ p.links }} 条关联 · {{ shortTime(p.created_at) }}</span>
        </button>
        <div v-if="loadingList" class="ws-empty" role="status">正在加载页面…</div>
        <div v-else-if="listError" class="ws-empty">
          <p role="status">页面列表加载失败</p>
          <el-button @click="load">重试</el-button>
        </div>
        <div v-else-if="!pages.length" class="ws-empty">
          {{ isAdmin ? '暂无页面，可选择源文档生成' : '暂无可阅读的 Wiki 页面' }}
        </div>
      </aside>

      <!-- ===== 右栏：阅读区 + 图谱 ===== -->
      <div class="wiki-main">
        <div v-if="detailLoading" class="wm-loading" role="status">正在加载正文…</div>
        <div v-else-if="detailError" class="wm-error">
          <p role="status">页面加载失败</p>
          <el-button @click="loadDetail(currentId)">重试</el-button>
        </div>
        <template v-else-if="current">
          <div class="wm-head">
            <h2 ref="articleHeading" class="wm-title" tabindex="-1">{{ current.title }}</h2>
            <div class="wm-meta">
              <span class="wm-badge" :class="'is-' + current.status">{{ statusLabel(current.status) }}</span>
              <span>生成于 {{ shortTime(current.created_at) }}</span>
              <span v-if="current.status === 'ready'">{{ generationLabel(current.generation_mode) }}</span>
            </div>
            <div v-if="isAdmin" class="wm-acts">
              <button
                v-if="current.status !== 'generating'" type="button" class="wm-act"
                :disabled="retrying" @click="retryPage(current)"
              >{{ retrying ? '正在提交…' : (current.status === 'failed' ? '重试生成' : '重新生成') }}</button>
              <button type="button" class="wm-act is-del" @click="deletePage(current)">删除</button>
            </div>
            <details v-if="current.sources.length" class="wm-sources">
              <summary>源文档（{{ current.sources.length }}）</summary>
              <ul><li v-for="source in current.sources" :key="source" :title="source">{{ fileName(source) }}</li></ul>
            </details>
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

          <details v-if="graphNodes.length" class="wm-graph" @toggle="graphOpen = ($event.currentTarget as HTMLDetailsElement).open">
            <summary class="wm-graph-sum">关联图谱</summary>
            <WikiGraph
              v-if="graphOpen"
              :nodes="graphNodes" :edges="graphEdges" :selected-id="currentId"
              @select="selectPage"
            />
            <div v-if="graphNodes.length && !graphEdges.length" class="wm-graph-hint">
              当前可见页面之间暂无已建立的关联
            </div>
          </details>
        </template>
        <div v-else-if="!loadingList && !listError" class="wm-placeholder">
          <AppIcon name="book-open" :size="28" />
          <p>{{ route.query.page ? '该页面不存在或当前账号无法访问' : '选择一个页面开始阅读' }}</p>
        </div>
      </div>
    </div>

    <!-- ===== 生成对话框 ===== -->
    <el-dialog v-model="genOpen" title="生成 Wiki 页面" width="min(480px, calc(100vw - 32px))">
      <form @submit.prevent="submitGenerate">
        <input v-model="genTitle" type="text" class="gen-input" aria-label="页面标题" placeholder="如「知识库问答指南」">
        <div class="gen-sub">选择源文档（切片内容将交给模型撰写）</div>
        <div v-if="docLoading" class="gen-nodocs" role="status">正在加载已入库文档…</div>
        <div v-else-if="docError" class="gen-nodocs">
          <span role="status">文档加载失败</span>
          <el-button @click="loadDocOptions">重试</el-button>
        </div>
        <div v-else class="gen-docs">
          <label v-for="d in docOptions" :key="d" class="gen-doc">
            <input v-model="genSources" type="checkbox" :value="d">
            <span>{{ fileName(d) }}</span>
          </label>
          <div v-if="!docOptions.length" class="gen-nodocs">暂无已入库文档，请先在「文档管理」上传</div>
        </div>
        <div class="gen-bar">
          <button
            type="submit" class="gen-btn is-primary"
            :disabled="!genTitle.trim() || !genSources.length || creating"
          >
            <AppIcon name="sparkles" :size="13" />
            开始生成
          </button>
          <button type="button" class="gen-btn" @click="genOpen = false">取消</button>
        </div>
      </form>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useRoute, useRouter } from 'vue-router'
import api from '../api/client'
import AppIcon from '../components/AppIcon.vue'
import PageHeader from '../components/PageHeader.vue'
import WikiGraph from '../components/WikiGraph.vue'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const isAdmin = auth.isAdmin
const route = useRoute()
const router = useRouter()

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
  generation_mode?: 'online' | 'offline' | 'unknown'
}

const pages = ref<WikiPage[]>([])
const selected = computed(() => {
  const requested = route.query.page
  if (typeof requested === 'string') return pages.value.find((p) => String(p.id) === requested)
  return pages.value.find((p) => p.status === 'ready') ?? pages.value[0]
})
const currentId = computed(() => selected.value?.id ?? null)
const current = ref<WikiPage | null>(null)
const graphNodes = ref<Array<{ id: number; title: string; status: string }>>([])
const graphEdges = ref<Array<{ id: number; src_page_id: number; dst_page_id: number; label?: string }>>([])
const graphOpen = ref(false)
const articleHeading = ref<HTMLElement | null>(null)
const loadingList = ref(true)
const listError = ref(false)
const detailLoading = ref(false)
const detailError = ref(false)
let listVersion = 0
let detailVersion = 0
let scrollTarget: number | null = null
let pollTimer: number | null = null
// 生成状态迁移探测：generating → ready 时通知 Trae 办公室（巡检宝联动真实生成事件）
const wikiWasGenerating = new Set<number>()

const STATUS_LABELS: Record<string, string> = {
  generating: '生成中',
  ready: '就绪',
  failed: '失败',
}
const statusLabel = (s: string) => STATUS_LABELS[s] || s
function generationLabel(mode?: string) {
  if (mode === 'online') return '模型根据源文档生成'
  if (mode === 'offline') return '离线原文摘录'
  return '旧页面，生成方式未记录'
}
const fileName = (s: string) => s.replace(/^.*[\\/]/, '')
const shortTime = (t: string) => (t || '').replace('T', ' ').slice(0, 16)

// ===== mini Markdown 渲染（标题/粗体/行内代码/代码块/列表/[[链接]]），esc 先行防注入 =====
function esc(s: string): string {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}

function renderWiki(md: string): string {
  let s = esc(md)
  const codeHtml: string[] = []
  s = s.replace(/```([\s\S]*?)```/g, (_, c) => {
    codeHtml.push(`<pre class="wk-pre"><code>${c.trim()}</code></pre>`)
    return `\u0000${codeHtml.length - 1}\u0000`
  })
  s = s.replace(/`([^`\n]+)`/g, (_, c) => {
    codeHtml.push(`<code class="wk-inline">${c}</code>`)
    return `\u0000${codeHtml.length - 1}\u0000`
  })
  s = s.replace(/^### (.*)$/gm, '<h4>$1</h4>')
  s = s.replace(/^## (.*)$/gm, '<h3>$1</h3>')
  s = s.replace(/^# (.*)$/gm, '<h2>$1</h2>')
  s = s.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
  s = s.replace(/\[\[([^\]\r\n]+)\]\]/g, (_, caption: string) => {
    const id = relatedTitles.value.get(caption.trim())
    return id == null ? caption : `<a class="wk-link" href="?page=${id}" data-page="${id}">${caption}</a>`
  })
  s = s.replace(/(?:^|\n)((?:[-*][ ].*(?:\n|$))+)/g, (_, block: string) =>
    `\n<ul class="wk-ul">${block.trim().split('\n')
      .map((l) => `<li>${l.replace(/^[-*][ ]/, '')}</li>`).join('')}</ul>`)
  s = s.split(/\n{2,}/)
    .map((p) => {
      const t = p.trim()
      if (!t) return ''
      const blockCode = /^\u0000(\d+)\u0000$/.exec(t)
      return /^<(h\d|ul|pre)/.test(t) || (blockCode && codeHtml[Number(blockCode[1])]?.startsWith('<pre'))
        ? t : `<p>${t.replace(/\n/g, '<br>')}</p>`
    })
    .join('')
  return s.replace(/\u0000(\d+)\u0000/g, (_, i) => codeHtml[Number(i)] || '')
}

const relatedTitles = computed(() => {
  const targets = new Set(graphEdges.value
    .filter((edge) => edge.src_page_id === currentId.value).map((edge) => edge.dst_page_id))
  return new Map(pages.value
    .filter((page) => page.status === 'ready' && targets.has(page.id))
    .map((page) => [esc(page.title), page.id]))
})

const html = computed(() =>
  current.value?.content_md ? renderWiki(current.value.content_md.replace(/^# [^\r\n]+\r?\n+/, '')) : '',
)

// [[页面标题]] 点击 → 跳转站内页面
function onBodyClick(e: MouseEvent) {
  const link = (e.target as HTMLElement).closest<HTMLElement>('.wk-link')
  if (!link || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
  e.preventDefault()
  selectPage(Number(link.dataset.page))
}

// ===== 数据加载 =====
async function load() {
  const version = ++listVersion
  if (pollTimer != null) clearTimeout(pollTimer)
  pollTimer = null
  const [listResponse, graphResponse] = await Promise.allSettled([
    api.get<WikiPage[]>('/wiki/pages'),
    api.get<{ nodes: typeof graphNodes.value; edges: typeof graphEdges.value }>('/wiki/graph'),
  ])
  if (version !== listVersion) return
  loadingList.value = false
  listError.value = listResponse.status === 'rejected'
  if (listResponse.status === 'rejected') return
  const list = listResponse.value.data
  pages.value = list
  for (const p of list) {
    if (p.status === 'ready' && wikiWasGenerating.has(p.id)) {
      wikiWasGenerating.delete(p.id)
      window.dispatchEvent(new CustomEvent('zhiku:wiki-generated', { detail: { title: p.title } }))
    } else if (p.status === 'generating') {
      wikiWasGenerating.add(p.id)
    } else {
      wikiWasGenerating.delete(p.id)
    }
  }
  graphNodes.value = graphResponse.status === 'fulfilled' ? graphResponse.value.data.nodes : []
  graphEdges.value = graphResponse.status === 'fulfilled' ? graphResponse.value.data.edges : []
  // 有生成中页面时轮询；全部收口后停止
  const busy = list.some((p: WikiPage) => p.status === 'generating')
  if (busy) pollTimer = window.setTimeout(() => void load(), 3000)
}

function selectPage(id: number) {
  if (!pages.value.some((p) => p.id === id)) return
  if (currentId.value === id && current.value) {
    articleHeading.value?.focus()
    return
  }
  scrollTarget = id
  void router.push({ name: 'wiki', query: { page: id } })
}

async function loadDetail(id: number | null) {
  const version = ++detailVersion
  detailError.value = false
  detailLoading.value = id != null
  current.value = null
  if (id == null) return
  try {
    const { data } = await api.get<WikiPage>(`/wiki/pages/${id}`)
    if (version !== detailVersion) return
    current.value = data
  } catch {
    if (version === detailVersion) detailError.value = true
  } finally {
    if (version === detailVersion) {
      detailLoading.value = false
      if (scrollTarget === id) {
        scrollTarget = null
        void nextTick(() => articleHeading.value?.focus())
      }
    }
  }
}

watch([currentId, () => selected.value?.status], ([id]) => void loadDetail(id), { immediate: true })

// ===== 生成 / 重试 / 删除（admin）=====
const genOpen = ref(false)
const genTitle = ref('')
const genSources = ref<string[]>([])
const creating = ref(false)
const retrying = ref(false)
const docOptions = ref<string[]>([])
const docLoading = ref(false)
const docError = ref(false)

function openGenerate() {
  genTitle.value = ''
  genSources.value = []
  genOpen.value = true
  void loadDocOptions()
}

async function loadDocOptions() {
  docLoading.value = true
  docError.value = false
  try {
    const { data } = await api.get<Array<{ source: string; status: string }>>('/docs')
    docOptions.value = data.filter((d) => d.status === 'indexed').map((d) => d.source)
  } catch {
    docError.value = true
  } finally {
    docLoading.value = false
  }
}

async function submitGenerate() {
  if (creating.value || !genTitle.value.trim() || !genSources.value.length) return
  creating.value = true
  try {
    const { data } = await api.post<WikiPage>('/wiki/generate', {
      title: genTitle.value.trim(), sources: genSources.value,
    })
    genOpen.value = false
    pages.value = [data, ...pages.value]
    wikiWasGenerating.add(data.id)
    selectPage(data.id)
    ElMessage.success('已提交生成')
    await load()
  } catch {
    /* 拦截器已提示 */
  } finally {
    creating.value = false
  }
}

async function retryPage(p: WikiPage) {
  if (retrying.value) return
  retrying.value = true
  try {
    await api.post(`/wiki/pages/${p.id}/retry`)
    wikiWasGenerating.add(p.id)
    pages.value = pages.value.map((row) => row.id === p.id ? { ...row, status: 'generating' } : row)
    await load()
  } catch {
    /* 拦截器已提示 */
  } finally {
    retrying.value = false
  }
}

async function deletePage(p: WikiPage) {
  try {
    await ElMessageBox.confirm(`删除页面「${p.title}」？`, '删除确认', { type: 'warning' })
  } catch {
    return
  }
  try {
    await api.delete(`/wiki/pages/${p.id}`)
    if (currentId.value === p.id) await router.replace({ name: 'wiki' })
    pages.value = pages.value.filter((row) => row.id !== p.id)
    ElMessage.success('已删除')
    await load()
  } catch {
    /* 拦截器已提示 */
  }
}

onMounted(() => void load())
onBeforeUnmount(() => {
  listVersion++
  detailVersion++
  if (pollTimer != null) clearTimeout(pollTimer)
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
  grid-template-columns: minmax(180px, 235px) minmax(0, 1fr);
  gap: 18px;
  align-items: start;
}
@media (max-width: 960px) { .wiki-body { grid-template-columns: 1fr; } }

/* ---- 左栏列表 ---- */
.wiki-side {
  position: sticky;
  top: 12px;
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
@media (max-width: 960px) { .wiki-side { position: static; max-height: 36vh; } }
@media (max-width: 640px) { .wiki-page { padding-inline: 12px; } }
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
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  margin-top: 7px;
  font-size: 12px;
  color: var(--zhiku-ink-2);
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
.wm-sources { margin-top: 12px; font-size: 12px; color: var(--zhiku-ink-2); overflow-wrap: anywhere; }
.wm-sources summary { cursor: pointer; }
.wm-sources ul { padding-inline-start: 20px; margin-bottom: 0; }
.wm-acts { display: flex; gap: 12px; margin-top: 8px; }
.wm-act { font: inherit; font-size: 12px; color: var(--zhiku-brand-mid); background: transparent; border: 0; padding: 4px 0; cursor: pointer; }
.wm-act:disabled { color: var(--zhiku-ink-2); cursor: default; }
.wm-act:focus-visible, .ws-item:focus-visible, .wm-sources summary:focus-visible {
  outline: 2px solid var(--zhiku-ring);
  outline-offset: 2px;
}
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
  overflow-wrap: anywhere;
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
