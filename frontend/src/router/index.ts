import { createRouter, createWebHistory } from 'vue-router'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/login', name: 'login', component: () => import('../views/LoginView.vue') },
    {
      path: '/',
      component: () => import('../layouts/MainLayout.vue'),
      children: [
        { path: '', name: 'chat', component: () => import('../views/ChatView.vue') },
        { path: 'agents', name: 'agents', component: () => import('../views/AgentsView.vue') },
        { path: 'artifacts', name: 'artifacts', component: () => import('../views/ArtifactsView.vue') },
        { path: 'toolbox', name: 'toolbox', component: () => import('../views/ToolboxView.vue'), meta: { admin: true } },
        { path: 'sessions', name: 'sessions', component: () => import('../views/SessionsView.vue') },
        {
          path: 'kb-overview',
          name: 'kb-overview',
          component: () => import('../views/KbOverviewView.vue'),
        },
        {
          path: 'knowledge-search',
          name: 'knowledge-search',
          component: () => import('../views/KnowledgeSearchView.vue'),
        },
        {
          path: 'office',
          name: 'trae-office',
          component: () => import('../views/TraeOfficeView.vue'),
        },
        {
          path: 'profile',
          name: 'profile',
          component: () => import('../views/ProfileView.vue'),
        },
        {
          path: 'admin/dashboard',
          name: 'admin-dashboard',
          component: () => import('../views/admin/AdminDashboardView.vue'),
          meta: { admin: true },
        },
        {
          path: 'admin/docs',
          name: 'admin-docs',
          component: () => import('../views/admin/DocsView.vue'),
          meta: { admin: true },
        },
        {
          path: 'admin/tasks',
          name: 'admin-tasks',
          component: () => import('../views/admin/TasksView.vue'),
          meta: { admin: true },
        },
        {
          path: 'models',
          name: 'models',
          component: () => import('../views/ModelsView.vue'),
          meta: { admin: true },
        },
        {
          path: 'wiki',
          name: 'wiki',
          component: () => import('../views/WikiView.vue'),
        },
        {
          path: 'admin/users',
          name: 'admin-users',
          component: () => import('../views/admin/UsersView.vue'),
          meta: { admin: true },
        },
        {
          path: 'admin/spaces',
          name: 'admin-spaces',
          component: () => import('../views/admin/SpacesView.vue'),
          meta: { admin: true },
        },
        {
          path: 'admin/spaces/:key',
          name: 'admin-space-detail',
          component: () => import('../views/admin/SpaceDetailView.vue'),
          meta: { admin: true },
        },
        {
          path: 'admin/logs',
          name: 'admin-logs',
          component: () => import('../views/admin/LogsView.vue'),
          meta: { admin: true },
        },
        {
          path: 'automations',
          name: 'automations',
          component: () => import('../views/AutomationsView.vue'),
          meta: { admin: true },
        },
        {
          path: 'integrations',
          name: 'integrations',
          component: () => import('../views/IntegrationsView.vue'),
          meta: { admin: true },
        },
      ],
    },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})

// 路由守卫：未登录 → /login；admin 页面对非 admin 拦截
router.beforeEach((to) => {
  const token = localStorage.getItem('zhiku_token')
  const user = JSON.parse(localStorage.getItem('zhiku_user') || 'null')
  if (to.path !== '/login' && !token) return '/login'
  if (to.meta.admin && user?.role !== 'admin') return '/'
  return true
})

export default router
