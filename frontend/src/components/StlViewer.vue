<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { STLLoader } from 'three/examples/jsm/loaders/STLLoader.js'
import { Line2 } from 'three/examples/jsm/lines/Line2.js'
import { LineGeometry } from 'three/examples/jsm/lines/LineGeometry.js'
import { LineMaterial } from 'three/examples/jsm/lines/LineMaterial.js'
import { fetchBlob, type Appearance, type HighlightSpec, type PickInfo as PickPayload } from '../api'
import { tr } from '../i18n'
import Icon from './Icon.vue'

const props = defineProps<{
  url: string | null
  loading?: boolean
  highlight?: HighlightSpec | null
  pickUrl?: string | null
  /** 外观覆盖（材质颜色/金属度/粗糙度/透明度），为空时使用默认外观 */
  appearance?: Partial<Appearance> | null
}>()
interface ViewerSection {
  enabled: boolean
  axis: 'x' | 'y' | 'z'
  pos: number
  flip: boolean
}
const emit = defineEmits<{
  (e: 'loaded', info: { triangles: number; dims: [number, number, number] }): void
  (e: 'error', msg: string): void
  (e: 'pick', info: PickPayload | null): void
  (e: 'section', info: ViewerSection): void
}>()

const host = ref<HTMLDivElement | null>(null)
const dimX = ref<HTMLDivElement | null>(null)
const dimY = ref<HTMLDivElement | null>(null)
const dimZ = ref<HTMLDivElement | null>(null)
const scaleBarEl = ref<HTMLDivElement | null>(null)
const scaleTextEl = ref<HTMLSpanElement | null>(null)

const busy = ref(false)
const wireframe = ref(false)
const edgesOn = ref(true)
const autoRotate = ref(false)
const showDims = ref(true)
const isFull = ref(false)
const activeView = ref('iso')
// iOS Safari 等不支持元素全屏的环境，用 CSS 固定定位铺满视口的伪全屏兜底
const pseudoFull = ref(false)
const isFullAny = computed(() => isFull.value || pseudoFull.value)
const coarse = typeof window !== 'undefined' && !!window.matchMedia?.('(pointer: coarse)').matches
const errMsg = ref('')
const hasModel = ref(false)

let renderer: THREE.WebGLRenderer | null = null
let scene: THREE.Scene | null = null
let camera: THREE.PerspectiveCamera | null = null
let controls: OrbitControls | null = null
let mesh: THREE.Mesh | null = null
let edgeLines: THREE.LineSegments | null = null
let grid: THREE.GridHelper | null = null
let axes: THREE.AxesHelper | null = null
let rimLight: THREE.DirectionalLight | null = null
let glowSprite: THREE.Sprite | null = null
let glowTex: THREE.Texture | null = null
let scanMesh: THREE.Mesh | null = null
let hlMesh: THREE.Mesh | null = null
let hlEdges: THREE.LineSegments | null = null
let hlAppliedKey = ''
let hlSeq = 0

// ── 3D 剖切预览（本地裁剪平面 + 剖面轮廓线）──
const secOn = ref(false)
const secAxis = ref<'x' | 'y' | 'z'>('x')
const secPos = ref(0)
const secFlip = ref(false)
let triLocal: Float32Array | null = null
let sectionLine: THREE.LineSegments | null = null
const SEC_AXES: Array<'x' | 'y' | 'z'> = ['x', 'y', 'z']

// ── 面/边拾取（pick.bin，CFPK 格式，坐标与 model.stl 一致）──
interface PickFaceMeta { t: string; a: number; s: number; n: number; nrm?: number[]; r?: number; l?: number; ax?: number[]; p?: number }
interface PickEdgeMeta { t: string; l: number; s: number; n: number; r?: number; closed?: boolean }
interface PickData { faces: PickFaceMeta[]; edges: PickEdgeMeta[]; parts: string[]; nTri: number; pos: Float32Array; triFace: Uint32Array; edgePts: Float32Array }
interface PickHit { kind: 'face' | 'edge'; idx: number; point?: { x: number; y: number; z: number }; nearEdge?: number }
interface PickInfo { kind: 'face' | 'edge'; type: string; tags: string[] }
const FACE_NAMES = computed<Record<string, string>>(() => ({
  plane: tr('平面', 'Plane'), cylinder: tr('圆柱面', 'Cylinder'), cone: tr('圆锥面', 'Cone'), sphere: tr('球面', 'Sphere'), torus: tr('圆环面', 'Torus'),
  bspline: tr('B 样条曲面', 'B-spline surface'), bezier: tr('Bezier 曲面', 'Bezier surface'), revolution: tr('旋转面', 'Surface of revolution'), extrusion: tr('拉伸面', 'Extruded surface'), offset: tr('偏置面', 'Offset surface'), other: tr('曲面', 'Surface'),
}))
const EDGE_NAMES = computed<Record<string, string>>(() => ({
  line: tr('直线', 'Line'), circle: tr('圆', 'Circle'), ellipse: tr('椭圆', 'Ellipse'), bspline: tr('B 样条曲线', 'B-spline curve'), bezier: tr('Bezier 曲线', 'Bezier curve'),
  hyperbola: tr('双曲线', 'Hyperbola'), parabola: tr('抛物线', 'Parabola'), offset: tr('偏置曲线', 'Offset curve'), other: tr('曲线', 'Curve'),
}))
const pickInfo = ref<PickInfo | null>(null)
const pickReady = ref(false)
let pickData: PickData | null = null
let pickSeq = 0
let pickMesh: THREE.Mesh | null = null
let segA = new Float32Array(0)
let segB = new Float32Array(0)
let segEdge = new Uint32Array(0)
let hoverHit: PickHit | null = null
let selHit: PickHit | null = null
let hoverFaceOverlay: THREE.Mesh | null = null
let selFaceOverlay: THREE.Mesh | null = null
let selFaceEdges: THREE.LineSegments | null = null
let hoverEdgeLine: Line2 | null = null
let selEdgeLine: Line2 | null = null
let lineMats: LineMaterial[] = []
let ptrDown: { x: number; y: number; t: number; id: number; btn: number; touch: boolean; moved: boolean } | null = null
let hoverRaf = 0
let hoverPend: { x: number; y: number; touch: boolean } | null = null
const raycaster = new THREE.Raycaster()
const pickNdc = new THREE.Vector2()
const modelCenter = new THREE.Vector3()
let ro: ResizeObserver | null = null
let raf = 0
let loadSeq = 0
let viewGoal: THREE.Vector3 | null = null
let viewDist = 0
let scanT = 1
let scanMinZ = 0
let scanMaxZ = 1
const clock = new THREE.Clock()
const sizeVec = new THREE.Vector3()
const tmpV = new THREE.Vector3()

const VIEW_DIR = new THREE.Vector3(1.0, -1.25, 0.85).normalize()
const VIEWS: Record<string, [number, number, number]> = {
  iso: [1.0, -1.25, 0.85],
  front: [0, -1, 0],
  back: [0, 1, 0],
  left: [-1, 0, 0],
  right: [1, 0, 0],
  top: [0, -0.001, 1],
  bottom: [0, -0.001, -1],
}
const VIEW_BTNS = computed<Array<{ key: string; label: string }>>(() => [
  { key: 'top', label: tr('顶', 'Top') },
  { key: 'left', label: tr('左', 'Left') },
  { key: 'front', label: tr('前', 'Front') },
  { key: 'right', label: tr('右', 'Right') },
  { key: 'back', label: tr('后', 'Back') },
  { key: 'bottom', label: tr('底', 'Bottom') },
])

function themeColor(varName: string, fallback: string): THREE.Color {
  try {
    const v = getComputedStyle(document.documentElement).getPropertyValue(varName).trim()
    if (/^#([0-9a-f]{3}|[0-9a-f]{6})$/i.test(v)) return new THREE.Color(v)
  } catch {
    /* ignore */
  }
  return new THREE.Color(fallback)
}

function init() {
  const el = host.value
  if (!el) return
  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false, preserveDrawingBuffer: true })
  renderer.localClippingEnabled = true
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
  renderer.setSize(el.clientWidth || 600, el.clientHeight || 400)
  renderer.outputColorSpace = THREE.SRGBColorSpace
  renderer.toneMapping = THREE.ACESFilmicToneMapping
  renderer.toneMappingExposure = 1.05
  renderer.domElement.style.display = 'block'
  el.appendChild(renderer.domElement)

  scene = new THREE.Scene()
  scene.background = new THREE.Color(0x060a14)

  camera = new THREE.PerspectiveCamera(40, (el.clientWidth || 600) / (el.clientHeight || 400), 0.1, 100000)
  camera.up.set(0, 0, 1)
  camera.position.set(180, -220, 150)

  controls = new OrbitControls(camera, renderer.domElement)
  controls.enableDamping = true
  controls.dampingFactor = 0.08
  controls.rotateSpeed = 0.9
  controls.zoomSpeed = 1.0
  controls.autoRotateSpeed = 1.6
  controls.addEventListener('start', () => {
    viewGoal = null
    activeView.value = ''
  })

  // 灯光（主光 + 补光 + 主题色氛围轮廓光）
  const hemi = new THREE.HemisphereLight(0xffffff, 0x334155, 1.05)
  scene.add(hemi)
  const key = new THREE.DirectionalLight(0xffffff, 2.2)
  key.position.set(1, -1.4, 1.8)
  scene.add(key)
  const fill = new THREE.DirectionalLight(0xbfdbfe, 1.0)
  fill.position.set(-1.6, 1.0, 0.6)
  scene.add(fill)
  rimLight = new THREE.DirectionalLight(themeColor('--hud', '#38bdf8'), 1.5)
  rimLight.position.set(-0.4, -0.8, -1.4)
  scene.add(rimLight)
  const under = new THREE.DirectionalLight(themeColor('--hud-2', '#6d7cff'), 0.55)
  under.position.set(0.6, 1.2, -0.9)
  scene.add(under)

  // 面/边拾取指针事件（与 OrbitControls 共用画布：按下后移动超过阈值视为旋转/平移，不触发拾取）
  const dom = renderer.domElement
  dom.addEventListener('pointerdown', onPointerDown)
  dom.addEventListener('pointermove', onPointerMove)
  dom.addEventListener('pointerup', onPointerUp)
  dom.addEventListener('pointercancel', onPointerCancel)
  dom.addEventListener('pointerleave', onPointerLeave)

  ro = new ResizeObserver(resize)
  ro.observe(el)
  clock.start()
  animate()
}

function resize() {
  const el = host.value
  if (!el || !renderer || !camera) return
  const w = el.clientWidth || 1
  const h = el.clientHeight || 1
  renderer.setSize(w, h)
  camera.aspect = w / h
  camera.updateProjectionMatrix()
  for (const m of lineMats) m.resolution.set(w, h)
}

function animate() {
  raf = requestAnimationFrame(animate)
  if (!renderer || !scene || !camera) return
  const dt = Math.min(clock.getDelta(), 0.1)
  if (viewGoal) {
    camera.position.lerp(viewGoal, 1 - Math.pow(0.0008, dt))
    if (camera.position.distanceTo(viewGoal) < Math.max(viewDist * 0.002, 0.001)) {
      camera.position.copy(viewGoal)
      viewGoal = null
    }
  }
  if (controls) {
    controls.autoRotate = autoRotate.value
    controls.update()
  }
  // 载入后扫描光带
  if (scanMesh) {
    if (scanT < 1) {
      scanT = Math.min(1, scanT + dt / 1.15)
      const z = scanMinZ + (scanMaxZ - scanMinZ) * scanT
      scanMesh.position.z = z
      const m = scanMesh.material as THREE.MeshBasicMaterial
      m.opacity = Math.sin(Math.PI * Math.min(scanT, 0.999)) * 0.34
      scanMesh.visible = scanT < 1
    } else {
      scanMesh.visible = false
    }
  }
  renderer.render(scene, camera)
  updateHud()
}

function placeLabel(el: HTMLElement | null, x: number, y: number, z: number, text: string, w: number, h: number) {
  if (!el || !camera) return
  tmpV.set(x, y, z).project(camera)
  const rawX = (tmpV.x * 0.5 + 0.5) * w
  const rawY = (-tmpV.y * 0.5 + 0.5) * h
  // 把标签夹在视口内，避免在手机窄屏上被裁切
  const sx = Math.min(w - 42, Math.max(42, rawX))
  const sy = Math.min(h - 18, Math.max(18, rawY))
  el.style.transform = `translate(${sx.toFixed(1)}px, ${sy.toFixed(1)}px) translate(-50%, -50%)`
  const onScreen = rawX > -w * 0.5 && rawX < w * 1.5 && rawY > -h * 0.5 && rawY < h * 1.5
  el.style.opacity = tmpV.z > -1 && tmpV.z < 1 && onScreen ? '1' : '0'
  if (el.dataset.txt !== text) {
    el.dataset.txt = text
    el.textContent = text
  }
}

function updateHud() {
  if (!camera || !controls || !mesh) return
  const el = host.value
  if (!el) return
  const w = el.clientWidth
  const h = el.clientHeight
  if (!w || !h) return
  const dist = camera.position.distanceTo(controls.target)
  // 比例尺：根据相机距离计算每个像素对应的毫米数，取 1/2/5×10^n 的整刻度
  const worldPerPx = (2 * dist * Math.tan((camera.fov * Math.PI) / 360)) / h
  const targetPx = Math.min(120, Math.max(56, w * 0.13))
  const raw = worldPerPx * targetPx
  const pow = Math.pow(10, Math.floor(Math.log10(Math.max(raw, 1e-6))))
  let nice = pow
  for (const c of [1, 2, 5, 10]) {
    if (pow * c <= raw) nice = pow * c
  }
  const px = nice / worldPerPx
  if (scaleBarEl.value) scaleBarEl.value.style.width = Math.max(12, px).toFixed(1) + 'px'
  if (scaleTextEl.value) {
    const t = (nice >= 10 ? nice.toFixed(0) : String(Number(nice.toPrecision(2)))) + ' mm'
    if (scaleTextEl.value.textContent !== t) scaleTextEl.value.textContent = t
  }
  if (!showDims.value || sizeVec.x <= 0) return
  const pad = viewDist * 0.015 + Math.max(sizeVec.x, sizeVec.y, sizeVec.z) * 0.03
  const sx = sizeVec.x
  const sy = sizeVec.y
  const sz = sizeVec.z
  placeLabel(dimX.value, 0, -sy / 2 - pad, -sz / 2, `X ${sx.toFixed(1)}`, w, h)
  placeLabel(dimY.value, sx / 2 + pad, 0, -sz / 2, `Y ${sy.toFixed(1)}`, w, h)
  placeLabel(dimZ.value, sx / 2 + pad, -sy / 2, 0, `Z ${sz.toFixed(1)}`, w, h)
}

function disposeFx() {
  if (glowSprite) {
    scene?.remove(glowSprite)
    ;(glowSprite.material as THREE.SpriteMaterial).dispose()
    glowSprite = null
  }
  if (glowTex) {
    glowTex.dispose()
    glowTex = null
  }
  if (scanMesh) {
    scene?.remove(scanMesh)
    scanMesh.geometry.dispose()
    ;(scanMesh.material as THREE.Material).dispose()
    scanMesh = null
  }
}

function disposeHighlight() {
  hlSeq++
  hlAppliedKey = ''
  if (hlMesh) {
    scene?.remove(hlMesh)
    hlMesh.geometry.dispose()
    ;(hlMesh.material as THREE.Material).dispose()
    hlMesh = null
  }
  if (hlEdges) {
    scene?.remove(hlEdges)
    hlEdges.geometry.dispose()
    ;(hlEdges.material as THREE.Material).dispose()
    hlEdges = null
  }
}

async function applyHighlight(h: HighlightSpec | null | undefined) {
  const urls = h && Array.isArray(h.urls) ? h.urls.filter(Boolean) : []
  if (!h || !urls.length) {
    disposeHighlight()
    return
  }
  const key = `${h.id}|${urls.join(',')}|${h.color}|${h.mode}`
  if (key === hlAppliedKey) return
  // 若主模型已加载完成但上一次请求在 fly
  disposeHighlight()
  const seq = ++hlSeq
  if (!scene || !hasModel.value) return
  try {
    // 父级节点会同时给出自身与全部子级的几何，逐个拉取后合并为一个网格一次着色
    const blobs = await Promise.all(urls.map((u) => fetchBlob(u)))
    if (seq !== hlSeq) return
    const loader = new STLLoader()
    const parts: Float32Array[] = []
    let total = 0
    for (const blob of blobs) {
      const buf = await blob.arrayBuffer()
      if (seq !== hlSeq) return
      const g = loader.parse(buf)
      const gg = g.index ? g.toNonIndexed() : g
      if (gg !== g) g.dispose()
      const pa = gg.attributes.position as THREE.BufferAttribute | undefined
      if (pa && pa.count > 0) {
        const arr = pa.array as Float32Array
        parts.push(arr)
        total += arr.length
      }
      gg.dispose()
    }
    if (!parts.length) throw new Error('empty')
    const merged = new Float32Array(total)
    let off = 0
    for (const arr of parts) {
      merged.set(arr, off)
      off += arr.length
    }
    const geo = new THREE.BufferGeometry()
    geo.setAttribute('position', new THREE.BufferAttribute(merged, 3))
    geo.translate(-modelCenter.x, -modelCenter.y, -modelCenter.z)
    const tool = h.mode === 'tool'
    const col = new THREE.Color(h.color)
    if (!tool) geo.computeVertexNormals()
    if (!scene) return
    let mat: THREE.Material
    if (tool) {
      // 切除工具体：穿透显示，始终可见
      mat = new THREE.MeshBasicMaterial({
        color: col,
        transparent: true,
        opacity: 0.42,
        depthTest: false,
        depthWrite: false,
        side: THREE.DoubleSide,
      })
    } else {
      // 实体着色：保留明暗关系，叠加在原模型之上
      mat = new THREE.MeshStandardMaterial({
        color: col,
        emissive: col,
        emissiveIntensity: 0.55,
        metalness: 0.15,
        roughness: 0.45,
        transparent: true,
        opacity: 0.86,
        depthTest: true,
        depthWrite: false,
        side: THREE.DoubleSide,
        polygonOffset: true,
        polygonOffsetFactor: -4,
        polygonOffsetUnits: -4,
      })
    }
    const g = new THREE.Mesh(geo, mat)
    g.renderOrder = tool ? 20 : 15
    if (tool) g.visible = true
    hlMesh = g
    scene.add(g)
    if (geo.attributes.position.count <= 180000) {
      const eg = new THREE.EdgesGeometry(geo, 30)
      const em = new THREE.LineBasicMaterial({
        color: col.clone().lerp(new THREE.Color(0xffffff), 0.45),
        transparent: true,
        opacity: tool ? 0.9 : 0.85,
        depthTest: !tool,
        depthWrite: false,
      })
      const ln = new THREE.LineSegments(eg, em)
      ln.renderOrder = tool ? 21 : 16
      hlEdges = ln
      scene.add(ln)
    }
    hlAppliedKey = key
  } catch {
    if (seq === hlSeq) hlAppliedKey = ''
  }
}

// ───────────────────────── 面/边拾取 ─────────────────────────
function fmtNum(n: number, d = 2): string {
  if (!isFinite(n)) return '—'
  const s = n.toFixed(d)
  return s.indexOf('.') >= 0 ? s.replace(/\.?0+$/, '') || '0' : s
}

function axisLabel(v?: number[] | null): string {
  if (!v || v.length < 3) return ''
  const ax = Math.abs(v[0])
  const ay = Math.abs(v[1])
  const az = Math.abs(v[2])
  const m = Math.max(ax, ay, az)
  if (m < 1e-6) return ''
  // 非轴向（斜向）时直接给出分量
  if (m < 0.985) return `(${fmtNum(v[0], 3)}, ${fmtNum(v[1], 3)}, ${fmtNum(v[2], 3)})`
  let s: string
  if (ax >= ay && ax >= az) s = 'X'
  else if (ay >= az) s = 'Y'
  else s = 'Z'
  return ((s === 'X' ? v[0] : s === 'Y' ? v[1] : v[2]) < 0 ? '-' : '+') + s
}

function parsePick(buf: ArrayBuffer): PickData | null {
  if (buf.byteLength < 20) return null
  const dv = new DataView(buf)
  if (dv.getUint8(0) !== 0x43 || dv.getUint8(1) !== 0x46 || dv.getUint8(2) !== 0x50 || dv.getUint8(3) !== 0x4b) return null
  if (dv.getUint32(4, true) !== 1) return null
  const mlen = dv.getUint32(8, true)
  const nTri = dv.getUint32(12, true)
  const nPts = dv.getUint32(16, true)
  const posStart = 20 + mlen
  const triStart = posStart + nTri * 36
  const ptStart = triStart + nTri * 4
  if (posStart > buf.byteLength || ptStart + nPts * 12 > buf.byteLength) return null
  let meta: any
  try {
    meta = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 20, mlen)))
  } catch {
    return null
  }
  if (!meta || typeof meta !== 'object' || !Array.isArray(meta.faces) || !Array.isArray(meta.edges)) return null
  const aligned = posStart % 4 === 0 && triStart % 4 === 0 && ptStart % 4 === 0
  const pos = aligned ? new Float32Array(buf, posStart, nTri * 9) : new Float32Array(buf.slice(posStart, triStart))
  const triFace = aligned ? new Uint32Array(buf, triStart, nTri) : new Uint32Array(buf.slice(triStart, ptStart))
  const edgePts = aligned ? new Float32Array(buf, ptStart, nPts * 3) : new Float32Array(buf.slice(ptStart, ptStart + nPts * 12))
  return {
    faces: meta.faces,
    edges: meta.edges,
    parts: Array.isArray(meta.parts) ? meta.parts : [],
    nTri,
    pos,
    triFace,
    edgePts,
  }
}

function disposePickOverlays() {
  setHover(null)
  clearSelOverlay()
  selHit = null
  pickInfo.value = null
  lineMats = []
}

function clearSelOverlay() {
  if (selFaceOverlay) {
    scene?.remove(selFaceOverlay)
    selFaceOverlay.geometry.dispose()
    ;(selFaceOverlay.material as THREE.Material).dispose()
    selFaceOverlay = null
  }
  if (selFaceEdges) {
    scene?.remove(selFaceEdges)
    selFaceEdges.geometry.dispose()
    ;(selFaceEdges.material as THREE.Material).dispose()
    selFaceEdges = null
  }
  if (selEdgeLine) {
    scene?.remove(selEdgeLine)
    selEdgeLine.geometry.dispose()
    const m = selEdgeLine.material as LineMaterial
    lineMats = lineMats.filter((x) => x !== m)
    m.dispose()
    selEdgeLine = null
  }
}

function clearHoverOverlay() {
  if (hoverFaceOverlay) {
    scene?.remove(hoverFaceOverlay)
    hoverFaceOverlay.geometry.dispose()
    ;(hoverFaceOverlay.material as THREE.Material).dispose()
    hoverFaceOverlay = null
  }
  if (hoverEdgeLine) {
    scene?.remove(hoverEdgeLine)
    hoverEdgeLine.geometry.dispose()
    const m = hoverEdgeLine.material as LineMaterial
    lineMats = lineMats.filter((x) => x !== m)
    m.dispose()
    hoverEdgeLine = null
  }
}

function disposePick() {
  pickSeq++
  disposePickOverlays()
  pickData = null
  pickReady.value = false
  if (pickMesh) {
    pickMesh.geometry.dispose()
    ;(pickMesh.material as THREE.Material).dispose()
    pickMesh = null
  }
  segA = new Float32Array(0)
  segB = new Float32Array(0)
  segEdge = new Uint32Array(0)
  if (hoverRaf) {
    cancelAnimationFrame(hoverRaf)
    hoverRaf = 0
  }
  hoverPend = null
  ptrDown = null
}

function buildPickGeometry() {
  const d = pickData
  if (!d || !scene) return
  if (pickMesh) {
    pickMesh.geometry.dispose()
    ;(pickMesh.material as THREE.Material).dispose()
    pickMesh = null
  }
  const cx = modelCenter.x
  const cy = modelCenter.y
  const cz = modelCenter.z
  // 射线检测用的三角网格（不可见，不加入场景，局部坐标即居中后的模型坐标）
  const nTri = d.nTri
  const gpos = new Float32Array(nTri * 9)
  for (let i = 0; i < gpos.length; i += 3) {
    gpos[i] = d.pos[i] - cx
    gpos[i + 1] = d.pos[i + 1] - cy
    gpos[i + 2] = d.pos[i + 2] - cz
  }
  const geo = new THREE.BufferGeometry()
  geo.setAttribute('position', new THREE.BufferAttribute(gpos, 3))
  geo.computeBoundingSphere()
  geo.computeBoundingBox()
  pickMesh = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ side: THREE.DoubleSide }))
  pickMesh.updateMatrixWorld(true)

  // 边折线段（每段两端点，居中坐标）
  let totalSeg = 0
  for (const e of d.edges) totalSeg += Math.max(0, (e.n || 0) - 1)
  segA = new Float32Array(totalSeg * 3)
  segB = new Float32Array(totalSeg * 3)
  segEdge = new Uint32Array(totalSeg)
  let k = 0
  for (let ei = 0; ei < d.edges.length; ei++) {
    const e = d.edges[ei]
    const s = e.s || 0
    const n = e.n || 0
    for (let i = 0; i < n - 1; i++) {
      const p0 = (s + i) * 3
      const p1 = (s + i + 1) * 3
      const o = k * 3
      segA[o] = d.edgePts[p0] - cx
      segA[o + 1] = d.edgePts[p0 + 1] - cy
      segA[o + 2] = d.edgePts[p0 + 2] - cz
      segB[o] = d.edgePts[p1] - cx
      segB[o + 1] = d.edgePts[p1 + 1] - cy
      segB[o + 2] = d.edgePts[p1 + 2] - cz
      segEdge[k] = ei
      k++
    }
  }
  pickReady.value = true
}

async function loadPick(url: string | null) {
  const seq = ++pickSeq
  disposePickOverlays()
  pickData = null
  pickReady.value = false
  if (pickMesh) {
    pickMesh.geometry.dispose()
    ;(pickMesh.material as THREE.Material).dispose()
    pickMesh = null
  }
  segA = new Float32Array(0)
  segB = new Float32Array(0)
  segEdge = new Uint32Array(0)
  if (!url || !scene || !hasModel.value) return
  try {
    const blob = await fetchBlob(url)
    if (seq !== pickSeq) return
    const buf = await blob.arrayBuffer()
    if (seq !== pickSeq) return
    const d = parsePick(buf)
    if (!d) return
    pickData = d
    buildPickGeometry()
  } catch {
    // 无拾取数据（旧版本 / 预览 / 离线）时静默降级，仍可正常查看模型
  }
}

function describePick(hit: PickHit): PickInfo | null {
  const d = pickData
  if (!d) return null
  if (hit.kind === 'face') {
    const f = d.faces[hit.idx]
    if (!f) return null
    const tags: string[] = []
    if (typeof f.a === 'number') tags.push(tr(`面积 ${fmtNum(f.a, 2)} mm²`, `Area ${fmtNum(f.a, 2)} mm²`))
    if (f.t === 'plane' && f.nrm) {
      const al = axisLabel(f.nrm)
      if (al) tags.push(tr(`法向 ${al}`, `Normal ${al}`))
    }
    if ((f.t === 'cylinder' || f.t === 'sphere' || f.t === 'cone' || f.t === 'torus') && typeof f.r === 'number') {
      tags.push(`Ø${fmtNum(f.r * 2, 2)}`)
    }
    if (f.t === 'cylinder') {
      if (typeof f.l === 'number') tags.push(tr(`高 ${fmtNum(f.l, 2)} mm`, `Height ${fmtNum(f.l, 2)} mm`))
      if (f.ax) {
        const al = axisLabel(f.ax)
        if (al) tags.push(tr(`轴向 ${al}`, `Axis ${al}`))
      }
    }
    if (typeof f.p === 'number' && d.parts && d.parts.length > 1) {
      const name = (d.parts[f.p] || '').trim()
      tags.push(tr(`零件 ${f.p + 1}/${d.parts.length}${name ? ' · ' + name : ''}`, `Part ${f.p + 1}/${d.parts.length}${name ? ' · ' + name : ''}`))
    }
    return { kind: 'face', type: FACE_NAMES.value[f.t] || f.t || tr('面', 'Face'), tags }
  }
  const e = d.edges[hit.idx]
  if (!e) return null
  const tags: string[] = []
  if (typeof e.l === 'number') tags.push(tr(`长度 ${fmtNum(e.l, 2)} mm`, `Length ${fmtNum(e.l, 2)} mm`))
  if ((e.t === 'circle' || e.t === 'ellipse') && typeof e.r === 'number') {
    tags.push(e.t === 'circle' ? `R ${fmtNum(e.r, 2)} (Ø${fmtNum(e.r * 2, 2)})` : `R ${fmtNum(e.r, 2)}`)
  }
  if (e.t === 'circle') tags.push(e.closed ? tr('整圆', 'Full circle') : tr('圆弧', 'Arc'))
  else if (e.t === 'ellipse') tags.push(e.closed ? tr('整椭圆', 'Full ellipse') : tr('椭圆弧', 'Ellipse arc'))
  return { kind: 'edge', type: EDGE_NAMES.value[e.t] || e.t || tr('边', 'Edge'), tags }
}

function setHover(hit: PickHit | null) {
  const same = hit && hoverHit ? hit.kind === hoverHit.kind && hit.idx === hoverHit.idx : !hit && !hoverHit
  if (same) return
  hoverHit = hit
  clearHoverOverlay()
  const dom = renderer?.domElement
  if (dom) dom.style.cursor = hit ? 'pointer' : ''
  if (!hit || !pickData || !scene) return
  if (hit.kind === 'face') {
    const m = makeFaceOverlay(hit.idx, false)
    if (m) {
      hoverFaceOverlay = m
      scene.add(m)
    }
  } else {
    const l = makeEdgeLine(hit.idx, 0xfde68a, 2.4, 0.95, true, 22)
    if (l) {
      hoverEdgeLine = l
      scene.add(l)
    }
  }
}

/** 边的采样点质心（模型坐标） */
function edgeCentroid(e: PickEdgeMeta): [number, number, number] {
  const d = pickData
  if (!d) return [modelCenter.x, modelCenter.y, modelCenter.z]
  const s = e.s || 0
  const n = Math.max(1, e.n || 0)
  let x = 0
  let y = 0
  let z = 0
  for (let i = 0; i < n; i++) {
    const o = (s + i) * 3
    x += d.edgePts[o]
    y += d.edgePts[o + 1]
    z += d.edgePts[o + 2]
  }
  return [x / n, y / n, z / n]
}

/** 边拾取的推荐搜索半径（mm）：倒圆/倒角时用于 near 选择器 */
function edgeTol(e: PickEdgeMeta): number {
  if (e.t === 'line') return Math.max(1.5, (e.l || 0) * 0.25)
  return Math.max(1.5, (e.r || (e.l || 6) / 6) * 1.05 + 1)
}

function pickPayload(hit: PickHit | null): PickPayload | null {
  if (!hit) return null
  const info = describePick(hit)
  const d = pickData
  if (!d || !info) return null
  const cx = modelCenter.x
  const cy = modelCenter.y
  const cz = modelCenter.z
  const meta: Record<string, any> = {}
  let center: [number, number, number] = [cx, cy, cz]
  if (hit.kind === 'face') {
    const f = d.faces[hit.idx]
    if (f) {
      meta.t = f.t
      if (f.nrm) meta.nrm = f.nrm
      if (typeof f.r === 'number') meta.r = f.r
      if (typeof f.l === 'number') meta.l = f.l
      if (f.ax) meta.ax = f.ax
    }
    if (hit.point) center = [hit.point.x + cx, hit.point.y + cy, hit.point.z + cz]
    if (hit.nearEdge != null && d.edges[hit.nearEdge]) {
      const e = d.edges[hit.nearEdge]
      meta.edge_t = e.t
      meta.edge_center = edgeCentroid(e)
      meta.edge_tol = edgeTol(e)
      if (typeof e.l === 'number') meta.edge_len = e.l
    }
  } else {
    const e = d.edges[hit.idx]
    if (e) {
      meta.t = e.t
      if (typeof e.r === 'number') meta.r = e.r
      if (typeof e.l === 'number') meta.l = e.l
      if (e.closed != null) meta.closed = !!e.closed
      center = edgeCentroid(e)
      meta.edge_center = center
      meta.edge_tol = edgeTol(e)
      meta.edge_len = e.l
    }
  }
  return { kind: hit.kind, type: info.type, tags: info.tags, center, meta }
}

function setSelected(hit: PickHit | null) {
  clearSelOverlay()
  selHit = hit
  pickInfo.value = hit ? describePick(hit) : null
  // 通知父组件：3D 视区点选了元素（含拾取中心/类型元数据，用于拾取驱动编辑），取消选择时通知 null
  emit('pick', pickPayload(hit))
  if (!hit || !pickData || !scene) return
  if (hit.kind === 'face') {
    const f = pickData.faces[hit.idx]
    const m = makeFaceOverlay(hit.idx, true)
    if (m) {
      selFaceOverlay = m
      scene.add(m)
      if (f && f.n > 0 && f.n <= 9000) {
        const eg = new THREE.EdgesGeometry(m.geometry, 28)
        const em = new THREE.LineBasicMaterial({ color: 0xfde68a, transparent: true, opacity: 0.95, depthTest: false, depthWrite: false })
        const ln = new THREE.LineSegments(eg, em)
        ln.renderOrder = 21
        selFaceEdges = ln
        scene.add(ln)
      }
    }
  } else {
    const l = makeEdgeLine(hit.idx, 0xfbbf24, 4, 1, false, 23)
    if (l) {
      selEdgeLine = l
      scene.add(l)
    }
  }
}

function clearSel() {
  setSelected(null)
}

function makeFaceOverlay(fi: number, sel: boolean): THREE.Mesh | null {
  const d = pickData
  if (!d || !scene) return null
  const f = d.faces[fi]
  if (!f || !f.n) return null
  const cx = modelCenter.x
  const cy = modelCenter.y
  const cz = modelCenter.z
  const gpos = new Float32Array(f.n * 9)
  const base = (f.s || 0) * 9
  for (let i = 0; i < gpos.length; i += 3) {
    gpos[i] = d.pos[base + i] - cx
    gpos[i + 1] = d.pos[base + i + 1] - cy
    gpos[i + 2] = d.pos[base + i + 2] - cz
  }
  const geo = new THREE.BufferGeometry()
  geo.setAttribute('position', new THREE.BufferAttribute(gpos, 3))
  geo.computeVertexNormals()
  if (sel) {
    const col = new THREE.Color(0xfbbf24)
    const mat = new THREE.MeshStandardMaterial({
      color: col,
      emissive: col,
      emissiveIntensity: 0.7,
      metalness: 0.1,
      roughness: 0.4,
      transparent: true,
      opacity: 0.62,
      depthTest: true,
      depthWrite: false,
      side: THREE.DoubleSide,
      polygonOffset: true,
      polygonOffsetFactor: -4,
      polygonOffsetUnits: -4,
    })
    const m = new THREE.Mesh(geo, mat)
    m.renderOrder = 18
    return m
  }
  const mat = new THREE.MeshBasicMaterial({
    color: 0xfde68a,
    transparent: true,
    opacity: 0.22,
    depthWrite: false,
    side: THREE.DoubleSide,
    polygonOffset: true,
    polygonOffsetFactor: -3,
    polygonOffsetUnits: -3,
  })
  const m = new THREE.Mesh(geo, mat)
  m.renderOrder = 17
  return m
}

function makeEdgeLine(ei: number, color: number, width: number, opacity: number, depthTest: boolean, order: number): Line2 | null {
  const d = pickData
  if (!d || !scene) return null
  const e = d.edges[ei]
  if (!e || (e.n || 0) < 2) return null
  const cx = modelCenter.x
  const cy = modelCenter.y
  const cz = modelCenter.z
  const pts = new Float32Array(e.n * 3)
  for (let i = 0; i < e.n; i++) {
    const o = (e.s + i) * 3
    pts[i * 3] = d.edgePts[o] - cx
    pts[i * 3 + 1] = d.edgePts[o + 1] - cy
    pts[i * 3 + 2] = d.edgePts[o + 2] - cz
  }
  const geo = new LineGeometry()
  geo.setPositions(pts)
  const el = host.value
  const mat = new LineMaterial({ color, linewidth: width, transparent: true, opacity, depthTest, depthWrite: false })
  mat.resolution.set(el?.clientWidth || 1, el?.clientHeight || 1)
  lineMats.push(mat)
  const line = new Line2(geo, mat)
  line.computeLineDistances()
  line.frustumCulled = false
  line.renderOrder = order
  return line
}

/**
 * 在屏幕坐标处拾取面或边：
 * 1) 射线求最近三角面 → 所属拓扑面（B-rep 面）及其深度 faceT
 * 2) 遍历所有边折线段，求射线到线段的最近距离，换算成屏幕像素；阈值内取最近的边（边优先于面）
 * 3) 被面遮挡的边（沿射线距离明显大于 faceT）不可拾取
 */
function pickAt(clientX: number, clientY: number, touch: boolean): PickHit | null {
  const d = pickData
  const dom = renderer?.domElement
  if (!d || !pickMesh || !camera || !dom || !pickReady.value) return null
  const rect = dom.getBoundingClientRect()
  if (rect.width <= 0 || rect.height <= 0) return null
  const px = clientX - rect.left
  const py = clientY - rect.top
  if (px < 0 || py < 0 || px > rect.width || py > rect.height) return null
  pickNdc.set((px / rect.width) * 2 - 1, -(py / rect.height) * 2 + 1)
  raycaster.setFromCamera(pickNdc, camera)
  const ray = raycaster.ray
  const ox = ray.origin.x
  const oy = ray.origin.y
  const oz = ray.origin.z
  const dx = ray.direction.x
  const dy = ray.direction.y
  const dz = ray.direction.z

  // 1) 最近三角面
  const hits = raycaster.intersectObject(pickMesh, false)
  let faceT = Infinity
  let faceIdx = -1
  let facePoint: { x: number; y: number; z: number } | undefined
  for (const h of hits) {
    if (h.distance > 1e-6 && h.distance < faceT) {
      faceT = h.distance
      const fi = h.faceIndex
      faceIdx = typeof fi === 'number' && fi >= 0 && fi < d.triFace.length ? d.triFace[fi] : -1
      if (faceIdx >= 0) {
        facePoint = { x: h.point.x, y: h.point.y, z: h.point.z }
        break
      }
    }
  }

  // 2) 求最近边
  const fovK = (2 * Math.tan((camera.fov * Math.PI) / 360)) / rect.height
  const thrPx = touch ? 13 : 7
  const tolT = faceT === Infinity ? Infinity : faceT + faceT * 0.003 + 0.02
  const nSeg = segEdge.length
  let bestPx = Infinity
  let bestEdge = -1
  let bestS = 0
  for (let i = 0; i < nSeg; i++) {
    const o = i * 3
    const ax = segA[o]
    const ay = segA[o + 1]
    const az = segA[o + 2]
    const ux = segB[o] - ax
    const uy = segB[o + 1] - ay
    const uz = segB[o + 2] - az
    const c = ux * ux + uy * uy + uz * uz
    if (c < 1e-12) continue
    const wx = ox - ax
    const wy = oy - ay
    const wz = oz - az
    const b = dx * ux + dy * uy + dz * uz
    const dd = dx * wx + dy * wy + dz * wz
    const e = ux * wx + uy * wy + uz * wz
    let s = (b * e - c * dd) / (c - b * b + 1e-12)
    let t = (e + s * b) / c
    if (t < 0) {
      t = 0
      s = -dd
    } else if (t > 1) {
      t = 1
      s = b - dd
    }
    if (s < 0) {
      s = 0
      t = Math.min(1, Math.max(0, e / c))
    }
    if (s < 1e-4 || s > tolT) continue
    const qx = wx + s * dx - t * ux
    const qy = wy + s * dy - t * uy
    const qz = wz + s * dz - t * uz
    const dist = Math.sqrt(qx * qx + qy * qy + qz * qz)
    const dpx = dist / (fovK * s)
    if (dpx <= thrPx && dpx < bestPx) {
      bestPx = dpx
      bestEdge = segEdge[i]
      bestS = s
    }
  }
  if (bestEdge >= 0) return { kind: 'edge', idx: bestEdge }
  if (faceIdx >= 0) {
    // 面拾取时附带最近的边（用于「点面即可倒圆/倒角」）
    let nearEdge: number | undefined
    if (facePoint) {
      let bestD = Infinity
      for (let i = 0; i < nSeg; i++) {
        const o = i * 3
        const ax = segA[o]
        const ay = segA[o + 1]
        const az = segA[o + 2]
        const ux = segB[o] - ax
        const uy = segB[o + 1] - ay
        const uz = segB[o + 2] - az
        const c2 = ux * ux + uy * uy + uz * uz
        if (c2 < 1e-12) continue
        const wx = facePoint.x - ax
        const wy = facePoint.y - ay
        const wz = facePoint.z - az
        let t = (wx * ux + wy * uy + wz * uz) / c2
        if (t < 0) t = 0
        else if (t > 1) t = 1
        const qx = wx - t * ux
        const qy = wy - t * uy
        const qz = wz - t * uz
        const dd2 = qx * qx + qy * qy + qz * qz
        if (dd2 < bestD) {
          bestD = dd2
          nearEdge = segEdge[i]
        }
      }
    }
    return { kind: 'face', idx: faceIdx, point: facePoint, nearEdge }
  }
  return null
}

function onPointerDown(e: PointerEvent) {
  if (e.pointerType === 'mouse' && e.button !== 0) {
    ptrDown = null
    return
  }
  ptrDown = {
    x: e.clientX,
    y: e.clientY,
    t: performance.now(),
    id: e.pointerId,
    btn: e.button,
    touch: e.pointerType !== 'mouse',
    moved: false,
  }
}

function flushHover() {
  hoverRaf = 0
  const p = hoverPend
  hoverPend = null
  if (!p || props.loading || busy.value || !hasModel.value) return
  if (ptrDown && (ptrDown.moved || ptrDown.touch)) return
  const hit = pickAt(p.x, p.y, p.touch)
  setHover(hit)
}

function onPointerMove(e: PointerEvent) {
  if (ptrDown && ptrDown.id === e.pointerId) {
    if (!ptrDown.moved && (Math.abs(e.clientX - ptrDown.x) > 5 || Math.abs(e.clientY - ptrDown.y) > 5)) {
      ptrDown.moved = true
      if (!ptrDown.touch) setHover(null)
    }
    return
  }
  if (e.pointerType !== 'mouse') return
  hoverPend = { x: e.clientX, y: e.clientY, touch: false }
  if (!hoverRaf) hoverRaf = requestAnimationFrame(flushHover)
}

function onPointerUp(e: PointerEvent) {
  const d = ptrDown
  if (!d || d.id !== e.pointerId) return
  ptrDown = null
  if (d.btn !== 0) return
  const moved = Math.abs(e.clientX - d.x) > 5 || Math.abs(e.clientY - d.y) > 5
  const dt = performance.now() - d.t
  if (moved || dt > 900) return
  if (!pickReady.value || !pickData) return
  const hit = pickAt(e.clientX, e.clientY, d.touch)
  setHover(hit)
  setSelected(hit)
}

function onPointerCancel() {
  ptrDown = null
}

function onPointerLeave() {
  hoverPend = null
  if (!ptrDown) setHover(null)
}

function disposeMesh() {
  disposeFx()
  disposeHighlight()
  disposePick()
  clearSectionClip()
  triLocal = null
  if (mesh) {
    scene?.remove(mesh)
    mesh.geometry.dispose()
    ;(mesh.material as THREE.Material).dispose()
    mesh = null
  }
  if (edgeLines) {
    scene?.remove(edgeLines)
    edgeLines.geometry.dispose()
    ;(edgeLines.material as THREE.Material).dispose()
    edgeLines = null
  }
  if (grid) {
    scene?.remove(grid)
    grid.geometry.dispose()
    ;(grid.material as THREE.Material).dispose()
    grid = null
  }
  if (axes) {
    scene?.remove(axes)
    axes.dispose()
    axes = null
  }
  hasModel.value = false
  sizeVec.set(0, 0, 0)
}

function hexColor(s: unknown, fallback: number): THREE.Color {
  if (typeof s === 'string' && /^#[0-9a-fA-F]{6}$/.test(s)) return new THREE.Color(s)
  return new THREE.Color(fallback)
}

function applyAppearanceToMaterial(m: THREE.MeshPhysicalMaterial) {
  const ap = props.appearance
  if (!ap || typeof ap !== 'object') {
    m.color.setHex(0x9fc3f0)
    m.metalness = 0.35
    m.roughness = 0.4
    m.opacity = 1
    m.transparent = false
    m.depthWrite = true
  } else {
    m.color.copy(hexColor(ap.color, 0x9fc3f0))
    if (typeof ap.metalness === 'number' && Number.isFinite(ap.metalness)) m.metalness = Math.min(1, Math.max(0, ap.metalness))
    if (typeof ap.roughness === 'number' && Number.isFinite(ap.roughness)) m.roughness = Math.min(1, Math.max(0.02, ap.roughness))
    const op = typeof ap.opacity === 'number' && Number.isFinite(ap.opacity) ? Math.min(1, Math.max(0.15, ap.opacity)) : 1
    m.opacity = op
    m.transparent = op < 0.999
    m.depthWrite = op >= 0.999
  }
  m.needsUpdate = true
}

function makeMaterial() {
  // MeshPhysicalMaterial 的 sheen 近似菲涅尔边缘高光
  const m = new THREE.MeshPhysicalMaterial({
    color: 0x9fc3f0,
    metalness: 0.35,
    roughness: 0.4,
    clearcoat: 0.55,
    clearcoatRoughness: 0.28,
    sheen: 0.9,
    sheenColor: new THREE.Color(themeColor('--hud', '#38bdf8')),
    sheenRoughness: 0.45,
    side: THREE.DoubleSide,
    flatShading: false,
    polygonOffset: true,
    polygonOffsetFactor: 1,
    polygonOffsetUnits: 1,
  })
  applyAppearanceToMaterial(m)
  return m
}

function buildEdges(geo: THREE.BufferGeometry) {
  if (!scene) return
  const eg = new THREE.EdgesGeometry(geo, 28)
  const mat = new THREE.LineBasicMaterial({ color: 0x0b1b3a, transparent: true, opacity: 0.55 })
  edgeLines = new THREE.LineSegments(eg, mat)
  edgeLines.visible = edgesOn.value
  scene.add(edgeLines)
}

// ── 3D 剖切预览 ──
function axisVal(v: THREE.Vector3, a: 'x' | 'y' | 'z'): number {
  return a === 'x' ? v.x : a === 'y' ? v.y : v.z
}
// 当前剖切轴在模型原始坐标系下的可选范围（与后端 /section pos 一致）
const secRange = computed<[number, number]>(() => {
  if (!hasModel.value) return [0, 0]
  const a = secAxis.value
  const m = axisVal(modelCenter, a)
  const k = axisVal(sizeVec, a)
  return [m - k / 2, m + k / 2]
})
const secStep = computed(() => {
  const r = secRange.value
  return Math.max(0.01, Math.round(Math.max(r[1] - r[0], 1) / 200 * 100) / 100)
})

function disposeSectionLine() {
  if (sectionLine) {
    scene?.remove(sectionLine)
    sectionLine.geometry.dispose()
    ;(sectionLine.material as THREE.Material).dispose()
    sectionLine = null
  }
}

function clearSectionClip() {
  if (mesh) {
    const mm = mesh.material as THREE.MeshPhysicalMaterial
    if (mm.clippingPlanes && mm.clippingPlanes.length) {
      mm.clippingPlanes = []
      mm.needsUpdate = true
    }
  }
  if (edgeLines) {
    const em = edgeLines.material as THREE.LineBasicMaterial
    if (em.clippingPlanes && em.clippingPlanes.length) {
      em.clippingPlanes = []
      em.needsUpdate = true
    }
  }
  disposeSectionLine()
}

// 平面-三角网格求交：在本地坐标中提取 axisIdx 坐标 = t0 的剖面轮廓线段
function buildSectionLine(axisIdx: number, t0: number) {
  disposeSectionLine()
  if (!triLocal || !scene || triLocal.length < 9) return
  const arr = triLocal
  const eps = Math.max(1e-5, Math.max(sizeVec.x, sizeVec.y, sizeVec.z) * 1e-6)
  const nTri = Math.floor(arr.length / 9)
  const seg: number[] = []
  const V: number[][] = [[0, 0, 0], [0, 0, 0], [0, 0, 0]]
  for (let ti = 0; ti < nTri; ti++) {
    const o = ti * 9
    for (let k = 0; k < 3; k++) {
      V[k][0] = arr[o + k * 3]
      V[k][1] = arr[o + k * 3 + 1]
      V[k][2] = arr[o + k * 3 + 2]
    }
    const D = [V[0][axisIdx] - t0, V[1][axisIdx] - t0, V[2][axisIdx] - t0]
    const S = D.map((d) => (Math.abs(d) <= eps ? 0 : d > 0 ? 1 : -1))
    // 整面在同一侧（含仅贴边/贴点/共面）直接跳过
    if ((S[0] >= 0 && S[1] >= 0 && S[2] >= 0) || (S[0] <= 0 && S[1] <= 0 && S[2] <= 0)) continue
    const pts: number[][] = []
    for (let k = 0; k < 3; k++) {
      if (S[k] === 0) pts.push([V[k][0], V[k][1], V[k][2]])
    }
    for (let k = 0; k < 3; k++) {
      const k2 = (k + 1) % 3
      if (S[k] * S[k2] < 0) {
        const t = D[k] / (D[k] - D[k2])
        pts.push([
          V[k][0] + (V[k2][0] - V[k][0]) * t,
          V[k][1] + (V[k2][1] - V[k][1]) * t,
          V[k][2] + (V[k2][2] - V[k][2]) * t,
        ])
      }
    }
    if (pts.length < 2) continue
    const p0 = pts[0]
    const i1 = (axisIdx + 1) % 3
    const i2 = (axisIdx + 2) % 3
    let p1: number[] | null = null
    for (let k = 1; k < pts.length; k++) {
      if (Math.hypot(pts[k][i1] - p0[i1], pts[k][i2] - p0[i2]) > eps * 2) {
        p1 = pts[k]
        break
      }
    }
    if (!p1) continue
    seg.push(p0[0], p0[1], p0[2], p1[0], p1[1], p1[2])
  }
  if (!seg.length) return
  const g = new THREE.BufferGeometry()
  g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(seg), 3))
  const m = new THREE.LineBasicMaterial({ color: 0xffd166, depthTest: false, transparent: true, opacity: 0.95 })
  sectionLine = new THREE.LineSegments(g, m)
  sectionLine.renderOrder = 12
  sectionLine.frustumCulled = false
  scene.add(sectionLine)
}

function applySection() {
  if (!mesh) return
  if (!secOn.value) {
    clearSectionClip()
    return
  }
  const axis = secAxis.value
  const ai = axis === 'x' ? 0 : axis === 'y' ? 1 : 2
  const sign = secFlip.value ? 1 : -1           // 默认保留 坐标 <= pos 一侧；反向保留 >= pos 一侧
  const local = secPos.value - axisVal(modelCenter, axis)
  const n = new THREE.Vector3(axis === 'x' ? sign : 0, axis === 'y' ? sign : 0, axis === 'z' ? sign : 0)
  const plane = new THREE.Plane(n, -sign * local)
  const planes = [plane]
  const mm = mesh.material as THREE.MeshPhysicalMaterial
  mm.clippingPlanes = planes
  mm.clipShadows = true
  mm.needsUpdate = true
  if (edgeLines) {
    const em = edgeLines.material as THREE.LineBasicMaterial
    em.clippingPlanes = planes
    em.needsUpdate = true
  }
  buildSectionLine(ai, local)
}

function emitSection() {
  emit('section', { enabled: secOn.value, axis: secAxis.value, pos: secPos.value, flip: secFlip.value })
}

function clampSecPos(v: number): number {
  const r = secRange.value
  return Math.min(r[1], Math.max(r[0], v))
}

function toggleSection() {
  if (!hasModel.value) return
  secOn.value = !secOn.value
  if (secOn.value) {
    const r = secRange.value
    const mid = (r[0] + r[1]) / 2
    if (secPos.value <= r[0] + 1e-9 || secPos.value >= r[1] - 1e-9) secPos.value = mid
  }
  applySection()
  emitSection()
}

function setSecAxis(a: 'x' | 'y' | 'z') {
  if (secAxis.value === a && secOn.value) return
  secAxis.value = a
  const r = secRange.value
  secPos.value = (r[0] + r[1]) / 2
  if (secOn.value) applySection()
  emitSection()
}

function toggleSecFlip() {
  secFlip.value = !secFlip.value
  if (secOn.value) applySection()
  emitSection()
}

function onSecPosSlide(e: Event) {
  const el = e.target as HTMLInputElement
  const v = el.valueAsNumber
  if (!Number.isFinite(v)) return
  secPos.value = clampSecPos(v)
  if (secOn.value) applySection()
  emitSection()
}

function onSecPosInput(e: Event) {
  const el = e.target as HTMLInputElement
  const v = el.valueAsNumber
  if (Number.isFinite(v)) {
    secPos.value = clampSecPos(v)
    if (secOn.value) applySection()
    emitSection()
  }
  el.value = secPos.value.toFixed(2)
}

function resetSectionForModel() {
  secOn.value = false
  secFlip.value = false
  secPos.value = axisVal(modelCenter, secAxis.value)
  applySection()
  emitSection()
}

function resetView() {
  if (!camera || !controls || !mesh) return
  const geo = mesh.geometry
  geo.computeBoundingBox()
  const bb = geo.boundingBox!
  const size = new THREE.Vector3()
  bb.getSize(size)
  const maxDim = Math.max(size.x, size.y, size.z, 1)
  const fov = (camera.fov * Math.PI) / 180
  const dist = (maxDim / 2 / Math.tan(fov / 2)) * 1.55 + maxDim * 0.1
  viewGoal = null
  viewDist = dist
  camera.position.copy(VIEW_DIR.clone().multiplyScalar(dist))
  camera.near = dist / 200
  camera.far = dist * 60
  camera.updateProjectionMatrix()
  controls.target.set(0, 0, 0)
  controls.update()
  activeView.value = 'iso'
}

function setView(key: string) {
  if (!camera || !controls || !mesh) return
  const dir = VIEWS[key]
  if (!dir) return
  activeView.value = key
  const dist = camera.position.distanceTo(controls.target) || viewDist || 200
  viewGoal = new THREE.Vector3(dir[0], dir[1], dir[2]).normalize().multiplyScalar(dist)
  controls.target.set(0, 0, 0)
}

function pickView(key: string) {
  if (key === 'iso') {
    resetView()
    return
  }
  setView(key)
}

async function load(url: string | null) {
  const seq = ++loadSeq
  disposeMesh()
  errMsg.value = ''
  if (!url || !scene) return
  busy.value = true
  try {
    const blob = await fetchBlob(url)
    if (seq !== loadSeq) return
    const buf = await blob.arrayBuffer()
    if (seq !== loadSeq) return
    const loader = new STLLoader()
    const geo = loader.parse(buf)
    if (!geo.attributes.position || geo.attributes.position.count === 0) throw new Error(tr('模型为空', 'Model is empty'))
    geo.computeVertexNormals()
    geo.computeBoundingBox()
    const bb = geo.boundingBox!
    const center = new THREE.Vector3()
    bb.getCenter(center)
    geo.translate(-center.x, -center.y, -center.z)
    modelCenter.copy(center)
    const size = new THREE.Vector3()
    bb.getSize(size)
    sizeVec.copy(size)

    mesh = new THREE.Mesh(geo, makeMaterial())
    scene.add(mesh)
    buildEdges(geo)
    triLocal = (geo.attributes.position.array as Float32Array).slice()
    hasModel.value = true
    resetSectionForModel()

    const maxDim = Math.max(size.x, size.y, size.z, 1)
    const hud = themeColor('--hud', '#38bdf8')
    const hud2 = themeColor('--hud-2', '#6d7cff')

    // 地面网格
    const gsize = Math.pow(2, Math.ceil(Math.log2(maxDim * 2.2)))
    grid = new THREE.GridHelper(gsize, 20, hud.getHex(), 0x1d2a4a)
    grid.rotation.x = Math.PI / 2
    grid.position.z = -size.z / 2 - maxDim * 0.002
    ;(grid.material as THREE.Material).transparent = true
    ;(grid.material as THREE.Material).opacity = 0.72
    scene.add(grid)

    // 地面光晕（加色混合的径向渐变精灵）
    const cv = document.createElement('canvas')
    cv.width = 128
    cv.height = 128
    const ctx = cv.getContext('2d')
    if (ctx) {
      const g = ctx.createRadialGradient(64, 64, 0, 64, 64, 64)
      g.addColorStop(0, 'rgba(255,255,255,0.95)')
      g.addColorStop(0.35, 'rgba(255,255,255,0.35)')
      g.addColorStop(1, 'rgba(255,255,255,0)')
      ctx.fillStyle = g
      ctx.fillRect(0, 0, 128, 128)
    }
    glowTex = new THREE.CanvasTexture(cv)
    glowSprite = new THREE.Sprite(
      new THREE.SpriteMaterial({
        map: glowTex,
        color: hud2,
        transparent: true,
        opacity: 0.42,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      }),
    )
    glowSprite.scale.set(maxDim * 3.4, maxDim * 3.4, 1)
    glowSprite.position.set(0, 0, -size.z / 2 - maxDim * 0.01)
    scene.add(glowSprite)

    // 坐标轴
    const alen = maxDim * 0.32
    axes = new THREE.AxesHelper(alen)
    axes.position.set(-size.x / 2, -size.y / 2, -size.z / 2)
    ;(axes.material as THREE.Material).depthTest = false
    axes.renderOrder = 10
    scene.add(axes)

    // 扫描光带
    scanMesh = new THREE.Mesh(
      new THREE.PlaneGeometry(maxDim * 1.7, maxDim * 1.7),
      new THREE.MeshBasicMaterial({
        color: hud,
        transparent: true,
        opacity: 0,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
        side: THREE.DoubleSide,
      }),
    )
    scanMinZ = -size.z / 2
    scanMaxZ = size.z / 2
    scanT = 0
    scanMesh.position.z = scanMinZ
    scene.add(scanMesh)

    resetView()
    emit('loaded', {
      triangles: Math.round(geo.attributes.position.count / 3),
      dims: [size.x, size.y, size.z],
    })
    if (props.highlight) void applyHighlight(props.highlight)
    void loadPick(props.pickUrl || null)
  } catch (e: any) {
    if (seq !== loadSeq) return
    errMsg.value = e?.message || tr('模型加载失败', 'Failed to load model')
    emit('error', errMsg.value)
  } finally {
    if (seq === loadSeq) busy.value = false
  }
}

function toggleWire() {
  wireframe.value = !wireframe.value
  if (mesh) (mesh.material as THREE.MeshPhysicalMaterial).wireframe = wireframe.value
}
function toggleEdges() {
  edgesOn.value = !edgesOn.value
  if (edgeLines) edgeLines.visible = edgesOn.value
}
function toggleRotate() {
  autoRotate.value = !autoRotate.value
}
function toggleDims() {
  showDims.value = !showDims.value
}
function toggleFull() {
  const el = host.value?.parentElement
  if (!el) return
  if (pseudoFull.value) {
    pseudoFull.value = false
    document.body.style.overflow = ''
    setTimeout(resize, 60)
    return
  }
  if (document.fullscreenElement) {
    document.exitFullscreen?.()?.catch(() => {})
    return
  }
  if (typeof el.requestFullscreen === 'function') {
    el.requestFullscreen().catch(() => {
      pseudoFull.value = true
      document.body.style.overflow = 'hidden'
      setTimeout(resize, 60)
    })
  } else {
    pseudoFull.value = true
    document.body.style.overflow = 'hidden'
    setTimeout(resize, 60)
  }
}
function onFsChange() {
  isFull.value = !!document.fullscreenElement
  if (isFull.value) pseudoFull.value = false
  setTimeout(resize, 60)
}

function snapshot(): string | null {
  if (!renderer) return null
  renderer.render(scene!, camera!)
  try { return renderer.domElement.toDataURL('image/png') } catch { return null }
}

function downloadShot() {
  const url = snapshot()
  if (!url) return
  const a = document.createElement('a')
  a.href = url
  a.download = 'owl-cad-view.png'
  document.body.appendChild(a)
  a.click()
  a.remove()
}

function onTheme() {
  if (rimLight) rimLight.color.copy(themeColor('--hud', '#38bdf8'))
  if (glowSprite) (glowSprite.material as THREE.SpriteMaterial).color.copy(themeColor('--hud-2', '#6d7cff'))
  if (scanMesh) (scanMesh.material as THREE.MeshBasicMaterial).color.copy(themeColor('--hud', '#38bdf8'))
  if (mesh && mesh.material instanceof THREE.MeshPhysicalMaterial) {
    mesh.material.sheenColor.copy(themeColor('--hud', '#38bdf8'))
  }
}

defineExpose({ resetView, snapshot, clearSel })

watch(() => props.url, (u) => { load(u) })
watch(() => props.highlight, (h) => { void applyHighlight(h) })
watch(() => props.pickUrl, (u) => { if (hasModel.value) void loadPick(u || null) })
watch(() => props.appearance, () => {
  if (mesh && mesh.material instanceof THREE.MeshPhysicalMaterial) applyAppearanceToMaterial(mesh.material)
}, { deep: true })
watch(edgesOn, (v) => { if (edgeLines) edgeLines.visible = v })

onMounted(() => {
  init()
  document.addEventListener('fullscreenchange', onFsChange)
  window.addEventListener('cadforge-theme', onTheme)
  if (props.url) load(props.url)
})

onBeforeUnmount(() => {
  cancelAnimationFrame(raf)
  if (pseudoFull.value) document.body.style.overflow = ''
  document.removeEventListener('fullscreenchange', onFsChange)
  window.removeEventListener('cadforge-theme', onTheme)
  ro?.disconnect()
  disposeMesh()
  controls?.dispose()
  renderer?.dispose()
  renderer?.domElement.remove()
  renderer = null
  scene = null
})
</script>

<template>
  <div class="viewer-wrap" :class="{ 'pseudo-full': pseudoFull }">
    <div ref="host" class="viewer-host"></div>

    <!-- HUD 四角准星 -->
    <div class="hud-corner hc-tl" aria-hidden="true" />
    <div class="hud-corner hc-tr" aria-hidden="true" />
    <div class="hud-corner hc-bl" aria-hidden="true" />
    <div class="hud-corner hc-br" aria-hidden="true" />

    <!-- 视角 ViewCube -->
    <div v-if="hasModel" class="vcube" :aria-label="tr('视角预设', 'View presets')">
      <div class="vc-row">
        <button class="vcb" :class="{ on: activeView === 'top' }" :title="tr('俯视图', 'Top view')" @click="pickView('top')">{{ tr('顶', 'Top') }}</button>
      </div>
      <div class="vc-row">
        <button class="vcb" :class="{ on: activeView === 'left' }" :title="tr('左视图', 'Left view')" @click="pickView('left')">{{ tr('左', 'Left') }}</button>
        <button class="vcb" :class="{ on: activeView === 'front' }" :title="tr('主视图（前）', 'Front view')" @click="pickView('front')">{{ tr('前', 'Front') }}</button>
        <button class="vcb" :class="{ on: activeView === 'right' }" :title="tr('右视图', 'Right view')" @click="pickView('right')">{{ tr('右', 'Right') }}</button>
        <button class="vcb" :class="{ on: activeView === 'back' }" :title="tr('后视图', 'Back view')" @click="pickView('back')">{{ tr('后', 'Back') }}</button>
      </div>
      <div class="vc-row">
        <button class="vcb" :class="{ on: activeView === 'bottom' }" :title="tr('仰视图', 'Bottom view')" @click="pickView('bottom')">{{ tr('底', 'Bottom') }}</button>
      </div>
      <button class="vc-iso" :class="{ on: activeView === 'iso' }" :title="tr('等轴测视图', 'Isometric view')" @click="pickView('iso')">
        <Icon name="cubeview" :size="12" /> {{ tr('等轴', 'Iso') }}
      </button>
    </div>

    <!-- 尺寸浮标 -->
    <template v-if="hasModel && showDims">
      <div ref="dimX" class="v-dim v-dim-x" />
      <div ref="dimY" class="v-dim v-dim-y" />
      <div ref="dimZ" class="v-dim v-dim-z" />
    </template>

    <!-- 比例尺 -->
    <div v-if="hasModel" class="v-scale">
      <div ref="scaleBarEl" class="v-scale-bar" />
      <span ref="scaleTextEl" class="v-scale-text mono tnum">50 mm</span>
    </div>

    <div class="v-toolbar">
      <button class="vbtn" :title="tr('复位视角', 'Reset view')" @click="resetView"><Icon name="reset" :size="16" /><span>{{ tr('复位', 'Reset') }}</span></button>
      <button class="vbtn" :class="{ on: wireframe }" :title="tr('线框模式', 'Wireframe mode')" @click="toggleWire"><Icon name="grid" :size="16" /><span>{{ tr('线框', 'Wireframe') }}</span></button>
      <button class="vbtn" :class="{ on: edgesOn }" :title="tr('显示轮廓边线', 'Show outline edges')" @click="toggleEdges"><Icon name="edges" :size="16" /><span>{{ tr('边线', 'Edges') }}</span></button>
      <button class="vbtn" :class="{ on: showDims }" :title="tr('显示尺寸标注', 'Show dimensions')" @click="toggleDims"><Icon name="ruler" :size="16" /><span>{{ tr('标注', 'Dims') }}</span></button>
      <button class="vbtn" :class="{ on: secOn }" :disabled="!hasModel" :title="tr('3D 剖切预览：沿 X/Y/Z 平面切开模型，显示剖面轮廓', '3D section preview: cut the model along X/Y/Z planes and show the section contour')" @click="toggleSection"><Icon name="layers" :size="16" /><span>{{ tr('剖切', 'Section') }}</span></button>
      <button class="vbtn" :class="{ on: autoRotate }" :title="tr('自动旋转', 'Auto rotate')" @click="toggleRotate"><Icon name="rotate" :size="16" /><span>{{ tr('旋转', 'Rotate') }}</span></button>
      <button class="vbtn" :title="tr('保存截图 PNG', 'Save snapshot as PNG')" @click="downloadShot"><Icon name="camera" :size="16" /><span>{{ tr('截图', 'Snapshot') }}</span></button>
      <button class="vbtn" :title="isFullAny ? tr('退出全屏', 'Exit fullscreen') : tr('全屏查看', 'Fullscreen view')" @click="toggleFull"><Icon :name="isFullAny ? 'shrink' : 'fullscreen'" :size="16" /><span>{{ isFullAny ? tr('退出', 'Exit') : tr('全屏', 'Fullscreen') }}</span></button>
    </div>

    <!-- 3D 剖切控制 -->
    <div v-if="hasModel && secOn" class="v-sec" role="group" :aria-label="tr('剖切控制', 'Section controls')">
      <div class="vs-row">
        <span class="vs-lbl">{{ tr('剖切面', 'Section plane') }}</span>
        <div class="vs-axes">
          <button v-for="a in SEC_AXES" :key="a" class="vs-ax" :class="{ on: secAxis === a }" :title="tr('沿 ' + a.toUpperCase() + ' 方向剖切', 'Cut along ' + a.toUpperCase() + ' axis')" @click="setSecAxis(a)">{{ a.toUpperCase() }}</button>
        </div>
        <button class="vs-flip" :class="{ on: secFlip }" :title="tr('反向：保留另一侧', 'Reverse: keep the other side')" @click="toggleSecFlip"><Icon name="rotate" :size="12" />{{ tr('反向', 'Flip') }}</button>
      </div>
      <div class="vs-row">
        <span class="vs-lbl">{{ secAxis.toUpperCase() }} =</span>
        <input class="vs-num mono tnum" type="number" :min="secRange[0]" :max="secRange[1]" :step="secStep" :value="secPos.toFixed(2)" @change="onSecPosInput" />
        <span class="vs-unit">mm</span>
        <span class="vs-cur">{{ tr('保留 ' + (secFlip ? '≥' : '≤') + ' 该坐标', 'Keep ' + (secFlip ? '≥' : '≤') + ' this coordinate') }}</span>
      </div>
      <div class="vs-row">
        <input class="vs-range" type="range" :min="secRange[0]" :max="secRange[1]" :step="secStep" :value="secPos" @input="onSecPosSlide" />
      </div>
      <div class="vs-foot">
        <span class="vs-rng">{{ tr(`范围 ${secRange[0].toFixed(1)} ~ ${secRange[1].toFixed(1)} mm`, `Range ${secRange[0].toFixed(1)} ~ ${secRange[1].toFixed(1)} mm`) }}</span>
        <span class="vs-tip">{{ tr('黄线为剖面轮廓 · 剖切预览不封盖', 'Yellow line = section contour · section preview is not capped') }}</span>
      </div>
    </div>

    <div v-show="!pickInfo" class="v-hint">{{ coarse ? tr('单指旋转 · 双指缩放/平移 · 点按拾取面/边 · Z 轴向上', 'Drag to rotate · pinch to zoom/pan · tap to pick a face/edge · Z up') : tr('左键旋转 · 右键平移 · 滚轮缩放 · 单击拾取面/边 · Z 轴向上', 'Left-drag to rotate · right-drag to pan · scroll to zoom · click to pick a face/edge · Z up') }}</div>

    <!-- 已选元素信息（面 / 边） -->
    <div v-if="pickInfo" class="v-pick" :class="'pk-' + pickInfo.kind" role="status" aria-live="polite">
      <span class="pk-kind">{{ pickInfo.kind === 'face' ? tr('面', 'Face') : tr('边', 'Edge') }}</span>
      <b class="pk-type">{{ pickInfo.type }}</b>
      <span v-for="(t, i) in pickInfo.tags" :key="i" class="pk-tag">{{ t }}</span>
      <button class="pk-x" :title="tr('取消选择', 'Deselect')" :aria-label="tr('取消选择', 'Deselect')" @click="clearSel"><Icon name="close" :size="12" /></button>
    </div>

    <!-- 生成中扫描动画 -->
    <div v-if="loading" class="v-scan-overlay" aria-hidden="true"><i /></div>
    <div v-if="loading || busy" class="v-mask">
      <div class="v-spin">
        <span class="pulse-dot" />
        <span>{{ loading ? tr('正在生成模型', 'Generating model') : tr('加载模型', 'Loading model') }}<span class="dots"></span></span>
      </div>
    </div>
    <div v-if="errMsg" class="v-err"><Icon name="warn" :size="16" />{{ errMsg }}</div>
    <div v-if="!url && !loading" class="v-empty"><Icon name="cube" :size="34" /><span>{{ tr('暂无 3D 模型', 'No 3D model yet') }}</span></div>
  </div>
</template>

<style scoped>
.viewer-wrap { position: relative; width: 100%; height: 100%; background: var(--viewer-bg); overflow: hidden; }
.viewer-host { position: absolute; inset: 0; }

/* HUD 四角准星 */
.hud-corner { position: absolute; width: 18px; height: 18px; border: 0 solid var(--hud, #38bdf8); opacity: 0.5; pointer-events: none; z-index: 3; filter: drop-shadow(0 0 4px var(--hud, #38bdf8)); }
.hc-tl { top: 9px; left: 9px; border-top-width: 2px; border-left-width: 2px; border-top-left-radius: 4px; }
.hc-tr { top: 9px; right: 9px; border-top-width: 2px; border-right-width: 2px; border-top-right-radius: 4px; }
.hc-bl { bottom: 9px; left: 9px; border-bottom-width: 2px; border-left-width: 2px; border-bottom-left-radius: 4px; }
.hc-br { bottom: 9px; right: 9px; border-bottom-width: 2px; border-right-width: 2px; border-bottom-right-radius: 4px; }

/* 视角 ViewCube */
.vcube { position: absolute; top: 58px; right: 12px; left: auto; z-index: 5; display: flex; flex-direction: column; align-items: center; gap: 3px; padding: 6px; border-radius: 12px; background: rgba(10, 15, 29, 0.66); border: 1px solid rgba(148, 163, 184, 0.2); backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px); box-shadow: 0 8px 22px rgba(0, 0, 0, 0.32); }
.vc-row { display: flex; gap: 3px; }
.vcb { width: 24px; height: 24px; border-radius: 6px; border: 1px solid rgba(148, 163, 184, 0.24); background: rgba(148, 163, 184, 0.08); color: #c3cfe6; font-size: 11px; line-height: 1; cursor: pointer; display: inline-flex; align-items: center; justify-content: center; padding: 0; transition: background 0.14s, color 0.14s, border-color 0.14s, box-shadow 0.14s; }
.vcb:hover { background: rgba(148, 163, 184, 0.2); color: #fff; }
.vcb.on { background: var(--brand-soft, rgba(99, 102, 241, 0.3)); border-color: var(--brand-line, rgba(129, 140, 248, 0.6)); color: #fff; box-shadow: 0 0 10px var(--brand-soft, rgba(99, 102, 241, 0.4)); }
.vc-iso { display: inline-flex; align-items: center; gap: 3px; height: 22px; padding: 0 7px; border-radius: 6px; border: 1px solid rgba(148, 163, 184, 0.24); background: rgba(148, 163, 184, 0.08); color: #c3cfe6; font-size: 10.5px; cursor: pointer; white-space: nowrap; }
.vc-iso:hover { background: rgba(148, 163, 184, 0.2); color: #fff; }
.vc-iso.on { background: var(--brand-soft, rgba(99, 102, 241, 0.3)); border-color: var(--brand-line, rgba(129, 140, 248, 0.6)); color: #fff; }

/* 尺寸浮标 */
.v-dim { position: absolute; top: 0; left: 0; z-index: 4; pointer-events: none; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 11px; font-weight: 600; line-height: 1; padding: 4px 6px; border-radius: 6px; color: var(--hud, #38bdf8); background: rgba(8, 12, 24, 0.78); border: 1px solid var(--brand-line, rgba(129, 140, 248, 0.45)); box-shadow: 0 0 10px rgba(0, 0, 0, 0.35); white-space: nowrap; opacity: 0; will-change: transform; font-variant-numeric: tabular-nums; }
.v-dim-x { color: #fca5a5; border-color: rgba(248, 113, 113, 0.4); }
.v-dim-y { color: #6ee7b7; border-color: rgba(52, 211, 153, 0.4); }
.v-dim-z { color: #7dd3fc; border-color: rgba(56, 189, 248, 0.4); }

/* 比例尺 */
.v-scale { position: absolute; left: 34px; bottom: 36px; z-index: 5; display: flex; align-items: center; gap: 6px; pointer-events: none; }
.v-scale-bar { height: 6px; min-width: 12px; border: 1.5px solid var(--hud, #38bdf8); border-top: 0; box-shadow: 0 0 8px var(--brand-soft, rgba(99, 102, 241, 0.4)); opacity: 0.9; }
.v-scale-text { font-size: 11px; color: var(--hud, #38bdf8); text-shadow: 0 1px 4px rgba(0, 0, 0, 0.8); white-space: nowrap; }

.v-toolbar { position: absolute; top: 12px; right: 12px; display: flex; gap: 4px; background: rgba(10, 15, 29, 0.72); padding: 4px; border-radius: 12px; backdrop-filter: blur(14px) saturate(1.3); -webkit-backdrop-filter: blur(14px) saturate(1.3); border: 1px solid rgba(148, 163, 184, 0.2); box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35); z-index: 5; }
.vbtn { display: inline-flex; align-items: center; gap: 4px; height: 30px; padding: 0 9px; border: 0; border-radius: 8px; background: transparent; color: #c3cfe6; cursor: pointer; font-size: 12.5px; white-space: nowrap; transition: background 0.14s, color 0.14s; }
.vbtn:hover { background: rgba(255, 255, 255, 0.09); color: #fff; }
.vbtn.on { background: var(--brand-soft, rgba(99, 102, 241, 0.5)); color: #fff; box-shadow: 0 0 0 1px var(--brand-line, rgba(129, 140, 248, 0.5)) inset; }
.vbtn:disabled { opacity: 0.38; cursor: not-allowed; }
.v-hint { position: absolute; left: 12px; bottom: 10px; font-size: 11.5px; color: #6b7b9a; pointer-events: none; z-index: 5; }

/* 3D 剖切控制浮层 */
.v-sec { position: absolute; top: 12px; left: 12px; z-index: 6; display: flex; flex-direction: column; gap: 6px; width: 264px; max-width: calc(100% - 24px); padding: 9px 10px; border-radius: 12px; background: rgba(10, 15, 29, 0.82); border: 1px solid rgba(251, 191, 36, 0.35); box-shadow: 0 10px 26px rgba(0, 0, 0, 0.42); backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px); color: #dbe4f3; font-size: 12px; }
.vs-row { display: flex; align-items: center; gap: 6px; }
.vs-lbl { color: #94a3b8; font-size: 11.5px; white-space: nowrap; }
.vs-axes { display: flex; gap: 3px; }
.vs-ax { width: 28px; height: 24px; border-radius: 6px; border: 1px solid rgba(148, 163, 184, 0.24); background: rgba(148, 163, 184, 0.08); color: #c3cfe6; font-size: 11.5px; font-weight: 600; cursor: pointer; padding: 0; }
.vs-ax:hover { background: rgba(148, 163, 184, 0.2); color: #fff; }
.vs-ax.on { background: rgba(251, 191, 36, 0.22); border-color: rgba(251, 191, 36, 0.65); color: #fde68a; box-shadow: 0 0 10px rgba(251, 191, 36, 0.25); }
.vs-flip { margin-left: auto; display: inline-flex; align-items: center; gap: 3px; height: 24px; padding: 0 7px; border-radius: 6px; border: 1px solid rgba(148, 163, 184, 0.24); background: rgba(148, 163, 184, 0.08); color: #c3cfe6; font-size: 11px; cursor: pointer; white-space: nowrap; }
.vs-flip:hover { background: rgba(148, 163, 184, 0.2); color: #fff; }
.vs-flip.on { background: rgba(251, 191, 36, 0.22); border-color: rgba(251, 191, 36, 0.65); color: #fde68a; }
.vs-num { width: 76px; height: 24px; padding: 0 6px; border-radius: 6px; border: 1px solid rgba(148, 163, 184, 0.28); background: rgba(5, 8, 15, 0.6); color: #fde68a; font-size: 12px; outline: none; }
.vs-num:focus { border-color: rgba(251, 191, 36, 0.65); }
.vs-unit { color: #94a3b8; font-size: 11px; }
.vs-cur { margin-left: auto; color: #7d8ca8; font-size: 10.5px; white-space: nowrap; }
.vs-range { flex: 1; width: 100%; min-width: 0; accent-color: #fbbf24; height: 18px; cursor: pointer; }
.vs-foot { display: flex; justify-content: space-between; gap: 8px; flex-wrap: wrap; font-size: 10.5px; color: #7d8ca8; }
.vs-rng { font-variant-numeric: tabular-nums; white-space: nowrap; }
.vs-tip { color: #a18b4e; }

/* 已选元素信息浮条（面 / 边） */
.v-pick { position: absolute; left: 50%; bottom: 12px; transform: translateX(-50%); z-index: 6; display: flex; align-items: center; gap: 8px; max-width: calc(100% - 24px); padding: 6px 8px 6px 10px; border-radius: 12px; background: rgba(10, 15, 29, 0.88); border: 1px solid rgba(251, 191, 36, 0.45); box-shadow: 0 10px 28px rgba(0, 0, 0, 0.45), 0 0 14px rgba(251, 191, 36, 0.16); backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px); color: #e2e8f0; font-size: 12px; line-height: 1.2; white-space: nowrap; overflow: hidden; }
.pk-kind { flex-shrink: 0; display: inline-flex; align-items: center; justify-content: center; width: 20px; height: 20px; border-radius: 6px; font-size: 11px; font-weight: 700; color: #1c1303; background: #fbbf24; }
.pk-edge .pk-kind { background: #f59e0b; }
.pk-type { flex-shrink: 0; font-weight: 600; color: #fde68a; font-size: 12.5px; }
.pk-tag { flex-shrink: 0; color: #cbd5e1; font-variant-numeric: tabular-nums; padding-left: 8px; border-left: 1px solid rgba(148, 163, 184, 0.25); }
.pk-x { flex-shrink: 0; display: inline-flex; align-items: center; justify-content: center; width: 22px; height: 22px; padding: 0; border: 0; border-radius: 6px; background: rgba(148, 163, 184, 0.12); color: #94a3b8; cursor: pointer; }
.pk-x:hover { background: rgba(248, 113, 113, 0.25); color: #fecaca; }

.v-scan-overlay { position: absolute; inset: 0; z-index: 7; pointer-events: none; overflow: hidden; background: linear-gradient(180deg, transparent, rgba(56, 189, 248, 0.05)); }
.v-scan-overlay i { position: absolute; left: 0; right: 0; top: 0; height: 2px; background: linear-gradient(90deg, transparent, var(--hud, #38bdf8), transparent); box-shadow: 0 0 18px 4px var(--hud, #38bdf8); animation: vscan 1.5s linear infinite; }
@keyframes vscan { from { top: -4%; } to { top: 104%; } }

.v-mask { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; background: rgba(5, 8, 15, 0.55); backdrop-filter: blur(2px); z-index: 8; color: #e2e8f0; }
.v-spin { display: flex; align-items: center; gap: 10px; font-size: 14px; padding: 13px 22px; background: rgba(15, 22, 40, 0.9); border-radius: 14px; border: 1px solid var(--brand-line, rgba(129, 140, 248, 0.3)); box-shadow: 0 16px 44px rgba(0, 0, 0, 0.5); }
.v-err { position: absolute; left: 50%; top: 50%; transform: translate(-50%, -50%); display: flex; align-items: center; gap: 8px; background: rgba(127, 29, 29, 0.92); color: #fecaca; padding: 10px 16px; border-radius: 12px; font-size: 13px; border: 1px solid rgba(248, 113, 113, 0.4); z-index: 6; }
.v-empty { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 8px; color: #5b6b8a; font-size: 13px; }
.viewer-wrap.pseudo-full { position: fixed; inset: 0; z-index: 2000; width: 100vw; height: 100vh; height: 100dvh; }
@media (max-width: 720px) {
  .v-toolbar { top: auto; bottom: calc(8px + env(safe-area-inset-bottom)); right: 8px; padding: 3px; gap: 2px; max-width: calc(100% - 16px); overflow-x: auto; scrollbar-width: none; }
  .v-toolbar::-webkit-scrollbar { display: none; }
  .vbtn { width: 36px; height: 36px; justify-content: center; padding: 0; flex-shrink: 0; }
  .vbtn span { display: none; }
  .v-hint { display: none; }
  .vcube { top: 10px; right: 8px; left: auto; padding: 4px; gap: 2px; }
  .vcb { width: 26px; height: 26px; font-size: 11.5px; }
  .v-scale { left: 26px; bottom: 58px; }
  .v-dim { font-size: 10px; padding: 3px 5px; }
  .v-sec { top: 44px; left: 8px; width: calc(100% - 78px); max-width: 280px; padding: 7px 8px; gap: 4px; }
  .vs-tip { display: none; }
  .v-pick { left: 8px; right: 8px; bottom: calc(100px + env(safe-area-inset-bottom)); transform: none; max-width: none; overflow-x: auto; scrollbar-width: none; gap: 6px; font-size: 11.5px; }
  .v-pick::-webkit-scrollbar { display: none; }
  .pk-x { display: none; }
}
@media (prefers-reduced-motion: reduce) {
  .v-scan-overlay i { animation: none; }
}
</style>
