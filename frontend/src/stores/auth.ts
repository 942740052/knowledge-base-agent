/* Pinia：认证状态（token + user，sessionStorage 持久化——标签页级隔离） */
import { defineStore } from 'pinia'

export interface User {
  id: number
  username: string
  role: 'admin' | 'employee'
}

// v1.30.0：登录态从 localStorage 迁到 sessionStorage（同浏览器多标签可各持一个身份）；
// 启动时幂等清理旧键，避免残留 token 被任何路径读到
try {
  localStorage.removeItem('zhiku_token')
  localStorage.removeItem('zhiku_user')
} catch { /* 存储不可用则忽略 */ }

export const useAuthStore = defineStore('auth', {
  state: () => ({
    token: sessionStorage.getItem('zhiku_token') || '',
    user: JSON.parse(sessionStorage.getItem('zhiku_user') || 'null') as User | null,
  }),
  getters: {
    isLoggedIn: (s) => !!s.token,
    isAdmin: (s) => s.user?.role === 'admin',
  },
  actions: {
    setAuth(token: string, user: User) {
      this.token = token
      this.user = user
      sessionStorage.setItem('zhiku_token', token)
      sessionStorage.setItem('zhiku_user', JSON.stringify(user))
    },
    logout() {
      this.token = ''
      this.user = null
      sessionStorage.removeItem('zhiku_token')
      sessionStorage.removeItem('zhiku_user')
    },
  },
})
