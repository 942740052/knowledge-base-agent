<template>
  <!-- 会话列表 v1.5：与设计稿 page-sessions 同源（筛选段控 + 统计带 + 表卡） -->
  <div class="page-inner">
    <!-- 页头（v1.6 统一页头组件） -->
    <PageHeader icon="history" title="会话列表" sub="全部问答历史，可按时间筛选">
      <template #actions>
        <div class="pg-filters">
          <div class="pg-seg" role="group" aria-label="时间筛选">
            <button
              v-for="f in filters" :key="f.key" type="button"
              :class="['pg-seg-item', { 'is-active': filter === f.key }]"
              :aria-pressed="filter === f.key"
              @click="filter = f.key"
            >{{ f.label }}</button>
          </div>
          <button
            type="button" class="pg-seg-item pg-fav-toggle"
            :class="{ 'is-active': favOnly }"
            :aria-pressed="favOnly"
            @click="favOnly = !favOnly"
          >★ 只看收藏</button>
          <form class="pg-search-form" role="search" @submit.prevent="runContentSearch">
            <label class="pg-search">
              <AppIcon name="search" :size="14" class="pg-search-ic" />
              <input
                v-model="search" class="pg-search-input" type="text"
                placeholder="搜索会话标题"
                aria-label="搜索会话标题或问答内容"
              >
            </label>
            <el-button native-type="submit" :disabled="!search.trim() || searching">搜正文</el-button>
          </form>
        </div>
      </template>
    </PageHeader>

    <!-- 统计数据带 -->
    <div class="pg-stats">
      <div class="pg-stat">
        <span class="pg-stat-num">{{ statTotal }}</span>
        <span class="pg-stat-label">总会话</span>
      </div>
      <div class="pg-stat">
        <span class="pg-stat-num">{{ statTurns }}</span>
        <span class="pg-stat-label">总轮次</span>
      </div>
      <div class="pg-stat">
        <span class="pg-stat-num">{{ statWeek }}</span>
        <span class="pg-stat-label">本周新增</span>
      </div>
    </div>

    <!-- 问答内容搜索结果（v1.10.0：回车触发，替代会话表展示） -->
    <div v-if="searching || searchFailed || contentHits !== null" class="pg-table-card">
      <div class="pg-row pg-row-head pg-hit-head">
        <span class="pg-col-title" role="status">
          <template v-if="searching">正在搜索「{{ search.trim() }}」</template>
          <template v-else-if="searchFailed">搜索「{{ search.trim() }}」失败</template>
          <template v-else>「{{ search.trim() }}」命中 {{ contentHits?.length }} 条</template>
        </span>
        <span class="pg-hit-back">
          <button type="button" class="pg-link pg-return" @click="clearContentSearch">返回会话列表</button>
        </span>
      </div>
      <div v-for="h in contentHits" :key="h.turn_id" class="pg-row pg-row-data pg-hit-row">
        <span class="pg-col-title">
          <span class="pg-hit-q">{{ h.question }}</span>
          <span class="pg-hit-snippet">{{ h.snippet || '（未作答）' }}</span>
        </span>
        <span class="pg-col-turns" :title="h.session_title">{{ h.session_title || '（无标题）' }}</span>
        <span class="pg-col-time">{{ fmtTime(h.created_at) }}</span>
        <span class="pg-col-action">
          <RouterLink class="pg-link" :to="{ name: 'chat', query: { thread: h.session_id } }">查看会话</RouterLink>
        </span>
      </div>
      <div v-if="searchFailed" class="pg-empty">
        <el-button @click="runContentSearch">重试搜索</el-button>
      </div>
      <div v-else-if="contentHits?.length === 0" class="pg-empty">没有命中的问答内容</div>
    </div>

    <!-- 会话表卡（内容搜索结果展示时隐藏） -->
    <div v-else class="pg-table-card">
      <div class="pg-row pg-row-head">
        <span class="pg-col-title">会话</span>
        <span class="pg-col-turns">轮次</span>
        <span class="pg-col-time">最近活跃</span>
        <span class="pg-col-action">操作</span>
      </div>
      <div v-for="s in filtered" :key="s.id" class="pg-row pg-row-data">
        <span class="pg-col-title" :title="s.title">{{ s.title || '（无标题）' }}</span>
        <span class="pg-col-turns">{{ s.turns }} 轮</span>
        <span class="pg-col-time">{{ fmtTime(s.updated_at) }}</span>
        <span class="pg-col-action">
          <RouterLink class="pg-link" :to="{ name: 'chat', query: { thread: s.id } }">查看</RouterLink>
          <a
            href="javascript:void(0)"
            :class="['pg-link', 'pg-link-pin', { 'is-pinned': !!s.pinned }]"
            :title="s.pinned ? '取消置顶' : '置顶会话'"
            @click="togglePin(s)"
          >{{ s.pinned ? '已置顶' : '置顶' }}</a>
          <a href="javascript:void(0)" class="pg-link" @click="renameSession(s)">重命名</a>
          <a
            href="javascript:void(0)"
            :class="['pg-link', 'pg-link-fav', { 'is-faved': favIds.has(s.id) }]"
            :title="favIds.has(s.id) ? '取消收藏' : '收藏会话'"
            @click="toggleFav(s)"
          >{{ favIds.has(s.id) ? '★ 已收藏' : '☆ 收藏' }}</a>
          <a
            href="javascript:void(0)" class="pg-link pg-link-fork"
            :class="{ 'is-busy': forkingId === s.id }"
            @click="forkSession(s)"
          >{{ forkingId === s.id ? '分叉中…' : '分叉' }}</a>
          <a
            href="javascript:void(0)" class="pg-link pg-link-del"
            @click="deleteSessionRow(s)"
          >删除</a>
        </span>
      </div>
      <div v-if="!filtered.length" class="pg-empty">暂无符合条件的会话</div>
    </div>

  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api from '../api/client'
import AppIcon from '../components/AppIcon.vue'
import PageHeader from '../components/PageHeader.vue'

const sessions = ref<any[]>([])
const filter = ref<'all' | 'week' | 'early'>('all')
const search = ref('')
// v1.10.0 问答内容搜索：null = 未触发（展示会话表）；[] = 已搜索无命中
interface ContentHit {
  turn_id: number
  session_id: string
  session_title: string
  question: string
  snippet: string
  created_at: string
}
const contentHits = ref<ContentHit[] | null>(null)
const searching = ref(false)
const searchFailed = ref(false)
let searchVersion = 0
const forkingId = ref('')
// v1.12 会话收藏：星标切换 + 「只看收藏」筛选
const favOnly = ref(false)
const favIds = ref<Set<string>>(new Set())
const favRowIds = ref<Map<string, number>>(new Map())

async function loadFavs() {
  try {
    const { data } = await api.get('/favorites')
    const ids = new Set<string>()
    const map = new Map<string, number>()
    for (const f of data) {
      ids.add(f.session_id)
      map.set(f.session_id, f.id)
    }
    favIds.value = ids
    favRowIds.value = map
  } catch {
    /* 拦截器已提示 */
  }
}

async function toggleFav(s: any) {
  try {
    if (favIds.value.has(s.id)) {
      const fid = favRowIds.value.get(s.id)
      if (fid != null) await api.delete(`/favorites/${fid}`)
      const next = new Set(favIds.value)
      next.delete(s.id)
      favIds.value = next
    } else {
      const { data } = await api.post('/favorites', { target_type: 'session', target_id: s.id })
      favIds.value = new Set([...favIds.value, s.id])
      favRowIds.value = new Map([...favRowIds.value, [s.id, data.id]])
    }
  } catch {
    /* 拦截器已提示 */
  }
}

const filters = [
  { key: 'all', label: '全部' },
  { key: 'week', label: '本周' },
  { key: 'early', label: '更早' },
] as const

// 解析后端时间（兼容空格分隔与 ISO）
function parseTime(v?: string) {
  if (!v) return null
  const d = new Date(v.replace(' ', 'T'))
  return isNaN(d.getTime()) ? null : d
}

// 会话表时间列：今天 → 今天 HH:MM / 昨天 → 昨天 HH:MM / 更早 → MM-DD
function fmtTime(v?: string) {
  const d = parseTime(v)
  if (!d) return v || '—'
  const now = new Date()
  const p = (n: number) => String(n).padStart(2, '0')
  const hm = `${p(d.getHours())}:${p(d.getMinutes())}`
  const dayStart = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime()
  const t = d.getTime()
  if (t >= dayStart) return `今天 ${hm}`
  if (t >= dayStart - 86400000) return `昨天 ${hm}`
  return `${p(d.getMonth() + 1)}-${p(d.getDate())}`
}

const filtered = computed(() => {
  const weekAgo = Date.now() - 7 * 86400000
  const kw = search.value.trim()
  return sessions.value.filter((s) => {
    if (favOnly.value && !favIds.value.has(s.id)) return false
    if (kw && !(s.title || '').includes(kw)) return false
    if (filter.value === 'week') {
      const t = parseTime(s.updated_at)?.getTime() ?? 0
      if (t < weekAgo) return false
    } else if (filter.value === 'early') {
      const t = parseTime(s.updated_at)?.getTime() ?? 0
      if (t >= weekAgo) return false
    }
    return true
  })
})

const statTotal = computed(() => sessions.value.length)
const statTurns = computed(() => sessions.value.reduce((a, s) => a + (s.turns || 0), 0))
const statWeek = computed(() => {
  const weekAgo = Date.now() - 7 * 86400000
  return sessions.value.filter((s) => (parseTime(s.updated_at)?.getTime() ?? 0) >= weekAgo).length
})

async function reload() {
  const { data } = await api.get('/sessions', { params: { limit: 500 } })
  sessions.value = data
}

// ===== v1.18.3 会话管理（rename/pin/delete——db v0.6.0 遗留收尾）=====
async function togglePin(s: any) {
  try {
    await api.post(`/sessions/${encodeURIComponent(s.id)}/pin`, null, {
      params: { pinned: s.pinned ? 'false' : 'true' },
    })
    ElMessage.success(s.pinned ? '已取消置顶' : '已置顶')
    window.dispatchEvent(new Event('zhiku:sessions-updated'))
    await reload()
  } catch {
    /* 拦截器已提示 */
  }
}

async function renameSession(s: any) {
  try {
    const { value } = await ElMessageBox.prompt('新的会话标题', '重命名会话', {
      inputValue: (s.title || '').replace(/^📌\s*/, ''),
      inputPattern: /\S+/, inputErrorMessage: '标题不能为空',
    })
    await api.patch(`/sessions/${encodeURIComponent(s.id)}/title`, { title: value.trim() })
    ElMessage.success('已重命名')
    window.dispatchEvent(new Event('zhiku:sessions-updated'))
    await reload()
  } catch {
    /* 取消或校验失败 */
  }
}

async function deleteSessionRow(s: any) {
  try {
    await ElMessageBox.confirm(
      `删除会话「${(s.title || '（无标题）').replace(/^📌\s*/, '')}」及其全部问答记录？此操作不可恢复。`,
      '删除会话', { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' })
  } catch {
    return
  }
  try {
    await api.delete(`/sessions/${encodeURIComponent(s.id)}`)
    ElMessage.success('已删除')
    window.dispatchEvent(new Event('zhiku:sessions-updated'))
    await reload()
  } catch {
    /* 拦截器已提示 */
  }
}

// v1.10.0 会话分叉（对齐 WeKnora session_fork）：复制全部问答为新会话
async function forkSession(s: any) {
  try {
    await ElMessageBox.confirm(
      `将复制会话「${s.title || '（无标题）'}」的全部 ${s.turns} 轮问答为新会话，原会话保持不变。继续分叉？`,
      '分叉会话',
      { type: 'info', confirmButtonText: '分叉', cancelButtonText: '取消' },
    )
  } catch {
    return // 用户取消
  }
  forkingId.value = s.id
  try {
    const { data } = await api.post(`/sessions/${s.id}/fork`, {})
    ElMessage.success(`已分叉出新会话「${data.title}」（复制 ${data.copied_turns} 轮）`)
    window.dispatchEvent(new Event('zhiku:sessions-updated'))
    await reload()
  } catch {
    /* 错误提示由 axios 拦截器统一弹出 */
  } finally {
    forkingId.value = ''
  }
}

// v1.10.0 问答内容搜索（对齐 WeKnora messages/search）：回车触发
async function runContentSearch() {
  const q = search.value.trim()
  if (!q || searching.value) return
  const version = ++searchVersion
  searching.value = true
  searchFailed.value = false
  contentHits.value = null
  try {
    const { data } = await api.get<ContentHit[]>('/sessions/search', { params: { q } })
    if (version === searchVersion) contentHits.value = data
  } catch {
    if (version === searchVersion) searchFailed.value = true
  } finally {
    if (version === searchVersion) searching.value = false
  }
}

function clearContentSearch() {
  searchVersion++
  searching.value = false
  searchFailed.value = false
  contentHits.value = null
}

watch(search, clearContentSearch, { flush: 'sync' })

onMounted(async () => {
  await reload()
  await loadFavs()
})
</script>

<style scoped>
/* ---- 会话列表页 ---- */
.page-inner { max-width: 1080px; margin: 0 auto; width: 100%; padding: 0 28px 28px; }

/* 页头 */
.pg-header { display: flex; align-items: center; justify-content: space-between; gap: 16px; margin-bottom: 20px; }
.pg-title { margin: 0; font-size: 20px; font-weight: 600; line-height: 1.3; color: var(--zhiku-ink); }
.pg-sub { margin: 4px 0 0; font-size: 13px; color: var(--zhiku-ink-2); }

/* 筛选组 */
.pg-filters, .pg-search-form { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; max-width: 100%; }
.pg-seg { display: flex; align-items: center; gap: 2px; height: 36px; padding: 0 4px; background: var(--zhiku-card); border: 1px solid var(--zhiku-border); border-radius: var(--zhiku-radius-md); }
.pg-seg-item { appearance: none; border: 0; background: transparent; height: 28px; padding: 0 12px; border-radius: 7px; font-family: inherit; font-size: 12.5px; line-height: 1; color: var(--zhiku-ink-2); cursor: pointer; }
.pg-seg-item:hover { color: var(--zhiku-ink); }
.pg-seg-item.is-active { background: var(--zhiku-surface-2); color: var(--zhiku-ink); font-weight: 500; }
.pg-search { display: flex; flex: 1 1 128px; align-items: center; gap: 8px; width: 184px; min-width: 0; height: 36px; padding: 0 12px; background: var(--zhiku-card); border: 1px solid var(--zhiku-border); border-radius: var(--zhiku-radius-md); cursor: text; }
.pg-search:focus-within { border-color: var(--zhiku-ring); }
.pg-search-ic { flex-shrink: 0; color: var(--zhiku-ink-3); }
.pg-search-input { flex: 1; min-width: 0; border: 0; outline: 0; background: transparent; font-family: inherit; font-size: 13px; color: var(--zhiku-ink); }
.pg-search-input::placeholder { color: var(--zhiku-ink-3); }

/* 统计数据带 */
.pg-stats { display: flex; align-items: stretch; margin-bottom: 16px; padding: 16px 20px; background: var(--zhiku-card); border: 1px solid var(--zhiku-border); border-radius: var(--zhiku-radius-lg); }
.pg-stat { flex: 1; display: flex; flex-direction: column; gap: 4px; }
.pg-stat + .pg-stat { border-left: 1px solid var(--zhiku-border); padding-left: 20px; }
.pg-stat-num { font-size: 22px; font-weight: 600; line-height: 1.2; color: var(--zhiku-ink); font-variant-numeric: tabular-nums; }
.pg-stat-label { font-size: 12px; color: var(--zhiku-ink-3); }

/* 会话表卡 */
.pg-table-card { background: var(--zhiku-card); border: 1px solid var(--zhiku-border); border-radius: var(--zhiku-radius-lg); overflow: hidden; }
.pg-row { display: grid; grid-template-columns: minmax(0, 1fr) 72px 104px minmax(200px, 32%); align-items: center; padding: 0 16px; }
.pg-row-head { padding-top: 10px; padding-bottom: 10px; background: var(--zhiku-surface-2); font-size: 12px; color: var(--zhiku-ink-2); }
.pg-row-data { min-height: 48px; border-top: 1px solid var(--zhiku-border); font-size: 13px; }
.pg-row-data:hover { background: var(--zhiku-surface-2); }
.pg-col-title { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; padding-right: 16px; color: var(--zhiku-ink); }
.pg-col-turns { font-family: var(--zhiku-font-mono); color: var(--zhiku-ink-2); font-variant-numeric: tabular-nums; }
.pg-col-time { font-family: var(--zhiku-font-mono); font-size: 12px; color: var(--zhiku-ink-3); font-variant-numeric: tabular-nums; }
.pg-col-action { display: flex; flex-wrap: wrap; gap: 8px; font-size: 12px; }
.pg-link { font-size: 12px; color: var(--zhiku-brand-mid); text-decoration: none; }
.pg-link:hover { text-decoration: underline; }
.pg-empty { padding: 28px 16px; text-align: center; font-size: 13px; color: var(--zhiku-ink-3); border-top: 1px solid var(--zhiku-border); }

/* ---- v1.10.0 问答内容搜索结果卡 ---- */
.pg-hit-head { grid-template-columns: 1fr 120px; }
.pg-hit-back { text-align: right; }
.pg-hit-row { grid-template-columns: 1fr 150px 100px 100px; height: auto; min-height: 48px; padding-top: 8px; padding-bottom: 8px; }
.pg-hit-q { display: block; font-weight: 500; color: var(--zhiku-ink); }
.pg-hit-snippet { display: block; margin-top: 2px; font-size: 12px; line-height: 1.6; color: var(--zhiku-ink-2); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pg-return { font-family: inherit; background: transparent; border: 0; cursor: pointer; }
.pg-link-pin.is-pinned { color: var(--zhiku-state-warning); }
.pg-link-del { color: var(--zhiku-state-error); }
.pg-link-fav.is-faved { color: var(--zhiku-state-warning, #f59e0b); }
.pg-fav-toggle { margin-left: 6px; }
.pg-fav-toggle.is-active { background: var(--zhiku-brand-wash, #ecfdf5); color: var(--zhiku-brand-mid); font-weight: 500; }
.pg-link-fork.is-busy { color: var(--zhiku-ink-3); pointer-events: none; }
@media (max-width: 700px) {
  .page-inner { padding-inline: 12px; }
  .pg-stats { padding: 12px; }
  .pg-stat + .pg-stat { padding-left: 12px; }
  .pg-row-head:not(.pg-hit-head) { display: none; }
  .pg-row-data, .pg-hit-row {
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 8px;
    padding: 12px;
  }
  .pg-row-data .pg-col-title, .pg-row-data .pg-col-action { grid-column: 1 / -1; }
  .pg-hit-row .pg-col-turns { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .pg-col-action .pg-link { padding-block: 5px; }
}
</style>
