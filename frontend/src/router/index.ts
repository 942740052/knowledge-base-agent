import { createRouter, createWebHistory } from 'vue-router'
import { ensureDemoSession, isDemoHost } from '../api/demo'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/login', name: 'login', component: () => import('../views/LoginView.vue') },
    {
      path: '/',
      component: () => import('../layouts/MainLayout.vue'),
      children: [
        // v1.29.0 角色分离：employee 标记的员工侧路由，管理员直接访问会被重定向到管理台
        { path: '', name: 'chat', component: () => import('../views/ChatView.vue'), meta: { employee: true } },
        { path: 'agents', name: 'agents', component: () => import('../views/AgentsView.vue'), meta: { employee: true } },
        { path: 'artifacts', name: 'artifacts', component: () => import('../views/ArtifactsView.vue'), meta: { employee: true } },
        { path: 'toolbox', name: 'toolbox', component: () => import('../views/ToolboxView.vue'), meta: { admin: true } },
        { path: 'sessions', name: 'sessions', component: () => import('../views/SessionsView.vue'), meta: { employee: true } },
        {
          path: 'kb-overview',
          name: 'kb-overview',
          component: () => import('../views/KbOverviewView.vue'),
          meta: { employee: true },
        },
        {
          path: 'knowledge-search',
          name: 'knowledge-search',
          component: () => import('../views/KnowledgeSearchView.vue'),
          meta: { employee: true },
        },
        {
          path: 'office',
          name: 'trae-office',
          component: () => import('../views/TraeOfficeView.vue'),
          meta: { employee: true },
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
          // v1.43.0 员工端模型归属：员工也可进入模型页（管理自己的私有模型）
          path: 'models',
          name: 'models',
          component: () => import('../views/ModelsView.vue'),
        },
        {
          path: 'wiki',
          name: 'wiki',
          component: () => import('../views/WikiView.vue'),
          meta: { employee: true },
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
          path: 'admin/audit',
          name: 'admin-audit',
          component: () => import('../views/admin/AuditView.vue'),
          meta: { admin: true },
        },
        {
          // v1.52.0 网关调用路由可视化（拓扑 + 路由分布 + 分段耗时）
          path: 'admin/gateway',
          name: 'admin-gateway',
          component: () => import('../views/admin/GatewayTopologyView.vue'),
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

// 管理台默认落地页（v1.29.0；v1.48.0 改为管理总览——核心指标图表是管理动作的起点）
export const ADMIN_HOME = '/admin/dashboard'

// 演示环境只读白名单：仅这些页面后端注册了所需接口（问答 / 知识搜索 / 3D 办公室），
// 其余页面（管理端、智能体、产物、会话、Wiki、模型目录…）一律回首页，避免 404 空页
const DEMO_ROUTES = new Set(['/', '/knowledge-search', '/office'])

// 路由守卫：未登录 → /login；admin 页面对非 admin 拦截；
// v1.29.0 员工侧页面对管理员显式拦截（不只靠菜单隐藏），直敲 URL 也会被重定向
router.beforeEach((to) => {
  // 演示环境：无登录入口，先补齐占位登录态，再只放行只读白名单
  if (isDemoHost) {
    ensureDemoSession()
    return DEMO_ROUTES.has(to.path) ? true : '/'
  }
  // v1.30.0：登录态存 sessionStorage（标签页级隔离）；无 token 一律回 /login
  const token = sessionStorage.getItem('zhiku_token')
  const user = JSON.parse(sessionStorage.getItem('zhiku_user') || 'null')
  if (to.path !== '/login' && !token) return '/login'
  if (to.meta.admin && user?.role !== 'admin') return '/'
  if (to.meta.employee && user?.role === 'admin') return ADMIN_HOME
  return true
})

export default router
