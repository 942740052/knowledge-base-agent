import * as THREE from 'three'

export interface ScreenTarget { mesh: THREE.Mesh; texture: THREE.Texture }
export interface OfficeEnvironment {
  screens: Record<string, ScreenTarget>
  colliders: Array<{ minX: number; maxX: number; minZ: number; maxZ: number }>
}

const C = {
  floor: 0xeef1f5, tileA: 0xf6f7fa, tileB: 0xe8edf3, wall: 0xfaf8f3,
  mint: 0xccefe0, green: 0x07c05f, ink: 0x263243, body: 0x3a424e,
  panel: 0x536174, slot: 0x222c38, cap: 0xe4eaf2,
  wood: 0xe6d6b8, pink: 0xffcfe3, blue: 0xc9ddfa, cyan: 0xc5f0e9,
  screen: 0x0d1822, carton: 0xd4b57f, leaf: 0x74c993, sakura: 0xffb7d5,
}
function material(color: number, emissive = 0, strength = 0) {
  return new THREE.MeshStandardMaterial({ color, roughness: 0.88, metalness: 0,
    emissive, emissiveIntensity: strength })
}
function cube(parent: THREE.Object3D, name: string, w: number, h: number, d: number,
  x: number, y: number, z: number, mat: THREE.Material) {
  const mesh = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat)
  mesh.name = name; mesh.position.set(x, y, z)
  mesh.castShadow = true; mesh.receiveShadow = true; parent.add(mesh)
  return mesh
}
function screen(w: number, h: number, x: number, y: number, z: number, ry: number,
  scene: THREE.Scene, name: string, baseY = 0.775): ScreenTarget {
  const canvas = document.createElement('canvas'); canvas.width = 320; canvas.height = 190
  const ctx = canvas.getContext('2d')!
  ctx.fillStyle = '#071b13'; ctx.fillRect(0, 0, 320, 190)
  ctx.fillStyle = '#43e28b'; ctx.font = '600 17px monospace'
  const lines = ['知库 RAG / ready', '┌ retrieve: top_k 8', '├ rerank: enabled', '└ cite: sources']
  lines.forEach((line, i) => ctx.fillText(line, 15, 28 + i * 28))
  ctx.fillStyle = '#07c05f'; ctx.fillRect(15, 148, 270, 5)
  ctx.fillStyle = '#d2f5e3'; ctx.font = '13px monospace'; ctx.fillText('workspace / online', 15, 175)
  const tex = new THREE.CanvasTexture(canvas); tex.colorSpace = THREE.SRGBColorSpace
  const group = new THREE.Group(); group.position.set(x, y, z); group.rotation.y = ry; scene.add(group)
  cube(group, name + '_frame', w + 0.09, h + 0.09, 0.055, 0, 0, 0, material(C.ink))
  // 支架：从桌面(默认 .775)撑到屏幕下沿，消除悬浮
  const standH = (y - h / 2 - 0.045) - baseY
  if (standH > 0.01) cube(group, name + '_stand', 0.09, standH, 0.07, 0, -(h / 2) - 0.045 - standH / 2, 0.01, material(C.ink))
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ map: tex }))
  mesh.name = name; mesh.position.z = -0.031; mesh.rotation.y = Math.PI; group.add(mesh)
  return { mesh, texture: tex }
}
function desk(scene: THREE.Scene, colliders: OfficeEnvironment['colliders'],
  x: number, z: number, width = 1.8, depth = 0.72, ry = 0, color = C.wood) {
  const g = new THREE.Group(); g.position.set(x, 0, z); g.rotation.y = ry; scene.add(g)
  cube(g, 'desk_top', width, 0.09, depth, 0, 0.73, 0, material(color))
  for (const sx of [-1, 1]) for (const sz of [-1, 1])
    cube(g, 'desk_leg', 0.08, 0.69, 0.08, sx * (width / 2 - 0.14), 0.345, sz * (depth / 2 - 0.12), material(C.body))
  cube(g, 'desk_drawer', width * 0.45, 0.24, depth * 0.8, width * 0.2, 0.53, 0, material(0xf5f1e8))
  colliders.push({ minX: x - width / 2 - 0.1, maxX: x + width / 2 + 0.1,
    minZ: z - depth / 2 - 0.1, maxZ: z + depth / 2 + 0.1 })
  return g
}
function chair(scene: THREE.Scene, x: number, z: number, ry: number, color = C.blue) {
  const g = new THREE.Group(); g.position.set(x, 0, z); g.rotation.y = ry; scene.add(g)
  cube(g, 'chair_seat', 0.56, 0.12, 0.5, 0, 0.43, 0, material(color))
  cube(g, 'chair_back', 0.56, 0.6, 0.1, 0, 0.79, 0.24, material(color))
  cube(g, 'chair_post', 0.09, 0.3, 0.09, 0, 0.23, 0, material(C.body))
  cube(g, 'chair_base', 0.46, 0.05, 0.46, 0, 0.07, 0, material(C.body))
  return g
}
function plant(scene: THREE.Scene, x: number, z: number, sakura = false, scale = 1) {
  const g = new THREE.Group(); g.position.set(x, 0, z); g.scale.setScalar(scale); scene.add(g)
  cube(g, 'plant_pot', 0.42, 0.35, 0.42, 0, 0.175, 0, material(0xdde4ee))
  cube(g, 'plant_trunk', 0.11, 0.8, 0.11, 0, 0.75, 0, material(0x9a7b5f))
  const leaf = material(sakura ? C.sakura : C.leaf)
  cube(g, 'plant_leaf_1', 0.75, 0.38, 0.68, 0, 1.2, 0, leaf)
  cube(g, 'plant_leaf_2', 0.48, 0.32, 0.48, 0.16, 1.43, -0.05, leaf)
  cube(g, 'plant_leaf_3', 0.36, 0.23, 0.42, -0.19, 1.35, 0.12, leaf)
  return g
}
function bookshelf(scene: THREE.Scene, x: number, z: number, ry: number) {
  const g = new THREE.Group(); g.position.set(x, 0, z); g.rotation.y = ry; scene.add(g)
  cube(g, 'shelf_frame', 1.1, 1.55, 0.3, 0, 0.78, 0, material(C.wood))
  const colors = [0xff9da8, 0x8fd6c0, 0xf3c969, 0x9fb4f0, 0xc7a8e8, 0x8cd1f0]
  for (let row = 0; row < 3; row++) {
    cube(g, 'shelf_board', 1.12, 0.06, 0.36, 0, 0.24 + row * 0.49, 0, material(0xf7f1e8))
    for (let i = 0; i < 6; i++)
      cube(g, 'book', 0.1, 0.32, 0.25, -0.4 + i * 0.16, 0.44 + row * 0.49, -0.03, material(colors[(i + row) % colors.length]))
  }
}
function vending(scene: THREE.Scene, x: number, z: number, ry: number) {
  const g = new THREE.Group(); g.position.set(x, 0, z); g.rotation.y = ry; scene.add(g)
  cube(g, 'vending_body', 0.82, 1.9, 0.7, 0, 0.95, 0, material(C.cyan))
  cube(g, 'vending_glass', 0.64, 1.2, 0.035, 0, 1.15, -0.37, material(0x173d35, 0x8de8c0, 0.45))
  for (let r = 0; r < 3; r++) for (let i = 0; i < 4; i++)
    cube(g, 'vending_item', 0.1, 0.18, 0.04, -0.24 + i * 0.16, 0.74 + r * 0.33, -0.4,
      material([0xffc9dd, 0x9fd4f7, 0xffe5a0][r]))
  cube(g, 'vending_slot', 0.52, 0.22, 0.035, 0, 0.24, -0.37, material(C.ink))
}
function treadmill(scene: THREE.Scene, x: number, z: number) {
  const g = new THREE.Group(); g.position.set(x, 0, z); scene.add(g)
  cube(g, 'treadmill_base', 0.65, 0.13, 1.15, 0, 0.08, 0, material(C.body))
  cube(g, 'treadmill_belt', 0.48, 0.03, 0.92, 0, 0.16, 0, material(0x222c38))
  for (const sx of [-1, 1]) cube(g, 'treadmill_post', 0.05, 0.82, 0.05, sx * 0.27, 0.5, -0.42, material(C.body))
  cube(g, 'treadmill_bar', 0.65, 0.06, 0.07, 0, 0.93, -0.42, material(C.body))
  cube(g, 'treadmill_screen', 0.28, 0.16, 0.04, 0, 0.91, -0.44, material(C.ink, C.green, 0.4))
}
function sofa(scene: THREE.Scene, x: number, z: number, ry: number) {
  const g = new THREE.Group(); g.position.set(x, 0, z); g.rotation.y = ry; scene.add(g)
  cube(g, 'sofa_base', 1.55, 0.32, 0.72, 0, 0.25, 0, material(C.pink))
  cube(g, 'sofa_back', 1.55, 0.58, 0.18, 0, 0.63, 0.3, material(C.pink))
  for (const sx of [-1, 1]) cube(g, 'sofa_arm', 0.18, 0.44, 0.76, sx * 0.7, 0.44, 0, material(C.pink))
  cube(g, 'sofa_cushion_1', 0.58, 0.12, 0.53, -0.33, 0.46, -0.03, material(0xffe3f0))
  cube(g, 'sofa_cushion_2', 0.58, 0.12, 0.53, 0.33, 0.46, -0.03, material(0xffe3f0))
}
function lamp(scene: THREE.Scene, x: number, z: number) {
  const g = new THREE.Group(); g.position.set(x, 0, z); scene.add(g)
  cube(g, 'lamp_pole', 0.06, 2.2, 0.06, 0, 1.1, 0, material(C.body))
  cube(g, 'lamp_shade', 0.48, 0.18, 0.48, 0, 2.24, 0, material(0xffe6ac, 0xffdfa0, 0.7))
  const light = new THREE.PointLight(0xffe1b0, 5, 5); light.position.set(0, 2.1, 0); g.add(light)
}

/** 办公室资产：米制坐标，角色脸部朝向 -Z，后墙位于 z=+4.4，镜头由正 Z 看向室内。 */
export function buildOfficeEnvironment(scene: THREE.Scene): OfficeEnvironment {
  const env: OfficeEnvironment = { screens: {}, colliders: [] }
  const floor = cube(scene, 'Office_Floor', 11.6, 0.12, 9.2, 0, -0.06, 0, material(C.floor))
  floor.receiveShadow = true
  // 地板棋盘格只保留淡色节奏，不制造大量视觉噪音
  for (let x = -5; x <= 5; x++) for (let z = -4; z <= 4; z++) {
    const tile = cube(scene, 'Floor_Tile', 0.98, 0.012, 0.98, x, 0.007, z, material((x + z) % 2 ? C.tileA : C.tileB))
    tile.castShadow = false
  }
  cube(scene, 'Office_BackWall', 11.6, 1.0, 0.14, 0, 0.5, 4.5, material(C.wall))
  cube(scene, 'Office_LeftHalfWall', 0.14, 1.05, 9.2, -5.8, 0.525, 0, material(C.wall))
  cube(scene, 'Office_RightHalfWall', 0.14, 1.05, 9.2, 5.8, 0.525, 0, material(C.wall))
  cube(scene, 'Wall_MintBand', 11.4, 0.15, 0.04, 0, 1.08, 4.41, material(C.mint))


  // 五个业务柜退到后墙，形成真正的工作流水线而非整屏电脑

  // 检索宝：左侧双屏工位，椅子在桌前，角色面朝 +X
  desk(scene, env.colliders, -4.35, -1.6, 0.75, 1.9, 0, C.wood)
  chair(scene, -3.16, -1.6, Math.PI / 2, C.pink)
  env.screens.Gaming_Screen_1 = screen(0.68, 0.4, -4.0, 1.12, -2.02, -Math.PI / 2, scene, 'Gaming_Screen_1')
  env.screens.Gaming_Screen_2 = screen(0.68, 0.4, -4.0, 1.12, -1.18, -Math.PI / 2, scene, 'Gaming_Screen_2')


  // 问答宝：右侧独立工位，面朝 -X
  desk(scene, env.colliders, 4.35, -1.6, 0.75, 1.65, 0, 0xf5f1e8)
  chair(scene, 3.38, -1.6, -Math.PI / 2, C.blue)
  env.screens.Console_Screen = screen(0.76, 0.43, 4.0, 1.13, -1.6, Math.PI / 2, scene, 'Console_Screen')


  // 主控台：面向正 Z，站在调度屏前
  desk(scene, env.colliders, 0, -0.05, 1.8, 0.62, 0, 0xf5f1e8)
  env.screens.Boss_Screen = screen(0.95, 0.48, 0, 1.2, -0.05, 0, scene, 'Boss_Screen')


  // 文档宝：左前靠窗文档处理位，面朝 +Z
  desk(scene, env.colliders, -3.6, -2.55, 1.65, 0.65, 0, C.wood)
  chair(scene, -3.15, -3.4, Math.PI, 0xffe5ae)
  cube(scene, 'Document_Laptop', 0.45, 0.04, 0.32, -3.6, 0.82, -2.55, material(C.ink))


  // 休闲区：沙发、茶几、绿植、鱼缸，与工位明确分离
  cube(scene, 'Lounge_Rug', 3.2, 0.025, 1.8, 2.35, 0.02, -3.35, material(0xffe3f0))
  sofa(scene, 2.35, -3.15, 0)
  cube(scene, 'Tea_Table', 0.66, 0.35, 0.55, 1.0, 0.2, -3.55, material(C.wood))
  cube(scene, 'Tea_Cup', 0.12, 0.18, 0.12, 1.0, 0.47, -3.55, material(0xffffff))
  plant(scene, 5.15, -3.95, true, 1.1)
  plant(scene, -5.15, -3.9, false, 0.9)
  cube(scene, 'Aquarium_Stand', 0.7, 0.55, 0.55, 4.5, 0.275, -2.85, material(C.wood))
  cube(scene, 'Aquarium_Water', 0.62, 0.46, 0.48, 4.5, 0.8, -2.85, material(0xbfe3ff, 0xa9d8ff, 0.2))
  for (let i = 0; i < 3; i++) cube(scene, 'Fish', 0.13, 0.055, 0.06, 4.32 + i * 0.17, 0.8 + (i % 2) * 0.1, -3.1, material(0xffa45e))

  treadmill(scene, -1.65, -3.0)
  vending(scene, 5.35, 0.15, Math.PI / 2)
  bookshelf(scene, -5.35, 0.15, -Math.PI / 2)
  lamp(scene, 1.3, -3.95)
  // 导视与通道：中间可走，不在行走线上放任何家具


  // 静态道具碰撞体（A* 寻路用；椅子/地毯不阻挡——座位区允许走进并坐下）
  const solid = (x0: number, z0: number, x1: number, z1: number) =>
    env.colliders.push({ minX: x0, maxX: x1, minZ: z0, maxZ: z1 })
  solid(4.9, -0.26, 5.55, 0.56)    // 贩卖机
  solid(-5.5, -0.42, -5.2, 0.72)   // 书架
  solid(-2.0, -3.68, -1.3, -2.32)  // 跑步机（登机由前端 walkRaw 处理）
  solid(1.5, -3.68, 3.2, -3.2)     // 沙发（只挡靠背，座面可入）
  solid(0.62, -3.88, 1.38, -3.22)  // 茶几
  solid(4.08, -3.22, 4.92, -2.48)  // 鱼缸
  solid(-5.5, -4.3, -4.78, -3.5)   // 樱花树
  solid(4.78, -4.3, 5.5, -3.6)     // 绿植
  solid(1.16, -4.06, 1.44, -3.84)  // 落地灯
  return env
}

/* ---------- A* 寻路：0.25m 网格 + 8 向 + 禁切角 + 视线拉直 ---------- */
const GRID = 0.25
const BOUND = { minX: -5.5, maxX: 5.5, minZ: -4.3, maxZ: 4.3 }
const BOT_RADIUS = 0.3

export function findPath(
  env: OfficeEnvironment,
  from: { x: number; z: number },
  to: { x: number; z: number },
): Array<{ x: number; z: number }> {
  const nx = Math.round((BOUND.maxX - BOUND.minX) / GRID)
  const nz = Math.round((BOUND.maxZ - BOUND.minZ) / GRID)
  const cellOf = (x: number, z: number): [number, number] => [
    Math.round((x - BOUND.minX) / GRID), Math.round((z - BOUND.minZ) / GRID),
  ]
  const centerOf = (i: number, j: number) => ({ x: BOUND.minX + i * GRID, z: BOUND.minZ + j * GRID })
  const blocked = new Uint8Array(nx * nz)
  for (const c of env.colliders) {
    const i0 = Math.max(0, Math.floor((c.minX - BOT_RADIUS - BOUND.minX) / GRID))
    const i1 = Math.min(nx - 1, Math.ceil((c.maxX + BOT_RADIUS - BOUND.minX) / GRID))
    const j0 = Math.max(0, Math.floor((c.minZ - BOT_RADIUS - BOUND.minZ) / GRID))
    const j1 = Math.min(nz - 1, Math.ceil((c.maxZ + BOT_RADIUS - BOUND.minZ) / GRID))
    for (let i = i0; i <= i1; i++) for (let j = j0; j <= j1; j++) blocked[i * nz + j] = 1
  }
  const free = (i: number, j: number) => i >= 0 && j >= 0 && i < nx && j < nz && !blocked[i * nz + j]
  const nearestFree = (i0: number, j0: number): [number, number] => {
    if (free(i0, j0)) return [i0, j0]
    for (let r = 1; r < 14; r++)
      for (let di = -r; di <= r; di++)
        for (let dj = -r; dj <= r; dj++) {
          if (Math.max(Math.abs(di), Math.abs(dj)) !== r) continue
          if (free(i0 + di, j0 + dj)) return [i0 + di, j0 + dj]
        }
    return [i0, j0]
  }
  const [si, sj] = nearestFree(...cellOf(from.x, from.z))
  const [ti, tj] = nearestFree(...cellOf(to.x, to.z))
  const start = si * nz + sj, goal = ti * nz + tj
  if (start === goal) return [{ x: to.x, z: to.z }]
  const g = new Float32Array(nx * nz).fill(Infinity)
  const f = new Float32Array(nx * nz).fill(Infinity)
  const prev = new Int32Array(nx * nz).fill(-1)
  const closed = new Uint8Array(nx * nz)
  const open: number[] = [start]
  g[start] = 0; f[start] = Math.hypot(si - ti, sj - tj)
  let found = false
  while (open.length) {
    let bi = 0
    for (let k = 1; k < open.length; k++) if (f[open[k]] < f[open[bi]]) bi = k
    const cur = open.splice(bi, 1)[0]
    if (cur === goal) { found = true; break }
    if (closed[cur]) continue
    closed[cur] = 1
    const ci = (cur / nz) | 0, cj = cur % nz
    for (let di = -1; di <= 1; di++)
      for (let dj = -1; dj <= 1; dj++) {
        if (!di && !dj) continue
        const ni = ci + di, nj = cj + dj
        if (!free(ni, nj)) continue
        // 禁止斜穿两块正交阻挡的夹角
        if (di && dj && (blocked[(ci + di) * nz + cj] || blocked[ci * nz + cj + dj])) continue
        const nid = ni * nz + nj
        const ng = g[cur] + (di && dj ? 1.4142 : 1)
        if (ng < g[nid]) {
          g[nid] = ng; f[nid] = ng + Math.hypot(ni - ti, nj - tj)
          prev[nid] = cur; open.push(nid)
        }
      }
  }
  if (!found) return [{ x: to.x, z: to.z }] // 兜底：不可达时直行（与旧行为一致）
  const cells: number[] = []
  for (let cur = goal; cur >= 0; cur = prev[cur]) cells.push(cur)
  cells.reverse()
  const pts = cells.map(id => centerOf((id / nz) | 0, id % nz))
  pts.push({ x: to.x, z: to.z })
  // 视线拉直：能直达的路径点直接跳过
  const los = (a: { x: number; z: number }, b: { x: number; z: number }) => {
    const steps = Math.max(2, Math.ceil(Math.hypot(b.x - a.x, b.z - a.z) / (GRID * 0.5)))
    for (let s = 1; s < steps; s++) {
      const [i, j] = cellOf(a.x + (b.x - a.x) * s / steps, a.z + (b.z - a.z) * s / steps)
      if (!free(i, j)) return false
    }
    return true
  }
  const out: Array<{ x: number; z: number }> = [pts[0]]
  let anchor = 0
  for (let k = 2; k < pts.length; k++) {
    if (!los(pts[anchor], pts[k])) { out.push(pts[k - 1]); anchor = k - 1 }
  }
  out.push(pts[pts.length - 1])
  if (out.length > 1 && Math.hypot(out[0].x - from.x, out[0].z - from.z) < GRID) out.shift()
  return out.filter((p, i) => i === 0 || Math.hypot(p.x - out[i - 1].x, p.z - out[i - 1].z) > 0.01)
}
