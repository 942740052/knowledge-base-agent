/* axios 客户端：统一 baseURL + Authorization: Bearer 拦截器 + 401 处理 */
import axios from 'axios'
import { ElMessage } from 'element-plus'

const api = axios.create({ baseURL: '/api', timeout: 60000 })

// 请求拦截器：带 token
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('zhiku_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

// 响应拦截器：401 → 清 token 跳登录；统一错误提示
api.interceptors.response.use(
  (resp) => resp,
  (err) => {
    const status = err.response?.status
    if (status === 401) {
      localStorage.removeItem('zhiku_token')
      localStorage.removeItem('zhiku_user')
      if (!location.pathname.startsWith('/login')) location.href = '/login'
    } else {
      ElMessage.error(err.response?.data?.detail || err.message || '请求失败')
    }
    return Promise.reject(err)
  },
)

export default api
