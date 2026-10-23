<template>
  <!-- 文件夹树（v1.7 Stage2，对齐 WeKnora 知识库目录形态）
       纯展示组件：选中态与增删改事件上抛，数据操作由父组件（DocsView）承担 -->
  <div class="ftree">
    <button
      type="button" class="ftree-item is-root" :class="{ 'is-active': modelValue === null }"
      @click="pick(null)"
    >
      <AppIcon name="database" :size="14" />
      <span class="ftree-name">全部文档</span>
      <span class="ftree-count">{{ total }}</span>
    </button>
    <template v-for="f in roots" :key="f.id">
      <div class="ftree-node">
        <button
          type="button" class="ftree-item" :class="{ 'is-active': modelValue === f.id }"
          @click="pick(f.id)"
        >
          <AppIcon name="folder" :size="14" />
          <span class="ftree-name" :title="f.name">{{ f.name }}</span>
          <span class="ftree-count">{{ f.doc_count }}</span>
        </button>
        <div class="ftree-acts" @click.stop>
          <button type="button" class="ftree-act" title="新建子文件夹" @click="$emit('create', f.id)">
            <AppIcon name="plus" :size="11" />
          </button>
          <button type="button" class="ftree-act" title="重命名" @click="$emit('rename', f)">
            <AppIcon name="pencil" :size="11" />
          </button>
          <button type="button" class="ftree-act" title="删除" @click="$emit('remove', f)">
            <AppIcon name="trash" :size="11" />
          </button>
        </div>
      </div>
      <!-- 子级（parent_id 树深度约束为 2，扁平渲染子层） -->
      <button
        v-for="c in childrenOf(f.id)" :key="c.id" type="button"
        class="ftree-item is-child" :class="{ 'is-active': modelValue === c.id }"
        @click="pick(c.id)"
      >
        <span class="ftree-indent"></span>
        <AppIcon name="folder" :size="13" />
        <span class="ftree-name" :title="c.name">{{ c.name }}</span>
        <span class="ftree-count">{{ c.doc_count }}</span>
      </button>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import AppIcon from './AppIcon.vue'

interface Folder {
  id: number
  name: string
  parent_id: number | null
  doc_count: number
}

const props = defineProps<{
  folders: Folder[]
  modelValue: number | null
  total: number
}>()

const emit = defineEmits<{
  (e: 'update:modelValue', v: number | null): void
  (e: 'create', parentId: number | null): void
  (e: 'rename', f: Folder): void
  (e: 'remove', f: Folder): void
}>()

const roots = computed(() => props.folders.filter((f) => f.parent_id == null))

function childrenOf(pid: number): Folder[] {
  return props.folders.filter((f) => f.parent_id === pid)
}

function pick(v: number | null) {
  emit('update:modelValue', v)
}
</script>

<style scoped>
.ftree { display: flex; flex-direction: column; gap: 1px; }
.ftree-node { display: flex; align-items: center; }
.ftree-item {
  flex: 1;
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  height: 32px;
  padding: 0 9px;
  border: none;
  background: transparent;
  border-radius: 7px;
  font-family: inherit;
  font-size: 12.5px;
  color: var(--zhiku-ink-2);
  cursor: pointer;
  text-align: left;
  transition: background-color .12s ease, color .12s ease;
}
.ftree-item:hover { background: var(--zhiku-surface-2); color: var(--zhiku-ink); }
.ftree-item.is-active {
  background: var(--zhiku-brand-wash);
  color: var(--zhiku-brand-mid);
  font-weight: 500;
}
.ftree-item.is-child { padding-left: 26px; }
.ftree-name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ftree-count {
  flex-shrink: 0;
  font-family: var(--zhiku-font-mono);
  font-size: 10px;
  color: var(--zhiku-ink-3);
}
.ftree-acts {
  display: none;
  align-items: center;
  gap: 2px;
  flex-shrink: 0;
}
.ftree-node:hover .ftree-acts { display: inline-flex; }
.ftree-act {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 20px;
  height: 20px;
  border: none;
  background: transparent;
  border-radius: 5px;
  color: var(--zhiku-ink-3);
  cursor: pointer;
}
.ftree-act:hover { background: var(--zhiku-card); color: var(--zhiku-brand-mid); }
</style>
