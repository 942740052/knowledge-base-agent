<template>
  <!-- 智能体 v1.6：与设计稿 page-agents 同源——预设智能体卡片栅格，点击带开场白进入问答
       预设配置为前端常量（不落库，LLD v1.6 §：agent presets） -->
  <div class="agv-root">
    <PageHeader icon="bot" title="智能体" sub="面向常见场景的预设智能体，一键以对应开场白开始对话" />

    <div class="agv-grid">
      <button
        v-for="a in agents" :key="a.key"
        type="button" class="agv-card" @click="start(a)"
      >
        <div class="agv-top">
          <div class="agv-badge" aria-hidden="true"><AppIcon :name="a.icon" :size="18" /></div>
          <div class="agv-name">{{ a.name }}</div>
        </div>
        <p class="agv-desc">{{ a.desc }}</p>
        <div class="agv-caps">
          <span v-for="c in a.caps" :key="c.label" class="agv-cap">
            <AppIcon :name="c.icon" :size="11" />{{ c.label }}
          </span>
        </div>
        <div class="agv-cta">
          <span>开始对话</span>
          <AppIcon name="arrow-up-right" :size="13" />
        </div>
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { useRouter } from 'vue-router'
import AppIcon from '../components/AppIcon.vue'
import PageHeader from '../components/PageHeader.vue'

const router = useRouter()

interface AgentPreset {
  key: string
  icon: string
  name: string
  desc: string
  caps: Array<{ icon: string; label: string }>
  starter: string
}

// 预设智能体（v1.6）：仅配置开场白与展示信息；问答链路复用现有 /api/chat
const agents: AgentPreset[] = [
  {
    key: 'quick', icon: 'zap', name: '快速问答',
    desc: '直连知识库检索，秒级返回带引用的回答，适合事实型问题。',
    caps: [{ icon: 'search', label: '检索' }, { icon: 'quote', label: '引用' }],
    starter: '',
  },
  {
    key: 'deep', icon: 'brain', name: '深度推理',
    desc: '多步规划与反思的 Agentic 流程，适合需要拆解分析的复杂问题。',
    caps: [{ icon: 'search', label: '检索' }, { icon: 'quote', label: '引用' }, { icon: 'wrench', label: '工具' }],
    starter: '请分步骤推理：',
  },
  {
    key: 'kb', icon: 'library', name: '知识库问答',
    desc: '锁定知识库范围作答，严格基于库内文档，超出范围明确拒答。',
    caps: [{ icon: 'search', label: '检索' }, { icon: 'quote', label: '引用' }],
    starter: '知识库里关于什么内容比较全？',
  },
  {
    key: 'data', icon: 'bar-chart-3', name: '数据分析师',
    desc: '面向结构化数据的查询与统计，联动工具完成取数与解读。',
    caps: [{ icon: 'database', label: 'SQL' }, { icon: 'wrench', label: '工具' }],
    starter: '帮我查一下员工花名册里都有谁？',
  },
]

function start(a: AgentPreset) {
  router.push({ name: 'chat', query: { agent: a.key } })
}
</script>

<style scoped>
.agv-root { display: flex; flex-direction: column; padding: 0 28px 28px; }
.agv-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: 16px;
}
.agv-card {
  display: flex; flex-direction: column; gap: 10px;
  text-align: left;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  padding: 18px;
  font-family: inherit;
  cursor: pointer;
  transition: border-color .15s ease, box-shadow .15s ease, transform .15s ease;
}
.agv-card:hover {
  border-color: var(--zhiku-brand-mid);
  box-shadow: var(--zhiku-shadow-2);
  transform: translateY(-2px);
}
.agv-top { display: flex; align-items: center; gap: 11px; }
.agv-badge {
  width: 36px; height: 36px; flex-shrink: 0;
  border-radius: var(--zhiku-radius-md);
  background: var(--zhiku-brand-wash);
  color: var(--zhiku-brand-mid);
  display: flex; align-items: center; justify-content: center;
}
.agv-name { font-size: 15px; font-weight: 600; color: var(--zhiku-ink); }
.agv-desc { margin: 0; font-size: 13px; line-height: 1.65; color: var(--zhiku-ink-2); flex: 1; }
.agv-caps { display: flex; flex-wrap: wrap; gap: 6px; }
.agv-cap {
  display: inline-flex; align-items: center; gap: 4px;
  font-size: 11px; color: var(--zhiku-ink-3);
  border: 1px solid var(--zhiku-border);
  border-radius: 999px;
  padding: 2px 9px;
}
.agv-cta {
  display: inline-flex; align-items: center; gap: 4px;
  font-size: 12.5px; font-weight: 500;
  color: var(--zhiku-brand-mid);
}
</style>
