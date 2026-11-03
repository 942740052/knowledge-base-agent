<template>
  <!-- 产物 v1.6：与设计稿 page-artifacts 同源——问答引用过的知识产物聚合
       数据来自 GET /api/artifacts（按 qa_record.citations 聚合派生，不建新表） -->
  <div class="afv-root">
    <PageHeader icon="package" title="产物" sub="问答中引用过的知识产物，集中沉淀与回溯" />

    <div class="afv-toolbar">
      <div class="afv-tabs">
        <button
          v-for="t in typeTabs" :key="t.key"
          type="button" class="afv-tab" :class="{ 'is-on': type === t.key }"
          @click="type = t.key"
        >{{ t.label }}</button>
      </div>
      <div class="afv-search">
        <AppIcon name="search" :size="14" class="afv-search-ic" />
        <input v-model.trim="kw" type="text" placeholder="搜索文件名…">
      </div>
    </div>

    <div v-if="!loading && !filtered.length" class="afv-empty">
      <template v-if="kw">未找到匹配「{{ kw }}」的产物</template>
      <template v-else>还没有产物：完成一次带引用的知识库问答后，这里会自动沉淀引用过的文件</template>
    </div>

    <div class="afv-grid">
      <button
        v-for="a in filtered" :key="a.source"
        type="button" class="afv-card" :title="a.source"
        @click="openSource(a)"
      >
        <div class="afv-card-top">
          <span class="afv-badge"><AppIcon :name="typeMeta(a.type).icon" :size="13" />{{ a.type }}</span>
          <span class="afv-time">{{ fmtTime(a.last_time) }}</span>
        </div>
        <div class="afv-name">{{ a.name }}</div>
        <div class="afv-meta">
          <span>{{ a.count }} 次引用 · {{ a.sections }} 个片段</span>
        </div>
        <div class="afv-from">来自：{{ a.from_sessions.join('、') }}</div>
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import api from '../api/client'
import AppIcon from '../components/AppIcon.vue'
import PageHeader from '../components/PageHeader.vue'

interface Artifact {
  source: string
  name: string
  type: string
  count: number
  sections: number
  last_time: string
  from_sessions: string[]
  session_ids: string[]
}

const router = useRouter()
const items = ref<Artifact[]>([])
const loading = ref(true)
const type = ref('all')
const kw = ref('')

// 类型图标映射（与设计稿 artifact-type 徽标一致）
const TYPE_ICONS: Record<string, string> = {
  文档: 'file-text',
  表格: 'table',
  演示文稿: 'presentation',
  图片: 'image',
  网页: 'globe',
  数据: 'database',
}
function typeMeta(t: string) {
  return { icon: TYPE_ICONS[t] || 'file-text' }
}

// v1.19.3：固定七类页签（对齐设计稿：全部/文档/表格/演示文稿/图片/网页/数据）
// 类型由后端 _artifact_type 依据来源推断（URL→网页、扩展名映射）
const TYPE_ORDER = ['文档', '表格', '演示文稿', '图片', '网页', '数据']
const typeTabs = [
  { key: 'all', label: '全部' },
  ...TYPE_ORDER.map((t) => ({ key: t, label: t })),
]

const filtered = computed(() =>
  items.value.filter((a) => (type.value === 'all' || a.type === type.value) && (!kw.value || a.name.includes(kw.value))),
)

// v1.20：时间统一为 MM-DD HH:mm（后端 created_at 为本地时间字符串，无时区后缀，按本地解析）
function fmtTime(v?: string) {
  if (!v) return '—'
  const d = new Date(v.includes('T') ? v : v.replace(' ', 'T'))
  if (isNaN(d.getTime())) return v
  const p = (n: number) => String(n).padStart(2, '0')
  return `${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
}

// 点击产物卡 → 打开最近一次引用它的会话（查看来源问答）
function openSource(a: Artifact) {
  const sid = a.session_ids?.[0]
  if (sid) router.push({ name: 'chat', query: { thread: sid } })
  else ElMessage.info('未找到来源会话')
}

onMounted(async () => {
  try {
    const { data } = await api.get('/artifacts')
    items.value = data
  } catch {
    /* 错误已由 client.ts 拦截器统一提示 */
  } finally {
    loading.value = false
  }
})
</script>

<style scoped>
.afv-root { display: flex; flex-direction: column; padding: 0 28px 28px; }
.afv-toolbar {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding: 0 0 16px;
  flex-wrap: wrap;
}
.afv-tabs { display: flex; flex-wrap: wrap; gap: 6px; }
.afv-tab {
  border: 1px solid var(--zhiku-border); background: var(--zhiku-card);
  border-radius: 999px; padding: 5px 13px;
  font-family: inherit; font-size: 12.5px; color: var(--zhiku-ink-2);
  cursor: pointer; transition: all .15s ease;
}
.afv-tab:hover { background: var(--zhiku-surface-2); }
.afv-tab.is-on { background: var(--zhiku-brand-wash); border-color: transparent; color: var(--zhiku-brand-mid); font-weight: 600; }
.afv-search {
  display: flex; align-items: center; gap: 7px;
  width: 220px;
  border: 1px solid var(--zhiku-input);
  border-radius: var(--zhiku-radius-md);
  background: var(--zhiku-card);
  padding: 0 10px;
}
.afv-search:focus-within { border-color: var(--zhiku-ring); box-shadow: 0 0 0 3px var(--zhiku-brand-wash); }
.afv-search-ic { color: var(--zhiku-ink-3); }
.afv-search input {
  flex: 1; min-width: 0;
  border: none; outline: none; background: transparent;
  font-family: inherit; font-size: 13px; color: var(--zhiku-ink);
  padding: 8px 0;
}
.afv-search input::placeholder { color: var(--zhiku-ink-3); }

.afv-empty {
  margin: 40px 0;
  border: 1px dashed var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  padding: 40px 20px;
  text-align: center;
  font-size: 13px;
  color: var(--zhiku-ink-3);
}

.afv-grid {
  display: grid;
  /* v1.20：下限 250 → 268；1440 视口仍 4 列，1920 视口降到 5 列，单卡约 315px，标题截断明显减少 */
  grid-template-columns: repeat(auto-fill, minmax(268px, 1fr));
  gap: 14px;
}
.afv-card {
  display: flex; flex-direction: column; gap: 8px;
  min-width: 0; max-width: 100%; overflow: hidden;
  text-align: left; font-family: inherit;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  padding: 14px 15px;
  cursor: pointer;
  transition: border-color .15s ease, box-shadow .15s ease;
}
.afv-card:hover { border-color: var(--zhiku-brand-mid); box-shadow: var(--zhiku-shadow-1); }
.afv-card-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.afv-badge {
  display: inline-flex; align-items: center; gap: 5px;
  font-size: 11px; color: var(--zhiku-brand-mid);
  background: var(--zhiku-brand-wash);
  border-radius: 999px;
  padding: 2.5px 9px;
}
.afv-time { font-family: var(--zhiku-font-mono); font-size: 10.5px; color: var(--zhiku-ink-3); }
.afv-name {
  min-width: 0; max-width: 100%;
  font-size: 14px; font-weight: 600; color: var(--zhiku-ink);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.afv-meta { min-width: 0; font-size: 12px; color: var(--zhiku-ink-2); }
.afv-from {
  min-width: 0; max-width: 100%;
  font-size: 11.5px; color: var(--zhiku-ink-3);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
</style>
