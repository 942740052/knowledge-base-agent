<template>
  <!-- 知识库空间 v1.5：与设计稿 page-admin-spaces 同源（空间卡栅格） -->
  <div class="sp-page">
    <header class="sp-header">
      <div class="sp-header-left">
        <p class="sp-crumb">管理区 / 空间</p>
        <h1 class="sp-title">知识库空间</h1>
        <p class="sp-subtitle">按业务域隔离文档与检索范围</p>
      </div>
    </header>

    <div class="sp-grid">
      <article v-for="sp in spaces" :key="sp.name" class="sp-card">
        <div class="sp-card-top">
          <div class="sp-card-title">
            <AppIcon name="folder-open" :size="18" class="sp-card-ic" />
            <h2 class="sp-card-name" :title="sp.name">{{ sp.name }}</h2>
          </div>
          <span v-if="sp.is_default" class="sp-badge-default">默认</span>
        </div>
        <p class="sp-card-desc">向量持久化集合，问答检索在该空间内进行</p>
        <div class="sp-card-foot">
          <span class="sp-threshold">{{ sp.is_default ? '默认检索空间' : '非活跃空间' }}</span>
          <router-link to="/admin/docs" class="sp-link">查看文档</router-link>
        </div>
      </article>
    </div>
    <div v-if="!spaces.length" class="sp-empty">暂无空间</div>

    <p class="sp-note">空间在检索时按用户可见范围过滤；当前版本问答始终在默认空间内进行</p>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import api from '../../api/client'
import AppIcon from '../../components/AppIcon.vue'

const spaces = ref<any[]>([])
onMounted(async () => {
  const { data } = await api.get('/admin/spaces')
  spaces.value = data
})
</script>

<style scoped>
/* ---- 页面：知识库空间 ---- */
.sp-page {
  max-width: 1120px;
  margin: 0 auto;
  font-variant-numeric: tabular-nums;
}
.sp-header {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 24px;
}
.sp-crumb {
  margin: 0;
  font-family: var(--zhiku-font-mono);
  font-size: 11px;
  letter-spacing: 0.5px;
  color: var(--zhiku-ink-3);
}
.sp-title {
  margin: 8px 0 0;
  font-size: 20px;
  font-weight: 600;
  line-height: 1.3;
  color: var(--zhiku-ink);
}
.sp-subtitle {
  margin: 6px 0 0;
  font-size: 13px;
  line-height: 1.5;
  color: var(--zhiku-ink-2);
}

.sp-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: 20px;
}
.sp-card {
  display: flex;
  flex-direction: column;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  padding: 20px;
  transition: border-color 0.15s ease;
}
.sp-card:hover { border-color: var(--zhiku-primary); }
.sp-card-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.sp-card-title {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.sp-card-ic { width: 18px; height: 18px; color: var(--zhiku-ink-2); flex-shrink: 0; }
.sp-card-name {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  color: var(--zhiku-ink);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.sp-badge-default {
  flex-shrink: 0;
  font-family: var(--zhiku-font-mono);
  font-size: 10px;
  line-height: 1;
  color: var(--zhiku-ink-2);
  background: var(--zhiku-surface-2);
  border: 1px solid var(--zhiku-border);
  border-radius: 999px;
  padding: 2px 8px;
}
.sp-card-desc {
  margin: 10px 0 14px;
  font-size: 12px;
  line-height: 1.6;
  color: var(--zhiku-ink-2);
}
.sp-card-foot {
  margin-top: auto;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  border-top: 1px solid var(--zhiku-border);
  padding-top: 12px;
}
.sp-threshold {
  font-family: var(--zhiku-font-mono);
  font-size: 11px;
  color: var(--zhiku-ink-3);
}
.sp-link {
  font-size: 12px;
  color: var(--zhiku-brand-mid);
  text-decoration: none;
  flex-shrink: 0;
}
.sp-link:hover { text-decoration: underline; }
.sp-empty {
  padding: 40px;
  text-align: center;
  font-size: 13px;
  color: var(--zhiku-ink-3);
  background: var(--zhiku-card);
  border: 1px dashed var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
}
.sp-note {
  margin: 20px 0 0;
  font-family: var(--zhiku-font-mono);
  font-size: 11px;
  line-height: 1.6;
  color: var(--zhiku-ink-3);
}
</style>
