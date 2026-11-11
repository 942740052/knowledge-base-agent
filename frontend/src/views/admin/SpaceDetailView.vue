<template>
  <!-- 发布区详情 v1.41.0：已发布 / 未发布文档的发布管理（列表 / 上传 / 发布与转草稿 / 详情 / 下载） -->
  <div class="sd-page">
    <PageHeader
      :icon="key === 'shared' ? 'folder-open' : 'folder'"
      :title="space?.name || '知识库发布区'"
      :sub="space?.desc || '同一向量库的已发布 / 未发布状态视图'"
    >
      <template #actions>
        <button type="button" class="sd-btn is-ghost" @click="router.push('/admin/spaces')">
          ← 返回发布区
        </button>
        <button type="button" class="sd-btn is-primary" :disabled="uploading" @click="pickFile">
          <AppIcon name="upload" :size="14" />
          <span>{{ uploading ? '入库中…' : '上传到此区' }}</span>
        </button>
        <input
          ref="fileInput" type="file" class="sd-file" accept=".md,.txt,.pdf,.docx"
          @change="onUpload"
        >
      </template>
    </PageHeader>

    <!-- 统计带 -->
    <div class="sd-stats">
      <div class="sd-stat">
        <span class="sd-stat-n">{{ rows.length }}</span><span class="sd-stat-l">文档</span>
      </div>
      <div class="sd-stat">
        <span class="sd-stat-n">{{ chunkTotal }}</span><span class="sd-stat-l">内容块</span>
      </div>
      <div class="sd-stat">
        <span class="sd-stat-n">{{ sectionTotal }}</span><span class="sd-stat-l">内容节</span>
      </div>
      <div class="sd-stat is-wide">
        <span class="sd-stat-n is-sm">{{ updatedAt || '暂无索引' }}</span>
        <span class="sd-stat-l">最近索引时间</span>
      </div>
    </div>

    <div class="sd-body">
      <div class="sd-main">
        <div class="sd-toolbar">
          <div class="sd-search">
            <AppIcon name="search" :size="14" class="sd-search-ic" />
            <input v-model="search" type="text" placeholder="搜索文件名…">
          </div>
          <div class="sd-seg" role="group" aria-label="类型筛选">
            <button
              v-for="t in EXT_FILTERS" :key="t" type="button"
              :class="['sd-seg-item', { 'is-active': extFilter === t }]"
              @click="extFilter = t"
            >{{ t }}</button>
          </div>
        </div>

        <div class="sd-table">
          <div class="sd-thead">
            <div>文件名</div>
            <div>内容节</div>
            <div>切块</div>
            <div>授权</div>
            <div class="sd-col-action">操作</div>
          </div>
          <div
            v-for="r in filtered" :key="r.source"
            class="sd-row" :class="{ 'is-active': detail?.source === r.source }"
            @click="openDetail(r)"
          >
            <div class="sd-file" :title="r.source">
              <AppIcon name="file-text" :size="14" class="sd-file-ic" />
              <span>{{ r.name }}</span>
            </div>
            <div class="sd-cell">{{ r.section_count }}</div>
            <div class="sd-cell is-mono">{{ r.chunks }}</div>
            <div>
              <span class="sd-badge" :class="r.visible ? 'is-on' : 'is-off'">
                {{ r.visible ? '已发布' : '草稿' }}
              </span>
            </div>
            <div class="sd-actions" @click.stop>
              <a href="javascript:void(0)" class="sd-act" @click="openDetail(r)">详情</a>
              <a href="javascript:void(0)" class="sd-act" @click="download(r)">下载</a>
              <a href="javascript:void(0)" class="sd-act" @click="toggleVisibility(r)">
                {{ key === 'shared' ? '转为草稿' : '发布到共享库' }}
              </a>
            </div>
          </div>
          <div v-if="!filtered.length" class="sd-empty">
            {{ rows.length ? '没有匹配的文档' : '本区还没有文档，可点击右上角上传' }}
          </div>
        </div>
        <div class="sd-note">
          两区是同一向量库的状态视图：企业共享库文档员工问答可直接引用；草稿区不参与员工检索，也没有独立问答入口
        </div>
      </div>

      <!-- 右侧详情面板 -->
      <aside v-if="detail" class="sd-detail">
        <div class="sd-detail-head">
          <span class="sd-detail-title" :title="detail.name">{{ detail.name }}</span>
          <button type="button" class="sd-detail-close" title="收起" @click="detail = null">×</button>
        </div>
        <div class="sd-kv"><span>格式</span><b>{{ detail.ext.toUpperCase() }}</b></div>
        <div class="sd-kv"><span>体积</span><b>{{ sizeText(detail.size) }}</b></div>
        <div class="sd-kv"><span>切块</span><b>{{ detail.chunks }}</b></div>
        <div class="sd-kv"><span>状态</span><b>{{ statusLabel(detail.status) }}</b></div>
        <div class="sd-kv"><span>发布状态</span><b>{{ detail.visible ? '已发布' : '草稿' }}</b></div>
        <div class="sd-kv"><span>索引时间</span><b>{{ detail.indexed_at || '—' }}</b></div>
        <p v-if="detail.error" class="sd-detail-err">{{ detail.error }}</p>
        <!-- v1.11：AI 摘要与标签（入库后台生成，未生成为空则整块隐藏） -->
        <template v-if="detail.summary || (detail.tags || []).length">
          <div class="sd-detail-sub">AI 摘要</div>
          <p v-if="detail.summary" class="sd-summary">{{ detail.summary }}</p>
          <div v-if="(detail.tags || []).length" class="sd-chips">
            <span v-for="t in detail.tags" :key="t" class="sd-chip is-tag" :title="t">{{ t }}</span>
          </div>
        </template>
        <div class="sd-detail-sub">内容节（{{ detail.section_count }}）</div>
        <div class="sd-chips">
          <span v-for="(s, i) in detail.section_titles" :key="i" class="sd-chip" :title="s">{{ s }}</span>
          <span v-if="!detail.section_titles.length" class="sd-chip-empty">暂无节信息</span>
        </div>
        <div class="sd-detail-path" :title="detail.source">{{ detail.source }}</div>
      </aside>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import api from '../../api/client'
import AppIcon from '../../components/AppIcon.vue'
import PageHeader from '../../components/PageHeader.vue'

interface SpaceDoc {
  source: string
  name: string
  ext: string
  size: number | null
  chunks: number
  section_count: number
  visible: boolean
  status: string
  indexed_at: string | null
}

interface DocDetail extends SpaceDoc {
  section_titles: string[]
  error: string | null
  summary?: string | null
  tags?: string[]
}

const route = useRoute()
const router = useRouter()
const key = computed(() => String(route.params.key || ''))
const space = ref<{ name: string; desc: string } | null>(null)
const rows = ref<SpaceDoc[]>([])
const search = ref('')
const extFilter = ref('全部')
const EXT_FILTERS = ['全部', 'MD', 'PDF', 'DOCX', 'TXT']
const detail = ref<DocDetail | null>(null)
const uploading = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)

const STATUS_LABELS: Record<string, string> = {
  indexed: '已就绪', pending: '待入库', indexing: '入库中', failed: '失败',
}
const statusLabel = (s: string) => STATUS_LABELS[s] || s

const chunkTotal = computed(() => rows.value.reduce((n, r) => n + r.chunks, 0))
const sectionTotal = computed(() => rows.value.reduce((n, r) => n + r.section_count, 0))
const updatedAt = computed(() => {
  const stamps = rows.value.map((r) => r.indexed_at).filter(Boolean) as string[]
  return stamps.length ? stamps.sort().at(-1)!.replace('T', ' ').slice(0, 19) : ''
})

const filtered = computed(() =>
  rows.value.filter((r) => {
    if (search.value && !r.name.toLowerCase().includes(search.value.toLowerCase())) return false
    if (extFilter.value !== '全部' && r.ext.toUpperCase() !== extFilter.value) return false
    return true
  }),
)

function sizeText(n: number | null) {
  if (n == null) return '—'
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`
  return `${(n / 1024 / 1024).toFixed(1)} MB`
}

async function load() {
  try {
    const [{ data: all }, { data: docs }] = await Promise.all([
      api.get('/spaces'),
      api.get(`/spaces/${key.value}/docs`),
    ])
    space.value = (all || []).find((s: any) => s.key === key.value) || null
    rows.value = docs || []
    detail.value = null
  } catch (e) {
    ElMessage.error((e as Error).message || '发布区文档加载失败')
  }
}

function pickFile() {
  fileInput.value?.click()
}

async function onUpload(e: Event) {
  const el = e.target as HTMLInputElement
  const f = el.files?.[0]
  el.value = ''
  if (!f) return
  const fd = new FormData()
  fd.append('file', f)
  uploading.value = true
  try {
    const { data } = await api.post(`/spaces/${key.value}/docs`, fd, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    ElMessage.success(`已入库：${data.chunks} 块${data.visible ? '，已发布，员工可直接检索' : '，草稿，员工不可见'}`)
    // 通知 Trae 办公室：文档宝联动真实入库事件
    window.dispatchEvent(new CustomEvent('zhiku:doc-ingested', { detail: { name: f.name, chunks: data.chunks } }))
    load()
  } catch {
    /* 拦截器已提示 */
  } finally {
    uploading.value = false
  }
}

async function openDetail(r: SpaceDoc) {
  try {
    const { data } = await api.get(`/docs/${encodeURIComponent(r.source)}/detail`)
    detail.value = data
  } catch (e) {
    ElMessage.error((e as Error).message || '详情加载失败')
  }
}

async function toggleVisibility(r: SpaceDoc) {
  // 发布/撤回都作用在「企业共享库」一侧：POST = 发布，DELETE = 撤回。
  // v1.41.0：此前按当前区拼路径，草稿区点“发布”会 POST 到 /spaces/private/…，
  // 后端按 private 语义落成未发布，按钮实际不生效。
  const path = `/spaces/shared/docs/${encodeURIComponent(r.source)}/visibility`
  try {
    const { data } = r.visible ? await api.delete(path) : await api.post(path)
    ElMessage.success(data.visible ? '已发布，员工可直接检索' : '已转为草稿，员工不可见')
    load()
  } catch {
    /* 拦截器已提示 */
  }
}

// 下载走 fetch 带 Bearer（<a> 直链不会带 Authorization 头）
async function download(r: SpaceDoc) {
  try {
    const token = sessionStorage.getItem('zhiku_token') || ''
    const resp = await fetch(`/api/docs/${encodeURIComponent(r.source)}/file`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
    if (!resp.ok) {
      const j = await resp.json().catch(() => ({}))
      throw new Error(j.detail || `HTTP ${resp.status}`)
    }
    const url = URL.createObjectURL(await resp.blob())
    const a = document.createElement('a')
    a.href = url
    a.download = r.name
    a.click()
    URL.revokeObjectURL(url)
  } catch (e) {
    ElMessage.error((e as Error).message || '下载失败')
  }
}

watch(key, load)
onMounted(load)
</script>

<style scoped>
.sd-page {
  max-width: 1200px;
  margin: 0 auto;
  width: 100%;
  padding: 0 28px 28px;
  font-variant-numeric: tabular-nums;
}
.sd-btn {
  display: inline-flex; align-items: center; gap: 6px;
  border: 1px solid var(--zhiku-border); background: var(--zhiku-card);
  border-radius: var(--zhiku-radius-md); padding: 7px 13px;
  font-family: inherit; font-size: 12.5px; color: var(--zhiku-ink-2);
  cursor: pointer;
}
.sd-btn:hover { color: var(--zhiku-ink); border-color: var(--zhiku-primary); }
.sd-btn.is-primary {
  background: var(--zhiku-primary); border-color: var(--zhiku-primary);
  color: var(--zhiku-primary-foreground);
}
.sd-btn.is-primary:disabled { opacity: .55; cursor: not-allowed; }
.sd-btn.is-ghost { background: transparent; }
.sd-file { display: none; }

.sd-stats {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr)) minmax(0, 1.4fr);
  gap: 12px;
  margin-bottom: 18px;
}
.sd-stat {
  display: flex; flex-direction: column; gap: 3px;
  padding: 14px 16px;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
}
.sd-stat-n {
  font-family: var(--zhiku-font-mono); font-size: 20px; font-weight: 600;
  color: var(--zhiku-ink); line-height: 1.2;
}
.sd-stat-n.is-sm { font-size: 13px; }
.sd-stat-l { font-size: 11px; color: var(--zhiku-ink-3); }

.sd-body { display: flex; gap: 16px; align-items: flex-start; }
.sd-main { flex: 1; min-width: 0; }
.sd-toolbar { display: flex; align-items: center; gap: 12px; margin-bottom: 12px; }
.sd-search {
  flex: 1; display: flex; align-items: center; gap: 8px;
  padding: 7px 11px; background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border); border-radius: var(--zhiku-radius-md);
}
.sd-search-ic { color: var(--zhiku-ink-3); flex-shrink: 0; }
.sd-search input {
  flex: 1; min-width: 0; border: none; background: transparent; outline: none;
  font-family: inherit; font-size: 12.5px; color: var(--zhiku-ink);
}
.sd-seg {
  display: inline-flex; gap: 2px; padding: 2px;
  background: var(--zhiku-surface-2); border-radius: var(--zhiku-radius-md);
}
.sd-seg-item {
  border: none; background: transparent; border-radius: 6px;
  padding: 5px 10px; font-family: var(--zhiku-font-mono); font-size: 11px;
  color: var(--zhiku-ink-3); cursor: pointer;
}
.sd-seg-item.is-active { background: var(--zhiku-card); color: var(--zhiku-ink); }

.sd-table {
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  overflow: hidden;
}
.sd-thead, .sd-row {
  display: grid;
  grid-template-columns: minmax(0, 2.4fr) .8fr .6fr 1fr 1.6fr;
  gap: 10px; align-items: center;
  padding: 10px 14px;
}
.sd-thead {
  font-size: 10.5px; letter-spacing: .04em; color: var(--zhiku-ink-3);
  background: var(--zhiku-surface-2);
  border-bottom: 1px solid var(--zhiku-border);
}
.sd-row {
  border-bottom: 1px solid var(--zhiku-border);
  font-size: 12.5px; color: var(--zhiku-ink-2);
  cursor: pointer;
}
.sd-row:last-child { border-bottom: none; }
.sd-row:hover { background: var(--zhiku-surface-2); }
.sd-row.is-active { background: var(--zhiku-brand-wash); }
.sd-file {
  display: flex; align-items: center; gap: 7px; min-width: 0;
  color: var(--zhiku-ink);
}
.sd-file span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sd-file-ic { flex-shrink: 0; color: var(--zhiku-ink-3); }
.sd-cell { font-size: 12px; }
.sd-cell.is-mono { font-family: var(--zhiku-font-mono); }
.sd-badge {
  display: inline-block; padding: 2px 8px; border-radius: 999px;
  font-size: 10.5px; white-space: nowrap;
}
.sd-badge.is-on { color: var(--zhiku-brand-mid); background: var(--zhiku-brand-wash); }
.sd-badge.is-off { color: var(--zhiku-ink-3); background: var(--zhiku-surface-2); }
.sd-actions { display: flex; align-items: center; gap: 10px; }
.sd-act { font-size: 11.5px; color: var(--zhiku-brand-mid); text-decoration: none; white-space: nowrap; }
.sd-act:hover { text-decoration: underline; }
.sd-empty { padding: 40px 16px; text-align: center; font-size: 12.5px; color: var(--zhiku-ink-3); }
.sd-note {
  margin-top: 12px; font-family: var(--zhiku-font-mono);
  font-size: 11px; line-height: 1.6; color: var(--zhiku-ink-3);
}

.sd-detail {
  width: 300px; flex-shrink: 0;
  display: flex; flex-direction: column; gap: 8px;
  padding: 16px;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  position: sticky; top: 12px;
}
.sd-detail-head {
  display: flex; align-items: flex-start; justify-content: space-between; gap: 8px;
}
.sd-detail-title {
  font-size: 13px; font-weight: 600; color: var(--zhiku-ink);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.sd-detail-close {
  border: none; background: transparent; cursor: pointer;
  font-size: 16px; line-height: 1; color: var(--zhiku-ink-3); padding: 0 2px;
}
.sd-detail-close:hover { color: var(--zhiku-ink); }
.sd-kv { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; font-size: 11.5px; color: var(--zhiku-ink-3); }
.sd-kv b { font-family: var(--zhiku-font-mono); font-weight: 600; color: var(--zhiku-ink-2); }
.sd-detail-err {
  margin: 4px 0 0; padding: 6px 8px; border-radius: 6px;
  background: var(--zhiku-state-warning-bg, #fdf6ec); color: var(--zhiku-state-warning, #b88230);
  font-size: 11px; line-height: 1.5;
}
.sd-detail-sub {
  margin-top: 8px; padding-top: 10px; border-top: 1px solid var(--zhiku-border);
  font-size: 11px; font-weight: 600; color: var(--zhiku-ink-2);
}
.sd-chips { display: flex; flex-wrap: wrap; gap: 6px; max-height: 220px; overflow-y: auto; }
.sd-chip {
  max-width: 100%; padding: 3px 8px; border-radius: 6px;
  background: var(--zhiku-surface-2); color: var(--zhiku-ink-2);
  font-size: 10.5px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.sd-chip.is-tag { background: var(--zhiku-brand-wash); color: var(--zhiku-brand-mid); }
/* v1.11：AI 摘要（详情面板） */
.sd-summary {
  margin: 6px 0 8px; font-size: 11.5px; line-height: 1.7;
  color: var(--zhiku-ink-2); word-break: break-word;
}
.sd-chip-empty { font-size: 11px; color: var(--zhiku-ink-3); }
.sd-detail-path {
  margin-top: 4px; font-family: var(--zhiku-font-mono); font-size: 10px;
  line-height: 1.5; color: var(--zhiku-ink-3); word-break: break-all;
}
</style>
