/* 敏感信息掩码（v1.18.1，对齐 WeKnora AgentStreamDisplay 展示层掩码）：
   流式回答中的 API Key / 令牌 / 密码等在渲染层打码（保留前 4 后 2），
   存储与审计保留原文。纯函数，无副作用。 */

// 带前缀的长令牌（sk- / tvly- / ghp_ / xoxb- 等常见形态）
const PREFIX_TOKEN = /\b(?:sk|rk|pk|tvly|ghp|gho|github_pat|xox[bposa]|AKIA)[-_][A-Za-z0-9_-]{10,}\b/g
// key: value 形态（中英文名 + 分隔符），值 ≥8 位非空白
const KEY_VALUE =
  /\b(?:api[_-]?key|apikey|token|secret|password|passwd|access[_-]?key|密钥|令牌|密码|口令|凭证|凭据)\s*[:：=]\s*["']?([A-Za-z0-9_\-./+=]{8,})["']?/gi
// Bearer 头
const BEARER = /\bBearer\s+([A-Za-z0-9_\-./+=]{12,})/g
// 32+ 位连续十六进制 / base62（通用哈希/密钥形态）
const LONG_HASH = /\b(?:[a-fA-F0-9]{32,}|[A-Za-z0-9]{40,})\b/g

function maskToken(t: string): string {
  if (t.length <= 8) return '***'
  return `${t.slice(0, 4)}…${t.slice(-2)}`
}

export function maskSecrets(text: string): { text: string; masked: number } {
  if (!text) return { text, masked: 0 }
  let masked = 0
  let out = text

  out = out.replace(PREFIX_TOKEN, (m) => { masked += 1; return maskToken(m) })
  out = out.replace(KEY_VALUE, (m, _v) => { masked += 1; return m })
  // KEY_VALUE 整段保留键名，仅替换捕获的值——二次精确替换
  out = out.replace(
    /\b((?:api[_-]?key|apikey|token|secret|password|passwd|access[_-]?key|密钥|令牌|密码|口令|凭证|凭据)\s*[:：=]\s*["']?)([A-Za-z0-9_\-./+=]{8,})(["']?)/gi,
    (_m, head, val, tail) => { masked += 1; return head + maskToken(val) + tail },
  )
  out = out.replace(BEARER, (_m, v) => { masked += 1; return `Bearer ${maskToken(v)}` })
  out = out.replace(LONG_HASH, (m) => {
    // 已被前面规则处理过的（含 …）不会匹配；纯长哈希打码
    masked += 1
    return maskToken(m)
  })
  return { text: out, masked }
}
