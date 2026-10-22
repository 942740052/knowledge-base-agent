<template>
  <div class="page" style="max-width: var(--content-w); margin: 0 auto">
    <div class="page-title">文档管理</div>
    <div class="upload-zone">
      <el-upload
        drag multiple
        accept=".md,.txt,.pdf,.docx"
        :auto-upload="false"
        :on-change="onFiles"
      >
        <el-icon size="28" color="var(--brand)"><UploadFilled /></el-icon>
        <div class="uz-title">拖入文件，或点击选择上传</div>
        <div class="uz-sub">支持 md / txt / pdf / docx · 入库后自动切分并向量化 · 去重幂等</div>
      </el-upload>
    </div>

    <el-table v-if="rows.length" :data="rows" size="default" stripe>
      <el-table-column prop="name" label="来源" min-width="220">
        <template #default="{ row }">
          <el-tag size="small" effect="plain" type="success">{{ row.ext }}</el-tag>
          <span class="src-name">{{ row.name }}</span>
        </template>
      </el-table-column>
      <el-table-column prop="chunks" label="块数" width="90" align="center" />
      <el-table-column label="操作" width="90" align="center">
        <template #default="{ row }">
          <el-button size="small" type="danger" text @click="del(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>
    <div v-else class="empty">知识库暂无文档，请先上传或运行 build 入库。</div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { UploadFilled } from '@element-plus/icons-vue'
import api from '../../api/client'

const rows = ref<any[]>([])

async function load() {
  const { data } = await api.get('/docs')
  rows.value = data.map((r: any) => ({
    ...r,
    name: r.source.split(/[\\/]/).pop(),
    ext: (r.source.split('.').pop() || '?').toUpperCase(),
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
.page-title { font-size: 16px; font-weight: 600; margin-bottom: 16px; }
.upload-zone { margin-bottom: 20px; }
.uz-title { font-size: 14px; color: var(--text2); }
.uz-sub { font-family: var(--mono); font-size: 11px; color: var(--text3); margin-top: 4px; }
.src-name { margin-left: 8px; font-size: 13px; }
.empty { color: var(--text2); padding: 40px; text-align: center; }
</style>
