<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { TransformControls } from 'three/examples/jsm/controls/TransformControls.js'
import { STLLoader } from 'three/examples/jsm/loaders/STLLoader.js'
import { fetchBlob, fmtNum, type AssemblyInterference, type AssemblyItem, type AssemblyMate } from '../../api'
import { tr } from '../../i18n'
import Icon from '../Icon.vue'

const props = withDefaults(defineProps<{
  items: AssemblyItem[]
  selectedId?: string | null
  height?: number
  mates?: AssemblyMate[]
  interferences?: AssemblyInterference[]
  cog?: number[] | null
}>(), {
  selectedId: '',
  height: 340,
  mates: () => [],
  interferences: () => [],
  cog: null,
})
const emit = defineEmits<{
  (e: 'update:selectedId', id: string): void
  (e: 'change', payload: { id: string; x: number; y: number; z: number; rx: number; ry: number; rz: number }): void
  (e: 'drag-start'): void
  (e: 'drag-end'): void
}>()

const host = ref<HTMLDivElement | null>(null)
const ready = ref(false)
const loadingCount = ref(0)
const failedCount = ref(0)
const mode = ref<'translate' | 'rotate'>('translate')
const space = ref<'world' | 'local'>('world')
const snap = ref(false)
const explode = ref(0)
const hoverName = ref('')
const snapCue = ref('')
const showCog = ref(true)

const interferingIds = computed<Set<string>>(() => {
  const s = new Set<string>()
  for (const x of props.interferences || []) {
    if (x && x.a) s.add(String(x.a))
    if (x && x.b) s.add(String(x.b))
  }
  return s
})

interface PartObj {
  pivot: THREE.Group
  mesh: THREE.Mesh | null
  key: string
  loaded: boolean
  center: [number, number, number]
  basePos: THREE.Vector3
}

let renderer: THREE.WebGLRenderer | null = null
let scene: THREE.Scene | null = null
let camera: THREE.PerspectiveCamera | null = null
let controls: OrbitControls | null = null
let tc: TransformControls | null = null
let grid: THREE.GridHelper | null = null
let axes: THREE.AxesHelper | null = null
let cogMesh: THREE.Mesh | null = null
let ro: ResizeObserver | null = null
let raf = 0
let dragging = false
let disposed = false
let didFit = false
let ptrDown: { x: number; y: number; btn: number } | null = null

const parts = new Map<string, PartObj>()
const geoCache = new Map<string, Promise<{ geo: THREE.BufferGeometry; center: [number, number, number] }>>()
const matCache = new Map<string, THREE.MeshStandardMaterial>()
const raycaster = new THREE.Raycaster()
const ndc = new THREE.Vector2()
const loader = new STLLoader()
const PALETTE = ['#8fb8e8', '#e8b48f', '#9fd8b0', '#d6a8e8', '#e8d48f', '#8fd8dc', '#e89fa8', '#b8b8e8']

function partColor(it: AssemblyItem, idx: number): string {
  return (it.color || '').trim() || PALETTE[idx % PALETTE.length]
}

function disposeObj(o: THREE.Object3D) {
  o.traverse((c) => {
    const m = c as THREE.Mesh
    if (m.isMesh) {
      // 几何体在 geoCache 中共享，仅在卸载时统一释放；材质按颜色缓存
    }
  })
}

function init() {
  const el = host.value
  if (!el) return
  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
  renderer.setSize(el.clientWidth || 600, el.clientHeight || 320)
  renderer.outputColorSpace = THREE.SRGBColorSpace
  renderer.toneMapping = THREE.ACESFilmicToneMapping
  renderer.toneMappingExposure = 1.05
  renderer.domElement.style.display = 'block'
  el.appendChild(renderer.domElement)

  scene = new THREE.Scene()
  scene.background = new THREE.Color(0x070c18)
  scene.add(new THREE.HemisphereLight(0xffffff, 0x334155, 1.15))
  const key = new THREE.DirectionalLight(0xffffff, 2.0)
  key.position.set(1, -1.2, 1.8)
  scene.add(key)
  const fill = new THREE.DirectionalLight(0xbfdbfe, 0.9)
  fill.position.set(-1.5, 1.1, 0.7)
  scene.add(fill)
  const rim = new THREE.DirectionalLight(0x60a5fa, 1.2)
  rim.position.set(-0.4, -0.8, -1.4)
  scene.add(rim)

  camera = new THREE.PerspectiveCamera(40, (el.clientWidth || 600) / (el.clientHeight || 320), 0.1, 200000)
  camera.up.set(0, 0, 1)
  camera.position.set(220, -260, 180)

  controls = new OrbitControls(camera, renderer.domElement)
  controls.enableDamping = true
  controls.dampingFactor = 0.08
  controls.rotateSpeed = 0.9

  // Z 轴朝上的参考网格（XY 平面）
  grid = new THREE.GridHelper(400, 40, 0x2b3a55, 0x162033)
  grid.rotation.x = Math.PI / 2
  scene.add(grid)
  axes = new THREE.AxesHelper(40)
  scene.add(axes)

  tc = new TransformControls(camera, renderer.domElement)
  tc.setSize(0.85)
  tc.addEventListener('dragging-changed', (ev: any) => {
    const on = !!ev.value
    dragging = on
    if (controls) controls.enabled = !on
    if (!on) {
      snapCue.value = ''
      emit('drag-end')
    }
    if (on) {
      if (explode.value !== 0) {
        setExplode(0)
        snapObjects()
      }
      emit('drag-start')
    }
  })
  tc.addEventListener('objectChange', () => {
    if (!tc || !props.selectedId) return
    const p = parts.get(props.selectedId)
    if (!p || tc.object !== p.pivot) return
    const c = p.center
    const e = new THREE.Euler().setFromQuaternion(p.pivot.quaternion, 'ZYX')
    const r3 = (v: number) => Math.round(v * 1000) / 1000
    let px = p.pivot.position.x - c[0]
    let py = p.pivot.position.y - c[1]
    let pz = p.pivot.position.z - c[2]
    let cue = ''
    if (mode.value === 'translate' && explode.value === 0) {
      const s = computeMateSnap(props.selectedId, px, py, pz)
      if (s.cue) {
        px = s.x; py = s.y; pz = s.z
        p.pivot.position.set(c[0] + px, c[1] + py, c[2] + pz)
        cue = s.cue
      }
    }
    snapCue.value = cue
    emit('change', {
      id: props.selectedId,
      x: r3(px),
      y: r3(py),
      z: r3(pz),
      rx: r3((e.x * 180) / Math.PI),
      ry: r3((e.y * 180) / Math.PI),
      rz: r3((e.z * 180) / Math.PI),
    })
  })
  scene.add(tc as unknown as THREE.Object3D)

  const dom = renderer.domElement
  dom.addEventListener('pointerdown', onDown)
  dom.addEventListener('pointerup', onUp)
  dom.addEventListener('pointermove', onMove)

  ro = new ResizeObserver(resize)
  ro.observe(el)
  ready.value = true
  syncParts()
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
}

let frameTick = 0
function animate() {
  if (disposed) return
  raf = requestAnimationFrame(animate)
  if (controls) controls.update()
  if (++frameTick % 15 === 0) updateCog()
  if (renderer && scene && camera) renderer.render(scene, camera)
}

// 拖动时按配合关系吸附（平移模式下，在 3 mm 内吸附到 align / distance 的目标坐标）
function computeMateSnap(id: string, x: number, y: number, z: number): { x: number; y: number; z: number; cue: string } {
  const cur: Record<string, number> = { x, y, z }
  const cues: string[] = []
  if (!props.mates.length || explode.value !== 0) return { x, y, z, cue: '' }
  const thr = 3
  const byId = new Map(props.items.map((it) => [it.id, it]))
  for (const m of props.mates) {
    const t = String(m.type || '')
    if (t !== 'distance' && t !== 'align') continue
    const ax = String(m.axis || 'z').toLowerCase()
    if (!(ax in cur)) continue
    let otherId = ''
    let sign = 0
    if (m.b === id && m.a !== id) { otherId = m.a; sign = 1 }
    else if (m.a === id && m.b !== id) { otherId = m.b; sign = -1 }
    else continue
    const o = byId.get(otherId)
    if (!o) continue
    const ov = Number((o as any)[ax] || 0)
    const val = t === 'distance' ? Number(m.value || 0) : 0
    const target = ov + sign * val
    if (Math.abs(cur[ax] - target) <= thr) {
      cur[ax] = Math.round(target * 1000) / 1000
      cues.push(`${t === 'distance' ? tr('距离', 'Distance') : tr('对齐', 'Align')} ${ax.toUpperCase()}`)
    }
  }
  return { x: cur.x, y: cur.y, z: cur.z, cue: cues.join(' · ') }
}

function updateCog() {
  if (!scene) return
  if (!cogMesh) {
    const geo = new THREE.SphereGeometry(1, 20, 14)
    const mat = new THREE.MeshBasicMaterial({ color: 0xf97316, depthTest: false, transparent: true, opacity: 0.95 })
    cogMesh = new THREE.Mesh(geo, mat)
    cogMesh.renderOrder = 999
    scene.add(cogMesh)
  }
  const c = props.cog
  const ok = showCog.value && !!c && c.length === 3 && c.every((v) => Number.isFinite(Number(v))) && parts.size > 0
  cogMesh.visible = ok
  if (!ok) return
  cogMesh.position.set(Number(c[0]), Number(c[1]), Number(c[2]))
  let r = 2
  const box = new THREE.Box3()
  let any = false
  for (const p of parts.values()) {
    if (!p.mesh || !p.mesh.visible) continue
    const b = p.mesh.geometry.boundingBox
    if (!b) continue
    box.union(b.clone().applyMatrix4(p.pivot.matrixWorld))
    any = true
  }
  if (any) {
    const sz = box.getSize(new THREE.Vector3())
    r = Math.max(1, Math.min(5, Math.max(sz.x, sz.y, sz.z) * 0.012))
  }
  cogMesh.scale.setScalar(r)
}

function materialFor(color: string, selected: boolean, hover: boolean, bad = false) {
  const key = color + (selected ? '|s' : hover ? '|h' : '') + (bad ? '|x' : '')
  let m = matCache.get(key)
  if (!m) {
    m = new THREE.MeshStandardMaterial({
      color: new THREE.Color(color),
      metalness: 0.28,
      roughness: 0.48,
      emissive: bad ? new THREE.Color('#b91c1c') : selected ? new THREE.Color('#1d4ed8') : hover ? new THREE.Color('#0f2a5c') : new THREE.Color('#000000'),
      emissiveIntensity: bad ? 0.7 : selected ? 0.55 : hover ? 0.35 : 0,
      side: THREE.DoubleSide,
    })
    matCache.set(key, m)
  }
  return m
}

function isBad(id: string): boolean {
  return interferingIds.value.has(id)
}

function refreshMaterials() {
  props.items.forEach((it, idx) => {
    const p = parts.get(it.id)
    if (p && p.mesh) {
      p.mesh.material = materialFor(partColor(it, idx), it.id === props.selectedId, false, isBad(it.id))
      p.mesh.visible = it.visible !== false
    }
  })
}

function loadGeo(key: string, url: string) {
  let p = geoCache.get(key)
  if (!p) {
    p = (async () => {
      const blob = await fetchBlob(url)
      const buf = await blob.arrayBuffer()
      const geo = loader.parse(buf)
      geo.computeVertexNormals()
      const pos = geo.getAttribute('position') as THREE.BufferAttribute
      let cx = 0, cy = 0, cz = 0
      const n = pos.count
      for (let i = 0; i < n; i++) { cx += pos.getX(i); cy += pos.getY(i); cz += pos.getZ(i) }
      cx /= Math.max(1, n); cy /= Math.max(1, n); cz /= Math.max(1, n)
      geo.translate(-cx, -cy, -cz)
      geo.computeBoundingBox()
      geo.computeBoundingSphere()
      return { geo, center: [cx, cy, cz] as [number, number, number] }
    })()
    geoCache.set(key, p)
    p.catch(() => geoCache.delete(key))
  }
  return p
}

function buildPart(it: AssemblyItem, idx: number) {
  if (!scene) return
  const pivot = new THREE.Group()
  pivot.userData.itemId = it.id
  scene.add(pivot)
  const p: PartObj = { pivot, mesh: null, key: '', loaded: false, center: [0, 0, 0], basePos: new THREE.Vector3() }
  parts.set(it.id, p)
  applyItemToPart(it, idx, true)
  void attachGeometry(it, p)
}

async function attachGeometry(it: AssemblyItem, p: PartObj) {
  const key = `${it.project}@${it.version}`
  p.key = key
  loadingCount.value++
  try {
    const { geo, center } = await loadGeo(key, `/api/projects/${it.project}/versions/${it.version}/model.stl`)
    if (disposed || parts.get(it.id) !== p) return
    const idx = props.items.findIndex((x) => x.id === it.id)
    const cur = props.items[idx] || it
    p.center = center
    const mesh = new THREE.Mesh(geo, materialFor(partColor(cur, idx), cur.id === props.selectedId, false, isBad(cur.id)))
    mesh.userData.itemId = cur.id
    mesh.castShadow = false
    p.mesh = mesh
    p.loaded = true
    p.pivot.add(mesh)
    applyItemToPart(cur, idx, true)
    if (!didFit) {
      didFit = true
      fitView()
    }
  } catch {
    failedCount.value++
  } finally {
    loadingCount.value = Math.max(0, loadingCount.value - 1)
  }
}

function applyItemToPart(it: AssemblyItem, idx: number, force = false) {
  const p = parts.get(it.id)
  if (!p) return
  if (!force && dragging && props.selectedId === it.id) return
  const c = p.center
  const x = Number(it.x || 0), y = Number(it.y || 0), z = Number(it.z || 0)
  p.basePos.set(c[0] + x, c[1] + y, c[2] + z)
  p.pivot.position.copy(p.basePos)
  const e = new THREE.Euler(
    ((Number(it.rx) || 0) * Math.PI) / 180,
    ((Number(it.ry) || 0) * Math.PI) / 180,
    ((Number(it.rz) || 0) * Math.PI) / 180,
    'ZYX',
  )
  p.pivot.quaternion.setFromEuler(e)
  p.pivot.visible = it.visible !== false
  if (p.mesh) {
    p.mesh.material = materialFor(partColor(it, idx), it.id === props.selectedId, false, isBad(it.id))
    p.mesh.visible = it.visible !== false
  }
}

function assemblyCenter(): THREE.Vector3 {
  const v = new THREE.Vector3()
  let n = 0
  for (const p of parts.values()) {
    if (!p.basePos.lengthSq()) continue
    v.add(p.basePos)
    n++
  }
  if (n) v.multiplyScalar(1 / n)
  return v
}

function snapObjects() {
  const c = assemblyCenter()
  const f = explode.value
  for (const p of parts.values()) {
    if (!p.basePos.lengthSq()) continue
    p.pivot.position.copy(p.basePos)
    if (f !== 0) p.pivot.position.addScaledVector(p.basePos.clone().sub(c), f)
  }
  attachGizmo()
}

function setExplode(v: number) {
  explode.value = v
  snapObjects()
}

function syncParts() {
  if (!scene) return
  const seen = new Set<string>()
  props.items.forEach((it, idx) => {
    seen.add(it.id)
    const p = parts.get(it.id)
    if (!p) {
      buildPart(it, idx)
    } else {
      const wantKey = `${it.project}@${it.version}`
      if (p.key && p.key !== wantKey) {
        // 引用的项目/版本发生变化：重新加载几何体
        if (p.mesh) {
          p.pivot.remove(p.mesh)
          p.mesh = null
        }
        p.loaded = false
        void attachGeometry(it, p)
      }
      applyItemToPart(it, idx)
    }
  })
  for (const [id, p] of [...parts.entries()]) {
    if (!seen.has(id)) {
      disposeObj(p.pivot)
      scene.remove(p.pivot)
      parts.delete(id)
    }
  }
  snapObjects()
}

function attachGizmo() {
  if (!tc) return
  if (dragging) return
  const p = props.selectedId ? parts.get(props.selectedId) : undefined
  if (p && p.pivot.visible) {
    tc.attach(p.pivot)
  } else {
    tc.detach()
  }
  tc.setMode(mode.value)
  tc.setSpace(space.value)
  tc.setTranslationSnap(snap.value ? 1 : null)
  tc.setRotationSnap(snap.value ? (Math.PI / 180) * 5 : null)
}

function fitView() {
  if (!camera || !controls) return
  const box = new THREE.Box3()
  let any = false
  for (const p of parts.values()) {
    if (!p.mesh || !p.pivot.visible) continue
    const b = p.mesh.geometry.boundingBox
    if (!b) continue
    const wb = b.clone().applyMatrix4(p.pivot.matrixWorld)
    box.union(wb)
    any = true
  }
  if (!any) {
    controls.target.set(0, 0, 0)
    camera.position.set(220, -260, 180)
    return
  }
  const c = box.getCenter(new THREE.Vector3())
  const size = box.getSize(new THREE.Vector3())
  const r = Math.max(size.x, size.y, size.z, 10)
  const dist = (r * 1.55) / Math.tan((camera.fov * Math.PI) / 360)
  const dir = new THREE.Vector3(1.0, -1.25, 0.85).normalize()
  controls.target.copy(c)
  camera.position.copy(c).addScaledVector(dir, dist)
  camera.near = Math.max(0.1, dist / 2000)
  camera.far = Math.max(10000, dist * 20)
  camera.updateProjectionMatrix()
  controls.update()
}

function raycastAt(clientX: number, clientY: number): string | null {
  const el = host.value
  if (!el || !camera) return null
  const rect = el.getBoundingClientRect()
  ndc.x = ((clientX - rect.left) / rect.width) * 2 - 1
  ndc.y = -((clientY - rect.top) / rect.height) * 2 + 1
  raycaster.setFromCamera(ndc, camera)
  const meshes: THREE.Object3D[] = []
  for (const p of parts.values()) {
    if (p.mesh && p.mesh.visible) meshes.push(p.mesh)
  }
  const hits = raycaster.intersectObjects(meshes, false)
  if (!hits.length) return null
  return (hits[0].object.userData.itemId as string) || null
}

function onDown(ev: PointerEvent) {
  if (ev.button !== 0) return
  ptrDown = { x: ev.clientX, y: ev.clientY, btn: ev.button }
  // 悬停高亮用的名称提示
  void ev
}

function onMove(ev: PointerEvent) {
  if (dragging || ptrDown) return
  const id = raycastAt(ev.clientX, ev.clientY)
  const it = id ? props.items.find((x) => x.id === id) : null
  hoverName.value = it ? it.name : ''
}

function onUp(ev: PointerEvent) {
  const d = ptrDown
  ptrDown = null
  if (!d || d.btn !== 0 || dragging) return
  if (tc && (tc as any).axis) return
  if (Math.hypot(ev.clientX - d.x, ev.clientY - d.y) > 5) return
  const id = raycastAt(ev.clientX, ev.clientY)
  if (id) emit('update:selectedId', id)
}

function setMode(m: 'translate' | 'rotate') {
  mode.value = m
  attachGizmo()
}
function setSpace(s: 'world' | 'local') {
  space.value = s
  attachGizmo()
}
function toggleSnap() {
  snap.value = !snap.value
  attachGizmo()
}
function clearSel() {
  emit('update:selectedId', '')
}

watch(() => props.items, () => syncParts(), { deep: true })
watch(() => props.selectedId, () => {
  props.items.forEach((it, i) => applyItemToPart(it, i))
  attachGizmo()
})
watch(mode, () => attachGizmo())
watch(space, () => attachGizmo())
watch(snap, () => attachGizmo())
watch(() => props.height, () => resize())
watch(() => props.interferences, () => refreshMaterials(), { deep: true })
watch(() => props.cog, () => updateCog(), { deep: true })
watch(showCog, () => updateCog())

onMounted(() => {
  init()
  window.addEventListener('resize', resize)
})

onBeforeUnmount(() => {
  disposed = true
  cancelAnimationFrame(raf)
  window.removeEventListener('resize', resize)
  ro?.disconnect()
  if (tc) {
    try { tc.detach() } catch { /* ignore */ }
    tc.dispose()
  }
  controls?.dispose()
  if (cogMesh) {
    cogMesh.geometry.dispose()
    ;(cogMesh.material as THREE.Material).dispose()
    cogMesh = null
  }
  for (const p of parts.values()) {
    if (scene) scene.remove(p.pivot)
  }
  parts.clear()
  for (const key of geoCache.keys()) {
    void key
  }
  for (const pr of geoCache.values()) {
    pr.then((g) => g.geo.dispose()).catch(() => {})
  }
  geoCache.clear()
  for (const m of matCache.values()) m.dispose()
  matCache.clear()
  renderer?.dispose()
  if (renderer?.domElement?.parentElement) renderer.domElement.parentElement.removeChild(renderer.domElement)
  renderer = null
  scene = null
  camera = null
  controls = null
  tc = null
})

defineExpose({ fitView })
</script>

<template>
  <div class="av" :style="{ height: (height || 340) + 'px' }">
    <div ref="host" class="av-canvas"></div>
    <div class="av-bar">
      <button class="btn btn-sm" :class="{ on: mode === 'translate' }" :title="tr('移动选中零件（拖动坐标轴手柄）', 'Move selected part (drag the axis handles)')" @click="setMode('translate')">
        <Icon name="sliders" :size="13" />{{ tr('移动', 'Move') }}
      </button>
      <button class="btn btn-sm" :class="{ on: mode === 'rotate' }" :title="tr('旋转选中零件（拖动圆环手柄）', 'Rotate selected part (drag the ring handles)')" @click="setMode('rotate')">
        <Icon name="rotate" :size="13" />{{ tr('旋转', 'Rotate') }}
      </button>
      <button class="btn btn-sm" :class="{ on: space === 'local' }" :title="tr('切换世界/局部坐标系', 'Toggle world/local axes')" @click="setSpace(space === 'world' ? 'local' : 'world')">
        {{ space === 'world' ? tr('世界', 'World') : tr('局部', 'Local') }}
      </button>
      <button class="btn btn-sm" :class="{ on: snap }" :title="tr('吸附：移动 1 mm，旋转 5°', 'Snap: 1 mm move, 5° rotate')" @click="toggleSnap">
        {{ tr('吸附', 'Snap') }}
      </button>
      <button class="btn btn-sm" :class="{ on: showCog }" :title="tr('显示/隐藏整体质心（COG）标记', 'Show/hide assembly center of gravity (COG) marker')" @click="showCog = !showCog">
        {{ tr('质心', 'COG') }}
      </button>
      <button class="btn btn-sm btn-icon" :title="tr('适应视图', 'Fit view')" @click="fitView"><Icon name="fullscreen" :size="13" /></button>
      <span class="grow"></span>
      <label class="av-exp" :title="tr('仅预览爆炸效果，不改写坐标', 'Preview exploded view only; coordinates are not modified')">
        <span>{{ tr('爆炸', 'Explode') }}</span>
        <input type="range" min="0" max="3" step="0.05" :value="explode" @input="setExplode(Number(($event.target as HTMLInputElement).value))" />
        <b class="mono">{{ fmtNum(explode, 2) }}</b>
      </label>
    </div>
    <div v-if="loadingCount" class="av-badge"><span class="dots">{{ tr(`正在加载零件模型…`, `Loading part models…`) }}</span></div>
    <div v-else-if="!items.length" class="av-empty">{{ tr('添加零件后在此直接查看并拖动 3D 模型', 'Add parts to view and drag them directly in 3D') }}</div>
    <div v-else-if="!props.selectedId" class="av-hint">{{ tr('点击零件选中，拖动箭头移动、拖动圆环旋转；右键/左键拖空白处旋转视角，滚轮缩放', 'Click a part to select; drag arrows to move, rings to rotate; drag empty space to orbit, wheel to zoom') }}</div>
    <div v-else class="av-hint av-sel">
      <b>{{ items.find((x) => x.id === props.selectedId)?.name }}</b>
      <span class="mono">
        X {{ fmtNum(items.find((x) => x.id === props.selectedId)?.x, 2) }} · Y {{ fmtNum(items.find((x) => x.id === props.selectedId)?.y, 2) }} · Z {{ fmtNum(items.find((x) => x.id === props.selectedId)?.z, 2) }}
      </span>
      <button class="btn btn-sm btn-ghost btn-icon" :title="tr('取消选中', 'Deselect')" @click="clearSel"><Icon name="close" :size="12" /></button>
    </div>
    <div v-if="failedCount" class="av-badge av-err">{{ tr(`${failedCount} 个零件模型加载失败`, `${failedCount} part model(s) failed to load`) }}</div>
    <div v-if="snapCue" class="av-snap"><Icon name="link" :size="12" />{{ tr(`已吸附：${snapCue}`, `Snapped: ${snapCue}`) }}</div>
    <div v-if="interferences.length" class="av-legend"><i></i>{{ tr(`${interferences.length} 处干涉（红色高亮）`, `${interferences.length} interference(s) in red`) }}</div>
  </div>
</template>

<style scoped>
.av { position: relative; width: 100%; border: 1px solid var(--border); border-radius: 12px; overflow: hidden; background: #070c18; }
.av-canvas { position: absolute; inset: 0; }
.av-bar { position: absolute; top: 8px; left: 8px; right: 8px; display: flex; align-items: center; gap: 5px; flex-wrap: wrap; pointer-events: none; z-index: 2; }
.av-bar > * { pointer-events: auto; }
.av-bar .btn { background: rgba(13, 20, 36, 0.82); backdrop-filter: blur(6px); border-color: rgba(148, 163, 184, 0.28); }
.av-bar .btn.on { border-color: var(--hud, #38bdf8); color: var(--hud, #38bdf8); background: rgba(14, 42, 72, 0.9); }
.av-bar .grow { flex: 1; }
.av-exp { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; color: var(--text-2); background: rgba(13, 20, 36, 0.82); border: 1px solid rgba(148, 163, 184, 0.28); border-radius: 8px; padding: 3px 8px; backdrop-filter: blur(6px); }
.av-exp input[type='range'] { width: 90px; accent-color: var(--hud, #38bdf8); }
.av-exp b { min-width: 30px; text-align: right; color: var(--text); }
.av-badge, .av-hint, .av-empty { position: absolute; left: 50%; transform: translateX(-50%); z-index: 2; pointer-events: none; font-size: 12px; border-radius: 999px; padding: 4px 12px; background: rgba(8, 13, 24, 0.82); border: 1px solid rgba(148, 163, 184, 0.25); color: var(--text-2); backdrop-filter: blur(6px); white-space: nowrap; max-width: calc(100% - 24px); overflow: hidden; text-overflow: ellipsis; }
.av-badge { top: 50%; transform: translate(-50%, -50%); }
.av-hint { bottom: 8px; }
.av-hint.av-sel { pointer-events: auto; display: inline-flex; align-items: center; gap: 8px; color: var(--text); }
.av-err { top: 48px; color: #fca5a5; border-color: rgba(248, 113, 113, 0.45); }
.av-snap { position: absolute; left: 50%; top: 46px; transform: translateX(-50%); z-index: 3; display: inline-flex; align-items: center; gap: 5px; padding: 4px 12px; font-size: 12px; color: #bae6fd; background: rgba(12, 44, 74, 0.92); border: 1px solid rgba(56, 189, 248, 0.65); border-radius: 999px; pointer-events: none; white-space: nowrap; }
.av-legend { position: absolute; left: 8px; bottom: 8px; z-index: 2; display: inline-flex; align-items: center; gap: 6px; padding: 3px 9px; font-size: 12px; color: #fecaca; background: rgba(69, 10, 10, 0.85); border: 1px solid rgba(239, 68, 68, 0.5); border-radius: 999px; pointer-events: none; white-space: nowrap; }
.av-legend i { width: 9px; height: 9px; border-radius: 50%; background: #ef4444; display: inline-block; }
</style>
