<template>
  <!-- v1.19.0 Trae宝知识库办公室：项目内 3D 独立页（Marvis 式）——六宝小队围绕知识库业务运转 -->
  <div class="office-page">
    <header class="office-head">
      <div>
        <h1 class="office-title">Trae宝知识库办公室<span class="ver-badge" title="当前页面代码版本">v6</span></h1>
        <p class="office-sub">
          六宝小队实时演绎知识库流水线：主控派单 → 向量检索 → 引用生成 ·
          点击角色/机柜可查看简介；
          <span :class="['src-tag', liveData ? 'is-live' : 'is-demo']">{{ liveData ? '● 已连接知识库' : '○ 演示数据（后端未启动）' }}</span>
        </p>
      </div>
      <div class="office-ops">
        <div class="view-presets" aria-label="场景视角"><button type="button" :class="{ active: cameraView === 'overview' }" @click="setCameraView('overview')">总览</button><button type="button" :class="{ active: cameraView === 'work' }" @click="setCameraView('work')">工位</button><button type="button" :class="{ active: cameraView === 'lounge' }" @click="setCameraView('lounge')">休闲区</button></div>
        <el-switch v-model="autoRun" active-text="自主行动" />
        <button type="button" class="office-btn" :disabled="pipelineBusy || !liveData" @click="askQuestion()">💬 发起真实问答</button>
        <button type="button" class="office-btn office-btn-warn" :disabled="pipelineBusy" @click="injectFault()">⚠ 模拟故障</button>
      </div>
    </header>

    <div class="office-body">
      <div ref="stageRef" class="office-stage" aria-label="3D 知识库办公室场景">
        <div v-if="loadError" class="office-err">{{ loadError }}</div>
        <!-- Marvis 式角色简介卡：点击机器人/机柜/旺财弹出 -->
        <div v-if="profile" class="bot-profile" :style="profilePos" @pointerdown.stop @click.stop>
          <div class="bp-head">
            <span class="bp-avatar" :style="{ background: profile.color }">{{ profile.emoji }}</span>
            <span class="bp-title">
              <b>{{ profile.name }}<i class="bp-en">{{ profile.en }}</i></b>
              <span class="bp-status">🕐 {{ profile.status }}</span>
            </span>
            <button type="button" class="bp-close" aria-label="关闭" @click="closeProfile">×</button>
          </div>
          <div class="bp-sec">简介：</div>
          <p class="bp-intro">{{ profile.intro }}</p>
          <div class="bp-sec">技能：</div>
          <div class="bp-skills"><span v-for="s in profile.skills" :key="s" class="bp-chip">{{ s }}</span></div>
          <button v-if="profile.isRack" type="button" class="bp-fault" @click="profile.rackId && injectFaultAt(profile.rackId)">⚠ 模拟该机柜故障</button>
        </div>
      </div>

      <aside class="office-hud">
        <section class="hud-card">
          <div class="hud-sec">知识库实况</div>
          <div class="hud-stats">
            <div class="hud-stat"><b>{{ kbStats.docs }}</b><span>文档</span></div>
            <div class="hud-stat"><b>{{ kbStats.sessions }}</b><span>会话</span></div>
            <div class="hud-stat"><b>{{ kbStats.spaces }}</b><span>空间</span></div>
            <div class="hud-stat hud-stat-hl"><b>{{ kbStats.answered }}</b><span>本页回答</span></div>
          </div>
        </section>

        <section class="hud-card">
          <div class="hud-sec">小队状态</div>
          <div v-for="b in teamRows" :key="b.key" class="hud-bot" role="button"
               :title="'查看' + b.name + '简介'" @click="openProfile(b.key)">
            <i class="hud-dot" :style="{ background: b.color, boxShadow: '0 0 6px ' + b.color }" />
            <b>{{ b.name }}</b>
            <span class="hud-role">{{ b.role }}</span>
            <span class="hud-mood" :class="{ 'is-work': b.work }">{{ b.mood }}</span>
          </div>
        </section>

        <section class="hud-card hud-log-card">
          <div class="hud-sec">事件动态</div>
          <div class="hud-log">
            <div v-for="(e, i) in events" :key="events.length - i" class="hud-ev" :class="e.kind">
              <span class="hud-ev-t">{{ e.t }}</span>
              <span class="hud-ev-x">{{ e.text }}</span>
            </div>
            <div v-if="!events.length" class="hud-ev-empty">暂无事件</div>
          </div>
        </section>
      </aside>
    </div>
  </div>
</template>

<script setup lang="ts">
/* Trae宝知识库办公室 —— three.js 本地依赖（npm three），GLB 打包进前端资源，无任何 CDN */
import { onBeforeUnmount, onMounted, ref, reactive, computed } from 'vue'
import * as THREE from 'three'
import { chatStream, type FinalEvent } from '../api/chat'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { buildOfficeEnvironment, findPath, type OfficeEnvironment } from '../components/officeScene'

const GLB_URL = new URL('../assets/trae-bots.glb', import.meta.url).href

const GREEN = 0x07c05f, BLUE = 0x4d9fff, RED = 0xef4444, WHITE = 0xffffff
const RACK_LABEL: Record<string, string> = {
  Rack_01: 'A1 知识入库', Rack_02: 'A2 向量检索', Rack_03: 'A3 问答生成',
  Rack_04: 'B1 会话管理', Rack_05: 'B2 任务调度',
}
const QUESTIONS = [
  '报销流程需要哪些材料？', '新人入职第一天要做什么？', 'API 网关的超时怎么配？',
  '产品发布的灰度策略是什么？', '简历里项目经历怎么写？', '知识库支持哪些文档格式？',
]

/* ---------- Vue 状态 ---------- */
const stageRef = ref<HTMLDivElement>()
const autoRun = ref(false)
const loadError = ref('')
const liveData = ref(false)
const pipelineBusy = ref(false)
const kbStats = reactive({ docs: '—', sessions: '—', spaces: '—', answered: 0 })
const events = ref<{ t: string; text: string; kind: string }[]>([])

interface TeamRow { key: string; name: string; role: string; color: string; mood: string; work: boolean }
const teamRows = ref<TeamRow[]>([])

function log(text: string, kind = 'info') {
  const d = new Date()
  const t = `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}:${String(d.getSeconds()).padStart(2, '0')}`
  events.value.unshift({ t, text, kind })
  if (events.value.length > 60) events.value.pop()
}

/* ---------- three 场景 ---------- */
let scene: THREE.Scene
let camera: THREE.PerspectiveCamera
let renderer: THREE.WebGLRenderer
let controls: OrbitControls
let stageBox: ResizeObserver | null = null
let rafId = 0
const clock = new THREE.Clock()
let simTime = 0


interface BotCtl {
  key: string
  root: THREE.Object3D
  body: THREE.Object3D | null
  armL: THREE.Object3D | null
  armR: THREE.Object3D | null
  legL: THREE.Object3D | null
  legR: THREE.Object3D | null
  eyeM: THREE.MeshStandardMaterial | null
  state: string
  mood: string
  home: { x: number; z: number; r: number; seatY: number }
  homeLabel: { name: string; role: string; color: string }
  path: Array<{ x: number; z: number }>
  seated: boolean
  playAnchor: { x: number; z: number } | null
  onArrive: (() => void) | null
  face: number
  speed: number
  jump: number
  shake: number
  saySpr: THREE.Sprite | null
  emoSpr: THREE.Sprite | null
  sayT: number
  emoT: number
}
const bots: Record<string, BotCtl> = {}
const racks: Record<string, { obj: THREE.Object3D; fault: boolean; beacon?: THREE.MeshStandardMaterial; leds: THREE.Object3D[] }> = {}

function cnv(w: number, h: number) { const c = document.createElement('canvas'); c.width = w; c.height = h; return c }
function spriteOf(canvas: HTMLCanvasElement, w: number) {
  const tex = new THREE.CanvasTexture(canvas); tex.colorSpace = THREE.SRGBColorSpace
  const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, transparent: true, depthTest: false }))
  sp.scale.set(w, (w * canvas.height) / canvas.width, 1); sp.renderOrder = 99
  return sp
}
function emote(ch: string, color = '#ef4444') {
  const c = cnv(128, 128), x = c.getContext('2d')!
  x.font = '84px serif'; x.textAlign = 'center'; x.textBaseline = 'middle'
  x.shadowColor = color; x.shadowBlur = 16; x.fillStyle = '#fff'; x.fillText(ch, 64, 68)
  return spriteOf(c, 0.42)
}
function bubble(text: string) {
  const c = cnv(512, 150), x = c.getContext('2d')!
  x.font = '600 34px "PingFang SC","Microsoft YaHei",sans-serif'
  const tw = Math.min(430, x.measureText(text).width + 56), bx = (512 - tw) / 2
  x.fillStyle = 'rgba(255,255,255,.97)'; x.strokeStyle = 'rgba(26,26,26,.25)'; x.lineWidth = 3
  x.beginPath(); x.roundRect(bx, 14, tw, 96, 26); x.fill(); x.stroke()
  x.beginPath(); x.moveTo(236, 108); x.lineTo(276, 108); x.lineTo(256, 142); x.closePath(); x.fill()
  x.fillStyle = '#1A1A1A'; x.textAlign = 'center'; x.textBaseline = 'middle'; x.fillText(text, 256, 62, 420)
  return spriteOf(c, 1.35)
}
function makeScreen() {
  const c = cnv(256, 160)
  const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace
  return { c, ctx: c.getContext('2d')!, tex }
}
function drawLOL(x: CanvasRenderingContext2D, t: number) {
  x.fillStyle = '#081226'; x.fillRect(0, 0, 256, 160)
  x.fillStyle = '#0d2c4d'; for (let i = 0; i < 5; i++) x.fillRect(0, 18 + i * 28, 256, 10)
  for (let i = 0; i < 4; i++) { x.fillStyle = i < 2 ? '#07c05f' : '#ef4444'; x.fillRect(16 + i * 62, 20, 48, 6) }
  x.strokeStyle = '#07c05f'; x.lineWidth = 2; x.strokeRect(196, 96, 52, 52)
  x.fillStyle = '#7dffb0'; for (let i = 0; i < 5; i++) { const a = t * 1.4 + i * 1.3; x.fillRect(220 + Math.cos(a) * 16, 122 + Math.sin(a) * 14, 4, 4) }
  x.fillStyle = '#ffd25e'; x.fillRect(216 + Math.cos(t * 0.7) * 18, 118 + Math.sin(t * 0.9) * 15, 5, 5)
  for (let i = 0; i < 6; i++) {
    x.fillStyle = ['#4d9fff', '#ff7eb6', '#ffd25e'][i % 3]
    const px = 20 + ((t * 40 + i * 47) % 210), py = 26 + Math.sin(t * 2 + i) * 14 + i * 20
    x.beginPath(); x.arc(px, py, 4, 0, 7); x.fill()
  }
  if (Math.sin(t * 3) > 0.7) { x.fillStyle = '#ffdf6b'; x.font = '700 20px sans-serif'; x.fillText('FIGHT!', 100, 80) }
}
function drawCS(x: CanvasRenderingContext2D, t: number) {
  x.fillStyle = '#101418'; x.fillRect(0, 0, 256, 160)
  x.strokeStyle = '#ce9fff'; x.lineWidth = 2
  x.beginPath(); x.moveTo(128, 60); x.lineTo(128, 76); x.moveTo(120, 68); x.lineTo(136, 68); x.stroke()
  x.fillStyle = '#b9e2ff'; x.font = '600 11px monospace'; x.fillText('CT 3', 10, 16); x.fillText('T 2', 10, 30)
  x.strokeStyle = '#7dfff0'; x.strokeRect(8, 38, 44, 44)
  x.save(); x.beginPath(); x.rect(8, 38, 44, 44); x.clip()
  x.strokeStyle = 'rgba(125,255,240,.7)'; x.beginPath(); x.moveTo(30, 60)
  x.lineTo(30 + Math.cos(t * 2) * 40, 60 + Math.sin(t * 2) * 40); x.stroke(); x.restore()
  if (Math.sin(t * 9) > 0.6) {
    x.fillStyle = 'rgba(255,220,120,.9)'; x.fillRect(96, 50, 64, 36)
    x.fillStyle = '#fff'; x.font = '700 12px monospace'; x.fillText('HEADSHOT', 98, 70)
  }
}
function drawTerm(x: CanvasRenderingContext2D, t: number) {
  x.fillStyle = '#04140b'; x.fillRect(0, 0, 256, 160)
  x.font = '600 11px monospace'
  const rows = ['retrieve topk=8', 'embed query ok', 'rerank chunks', 'cite: 2 docs',
    'generate stream', 'usage tokens 1.2k', 'save qa_record', 'healthz 200', 'metrics ok']
  for (let i = 0; i < 9; i++) {
    const on = (i + Math.floor(t * 2)) % 3 > 0
    x.fillStyle = on ? '#07c05f' : '#0a3f27'
    x.fillText('> ' + rows[i], 10, 18 + i * 16)
  }
  x.fillStyle = '#7dffb0'; x.fillText('RAG PIPELINE', 86, 152)
}
const screens = [makeScreen(), makeScreen(), makeScreen(), makeScreen()]
let gameMode = 'lol', gameOn = true

function findMat(root: THREE.Object3D, suffix: string): THREE.MeshStandardMaterial | null {
  let m: THREE.MeshStandardMaterial | null = null
  root.traverse((o: THREE.Object3D) => {
    const mesh = o as THREE.Mesh
    if ((mesh as any).isMesh && Array.isArray(mesh.material)) {
      for (const mm of mesh.material as THREE.MeshStandardMaterial[]) {
        if ((mm.name || '').endsWith(suffix)) m = mm
      }
    }
  })
  return m
}

const HOME = {
  // 模型正脸为局部 -Z（glTF 约定）：r=0 面朝 -Z，r=π 面朝 +Z，r=π/2 面朝 -X，r=-π/2 面朝 +X
  // seatY：坐姿时根节点下移量（髋部落到椅面/坐垫上）
  fix: { x: -3.32, z: -1.6, r: Math.PI / 2, seatY: 0.22 },  // 面朝 -X 看游戏双屏（屏在 x=-4）
  mon: { x: 3.5, z: -1.6, r: -Math.PI / 2, seatY: 0.22 },   // 面朝 +X 看值班屏（屏在 x=4）；西移 0.12 让头部离开屏幕平面（屏面 x=3.969）
  slack: { x: 2.35, z: -3.3, r: 0, seatY: 0.26 },          // 臀底贴坐垫顶、背后沿贴靠背前沿（精算不穿模）
  boss: { x: 0, z: -0.8, r: Math.PI, seatY: 0 },            // 站立督战，面朝 +Z 看调度屏
  file: { x: -3.15, z: -3.3, r: Math.PI, seatY: 0.22 },     // 面朝 +Z 看文档笔记本（横移避开屏幕重叠）
  clean: { x: 0, z: 2.8, r: 0, seatY: 0 },
}
const TREAD = { x: -1.65, z: -3.0 }, FISHSPOT = { x: 4.5, z: -3.5 }
// 沙发进出编排：座位碰撞盒 + 茶几 + 贩卖机在网格上把沙发前围成 A* 不可达封闭区，
// 且座位本身在碰撞盒内（步行态会被解算器弹开、永远"到不了"座位）。
// 故进出沙发一律用豁免态(toSeat)分段直行：南下座垫前沿 → 东侧过道(扶手与贩卖机之间) → 主厅；归位反向同链。
const SOFA_FRONT = { x: 2.35, z: -3.98 }, SOFA_LANE = { x: 3.6, z: -3.9 }, SOFA_STAGE = { x: 3.6, z: -2.3 }
function leaveSofa(s: BotCtl, cb: () => void) {
  s.state = 'toSeat'; s.seated = false
  walkRaw(s, SOFA_FRONT.x, SOFA_FRONT.z, () =>
    walkRaw(s, SOFA_LANE.x, SOFA_LANE.z, () =>
      walkRaw(s, SOFA_STAGE.x, SOFA_STAGE.z, cb)))
}
function enterSofa(s: BotCtl, cb: () => void) {
  s.state = 'toSeat'; s.seated = false
  walkRaw(s, SOFA_STAGE.x, SOFA_STAGE.z, () =>
    walkRaw(s, SOFA_LANE.x, SOFA_LANE.z, () =>
      walkRaw(s, SOFA_FRONT.x, SOFA_FRONT.z, () =>
        walkRaw(s, s.home.x, s.home.z, cb))))
}
/** 归位沙发：A* 走到主厅衔接点（途中解算器正常避障），末段豁免直行上座 */
function returnToSofa(s: BotCtl, cb: () => void) {
  s.state = 'back'
  walkTo(s, SOFA_STAGE.x, SOFA_STAGE.z, () => enterSofa(s, cb))
}

let officeEnv: OfficeEnvironment

function makeBot(key: string, source?: THREE.Object3D): BotCtl {
  const nk = key.charAt(0).toUpperCase() + key.slice(1) // GLB 节点名为 Bot_Fix（首字母大写）
  const root = source?.parent || scene.getObjectByName('Bot_' + nk)!
  const b: BotCtl = {
    key, root,
    body: source || root.getObjectByName('Bot_' + nk) || null,
    armL: root.getObjectByName('Bot_' + nk + '_ArmL') || null,
    armR: root.getObjectByName('Bot_' + nk + '_ArmR') || null,
    legL: root.getObjectByName('Bot_' + nk + '_LegL') || null,
    legR: root.getObjectByName('Bot_' + nk + '_LegR') || null,
    eyeM: findMat(root, 'EyesM'),
    state: 'idle', mood: 'idle', home: (HOME as any)[key],
    homeLabel: (TEAM_DEF.find(d => d.key === key) || { name: key, role: '', color: '#999' }),
    path: [], seated: false, playAnchor: null, onArrive: null, face: (HOME as any)[key].r,
    speed: key === 'fix' ? 1.9 : key === 'clean' ? 0.9 : 1.2,
    jump: 0, shake: 0, saySpr: null, emoSpr: null, sayT: 0, emoT: 0,
  }
  root.position.set(b.home.x, 0, b.home.z)
  root.rotation.set(0, b.home.r, 0) // 强制身体直立：只允许水平朝向
  b.face = b.home.r
  return b
}
function say(b: BotCtl, text: string, ms = 2600) {
  if (b.saySpr) scene.remove(b.saySpr)
  b.saySpr = bubble(text); b.sayT = ms / 1000; scene.add(b.saySpr)
}
function emo(b: BotCtl, ch: string, ms = 1800, color?: string) {
  if (b.emoSpr) scene.remove(b.emoSpr)
  b.emoSpr = emote(ch, color); b.emoT = ms / 1000; scene.add(b.emoSpr)
}
/** A* 寻路行走：起身、沿避障路径走到目标 */
function walkTo(b: BotCtl, x: number, z: number, cb?: () => void) {
  b.seated = false
  b.path = officeEnv
    ? findPath(officeEnv, { x: b.root.position.x, z: b.root.position.z }, { x, z }).slice(1)
    : [{ x, z }]
  if (!b.path.length) b.path = [{ x, z }]
  b.onArrive = cb || null
}
/** 直线短步（用于踏上跑步机/坐上沙发等碰撞体内的最终落位） */
function walkRaw(b: BotCtl, x: number, z: number, cb?: () => void) {
  b.seated = false
  b.path = [{ x, z }]
  b.onArrive = cb || null
}
function setRackLeds(id: string, hex: number, wave = false) {
  const r = racks[id]; if (!r) return
  r.leds.forEach((l, i) => {
    const m = (l as THREE.Mesh).material as THREE.MeshStandardMaterial
    m.emissive.setHex(hex)
    if (wave) m.emissiveIntensity = 3 + 2 * Math.sin(simTime * 6 - i * 0.9)
  })
}

/* ---------- 真实项目问答流水线：POST /api/chat SSE 阶段驱动 ---------- */
let qaBusy = false
let qaController: AbortController | null = null
let activeThread = ''
let retrievalTimer = 0

function finishAsk() {
  const fixer = bots.fix
  setRackLeds('Rack_02', GREEN)
  if (qaController) qaController = null
  if (fixer.state === 'work') {
    fixer.state = 'back'
    walkTo(fixer, fixer.home.x, fixer.home.z, () => {
      fixer.state = 'game'; fixer.face = fixer.home.r; fixer.seated = true; gameOn = true
    })
  } else if (fixer.state === 'run') {
    // 回答已在途中完成：直接改道回座位
    walkTo(fixer, fixer.home.x, fixer.home.z, () => {
      fixer.state = 'game'; fixer.face = fixer.home.r; fixer.seated = true; gameOn = true
    })
  } else gameOn = true
  qaBusy = false; pipelineBusy.value = false
}
function askQuestion(q?: string) {
  if (qaBusy) return
  if (!liveData.value) { log('请先启动知识库后端：真实问答需要 /api/chat', 'warn'); return }
  const question = (q || QUESTIONS[Math.floor(Math.random() * QUESTIONS.length)]).trim()
  if (!question) return
  qaBusy = true; pipelineBusy.value = true
  activeThread = activeThread || crypto.randomUUID()
  const fixer = bots.fix, mon = bots.mon, boss = bots.boss
  log('发起真实问答：' + question, 'ask')
  boss.state = 'dispatch'; emo(boss, '❗', 1200, '#ffd25e'); say(boss, '新问题！检索宝准备查库', 2400)
  setTimeout(() => { if (boss.state === 'dispatch') boss.state = 'stand' }, 2400)
  fixer.state = 'run'; gameOn = false
  if (fixer.eyeM) fixer.eyeM.emissive.setHex(WHITE)
  emo(fixer, '❗', 900, '#ffd25e'); say(fixer, '收到！这就查向量库', 1800)
  const rk2 = racks['Rack_02']
  walkTo(fixer, rk2.obj.position.x, rk2.obj.position.z - 0.85, () => {
    fixer.state = 'work'; fixer.face = Math.PI // 面朝 +Z 的 A2 向量检索柜
    if (fixer.eyeM) fixer.eyeM.emissive.setHex(0x9fffc4)
    say(fixer, '正在检索知识库…', 2400)
  })
  qaController = chatStream(
    question, activeThread,
    () => { mon.state = 'gentyping' },
    (final: FinalEvent) => {
      window.clearInterval(retrievalTimer)
      const refs = final.citations?.length || 0
      kbStats.answered++
      log(`真实回答完成：${final.route || 'chat'} · 引用 ${refs} 篇 · 已保存会话`, 'ok')
      say(bots.mon, refs ? `回答完成 ✓ 引用 ${refs} 篇` : '回答完成 ✓', 3000)
      emo(bots.fix, '✦', 1600, '#ffd25e'); say(bots.fix, '检索完成，回座位！', 2000)
      mon.jump = 0.6; mon.state = 'type'
      bots.slack.emoT = 0; emo(bots.slack, '❤', 1600, '#ff7eb6')
      window.dispatchEvent(new Event('zhiku:sessions-updated'))
      finishAsk()
    },
    (stage: string, status: string) => {
      if (stage === 'retrieve' && status === 'running') {
        log('RAG 检索：真实 retrieve 阶段开始', 'work')
        retrievalTimer = window.setInterval(() => setRackLeds('Rack_02', BLUE, true), 100)
        if (fixer.state !== 'run') fixer.state = 'work'
      }
      if (stage === 'retrieve' && status === 'done') {
        window.clearInterval(retrievalTimer); setRackLeds('Rack_02', GREEN)
        log('RAG 检索：retrieve 完成', 'ok'); say(fixer, '检索完成，交问答宝', 2200)
        mon.state = 'gentyping'
      }
      if (stage === 'generate' && status === 'running') {
        log('问答宝：真实 generate 阶段开始', 'work'); mon.state = 'gentyping'
      }
      if (stage === 'rewrite' && status === 'running') log('主控宝：理解问题并改写检索词', 'work')
    },
    undefined,
    (message: string) => {
      window.clearInterval(retrievalTimer); setRackLeds('Rack_02', GREEN)
      log('问答失败：' + message, 'fault'); say(bots.mon, '接口出错了，请检查服务', 3200)
      finishAsk()
    },
  )
}

/* ---------- 故障（次要循环，运维主题保留） ---------- */
function injectFault() {
  const ok = Object.keys(racks).filter(k => !racks[k].fault)
  if (!ok.length) return
  injectFaultAt(ok[Math.floor(Math.random() * ok.length)])
}
function injectFaultAt(id: string) {
  const r = racks[id]; if (!r || r.fault) return
  r.fault = true
  setRackLeds(id, RED)
  if (r.beacon) r.beacon.emissive.setHex(RED)
  gameOn = false
  log(`${RACK_LABEL[id]} 模块告警：` + ['索引写入超时', '向量库连接耗尽', '会话队列积压', '调度锁竞争'][Math.floor(Math.random() * 4)], 'fault')
  const fixer = bots.fix
  bots.boss.state = 'dispatch'; emo(bots.boss, '❗', 1200, '#ffd25e')
  say(bots.boss, (RACK_LABEL[id] || id) + ' 告警！检索宝快去', 2600)
  setTimeout(() => { bots.boss.state = 'stand' }, 2600)
  fixer.state = 'run'
  if (fixer.eyeM) fixer.eyeM.emissive.setHex(WHITE)
  emo(fixer, '❗', 900, '#ffd25e'); say(fixer, '放下游戏！马上去修', 1800)
  walkTo(fixer, r.obj.position.x, r.obj.position.z - 0.85, () => {
    fixer.face = Math.PI // 面朝 +Z 的告警机柜
    fixer.state = 'work'
    let p = 0
    const iv = setInterval(() => {
      p += 12
      if (p >= 100) {
        clearInterval(iv)
        r.fault = false; setRackLeds(id, GREEN)
        if (r.beacon) r.beacon.emissive.setHex(GREEN)
        fixer.state = 'celeb'; fixer.jump = 1
        emo(fixer, '✦', 1400, '#ffd25e'); say(fixer, '修好！继续上分', 1800)
        log(`${RACK_LABEL[id]} 已恢复`, 'ok')
        if (fixer.eyeM) fixer.eyeM.emissive.setHex(0x7dff5a)
        setTimeout(() => {
          fixer.state = 'back'
          walkTo(fixer, fixer.home.x, fixer.home.z, () => {
            fixer.state = 'game'; fixer.face = fixer.home.r; fixer.seated = true; gameOn = true
          })
        }, 800)
      } else if (fixer.state === 'work') say(fixer, '修复中 ' + p + '%…', 600)
    }, 360)
  })
  emo(bots.slack, '😱', 1500)
}

/* ---------- 角色简介卡（Marvis 式：点击查看是谁/做什么） ---------- */
interface ProfileData { name: string; en: string; status: string; intro: string; skills: string[]; color: string; emoji: string; isRack?: boolean; rackId?: string }
const profile = ref<ProfileData | null>(null)
const profilePos = ref<{ left: string; top: string }>({ left: '40%', top: '30%' })
let profileAnchor: { kind: 'bot' | 'dog' | 'rack'; key: string } | null = null
const BOT_PROFILES: Record<string, { name: string; en: string; intro: string; skills: string[]; color: string; emoji: string }> = {
  boss: { name: '主控宝', en: 'Boss Bot', color: '#ff5c5c', emoji: '🤖',
    intro: 'Hello！我是主控宝，办公室的项目经理。用户的问题由我拆解调度：检索宝去查向量库、问答宝组织语言、文档宝随时补料。谁在摸鱼我不管，但 KPI 我盯得很紧——整条流水线都在我这块屏幕上。',
    skills: ['任务编排', '智能派单', '进度督战'] },
  fix: { name: '检索宝', en: 'Search Bot', color: '#07c05f', emoji: '🔍',
    intro: '嗨，我是检索宝！把问题变成向量、去知识库翻出最相关的片段、过一遍 rerank 再交给问答宝，是我的主业。工作之余我在打排位——放心，告警一来我秒放下手柄，一秒进入状态。',
    skills: ['向量检索', '混合召回', '副本上分'] },
  mon: { name: '问答宝', en: 'Answer Bot', color: '#4d9fff', emoji: '💬',
    intro: '你好呀，我是问答宝。检索宝把资料递给我之后，由我把回答写得像人话：流式生成、逐条标注引用、不确定就老实拒答。你看到的每个回答，都是我打着字送出来的。',
    skills: ['流式生成', '引用溯源', '拒答校准'] },
  file: { name: '文档宝', en: 'Doc Bot', color: '#ffd25e', emoji: '📂',
    intro: '嗨～文档宝在此。PDF、Word、Markdown 到我手里都会被拆成整齐的切片入库，重复的我顺手合并，过期归档也归我管。知识库一直新鲜，是因为我一直在后台理货。',
    skills: ['多格式解析', '切片入库', '去重合并'] },
  clean: { name: '巡检宝', en: 'Patrol Bot', color: '#7dfff0', emoji: '🧹',
    intro: '滴——巡检宝例行广播。我每天在办公室走几十圈：看索引健康度、清过期缓存，顺带把地板上的瓜子壳扫掉。有什么不对劲，我第一个喊检索宝。',
    skills: ['索引体检', '缓存清理', '通道清扫'] },
  slack: { name: '摸鱼宝', en: 'Slack Bot', color: '#ff7eb6', emoji: '🧋',
    intro: '咳咳，摸鱼宝为您服务～官方职责是「陪伴式减压」：陪聊八卦、品奶茶、跑步机上带薪奔跑。别看我天天摸鱼，团队气氛全靠我撑着——旺财也是我的好朋友。',
    skills: ['陪聊解压', '茶水品鉴', '带薪奔跑'] },
}
const RACK_PROFILES: Record<string, { name: string; en: string; intro: string; skills: string[] }> = {
  Rack_01: { name: 'A1 知识入库', en: 'Ingest Node',
    intro: '文档在这里进入知识库：解析、切片、向量化一步完成。管理员上传的每一份资料，都会先在我这里登记造册。',
    skills: ['多格式解析', '切片向量化', '增量更新'] },
  Rack_02: { name: 'A2 向量检索', en: 'Vector Search',
    intro: '知识库的搜索引擎：Embedding 把问题变成向量，混合召回 + Rerank 精排，把最相关的片段交给问答宝。检索宝工作时来回闪灯的就是这台。',
    skills: ['Embedding', '混合召回', 'Rerank 精排'] },
  Rack_03: { name: 'A3 问答生成', en: 'Generation',
    intro: '回答的出生地：把检索到的片段组织成通顺的回答，逐字流式输出，并给每条结论标注引用来源。',
    skills: ['流式生成', '引用标注', '拒答策略'] },
  Rack_04: { name: 'B1 会话管理', en: 'Session Store',
    intro: '你们的每一次对话都存在我这里：多轮上下文、会话分叉、历史回填，随时接着上次聊。',
    skills: ['多轮上下文', '会话分叉', '历史回填'] },
  Rack_05: { name: 'B2 任务调度', en: 'Scheduler',
    intro: '办公室的任务中枢：定时任务、失败重试、负载均衡都由我排班。自动化任务到点准时跑，从不迟到。',
    skills: ['定时任务', '失败重试', '负载均衡'] },
}
const DOG_PROFILE = { name: '旺财', en: 'Office Dog', color: '#c9a06c', emoji: '🐶',
  intro: '汪！我是旺财，办公室的编外毛员工。日常业务：地板巡逻、捡瓜子壳、在你说服自己「再摸一会儿」的时候准时出现。鼠标别追我，我怕痒——不过摸鱼宝一来，我立马摇尾巴。',
  skills: ['陪走减压', '地板巡逻', '见人就摇尾'] }
function openProfile(key: string) {
  const d = BOT_PROFILES[key]; if (!d) return
  profile.value = { ...d, status: MOOD[bots[key]?.state] || '…' }
  profileAnchor = { kind: 'bot', key }
  placeCardNear(bots[key]?.root?.position, 1.0)
  log('查看' + d.name + '简介', 'info')
}
function openDogProfile() {
  profile.value = { ...DOG_PROFILE, status: dog && dog.state === 'flee' ? '💨 逃跑中' : '🐕 自由活动' }
  profileAnchor = { kind: 'dog', key: 'dog' }
  placeCardNear(dog?.root?.position, 0.6)
  log('查看旺财简介', 'info')
}
function openRackProfile(id: string) {
  const d = RACK_PROFILES[id]; if (!d) return
  profile.value = {
    ...d,
    color: racks[id]?.fault ? '#ef4444' : '#07c05f',
    emoji: '🖥️',
    status: racks[id]?.fault ? '⚠ 告警中' : '运行中',
    isRack: true, rackId: id,
  } as any
  profileAnchor = { kind: 'rack', key: id }
  placeCardNear(racks[id]?.obj?.position, 2.2)
  log('查看' + d.name + '简介', 'info')
}
function closeProfile() { profile.value = null; profileAnchor = null }
/** 卡片锚定到角色屏幕位置旁（右侧优先，放不下放左侧），对齐 Marvis 的展示方式 */
function placeCardNear(pos: THREE.Vector3 | undefined, dy: number) {
  const el = stageRef.value; if (!el || !pos || !camera) { profilePos.value = { left: '12%', top: '20%' }; return }
  const r = el.getBoundingClientRect()
  const wp = new THREE.Vector3().copy(pos); wp.y += dy; wp.project(camera)
  const sx = (wp.x + 1) / 2 * r.width, sy = (1 - (wp.y + 1) / 2) * r.height
  let left = sx + 26
  if (left + 310 > r.width - 8) left = Math.max(8, sx - 26 - 310)
  const top = Math.min(Math.max(sy - 90, 8), Math.max(8, r.height - 240))
  profilePos.value = { left: Math.round(left) + 'px', top: Math.round(top) + 'px' }
}

/* ---------- 宠物狗：旺财（闲逛 / 被鼠标追会跑 / 和摸鱼宝互动） ---------- */
let dog: any = null
function buildDog() {
  const g = new THREE.Group(); g.name = 'Dog_Wangcai'
  const mBody = new THREE.MeshStandardMaterial({ color: 0xe8dcc8, roughness: .9 })
  const mBrown = new THREE.MeshStandardMaterial({ color: 0xb08d5f, roughness: .9 })
  const mDark = new THREE.MeshStandardMaterial({ color: 0x2a2f38, roughness: .85 })
  const mRed = new THREE.MeshStandardMaterial({ color: 0xe05555, roughness: .8 })
  const add = (parent: THREE.Object3D, name: string, w: number, h: number, d: number, x: number, y: number, z: number, m: THREE.Material) => {
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), m)
    mesh.name = name; mesh.position.set(x, y, z); mesh.castShadow = true; parent.add(mesh); return mesh
  }
  add(g, 'dog_body', .5, .24, .26, 0, .34, .02, mBody)
  add(g, 'dog_head', .28, .26, .24, 0, .52, -.28, mBody)
  add(g, 'dog_snout', .13, .1, .1, 0, .46, -.44, mBrown)
  add(g, 'dog_earL', .06, .13, .05, -.1, .68, -.26, mBrown)
  add(g, 'dog_earR', .06, .13, .05, .1, .68, -.26, mBrown)
  add(g, 'dog_eyeL', .045, .05, .02, -.075, .56, -.405, mDark)
  add(g, 'dog_eyeR', .045, .05, .02, .075, .56, -.405, mDark)
  add(g, 'dog_collar', .3, .06, .28, 0, .44, -.15, mRed)
  const tail = new THREE.Group(); tail.name = 'dog_tail'; tail.position.set(0, .44, .16); g.add(tail)
  add(tail, 'dog_tailbone', .05, .05, .2, 0, .06, .1, mBody)
  const mkLeg = (x: number, z: number) => {
    const piv = new THREE.Group(); piv.position.set(x, .26, z); g.add(piv)
    add(piv, 'dog_leg', .075, .26, .075, 0, -.13, 0, mBody)
    return piv
  }
  const legFL = mkLeg(-.16, -.16), legFR = mkLeg(.16, -.16), legBL = mkLeg(-.16, .16), legBR = mkLeg(.16, .16)
  g.userData.dogKey = true
  scene.add(g)
  return { root: g, legFL, legFR, legBL, legBR, tail }
}
function dogWalkTo(x: number, z: number, cb?: () => void) {
  if (!dog) return
  // 目标点先推出所有碰撞盒：终点若在家具内部，狗永远走不进 0.05m 判定距离，
  // 路径不清空 → 休息分支永不触发 → 原地迈步卡死（曾钉死在窗边桌前）
  const goal = { x, z }
  resolveCollisions(goal, 0.32)
  dog.path = findPath(officeEnv, { x: dog.root.position.x, z: dog.root.position.z }, goal).slice(1)
  if (!dog.path.length) dog.path = [goal]
  dog.onArrive = cb || null
}
function dogFlee(fromX: number, fromZ: number) {
  if (!dog) return
  const p = dog.root.position
  let dx = p.x - fromX, dz = p.z - fromZ
  const l = Math.hypot(dx, dz)
  if (l < 0.05) { const a = Math.random() * Math.PI * 2; dx = Math.cos(a); dz = Math.sin(a) } else { dx /= l; dz /= l }
  const tx = Math.max(-5.2, Math.min(5.2, p.x + dx * 2.4))
  const tz = Math.max(-2.3, Math.min(4.0, p.z + dz * 2.4))
  dog.state = 'flee'; dog.fleeCd = 4
  emo(dog, '💨', 1400, '#9fb4f0')
  if (Math.random() < 0.4) say(dog, '汪！别追我！', 1800)
  dogWalkTo(tx, tz, () => { if (dog) { dog.state = 'pause'; dog.pauseT = 1 + Math.random() * 2 } })
}
function tickDog(dt: number, t: number) {
  const d = dog; if (!d) return
  const speed = d.state === 'flee' ? 2.6 : d.state === 'play' ? 1.6 : 0.7
  if (d.path.length) {
    const wp = d.path[0]
    const dx = wp.x - d.root.position.x, dz = wp.z - d.root.position.z
    const dist = Math.hypot(dx, dz), s = speed * dt
    if (dist <= s || dist < 0.05) {
      d.root.position.x = wp.x; d.root.position.z = wp.z; d.path.shift()
      if (!d.path.length) { const cb = d.onArrive; d.onArrive = null; if (cb) cb() }
    } else {
      d.root.position.x += dx / dist * s; d.root.position.z += dz / dist * s
      d.face = Math.atan2(-dx, -dz)
    }
    d.root.rotation.set(0, d.root.rotation.y + Math.atan2(Math.sin(d.face - d.root.rotation.y), Math.cos(d.face - d.root.rotation.y)) * Math.min(1, dt * 14), 0)
    d.root.position.y = Math.abs(Math.sin(t * 12)) * 0.02
    const sw = Math.sin(t * 12) * 0.55
    d.legFL.rotation.x = sw; d.legBR.rotation.x = sw
    d.legFR.rotation.x = -sw; d.legBL.rotation.x = -sw
  } else {
    d.root.position.y = THREE.MathUtils.damp(d.root.position.y, 0, 12, dt)
    for (const l of [d.legFL, d.legFR, d.legBL, d.legBR]) l.rotation.x = THREE.MathUtils.damp(l.rotation.x, 0, 10, dt)
  }
  if (d.fleeCd > 0) d.fleeCd -= dt
  if (!d.path.length && (d.state === 'wander' || d.state === 'pause')) {
    d.pauseT -= dt
    if (d.pauseT <= 0) {
      d.state = 'wander'
      // 游走范围避开南侧沙发封闭区（z ≥ -2.4），目标点再由 dogWalkTo 推离碰撞盒双保险
      dogWalkTo(-4.6 + Math.random() * 9.2, -2.4 + Math.random() * 5.2, () => {
        if (dog) { dog.state = 'pause'; dog.pauseT = 1.5 + Math.random() * 3.5 }
      })
    }
  }
  const wag = d.state === 'play' ? 16 : d.state === 'flee' ? 6 : 9
  d.tail.rotation.y = Math.sin(t * wag) * 0.5
  const p = d.root.position
  resolveCollisions(p, 0.22)
  if (d.saySpr) { d.saySpr.position.set(p.x, p.y + 0.85, p.z); d.sayT -= dt; if (d.sayT <= 0) { scene.remove(d.saySpr); d.saySpr = null } }
  if (d.emoSpr) { d.emoSpr.position.set(p.x, p.y + 1.1, p.z); d.emoT -= dt; if (d.emoT <= 0) { scene.remove(d.emoSpr); d.emoSpr = null } }
}
function faceTowards(b: { face: number; root: THREE.Object3D }, x: number, z: number) {
  b.face = Math.atan2(-(x - b.root.position.x), -(z - b.root.position.z))
}

/* ---------- 真实数据拉取（原生 fetch：静默降级，不触发全局错误弹窗） ---------- */
async function fetchStats() {
  const cnt = (d: any): number => {
    const arr = Array.isArray(d) ? d : (d?.items || d?.data || d?.list)
    return Array.isArray(arr) ? arr.length : 0
  }
  const token = sessionStorage.getItem('zhiku_token')
  const get = async (url: string) => {
    try {
      const r = await fetch(url, { headers: token ? { Authorization: `Bearer ${token}` } : {} })
      return r.ok ? await r.json() : null
    } catch { return null }
  }
  const [s1, s2, s3] = await Promise.all([
    get('/api/sessions'), get('/api/docs'), get('/api/spaces'),
  ])
  let live = 0
  if (s1) { kbStats.sessions = String(cnt(s1)); live++ }
  if (s2) { kbStats.docs = String(cnt(s2)); live++ }
  if (s3) { kbStats.spaces = String(cnt(s3)); live++ }
  if (live > 0) {
    liveData.value = true
    log(`已连接知识库：文档 ${kbStats.docs} · 会话 ${kbStats.sessions} · 空间 ${kbStats.spaces}`, 'ok')
  } else {
    kbStats.sessions = '12'; kbStats.docs = '36'; kbStats.spaces = '3'
    liveData.value = false
    log('后端未启动，切换演示数据', 'warn')
  }
}

/* ---------- 小队面板映射 ---------- */
const MOOD: Record<string, string> = {
  idle: '🧋 摸鱼', game: '🎮 游戏中', type: '⌨ 问答生成', gentyping: '✍ 生成回答中',
  stand: '📋 督战', dispatch: '📌 派单中', run: '🏃 出动', work: '🔧 工作中',
  celeb: '✨ 完成', back: '🏃 回工位', patrol: '🧹 巡检中', toTread: '🏃 去跑步', runTread: '🏃 跑步机', fish: '🎣 钓鱼',
  toDog: '🐶 去找旺财', play: '🐶 和旺财玩', toSeat: '🚶 沙发进出',
}
const TEAM_DEF = [
  { key: 'boss', name: '主控宝', role: '编排调度', color: '#ff5c5c' },
  { key: 'fix', name: '检索宝', role: '向量检索', color: '#07c05f' },
  { key: 'mon', name: '问答宝', role: '对话生成', color: '#4d9fff' },
  { key: 'file', name: '文档宝', role: '文档入库', color: '#ffd25e' },
  { key: 'clean', name: '巡检宝', role: '知识库巡检', color: '#7dfff0' },
  { key: 'slack', name: '摸鱼宝', role: '陪聊担当', color: '#ff7eb6' },
]
const WORK_STATES = ['run', 'work', 'celeb', 'back', 'dispatch', 'gentyping']
const teamRowsCalc = computed(() => TEAM_DEF.map(d => ({
  ...d,
  mood: MOOD[bots[d.key]?.state || 'idle'] || '…',
  work: WORK_STATES.includes(bots[d.key]?.state || ''),
})))
let teamTimer = 0

/* ---------- 真实项目事件驱动：文档入库 / Wiki 生成（与其他页面 window 事件联动） ---------- */
function fileBotIngest(name: string, chunks: number) {
  const f = bots.file
  if (!f) return
  void fetchStats()
  log(`文档宝：真实入库《${name}》${chunks ? ` · ${chunks} 片段` : ''}`, 'ok')
  if (f.state !== 'type') { say(f, '收到入库通知！', 1600); return }
  f.state = 'run'; f.seated = false
  emo(f, '📄', 1400, '#ffd25e'); say(f, `《${name}》入库！马上解析`, 2200)
  const rk = racks['Rack_01']
  walkTo(f, rk.obj.position.x, rk.obj.position.z - 0.85, () => {
    f.face = Math.PI; f.state = 'work'
    say(f, chunks ? `已写入 ${chunks} 个片段 ✓` : '已写入知识库 ✓', 2400)
    emo(f, '✦', 1500, '#ffd25e')
    setTimeout(() => {
      f.state = 'back'
      walkTo(f, f.home.x, f.home.z, () => { f.state = 'type'; f.face = f.home.r; f.seated = true })
    }, 2400)
  })
}
function cleanWikiReady(title: string) {
  const c = bots.clean
  if (!c) return
  log(`巡检宝：Wiki《${title}》页面已生成`, 'ok')
  if (c.state !== 'patrol') { say(c, 'Wiki 页面就绪！', 1600); return }
  c.state = 'run'
  emo(c, '📘', 1400, '#7dfff0'); say(c, `《${title}》生成完成，巡检索引`, 2400)
  const rk = racks['Rack_03']
  walkTo(c, rk.obj.position.x, rk.obj.position.z - 0.85, () => {
    c.face = Math.PI; c.state = 'work'
    say(c, '索引健康度 100% ✓', 2200)
    setTimeout(() => { c.state = 'celeb'; c.jump = 1; emo(c, '✦', 1400, '#7dfff0') }, 1800)
    setTimeout(() => { c.state = 'patrol' }, 3200)
  })
}
function onDocIngested(e: Event) {
  const d = (e as CustomEvent).detail || {}
  fileBotIngest(String(d.name || '新文档'), Number(d.chunks) || 0)
}
function onWikiGenerated(e: Event) {
  const d = (e as CustomEvent).detail || {}
  cleanWikiReady(String(d.title || 'Wiki 页面'))
}

/* ---------- 日常行为 ---------- */
const WIN = ['MVP 拿下！', '这波团赢麻了', '上分上分！'], LOSE = ['队友呢？！', '又输…心态崩了', '这游戏没法玩了'], TEAM = ['团战团战！', '开龙开龙！']
function gameEvent() {
  const f = bots.fix
  if (!f || f.state !== 'game') return
  const r = Math.random()
  if (r < 0.38) { f.jump = 1; emo(f, '❤', 1500, '#ff7eb6'); say(f, WIN[Math.floor(Math.random() * WIN.length)]) }
  else if (r < 0.68) {
    f.shake = 1.1; emo(f, '💢'); say(f, LOSE[Math.floor(Math.random() * LOSE.length)])
    if (f.eyeM) f.eyeM.emissive.setHex(RED)
    setTimeout(() => { if (f.state === 'game' && f.eyeM) f.eyeM.emissive.setHex(0x7dff5a) }, 1500)
  } else { emo(f, '♪', 1400, '#7dfff0'); say(f, TEAM[Math.floor(Math.random() * TEAM.length)]) }
}
const PATROL = [[-2.5, -0.7], [-2.5, 2.6], [2.5, 2.6], [2.5, -0.7], [1.3, -0.7], [-1.3, -0.7]]
let patrolI = 0
function cleanLoop() {
  const c = bots.clean; if (!c) return
  if (c.state !== 'patrol') { setTimeout(cleanLoop, 1500); return }
  const wp = PATROL[patrolI % PATROL.length]
  walkTo(c, wp[0], wp[1], () => {
    if (Math.random() < 0.5) say(c, ['巡检向量库…', '索引健康度 100%', '过期缓存已清理'][Math.floor(Math.random() * 3)], 2200)
    setTimeout(() => { patrolI++; cleanLoop() }, 2000)
  })
}
let slackBusy = false
let lastWasDog = false
function slackNext() {
  const s = bots.slack
  if (!s || s.state !== 'idle' || slackBusy) return
  const roll = Math.random()
  // 与旺财互动有冷却：刚玩过一轮就先做别的（避免反复玩显得机械）
  if (roll < (lastWasDog ? 0.08 : 0.28) && dog && ['wander', 'pause'].includes(dog.state)) {
    // 和旺财玩：摸鱼宝起身走到沙发前，旺财摇着尾巴跑过来
    slackBusy = true; lastWasDog = true
    say(s, '旺财！过来玩~', 2600)
    emo(dog, '❤', 1600, '#ff7eb6')
    dog.state = 'play'
    const meet = sp0(s)
    // 旺财停在会合点左前方 0.86m：落位不与摸鱼宝重叠（曾沿狗的来向被分离器一路顶进沙发椅背）
    dogWalkTo(meet.x - 0.3, meet.z + 0.5, () => { if (dog) { dog.state = 'play'; say(dog, '汪汪！', 1600) } })
    leaveSofa(s, () => {
      s.state = 'toDog'
      walkTo(s, meet.x + 0.4, meet.z, () => {
      s.state = 'play'
      s.playAnchor = { x: meet.x + 0.4, z: meet.z }
      if (dog) faceTowards(s, dog.root.position.x, dog.root.position.z)
      say(s, '好乖好乖~', 2600); emo(s, '❤', 1800, '#ff7eb6'); emo(dog, '❤', 1800, '#ff7eb6')
      log('摸鱼宝和旺财玩了一会儿', 'ok')
      setTimeout(() => {
        if (dog) { dog.state = 'pause'; dog.pauseT = 2 }
        s.playAnchor = null
        returnToSofa(s, () => {
          s.state = 'idle'; s.root.rotation.set(0, s.home.r, 0); s.seated = true; slackBusy = false
        })
      }, 3500)
      })
    })
    return
  }
  lastWasDog = false
  if (roll < 0.55) {
    slackBusy = true
    emo(s, '🏃', 1400, '#ffd25e'); say(s, '跑步机上摸个鱼')
    leaveSofa(s, () => {
      s.state = 'toTread'
      walkTo(s, TREAD.x, TREAD.z + 0.95, () => {
      walkRaw(s, TREAD.x, TREAD.z, () => {
        s.root.rotation.set(0, 0, 0); s.face = 0; s.state = 'runTread'; say(s, '边跑边刷剧', 2600)
        setTimeout(() => {
          s.state = 'back'
          walkRaw(s, TREAD.x, TREAD.z + 0.95, () => {
            returnToSofa(s, () => { s.state = 'idle'; s.root.rotation.set(0, s.home.r, 0); s.seated = true; slackBusy = false })
          })
        }, 6000)
      })
      })
    })
    return
  }
  if (roll < 0.5) {
    slackBusy = true
    emo(s, '🎣', 1400, '#7dfff0'); say(s, '愿者上钩…')
    leaveSofa(s, () => {
      s.state = 'fish'
      walkTo(s, FISHSPOT.x, FISHSPOT.z, () => {
      s.root.rotation.set(0, Math.PI, 0); s.face = Math.PI // 面朝 +Z 的鱼缸
      setTimeout(() => {
        returnToSofa(s, () => { s.state = 'idle'; s.root.rotation.set(0, s.home.r, 0); s.seated = true; slackBusy = false })
      }, 6000)
      })
    })
    return
  }
  const m = ['奶茶好喝~', '睡会儿…别吵', '刷会视频'][Math.floor(Math.random() * 3)]
  emo(s, ['🧋', '💤', '📱'][Math.floor(Math.random() * 3)] || '🧋', 1800); say(s, m)
}

/* ---------- 主循环 ---------- */
function tickBot(b: BotCtl, dt: number, t: number) {
  if (b.path.length) {
    const wp = b.path[0]
    const dx = wp.x - b.root.position.x, dz = wp.z - b.root.position.z
    const d = Math.hypot(dx, dz)
    const s = b.speed * dt
    if (d <= s || d < 0.05) {
      // 步进内直接吸附到路径点（后台大 dt 也不会越过来回震荡）
      b.root.position.x = wp.x; b.root.position.z = wp.z
      b.path.shift()
      if (!b.path.length) { const cb = b.onArrive; b.onArrive = null; if (cb) cb() }
    } else {
      b.root.position.x += (dx / d) * s; b.root.position.z += (dz / d) * s
      b.face = Math.atan2(-dx, -dz)
    }
    b.root.rotation.set(0, b.root.rotation.y + Math.atan2(Math.sin(b.face - b.root.rotation.y), Math.cos(b.face - b.root.rotation.y)) * Math.min(1, dt * 16), 0)
    b.root.position.y = Math.abs(Math.sin(t * 9)) * 0.025
    // 行走步态：对侧手臂/腿交替摆动（髋枢轴迈步，鞋随腿摆）
    const sw = Math.sin(t * 9) * 0.7
    if (b.armL) { b.armL.rotation.x = sw; b.armL.rotation.z = 0 }
    if (b.armR) { b.armR.rotation.x = -sw; b.armR.rotation.z = 0 }
    if (b.legL) b.legL.rotation.x = -sw * 0.85
    if (b.legR) b.legR.rotation.x = sw * 0.85
    if (b.body) b.body.rotation.x = THREE.MathUtils.damp(b.body.rotation.x, -0.04, 8, dt)
  } else {
    const turn = Math.atan2(Math.sin(b.face - b.root.rotation.y), Math.cos(b.face - b.root.rotation.y))
    b.root.rotation.set(0, b.root.rotation.y + turn * Math.min(1, dt * 12), 0)
    // play 状态位置锚定：和旺财互动时钉在会合点，防止被路过者顶进沙发
    if (b.state === 'play' && b.playAnchor) {
      b.root.position.x = THREE.MathUtils.damp(b.root.position.x, b.playAnchor.x, 6, dt)
      b.root.position.z = THREE.MathUtils.damp(b.root.position.z, b.playAnchor.z, 6, dt)
    }
    // 坐姿：髋部落到椅面 + 双腿前摆；站立归零
    const seatTarget = b.seated ? b.home.seatY : 0
    b.root.position.y = THREE.MathUtils.damp(b.root.position.y, seatTarget, 8, dt)
    const legTarget = b.seated ? 0.7 : 0
    if (b.legL) b.legL.rotation.x = THREE.MathUtils.damp(b.legL.rotation.x, legTarget, 8, dt)
    if (b.legR) b.legR.rotation.x = THREE.MathUtils.damp(b.legR.rotation.x, legTarget, 8, dt)
    /* ---- 独立动作姿态：每个状态专属的身体倾斜与手臂姿势 ---- */
    let lean = 0, aL = 0, aR = 0, aLz = 0, aRz = 0
    if (b.state === 'game') {
      // 打游戏：身体前倾盯屏，双手前握（微微搓动），肩内收
      lean = -0.1
      aL = 1.0 + Math.sin(t * 13) * 0.05
      aR = 1.0 + Math.sin(t * 15 + 1) * 0.05
      aLz = 0.2; aRz = -0.2
    } else if (b.state === 'type' || b.state === 'gentyping') {
      // 打字：身体前倾，双手悬在键盘上快速交替敲击
      lean = -0.08
      const sp = b.state === 'gentyping' ? 16 : 11
      aL = 1.42 + Math.sin(t * sp) * 0.09
      aR = 1.42 + Math.sin(t * (sp + 2) + 1.5) * 0.09
    } else if (b.state === 'work') {
      // 修机柜：双手高举贴柜，伴随小幅检修抖动
      lean = -0.12
      aL = 1.5 + Math.sin(t * 10) * 0.07
      aR = 1.5 + Math.sin(t * 11 + 1) * 0.07
    } else if (b.state === 'runTread') {
      lean = -0.05
      aR = Math.sin(t * 14) * 0.8
      aL = -Math.sin(t * 14) * 0.8
      b.root.position.y = Math.abs(Math.sin(t * 12)) * 0.05
    } else if (b.state === 'fish') {
      // 钓鱼：单手持竿
      lean = -0.04
      aR = 1.3; aL = 0.15
    } else if (b.state === 'celeb') {
      // 庆祝：双臂高举过头
      aL = 2.9; aR = 2.9
    } else if (b.seated && b.key === 'slack') {
      // 沙发瘫：身体微微后仰，手臂放松搭着
      lean = 0.02
      aL = 0.12; aR = 0.12
    } else {
      aL *= 0.9; aR *= 0.9
    }
    // 身体倾斜（绕自身左右轴，随朝向正确倾斜）
    if (b.body) b.body.rotation.x = THREE.MathUtils.damp(b.body.rotation.x, lean, 8, dt)
    // 手臂平滑过渡到目标姿势
    if (b.armL) {
      b.armL.rotation.x = THREE.MathUtils.damp(b.armL.rotation.x, aL, 10, dt)
      b.armL.rotation.z = THREE.MathUtils.damp(b.armL.rotation.z, aLz, 8, dt)
    }
    if (b.armR) {
      b.armR.rotation.x = THREE.MathUtils.damp(b.armR.rotation.x, aR, 10, dt)
      b.armR.rotation.z = THREE.MathUtils.damp(b.armR.rotation.z, aRz, 8, dt)
    }
  }
  if (b.jump > 0) {
    b.jump -= dt * 2.6
    b.root.position.y = Math.max(0, Math.sin((1 - Math.max(0, b.jump)) * Math.PI) * 0.16)
  }
  // 情绪只允许轻微点头，严禁把身体转倒或无限水平漂移
  b.root.rotation.z = b.shake > 0 ? Math.sin(t * 42) * 0.035 : 0
  if (b.shake > 0) b.shake -= dt
  // 朝向角归一到 [-π, π]，避免长时间运行的角度累加漂移
  if (b.root.rotation.y > Math.PI || b.root.rotation.y < -Math.PI) {
    b.root.rotation.y = Math.atan2(Math.sin(b.root.rotation.y), Math.cos(b.root.rotation.y))
    b.face = Math.atan2(Math.sin(b.face), Math.cos(b.face))
  }
  const p = b.root.position
  // 碰撞解算：坐姿（坐在椅/沙发上）、跑步机、沙发进出编排(toSeat)属于故意落座/上座，豁免
  if (!b.seated && b.state !== 'runTread' && b.state !== 'toTread' && b.state !== 'toSeat') resolveCollisions(p, 0.28)
  if (b.saySpr) {
    b.saySpr.position.set(p.x, p.y + 1.62, p.z); b.sayT -= dt
    if (b.sayT <= 0) { scene.remove(b.saySpr); b.saySpr = null }
  }
  if (b.emoSpr) {
    b.emoSpr.position.set(p.x, p.y + 2.0, p.z); b.emoT -= dt
    if (b.emoT <= 0) { scene.remove(b.emoSpr); b.emoSpr = null }
  }
}
function simulate() {
  const dt = Math.min(0.3, clock.getDelta())
  simTime += dt
  const t = simTime
  for (const k of Object.keys(bots)) {
    const bot = bots[k]
    tickBot(bot, dt, t)
    if (!Number.isFinite(bot.root.position.x + bot.root.position.y + bot.root.position.z)) {
      bot.root.position.set(bot.home.x, 0, bot.home.z)
      bot.path = []
      bot.state = bot.key === 'fix' ? 'game' : bot.key === 'clean' ? 'patrol' : 'idle'
      log(bot.key + ' 已安全回到工位（姿态保护）', 'warn')
    }
  }
  separateBodies()
  tickDog(dt, t)
  // 简介卡实时贴合角色：每帧重新投影（角色走动/相机旋转/窗口缩放都跟随）
  if (profile.value && profileAnchor) {
    const dy = profileAnchor.kind === 'dog' ? 0.6 : profileAnchor.kind === 'rack' ? 2.2 : 1.0
    const pos = profileAnchor.kind === 'dog'
      ? dog?.root?.position
      : profileAnchor.kind === 'rack'
        ? racks[profileAnchor.key]?.obj?.position
        : bots[profileAnchor.key]?.root?.position
    if (pos) placeCardNear(pos, dy)
    else closeProfile()
  }
  hoverAcc += dt
  if (hoverAcc > 0.15 && lastHover) { hoverAcc = 0; processHover(lastHover) }
}

/** 碰撞解算：把身体推出所有家具碰撞盒（圆形近似），杜绝与场景穿模（p 只需带 x/z，普通坐标对象也可用） */
function resolveCollisions(p: { x: number; z: number }, radius = 0.28) {
  if (!officeEnv) return
  for (const c of officeEnv.colliders) {
    const cx = Math.max(c.minX, Math.min(p.x, c.maxX))
    const cz = Math.max(c.minZ, Math.min(p.z, c.maxZ))
    const dx = p.x - cx, dz = p.z - cz
    const d = Math.hypot(dx, dz)
    if (d >= radius) continue
    if (d < 1e-4) {
      // 中心陷入盒内：沿最浅穿透方向推出
      const l = p.x - c.minX, r2 = c.maxX - p.x, tp = p.z - c.minZ, bt = c.maxZ - p.z
      const m = Math.min(l, r2, tp, bt)
      if (m === l) p.x = c.minX - radius
      else if (m === r2) p.x = c.maxX + radius
      else if (m === tp) p.z = c.minZ - radius
      else p.z = c.maxZ + radius
    } else {
      p.x = cx + dx / d * radius
      p.z = cz + dz / d * radius
    }
  }
}

/** 角色间软分离：防止互相穿模（狗也会被推开） */
function separateBodies() {
  const bodies: Array<{ p: THREE.Vector3; fixed: boolean }> = []
  for (const k of Object.keys(bots)) bodies.push({ p: bots[k].root.position, fixed: !!bots[k].seated })
  if (dog) bodies.push({ p: dog.root.position, fixed: false })
  const MIN = 0.55
  for (let i = 0; i < bodies.length; i++)
    for (let j = i + 1; j < bodies.length; j++) {
      const A = bodies[i], B = bodies[j]
      // 坐着的宝固定不动（否则会被路过者推出工位、卡进桌椅）：
      // 双方都在地面才互推；一方坐着一方行走时只推行走者
      if (Math.abs(A.p.y - B.p.y) > 0.12) continue
      if (A.fixed && B.fixed) continue
      let dx = B.p.x - A.p.x, dz = B.p.z - A.p.z
      let d = Math.hypot(dx, dz)
      if (d > MIN) continue
      if (d < 1e-3) { const a2 = Math.random() * Math.PI * 2; dx = Math.cos(a2); dz = Math.sin(a2); d = 1 }
      const push = MIN - d
      const nx = dx / d, nz = dz / d
      if (!A.fixed) { A.p.x -= nx * push * (B.fixed ? 1 : 0.5); A.p.z -= nz * push * (B.fixed ? 1 : 0.5) }
      if (!B.fixed) { B.p.x += nx * push * (A.fixed ? 1 : 0.5); B.p.z += nz * push * (A.fixed ? 1 : 0.5) }
    }
}

/* ---------- 拾取与悬停（点击看简介 / 悬停追狗） ---------- */
const ray = new THREE.Raycaster(), ptr = new THREE.Vector2()
let lastHover: { x: number; y: number } | null = null
let hoverAcc = 0
let downPos: { x: number; y: number } | null = null
function pickAt(cx: number, cy: number): { kind: 'bot' | 'dog' | 'rack'; key: string } | null {
  if (!renderer) return null
  const r = renderer.domElement.getBoundingClientRect()
  // 第一优先：屏幕空间拾取——点击点 56px 内的角色直接命中（默认视角下角色很小，射线精确命中太难）
  const wp = new THREE.Vector3()
  const project = (pos: THREE.Vector3, dy: number) => {
    wp.copy(pos); wp.y += dy; wp.project(camera)
    return { x: r.left + (wp.x + 1) / 2 * r.width, y: r.top + (1 - (wp.y + 1) / 2) * r.height }
  }
  let best: { kind: 'bot' | 'dog'; key: string; d: number } | null = null
  const TOL = 80
  for (const k of Object.keys(bots)) {
    const s = project(bots[k].root.position, 0.7)
    const d = Math.hypot(cx - s.x, cy - s.y)
    if (d < TOL && (!best || d < best.d)) best = { kind: 'bot', key: k, d }
  }
  if (dog) {
    const s = project(dog.root.position, 0.3)
    const d = Math.hypot(cx - s.x, cy - s.y)
    if (d < TOL && (!best || d < best.d)) best = { kind: 'dog', key: 'dog', d }
  }
  if (best) return { kind: best.kind, key: best.key }
  // 第二优先：机柜（屏幕空间 + 射线双判定）
  for (const k of Object.keys(racks)) {
    const s = project(racks[k].obj.position, 1.1)
    const d = Math.hypot(cx - s.x, cy - s.y)
    if (d < 90) return { kind: 'rack', key: k }
  }
  ptr.x = ((cx - r.left) / r.width) * 2 - 1
  ptr.y = -((cy - r.top) / r.height) * 2 + 1
  ray.setFromCamera(ptr, camera)
  const hits = ray.intersectObjects(Object.keys(racks).map(k => racks[k].obj), true)
  for (const h of hits) {
    let o: THREE.Object3D | null = h.object
    while (o) {
      if (o.userData?.rackId) return { kind: 'rack', key: o.userData.rackId as string }
      o = o.parent
    }
  }
  return null
}
function processHover(e: { x: number; y: number }) {
  if (!renderer) return
  const r = renderer.domElement.getBoundingClientRect()
  const wp = new THREE.Vector3()
  const near = (pos: THREE.Vector3, dy: number, tol: number) => {
    wp.copy(pos); wp.y += dy; wp.project(camera)
    const sx = r.left + (wp.x + 1) / 2 * r.width, sy = r.top + (1 - (wp.y + 1) / 2) * r.height
    return Math.hypot(e.x - sx, e.y - sy) < tol
  }
  let over = false
  for (const k of Object.keys(bots)) if (near(bots[k].root.position, 0.55, 64)) over = true
  let dogHovered = false
  if (dog && near(dog.root.position, 0.3, 72)) { over = true; dogHovered = true }
  renderer.domElement.style.cursor = over ? 'pointer' : ''
  if (dogHovered && dog && ['wander', 'pause'].includes(dog.state) && dog.fleeCd <= 0) {
    // 逃跑方向：远离鼠标在地面上的投影点
    ptr.x = ((e.x - r.left) / r.width) * 2 - 1
    ptr.y = -((e.y - r.top) / r.height) * 2 + 1
    ray.setFromCamera(ptr, camera)
    const ground = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0)
    const hitP = new THREE.Vector3()
    ray.ray.intersectPlane(ground, hitP)
    dogFlee(hitP.x, hitP.z)
  }
}

function loop() {
  rafId = requestAnimationFrame(loop)
  controls.update()
  renderer.render(scene, camera)
}

/* ---------- 业务导视与角色可读性（不依赖模型文字） ---------- */
/* ---------- 项目内固定视角：首屏可读，用户不必找模型 ---------- */
const cameraView = ref<'overview' | 'work' | 'lounge'>('overview')
function setCameraView(view: 'overview' | 'work' | 'lounge') {
  cameraView.value = view
  const views = {
    overview: { position: [-5.5, 6.8, 12.8], target: [0, 0.72, 0] },
    work: { position: [-7.4, 3.3, 4.8], target: [-3.7, 0.75, -1.6] },
    lounge: { position: [6.8, 3.8, -7.8], target: [2.35, 0.65, -3.15] },
  }
  const v = views[view]
  camera.position.set(v.position[0], v.position[1], v.position[2])
  controls.target.set(v.target[0], v.target[1], v.target[2])
  controls.update()
}

/* ---------- 初始化 ---------- */
function initScene() {
  const el = stageRef.value!
  scene = new THREE.Scene()
  scene.background = new THREE.Color(0xe9edf3)
  camera = new THREE.PerspectiveCamera(42, 1, 0.1, 100)
  camera.position.set(-5.5, 6.8, 12.8)
  renderer = new THREE.WebGLRenderer({ antialias: true })
  renderer.shadowMap.enabled = true
  renderer.shadowMap.type = THREE.PCFSoftShadowMap
  renderer.toneMapping = THREE.ACESFilmicToneMapping
  renderer.toneMappingExposure = 1.05
  document.title = 'Trae宝办公室 v6 · 知库'
  el.appendChild(renderer.domElement)
  // 多开 /office 标签页可能挤掉 WebGL 上下文：给出明确提示而非"页面点不动"
  renderer.domElement.addEventListener('webglcontextlost', (e) => {
    e.preventDefault()
    loadError.value = '3D 渲染上下文已丢失（可能是开了多个办公室标签页）——请关闭多余的办公室标签页后刷新本页'
  })

  controls = new OrbitControls(camera, renderer.domElement)
  controls.target.set(0, 0.72, 0.0)
  controls.enableDamping = true
  controls.maxPolarAngle = Math.PI * 0.485
  controls.minDistance = 3; controls.maxDistance = 24

  scene.add(new THREE.HemisphereLight(0xffffff, 0x8fa0b8, 1.25))
  const sun = new THREE.DirectionalLight(0xfff4e0, 2.0)
  sun.position.set(-5, 10, 6); sun.castShadow = true
  sun.shadow.mapSize.set(2048, 2048)
  sun.shadow.camera.left = -10; sun.shadow.camera.right = 10
  sun.shadow.camera.top = 10; sun.shadow.camera.bottom = -10
  sun.shadow.camera.far = 45; sun.shadow.bias = -0.0004
  scene.add(sun)

  const resize = () => {
    const w = el.clientWidth, h = el.clientHeight
    if (!w || !h) return
    camera.aspect = w / h; camera.updateProjectionMatrix()
    renderer.setSize(w, h)
    renderer.setPixelRatio(Math.min(devicePixelRatio, 2))
  }
  resize()
  stageBox = new ResizeObserver(resize); stageBox.observe(el)

  new GLTFLoader().load(GLB_URL, (gltf: any) => {
    try {
      // 只保留六宝模型与机柜部件；旧场景坐标错误，办公室由项目场景模块统一重建
      const botSources: Record<string, THREE.Object3D> = {}
      for (const key of Object.keys(HOME)) {
        const name = 'Bot_' + key.charAt(0).toUpperCase() + key.slice(1)
        const src = gltf.scene.getObjectByName(name)
        if (!src) throw new Error('缺少角色节点 ' + name)
        botSources[key] = src
      }
      for (let i = 1; i <= 5; i++) {
        const name = `Rack_${String(i).padStart(2, '0')}`
        const group = new THREE.Group()
        const x = -4 + (i - 1) * 2, z = 3.75
        group.position.set(x, 0, z)
        const ledMaterial = new THREE.MeshStandardMaterial({ color: 0x183e2d, emissive: GREEN, emissiveIntensity: 3, roughness: 0.7 })
        const add = (w: number, h: number, d: number, px: number, py: number, pz: number, color: number, m?: THREE.Material) => {
          const mesh = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), m || new THREE.MeshStandardMaterial({ color, roughness: 0.85 }))
          mesh.position.set(px, py, pz); mesh.castShadow = true; mesh.receiveShadow = true; group.add(mesh)
          return mesh
        }
        add(0.76, 0.1, 0.78, 0, 0.05, 0, 0x263243)
        add(0.68, 1.6, 0.7, 0, 0.88, 0, 0x3a424e)
        add(0.76, 0.09, 0.78, 0, 1.72, 0, 0xe4eaf2)
        add(0.56, 1.4, 0.025, 0, 0.88, -0.365, 0x536174)
        const rackLeds: THREE.Object3D[] = []
        for (let s = 0; s < 5; s++) {
          add(0.4, 0.1, 0.025, -0.035, 0.4 + s * 0.24, -0.385, 0x222c38)
          rackLeds.push(add(0.05, 0.045, 0.02, 0.24, 0.4 + s * 0.24, -0.405, 0x183e2d, ledMaterial))
        }
        const beacon = new THREE.MeshStandardMaterial({ color: 0x183e2d, emissive: GREEN, emissiveIntensity: 3, roughness: 0.7 })
        add(0.08, 0.08, 0.08, 0.18, 1.83, 0, 0x183e2d, beacon)
        group.userData.rackId = name
        scene.add(group)
        racks[name] = { obj: group, fault: false, leds: rackLeds, beacon }
      }
      officeEnv = buildOfficeEnvironment(scene)
      // 机柜碰撞体（A* 寻路用）：柜体在 z=3.4..4.2，正面通道 z<3.1 保持可走
      for (let i = 0; i < 5; i++) {
        const rx = -4 + i * 2
        officeEnv.colliders.push({ minX: rx - 0.45, maxX: rx + 0.45, minZ: 3.4, maxZ: 4.2 })
      }
      // 场景模块自带背景机柜装饰隐藏，交互机柜统一使用上面的原生节点，避免重复与遮挡
      const decorativeRacks: THREE.Object3D[] = []
      scene.traverse((o: THREE.Object3D) => {
        if (/^Rack_(Base|Body|Top|Front|Slot|LED)/.test(o.name) && o.parent === scene) decorativeRacks.push(o)
      })
      decorativeRacks.forEach(o => { o.visible = false })
      for (const k of Object.keys(HOME)) {
        const source = botSources[k]
        // GLB 子节点带 home 姿态补偿：源根旋转清零，避免把角色身体旋转到远处；
        // 外层控制器只承担水平朝向与行走，模型局部几何保持原样
        // 保留源根及其子节点的导出旋转补偿，外层控制器只负责朝向与位置
        source.position.set(0, 0, 0)
        const controller = new THREE.Group()
        controller.name = 'Trae_Controller_' + k
        controller.userData.botKey = k
        controller.add(source)
        scene.add(controller)
        botSources[k] = controller
        bots[k] = makeBot(k, source)
        bots[k].root.scale.setScalar(1.1)
      }
      const dogVisual = buildDog()
      dogVisual.root.position.set(2.0, 0, 0.8)
      dog = { root: dogVisual.root, legFL: dogVisual.legFL, legFR: dogVisual.legFR, legBL: dogVisual.legBL, legBR: dogVisual.legBR,
        tail: dogVisual.tail, path: [], state: 'pause', pauseT: 2, face: 0, onArrive: null, fleeCd: 0,
        saySpr: null, sayT: 0, emoSpr: null, emoT: 0 }
      ;(window as any).__traeOffice = { bots, racks, scene, camera, renderer, controls, clock, THREE, getEnv: () => officeEnv, findPath, dog: () => dog }
      bots.fix.state = 'game'; bots.mon.state = 'type'
      bots.boss.state = 'stand'; bots.file.state = 'type'; bots.clean.state = 'patrol'
      bots.fix.seated = true; bots.mon.seated = true; bots.file.seated = true; bots.slack.seated = true
      for (const [name, target] of Object.entries(officeEnv.screens)) {
        if (screens[Number(name.endsWith('1') ? 0 : name.endsWith('2') ? 1 : name === 'Console_Screen' ? 2 : 3)]) {
          // 将原画布动画材质挂到新场景屏幕，保持项目内业务可视化
          const idx = name === 'Gaming_Screen_1' ? 0 : name === 'Gaming_Screen_2' ? 1 : name === 'Console_Screen' ? 2 : 3
          target.mesh.material = new THREE.MeshBasicMaterial({ map: screens[idx].tex })
        }
      }
      log('3D 办公室就绪：六宝小队上岗', 'ok')
      cleanLoop()
      setTimeout(gameEvent, 6000)
    } catch (e: any) {
      loadError.value = '场景初始化失败：' + (e?.message || e)
    }
  }, undefined, (err: any) => {
    loadError.value = '模型加载失败：' + (err?.message || String(err))
  })

  // 点击：机器人/旺财 → 简介卡；机柜 → 派单修障（拖拽旋转不误触）
  onDown = (e: PointerEvent) => { if (e.button === 0) downPos = { x: e.clientX, y: e.clientY } }
  onUp = (e: PointerEvent) => {
    try {
      if (e.button !== 0 || !downPos) return
      const moved = Math.hypot(e.clientX - downPos.x, e.clientY - downPos.y)
      downPos = null
      if (moved > 6) return
      const hit = pickAt(e.clientX, e.clientY)
      if (!hit) { closeProfile(); log('点击未命中角色/机柜', 'warn'); return }
      if (hit.kind === 'bot') openProfile(hit.key)
      else if (hit.kind === 'dog') openDogProfile()
      else if (hit.kind === 'rack') openRackProfile(hit.key)
    } catch (err: any) {
      log('点击处理出错：' + (err?.message || err), 'fault')
    }
  }
  onMove = (e: PointerEvent) => { lastHover = { x: e.clientX, y: e.clientY } }
  renderer.domElement.addEventListener('pointerdown', onDown)
  renderer.domElement.addEventListener('pointerup', onUp)
  renderer.domElement.addEventListener('pointermove', onMove)

  loop()
  simTimer = window.setInterval(simulate, 50)
}

/* 屏幕内容 10fps 刷新 */
let screenTimer = 0, dailyTimer = 0, autoTimer = 0, simTimer = 0
let onDown: ((e: PointerEvent) => void) | null = null
let onUp: ((e: PointerEvent) => void) | null = null
let onMove: ((e: PointerEvent) => void) | null = null

let nextGame = 6, nextAsk = 12

onMounted(() => {
  initScene()
  // 调试钩子：浏览器控制台可用 __officeDebug 做包围盒扫描/状态检查
  ;(window as any).__officeDebug = { get scene() { return scene }, get bots() { return bots }, get env() { return officeEnv } }
  fetchStats()
  window.addEventListener('zhiku:doc-ingested', onDocIngested)
  window.addEventListener('zhiku:wiki-generated', onWikiGenerated)
  teamTimer = window.setInterval(() => { teamRows.value = teamRowsCalc.value }, 800)
  screenTimer = window.setInterval(() => {
    const t = simTime
    const draw = gameOn ? (gameMode === 'lol' ? drawLOL : drawCS) : drawTerm
    draw(screens[0].ctx, t + 2); draw(screens[1].ctx, t)
    drawTerm(screens[2].ctx, t); drawTerm(screens[3].ctx, t + 1)
    screens.forEach(s => s.tex.needsUpdate = true)
    nextGame -= 0.1; if (nextGame <= 0) { gameEvent(); nextGame = 6 + Math.random() * 8 }
  }, 100)
  dailyTimer = window.setInterval(() => {
    slackNext()
    if (bots.boss && bots.boss.state === 'stand' && Math.random() < 0.35)
      say(bots.boss, ['知识库健康度 100%', '检索宝别沉迷游戏', '今天的引用率不错'][Math.floor(Math.random() * 3)], 2400)
  }, 11000)
  autoTimer = window.setInterval(() => {
    if (!autoRun.value || qaBusy) return
    nextAsk -= 1
    if (nextAsk <= 0) { askQuestion(); nextAsk = 14 + Math.random() * 10 }
  }, 1000)
})

/** 沙发前会合锚点：椅背实体前 0.41m 的空地（≥ 碰撞半径 0.28，位置解算不会弹人） */
function sp0(s: { home: { x: number; z: number } }) {
  return { x: s.home.x, z: s.home.z + 0.95 }
}

onBeforeUnmount(() => {
  cancelAnimationFrame(rafId)
  window.removeEventListener('zhiku:doc-ingested', onDocIngested)
  window.removeEventListener('zhiku:wiki-generated', onWikiGenerated)
  clearInterval(teamTimer); clearInterval(screenTimer); clearInterval(dailyTimer); clearInterval(autoTimer); clearInterval(simTimer)
  if (renderer) {
    if (onDown) renderer.domElement.removeEventListener('pointerdown', onDown)
    if (onUp) renderer.domElement.removeEventListener('pointerup', onUp)
    if (onMove) renderer.domElement.removeEventListener('pointermove', onMove)
  }
  stageBox?.disconnect()
  controls?.dispose()
  renderer?.dispose()
  renderer?.domElement.remove()
})
</script>

<style scoped>
.office-page { display: flex; flex-direction: column; height: 100%; padding: 20px 24px; gap: 14px; box-sizing: border-box; }
.office-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 16px; flex-wrap: wrap; }
.office-title { margin: 0; font-size: 16px; font-weight: 500; color: var(--zhiku-ink); display: flex; align-items: center; gap: 8px; }
.ver-badge { font-size: 11px; font-weight: 600; color: var(--zhiku-primary); background: rgba(7, 192, 95, 0.1); border: 1px solid rgba(7, 192, 95, 0.35); border-radius: 4px; padding: 1px 6px; }
.office-sub { margin: 4px 0 0; font-size: 12px; color: var(--zhiku-ink-2); line-height: 18px; }
.src-tag { margin-left: 6px; font-weight: 600; }
.src-tag.is-live { color: var(--zhiku-primary); }
.src-tag.is-demo { color: #f59e0b; }
.office-ops { display: flex; align-items: center; gap: 10px; }
.view-presets { display: flex; gap: 2px; padding: 3px; background: var(--zhiku-muted); border-radius: var(--zhiku-radius-md); }
.view-presets button { border: 0; background: transparent; color: var(--zhiku-ink-2); border-radius: 6px; padding: 5px 9px; font-size: 12px; cursor: pointer; }
.view-presets button.active { background: var(--zhiku-card); color: var(--zhiku-primary); box-shadow: 0 1px 3px rgba(0,0,0,.08); }
.view-presets button:focus-visible { outline: 2px solid var(--zhiku-ring); }
.office-btn {
  border: 1px solid var(--zhiku-border); background: var(--zhiku-card); color: var(--zhiku-ink);
  border-radius: var(--zhiku-radius-md); padding: 7px 14px; font-size: 13px; cursor: pointer;
  font-family: inherit; transition: all 0.15s cubic-bezier(0.16, 1, 0.3, 1);
  box-shadow: 0 1px 3px 0 rgba(0, 0, 0, 0.08);
}
.office-btn:hover:not(:disabled) { border-color: var(--zhiku-primary); color: var(--zhiku-primary); }
.office-btn:disabled { opacity: 0.5; cursor: not-allowed; }
.office-btn:focus-visible { outline: 2px solid var(--zhiku-ring); outline-offset: 1px; }
/* v1.20：故障演练降为次按钮（文字/描边同 office-btn，仅保留警示图标语义） */
.office-btn-warn { color: var(--zhiku-ink-3); border-color: var(--zhiku-border); }
.office-btn-warn:hover:not(:disabled) { color: var(--zhiku-state-warning); border-color: var(--zhiku-state-warning); }
.office-body { flex: 1; min-height: 0; display: flex; gap: 14px; }
.office-stage {
  flex: 1; min-width: 0; position: relative; background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border); border-radius: var(--zhiku-radius-lg);
  overflow: hidden; box-shadow: 0 1px 3px 0 rgba(0, 0, 0, 0.08);
}
.office-stage :deep(canvas) { display: block; }
.office-err {
  position: absolute; inset: 0; display: flex; align-items: center; justify-content: center;
  color: #ef4444; font-size: 13px; background: var(--zhiku-card); padding: 20px; text-align: center;
}
.office-hud { width: 296px; flex: none; display: flex; flex-direction: column; gap: 12px; min-height: 0; }
.hud-card {
  background: var(--zhiku-card); border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-md); padding: 12px 14px;
  box-shadow: 0 1px 3px 0 rgba(0, 0, 0, 0.08);
}
.hud-sec { font-size: 12px; font-weight: 500; color: var(--zhiku-ink-2); margin-bottom: 8px; letter-spacing: 0.04em; }
.hud-stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; }
.hud-stat { text-align: center; background: var(--zhiku-muted); border-radius: var(--zhiku-radius-sm); padding: 6px 2px; }
.hud-stat b { display: block; font-size: 15px; color: var(--zhiku-ink); font-variant-numeric: tabular-nums; }
.hud-stat span { font-size: 11px; color: var(--zhiku-ink-2); }
.hud-stat-hl b { color: var(--zhiku-primary); }
.hud-bot { display: flex; align-items: center; gap: 7px; padding: 3px 6px; font-size: 12.5px; border-radius: var(--zhiku-radius-sm); cursor: pointer; }
.hud-bot:hover { background: var(--zhiku-muted); }
.hud-bot:focus-visible { outline: 2px solid var(--zhiku-ring); outline-offset: 1px; }
.hud-dot { width: 9px; height: 9px; border-radius: 3px; flex: none; }
.hud-bot b { width: 46px; font-weight: 500; color: var(--zhiku-ink); }
.hud-role { font-size: 11px; color: var(--zhiku-ink-3); }
.hud-mood {
  margin-left: auto; font-size: 11px; color: var(--zhiku-ink-2); background: var(--zhiku-muted);
  border-radius: 999px; padding: 1px 8px; white-space: nowrap;
}
.hud-mood.is-work { color: #06794a; background: rgba(7, 192, 95, 0.12); }
.hud-log-card { flex: 1; min-height: 0; display: flex; flex-direction: column; }
.hud-log { flex: 1; overflow-y: auto; min-height: 80px; }
.hud-ev { display: flex; gap: 8px; font-size: 12px; padding: 3px 0; line-height: 18px; }
.hud-ev-t { color: var(--zhiku-ink-3); flex: none; font-variant-numeric: tabular-nums; }
.hud-ev-x { color: var(--zhiku-ink-2); word-break: break-all; }
.hud-ev.ok .hud-ev-x { color: #06794a; }
.hud-ev.fault .hud-ev-x { color: #ef4444; }
.hud-ev.ask .hud-ev-x { color: var(--zhiku-ink); font-weight: 500; }
.hud-ev.warn .hud-ev-x { color: #b45309; }
.hud-ev-empty { color: var(--zhiku-ink-3); font-size: 12px; }
/* ---- 角色简介卡（Marvis 式）---- */
.bot-profile {
  position: absolute; z-index: 30; width: 304px; box-sizing: border-box;
  background: var(--zhiku-card);
  border: 1px solid var(--zhiku-border);
  border-radius: var(--zhiku-radius-lg);
  box-shadow: 0 20px 48px 0 rgba(0, 0, 0, 0.18);
  padding: 14px 16px;
  animation: bpIn 0.18s cubic-bezier(0.16, 1, 0.3, 1);
}
@keyframes bpIn { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: none; } }
.bp-head { display: flex; align-items: center; gap: 10px; }
.bp-avatar { width: 44px; height: 44px; border-radius: 12px; display: flex; align-items: center; justify-content: center; font-size: 22px; flex: none; }
.bp-title { display: flex; flex-direction: column; min-width: 0; }
.bp-title b { font-size: 14px; color: var(--zhiku-ink); }
.bp-en { font-size: 11px; color: var(--zhiku-ink-3); font-weight: 400; margin-left: 6px; font-style: normal; }
.bp-status { font-size: 12px; color: var(--zhiku-ink-2); margin-top: 2px; }
.bp-close { margin-left: auto; border: 0; background: transparent; font-size: 16px; color: var(--zhiku-ink-3); cursor: pointer; line-height: 1; padding: 2px 4px; }
.bp-close:hover { color: var(--zhiku-ink); }
.bp-sec { font-size: 11px; color: var(--zhiku-ink-3); margin: 10px 0 4px; }
.bp-intro { margin: 0; font-size: 12.5px; line-height: 20px; color: var(--zhiku-ink-2); }
.bp-skills { display: flex; flex-wrap: wrap; gap: 6px; }
.bp-chip { font-size: 11px; color: #06794a; background: rgba(7, 192, 95, 0.08); border: 1px solid rgba(7, 192, 95, 0.25); border-radius: 4px; padding: 2px 8px; }
.bp-fault { display: block; width: 100%; margin-top: 10px; border: 1px solid rgba(239, 68, 68, 0.4); background: rgba(239, 68, 68, 0.08); color: #ef4444; border-radius: var(--zhiku-radius-md); padding: 7px 0; font-size: 12.5px; cursor: pointer; font-family: inherit; }
.bp-fault:hover { background: rgba(239, 68, 68, 0.16); }
.bp-fault:focus-visible { outline: 2px solid var(--zhiku-ring); outline-offset: 1px; }
@media (max-width: 1100px) {
  .office-body { flex-direction: column; }
  .office-hud { width: auto; flex-direction: row; flex-wrap: wrap; }
  .hud-card { flex: 1; min-width: 240px; }
  .office-stage { min-height: 420px; }
}
</style>
