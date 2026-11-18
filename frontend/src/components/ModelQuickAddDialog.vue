<template>
  <!-- v1.47.0 对话页快速添加模型（按设计稿重构）：两层单弹窗——
       ① 服务商选择：顶部「自定义模型」独立卡片 + 两列品牌服务商宫格
          （17 家内置服务商，带品牌色字标 + 名称 + 右箭头）
       ② 表单：内置服务商 BaseURL 服务端权威预填（免填 URL 字段，仅展示）；
          仅「自定义模型」需手动填写 BaseURL + API Key；API 格式三选一
       测试走 POST /model-configs/test（临时字段不落库）；保存走 POST /model-configs -->
  <Teleport to="body">
    <div v-if="visible" class="qad-mask" @click.self="close">
      <div class="qad-dialog">
        <div class="qad-head">
          <span>{{ step === 'provider' ? '添加模型' : pickedName }}</span>
          <button type="button" class="qad-close" aria-label="关闭" @click="close">
            <AppIcon name="x" :size="15" />
          </button>
        </div>

        <!-- 第 1 层：自定义模型独立卡片 + 服务商宫格（图二版式） -->
        <template v-if="step === 'provider'">
          <button type="button" class="qad-custom" @click="pickPreset(customPreset)">
            <span class="qad-custom-ic"><AppIcon name="plug" :size="16" /></span>
            <span class="qad-custom-txt">
              <span class="qad-custom-name">自定义模型</span>
              <span class="qad-custom-desc">任意 OpenAI / Anthropic 兼容接口，需填写请求地址</span>
            </span>
            <AppIcon name="arrow-right" :size="13" class="qad-arrow" />
          </button>
          <div class="qad-grid">
            <button
              v-for="p in builtinPresets" :key="p.key" type="button"
              class="qad-card" @click="pickPreset(p)"
            >
              <span class="qad-card-ic" :style="{ background: p.color }">{{ providerBadge(p) }}</span>
              <span class="qad-card-name">{{ p.name }}</span>
              <AppIcon name="arrow-right" :size="13" class="qad-arrow" />
            </button>
          </div>
        </template>

        <!-- 第 2 层：表单 -->
        <template v-else>
          <div class="qad-back">
            <button type="button" class="qad-back-btn" @click="step = 'provider'">
              <AppIcon name="chevron-down" :size="12" class="qad-back-ic" />
              返回服务商列表
            </button>
          </div>
          <div class="qad-form">
            <!-- 内置服务商：BaseURL 服务端权威预填，仅展示（协议规则：用户免填 URL） -->
            <div v-if="!isCustom" class="qad-field">
              <span>请求地址 <em class="qad-hint">已自动使用 {{ pickedName }} 官方接入点</em></span>
              <div class="qad-preset-url">{{ form.base_url }}</div>
            </div>
            <!-- 自定义模型：BaseURL 必填 -->
            <label v-else class="qad-field">
              <span>请求地址 * <em class="qad-hint">OpenAI / Anthropic 兼容地址</em></span>
              <input v-model.trim="form.base_url" placeholder="https://your-gateway.example.com/v1" />
            </label>
            <label class="qad-field">
              <span>模型 ID * <em class="qad-hint">服务商提供的模型标识</em></span>
              <input v-model.trim="form.model_name" placeholder="如 deepseek-chat" />
            </label>
            <label class="qad-field">
              <span>显示名称 <em class="qad-hint">留空默认取模型 ID</em></span>
              <input v-model.trim="form.name" placeholder="如 DeepSeek 对话" />
            </label>
            <!-- API 格式：内置服务商按预设固定展示；自定义模型三选一必填 -->
            <div v-if="!isCustom" class="qad-field">
              <span>API 格式</span>
              <div class="qad-preset-url">{{ apiFormatLabel(picked?.api_format || 'openai-chat') }}</div>
            </div>
            <label v-else class="qad-field">
              <span>API 格式 *</span>
              <select v-model="form.api_format" class="qad-select">
                <option v-for="f in API_FORMATS" :key="f.key" :value="f.key">{{ f.label }}</option>
              </select>
            </label>
            <label class="qad-field">
              <span>API 密钥 * <em class="qad-hint">{{ isCustom ? '自定义服务商必填' : '服务商控制台获取' }}</em></span>
              <input v-model="form.api_key" type="password" placeholder="sk-…" autocomplete="new-password" />
            </label>
            <div v-if="testResult" class="qad-test-result" :class="{ 'is-err': !testResult.ok }">
              {{ testResult.text }}
            </div>
            <div class="qad-foot">
              <button type="button" class="qad-btn" :disabled="testing" @click="testConn">
                {{ testing ? '测试中…' : '测试连接' }}
              </button>
              <button type="button" class="qad-btn is-primary" :disabled="saving" @click="save">
                {{ saving ? '保存中…' : '保存并使用' }}
              </button>
            </div>
          </div>
        </template>
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import api from '../api/client'
import AppIcon from './AppIcon.vue'
import { API_FORMATS, PROVIDER_PRESETS, providerBadge, type ProviderPreset } from '../constants/modelProviders'

const props = defineProps<{ visible: boolean }>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'saved', cfg: any): void }>()

// v1.47.0：服务商全集（与后端 PROVIDER_PRESETS 对齐）——
// 「自定义模型」独立卡片置顶，其余 17 家进两列宫格
const customPreset = PROVIDER_PRESETS.find((p) => p.is_custom)!
const builtinPresets = PROVIDER_PRESETS.filter((p) => !p.is_custom)

const step = ref<'provider' | 'form'>('provider')
const picked = ref<ProviderPreset | null>(null)
const form = reactive({ name: '', base_url: '', model_name: '', api_key: '', api_format: 'openai-chat' })

const isCustom = computed(() => !!picked.value?.is_custom)
const pickedName = computed(() => picked.value?.name || '添加模型')

watch(() => props.visible, (v) => {
  if (v) {
    step.value = 'provider'
    picked.value = null
    Object.assign(form, { name: '', base_url: '', model_name: '', api_key: '', api_format: 'openai-chat' })
    testResult.value = null
  }
})

function apiFormatLabel(key: string) {
  return API_FORMATS.find((f) => f.key === key)?.label || key
}

function pickPreset(p: ProviderPreset) {
  picked.value = p
  Object.assign(form, {
    name: '',
    base_url: p.base_url,           // 内置服务商：自动预填官方接入点
    model_name: '',
    api_key: '',
    api_format: p.api_format,       // 内置服务商：按预设协议格式
  })
  step.value = 'form'
}

function close() {
  emit('close')
}

// 连通性测试：按所选协议真实调一次；config_id=null → 纯临时字段，不落库
const testing = ref(false)
const testResult = ref<{ ok: boolean; text: string } | null>(null)

async function testConn() {
  if (isCustom.value && !form.base_url) {
    ElMessage.warning('请先填写请求地址')
    return
  }
  if (!form.model_name) {
    ElMessage.warning('请先填写模型 ID')
    return
  }
  testing.value = true
  testResult.value = null
  try {
    const { data } = await api.post('/model-configs/test', {
      // 内置服务商 base_url 可不传，后端按 provider 白名单预填
      base_url: isCustom.value ? form.base_url : '',
      model_name: form.model_name,
      api_key: form.api_key || '',
      config_id: null,
      provider: picked.value?.key || 'custom',
      api_format: form.api_format,
    })
    testResult.value = {
      ok: true,
      text: `连接成功 · ${data.latency_ms}ms · 模型回复「${data.reply}」`
        + (data.hint ? ` · ${data.hint}` : ''),
    }
    if (data.base_url && data.base_url !== form.base_url) {
      form.base_url = data.base_url
    }
  } catch (e: any) {
    const raw = String(e?.response?.data?.detail || e?.message || '未知错误')
    const detail = raw.replace(/^连接失败：/, '')
    testResult.value = { ok: false, text: `连接失败：${detail}` }
  } finally {
    testing.value = false
  }
}

async function save() {
  const f = form
  if (isCustom.value && !f.base_url) {
    ElMessage.warning('请求地址必填（自定义模型）')
    return
  }
  if (!f.model_name) {
    ElMessage.warning('模型 ID 必填')
    return
  }
  if (isCustom.value && !f.api_key) {
    ElMessage.warning('自定义模型需填写 API 密钥')
    return
  }
  // 与 ModelsView 同口径预校验：拒「?」（编码损坏）+ http(s) 前缀
  if (String(f.name).includes('?') || String(f.model_name).includes('?')) {
    ElMessage.warning('显示名称 / 模型 ID 包含「?」，疑似编码损坏，请重新输入')
    return
  }
  if (isCustom.value && !/^https?:\/\//i.test(f.base_url)) {
    ElMessage.warning('请求地址必须以 http:// 或 https:// 开头')
    return
  }
  const payload = {
    name: f.name || f.model_name, // 显示名称留空 → 默认取模型 ID
    // 内置服务商 base_url 传空串，服务端按白名单权威预填（协议强约束）
    base_url: isCustom.value ? f.base_url : '',
    model_name: f.model_name,
    api_key: f.api_key || '',
    provider: picked.value?.key || 'custom',
    api_format: f.api_format,
  }
  saving.value = true
  try {
    const { data } = await api.post('/model-configs', payload)
    ElMessage.success(`已添加「${data.name}」，已为你选中`)
    emit('saved', data)
    close()
  } catch (e: any) {
    ElMessage.error(String(e?.response?.data?.detail || e?.message || '保存失败'))
  } finally {
    saving.value = false
  }
}

const saving = ref(false)
</script>

<style scoped>
.qad-mask {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.45);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 2100;
}
.qad-dialog {
  width: 440px;
  max-width: calc(100vw - 32px);
  max-height: 82vh;
  overflow-y: auto;
  background: var(--zhiku-card, #fff);
  border: 1px solid var(--zhiku-border, #e2e8f0);
  border-radius: var(--zhiku-radius-lg, 14px);
  box-shadow: var(--zhiku-shadow-1, 0 12px 32px rgba(15, 23, 42, 0.18));
  padding: 16px 18px 18px;
}
.qad-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-weight: 600;
  font-size: 14px;
  color: var(--zhiku-ink, #0f172a);
  margin-bottom: 12px;
}
.qad-close {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: var(--zhiku-ink-3, #94a3b8);
  cursor: pointer;
}
.qad-close:hover {
  background: var(--zhiku-surface-2, #f1f5f9);
  color: var(--zhiku-ink, #0f172a);
}
/* 顶部「自定义模型」独立卡片（图二版式） */
.qad-custom {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  text-align: left;
  padding: 12px;
  margin-bottom: 12px;
  border: 1px solid var(--zhiku-border, #e2e8f0);
  border-radius: 10px;
  background: var(--zhiku-card, #fff);
  cursor: pointer;
  transition: border-color 0.15s, box-shadow 0.15s;
}
.qad-custom:hover {
  border-color: var(--zhiku-brand-mid, #6366f1);
  box-shadow: 0 2px 8px rgba(99, 102, 241, 0.15);
}
.qad-custom-ic {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  flex-shrink: 0;
  border-radius: 8px;
  background: var(--zhiku-brand-wash, #eef2ff);
  color: var(--zhiku-brand-mid, #6366f1);
}
.qad-custom-txt {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.qad-custom-name {
  font-size: 13px;
  font-weight: 600;
  color: var(--zhiku-ink, #0f172a);
}
.qad-custom-desc {
  font-size: 11px;
  color: var(--zhiku-ink-3, #94a3b8);
}
/* 服务商两列宫格（图二版式：品牌字标 + 名称 + 右箭头） */
.qad-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 8px;
}
.qad-card {
  display: flex;
  align-items: center;
  gap: 9px;
  text-align: left;
  padding: 9px 10px;
  border: 1px solid var(--zhiku-border, #e2e8f0);
  border-radius: 10px;
  background: var(--zhiku-card, #fff);
  cursor: pointer;
  transition: border-color 0.15s, box-shadow 0.15s;
}
.qad-card:hover {
  border-color: var(--zhiku-brand-mid, #6366f1);
  box-shadow: 0 2px 8px rgba(99, 102, 241, 0.15);
}
.qad-card-ic {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  flex-shrink: 0;
  border-radius: 7px;
  font-size: 12px;
  font-weight: 700;
  color: #fff;
}
.qad-card-name {
  min-width: 0;
  flex: 1;
  font-size: 12.5px;
  font-weight: 500;
  color: var(--zhiku-ink, #0f172a);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.qad-arrow {
  flex-shrink: 0;
  color: var(--zhiku-ink-3, #cbd5e1);
}
.qad-card:hover .qad-arrow,
.qad-custom:hover .qad-arrow {
  color: var(--zhiku-brand-mid, #6366f1);
}
.qad-back {
  margin-bottom: 10px;
}
.qad-back-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: none;
  background: transparent;
  padding: 2px 4px;
  font-family: inherit;
  font-size: 12px;
  color: var(--zhiku-ink-2, #475569);
  cursor: pointer;
}
.qad-back-btn:hover {
  color: var(--zhiku-brand-mid, #6366f1);
}
.qad-back-ic {
  transform: rotate(90deg);
}
.qad-form {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.qad-field {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
  color: var(--zhiku-ink-2, #475569);
}
.qad-hint {
  font-style: normal;
  color: var(--zhiku-ink-3, #94a3b8);
  font-size: 11px;
}
.qad-field input,
.qad-select {
  border: 1px solid var(--zhiku-border, #e2e8f0);
  border-radius: 8px;
  padding: 8px 10px;
  font-size: 13px;
  font-family: inherit;
  color: var(--zhiku-ink, #0f172a);
  background: var(--zhiku-card, #fff);
  outline: none;
}
.qad-field input:focus,
.qad-select:focus {
  border-color: var(--zhiku-brand-mid, #6366f1);
}
/* 内置服务商预填值展示（只读，服务端权威） */
.qad-preset-url {
  border: 1px dashed var(--zhiku-border, #e2e8f0);
  border-radius: 8px;
  padding: 8px 10px;
  font-family: var(--zhiku-font-mono, ui-monospace, monospace);
  font-size: 12px;
  color: var(--zhiku-ink-2, #475569);
  background: var(--zhiku-surface-2, #f8fafc);
  word-break: break-all;
}
.qad-test-result {
  font-size: 12px;
  border-radius: 8px;
  padding: 8px 10px;
  background: var(--zhiku-brand-wash, #eef2ff);
  color: var(--zhiku-brand-mid, #4338ca);
  word-break: break-all;
}
.qad-test-result.is-err {
  background: #fef2f2;
  color: #b91c1c;
}
.qad-foot {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
.qad-btn {
  border: 1px solid var(--zhiku-border, #e2e8f0);
  border-radius: 8px;
  padding: 6px 12px;
  font-size: 12px;
  background: var(--zhiku-card, #fff);
  color: var(--zhiku-ink, #0f172a);
  cursor: pointer;
}
.qad-btn:hover {
  background: var(--zhiku-surface-2, #f8fafc);
}
.qad-btn.is-primary {
  background: var(--zhiku-brand-mid, #6366f1);
  border-color: var(--zhiku-brand-mid, #6366f1);
  color: #fff;
}
.qad-btn.is-primary:hover {
  filter: brightness(1.05);
}
.qad-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}
</style>
