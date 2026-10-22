<template>
  <div class="login-page">
    <main class="stage">
      <header class="mark-row">
        <span class="mark">知</span>
        <div class="mark-word">知库<span class="mark-tag">ZHIKU</span></div>
      </header>

      <div class="card">
        <div class="seg" role="tablist" aria-label="登录 / 注册切换">
          <button type="button" role="tab" :aria-selected="mode === 'login'" :class="{ on: mode === 'login' }" @click="mode = 'login'">登录</button>
          <button type="button" role="tab" :aria-selected="mode === 'register'" :class="{ on: mode === 'register' }" @click="mode = 'register'">注册</button>
        </div>

        <h1 class="auth-title">{{ mode === 'login' ? '欢迎回来' : '创建账号' }}</h1>
        <p class="auth-desc">{{ mode === 'login' ? '登录以继续使用企业知识智能问答' : '注册后默认为员工角色，权限由管理员分配' }}</p>

        <!-- 登录 -->
        <el-form v-show="mode === 'login'" ref="loginRef" :model="loginForm" :rules="loginRules" class="auth-form" @submit.prevent>
          <el-form-item prop="username">
            <el-input v-model="loginForm.username" size="large" placeholder="用户名" :prefix-icon="User" autocomplete="username" />
          </el-form-item>
          <el-form-item prop="password">
            <el-input
              v-model="loginForm.password" size="large" type="password" show-password
              placeholder="密码" :prefix-icon="Lock" autocomplete="current-password" @keyup.enter="doLogin"
            />
          </el-form-item>
          <div class="helper-row">
            <el-checkbox v-model="remember">记住用户名</el-checkbox>
            <a class="helper-link" href="javascript:void 0" @click="onForgot">忘记密码？</a>
          </div>
          <el-button class="auth-submit" type="primary" size="large" native-type="submit" :loading="loading" @click="doLogin">登 录</el-button>
        </el-form>

        <!-- 注册 -->
        <el-form v-show="mode === 'register'" ref="regRef" :model="regForm" :rules="regRules" class="auth-form" @submit.prevent>
          <el-form-item prop="username">
            <el-input v-model="regForm.username" size="large" placeholder="用户名（2–20 个字符）" :prefix-icon="User" autocomplete="username" />
          </el-form-item>
          <el-form-item prop="password">
            <el-input v-model="regForm.password" size="large" type="password" show-password placeholder="密码（字母 + 数字，至少 6 位）" :prefix-icon="Lock" autocomplete="new-password" />
          </el-form-item>
          <div v-if="regForm.password" class="strength">
            <div class="bars" :class="`s${strength}`"><i :class="{ on: strength >= 1 }" /><i :class="{ on: strength >= 2 }" /><i :class="{ on: strength >= 3 }" /></div>
            <span>密码强度：{{ ['弱', '中', '强'][strength - 1] }}</span>
          </div>
          <el-form-item prop="password2">
            <el-input v-model="regForm.password2" size="large" type="password" show-password placeholder="确认密码" :prefix-icon="Lock" autocomplete="new-password" @keyup.enter="doRegister" />
          </el-form-item>
          <el-button class="auth-submit" type="primary" size="large" native-type="submit" :loading="loading" @click="doRegister">注 册</el-button>
        </el-form>

        <!-- 第三方登录（占位，待后端接入 OAuth） -->
        <div class="auth-divider"><span>其他登录方式</span></div>
        <div class="oauth-row">
          <button type="button" title="企业微信" aria-label="企业微信登录" @click="onOAuth('企业微信')">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
              <path d="M21 11.6a8.4 8.4 0 0 1-8.5 8.2c-1.1 0-2.2-.2-3.1-.6L4.2 20.4l1.3-3.9A8 8 0 0 1 4 11.6C4 7 7.8 3.4 12.5 3.4S21 7 21 11.6Z"/>
              <circle cx="9.2" cy="11.6" r="1" fill="currentColor" stroke="none"/>
              <circle cx="12.5" cy="11.6" r="1" fill="currentColor" stroke="none"/>
              <circle cx="15.8" cy="11.6" r="1" fill="currentColor" stroke="none"/>
            </svg>
          </button>
          <button type="button" title="飞书" aria-label="飞书登录" @click="onOAuth('飞书')">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
              <path d="M21.5 2.5 11.6 12.4"/>
              <path d="M21.5 2.5 14.9 21a.5.5 0 0 1-.92.06L11.6 12.4l-8.66-2.38a.5.5 0 0 1-.06-.92L21.5 2.5Z"/>
            </svg>
          </button>
          <button type="button" title="GitHub" aria-label="GitHub 登录" @click="onOAuth('GitHub')">
            <svg viewBox="0 0 24 24" fill="currentColor">
              <path d="M12 0C5.37 0 0 5.37 0 12c0 5.31 3.435 9.795 8.205 11.385.6.105.825-.255.825-.57 0-.285-.015-1.23-.015-2.235-3.015.555-3.795-.735-4.035-1.41-.135-.345-.72-1.41-1.23-1.695-.42-.225-1.02-.78-.015-.795.945-.015 1.62.87 1.845 1.23 1.08 1.815 2.805 1.305 3.495.99.105-.78.42-1.305.765-1.605-2.67-.3-5.46-1.335-5.46-5.925 0-1.305.465-2.385 1.23-3.225-.12-.3-.54-1.53.12-3.18 0 0 1.005-.315 3.3 1.23.96-.27 1.98-.405 3-.405s2.04.135 3 .405c2.295-1.56 3.3-1.23 3.3-1.23.66 1.65.24 2.88.12 3.18.765.84 1.23 1.905 1.23 3.225 0 4.605-2.805 5.625-5.475 5.925.435.375.81 1.095.81 2.22 0 1.605-.015 2.895-.015 3.3 0 .315.225.69.825.57A12.02 12.02 0 0 0 24 12c0-6.63-5.37-12-12-12z"/>
            </svg>
          </button>
        </div>
      </div>

      <p class="stack-line">LLM · RAG · LangGraph · Vue 3 + FastAPI</p>
    </main>

    <p class="page-copy">© 2026 知库 · 企业知识库智能问答系统</p>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import type { FormInstance, FormRules } from 'element-plus'
import { Lock, User } from '@element-plus/icons-vue'
import api from '../api/client'
import { useAuthStore } from '../stores/auth'

const REMEMBER_KEY = 'zhiku_remember_username'

const router = useRouter()
const auth = useAuthStore()

const mode = ref<'login' | 'register'>('login')
const loading = ref(false)
const remember = ref(false)

const loginRef = ref<FormInstance>()
const regRef = ref<FormInstance>()

const loginForm = reactive({ username: '', password: '' })
const regForm = reactive({ username: '', password: '', password2: '' })

/* 密码强度：混合（字母+数字）为硬门槛，按字符数排级
   不混合或 <6 位 → 弱；混合 6–9 位 → 中；混合 ≥10 位 → 强 */
const strength = computed(() => {
  const p = regForm.password
  if (!p) return 0
  const mixed = /[a-zA-Z]/.test(p) && /\d/.test(p)
  if (!mixed || p.length < 6) return 1
  if (p.length < 10) return 2
  return 3
})

const loginRules: FormRules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
}

const regRules: FormRules = {
  username: [
    { required: true, message: '请输入用户名', trigger: 'blur' },
    { min: 2, max: 20, message: '用户名长度为 2–20 个字符', trigger: 'blur' },
  ],
  password: [
    { required: true, message: '请输入密码', trigger: 'blur' },
    { min: 6, message: '密码至少 6 位', trigger: 'blur' },
    {
      validator: (_rule, value: string, callback) => {
        if (value && !(/[a-zA-Z]/.test(value) && /\d/.test(value))) callback(new Error('密码需同时包含字母和数字'))
        else callback()
      },
      trigger: 'blur',
    },
  ],
  password2: [
    { required: true, message: '请再次输入密码', trigger: 'blur' },
    {
      validator: (_rule, value: string, callback) => {
        if (value !== regForm.password) callback(new Error('两次输入的密码不一致'))
        else callback()
      },
      trigger: 'blur',
    },
  ],
}

onMounted(() => {
  const saved = localStorage.getItem(REMEMBER_KEY)
  if (saved) {
    loginForm.username = saved
    remember.value = true
  }
})

/** 统一错误提示：响应拦截器对 401 不弹消息（避免与跳转冲突），此处补齐 */
function showError(e: unknown) {
  const err = e as { response?: { status?: number; data?: { detail?: string } } }
  if (err.response?.status === 401) {
    ElMessage.error(err.response.data?.detail || '用户名或密码错误')
  }
  // 其余状态码已由 client.ts 拦截器统一提示
}

async function doLogin() {
  const ok = await loginRef.value?.validate().catch(() => false)
  if (!ok) return
  loading.value = true
  try {
    const { data } = await api.post('/auth/login', loginForm)
    if (remember.value) localStorage.setItem(REMEMBER_KEY, loginForm.username)
    else localStorage.removeItem(REMEMBER_KEY)
    auth.setAuth(data.token, data.user)
    router.push('/')
  } catch (e) {
    showError(e)
  } finally {
    loading.value = false
  }
}

async function doRegister() {
  const ok = await regRef.value?.validate().catch(() => false)
  if (!ok) return
  loading.value = true
  try {
    const { data } = await api.post('/auth/register', {
      username: regForm.username,
      password: regForm.password,
    })
    auth.setAuth(data.token, data.user)
    ElMessage.success('注册成功，已自动登录')
    router.push('/')
  } catch (e) {
    showError(e)
  } finally {
    loading.value = false
  }
}

function onForgot() {
  ElMessage.info('请联系管理员重置密码')
}

function onOAuth(name: string) {
  ElMessage.info(`${name}登录暂未接入，请使用账号密码登录`)
}
</script>

<style scoped>
/* ============ 简约质感方案：暖白中性底 + 居中单卡片，翡翠仅作点缀 ============ */
.login-page {
  position: relative;
  min-height: 100dvh;
  display: grid;
  place-items: center;
  padding: 48px 24px 72px;
  background: #fafaf9;
}
/* 顶部翡翠微光 */
.login-page::before {
  content: '';
  position: fixed;
  inset: 0;
  background: radial-gradient(620px 320px at 50% -60px, rgba(16, 185, 129, 0.08), transparent 70%);
  pointer-events: none;
}
/* 向下渐隐细点阵 */
.login-page::after {
  content: '';
  position: fixed;
  inset: 0;
  background-image: radial-gradient(rgba(28, 25, 23, 0.055) 1px, transparent 1px);
  background-size: 22px 22px;
  -webkit-mask-image: linear-gradient(to bottom, #000 0%, transparent 62%);
  mask-image: linear-gradient(to bottom, #000 0%, transparent 62%);
  pointer-events: none;
}

.stage {
  position: relative;
  z-index: 1;
  width: 100%;
  max-width: 396px;
  display: flex;
  flex-direction: column;
  align-items: center;
}

/* ============ 顶部标识 ============ */
.mark-row { display: flex; flex-direction: column; align-items: center; gap: 12px; margin-bottom: 24px; }
.mark {
  width: 42px; height: 42px; border-radius: 10px;
  background: var(--brand); color: #fff;
  display: grid; place-items: center;
  font-weight: 700; font-size: 19px;
  box-shadow: 0 6px 18px -6px rgba(16, 185, 129, 0.5);
}
.mark-word { font-size: 15px; font-weight: 650; letter-spacing: 4px; color: #1c1917; display: flex; align-items: baseline; gap: 8px; }
.mark-tag { font-family: var(--mono); font-size: 10px; font-weight: 500; letter-spacing: 2.5px; color: #a8a29e; }

/* ============ 卡片 ============ */
.card {
  width: 100%;
  border: 1px solid #e7e5e4;
  border-radius: 14px;
  background: #fff;
  box-shadow: 0 16px 40px -16px rgba(28, 25, 23, 0.12), 0 1px 2px rgba(28, 25, 23, 0.05);
  padding: 26px 28px 24px;
}

/* 登录/注册分段切换 */
.seg {
  display: grid; grid-template-columns: 1fr 1fr;
  background: #f5f5f4; border: 1px solid rgba(28, 25, 23, 0.04);
  border-radius: 8px; padding: 4px; margin-bottom: 22px;
}
.seg button {
  height: 32px; border: 0; border-radius: 7px;
  background: transparent; color: #78716c; font-size: 13.5px; font-weight: 500;
  cursor: pointer; transition: all var(--dur) var(--ease);
}
.seg button.on {
  background: #fff; color: #1c1917; font-weight: 600;
  box-shadow: 0 1px 2px rgba(28, 25, 23, 0.08), 0 0 0 1px rgba(28, 25, 23, 0.04);
}

.auth-title { font-size: 19px; font-weight: 650; color: #1c1917; letter-spacing: 0.2px; margin: 0 0 6px; }
.auth-desc { color: #78716c; font-size: 13px; margin: 0 0 20px; }

/* Element Plus 输入框贴合卡片风格：暖边框 + 翡翠聚焦圈 */
.auth-form :deep(.el-form-item) { margin-bottom: 14px; }
.auth-form :deep(.el-input__wrapper) {
  min-height: 42px;
  border-radius: 10px;
  background: #fff;
  box-shadow: 0 0 0 1px #e7e5e4 inset;
  transition: box-shadow var(--dur) var(--ease);
}
.auth-form :deep(.el-input__wrapper:hover) { box-shadow: 0 0 0 1px #d6d3d1 inset; }
.auth-form :deep(.el-input__wrapper.is-focus) {
  box-shadow: 0 0 0 1px var(--brand) inset, 0 0 0 3px rgba(16, 185, 129, 0.14);
}
.auth-form :deep(.el-input__inner) { font-size: 13.5px; color: #1c1917; }
.auth-form :deep(.el-input__inner::placeholder) { color: #a8a29e; }

.helper-row { display: flex; justify-content: space-between; align-items: center; margin: 0 0 18px; }
.helper-row :deep(.el-checkbox__label) { font-size: 12.5px; color: #78716c; }
.helper-row :deep(.el-checkbox__input.is-checked .el-checkbox__inner) { background-color: var(--brand); border-color: var(--brand); }
.helper-link { font-size: 12.5px; color: #047857; text-decoration: none; transition: color var(--dur) var(--ease); }
.helper-link:hover { color: #065f46; text-decoration: underline; }

/* 深林绿主按钮：稳重不刺眼 */
.auth-submit {
  width: 100%; height: 42px; font-size: 14px; font-weight: 600; letter-spacing: 3px;
  --el-button-bg-color: #047857;
  --el-button-border-color: #047857;
  --el-button-hover-bg-color: #065f46;
  --el-button-hover-border-color: #065f46;
  --el-button-active-bg-color: #064e3b;
  --el-button-active-border-color: #064e3b;
  box-shadow: 0 1px 2px rgba(6, 78, 59, 0.25), inset 0 1px 0 rgba(255, 255, 255, 0.08);
}
.auth-submit:hover { transform: translateY(-1px); box-shadow: 0 6px 16px -6px rgba(6, 78, 59, 0.4); }
.auth-submit:active { transform: translateY(0); }

/* 注册密码强度 */
.strength { display: flex; align-items: center; gap: 10px; margin: -6px 0 12px; }
.strength .bars { display: flex; gap: 4px; flex: 1; }
.strength .bars i { height: 4px; flex: 1; border-radius: 2px; background: #f5f5f4; transition: background var(--dur) var(--ease); }
/* 按当前档位统一配色：弱=红 / 中=橙 / 强=全绿，避免红橙绿并排的“红绿灯”感 */
.strength .bars.s1 i.on { background: #dc2626; }
.strength .bars.s2 i.on { background: #d97706; }
.strength .bars.s3 i.on { background: #059669; }
.strength span { font-size: 12px; color: #78716c; flex-shrink: 0; }

/* 第三方登录 */
.auth-divider { display: flex; align-items: center; gap: 12px; margin: 20px 0 16px; color: #a8a29e; font-size: 11.5px; }
.auth-divider::before, .auth-divider::after { content: ''; flex: 1; height: 1px; background: #e7e5e4; }
.oauth-row { display: flex; justify-content: center; gap: 12px; }
.oauth-row button {
  width: 38px; height: 38px; border-radius: 10px;
  border: 1px solid #e7e5e4; background: #fff; color: #78716c;
  display: grid; place-items: center; cursor: pointer;
  transition: all var(--dur) var(--ease);
}
.oauth-row button:hover { border-color: #a8a29e; color: #57534e; box-shadow: 0 1px 2px rgba(28, 25, 23, 0.05); }
.oauth-row svg { width: 18px; height: 18px; }

/* 卡片外脚注 / 版权 */
.stack-line { margin: 22px 0 0; font-family: var(--mono); font-size: 10.5px; letter-spacing: 1px; color: #a8a29e; }
.page-copy {
  position: fixed; left: 0; right: 0; bottom: 18px; z-index: 1;
  margin: 0; text-align: center; font-size: 11.5px; color: #a8a29e;
}

/* 焦点可达性 */
.seg button:focus-visible, .oauth-row button:focus-visible, .helper-link:focus-visible {
  outline: 2px solid var(--brand);
  outline-offset: 2px;
}

/* ============ 响应式 ============ */
@media (max-width: 480px) {
  .login-page { padding: 40px 16px 64px; }
  .card { padding: 22px 18px 20px; }
}
</style>
