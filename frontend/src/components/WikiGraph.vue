<template>
  <!-- 知识图谱（v1.7 Stage4）：自绘 SVG 力导向——节点=Wiki 页，边=[[关联]]
       无第三方依赖（省 150KB）；静态迭代布局（200 步收敛后渲染），节点可点击联动阅读 -->
  <div class="wgraph">
    <svg :viewBox="`0 0 ${W} ${H}`" class="wgraph-svg" role="img" aria-label="Wiki 知识图谱">
      <g>
        <line
          v-for="e in edgePts" :key="`e${e.id}`"
          :x1="e.x1" :y1="e.y1" :x2="e.x2" :y2="e.y2"
          class="wg-edge"
        >
          <title v-if="e.label">{{ e.label }}</title>
        </line>
        <g
          v-for="n in layout" :key="n.id"
          class="wg-node" :class="{ 'is-active': n.id === selectedId }"
          :transform="`translate(${n.x},${n.y})`"
          @click="$emit('select', n.id)"
        >
          <circle :r="n.r" class="wg-dot" :data-status="n.status" />
          <text :y="n.r + 12" class="wg-label">{{ n.title }}</text>
          <title>{{ n.title }}</title>
        </g>
      </g>
    </svg>
    <div v-if="!nodes.length" class="wgraph-empty">暂无页面——生成 Wiki 页后此处展示关联图谱</div>
    <div class="wgraph-legend">
      <span><i class="wg-dot is-ready"></i>就绪</span>
      <span><i class="wg-dot is-generating"></i>生成中</span>
      <span><i class="wg-dot is-failed"></i>失败</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'

interface GNode { id: number; title: string; status: string }
interface GEdge {
  id: number; src_page_id: number; dst_page_id: number
  src_title?: string; dst_title?: string; label?: string | null
}

const props = defineProps<{ nodes: GNode[]; edges: GEdge[]; selectedId: number | null }>()
defineEmits<{ (e: 'select', id: number): void }>()

const W = 640
const H = 400

// 度数 → 半径（被关联越多节点越大）
const degree = computed(() => {
  const d = new Map<number, number>()
  for (const n of props.nodes) d.set(n.id, 0)
  for (const e of props.edges) {
    if (d.has(e.src_page_id)) d.set(e.src_page_id, (d.get(e.src_page_id) || 0) + 1)
    if (d.has(e.dst_page_id)) d.set(e.dst_page_id, (d.get(e.dst_page_id) || 0) + 1)
  }
  return d
})

const layout = ref<Array<GNode & { x: number; y: number; r: number }>>([])

// 力导向静态布局：斥力 + 弹簧 + 向心，200 步收敛（节点几十个，毫秒级）
function simulate() {
  const ns = props.nodes.map((n, i) => ({
    ...n,
    x: W / 2 + Math.cos((i / Math.max(props.nodes.length, 1)) * Math.PI * 2) * 160
      + (i % 3) * 18,
    y: H / 2 + Math.sin((i / Math.max(props.nodes.length, 1)) * Math.PI * 2) * 120,
    vx: 0, vy: 0,
    r: 8 + Math.min((degree.value.get(n.id) || 0) * 2.2, 10),
  }))
  const idx = new Map(ns.map((n) => [n.id, n]))
  const es: Array<[typeof ns[number], typeof ns[number]]> = []
  for (const e of props.edges) {
    const a = idx.get(e.src_page_id)
    const b = idx.get(e.dst_page_id)
    if (a && b) es.push([a, b])
  }
  for (let step = 0; step < 200; step++) {
    for (let i = 0; i < ns.length; i++) {
      for (let j = i + 1; j < ns.length; j++) {
        const a = ns[i]; const b = ns[j]
        let dx = a.x - b.x; let dy = a.y - b.y
        let d2 = dx * dx + dy * dy
        if (d2 < 1) { dx = Math.random() - 0.5; dy = Math.random() - 0.5; d2 = 1 }
        const d = Math.sqrt(d2)
        const f = Math.min(2600 / d2, 4) / d
        a.vx += dx * f; a.vy += dy * f
        b.vx -= dx * f; b.vy -= dy * f
      }
    }
    for (const [a, b] of es) {
      const dx = b.x - a.x; const dy = b.y - a.y
      const d = Math.max(Math.sqrt(dx * dx + dy * dy), 1)
      const f = (d - 130) * 0.012 / d
      a.vx += dx * f; a.vy += dy * f
      b.vx -= dx * f; b.vy -= dy * f
    }
    for (const n of ns) {
      n.vx += (W / 2 - n.x) * 0.018
      n.vy += (H / 2 - n.y) * 0.022
      n.vx *= 0.82; n.vy *= 0.82
      n.x = Math.min(Math.max(n.x + n.vx, 46), W - 46)
      n.y = Math.min(Math.max(n.y + n.vy, 40), H - 40)
    }
  }
  layout.value = ns
}

const edgePts = computed(() =>
  props.edges.flatMap((e) => {
    const a = layout.value.find((n) => n.id === e.src_page_id)
    const b = layout.value.find((n) => n.id === e.dst_page_id)
    if (!a || !b) return []
    return [{ id: e.id, x1: a.x, y1: a.y, x2: b.x, y2: b.y, label: e.label }]
  }),
)

watch(() => [props.nodes, props.edges], simulate, { deep: true, immediate: true })
</script>

<style scoped>
.wgraph { position: relative; }
.wgraph-svg {
  width: 100%;
  height: auto;
  background:
    radial-gradient(circle at 1px 1px, var(--zhiku-border) 1px, transparent 0) 0 0 / 22px 22px,
    var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
}
.wg-edge { stroke: var(--zhiku-border); stroke-width: 1.2; }
.wg-node { cursor: pointer; }
.wg-dot {
  fill: var(--zhiku-brand-mid);
  stroke: var(--zhiku-card);
  stroke-width: 2;
  transition: fill .15s ease, r .15s ease;
}
.wg-dot[data-status='generating'] { fill: var(--zhiku-state-warn, #d97706); }
.wg-dot[data-status='failed'] { fill: var(--zhiku-state-error); }
.wg-node:hover .wg-dot,
.wg-node.is-active .wg-dot { stroke: var(--zhiku-brand-mid); stroke-width: 3; }
.wg-node.is-active .wg-dot { fill: var(--zhiku-brand-deep); }
.wg-label {
  text-anchor: middle;
  font-size: 11px;
  fill: var(--zhiku-ink-2);
  pointer-events: none;
}
.wg-node.is-active .wg-label { fill: var(--zhiku-brand-mid); font-weight: 600; }
.wgraph-empty {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 13px;
  color: var(--zhiku-ink-3);
}
.wgraph-legend {
  display: flex;
  gap: 14px;
  margin-top: 8px;
  font-size: 11px;
  color: var(--zhiku-ink-3);
}
.wgraph-legend span { display: inline-flex; align-items: center; gap: 5px; }
.wgraph-legend .wg-dot { width: 8px; height: 8px; display: inline-block; }
</style>
