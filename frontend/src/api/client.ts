/* axios 客户端：统一 baseURL + Authorization: Bearer 拦截器 + 401 处理 */
import axios from 'axios'
import { ElMessage } from 'element-plus'

const api = axios.create({ baseURL: '/api', timeout: 60000 })

// 请求拦截器：带 token（v1.30.0：与 auth store 同为 sessionStorage）
api.interceptors.request.use((config) => {
  const token = sessionStorage.getItem('zhiku_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

// 响应拦截器：401 → 清 token 跳登录；统一错误提示
api.interceptors.response.use(
  (resp) => resp,
  (err) => {
    const status = err.response?.status
    if (status === 401) {
      sessionStorage.removeItem('zhiku_token')
      sessionStorage.removeItem('zhiku_user')
      if (!location.pathname.startsWith('/login')) location.href = '/login'
    } else {
      ElMessage.error(err.response?.data?.detail || err.message || '请求失败')
    }
    return Promise.reject(err)
  },
)

/* v1.52.0 网关调用路由可视化：GET /timings/gateway-stats（管理端 JWT 鉴权）
   segment_stats 只含窗口内出现过的分段（rewrite/expand/retrieve/fuse/rerank/
   answerability/generate），键缺失表示该段未触发；_user 为首字延迟等用户口径，
   _total 为全链路汇总，键同样缺失时后端不返回 */
export interface GatewaySegmentStat {
  n: number
  p50: number
  p95: number
  max: number
  mean: number
}

export interface GatewayRouteStat {
  route: string
  count: number
  ratio: number
  refused: number
  refuse_rate: number
}

export interface GatewayKpi {
  total: number
  timing_n: number
  avg_ms: number
  ttft_p50: number | null
  refuse_rate: number
}

export interface GatewayStats {
  window_hours: number
  timing_enabled: boolean
  n_records: number
  route_total: number
  route_stats: GatewayRouteStat[]
  segment_stats: Record<string, GatewaySegmentStat>
  kpi: GatewayKpi
}

export function gatewayStats(hours?: number) {
  return api.get<GatewayStats>('/timings/gateway-stats', {
    params: hours ? { hours } : undefined,
  })
}

export default api
