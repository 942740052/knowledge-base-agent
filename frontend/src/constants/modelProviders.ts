// 模型服务商预设（v1.47.0）：与后端 src/api/model_configs.py PROVIDER_PRESETS
// 严格对齐（同 key 同 base_url 同默认协议格式）；后端 GET /model-configs/providers
// 亦下发同源数据，前端常量用于首屏渲染，接口返回后可覆盖。
// 协议规则：内置服务商 base_url 自动预填（用户免填 URL）；仅 custom（自定义模型）
// 需要手动填写 BaseURL 与 API Key，API 格式三选一。
export interface ProviderPreset {
  key: string
  name: string
  base_url: string
  api_format: string
  is_custom?: boolean
  color: string // 品牌色（宫格图标底色）
}

export const API_FORMATS: { key: string; label: string }[] = [
  { key: 'openai-chat', label: 'OpenAI Chat Completions 格式' },
  { key: 'openai-responses', label: 'OpenAI Responses API 格式' },
  { key: 'anthropic', label: 'Anthropic Messages 格式' },
]

export const PROVIDER_PRESETS: ProviderPreset[] = [
  { key: 'deepseek', name: 'DeepSeek', base_url: 'https://api.deepseek.com', api_format: 'openai-chat', color: '#4D6BFE' },
  { key: 'volcengine', name: '火山引擎', base_url: 'https://ark.cn-beijing.volces.com/api/v3', api_format: 'openai-chat', color: '#1664FF' },
  { key: 'minimax-cn', name: 'MiniMax CN', base_url: 'https://api.minimaxi.com/v1', api_format: 'openai-chat', color: '#FF4D4D' },
  { key: 'minimax-g', name: 'MiniMax Global', base_url: 'https://api.minimax.io/v1', api_format: 'openai-chat', color: '#E8442E' },
  { key: 'bigmodel', name: 'Bigmodel', base_url: 'https://open.bigmodel.cn/api/paas/v4', api_format: 'openai-chat', color: '#3859FF' },
  { key: 'aliyun', name: '阿里云', base_url: 'https://dashscope.aliyuncs.com/compatible-mode/v1', api_format: 'openai-chat', color: '#FF6A00' },
  { key: 'xiaomi-mimo', name: 'Xiaomi MIMO', base_url: 'https://api.xiaomimimo.com/v1', api_format: 'openai-chat', color: '#FF6900' },
  { key: 'siliconflow', name: '硅基流动', base_url: 'https://api.siliconflow.cn/v1', api_format: 'openai-chat', color: '#7C5CFF' },
  { key: 'zai', name: 'Z.ai', base_url: 'https://api.z.ai/api/paas/v4', api_format: 'openai-chat', color: '#5A5AF5' },
  { key: 'openrouter', name: 'OpenRouter', base_url: 'https://openrouter.ai/api/v1', api_format: 'openai-chat', color: '#6467F2' },
  { key: 'kimi-cn', name: 'Kimi CN', base_url: 'https://api.moonshot.cn/v1', api_format: 'openai-chat', color: '#0B3B8C' },
  { key: 'kimi-g', name: 'Kimi Global', base_url: 'https://api.moonshot.ai/v1', api_format: 'openai-chat', color: '#171C27' },
  { key: 'byteplus', name: 'BytePlus', base_url: 'https://ark.ap-southeast.bytepluses.com/api/v3', api_format: 'openai-chat', color: '#2A5CFF' },
  { key: 'aws', name: 'AWS', base_url: 'https://bedrock-runtime.us-east-1.amazonaws.com/openai/v1', api_format: 'openai-chat', color: '#FF9900' },
  { key: 'tencent-cloud', name: '腾讯云', base_url: 'https://api.hunyuan.cloud.tencent.com/v1', api_format: 'openai-chat', color: '#0052D9' },
  { key: 'modelark', name: '模方舟', base_url: 'https://ai.gitee.com/v1', api_format: 'openai-chat', color: '#C71D23' },
  { key: 'ppio', name: 'PPIO', base_url: 'https://api.ppinfra.com/v3/openai', api_format: 'openai-chat', color: '#00B578' },
  { key: 'custom', name: '自定义模型', base_url: '', api_format: 'openai-chat', is_custom: true, color: '#64748B' },
]

// 图标字标：取名称首字符（中文取首字，英文取首字母大写）
export function providerBadge(p: ProviderPreset): string {
  if (p.is_custom) return ''
  return p.name.slice(0, 1).toUpperCase()
}
