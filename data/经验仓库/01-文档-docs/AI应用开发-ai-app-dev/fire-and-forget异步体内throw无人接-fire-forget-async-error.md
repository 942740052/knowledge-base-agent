# fire-and-forget 异步函数体内 throw 无人接（UI 状态机永不恢复）

> 场景：企业知识库项目（FastAPI + Vue 3 SSE 流式问答），`chatStream()` 封装 `fetch` + `ReadableStream` 解析 SSE，形如：
>
> ```ts
> export function chatStream(...): AbortController {
>   const controller = new AbortController()
>   void (async () => {
>     try {
>       const resp = await fetch('/api/chat', {...})
>       if (!resp.ok) {
>         const j = await resp.json().catch(() => ({}))
>         throw new Error(j.detail || `HTTP ${resp.status}`)   // ← 坑在这里
>       }
>       ...
>     } catch (e) {
>       if ((e as Error).name !== 'AbortError') throw e        // ← 这里也是
>     }
>   })()
>   return controller
> }
> ```

## 现象

后端返回 400/404（参数非法、智能体停用、附件过期、@ 引用不存在……）时：

- **界面无任何错误提示**（不弹、不红、不跳）；
- 流式指示条**永远停在「生成中」**（`streaming` 状态永远不会被复位）；
- 控制台只有一条 `Uncaught (in promise) Error: …`；
- **不崩溃、可复现、用户以为系统坏了**。

## 根因

`void (async () => { ... })()` 是 **fire-and-forget**：函数体内 `throw` 的错误只存在于这个内部 async 函数返回的 Promise 上，而该 Promise **没有任何人 `catch`**——它直接变成未处理 rejection。外部调用方拿到的是同步返回的 `AbortController`，**根本拿不到那个 Promise**，所以「调用方 try/catch」在这种结构下是**永远无效**的：

```ts
try {
  abort = chatStream(...)     // chatStream 同步返回 controller，绝不抛
} catch (e) { }               // ← 死代码：永远走不进来
```

## 正解：错误经回调上抛，不在体内 throw

```ts
export function chatStream(..., onError?: (message: string) => void): AbortController {
  const controller = new AbortController()
  void (async () => {
    try {
      const resp = await fetch('/api/chat', {...})
      if (!resp.ok) {
        const j = await resp.json().catch(() => ({}))
        onError?.(j.detail || `HTTP ${resp.status}`)
        return                       // 终止，不要继续走流解析
      }
      ...
    } catch (e) {
      if ((e as Error).name === 'AbortError') return   // 用户主动停止不是错误
      onError?.((e as Error).message || '请求失败')
    }
  })()
  return controller
}
```

调用方在回调里复位 UI 状态机并提示：

```ts
chatStream(q, tid, onDelta, onFinal, onStage, extras, (msg) => {
  streaming.value = false      // 状态机必须复位，否则指示条永远转
  ElMessage.error(msg)
})
```

## 判据（什么时候必须这么做）

- 函数是「异步消费型」：内部启动 async 流程、**同步返回一个句柄**（AbortController / 取消器 / 订阅 id）；
- 调用方拿不到内部 Promise → **任何体内 throw 都不可达**；
- UI 有等待状态机（loading / streaming / polling）→ 错误不上抛 = 状态机永不复位。

顺带：`AbortError`（用户主动停止）不是错误，回调里应先排除，否则「点停止」也会弹错误提示。

## 一句话

**fire-and-forget 的错误出口只有回调；体内 throw 等于把错误扔进黑洞。**

（来源：企业知识库 Agent v1.9.8，`chatStream` 补 `onError` 回调；实测修复前「@ 引用不存在」400 会让生成条永远停在「生成中」且无提示。）
