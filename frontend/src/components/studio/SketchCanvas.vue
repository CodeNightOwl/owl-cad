<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { Sketch, SketchConstraint, SketchEntity, SketchPoint } from '../../api'
import Icon from '../Icon.vue'
import { tr } from '../../i18n'
import { toast } from '../../toast'

const props = withDefaults(defineProps<{ sketch: Sketch; compact?: boolean; pathMode?: boolean; conflicts?: number[] }>(), {
  compact: false,
  pathMode: false,
  conflicts: () => [],
})
const emit = defineEmits<{
  (e: 'change'): void
  (e: 'drag-start', p: { id: string; x: number; y: number }): void
  (e: 'drag-move', p: { id: string; x: number; y: number }): void
  (e: 'drag-end', p: { id: string; x: number; y: number }): void
  (e: 'dim-edit'): void
}>()

type Tool = 'select' | 'point' | 'line' | 'rect' | 'circle' | 'arc' | 'slot' | 'polygon' | 'trim' | 'fillet'
const tool = ref<Tool>('select')
const selKind = ref<'point' | 'entity' | null>(null)
const selId = ref('')
const pending = ref<string[]>([])
const chainStart = ref('')
const cursor = ref<{ x: number; y: number } | null>(null)
const hover = ref('')
const gRef = ref<SVGGElement | null>(null)
const svgRef = ref<SVGSVGElement | null>(null)
const drag = ref<{ id: string; moved: boolean; pre: string } | null>(null)
const pan = ref<{ sx: number; sy: number; panX: number; panY: number } | null>(null)
const zoom = ref(1)
const panX = ref(0)
const panY = ref(0)
const snapGrid = ref(false)
const showDims = ref(true)
const polyN = ref('6')
const filletR = ref('5')
const stageRef = ref<HTMLDivElement | null>(null)
const dimEdit = ref<{ key: string; value: string; left: number; top: number } | null>(null)
const history = ref<string[]>([])
const redoStack = ref<string[]>([])

const ALL_TOOLS = computed<Array<{ key: Tool; label: string; icon: string; hint: string }>>(() => [
  { key: 'select', label: tr('选择', 'Select'), icon: 'target', hint: tr('拖动点改变位置；点击选中点或图元，Delete 删除；滚轮缩放，按住中键拖动平移', 'Drag points to move; click to select a point or entity, Delete to remove; scroll to zoom, middle-drag to pan') },
  { key: 'line', label: tr('连续线', 'Polyline'), icon: 'ruler', hint: tr('依次点击画连续折线；右键/Enter 或再点当前起点结束', 'Click to draw connected segments; right-click/Enter or click the start point again to finish') },
  { key: 'rect', label: tr('矩形', 'Rectangle'), icon: 'box', hint: tr('点击第一个角点，再点击对角点（自动加水平/竖直/宽高约束）', 'Click the first corner, then the opposite corner (adds horizontal/vertical and size constraints)') },
  { key: 'circle', label: tr('圆', 'Circle'), icon: 'target', hint: tr('先点圆心，再点圆周上一点确定半径（自动加半径约束）', 'Click the center, then a point on the circle to set the radius (adds a radius constraint)') },
  { key: 'arc', label: tr('圆弧', 'Arc'), icon: 'rotate', hint: tr('依次点圆心、起点、终点（终点自动投影到圆弧上，逆时针）', 'Click center, start and end points in order (end snaps to the arc, counter-clockwise)') },
  { key: 'slot', label: tr('槽口', 'Slot'), icon: 'layers', hint: tr('依次点两个圆心，再点槽口一侧确定半径（长圆孔）', 'Click the two arc centers, then a point on one side to set the radius (obround slot)') },
  { key: 'polygon', label: tr('多边形', 'Polygon'), icon: 'cube', hint: tr('点中心，再点一个顶点生成正 N 边形（边数可在下方设置）', 'Click the center, then a vertex to create a regular N-gon (set sides below)') },
  { key: 'point', label: tr('点', 'Point'), icon: 'dot', hint: tr('在空白处点击添加自由点（自动吸附到网格/已有点/原点/直线中点）', 'Click empty space to add a free point (snaps to grid/existing points/origin/line midpoints)') },
  { key: 'trim', label: tr('修剪', 'Trim'), icon: 'wrench', hint: tr('点击直线要剪掉的那一段：以与其他直线的交点为界，可剪端部或中间段（中间段会被打断为两条线）', 'Click the part of a line to remove: split at intersections with other lines; trims an end or a middle span (splits into two lines)') },
  { key: 'fillet', label: tr('圆角', 'Fillet'), icon: 'rotate', hint: tr('依次点击两条直线，在夹角处按圆角半径生成相切圆弧并修剪两直线', 'Click two lines in turn: creates a tangent fillet arc of the set radius and trims both lines') },
])
const TOOLS = computed(() => (props.pathMode ? ALL_TOOLS.value.filter((t) => ['select', 'line', 'arc', 'point'].includes(t.key)) : ALL_TOOLS.value))

const pts = computed<SketchPoint[]>(() => props.sketch.points || [])
const ents = computed<SketchEntity[]>(() => props.sketch.entities || [])
const ptMap = computed<Record<string, SketchPoint>>(() => {
  const m: Record<string, SketchPoint> = {}
  for (const p of pts.value) m[p.id] = p
  return m
})

/** 自动适配视图（草图坐标范围）：绘制过程中冻结，避免视图跳动 */
type FitBox = { cx: number; cy: number; w: number; h: number }
function computeFit(): FitBox {
  let minx = 0, miny = 0, maxx = 0, maxy = 0
  const acc = (x: number, y: number, r = 0) => {
    if (!Number.isFinite(x) || !Number.isFinite(y)) return
    minx = Math.min(minx, x - r); maxx = Math.max(maxx, x + r)
    miny = Math.min(miny, y - r); maxy = Math.max(maxy, y + r)
  }
  for (const p of pts.value) acc(p.x, p.y)
  for (const e of ents.value) {
    if ((e.type === 'circle' || e.type === 'arc') && e.center) {
      const c = ptMap.value[e.center]
      if (!c) continue
      let r = Number(e.r) || 0
      if (e.type === 'arc' && e.p1) {
        const a = ptMap.value[e.p1]
        if (a) r = Math.hypot(a.x - c.x, a.y - c.y)
      }
      acc(c.x, c.y, r)
    }
  }
  if (minx === maxx && miny === maxy && !pts.value.length && !ents.value.length) { maxx = 100; maxy = 60 }
  const w = Math.max(maxx - minx, 40)
  const h = Math.max(maxy - miny, 30)
  const pad = Math.max(w, h) * 0.14 + 4
  return { cx: (minx + maxx) / 2, cy: (miny + maxy) / 2, w: w + pad * 2, h: h + pad * 2 }
}
const fitBox = ref<FitBox>(computeFit())
watch([() => pts.value.length, () => ents.value.length, () => props.sketch], () => {
  if (!pending.value.length && !drag.value && !pan.value) fitBox.value = computeFit()
})
const fit = computed(() => fitBox.value)

/** 当前可视范围（含缩放/平移） */
const view = computed(() => {
  const f = fit.value
  const w = f.w / zoom.value
  const h = f.h / zoom.value
  const cx = f.cx + panX.value * f.w
  const cy = f.cy + panY.value * f.h
  return { minx: cx - w / 2, maxx: cx + w / 2, miny: cy - h / 2, maxy: cy + h / 2, w, h, span: Math.max(w, h) }
})
const vb = computed(() => `${view.value.minx} ${-view.value.maxy} ${view.value.w} ${view.value.h}`)
const dotR = computed(() => view.value.span * 0.013)
const dimFont = computed(() => view.value.h * 0.034)

const grid = computed(() => {
  const span = view.value.span
  const raw = span / 8
  const pow = Math.pow(10, Math.floor(Math.log10(Math.max(raw, 1e-6))))
  const step = [1, 2, 5, 10].map((k) => k * pow).find((s) => s >= raw) || pow * 10
  const xs: number[] = []
  const ys: number[] = []
  const x0 = Math.ceil(view.value.minx / step) * step
  for (let x = x0; x <= view.value.maxx + 1e-9; x += step) xs.push(Number(x.toFixed(6)))
  const y0 = Math.ceil(view.value.miny / step) * step
  for (let y = y0; y <= view.value.maxy + 1e-9; y += step) ys.push(Number(y.toFixed(6)))
  return { xs, ys, step }
})

function round(v: number, n = 3) {
  const k = Math.pow(10, n)
  return Math.round(v * k) / k
}
function fmt(v: number) {
  const r = Math.round(v * 100) / 100
  return String(Object.is(r, -0) ? 0 : r)
}
function hypot(a: { x: number; y: number }, b: { x: number; y: number }) {
  return Math.hypot(b.x - a.x, b.y - a.y)
}

function nextId(prefix: string, ids: Array<{ id: string }>): string {
  let n = 1
  const set = new Set(ids.map((x) => x.id))
  while (set.has(prefix + n)) n++
  return prefix + n
}
function newPoint(x: number, y: number): string {
  const sk = props.sketch
  if (!sk.points) sk.points = []
  const id = nextId('p', sk.points)
  sk.points.push({ id, x: round(x), y: round(y) })
  return id
}
function newEntity(e: SketchEntity): string {
  const sk = props.sketch
  if (!sk.entities) sk.entities = []
  const id = nextId(e.type === 'line' ? 'e' : e.type === 'circle' ? 'c' : e.type === 'arc' ? 'a' : 'e', sk.entities)
  sk.entities.push({ ...e, id })
  return id
}
function addCons(c: SketchConstraint) {
  const sk = props.sketch
  if (!sk.constraints) sk.constraints = []
  sk.constraints.push(c)
}

function snapshot(): string {
  return JSON.stringify({
    points: props.sketch.points || [],
    entities: props.sketch.entities || [],
    constraints: props.sketch.constraints || [],
  })
}
function pushHistory() {
  history.value.push(snapshot())
  if (history.value.length > 80) history.value.shift()
  redoStack.value = []
}
function restore(s: string) {
  const d = JSON.parse(s)
  props.sketch.points = d.points || []
  props.sketch.entities = d.entities || []
  props.sketch.constraints = d.constraints || []
  emit('change')
}
function clearPending() {
  const had = pending.value.length > 0
  pending.value = []
  chainStart.value = ''
  if (had) fitBox.value = computeFit()
}
function undo() {
  const s = history.value.pop()
  if (!s) return
  redoStack.value.push(snapshot())
  restore(s)
  clearPending()
}
function redo() {
  const s = redoStack.value.pop()
  if (!s) return
  history.value.push(snapshot())
  restore(s)
  clearPending()
}

function pxWorld() {
  const wpx = svgRef.value?.clientWidth || 600
  return view.value.w / wpx
}
/** 世界坐标吸附：已有点（屏幕约 10px 内）> 原点 > 直线中点 > 网格 */
function snapWorld(x: number, y: number): { x: number; y: number; id?: string; mid?: string } {
  const tol = 10 * pxWorld()
  let best = ''
  let bd = Infinity
  for (const p of pts.value) {
    const d = Math.hypot(p.x - x, p.y - y)
    if (d < bd) { bd = d; best = p.id }
  }
  if (best && bd <= tol) {
    const p = ptMap.value[best]
    return { x: p.x, y: p.y, id: best }
  }
  if (Math.hypot(x, y) <= tol) return { x: 0, y: 0 }
  if (!props.pathMode) {
    const mtol = 8 * pxWorld()
    let midId = ''
    let md = Infinity
    for (const e of ents.value) {
      if (e.type !== 'line') continue
      const l = linePts(e)
      if (!l) continue
      const len = Math.hypot(l[2] - l[0], l[3] - l[1])
      if (len < 1e-6) continue
      const mx = (l[0] + l[2]) / 2, my = (l[1] + l[3]) / 2
      const d = Math.hypot(mx - x, my - y)
      if (d < md) { md = d; midId = e.id }
    }
    if (midId && md <= mtol) {
      const l = linePts(ents.value.find((e) => e.id === midId)!)!
      return { x: round((l[0] + l[2]) / 2), y: round((l[1] + l[3]) / 2), mid: midId }
    }
  }
  if (snapGrid.value) {
    const s = grid.value.step
    return { x: round(Math.round(x / s) * s), y: round(Math.round(y / s) * s) }
  }
  return { x, y }
}
function ensurePointAt(s: { x: number; y: number; id?: string; mid?: string }): string {
  if (s.id) return s.id
  const id = newPoint(s.x, s.y)
  if (s.mid) addCons({ type: 'midpoint', p: id, e: s.mid })
  return id
}

const cur = computed(() => (cursor.value ? snapWorld(cursor.value.x, cursor.value.y) : null))

function isSel(kind: 'point' | 'entity', id: string) {
  return selKind.value === kind && selId.value === id
}
function isPendingPoint(id: string) {
  return pending.value.includes(id)
}

function toSketch(ev: PointerEvent | MouseEvent): { x: number; y: number } {
  const g = gRef.value
  if (!g) return { x: 0, y: 0 }
  const ctm = g.getScreenCTM()
  if (!ctm) return { x: 0, y: 0 }
  const pt = new DOMPoint(ev.clientX, ev.clientY).matrixTransform(ctm.inverse())
  return { x: pt.x, y: pt.y }
}

function linePts(e: SketchEntity): [number, number, number, number] | null {
  if (!e.p1 || !e.p2) return null
  const a = ptMap.value[e.p1], b = ptMap.value[e.p2]
  if (!a || !b) return null
  return [a.x, a.y, b.x, b.y]
}
function circleOf(e: SketchEntity): { cx: number; cy: number; r: number } | null {
  if (!e.center) return null
  const c = ptMap.value[e.center]
  if (!c) return null
  return { cx: c.x, cy: c.y, r: Math.max(0.001, Number(e.r) || 0.001) }
}
function arcAngles(e: { center: string; p1: string; p2: string }, map = ptMap.value): { cx: number; cy: number; r: number; a1: number; a2: number } | null {
  const c = map[e.center], a = map[e.p1], b = map[e.p2]
  if (!c || !a || !b) return null
  const r = Math.hypot(a.x - c.x, a.y - c.y)
  if (r < 1e-9) return null
  const a1 = Math.atan2(a.y - c.y, a.x - c.x)
  const a2 = Math.atan2(b.y - c.y, b.x - c.x)
  return { cx: c.x, cy: c.y, r, a1, a2 }
}
function arcPtsStr(cx: number, cy: number, r: number, a1: number, a2: number): string {
  let d = (a2 - a1) % (Math.PI * 2)
  if (d <= 0) d += Math.PI * 2
  const out: string[] = []
  const n = 36
  for (let i = 0; i <= n; i++) {
    const ang = a1 + (d * i) / n
    out.push(`${(cx + r * Math.cos(ang)).toFixed(4)},${(cy + r * Math.sin(ang)).toFixed(4)}`)
  }
  return out.join(' ')
}
function arcPoly(e: SketchEntity): string {
  if (!e.center || !e.p1 || !e.p2) return ''
  const a = arcAngles({ center: e.center, p1: e.p1, p2: e.p2 })
  if (!a) return ''
  return arcPtsStr(a.cx, a.cy, a.r, a.a1, a.a2)
}

// ───────────────── 绘制交互 ─────────────────

type SlotGeo = {
  c1: { x: number; y: number }; c2: { x: number; y: number }; r: number
  a1: { x: number; y: number }; a2: { x: number; y: number }
  b1: { x: number; y: number }; b2: { x: number; y: number }
  arc1: { cx: number; cy: number; r: number; a1: number; a2: number }
  arc2: { cx: number; cy: number; r: number; a1: number; a2: number }
}
function slotGeo(c1: { x: number; y: number }, c2: { x: number; y: number }, r: number): SlotGeo {
  const dx = c2.x - c1.x, dy = c2.y - c1.y
  const L = Math.hypot(dx, dy) || 1
  const ux = dx / L, uy = dy / L
  const px = -uy, py = ux // 垂直方向（θ+90°）
  const a1 = { x: c1.x + r * px, y: c1.y + r * py }
  const a2 = { x: c2.x + r * px, y: c2.y + r * py }
  const b1 = { x: c1.x - r * px, y: c1.y - r * py }
  const b2 = { x: c2.x - r * px, y: c2.y - r * py }
  return {
    c1, c2, r, a1, a2, b1, b2,
    arc1: { cx: c1.x, cy: c1.y, r, a1: Math.atan2(py, px), a2: Math.atan2(-py, -px) },
    arc2: { cx: c2.x, cy: c2.y, r, a1: Math.atan2(-py, -px), a2: Math.atan2(py, px) },
  }
}
function polygonPts(c: { x: number; y: number }, r: number, a0: number, n: number) {
  const out: Array<{ x: number; y: number }> = []
  for (let i = 0; i < n; i++) {
    const ang = a0 + (i * Math.PI * 2) / n
    out.push({ x: c.x + r * Math.cos(ang), y: c.y + r * Math.sin(ang) })
  }
  return out
}

function onSvgPointerDown(ev: PointerEvent) {
  if (ev.button === 1) {
    ev.preventDefault()
    pan.value = { sx: ev.clientX, sy: ev.clientY, panX: panX.value, panY: panY.value }
    svgRef.value?.setPointerCapture?.(ev.pointerId)
    return
  }
  if (ev.button !== 0) return
  if (ev.target !== ev.currentTarget && (ev.target as Element).closest('.pt, .ent')) return
  if (tool.value === 'select') {
    selKind.value = null
    selId.value = ''
    clearPending()
    return
  }
  handleDrawClick(toSketch(ev))
}

function handleDrawClick(raw: { x: number; y: number }) {
  const s = snapWorld(raw.x, raw.y)
  const t = tool.value
  if (t === 'point') {
    if (s.id) return
    pushHistory()
    const id = newPoint(s.x, s.y)
    selKind.value = 'point'
    selId.value = id
    emit('change')
    return
  }
  if (t === 'line') {
    if (!pending.value.length) {
      pushHistory()
      const id = ensurePointAt(s)
      pending.value = [id]
      chainStart.value = id
      selKind.value = 'point'
      selId.value = id
      emit('change')
      return
    }
    const last = pending.value[0]
    const lp = ptMap.value[last]
    if (!lp) { clearPending(); return }
    if (s.id && s.id === last) { clearPending(); return }
    if (!s.id && Math.hypot(s.x - lp.x, s.y - lp.y) < 1e-6) { clearPending(); return }
    pushHistory()
    const endId = ensurePointAt(s)
    const eid = newEntity({ id: '', type: 'line', p1: last, p2: endId })
    // 近似水平 / 竖直的线段自动添加几何约束（3° 以内）
    const ep = ptMap.value[endId]
    if (ep) {
      const dx = ep.x - lp.x, dy = ep.y - lp.y
      if (Math.abs(dy) <= 0.052 * Math.abs(dx)) addCons({ type: 'horizontal', e: eid })
      else if (Math.abs(dx) <= 0.052 * Math.abs(dy)) addCons({ type: 'vertical', e: eid })
    }
    selKind.value = 'entity'
    selId.value = eid
    if (endId === chainStart.value) {
      clearPending()
    } else {
      pending.value = [endId]
    }
    emit('change')
    return
  }
  if (t === 'rect') {
    if (!pending.value.length) {
      pushHistory()
      const id = ensurePointAt(s)
      pending.value = [id]
      emit('change')
      return
    }
    const a = ptMap.value[pending.value[0]]
    if (!a) { clearPending(); return }
    const dx = s.x - a.x, dy = s.y - a.y
    if (Math.abs(dx) < 1e-6 || Math.abs(dy) < 1e-6) return
    pushHistory()
    const p2 = newPoint(s.x, a.y)
    const p3 = s.id || newPoint(s.x, s.y)
    const p4 = newPoint(a.x, s.y)
    const e1 = newEntity({ id: '', type: 'line', p1: a.id, p2 })
    const e2 = newEntity({ id: '', type: 'line', p1: p2, p2: p3 })
    const e3 = newEntity({ id: '', type: 'line', p1: p3, p2: p4 })
    const e4 = newEntity({ id: '', type: 'line', p1: p4, p2: a.id })
    addCons({ type: 'horizontal', e: e1 })
    addCons({ type: 'horizontal', e: e3 })
    addCons({ type: 'vertical', e: e2 })
    addCons({ type: 'vertical', e: e4 })
    addCons({ type: 'distance', e: e1, value: round(Math.abs(dx)) })
    addCons({ type: 'distance', e: e2, value: round(Math.abs(dy)) })
    clearPending()
    selKind.value = null
    selId.value = ''
    emit('change')
    return
  }
  if (t === 'circle') {
    if (!pending.value.length) {
      pushHistory()
      const id = ensurePointAt(s)
      pending.value = [id]
      emit('change')
      return
    }
    const c = ptMap.value[pending.value[0]]
    if (!c) { clearPending(); return }
    const r = hypot(c, s)
    if (r < 1e-3) return
    pushHistory()
    const eid = newEntity({ id: '', type: 'circle', center: c.id, r: round(r) })
    addCons({ type: 'radius', e: eid, value: round(r) })
    clearPending()
    selKind.value = 'entity'
    selId.value = eid
    emit('change')
    return
  }
  if (t === 'arc') {
    if (pending.value.length === 0) {
      pushHistory()
      const id = ensurePointAt(s)
      pending.value = [id]
      emit('change')
      return
    }
    if (pending.value.length === 1) {
      const c = ptMap.value[pending.value[0]]
      if (!c) { clearPending(); return }
      if (s.id && s.id === c.id) return
      if (hypot(c, s) < 1e-3) return
      pushHistory()
      const sid = ensurePointAt(s)
      pending.value = [c.id, sid]
      emit('change')
      return
    }
    const c = ptMap.value[pending.value[0]]
    const st = ptMap.value[pending.value[1]]
    if (!c || !st) { clearPending(); return }
    const r = hypot(c, st)
    if (r < 1e-6) { clearPending(); return }
    const ang = Math.atan2(s.y - c.y, s.x - c.x)
    const ex = c.x + r * Math.cos(ang), ey = c.y + r * Math.sin(ang)
    if (Math.hypot(ex - st.x, ey - st.y) < 1e-4) return
    pushHistory()
    const eidPt = newPoint(ex, ey)
    const eid = newEntity({ id: '', type: 'arc', center: c.id, p1: st.id, p2: eidPt })
    clearPending()
    selKind.value = 'entity'
    selId.value = eid
    emit('change')
    return
  }
  if (t === 'slot') {
    if (pending.value.length === 0) {
      pushHistory()
      const id = ensurePointAt(s)
      pending.value = [id]
      emit('change')
      return
    }
    if (pending.value.length === 1) {
      const c1 = ptMap.value[pending.value[0]]
      if (!c1) { clearPending(); return }
      if (s.id && s.id === c1.id) return
      if (hypot(c1, s) < 1e-3) return
      pushHistory()
      const c2 = ensurePointAt(s)
      pending.value = [c1.id, c2]
      emit('change')
      return
    }
    const c1 = ptMap.value[pending.value[0]]
    const c2 = ptMap.value[pending.value[1]]
    if (!c1 || !c2) { clearPending(); return }
    const L = hypot(c1, c2)
    if (L < 1e-6) { clearPending(); return }
    const r = Math.abs((c2.x - c1.x) * (s.y - c1.y) - (c2.y - c1.y) * (s.x - c1.x)) / L
    if (r < 1e-3) return
    pushHistory()
    const g = slotGeo(c1, c2, r)
    const a1 = newPoint(g.a1.x, g.a1.y)
    const a2 = newPoint(g.a2.x, g.a2.y)
    const b1 = newPoint(g.b1.x, g.b1.y)
    const b2 = newPoint(g.b2.x, g.b2.y)
    newEntity({ id: '', type: 'line', p1: a1, p2: a2 })
    const arc1 = newEntity({ id: '', type: 'arc', center: c1.id, p1: a1, p2: b1 })
    newEntity({ id: '', type: 'line', p1: b2, p2: b1 })
    const arc2 = newEntity({ id: '', type: 'arc', center: c2.id, p1: b2, p2: a2 })
    addCons({ type: 'radius', e: arc1, value: round(r) })
    addCons({ type: 'equal', e1: arc1, e2: arc2 })
    addCons({ type: 'distance', p1: c1.id, p2: c2.id, value: round(L) })
    clearPending()
    selKind.value = null
    selId.value = ''
    emit('change')
    return
  }
  if (t === 'polygon') {
    const n = Math.max(3, Math.min(24, Math.round(Number(polyN.value) || 6)))
    if (!pending.value.length) {
      pushHistory()
      const id = ensurePointAt(s)
      pending.value = [id]
      emit('change')
      return
    }
    const c = ptMap.value[pending.value[0]]
    if (!c) { clearPending(); return }
    const r = hypot(c, s)
    if (r < 1e-3) return
    const a0 = Math.atan2(s.y - c.y, s.x - c.x)
    pushHistory()
    const vs = polygonPts(c, r, a0, n)
    const pids = vs.map((v) => newPoint(v.x, v.y))
    const eids: string[] = []
    for (let i = 0; i < n; i++) {
      eids.push(newEntity({ id: '', type: 'line', p1: pids[i], p2: pids[(i + 1) % n] }))
    }
    for (let i = 1; i < n; i++) addCons({ type: 'equal', e1: eids[0], e2: eids[i] })
    clearPending()
    selKind.value = null
    selId.value = ''
    emit('change')
  }
}

// ───────────────── 修剪 / 圆角 ─────────────────

type V2 = { x: number; y: number }
function segInter(a1: V2, a2: V2, b1: V2, b2: V2): { x: number; y: number; t: number; u: number } | null {
  const d1x = a2.x - a1.x, d1y = a2.y - a1.y
  const d2x = b2.x - b1.x, d2y = b2.y - b1.y
  const den = d1x * d2y - d1y * d2x
  if (Math.abs(den) < 1e-9) return null
  const rx = b1.x - a1.x, ry = b1.y - a1.y
  const t = (rx * d2y - ry * d2x) / den
  const u = (rx * d1y - ry * d1x) / den
  return { x: a1.x + d1x * t, y: a1.y + d1y * t, t, u }
}
function pointUsedElsewhere(pid: string, excludeEnt: string): boolean {
  if (ents.value.some((o) => o.id !== excludeEnt && (o.p1 === pid || o.p2 === pid || o.center === pid))) return true
  return (props.sketch.constraints || []).some((c) => c.p === pid || c.p1 === pid || c.p2 === pid)
}

function pickTrim(e: SketchEntity, raw: V2) {
  if (e.type !== 'line') {
    toastLocal(tr('修剪目前只支持直线段', 'Trim currently supports line segments only'))
    return
  }
  const l = linePts(e)
  if (!l) return
  const A: V2 = { x: l[0], y: l[1] }, B: V2 = { x: l[2], y: l[3] }
  const dx = B.x - A.x, dy = B.y - A.y
  const L2 = dx * dx + dy * dy
  if (L2 < 1e-9) return
  const tc = Math.max(0, Math.min(1, ((raw.x - A.x) * dx + (raw.y - A.y) * dy) / L2))
  const ts: number[] = [0, 1]
  for (const o of ents.value) {
    if (o.id === e.id || o.type !== 'line') continue
    const ol = linePts(o)
    if (!ol) continue
    const r = segInter(A, B, { x: ol[0], y: ol[1] }, { x: ol[2], y: ol[3] })
    if (!r) continue
    if (r.t > 1e-4 && r.t < 1 - 1e-4 && r.u >= -1e-4 && r.u <= 1 + 1e-4) ts.push(r.t)
  }
  ts.sort((a, b) => a - b)
  const uniq: number[] = []
  for (const t of ts) if (!uniq.length || t - uniq[uniq.length - 1] > 1e-4) uniq.push(t)
  let i = 0
  for (let k = 0; k < uniq.length - 1; k++) {
    if (tc >= uniq[k] - 1e-9 && tc <= uniq[k + 1] + 1e-9) { i = k; break }
  }
  const t0 = uniq[i], t1 = uniq[i + 1]
  if (t1 - t0 < 1e-5) return
  const sk = props.sketch
  pushHistory()
  const ptAt = (t: number): V2 => ({ x: round(A.x + dx * t), y: round(A.y + dy * t) })
  if (t0 <= 1e-4 && t1 >= 1 - 1e-4) {
    sk.entities = (sk.entities || []).filter((x) => x.id !== e.id)
    sk.constraints = (sk.constraints || []).filter((c) => !Object.values(c).includes(e.id))
  } else if (t0 <= 1e-4) {
    const q = ptAt(t1)
    if (e.p1 && !pointUsedElsewhere(e.p1, e.id)) {
      const p = ptMap.value[e.p1]
      if (p) { p.x = q.x; p.y = q.y }
    } else {
      e.p1 = newPoint(q.x, q.y)
    }
  } else if (t1 >= 1 - 1e-4) {
    const q = ptAt(t0)
    if (e.p2 && !pointUsedElsewhere(e.p2, e.id)) {
      const p = ptMap.value[e.p2]
      if (p) { p.x = q.x; p.y = q.y }
    } else {
      e.p2 = newPoint(q.x, q.y)
    }
  } else {
    const q0 = ptAt(t0), q1 = ptAt(t1)
    const origP2 = e.p2 || ''
    const midP = newPoint(q0.x, q0.y)
    const startP = newPoint(q1.x, q1.y)
    e.p2 = midP
    newEntity({ id: '', type: 'line', p1: startP, p2: origP2 })
  }
  selKind.value = null
  selId.value = ''
  emit('change')
}

function pickFillet(e: SketchEntity) {
  if (e.type !== 'line') {
    toastLocal(tr('圆角需要选择两条直线', 'Fillet needs two lines'))
    return
  }
  if (!pending.value.length) {
    pending.value = [e.id]
    return
  }
  const firstId = pending.value[0]
  pending.value = []
  if (firstId === e.id) return
  const a = ents.value.find((x) => x.id === firstId)
  const b = ents.value.find((x) => x.id === e.id)
  if (!a || !b) return
  const la = linePts(a), lb = linePts(b)
  if (!la || !lb) return
  const A1: V2 = { x: la[0], y: la[1] }, A2: V2 = { x: la[2], y: la[3] }
  const B1: V2 = { x: lb[0], y: lb[1] }, B2: V2 = { x: lb[2], y: lb[3] }
  const r0 = segInter(A1, A2, B1, B2)
  if (!r0) { toastLocal(tr('两条直线平行，无法倒圆角', 'Lines are parallel — cannot fillet')); return }
  const P: V2 = { x: r0.x, y: r0.y }
  const dist = (q: V2) => Math.hypot(q.x - P.x, q.y - P.y)
  const keptA = dist(A1) >= dist(A2) ? A1 : A2
  const nearA = dist(A1) >= dist(A2) ? A2 : A1
  const keptB = dist(B1) >= dist(B2) ? B1 : B2
  const nearB = dist(B1) >= dist(B2) ? B2 : B1
  const r = Number(filletR.value)
  const R = Number.isFinite(r) && r > 0 ? r : 5
  const lenA = dist(keptA), lenB = dist(keptB)
  if (lenA < 1e-6 || lenB < 1e-6) return
  const u1: V2 = { x: (keptA.x - P.x) / lenA, y: (keptA.y - P.y) / lenA }
  const u2: V2 = { x: (keptB.x - P.x) / lenB, y: (keptB.y - P.y) / lenB }
  // 近端点到交点方向必须与保留方向一致（交点不能在直线段内部）
  if ((nearA.x - P.x) * u1.x + (nearA.y - P.y) * u1.y < -1e-6 || (nearB.x - P.x) * u2.x + (nearB.y - P.y) * u2.y < -1e-6) {
    toastLocal(tr('交点位于线段内部，无法倒圆角（请选择端部相交的两条直线）', 'Intersection lies inside a segment — pick two lines that meet at their ends'))
    return
  }
  const cosT = Math.max(-1, Math.min(1, u1.x * u2.x + u1.y * u2.y))
  if (cosT > 0.9995) { toastLocal(tr('两条直线共线，无法倒圆角', 'Lines are collinear — cannot fillet')); return }
  if (cosT < -0.9995) { toastLocal(tr('两条直线夹角为 180°，无法倒圆角', 'Lines are 180° apart — cannot fillet')); return }
  const theta = Math.acos(cosT)
  const d = R / Math.tan(theta / 2)
  if (d > lenA + 1e-6 || d > lenB + 1e-6) {
    toastLocal(tr(`圆角半径过大：需要切线长 ${fmt(d)}，超过线段长度`, `Fillet radius too large: tangent length ${fmt(d)} exceeds the line length`))
    return
  }
  const T1: V2 = { x: round(P.x + u1.x * d), y: round(P.y + u1.y * d) }
  const T2: V2 = { x: round(P.x + u2.x * d), y: round(P.y + u2.y * d) }
  let bx = u1.x + u2.x, by = u1.y + u2.y
  const bl = Math.hypot(bx, by) || 1
  bx /= bl; by /= bl
  const cd = R / Math.sin(theta / 2)
  const C: V2 = { x: round(P.x + bx * cd), y: round(P.y + by * cd) }
  pushHistory()
  const cId = newPoint(C.x, C.y)
  const t1Id = newPoint(T1.x, T1.y)
  const t2Id = newPoint(T2.x, T2.y)
  // 用坐标匹配近端端点，替换为切点
  const setNear = (ent: SketchEntity, near: V2, tid: string) => {
    const p1 = ent.p1 ? ptMap.value[ent.p1] : null
    const p2 = ent.p2 ? ptMap.value[ent.p2] : null
    const d1 = p1 ? Math.hypot(p1.x - near.x, p1.y - near.y) : Infinity
    const d2 = p2 ? Math.hypot(p2.x - near.x, p2.y - near.y) : Infinity
    if (d1 <= d2) ent.p1 = tid
    else ent.p2 = tid
  }
  setNear(a, nearA, t1Id)
  setNear(b, nearB, t2Id)
  const v1x = T1.x - C.x, v1y = T1.y - C.y
  const v2x = T2.x - C.x, v2y = T2.y - C.y
  const cross = v1x * v2y - v1y * v2x
  const arcId = newEntity({ id: '', type: 'arc', center: cId, p1: cross > 0 ? t1Id : t2Id, p2: cross > 0 ? t2Id : t1Id })
  addCons({ type: 'radius', e: arcId, value: round(R) })
  addCons({ type: 'tangent', e1: a.id, e2: arcId })
  addCons({ type: 'tangent', e1: b.id, e2: arcId })
  selKind.value = 'entity'
  selId.value = arcId
  emit('change')
}
function toastLocal(msg: string) {
  toast(msg, 'info', 4000)
}

function onPointDown(ev: PointerEvent, p: SketchPoint) {
  if (tool.value !== 'select') {
    ev.stopPropagation()
    handleDrawClick(toSketch(ev))
    return
  }
  ev.stopPropagation()
  selKind.value = 'point'
  selId.value = p.id
  drag.value = { id: p.id, moved: false, pre: snapshot() }
  clearPending()
  ;(ev.currentTarget as Element).setPointerCapture?.(ev.pointerId)
  emit('drag-start', { id: p.id, x: p.x, y: p.y })
}

function selectEntity(ev: PointerEvent, e: SketchEntity) {
  if (tool.value === 'trim') {
    ev.stopPropagation()
    pickTrim(e, toSketch(ev))
    return
  }
  if (tool.value === 'fillet') {
    ev.stopPropagation()
    pickFillet(e)
    return
  }
  if (tool.value !== 'select') {
    ev.stopPropagation()
    handleDrawClick(toSketch(ev))
    return
  }
  ev.stopPropagation()
  selKind.value = 'entity'
  selId.value = e.id
}

function onSvgPointerMove(ev: PointerEvent) {
  if (pan.value) {
    const rect = svgRef.value?.getBoundingClientRect()
    if (rect && rect.width > 0 && rect.height > 0) {
      const dxPx = ev.clientX - pan.value.sx
      const dyPx = ev.clientY - pan.value.sy
      const dwx = (dxPx * view.value.w) / rect.width
      const dwy = (dyPx * view.value.h) / rect.height
      panX.value = pan.value.panX - dwx / fit.value.w
      panY.value = pan.value.panY + dwy / fit.value.h
    }
    return
  }
  if (drag.value) {
    const p = ptMap.value[drag.value.id]
    if (!p) return
    let s = toSketch(ev)
    if (snapGrid.value) {
      const st = grid.value.step
      s = { x: round(Math.round(s.x / st) * st), y: round(Math.round(s.y / st) * st) }
    }
    if (!drag.value.moved) {
      history.value.push(drag.value.pre)
      if (history.value.length > 80) history.value.shift()
      redoStack.value = []
      drag.value.moved = true
    }
    p.x = round(s.x)
    p.y = round(s.y)
    emit('drag-move', { id: p.id, x: p.x, y: p.y })
    emit('change')
    return
  }
  if (tool.value !== 'select') {
    const raw = toSketch(ev)
    cursor.value = { x: round(raw.x), y: round(raw.y) }
  }
}

function finishDrag() {
  const d = drag.value
  if (!d) return
  drag.value = null
  if (d.moved) {
    const p = ptMap.value[d.id]
    emit('drag-end', { id: d.id, x: p ? p.x : 0, y: p ? p.y : 0 })
  }
}
function onSvgPointerUp() {
  finishDrag()
  pan.value = null
}

function onSvgLeave() {
  finishDrag()
  pan.value = null
  cursor.value = null
}

function onWheel(ev: WheelEvent) {
  const rect = svgRef.value?.getBoundingClientRect()
  if (!rect || rect.width <= 0 || rect.height <= 0) return
  const fx = (ev.clientX - rect.left) / rect.width
  const fy = (ev.clientY - rect.top) / rect.height
  const f = fit.value
  const v = view.value
  const wx = v.minx + fx * v.w
  const wy = v.maxy - fy * v.h
  const factor = ev.deltaY < 0 ? 1.15 : 1 / 1.15
  const nz = Math.max(0.15, Math.min(50, zoom.value * factor))
  const nw = f.w / nz
  const nh = f.h / nz
  const ncx = wx - (fx - 0.5) * nw
  const ncy = wy + (fy - 0.5) * nh
  zoom.value = nz
  panX.value = (ncx - f.cx) / f.w
  panY.value = (ncy - f.cy) / f.h
}

function zoomBy(factor: number) {
  zoom.value = Math.max(0.15, Math.min(50, zoom.value * factor))
}
function fitView() {
  zoom.value = 1
  panX.value = 0
  panY.value = 0
  fitBox.value = computeFit()
}

function onContextMenu(ev: MouseEvent) {
  ev.preventDefault()
  if (pending.value.length) clearPending()
}

function deleteSelected() {
  if (!selKind.value || !selId.value) return
  pushHistory()
  const sk = props.sketch
  if (selKind.value === 'entity') {
    sk.entities = (sk.entities || []).filter((e) => e.id !== selId.value)
    sk.constraints = (sk.constraints || []).filter((c) => !Object.values(c).includes(selId.value))
  } else {
    const pid = selId.value
    sk.points = (sk.points || []).filter((p) => p.id !== pid)
    const removed = (sk.entities || []).filter((e) => e.p1 === pid || e.p2 === pid || e.center === pid).map((e) => e.id)
    sk.entities = (sk.entities || []).filter((e) => !removed.includes(e.id))
    const gone = new Set([pid, ...removed])
    sk.constraints = (sk.constraints || []).filter((c) => !Object.values(c).some((v) => gone.has(String(v))))
  }
  selKind.value = null
  selId.value = ''
  clearPending()
  emit('change')
}

function setTool(t: Tool) {
  tool.value = t
  clearPending()
  cursor.value = null
}

// ───────────────── 预览 / 标注 ─────────────────

const ghost = computed(() => {
  const lines: Array<[number, number, number, number]> = []
  const circles: Array<{ cx: number; cy: number; r: number; guide?: boolean }> = []
  const polys: string[] = []
  const p = cur.value
  const t = tool.value
  if (!p || t === 'select' || t === 'point' || !pending.value.length) return { lines, circles, polys }
  if (t === 'line') {
    const lp = ptMap.value[pending.value[0]]
    if (lp) lines.push([lp.x, lp.y, p.x, p.y])
  } else if (t === 'rect' || t === 'polygon') {
    const a = ptMap.value[pending.value[0]]
    if (!a) return { lines, circles, polys }
    if (t === 'rect') {
      lines.push([a.x, a.y, p.x, a.y], [p.x, a.y, p.x, p.y], [p.x, p.y, a.x, p.y], [a.x, p.y, a.x, a.y])
    } else {
      const n = Math.max(3, Math.min(24, Math.round(Number(polyN.value) || 6)))
      const r = hypot(a, p)
      if (r > 1e-6) {
        const vs = polygonPts(a, r, Math.atan2(p.y - a.y, p.x - a.x), n)
        polys.push(vs.map((v) => `${v.x.toFixed(4)},${v.y.toFixed(4)}`).join(' ') + ` ${vs[0].x.toFixed(4)},${vs[0].y.toFixed(4)}`)
      }
    }
  } else if (t === 'circle') {
    const c = ptMap.value[pending.value[0]]
    if (!c) return { lines, circles, polys }
    const r = hypot(c, p)
    if (r > 1e-6) circles.push({ cx: c.x, cy: c.y, r })
  } else if (t === 'arc') {
    const c = ptMap.value[pending.value[0]]
    if (!c) return { lines, circles, polys }
    if (pending.value.length === 1) {
      const r0 = hypot(c, p)
      if (r0 > 1e-6) {
        circles.push({ cx: c.x, cy: c.y, r: r0, guide: true })
        lines.push([c.x, c.y, p.x, p.y])
      }
    } else {
      const st = ptMap.value[pending.value[1]]
      if (!st) return { lines, circles, polys }
      const r = hypot(c, st)
      if (r > 1e-6) {
        circles.push({ cx: c.x, cy: c.y, r, guide: true })
        const ang = Math.atan2(p.y - c.y, p.x - c.x)
        const ex = c.x + r * Math.cos(ang), ey = c.y + r * Math.sin(ang)
        const a1 = Math.atan2(st.y - c.y, st.x - c.x)
        polys.push(arcPtsStr(c.x, c.y, r, a1, ang))
        lines.push([c.x, c.y, st.x, st.y])
        lines.push([c.x, c.y, ex, ey])
      }
    }
  } else if (t === 'slot') {
    const c1 = ptMap.value[pending.value[0]]
    if (!c1) return { lines, circles, polys }
    if (pending.value.length === 1) {
      lines.push([c1.x, c1.y, p.x, p.y])
    } else {
      const c2 = ptMap.value[pending.value[1]]
      if (!c2) return { lines, circles, polys }
      const L = hypot(c1, c2)
      if (L > 1e-6) {
        const r = Math.abs((c2.x - c1.x) * (p.y - c1.y) - (c2.y - c1.y) * (p.x - c1.x)) / L
        if (r > 1e-3) {
          const g = slotGeo(c1, c2, r)
          lines.push([g.a1.x, g.a1.y, g.a2.x, g.a2.y], [g.b1.x, g.b1.y, g.b2.x, g.b2.y], [c1.x, c1.y, c2.x, c2.y])
          polys.push(arcPtsStr(g.arc1.cx, g.arc1.cy, r, g.arc1.a1, g.arc1.a2))
          polys.push(arcPtsStr(g.arc2.cx, g.arc2.cy, r, g.arc2.a1, g.arc2.a2))
        }
      }
    }
  }
  return { lines, circles, polys }
})

const readout = computed(() => {
  const p = cur.value
  if (!p || tool.value === 'select' || tool.value === 'point' || !pending.value.length) return ''
  const t = tool.value
  if (t === 'line') {
    const lp = ptMap.value[pending.value[0]]
    if (!lp) return ''
    const dx = p.x - lp.x, dy = p.y - lp.y
    return `L ${fmt(Math.hypot(dx, dy))} · Δ${fmt(dx)} × ${fmt(dy)} · ${fmt((Math.atan2(dy, dx) * 180) / Math.PI)}°`
  }
  if (t === 'rect') {
    const a = ptMap.value[pending.value[0]]
    return a ? `${fmt(Math.abs(p.x - a.x))} × ${fmt(Math.abs(p.y - a.y))}` : ''
  }
  if (t === 'circle') {
    const c = ptMap.value[pending.value[0]]
    return c ? `R ${fmt(hypot(c, p))}` : ''
  }
  if (t === 'arc') {
    const c = ptMap.value[pending.value[0]]
    if (!c) return ''
    if (pending.value.length === 1) return `R ${fmt(hypot(c, p))}`
    const st = ptMap.value[pending.value[1]]
    return st ? `R ${fmt(hypot(c, st))} · ${fmt((Math.atan2(p.y - c.y, p.x - c.x) * 180) / Math.PI)}°` : ''
  }
  if (t === 'slot') {
    const c1 = ptMap.value[pending.value[0]]
    if (!c1) return ''
    if (pending.value.length === 1) return `L ${fmt(hypot(c1, p))}`
    const c2 = ptMap.value[pending.value[1]]
    if (!c2) return ''
    const L = hypot(c1, c2) || 1
    const r = Math.abs((c2.x - c1.x) * (p.y - c1.y) - (c2.y - c1.y) * (p.x - c1.x)) / L
    return `L ${fmt(L)} · R ${fmt(r)}`
  }
  if (t === 'polygon') {
    const c = ptMap.value[pending.value[0]]
    return c ? tr(`R ${fmt(hypot(c, p))} · ${Math.max(3, Math.min(24, Math.round(Number(polyN.value) || 6)))} 边`, `R ${fmt(hypot(c, p))} · ${Math.max(3, Math.min(24, Math.round(Number(polyN.value) || 6)))} sides`) : ''
  }
  return ''
})

const dims = computed(() => {
  const out: Array<{ key: string; x: number; y: number; text: string; eid: string; kind: 'line' | 'circle' | 'arc'; val: number }> = []
  for (const e of ents.value) {
    if (e.type === 'line') {
      const l = linePts(e)
      if (!l) continue
      const len = Math.hypot(l[2] - l[0], l[3] - l[1])
      if (len < 1e-6) continue
      out.push({ key: 'd' + e.id, x: (l[0] + l[2]) / 2, y: (l[1] + l[3]) / 2, text: fmt(len), eid: e.id, kind: 'line', val: len })
    } else if (e.type === 'circle') {
      const c = circleOf(e)
      if (!c) continue
      out.push({ key: 'd' + e.id, x: c.cx + c.r * 0.7071, y: c.cy + c.r * 0.7071, text: `R${fmt(c.r)}`, eid: e.id, kind: 'circle', val: c.r })
    } else if (e.type === 'arc' && e.center && e.p1 && e.p2) {
      const a = arcAngles({ center: e.center, p1: e.p1, p2: e.p2 })
      if (!a) continue
      let d = (a.a2 - a.a1) % (Math.PI * 2)
      if (d <= 0) d += Math.PI * 2
      const mid = a.a1 + d / 2
      out.push({ key: 'd' + e.id, x: a.cx + a.r * Math.cos(mid), y: a.cy + a.r * Math.sin(mid), text: `R${fmt(a.r)}`, eid: e.id, kind: 'arc', val: a.r })
    }
  }
  return out
})

// ───────────────── 冲突约束高亮 ─────────────────
const badCons = computed<SketchConstraint[]>(() => {
  const cs = props.sketch.constraints || []
  const out: SketchConstraint[] = []
  for (const i of props.conflicts || []) {
    const c = cs[i]
    if (c) out.push(c)
  }
  return out
})
const badEnts = computed<Set<string>>(() => {
  const s = new Set<string>()
  const ids = new Set(ents.value.map((e) => e.id))
  for (const c of badCons.value) {
    for (const k of ['e', 'e1', 'e2'] as const) {
      const v = c[k]
      if (v && ids.has(String(v))) s.add(String(v))
    }
  }
  return s
})
const badPts = computed<Set<string>>(() => {
  const s = new Set<string>()
  for (const c of badCons.value) {
    for (const k of ['p', 'p1', 'p2'] as const) {
      const v = c[k]
      if (v && ptMap.value[String(v)]) s.add(String(v))
    }
  }
  return s
})

// ───────────────── 标注双击改值 ─────────────────
function startDimEdit(ev: MouseEvent, d: { eid: string; kind: string; val: number }) {
  if (props.pathMode) return
  const rect = stageRef.value?.getBoundingClientRect()
  const left = rect ? Math.max(4, Math.min(rect.width - 84, ev.clientX - rect.left - 36)) : 4
  const top = rect ? Math.max(4, Math.min(rect.height - 34, ev.clientY - rect.top - 30)) : 4
  dimEdit.value = { key: d.eid, value: String(Number(d.val.toFixed(3))), left, top }
}
function applyDimEdit() {
  const de = dimEdit.value
  dimEdit.value = null
  if (!de) return
  const v = Number(de.value)
  if (!Number.isFinite(v) || v <= 0) return
  const e = ents.value.find((x) => x.id === de.key)
  if (!e) return
  const sk = props.sketch
  if (!sk.constraints) sk.constraints = []
  const cs = sk.constraints
  pushHistory()
  if (e.type === 'line') {
    const ex = cs.find((c) => c.type === 'distance' && c.e === e.id && !c.p && !c.p1 && !c.p2)
    if (ex) ex.value = round(v)
    else cs.push({ type: 'distance', e: e.id, value: round(v) })
  } else {
    const ex = cs.find((c) => c.type === 'radius' && c.e === e.id)
    if (ex) ex.value = round(v)
    else cs.push({ type: 'radius', e: e.id, value: round(v) })
  }
  emit('change')
  emit('dim-edit')
}

const selPoint = computed(() => (selKind.value === 'point' ? ptMap.value[selId.value] || null : null))
const selEntityText = computed(() => {
  if (selKind.value !== 'entity') return ''
  const e = ents.value.find((x) => x.id === selId.value)
  if (!e) return ''
  if (e.type === 'line') {
    const l = linePts(e)
    return l ? tr(`${e.id} · 长 ${fmt(Math.hypot(l[2] - l[0], l[3] - l[1]))}`, `${e.id} · L ${fmt(Math.hypot(l[2] - l[0], l[3] - l[1]))}`) : e.id
  }
  if (e.type === 'circle') {
    const c = circleOf(e)
    return c ? `${e.id} · R ${fmt(c.r)}` : e.id
  }
  if (e.type === 'arc' && e.center && e.p1 && e.p2) {
    const a = arcAngles({ center: e.center, p1: e.p1, p2: e.p2 })
    return a ? `${e.id} · R ${fmt(a.r)}` : e.id
  }
  return e.id
})

function setPointCoord(axis: 'x' | 'y', ev: Event) {
  const p = selPoint.value
  const v = Number((ev.target as HTMLInputElement).value)
  if (!p || !Number.isFinite(v)) return
  pushHistory()
  if (axis === 'x') p.x = v
  else p.y = v
  emit('change')
}

function onKey(e: KeyboardEvent) {
  const t = e.target as HTMLElement | null
  if (t && (['INPUT', 'TEXTAREA', 'SELECT'].includes(t.tagName) || t.isContentEditable)) return
  const k = e.key.toLowerCase()
  if ((e.ctrlKey || e.metaKey) && k === 'z') {
    e.preventDefault()
    if (e.shiftKey) redo()
    else undo()
    return
  }
  if ((e.ctrlKey || e.metaKey) && k === 'y') {
    e.preventDefault()
    redo()
    return
  }
  if (e.key === 'Delete' || e.key === 'Backspace') {
    if (selKind.value) {
      e.preventDefault()
      deleteSelected()
    }
    return
  }
  if (e.key === 'Enter' && pending.value.length) {
    e.preventDefault()
    clearPending()
  }
}

onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
</script>

<template>
  <div class="sk-wrap">
    <div class="sk-bar">
      <button
        v-for="t in TOOLS" :key="t.key" class="btn btn-sm" :class="{ active: tool === t.key }"
        :title="t.hint" @click="setTool(t.key)"
      >
        <Icon :name="t.icon" :size="14" />{{ t.label }}
      </button>
      <span v-if="tool === 'polygon' && !pathMode" class="sk-num">
        <span>{{ tr('边数', 'Sides') }}</span>
        <input v-model="polyN" class="input" type="number" min="3" max="24" step="1" />
      </span>
      <span v-if="tool === 'fillet' && !pathMode" class="sk-num">
        <span>{{ tr('半径', 'Radius') }}</span>
        <input v-model="filletR" class="input" type="number" min="0.01" step="any" />
      </span>
      <span class="grow"></span>
      <button class="btn btn-sm btn-icon" :title="tr('缩小', 'Zoom out')" @click="zoomBy(1 / 1.25)"><Icon name="zoom" :size="14" /></button>
      <button class="btn btn-sm btn-icon" :title="tr('放大', 'Zoom in')" @click="zoomBy(1.25)"><Icon name="zoom" :size="14" /></button>
      <button class="btn btn-sm btn-icon" :title="tr('适应窗口', 'Fit view')" @click="fitView"><Icon name="fullscreen" :size="14" /></button>
      <button class="btn btn-sm btn-icon" :disabled="!history.length" :title="tr('撤销 (Ctrl+Z)', 'Undo (Ctrl+Z)')" @click="undo"><Icon name="reset" :size="14" /></button>
      <button class="btn btn-sm btn-icon" :disabled="!redoStack.length" :title="tr('重做 (Ctrl+Y)', 'Redo (Ctrl+Y)')" @click="redo"><Icon name="refresh" :size="14" /></button>
      <button class="btn btn-sm" :class="{ active: snapGrid }" :title="tr('吸附到网格', 'Snap to grid')" @click="snapGrid = !snapGrid">
        <Icon name="grid" :size="14" />{{ tr('吸附', 'Snap') }}
      </button>
      <button v-if="!pathMode" class="btn btn-sm" :class="{ active: showDims }" :title="tr('显示/隐藏尺寸标注', 'Show/hide dimensions')" @click="showDims = !showDims">
        <Icon name="ruler" :size="14" />{{ tr('标注', 'Dims') }}
      </button>
      <button class="btn btn-sm btn-danger" :disabled="!selKind" :title="tr('删除选中的点或图元 (Delete)', 'Delete selected point or entity (Delete)')" @click="deleteSelected">
        <Icon name="trash" :size="14" />{{ tr('删除', 'Delete') }}
      </button>
    </div>
    <div ref="stageRef" class="sk-stage">
      <svg
        ref="svgRef" class="sk-svg" :class="{ compact, panning: !!pan }" :viewBox="vb" preserveAspectRatio="xMidYMid meet"
        @pointerdown="onSvgPointerDown" @pointermove="onSvgPointerMove" @pointerup="onSvgPointerUp"
        @contextmenu="onContextMenu" @wheel.prevent="onWheel" @pointerleave="onSvgLeave"
      >
        <g ref="gRef" :transform="`scale(1,-1)`" class="sk-g">
          <!-- 网格 -->
          <line v-for="x in grid.xs" :key="'gx' + x" :x1="x" :y1="view.miny" :x2="x" :y2="view.maxy" class="sk-grid" />
          <line v-for="y in grid.ys" :key="'gy' + y" :x1="view.minx" :y1="y" :x2="view.maxx" :y2="y" class="sk-grid" />
          <!-- 坐标轴 -->
          <line :x1="view.minx" y1="0" :x2="view.maxx" y2="0" class="sk-axis x" />
          <line x1="0" :y1="view.miny" x2="0" :y2="view.maxy" class="sk-axis y" />
          <!-- 原点标记 -->
          <circle cx="0" cy="0" :r="dotR * 1.6" class="sk-origin" />
          <!-- 图元 -->
          <template v-for="e in ents" :key="e.id">
            <line
              v-if="e.type === 'line' && linePts(e)" :x1="linePts(e)![0]" :y1="linePts(e)![1]" :x2="linePts(e)![2]" :y2="linePts(e)![3]"
              class="sk-ent" :class="{ sel: isSel('entity', e.id), bad: badEnts.has(e.id) }" @pointerdown="selectEntity($event, e)"
            />
            <circle
              v-else-if="e.type === 'circle' && circleOf(e)" :cx="circleOf(e)!.cx" :cy="circleOf(e)!.cy" :r="circleOf(e)!.r"
              class="sk-ent circle" :class="{ sel: isSel('entity', e.id), bad: badEnts.has(e.id) }" @pointerdown="selectEntity($event, e)"
            />
            <polyline
              v-else-if="e.type === 'arc'" :points="arcPoly(e)" class="sk-ent arc" :class="{ sel: isSel('entity', e.id), bad: badEnts.has(e.id) }"
              @pointerdown="selectEntity($event, e)"
            />
          </template>
          <!-- 预览 -->
          <line v-for="(l, i) in ghost.lines" :key="'gl' + i" :x1="l[0]" :y1="l[1]" :x2="l[2]" :y2="l[3]" class="sk-ghost" />
          <circle
            v-for="(c, i) in ghost.circles" :key="'gc' + i" :cx="c.cx" :cy="c.cy" :r="c.r"
            class="sk-ghost" :class="{ guide: c.guide }" :fill="c.guide ? 'none' : 'rgba(56,189,248,0.08)'"
          />
          <polyline v-for="(p, i) in ghost.polys" :key="'gp' + i" :points="p" class="sk-ghost" />
          <!-- 尺寸标注 -->
          <template v-if="showDims && !pathMode">
            <text
              v-for="d in dims" :key="d.key" :transform="`translate(${d.x}, ${-d.y}) scale(1,-1)`" :font-size="dimFont"
              text-anchor="middle" class="sk-dim" :class="{ editable: tool === 'select' }"
              @dblclick.stop="startDimEdit($event, d)"
            >{{ d.text }}</text>
          </template>
          <!-- 点 -->
          <circle
            v-for="p in pts" :key="p.id" :cx="p.x" :cy="p.y"
            :r="isSel('point', p.id) || isPendingPoint(p.id) ? dotR * 1.5 : dotR"
            class="pt" :class="{ sel: isSel('point', p.id), pend: isPendingPoint(p.id), hov: hover === p.id, bad: badPts.has(p.id) }"
            @pointerdown="onPointDown($event, p)" @pointerenter="hover = p.id" @pointerleave="hover = ''"
          />
        </g>
      </svg>
      <input
        v-if="dimEdit" v-model="dimEdit.value" class="input sk-dim-edit" type="number" step="any" autofocus
        :style="{ left: dimEdit.left + 'px', top: dimEdit.top + 'px' }"
        @keydown.enter.prevent="applyDimEdit" @keydown.esc.prevent="dimEdit = null" @blur="applyDimEdit"
        @pointerdown.stop
      />
      <div v-if="(conflicts || []).length" class="sk-conflict">
        <Icon name="info" :size="12" />{{ tr(`${conflicts!.length} 条约束冲突（红色高亮）`, `${conflicts!.length} conflicting constraint(s) highlighted in red`) }}
      </div>
      <div class="sk-hint">
        <Icon name="info" :size="12" />
        <span>{{ TOOLS.find((t) => t.key === tool)?.hint }}</span>
        <span v-if="readout" class="st-pill brand mono">{{ readout }}</span>
        <span v-else-if="pending.length" class="st-pill brand">{{ tr('继续点击下一点…', 'Click to place the next point…') }}</span>
      </div>
    </div>
    <div class="sk-info">
      <span class="dim">{{ tr(`网格 ${grid.step}${snapGrid ? '（吸附开）' : ''}`, `Grid ${grid.step}${snapGrid ? ' (snap on)' : ''}`) }}</span>
      <template v-if="selPoint">
        <span class="st-pill brand mono">{{ tr(`点 ${selPoint.id}`, `Point ${selPoint.id}`) }}</span>
        <label class="sk-coord">X <input class="input" type="number" step="any" :value="selPoint.x" @change="setPointCoord('x', $event)" /></label>
        <label class="sk-coord">Y <input class="input" type="number" step="any" :value="selPoint.y" @change="setPointCoord('y', $event)" /></label>
      </template>
      <span v-else-if="selEntityText" class="st-pill brand mono">{{ selEntityText }}</span>
      <span v-if="cursor && tool !== 'select'" class="dim mono">{{ tr(`光标 (${fmt(cursor.x)}, ${fmt(cursor.y)})`, `Cursor (${fmt(cursor.x)}, ${fmt(cursor.y)})`) }}</span>
      <span class="grow"></span>
      <span class="dim">{{ tr(`${pts.length} 点 · ${ents.length} 图元 · ${sketch.constraints?.length || 0} 约束`, `${pts.length} points · ${ents.length} entities · ${sketch.constraints?.length || 0} constraints`) }}</span>
    </div>
  </div>
</template>

<style scoped>
.sk-wrap { display: flex; flex-direction: column; gap: 8px; }
.sk-bar { display: flex; align-items: center; gap: 5px; flex-wrap: wrap; }
.sk-bar .grow { flex: 1; }
.sk-num { display: inline-flex; align-items: center; gap: 4px; font-size: 12px; color: var(--text-2); }
.sk-num .input { width: 54px; height: 28px; padding: 0 6px; }
.sk-stage { position: relative; border: 1px solid var(--border-strong); border-radius: 12px; background: #070c17; overflow: hidden; }
.sk-svg { display: block; width: 100%; height: 360px; touch-action: none; cursor: crosshair; user-select: none; }
.sk-svg.compact { height: 200px; }
.sk-svg.panning { cursor: grabbing; }
.sk-svg .sk-grid { stroke: rgba(148, 163, 184, 0.12); stroke-width: 1; vector-effect: non-scaling-stroke; }
.sk-svg .sk-axis { stroke: rgba(148, 163, 184, 0.32); stroke-width: 1; vector-effect: non-scaling-stroke; }
.sk-svg .sk-axis.x { stroke: rgba(248, 113, 113, 0.45); }
.sk-svg .sk-axis.y { stroke: rgba(74, 222, 128, 0.45); }
.sk-svg .sk-origin { fill: none; stroke: rgba(251, 191, 36, 0.6); stroke-width: 1; vector-effect: non-scaling-stroke; pointer-events: none; }
.sk-svg .sk-ent { fill: none; stroke: #93c5fd; stroke-width: 2; vector-effect: non-scaling-stroke; cursor: pointer; }
.sk-svg .sk-ent.circle { stroke: #34d399; }
.sk-svg .sk-ent.arc { stroke: #c4b5fd; }
.sk-svg .sk-ent.sel { stroke: #f472b6; stroke-width: 3; }
.sk-svg .sk-ent.bad { stroke: #ef4444; stroke-width: 3; stroke-dasharray: 7 3; }
.sk-svg .pt.bad { fill: #ef4444; }
.sk-svg .sk-dim.editable { pointer-events: auto; cursor: text; }
.sk-dim-edit { position: absolute; width: 72px; height: 28px; padding: 0 6px; font-size: 12px; text-align: center; z-index: 5; box-shadow: 0 4px 14px rgba(0, 0, 0, 0.45); }
.sk-conflict { position: absolute; left: 8px; top: 8px; display: inline-flex; align-items: center; gap: 5px; padding: 3px 9px; font-size: 12px; color: #fecaca; background: rgba(127, 29, 29, 0.85); border: 1px solid rgba(239, 68, 68, 0.6); border-radius: 999px; pointer-events: none; }
.sk-svg .sk-ghost { fill: none; stroke: #38bdf8; stroke-width: 1.6; stroke-dasharray: 6 4; vector-effect: non-scaling-stroke; pointer-events: none; }
.sk-svg .sk-ghost.guide { stroke: rgba(56, 189, 248, 0.4); stroke-dasharray: 3 4; }
.sk-svg .sk-dim { fill: #cbd5e1; stroke: #070c17; stroke-width: 3px; paint-order: stroke; font-family: ui-monospace, monospace; pointer-events: none; }
.sk-svg .pt { fill: #fbbf24; stroke: #0b1120; stroke-width: 1.5; vector-effect: non-scaling-stroke; cursor: grab; }
.sk-svg .pt.sel { fill: #f472b6; }
.sk-svg .pt.pend { fill: #38bdf8; }
.sk-svg .pt.hov { fill: #fde68a; }
.sk-hint { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; padding: 6px 10px; font-size: 12px; color: var(--text-2); border-top: 1px solid var(--border); background: rgba(255, 255, 255, 0.02); }
.sk-info { display: flex; align-items: center; gap: 8px; font-size: 12px; flex-wrap: wrap; }
.sk-info .grow { flex: 1; }
.sk-coord { display: inline-flex; align-items: center; gap: 4px; color: var(--text-2); font-size: 12px; }
.sk-coord .input { width: 76px; height: 28px; padding: 0 6px; }
@media (max-width: 760px) {
  .sk-svg { height: 280px; }
}
</style>
