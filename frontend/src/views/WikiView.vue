<template>
  <!-- 知识库 Wiki v1.7 Stage4（对齐 WeKnora Wiki）：双栏——左页面列表 + 右阅读区
       阅读区底部内嵌知识图谱（自绘 SVG）；admin 可生成 / 重试 / 删除页面 -->
  <div class="wiki-page">
    <PageHeader icon="book-open" title="知识库 Wiki" sub="按主题阅读从知识库资料整理出的文章">
      <template #actions>
        <el-button v-if="isAdmin && pages.length" type="primary" @click="openGenerate">
          生成页面
        </el-button>
      </template>
    </PageHeader>

    <section v-if="!pages.length" class="wiki-state" aria-labelledby="wiki-state-title">
      <div class="wiki-state-icon" aria-hidden="true"><AppIcon name="book-open" :size="22" /></div>
      <div v-if="loadingList" role="status">
        <h2 id="wiki-state-title">正在加载 Wiki…</h2>
      </div>
      <div v-else-if="listError">
        <h2 id="wiki-state-title">Wiki 加载失败</h2>
        <p>请重试加载页面列表。</p>
        <el-button @click="load">重试</el-button>
      </div>
      <div v-else>
        <h2 id="wiki-state-title">{{ isAdmin ? '生成第一篇 Wiki' : '暂无可阅读的 Wiki' }}</h2>
        <p v-if="isAdmin">从已入库文档生成主题文章。页面生成完成后，所有来源均已发布时，员工即可阅读。</p>
        <p v-else>管理员从已入库文档生成页面后，页面的所有来源都已发布时，你就能在这里阅读。现在也可以直接查找原文。</p>
        <div class="wiki-actions">
          <template v-if="isAdmin">
            <el-button type="primary" @click="openGenerate">选择文档生成</el-button>
            <router-link :to="{ name: 'admin-spaces' }">知识库发布</router-link>
          </template>
          <template v-else>
            <router-link class="wiki-link-btn" :to="{ name: 'kb-overview' }">浏览知识库</router-link>
            <router-link :to="{ name: 'knowledge-search' }">搜索资料</router-link>
          </template>
        </div>
      </div>
    </section>
    <div v-else class="wiki-body">
      <!-- ===== 左栏：页面列表 ===== -->
      <aside class="wiki-side" aria-label="Wiki 目录">
        <div class="ws-head">
          <h2>页面目录</h2>
          <span>{{ pages.length }} 篇</span>
        </div>
        <el-input v-if="pages.length > 1" v-model="titleFilter" clearable
          placeholder="筛选页面标题" aria-label="筛选页面标题" />
        <div v-if="listError" class="ws-empty">
          <span role="status">目录更新失败</span>
          <el-button text @click="load">重试</el-button>
        </div>
        <div class="ws-list">
        <button
          v-for="p in filteredPages" :key="p.id" type="button"
          class="ws-item" :class="{ 'is-active': currentId === p.id }"
          :aria-current="currentId === p.id ? 'page' : undefined"
          @click="selectPage(p.id)"
        >
          <span class="ws-item-top">
            <span class="ws-item-title" :title="p.title">{{ p.title }}</span>
            <span v-if="p.status !== 'ready'" class="wm-badge" :class="'is-' + p.status">{{ statusLabel(p.status) }}</span>
          </span>
          <span class="ws-item-meta">{{ p.sources.length }} 份来源<span v-if="p.links"> · {{ p.links }} 篇关联</span></span>
        </button>
        <p v-if="!filteredPages.length" class="ws-empty" role="status">没有匹配的页面</p>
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
          <article class="wm-reader">
          <header class="wm-head">
            <h2 ref="articleHeading" class="wm-title" tabindex="-1">{{ current.title }}</h2>
            <div class="wm-meta">
              <span>生成于 {{ shortTime(current.created_at) }}</span>
              <span v-if="current.status === 'ready'">{{ generationLabel(current.generation_mode) }}</span>
            </div>
            <div v-if="isAdmin && current.status === 'ready'" class="wm-visibility">
              <span class="wm-badge" :class="{ 'is-ready': current.employee_visible }">
                {{ current.employee_visible ? '员工可阅读' : '仅管理员可阅读' }}
              </span>
              <router-link v-if="current.employee_visible === false" :to="{ name: 'admin-spaces' }">
                检查来源发布状态
              </router-link>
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
          </header>

          <div v-if="current.status === 'failed'" class="wm-error" role="status">
            {{ current.error || '生成失败' }}
          </div>
          <div v-else-if="current.status === 'generating'" class="wm-loading" role="status">
            <AppIcon name="loader" :size="16" class="wm-spin" />
            正在生成页面内容…
          </div>
          <!-- 阅读区：mini Markdown 渲染 + [[页面标题]] 内部跳转 -->
          <div v-else class="wm-body" @click="onBodyClick" v-html="html"></div>
          </article>

          <section v-if="relatedPages.length" class="wm-related" aria-label="关联页面">
            <h3>关联页面</h3>
            <ul>
              <li v-for="page in relatedPages" :key="page.id">
                <router-link :to="{ name: 'wiki', query: { page: page.id } }" @click="focusAfterNavigation(page.id)">
                  {{ page.title }}
                </router-link>
              </li>
            </ul>
          </section>
          <details v-if="relatedPages.length" class="wm-graph" @toggle="graphOpen = ($event.currentTarget as HTMLDetailsElement).open">
            <summary>查看关联图谱</summary>
            <WikiGraph
              v-if="graphOpen"
              :nodes="articleNodes" :edges="articleEdges" :selected-id="currentId"
              @select="selectPage"
            />
          </details>
        </template>
        <div v-else-if="!loadingList && !listError" class="wm-placeholder">
          <p>该页面无法查看，请从目录中选择其他页面。</p>
          <el-button @click="router.replace({ name: 'wiki' })">打开首篇页面</el-button>
        </div>
      </div>
    </div>

    <!-- ===== 生成对话框 ===== -->
    <el-dialog v-model="genOpen" title="生成 Wiki 页面" width="min(480px, calc(100vw - 32px))">
      <form @submit.prevent="submitGenerate">
        <label for="wiki-new-title" class="gen-label">页面标题</label>
        <input id="wiki-new-title" v-model="genTitle" type="text" class="gen-input" placeholder="如「知识库问答指南」">
        <div class="gen-sub">选择源文档。页面生成后，全部来源均已发布时员工可见。</div>
        <div v-if="docLoading" class="gen-nodocs" role="status">正在加载已入库文档…</div>
        <div v-else-if="docError" class="gen-nodocs">
          <span role="status">文档加载失败</span>
          <el-button @click="loadDocOptions">重试</el-button>
        </div>
        <template v-else>
          <div v-if="docOptions.length">
            <el-input v-model="docFilter" class="gen-filter" clearable placeholder="按文件名或路径筛选" aria-label="筛选源文档" />
            <div class="gen-docs">
              <label v-for="d in filteredDocOptions" :key="d" class="gen-doc" :title="d">
                <input v-model="genSources" type="checkbox" :value="d">
                <span>{{ d }}</span>
              </label>
              <p v-if="!filteredDocOptions.length" class="ws-empty" role="status">没有匹配的源文档</p>
            </div>
          </div>
          <div v-else class="gen-nodocs">
            暂无已入库文档。
            <router-link :to="{ name: 'admin-docs' }">前往文档管理</router-link>
          </div>
        </template>
        <div class="gen-bar">
          <button
            type="submit" class="gen-btn is-primary"
            :disabled="!genTitle.trim() || !genSources.length || creating"
          >
            <AppIcon name="sparkles" :size="13" />
            {{ creating ? '正在提交…' : `生成页面（${genSources.length} 份来源）` }}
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
const isAdmin = computed(() => auth.isAdmin)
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
  employee_visible?: boolean
}

const pages = ref<WikiPage[]>([])
const titleFilter = ref('')
const filteredPages = computed(() => {
  const query = titleFilter.value.trim().toLocaleLowerCase()
  return pages.value.filter((page) => page.title.toLocaleLowerCase().includes(query))
})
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
const relatedIds = computed(() => {
  const id = currentId.value
  return new Set(graphEdges.value.flatMap((edge) => {
    if (edge.src_page_id === id) return [edge.dst_page_id]
    if (edge.dst_page_id === id) return [edge.src_page_id]
    return []
  }))
})
const relatedPages = computed(() => pages.value.filter(
  (page) => page.id !== currentId.value && page.status === 'ready' && relatedIds.value.has(page.id),
))
const articleNodes = computed(() => graphNodes.value.filter(
  (node) => node.id === currentId.value || relatedIds.value.has(node.id),
))
const articleEdges = computed(() => graphEdges.value.filter(
  (edge) => edge.src_page_id === currentId.value || edge.dst_page_id === currentId.value,
))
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
  if (!pages.value.length) loadingList.value = true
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

function focusAfterNavigation(id: number) {
  scrollTarget = id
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
const docFilter = ref('')
const filteredDocOptions = computed(() => {
  const query = docFilter.value.trim().toLocaleLowerCase()
  return docOptions.value.filter((source) => source.toLocaleLowerCase().includes(query))
})
const docLoading = ref(false)
const docError = ref(false)

function openGenerate() {
  genTitle.value = ''
  genSources.value = []
  docFilter.value = ''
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
.wiki-body {
  display: grid;
  grid-template-columns: minmax(190px, 250px) minmax(0, 1fr);
  gap: 16px;
  align-items: start;
}
@media (max-width: 960px) { .wiki-body { grid-template-columns: 1fr; } }

.wiki-state, .wiki-side, .wm-reader, .wm-related, .wm-placeholder, .wm-graph {
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-md);
  box-shadow: var(--zhiku-shadow-1);
}
.wiki-state {
  display: flex;
  align-items: flex-start;
  gap: 16px;
  max-width: 660px;
  padding: clamp(16px, 3vw, 32px);
}
.wiki-state-icon {
  display: grid;
  place-items: center;
  flex: none;
  width: 40px;
  height: 40px;
  background: var(--zhiku-brand-wash);
  color: var(--zhiku-brand-mid);
  border-radius: var(--zhiku-radius-md);
}
.wiki-state h2, .ws-head h2, .wm-related h3 { margin: 0; color: var(--zhiku-ink); font-weight: 600; }
.wiki-state h2 { font-size: 16px; line-height: 24px; }
.wiki-state p { margin: 6px 0 16px; line-height: 1.65; color: var(--zhiku-ink-2); }
.wiki-actions { display: flex; align-items: center; gap: 8px 16px; flex-wrap: wrap; }
.wiki-actions a, .wm-visibility a, .wm-related a, .gen-nodocs a {
  color: var(--zhiku-brand-mid);
  text-underline-offset: 3px;
}
.wiki-actions a:hover, .wm-visibility a:hover, .wm-related a:hover, .gen-nodocs a:hover {
  color: var(--zhiku-ink);
}
.wiki-actions .wiki-link-btn {
  padding: 7px 12px;
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-md);
  text-decoration: none;
  font-weight: 500;
}
.wiki-link-btn:hover { background: var(--zhiku-brand-wash); }

/* ---- 左栏列表 ---- */
.wiki-side {
  position: sticky;
  top: 12px;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  max-height: 72vh;
}
.ws-list {
  display: grid;
  gap: 4px;
  padding: 2px;
  min-height: 0;
  overflow-y: auto;
}
@media (max-width: 960px) { .wiki-side { position: static; max-height: 36vh; } }
@media (max-width: 640px) {
  .wiki-page { padding-inline: 12px; }
  .wiki-state { gap: 12px; }
}
.ws-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding-inline: 2px; }
.ws-head h2, .wm-related h3 { font-size: 14px; line-height: 22px; }
.ws-head span, .ws-item-meta { font-size: 12px; color: var(--zhiku-ink-2); }
.ws-item {
  display: flex;
  flex-direction: column;
  gap: 3px;
  width: 100%;
  padding: 9px 10px;
  border: 1px solid transparent;
  background: transparent;
  border-radius: var(--zhiku-radius-md);
  font-family: inherit;
  text-align: left;
  cursor: pointer;
}
.ws-item:hover { background: var(--zhiku-surface-2); }
.ws-item.is-active { background: var(--zhiku-brand-wash); border-color: var(--zhiku-brand-wash); }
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
.ws-empty { margin: 0; padding: 10px 6px; font-size: 12px; color: var(--zhiku-ink-2); }

/* ---- 右栏阅读区 ---- */
.wiki-main {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.wm-reader { min-width: 0; padding: clamp(16px, 3vw, 28px); }
.wm-head { padding-bottom: 16px; border-bottom: 1px solid var(--zhiku-border); }
.wm-title { margin: 0; overflow-wrap: anywhere; font-size: 20px; font-weight: 600; color: var(--zhiku-ink); }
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
  flex: none;
  font-size: 12px;
  line-height: 18px;
  padding: 1px 6px;
  border-radius: var(--zhiku-radius-sm);
  background: var(--zhiku-surface-2);
  color: var(--zhiku-ink-2);
}
.wm-badge.is-ready { background: var(--zhiku-brand-wash); color: var(--zhiku-brand-mid); }
.wm-badge.is-failed { color: var(--zhiku-state-error); }
.wm-visibility { display: flex; flex-wrap: wrap; gap: 6px 12px; align-items: center; margin-top: 10px; font-size: 12px; }
.wm-sources { margin-top: 12px; font-size: 12px; color: var(--zhiku-ink-2); overflow-wrap: anywhere; }
.wm-sources summary { cursor: pointer; }
.wm-sources ul { padding-inline-start: 20px; margin-bottom: 0; }
.wm-acts { display: flex; gap: 12px; margin-top: 8px; }
.wm-act { font: inherit; font-size: 12px; color: var(--zhiku-brand-mid); background: transparent; border: 0; padding: 4px 0; cursor: pointer; }
.wm-act:disabled { color: var(--zhiku-ink-2); cursor: default; }
.wm-act:focus-visible, .ws-item:focus-visible, .wiki-page a:focus-visible,
.wm-sources summary:focus-visible, .wm-graph summary:focus-visible {
  outline: 2px solid var(--zhiku-ring);
  outline-offset: 2px;
}
.wm-act:hover { color: var(--zhiku-brand-mid); }
.wm-act.is-del { color: var(--zhiku-state-error); }
.wm-error {
  padding: 12px 16px;
  background: var(--zhiku-card);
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
  color: var(--zhiku-ink-2);
  font-size: 13px;
}
.wm-spin { animation: wmSpin 1s linear infinite; }
@keyframes wmSpin { to { transform: rotate(360deg); } }

.wm-body {
  overflow-wrap: anywhere;
  max-width: 76ch;
  padding-top: 16px;
  font-size: 14px;
  line-height: 1.85;
  color: var(--zhiku-ink);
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

.wm-related, .wm-graph, .wm-placeholder { padding: 12px 16px; font-size: 14px; color: var(--zhiku-ink-2); }
.wm-related ul { display: grid; gap: 6px; padding-inline-start: 20px; margin: 8px 0 0; }
.wm-graph summary { cursor: pointer; }
.wm-graph[open] summary { margin-bottom: 12px; }
.wm-placeholder p { margin: 0 0 10px; }

/* ---- 生成对话框 ---- */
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
.gen-label { display: block; margin-bottom: 6px; font-size: 14px; color: var(--zhiku-ink); }
.gen-filter { margin-bottom: 8px; }
.gen-sub { margin: 12px 0 8px; font-size: 12px; color: var(--zhiku-ink-2); }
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
.gen-nodocs { padding: 14px; text-align: center; font-size: 12px; color: var(--zhiku-ink-2); }
.gen-bar { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 14px; }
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
