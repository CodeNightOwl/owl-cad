import { createRouter, createWebHistory } from 'vue-router'
import { getToken } from './api'

const routes = [
  { path: '/login', name: 'login', component: () => import('./views/LoginView.vue'), meta: { public: true } },
  { path: '/', name: 'dashboard', component: () => import('./views/DashboardView.vue') },
  { path: '/templates', name: 'templates', component: () => import('./views/TemplatesView.vue') },
  { path: '/calc', name: 'calc', component: () => import('./views/CalcView.vue') },
  { path: '/p/:id', name: 'workspace', component: () => import('./views/WorkspaceView.vue') },
  { path: '/s/:token', name: 'share', component: () => import('./views/ShareView.vue'), meta: { public: true } },
  { path: '/:pathMatch(.*)*', redirect: '/' },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior() {
    return { top: 0 }
  },
})

router.beforeEach((to) => {
  const logged = !!getToken()
  if (!to.meta.public && !logged) return { name: 'login', query: { redirect: to.fullPath } }
  if (to.name === 'login' && logged) return { name: 'dashboard' }
  return true
})

export default router
