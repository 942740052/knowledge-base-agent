<template>
  <div class="layout">
    <!-- 顶部栏 -->
    <header class="topbar">
      <div class="tb-brand" @click="$router.push('/')">
        <span class="tb-logo">知库</span>
        <span class="tb-sub">ZHIKU · AGENT</span>
      </div>
      <div class="tb-right">
        <el-tag v-if="isAdmin" size="small" type="success" effect="plain">admin</el-tag>
        <el-dropdown @command="onCommand">
          <span class="tb-user">{{ user?.username }} ▾</span>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="logout">退出登录</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </div>
    </header>

    <div class="body">
      <!-- 侧栏 -->
      <aside class="sidebar">
        <el-menu :default-active="$route.name as string" router>
          <el-menu-item index="chat" route="/">
            <el-icon><ChatDotRound /></el-icon><span>问答</span>
          </el-menu-item>
          <el-menu-item index="sessions" route="/sessions">
            <el-icon><Clock /></el-icon><span>会话列表</span>
          </el-menu-item>
          <el-divider v-if="isAdmin" />
          <template v-if="isAdmin">
            <div class="sb-group">管理区</div>
            <el-menu-item index="admin-docs" route="/admin/docs">
              <el-icon><Document /></el-icon><span>文档管理</span>
            </el-menu-item>
            <el-menu-item index="admin-users" route="/admin/users">
              <el-icon><User /></el-icon><span>用户与权限</span>
            </el-menu-item>
            <el-menu-item index="admin-spaces" route="/admin/spaces">
              <el-icon><FolderOpened /></el-icon><span>知识库空间</span>
            </el-menu-item>
            <el-menu-item index="admin-logs" route="/admin/logs">
              <el-icon><Memo /></el-icon><span>运行日志</span>
            </el-menu-item>
          </template>
        </el-menu>
      </aside>

      <!-- 内容区 -->
      <main class="content">
        <router-view />
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import { useRouter } from 'vue-router'
import {
  ChatDotRound, Clock, Document, User, FolderOpened, Memo,
} from '@element-plus/icons-vue'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const router = useRouter()
const user = auth.user
const isAdmin = auth.isAdmin

function onCommand(cmd: string) {
  if (cmd === 'logout') {
    auth.logout()
    router.push('/login')
  }
}
</script>

<style scoped>
.layout { height: 100%; display: flex; flex-direction: column; }
.topbar {
  height: var(--topbar-h); background: var(--panel); border-bottom: 1px solid var(--border);
  display: flex; align-items: center; justify-content: space-between; padding: 0 20px;
  flex-shrink: 0;
}
.tb-brand { display: flex; align-items: baseline; gap: 10px; cursor: pointer; }
.tb-logo { font-size: 16px; font-weight: 600; color: var(--text); }
.tb-sub { font-family: var(--mono); font-size: 10px; letter-spacing: 2px; color: var(--text3); }
.tb-right { display: flex; align-items: center; gap: 12px; }
.tb-user { cursor: pointer; color: var(--text2); font-size: 13px; }
.body { flex: 1; display: flex; min-height: 0; }
.sidebar {
  width: var(--sidebar-w); background: var(--panel); border-right: 1px solid var(--border);
  padding: 8px 6px; flex-shrink: 0; overflow-y: auto;
}
.sb-group {
  font-family: var(--mono); font-size: 10px; letter-spacing: 1.5px; color: var(--text3);
  padding: 10px 14px 4px;
}
.sidebar :deep(.el-menu) { border-right: none; }
.sidebar :deep(.el-menu-item.is-active) {
  background: rgba(16, 185, 129, 0.1); color: var(--brand);
  border-left: 2px solid var(--brand);
}
.content { flex: 1; overflow-y: auto; padding: 24px; background: var(--bg); }
</style>
