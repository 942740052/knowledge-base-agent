<template>
  <div class="chat-page">
    <div class="chat-head">
      <span class="crumb">kb / 问答</span>
      <el-button size="small" text type="primary" @click="newChat">＋ 新建会话</el-button>
    </div>

    <div class="chat-body">
      <!-- 会话列表（左侧） -->
      <div class="sess-list">
        <div v-if="!sessions.length" class="sl-empty">暂无会话</div>
        <div
          v-for="s in sessions" :key="s.id"
          :class="['sl-item', { on: s.id === threadId }]"
          @click="switchSession(s)"
        >
          <div class="sl-title">{{ s.title || '（无标题）' }}</div>
          <div class="sl-meta">{{ s.turns }} 轮</div>
        </div>
      </div>

      <!-- 消息流 -->
      <div class="chat-main">
        <div class="msg-flow">
          <template v-if="!messages.length">
            <div class="welcome">
              <div class="wl-title">向知库提问…</div>
              <div class="wl-sugg">
                <el-tag v-for="q in suggestions" :key="q" effect="plain" class="wl-tag" @click="ask(q)">
                  {{ q }}
                </el-tag>
              </div>
            </div>
          </template>

          <template v-for="(m, i) in messages" :key="i">
            <div v-if="m.role === 'user'" class="msg-user">{{ m.content }}</div>
            <div v-else class="msg-ai">
              <div class="ai-ans" v-html="m.html"></div>
              <div v-if="m.citations?.length" class="ai-refs">
                <div v-for="c in m.citations" :key="c.no" class="refcard" :id="`ref-${c.no}`">
                  <span class="rc-no">{{ c.no }}</span>
                  <span class="rc-src">{{ c.source }}</span>
                  <span class="rc-loc"># {{ c.section }}</span>
                </div>
              </div>
            </div>
          </template>

          <div v-if="streaming" class="msg-ai">
            <div class="ai-ans" v-html="streamHtml"></div>
            <div class="ai-foot">生成中…</div>
          </div>
        </div>

        <div class="input-bar">
          <el-input
            v-model="input" size="large" placeholder="向知库提问…"
            @keyup.enter="send"
            :disabled="streaming"
          />
          <el-button type="primary" size="large" @click="streaming ? stop() : send()">
            {{ streaming ? '停止' : '发送' }}
          </el-button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import api from '../api/client'
import { chatStream, type Citation, type FinalEvent } from '../api/chat'

interface Msg {
  role: 'user' | 'assistant'
  content: string
  html?: string
  citations?: Citation[]
  route?: string
}

const sessions = ref<any[]>([])
const messages = ref<Msg[]>([])
const threadId = ref('')
const input = ref('')
const streaming = ref(false)
const streamHtml = ref('')
let abort: AbortController | null = null

const suggestions = [
  '这个知识库覆盖了哪些内容？',
  '文档是如何切分和向量化的？',
  '检索用的什么策略？阈值是多少？',
]

// 把 [n] 转成可点击引用角标（对齐 web.bootstrap.citeify 语义）
function citeify(text: string): string {
  return text.replace(/\[(\d+)\]/g, (_, n) => `<sup class="cite"><a href="#ref-${n}">[${n}]</a></sup>`)
}

function esc(s: string): string {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}

async function loadSessions() {
  const { data } = await api.get('/sessions')
  sessions.value = data
}

async function newChat() {
  threadId.value = crypto.randomUUID()
  messages.value = []
}

async function switchSession(s: any) {
  threadId.value = s.id
  const { data } = await api.get(`/sessions/${s.id}/history`)
  messages.value = data.map((h: any) => ({
    role: 'assistant' as const,
    content: h.answer,
    html: citeify(esc(h.answer)),
    citations: h.citations || [],
    route: h.refused ? 'refuse' : 'kb',
  }))
  // 交错插入问题
  const merged: Msg[] = []
  data.forEach((h: any) => {
    merged.push({ role: 'user', content: h.question })
    merged.push({
      role: 'assistant', content: h.answer,
      html: citeify(esc(h.answer)), citations: h.citations || [],
    })
  })
  messages.value = merged
}

async function ask(q: string) {
  input.value = q
  await send()
}

async function send() {
  const q = input.value.trim()
  if (!q || streaming.value) return
  messages.value.push({ role: 'user', content: q })
  input.value = ''
  streaming.value = true
  streamHtml.value = ''

  if (!threadId.value) threadId.value = crypto.randomUUID()
  let full = ''
  abort = chatStream(
    q,
    threadId.value,
    (delta) => {
      full += delta
      streamHtml.value = citeify(esc(full))
    },
    (final: FinalEvent) => {
      // 终态：无 token 事件的分支（拒答/闲聊）也从 final.answer 补全
      const answer = final.answer || full
      messages.value.push({
        role: 'assistant', content: answer,
        html: citeify(esc(answer)),
        citations: final.citations || [],
        route: final.route,
      })
      streaming.value = false
      streamHtml.value = ''
      loadSessions()
    },
  )
}

function stop() {
  abort?.abort()
  streaming.value = false
}

onMounted(() => {
  loadSessions()
})
</script>

<style scoped>
.chat-page { display: flex; flex-direction: column; height: 100%; max-width: var(--content-w-chat); margin: 0 auto; width: 100%; }
.chat-head {
  display: flex; justify-content: space-between; align-items: center;
  padding-bottom: 12px; border-bottom: 1px solid var(--border); margin-bottom: 16px;
}
.crumb { font-family: var(--mono); font-size: 12px; color: var(--text2); }
.chat-body { flex: 1; display: flex; gap: 16px; min-height: 0; }
.sess-list {
  width: 220px; background: var(--panel); border: 1px solid var(--border);
  border-radius: var(--radius-card); padding: 8px; overflow-y: auto; flex-shrink: 0;
}
.sl-item {
  padding: 10px 12px; border-radius: var(--radius-comp); cursor: pointer;
  transition: background var(--dur) var(--ease);
}
.sl-item:hover { background: var(--panel2); }
.sl-item.on { background: rgba(16,185,129,.1); }
.sl-title { font-size: 13px; color: var(--text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.sl-meta { font-family: var(--mono); font-size: 10px; color: var(--text3); margin-top: 2px; }
.sl-empty { color: var(--text3); font-size: 12px; padding: 12px; }
.chat-main { flex: 1; display: flex; flex-direction: column; min-width: 0; }
.msg-flow { flex: 1; overflow-y: auto; display: flex; flex-direction: column; gap: 16px; padding-bottom: 16px; }
.welcome { text-align: center; margin-top: 80px; }
.wl-title { font-size: 20px; font-weight: 600; color: var(--text); }
.wl-sugg { margin-top: 20px; display: flex; flex-direction: column; gap: 8px; align-items: center; }
.wl-tag { cursor: pointer; font-size: 13px; }
.msg-user {
  align-self: flex-end; background: var(--brand); color: #fff;
  padding: 10px 16px; border-radius: 16px 16px 4px 16px; max-width: 70%;
}
.msg-ai {
  align-self: flex-start; background: var(--panel); border: 1px solid var(--border);
  border-radius: var(--radius-card); padding: 16px 18px; max-width: 92%;
}
.ai-ans :deep(.cite) {
  font-family: var(--mono); font-size: 11px; color: var(--brand); cursor: pointer;
  border-bottom: 1px dotted var(--brand); padding: 0 2px;
}
.ai-refs { margin-top: 10px; display: grid; gap: 8px; }
.refcard {
  border: 1px solid var(--border); border-left: 3px solid var(--brand);
  border-radius: var(--radius-comp); padding: 8px 12px; font-size: 12px;
}
.refcard:target { box-shadow: 0 0 0 3px rgba(16,185,129,.15); }
.rc-no {
  display: inline-flex; align-items: center; justify-content: center; width: 16px; height: 16px;
  background: var(--brand); color: #fff; border-radius: var(--radius-tag);
  font-size: 10px; margin-right: 8px;
}
.rc-src { font-weight: 600; color: var(--text); }
.rc-loc { font-family: var(--mono); font-size: 10px; color: var(--text3); margin-left: 8px; }
.ai-foot { font-size: 12px; color: var(--text2); margin-top: 8px; }
.input-bar { display: flex; gap: 8px; padding-top: 12px; }
.input-bar .el-input { flex: 1; }
</style>
