<template>
  <!-- 知识库发布区 v1.41.0：接真数据（GET /api/spaces），两区 = 同一向量库的「已发布 / 未发布」状态视图 -->
  <div class="sp-page">
    <PageHeader icon="folder-open" title="知识库发布区" sub="已发布 / 未发布文档的发布管理（同一向量库，两个状态视图）" />

    <div class="sp-grid">
      <article
        v-for="sp in spaces" :key="sp.key" class="sp-card"
        role="link" tabindex="0"
        @click="openSpace(sp.key)" @keydown.enter="openSpace(sp.key)"
      >
        <div class="sp-card-top">
          <div class="sp-card-title">
            <AppIcon name="folder-open" :size="18" class="sp-card-ic" />
            <h2 class="sp-card-name" :title="sp.name">{{ sp.name }}</h2>
          </div>
          <span v-if="sp.is_default" class="sp-badge-default">默认</span>
        </div>
        <p class="sp-card-desc">{{ sp.desc }}</p>
        <div class="sp-stats">
          <div class="sp-stat">
            <span class="sp-stat-n">{{ sp.doc_count }}</span>
            <span class="sp-stat-l">文档</span>
          </div>
          <div class="sp-stat">
            <span class="sp-stat-n">{{ sp.chunk_count }}</span>
            <span class="sp-stat-l">内容块</span>
          </div>
          <div class="sp-stat">
            <span class="sp-stat-n">{{ sp.section_count }}</span>
            <span class="sp-stat-l">内容节</span>
          </div>
        </div>
        <div class="sp-card-foot">
          <span class="sp-threshold">{{ sp.updated_at ? `最近索引 ${sp.updated_at}` : '暂无索引' }}</span>
          <span class="sp-link">进入管理 →</span>
        </div>
      </article>
    </div>
    <div v-if="!spaces.length" class="sp-empty">暂无发布区</div>

    <p class="sp-note">两区是同一向量库的两个状态视图，不是两个可分别提问的知识库：企业共享库的文档员工问答可直接引用；草稿区不参与员工检索，也没有独立问答入口（管理员问答始终检索全库）。</p>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import api from '../../api/client'
import AppIcon from '../../components/AppIcon.vue'
import PageHeader from '../../components/PageHeader.vue'

interface SpaceRow {
  key: string
  name: string
  desc: string
  is_default: boolean
  doc_count: number
  chunk_count: number
  section_count: number
  updated_at: string | null
}

const router = useRouter()
const spaces = ref<SpaceRow[]>([])

async function load() {
  try {
    const { data } = await api.get('/spaces')
    spaces.value = data || []
  } catch (e) {
    ElMessage.error((e as Error).message || '发布区列表加载失败')
  }
}

function openSpace(key: string) {
  router.push(`/admin/spaces/${key}`)
}

onMounted(load)
</script>

<style scoped>
/* ---- 页面：知识库发布区 ---- */
.sp-page {
  max-width: 1120px;
  margin: 0 auto;
  width: 100%;
  padding: 0 28px 28px;
  font-variant-numeric: tabular-nums;
}

.sp-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: 20px;
}
.sp-card {
  display: flex;
  flex-direction: column;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  padding: 20px;
  cursor: pointer;
  transition: border-color 0.15s ease, transform 0.15s ease;
}
.sp-card:hover { border-color: var(--zhiku-primary); transform: translateY(-1px); }
.sp-card:focus-visible { outline: 2px solid var(--zhiku-primary); outline-offset: 2px; }
.sp-card-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.sp-card-title {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.sp-card-ic { width: 18px; height: 18px; color: var(--zhiku-ink-2); flex-shrink: 0; }
.sp-card-name {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  color: var(--zhiku-ink);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.sp-badge-default {
  flex-shrink: 0;
  font-family: var(--zhiku-font-mono);
  font-size: 10px;
  line-height: 1;
  color: var(--zhiku-ink-2);
  background: var(--zhiku-surface-2);
  border: 1px solid var(--zhiku-border);
  border-radius: 999px;
  padding: 2px 8px;
}
.sp-card-desc {
  margin: 10px 0 14px;
  font-size: 12px;
  line-height: 1.6;
  color: var(--zhiku-ink-2);
}
.sp-stats {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
  margin-bottom: 14px;
}
.sp-stat {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 8px 10px;
  background: var(--zhiku-surface-2);
  border-radius: var(--zhiku-radius-md);
}
.sp-stat-n {
  font-family: var(--zhiku-font-mono);
  font-size: 16px;
  font-weight: 600;
  color: var(--zhiku-ink);
}
.sp-stat-l { font-size: 10.5px; color: var(--zhiku-ink-3); }
.sp-card-foot {
  margin-top: auto;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  border-top: 1px solid var(--zhiku-border);
  padding-top: 12px;
}
.sp-threshold {
  font-family: var(--zhiku-font-mono);
  font-size: 11px;
  color: var(--zhiku-ink-3);
}
.sp-link {
  font-size: 12px;
  color: var(--zhiku-brand-mid);
  text-decoration: none;
  flex-shrink: 0;
}
.sp-empty {
  padding: 40px;
  text-align: center;
  font-size: 13px;
  color: var(--zhiku-ink-3);
  background: var(--zhiku-card);
  border: 1px dashed var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
}
.sp-note {
  margin: 20px 0 0;
  font-family: var(--zhiku-font-mono);
  font-size: 11px;
  line-height: 1.6;
  color: var(--zhiku-ink-3);
}
</style>
