<template>
  <!-- 模型目录 v1.8（对齐 WeKnora 模型设置）：内置三模型只读展示 +
       第三方 OpenAI 兼容模型配置管理（CRUD + 设默认）；对话请求按
       model_id 用所选配置构建模型实例 -->
  <div class="models-page">
    <PageHeader icon="cpu" title="模型管理" sub="内置模型只读展示；第三方模型可配置接入">
      <template #actions>
        <span v-if="cat?.offline" class="md-offline-badge">
          <AppIcon name="alert-circle" :size="13" />
          离线演示模式
        </span>
        <!-- v1.43.0 员工端模型归属：员工也可新建自己的私有模型 -->
        <button type="button" class="md-add-btn" @click="openForm()">
          <AppIcon name="plus" :size="14" />
          新建模型配置
        </button>
      </template>
    </PageHeader>

    <div v-if="cat" class="md-grid">
      <div class="md-card" v-for="sec in sections" :key="sec.key">
        <div class="md-card-head">
          <span class="md-card-ic"><AppIcon :name="sec.icon" :size="15" /></span>
          <div class="md-card-titles">
            <span class="md-card-title">{{ sec.title }}</span>
            <span class="md-card-sub">{{ sec.desc }}</span>
          </div>
          <span class="md-key-badge" :class="cat[sec.key].key_configured ? 'is-ok' : 'is-missing'">
            {{ cat[sec.key].key_configured ? '密钥已配置' : '密钥未配置' }}
          </span>
        </div>
        <dl class="md-kv">
          <div class="md-kv-row">
            <dt>模型</dt>
            <dd class="md-mono">{{ cat[sec.key].model || '—' }}</dd>
          </div>
          <div class="md-kv-row">
            <dt>接入点</dt>
            <dd class="md-mono">{{ cat[sec.key].base_url || '—' }}</dd>
          </div>
          <div v-if="sec.key === 'chat'" class="md-kv-row">
            <dt>温度</dt>
            <dd class="md-mono">{{ cat.chat.temperature }}</dd>
          </div>
        </dl>
      </div>

      <div class="md-card md-card-wide">
        <div class="md-card-head">
          <span class="md-card-ic"><AppIcon name="sliders-horizontal" :size="15" /></span>
          <div class="md-card-titles">
            <span class="md-card-title">检索参数</span>
            <span class="md-card-sub">切块与召回策略（入库时生效）</span>
          </div>
        </div>
        <div class="md-params">
          <div v-for="p in paramItems" :key="p.label" class="md-param">
            <span class="md-param-v">{{ p.value }}</span>
            <span class="md-param-k">{{ p.label }}</span>
          </div>
        </div>
      </div>

      <!-- 第三方模型配置（v1.8）：v1.43.0 起按视角过滤——员工见公共行 + 本人私有行；
           v1.45.0 管理端口径收敛：仅展示系统默认模型行，用户自建模型不在管理端列表出现 -->
      <div class="md-card md-card-wide">
        <div class="md-card-head">
          <span class="md-card-ic"><AppIcon name="plug" :size="15" /></span>
          <div class="md-card-titles">
            <span class="md-card-title">第三方模型配置</span>
            <span class="md-card-sub">{{ isAdmin
              ? '仅展示系统默认模型；用户自建模型不在管理端列表展示'
              : 'OpenAI 兼容接入；在对话页输入区可切换，默认行全局生效' }}</span>
          </div>
        </div>
        <div v-if="effective" class="md-eff" :class="{ 'is-warn': effective.warnings?.length }">
          <div class="md-eff-main">
            <span class="md-eff-k">当前生效</span>
            <b class="md-eff-v">{{ effectiveLabel }}</b>
            <span class="md-eff-src">{{ effectiveSource }}</span>
          </div>
          <span v-if="effective.warnings?.length" class="md-eff-warn">
            <AppIcon name="alert-circle" :size="12" />
            {{ effective.warnings[0] }}
          </span>
        </div>
        <div v-if="visibleConfigs.length" class="md-cfg-list">
          <div v-for="c in visibleConfigs" :key="c.id" class="md-cfg" :data-default="c.is_default">
            <div class="md-cfg-main">
              <span class="md-cfg-name">{{ c.name }}</span>
              <span v-if="c.is_default" class="md-cfg-default">{{ cat.chat.free ? '云模式默认' : '默认' }}</span>
              <!-- v1.43.0 归属徽标：公共=全员可见；我的=本人私有；他人=admin 视角下的别人私有行 -->
              <span v-if="c.owner_id == null" class="md-cfg-owner">公共</span>
              <span v-else-if="c.owner_id === me.id" class="md-cfg-owner is-mine">我的</span>
              <span v-else class="md-cfg-owner is-other">他人</span>
              <span v-if="c.provider" class="md-cfg-provider">{{ c.provider }}</span>
              <span class="md-key-badge" :class="c.key_configured ? 'is-ok' : 'is-missing'">
                {{ c.key_configured ? '密钥已配置' : '密钥未配置' }}
              </span>
            </div>
            <span class="md-cfg-meta md-mono">{{ c.model_name }} · {{ c.base_url }}</span>
            <!-- v1.43.0：owner 本人或 admin 可操作；「设为默认」仅 admin -->
            <div v-if="isAdmin || c.owner_id === me.id" class="md-cfg-acts">
              <button type="button" class="md-cfg-btn" @click="openForm(c)">编辑</button>
              <button
                v-if="isAdmin && !c.is_default" type="button" class="md-cfg-btn"
                @click="setDefault(c)"
              >设为默认</button>
              <button type="button" class="md-cfg-btn is-danger" @click="removeCfg(c)">删除</button>
            </div>
          </div>
        </div>
        <div v-else class="md-cfg-empty">
          {{ isAdmin
            ? '暂无系统默认模型——新建配置时勾选「设为默认」即可全局生效'
            : '暂无第三方模型配置——新建后即可在对话页切换模型' }}
        </div>
      </div>
    </div>

    <div class="md-note">
      在项目根目录 <code>.env</code> 配置魔搭或 OpenRouter、硅基流动密钥，重启后生效。
      在对话页也可以手动选用已配置的第三方模型。
    </div>

    <div v-if="!cat" class="md-empty">加载中…</div>

    <!-- 新建 / 编辑对话框 -->
    <div v-if="formOpen" class="md-mask" @click.self="formOpen = false">
      <div class="md-dialog">
        <div class="md-dialog-head">
          <span>{{ editing ? '编辑模型配置' : '新建模型配置' }}</span>
          <button type="button" class="md-cfg-btn" @click="formOpen = false">关闭</button>
        </div>
        <div class="md-form">
          <!-- v1.47.0 服务商选择：内置服务商自动预填 BaseURL（免填 URL）；
               仅「自定义添加」需要手动填写 BaseURL，API 格式三选一 -->
          <label class="md-field">
            <span>服务商 *</span>
            <select v-model="form.provider" @change="onProviderChange">
              <option v-for="p in PROVIDER_PRESETS" :key="p.key" :value="p.key">
                {{ p.name }}
              </option>
            </select>
          </label>
          <label class="md-field">
            <span>名称 *</span>
            <input v-model.trim="form.name" placeholder="如 GLM 5.3 Flash" />
          </label>
          <label v-if="isCustomProvider" class="md-field">
            <span>Base URL * <em class="md-hint">OpenAI / Anthropic 兼容地址，填至 /v1</em></span>
            <input v-model.trim="form.base_url" placeholder="https://api.qnaigc.com/v1" />
          </label>
          <div v-else class="md-field">
            <span>Base URL <em class="md-hint">已自动使用 {{ providerName }} 官方接入点（免填写）</em></span>
            <div class="md-preset-url">{{ form.base_url }}</div>
          </div>
          <label class="md-field">
            <span>模型名 *</span>
            <input v-model.trim="form.model_name" placeholder="如 glm-5.3-flash" />
          </label>
          <label class="md-field">
            <span>API 格式 * <em v-if="!isCustomProvider" class="md-hint">随服务商预设</em></span>
            <select v-model="form.api_format" :disabled="!isCustomProvider">
              <option v-for="f in API_FORMATS" :key="f.key" :value="f.key">{{ f.label }}</option>
            </select>
          </label>
          <label class="md-field">
            <span>API Key{{ editing ? '（留空保留原 Key）' : '' }}</span>
            <input v-model="form.api_key" type="password" placeholder="sk-…" autocomplete="new-password" />
          </label>
          <div class="md-field-row">
            <label class="md-field">
              <span>温度（可选）</span>
              <input v-model.number="form.temperature" type="number" step="0.1" min="0" max="2" placeholder="0.1" />
            </label>
            <!-- v1.43.0：仅 admin 可设默认（员工私有行 is_default 固定 False） -->
            <label v-if="isAdmin" class="md-field md-field-check">
              <span>设为默认</span>
              <input v-model="form.is_default" type="checkbox" />
            </label>
          </div>
        </div>
        <!-- 连通性测试（v1.8 收口）：保存前真实调一次 /chat/completions 验证配置 -->
        <div v-if="testResult" class="md-test-result" :class="{ 'is-err': !testResult.ok }">
          {{ testResult.text }}
        </div>
        <div class="md-dialog-foot">
          <button type="button" class="md-cfg-btn" :disabled="testing" @click="testConn">
            {{ testing ? '测试中…' : '测试连接' }}
          </button>
          <button type="button" class="md-cfg-btn" @click="formOpen = false">取消</button>
          <button type="button" class="md-cfg-btn is-primary" :disabled="saving" @click="save">
            {{ saving ? '保存中…' : '保存' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api from '../api/client'
import AppIcon from '../components/AppIcon.vue'
import PageHeader from '../components/PageHeader.vue'
// v1.47.0 服务商预设与 API 格式（与后端 PROVIDER_PRESETS 严格对齐）
import { API_FORMATS, PROVIDER_PRESETS } from '../constants/modelProviders'

const cat = ref<any>(null)
const configs = ref<any[]>([])
// v1.45.0 管理端数据展示逻辑收敛：模型管理页仅展示系统默认模型（is_default 行），
// 用户自定义创建的模型（员工私有行）不在管理端列表出现；员工端口径不变（公共+本人私有）
const visibleConfigs = computed(() =>
  isAdmin ? configs.value.filter((c) => c.is_default) : configs.value
)
// 当前实际生效的对话模型（v1.8.5）：来源 + 告警，与后端优先级链同口径
const effective = ref<any>(null)
const effectiveLabel = computed(() => {
  const e = effective.value
  if (!e) return '—'
  if (e.source === 'free') return `${e.env.model}（免费额度）`
  if (e.source === 'db') return `${e.config.name} · ${e.config.model_name}`
  if (e.source === 'env') return `${e.env.model}（.env / 环境变量）`
  if (e.source === 'offline') return '离线演示模型'
  return '未配置（对话不可用）'
})
const effectiveSource = computed(() => {
  const e = effective.value
  if (!e) return ''
  if (e.source === 'free') return `免费服务 · ${e.env.base_url}`
  if (e.source === 'db') return `数据库默认行 · ${e.config.base_url}`
  if (e.source === 'env') return `全局配置 · ${e.env.base_url}`
  if (e.source === 'offline') return '离线模式，不调用外部模型'
  return ''
})
// v1.43.0 员工端模型归属：当前登录用户（归属判定需要本人 id）
const me = (() => {
  try { return JSON.parse(sessionStorage.getItem('zhiku_user') || '{}') || {} }
  catch { return {} }
})()
const isAdmin = me?.role === 'admin'

const formOpen = ref(false)
const editing = ref<any>(null)
const saving = ref(false)
const form = ref<any>({})

const sections = computed(() => [
  { key: 'chat', title: '对话模型', desc: '问答生成与意图改写', icon: 'message-square' },
  { key: 'embed', title: '向量模型', desc: '切片向量化与语义检索', icon: 'layers' },
  { key: 'rerank', title: '重排模型', desc: '召回结果精排', icon: 'sparkles' },
])

const paramItems = computed(() => {
  const r = cat.value?.retrieval || {}
  return [
    { label: '检索模式', value: r.mode || '—' },
    { label: 'Top-K 召回', value: r.top_k ?? '—' },
    { label: '切块长度', value: r.chunk_size ?? '—' },
    { label: '切块重叠', value: r.chunk_overlap ?? '—' },
    { label: '拒答阈值', value: r.refuse_threshold ?? '—' },
  ]
})

async function loadAll() {
  const [catalog, eff] = await Promise.all([
    api.get('/models'),
    api.get('/model-configs/effective').catch(() => ({ data: null })),
  ])
  cat.value = catalog.data
  configs.value = catalog.data.configs || []
  effective.value = eff.data
}

function openForm(cfg?: any) {
  editing.value = cfg || null
  // v1.47.1 兼容：历史行 provider='openai-compatible' 不在 v1.47.0 白名单内，
  // 编辑时映射为 custom（保留原 BaseURL 编辑能力与 API 格式自由选择），
  // 避免下拉失配显示空白；保存后后端按 custom 同口径收口
  const providerKey = cfg?.provider
    && PROVIDER_PRESETS.some((p) => p.key === cfg.provider)
    ? cfg.provider : 'custom'
  form.value = cfg
    ? { name: cfg.name, provider: providerKey,
        base_url: cfg.base_url, model_name: cfg.model_name,
        api_format: cfg.api_format || 'openai-chat',
        api_key: '', temperature: cfg.temperature, is_default: cfg.is_default }
    : { name: '', provider: 'custom', base_url: '', model_name: '',
        api_format: 'openai-chat', api_key: '', temperature: null, is_default: false }
  testResult.value = null
  formOpen.value = true
}

// v1.47.0 服务商协议规则：内置服务商自动预填 BaseURL 与协议格式（免填 URL）；
// 仅「自定义添加」（custom）需要手动填写 BaseURL 并选择 API 格式
const isCustomProvider = computed(() => form.value.provider === 'custom' || !form.value.provider)
const providerName = computed(() =>
  PROVIDER_PRESETS.find((p) => p.key === form.value.provider)?.name || '')

function onProviderChange() {
  if (isCustomProvider.value) {
    form.value.base_url = ''
    return
  }
  const p = PROVIDER_PRESETS.find((x) => x.key === form.value.provider)
  if (p) {
    form.value.base_url = p.base_url
    form.value.api_format = p.api_format
  }
}

// 连通性测试（v1.8 收口）：按表单当前值真实调一次第三方接口；
// 编辑已保存配置时 api_key 留空 → 后端按 config_id 取库存 key
const testing = ref(false)
const testResult = ref<{ ok: boolean; text: string } | null>(null)

async function testConn() {
  // v1.47.0 协议规则：仅自定义服务商需填 BaseURL；内置由后端按白名单预填
  if (isCustomProvider.value && !form.value.base_url) {
    ElMessage.warning('请先填写 Base URL')
    return
  }
  if (!form.value.model_name) {
    ElMessage.warning('请先填写模型名')
    return
  }
  testing.value = true
  testResult.value = null
  try {
    const { data } = await api.post('/model-configs/test', {
      // 内置服务商 base_url 传空串，后端按 provider 白名单权威预填
      base_url: isCustomProvider.value ? form.value.base_url : '',
      model_name: form.value.model_name,
      api_key: form.value.api_key || '',
      config_id: editing.value?.id ?? null,
      provider: form.value.provider || 'custom',
      api_format: form.value.api_format,
    })
    testResult.value = {
      ok: true,
      text: `连接成功 · ${data.latency_ms}ms · 模型回复「${data.reply}」`
        + (data.hint ? ` · ${data.hint}` : ''),
    }
    if (data.base_url && data.base_url !== form.value.base_url) {
      form.value.base_url = data.base_url
    }
  } catch (e: any) {
    // 后端 detail 可能已带「连接失败：」前缀，前端统一展示时去重避免重复
    const raw = String(e?.response?.data?.detail || e?.message || '未知错误')
    const detail = raw.replace(/^连接失败：/, '')
    testResult.value = { ok: false, text: `连接失败：${detail}` }
  } finally {
    testing.value = false
  }
}

async function save() {
  const f = form.value
  // v1.47.0 协议规则：内置服务商 BaseURL 服务端权威预填（前端传空串），
  // 仅自定义需手动填写且校验 http(s) 前缀
  if (isCustomProvider.value && !f.base_url) {
    ElMessage.warning('自定义服务商需填写 Base URL')
    return
  }
  if (!f.name || !f.model_name) {
    ElMessage.warning('名称 / 模型名 均必填')
    return
  }
  // v1.8.5 表单预校验：与后端 400 口径一致，提前拦住脏数据
  if (String(f.name).includes('?') || String(f.model_name).includes('?')) {
    ElMessage.warning('名称 / 模型名包含「?」，疑似编码损坏，请重新输入')
    return
  }
  if (isCustomProvider.value && !/^https?:\/\//i.test(String(f.base_url).trim())) {
    ElMessage.warning('Base URL 必须以 http:// 或 https:// 开头')
    return
  }
  saving.value = true
  try {
    // 内置服务商 base_url 传空串：新建时服务端按白名单预填；编辑时空串=不改动
    const payload = { ...f, base_url: isCustomProvider.value ? f.base_url : '' }
    if (editing.value) {
      await api.patch(`/model-configs/${editing.value.id}`, payload)
    } else {
      await api.post('/model-configs', payload)
    }
    ElMessage.success('已保存')
    formOpen.value = false
    await loadAll()
  } catch (e: any) {
    ElMessage.error(String(e?.response?.data?.detail || e?.message || '保存失败'))
  } finally {
    saving.value = false
  }
}

async function setDefault(cfg: any) {
  await api.patch(`/model-configs/${cfg.id}`, { ...cfg, api_key: '', is_default: true })
  ElMessage.success(`已将「${cfg.name}」设为默认`)
  await loadAll()
}

async function removeCfg(cfg: any) {
  if (!confirm(`确认删除模型配置「${cfg.name}」？`)) return
  await api.delete(`/model-configs/${cfg.id}`)
  ElMessage.success('已删除')
  await loadAll()
}

onMounted(loadAll)
</script>

<style scoped>
.models-page {
  /* v1.48.0：与管理端其他页面统一 1120px 内容宽度 */
  max-width: 1120px;
  margin: 0 auto;
  width: 100%;
  padding: 0 28px 28px;
}
.md-offline-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--zhiku-state-warn, #b45309);
  background: var(--zhiku-state-warn-bg, #fef3c7);
  border-radius: 999px;
  padding: 5px 12px;
}
.md-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 14px;
}
@media (max-width: 960px) { .md-grid { grid-template-columns: 1fr; } }
.md-card {
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  box-shadow: var(--zhiku-shadow-1);
  padding: 16px;
}
.md-card-wide { grid-column: 1 / -1; }
.md-card-head {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  margin-bottom: 12px;
}
.md-card-ic {
  flex-shrink: 0;
  width: 30px;
  height: 30px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: var(--zhiku-radius-md);
  background: var(--zhiku-brand-wash);
  color: var(--zhiku-brand-mid);
}
.md-card-titles { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.md-card-title { font-size: 13.5px; font-weight: 600; color: var(--zhiku-ink); }
.md-card-sub { font-size: 11.5px; color: var(--zhiku-ink-3); }
.md-key-badge {
  flex-shrink: 0;
  font-family: var(--zhiku-font-mono);
  font-size: 10px;
  line-height: 1;
  padding: 3px 8px;
  border-radius: 999px;
}
.md-key-badge.is-ok { background: var(--zhiku-brand-wash); color: var(--zhiku-brand-mid); }
.md-key-badge.is-missing { background: var(--zhiku-surface-2); color: var(--zhiku-ink-3); }
.md-kv { margin: 0; display: flex; flex-direction: column; gap: 7px; }
.md-kv-row { display: flex; align-items: baseline; gap: 10px; }
.md-kv dt {
  flex-shrink: 0;
  width: 44px;
  font-size: 11.5px;
  color: var(--zhiku-ink-3);
}
.md-kv dd {
  flex: 1;
  min-width: 0;
  margin: 0;
  font-size: 12px;
  color: var(--zhiku-ink-2);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.md-mono { font-family: var(--zhiku-font-mono); font-size: 11.5px !important; }
.md-params {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}
.md-param {
  flex: 1;
  min-width: 110px;
  display: flex;
  flex-direction: column;
  gap: 3px;
  padding: 12px 14px;
  background: var(--zhiku-surface-2);
  border-radius: var(--zhiku-radius-md);
}
.md-param-v {
  font-family: var(--zhiku-font-mono);
  font-size: 16px;
  font-weight: 600;
  color: var(--zhiku-brand-mid);
}
.md-param-k { font-size: 11px; color: var(--zhiku-ink-3); }
.md-note {
  margin-top: 14px;
  padding: 10px 14px;
  background: var(--zhiku-card);
  border: 1px dashed var(--zhiku-border);
  border-radius: var(--zhiku-radius-md);
  font-size: 12px;
  line-height: 1.7;
  color: var(--zhiku-ink-2);
}
.md-note code {
  font-family: var(--zhiku-font-mono);
  font-size: 11px;
  color: var(--zhiku-brand-mid);
  background: var(--zhiku-brand-wash);
  border-radius: 4px;
  padding: 1px 5px;
}
.md-empty { padding: 48px; text-align: center; font-size: 13px; color: var(--zhiku-ink-3); }
/* ---- v1.8 第三方模型配置管理 ---- */
.md-add-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 12.5px;
  font-weight: 500;
  color: var(--zhiku-brand-mid);
  background: var(--zhiku-brand-wash);
  border: 1px solid transparent;
  border-radius: var(--zhiku-radius-md);
  padding: 7px 13px;
  cursor: pointer;
}
.md-add-btn:hover { filter: brightness(0.97); }
/* ---- v1.8.5 生效模型来源与告警 ---- */
.md-eff {
  display: flex;
  flex-direction: column;
  gap: 5px;
  padding: 9px 12px;
  margin-bottom: 10px;
  border-radius: var(--zhiku-radius-md);
  background: var(--zhiku-brand-wash);
}
/* v1.46.0 管理端 UI 精修：状态语义色统一走 --zhiku-state-* 令牌（浅色底/浅边框为派生色，保留） */
.md-eff.is-warn { background: #fdf1f1; border: 1px solid #ecc8c8; }
.md-eff-main { display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; }
.md-eff-k { font-size: 11px; color: var(--zhiku-ink-3); }
.md-eff-v { font-size: 12.5px; color: var(--zhiku-brand-mid); }
.md-eff.is-warn .md-eff-v { color: var(--zhiku-state-error); }
.md-eff-src {
  font-family: var(--zhiku-font-mono);
  font-size: 11px;
  color: var(--zhiku-ink-3);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.md-eff-warn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 11.5px;
  color: var(--zhiku-state-error);
}
.md-cfg-list { display: flex; flex-direction: column; gap: 8px; }
.md-cfg {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 14px;
  background: var(--zhiku-surface-2);
  border: 1px solid transparent;
  border-radius: var(--zhiku-radius-md);
}
.md-cfg[data-default="true"] { border-color: var(--zhiku-brand-mid); }
.md-cfg-main { display: flex; align-items: center; gap: 8px; min-width: 0; }
.md-cfg-name { font-size: 13px; font-weight: 600; color: var(--zhiku-ink); }
.md-cfg-default {
  flex-shrink: 0;
  font-size: 10px;
  line-height: 1;
  padding: 3px 8px;
  border-radius: 999px;
  background: var(--zhiku-brand-wash);
  color: var(--zhiku-brand-mid);
}
/* v1.43.0 归属徽标 */
.md-cfg-owner {
  flex-shrink: 0;
  font-size: 10px;
  line-height: 1;
  padding: 3px 8px;
  border-radius: 999px;
  background: var(--zhiku-surface-2);
  color: var(--zhiku-ink-3);
}
.md-cfg-owner.is-mine { background: #eef6ff; color: #1d4ed8; } /* 归属语义色，无对应令牌，保留 */
.md-cfg-owner.is-other { background: #fdf1f1; color: var(--zhiku-state-error); }
/* v1.44.0 provider 徽标（服务商标识，如 deepseek / siliconflow） */
.md-cfg-provider {
  flex-shrink: 0;
  font-size: 10px;
  line-height: 1;
  padding: 3px 8px;
  border-radius: 999px;
  background: var(--zhiku-surface-2);
  color: var(--zhiku-ink-3);
}
.md-cfg-meta { flex: 1; min-width: 0; font-size: 11.5px; color: var(--zhiku-ink-3); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.md-cfg-acts { display: flex; gap: 6px; flex-shrink: 0; }
.md-cfg-btn {
  font-size: 11.5px;
  color: var(--zhiku-ink-2);
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-sm, 6px);
  padding: 4px 10px;
  cursor: pointer;
}
.md-cfg-btn:hover { color: var(--zhiku-brand-mid); border-color: var(--zhiku-brand-mid); }
.md-cfg-btn.is-danger:hover { color: var(--zhiku-state-error); border-color: var(--zhiku-state-error); }
.md-cfg-btn.is-primary { color: #fff; background: var(--zhiku-brand-mid); border-color: var(--zhiku-brand-mid); }
.md-cfg-btn.is-primary:hover { color: #fff; filter: brightness(1.05); }
.md-cfg-btn:disabled { opacity: 0.55; cursor: default; }
.md-cfg-empty {
  padding: 18px;
  text-align: center;
  font-size: 12.5px;
  color: var(--zhiku-ink-3);
  border: 1px dashed var(--zhiku-border);
  border-radius: var(--zhiku-radius-md);
}
.md-mask {
  position: fixed;
  inset: 0;
  z-index: 90;
  display: flex;
  align-items: center;
  justify-content: center;
  background: color-mix(in srgb, #0b1f17 45%, transparent);
}
.md-dialog {
  width: min(440px, calc(100vw - 32px));
  background: var(--zhiku-card);
  border-radius: var(--zhiku-radius-lg);
  box-shadow: var(--zhiku-shadow-2, 0 12px 32px rgb(0 0 0 / 18%));
  padding: 18px;
}
.md-dialog-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 14px;
  font-weight: 600;
  color: var(--zhiku-ink);
  margin-bottom: 14px;
}
.md-form { display: flex; flex-direction: column; gap: 11px; }
/* 字段提示与连通性测试结果（v1.8 收口） */
.md-hint { font-style: normal; font-weight: 400; color: var(--zhiku-ink-3); margin-left: 6px; }
/* v1.47.0 内置服务商预填 BaseURL 只读展示框（免填 URL 协议规则） */
.md-preset-url {
  font-family: var(--zhiku-mono, ui-monospace, monospace);
  font-size: 12px;
  color: var(--zhiku-ink-2, #475569);
  background: var(--zhiku-surface-2, #f1f5f9);
  border: 1px dashed var(--zhiku-border, #e2e8f0);
  border-radius: var(--zhiku-radius-sm, 6px);
  padding: 8px 10px;
  word-break: break-all;
}
.md-test-result {
  font-size: 12px; line-height: 1.6; padding: 8px 11px;
  border-radius: var(--zhiku-radius-sm, 6px);
  color: var(--zhiku-state-success); background: #f0f9f1; border: 1px solid #bbdfc0;
  word-break: break-all;
}
.md-test-result.is-err { color: var(--zhiku-state-error); background: #fdf1f1; border-color: #ecc8c8; }
.md-field { display: flex; flex-direction: column; gap: 5px; font-size: 12px; color: var(--zhiku-ink-2); }
.md-field input {
  font-size: 13px;
  color: var(--zhiku-ink);
  background: var(--zhiku-surface-2);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-sm, 6px);
  padding: 8px 11px;
  outline: none;
}
.md-field input:focus { border-color: var(--zhiku-brand-mid); }
.md-field-check { flex-direction: row; align-items: center; gap: 8px; }
.md-field-check input { width: 15px; height: 15px; }
.md-field-row { display: flex; gap: 12px; }
.md-field-row .md-field { flex: 1; }
.md-dialog-foot { display: flex; justify-content: flex-end; gap: 8px; margin-top: 16px; }
</style>
