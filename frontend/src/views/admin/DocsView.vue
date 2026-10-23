<template>
  <!-- 文档管理 v1.5：与设计稿 page-admin-docs 同源（工具行 + 表格卡 + 主按钮） -->
  <div class="docs-page">
    <PageHeader icon="file-text" title="文档管理" sub="上传、切分与向量化入库">
      <template #actions>
        <el-upload
          multiple
          accept=".md,.txt,.pdf,.docx"
          :auto-upload="false"
          :show-file-list="false"
          :on-change="onFiles"
        >
        <button type="button" class="docs-upload-btn">
          <AppIcon name="upload" :size="14" class="docs-upload-ic" />
          <span>上传文档</span>
        </button>
      </el-upload>
      </template>
    </PageHeader>

    <!-- 工具行 -->
    <div class="docs-toolbar">
      <div class="docs-search">
        <AppIcon name="search" :size="14" class="docs-search-ic" />
        <input v-model="search" type="text" placeholder="搜索文件名…">
      </div>
      <div class="docs-seg" role="group" aria-label="类型筛选">
        <button
          v-for="t in extFilters" :key="t" type="button"
          :class="['docs-seg-item', { 'is-active': extFilter === t }]"
          @click="extFilter = t"
        >{{ t }}</button>
      </div>
    </div>

    <!-- 表格卡 -->
    <div class="docs-table-card">
      <div class="docs-thead">
        <div>文件名</div>
        <div>内容节</div>
        <div>切块</div>
        <div>状态</div>
        <div class="docs-col-action">操作</div>
      </div>
      <div v-for="r in filtered" :key="r.source" class="docs-row">
        <div class="docs-file" :title="r.source">
          <AppIcon name="file-text" :size="14" class="docs-file-ic" />
          <span>{{ r.name }}</span>
        </div>
        <div class="docs-cell-2">{{ r.sections }}</div>
        <div class="docs-chunks">{{ r.chunks }}</div>
        <div><span class="docs-badge docs-badge-ready">已就绪</span></div>
        <div class="docs-actions">
          <a href="javascript:void(0)" class="docs-act-del" @click="del(r)">删除</a>
        </div>
      </div>
      <div v-if="!filtered.length" class="docs-empty">知识库暂无文档，请先上传或运行 build 入库</div>
    </div>

    <div class="docs-note">入库后自动切分并向量化（去重幂等）；删除将同步清理向量切块</div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api from '../../api/client'
import AppIcon from '../../components/AppIcon.vue'
import PageHeader from '../../components/PageHeader.vue'

const rows = ref<any[]>([])
const search = ref('')
const extFilter = ref('全部')

const extFilters = ['全部', 'MD', 'PDF', 'DOCX', 'TXT']

const filtered = computed(() =>
  rows.value.filter((r) => {
    if (search.value && !r.name.toLowerCase().includes(search.value.toLowerCase())) return false
    if (extFilter.value !== '全部' && r.ext !== extFilter.value) return false
    return true
  }),
)

async function load() {
  const { data } = await api.get('/docs')
  rows.value = data.map((r: any) => ({
    ...r,
    name: r.source.split(/[\\/]/).pop(),
    ext: (r.source.split('.').pop() || '?').toUpperCase(),
    sections: (r.sections || []).length,
  }))
}

async function onFiles(file: any) {
  const fd = new FormData()
  fd.append('file', file.raw)
  try {
    const { data } = await api.post('/docs', fd, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    ElMessage.success(`入库完成：新增 ${data.added} 块`)
    load()
  } catch {
    /* 拦截器已提示 */
  }
}

async function del(row: any) {
  try {
    await ElMessageBox.confirm(`确认删除「${row.source}」？`, '删除确认', { type: 'warning' })
  } catch {
    return
  }
  const { data } = await api.delete(`/docs/${encodeURIComponent(row.source)}`)
  ElMessage.success(`已删除 ${data.deleted} 块`)
  load()
}

onMounted(load)
</script>

<style scoped>
/* ---- 页面：文档管理 ---- */
.docs-page {
  max-width: 1120px;
  margin: 0 auto;
  width: 100%;
  padding: 0 28px 28px;
}
.docs-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 18px;
}
.docs-crumb {
  font-family: var(--zhiku-font-mono);
  font-size: 11px;
  color: var(--zhiku-ink-3);
  margin-bottom: 6px;
}
.docs-title {
  font-size: 20px;
  font-weight: 600;
  line-height: 1.3;
  color: var(--zhiku-ink);
  margin: 0 0 4px;
}
.docs-sub {
  font-size: 13px;
  color: var(--zhiku-ink-2);
}
.docs-upload-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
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
.docs-upload-btn:hover { background: var(--zhiku-brand-deep); }
.docs-upload-ic { width: 14px; height: 14px; }

/* ---- 工具行 ---- */
.docs-toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 14px;
}
.docs-search {
  width: 240px;
  height: 36px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 12px;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-md);
}
.docs-search:focus-within { border-color: var(--zhiku-ring); }
.docs-search-ic { color: var(--zhiku-ink-3); flex-shrink: 0; }
.docs-search input {
  flex: 1;
  min-width: 0;
  border: none;
  outline: none;
  background: transparent;
  font-family: inherit;
  font-size: 13px;
  color: var(--zhiku-ink);
}
.docs-search input::placeholder { color: var(--zhiku-ink-3); }
.docs-seg {
  display: flex;
  align-items: center;
  gap: 2px;
  height: 36px;
  padding: 3px;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-md);
}
.docs-seg-item {
  height: 28px;
  padding: 0 12px;
  border: none;
  background: transparent;
  border-radius: 7px;
  font-family: inherit;
  font-size: 12.5px;
  color: var(--zhiku-ink-2);
  cursor: pointer;
}
.docs-seg-item.is-active {
  background: var(--zhiku-surface-2);
  color: var(--zhiku-ink);
  font-weight: 500;
}

/* ---- 表格卡 ---- */
.docs-table-card {
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  overflow: hidden;
  box-shadow: var(--zhiku-shadow-1);
  font-variant-numeric: tabular-nums;
}
.docs-thead {
  display: grid;
  grid-template-columns: 1fr 90px 80px 90px 110px;
  align-items: center;
  padding: 10px 16px;
  background: var(--zhiku-surface-2);
  font-size: 12px;
  color: var(--zhiku-ink-2);
}
.docs-row {
  display: grid;
  grid-template-columns: 1fr 90px 80px 90px 110px;
  align-items: center;
  height: 48px;
  padding: 0 16px;
  border-top: 1px solid var(--zhiku-border);
  font-size: 13px;
}
.docs-row:hover { background: var(--zhiku-surface-2); }
.docs-file {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  color: var(--zhiku-ink);
}
.docs-file span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.docs-file-ic { color: var(--zhiku-ink-3); flex-shrink: 0; }
.docs-cell-2 { color: var(--zhiku-ink-2); font-variant-numeric: tabular-nums; }
.docs-chunks {
  font-family: var(--zhiku-font-mono);
  font-variant-numeric: tabular-nums;
  color: var(--zhiku-ink-2);
}
.docs-badge {
  display: inline-block;
  font-family: var(--zhiku-font-mono);
  font-size: 10px;
  line-height: 1;
  padding: 2px 8px;
  border-radius: 999px;
}
.docs-badge-ready { background: var(--zhiku-brand-wash); color: var(--zhiku-brand-mid); }
.docs-actions {
  display: flex;
  align-items: center;
  gap: 12px;
}
.docs-col-action { text-align: right; }
.docs-actions { justify-content: flex-end; }
.docs-actions a { font-size: 12px; text-decoration: none; }
.docs-actions a:hover { text-decoration: underline; }
.docs-act-del { color: var(--zhiku-state-error); }
.docs-note {
  margin-top: 10px;
  font-family: var(--zhiku-font-mono);
  font-size: 11px;
  color: var(--zhiku-ink-3);
}
.docs-empty {
  padding: 36px 16px;
  text-align: center;
  font-size: 13px;
  color: var(--zhiku-ink-3);
  border-top: 1px solid var(--zhiku-border);
}
</style>
