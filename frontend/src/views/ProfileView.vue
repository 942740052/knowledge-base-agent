<template>
  <!-- 个人中心 v1.5：与设计稿 page-profile 同源（账号卡 + 偏好卡 + 关于卡） -->
  <div class="profile-page">
    <PageHeader icon="user-round" title="个人中心" sub="账号信息与偏好设置" />
    <div class="profile-grid">
      <!-- 账号信息 -->
      <section class="profile-card" aria-label="账号信息">
        <div class="profile-identity">
          <div class="profile-avatar"><AppIcon name="user-round" :size="24" /></div>
          <div class="profile-identity-main">
            <span class="profile-username">{{ user?.username }}</span>
            <span class="profile-role-badge">{{ user?.role }}</span>
          </div>
        </div>
        <ul class="profile-info-list">
          <li class="profile-info-row">
            <span class="profile-info-label">用户名</span>
            <span class="profile-info-value">{{ user?.username }}</span>
          </li>
          <li class="profile-info-row">
            <span class="profile-info-label">角色</span>
            <span class="profile-info-value">{{ user?.role === 'admin' ? '管理员' : '员工' }}</span>
          </li>
          <li class="profile-info-row">
            <span class="profile-info-label">权限范围</span>
            <span class="profile-info-value">{{ scopeText }}</span>
          </li>
        </ul>
        <p class="profile-note">如需修改账号信息或重置密码请联系管理员</p>
      </section>

      <div class="profile-right-col">
        <!-- 偏好设置 -->
        <section class="profile-card" aria-label="偏好设置">
          <div class="pref-row">
            <span class="pref-label">默认展示引用角标</span>
            <button
              type="button" :class="['pref-switch', { 'is-off': !citeOn }]"
              role="switch" :aria-checked="citeOn" aria-label="默认展示引用角标"
              @click="toggleCite"
            ><span class="pref-switch-knob"></span></button>
          </div>
          <div class="pref-row">
            <span class="pref-label">界面语言</span>
            <span class="pref-value">中文（简体）</span>
          </div>
          <p class="pref-note">偏好保存在本机浏览器，引用角标开关在下次进入问答页时生效</p>
        </section>

        <!-- 关于 -->
        <section class="profile-card" aria-label="关于">
          <div class="about-row">
            <span class="about-product">知库 · 企业知识库 Agent</span>
            <span class="about-version">v1.8.2</span>
          </div>
          <p class="about-desc">基于 RAG 检索与 Agent 编排的企业知识问答系统</p>
          <div class="about-actions">
            <button type="button" class="about-logout" @click="logout">退出登录</button>
          </div>
        </section>
      </div>
    </div>

    <!-- 长期记忆（v1.7 Stage3）：Agent 抽取 pending → 确认后注入问答 -->
    <section class="profile-card mem-card" aria-label="长期记忆">
      <div class="mem-head">
        <div class="mem-titles">
          <span class="mem-title">长期记忆</span>
          <span class="mem-sub">问答中自动提炼，确认后让回答更懂你</span>
        </div>
        <div class="mem-tabs" role="tablist" aria-label="记忆状态筛选">
          <button
            v-for="t in MEM_TABS" :key="t.value" type="button"
            class="mem-tab" :class="{ 'is-active': memStatus === t.value }"
            @click="memStatus = t.value"
          >{{ t.label }}</button>
        </div>
      </div>
      <div class="mem-list">
        <div v-for="m in filteredMemories" :key="m.id" class="mem-item">
          <span class="mem-badge" :class="'is-' + m.status">{{ memLabel(m.status) }}</span>
          <span class="mem-content" :title="m.content">{{ m.content }}</span>
          <span class="mem-time">{{ shortTime(m.created_at) }}</span>
          <div class="mem-acts">
            <a
              v-if="m.status !== 'confirmed'" href="javascript:void(0)"
              class="mem-act" @click="confirmMem(m)"
            >确认</a>
            <a
              v-if="m.status !== 'rejected'" href="javascript:void(0)"
              class="mem-act" @click="rejectMem(m)"
            >忽略</a>
            <a href="javascript:void(0)" class="mem-act" @click="editMem(m)">编辑</a>
            <a href="javascript:void(0)" class="mem-act is-del" @click="deleteMem(m)">删除</a>
          </div>
        </div>
        <div v-if="!filteredMemories.length" class="mem-empty">
          暂无{{ memStatus === 'all' ? '' : MEM_TABS.find(t => t.value === memStatus)?.label }}记忆
        </div>
      </div>
      <p class="mem-note">已确认的记忆会在知识库问答时作为个性化参考注入提示词；与参考资料冲突时以资料为准</p>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import AppIcon from '../components/AppIcon.vue'
import PageHeader from '../components/PageHeader.vue'
import { useAuthStore } from '../stores/auth'
import api from '../api/client'

const auth = useAuthStore()
const router = useRouter()
const user = auth.user

// 权限范围描述（按角色区分）
const scopeText = computed(() =>
  user?.role === 'admin' ? '问答 + 管理区全部功能' : '问答 · 会话 · 知识库概览',
)

// 引用角标偏好：ChatView 挂载时读取 zhiku_pref_cite（off 关闭）
const citeOn = ref(localStorage.getItem('zhiku_pref_cite') !== 'off')
function toggleCite() {
  citeOn.value = !citeOn.value
  localStorage.setItem('zhiku_pref_cite', citeOn.value ? 'on' : 'off')
}

function logout() {
  auth.logout()
  router.push('/login')
}

// ===== 长期记忆（v1.7 Stage3，对齐 WeKnora 记忆确认流）=====
interface MemItem {
  id: number
  content: string
  status: 'pending' | 'confirmed' | 'rejected'
  created_at: string
}

const MEM_TABS = [
  { label: '全部', value: 'all' },
  { label: '待确认', value: 'pending' },
  { label: '已确认', value: 'confirmed' },
  { label: '已忽略', value: 'rejected' },
] as const

const memories = ref<MemItem[]>([])
const memStatus = ref<string>('all')

const filteredMemories = computed(() =>
  memStatus.value === 'all'
    ? memories.value
    : memories.value.filter((m) => m.status === memStatus.value),
)

const memLabel = (s: string) =>
  ({ pending: '待确认', confirmed: '已确认', rejected: '已忽略' })[s] || s
const shortTime = (t: string) => (t || '').replace('T', ' ').slice(0, 16)

async function loadMemories() {
  try {
    const { data } = await api.get('/memories')
    memories.value = data
  } catch {
    /* 静默：记忆加载失败不阻断页面 */
  }
}

async function confirmMem(m: MemItem) {
  await api.post(`/memories/${m.id}/confirm`)
  m.status = 'confirmed'
  ElMessage.success('已确认，下次问答开始生效')
}

async function rejectMem(m: MemItem) {
  await api.patch(`/memories/${m.id}`, { status: 'rejected' })
  m.status = 'rejected'
}

async function editMem(m: MemItem) {
  try {
    const { value } = await ElMessageBox.prompt('修改记忆内容', '编辑记忆', {
      inputValue: m.content, inputPattern: /\S+/, inputErrorMessage: '内容不能为空',
    })
    const { data } = await api.patch(`/memories/${m.id}`, { content: value.trim() })
    m.content = value.trim()
    if (data.status) m.status = data.status
  } catch {
    /* 取消 */
  }
}

async function deleteMem(m: MemItem) {
  try {
    await ElMessageBox.confirm('删除这条记忆？删除后不再生效。', '删除记忆', { type: 'warning' })
  } catch {
    return
  }
  await api.delete(`/memories/${m.id}`)
  memories.value = memories.value.filter((x) => x.id !== m.id)
}

onMounted(loadMemories)
</script>

<style scoped>
/* ---- 个人中心页 ---- */
.profile-page {
  max-width: 900px;
  margin: 0 auto;
  width: 100%;
  padding: 0 28px 28px;
  font-variant-numeric: tabular-nums;
}

.profile-header { margin-bottom: 20px; }
.profile-title { margin: 0; font-size: 20px; font-weight: 600; color: var(--zhiku-ink); }
.profile-subtitle { margin: 4px 0 0; font-size: 13px; color: var(--zhiku-ink-2); }

.profile-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 20px;
  align-items: start;
}

.profile-card {
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  padding: 20px;
}

/* ---- 左卡：账号信息 ---- */
.profile-identity {
  display: flex;
  align-items: center;
  gap: 14px;
  padding-bottom: 16px;
}
.profile-avatar {
  width: 56px;
  height: 56px;
  flex-shrink: 0;
  border-radius: 50%;
  background: var(--zhiku-surface-2);
  border: 1px solid var(--zhiku-border);
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--zhiku-ink-3);
}
.profile-identity-main {
  display: flex;
  align-items: center;
  gap: 8px;
}
.profile-username { font-size: 16px; font-weight: 600; color: var(--zhiku-ink); }
.profile-role-badge {
  font-family: var(--zhiku-font-mono);
  font-size: 10px;
  color: var(--zhiku-ink-2);
  background: var(--zhiku-surface-2);
  border: 1px solid var(--zhiku-border);
  border-radius: 999px;
  padding: 2px 8px;
}

.profile-info-list { list-style: none; margin: 0; padding: 0; }
.profile-info-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 0;
}
.profile-info-row + .profile-info-row { border-top: 1px solid var(--zhiku-border); }
.profile-info-label { font-size: 12px; color: var(--zhiku-ink-3); }
.profile-info-value { font-family: var(--zhiku-font-mono); font-size: 13px; color: var(--zhiku-ink); }

.profile-note { margin: 12px 0 0; font-size: 12px; color: var(--zhiku-ink-3); }

/* ---- 右列 ---- */
.profile-right-col {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

/* ---- 偏好设置 ---- */
.pref-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.pref-row + .pref-row { margin-top: 14px; }
.pref-label { font-size: 13px; color: var(--zhiku-ink); }

.pref-switch {
  position: relative;
  width: 44px;
  height: 24px;
  flex-shrink: 0;
  border: none;
  border-radius: 999px;
  background: var(--zhiku-brand-mid);
  cursor: pointer;
  transition: background 160ms ease;
}
.pref-switch.is-off { background: var(--zhiku-border); }
.pref-switch-knob {
  position: absolute;
  top: 3px;
  right: 3px;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: var(--zhiku-card);
  transition: transform 160ms ease;
}
.pref-switch.is-off .pref-switch-knob { transform: translateX(-20px); }

.pref-value { font-size: 13px; color: var(--zhiku-ink-2); }
.pref-note { margin: 14px 0 0; font-size: 12px; color: var(--zhiku-ink-3); }

/* ---- 关于 ---- */
.about-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.about-product { font-size: 13px; font-weight: 600; color: var(--zhiku-ink); }
.about-version { font-family: var(--zhiku-font-mono); font-size: 11px; color: var(--zhiku-ink-3); }
.about-desc { margin: 6px 0 0; font-size: 12px; color: var(--zhiku-ink-2); }

.about-actions {
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid var(--zhiku-border);
}
.about-logout {
  font-family: var(--zhiku-font-sans);
  font-size: 13px;
  color: var(--zhiku-state-error);
  background: none;
  border: none;
  padding: 0;
  cursor: pointer;
}
.about-logout:hover { opacity: 0.85; }

/* ---- 长期记忆卡（v1.7） ---- */
.mem-card { margin-top: 20px; }
.mem-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 12px;
}
.mem-titles { display: flex; flex-direction: column; gap: 2px; }
.mem-title { font-size: 14px; font-weight: 600; color: var(--zhiku-ink); }
.mem-sub { font-size: 12px; color: var(--zhiku-ink-3); }
.mem-tabs { display: flex; gap: 2px; padding: 3px; background: var(--zhiku-surface-2); border-radius: var(--zhiku-radius-md); }
.mem-tab {
  border: none;
  background: transparent;
  border-radius: 7px;
  padding: 5px 11px;
  font-family: inherit;
  font-size: 12px;
  color: var(--zhiku-ink-2);
  cursor: pointer;
}
.mem-tab.is-active { background: var(--zhiku-card); color: var(--zhiku-ink); font-weight: 500; box-shadow: var(--zhiku-shadow-1); }
.mem-list { display: flex; flex-direction: column; }
.mem-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 2px;
}
.mem-item + .mem-item { border-top: 1px solid var(--zhiku-border); }
.mem-badge {
  flex-shrink: 0;
  font-family: var(--zhiku-font-mono);
  font-size: 10px;
  line-height: 1;
  padding: 3px 8px;
  border-radius: 999px;
  background: var(--zhiku-surface-2);
  color: var(--zhiku-ink-2);
}
.mem-badge.is-confirmed { background: var(--zhiku-brand-wash); color: var(--zhiku-brand-mid); }
.mem-badge.is-rejected { opacity: .55; }
.mem-content {
  flex: 1;
  min-width: 0;
  font-size: 13px;
  color: var(--zhiku-ink);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.mem-time {
  flex-shrink: 0;
  font-family: var(--zhiku-font-mono);
  font-size: 10.5px;
  color: var(--zhiku-ink-3);
}
.mem-acts { display: flex; align-items: center; gap: 10px; flex-shrink: 0; }
.mem-act { font-size: 12px; text-decoration: none; color: var(--zhiku-ink-2); }
.mem-act:hover { color: var(--zhiku-brand-mid); }
.mem-act.is-del { color: var(--zhiku-state-error); }
.mem-empty { padding: 24px 8px; text-align: center; font-size: 12.5px; color: var(--zhiku-ink-3); }
.mem-note { margin: 12px 0 0; font-size: 11.5px; line-height: 1.6; color: var(--zhiku-ink-3); }
@media (max-width: 720px) { .mem-time { display: none; } }
</style>
