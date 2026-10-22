<template>
  <div class="page" style="max-width: var(--content-w); margin: 0 auto">
    <div class="page-title">知识库空间</div>
    <div class="space-grid">
      <div v-for="sp in spaces" :key="sp.name" class="space-card" :class="{ on: sp.is_default }">
        <div class="sc-head">
          <span class="dot" :class="{ dim: !sp.is_default }"></span>
          <b class="mono">{{ sp.name }}</b>
          <el-tag v-if="sp.is_default" size="small" type="success" effect="plain">默认</el-tag>
        </div>
      </div>
    </div>
    <div v-if="!spaces.length" class="empty">暂无空间</div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import api from '../../api/client'

const spaces = ref<any[]>([])
onMounted(async () => {
  const { data } = await api.get('/admin/spaces')
  spaces.value = data
})
</script>

<style scoped>
.page-title { font-size: 16px; font-weight: 600; margin-bottom: 16px; }
.space-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 14px; }
.space-card {
  background: var(--panel); border: 1px solid var(--border); border-radius: var(--radius-card);
  padding: 16px 18px;
}
.space-card.on { border-color: var(--brand); box-shadow: 0 0 0 3px rgba(16,185,129,.12); }
.sc-head { display: flex; align-items: center; gap: 8px; font-size: 13px; }
.dot { width: 7px; height: 7px; border-radius: 50%; background: var(--brand); }
.dot.dim { background: var(--text3); }
.mono { font-family: var(--mono); }
.empty { color: var(--text2); padding: 40px; text-align: center; }
</style>
