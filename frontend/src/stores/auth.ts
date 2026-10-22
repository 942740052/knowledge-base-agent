/* Pinia：认证状态（token + user，localStorage 持久化） */
import { defineStore } from 'pinia'

export interface User {
  id: number
  username: string
  role: 'admin' | 'employee'
}

export const useAuthStore = defineStore('auth', {
  state: () => ({
    token: localStorage.getItem('zhiku_token') || '',
    user: JSON.parse(localStorage.getItem('zhiku_user') || 'null') as User | null,
  }),
  getters: {
    isLoggedIn: (s) => !!s.token,
    isAdmin: (s) => s.user?.role === 'admin',
  },
  actions: {
    setAuth(token: string, user: User) {
      this.token = token
      this.user = user
      localStorage.setItem('zhiku_token', token)
      localStorage.setItem('zhiku_user', JSON.stringify(user))
    },
    logout() {
      this.token = ''
      this.user = null
      localStorage.removeItem('zhiku_token')
      localStorage.removeItem('zhiku_user')
    },
  },
})
