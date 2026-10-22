<template>
  <div class="page" style="max-width: var(--content-w); margin: 0 auto">
    <div class="page-title">运行日志</div>
    <div class="log-filter">
      <el-radio-group v-model="level" @change="load">
        <el-radio-button label="ALL">ALL</el-radio-button>
        <el-radio-button label="INFO">INFO</el-radio-button>
        <el-radio-button label="WARN">WARN</el-radio-button>
      </el-radio-group>
    </div>
    <div class="term">
      <div v-for="(l, i) in lines" :key="i" class="ln">
        <span class="lv" :class="l.level.toLowerCase()">{{ l.level }}</span>
        <span class="md">{{ l.module }}</span>
        <span class="msg">{{ l.message }}</span>
      </div>
      <div v-if="!lines.length" class="empty">暂无日志</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import api from '../../api/client'

const level = ref('ALL')
const lines = ref<any[]>([])

async function load() {
  const { data } = await api.get('/admin/logs', { params: { level: level.value } })
  lines.value = data
}

onMounted(load)
</script>

<style scoped>
.page-title { font-size: 16px; font-weight: 600; margin-bottom: 16px; }
.log-filter { margin-bottom: 12px; }
.term {
  background: var(--panel); border: 1px solid var(--border); border-radius: var(--radius-card);
  padding: 14px 18px; font-size: 12px; line-height: 2; font-family: var(--mono);
  max-height: 60vh; overflow-y: auto;
}
.ln { display: flex; gap: 12px; }
.lv { width: 48px; flex-shrink: 0; }
.lv.info { color: var(--brand); }
.lv.warn { color: var(--warn); }
.lv.raw { color: var(--text3); }
.md { width: 140px; color: var(--text3); overflow: hidden; text-overflow: ellipsis; flex-shrink: 0; }
.msg { color: var(--text2); }
.empty { color: var(--text3); text-align: center; padding: 20px; }
</style>
