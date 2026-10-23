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
            <span class="about-version">v1.5</span>
          </div>
          <p class="about-desc">基于 RAG 检索与 Agent 编排的企业知识问答系统</p>
          <div class="about-actions">
            <button type="button" class="about-logout" @click="logout">退出登录</button>
          </div>
        </section>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import AppIcon from '../components/AppIcon.vue'
import PageHeader from '../components/PageHeader.vue'
import { useAuthStore } from '../stores/auth'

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
</style>
