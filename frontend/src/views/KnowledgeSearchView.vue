<template>
  <!-- 知识搜索 v1.16：对齐 WeKnora knowledge-search——语义检索知识库切片，直达原文 -->
  <div class="ks-page">
    <div class="ks-head">
      <div class="ks-head-left">
        <h1 class="ks-title"><AppIcon name="search" :size="22" class="ks-title-ic" /> 知识搜索</h1>
        <p class="ks-sub">语义检索知识库内容，直达切片原文（按你的可见范围过滤）</p>
      </div>
    </div>

    <!-- 搜索区 -->
    <form class="ks-search-card" role="search" @submit.prevent="doSearch()">
      <AppIcon name="search" :size="18" class="ks-search-ic" />
      <input
        v-model.trim="query" type="text" class="ks-input"
        placeholder="输入关键词，语义搜索知识库内容…"
        aria-label="搜索知识库内容"
      >
      <button type="submit" class="ks-btn" :disabled="loading || !query">
        {{ loading ? '搜索中…' : '搜索' }}
      </button>
    </form>

    <!-- 结果 -->
    <div v-if="submittedQuery" class="ks-results">
      <div class="ks-meta" role="status">
        <template v-if="loading">正在搜索「{{ submittedQuery }}」</template>
        <template v-else-if="failed">搜索「{{ submittedQuery }}」失败</template>
        <template v-else>「{{ submittedQuery }}」找到 {{ results.length }} 个相关切片</template>
      </div>
      <div v-if="failed" class="ks-empty">
        <button type="button" class="ks-btn" @click="doSearch(submittedQuery)">重试搜索</button>
      </div>
      <article v-for="(r, i) in results" :key="i" class="ks-card">
        <div class="ks-card-head">
          <AppIcon name="file-text" :size="14" class="ks-card-ic" />
          <span class="ks-card-name" :title="r.source">{{ r.name }}</span>
          <span v-if="r.section" class="ks-card-sec">{{ r.section }}</span>
          <span class="ks-badge" :class="simClass(r.similarity)">{{ (r.similarity * 100).toFixed(1) }}%</span>
        </div>
        <p :id="`search-result-${i}`" class="ks-card-content">{{ r.content.length > previewLength && !expanded.has(i) ? r.content.slice(0, previewLength) + '…' : r.content }}</p>
        <button
          v-if="r.content.length > previewLength" type="button" class="ks-fold"
          :aria-expanded="expanded.has(i)" :aria-controls="`search-result-${i}`"
          @click="toggleExpanded(i)"
        >{{ expanded.has(i) ? '收起' : '展开全文' }}</button>
      </article>
      <div v-if="!loading && !failed && !results.length" class="ks-empty">
        <div class="ks-empty-ic"><AppIcon name="search" :size="28" /></div>
        <div class="ks-empty-title">没有找到相关内容</div>
        <div class="ks-empty-desc">
          {{ emptyHint }}
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import api from '../api/client'
import AppIcon from '../components/AppIcon.vue'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const isAdmin = auth.isAdmin
const query = ref('')
const loading = ref(false)
const submittedQuery = ref('')
const failed = ref(false)
interface SearchResult {
  source: string
  name: string
  section: string
  similarity: number
  content: string
}
const results = ref<SearchResult[]>([])
const docCount = ref<number | null>(null)
const previewLength = 220
const expanded = ref(new Set<number>())

const emptyHint = computed(() => {
  if (docCount.value === 0) {
    return isAdmin ? '知识库还没有文档——先到「文档管理」上传' : '你的可见范围内暂无文档，请联系管理员授权'
  }
  return '换个关键词试试，或使用更具体的表述'
})

function simClass(v: number) {
  if (v >= 0.8) return 'is-high'
  if (v >= 0.5) return 'is-mid'
  return 'is-low'
}

function toggleExpanded(i: number) {
  if (expanded.value.has(i)) expanded.value.delete(i)
  else expanded.value.add(i)
}

async function doSearch(term = query.value) {
  if (!term || loading.value) return
  submittedQuery.value = term
  loading.value = true
  failed.value = false
  results.value = []
  expanded.value.clear()
  try {
    const { data } = await api.post<{ results: SearchResult[] }>('/knowledge/search', { query: term, top_k: 10 })
    results.value = data.results
  } catch {
    failed.value = true
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  try {
    const { data } = await api.get('/knowledge/hint')
    docCount.value = data.doc_count
  } catch {
    /* 静默 */
  }
})
</script>

<style scoped>
.ks-page { max-width: 860px; margin: 0 auto; width: 100%; padding: 0 28px 28px; display: flex; flex-direction: column; gap: 20px; }

.ks-head-left { min-width: 0; }
.ks-title {
  display: flex; align-items: center; gap: 8px;
  margin: 0 0 4px; font-size: 22px; font-weight: 700; color: var(--zhiku-ink);
}
.ks-title-ic { color: var(--zhiku-primary); }
.ks-sub { margin: 0; font-size: 13px; color: var(--zhiku-ink-2); }

.ks-search-card {
  display: flex; align-items: center; gap: 10px;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border); border-radius: 12px;
  box-shadow: 0 8px 30px -14px rgba(0, 0, 0, .10);
  padding: 12px 14px;
}
.ks-search-card:focus-within { border-color: var(--zhiku-ring); }
.ks-search-ic { color: var(--zhiku-ink-3); flex-shrink: 0; }
.ks-input {
  flex: 1; min-width: 0; border: 0; outline: 0; background: transparent;
  font-family: inherit; font-size: 15px; color: var(--zhiku-ink);
}
.ks-input::placeholder { color: var(--zhiku-ink-3); }
.ks-btn {
  flex-shrink: 0; border: none; border-radius: 8px;
  background: var(--zhiku-primary); color: var(--zhiku-primary-foreground);
  font-family: inherit; font-size: 13px; font-weight: 600;
  padding: 9px 18px; cursor: pointer;
}
.ks-btn:hover:not(:disabled) { background: var(--zhiku-brand-deep); }
.ks-btn:disabled { opacity: .5; cursor: not-allowed; }

.ks-results { display: flex; flex-direction: column; gap: 12px; }
.ks-meta { font-size: 12px; color: var(--zhiku-ink-2); overflow-wrap: anywhere; }
.ks-card {
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border); border-radius: 12px;
  padding: 14px 16px;
}
.ks-card-head { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; min-width: 0; }
.ks-card-ic { color: var(--zhiku-brand-mid); flex-shrink: 0; }
.ks-card-name {
  font-size: 13.5px; font-weight: 600; color: var(--zhiku-ink);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.ks-card-sec {
  font-size: 11px; color: var(--zhiku-ink-2);
  background: var(--zhiku-surface-2); border-radius: 999px; padding: 2px 9px;
  flex-shrink: 0; max-width: 180px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.ks-badge {
  margin-left: auto; flex-shrink: 0;
  font-family: var(--zhiku-font-mono); font-size: 10.5px;
  padding: 2px 9px; border-radius: 999px;
}
.ks-badge.is-high { background: var(--zhiku-brand-wash); color: var(--zhiku-brand-mid); }
.ks-badge.is-mid { background: #fdf3e3; color: var(--zhiku-state-warning); }
.ks-badge.is-low { background: var(--zhiku-surface-2); color: var(--zhiku-ink-3); }
.ks-card-content {
  margin: 0; font-size: 13px; line-height: 1.75; color: var(--zhiku-ink-2);
  white-space: pre-wrap; word-break: break-word;
}
.ks-fold {
  border: none; background: transparent; font-family: inherit;
  font-size: 12px; color: var(--zhiku-brand-mid); cursor: pointer; padding: 6px 0 0;
}
.ks-fold:hover { text-decoration: underline; }

.ks-empty {
  display: flex; flex-direction: column; align-items: center; gap: 6px;
  padding: 44px 16px;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border); border-radius: 12px;
}
.ks-empty-ic {
  width: 60px; height: 60px; border-radius: 50%;
  background: var(--zhiku-surface-2); color: var(--zhiku-ink-3);
  display: inline-flex; align-items: center; justify-content: center;
  margin-bottom: 4px;
}
.ks-empty-title { font-size: 15px; font-weight: 600; color: var(--zhiku-ink); }
.ks-empty-desc { font-size: 12.5px; color: var(--zhiku-ink-2); text-align: center; }
@media (max-width: 640px) {
  .ks-page { padding-inline: 12px; }
  .ks-card-head { flex-wrap: wrap; }
  .ks-card-sec { max-width: 70%; }
}
</style>
