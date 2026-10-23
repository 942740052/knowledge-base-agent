<template>
  <!-- 知识库概览 v1.5：与设计稿 page-kb-overview 同源（数据带 + 文档卡列表 + 使用指引） -->
  <div class="kb-page">
    <!-- 页头（v1.6 统一页头组件） -->
    <PageHeader icon="library" title="知识库概览" :sub="isAdmin ? '当前空间的文档规模与内容分布' : '你可见范围内的文档规模与内容分布'" />

    <!-- 数据带 -->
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

    <!-- 主体两栏 -->
    <div class="kb-main">
      <section aria-label="文档分布">
        <div class="kb-section-head">
          <h2 class="kb-section-title">文档分布</h2>
          <span class="kb-section-meta">{{ docs.length }} docs</span>
        </div>
        <div class="kb-doc-list">
          <article v-for="d in docs" :key="d.source" class="kb-doc-card">
            <div class="kb-doc-top">
              <div class="kb-doc-info">
                <div class="kb-doc-name" :title="d.source">{{ baseName(d.source) }}</div>
                <div class="kb-doc-desc">{{ firstSection(d.sections) }}</div>
              </div>
            </div>
            <div class="kb-doc-meta">{{ d.chunks }} 块 · {{ (d.sections || []).length }} 节</div>
            <div class="kb-doc-bar-row">
              <div class="kb-doc-bar"><span class="kb-doc-fill" :style="{ width: d.pct + '%' }"></span></div>
              <span class="kb-doc-pct">{{ d.pct }}%</span>
            </div>
          </article>
          <div v-if="!docs.length" class="kb-empty">知识库暂无文档，请联系管理员上传</div>
        </div>
      </section>

      <aside class="kb-guide" aria-label="使用指引">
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
      </aside>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import api from '../api/client'
import AppIcon from '../components/AppIcon.vue'
import PageHeader from '../components/PageHeader.vue'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const isAdmin = auth.isAdmin
interface DocRow { source: string; chunks: number; sections: string[]; pct: number }

const docs = ref<DocRow[]>([])

function baseName(p: string) {
  const i = Math.max(p.lastIndexOf('/'), p.lastIndexOf('\\'))
  return i >= 0 ? p.slice(i + 1) : p
}
function firstSection(sections: string[]) {
  return sections?.length ? sections[0] : '通用内容'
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
  max-width: 1080px;
  margin: 0 auto;
  width: 100%;
  padding: 0 28px 28px;
  display: flex;
  flex-direction: column;
  gap: 24px;
}

/* ---- 页头 ---- */
.kb-crumb {
  font-family: var(--zhiku-font-mono);
  font-size: 11px;
  letter-spacing: 0.5px;
  color: var(--zhiku-ink-3);
}
.kb-title {
  margin: 6px 0 0;
  font-size: 20px;
  font-weight: 600;
  line-height: 1.4;
  color: var(--zhiku-ink);
}
.kb-sub {
  margin: 4px 0 0;
  font-size: 13px;
  line-height: 1.6;
  color: var(--zhiku-ink-2);
}

/* ---- 数据带 ---- */
.kb-stats {
  display: flex;
  align-items: stretch;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  padding: 18px 0;
}
.kb-stat {
  flex: 1 1 0;
  min-width: 0;
  padding: 0 24px;
}
.kb-stat-num {
  font-size: 22px;
  font-weight: 600;
  line-height: 1.25;
  color: var(--zhiku-ink);
  font-variant-numeric: tabular-nums;
}
.kb-stat-unit {
  margin-left: 4px;
  font-size: 13px;
  font-weight: 400;
  color: var(--zhiku-ink-2);
}
.kb-stat-label {
  margin-top: 4px;
  font-size: 12px;
  color: var(--zhiku-ink-3);
}
.kb-stat-sep {
  width: 1px;
  flex-shrink: 0;
  background: var(--zhiku-line);
}

/* ---- 主体两栏 ---- */
.kb-main {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 320px;
  gap: 20px;
  align-items: stretch;
}
.kb-section-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin-bottom: 12px;
}
.kb-section-title {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
  color: var(--zhiku-ink);
}
.kb-section-meta {
  font-family: var(--zhiku-font-mono);
  font-size: 11px;
  color: var(--zhiku-ink-3);
}

/* ---- 文档卡 ---- */
.kb-doc-list {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.kb-doc-card {
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  padding: 18px 20px;
}
.kb-doc-top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}
.kb-doc-name {
  font-size: 14px;
  font-weight: 600;
  line-height: 1.5;
  color: var(--zhiku-ink);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.kb-doc-desc {
  margin-top: 2px;
  font-size: 12.5px;
  line-height: 1.5;
  color: var(--zhiku-ink-2);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.kb-doc-meta {
  margin-top: 10px;
  font-size: 12px;
  color: var(--zhiku-ink-2);
  font-variant-numeric: tabular-nums;
}
.kb-doc-bar-row {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 12px;
}
.kb-doc-bar {
  flex: 1;
  height: 4px;
  border-radius: 999px;
  background: var(--zhiku-surface-2);
  overflow: hidden;
}
.kb-doc-fill {
  display: block;
  height: 100%;
  border-radius: 999px;
  background: var(--zhiku-primary);
}
.kb-doc-pct {
  flex-shrink: 0;
  font-family: var(--zhiku-font-mono);
  font-size: 11px;
  color: var(--zhiku-ink-3);
}
.kb-empty {
  background: var(--zhiku-card);
  border: 1px dashed var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  padding: 28px;
  text-align: center;
  font-size: 13px;
  color: var(--zhiku-ink-3);
}

/* ---- 使用指引 ---- */
.kb-guide {
  display: flex;
  flex-direction: column;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  padding: 18px 20px;
}
.kb-guide-list {
  flex: 1;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 14px;
  margin: 14px 0 0;
  padding: 0;
  list-style: none;
}
.kb-guide-item {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}
.kb-guide-ic {
  flex-shrink: 0;
  margin-top: 2px;
  color: var(--zhiku-ink-2);
}
.kb-guide-title {
  font-size: 13px;
  font-weight: 600;
  line-height: 1.5;
  color: var(--zhiku-ink);
}
.kb-guide-desc {
  margin-top: 2px;
  font-size: 12px;
  line-height: 1.5;
  color: var(--zhiku-ink-2);
}
</style>
