/* SSE 流式问答（接口设计说明书 §8.2）：
   POST /api/chat → text/event-stream
     event: token  → data: {delta}
     event: final  → data: {route, answer, score, citations}
   用 fetch + ReadableStream 解析（axios 不适合 SSE 长连接）。 */
export interface Citation {
  no: number
  source: string
  section: string
}

export interface FinalEvent {
  route: string
  answer: string
  score: number | null
  citations: Citation[]
}

/** 发起流式问答，onDelta 回调每块增量，onFinal 回调终态（含回答）。返回 AbortController 用于中断。 */
export function chatStream(
  question: string,
  threadId: string,
  onDelta: (delta: string) => void,
  onFinal: (final: FinalEvent) => void,
): AbortController {
  const controller = new AbortController()
  const token = localStorage.getItem('zhiku_token')

  void (async () => {
    try {
      const resp = await fetch('/api/chat', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({ question, thread_id: threadId }),
        signal: controller.signal,
      })
      if (!resp.ok) {
        const j = await resp.json().catch(() => ({}))
        throw new Error(j.detail || `HTTP ${resp.status}`)
      }
      if (!resp.body) throw new Error('浏览器不支持流式响应')

      const reader = resp.body.getReader()
      const decoder = new TextDecoder('utf-8')
      let buf = ''

      const consume = (): Promise<void> => {
        return reader.read().then(({ done, value }) => {
          if (done) return
          buf += decoder.decode(value, { stream: true })
          // 按空行切分 SSE 事件
          let idx: number
          while ((idx = buf.indexOf('\n\n')) >= 0) {
            const raw = buf.slice(0, idx)
            buf = buf.slice(idx + 2)
            const eventLine = raw.split('\n').find((l) => l.startsWith('event: '))
            const dataLine = raw.split('\n').find((l) => l.startsWith('data: '))
            if (!dataLine) continue
            const data = JSON.parse(dataLine.slice(6))
            const event = eventLine ? eventLine.slice(7) : 'message'
            if (event === 'token') onDelta(data.delta)
            else if (event === 'final') onFinal(data)
          }
          return consume()
        })
      }
      await consume()
    } catch (e: unknown) {
      if ((e as Error).name !== 'AbortError') throw e
    }
  })()

  return controller
}
