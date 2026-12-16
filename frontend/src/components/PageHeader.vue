<template>
  <!-- 统一页头 v1.6：图标徽标 + 大标题 + 灰描述 + 右操作区（与设计稿各页页头同源） -->
  <header class="pg-head">
    <div class="pg-left">
      <div class="pg-badge" aria-hidden="true"><AppIcon :name="icon" :size="18" /></div>
      <div class="pg-col">
        <h1 class="pg-title">{{ title }}</h1>
        <p v-if="sub" class="pg-sub">{{ sub }}</p>
      </div>
    </div>
    <div v-if="$slots.actions" class="pg-actions">
      <slot name="actions" />
    </div>
  </header>
</template>

<script setup lang="ts">
import AppIcon from './AppIcon.vue'

defineProps<{ icon: string; title: string; sub?: string }>()
</script>

<style scoped>
.pg-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px 16px;
  padding: 24px 0 18px;
}
.pg-left { display: flex; align-items: center; gap: 12px; min-width: 0; }
.pg-badge {
  width: 38px; height: 38px; flex-shrink: 0;
  border-radius: var(--zhiku-radius-md);
  background: var(--zhiku-brand-wash);
  color: var(--zhiku-brand-mid);
  display: flex; align-items: center; justify-content: center;
}
.pg-col { min-width: 0; }
.pg-title { margin: 0; font-size: 20px; font-weight: 600; letter-spacing: -.01em; line-height: 1.3; }
.pg-sub { margin: 2px 0 0; font-size: 13px; color: var(--zhiku-muted-foreground); }
.pg-actions { max-width: 100%; min-width: 0; display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }
</style>
