<template>
  <!-- 应用壳 v1.5：与设计稿 project-shell 完全同源（topbar 56px + sidebar 216px + page-main） -->
  <div class="app-frame">
    <!-- 顶栏 -->
    <header class="topbar">
      <div class="tb-brand" @click="$router.push('/')">
        <div class="tb-logo"><AppIcon name="library" :size="16" /></div>
        <span class="tb-name">知库</span>
        <span class="tb-sub">ZHIKU · AGENT</span>
      </div>
      <el-dropdown trigger="click" @command="onCommand">
        <div class="tb-user">
          <span v-if="isAdmin" class="tb-badge">admin</span>
          <span class="tb-user-name">{{ user?.username }}</span>
          <span class="tb-avatar"><AppIcon name="user-round" :size="14" /></span>
          <AppIcon name="chevron-down" :size="14" class="tb-caret" />
        </div>
        <template #dropdown>
          <el-dropdown-menu>
            <el-dropdown-item command="profile">个人中心</el-dropdown-item>
            <el-dropdown-item command="logout" divided>退出登录</el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>
    </header>

    <div class="app-body">
      <!-- 侧栏 -->
      <aside class="sidebar">
        <nav class="nav-group" aria-label="用户导航">
          <router-link
            v-for="n in userNav" :key="n.name" :to="n.to"
            class="nav-item" :class="{ 'is-active': route.name === n.name }"
          >
            <AppIcon :name="n.icon" :size="18" class="nav-item-ic" /><span>{{ n.label }}</span>
          </router-link>
        </nav>

        <template v-if="isAdmin">
          <div class="nav-divider"></div>
          <div class="nav-group-title">管理区</div>
          <nav class="nav-group" aria-label="管理区导航">
            <router-link
              v-for="n in adminNav" :key="n.name" :to="n.to"
              class="nav-item" :class="{ 'is-active': route.name === n.name }"
            >
              <AppIcon :name="n.icon" :size="18" class="nav-item-ic" /><span>{{ n.label }}</span>
            </router-link>
          </nav>
        </template>
      </aside>

      <!-- 主内容 -->
      <main class="page-main">
        <router-view />
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import { useRoute, useRouter } from 'vue-router'
import AppIcon from '../components/AppIcon.vue'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()
const user = auth.user
const isAdmin = auth.isAdmin

// 用户区 4 项导航
const userNav = [
  { name: 'chat', to: '/', icon: 'message-square', label: '问答' },
  { name: 'sessions', to: '/sessions', icon: 'history', label: '会话列表' },
  { name: 'kb-overview', to: '/kb-overview', icon: 'library', label: '知识库概览' },
  { name: 'profile', to: '/profile', icon: 'user-round', label: '个人中心' },
]
// 管理区 5 项导航（仅 admin 可见）
const adminNav = [
  { name: 'admin-dashboard', to: '/admin/dashboard', icon: 'layout-dashboard', label: '管理总览' },
  { name: 'admin-docs', to: '/admin/docs', icon: 'file-text', label: '文档管理' },
  { name: 'admin-users', to: '/admin/users', icon: 'users', label: '用户与权限' },
  { name: 'admin-spaces', to: '/admin/spaces', icon: 'folder-open', label: '知识库空间' },
  { name: 'admin-logs', to: '/admin/logs', icon: 'scroll-text', label: '运行日志' },
]

function onCommand(cmd: string) {
  if (cmd === 'profile') router.push('/profile')
  else if (cmd === 'logout') {
    auth.logout()
    router.push('/login')
  }
}
</script>

<style scoped>
.app-frame {
  height: 100vh;
  display: flex;
  flex-direction: column;
  color: var(--zhiku-ink);
  background: var(--zhiku-background);
}

/* ---- 顶栏 ---- */
.topbar {
  height: var(--topbar-h);
  flex-shrink: 0;
  background: var(--zhiku-card);
  border-bottom: 1px solid var(--zhiku-border);
  padding: 0 20px;
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.tb-brand { display: flex; align-items: center; gap: 10px; cursor: pointer; }
.tb-logo {
  width: 28px; height: 28px; flex-shrink: 0;
  background: var(--zhiku-primary);
  border-radius: var(--zhiku-radius-sm);
  display: flex; align-items: center; justify-content: center;
  color: var(--zhiku-primary-foreground);
}
.tb-name { font-size: 15px; font-weight: 600; color: var(--zhiku-ink); }
.tb-sub {
  font-family: var(--zhiku-font-mono);
  font-size: 10px; letter-spacing: 2px;
  color: var(--zhiku-ink-3);
}
.tb-user {
  display: flex; align-items: center; gap: 8px;
  padding: 5px 10px 5px 12px;
  border-radius: 999px;
  cursor: pointer;
  outline: none;
}
.tb-user:hover { background: var(--zhiku-surface-2); }
.tb-badge {
  font-family: var(--zhiku-font-mono);
  font-size: 9px; letter-spacing: 1px;
  color: var(--zhiku-brand-mid);
  background: var(--zhiku-brand-wash);
  border: 1px solid var(--zhiku-brand-dim);
  border-radius: var(--zhiku-radius-sm);
  padding: 1px 6px;
}
.tb-user-name { font-size: 13px; color: var(--zhiku-ink-2); }
.tb-avatar {
  width: 26px; height: 26px; flex-shrink: 0;
  border-radius: 50%;
  background: var(--zhiku-surface-2);
  border: 1px solid var(--zhiku-border);
  display: flex; align-items: center; justify-content: center;
  color: var(--zhiku-ink-3);
}
.tb-caret { color: var(--zhiku-ink-3); }

/* ---- 主体 ---- */
.app-body { flex: 1; display: flex; min-height: 0; }

/* ---- 侧边栏 ---- */
.sidebar {
  width: var(--sidebar-w);
  flex-shrink: 0;
  background: var(--zhiku-card);
  border-right: 1px solid var(--zhiku-border);
  padding: 12px 8px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
}
.nav-group { display: flex; flex-direction: column; gap: 2px; }
.nav-item {
  display: flex; align-items: center; gap: 10px;
  padding: 9px 12px;
  border-radius: var(--zhiku-radius-md);
  color: var(--zhiku-ink-2);
  font-size: 13.5px;
  text-decoration: none;
}
.nav-item-ic { color: var(--zhiku-ink-3); }
.nav-item:hover { background: var(--zhiku-surface-2); }
.nav-item.is-active {
  background: var(--zhiku-brand-wash);
  color: var(--zhiku-brand-mid);
  font-weight: 600;
}
.nav-item.is-active .nav-item-ic { color: var(--zhiku-brand-mid); }

/* ---- 管理区分组 ---- */
.nav-divider {
  height: 1px;
  background: var(--zhiku-border);
  margin: 14px 4px 6px;
}
.nav-group-title {
  font-family: var(--zhiku-font-mono);
  font-size: 10px; letter-spacing: 1.5px;
  color: var(--zhiku-ink-3);
  padding: 8px 12px 4px;
}

/* ---- 主内容框 ---- */
.page-main {
  flex: 1;
  min-width: 0;
  overflow-y: auto;
  background: var(--zhiku-background);
  padding: 24px 28px;
}
</style>
