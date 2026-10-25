<template>
  <!-- 新手引导 v1.15：对齐 WeKnora Onboarding——居中白卡 + 步骤点 + 下一步/跳过，localStorage 标记 -->
  <div v-if="visible" class="ob-mask" role="dialog" aria-modal="true" aria-label="新手引导">
    <div class="ob-card">
      <div class="ob-progress">
        <span
          v-for="i in STEPS.length" :key="i"
          class="ob-dot" :class="{ on: i <= step + 1 }"
        ></span>
        <span class="ob-step-no">{{ step + 1 }} / {{ STEPS.length }}</span>
        <button type="button" class="ob-close" aria-label="关闭引导" @click="finish">×</button>
      </div>
      <div class="ob-icon"><AppIcon :name="STEPS[step].icon" :size="26" /></div>
      <h2 class="ob-title">{{ STEPS[step].title }}</h2>
      <p class="ob-desc">{{ STEPS[step].desc }}</p>
      <div class="ob-bar">
        <button type="button" class="ob-skip" @click="finish">跳过引导</button>
        <div class="ob-bar-actions">
          <button v-if="step > 0" type="button" class="ob-btn" @click="step--">上一步</button>
          <button type="button" class="ob-btn is-primary" @click="next">
            {{ step === STEPS.length - 1 ? '开始使用' : '下一步' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import AppIcon from './AppIcon.vue'

const DONE_KEY = 'zhiku_onboarding_done_v1'

const STEPS = [
  { icon: 'sparkles', title: '欢迎使用知库',
    desc: '基于企业知识库的智能问答系统：回答附 [n] 引用，全程可溯源，支持 RAG 问答与 ReAct 智能体。' },
  { icon: 'library', title: '知识库：上传与管理',
    desc: '管理员在「文档管理」上传 PDF / Word / Markdown 文档，系统自动切分、向量化并支持切片编辑与问题增强。' },
  { icon: 'message-square', title: '对话提问',
    desc: '输入 @ 限定检索范围，可上传附件提问；回答引用可点击查看切片原文，还支持联网检索与 MCP 工具。' },
  { icon: 'settings', title: '管理配置',
    desc: '「智能体」自定义对话行为；「集成中心」接入 MCP 服务与搜索提供商；「自动化」定时执行任务并推送通知。' },
]

const visible = ref(false)
const step = ref(0)

onMounted(() => {
  try {
    if (!localStorage.getItem(DONE_KEY)) visible.value = true
  } catch {
    /* localStorage 不可用则不弹 */
  }
})

function next() {
  if (step.value < STEPS.length - 1) step.value++
  else finish()
}

function finish() {
  visible.value = false
  try { localStorage.setItem(DONE_KEY, '1') } catch { /* 忽略 */ }
}
</script>

<style scoped>
.ob-mask {
  position: fixed; inset: 0; z-index: 4000;
  background: rgba(20, 26, 23, .45);
  display: flex; align-items: center; justify-content: center;
}
.ob-card {
  width: 420px; max-width: calc(100vw - 48px);
  background: var(--zhiku-card);
  border-radius: 14px;
  box-shadow: 0 24px 64px -24px rgba(0, 0, 0, .4);
  padding: 16px 22px 20px;
}
.ob-progress { display: flex; align-items: center; gap: 5px; margin-bottom: 14px; }
.ob-dot { width: 14px; height: 4px; border-radius: 999px; background: var(--zhiku-border); }
.ob-dot.on { background: var(--zhiku-primary); }
.ob-step-no {
  margin-left: auto; font-family: var(--zhiku-font-mono);
  font-size: 10.5px; color: var(--zhiku-ink-3); margin-right: 8px;
}
.ob-close {
  border: none; background: transparent; font-size: 16px;
  color: var(--zhiku-ink-3); cursor: pointer; line-height: 1; padding: 2px 4px;
}
.ob-close:hover { color: var(--zhiku-ink); }
.ob-icon {
  width: 52px; height: 52px; border-radius: 12px;
  background: var(--zhiku-brand-wash); color: var(--zhiku-brand-mid);
  display: inline-flex; align-items: center; justify-content: center;
  margin-bottom: 12px;
}
.ob-title { margin: 0 0 8px; font-size: 19px; font-weight: 700; color: var(--zhiku-ink); }
.ob-desc { margin: 0 0 20px; font-size: 13px; line-height: 1.7; color: var(--zhiku-ink-2); }
.ob-bar { display: flex; align-items: center; justify-content: space-between; }
.ob-skip {
  border: none; background: transparent; font-family: inherit;
  font-size: 12.5px; color: var(--zhiku-ink-3); cursor: pointer;
}
.ob-skip:hover { color: var(--zhiku-ink-2); text-decoration: underline; }
.ob-bar-actions { display: flex; gap: 8px; }
.ob-btn {
  border: 1px solid var(--zhiku-border); background: var(--zhiku-card);
  border-radius: 8px; padding: 8px 16px; font-family: inherit;
  font-size: 12.5px; color: var(--zhiku-ink-2); cursor: pointer;
}
.ob-btn.is-primary {
  background: var(--zhiku-primary); border-color: var(--zhiku-primary);
  color: var(--zhiku-primary-foreground); font-weight: 600;
}
.ob-btn.is-primary:hover { background: var(--zhiku-brand-deep); }
</style>
