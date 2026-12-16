/* SSE 流式问答（接口设计说明书 §8.2）：
   POST /api/chat → text/event-stream
     event: token  → data: {delta}
     event: stage  → data: {stage, status}   RAG 管线阶段进度（v1.7）
     event: final  → data: {route, answer, score, citations}
   用 fetch + ReadableStream 解析（axios 不适合 SSE 长连接）。 */
import api from './client'

export interface Citation {
  no: number
  source: string
  section: string
  /** 切片序号（v1.7）：旧版索引入库的引用为 null，popover 降级为不可预览 */
  chunk_index: number | null
  /** 用户附件标记（v1.9.8）：true 时引用卡渲染「用户附件」徽标 */
  attachment?: boolean
  /** 相似度（v1.18.3）：片段卡徽章；旧调用缺省无 */
  score?: number | null
  /** 来源类型（v1.20.3，V-03）：kb=知识库片段 / web=联网网页来源；
      历史旧数据无此字段，按知识库渲染 */
  kind?: 'kb' | 'web'
}

export interface ChunkInfo {
  source: string
  chunk_index: number
  section: string
  content: string
}

export interface FinalEvent {
  route: string
  answer: string
  score: number | null
  citations: Citation[]
}

/** 对话附件（v1.8 StageD）：上传解析结果（服务端临时全文，1 小时过期） */
export interface ChatAttachment {
  id: string
  name: string
  chars: number
  preview: string
}

/** 检索参数（v1.9）：随请求下发，服务端白名单校验后生成请求级配置快照 */
export interface ChatRetrievalParams {
  retrieval_mode?: 'hybrid' | 'vector'
  top_k?: number
  hybrid_candidate_k?: number
  refuse_threshold?: number
  rerank_refuse_threshold?: number
  chat_temperature?: number
}

/** 问答请求附加参数（v1.8）：指定模型 / 智能体 / @ 限定知识库 / 附件，均可选 */
export interface ChatExtras {
  model_id?: string
  agent_id?: string
  mention_sources?: string[]
  attachments?: Array<{ id: string; name: string }>
  params?: ChatRetrievalParams
  kb_ids?: number[]  // v1.18：多知识库选择（空 = 全部启用库）
}

/** 检索参数默认值与范围：GET /api/retrieval/defaults（v1.9，与后端 Config 同源） */
export interface RetrievalDefaults {
  defaults: Required<ChatRetrievalParams>
  ranges: Record<string, [number, number]>
  offline: boolean
  mode_locked: boolean
}

export async function fetchRetrievalDefaults(): Promise<RetrievalDefaults> {
  const { data } = await api.get('/retrieval/defaults')
  return data
}

/** 上传对话附件：POST /api/chat/attachments（FormData），服务端解析为临时全文并返回 {id,name,chars,preview} */
export async function uploadChatAttachment(file: File): Promise<ChatAttachment> {
  const fd = new FormData()
  fd.append('file', file)
  const token = sessionStorage.getItem('zhiku_token')
  const resp = await fetch('/api/chat/attachments', {
    method: 'POST',
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    body: fd,
  })
  if (!resp.ok) {
    const j = await resp.json().catch(() => ({}))
    throw new Error(j.detail || `HTTP ${resp.status}`)
  }
  return resp.json()
}

/** 发起流式问答：onDelta 每块增量，onStage 管线阶段进度（rewrite/retrieve/generate × running/done），onFinal 终态（含回答），extras 附加参数展开进请求体。返回 AbortController 用于中断。
 *  v1.10.0：onMeta 接收首轮自动生成的会话标题（event: meta，离线/失败不触发）。 */
export function chatStream(
  question: string,
  threadId: string,
  onDelta: (delta: string) => void,
  onFinal: (final: FinalEvent) => void,
  onStage?: (stage: string, status: string, detail?: string) => void,
  extras?: ChatExtras,
  onError?: (message: string) => void,
  onMeta?: (data: { session_title?: string }) => void,
  onSuggest?: (data: { questions?: string[] }) => void,
): AbortController {
  const controller = new AbortController()
  const token = sessionStorage.getItem('zhiku_token')

  void (async () => {
    let completed = false
    try {
      const resp = await fetch('/api/chat', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({ question, thread_id: threadId, ...extras }),
        signal: controller.signal,
      })
      if (!resp.ok) {
        // 400/404 等业务错误（参数校验 / @ 引用不存在 / 智能体停用等）：
        // 交 onError 提示并终止，不 throw——本函数 async 体内 throw 无人接，
        // 会变成未处理 rejection 且 streaming 永远停在「生成中」
        const j = await resp.json().catch(() => ({}))
        if (!controller.signal.aborted) {
          onError?.(typeof j.detail === 'string' ? j.detail : `HTTP ${resp.status}`)
        }
        return
      }
      if (!resp.body) {
        onError?.('浏览器不支持流式响应')
        return
      }

      const reader = resp.body.getReader()
      const decoder = new TextDecoder('utf-8')
      let buf = ''
      try {
        while (!controller.signal.aborted) {
          const { done, value } = await reader.read()
          if (done || controller.signal.aborted) break
          buf += decoder.decode(value, { stream: true })
          let separator: RegExpMatchArray | null
          while ((separator = buf.match(/\r?\n\r?\n/)) !== null) {
            const end = separator.index!
            const lines = buf.slice(0, end).split(/\r?\n/)
            buf = buf.slice(end + separator[0].length)
            const event = lines.find((line) => line.startsWith('event:'))?.slice(6).trim()
            const payload = lines.filter((line) => line.startsWith('data:'))
              .map((line) => line.slice(5).trimStart()).join('\n')
            if (!payload) continue
            const data = JSON.parse(payload)
            if (event === 'error' && !completed) throw new Error(data.message || '对话请求失败')
            if (event === 'token' && !completed) onDelta(data.delta)
            else if (event === 'stage' && !completed) onStage?.(data.stage, data.status, data.detail)
            else if (event === 'final' && !completed) {
              if (typeof data.answer !== 'string' || !data.answer.trim()) throw new Error('回答未完成')
              completed = true
              onFinal(data)
            } else if (event === 'meta' && completed) onMeta?.(data)
            else if (event === 'suggest' && completed) onSuggest?.(data)
          }
        }
      } finally {
        void reader.cancel().catch(() => {})
        reader.releaseLock()
      }
      if (!completed && !controller.signal.aborted) onError?.('连接已结束，回答未完成')
    } catch (e: unknown) {
      if (!completed && !controller.signal.aborted) {
        onError?.((e as Error).message || '对话请求失败')
      }
    }
  })()

  return controller
}
