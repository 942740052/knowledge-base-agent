<template>
  <div class="login-page">
    <!-- 左侧品牌区：深色渐变 + 知识图谱插画 + 核心能力 -->
    <aside class="brand-pane">
      <div class="bp-logo">
        <span class="bp-mark">知</span>
        <span class="bp-word">知库</span>
      </div>

      <svg class="bp-art" viewBox="0 0 360 240" fill="none" aria-hidden="true">
        <circle cx="150" cy="120" r="72" stroke="rgba(255,255,255,.08)" stroke-dasharray="4 6" />
        <g stroke="rgba(255,255,255,.22)" stroke-width="1.2">
          <line x1="150" y1="120" x2="60" y2="170" />
          <line x1="150" y1="120" x2="210" y2="50" />
          <line x1="150" y1="120" x2="250" y2="150" />
          <line x1="210" y1="50" x2="320" y2="90" />
          <line x1="250" y1="150" x2="320" y2="90" />
          <line x1="250" y1="150" x2="300" y2="200" />
          <line x1="60" y1="170" x2="120" y2="220" />
        </g>
        <circle cx="150" cy="120" r="18" stroke="rgba(16,185,129,.35)" stroke-width="1.5" />
        <circle cx="150" cy="120" r="9" fill="#10b981" />
        <circle cx="60" cy="170" r="6" fill="rgba(255,255,255,.25)" stroke="#34d399" stroke-width="1.2" />
        <circle cx="210" cy="50" r="7" fill="#34d399" />
        <circle cx="250" cy="150" r="8" fill="rgba(255,255,255,.14)" stroke="rgba(255,255,255,.7)" stroke-width="1.2" />
        <circle cx="320" cy="90" r="5" fill="#6ee7b7" />
        <circle cx="300" cy="200" r="6" fill="rgba(255,255,255,.25)" stroke="#34d399" stroke-width="1.2" />
        <circle cx="120" cy="220" r="5" fill="rgba(255,255,255,.35)" />
      </svg>

      <div class="bp-main">
        <h1>企业知识智能问答系统</h1>
        <p class="bp-sub">让每一次提问都有出处，让每一条知识都可达</p>
        <ul class="bp-feats">
          <li><span class="dot" /><b>混合检索</b>BM25 + 向量双通道，Cross-Encoder 重排</li>
          <li><span class="dot" /><b>引用溯源</b>回答附带来源引用，一键定位原文</li>
          <li><span class="dot" /><b>Agent 编排</b>工具调用与 MCP 集成，拒答兜底</li>
        </ul>
      </div>

      <p class="bp-foot">LLM · RAG · LangGraph · Vue 3 + FastAPI</p>
    </aside>

    <!-- 右侧表单区：视口锁定居中，内容超高时才内部滚动 -->
    <main class="form-pane">
      <div class="fp-inner">
        <header class="fp-head">
          <h2>{{ mode === 'login' ? '欢迎回来' : '创建账号' }}</h2>
          <p>{{ mode === 'login' ? '登录以继续使用企业知识智能问答' : '注册后默认为员工角色，权限由管理员分配' }}</p>
        </header>

        <div class="seg" role="tablist" aria-label="登录 / 注册切换">
          <button type="button" role="tab" :aria-selected="mode === 'login'" :class="{ on: mode === 'login' }" @click="mode = 'login'">登 录</button>
          <button type="button" role="tab" :aria-selected="mode === 'register'" :class="{ on: mode === 'register' }" @click="mode = 'register'">注 册</button>
        </div>

        <!-- 登录 -->
        <el-form v-show="mode === 'login'" ref="loginRef" :model="loginForm" :rules="loginRules" class="fp-form" @submit.prevent>
          <el-form-item prop="username">
            <el-input v-model="loginForm.username" size="large" placeholder="用户名" :prefix-icon="User" autocomplete="username" />
          </el-form-item>
          <el-form-item prop="password">
            <el-input
              v-model="loginForm.password" size="large" type="password" show-password
              placeholder="密码" :prefix-icon="Lock" autocomplete="current-password" @keyup.enter="doLogin"
            />
          </el-form-item>
          <div class="fp-row">
            <el-checkbox v-model="remember">记住用户名</el-checkbox>
            <a class="fp-link" href="javascript:void 0" @click="onForgot">忘记密码？</a>
          </div>
          <el-button class="fp-submit" type="primary" size="large" native-type="submit" :loading="loading" @click="doLogin">登 录</el-button>
        </el-form>

        <!-- 注册 -->
        <el-form v-show="mode === 'register'" ref="regRef" :model="regForm" :rules="regRules" class="fp-form" @submit.prevent>
          <el-form-item prop="username">
            <el-input v-model="regForm.username" size="large" placeholder="用户名（2–20 个字符）" :prefix-icon="User" autocomplete="username" />
          </el-form-item>
          <el-form-item prop="password">
            <el-input v-model="regForm.password" size="large" type="password" show-password placeholder="密码（至少 6 位）" :prefix-icon="Lock" autocomplete="new-password" />
          </el-form-item>
          <div v-if="regForm.password" class="strength">
            <div class="bars"><i :class="strength >= 1 ? 'f1' : ''" /><i :class="strength >= 2 ? 'f2' : ''" /><i :class="strength >= 3 ? 'f3' : ''" /></div>
            <span>密码强度：{{ ['弱', '中', '强'][strength - 1] }}</span>
          </div>
          <el-form-item prop="password2">
            <el-input v-model="regForm.password2" size="large" type="password" show-password placeholder="确认密码" :prefix-icon="Lock" autocomplete="new-password" @keyup.enter="doRegister" />
          </el-form-item>
          <el-button class="fp-submit" type="primary" size="large" native-type="submit" :loading="loading" @click="doRegister">注 册</el-button>
        </el-form>

        <!-- 第三方登录（占位，待后端接入 OAuth） -->
        <div class="fp-divider"><span>其他登录方式</span></div>
        <div class="fp-oauth">
          <button type="button" title="企业微信" aria-label="企业微信登录" @click="onOAuth('企业微信')">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round">
              <path d="M4 5h16a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1h-9l-4 4v-4H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1z" />
              <circle cx="8.5" cy="10.5" r="1" fill="currentColor" stroke="none" />
              <circle cx="12" cy="10.5" r="1" fill="currentColor" stroke="none" />
              <circle cx="15.5" cy="10.5" r="1" fill="currentColor" stroke="none" />
            </svg>
          </button>
          <button type="button" title="钉钉" aria-label="钉钉登录" @click="onOAuth('钉钉')">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round">
              <path d="M22 2 11 13" /><path d="M22 2 15 22l-4-9-9-4 20-7z" />
            </svg>
          </button>
          <button type="button" title="GitHub" aria-label="GitHub 登录" @click="onOAuth('GitHub')">
            <svg viewBox="0 0 24 24" fill="currentColor">
              <path d="M12 0C5.37 0 0 5.37 0 12c0 5.31 3.435 9.795 8.205 11.385.6.105.825-.255.825-.57 0-.285-.015-1.23-.015-2.235-3.015.555-3.795-.735-4.035-1.41-.135-.345-.72-1.41-1.23-1.695-.42-.225-1.02-.78-.015-.795.945-.015 1.62.87 1.845 1.23 1.08 1.815 2.805 1.305 3.495.99.105-.78.42-1.305.765-1.605-2.67-.3-5.46-1.335-5.46-5.925 0-1.305.465-2.385 1.23-3.225-.12-.3-.54-1.53.12-3.18 0 0 1.005-.315 3.3 1.23.96-.27 1.98-.405 3-.405s2.04.135 3 .405c2.295-1.56 3.3-1.23 3.3-1.23.66 1.65.24 2.88.12 3.18.765.84 1.23 1.905 1.23 3.225 0 4.605-2.805 5.625-5.475 5.925.435.375.81 1.095.81 2.22 0 1.605-.015 2.895-.015 3.3 0 .315.225.69.825.57A12.02 12.02 0 0 0 24 12c0-6.63-5.37-12-12-12z" />
            </svg>
          </button>
        </div>

        <p class="fp-copy">© 2026 知库 · 企业知识库智能问答系统</p>
      </div>
    </main>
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

/* 注册密码强度：长度达标 / 字母数字混合 / 更长或含特殊字符 → 0~3 档 */
const strength = computed(() => {
  const p = regForm.password
  if (!p) return 0
  let s = 0
  if (p.length >= 6) s++
  if (/[a-zA-Z]/.test(p) && /\d/.test(p)) s++
  if (p.length >= 10 || /[^a-zA-Z0-9]/.test(p)) s++
  return s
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
/* ============ 整体：视口锁定，整页不滚动 ============ */
.login-page {
  height: 100dvh;
  display: flex;
  overflow: hidden;
  background: var(--bg);
}

/* ============ 左侧品牌区 ============ */
.brand-pane {
  flex: 0 0 44%;
  max-width: 560px;
  display: flex;
  flex-direction: column;
  padding: 40px 48px;
  color: #fff;
  background:
    radial-gradient(640px 420px at 85% 12%, rgba(16, 185, 129, 0.28), transparent 62%),
    linear-gradient(160deg, #0f172a 0%, #134e4a 68%, #065f46 100%);
}
.bp-logo { display: flex; align-items: center; gap: 10px; }
.bp-mark {
  width: 34px; height: 34px; border-radius: var(--radius-card);
  background: var(--brand); display: grid; place-items: center;
  font-weight: 700; font-size: 17px;
}
.bp-word { font-size: 18px; font-weight: 600; letter-spacing: 2px; }
.bp-art { width: 78%; max-width: 380px; margin: 24px auto 0; }
.bp-main { margin-top: auto; }
.bp-main h1 { font-size: 26px; font-weight: 600; margin: 0 0 10px; letter-spacing: 1px; }
.bp-sub { color: rgba(255, 255, 255, 0.66); font-size: 14px; margin: 0 0 26px; }
.bp-feats { list-style: none; margin: 0; padding: 0; display: grid; gap: 14px; }
.bp-feats li { display: flex; align-items: baseline; gap: 10px; font-size: 13px; color: rgba(255, 255, 255, 0.78); }
.bp-feats b { color: #fff; font-weight: 600; flex-shrink: 0; }
.bp-feats .dot { width: 6px; height: 6px; border-radius: 50%; background: var(--brand); align-self: center; flex-shrink: 0; }
.bp-foot { margin-top: 32px; font-size: 12px; color: rgba(255, 255, 255, 0.4); font-family: var(--mono); letter-spacing: 0.5px; }

/* ============ 右侧表单区：margin:auto 居中，超高才内部滚动 ============ */
.form-pane { flex: 1; display: flex; overflow-y: auto; }
.fp-inner {
  margin: auto;
  width: 100%;
  max-width: 360px;
  padding: 48px 24px;
  display: flex;
  flex-direction: column;
}
.fp-head h2 { font-size: 22px; font-weight: 600; margin: 0 0 6px; }
.fp-head p { color: var(--text2); font-size: 13px; margin: 0 0 20px; }

/* 登录/注册分段切换 */
.seg {
  display: grid; grid-template-columns: 1fr 1fr;
  background: var(--panel2); border-radius: var(--radius-comp);
  padding: 3px; margin-bottom: 22px;
}
.seg button {
  height: 34px; border: 0; border-radius: var(--radius-tag);
  background: transparent; color: var(--text2); font-size: 14px;
  cursor: pointer; transition: all var(--dur) var(--ease);
}
.seg button.on { background: var(--panel); color: var(--text); font-weight: 600; box-shadow: var(--shadow-1); }

.fp-form :deep(.el-form-item) { margin-bottom: 18px; }

.fp-row { display: flex; justify-content: space-between; align-items: center; margin: -4px 0 16px; }
.fp-link { font-size: 13px; color: var(--text2); text-decoration: none; transition: color var(--dur) var(--ease); }
.fp-link:hover { color: var(--brand); }

.fp-submit { width: 100%; height: 42px; font-size: 15px; }

/* 注册密码强度 */
.strength { display: flex; align-items: center; gap: 10px; margin: -8px 0 14px; }
.strength .bars { display: flex; gap: 4px; flex: 1; }
.strength .bars i { height: 4px; flex: 1; border-radius: 2px; background: var(--panel2); transition: background var(--dur) var(--ease); }
.strength .bars i.f1 { background: var(--err); }
.strength .bars i.f2 { background: var(--warn); }
.strength .bars i.f3 { background: var(--brand); }
.strength span { font-size: 12px; color: var(--text2); flex-shrink: 0; }

/* 第三方登录 */
.fp-divider { display: flex; align-items: center; gap: 12px; margin: 26px 0 16px; color: var(--text3); font-size: 12px; }
.fp-divider::before, .fp-divider::after { content: ''; flex: 1; height: 1px; background: var(--border); }
.fp-oauth { display: flex; justify-content: center; gap: 16px; }
.fp-oauth button {
  width: 42px; height: 42px; border-radius: 50%;
  border: 1px solid var(--border); background: var(--panel); color: var(--text2);
  display: grid; place-items: center; cursor: pointer;
  transition: all var(--dur) var(--ease);
}
.fp-oauth button:hover { border-color: var(--brand); color: var(--brand); box-shadow: var(--shadow-1); transform: translateY(-1px); }
.fp-oauth svg { width: 18px; height: 18px; }

.fp-copy { margin: 30px 0 0; text-align: center; font-size: 12px; color: var(--text3); }

/* 焦点可达性 */
.seg button:focus-visible, .fp-oauth button:focus-visible, .fp-link:focus-visible {
  outline: 2px solid var(--brand);
  outline-offset: 2px;
}

/* ============ 响应式 ============ */
@media (max-width: 880px) {
  .brand-pane { display: none; }
  .fp-inner { max-width: 400px; }
}
</style>
