<template>
  <!-- 问答 v1.6：与设计稿 page-chat-welcome / page-chat-thread 双态同源
       会话列表已上移至应用壳侧栏，本页为全宽单栏；欢迎态居中 720px 大输入卡，对话态 860px 消息流 -->
  <div class="pgt-root">
    <!-- ============ 欢迎态：无消息且未流式 ============ -->
    <div v-if="!messages.length && !streaming" class="pgt-welcome-zone">
      <div class="pgt-welcome">
        <div class="pw-badge" aria-hidden="true"><AppIcon name="library" :size="18" /></div>
        <h1 class="pw-title">Hi，我是知库，让你的知识触手可及</h1>
        <p class="pw-sub">基于企业知识库的检索问答，回答附 <span class="pw-cite">[n]</span> 引用，全程可溯源</p>

        <div class="pw-input-card">
          <textarea
            v-model="input" rows="2" class="pw-field"
            placeholder="向知识库提问…" :disabled="streaming"
            @keydown.enter.exact.prevent="send"
          ></textarea>
          <div class="pw-toolbar">
            <button type="button" class="pw-model" title="当前对话模型">
              <AppIcon name="zap" :size="12" />
              <span>{{ modelLabel }}</span>
            </button>
            <button type="button" class="pw-attach" title="附件解析即将上线" @click="onAttach">
              <AppIcon name="paperclip" :size="14" />
            </button>
            <button
              type="button" class="pw-send" :class="{ 'is-stop': streaming }"
              :disabled="!input.trim() && !streaming"
              @click="streaming ? stop() : send()"
            >
              <AppIcon :name="streaming ? 'square' : 'arrow-up'" :size="14" />
            </button>
          </div>
        </div>

        <div class="pw-chips">
          <button v-for="q in suggestions" :key="q" type="button" class="pw-chip" @click="ask(q)">
            {{ q }}
          </button>
        </div>
      </div>
    </div>

    <!-- ============ 对话态：消息流 ============ -->
    <template v-else>
      <div ref="flowEl" class="pgt-thread-zone">
        <div class="pgt-flow">
          <template v-for="(m, i) in messages" :key="i">
            <div v-if="m.role === 'user'" class="msg-user">{{ m.content }}</div>
            <div v-else class="msg-ai">
              <div class="ma-ans" v-html="m.html"></div>
              <div v-if="showCites && m.citations?.length" class="ma-refs">
                <div class="mar-head">引用来源 · {{ m.citations.length }}</div>
                <div v-for="g in groupCites(m.citations)" :key="g.file" class="ma-ref">
                  <div class="mar-doc-row">
                    <AppIcon name="file-text" :size="14" class="mar-ic" />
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
              <div v-if="m.citations?.length" class="ma-artifact">
                <router-link to="/artifacts" class="ma-artifact-link">
                  查看产物 <AppIcon name="arrow-right" :size="12" />
                </router-link>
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
      </div>

      <!-- 对话态底部输入区（吸底） -->
      <div class="pgt-input-zone">
        <div class="pgt-input-card">
          <textarea
            v-model="input" rows="1" class="pgt-field"
            placeholder="向知识库提问…" :disabled="streaming"
            @keydown.enter.exact.prevent="send"
          ></textarea>
          <div class="pgt-toolbar">
            <button type="button" class="pgt-model" title="当前对话模型">
              <AppIcon name="zap" :size="12" />
              <span>{{ modelLabel }}</span>
            </button>
            <button type="button" class="pgt-attach" title="附件解析即将上线" @click="onAttach">
              <AppIcon name="paperclip" :size="14" />
            </button>
            <button
              type="button" class="pgt-send" :class="{ 'is-stop': streaming }"
              :disabled="!input.trim() && !streaming"
              @click="streaming ? stop() : send()"
            >
              <AppIcon :name="streaming ? 'square' : 'arrow-up'" :size="14" />
            </button>
          </div>
        </div>
        <div class="pgt-hint">Enter 发送 · Shift+Enter 换行</div>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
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

const route = useRoute()
const messages = ref<Msg[]>([])
const threadId = ref('')
const input = ref('')
const streaming = ref(false)
const streamHtml = ref('')
const flowEl = ref<HTMLElement | null>(null)
const showCites = ref(localStorage.getItem('zhiku_pref_cite') !== 'off')
let abort: AbortController | null = null

// 模型角标（welcome-card 顶部右侧）：直接读当前配置的对话模型名
const modelLabel = computed(() => localStorage.getItem('zhiku_model') || 'kb-agent')

const suggestions = [
  '这个知识库覆盖了哪些内容？',
  '文档是如何切分和向量化的？',
  '检索用的什么策略？阈值是多少？',
  '怎么上传新文档？',
]

// 智能体页入口：预设开场白（frontend 常量，不落库）
const AGENT_STARTERS: Record<string, string> = {
  quick: '',
  deep: '请分步骤推理：',
  kb: '知识库里关于什么内容比较全？',
  data: '帮我查一下员工花名册里都有谁？',
}

function onAttach() {
  ElMessage.info('附件解析即将上线')
}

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
      // 通知应用壳侧栏刷新会话列表
      window.dispatchEvent(new Event('zhiku:sessions-updated'))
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
  // 续聊入口 1：会话列表「查看」写入 zhiku_thread
  const pending = localStorage.getItem('zhiku_thread')
  if (pending) {
    localStorage.removeItem('zhiku_thread')
    threadId.value = pending
    await loadHistory(pending)
  }
  // 续聊入口 2：侧栏会话点击 → /?thread=<id>
  const tid = route.query.thread as string | undefined
  if (tid && tid !== threadId.value) {
    threadId.value = tid
    await loadHistory(tid)
  }
  // 智能体入口：/?agent=<key> → 预填开场白
  const agent = route.query.agent as string | undefined
  if (agent && AGENT_STARTERS[agent]) {
    input.value = AGENT_STARTERS[agent]
  }
})

// 侧栏切换会话：/ 的 thread query 变化时重载
watch(
  () => route.query.thread,
  async (tid) => {
    if (route.name !== 'chat') return
    if (tid && typeof tid === 'string' && tid !== threadId.value) {
      threadId.value = tid
      await loadHistory(tid)
    }
  },
)
</script>

<style scoped>
.pgt-root {
  height: 100%;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

/* ============ 欢迎态 ============ */
.pgt-welcome-zone {
  flex: 1;
  min-height: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 32px 24px;
  overflow-y: auto;
}
.pgt-welcome { width: 720px; max-width: 100%; display: flex; flex-direction: column; align-items: center; }
.pw-badge {
  width: 44px; height: 44px;
  border-radius: var(--zhiku-radius-md);
  background: var(--zhiku-brand-wash);
  color: var(--zhiku-brand-mid);
  display: flex; align-items: center; justify-content: center;
  margin-bottom: 16px;
}
.pw-title { margin: 0 0 8px; font-size: 30px; line-height: 1.2; font-weight: 600; letter-spacing: -.015em; text-align: center; }
.pw-sub { margin: 0 0 28px; font-size: 14px; color: var(--zhiku-muted-foreground); text-align: center; }
.pw-cite {
  font-family: var(--zhiku-font-mono); font-size: 11px;
  color: var(--zhiku-brand-mid); background: var(--zhiku-brand-wash);
  border-radius: 999px; padding: 1px 5px;
}
.pw-input-card {
  width: 100%;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  box-shadow: var(--zhiku-shadow-1);
  padding: 12px 12px 8px;
  display: flex; flex-direction: column; gap: 6px;
  transition: box-shadow .15s ease;
}
.pw-input-card:focus-within { box-shadow: var(--zhiku-shadow-2); }
.pw-field {
  width: 100%;
  border: none; outline: none; resize: none;
  background: transparent;
  font-family: inherit; font-size: 14px; line-height: 1.6;
  color: var(--zhiku-ink);
}
.pw-field::placeholder { color: var(--zhiku-ink-3); }
.pw-toolbar { display: flex; align-items: center; gap: 8px; }
.pw-model {
  display: inline-flex; align-items: center; gap: 5px;
  border: 1px solid var(--zhiku-border); background: transparent;
  border-radius: 999px; padding: 4px 10px;
  font-family: var(--zhiku-font-mono); font-size: 11px;
  color: var(--zhiku-ink-2); cursor: default;
}
.pw-attach, .pgt-attach {
  width: 28px; height: 28px; margin-left: auto;
  display: inline-flex; align-items: center; justify-content: center;
  border: none; background: transparent;
  border-radius: 6px; color: var(--zhiku-ink-3); cursor: pointer;
}
.pw-attach:hover, .pgt-attach:hover { background: var(--zhiku-surface-2); color: var(--zhiku-ink-2); }
.pw-send, .pgt-send {
  width: 30px; height: 30px;
  display: inline-flex; align-items: center; justify-content: center;
  border: none; border-radius: var(--zhiku-radius-md);
  background: var(--zhiku-primary); color: var(--zhiku-primary-foreground);
  cursor: pointer; transition: opacity .15s ease, background-color .15s ease;
}
.pw-send:disabled, .pgt-send:disabled { opacity: .45; cursor: not-allowed; }
.pw-send.is-stop, .pgt-send.is-stop { background: var(--zhiku-state-error); }
.pw-chips { display: flex; flex-wrap: wrap; justify-content: center; gap: 8px; margin-top: 18px; }
.pw-chip {
  border: 1px solid var(--zhiku-border); background: var(--zhiku-card);
  border-radius: 999px; padding: 7px 14px;
  font-family: inherit; font-size: 13px; color: var(--zhiku-ink-2);
  cursor: pointer; transition: background-color .15s ease, color .15s ease, border-color .15s ease;
}
.pw-chip:hover { background: var(--zhiku-brand-wash); color: var(--zhiku-brand-mid); border-color: transparent; }

/* ============ 对话态 ============ */
.pgt-thread-zone {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 28px 24px 12px;
}
.pgt-flow { width: 860px; max-width: 100%; margin: 0 auto; display: flex; flex-direction: column; gap: 20px; }

.msg-user {
  align-self: flex-end;
  max-width: 76%;
  background: var(--zhiku-brand-wash);
  color: var(--zhiku-ink);
  border-radius: 14px 14px 4px 14px;
  padding: 10px 14px;
  font-size: 14px; line-height: 1.65;
  white-space: pre-wrap; word-break: break-word;
}
.msg-ai {
  align-self: stretch;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: 4px 14px 14px 14px;
  padding: 14px 16px;
  display: flex; flex-direction: column; gap: 12px;
}
.ma-ans { font-size: 14px; line-height: 1.7; color: var(--zhiku-ink); }
.ma-ans :deep(p) { margin: 0 0 10px; }
.ma-ans :deep(p:last-child) { margin-bottom: 0; }
.ma-cite :deep(a) {
  font-family: var(--zhiku-font-mono); font-size: 10px;
  color: var(--zhiku-brand-mid); text-decoration: none;
  background: var(--zhiku-brand-wash);
  border-radius: 4px; padding: 0 4px; margin: 0 1px;
}
.ma-cite :deep(a:hover) { background: var(--zhiku-brand-mid); color: #fff; }

/* 引用来源聚合卡（v1.5.2 口径保留） */
.ma-refs {
  border-top: 1px dashed var(--zhiku-border);
  padding-top: 10px;
  display: flex; flex-direction: column; gap: 8px;
}
.mar-head { font-family: var(--zhiku-font-mono); font-size: 11px; letter-spacing: .06em; color: var(--zhiku-ink-3); }
.ma-ref {
  display: flex; flex-direction: column; gap: 6px;
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-md);
  padding: 8px 10px;
}
.mar-doc-row { display: flex; align-items: center; gap: 7px; min-width: 0; }
.mar-ic { color: var(--zhiku-brand-mid); }
.mar-file { font-size: 13px; font-weight: 600; color: var(--zhiku-ink); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.mar-count {
  flex-shrink: 0;
  font-family: var(--zhiku-font-mono); font-size: 10px;
  color: var(--zhiku-brand-mid); background: var(--zhiku-brand-wash);
  border-radius: 999px; padding: 1px 7px;
}
.mar-secs { display: flex; flex-wrap: wrap; gap: 6px; }
.mar-sec {
  display: inline-flex; align-items: center; gap: 5px;
  border: 1px solid var(--zhiku-border);
  border-radius: 999px; padding: 2px 8px 2px 3px;
  max-width: 100%;
}
.mar-no {
  font-family: var(--zhiku-font-mono); font-size: 9px;
  color: var(--zhiku-primary-foreground); background: var(--zhiku-primary);
  border-radius: 999px; padding: 1px 5px;
}
.mar-sec-t { font-size: 11px; color: var(--zhiku-ink-2); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 320px; }
.ma-artifact { display: flex; justify-content: flex-end; }
.ma-artifact-link {
  display: inline-flex; align-items: center; gap: 4px;
  font-size: 12px; color: var(--zhiku-brand-mid); text-decoration: none;
  padding: 3px 8px; border-radius: var(--zhiku-radius-md);
}
.ma-artifact-link:hover { background: var(--zhiku-brand-wash); }

/* 流式骨架 */
.ma-skeleton { display: flex; flex-direction: column; gap: 8px; }
.sk-bar {
  height: 12px; border-radius: 999px;
  background: linear-gradient(90deg, var(--zhiku-surface-2) 25%, var(--zhiku-muted) 50%, var(--zhiku-surface-2) 75%);
  background-size: 200% 100%;
  animation: sk 1.2s ease infinite;
}
@keyframes sk { from { background-position: 200% 0; } to { background-position: -200% 0; } }
.ma-stream-foot { font-size: 12px; color: var(--zhiku-ink-3); }

/* 对话态底部输入区 */
.pgt-input-zone {
  flex-shrink: 0;
  padding: 8px 24px 16px;
  display: flex; flex-direction: column; align-items: center; gap: 6px;
}
.pgt-input-card {
  width: 860px; max-width: 100%;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  box-shadow: var(--zhiku-shadow-1);
  padding: 10px 10px 6px;
  display: flex; flex-direction: column; gap: 4px;
  transition: box-shadow .15s ease;
}
.pgt-input-card:focus-within { box-shadow: var(--zhiku-shadow-2); }
.pgt-field {
  width: 100%;
  border: none; outline: none; resize: none;
  background: transparent;
  font-family: inherit; font-size: 14px; line-height: 1.6;
  color: var(--zhiku-ink);
}
.pgt-field::placeholder { color: var(--zhiku-ink-3); }
.pgt-toolbar { display: flex; align-items: center; gap: 8px; }
.pgt-model {
  display: inline-flex; align-items: center; gap: 5px;
  border: 1px solid var(--zhiku-border); background: transparent;
  border-radius: 999px; padding: 3px 10px;
  font-family: var(--zhiku-font-mono); font-size: 11px;
  color: var(--zhiku-ink-2); cursor: default;
}
.pgt-hint { font-size: 11px; color: var(--zhiku-ink-3); }

@media (prefers-reduced-motion: reduce) {
  .sk-bar { animation: none; }
  .pw-input-card, .pgt-input-card { transition: none; }
}
</style>
