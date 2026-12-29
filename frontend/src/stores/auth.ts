import { defineStore } from 'pinia'
import { api, cachedUser, clearAuth, getToken, setAuth, type TokenResp, type User } from '../api'

export const useAuthStore = defineStore('auth', {
  state: () => ({
    token: getToken(),
    user: cachedUser() as User | null,
  }),
  getters: {
    isLoggedIn: (s) => !!s.token,
  },
  actions: {
    async login(username: string, password: string) {
      const r = await api.post<TokenResp>('/api/auth/login', { username, password })
      this.setSession(r)
    },
    async register(username: string, password: string, display_name: string) {
      const r = await api.post<TokenResp>('/api/auth/register', { username, password, display_name })
      this.setSession(r)
    },
    setSession(r: TokenResp) {
      this.token = r.token
      this.user = r.user
      setAuth(r.token, r.user)
    },
    async refreshMe() {
      if (!this.token) return
      try {
        const u = await api.get<User>('/api/auth/me')
        this.user = u
        setAuth(this.token, u)
      } catch {
        /* 401 由全局处理 */
      }
    },
    logout() {
      this.token = ''
      this.user = null
      clearAuth()
    },
  },
})
