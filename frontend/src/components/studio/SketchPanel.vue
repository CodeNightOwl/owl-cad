<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { api, fmtNum, type ProjectDetail, type Sketch, type SketchConstraint, type SketchEntity, type SketchViolation } from '../../api'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import { useStudio, errText, clone } from './ctx'
import { tr } from '../../i18n'
import SketchCanvas from './SketchCanvas.vue'

const ctx = useStudio()

const loading = ref(false)
const error = ref('')
const sketch = ref<Sketch>({ points: [], entities: [], constraints: [] })
const busy = ref('')
const solveInfo = ref<{ ok: boolean; max_residual?: number; iterations?: number; error?: string; violations?: SketchViolation[] } | null>(null)
const conflicts = ref<SketchViolation[]>([])
const dragging = ref(false)
const feature = ref<'extrude' | 'revolve' | 'sweep' | 'loft'>('extrude')
const note = ref('')
const height = ref('10')
const taper = ref('0')
const direction = ref('one')
const combine = ref('new')
const plane = ref('XY')
const offset = ref('0')
const pathSketch = ref<Sketch>({ points: [], entities: [], constraints: [] })
const angle = ref('360')
const axis = ref('X')
const path = ref('line')
const pathLen = ref('50')
const pitch = ref('5')
const diameter = ref('20')
const radius = ref('30')
const loftRuled = ref('no')
const loftSections = ref<Sketch[]>([])
const activeSec = ref(0)
const newName = ref('')
const newCategory = ref('mechanical')

async function load() {
  loading.value = true
  error.value = ''
  try {
    const r = await api.get<{ sketch: Sketch | null; default: Sketch }>(`/api/projects/${ctx.pid.value}/sketch`)
    sketch.value = clone(r.sketch || r.default || { points: [], entities: [], constraints: [] })
    if (!sketch.value.points) sketch.value.points = []
    if (!sketch.value.entities) sketch.value.entities = []
    if (!sketch.value.constraints) sketch.value.constraints = []
    plane.value = String(sketch.value.plane || 'XY').toUpperCase()
    offset.value = String(sketch.value.offset ?? 0)
    pathSketch.value = clone(sketch.value.path_sketch || { points: [], entities: [], constraints: [] })
    if (!pathSketch.value.points) pathSketch.value.points = []
    if (!pathSketch.value.entities) pathSketch.value.entities = []
    if (!pathSketch.value.constraints) pathSketch.value.constraints = []
    const ex = sketch.value.loft_sections && sketch.value.loft_sections.length
      ? sketch.value.loft_sections
      : (sketch.value.sweep_sections || [])
    loftSections.value = (clone(ex) as Sketch[]).map((x) => ({
      ...x, points: x.points || [], entities: x.entities || [], constraints: x.constraints || [],
    }))
    activeSec.value = 0
    solveInfo.value = null
    conflicts.value = []
  } catch (e) {
    error.value = errText(e, tr('加载草图失败', 'Failed to load sketch'))
  } finally {
    loading.value = false
  }
}
watch(ctx.pid, load)
onMounted(load)

async function loadDefault() {
  if (!window.confirm(tr('用示例草图替换当前草图？未保存的修改会丢失。', 'Replace the current sketch with the sample sketch? Unsaved changes will be lost.'))) return
  try {
    const r = await api.get<{ sketch: Sketch }>('/api/sketch/default')
    sketch.value = clone(r.sketch)
    plane.value = 'XY'
    offset.value = '0'
    pathSketch.value = { points: [], entities: [], constraints: [] }
    loftSections.value = []
    activeSec.value = 0
    solveInfo.value = null
  } catch (e) {
    toast(errText(e, tr('加载示例失败', 'Failed to load sample')), 'error')
  }
}

const pts = computed(() => sketch.value.points || [])
const ents = computed(() => sketch.value.entities || [])
const lineEnts = computed(() => ents.value.filter((e) => e.type === 'line'))
const roundEnts = computed(() => ents.value.filter((e) => e.type === 'circle' || e.type === 'arc'))

const CTYPES = computed<Array<{ value: string; label: string }>>(() => [
  { value: 'horizontal', label: tr('水平（直线）', 'Horizontal (line)') },
  { value: 'vertical', label: tr('竖直（直线）', 'Vertical (line)') },
  { value: 'coincident', label: tr('两点重合', 'Coincident points') },
  { value: 'fix_point', label: tr('固定点', 'Fix point') },
  { value: 'fix_entity', label: tr('固定图元（直线 / 圆 / 圆弧）', 'Fix entity (line / circle / arc)') },
  { value: 'midpoint', label: tr('中点（点在直线中点）', 'Midpoint (point at line midpoint)') },
  { value: 'symmetric', label: tr('对称（两点关于直线对称）', 'Symmetric (two points about a line)') },
  { value: 'point_on_line', label: tr('点在直线上', 'Point on line') },
  { value: 'point_on_circle', label: tr('点在圆 / 圆弧上', 'Point on circle / arc') },
  { value: 'parallel', label: tr('平行（两直线）', 'Parallel (two lines)') },
  { value: 'perpendicular', label: tr('垂直（两直线）', 'Perpendicular (two lines)') },
  { value: 'equal', label: tr('等长 / 等半径', 'Equal length / radius') },
  { value: 'concentric', label: tr('同心', 'Concentric') },
  { value: 'tangent', label: tr('相切', 'Tangent') },
  { value: 'distance_line', label: tr('直线长度 = 值', 'Line length = value') },
  { value: 'distance_pts', label: tr('两点距离 = 值', 'Point distance = value') },
  { value: 'distance_x', label: tr('两点水平距离 ΔX = 值', 'Horizontal distance ΔX = value') },
  { value: 'distance_y', label: tr('两点竖直距离 ΔY = 值', 'Vertical distance ΔY = value') },
  { value: 'distance_pt_line', label: tr('点到直线距离 = 值', 'Point-to-line distance = value') },
  { value: 'radius', label: tr('半径 = 值', 'Radius = value') },
  { value: 'diameter', label: tr('直径 = 值', 'Diameter = value') },
  { value: 'angle', label: tr('两直线夹角 = 值（度）', 'Angle between lines = value (deg)') },
])

const cf = reactive({ type: 'horizontal', e: '', e1: '', e2: '', p1: '', p2: '', p: '', value: '' })

function needLines(type: string) {
  return ['distance_line', 'parallel', 'perpendicular', 'angle'].includes(type)
}
function needAny(type: string) {
  return ['equal', 'concentric', 'tangent'].includes(type)
}

function cLabel(c: SketchConstraint): string {
  const t = c.type
  const names: Record<string, string> = {
    fix: tr('固定', 'Fixed'), horizontal: tr('水平', 'Horizontal'), vertical: tr('竖直', 'Vertical'),
    coincident: tr('重合', 'Coincident'), parallel: tr('平行', 'Parallel'),
    perpendicular: tr('垂直', 'Perpendicular'), equal: tr('相等', 'Equal'), concentric: tr('同心', 'Concentric'),
    tangent: tr('相切', 'Tangent'), distance: tr('距离', 'Distance'), radius: tr('半径', 'Radius'), angle: tr('角度', 'Angle'),
    midpoint: tr('中点', 'Midpoint'), symmetric: tr('对称', 'Symmetric'), point_on_line: tr('点在线上', 'Point on line'),
    point_on_circle: tr('点在圆上', 'Point on circle'), distance_x: tr('水平距离', 'ΔX'), distance_y: tr('竖直距离', 'ΔY'),
    diameter: tr('直径', 'Diameter'),
  }
  const head = names[t] || t
  if (t === 'fix') {
    return c.p
      ? tr(`${head}点 ${c.p} (${fmtNum(c.x, 2)}, ${fmtNum(c.y, 2)})`, `${head} point ${c.p} (${fmtNum(c.x, 2)}, ${fmtNum(c.y, 2)})`)
      : tr(`${head}图元 ${c.e}`, `${head} entity ${c.e}`)
  }
  if (t === 'horizontal' || t === 'vertical') return tr(`${head}：${c.e}`, `${head}: ${c.e}`)
  if (t === 'coincident') return tr(`${head}：${c.p1} ↔ ${c.p2}`, `${head}: ${c.p1} ↔ ${c.p2}`)
  if (t === 'distance') {
    if (c.p1 && c.p2) return tr(`${c.p1}–${c.p2} 距离 = ${c.value}`, `${c.p1}–${c.p2} distance = ${c.value}`)
    if (c.p && c.e) return tr(`${c.p} 到 ${c.e} 距离 = ${c.value}`, `${c.p} to ${c.e} distance = ${c.value}`)
    return tr(`${c.e} 长度 = ${c.value}`, `${c.e} length = ${c.value}`)
  }
  if (t === 'distance_x' || t === 'distance_y') return tr(`${head}：${c.p1}→${c.p2} = ${c.value}`, `${head}: ${c.p1}→${c.p2} = ${c.value}`)
  if (t === 'midpoint') return tr(`${head}：${c.p} = ${c.e} 中点`, `${head}: ${c.p} = midpoint of ${c.e}`)
  if (t === 'point_on_line') return tr(`${head}：${c.p} ∈ ${c.e}`, `${head}: ${c.p} ∈ ${c.e}`)
  if (t === 'point_on_circle') return tr(`${head}：${c.p} 在 ${c.e} 上`, `${head}: ${c.p} on ${c.e}`)
  if (t === 'symmetric') return tr(`${head}：${c.p1} ↔ ${c.p2} 关于 ${c.e}`, `${head}: ${c.p1} ↔ ${c.p2} about ${c.e}`)
  if (t === 'radius') return tr(`${c.e} 半径 = ${c.value}`, `${c.e} radius = ${c.value}`)
  if (t === 'diameter') return tr(`${c.e} 直径 = ${c.value}`, `${c.e} diameter = ${c.value}`)
  if (t === 'angle') return tr(`${head}：${c.e1} / ${c.e2} = ${c.value}°`, `${head}: ${c.e1} / ${c.e2} = ${c.value}°`)
  return tr(`${head}：${c.e1 || ''} / ${c.e2 || ''}`, `${head}: ${c.e1 || ''} / ${c.e2 || ''}`)
}

function addConstraint() {
  const c: SketchConstraint = { type: '' }
  const t = cf.type
  const val = Number(cf.value)
  if (t === 'horizontal' || t === 'vertical') {
    if (!cf.e) { toast(tr('请选择直线', 'Select a line'), 'info'); return }
    c.type = t; c.e = cf.e
  } else if (t === 'coincident') {
    if (!cf.p1 || !cf.p2 || cf.p1 === cf.p2) { toast(tr('请选择两个不同的点', 'Select two different points'), 'info'); return }
    c.type = t; c.p1 = cf.p1; c.p2 = cf.p2
  } else if (t === 'fix_point') {
    const p = pts.value.find((x) => x.id === cf.p)
    if (!p) { toast(tr('请选择要固定的点', 'Select a point to fix'), 'info'); return }
    c.type = 'fix'; c.p = p.id; c.x = p.x; c.y = p.y
  } else if (t === 'fix_entity') {
    if (!cf.e) { toast(tr('请选择要固定的图元', 'Select an entity to fix'), 'info'); return }
    c.type = 'fix'; c.e = cf.e
  } else if (t === 'midpoint' || t === 'point_on_line' || t === 'point_on_circle' || t === 'distance_pt_line') {
    if (!cf.e || !cf.p) { toast(tr('请选择图元与点', 'Select an entity and a point'), 'info'); return }
    if (t === 'point_on_circle' && !roundEnts.value.some((e) => e.id === cf.e)) { toast(tr('请选择圆或圆弧', 'Select a circle or arc'), 'info'); return }
    if (t === 'distance_pt_line') {
      if (cf.value === '' || !Number.isFinite(val)) { toast(tr('请填写距离', 'Enter a distance'), 'info'); return }
      c.type = 'distance'; c.p = cf.p; c.e = cf.e; c.value = val
    } else {
      c.type = t; c.p = cf.p; c.e = cf.e
    }
  } else if (t === 'symmetric') {
    if (!cf.e || !cf.p1 || !cf.p2 || cf.p1 === cf.p2) { toast(tr('请选择直线与两个不同的点', 'Select a line and two different points'), 'info'); return }
    c.type = 'symmetric'; c.e = cf.e; c.p1 = cf.p1; c.p2 = cf.p2
  } else if (t === 'distance_x' || t === 'distance_y') {
    if (!cf.p1 || !cf.p2 || cf.p1 === cf.p2) { toast(tr('请选择两个不同的点', 'Select two different points'), 'info'); return }
    let v = val
    if (cf.value === '') {
      const a = pts.value.find((x) => x.id === cf.p1), b = pts.value.find((x) => x.id === cf.p2)
      v = a && b ? (t === 'distance_x' ? b.x - a.x : b.y - a.y) : NaN
    }
    if (!Number.isFinite(v)) { toast(tr('距离无效', 'Invalid distance'), 'info'); return }
    c.type = t; c.p1 = cf.p1; c.p2 = cf.p2; c.value = Number(v.toFixed(3))
  } else if (t === 'diameter') {
    let v = val
    if (cf.value === '') {
      const e = roundEnts.value.find((x) => x.id === cf.e) as any
      if (e?.type === 'circle') v = Number(e.r) * 2
      else if (e?.type === 'arc') {
        const ctr = pts.value.find((x) => x.id === e.center), q = pts.value.find((x) => x.id === e.p1)
        if (ctr && q) v = Math.hypot(q.x - ctr.x, q.y - ctr.y) * 2
      }
    }
    if (!cf.e || !Number.isFinite(v)) { toast(tr('请选择圆/圆弧并填写直径', 'Select a circle/arc and enter its diameter'), 'info'); return }
    c.type = 'diameter'; c.e = cf.e; c.value = v
  } else if (t === 'parallel' || t === 'perpendicular' || t === 'angle') {
    if (!cf.e1 || !cf.e2 || cf.e1 === cf.e2) { toast(tr('请选择两条不同的直线', 'Select two different lines'), 'info'); return }
    c.type = t; c.e1 = cf.e1; c.e2 = cf.e2
    if (t === 'angle') {
      const v = cf.value === '' ? 90 : val
      if (!Number.isFinite(v)) { toast(tr('角度无效', 'Invalid angle'), 'info'); return }
      c.value = v
    }
  } else if (t === 'equal' || t === 'concentric' || t === 'tangent') {
    if (!cf.e1 || !cf.e2 || cf.e1 === cf.e2) { toast(tr('请选择两个不同的图元', 'Select two different entities'), 'info'); return }
    c.type = t; c.e1 = cf.e1; c.e2 = cf.e2
  } else if (t === 'distance_line') {
    if (!cf.e || cf.value === '' || !Number.isFinite(val)) { toast(tr('请选择直线并填写长度', 'Select a line and enter its length'), 'info'); return }
    c.type = 'distance'; c.e = cf.e; c.value = val
  } else if (t === 'distance_pts') {
    if (!cf.p1 || !cf.p2 || cf.p1 === cf.p2) { toast(tr('请选择两个不同的点', 'Select two different points'), 'info'); return }
    let v = val
    if (cf.value === '') {
      const a = pts.value.find((x) => x.id === cf.p1), b = pts.value.find((x) => x.id === cf.p2)
      v = a && b ? Math.hypot(b.x - a.x, b.y - a.y) : NaN
    }
    if (!Number.isFinite(v)) { toast(tr('距离无效', 'Invalid distance'), 'info'); return }
    c.type = 'distance'; c.p1 = cf.p1; c.p2 = cf.p2; c.value = Number(v.toFixed(3))
  } else if (t === 'radius') {
    if (!cf.e || cf.value === '' || !Number.isFinite(val)) { toast(tr('请选择圆/圆弧并填写半径', 'Select a circle/arc and enter its radius'), 'info'); return }
    c.type = 'radius'; c.e = cf.e; c.value = val
  }
  sketch.value.constraints.push(c)
  cf.value = ''
  toast(tr('已添加约束，记得点击「求解」', 'Constraint added — click Solve to apply'), 'ok')
}

function removeConstraint(i: number) {
  sketch.value.constraints.splice(i, 1)
  solveInfo.value = null
  conflicts.value = conflicts.value
    .filter((c) => c.index !== i)
    .map((c) => (c.index > i ? { ...c, index: c.index - 1 } : c))
}

// ── 拖动点实时求解（固定被拖动的点，rAF 节流，不打断当前交互） ──
let dragReq: { id: string; x: number; y: number } | null = null
let dragRaf = 0
let dragBusy = false
let dragSeq = 0

function onCanvasChange() {
  if (dragging.value) return
  solveInfo.value = null
  conflicts.value = []
}

function scheduleLiveSolve() {
  if (dragRaf) return
  dragRaf = requestAnimationFrame(() => {
    dragRaf = 0
    liveSolve()
  })
}

async function liveSolve() {
  if (!dragReq || dragBusy) return
  const req = dragReq
  dragReq = null
  const sk = sketch.value
  if (!(sk.constraints || []).length && !(sk.entities || []).some((e) => e.type === 'arc')) return
  dragBusy = true
  const seq = ++dragSeq
  try {
    const payload = clone(sk) as Sketch
    payload.constraints = [...(payload.constraints || []), { type: 'fix', p: req.id, x: req.x, y: req.y }]
    const r = await api.post<{ ok: boolean; sketch: Sketch; max_residual: number; iterations: number; error?: string; violations?: SketchViolation[] }>(
      `/api/projects/${ctx.pid.value}/sketch/solve`, { sketch: payload },
    )
    if (seq !== dragSeq || !dragging.value) return
    if (r.sketch) {
      sk.points = r.sketch.points || sk.points
      sk.entities = r.sketch.entities || sk.entities
      const latest = dragReq as { id: string; x: number; y: number } | null
      if (latest && sk.points) {
        const dp = sk.points.find((p) => p.id === req.id)
        if (dp) { dp.x = latest.x; dp.y = latest.y }
      }
    }
    conflicts.value = r.violations || []
  } catch {
    /* 实时求解失败时保持手动拖动 */
  } finally {
    dragBusy = false
    if ((dragReq as unknown) && dragging.value) scheduleLiveSolve()
  }
}

function onDragStart(p: { id: string; x: number; y: number }) {
  dragging.value = true
  solveInfo.value = null
  dragReq = { ...p }
  scheduleLiveSolve()
}
function onDragMove(p: { id: string; x: number; y: number }) {
  if (!dragging.value) return
  dragReq = { ...p }
  scheduleLiveSolve()
}
function onDragEnd() {
  dragging.value = false
  dragReq = null
  dragSeq++
  if (dragRaf) { cancelAnimationFrame(dragRaf); dragRaf = 0 }
  // 松手后做一次完整求解，确认约束结果与冲突
  if ((sketch.value.constraints || []).length) {
    solve()
  } else {
    conflicts.value = []
  }
}
onBeforeUnmount(() => {
  if (dragRaf) cancelAnimationFrame(dragRaf)
  dragSeq++
})

const conflictMap = computed<Record<number, SketchViolation>>(() => {
  const m: Record<number, SketchViolation> = {}
  for (const c of conflicts.value) m[c.index] = c
  return m
})

function syncExtras() {
  sketch.value.plane = plane.value
  sketch.value.offset = Number(offset.value) || 0
  sketch.value.path_sketch = pathSketch.value
  if (feature.value === 'loft') {
    delete sketch.value.sweep_sections
    if (loftSections.value.length) sketch.value.loft_sections = loftSections.value
    else delete sketch.value.loft_sections
  } else if (feature.value === 'sweep') {
    delete sketch.value.loft_sections
    if (loftSections.value.length) sketch.value.sweep_sections = loftSections.value
    else delete sketch.value.sweep_sections
  }
}

function defaultT(i: number) {
  const n = Math.max(1, loftSections.value.length)
  return Math.round(((i + 1) / n) * 1000) / 1000
}

function adoptSketch(rk: Sketch) {
  sketch.value = clone(rk)
  if (sketch.value.path_sketch) pathSketch.value = clone(sketch.value.path_sketch)
  const ex = sketch.value.loft_sections && sketch.value.loft_sections.length
    ? sketch.value.loft_sections
    : sketch.value.sweep_sections
  if (ex && ex.length) {
    loftSections.value = (clone(ex) as Sketch[]).map((x) => ({
      ...x, points: x.points || [], entities: x.entities || [], constraints: x.constraints || [],
    }))
  }
  syncExtras()
}

function onPathChange() {
  sketch.value.path_sketch = pathSketch.value
  solveInfo.value = null
}

// ── 放样/混合：额外截面编辑 ──
const activeSketch = computed<Sketch>(() => {
  if (activeSec.value <= 0) return sketch.value
  return loftSections.value[activeSec.value - 1] || sketch.value
})
const activeOffset = computed<string>({
  get: () => (activeSec.value <= 0 ? offset.value : String(loftSections.value[activeSec.value - 1]?.offset ?? 0)),
  set: (v: string) => {
    if (activeSec.value <= 0) offset.value = v
    else if (loftSections.value[activeSec.value - 1]) {
      loftSections.value[activeSec.value - 1].offset = Number(v) || 0
      syncExtras()
    }
  },
})
const activeT = computed<string>({
  get: () => {
    const cur = loftSections.value[activeSec.value - 1]
    if (!cur) return ''
    return String(cur.t ?? defaultT(activeSec.value - 1))
  },
  set: (v: string) => {
    const cur = loftSections.value[activeSec.value - 1]
    if (cur) {
      const num = Number(v)
      cur.t = Number.isFinite(num) ? num : 0
      syncExtras()
    }
  },
})
function onLoftEdit() {
  solveInfo.value = null
  syncExtras()
}
function addLoftSection() {
  syncExtras()
  const base: Sketch = activeSketch.value || sketch.value
  let sec: Sketch
  if (feature.value === 'sweep') {
    const cur = activeSec.value <= 0 ? null : loftSections.value[activeSec.value - 1]
    const prevT = activeSec.value <= 0 ? 0 : Number(cur?.t ?? defaultT(activeSec.value - 1)) || 0
    sec = {
      points: clone(base.points || []),
      entities: clone(base.entities || []),
      constraints: clone(base.constraints || []),
      t: Math.round(Math.min(1, prevT + 0.5) * 1000) / 1000,
    }
  } else {
    const prevOff = Number(activeSec.value <= 0 ? offset.value : (loftSections.value[activeSec.value - 1]?.offset ?? 0)) || 0
    sec = {
      points: clone(base.points || []),
      entities: clone(base.entities || []),
      constraints: clone(base.constraints || []),
      offset: Math.round((prevOff + 20) * 1000) / 1000,
    }
  }
  loftSections.value.push(sec)
  activeSec.value = loftSections.value.length
  syncExtras()
  solveInfo.value = null
}
function copyMainToSection() {
  const i = activeSec.value - 1
  if (i < 0 || !sketch.value) return
  const cur = loftSections.value[i]
  const c = clone(sketch.value) as Sketch
  delete c.loft_sections; delete c.path_sketch; delete c.sweep_sections; delete c.offset; delete c.t
  const next: Sketch = { points: c.points || [], entities: c.entities || [], constraints: c.constraints || [] }
  if (feature.value === 'sweep') next.t = cur?.t ?? defaultT(i)
  else next.offset = cur?.offset ?? 0
  loftSections.value.splice(i, 1, next)
  syncExtras()
  solveInfo.value = null
}
function removeLoftSection() {
  if (activeSec.value <= 0) return
  loftSections.value.splice(activeSec.value - 1, 1)
  activeSec.value = 0
  syncExtras()
  solveInfo.value = null
}

async function solve() {
  syncExtras()
  busy.value = 'solve'
  try {
    const r = await api.post<{ ok: boolean; sketch: Sketch; max_residual: number; iterations: number; error?: string; violations?: SketchViolation[] }>(`/api/projects/${ctx.pid.value}/sketch/solve`, { sketch: sketch.value })
    if (r.sketch) adoptSketch(r.sketch)
    solveInfo.value = { ok: r.ok, max_residual: r.max_residual, iterations: r.iterations, error: r.error, violations: r.violations || [] }
    conflicts.value = r.violations || []
    if (!r.ok) toast(r.error || tr('草图约束未收敛', 'Sketch constraints did not converge'), 'error', 5000)
  } catch (e) {
    toast(errText(e, tr('求解失败', 'Solve failed')), 'error', 5000)
  } finally {
    busy.value = ''
  }
}

async function saveSketch() {
  busy.value = 'save'
  syncExtras()
  try {
    await api.put(`/api/projects/${ctx.pid.value}/sketch`, { sketch: sketch.value })
    toast(tr('草图已保存', 'Sketch saved'), 'ok')
  } catch (e) {
    toast(errText(e, tr('保存失败', 'Save failed')), 'error')
  } finally {
    busy.value = ''
  }
}

const FEATURES = computed(() => [
  { value: 'extrude', label: tr('拉伸 Extrude', 'Extrude') },
  { value: 'revolve', label: tr('旋转 Revolve', 'Revolve') },
  { value: 'sweep', label: tr('扫掠 Sweep', 'Sweep') },
  { value: 'loft', label: tr('放样/混合 Loft', 'Loft') },
])
const featLabel = computed(() => FEATURES.value.find((f) => f.value === feature.value)?.label || feature.value)

function buildParams(): Record<string, unknown> {
  syncExtras()
  const p: Record<string, unknown> = {}
  const n = (s: string, d: number) => {
    const v = Number(s)
    return Number.isFinite(v) ? v : d
  }
  p.combine = combine.value
  if (feature.value === 'extrude') {
    p.height = n(height.value, 10)
    const tp = n(taper.value, 0)
    if (tp) p.taper = tp
    p.direction = direction.value
  } else if (feature.value === 'revolve') {
    p.angle = n(angle.value, 360)
    p.axis = axis.value
  } else if (feature.value === 'loft') {
    p.ruled = loftRuled.value
    p.loft_sections = loftSections.value
  } else {
    p.path = path.value
    if (loftSections.value.length) p.sweep_sections = loftSections.value
    if (path.value === 'custom') {
      p.path_sketch = pathSketch.value
      p.path_len = n(pathLen.value, 50)
    } else {
      p.path_len = n(pathLen.value, 50)
      if (path.value === 'helix') {
        p.pitch = n(pitch.value, 5)
        p.diameter = n(diameter.value, 20)
      } else if (path.value === 'circle') {
        p.radius = n(radius.value, 30)
      }
    }
  }
  return p
}

async function build(preview: boolean) {
  busy.value = preview ? 'pv' : 'ap'
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/sketch/build`, {
      sketch: sketch.value, feature: feature.value, params: buildParams(), preview, note: note.value.trim(), save: true,
    })
    if (r.sketch) adoptSketch(r.sketch)
    if (preview) {
      ctx.preview({
        preview: r.preview, code: r.code, source: 'sketch',
        title: tr(`草图${featLabel.value}预览`, `Sketch ${featLabel.value} preview`),
        note: note.value.trim() || tr(`草图建模：${feature.value}`, `Sketch modeling: ${feature.value}`),
      })
    } else {
      toast(r.reply || tr('已生成模型', 'Model generated'), 'ok')
      ctx.applied(r)
    }
  } catch (e) {
    toast(errText(e, tr('生成失败', 'Generation failed')), 'error', 6000)
  } finally {
    busy.value = ''
  }
}

async function saveAsProject() {
  if (!newName.value.trim()) {
    toast(tr('请填写新项目名称', 'Enter a new project name'), 'info')
    return
  }
  busy.value = 'new'
  try {
    const r = await api.post<ProjectDetail>('/api/sketch/project', {
      name: newName.value.trim(), sketch: sketch.value, feature: feature.value,
      params: { ...buildParams(), combine: 'new' }, category: newCategory.value,
    })
    toast(tr(`已创建新项目「${r.name}」`, `Created project "${r.name}"`), 'ok')
    ctx.applied({ created: true, detail: r })
  } catch (e) {
    toast(errText(e, tr('创建失败', 'Create failed')), 'error', 6000)
  } finally {
    busy.value = ''
  }
}
</script>

<template>
  <div class="sp">
    <div v-if="error" class="st-err">{{ error }}</div>
    <div class="st-sec">
      <h4>
        <Icon name="ruler" :size="15" />{{ tr('2D 约束草图', '2D Constrained Sketch') }}
        <span class="grow"></span>
        <button class="btn btn-sm" :title="tr('载入示例草图（60×40 带孔板）', 'Load sample sketch (60×40 plate with hole)')" @click="loadDefault"><Icon name="template" :size="13" />{{ tr('示例', 'Sample') }}</button>
        <button class="btn btn-sm" :disabled="!!busy" :title="tr('保存草图到项目', 'Save sketch to project')" @click="saveSketch"><Icon :name="busy === 'save' ? 'refresh' : 'save'" :size="13" :class="{ spin: busy === 'save' }" />{{ tr('保存草图', 'Save Sketch') }}</button>
        <button class="btn btn-sm btn-primary" :disabled="!!busy" :title="tr('按约束求解所有点的位置', 'Solve all point positions from constraints')" @click="solve"><Icon :name="busy === 'solve' ? 'refresh' : 'target'" :size="13" :class="{ spin: busy === 'solve' }" />{{ tr('求解约束', 'Solve Constraints') }}</button>
      </h4>
      <div v-if="loading" class="st-empty"><span class="dots">{{ tr('正在读取草图…', 'Loading sketch…') }}</span></div>
      <template v-else>
        <div class="st-form sp-plane">
          <div class="st-field">
            <label>{{ tr('草图平面', 'Sketch Plane') }}</label>
            <select v-model="plane" class="select">
              <option value="XY">{{ tr('XY 平面（俯视，法向 +Z）', 'XY plane (top view, normal +Z)') }}</option>
              <option value="XZ">{{ tr('XZ 平面（前视，画布纵轴 = Z）', 'XZ plane (front view, canvas Y = Z)') }}</option>
              <option value="YZ">{{ tr('YZ 平面（侧视，画布横轴 = Y，纵轴 = Z）', 'YZ plane (side view, canvas X = Y, Y = Z)') }}</option>
            </select>
          </div>
          <div class="st-field">
            <label>{{ tr('平面偏移 mm', 'Plane offset mm') }}</label>
            <input v-model="offset" class="input" type="number" step="any" placeholder="0" />
          </div>
        </div>
        <SketchCanvas
          :sketch="sketch" :conflicts="conflicts.map((c) => c.index)"
          @change="onCanvasChange" @drag-start="onDragStart" @drag-move="onDragMove" @drag-end="onDragEnd" @dim-edit="solve"
        />
        <div v-if="dragging" class="st-note" style="margin: 6px 0 0">{{ tr('实时求解中：拖动点的同时约束会即时更新…', 'Live solving: constraints update while you drag…') }}</div>
      </template>
      <div v-if="solveInfo" :class="solveInfo.ok ? 'st-ok' : 'st-err'">
        <template v-if="solveInfo.ok">{{ tr(`约束已收敛：最大残差 ${fmtNum(solveInfo.max_residual, 6)}，迭代 ${solveInfo.iterations} 次`, `Converged: max residual ${fmtNum(solveInfo.max_residual, 6)}, ${solveInfo.iterations} iterations`) }}</template>
        <template v-else>{{ tr(`约束未收敛：${solveInfo.error || '请检查约束是否冲突或过约束'}（残差 ${fmtNum(solveInfo.max_residual, 4)}）`, `Not converged: ${solveInfo.error || 'check for conflicting or redundant constraints'} (residual ${fmtNum(solveInfo.max_residual, 4)})`) }}</template>
        <template v-if="conflicts.length">
          <div style="margin-top: 4px">
            {{ tr(`冲突约束 ${conflicts.length} 条：`, `${conflicts.length} conflicting constraint(s): `) }}
            <span v-for="c in conflicts" :key="c.index" class="st-pill" style="margin-right: 4px; background: rgba(239, 68, 68, 0.18); border-color: rgba(239, 68, 68, 0.5)">
              #{{ c.index + 1 }} {{ cLabel(sketch.constraints[c.index] || { type: c.type }) }}（{{ tr(`残差 ${fmtNum(c.residual, 3)}`, `residual ${fmtNum(c.residual, 3)}`) }}）
            </span>
          </div>
        </template>
      </div>
    </div>

    <div class="st-sec">
      <h4><Icon name="lock" :size="15" />{{ tr('约束', 'Constraints') }} <span class="st-pill">{{ tr(`${sketch.constraints.length} 条`, `${sketch.constraints.length} constraints`) }}</span></h4>
      <div v-if="!sketch.constraints.length" class="st-empty">{{ tr('还没有约束。自由拖动点后，用下面的约束固定尺寸与关系。', 'No constraints yet. Drag points freely, then use the constraints below to lock dimensions and relationships.') }}</div>
      <div v-else class="sp-cons">
        <div v-for="(c, i) in sketch.constraints" :key="i" class="sp-con" :class="{ bad: !!conflictMap[i] }" :title="conflictMap[i] ? tr(`约束冲突，残差 ${fmtNum(conflictMap[i].residual, 4)}`, `Conflicting constraint, residual ${fmtNum(conflictMap[i].residual, 4)}`) : ''">
          <span class="st-pill">{{ c.type }}</span>
          <span class="mono ellipsis">{{ cLabel(c) }}</span>
          <span v-if="conflictMap[i]" class="st-pill" style="background: rgba(239, 68, 68, 0.2); border-color: rgba(239, 68, 68, 0.55)">⚠ {{ fmtNum(conflictMap[i].residual, 3) }}</span>
          <span class="grow"></span>
          <button class="btn btn-sm btn-icon btn-ghost" :title="tr('删除约束', 'Delete constraint')" @click="removeConstraint(i)"><Icon name="close" :size="12" /></button>
        </div>
      </div>
      <div class="st-card sp-add">
        <div class="st-form">
          <div class="st-field">
            <label>{{ tr('约束类型', 'Constraint Type') }}</label>
            <select v-model="cf.type" class="select">
              <option v-for="t in CTYPES" :key="t.value" :value="t.value">{{ t.label }}</option>
            </select>
          </div>
          <div v-if="['horizontal', 'vertical', 'distance_line', 'midpoint', 'point_on_line', 'symmetric', 'distance_pt_line'].includes(cf.type)" class="st-field">
            <label>{{ tr('直线', 'Line') }}</label>
            <select v-model="cf.e" class="select">
              <option value="">{{ tr('选择直线…', 'Select line…') }}</option>
              <option v-for="e in lineEnts" :key="e.id" :value="e.id">{{ e.id }} ({{ e.p1 }}–{{ e.p2 }})</option>
            </select>
          </div>
          <div v-if="cf.type === 'fix_entity'" class="st-field">
            <label>{{ tr('图元', 'Entity') }}</label>
            <select v-model="cf.e" class="select">
              <option value="">{{ tr('选择直线 / 圆 / 圆弧…', 'Select line / circle / arc…') }}</option>
              <option v-for="e in ents" :key="e.id" :value="e.id">{{ e.id }} · {{ e.type }}</option>
            </select>
          </div>
          <div v-if="['parallel', 'perpendicular', 'angle'].includes(cf.type)" class="st-field">
            <label>{{ tr('直线 1', 'Line 1') }}</label>
            <select v-model="cf.e1" class="select">
              <option value="">{{ tr('选择…', 'Select…') }}</option>
              <option v-for="e in lineEnts" :key="e.id" :value="e.id">{{ e.id }} ({{ e.p1 }}–{{ e.p2 }})</option>
            </select>
          </div>
          <div v-if="['parallel', 'perpendicular', 'angle'].includes(cf.type)" class="st-field">
            <label>{{ tr('直线 2', 'Line 2') }}</label>
            <select v-model="cf.e2" class="select">
              <option value="">{{ tr('选择…', 'Select…') }}</option>
              <option v-for="e in lineEnts" :key="e.id" :value="e.id">{{ e.id }} ({{ e.p1 }}–{{ e.p2 }})</option>
            </select>
          </div>
          <div v-if="needAny(cf.type)" class="st-field">
            <label>{{ tr('图元 1', 'Entity 1') }}</label>
            <select v-model="cf.e1" class="select">
              <option value="">{{ tr('选择…', 'Select…') }}</option>
              <option v-for="e in ents" :key="e.id" :value="e.id">{{ e.id }} · {{ e.type }}</option>
            </select>
          </div>
          <div v-if="needAny(cf.type)" class="st-field">
            <label>{{ tr('图元 2', 'Entity 2') }}</label>
            <select v-model="cf.e2" class="select">
              <option value="">{{ tr('选择…', 'Select…') }}</option>
              <option v-for="e in ents" :key="e.id" :value="e.id">{{ e.id }} · {{ e.type }}</option>
            </select>
          </div>
          <div v-if="['radius', 'diameter', 'point_on_circle'].includes(cf.type)" class="st-field">
            <label>{{ tr('圆 / 圆弧', 'Circle / Arc') }}</label>
            <select v-model="cf.e" class="select">
              <option value="">{{ tr('选择…', 'Select…') }}</option>
              <option v-for="e in roundEnts" :key="e.id" :value="e.id">{{ e.id }} · {{ e.type }}</option>
            </select>
          </div>
          <div v-if="['coincident', 'distance_pts', 'distance_x', 'distance_y', 'symmetric'].includes(cf.type)" class="st-field">
            <label>{{ tr('点 1', 'Point 1') }}</label>
            <select v-model="cf.p1" class="select">
              <option value="">{{ tr('选择…', 'Select…') }}</option>
              <option v-for="p in pts" :key="p.id" :value="p.id">{{ p.id }} @ ({{ fmtNum(p.x, 1) }}, {{ fmtNum(p.y, 1) }})</option>
            </select>
          </div>
          <div v-if="['coincident', 'distance_pts', 'distance_x', 'distance_y', 'symmetric'].includes(cf.type)" class="st-field">
            <label>{{ tr('点 2', 'Point 2') }}</label>
            <select v-model="cf.p2" class="select">
              <option value="">{{ tr('选择…', 'Select…') }}</option>
              <option v-for="p in pts" :key="p.id" :value="p.id">{{ p.id }} @ ({{ fmtNum(p.x, 1) }}, {{ fmtNum(p.y, 1) }})</option>
            </select>
          </div>
          <div v-if="['fix_point', 'midpoint', 'point_on_line', 'point_on_circle', 'distance_pt_line'].includes(cf.type)" class="st-field">
            <label>{{ tr('点', 'Point') }}</label>
            <select v-model="cf.p" class="select">
              <option value="">{{ tr('选择…', 'Select…') }}</option>
              <option v-for="p in pts" :key="p.id" :value="p.id">{{ p.id }} @ ({{ fmtNum(p.x, 1) }}, {{ fmtNum(p.y, 1) }})</option>
            </select>
          </div>
          <div v-if="['distance_line', 'distance_pts', 'distance_x', 'distance_y', 'distance_pt_line', 'radius', 'diameter', 'angle'].includes(cf.type)" class="st-field">
            <label>{{ cf.type === 'angle' ? tr('角度（度）', 'Angle (deg)') : (cf.type === 'diameter' ? tr('直径 mm', 'Diameter mm') : tr('数值 mm', 'Value mm')) }}</label>
            <input v-model="cf.value" class="input" type="number" step="any" :placeholder="cf.type === 'angle' ? '90' : tr('留空取当前值', 'Blank = current value')" />
          </div>
        </div>
        <div class="st-actions">
          <button class="btn btn-primary btn-sm" @click="addConstraint"><Icon name="plus" :size="13" />{{ tr('添加约束', 'Add Constraint') }}</button>
          <span class="st-note" style="margin: 0">{{ tr('水平/竖直只用于直线；固定点/固定图元会锁定当前坐标与半径；距离类数值留空时自动取当前值。', 'Horizontal/Vertical apply to lines only; fixed points/entities lock current coordinates and radius; distance values default to the current measurement when left blank.') }}</span>
        </div>
      </div>
    </div>

    <div class="st-sec">
      <h4><Icon name="cube" :size="15" />{{ tr('生成 3D 实体', 'Generate 3D Solid') }}</h4>
      <div class="st-form">
        <div class="st-field">
          <label>{{ tr('造型方式', 'Feature Type') }}</label>
          <select v-model="feature" class="select">
            <option v-for="f in FEATURES" :key="f.value" :value="f.value">{{ f.label }}</option>
          </select>
        </div>
        <div class="st-field">
          <label>{{ tr('布尔方式', 'Boolean Operation') }}</label>
          <select v-model="combine" class="select">
            <option value="new">{{ tr('新建模型（替换当前脚本）', 'New model (replace current script)') }}</option>
            <option value="add">{{ tr('加材料（合并到当前模型）', 'Add material (merge into current model)') }}</option>
            <option value="cut">{{ tr('减材料（从当前模型切除）', 'Cut material (subtract from current model)') }}</option>
            <option value="intersect">{{ tr('相交（保留交集）', 'Intersect (keep common volume)') }}</option>
          </select>
        </div>
        <template v-if="feature === 'extrude'">
          <div class="st-field"><label>{{ tr('拉伸高度 mm', 'Extrude height mm') }}</label><input v-model="height" class="input" type="number" step="any" /></div>
          <div class="st-field"><label>{{ tr('拔模斜度 °（0 为无）', 'Draft angle ° (0 = none)') }}</label><input v-model="taper" class="input" type="number" step="any" /></div>
          <div class="st-field">
            <label>{{ tr('拉伸方向', 'Extrude direction') }}</label>
            <select v-model="direction" class="select">
              <option value="one">{{ tr('正向（沿平面法向）', 'Forward (along plane normal)') }}</option>
              <option value="reverse">{{ tr('反向', 'Reverse') }}</option>
              <option value="both">{{ tr('两侧对称', 'Symmetric both sides') }}</option>
            </select>
          </div>
        </template>
        <template v-else-if="feature === 'revolve'">
          <div class="st-field"><label>{{ tr('旋转角度 °', 'Revolve angle °') }}</label><input v-model="angle" class="input" type="number" step="any" /></div>
          <div class="st-field">
            <label>{{ tr('旋转轴', 'Revolve axis') }}</label>
            <select v-model="axis" class="select"><option value="X">{{ tr('X 轴', 'X axis') }}</option><option value="Y">{{ tr('Y 轴', 'Y axis') }}</option></select>
          </div>
        </template>
        <template v-else-if="feature === 'loft'">
          <div class="st-field">
            <label>{{ tr('过渡方式', 'Transition type') }}</label>
            <select v-model="loftRuled" class="select">
              <option value="no">{{ tr('平滑过渡（光顺曲面）', 'Smooth (fair surface)') }}</option>
              <option value="yes">{{ tr('直纹过渡（直线连接对应轮廓）', 'Ruled (straight lines between matched profiles)') }}</option>
            </select>
          </div>
        </template>
        <template v-else>
          <div class="st-field">
            <label>{{ tr('扫掠路径', 'Sweep path') }}</label>
            <select v-model="path" class="select">
              <option value="line">{{ tr('直线（沿 Z 轴）', 'Line (along Z axis)') }}</option>
              <option value="helix">{{ tr('螺旋线（弹簧）', 'Helix (spring)') }}</option>
              <option value="circle">{{ tr('圆环', 'Circle (ring)') }}</option>
              <option value="custom">{{ tr('自定义引导线（在下方画布绘制）', 'Custom guide curve (draw on canvas below)') }}</option>
            </select>
          </div>
          <template v-if="path !== 'custom'">
            <div class="st-field"><label>{{ tr('路径长度 mm', 'Path length mm') }}</label><input v-model="pathLen" class="input" type="number" step="any" /></div>
            <template v-if="path === 'helix'">
              <div class="st-field"><label>{{ tr('螺距 mm', 'Pitch mm') }}</label><input v-model="pitch" class="input" type="number" step="any" /></div>
              <div class="st-field"><label>{{ tr('螺旋直径 mm', 'Helix diameter mm') }}</label><input v-model="diameter" class="input" type="number" step="any" /></div>
            </template>
            <div v-if="path === 'circle'" class="st-field"><label>{{ tr('路径圆半径 mm', 'Path circle radius mm') }}</label><input v-model="radius" class="input" type="number" step="any" /></div>
          </template>
        </template>
        <div class="st-field wide"><label>{{ tr('版本说明（可选）', 'Version note (optional)') }}</label><input v-model="note" class="input" :placeholder="tr('例如：草图拉伸外壳', 'e.g. Sketch-extruded housing')" /></div>
      </div>
      <template v-if="feature === 'sweep' && path === 'custom'">
        <div class="sp-path">
          <div class="sp-path-head">
            <Icon name="ruler" :size="13" />{{ tr('扫掠引导线（画布横轴 = X，纵轴 = Z）', 'Sweep guide curve (canvas X = X, Y = Z)') }}
            <span class="grow"></span>
            <button class="btn btn-sm" :title="tr('清空引导线', 'Clear guide curve')" @click="pathSketch = { points: [], entities: [], constraints: [] }; onPathChange()"><Icon name="trash" :size="12" />{{ tr('清空', 'Clear') }}</button>
          </div>
          <SketchCanvas :sketch="pathSketch" compact path-mode @change="onPathChange" />
          <p class="st-note">{{ tr('引导线应从原点 (0, 0) 出发沿 +Z（画布向上）延伸，支持连续直线与圆弧（右键结束连线），可点「适应窗口」看全貌。扫掠时截面（上方草图）会自动放到引导线起点并垂直于起点切线方向，不受草图平面/偏移影响；直线/螺旋/圆路径同理自动对齐。', 'The guide curve should start at the origin (0, 0) and extend along +Z (canvas up); connected lines and arcs are supported (right-click to end the chain). Use Fit View to see the whole curve. When sweeping, the profile (sketch above) is placed at the guide start and oriented perpendicular to the start tangent, regardless of sketch plane/offset; line/helix/circle paths align the same way.') }}</p>
        </div>
      </template>
      <template v-if="feature === 'loft'">
        <div class="sp-path">
          <div class="sp-path-head">
            <Icon name="layers" :size="13" />{{ tr('放样截面（至少 2 个：主草图 + 额外截面）', 'Loft sections (at least 2: main sketch + extra sections)') }}
            <span class="grow"></span>
            <button class="btn btn-sm" :title="tr('添加一个截面（复制当前截面，偏移 +20mm）', 'Add a section (copy current section, offset +20 mm)')" @click="addLoftSection"><Icon name="plus" :size="12" />{{ tr('添加截面', 'Add Section') }}</button>
          </div>
          <div class="st-form">
            <div class="st-field">
              <label>{{ tr('当前编辑截面', 'Section being edited') }}</label>
              <select v-model.number="activeSec" class="select">
                <option :value="0">{{ tr(`截面 1（主草图，偏移 ${offset} mm）`, `Section 1 (main sketch, offset ${offset} mm)`) }}</option>
                <option v-for="(s, i) in loftSections" :key="i" :value="i + 1">{{ tr(`截面 ${i + 2}（偏移 ${s.offset ?? 0} mm）`, `Section ${i + 2} (offset ${s.offset ?? 0} mm)`) }}</option>
              </select>
            </div>
            <div class="st-field">
              <label>{{ tr('本截面平面偏移 mm（沿平面法向）', 'Section plane offset mm (along plane normal)') }}</label>
              <input v-model="activeOffset" class="input" type="number" step="any" />
            </div>
            <template v-if="activeSec > 0">
              <div class="st-field">
                <label>{{ tr('截面操作', 'Section actions') }}</label>
                <div style="display: flex; gap: 6px; flex-wrap: wrap">
                  <button class="btn btn-sm" :title="tr('用主草图的图形覆盖当前截面（保留当前偏移）', 'Overwrite current section with main sketch geometry (keep current offset)')" @click="copyMainToSection"><Icon name="copy" :size="12" />{{ tr('复制主草图', 'Copy Main Sketch') }}</button>
                  <button class="btn btn-sm" :title="tr('删除当前截面', 'Delete current section')" @click="removeLoftSection"><Icon name="trash" :size="12" />{{ tr('删除截面', 'Delete Section') }}</button>
                </div>
              </div>
            </template>
          </div>
          <SketchCanvas :sketch="activeSketch" compact @change="onLoftEdit" />
          <p class="st-note">{{ tr('放样/混合：依次连接各截面轮廓生成过渡实体（对应 UG 的通过曲线组 / 边界混合 / 放样）。截面 1 使用上方主草图，额外截面可单独绘制并设置平面偏移（XY 平面偏移即 Z 高度，XZ 偏移即 Y，YZ 偏移即 X）；各截面需为闭合线框或圆，按偏移从小到大依次排列，带孔截面需保持各截面孔数一致（如矩形带孔 → 矩形带孔）。可在上方切换「当前编辑截面」分别修改每个截面。', 'Loft/blend: connect the section profiles in order to create a transitional solid (equivalent to UG Through Curves / Boundary Blend / Loft). Section 1 uses the main sketch above; extra sections can be drawn independently and given a plane offset (XY offset = Z height, XZ offset = Y, YZ offset = X). Each section must be a closed profile or circle, ordered by increasing offset; sections with holes must keep the same number of holes (e.g. rectangle with hole → rectangle with hole). Switch the "Section being edited" above to modify each section.') }}</p>
        </div>
      </template>
      <template v-else-if="feature === 'sweep'">
        <div class="sp-path">
          <div class="sp-path-head">
            <Icon name="layers" :size="13" />{{ tr('扫掠截面（主草图位于路径起点，可添加额外截面实现沿路径缩放 / 过渡）', 'Sweep sections (main sketch at path start; add extra sections for scaling/transition along the path)') }}
            <span class="grow"></span>
            <button class="btn btn-sm" :title="tr('添加一个截面（复制当前截面，路径位置 t +0.5）', 'Add a section (copy current section, path position t +0.5)')" @click="addLoftSection"><Icon name="plus" :size="12" />{{ tr('添加截面', 'Add Section') }}</button>
          </div>
          <div class="st-form">
            <div class="st-field">
              <label>{{ tr('当前编辑截面', 'Section being edited') }}</label>
              <select v-model.number="activeSec" class="select">
                <option :value="0">{{ tr('截面 1（主草图，路径起点 t = 0）', 'Section 1 (main sketch, path start t = 0)') }}</option>
                <option v-for="(s, i) in loftSections" :key="i" :value="i + 1">{{ tr(`截面 ${i + 2}（t = ${s.t ?? defaultT(i)}）`, `Section ${i + 2} (t = ${s.t ?? defaultT(i)})`) }}</option>
              </select>
            </div>
            <template v-if="activeSec > 0">
              <div class="st-field">
                <label>{{ tr('路径位置 t（0~1，沿引导线长度，需递增）', 'Path position t (0–1, along guide curve length, must increase)') }}</label>
                <input v-model="activeT" class="input" type="number" step="0.05" min="0" max="1" />
              </div>
              <div class="st-field">
                <label>{{ tr('截面操作', 'Section actions') }}</label>
                <div style="display: flex; gap: 6px; flex-wrap: wrap">
                  <button class="btn btn-sm" :title="tr('用主草图的图形覆盖当前截面（保留路径位置 t）', 'Overwrite current section with main sketch geometry (keep path position t)')" @click="copyMainToSection"><Icon name="copy" :size="12" />{{ tr('复制主草图', 'Copy Main Sketch') }}</button>
                  <button class="btn btn-sm" :title="tr('删除当前截面', 'Delete current section')" @click="removeLoftSection"><Icon name="trash" :size="12" />{{ tr('删除截面', 'Delete Section') }}</button>
                </div>
              </div>
            </template>
          </div>
          <SketchCanvas :sketch="activeSketch" compact @change="onLoftEdit" />
          <p class="st-note">{{ tr('多截面扫掠：沿引导线依次放置各截面生成带缩放 / 锥度过渡的实体（对应 UG 的沿导引线扫掠）。截面 1 为主草图（位于引导线起点并垂直于切线），额外截面按路径位置 t（0~1，沿引导线长度比例）自动对齐到引导线对应位置并旋转到切线方向；各截面需为闭合线框或圆，纯圆同心/内含的圆自动作为内孔形成空心截面。不添加额外截面时为等截面扫掠。', 'Multi-section sweep: place sections along the guide curve to create a solid with scaling/taper transitions (equivalent to UG Sweep Along Guide). Section 1 is the main sketch (at the guide start, perpendicular to the tangent); extra sections are aligned along the guide at path position t (0–1, fraction of guide length) and rotated to the tangent direction. Each section must be a closed profile or circle; concentric/nested circles automatically become inner holes to form a hollow section. With no extra sections, the sweep has a constant section.') }}</p>
        </div>
      </template>
      <div class="st-actions">
        <button class="btn btn-primary" :disabled="!!busy" @click="build(true)">
          <Icon :name="busy === 'pv' ? 'refresh' : 'eye'" :size="14" :class="{ spin: busy === 'pv' }" />{{ tr('预览', 'Preview') }}
        </button>
        <button class="btn" :disabled="!!busy" @click="build(false)">
          <Icon :name="busy === 'ap' ? 'refresh' : 'check'" :size="14" :class="{ spin: busy === 'ap' }" />{{ tr('生成到当前项目', 'Generate to Current Project') }}
        </button>
      </div>
      <p class="st-note">{{ tr('生成前会自动先求解约束；若约束冲突或未收敛，后端会返回具体原因。选择「加材料 / 减材料 / 相交」会把本次特征追加到当前项目脚本末尾（需要当前脚本为 result 建模格式）；「另存为新项目」始终新建模型。', 'Constraints are solved automatically before generation; if they conflict or fail to converge, the backend returns the specific reason. Choosing "Add / Cut / Intersect" appends this feature to the end of the current project script (the current script must use the result modeling format); "Save as new project" always creates a new model.') }}</p>
    </div>

    <div class="st-sec">
      <h4><Icon name="plus" :size="15" />{{ tr('用草图另存为新项目', 'Save Sketch as New Project') }}</h4>
      <div class="st-form">
        <div class="st-field"><label>{{ tr('新项目名称', 'New project name') }}</label><input v-model="newName" class="input" :placeholder="tr('例如：草图支架', 'e.g. Sketch bracket')" /></div>
        <div class="st-field">
          <label>{{ tr('分类', 'Category') }}</label>
          <select v-model="newCategory" class="select">
            <option value="mechanical">{{ tr('机械零件', 'Mechanical parts') }}</option>
            <option value="plastic">{{ tr('塑胶外壳', 'Plastic housing') }}</option>
            <option value="sheet">{{ tr('钣金', 'Sheet metal') }}</option>
            <option value="pcb">{{ tr('电子 / PCB', 'Electronics / PCB') }}</option>
            <option value="general">{{ tr('通用', 'General') }}</option>
          </select>
        </div>
      </div>
      <div class="st-actions">
        <button class="btn" :disabled="!!busy" @click="saveAsProject">
          <Icon :name="busy === 'new' ? 'refresh' : 'plus'" :size="14" :class="{ spin: busy === 'new' }" />{{ tr('创建新项目', 'Create New Project') }}
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.sp-cons { display: flex; flex-direction: column; gap: 4px; margin-bottom: 10px; }
.sp-con { display: flex; align-items: center; gap: 7px; padding: 5px 8px; border: 1px solid var(--border); border-radius: 9px; background: rgba(148, 163, 184, 0.04); font-size: 12.5px; }
.sp-con .grow { flex: 1; }
.sp-con.bad { border-color: rgba(239, 68, 68, 0.65); background: rgba(127, 29, 29, 0.22); }
.sp-add { padding: 10px 12px; }
.sp-plane { margin-bottom: 8px; }
.sp-path { margin: 10px 0; padding: 10px 12px; border: 1px solid var(--border); border-radius: 12px; background: rgba(148, 163, 184, 0.04); }
.sp-path-head { display: flex; align-items: center; gap: 6px; font-size: 12.5px; font-weight: 600; margin-bottom: 8px; }
.sp-path-head .grow { flex: 1; }
</style>
