<template>
  <!-- 登录 v1.14：WeKnora UI 复刻——全屏绿色渐变 + 左品牌叙事（白字/特性徽章/白色轮播卡）+ 右白色圆角卡（登录/注册） -->
  <div class="lg-root">
    <!-- ============ 左：品牌叙事 + 轮播 ============ -->
    <section class="lg-brand" aria-hidden="true">
      <div class="lgb-top">
        <span class="lgb-name">知库</span>
        <span class="lgb-tag">Lite</span>
      </div>

      <div class="lgb-hero">
        <h1 class="lgb-title">大模型驱动的<br>企业级知识库</h1>
        <p class="lgb-sub">RAG 检索、智能体推理、知识图谱，让文档真正被理解和运用</p>
        <div class="lgb-pills">
          <span class="lgb-pill">RAG 增强生成</span>
          <span class="lgb-pill">ReAct 智能体</span>
          <span class="lgb-pill">知识图谱</span>
          <span class="lgb-pill">混合检索</span>
        </div>
      </div>

      <!-- 轮播：4 张白色特性卡（Agentic RAG / 知识图谱 / 混合检索 / 引用溯源），纯 CSS 自动轮播 -->
      <div class="lgb-carousel">
        <div class="lgbc-track">
          <div class="lgbc-card">
            <h3 class="lgbc-title">Agentic RAG</h3>
            <p class="lgbc-sub">ReAct 式智能体：推理 → 调用工具 → 迭代 → 有据回答</p>
            <div class="lgbc-flow">
              <span class="lgbc-node">用户问题</span>
              <span class="lgbc-arrow">↓</span>
              <div class="lgbc-loop">
                <span class="lgbc-node is-soft">1. 推理规划</span>
                <span class="lgbc-node is-warm">2. 工具调用</span>
              </div>
              <span class="lgbc-arrow">↓</span>
              <span class="lgbc-node is-final">3. 有据回答 [1][2]</span>
            </div>
          </div>
          <div class="lgbc-card">
            <h3 class="lgbc-title">知识图谱</h3>
            <p class="lgbc-sub">把零散文档蒸馏成结构化、互链的页面与图谱</p>
            <div class="lgbc-pages">
              <span class="lgbc-page">总览</span><span class="lgbc-page">架构</span><span class="lgbc-page">FAQ</span>
            </div>
            <div class="lgbc-tags"><span>结构化</span><span>自动互链</span><span>图谱</span></div>
          </div>
          <div class="lgbc-card">
            <h3 class="lgbc-title">混合检索</h3>
            <p class="lgbc-sub">向量 + BM25 双通道 RRF 融合，Cross-Encoder 精排</p>
            <div class="lgbc-bars">
              <div class="lgbc-bar-row"><span class="lgbc-bar" style="width: 78%"></span><b>向量</b></div>
              <div class="lgbc-bar-row"><span class="lgbc-bar" style="width: 62%"></span><b>BM25</b></div>
              <div class="lgbc-bar-row"><span class="lgbc-bar is-final" style="width: 92%"></span><b>重排</b></div>
            </div>
          </div>
          <div class="lgbc-card">
            <h3 class="lgbc-title">全程可溯源</h3>
            <p class="lgbc-sub">每条回答附 [n] 引用，一键回跳切片原文</p>
            <div class="lgbc-quote">
              <span class="lgbc-cite">[1]</span>
              <div class="lgbc-quote-lines"><i style="width: 90%"></i><i style="width: 74%"></i><i style="width: 82%"></i></div>
            </div>
            <div class="lgbc-quote">
              <span class="lgbc-cite">[2]</span>
              <div class="lgbc-quote-lines"><i style="width: 66%"></i><i style="width: 88%"></i></div>
            </div>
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

    <!-- ============ 右：白色登录卡 ============ -->
    <section class="lg-form">
      <div class="lgf-card">
        <template v-if="mode === 'login'">
          <h2 class="lgf-title">登录</h2>
          <p class="lgf-sub">RAG 问答、ReAct 智能体与知识图谱，大模型驱动的企业知识库</p>
          <div class="lgf-hint">登录以继续使用；首次使用请先创建账户。</div>

          <form class="lgf-form" @submit.prevent="doLogin">
            <label class="lgf-label" for="login-username"><i class="lgf-req">*</i> 用户名</label>
            <input id="login-username" v-model.trim="loginForm.username" type="text" autocomplete="username" class="lgf-input" placeholder="输入用户名">
            <label class="lgf-label" for="login-password"><i class="lgf-req">*</i> 密码</label>
            <input id="login-password" v-model="loginForm.password" type="password" autocomplete="current-password" class="lgf-input" placeholder="输入密码">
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

          <div class="lgf-divider">首次使用？</div>
          <button type="button" class="lgf-outline" @click="mode = 'register'">创建账户</button>

          <div class="lgf-trust">
            <span><AppIcon name="check" :size="13" />多模态文档解析</span>
            <span><AppIcon name="check" :size="13" />混合检索 + 知识图谱</span>
            <span><AppIcon name="check" :size="13" />ReAct 智能体问答</span>
          </div>
        </template>

        <template v-else>
          <h2 class="lgf-title">创建账户</h2>
          <p class="lgf-sub">创建账户并开始使用知识库问答</p>

          <form class="lgf-form" @submit.prevent="doRegister">
            <label class="lgf-label" for="reg-username"><i class="lgf-req">*</i> 用户名</label>
            <input id="reg-username" v-model.trim="regForm.username" type="text" autocomplete="username" class="lgf-input" placeholder="输入用户名（2–20 个字符）">
            <label class="lgf-label" for="reg-password"><i class="lgf-req">*</i> 密码</label>
            <input id="reg-password" v-model="regForm.password" type="password" autocomplete="new-password" class="lgf-input" placeholder="至少 6 位，需同时包含字母和数字">
            <div v-if="regForm.password" class="lgf-strength">
              <span class="lgf-st-bar" :class="`lv${strength}`"></span>
              <span class="lgf-st-bar" :class="`lv${strength >= 2 ? strength : 0}`"></span>
              <span class="lgf-st-bar" :class="`lv${strength >= 3 ? strength : 0}`"></span>
              <span class="lgf-st-text">{{ strengthLabel }}</span>
            </div>
            <label class="lgf-label" for="reg-password2"><i class="lgf-req">*</i> 确认密码</label>
            <input id="reg-password2" v-model="regForm.password2" type="password" autocomplete="new-password" class="lgf-input" placeholder="再次输入密码">
            <button type="submit" class="lgf-submit" :disabled="loading || !regForm.username || !regForm.password || !regForm.password2">
              {{ loading ? '注册中…' : '注 册' }}
            </button>
          </form>

          <div class="lgf-divider">已有账户？</div>
          <button type="button" class="lgf-outline" @click="mode = 'login'">返回登录</button>

          <div class="lgf-trust">
            <span><AppIcon name="check" :size="13" />独立空间</span>
            <span><AppIcon name="check" :size="13" />完整 API 访问</span>
            <span><AppIcon name="check" :size="13" />知识库管理</span>
          </div>
        </template>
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
import { ADMIN_HOME } from '../router'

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
    // v1.29.0：管理员落地管理台首页，不再进入员工欢迎/聊天页
    router.push(data.user?.role === 'admin' ? ADMIN_HOME : '/')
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
/* WeKnora 式全屏绿渐变：深绿 → 翠绿对角 + 玻璃态几何装饰 */
.lg-root {
  position: relative;
  display: grid;
  grid-template-columns: minmax(420px, 11fr) 9fr;
  height: 100vh;
  height: 100dvh;
  overflow: hidden;
  background:
    radial-gradient(1100px 620px at 8% 4%, rgba(255, 255, 255, .18), transparent 60%),
    radial-gradient(900px 700px at 96% 96%, rgba(2, 84, 44, .55), transparent 62%),
    linear-gradient(135deg, #0b9f56 0%, #07c05f 46%, #04a04e 100%);
}

/* 玻璃态几何装饰（浮岛图标 / 连线感） */
.lg-root::before {
  content: '';
  position: absolute; inset: 0;
  background:
    radial-gradient(circle at 22% 30%, rgba(255, 255, 255, .10) 0 2px, transparent 3px),
    radial-gradient(circle at 68% 18%, rgba(255, 255, 255, .08) 0 2px, transparent 3px),
    radial-gradient(circle at 42% 78%, rgba(255, 255, 255, .08) 0 2px, transparent 3px),
    radial-gradient(circle at 84% 55%, rgba(255, 255, 255, .10) 0 2px, transparent 3px);
  pointer-events: none;
}

/* ============ 左：品牌叙事（白字 on 绿渐变） ============ */
.lg-brand {
  position: relative;
  color: #fff;
  display: flex;
  flex-direction: column;
  padding: 26px 40px 34px;
  overflow: hidden;
}
.lgb-top { display: flex; align-items: baseline; gap: 8px; }
.lgb-name {
  font-size: 22px; font-weight: 700; letter-spacing: .04em;
  color: #fff; text-shadow: 0 1px 8px rgba(0, 60, 30, .18);
}
.lgb-tag {
  font-family: var(--zhiku-font-mono);
  font-size: 10px; letter-spacing: .5px;
  color: rgba(255, 255, 255, .85);
  border: 1px solid rgba(255, 255, 255, .35);
  border-radius: 4px;
  padding: 0 5px;
}
.lgb-hero { margin-top: clamp(28px, 7vh, 72px); max-width: 560px; }
.lgb-title {
  margin: 0 0 12px;
  font-size: clamp(26px, 2.4vw, 34px);
  line-height: 1.25; font-weight: 700; letter-spacing: .01em;
  color: #fff;
}
.lgb-sub { margin: 0 0 18px; font-size: 14px; color: rgba(255, 255, 255, .88); }
.lgb-pills { display: flex; flex-wrap: wrap; gap: 10px; }
.lgb-pill {
  display: inline-flex; align-items: center;
  font-size: 12.5px; font-weight: 600; color: #fff;
  background: rgba(255, 255, 255, .16);
  border: 1px solid rgba(255, 255, 255, .22);
  backdrop-filter: blur(6px);
  border-radius: 999px;
  padding: 6px 16px;
}

/* 轮播：白色特性卡（WeKnora 式「Agentic RAG / 知识图谱」卡） */
.lgb-carousel { margin-top: auto; display: flex; flex-direction: column; gap: 14px; max-width: 600px; }
.lgbc-track { position: relative; height: 200px; }
.lgbc-card {
  position: absolute; inset: 0;
  background: rgba(255, 255, 255, .94);
  border-radius: 14px;
  box-shadow: 0 18px 44px -18px rgba(2, 60, 30, .45);
  padding: 20px 22px;
  display: flex; flex-direction: column; gap: 10px;
  opacity: 0;
  animation: lgbcycle 16s infinite;
  color: var(--zhiku-ink);
}
.lgbc-card:nth-child(2) { animation-delay: 4s; }
.lgbc-card:nth-child(3) { animation-delay: 8s; }
.lgbc-card:nth-child(4) { animation-delay: 12s; }
@keyframes lgbcycle {
  0%, 22% { opacity: 1; transform: translateY(0); }
  26%, 100% { opacity: 0; transform: translateY(8px); }
}
.lgbc-title { margin: 0; font-size: 19px; font-weight: 700; color: var(--zhiku-brand-mid); }
.lgbc-sub { margin: 0; font-size: 12px; color: var(--zhiku-ink-2); }

/* Agentic RAG 流程小图 */
.lgbc-flow { display: flex; flex-direction: column; align-items: center; gap: 4px; margin-top: 2px; }
.lgbc-node {
  font-size: 11px; color: var(--zhiku-ink);
  border: 1.5px solid var(--zhiku-primary);
  border-radius: 8px; padding: 3px 14px; background: #fff;
}
.lgbc-node.is-soft { border-color: #a78bfa; background: #f5f3ff; }
.lgbc-node.is-warm { border-color: #fbbf24; background: #fffbeb; }
.lgbc-node.is-final { background: var(--zhiku-primary); border-color: var(--zhiku-primary); color: #fff; font-weight: 600; }
.lgbc-arrow { color: var(--zhiku-primary); font-size: 11px; line-height: 1; }
.lgbc-loop { display: flex; gap: 14px; }

/* 知识图谱页卡 */
.lgbc-pages { display: flex; gap: 10px; }
.lgbc-page {
  flex: 1; text-align: center; font-size: 11.5px; color: var(--zhiku-ink-2);
  border: 1px solid var(--zhiku-border); border-radius: 8px; padding: 8px 0; background: #fff;
}
.lgbc-tags { display: flex; gap: 8px; }
.lgbc-tags span {
  font-size: 10.5px; color: var(--zhiku-brand-mid);
  background: var(--zhiku-brand-wash); border-radius: 999px; padding: 2px 10px;
}

/* 混合检索条 */
.lgbc-bars { display: flex; flex-direction: column; gap: 7px; }
.lgbc-bar-row { display: flex; align-items: center; gap: 10px; }
.lgbc-bar-row b { width: 34px; font-size: 10.5px; color: var(--zhiku-ink-3); font-weight: 500; }
.lgbc-bar { height: 10px; border-radius: 999px; background: var(--zhiku-brand-wash); }
.lgbc-bar.is-final { background: var(--zhiku-primary); }

/* 引用溯源 */
.lgbc-quote { display: flex; gap: 10px; align-items: flex-start; }
.lgbc-cite {
  font-family: var(--zhiku-font-mono); font-size: 10px;
  color: var(--zhiku-brand-mid); background: var(--zhiku-brand-wash);
  border-radius: 999px; padding: 2px 8px; flex-shrink: 0;
}
.lgbc-quote-lines { flex: 1; display: flex; flex-direction: column; gap: 5px; }
.lgbc-quote-lines i { height: 7px; border-radius: 999px; background: var(--zhiku-surface-2); }

.lgbc-dots { display: flex; gap: 6px; }
.lgbc-dot-i { width: 6px; height: 6px; border-radius: 999px; background: rgba(255, 255, 255, .4); position: relative; overflow: hidden; }
.lgbc-dot-i::after {
  content: '';
  position: absolute; inset: 0;
  background: #fff;
  border-radius: inherit;
  opacity: 0;
  animation: lgbdot 16s infinite;
}
@keyframes lgbdot {
  0%, 24.9% { opacity: 1; }
  25%, 100% { opacity: 0; }
}

/* ============ 右：白色圆角卡 ============ */
.lg-form { display: flex; align-items: center; justify-content: center; padding: 32px 24px; overflow-y: auto; }
.lgf-card {
  width: 420px; max-width: 100%;
  background: var(--zhiku-card);
  border-radius: 16px;
  box-shadow: 0 24px 64px -24px rgba(2, 60, 30, .5);
  padding: 36px 38px 28px;
}
.lgf-title { margin: 0 0 6px; font-size: 26px; font-weight: 700; text-align: center; }
.lgf-sub { margin: 0 0 14px; font-size: 12.5px; color: var(--zhiku-ink-2); text-align: center; }
.lgf-hint {
  font-size: 12px; color: var(--zhiku-brand-mid);
  background: var(--zhiku-brand-wash);
  border-radius: 8px; padding: 8px 12px; text-align: center;
  margin-bottom: 18px;
}

.lgf-form { display: flex; flex-direction: column; }
.lgf-label { font-size: 12.5px; font-weight: 600; color: var(--zhiku-ink); margin-bottom: 6px; }
.lgf-req { color: var(--zhiku-state-error); font-style: normal; margin-right: 2px; }
.lgf-input {
  height: 42px;
  border: 1px solid var(--zhiku-input);
  border-radius: 8px;
  background: var(--zhiku-card);
  padding: 0 12px;
  margin-bottom: 14px;
  font-family: inherit; font-size: 14px;
  color: var(--zhiku-ink);
  outline: none;
  transition: border-color .15s ease, box-shadow .15s ease;
  width: 100%;
  box-sizing: border-box;
}
.lgf-input::placeholder { color: var(--zhiku-ink-3); }
.lgf-input:focus { border-color: var(--zhiku-ring); box-shadow: 0 0 0 3px var(--zhiku-brand-wash); }

.lgf-row { display: flex; align-items: center; justify-content: space-between; margin: -4px 0 14px; }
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
.lgf-strength { display: flex; align-items: center; gap: 5px; margin: -6px 0 12px; }
.lgf-st-bar { height: 4px; flex: 1; border-radius: 999px; background: var(--zhiku-border); transition: background-color .2s ease; }
.lgf-st-bar.lv1 { background: var(--zhiku-state-error); }
.lgf-st-bar.lv2 { background: var(--zhiku-state-warning); }
.lgf-st-bar.lv3 { background: var(--zhiku-state-success); }
.lgf-st-text { font-size: 11px; color: var(--zhiku-ink-3); min-width: 2em; text-align: right; }

.lgf-submit {
  border: none; border-radius: 8px;
  background: var(--zhiku-primary); color: var(--zhiku-primary-foreground);
  font-family: inherit; font-size: 14px; font-weight: 600;
  padding: 12px 0;
  cursor: pointer;
  transition: background-color .15s ease, transform .1s ease;
  width: 100%;
}
.lgf-submit:hover:not(:disabled) { background: var(--zhiku-brand-deep); }
.lgf-submit:active:not(:disabled) { transform: translateY(1px); }
.lgf-submit:disabled { opacity: .5; cursor: not-allowed; }

.lgf-divider {
  display: flex; align-items: center; gap: 12px;
  margin: 20px 0 14px;
  font-size: 12px; color: var(--zhiku-ink-3);
}
.lgf-divider::before, .lgf-divider::after {
  content: ''; flex: 1; height: 1px; background: var(--zhiku-border);
}

.lgf-outline {
  border: 1px solid var(--zhiku-primary); border-radius: 8px;
  background: transparent; color: var(--zhiku-brand-mid);
  font-family: inherit; font-size: 14px; font-weight: 600;
  padding: 11px 0; cursor: pointer;
  transition: background-color .15s ease;
  width: 100%;
}
.lgf-outline:hover { background: var(--zhiku-brand-wash); }

.lgf-trust {
  display: flex; flex-direction: column; align-items: flex-start; gap: 8px;
  margin-top: 22px;
}
.lgf-trust span { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; color: var(--zhiku-ink-2); }
.lgf-trust span :deep(svg) { color: var(--zhiku-state-success); }

/* 窄视口：<1024px 单栏（隐藏品牌叙事），<640px 去留白 */
@media (max-width: 1023.98px) {
  .lg-root { grid-template-columns: 1fr; }
  .lg-brand { display: none; }
}
@media (max-width: 639.98px) {
  .lg-form { padding: 16px; }
  .lgf-card { padding: 26px 22px 20px; }
}
@media (prefers-reduced-motion: reduce) {
  .lgbc-card, .lgbc-dot-i::after { animation: none; }
  .lgbc-card:first-child { opacity: 1; }
}
</style>
