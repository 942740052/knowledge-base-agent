<template>
  <!-- 登录 v1.6：与设计稿 page-login 同源——左品牌叙事+轮播（深底渐变），右登录/注册表单（暖白） -->
  <div class="lg-root">
    <!-- ============ 左：品牌叙事 + 轮播 ============ -->
    <section class="lg-brand" aria-hidden="true">
      <div class="lgb-top">
        <span class="lgb-logo"><AppIcon name="library" :size="16" /></span>
        <span class="lgb-name">知库</span>
        <span class="lgb-tag">ZHIKU · AGENT</span>
      </div>

      <div class="lgb-hero">
        <h1 class="lgb-title">让企业知识<br>触手可及</h1>
        <p class="lgb-sub">基于知识库的智能问答 · 回答附 [n] 引用 · 全程可溯源</p>
        <div class="lgb-pills">
          <span class="lgb-pill"><AppIcon name="search" :size="11" />混合检索</span>
          <span class="lgb-pill"><AppIcon name="quote" :size="11" />引用溯源</span>
          <span class="lgb-pill"><AppIcon name="wrench" :size="11" />MCP 工具</span>
          <span class="lgb-pill"><AppIcon name="shield-check" :size="11" />权限管控</span>
        </div>
      </div>

      <!-- 轮播：4 张模拟界面卡，纯 CSS 自动轮播（16s 一轮） -->
      <div class="lgb-carousel">
        <div class="lgbc-track">
          <div class="lgbc-card">
            <div class="lgbc-head"><span class="lgbc-dot"></span>知识库 · 全景</div>
            <div class="lgbc-row"><span class="lgbc-bar" style="width: 56%"></span><span class="lgbc-num">128</span></div>
            <div class="lgbc-row"><span class="lgbc-bar" style="width: 42%"></span><span class="lgbc-num">36</span></div>
            <div class="lgbc-row"><span class="lgbc-bar" style="width: 68%"></span><span class="lgbc-num">5</span></div>
          </div>
          <div class="lgbc-card">
            <div class="lgbc-head"><span class="lgbc-dot"></span>智能问答 · 引用</div>
            <div class="lgbc-line" style="width: 88%"></div>
            <div class="lgbc-line" style="width: 72%"></div>
            <div class="lgbc-cites"><span>[1]</span><span>[2]</span><span>[3]</span></div>
          </div>
          <div class="lgbc-card">
            <div class="lgbc-head"><span class="lgbc-dot"></span>智能体 · 预设</div>
            <div class="lgbc-ag"><span class="lgbc-ag-ic"></span><span class="lgbc-line" style="width: 46%"></span></div>
            <div class="lgbc-ag"><span class="lgbc-ag-ic"></span><span class="lgbc-line" style="width: 60%"></span></div>
            <div class="lgbc-ag"><span class="lgbc-ag-ic"></span><span class="lgbc-line" style="width: 38%"></span></div>
          </div>
          <div class="lgbc-card">
            <div class="lgbc-head"><span class="lgbc-dot"></span>工具箱 · MCP</div>
            <div class="lgbc-tg"><span class="lgbc-chip"></span><span class="lgbc-chip"></span><span class="lgbc-chip"></span></div>
            <div class="lgbc-line" style="width: 70%"></div>
            <div class="lgbc-line" style="width: 52%"></div>
          </div>
        </div>
        <div class="lgbc-dots">
          <span class="lgbc-dot-i" style="animation-delay: 0s"></span>
          <span class="lgbc-dot-i" style="animation-delay: 4s"></span>
          <span class="lgbc-dot-i" style="animation-delay: 8s"></span>
          <span class="lgbc-dot-i" style="animation-delay: 12s"></span>
        </div>
      </div>
    </section>

    <!-- ============ 右：登录 / 注册表单 ============ -->
    <section class="lg-form">
      <div class="lgf-block">
        <h2 class="lgf-welcome">欢迎回来</h2>
        <p class="lgf-sub">登录以继续使用知识库问答</p>

        <!-- 登录 / 注册 切换 -->
        <div class="lgf-seg" role="tablist">
          <button type="button" class="lgf-seg-btn" :class="{ 'is-on': mode === 'login' }" @click="mode = 'login'">登录</button>
          <button type="button" class="lgf-seg-btn" :class="{ 'is-on': mode === 'register' }" @click="mode = 'register'">注册</button>
        </div>

        <!-- 登录表单 -->
        <form v-if="mode === 'login'" class="lgf-form" @submit.prevent="doLogin">
          <label class="lgf-label" for="login-username">用户名</label>
          <div class="lgf-field">
            <AppIcon name="user-round" :size="14" class="lgf-field-ic" />
            <input id="login-username" v-model.trim="loginForm.username" type="text" autocomplete="username" placeholder="请输入用户名">
          </div>
          <label class="lgf-label" for="login-password">密码</label>
          <div class="lgf-field">
            <AppIcon name="lock" :size="14" class="lgf-field-ic" />
            <input id="login-password" v-model="loginForm.password" type="password" autocomplete="current-password" placeholder="请输入密码">
          </div>
          <div class="lgf-row">
            <label class="lgf-check">
              <input v-model="remember" type="checkbox">
              <span>记住用户名</span>
            </label>
            <button type="button" class="lgf-link" @click="onForgot">忘记密码？</button>
          </div>
          <button type="submit" class="lgf-submit" :disabled="loading || !loginForm.username || !loginForm.password">
            {{ loading ? '登录中…' : '登 录' }}
          </button>
        </form>

        <!-- 注册表单 -->
        <form v-else class="lgf-form" @submit.prevent="doRegister">
          <label class="lgf-label" for="reg-username">用户名</label>
          <div class="lgf-field">
            <AppIcon name="user-round" :size="14" class="lgf-field-ic" />
            <input id="reg-username" v-model.trim="regForm.username" type="text" autocomplete="username" placeholder="2–20 个字符">
          </div>
          <label class="lgf-label" for="reg-password">密码</label>
          <div class="lgf-field">
            <AppIcon name="lock" :size="14" class="lgf-field-ic" />
            <input id="reg-password" v-model="regForm.password" type="password" autocomplete="new-password" placeholder="至少 6 位，需同时包含字母和数字">
          </div>
          <div v-if="regForm.password" class="lgf-strength">
            <span class="lgf-st-bar" :class="`lv${strength}`"></span>
            <span class="lgf-st-bar" :class="`lv${strength >= 2 ? strength : 0}`"></span>
            <span class="lgf-st-bar" :class="`lv${strength >= 3 ? strength : 0}`"></span>
            <span class="lgf-st-text">{{ strengthLabel }}</span>
          </div>
          <label class="lgf-label" for="reg-password2">确认密码</label>
          <div class="lgf-field">
            <AppIcon name="lock" :size="14" class="lgf-field-ic" />
            <input id="reg-password2" v-model="regForm.password2" type="password" autocomplete="new-password" placeholder="再次输入密码">
          </div>
          <button type="submit" class="lgf-submit" :disabled="loading || !regForm.username || !regForm.password || !regForm.password2">
            {{ loading ? '注册中…' : '注册并登录' }}
          </button>
        </form>

        <!-- 信任行 -->
        <div class="lgf-trust">
          <span><AppIcon name="check" :size="12" />企业级检索</span>
          <span><AppIcon name="check" :size="12" />引用溯源</span>
          <span><AppIcon name="check" :size="12" />权限管控</span>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import api from '../api/client'
import AppIcon from '../components/AppIcon.vue'
import { useAuthStore } from '../stores/auth'

const REMEMBER_KEY = 'zhiku_remember_username'
const router = useRouter()
const auth = useAuthStore()

const mode = ref<'login' | 'register'>('login')
const loading = ref(false)
const remember = ref(false)
const loginForm = reactive({ username: '', password: '' })
const regForm = reactive({ username: '', password: '', password2: '' })

/* 密码强度：混合（字母+数字）为硬门槛，按字符数排级
   不混合或 <6 位 → 弱；混合 6–9 位 → 中；混合 ≥10 位 → 强（与后端注册校验口径一致） */
const strength = computed(() => {
  const p = regForm.password
  if (!p) return 0
  const mixed = /[a-zA-Z]/.test(p) && /\d/.test(p)
  if (!mixed || p.length < 6) return 1
  if (p.length < 10) return 2
  return 3
})
const strengthLabel = computed(() => ['', '弱', '中', '强'][strength.value])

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

function validateLogin(): string | null {
  if (!loginForm.username) return '请输入用户名'
  if (!loginForm.password) return '请输入密码'
  return null
}

function validateRegister(): string | null {
  if (!regForm.username) return '请输入用户名'
  if (regForm.username.length < 2 || regForm.username.length > 20) return '用户名长度为 2–20 个字符'
  if (!regForm.password) return '请输入密码'
  if (regForm.password.length < 6) return '密码至少 6 位'
  if (!(/[a-zA-Z]/.test(regForm.password) && /\d/.test(regForm.password))) return '密码需同时包含字母和数字'
  if (regForm.password2 !== regForm.password) return '两次输入的密码不一致'
  return null
}

async function doLogin() {
  const invalid = validateLogin()
  if (invalid) {
    ElMessage.warning(invalid)
    return
  }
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
  const invalid = validateRegister()
  if (invalid) {
    ElMessage.warning(invalid)
    return
  }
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
</script>

<style scoped>
.lg-root {
  display: grid;
  grid-template-columns: minmax(420px, 5fr) 6fr;
  height: 100vh;
  height: 100dvh;
  overflow: hidden;
  background: var(--zhiku-background);
}

/* ============ 左：品牌叙事 ============ */
.lg-brand {
  background: linear-gradient(160deg, var(--zhiku-brand-panel) 0%, var(--zhiku-brand-panel-2) 100%);
  color: #E7F6F1;
  display: flex;
  flex-direction: column;
  padding: 28px 36px 32px;
  overflow: hidden;
}
.lgb-top { display: flex; align-items: center; gap: 9px; }
.lgb-logo {
  width: 28px; height: 28px;
  border-radius: var(--zhiku-radius-md);
  background: var(--zhiku-primary);
  color: #fff;
  display: inline-flex; align-items: center; justify-content: center;
}
.lgb-name { font-size: 15px; font-weight: 600; color: #fff; }
.lgb-tag {
  font-family: var(--zhiku-font-mono);
  font-size: 9.5px; letter-spacing: 1.5px;
  color: #8BD9C2;
  border: 1px solid rgba(139, 217, 194, .35);
  border-radius: 999px;
  padding: 1.5px 8px;
}
.lgb-hero { margin-top: clamp(24px, 6vh, 64px); }
.lgb-title {
  margin: 0 0 10px;
  font-size: clamp(28px, 2.6vw, 34px);
  line-height: 1.22; font-weight: 600; letter-spacing: -.015em;
  color: #fff;
}
.lgb-sub { margin: 0 0 16px; font-size: 13.5px; color: rgba(231, 246, 241, .72); }
.lgb-pills { display: flex; flex-wrap: wrap; gap: 8px; }
.lgb-pill {
  display: inline-flex; align-items: center; gap: 5px;
  font-size: 11.5px; color: rgba(231, 246, 241, .85);
  background: rgba(255, 255, 255, .06);
  border: 1px solid rgba(255, 255, 255, .10);
  border-radius: 999px;
  padding: 4px 11px;
}

/* 轮播卡（纯 CSS 4 帧，16s 一轮） */
.lgb-carousel { margin-top: auto; display: flex; flex-direction: column; gap: 14px; }
.lgbc-track { position: relative; height: 158px; }
.lgbc-card {
  position: absolute; inset: 0;
  background: rgba(255, 255, 255, .05);
  border: 1px solid rgba(255, 255, 255, .10);
  border-radius: var(--zhiku-radius-lg);
  padding: 16px 18px;
  display: flex; flex-direction: column; gap: 11px;
  opacity: 0;
  animation: lgbcycle 16s infinite;
}
.lgbc-card:nth-child(2) { animation-delay: 4s; }
.lgbc-card:nth-child(3) { animation-delay: 8s; }
.lgbc-card:nth-child(4) { animation-delay: 12s; }
@keyframes lgbcycle {
  0%, 22% { opacity: 1; transform: translateY(0); }
  26%, 100% { opacity: 0; transform: translateY(6px); }
}
.lgbc-head {
  display: flex; align-items: center; gap: 7px;
  font-family: var(--zhiku-font-mono);
  font-size: 10.5px; letter-spacing: .08em;
  color: #8BD9C2;
}
.lgbc-dot { width: 6px; height: 6px; border-radius: 999px; background: var(--zhiku-primary); }
.lgbc-row { display: flex; align-items: center; gap: 10px; }
.lgbc-bar { height: 9px; border-radius: 999px; background: rgba(255, 255, 255, .14); }
.lgbc-num { font-family: var(--zhiku-font-mono); font-size: 11px; color: rgba(231, 246, 241, .8); }
.lgbc-line { height: 8px; border-radius: 999px; background: rgba(255, 255, 255, .12); }
.lgbc-cites { display: flex; gap: 6px; }
.lgbc-cites span {
  font-family: var(--zhiku-font-mono); font-size: 10px;
  color: #8BD9C2; background: rgba(16, 185, 129, .16);
  border-radius: 999px; padding: 1.5px 8px;
}
.lgbc-ag { display: flex; align-items: center; gap: 9px; }
.lgbc-ag-ic { width: 18px; height: 18px; border-radius: 6px; background: rgba(16, 185, 129, .28); flex-shrink: 0; }
.lgbc-tg { display: flex; gap: 7px; }
.lgbc-chip { width: 54px; height: 16px; border-radius: 999px; background: rgba(255, 255, 255, .12); }
.lgbc-dots { display: flex; gap: 6px; }
.lgbc-dot-i { width: 6px; height: 6px; border-radius: 999px; background: rgba(255, 255, 255, .22); position: relative; overflow: hidden; }
.lgbc-dot-i::after {
  content: '';
  position: absolute; inset: 0;
  background: var(--zhiku-primary);
  border-radius: inherit;
  opacity: 0;
  animation: lgbdot 16s infinite;
}
@keyframes lgbdot {
  0%, 24.9% { opacity: 1; }
  25%, 100% { opacity: 0; }
}

/* ============ 右：表单 ============ */
.lg-form { display: flex; align-items: center; justify-content: center; padding: 32px 24px; overflow-y: auto; }
.lgf-block { width: 380px; max-width: 100%; }
.lgf-welcome { margin: 0 0 6px; font-size: 24px; font-weight: 600; letter-spacing: -.01em; }
.lgf-sub { margin: 0 0 22px; font-size: 13.5px; color: var(--zhiku-muted-foreground); }

.lgf-seg {
  display: flex;
  background: var(--zhiku-muted);
  border-radius: var(--zhiku-radius-md);
  padding: 3px;
  margin-bottom: 20px;
}
.lgf-seg-btn {
  flex: 1;
  border: none; background: transparent;
  border-radius: 6px;
  font-family: inherit; font-size: 13px; font-weight: 500;
  color: var(--zhiku-ink-2);
  padding: 7px 0;
  cursor: pointer;
  transition: background-color .15s ease, color .15s ease;
}
.lgf-seg-btn.is-on {
  background: var(--zhiku-card);
  color: var(--zhiku-ink);
  box-shadow: var(--zhiku-shadow-1);
}

.lgf-form { display: flex; flex-direction: column; }
.lgf-label { font-size: 12.5px; font-weight: 500; color: var(--zhiku-ink-2); margin-bottom: 6px; }
.lgf-field {
  display: flex; align-items: center; gap: 8px;
  border: 1px solid var(--zhiku-input);
  border-radius: var(--zhiku-radius-md);
  background: var(--zhiku-card);
  padding: 0 12px;
  margin-bottom: 14px;
  transition: border-color .15s ease, box-shadow .15s ease;
}
.lgf-field:focus-within { border-color: var(--zhiku-ring); box-shadow: 0 0 0 3px var(--zhiku-brand-wash); }
.lgf-field-ic { color: var(--zhiku-ink-3); }
.lgf-field input {
  flex: 1; min-width: 0;
  border: none; outline: none; background: transparent;
  font-family: inherit; font-size: 14px;
  color: var(--zhiku-ink);
  padding: 10px 0;
}
.lgf-field input::placeholder { color: var(--zhiku-ink-3); }

.lgf-row { display: flex; align-items: center; justify-content: space-between; margin: -2px 0 16px; }
.lgf-check {
  display: inline-flex; align-items: center; gap: 6px;
  font-size: 12.5px; color: var(--zhiku-ink-2); cursor: pointer;
}
.lgf-check input { accent-color: var(--zhiku-primary); }
.lgf-link {
  border: none; background: transparent;
  font-family: inherit; font-size: 12.5px;
  color: var(--zhiku-brand-mid); cursor: pointer; padding: 0;
}
.lgf-link:hover { text-decoration: underline; }

/* 密码强度条：按当前档位统一颜色（弱=红 / 中=橙 / 强=绿） */
.lgf-strength { display: flex; align-items: center; gap: 5px; margin: -8px 0 12px; }
.lgf-st-bar { height: 4px; flex: 1; border-radius: 999px; background: var(--zhiku-border); transition: background-color .2s ease; }
.lgf-st-bar.lv1 { background: var(--zhiku-state-error); }
.lgf-st-bar.lv2 { background: var(--zhiku-state-warning); }
.lgf-st-bar.lv3 { background: var(--zhiku-state-success); }
.lgf-st-text { font-size: 11px; color: var(--zhiku-ink-3); min-width: 2em; text-align: right; }

.lgf-submit {
  border: none; border-radius: var(--zhiku-radius-md);
  background: var(--zhiku-primary); color: var(--zhiku-primary-foreground);
  font-family: inherit; font-size: 14px; font-weight: 600;
  padding: 11px 0;
  cursor: pointer;
  transition: opacity .15s ease, transform .1s ease;
}
.lgf-submit:hover:not(:disabled) { opacity: .92; }
.lgf-submit:active:not(:disabled) { transform: translateY(1px); }
.lgf-submit:disabled { opacity: .5; cursor: not-allowed; }

.lgf-trust {
  display: flex; justify-content: center; gap: 18px;
  margin-top: 26px; padding-top: 18px;
  border-top: 1px solid var(--zhiku-border);
}
.lgf-trust span { display: inline-flex; align-items: center; gap: 5px; font-size: 11.5px; color: var(--zhiku-ink-3); }
.lgf-trust span :deep(svg) { color: var(--zhiku-brand-mid); }

/* 窄视口：<1024px 单栏（隐藏品牌叙事），<640px 去留白 */
@media (max-width: 1023.98px) {
  .lg-root { grid-template-columns: 1fr; }
  .lg-brand { display: none; }
}
@media (max-width: 639.98px) {
  .lg-form { padding: 16px; }
  .lgf-block { width: 100%; }
}
@media (prefers-reduced-motion: reduce) {
  .lgbc-card, .lgbc-dot-i::after { animation: none; }
  .lgbc-card:first-child { opacity: 1; }
}
</style>
