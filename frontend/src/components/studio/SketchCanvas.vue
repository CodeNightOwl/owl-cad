<script setup lang="ts">
import { computed, ref } from 'vue'
import type { Sketch, SketchEntity, SketchPoint } from '../../api'
import Icon from '../Icon.vue'

const props = defineProps<{ sketch: Sketch }>()
const emit = defineEmits<{ (e: 'change'): void }>()

type Tool = 'select' | 'point' | 'line' | 'circle' | 'arc'
const tool = ref<Tool>('select')
const selKind = ref<'point' | 'entity' | null>(null)
const selId = ref<string>('')
const pending = ref<string[]>([])
const hover = ref('')
const gRef = ref<SVGGElement | null>(null)
const drag = ref<{ id: string; moved: boolean } | null>(null)

const TOOLS: Array<{ key: Tool; label: string; icon: string; hint: string }> = [
  { key: 'select', label: '选择', icon: 'target', hint: '拖动点可改变位置；点击可选中点或图元，按 Delete 删除' },
  { key: 'point', label: '点', icon: 'dot', hint: '在空白处点击添加自由点' },
  { key: 'line', label: '直线', icon: 'ruler', hint: '依次点击两个点（或空白处自动建点）连成直线' },
  { key: 'circle', label: '圆', icon: 'target', hint: '先点圆心，再点圆周上一点确定半径' },
  { key: 'arc', label: '圆弧', icon: 'rotate', hint: '依次点圆心、起点、终点（逆时针短弧）' },
]

const pts = computed<SketchPoint[]>(() => props.sketch.points || [])
const ents = computed<SketchEntity[]>(() => props.sketch.entities || [])
const ptMap = computed<Record<string, SketchPoint>>(() => {
  const m: Record<string, SketchPoint> = {}
  for (const p of pts.value) m[p.id] = p
  return m
})

/** 画布范围（草图坐标） */
const view = computed(() => {
  let minx = Infinity, miny = Infinity, maxx = -Infinity, maxy = -Infinity
  const acc = (x: number, y: number, r = 0) => {
    if (!Number.isFinite(x) || !Number.isFinite(y)) return
    minx = Math.min(minx, x - r); maxx = Math.max(maxx, x + r)
    miny = Math.min(miny, y - r); maxy = Math.max(maxy, y + r)
  }
  for (const p of pts.value) acc(p.x, p.y)
  for (const e of ents.value) {
    if (e.type === 'circle' && e.center && ptMap.value[e.center]) {
      const c = ptMap.value[e.center]
      acc(c.x, c.y, Number(e.r) || 0)
    }
  }
  if (!Number.isFinite(minx)) { minx = 0; miny = 0; maxx = 100; maxy = 60 }
  const w = Math.max(maxx - minx, 1)
  const h = Math.max(maxy - miny, 1)
  const pad = Math.max(w, h) * 0.14 + 4
  return { minx: minx - pad, miny: miny - pad, w: w + pad * 2, h: h + pad * 2, span: Math.max(w, h) + pad * 2 }
})

const vb = computed(() => `${view.value.minx} ${-view.value.miny - view.value.h} ${view.value.w} ${view.value.h}`)
const dotR = computed(() => view.value.span * 0.018)

const grid = computed(() => {
  const span = view.value.span
  const raw = span / 8
  const pow = Math.pow(10, Math.floor(Math.log10(Math.max(raw, 1e-6))))
  const step = [1, 2, 5, 10].map((k) => k * pow).find((s) => s >= raw) || pow * 10
  const xs: number[] = []
  const ys: number[] = []
  const x0 = Math.ceil(view.value.minx / step) * step
  const x1 = view.value.minx + view.value.w
  for (let x = x0; x <= x1 + 1e-9; x += step) xs.push(Number(x.toFixed(6)))
  const y0 = Math.ceil(view.value.miny / step) * step
  const y1 = view.value.miny + view.value.h
  for (let y = y0; y <= y1 + 1e-9; y += step) ys.push(Number(y.toFixed(6)))
  return { xs, ys, step }
})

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
function arcPoly(e: SketchEntity): string {
  if (!e.center || !e.p1 || !e.p2) return ''
  const c = ptMap.value[e.center], a = ptMap.value[e.p1], b = ptMap.value[e.p2]
  if (!c || !a || !b) return ''
  const r = Math.hypot(a.x - c.x, a.y - c.y)
  if (r < 1e-9) return ''
  const a1 = Math.atan2(a.y - c.y, a.x - c.x)
  const a2 = Math.atan2(b.y - c.y, b.x - c.x)
  let d = (a2 - a1) % (Math.PI * 2)
  if (d <= 0) d += Math.PI * 2
  const out: string[] = []
  const n = 36
  for (let i = 0; i <= n; i++) {
    const ang = a1 + (d * i) / n
    out.push(`${(c.x + r * Math.cos(ang)).toFixed(4)},${(c.y + r * Math.sin(ang)).toFixed(4)}`)
  }
  return out.join(' ')
}

function nextId(prefix: string, ids: Array<{ id: string }>): string {
  let n = 1
  const set = new Set(ids.map((x) => x.id))
  while (set.has(prefix + n)) n++
  return prefix + n
}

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

function ensurePointAt(x: number, y: number): string {
  const tol = view.value.span * 0.025
  let best = ''
  let bd = Infinity
  for (const p of pts.value) {
    const d = Math.hypot(p.x - x, p.y - y)
    if (d < bd) { bd = d; best = p.id }
  }
  if (best && bd <= tol) return best
  const id = nextId('p', props.sketch.points)
  props.sketch.points.push({ id, x: Number(x.toFixed(3)), y: Number(y.toFixed(3)) })
  return id
}

function onSvgPointerDown(ev: PointerEvent) {
  if (ev.target !== ev.currentTarget && (ev.target as Element).closest('.pt, .ent')) return
  const pt = toSketch(ev)
  if (tool.value === 'select') {
    selKind.value = null
    selId.value = ''
    pending.value = []
    return
  }
  if (tool.value === 'point') {
    const id = nextId('p', props.sketch.points)
    props.sketch.points.push({ id, x: Number(pt.x.toFixed(3)), y: Number(pt.y.toFixed(3)) })
    selKind.value = 'point'
    selId.value = id
    emit('change')
    return
  }
  if (tool.value === 'line') {
    const id = ensurePointAt(pt.x, pt.y)
    if (!pending.value.length) {
      pending.value = [id]
      return
    }
    const a = pending.value[0]
    pending.value = []
    if (a === id) return
    const eid = nextId('e', props.sketch.entities)
    props.sketch.entities.push({ id: eid, type: 'line', p1: a, p2: id })
    selKind.value = 'entity'
    selId.value = eid
    emit('change')
    return
  }
  if (tool.value === 'circle') {
    if (!pending.value.length) {
      const cid = ensurePointAt(pt.x, pt.y)
      pending.value = [cid]
      return
    }
    const c = ptMap.value[pending.value[0]]
    pending.value = []
    if (!c) return
    const r = Math.hypot(pt.x - c.x, pt.y - c.y)
    if (r < 1e-3) return
    const eid = nextId('c', props.sketch.entities)
    props.sketch.entities.push({ id: eid, type: 'circle', center: c.id, r: Number(r.toFixed(3)) })
    selKind.value = 'entity'
    selId.value = eid
    emit('change')
    return
  }
  if (tool.value === 'arc') {
    const id = ensurePointAt(pt.x, pt.y)
    if (pending.value.length < 2) {
      pending.value = [...pending.value, id]
      return
    }
    const [cid, sid] = pending.value
    pending.value = []
    if (cid === id || sid === id || cid === sid) return
    const eid = nextId('a', props.sketch.entities)
    props.sketch.entities.push({ id: eid, type: 'arc', center: cid, p1: sid, p2: id })
    selKind.value = 'entity'
    selId.value = eid
    emit('change')
  }
}

function onPointDown(ev: PointerEvent, p: SketchPoint) {
  ev.stopPropagation()
  selKind.value = 'point'
  selId.value = p.id
  if (tool.value === 'select') {
    drag.value = { id: p.id, moved: false }
    ;(ev.currentTarget as Element).setPointerCapture?.(ev.pointerId)
  }
}

function onSvgPointerMove(ev: PointerEvent) {
  if (!drag.value) return
  const pt = toSketch(ev)
  const p = ptMap.value[drag.value.id]
  if (!p) return
  p.x = Number(pt.x.toFixed(3))
  p.y = Number(pt.y.toFixed(3))
  drag.value.moved = true
  emit('change')
}

function onSvgPointerUp() {
  drag.value = null
}

function selectEntity(ev: PointerEvent, e: SketchEntity) {
  ev.stopPropagation()
  if (tool.value !== 'select') return
  selKind.value = 'entity'
  selId.value = e.id
}

function deleteSelected() {
  if (!selKind.value || !selId.value) return
  const sk = props.sketch
  if (selKind.value === 'entity') {
    sk.entities = sk.entities.filter((e) => e.id !== selId.value)
    sk.constraints = sk.constraints.filter((c) => !Object.values(c).includes(selId.value))
  } else {
    const pid = selId.value
    sk.points = sk.points.filter((p) => p.id !== pid)
    const removed = sk.entities.filter((e) => e.p1 === pid || e.p2 === pid || e.center === pid).map((e) => e.id)
    sk.entities = sk.entities.filter((e) => !removed.includes(e.id))
    const gone = new Set([pid, ...removed])
    sk.constraints = sk.constraints.filter((c) => !Object.values(c).some((v) => gone.has(String(v))))
  }
  selKind.value = null
  selId.value = ''
  pending.value = []
  emit('change')
}

function setTool(t: Tool) {
  tool.value = t
  pending.value = []
}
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
      <span class="grow"></span>
      <button class="btn btn-sm btn-danger" :disabled="!selKind" title="删除选中的点或图元 (Delete)" @click="deleteSelected">
        <Icon name="trash" :size="14" />删除
      </button>
    </div>
    <div class="sk-stage">
      <svg
        class="sk-svg" :viewBox="vb" preserveAspectRatio="xMidYMid meet"
        @pointerdown="onSvgPointerDown" @pointermove="onSvgPointerMove" @pointerup="onSvgPointerUp" @pointerleave="onSvgPointerUp"
      >
        <g ref="gRef" :transform="`scale(1,-1)`" class="sk-g">
          <!-- 网格 -->
          <line v-for="x in grid.xs" :key="'gx' + x" :x1="x" :y1="view.miny" :x2="x" :y2="view.miny + view.h" class="sk-grid" />
          <line v-for="y in grid.ys" :key="'gy' + y" :x1="view.minx" :y1="y" :x2="view.minx + view.w" :y2="y" class="sk-grid" />
          <!-- 坐标轴 -->
          <line :x1="view.minx" y1="0" :x2="view.minx + view.w" y2="0" class="sk-axis x" />
          <line x1="0" :y1="view.miny" x2="0" :y2="view.miny + view.h" class="sk-axis y" />
          <!-- 图元 -->
          <template v-for="e in ents" :key="e.id">
            <line
              v-if="e.type === 'line' && linePts(e)" :x1="linePts(e)![0]" :y1="linePts(e)![1]" :x2="linePts(e)![2]" :y2="linePts(e)![3]"
              class="sk-ent" :class="{ sel: isSel('entity', e.id) }" @pointerdown="selectEntity($event, e)"
            />
            <circle
              v-else-if="e.type === 'circle' && circleOf(e)" :cx="circleOf(e)!.cx" :cy="circleOf(e)!.cy" :r="circleOf(e)!.r"
              class="sk-ent circle" :class="{ sel: isSel('entity', e.id) }" @pointerdown="selectEntity($event, e)"
            />
            <polyline
              v-else-if="e.type === 'arc'" :points="arcPoly(e)" class="sk-ent arc" :class="{ sel: isSel('entity', e.id) }"
              @pointerdown="selectEntity($event, e)"
            />
          </template>
          <!-- 点 -->
          <circle
            v-for="p in pts" :key="p.id" :cx="p.x" :cy="p.y"
            :r="isSel('point', p.id) || isPendingPoint(p.id) ? dotR * 1.55 : dotR"
            class="pt" :class="{ sel: isSel('point', p.id), pend: isPendingPoint(p.id), hov: hover === p.id }"
            @pointerdown="onPointDown($event, p)" @pointerenter="hover = p.id" @pointerleave="hover = ''"
          />
        </g>
      </svg>
      <div class="sk-hint">
        <Icon name="info" :size="12" />
        <span>{{ TOOLS.find((t) => t.key === tool)?.hint }}</span>
        <span v-if="pending.length" class="st-pill brand">已选 {{ pending.length }} 个点，继续点击…</span>
      </div>
    </div>
    <div class="sk-info">
      <span class="dim">网格 {{ grid.step }}</span>
      <span v-if="selKind" class="st-pill brand mono">
        {{ selKind === 'point' ? '点' : '图元' }} {{ selId }}
        <template v-if="selKind === 'point' && ptMap[selId]"> @ ({{ ptMap[selId].x.toFixed(1) }}, {{ ptMap[selId].y.toFixed(1) }})</template>
      </span>
      <span class="grow"></span>
      <span class="dim">{{ pts.length }} 点 · {{ ents.length }} 图元</span>
    </div>
  </div>
</template>

<style scoped>
.sk-wrap { display: flex; flex-direction: column; gap: 8px; }
.sk-bar { display: flex; align-items: center; gap: 5px; flex-wrap: wrap; }
.sk-bar .grow { flex: 1; }
.sk-stage { position: relative; border: 1px solid var(--border-strong); border-radius: 12px; background: #070c17; overflow: hidden; }
.sk-svg { display: block; width: 100%; height: 340px; touch-action: none; cursor: crosshair; user-select: none; }
.sk-svg .sk-grid { stroke: rgba(148, 163, 184, 0.12); stroke-width: 1; vector-effect: non-scaling-stroke; }
.sk-svg .sk-axis { stroke: rgba(148, 163, 184, 0.32); stroke-width: 1; vector-effect: non-scaling-stroke; }
.sk-svg .sk-axis.x { stroke: rgba(248, 113, 113, 0.45); }
.sk-svg .sk-axis.y { stroke: rgba(74, 222, 128, 0.45); }
.sk-svg .sk-ent { fill: none; stroke: #93c5fd; stroke-width: 2; vector-effect: non-scaling-stroke; cursor: pointer; }
.sk-svg .sk-ent.circle { stroke: #34d399; }
.sk-svg .sk-ent.arc { stroke: #c4b5fd; }
.sk-svg .sk-ent.sel { stroke: #f472b6; stroke-width: 3; }
.sk-svg .pt { fill: #fbbf24; stroke: #0b1120; stroke-width: 1.5; vector-effect: non-scaling-stroke; cursor: grab; }
.sk-svg .pt.sel { fill: #f472b6; }
.sk-svg .pt.pend { fill: #38bdf8; }
.sk-svg .pt.hov { fill: #fde68a; }
.sk-hint { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; padding: 6px 10px; font-size: 12px; color: var(--text-2); border-top: 1px solid var(--border); background: rgba(255, 255, 255, 0.02); }
.sk-info { display: flex; align-items: center; gap: 8px; font-size: 12px; flex-wrap: wrap; }
.sk-info .grow { flex: 1; }
@media (max-width: 760px) {
  .sk-svg { height: 280px; }
}
</style>
