<template>
  <!-- 模型目录 v1.7 Stage3（对齐 WeKnora 模型设置）：只读展示当前生效的
       对话 / 向量 / 重排模型与检索参数；修改配置走 .env + 重启（无热更新） -->
  <div class="models-page">
    <PageHeader icon="cpu" title="模型目录" sub="当前生效的模型配置与检索参数（只读）">
      <template #actions>
        <span v-if="cat?.offline" class="md-offline-badge">
          <AppIcon name="alert-circle" :size="13" />
          离线演示模式
        </span>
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
    </div>

    <div class="md-note">
      修改模型请在项目根目录 <code>.env</code> 中配置后重启服务（DEEPSEEK_API_KEY /
      SILICONFLOW_API_KEY 等），本页不做热更新。
    </div>

    <div v-if="!cat" class="md-empty">加载中…</div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import api from '../api/client'
import AppIcon from '../components/AppIcon.vue'
import PageHeader from '../components/PageHeader.vue'

const cat = ref<any>(null)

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

onMounted(async () => {
  const { data } = await api.get('/models')
  cat.value = data
})
</script>

<style scoped>
.models-page {
  max-width: 960px;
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
</style>
