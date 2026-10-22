<template>
  <div class="sessions-page" style="max-width: 900px; margin: 0 auto">
    <div class="page-title">会话列表</div>
    <div v-if="!sessions.length" class="empty">暂无会话记录，请先在问答页提问。</div>
    <div v-for="s in sessions" :key="s.id" class="sess-card">
      <div class="sc-head">
        <span class="sc-title"># {{ s.title || '（无标题）' }}</span>
        <div class="sc-right">
          <span class="sc-meta">{{ s.turns }} 轮 · {{ s.updated_at }}</span>
          <el-button size="small" type="primary" text @click="continueChat(s)">续聊</el-button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import api from '../api/client'

const sessions = ref<any[]>([])
const router = useRouter()

async function load() {
  const { data } = await api.get('/sessions')
  sessions.value = data
}

function continueChat(s: any) {
  // 续聊：跳问答页并绑定 thread_id（借 localStorage 传递）
  localStorage.setItem('zhiku_thread', s.id)
  router.push('/')
}

onMounted(load)
</script>

<style scoped>
.page-title { font-size: 16px; font-weight: 600; margin-bottom: 16px; }
.empty { color: var(--text2); padding: 40px; text-align: center; }
.sess-card {
  background: var(--panel); border: 1px solid var(--border); border-radius: var(--radius-card);
  padding: 14px 18px; margin-bottom: 12px;
}
.sc-head { display: flex; justify-content: space-between; align-items: center; }
.sc-title { font-size: 14px; font-weight: 500; color: var(--text); }
.sc-right { display: flex; align-items: center; gap: 12px; }
.sc-meta { font-family: var(--mono); font-size: 11px; color: var(--text3); }
</style>
