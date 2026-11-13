<template>
  <!-- v1.44.0 对话页快速添加模型（对齐 Trae 参照）：两层单弹窗——
       ① 服务商卡片网格（预设自动填充 base_url / 模型 ID）
       ② 自定义表单（base_url + 模型 ID + 显示名称 + API 密钥 + 连通性测试）
       测试走 POST /model-configs/test（临时字段不落库）；保存走 POST /model-configs -->
  <Teleport to="body">
    <div v-if="visible" class="qad-mask" @click.self="close">
      <div class="qad-dialog">
        <div class="qad-head">
          <span>{{ step === 'provider' ? '添加模型' : '自定义模型' }}</span>
          <button type="button" class="qad-btn" @click="close">关闭</button>
        </div>

        <!-- 第 1 层：服务商卡片网格 -->
        <div v-if="step === 'provider'" class="qad-grid">
          <button
            v-for="p in presets" :key="p.key" type="button"
            class="qad-card" @click="pickPreset(p)"
          >
            <span class="qad-card-ic"><AppIcon :name="p.icon" :size="16" /></span>
            <span class="qad-card-name">{{ p.name }}</span>
            <span class="qad-card-desc">{{ p.desc }}</span>
          </button>
        </div>
        <div v-else class="qad-back">
          <button type="button" class="qad-btn" @click="step = 'provider'">← 返回</button>
        </div>

        <!-- 第 2 层：表单 -->
        <div v-if="step === 'form'" class="qad-form">
          <label class="qad-field">
            <span>请求地址 * <em class="qad-hint">OpenAI 兼容地址</em></span>
            <input v-model.trim="form.base_url" placeholder="https://api.deepseek.com" />
          </label>
          <label class="qad-field">
            <span>模型 ID * <em class="qad-hint">服务商提供的模型标识</em></span>
            <input v-model.trim="form.model_name" placeholder="如 deepseek-chat" />
          </label>
          <label class="qad-field">
            <span>显示名称 <em class="qad-hint">留空默认取模型 ID</em></span>
            <input v-model.trim="form.name" placeholder="如 DeepSeek 对话" />
          </label>
          <label class="qad-field">
            <span>API 密钥 <em class="qad-hint">选填，未填时后端回落 .env 配置</em></span>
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
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import api from '../api/client'
import AppIcon from './AppIcon.vue'

const props = defineProps<{ visible: boolean }>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'saved', cfg: any): void }>()

// 预设服务商（前端常量，不入库）：选中即预填表单，均可再编辑
const presets = [
  { key: 'deepseek', name: 'DeepSeek', desc: '官方 API · deepseek-chat', icon: 'message-square',
    base_url: 'https://api.deepseek.com', model_name: 'deepseek-chat', provider: 'deepseek' },
  { key: 'siliconflow', name: '硅基流动', desc: '聚合平台 · DeepSeek-V3 等', icon: 'layers',
    base_url: 'https://api.siliconflow.cn/v1', model_name: 'deepseek-ai/DeepSeek-V3', provider: 'siliconflow' },
  { key: 'custom', name: '自定义模型', desc: '任意 OpenAI 兼容接口', icon: 'plug',
    base_url: '', model_name: '', provider: 'openai-compatible' },
] as const

const step = ref<'provider' | 'form'>('provider')
const provider = ref('')
const form = reactive({ name: '', base_url: '', model_name: '', api_key: '' })

watch(() => props.visible, (v) => {
  if (v) {
    step.value = 'provider'
    provider.value = ''
    Object.assign(form, { name: '', base_url: '', model_name: '', api_key: '' })
    testResult.value = null
  }
})

function pickPreset(p: (typeof presets)[number]) {
  provider.value = p.provider
  form.name = ''
  form.base_url = p.base_url
  form.model_name = p.model_name
  form.api_key = ''
  step.value = 'form'
}

function close() {
  emit('close')
}

// 连通性测试：真实调一次 /chat/completions；config_id=null → 纯临时字段，不落库
const testing = ref(false)
const testResult = ref<{ ok: boolean; text: string } | null>(null)

async function testConn() {
  if (!form.base_url || !form.model_name) {
    ElMessage.warning('请先填写请求地址与模型 ID')
    return
  }
  testing.value = true
  testResult.value = null
  try {
    const { data } = await api.post('/model-configs/test', {
      base_url: form.base_url,
      model_name: form.model_name,
      api_key: form.api_key || '',
      config_id: null,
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
  if (!f.base_url || !f.model_name) {
    ElMessage.warning('请求地址 / 模型 ID 均必填')
    return
  }
  // 与 ModelsView 同口径预校验：拒「?」（编码损坏）+ http(s) 前缀
  if (String(f.name).includes('?') || String(f.model_name).includes('?')) {
    ElMessage.warning('显示名称 / 模型 ID 包含「?」，疑似编码损坏，请重新输入')
    return
  }
  if (!/^https?:\/\//i.test(f.base_url)) {
    ElMessage.warning('请求地址必须以 http:// 或 https:// 开头')
    return
  }
  const payload = {
    name: f.name || f.model_name, // 显示名称留空 → 默认取模型 ID
    base_url: f.base_url,
    model_name: f.model_name,
    api_key: f.api_key || '',
    provider: provider.value || 'openai-compatible',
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
  width: 420px;
  max-width: calc(100vw - 32px);
  max-height: 80vh;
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
  color: var(--zhiku-ink, #0f172a);
  margin-bottom: 12px;
}
.qad-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 10px;
}
.qad-card {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
  text-align: left;
  padding: 12px;
  border: 1px solid var(--zhiku-border, #e2e8f0);
  border-radius: 10px;
  background: var(--zhiku-surface-2, #f8fafc);
  cursor: pointer;
  transition: border-color 0.15s, box-shadow 0.15s;
}
.qad-card:hover {
  border-color: var(--zhiku-brand-mid, #6366f1);
  box-shadow: 0 2px 8px rgba(99, 102, 241, 0.18);
}
.qad-card-ic {
  color: var(--zhiku-brand-mid, #6366f1);
}
.qad-card-name {
  font-size: 13px;
  font-weight: 600;
  color: var(--zhiku-ink, #0f172a);
}
.qad-card-desc {
  font-size: 11px;
  color: var(--zhiku-ink-3, #94a3b8);
}
.qad-back {
  margin-bottom: 8px;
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
.qad-field input {
  border: 1px solid var(--zhiku-border, #e2e8f0);
  border-radius: 8px;
  padding: 8px 10px;
  font-size: 13px;
  color: var(--zhiku-ink, #0f172a);
  background: var(--zhiku-card, #fff);
  outline: none;
}
.qad-field input:focus {
  border-color: var(--zhiku-brand-mid, #6366f1);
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
