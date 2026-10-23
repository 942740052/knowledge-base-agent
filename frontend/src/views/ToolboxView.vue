<template>
  <!-- 工具箱 v1.6：与设计稿 page-toolbox 同源——MCP 服务与本地工具注册状态
       数据来自 GET /api/tools（读 tools.py 注册表 + config.tools_enabled / mcp_command） -->
  <div class="tbv-root">
    <PageHeader icon="wrench" title="工具箱" sub="MCP 服务与本地工具的注册状态一览" />

    <div class="tbv-tabs">
      <button
        v-for="t in tabs" :key="t.key"
        type="button" class="tbv-tab" :class="{ 'is-on': tab === t.key }"
        @click="tab = t.key"
      >{{ t.label }}</button>
    </div>

    <!-- MCP 服务 / 本地工具 -->
    <div v-if="tab === 'mcp'" class="tbv-list">
      <div v-if="!toolGroups.length" class="tbv-empty">工具注册表为空</div>
      <div v-for="g in toolGroups" :key="g.key" class="tbv-card">
        <div class="tbv-card-top">
          <div class="tbv-badge" aria-hidden="true"><AppIcon :name="g.key === 'mcp' ? 'plug' : 'zap'" :size="16" /></div>
          <div class="tbv-name">{{ g.name }}</div>
          <span class="tbv-state" :class="g.enabled ? 'on' : 'off'">{{ g.enabled ? '已启用' : '未启用' }}</span>
        </div>
        <p class="tbv-desc">{{ g.desc }}</p>
        <div class="tbv-tools">
          <span v-for="t in g.tools" :key="t.name" class="tbv-tool" :title="t.desc">
            <AppIcon name="wrench" :size="11" />{{ t.name }}
          </span>
          <span v-if="!g.tools.length" class="tbv-tool-none">未装载工具</span>
        </div>
      </div>
    </div>

    <!-- 技能管理（v1.8.2）：与后端 agent/skills.py 同源，智能体配置面板可勾选 -->
    <div v-else class="tbv-list">
      <div v-if="!skillGroups.length" class="tbv-empty">暂无技能模块</div>
      <div v-for="g in skillGroups" :key="g.key" class="tbv-card">
        <div class="tbv-card-top">
          <div class="tbv-badge" aria-hidden="true"><AppIcon name="zap" :size="16" /></div>
          <div class="tbv-name">{{ g.name }}</div>
          <span class="tbv-state" :class="g.enabled ? 'on' : 'off'">{{ g.enabled ? '已启用' : '未启用' }}</span>
        </div>
        <p class="tbv-desc">{{ g.desc }}</p>
        <div class="tbv-tools">
          <span v-for="t in g.tools" :key="t.name" class="tbv-tool" :title="t.desc">
            <AppIcon name="wrench" :size="11" />{{ t.name }}
          </span>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import api from '../api/client'
import AppIcon from '../components/AppIcon.vue'
import PageHeader from '../components/PageHeader.vue'

interface ToolGroup {
  key: string
  name: string
  desc: string
  enabled: boolean
  tools: Array<{ name: string; desc: string }>
}

const tabs = [
  { key: 'mcp', label: 'MCP 服务' },
  { key: 'skills', label: '技能管理' },
]
const tab = ref('mcp')
const groups = ref<ToolGroup[]>([])
// 技能组由 /api/tools 一并下发（v1.8.2 与 agent/skills.py 同源）
const toolGroups = computed(() => groups.value.filter((g) => g.key !== 'skills'))
const skillGroups = computed(() => groups.value.filter((g) => g.key === 'skills'))

onMounted(async () => {
  try {
    const { data } = await api.get('/tools')
    groups.value = data.groups
  } catch {
    /* 错误已由 client.ts 拦截器统一提示 */
  }
})
</script>

<style scoped>
.tbv-root { display: flex; flex-direction: column; padding: 0 28px 28px; }
.tbv-tabs {
  display: flex; gap: 6px;
  padding: 0 0 16px;
}
.tbv-tab {
  border: 1px solid var(--zhiku-border); background: var(--zhiku-card);
  border-radius: 999px; padding: 5px 13px;
  font-family: inherit; font-size: 12.5px; color: var(--zhiku-ink-2);
  cursor: pointer; transition: all .15s ease;
}
.tbv-tab:hover { background: var(--zhiku-surface-2); }
.tbv-tab.is-on { background: var(--zhiku-brand-wash); border-color: transparent; color: var(--zhiku-brand-mid); font-weight: 600; }

.tbv-list {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: 14px;
}
.tbv-card {
  display: flex; flex-direction: column; gap: 10px;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  padding: 16px;
}
.tbv-card-top { display: flex; align-items: center; gap: 10px; }
.tbv-badge {
  width: 32px; height: 32px; flex-shrink: 0;
  border-radius: var(--zhiku-radius-md);
  background: var(--zhiku-brand-wash);
  color: var(--zhiku-brand-mid);
  display: flex; align-items: center; justify-content: center;
}
.tbv-name { font-size: 14.5px; font-weight: 600; color: var(--zhiku-ink); flex: 1; }
.tbv-state {
  font-family: var(--zhiku-font-mono); font-size: 10px; letter-spacing: .04em;
  border-radius: 999px; padding: 2px 8px;
}
.tbv-state.on { color: var(--zhiku-state-success); background: rgba(5, 150, 105, .10); }
.tbv-state.off { color: var(--zhiku-ink-3); background: var(--zhiku-surface-2); }
.tbv-desc { margin: 0; font-size: 13px; line-height: 1.65; color: var(--zhiku-ink-2); }
.tbv-tools { display: flex; flex-wrap: wrap; gap: 6px; }
.tbv-tool {
  display: inline-flex; align-items: center; gap: 4px;
  font-family: var(--zhiku-font-mono); font-size: 11px;
  color: var(--zhiku-ink-2);
  border: 1px solid var(--zhiku-border);
  border-radius: 999px;
  padding: 2.5px 9px;
  max-width: 100%;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.tbv-tool :deep(svg) { color: var(--zhiku-ink-3); }
.tbv-tool-none { font-size: 11.5px; color: var(--zhiku-ink-3); }

.tbv-empty {
  margin: 40px 0;
  border: 1px dashed var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  padding: 40px 20px;
  text-align: center;
  font-size: 13px;
  color: var(--zhiku-ink-3);
}
</style>
