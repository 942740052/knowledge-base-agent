<template>
  <!-- 问答 v1.5：与设计稿 page-chat-welcome / page-chat-thread 双态同源 -->
  <div class="chat-shell">
    <!-- 左：会话栏 -->
    <aside class="chat-sessions">
      <div class="cs-head">
        <span class="cs-title">会话</span>
        <button type="button" class="cs-new" @click="newChat">＋ 新建</button>
      </div>
      <div class="cs-list">
        <button
          v-for="s in sessions" :key="s.id"
          type="button" :class="['cs-item', { 'is-active': s.id === threadId }]"
          @click="switchSession(s)"
        >
          <span class="cs-item-title">{{ s.title || '（无标题）' }}</span>
          <span class="cs-item-meta">{{ s.turns }} 轮 · {{ fmtTime(s.updated_at) }}</span>
        </button>
        <div v-if="!sessions.length" class="cs-empty">暂无会话</div>
      </div>
    </aside>

    <!-- 右：主区 -->
    <section class="chat-main">
      <!-- 欢迎态：无消息且未流式 -->
      <div v-if="!messages.length && !streaming" class="chat-welcome-zone">
        <div class="chat-welcome">
          <div class="cw-eyebrow">kb / 问答</div>
          <h1 class="cw-title">向知识库提问</h1>
          <p class="cw-sub">回答基于知识库检索生成，并附 <span class="cw-cite">[n]</span> 引用溯源</p>
          <div class="cw-chips">
            <button v-for="q in suggestions" :key="q" type="button" class="cw-chip" @click="ask(q)">
              {{ q }}
            </button>
          </div>
        </div>
      </div>

      <!-- 对话态：消息流 -->
      <div v-else ref="flowEl" class="chat-thread-zone">
        <template v-for="(m, i) in messages" :key="i">
          <div v-if="m.role === 'user'" class="msg-user">{{ m.content }}</div>
          <div v-else class="msg-ai">
            <div class="ma-ans" v-html="m.html"></div>
            <div v-if="showCites && m.citations?.length" class="ma-refs">
              <div class="mar-head">引用来源 · {{ m.citations.length }}</div>
              <div v-for="g in groupCites(m.citations)" :key="g.file" class="ma-ref">
                <div class="mar-doc-row">
                  <span class="mar-file">{{ g.file }}</span>
                  <span v-if="g.items.length > 1" class="mar-count">{{ g.items.length }} 处</span>
                </div>
                <div class="mar-secs">
                  <span
                    v-for="c in g.items"
                    :key="c.no"
                    :id="`ref-${c.no}`"
                    class="mar-sec"
                    :title="c.section"
                  ><span class="mar-no">{{ c.no }}</span><span class="mar-sec-t">{{ c.section }}</span></span>
                </div>
              </div>
            </div>
          </div>
        </template>

        <div v-if="streaming" class="msg-ai">
          <div v-if="streamHtml" class="ma-ans" v-html="streamHtml"></div>
          <div v-else class="ma-skeleton">
            <span class="sk-bar" style="width: 82%"></span>
            <span class="sk-bar" style="width: 95%"></span>
            <span class="sk-bar" style="width: 60%"></span>
          </div>
          <div class="ma-stream-foot">生成中…</div>
        </div>
      </div>

      <!-- 底部输入卡 -->
      <div class="chat-input-zone">
        <div class="chat-input-card">
          <input
            v-model="input" type="text" class="ci-field" placeholder="向知识库提问…"
            :disabled="streaming"
            @keydown.enter.exact.prevent="send"
          >
          <button type="button" class="ci-send" @click="streaming ? stop() : send()">
            <AppIcon name="send" :size="14" class="ci-send-ic" />
            <span>{{ streaming ? '停止' : '发送' }}</span>
          </button>
        </div>
        <div class="ci-hint">Enter 发送 · Shift+Enter 换行</div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { nextTick, onMounted, ref, watch } from 'vue'
import api from '../api/client'
import AppIcon from '../components/AppIcon.vue'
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
const flowEl = ref<HTMLElement | null>(null)
const showCites = ref(localStorage.getItem('zhiku_pref_cite') !== 'off')
let abort: AbortController | null = null

const suggestions = [
  '这个知识库覆盖了哪些内容？',
  '文档是如何切分和向量化的？',
  '检索用的什么策略？阈值是多少？',
  '怎么上传新文档？',
]

// 把 [n] 转成可点击引用角标（对齐 web.bootstrap.citeify 语义）
function citeify(text: string): string {
  return text.replace(/\[(\d+)\]/g, (_, n) => `<sup class="ma-cite"><a href="#ref-${n}">[${n}]</a></sup>`)
}

// 来源卡聚合：同一文件多片段合并为一张卡，仅显示文件名（完整路径冗长且重复暴露盘符）
function groupCites(citations: Array<{ no: number; source: string; section: string }>) {
  const order: string[] = []
  const map = new Map<string, { file: string; items: Array<{ no: number; section: string }> }>()
  for (const c of citations) {
    const file = c.source.replace(/^.*[\\/]/, '')
    let g = map.get(file)
    if (!g) {
      g = { file, items: [] }
      map.set(file, g)
      order.push(file)
    }
    g.items.push({ no: c.no, section: c.section })
  }
  return order.map((f) => map.get(f)!)
}

function esc(s: string): string {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}

// 极简 markdown 加粗：**text** → <strong>（在 esc 之后执行，** 原样保留，无注入风险）
function bold(s: string): string {
  return s.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
}

// 渲染答案：转义 → 加粗 → 空行分段（对齐设计稿 .ma-ans p 排版）→ 引用角标
function renderAnswer(text: string): string {
  return text
    .split(/\n{2,}/)
    .map((p) => `<p>${citeify(bold(esc(p))).replace(/\n/g, '<br>')}</p>`)
    .join('')
}

async function loadSessions() {
  const { data } = await api.get('/sessions')
  sessions.value = data
}

// 依据后端 updated_at 生成短时间：今天 → HH:MM，否则 MM-DD
function fmtTime(v?: string) {
  if (!v) return ''
  const d = new Date(v.replace(' ', 'T'))
  if (isNaN(d.getTime())) return v
  const now = new Date()
  const p = (n: number) => String(n).padStart(2, '0')
  if (d.toDateString() === now.toDateString()) return `${p(d.getHours())}:${p(d.getMinutes())}`
  return `${p(d.getMonth() + 1)}-${p(d.getDate())}`
}

async function newChat() {
  threadId.value = crypto.randomUUID()
  messages.value = []
}

// 拉取指定会话历史并按问答交错重建消息流
async function loadHistory(id: string) {
  const { data } = await api.get(`/sessions/${id}/history`)
  const merged: Msg[] = []
  data.forEach((h: any) => {
    merged.push({ role: 'user', content: h.question })
    merged.push({
      role: 'assistant', content: h.answer,
      html: renderAnswer(h.answer), citations: h.citations || [],
      route: h.refused ? 'refuse' : 'kb',
    })
  })
  messages.value = merged
}

async function switchSession(s: any) {
  threadId.value = s.id
  await loadHistory(s.id)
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
      streamHtml.value = renderAnswer(full)
    },
    (final: FinalEvent) => {
      // 终态：无 token 事件的分支（拒答/闲聊）也从 final.answer 补全
      const answer = final.answer || full
      messages.value.push({
        role: 'assistant', content: answer,
        html: renderAnswer(answer),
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

// 流式与消息变化时滚动到底部
watch(
  [streamHtml, () => messages.value.length],
  () => {
    nextTick(() => {
      if (flowEl.value) flowEl.value.scrollTop = flowEl.value.scrollHeight
    })
  },
)

onMounted(async () => {
  loadSessions()
  // 续聊入口：会话列表「查看」写入 zhiku_thread，这里恢复该会话上下文
  const pending = localStorage.getItem('zhiku_thread')
  if (pending) {
    localStorage.removeItem('zhiku_thread')
    threadId.value = pending
    await loadHistory(pending)
  }
})
</script>

<style scoped>
/* ---- 问答壳：左会话栏 + 右主区（设计稿 chat-shell） ---- */
.chat-shell {
  height: 100%;
  min-height: 0;
  display: flex;
  gap: 20px;
}

/* ---- 左：会话栏 ---- */
.chat-sessions {
  width: 240px;
  flex-shrink: 0;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.cs-head {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 14px 10px;
}
.cs-title { font-size: 13px; font-weight: 600; color: var(--zhiku-ink); }
.cs-new {
  border: none;
  background: transparent;
  font-family: inherit;
  font-size: 12px;
  color: var(--zhiku-brand-mid);
  padding: 4px 8px;
  border-radius: var(--zhiku-radius-md);
  cursor: pointer;
}
.cs-new:hover { background: var(--zhiku-surface-2); }
.cs-list {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 2px 8px 10px;
}
.cs-item {
  display: block;
  width: 100%;
  text-align: left;
  border: none;
  background: transparent;
  font-family: inherit;
  padding: 10px 12px;
  border-radius: var(--zhiku-radius-md);
  cursor: pointer;
}
.cs-item:hover { background: var(--zhiku-surface-2); }
.cs-item.is-active { background: var(--zhiku-brand-wash); }
.cs-item-title {
  display: block;
  font-size: 13px;
  color: var(--zhiku-ink);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.cs-item-meta {
  display: block;
  margin-top: 3px;
  font-family: var(--zhiku-font-mono);
  font-size: 10px;
  color: var(--zhiku-ink-3);
}
.cs-empty { color: var(--zhiku-ink-3); font-size: 12px; padding: 10px 12px; }

/* ---- 右：主区 ---- */
.chat-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}
.chat-welcome-zone {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  justify-content: center;
  padding-bottom: 56px;
}
.chat-welcome { max-width: 560px; }
.cw-eyebrow {
  font-family: var(--zhiku-font-mono);
  font-size: 11px;
  letter-spacing: 1px;
  color: var(--zhiku-ink-3);
}
.cw-title {
  margin: 10px 0 0;
  font-size: 26px;
  font-weight: 600;
  line-height: 1.3;
  color: var(--zhiku-ink);
}
.cw-sub {
  margin: 10px 0 0;
  font-size: 14px;
  line-height: 1.6;
  color: var(--zhiku-ink-2);
}
.cw-cite {
  font-family: var(--zhiku-font-mono);
  font-size: 12px;
  font-weight: 600;
  color: var(--zhiku-brand-mid);
}
.cw-chips {
  margin-top: 22px;
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}
.cw-chip {
  border: 1px solid var(--zhiku-border);
  background: var(--zhiku-card);
  border-radius: var(--zhiku-radius-md);
  padding: 8px 14px;
  font-family: inherit;
  font-size: 13px;
  color: var(--zhiku-ink-2);
  cursor: pointer;
}
.cw-chip:hover { border-color: var(--zhiku-primary); }

/* ---- 对话态：消息流 ---- */
.chat-thread-zone {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 4px 4px 16px 0;
}
.msg-user {
  align-self: flex-end;
  max-width: 70%;
  background: var(--zhiku-brand-mid);
  color: var(--zhiku-primary-foreground);
  font-size: 14px;
  line-height: 1.6;
  padding: 10px 16px;
  border-radius: 16px 16px 4px 16px;
}
.msg-ai {
  align-self: flex-start;
  max-width: 92%;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  padding: 16px 18px;
}
.ma-ans :deep(p) {
  margin: 0 0 10px;
  font-size: 14px;
  line-height: 1.75;
  color: var(--zhiku-ink);
}
.ma-ans :deep(p:last-child) { margin-bottom: 0; }
.ma-cite {
  font-family: var(--zhiku-font-mono);
  font-size: 11px;
  margin: 0 1px;
}
.ma-cite :deep(a),
:deep(.ma-cite a) {
  color: var(--zhiku-brand-mid);
  text-decoration: none;
  border-bottom: 1px dotted var(--zhiku-brand-mid);
}
.ma-refs {
  margin-top: 12px;
  display: grid;
  gap: 8px;
}
.mar-head {
  font-family: var(--zhiku-font-mono);
  font-size: 11px;
  letter-spacing: 0.04em;
  color: var(--zhiku-ink-3);
}
.ma-ref {
  border: 1px solid var(--zhiku-border);
  border-left: 3px solid var(--zhiku-primary);
  border-radius: var(--zhiku-radius-md);
  padding: 8px 12px;
  display: grid;
  gap: 6px;
}
.mar-doc-row { display: flex; align-items: center; gap: 8px; }
.mar-file {
  font-family: var(--zhiku-font-mono);
  font-size: 12px;
  font-weight: 600;
  color: var(--zhiku-ink);
}
.mar-count {
  font-family: var(--zhiku-font-mono);
  font-size: 10px;
  color: var(--zhiku-primary);
  background: var(--zhiku-brand-wash);
  border-radius: 999px;
  padding: 1px 7px;
}
.mar-secs { display: flex; flex-wrap: wrap; gap: 6px; }
.mar-sec {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  max-width: 100%;
  background: var(--zhiku-surface-2);
  border-radius: 999px;
  padding: 3px 10px 3px 3px;
  font-size: 11px;
  color: var(--zhiku-ink-2);
  overflow: hidden;
}
.mar-sec-t { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.mar-sec:target { box-shadow: 0 0 0 2px var(--zhiku-brand-mid); }
.mar-no {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 16px;
  height: 16px;
  flex-shrink: 0;
  background: var(--zhiku-primary);
  color: var(--zhiku-primary-foreground);
  border-radius: var(--zhiku-radius-sm);
  font-family: var(--zhiku-font-mono);
  font-size: 10px;
}

/* ---- 流式占位（克制：骨架条，无发光） ---- */
.ma-skeleton { display: grid; gap: 8px; }
.sk-bar {
  display: block;
  height: 12px;
  border-radius: 999px;
  background: var(--zhiku-surface-2);
}
.ma-stream-foot {
  margin-top: 10px;
  font-family: var(--zhiku-font-mono);
  font-size: 11px;
  color: var(--zhiku-ink-3);
}

/* ---- 底部输入卡 ---- */
.chat-input-zone { flex-shrink: 0; }
.chat-input-card {
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  box-shadow: var(--zhiku-shadow-1);
  padding: 12px 14px;
  display: flex;
  align-items: center;
  gap: 10px;
}
.ci-field {
  flex: 1;
  min-width: 0;
  border: none;
  outline: none;
  background: transparent;
  font-family: inherit;
  font-size: 15px;
  color: var(--zhiku-ink);
}
.ci-field::placeholder { color: var(--zhiku-ink-3); }
.ci-send {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 6px;
  border: none;
  background: var(--zhiku-brand-mid);
  color: var(--zhiku-primary-foreground);
  font-family: inherit;
  font-size: 14px;
  font-weight: 600;
  padding: 10px 20px;
  border-radius: var(--zhiku-radius-md);
  cursor: pointer;
}
.ci-send:hover { background: var(--zhiku-brand-deep); }
.ci-send-ic { width: 14px; height: 14px; display: block; }
.ci-hint {
  margin-top: 8px;
  font-family: var(--zhiku-font-mono);
  font-size: 11px;
  color: var(--zhiku-ink-3);
}
</style>
