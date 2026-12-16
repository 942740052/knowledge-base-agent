<template>
  <Teleport to="body">
    <dialog ref="dialogEl" class="cpal" aria-label="命令面板" @click.self="close">
      <div class="cpal-panel">
        <div class="cpal-input-row">
          <AppIcon name="search" :size="15" class="cpal-search-ic" />
          <input
            v-model="query" class="cpal-input" type="text" autofocus
            aria-label="搜索页面或操作" placeholder="搜索页面或操作…"
            @keydown="onInputKey"
          >
          <button type="button" class="cpal-kbd cpal-close" @click="close">关闭</button>
        </div>
        <div ref="listEl" class="cpal-list">
          <button
            v-for="(command, index) in filtered" :key="command.name" type="button"
            class="cpal-item" :class="{ 'is-active': index === active }"
            @focus="active = index" @mouseenter="active = index" @click="execute(index)"
          >
            <AppIcon :name="command.icon" :size="15" class="cpal-item-ic" />
            <span class="cpal-item-label">{{ command.label }}</span>
          </button>
          <div v-if="!filtered.length" class="cpal-empty" role="status">没有匹配的命令</div>
        </div>
        <div class="cpal-foot">
          <span><kbd class="cpal-kbd">↑↓</kbd> 选择</span>
          <span><kbd class="cpal-kbd">↵</kbd> 打开</span>
          <span class="cpal-foot-tip"><kbd class="cpal-kbd">Esc</kbd> 关闭</span>
        </div>
      </div>
    </dialog>
  </Teleport>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter, type RouteLocationRaw } from 'vue-router'
import AppIcon from './AppIcon.vue'

interface Command {
  name: string
  label: string
  icon: string
  to: RouteLocationRaw
}

const props = defineProps<{ commands: Command[] }>()
const emit = defineEmits<{ newChat: [] }>()
const router = useRouter()
const dialogEl = ref<HTMLDialogElement | null>(null)
const listEl = ref<HTMLElement | null>(null)
const query = ref('')
const active = ref(0)

const filtered = computed(() => {
  const term = query.value.trim().toLowerCase()
  return props.commands.filter((command) => command.label.toLowerCase().includes(term))
})

watch(filtered, () => {
  active.value = 0
  if (listEl.value) listEl.value.scrollTop = 0
})

function open() {
  if (!dialogEl.value || dialogEl.value.open) return
  query.value = ''
  active.value = 0
  if (listEl.value) listEl.value.scrollTop = 0
  dialogEl.value.showModal()
}

function close() {
  dialogEl.value?.close()
}

function execute(index: number) {
  const command = filtered.value[index]
  if (!command) return
  close()
  if (command.name === 'chat') emit('newChat')
  else void router.push(command.to)
}

function onInputKey(event: KeyboardEvent) {
  if (event.isComposing || event.keyCode === 229) return
  if (event.key === 'Enter') {
    event.preventDefault()
    execute(active.value)
    return
  }
  const count = filtered.value.length
  if (!count || (event.key !== 'ArrowDown' && event.key !== 'ArrowUp')) return
  event.preventDefault()
  const direction = event.key === 'ArrowDown' ? 1 : -1
  active.value = (active.value + direction + count) % count
  void nextTick(() => listEl.value?.querySelector('.is-active')?.scrollIntoView({ block: 'nearest' }))
}

function onKeydown(event: KeyboardEvent) {
  if (event.isComposing || event.repeat) return
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
    event.preventDefault()
    if (dialogEl.value?.open) close()
    else open()
  }
}

defineExpose({ open })

onMounted(() => window.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown))
</script>

<style scoped>
.cpal {
  width: min(560px, calc(100% - 32px));
  max-height: calc(100dvh - 32px);
  margin: min(12vh, 96px) auto auto;
  padding: 0;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--radius-card);
  box-shadow: var(--zhiku-shadow-2);
}
.cpal::backdrop { background: color-mix(in srgb, var(--zhiku-ink) 45%, transparent); }
.cpal-panel { display: flex; flex-direction: column; max-height: calc(100dvh - min(12vh, 96px) - 16px); }
.cpal :focus-visible { outline: 2px solid var(--zhiku-ring); outline-offset: -2px; }
.cpal-input-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 14px 16px;
  border-bottom: 1px solid var(--zhiku-border);
}
.cpal-search-ic { color: var(--zhiku-ink-3); flex-shrink: 0; }
.cpal-input {
  flex: 1;
  min-width: 0;
  border: none;
  outline: none;
  background: transparent;
  font-family: inherit;
  font-size: 14.5px;
  color: var(--zhiku-ink);
}
.cpal-input::placeholder { color: var(--zhiku-ink-3); }
.cpal-kbd {
  flex-shrink: 0;
  font-family: var(--zhiku-font-mono);
  font-style: normal;
  font-size: 10px;
  color: var(--zhiku-ink-3);
  border: 1px solid var(--zhiku-border);
  border-radius: 5px;
  padding: 2px 6px;
  background: var(--zhiku-surface-2);
}
.cpal-list {
  max-height: 320px;
  overflow-y: auto;
  padding: 6px;
}
.cpal-item {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 9px 11px;
  border: none;
  background: transparent;
  border-radius: var(--zhiku-radius-md);
  font-family: inherit;
  text-align: left;
  cursor: pointer;
}
.cpal-item.is-active { background: var(--zhiku-brand-wash); }
.cpal-item-ic { color: var(--zhiku-ink-3); flex-shrink: 0; }
.cpal-item.is-active .cpal-item-ic,
.cpal-item.is-active .cpal-item-label { color: var(--zhiku-brand-mid); }
.cpal-item-label { font-size: 13.5px; color: var(--zhiku-ink); }
.cpal-close { cursor: pointer; }
.cpal-empty { padding: 28px 12px; text-align: center; font-size: 13px; color: var(--zhiku-ink-2); }
.cpal-foot {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 9px 16px;
  border-top: 1px solid var(--zhiku-border);
  font-size: 11px;
  color: var(--zhiku-ink-2);
}
.cpal-foot-tip { margin-left: auto; }
</style>
