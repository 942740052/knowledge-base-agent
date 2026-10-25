<template>
  <!-- 知识库 v1.15：WeKnora UI 复刻——大标题行（搜索/排序/主按钮）+ 卡片网格 + 数据带 + 使用指引 -->
  <div class="kb-page">
    <!-- ===== WeKnora 式页头：大标题 + 右侧操作 ===== -->
    <div class="kb-head">
      <div class="kb-head-left">
        <h1 class="kb-title"><AppIcon name="library" :size="22" class="kb-title-ic" /> 知识库</h1>
        <p class="kb-sub">管理和组织您的知识库，支持文档解析与智能问答</p>
      </div>
      <div class="kb-head-actions">
        <div class="kb-search">
          <AppIcon name="search" :size="14" class="kb-search-ic" />
          <input v-model.trim="search" type="text" placeholder="搜索">
        </div>
        <div class="kb-sort">
          <select v-model="sortBy" class="kb-sort-select" aria-label="排序">
            <option value="updated">排序 · 最近更新</option>
            <option value="chunks">排序 · 切块最多</option>
            <option value="name">排序 · 名称</option>
          </select>
        </div>
        <button v-if="isAdmin" type="button" class="kb-cta" @click="goUpload">
          <AppIcon name="upload" :size="14" /> 上传文档
        </button>
        <button v-else type="button" class="kb-cta" @click="goAsk">
          <AppIcon name="message-square" :size="14" /> 去提问
        </button>
      </div>
    </div>

    <!-- ===== 文档卡片网格（WeKnora KB 卡风格） ===== -->
    <div class="kb-grid">
      <article v-for="d in filtered" :key="d.source" class="kb-card" @click="goDetail()">
        <div class="kb-card-top">
          <span class="kb-card-ic"><AppIcon :name="fileIcon(d.source)" :size="18" /></span>
          <span class="kb-card-name" :title="baseName(d.source)">{{ baseName(d.source) }}</span>
        </div>
        <p class="kb-card-desc">{{ firstSection(d.sections) }}</p>
        <div class="kb-card-meta">
          <span>{{ d.chunks }} 块</span>
          <span>{{ (d.sections || []).length }} 节</span>
          <span class="kb-card-pct">{{ d.pct }}%</span>
        </div>
        <div class="kb-card-bar"><span class="kb-card-fill" :style="{ width: d.pct + '%' }"></span></div>
      </article>
    </div>
    <!-- WeKnora 式空态 -->
    <div v-if="!filtered.length" class="kb-empty">
      <div class="kb-empty-ic"><AppIcon name="library" :size="30" /></div>
      <div class="kb-empty-title">{{ search ? '没有匹配的文档' : '暂无文档' }}</div>
      <div class="kb-empty-desc">{{ search ? '换个关键词试试' : (isAdmin ? '点击右上角「上传文档」添加第一个文档' : '管理员上传文档后将在此显示') }}</div>
      <button v-if="isAdmin && !search" type="button" class="kb-cta" @click="goUpload">
        <AppIcon name="upload" :size="14" /> 上传文档
      </button>
    </div>

    <!-- ===== 数据带（保留信息价值，视觉随令牌） ===== -->
    <section class="kb-stats" aria-label="知识库规模">
      <div class="kb-stat">
        <div class="kb-stat-num">{{ statDocs }}<span class="kb-stat-unit">篇</span></div>
        <div class="kb-stat-label">文档</div>
      </div>
      <div class="kb-stat-sep" role="presentation"></div>
      <div class="kb-stat">
        <div class="kb-stat-num">{{ statChunks }}<span class="kb-stat-unit">块</span></div>
        <div class="kb-stat-label">切块</div>
      </div>
      <div class="kb-stat-sep" role="presentation"></div>
      <div class="kb-stat">
        <div class="kb-stat-num">{{ statSections }}<span class="kb-stat-unit">节</span></div>
        <div class="kb-stat-label">内容节</div>
      </div>
      <div class="kb-stat-sep" role="presentation"></div>
      <div class="kb-stat">
        <div class="kb-stat-num">100<span class="kb-stat-unit">%</span></div>
        <div class="kb-stat-label">引用可溯源</div>
      </div>
    </section>

    <!-- ===== 使用指引（保留） ===== -->
    <section class="kb-guide" aria-label="使用指引">
      <h2 class="kb-section-title">使用指引</h2>
      <ul class="kb-guide-list">
        <li class="kb-guide-item">
          <AppIcon name="circle-help" :size="16" class="kb-guide-ic" />
          <div class="kb-guide-body">
            <div class="kb-guide-title">怎么问效果最好</div>
            <div class="kb-guide-desc">直接描述问题，回答会附 [n] 引用</div>
          </div>
        </li>
        <li class="kb-guide-item">
          <AppIcon name="file-text" :size="16" class="kb-guide-ic" />
          <div class="kb-guide-body">
            <div class="kb-guide-title">支持的文档</div>
            <div class="kb-guide-desc">PDF / Markdown / Word / TXT</div>
          </div>
        </li>
        <li class="kb-guide-item">
          <AppIcon name="sliders-horizontal" :size="16" class="kb-guide-ic" />
          <div class="kb-guide-body">
            <div class="kb-guide-title">检索策略</div>
            <div class="kb-guide-desc">混合检索 + 阈值过滤，管理员可调</div>
          </div>
        </li>
        <li class="kb-guide-item">
          <AppIcon name="shield-check" :size="16" class="kb-guide-ic" />
          <div class="kb-guide-body">
            <div class="kb-guide-title">权限说明</div>
            <div class="kb-guide-desc">按用户与空间控制可见范围</div>
          </div>
        </li>
      </ul>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import api from '../api/client'
import AppIcon from '../components/AppIcon.vue'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const router = useRouter()
const isAdmin = auth.isAdmin
interface DocRow { source: string; chunks: number; sections: string[]; pct: number }

const docs = ref<DocRow[]>([])
const search = ref('')
const sortBy = ref<'updated' | 'chunks' | 'name'>('updated')

function baseName(p: string) {
  const i = Math.max(p.lastIndexOf('/'), p.lastIndexOf('\\'))
  return i >= 0 ? p.slice(i + 1) : p
}
function firstSection(sections: string[]) {
  return sections?.length ? sections[0] : '通用内容'
}
function fileIcon(source: string) {
  const ext = source.split('.').pop()?.toLowerCase() || ''
  if (ext === 'pdf') return 'file-text'
  if (ext === 'csv') return 'table'
  return 'file-text'
}

const filtered = computed(() => {
  let rows = [...docs.value]
  if (search.value) {
    rows = rows.filter((d) => baseName(d.source).toLowerCase().includes(search.value.toLowerCase()))
  }
  if (sortBy.value === 'chunks') rows.sort((a, b) => b.chunks - a.chunks)
  else if (sortBy.value === 'name') rows.sort((a, b) => baseName(a.source).localeCompare(baseName(b.source)))
  // updated = 后端默认顺序（indexed_at 倒序），不重排
  return rows
})

function goUpload() {
  router.push('/admin/docs')
}
function goAsk() {
  router.push('/')
}
function goDetail() {
  // admin 进文档管理并定位；employee 无详情页则保持概览
  if (isAdmin) router.push('/admin/docs')
}

const statDocs = computed(() => docs.value.length)
const statChunks = computed(() => docs.value.reduce((a, d) => a + d.chunks, 0))
const statSections = computed(() => docs.value.reduce((a, d) => a + (d.sections?.length || 0), 0))

onMounted(async () => {
  const { data } = await api.get('/docs')
  const max = Math.max(1, ...data.map((d: any) => d.chunks || 0))
  docs.value = data.map((d: any) => ({
    source: d.source,
    chunks: d.chunks || 0,
    sections: d.sections || [],
    pct: Math.round(((d.chunks || 0) / max) * 100),
  }))
})
</script>

<style scoped>
.kb-page {
  max-width: 1120px;
  margin: 0 auto;
  width: 100%;
  padding: 0 28px 28px;
  display: flex;
  flex-direction: column;
  gap: 22px;
}

/* ---- WeKnora 式页头 ---- */
.kb-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; flex-wrap: wrap; }
.kb-head-left { min-width: 0; }
.kb-title {
  display: flex; align-items: center; gap: 8px;
  margin: 0 0 4px; font-size: 22px; font-weight: 700; color: var(--zhiku-ink);
}
.kb-title-ic { color: var(--zhiku-primary); }
.kb-sub { margin: 0; font-size: 13px; color: var(--zhiku-ink-2); }
.kb-head-actions { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.kb-search {
  display: flex; align-items: center; gap: 8px; width: 200px; height: 36px;
  padding: 0 12px; background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border); border-radius: 8px; cursor: text;
}
.kb-search:focus-within { border-color: var(--zhiku-ring); }
.kb-search-ic { color: var(--zhiku-ink-3); flex-shrink: 0; }
.kb-search input { flex: 1; min-width: 0; border: 0; outline: 0; background: transparent; font-family: inherit; font-size: 13px; color: var(--zhiku-ink); }
.kb-sort-select {
  height: 36px; padding: 0 10px; border: 1px solid var(--zhiku-border);
  border-radius: 8px; background: var(--zhiku-card); font-family: inherit;
  font-size: 12.5px; color: var(--zhiku-ink-2); outline: none; cursor: pointer;
}
.kb-cta {
  display: inline-flex; align-items: center; gap: 6px;
  background: var(--zhiku-primary); color: var(--zhiku-primary-foreground);
  font-family: inherit; font-size: 13px; font-weight: 600;
  border: none; padding: 9px 16px; border-radius: 8px; cursor: pointer;
}
.kb-cta:hover { background: var(--zhiku-brand-deep); }

/* ---- 文档卡片网格（WeKnora KB 卡风格） ---- */
.kb-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 14px;
}
.kb-card {
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: 12px;
  padding: 16px;
  cursor: pointer;
  display: flex; flex-direction: column; gap: 10px;
  transition: transform .15s var(--ease), box-shadow .15s var(--ease), border-color .15s;
}
.kb-card:hover {
  transform: translateY(-2px);
  border-color: var(--zhiku-primary);
  box-shadow: 0 10px 28px -14px rgba(0, 0, 0, .16);
}
.kb-card-top { display: flex; align-items: center; gap: 10px; min-width: 0; }
.kb-card-ic {
  width: 36px; height: 36px; flex-shrink: 0;
  border-radius: 9px; background: var(--zhiku-brand-wash);
  color: var(--zhiku-brand-mid);
  display: inline-flex; align-items: center; justify-content: center;
}
.kb-card-name {
  min-width: 0; font-size: 14px; font-weight: 600; color: var(--zhiku-ink);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.kb-card-desc {
  margin: 0; font-size: 12px; line-height: 1.6; color: var(--zhiku-ink-2);
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical;
  overflow: hidden; min-height: 38px;
}
.kb-card-meta {
  display: flex; gap: 12px;
  font-family: var(--zhiku-font-mono); font-size: 11px; color: var(--zhiku-ink-3);
}
.kb-card-pct { margin-left: auto; }
.kb-card-bar { height: 5px; border-radius: 999px; background: var(--zhiku-surface-2); overflow: hidden; }
.kb-card-fill { display: block; height: 100%; border-radius: inherit; background: var(--zhiku-primary); }

/* ---- WeKnora 式空态 ---- */
.kb-empty {
  display: flex; flex-direction: column; align-items: center; gap: 8px;
  padding: 48px 16px;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border); border-radius: 12px;
}
.kb-empty-ic {
  width: 64px; height: 64px; border-radius: 50%;
  background: var(--zhiku-surface-2); color: var(--zhiku-ink-3);
  display: inline-flex; align-items: center; justify-content: center;
  margin-bottom: 4px;
}
.kb-empty-title { font-size: 15px; font-weight: 600; color: var(--zhiku-ink); }
.kb-empty-desc { font-size: 12.5px; color: var(--zhiku-ink-3); margin-bottom: 8px; }

/* ---- 数据带（保留） ---- */
.kb-stats {
  display: flex; align-items: center;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border); border-radius: 12px;
  padding: 16px 20px;
}
.kb-stat { flex: 1; text-align: left; }
.kb-stat-sep { width: 1px; height: 32px; background: var(--zhiku-border); margin: 0 20px; }
.kb-stat-num { font-size: 24px; font-weight: 700; color: var(--zhiku-ink); font-variant-numeric: tabular-nums; }
.kb-stat-unit { font-size: 12px; font-weight: 500; color: var(--zhiku-ink-3); margin-left: 3px; }
.kb-stat-label { font-size: 12px; color: var(--zhiku-ink-3); margin-top: 2px; }

/* ---- 使用指引（保留） ---- */
.kb-guide {
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border); border-radius: 12px;
  padding: 16px 20px;
}
.kb-section-title { margin: 0 0 10px; font-size: 14px; font-weight: 600; color: var(--zhiku-ink); }
.kb-guide-list { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 12px; }
.kb-guide-item { display: flex; gap: 10px; }
.kb-guide-ic { color: var(--zhiku-primary); flex-shrink: 0; margin-top: 2px; }
.kb-guide-title { font-size: 12.5px; font-weight: 600; color: var(--zhiku-ink); }
.kb-guide-desc { font-size: 11.5px; color: var(--zhiku-ink-3); margin-top: 2px; }
</style>
