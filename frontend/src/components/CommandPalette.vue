<template>
  <!-- ⌘K 命令面板（v1.7 Stage3）：全局快捷键唤起，导航跳转 + 快捷新建
       自绘模态（非 el-dialog）：毛玻璃遮罩 + 居中 560px 面板，键盘上下/回车/Esc -->
  <Teleport to="body">
    <div v-if="visible" class="cpal-mask" @click.self="close">
      <div class="cpal" role="dialog" aria-label="命令面板">
        <div class="cpal-input-row">
          <AppIcon name="search" :size="15" class="cpal-search-ic" />
          <input
            ref="inputEl" v-model="query" class="cpal-input" type="text"
            placeholder="搜索页面或操作…"
            @keydown.down.prevent="move(1)"
            @keydown.up.prevent="move(-1)"
            @keydown.enter.prevent="exec(active)"
            @keydown.esc.prevent="close"
          >
          <span class="cpal-kbd">Esc</span>
        </div>
        <div class="cpal-list">
          <button
            v-for="(c, i) in filtered" :key="c.id" type="button"
            class="cpal-item" :class="{ 'is-active': i === active }"
            @mouseenter="active = i" @click="exec(i)"
          >
            <AppIcon :name="c.icon" :size="15" class="cpal-item-ic" />
            <span class="cpal-item-label">{{ c.label }}</span>
            <span class="cpal-item-hint">{{ c.hint }}</span>
          </button>
          <div v-if="!filtered.length" class="cpal-empty">没有匹配的命令</div>
        </div>
        <div class="cpal-foot">
          <span><i class="cpal-kbd">↑↓</i> 选择</span>
          <span><i class="cpal-kbd">↵</i> 打开</span>
          <span class="cpal-foot-tip">按 Ctrl / ⌘ + K 随时唤起</span>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import AppIcon from './AppIcon.vue'
import { useAuthStore } from '../stores/auth'

interface Command {
  id: string
  label: string
  icon: string
  hint: string
  to?: string
  action?: () => void
}

const router = useRouter()
const auth = useAuthStore()

const visible = ref(false)
const query = ref('')
const active = ref(0)
const inputEl = ref<HTMLInputElement | null>(null)

const commands = computed<Command[]>(() => {
  // v1.29.0 角色分离：管理员命令面板不给员工侧入口（含新对话/会话列表），
  // 否则菜单隐藏后仍可从这里绕过
  if (auth.isAdmin) {
    return [
      { id: 'admin-dashboard', label: '管理总览', icon: 'layout-dashboard', hint: '管理', to: '/admin/dashboard' },
      { id: 'admin-docs', label: '文档管理', icon: 'file-text', hint: '管理', to: '/admin/docs' },
      { id: 'admin-tasks', label: '任务中心', icon: 'clock', hint: '管理', to: '/admin/tasks' },
      { id: 'admin-users', label: '用户与权限', icon: 'users', hint: '管理', to: '/admin/users' },
      { id: 'admin-spaces', label: '知识库空间', icon: 'folder-open', hint: '管理', to: '/admin/spaces' },
      { id: 'admin-logs', label: '运行日志', icon: 'scroll-text', hint: '管理', to: '/admin/logs' },
      { id: 'toolbox', label: '工具箱', icon: 'wrench', hint: 'MCP 服务 / 技能 / 评测集', to: '/toolbox' },
      { id: 'models', label: '模型目录', icon: 'cpu', hint: '管理', to: '/models' },
      { id: 'profile', label: '个人中心', icon: 'user-round', hint: '账号与偏好', to: '/profile' },
    ]
  }
  return [
    { id: 'chat', label: '新对话', icon: 'message-square-plus', hint: '开始一次问答', to: '/' },
    { id: 'kb-overview', label: '知识库', icon: 'library', hint: '概览与导航', to: '/kb-overview' },
    { id: 'agents', label: '智能体', icon: 'bot', hint: '预设开场白', to: '/agents' },
    { id: 'artifacts', label: '产物', icon: 'package', hint: '引用产物', to: '/artifacts' },
    { id: 'toolbox', label: '工具箱', icon: 'wrench', hint: '内置与 MCP 工具', to: '/toolbox' },
    { id: 'sessions', label: '会话列表', icon: 'history', hint: '历史对话', to: '/sessions' },
    { id: 'profile', label: '个人中心', icon: 'user-round', hint: '记忆与偏好', to: '/profile' },
  ]
})

const filtered = computed(() => {
  const q = query.value.trim().toLowerCase()
  if (!q) return commands.value
  return commands.value.filter(
    (c) => c.label.toLowerCase().includes(q) || c.hint.toLowerCase().includes(q),
  )
})

watch([query, filtered], () => {
  active.value = 0
})

function open() {
  visible.value = true
  query.value = ''
  active.value = 0
  void nextTick(() => inputEl.value?.focus())
}

function close() {
  visible.value = false
}

function move(d: number) {
  const n = filtered.value.length
  if (!n) return
  active.value = (active.value + d + n) % n
}

function exec(i: number) {
  const c = filtered.value[i]
  if (!c) return
  close()
  if (c.action) c.action()
  else if (c.to) router.push(c.to)
}

function onKeydown(e: KeyboardEvent) {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault()
    visible.value ? close() : open()
  }
}

defineExpose({ open })

onMounted(() => window.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown))
</script>

<style scoped>
.cpal-mask {
  position: fixed;
  inset: 0;
  z-index: 3200;
  background: rgba(20, 26, 23, .45);
  backdrop-filter: blur(2px);
  display: flex;
  align-items: flex-start;
  justify-content: center;
  padding: 12vh 16px 0;
}
.cpal {
  width: 560px;
  max-width: 100%;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  box-shadow: var(--zhiku-shadow-2);
  overflow: hidden;
}
.cpal-input-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 14px 16px;
  border-bottom: 1px solid var(--zhiku-border);
}
.cpal-search-ic { color: var(--zhiku-ink-3); flex-shrink: 0; }
.cpal-input {
  flex: 1;
  min-width: 0;
  border: none;
  outline: none;
  background: transparent;
  font-family: inherit;
  font-size: 14.5px;
  color: var(--zhiku-ink);
}
.cpal-input::placeholder { color: var(--zhiku-ink-3); }
.cpal-kbd {
  flex-shrink: 0;
  font-family: var(--zhiku-font-mono);
  font-style: normal;
  font-size: 10px;
  color: var(--zhiku-ink-3);
  border: 1px solid var(--zhiku-border);
  border-radius: 5px;
  padding: 2px 6px;
  background: var(--zhiku-surface-2);
}
.cpal-list {
  max-height: 320px;
  overflow-y: auto;
  padding: 6px;
}
.cpal-item {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 9px 11px;
  border: none;
  background: transparent;
  border-radius: var(--zhiku-radius-md);
  font-family: inherit;
  text-align: left;
  cursor: pointer;
}
.cpal-item.is-active { background: var(--zhiku-brand-wash); }
.cpal-item-ic { color: var(--zhiku-ink-3); flex-shrink: 0; }
.cpal-item.is-active .cpal-item-ic,
.cpal-item.is-active .cpal-item-label { color: var(--zhiku-brand-mid); }
.cpal-item-label { font-size: 13.5px; color: var(--zhiku-ink); }
.cpal-item-hint {
  margin-left: auto;
  font-size: 11px;
  color: var(--zhiku-ink-3);
}
.cpal-empty { padding: 28px 12px; text-align: center; font-size: 13px; color: var(--zhiku-ink-3); }
.cpal-foot {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 9px 16px;
  border-top: 1px solid var(--zhiku-border);
  font-size: 11px;
  color: var(--zhiku-ink-3);
}
.cpal-foot-tip { margin-left: auto; }
</style>
