<template>
  <!-- 应用壳 v1.6：与设计稿 partials/project-shell 同源——无顶栏纯侧栏（260px，<960px 收窄 72px 图标栏） -->
  <div class="app-shell">
    <!-- v1.15 新手引导（首登显示） -->
    <!-- v1.29.0：新手引导面向员工侧使用路径，管理台不弹 -->
    <OnboardingGuide v-if="!isAdmin" />
    <aside
      class="zk-sidebar" :class="{ 'is-collapsed': collapsed || isNarrow, 'is-dragging': dragging }"
      :style="sidebarW ? { '--zhiku-shell-sidebar': sidebarW + 'px' } : undefined"
    >
      <!-- 品牌行 -->
      <div class="zk-brand-row">
        <span class="zk-brand-name">知库</span>
        <span class="zk-brand-badge">Lite</span>
        <!-- 演示环境标识（demo 无登录、数据每日重置；收起态隐藏） -->
        <span v-if="demo" class="zk-demo-badge" title="演示环境 · 数据每日自动重置">演示 · 每日重置</span>
        <div class="zk-brand-actions">
          <button
            v-if="!demo" type="button" class="zk-icon-btn zk-bell" title="通知"
            :aria-expanded="notifOpen" @click="toggleNotif"
          >
            <AppIcon name="bell" :size="16" />
            <span v-if="notifUnread > 0" class="zk-bell-badge">{{ notifUnread > 99 ? '99+' : notifUnread }}</span>
          </button>
          <button type="button" class="zk-icon-btn" title="命令面板（Ctrl / ⌘ + K）" @click="palette?.open()">
            <AppIcon name="search" :size="16" />
          </button>
          <button
            v-if="!isNarrow"
            type="button" class="zk-icon-btn zk-toggle"
            :title="collapsed ? '展开侧栏' : '收起侧栏'" @click="collapsed = !collapsed"
          >
            <AppIcon name="panel-left" :size="16" />
          </button>
        </div>
      </div>

      <!-- 导航区（v1.20：17 项导航独立滚动，不再挤压会话区） -->
      <div class="zk-nav-scroll">
        <!-- 员工侧导航（v1.29.0：管理员不渲染，管理台只留管理项） -->
        <nav v-if="!isAdmin" class="zk-navgroup" aria-label="主导航">
          <router-link
            v-for="n in mainNav" :key="n.name" :to="n.to"
            class="zk-nav" :data-active="route.name === n.name"
            :aria-label="n.label" :title="n.label"
          >
            <AppIcon :name="n.icon" :size="18" class="zk-nav-ic" />
            <span class="zk-nav-label">{{ n.label }}</span>
          </router-link>
        </nav>

        <!-- 管理区导航（仅 admin 可见；演示环境无管理端接口，isAdmin 已按成员态收敛） -->
        <template v-if="isAdmin">
          <div class="zk-nav-title">管理</div>
          <nav class="zk-navgroup zk-navgroup-admin" aria-label="管理区导航">
            <router-link
              v-for="n in adminNav" :key="n.name" :to="n.to"
              class="zk-nav" :data-active="route.name === n.name"
              :aria-label="n.label" :title="n.label"
            >
              <AppIcon :name="n.icon" :size="18" class="zk-nav-ic" />
              <span class="zk-nav-label">{{ n.label }}</span>
            </router-link>
          </nav>
        </template>
      </div>

      <!-- 会话列表区（v1.20：保底 180px 独立滚动，至少可见约 3 条会话）
           v1.29.0：会话属员工侧功能，管理员不渲染；demo 无 sessions 接口，不渲染 -->
      <div v-if="!isAdmin && !demo" class="zk-sess-area" :data-ready="sessLoaded ? '1' : '0'">
        <div class="zk-sess-head">
          <span class="zk-sess-label">会话</span>
          <button type="button" class="zk-icon-btn zk-sess-add" title="新建会话" @click="newChat">
            <AppIcon name="plus" :size="16" />
          </button>
        </div>
        <button
          v-for="s in sessions" :key="s.id"
          type="button" class="zk-sess" :data-sid="s.id" :data-active="route.query.thread === s.id"
          @click="openSession(s)"
        >
          <span class="zk-sess-title">{{ s.title || '（无标题）' }}</span>
          <span class="zk-sess-meta">{{ s.turns }} 轮 · {{ fmtTime(s.updated_at) }}</span>
        </button>
        <div v-if="!sessions.length" class="zk-sess-empty">暂无会话</div>
      </div>

      <!-- 底部用户卡（v1.48.0：圆角卡片 + 下拉卡片等宽重设计） -->
      <el-dropdown
        trigger="click" class="zk-user-drop" popper-class="zk-user-popper"
        @command="onCommand" @visible-change="onUserPopVisible"
      >
        <button ref="userBtn" type="button" class="zk-user" aria-label="账号菜单">
          <span class="zk-avatar" aria-hidden="true"><AppIcon name="user-round" :size="14" /></span>
          <span class="zk-user-col">
            <span class="zk-user-row">
              <span class="zk-user-name">{{ user?.username }}</span>
              <span class="zk-user-badge">{{ isAdmin ? 'admin' : '成员' }}</span>
            </span>
            <span class="zk-user-mail">{{ isAdmin ? '管理员账号' : '员工账号' }}</span>
          </span>
        </button>
        <template #dropdown>
          <div class="zk-udrop">
            <div class="zk-udrop-head">
              <span class="zk-udrop-avatar" aria-hidden="true"><AppIcon name="user-round" :size="16" /></span>
              <span class="zk-udrop-info">
                <span class="zk-udrop-name">{{ user?.username }}</span>
                <span class="zk-udrop-role">{{ isAdmin ? '管理员账号' : '员工账号' }}</span>
              </span>
            </div>
            <el-dropdown-menu class="zk-udrop-menu">
              <!-- demo：无登录、无 sessions/个人中心接口——只留一行说明，不给死链 -->
              <el-dropdown-item v-if="demo" disabled>
                <AppIcon name="shield-check" :size="13" class="zk-udrop-ic" /> 演示环境 · 无需登录
              </el-dropdown-item>
              <el-dropdown-item v-if="!isAdmin && !demo" command="sessions">
                <AppIcon name="clock" :size="13" class="zk-udrop-ic" /> 会话列表
              </el-dropdown-item>
              <el-dropdown-item v-if="!demo" command="profile">
                <AppIcon name="user-round" :size="13" class="zk-udrop-ic" /> 个人中心
              </el-dropdown-item>
              <el-dropdown-item v-if="!demo" command="logout" divided>
                <AppIcon name="logout" :size="13" class="zk-udrop-ic" /> 退出登录
              </el-dropdown-item>
            </el-dropdown-menu>
          </div>
        </template>
      </el-dropdown>

      <!-- 右缘拖拽手柄（v1.8 收口）：左右拖动调宽，拖窄过阈值自动收起 -->
      <div v-if="!isNarrow" class="zk-drag-bar" title="拖动调整侧栏宽度" @mousedown.prevent="onDragStart"></div>
    </aside>
    <!-- v1.12 通知下拉面板（fixed，锚定侧栏右缘） -->
    <div v-if="notifOpen" class="zk-notif-panel" :class="{ 'is-compact': collapsed || isNarrow }" @click.stop>
      <div class="zk-notif-head">
        <span>通知</span>
        <button
          v-if="notifItems.length" type="button" class="zk-notif-clear"
          @click="readAllNotif"
        >全部已读</button>
      </div>
      <div class="zk-notif-list">
        <div v-for="n in notifItems" :key="n.id" class="zk-notif-item" @click="notifClick(n)">
          <span class="zk-notif-dot" :class="{ 'is-unread': !n.read }"></span>
          <div class="zk-notif-body">
            <span class="zk-notif-title">{{ n.title }}</span>
            <span v-if="n.body" class="zk-notif-sub">{{ n.body }}</span>
            <span class="zk-notif-time">{{ fmtTime(n.created_at) }}</span>
          </div>
        </div>
        <div v-if="!notifItems.length" class="zk-notif-empty">暂无通知</div>
      </div>
    </div>

    <!-- 主内容区（唯一主滚动区） -->
    <main class="zk-page-main">
      <router-view />
    </main>

    <!-- ⌘K 命令面板（v1.7）：Ctrl/⌘+K 全局唤起 -->
    <CommandPalette ref="palette" :commands="paletteCommands" @new-chat="newChat" />
  </div>
</template>

<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppIcon from '../components/AppIcon.vue'
import OnboardingGuide from '../components/OnboardingGuide.vue'
import CommandPalette from '../components/CommandPalette.vue'
import api from '../api/client'
import { isDemoHost } from '../api/demo'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()
// 演示环境（demo.*）：后端只注册只读路由——管理端 / 会话 / 通知等入口一律不渲染
const demo = isDemoHost
const user = auth.user
const isAdmin = auth.isAdmin && !demo

const collapsed = ref(false)
// v1.20.1：窄视口（<960px）与 CSS 媒体查询同口径——强制进入图标栏收起态，
// 避免 72px 宽度下文字仍渲染被裁切；宽视口仍由用户手动收起/展开
const isNarrow = ref(false)
function syncNarrow() {
  isNarrow.value = window.innerWidth < 960
}
const sessions = ref<any[]>([])
// v1.29.1：会话列表首轮加载完成标记（供 E2E 等外部观察，避免读到空列表即时基线）
const sessLoaded = ref(false)
const palette = ref<InstanceType<typeof CommandPalette> | null>(null)

// 侧栏拖拽调宽（v1.8 收口）：200~420px 自由拖动，持久化 localStorage；
// 拖到下限自动收起（collapsed），从收起态向右拖自动展开；0 = 未拖过用默认 260px
const sidebarW = ref(Number(localStorage.getItem('zhiku_sidebar_w')) || 0)
const dragging = ref(false)

function onDragStart(e: MouseEvent) {
  dragging.value = true
  document.body.style.cursor = 'col-resize'
  document.body.style.userSelect = 'none'
  const startX = e.clientX
  const startW = sidebarW.value || 260
  const onMove = (ev: MouseEvent) => {
    const w = Math.max(200, Math.min(startW + (ev.clientX - startX), 420))
    sidebarW.value = w
    if (w <= 200) collapsed.value = true
    else if (collapsed.value && ev.clientX - startX > 0) collapsed.value = false
  }
  const onUp = () => {
    dragging.value = false
    document.body.style.cursor = ''
    document.body.style.userSelect = ''
    localStorage.setItem('zhiku_sidebar_w', String(sidebarW.value || 260))
    document.removeEventListener('mousemove', onMove)
    document.removeEventListener('mouseup', onUp)
  }
  document.addEventListener('mousemove', onMove)
  document.addEventListener('mouseup', onUp)
}

// 主导航 7 项（v1.19.0 新增 Trae办公室——项目内 3D 知识库模拟页）
// v1.19.3：工具箱移出主导航——它是 MCP/技能注册运维台，员工无使用场景，
// 留在员工导航只会产生 403 噪音；管理区导航已承接
// 演示环境只保留后端有接口的只读页（问答 / 知识搜索 / 3D 办公室）
const DEMO_NAV = new Set(['chat', 'knowledge-search', 'trae-office'])
const mainNav = [
  { name: 'chat', to: { name: 'chat' }, icon: 'message-square-plus', label: '新对话' },
  { name: 'kb-overview', to: '/kb-overview', icon: 'library', label: '知识库' },
  { name: 'knowledge-search', to: '/knowledge-search', icon: 'search', label: '知识搜索' },
  { name: 'wiki', to: '/wiki', icon: 'book-open', label: 'Wiki' },
  { name: 'agents', to: '/agents', icon: 'bot', label: '智能体' },
  { name: 'trae-office', to: '/office', icon: 'bot', label: 'Trae办公室' },
  { name: 'artifacts', to: '/artifacts', icon: 'package', label: '产物' },
].filter((n) => !demo || DEMO_NAV.has(n.name))
// 管理区 9 项（仅 admin 可见；v1.7 新增任务中心；v1.19.3 工具箱并入）
// v1.48.0：管理总览移至最前（默认落地页，核心指标先行）
const adminNav = [
  { name: 'admin-dashboard', to: '/admin/dashboard', icon: 'layout-dashboard', label: '管理总览' },
  { name: 'admin-docs', to: '/admin/docs', icon: 'file-text', label: '文档管理' },
  { name: 'wiki', to: '/wiki', icon: 'book-open', label: 'Wiki' },
  { name: 'admin-tasks', to: '/admin/tasks', icon: 'clock', label: '任务中心' },
  { name: 'admin-users', to: '/admin/users', icon: 'users', label: '用户与权限' },
  { name: 'admin-spaces', to: '/admin/spaces', icon: 'folder-open', label: '知识库发布' },
  { name: 'admin-logs', to: '/admin/logs', icon: 'scroll-text', label: '运行日志' },
  { name: 'admin-audit', to: '/admin/audit', icon: 'shield-check', label: '审计日志' },
  { name: 'admin-gateway', to: '/admin/gateway', icon: 'git-branch', label: '网关路由' },
  { name: 'automations', to: '/automations', icon: 'zap', label: '自动化' },
  { name: 'toolbox', to: '/toolbox', icon: 'wrench', label: '工具箱' },
  { name: 'integrations', to: '/integrations', icon: 'plug', label: '集成中心' },
  { name: 'models', to: '/models', icon: 'cpu', label: '模型目录' },
]

const paletteCommands = [
  ...(isAdmin ? adminNav : mainNav),
  ...(!isAdmin && !demo ? [
    { name: 'sessions', to: '/sessions', icon: 'history', label: '会话列表' },
    { name: 'models', to: '/models', icon: 'cpu', label: '模型目录' },
  ] : []),
  ...(!demo ? [{ name: 'profile', to: '/profile', icon: 'user-round', label: '个人中心' }] : []),
]

// 依据后端 updated_at 生成短时间：今天 → HH:MM，否则 MM-DD
function fmtTime(v?: string) {
  if (!v) return ''
  const d = new Date(v.replace(' ', 'T'))
  if (isNaN(d.getTime())) return v
  const now = new Date()
  const p = (n: number) => String(n).padStart(2, '0')
  if (d.toDateString() === now.toDateString()) return `${p(d.getHours())}:${p(d.getMinutes())}`
  return `${p(d.getMonth() + 1)}-${p(d.getDate())}`
}

async function loadSessions() {
  if (isAdmin) return  // v1.29.0：会话列表属员工侧，管理员不请求
  if (demo) { sessLoaded.value = true; return }  // demo 无 sessions 接口，不发请求
  try {
    const { data } = await api.get('/sessions', { params: { limit: 50 } })
    sessions.value = data
  } catch {
    /* 静默：侧栏会话加载失败不阻断壳渲染 */
  } finally {
    sessLoaded.value = true
  }
}

function newChat() {
  // v1.29.0：已在空白会话页时 router.push 是重复导航，ChatView 不会复位，
  // 改为广播事件让其清空 thread/消息，确保「新建会话」真的开新会话
  if (route.name === 'chat' && !route.query.thread) {
    window.dispatchEvent(new Event('zhiku:new-chat'))
    return
  }
  router.push({ name: 'chat' })
}

function openSession(s: any) {
  router.push({ name: 'chat', query: { thread: s.id } })
}

// ===== v1.12 通知中心（铃铛下拉面板 + 30s 轮询未读角标）=====
const notifOpen = ref(false)
const notifUnread = ref(0)
const notifItems = ref<any[]>([])

async function loadNotif() {
  if (demo) return  // demo 无 notifications 接口，不发请求
  try {
    const { data } = await api.get('/notifications')
    notifUnread.value = data.unread || 0
    notifItems.value = data.items || []
  } catch {
    /* 静默：角标加载失败不阻断壳 */
  }
}

async function toggleNotif() {
  notifOpen.value = !notifOpen.value
  if (notifOpen.value) {
    await loadNotif()
    if (notifUnread.value > 0) {
      try { await api.post('/notifications/read-all'); notifUnread.value = 0 } catch { /* 静默 */ }
    }
  }
}

async function readAllNotif() {
  try {
    await api.post('/notifications/read-all')
    notifItems.value = notifItems.value.map((n) => ({ ...n, read: true }))
    notifUnread.value = 0
  } catch {
    /* 拦截器已提示 */
  }
}

function notifClick(n: any) {
  notifOpen.value = false
  if (n.type === 'automation') router.push('/automations')
  else if (n.type === 'task') router.push('/admin/tasks')
}

function onCommand(cmd: string) {
  if (cmd === 'profile') router.push('/profile')
  else if (cmd === 'sessions') router.push('/sessions')
  else if (cmd === 'logout') {
    auth.logout()
    router.push('/login')
  }
}

// ===== v1.48.0 用户下拉卡片：popper teleport 到 body，宽度动态对齐账号卡 =====
const userBtn = ref<HTMLElement | null>(null)
function onUserPopVisible(visible: boolean) {
  if (!visible) return
  nextTick(() => {
    const pop = document.querySelector<HTMLElement>('.zk-user-popper')
    if (pop && userBtn.value) pop.style.width = `${Math.max(180, userBtn.value.offsetWidth)}px`
  })
}

// ChatView 问答落库后广播事件，侧栏会话列表随之刷新
function onSessionsUpdated() {
  loadSessions()
}

onMounted(() => {
  syncNarrow()
  window.addEventListener('resize', syncNarrow)
  loadSessions()
  loadNotif()
  window.addEventListener('zhiku:sessions-updated', onSessionsUpdated)
  if (!demo) notifTimer = window.setInterval(loadNotif, 30000)  // v1.12：未读角标 30s 轮询
  document.addEventListener('click', onDocClick)
})
onBeforeUnmount(() => {
  window.removeEventListener('resize', syncNarrow)
  window.removeEventListener('zhiku:sessions-updated', onSessionsUpdated)
  if (notifTimer) window.clearInterval(notifTimer)
  document.removeEventListener('click', onDocClick)
})

let notifTimer = 0
function onDocClick(e: MouseEvent) {
  const t = e.target as HTMLElement
  if (notifOpen.value && !t.closest('.zk-bell') && !t.closest('.zk-notif-panel')) {
    notifOpen.value = false
  }
}
</script>

<style scoped>
.app-shell {
  display: flex;
  height: 100vh;
  height: 100dvh;
  min-height: 0;
  overflow: hidden;
  background: var(--zhiku-background);
  color: var(--zhiku-ink);
}

/* ---- 左侧纯侧栏（260px，可拖拽调宽 200~420） ---- */
.zk-sidebar {
  position: relative;
  width: var(--zhiku-shell-sidebar);
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  background: var(--zhiku-card);
  border-right: 1px solid var(--zhiku-border);
  transition: width 0.18s ease;
}
.zk-sidebar.is-dragging { transition: none; }

/* 右缘拖拽手柄：贴边 6px 热区，hover/拖拽时高亮分割线 */
.zk-drag-bar {
  position: absolute; top: 0; right: -3px; bottom: 0; width: 6px;
  cursor: col-resize; z-index: 40;
}
.zk-drag-bar::after {
  content: ''; position: absolute; top: 0; bottom: 0; left: 2.5px; width: 1px;
  background: transparent; transition: background 0.15s;
}
.zk-drag-bar:hover::after,
.zk-sidebar.is-dragging .zk-drag-bar::after { background: var(--zhiku-brand-mid); }

/* 品牌行 */
.zk-brand-row { display: flex; align-items: center; gap: 10px; padding: 16px 16px 12px; }
.zk-logo {
  width: 28px; height: 28px; flex-shrink: 0;
  border-radius: var(--zhiku-radius-md);
  background: var(--zhiku-primary);
  color: var(--zhiku-primary-foreground);
  display: flex; align-items: center; justify-content: center;
}
.zk-brand-name { font-size: 19px; font-weight: 700; letter-spacing: .05em; color: var(--zhiku-ink); }
.zk-brand-badge { font-family: var(--zhiku-font-mono); font-size: 9px; letter-spacing: .5px; color: var(--zhiku-ink-3); border: 1px solid var(--zhiku-border); border-radius: 4px; padding: 0 5px; }
/* 演示环境标识：低调的品牌色胶囊，不抢导航视觉焦点 */
.zk-demo-badge {
  font-size: 10px; line-height: 1.5;
  color: var(--zhiku-brand-mid);
  background: var(--zhiku-brand-wash);
  border-radius: 999px;
  padding: 1px 7px;
  white-space: nowrap;
}
.zk-brand-actions { margin-left: auto; display: flex; align-items: center; gap: 2px; flex-shrink: 0; }

/* 小图标按钮（28px 命中区） */
.zk-icon-btn {
  width: 28px; height: 28px;
  display: inline-flex; align-items: center; justify-content: center;
  border: none; padding: 0; background: transparent;
  border-radius: 6px;
  color: var(--zhiku-ink-3);
  cursor: pointer;
  transition: background-color .15s ease, color .15s ease;
}
.zk-icon-btn:hover { background: var(--zhiku-surface-2); color: var(--zhiku-ink-2); }

/* 管理分组小标题 */
.zk-nav-title {
  font-family: var(--zhiku-font-mono);
  font-size: 10px; letter-spacing: 1.5px;
  color: var(--zhiku-ink-3);
  padding: 8px 20px 2px;
}

/* 导航区（v1.20）：17 项导航超出高度时自己滚动，不再压缩会话区 */
.zk-nav-scroll {
  flex: 0 1 auto;
  min-height: 0;
  overflow-y: auto;
  scrollbar-width: thin;
}
.zk-nav-scroll::-webkit-scrollbar { width: 6px; }
.zk-nav-scroll::-webkit-scrollbar-thumb {
  background: var(--zhiku-border);
  border-radius: 999px;
}
.zk-navgroup { display: flex; flex-direction: column; gap: 2px; padding: 8px; }
.zk-nav {
  display: flex; align-items: center; gap: 10px;
  padding: 9px 12px;
  border-radius: var(--zhiku-radius-md);
  font-size: 13.5px; line-height: 1.4;
  color: var(--zhiku-ink-2);
  text-decoration: none;
  transition: background-color .15s ease, color .15s ease;
}
/* v1.20.3（V-02）：选中态与路由同帧到位，不做 150ms 渐变（会被看成高亮滞后） */
.zk-nav[data-active="true"] { transition: none; }
.zk-nav-ic { color: var(--zhiku-ink-3); transition: color .15s ease; }
.zk-nav-label { min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.zk-nav:hover { background: var(--zhiku-surface-2); color: var(--zhiku-ink); }
.zk-nav:hover .zk-nav-ic { color: var(--zhiku-ink-2); }
.zk-nav[data-active="true"],
.zk-nav[data-active="true"]:hover {
  background: var(--zhiku-brand-wash);
  color: var(--zhiku-brand-mid);
  font-weight: 600;
}
.zk-nav[data-active="true"] .zk-nav-ic,
.zk-nav[data-active="true"]:hover .zk-nav-ic { color: var(--zhiku-brand-mid); }

/* 会话列表区（v1.20：保底 180px 后独立滚动，50 条会话只在本区内滚） */
.zk-sess-area {
  flex: 1 1 0;
  min-height: 180px;
  overflow-y: auto;
  padding: 8px;
  border-top: 1px solid var(--zhiku-border);
  display: flex; flex-direction: column; gap: 2px;
  scrollbar-width: thin;
}
.zk-sess-area::-webkit-scrollbar { width: 6px; }
.zk-sess-area::-webkit-scrollbar-thumb {
  background: var(--zhiku-border);
  border-radius: 999px;
}
.zk-sess-head { display: flex; align-items: center; justify-content: space-between; padding: 2px 10px 6px; }
.zk-sess-label { font-size: 12px; color: var(--zhiku-ink-3); }
.zk-sess-add { width: 22px; height: 22px; }
.zk-sess {
  display: flex; flex-direction: column; gap: 2px;
  width: 100%;
  padding: 8px 10px;
  border: none; background: transparent;
  border-radius: var(--zhiku-radius-md);
  font-family: inherit; text-align: left;
  cursor: pointer;
  transition: background-color .15s ease;
}
.zk-sess:hover,
.zk-sess[data-active="true"],
.zk-sess[data-active="true"]:hover { background: var(--zhiku-surface-2); }
.zk-sess-title { font-size: 13px; line-height: 1.45; color: var(--zhiku-ink); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.zk-sess-meta { font-size: 11px; line-height: 1.4; color: var(--zhiku-ink-3); }
.zk-sess-empty { font-size: 12px; color: var(--zhiku-ink-3); padding: 10px 12px; }

/* 底部用户卡（v1.48.0：圆角卡片浮于侧栏内；v1.50.2：el-dropdown 根 div
   默认 inline-flex 收缩包紧——强制块级 + 宽度 100%，把左右 8px 内缩移到
   drop 层，按钮 width:100% 拉伸，随 --zhiku-shell-sidebar 拖拽联动） */
.zk-user-drop { display: block !important; margin: auto 8px 10px; width: auto; outline: none; }
.zk-user {
  margin: 0;
  width: 100%;
  display: flex; align-items: center; gap: 10px;
  padding: 10px 12px;
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg, 12px);
  background: var(--zhiku-card);
  font-family: inherit;
  text-align: left;
  cursor: pointer;
  transition: background-color .15s ease, box-shadow .15s ease, border-color .15s ease;
}
.zk-user:hover {
  background: var(--zhiku-surface-2);
  border-color: var(--zhiku-brand-mid, var(--zhiku-border));
  box-shadow: var(--zhiku-shadow-1, 0 1px 4px rgba(0, 0, 0, .06));
}
.zk-avatar {
  width: 26px; height: 26px; flex-shrink: 0;
  border-radius: 999px;
  background: var(--zhiku-surface-2);
  color: var(--zhiku-ink-3);
  display: flex; align-items: center; justify-content: center;
}
.zk-user-col { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 1px; }
.zk-user-row { display: flex; align-items: center; gap: 6px; min-width: 0; }
.zk-user-name { font-size: 13px; font-weight: 600; color: var(--zhiku-ink); }
.zk-user-badge {
  font-family: var(--zhiku-font-mono);
  font-size: 9px; line-height: 1.4; letter-spacing: .04em;
  color: var(--zhiku-brand-mid);
  background: var(--zhiku-brand-wash);
  border-radius: 999px;
  padding: 1px 6px;
  white-space: nowrap;
}
.zk-user-mail { font-size: 11px; line-height: 1.4; color: var(--zhiku-ink-3); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

/* 主内容区（唯一主滚动区） */
.zk-page-main {
  flex: 1;
  min-width: 0;
  overflow-y: auto;
  background: var(--zhiku-background);
  display: flex;
  flex-direction: column;
}
.zk-page-main > :deep(*) { flex: 1; min-height: 0; }

/* 手动收起（panel-left 按钮）与窄视口：72px 图标栏 */
@media (max-width: 959.98px) {
  .zk-sidebar { width: 72px; }
}
.zk-sidebar.is-collapsed { width: 72px; }
.zk-sidebar.is-collapsed .zk-brand-name,
.zk-sidebar.is-collapsed .zk-brand-badge,
.zk-sidebar.is-collapsed .zk-demo-badge,
.zk-sidebar.is-collapsed .zk-nav-label,
.zk-sidebar.is-collapsed .zk-nav-title,
.zk-sidebar.is-collapsed .zk-sess-area,
.zk-sidebar.is-collapsed .zk-user-col { display: none; }
.zk-sidebar.is-collapsed .zk-brand-actions { flex-direction: column; gap: 4px; margin-left: 0; }
.zk-sidebar.is-collapsed .zk-brand-actions .zk-icon-btn { width: 40px; height: 36px; }
.zk-sidebar.is-collapsed .zk-brand-row { justify-content: center; padding: 14px 12px 10px; }
.zk-sidebar.is-collapsed .zk-navgroup { padding: 8px 12px; }
.zk-sidebar.is-collapsed .zk-nav { justify-content: center; padding: 10px 0; }
.zk-sidebar.is-collapsed .zk-user-drop { margin: auto 12px 10px; }
.zk-sidebar.is-collapsed .zk-user { justify-content: center; padding: 12px; }

@media (prefers-reduced-motion: reduce) {
  .zk-nav, .zk-nav-ic, .zk-icon-btn, .zk-sess { transition: none; }
}

/* ---- v1.12 通知下拉面板 ---- */
.zk-bell { position: relative; }
.zk-bell-badge {
  position: absolute; top: -3px; right: -3px; min-width: 15px; height: 15px;
  padding: 0 4px; border-radius: 999px; background: var(--zhiku-state-error, #ef4444);
  color: #fff; font-size: 9px; line-height: 15px; text-align: center;
  font-family: var(--zhiku-font-mono);
}
.zk-notif-panel {
  position: fixed; z-index: 3500;
  left: calc(var(--zhiku-shell-sidebar, 260px) + 10px); top: 12px;
  width: 320px; max-height: 70vh; display: flex; flex-direction: column;
  background: var(--zhiku-card); border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg); box-shadow: var(--zhiku-shadow-2);
  overflow: hidden;
}
.zk-notif-panel.is-compact { left: 80px; width: min(320px, calc(100vw - 88px)); }
.zk-notif-head {
  display: flex; align-items: center; justify-content: space-between;
  padding: 10px 14px; border-bottom: 1px solid var(--zhiku-border);
  font-size: 13px; font-weight: 600; color: var(--zhiku-ink);
}
.zk-notif-clear {
  border: none; background: transparent; font-family: inherit; font-size: 11.5px;
  color: var(--zhiku-brand-mid); cursor: pointer;
}
.zk-notif-clear:hover { text-decoration: underline; }
.zk-notif-list { overflow-y: auto; }
.zk-notif-item {
  display: flex; gap: 8px; padding: 10px 14px; cursor: pointer;
  border-bottom: 1px solid var(--zhiku-border);
}
.zk-notif-item:hover { background: var(--zhiku-surface-2); }
.zk-notif-dot {
  flex-shrink: 0; width: 6px; height: 6px; border-radius: 50%;
  background: transparent; margin-top: 6px;
}
.zk-notif-dot.is-unread { background: var(--zhiku-brand-mid); }
.zk-notif-body { min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.zk-notif-title { font-size: 12.5px; color: var(--zhiku-ink); line-height: 1.4; }
.zk-notif-sub {
  font-size: 11.5px; color: var(--zhiku-ink-2); line-height: 1.5;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.zk-notif-time { font-family: var(--zhiku-font-mono); font-size: 10px; color: var(--zhiku-ink-3); }
.zk-notif-empty { padding: 28px 14px; text-align: center; font-size: 12.5px; color: var(--zhiku-ink-3); }
</style>

<!-- v1.48.0 用户下拉卡片：popper teleport 到 body，样式须放全局块；
     宽度由 onUserPopVisible 动态对齐 .zk-user 实测宽度 -->
<style>
.zk-user-popper.el-popper {
  padding: 0;
  border-radius: 14px;
  border: 1px solid var(--zhiku-border);
  box-shadow: var(--zhiku-shadow-2, 0 8px 24px rgba(0, 0, 0, .12));
  overflow: hidden;
  min-width: 0;
}
.zk-user-popper .zk-udrop-head {
  display: flex; align-items: center; gap: 10px;
  padding: 12px 14px;
  background: var(--zhiku-surface-2, #f6f7f9);
  border-bottom: 1px solid var(--zhiku-border);
}
.zk-user-popper .zk-udrop-avatar {
  width: 32px; height: 32px; flex-shrink: 0;
  display: inline-flex; align-items: center; justify-content: center;
  border-radius: 999px;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  color: var(--zhiku-ink-2);
}
.zk-user-popper .zk-udrop-info { display: flex; flex-direction: column; gap: 1px; min-width: 0; }
.zk-user-popper .zk-udrop-name {
  font-size: 13.5px; font-weight: 600; color: var(--zhiku-ink);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.zk-user-popper .zk-udrop-role { font-size: 11px; color: var(--zhiku-ink-3); }
.zk-user-popper .zk-udrop-menu.el-dropdown-menu { padding: 6px; }
.zk-user-popper .zk-udrop-menu .el-dropdown-menu__item {
  display: flex; align-items: center; gap: 8px;
  border-radius: 8px;
  padding: 8px 10px;
  font-size: 13px;
}
.zk-user-popper .zk-udrop-ic { color: var(--zhiku-ink-3); }
.zk-user-popper .zk-udrop-menu .el-dropdown-menu__item:not(.is-disabled):hover {
  background: var(--zhiku-surface-2);
  color: var(--zhiku-ink);
}
.zk-user-popper .zk-udrop-menu .el-dropdown-menu__item:not(.is-disabled):hover .zk-udrop-ic {
  color: var(--zhiku-ink-2);
}
</style>
