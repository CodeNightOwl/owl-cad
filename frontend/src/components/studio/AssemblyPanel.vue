<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { api, downloadFile, fmtNum, type AssemblyFeature, type AssemblyItem, type AssemblyMate, type AssemblyPayload } from '../../api'
import { tr } from '../../i18n'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import AssemblyViewer from './AssemblyViewer.vue'
import { useStudio, errText, clone } from './ctx'

const ctx = useStudio()

const loading = ref(false)
const error = ref('')
const busy = ref('')
const data = ref<AssemblyPayload | null>(null)
const projects = ref<Array<{ id: string; name: string; version: number; category: string }>>([])
const items = ref<AssemblyItem[]>([])
const mates = ref<AssemblyMate[]>([])
const addId = ref('')
const explode = reactive({ factor: '1' })
const selectedId = ref('')

// ── 交互历史（撤销 / 重做）──
const undoStack = ref<string[]>([])
const redoStack = ref<string[]>([])
function snapState() {
  return JSON.stringify({ items: items.value, mates: mates.value })
}
function pushUndo() {
  const cur = snapState()
  if (undoStack.value[undoStack.value.length - 1] === cur) return
  undoStack.value.push(cur)
  if (undoStack.value.length > 60) undoStack.value.shift()
  redoStack.value = []
}
function restoreState(s: string) {
  try {
    const p = JSON.parse(s)
    items.value = p.items || []
    mates.value = p.mates || []
    if (selectedId.value && !items.value.some((x) => x.id === selectedId.value)) selectedId.value = ''
  } catch {
    /* ignore */
  }
}
function undo() {
  if (!undoStack.value.length) { toast(tr('没有可撤销的操作', 'Nothing to undo'), 'info'); return }
  redoStack.value.push(snapState())
  restoreState(undoStack.value.pop() as string)
}
function redo() {
  if (!redoStack.value.length) { toast(tr('没有可重做的操作', 'Nothing to redo'), 'info'); return }
  undoStack.value.push(snapState())
  restoreState(redoStack.value.pop() as string)
}
const canUndo = computed(() => undoStack.value.length > 0)
const canRedo = computed(() => redoStack.value.length > 0)
function onCardFocus(e: FocusEvent) {
  const t = e.target as HTMLElement | null
  if (t && ['INPUT', 'SELECT', 'TEXTAREA'].includes(t.tagName)) pushUndo()
}
// 拖动开始时记录选中零件及其「子装配组」成员的初始姿态，拖动时按增量整体移动
type Pose = { x: number; y: number; z: number; rx: number; ry: number; rz: number }
const dragBase = ref<Record<string, Pose>>({})
function poseOf(it: AssemblyItem): Pose {
  return {
    x: Number(it.x || 0), y: Number(it.y || 0), z: Number(it.z || 0),
    rx: Number(it.rx || 0), ry: Number(it.ry || 0), rz: Number(it.rz || 0),
  }
}
function onViewerDragStart() {
  pushUndo()
  const sel = items.value.find((x) => x.id === selectedId.value)
  const base: Record<string, Pose> = {}
  if (sel) {
    const grp = (sel.group || '').trim()
    for (const x of items.value) {
      if (x.id === sel.id || (grp && (x.group || '').trim() === grp)) base[x.id] = poseOf(x)
    }
  }
  dragBase.value = base
}
const r3 = (v: number) => Math.round(v * 1000) / 1000
function onViewerChange(p: { id: string; x: number; y: number; z: number; rx: number; ry: number; rz: number }) {
  const it = items.value.find((x) => x.id === p.id)
  if (!it) return
  const base = dragBase.value[p.id]
  if (!base) {
    it.x = p.x; it.y = p.y; it.z = p.z
    it.rx = p.rx; it.ry = p.ry; it.rz = p.rz
    return
  }
  const dx = p.x - base.x, dy = p.y - base.y, dz = p.z - base.z
  const drx = p.rx - base.rx, dry = p.ry - base.ry, drz = p.rz - base.rz
  const groupMoved = Object.keys(dragBase.value).length > 1
  for (const [id, b] of Object.entries(dragBase.value)) {
    const m = items.value.find((x) => x.id === id)
    if (!m) continue
    if (id === p.id) {
      m.x = r3(b.x + dx); m.y = r3(b.y + dy); m.z = r3(b.z + dz)
      m.rx = r3(b.rx + drx); m.ry = r3(b.ry + dry); m.rz = r3(b.rz + drz)
    } else if (groupMoved) {
      // 同组零件跟随选中零件平移/旋转（增量叠加）
      m.x = r3(b.x + dx); m.y = r3(b.y + dy); m.z = r3(b.z + dz)
      m.rx = r3(b.rx + drx); m.ry = r3(b.ry + dry); m.rz = r3(b.rz + drz)
    }
  }
}
function onViewerDragEnd() {
  dragBase.value = {}
}

// 实时分组汇总（子装配）
const liveGroups = computed(() => {
  const map = new Map<string, { name: string; count: number; volume: number; mass: number; ids: string[] }>()
  for (const it of items.value) {
    if (it.visible === false) continue
    const g = (it.group || '').trim()
    if (!g) continue
    const cur = map.get(g) || { name: g, count: 0, volume: 0, mass: 0, ids: [] }
    cur.count += 1
    cur.volume += Number(it.volume_cm3 || 0)
    cur.mass += Number(it.mass_g || 0)
    cur.ids.push(it.id)
    map.set(g, cur)
  }
  return [...map.values()].sort((a, b) => a.name.localeCompare(b.name))
})
const groupNames = computed(() => [...new Set(items.value.map((it) => (it.group || '').trim()).filter(Boolean))])
const cog = computed<number[] | null>(() => {
  const c = data.value?.total?.centroid
  return c && c.length === 3 && c.every((v) => Number.isFinite(Number(v))) ? c.map(Number) : null
})
const KGCM2 = 1e5 // g·mm² -> kg·cm²
function inertiaText(v: number | undefined) {
  if (v == null || !Number.isFinite(Number(v))) return '—'
  return fmtNum(Number(v) / KGCM2, 3)
}
function onKey(e: KeyboardEvent) {
  if (!(e.ctrlKey || e.metaKey) || e.altKey) return
  const t = e.target as HTMLElement | null
  if (t && (['INPUT', 'TEXTAREA', 'SELECT'].includes(t.tagName) || t.isContentEditable)) return
  const k = e.key.toLowerCase()
  if (k === 'z' && !e.shiftKey) { e.preventDefault(); undo() }
  else if (k === 'y' || (k === 'z' && e.shiftKey)) { e.preventDefault(); redo() }
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const r = await api.get<AssemblyPayload>(`/api/projects/${ctx.pid.value}/assembly`)
    data.value = r
    projects.value = r.projects || []
    items.value = clone((r.items && r.items.length) ? r.items : (r.saved?.items || []))
    mates.value = clone((r.mates && r.mates.length) ? r.mates : (r.saved?.mates || []))
    if (!addId.value && projects.value.length) addId.value = projects.value[0].id
  } catch (e) {
    error.value = errText(e, tr('加载装配失败', 'Failed to load assembly'))
  } finally {
    loading.value = false
  }
}
watch(ctx.pid, load)
onMounted(() => {
  load()
  window.addEventListener('keydown', onKey)
})
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))

function applyResult(r: AssemblyPayload) {
  const keepProjects = projects.value
  data.value = { ...r, projects: r.projects || keepProjects }
  if (r.projects) projects.value = r.projects
  // payload.items 带有服务端重新提取的 feats / center，优先使用；saved.items 不带这些字段
  if (r.items && r.items.length) items.value = clone(r.items)
  else if (r.saved?.items) items.value = clone(r.saved.items)
  if (r.mates && r.mates.length) mates.value = clone(r.mates)
  else if (r.saved?.mates) mates.value = clone(r.saved.mates)
  dragBase.value = {}
}

const total = computed(() => data.value?.total || { count: 0, volume_cm3: 0, mass_g: 0, centroid: [0, 0, 0], bbox: { min: [0, 0, 0], max: [0, 0, 0] } })
const interferences = computed(() => data.value?.interferences || [])

// ── 装配明细 BOM（与后端 assembly_bom 同样的归类规则，实时反映编辑）──
const bom = computed(() => {
  const groups = new Map<string, { part_no: string; name: string; qty: number; material: string; supplier: string; note: string; density: number; unit_mass_g: number; volume_cm3: number; spec: string }>()
  for (const it of items.value) {
    if (it.visible === false) continue
    const part_no = (it.part_no || '').trim()
    const name = (it.name || it.ref_name || '').trim()
    const material = (it.material || '').trim()
    const supplier = (it.supplier || '').trim()
    const density = Math.round(Number(it.density || 1) * 10000) / 10000
    const spec = it.ref_name ? `${it.ref_name} v${it.version}` : ''
    const key = JSON.stringify([part_no, name, material, supplier, it.project, it.version, density])
    const g = groups.get(key)
    if (g) g.qty += 1
    else groups.set(key, {
      part_no, name, qty: 1, material, supplier, note: (it.note || '').trim(), density,
      unit_mass_g: Number(it.mass_g || 0), volume_cm3: Number(it.volume_cm3 || 0), spec,
    })
  }
  const rows = [...groups.values()].sort((a, b) => (a.part_no ? 0 : 1) - (b.part_no ? 0 : 1) || a.part_no.localeCompare(b.part_no) || a.name.localeCompare(b.name))
  return rows.map((g, i) => ({
    ...g, no: i + 1,
    unit_mass_g: Math.round(g.unit_mass_g * 100) / 100,
    total_mass_g: Math.round(g.unit_mass_g * g.qty * 100) / 100,
    total_volume_cm3: Math.round(g.volume_cm3 * g.qty * 1000) / 1000,
  }))
})
const bomQty = computed(() => bom.value.reduce((s, r) => s + r.qty, 0))
const bomMass = computed(() => bom.value.reduce((s, r) => s + r.total_mass_g, 0))
const exportingBom = ref(false)
async function exportBomCsv() {
  if (exportingBom.value) return
  exportingBom.value = true
  try {
    // 先静默保存，确保导出的 CSV 与当前编辑一致
    if (items.value.length) {
      const r = await saveCheck(true)
      if (!r) return
    }
    await downloadFile(`/api/projects/${ctx.pid.value}/assembly/bom.csv`, `assembly_bom_${ctx.pid.value}.csv`)
    toast(tr('BOM 明细已导出为 CSV', 'BOM exported as CSV'), 'ok')
  } catch (e) {
    toast(errText(e, tr('导出 BOM 失败', 'Failed to export BOM')), 'error', 5500)
  } finally {
    exportingBom.value = false
  }
}

function addItem() {
  const p = projects.value.find((x) => x.id === addId.value)
  if (!p) {
    toast(tr('请选择要添加的项目', 'Please select a project to add'), 'info')
    return
  }
  if (items.value.length >= 40) {
    toast(tr('装配零件数量不能超过 40', 'An assembly can contain at most 40 parts'), 'info')
    return
  }
  pushUndo()
  const nid = 'it' + Date.now().toString(36) + Math.floor(Math.random() * 1000).toString(36)
  items.value.push({
    id: nid,
    name: p.name, project: p.id, version: p.version, color: '', density: 1,
    x: 0, y: 0, z: 0, rx: 0, ry: 0, rz: 0, visible: true,
    part_no: '', material: '', supplier: '', note: '',
  })
  selectedId.value = nid
  toast(tr('已添加零件，在 3D 视图中拖动或调整位置后点击「保存并检查」', 'Part added. Drag it in the 3D view or adjust its position, then click "Save & Check"'), 'ok')
}

function dupItem(it: AssemblyItem, i: number) {
  pushUndo()
  const c = clone(it)
  c.id = 'it' + Date.now().toString(36) + Math.floor(Math.random() * 1000).toString(36)
  c.name = it.name + tr(' 副本', ' copy')
  c.x = Number(it.x || 0) + 10
  items.value.splice(i + 1, 0, c)
}

function removeItem(i: number) {
  pushUndo()
  const it = items.value[i]
  items.value.splice(i, 1)
  mates.value = mates.value.filter((m) => m.a !== it.id && m.b !== it.id)
  if (selectedId.value === it.id) selectedId.value = ''
}

function removeMate(i: number) {
  pushUndo()
  mates.value.splice(i, 1)
}

function addMate() {
  if (items.value.length < 2) {
    toast(tr('至少需要两个零件才能添加配合', 'At least two parts are required to add a mate'), 'info')
    return
  }
  pushUndo()
  mates.value.push({ a: items.value[0].id, b: items.value[1].id, type: 'align', axis: 'z', value: 0, af: '', bf: '' })
}

// ── 面级配合（同轴 / 相切 / 贴合）──
const FACE_TYPES = ['coaxial', 'tangent', 'flush']
function isFaceType(t: string) {
  return FACE_TYPES.includes(String(t))
}
function featsOf(id: string): AssemblyFeature[] {
  return items.value.find((x) => x.id === id)?.feats || []
}
function typesFor(m: AssemblyMate, side: 'a' | 'b'): string[] {
  if (m.type === 'coaxial') return ['cyl']
  if (m.type === 'tangent') return side === 'a' ? ['cyl', 'plane'] : ['cyl', 'plane']
  return ['plane']
}
function featList(id: string, types: string[]): AssemblyFeature[] {
  return featsOf(id).filter((f) => types.includes(String(f.k)))
}
function featLabel(f: AssemblyFeature) {
  if (f.k === 'cyl') {
    const d = fmtNum((Number(f.r) || 0) * 2, 1)
    return tr(
      `#${f.i} 圆柱${f.boss ? '凸台' : '孔'} Ø${d} @(${fmtNum(f.p[0], 1)}, ${fmtNum(f.p[1], 1)}, ${fmtNum(f.p[2], 1)})`,
      `#${f.i} cylinder ${f.boss ? 'boss' : 'hole'} Ø${d} @(${fmtNum(f.p[0], 1)}, ${fmtNum(f.p[1], 1)}, ${fmtNum(f.p[2], 1)})`,
    )
  }
  const n = f.n || [0, 0, 0]
  return tr(
    `#${f.i} 平面 @(${fmtNum(f.p[0], 1)}, ${fmtNum(f.p[1], 1)}, ${fmtNum(f.p[2], 1)}) 法向(${fmtNum(n[0], 0)}, ${fmtNum(n[1], 0)}, ${fmtNum(n[2], 0)})`,
    `#${f.i} plane @(${fmtNum(f.p[0], 1)}, ${fmtNum(f.p[1], 1)}, ${fmtNum(f.p[2], 1)}) normal (${fmtNum(n[0], 0)}, ${fmtNum(n[1], 0)}, ${fmtNum(n[2], 0)})`,
  )
}
function firstFeat(id: string, types: string[]): number | '' {
  const f = featList(id, types)[0]
  return f ? Number(f.i) : ''
}
function setDefaultFeat(m: AssemblyMate, side: 'a' | 'b') {
  if (!isFaceType(m.type)) return
  const id = side === 'a' ? m.a : m.b
  const val = firstFeat(id, typesFor(m, side))
  if (side === 'a') m.af = val
  else m.bf = val
}
function onTypeChange(m: AssemblyMate) {
  if (isFaceType(m.type)) {
    if (m.value == null) m.value = 0
    setDefaultFeat(m, 'a')
    setDefaultFeat(m, 'b')
  }
}
function onItemChange(m: AssemblyMate, side: 'a' | 'b') {
  setDefaultFeat(m, side)
}

function itemName(id: string) {
  return items.value.find((x) => x.id === id)?.name || id
}

async function saveCheck(silent = false): Promise<AssemblyPayload | null> {
  busy.value = 'save'
  try {
    const r = await api.put<AssemblyPayload>(`/api/projects/${ctx.pid.value}/assembly`, { items: items.value, mates: mates.value, check: true })
    applyResult(r)
    if (!silent) {
      if (r.interferences?.length) toast(tr(`已保存，但检测到 ${r.interferences.length} 处干涉`, `Saved, but ${r.interferences.length} interference(s) detected`), 'error', 4500)
      else toast(r.items?.length ? tr('装配已保存，未检测到干涉', 'Assembly saved; no interference detected') : tr('装配为空（已清空）', 'Assembly is empty (cleared)'), 'ok')
    }
    return r
  } catch (e) {
    toast(errText(e, tr('保存失败', 'Save failed')), 'error', 5500)
    return null
  } finally {
    busy.value = ''
  }
}

async function doExplode() {
  const f = Number(explode.factor)
  if (!Number.isFinite(f)) {
    toast(tr('爆炸系数无效', 'Invalid explode factor'), 'info')
    return
  }
  busy.value = 'explode'
  try {
    // 先保存当前编辑，再爆炸
    const saved = await api.put<AssemblyPayload>(`/api/projects/${ctx.pid.value}/assembly`, { items: items.value, mates: mates.value, check: false })
    applyResult(saved)
    if (!items.value.length) {
      toast(tr('装配为空', 'Assembly is empty'), 'info')
      return
    }
    const r = await api.post<AssemblyPayload>(`/api/projects/${ctx.pid.value}/assembly/explode`, { factor: f })
    applyResult(r)
    toast(tr('已爆炸视图并保存', 'Exploded view saved'), 'ok')
  } catch (e) {
    toast(errText(e, tr('爆炸失败', 'Explode failed')), 'error', 5500)
  } finally {
    busy.value = ''
  }
}

async function doApplyMates() {
  if (!mates.value.length) {
    toast(tr('还没有配合', 'No mates yet'), 'info')
    return
  }
  busy.value = 'mates'
  try {
    const r = await api.post<AssemblyPayload>(`/api/projects/${ctx.pid.value}/assembly/mates/apply`, { items: items.value, mates: mates.value })
    applyResult(r)
    toast(tr('已按配合关系重新定位零件', 'Parts repositioned according to mates'), 'ok')
  } catch (e) {
    toast(errText(e, tr('配合失败', 'Failed to apply mates')), 'error', 5500)
  } finally {
    busy.value = ''
  }
}

function clearMates() {
  pushUndo()
  mates.value = []
}

async function preview() {
  busy.value = 'pv'
  try {
    if (items.value.length) {
      pushUndo()
      const saved = await api.put<AssemblyPayload>(`/api/projects/${ctx.pid.value}/assembly`, { items: items.value, mates: mates.value, check: true })
      applyResult(saved)
    }
    const r = await api.post<{ ok: boolean; stl_url: string; token: number; triangles: number; total: any }>(`/api/projects/${ctx.pid.value}/assembly/preview`, {})
    ctx.preview({
      preview: {
        token: String(r.token), stl_url: r.stl_url,
        meta: {
          count: r.total?.count, volume_cm3: r.total?.volume_cm3, mass_g: r.total?.mass_g, bbox: r.total?.bbox,
        },
      },
      title: tr(`装配预览（${r.triangles} 三角面）`, `Assembly preview (${r.triangles} triangles)`),
      canApply: false,
    })
  } catch (e) {
    toast(errText(e, tr('预览失败', 'Preview failed')), 'error', 5500)
  } finally {
    busy.value = ''
  }
}
</script>

<template>
  <div class="ap">
    <div v-if="error" class="st-err">{{ error }}</div>
    <div class="st-sec">
      <h4>
        <Icon name="package" :size="15" />{{ tr('装配零件', 'Assembly parts') }}
        <span class="st-pill">{{ tr(`${items.length} 个`, `${items.length} parts`) }}</span>
        <span class="grow"></span>
        <button class="btn btn-sm btn-icon" :title="tr('撤销（Ctrl+Z）', 'Undo (Ctrl+Z)')" :disabled="!canUndo" @click="undo"><Icon name="back" :size="14" /></button>
        <button class="btn btn-sm btn-icon" :title="tr('重做（Ctrl+Y）', 'Redo (Ctrl+Y)')" :disabled="!canRedo" @click="redo"><Icon name="chevron" :size="14" class="ap-redo" /></button>
        <button class="btn btn-sm btn-icon" :title="tr('刷新', 'Refresh')" :disabled="loading" @click="load"><Icon name="refresh" :size="14" :class="{ spin: loading }" /></button>
      </h4>
      <div class="ap-add">
        <select v-model="addId" class="select">
          <option v-if="!projects.length" value="">{{ tr('没有其他项目可引用', 'No other projects available') }}</option>
          <option v-for="p in projects" :key="p.id" :value="p.id">{{ p.name }} · v{{ p.version }}</option>
        </select>
        <button class="btn btn-sm btn-primary" :disabled="!projects.length" @click="addItem"><Icon name="plus" :size="13" />{{ tr('添加零件', 'Add part') }}</button>
      </div>
      <AssemblyViewer
        v-model:selected-id="selectedId"
        :items="items"
        :height="330"
        :mates="mates"
        :interferences="interferences"
        :cog="cog"
        @change="onViewerChange"
        @drag-start="onViewerDragStart"
        @drag-end="onViewerDragEnd"
      />
      <div v-if="loading && !items.length" class="st-empty"><span class="dots">{{ tr('正在读取装配…', 'Loading assembly…') }}</span></div>
      <div v-else-if="!items.length" class="st-empty">{{ tr('装配为空。从上方选择项目添加零件（最多 40 个），再设置位置与配合关系。', 'Assembly is empty. Pick a project above to add parts (up to 40), then set positions and mates.') }}</div>
      <div v-else class="st-list">
        <div v-for="(it, i) in items" :key="it.id" class="st-card ap-item" :class="{ 'ap-sel': selectedId === it.id }" @focusin="onCardFocus" @click="selectedId = it.id">
          <div class="ap-head">
            <input v-model="it.name" class="input st-input-sm ap-name" :title="tr('零件名称', 'Part name')" />
            <span class="st-pill mono" :title="tr('引用项目 / 版本', 'Referenced project / version')">v{{ it.version }}</span>
            <span class="grow"></span>
            <label class="ap-vis" :title="tr('是否参与预览与统计', 'Include in preview and statistics')"><input v-model="it.visible" type="checkbox" />{{ tr('显示', 'Show') }}</label>
            <button class="btn btn-sm btn-icon btn-ghost" :title="tr('复制零件', 'Duplicate part')" @click="dupItem(it, i)"><Icon name="copy" :size="13" /></button>
            <button class="btn btn-sm btn-icon btn-ghost" :title="tr('移除零件', 'Remove part')" @click="removeItem(i)"><Icon name="trash" :size="13" /></button>
          </div>
          <div class="ap-grid">
            <div class="st-field"><label>X</label><input v-model.number="it.x" class="input st-input-sm" type="number" step="any" /></div>
            <div class="st-field"><label>Y</label><input v-model.number="it.y" class="input st-input-sm" type="number" step="any" /></div>
            <div class="st-field"><label>Z</label><input v-model.number="it.z" class="input st-input-sm" type="number" step="any" /></div>
            <div class="st-field"><label>{{ tr('旋转 X°', 'Rotate X°') }}</label><input v-model.number="it.rx" class="input st-input-sm" type="number" step="any" /></div>
            <div class="st-field"><label>{{ tr('旋转 Y°', 'Rotate Y°') }}</label><input v-model.number="it.ry" class="input st-input-sm" type="number" step="any" /></div>
            <div class="st-field"><label>{{ tr('旋转 Z°', 'Rotate Z°') }}</label><input v-model.number="it.rz" class="input st-input-sm" type="number" step="any" /></div>
            <div class="st-field"><label>{{ tr('密度 g/cm³', 'Density (g/cm³)') }}</label><input v-model.number="it.density" class="input st-input-sm" type="number" step="any" min="0" /></div>
            <div class="st-field"><label>{{ tr('颜色（可空）', 'Color (optional)') }}</label><input v-model="it.color" class="input st-input-sm mono" placeholder="#9fc3f0" /></div>
          </div>
          <div class="ap-props">
            <div class="st-field"><label>{{ tr('图号 / 零件号', 'Part No.') }}</label><input v-model="it.part_no" class="input st-input-sm" :placeholder="tr('如 OWL-001（同图号合并数量）', 'e.g. OWL-001 (same Part No. merged)')" /></div>
            <div class="st-field"><label>{{ tr('材料', 'Material') }}</label><input v-model="it.material" class="input st-input-sm" :placeholder="tr('如 6061-T6 / PLA', 'e.g. 6061-T6 / PLA')" /></div>
            <div class="st-field"><label>{{ tr('供应来源', 'Supplier') }}</label><input v-model="it.supplier" class="input st-input-sm" :placeholder="tr('供应商 / 自制 / 标准件', 'Vendor / in-house / standard part')" /></div>
            <div class="st-field"><label>{{ tr('备注', 'Note') }}</label><input v-model="it.note" class="input st-input-sm" :placeholder="tr('工艺、表面处理等', 'Process, finish, etc.')" /></div>
            <div class="st-field">
              <label>{{ tr('子装配 / 分组', 'Sub-assembly / Group') }}</label>
              <input v-model="it.group" class="input st-input-sm" list="ap-group-names" :placeholder="tr('同名零件随拖动整体移动', 'Same-name parts move together')" />
            </div>
          </div>
          <div v-if="it.volume_cm3 != null" class="ap-info dim">
            {{ tr(`体积 ${fmtNum(it.volume_cm3, 2)} cm³ · 质量 ${fmtNum(it.mass_g, 1)} g`, `Volume ${fmtNum(it.volume_cm3, 2)} cm³ · Mass ${fmtNum(it.mass_g, 1)} g`) }}
            <template v-if="Array.isArray(it.centroid)"> · {{ tr('质心', 'Centroid') }} ({{ fmtNum(it.centroid[0], 1) }}, {{ fmtNum(it.centroid[1], 1) }}, {{ fmtNum(it.centroid[2], 1) }})</template>
            <template v-if="Array.isArray(it.principal)"> · {{ tr('主惯性矩', 'Principal I') }} {{ fmtNum(Number(it.principal[0]) / KGCM2, 3) }} / {{ fmtNum(Number(it.principal[1]) / KGCM2, 3) }} / {{ fmtNum(Number(it.principal[2]) / KGCM2, 3) }} kg·cm²</template>
          </div>
          <datalist id="ap-group-names"><option v-for="g in groupNames" :key="g" :value="g" /></datalist>
        </div>
      </div>

      <div class="st-kv ap-total">
        <div><span>{{ tr('零件数', 'Parts') }}</span><b class="mono">{{ total.count }}</b></div>
        <div><span>{{ tr('总体积', 'Total volume') }}</span><b class="mono">{{ fmtNum(total.volume_cm3, 2) }} cm³</b></div>
        <div><span>{{ tr('总质量', 'Total mass') }}</span><b class="mono">{{ fmtNum(total.mass_g, 1) }} g</b></div>
        <div>
          <span>{{ tr('包围盒', 'Bounding box') }}</span>
          <b class="mono" v-if="total.bbox">
            {{ fmtNum(total.bbox.max[0] - total.bbox.min[0], 1) }} × {{ fmtNum(total.bbox.max[1] - total.bbox.min[1], 1) }} × {{ fmtNum(total.bbox.max[2] - total.bbox.min[2], 1) }}
          </b>
          <b v-else>—</b>
        </div>
        <div>
          <span>{{ tr('整体质心 (mm)', 'COG (mm)') }}</span>
          <b class="mono" v-if="cog">({{ fmtNum(cog[0], 2) }}, {{ fmtNum(cog[1], 2) }}, {{ fmtNum(cog[2], 2) }})</b>
          <b v-else>—</b>
        </div>
        <div v-if="total.principal">
          <span>{{ tr('主惯性矩 I1 / I2 / I3', 'Principal moments I1/I2/I3') }}</span>
          <b class="mono">{{ inertiaText(total.principal[0]) }} · {{ inertiaText(total.principal[1]) }} · {{ inertiaText(total.principal[2]) }} kg·cm²</b>
        </div>
      </div>
      <details v-if="total.inertia" class="ap-inertia">
        <summary>{{ tr('惯性张量（质心，kg·cm²）', 'Inertia tensor (centroidal, kg·cm²)') }}</summary>
        <table class="mono">
          <tr v-for="(row, ri) in total.inertia" :key="ri">
            <td v-for="(v, ci) in row" :key="ci">{{ fmtNum(Number(v) / KGCM2, 3) }}</td>
          </tr>
        </table>
      </details>
      <div v-if="liveGroups.length" class="ap-groups">
        <span class="dim">{{ tr('子装配组', 'Sub-assemblies') }}</span>
        <button
          v-for="g in liveGroups"
          :key="g.name"
          class="st-pill ap-group-chip"
          :class="{ on: !!selectedId && g.ids.includes(selectedId) }"
          :title="tr('点击选中该组零件；拖动时整组随动', 'Click to select a part of this group; dragging moves the whole group')"
          @click="selectedId = g.ids[0]"
        >{{ g.name }} · {{ tr(`${g.count} 件`, `${g.count} pcs`) }} · {{ fmtNum(g.mass, 1) }} g</button>
      </div>

      <div class="st-actions">
        <button class="btn btn-primary" :disabled="!!busy" @click="saveCheck()">
          <Icon :name="busy === 'save' ? 'refresh' : 'save'" :size="14" :class="{ spin: busy === 'save' }" />{{ tr('保存并检查干涉', 'Save & check interferences') }}
        </button>
        <button class="btn" :disabled="!!busy || !items.length" @click="preview">
          <Icon :name="busy === 'pv' ? 'refresh' : 'eye'" :size="14" :class="{ spin: busy === 'pv' }" />{{ tr('预览装配', 'Preview assembly') }}
        </button>
      </div>
    </div>

    <div class="st-sec">
      <h4>
        <Icon name="table" :size="15" />{{ tr('明细表 BOM', 'Bill of materials') }}
        <span class="st-pill">{{ tr(`${bom.length} 项 / ${bomQty} 件`, `${bom.length} lines / ${bomQty} pcs`) }}</span>
        <span class="grow"></span>
        <button class="btn btn-sm" :disabled="!bom.length || !!busy || exportingBom" :title="tr('导出当前 BOM 为 CSV（UTF-8 带 BOM，可直接用 Excel 打开）', 'Export current BOM as CSV (UTF-8 with BOM, opens directly in Excel)')" @click="exportBomCsv">
          <Icon :name="exportingBom ? 'refresh' : 'download'" :size="13" :class="{ spin: exportingBom }" />{{ tr('导出 CSV', 'Export CSV') }}
        </button>
      </h4>
      <div v-if="!bom.length" class="st-empty">{{ tr('装配为空。添加零件并填写图号、材料后即可自动生成明细表。', 'Assembly is empty. Add parts and fill in Part No. / Material to generate the BOM automatically.') }}</div>
      <div v-else class="st-table-wrap">
        <table class="st-table ap-bom">
          <thead>
            <tr>
              <th>{{ tr('序号', 'No.') }}</th>
              <th>{{ tr('图号', 'Part No.') }}</th>
              <th>{{ tr('名称', 'Name') }}</th>
              <th>{{ tr('数量', 'Qty') }}</th>
              <th>{{ tr('材料', 'Material') }}</th>
              <th>{{ tr('单重 (g)', 'Unit mass (g)') }}</th>
              <th>{{ tr('总重 (g)', 'Total mass (g)') }}</th>
              <th>{{ tr('来源 / 备注', 'Source / Note') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in bom" :key="r.no">
              <td class="mono">{{ r.no }}</td>
              <td class="mono">{{ r.part_no || '—' }}</td>
              <td>{{ r.name }}</td>
              <td class="mono">{{ r.qty }}</td>
              <td>{{ r.material || '—' }}</td>
              <td class="mono">{{ fmtNum(r.unit_mass_g, 2) }}</td>
              <td class="mono">{{ fmtNum(r.total_mass_g, 2) }}</td>
              <td style="white-space: normal">{{ [r.supplier, r.note].filter(Boolean).join(' · ') || '—' }}<span v-if="r.spec" class="dim">（{{ r.spec }}）</span></td>
            </tr>
          </tbody>
          <tfoot>
            <tr>
              <td colspan="3"><b>{{ tr('合计', 'Total') }}</b></td>
              <td class="mono"><b>{{ bomQty }}</b></td>
              <td colspan="2"></td>
              <td class="mono"><b>{{ fmtNum(bomMass, 2) }}</b></td>
              <td></td>
            </tr>
          </tfoot>
        </table>
      </div>
      <p class="st-note">{{ tr('BOM 规则：相同「图号 + 名称 + 材料 + 供应来源 + 来源版本」的零件合并为一行并累加数量；隐藏（不勾选「显示」）的零件不计入。填写图号、材料后可导出 CSV，或把明细导入工程图（高级制图面板中选择「从装配导入 BOM」）。', 'BOM rule: parts sharing the same Part No. + Name + Material + Supplier + source version are merged into one line with quantities summed. Hidden parts (Show unchecked) are excluded. Fill in Part No. / Material, export CSV, or import the BOM into the advanced drawing panel via "Import BOM from assembly".') }}</p>
    </div>

    <div class="st-sec">
      <h4>
        <Icon name="warn" :size="15" />{{ tr('干涉检查', 'Interference check') }}
        <span v-if="interferences.length" class="st-pill err">{{ tr(`${interferences.length} 处干涉`, `${interferences.length} interference(s)`) }}</span>
        <span v-else-if="data" class="st-pill ok">{{ tr('无干涉', 'No interference') }}</span>
      </h4>
      <div v-if="!data" class="st-empty">{{ tr('尚未计算。', 'Not calculated yet.') }}</div>
      <div v-else-if="!interferences.length" class="st-ok">{{ tr('当前装配各零件之间没有检测到体积重叠。', 'No volumetric overlap detected between parts in this assembly.') }}</div>
      <div v-else class="st-list">
        <div v-for="(x, i) in interferences" :key="i" class="st-card ap-inter">
          <Icon name="warn" :size="14" />
          <b>{{ x.a_name }}</b> × <b>{{ x.b_name }}</b>
          <span class="st-pill err mono">{{ fmtNum(x.volume_mm3, 2) }} mm³</span>
          <span class="grow"></span>
          <span class="dim">{{ tr('调整位置或配合后重新检查', 'Adjust position or mates, then check again') }}</span>
        </div>
      </div>
    </div>

    <div class="st-sec">
      <h4>
        <Icon name="link" :size="15" />{{ tr('配合关系', 'Mates') }}
        <span class="st-pill">{{ tr(`${mates.length} 条`, `${mates.length} mates`) }}</span>
        <span class="grow"></span>
        <button class="btn btn-sm" :disabled="items.length < 2" @click="addMate"><Icon name="plus" :size="13" />{{ tr('添加配合', 'Add mate') }}</button>
      </h4>
      <div v-if="!mates.length" class="st-empty">{{ tr('还没有配合。轴向配合：对齐（align：b 与 a 在指定轴坐标相同）/ 距离（distance：b = a + 值）。面级配合：同轴/同心（两圆柱面轴线重合）/ 相切（圆柱-圆柱外切或内切、圆柱-平面）/ 贴合（两平面共面贴紧）。', 'No mates yet. Axis mates: Align (b shares the same coordinate as a on the selected axis) / Distance (b = a + value). Face mates: Coaxial (two cylinder axes coincide) / Tangent (cylinder-cylinder external or internal, cylinder-plane) / Flush (two planes coplanar and in contact).') }}</div>
      <div v-else class="st-list">
        <div v-for="(m, i) in mates" :key="i" class="st-card ap-mate">
          <div class="ap-mate-row">
            <select v-model="m.a" class="select st-input-sm" :title="tr('基准零件 a', 'Reference part a')" @change="onItemChange(m, 'a')">
              <option v-for="it in items" :key="it.id" :value="it.id">{{ it.name }}</option>
            </select>
            <select v-model="m.type" class="select st-input-sm ap-narrow" :title="tr('配合类型', 'Mate type')" @change="onTypeChange(m)">
              <option value="align">{{ tr('对齐 align', 'Align') }}</option>
              <option value="distance">{{ tr('距离 distance', 'Distance') }}</option>
              <option value="coaxial">{{ tr('同轴/同心 coaxial', 'Coaxial') }}</option>
              <option value="tangent">{{ tr('相切 tangent', 'Tangent') }}</option>
              <option value="flush">{{ tr('贴合 flush', 'Flush') }}</option>
            </select>
            <select v-if="!isFaceType(m.type)" v-model="m.axis" class="select st-input-sm ap-narrow">
              <option value="x">{{ tr('X 轴', 'X axis') }}</option>
              <option value="y">{{ tr('Y 轴', 'Y axis') }}</option>
              <option value="z">{{ tr('Z 轴', 'Z axis') }}</option>
            </select>
            <select v-model="m.b" class="select st-input-sm" :title="tr('被移动/旋转的零件 b', 'Moved/rotated part b')" @change="onItemChange(m, 'b')">
              <option v-for="it in items" :key="it.id" :value="it.id">{{ it.name }}</option>
            </select>
            <template v-if="!isFaceType(m.type)">
              <input v-if="m.type === 'distance'" v-model.number="m.value" class="input st-input-sm ap-val" type="number" step="any" :title="tr('距离 mm', 'Distance (mm)')" />
              <span v-else class="st-pill">{{ tr(`同 ${String(m.axis).toUpperCase()} 坐标`, `Same ${String(m.axis).toUpperCase()} coordinate`) }}</span>
            </template>
            <input
              v-else v-model.number="m.value" class="input st-input-sm ap-val" type="number" step="any"
              :title="m.type === 'coaxial' ? tr('沿轴偏移 mm（0=两特征点对齐）', 'Axial offset (mm); 0 = feature points aligned') : (m.type === 'tangent' ? tr('间隙/过盈 mm（正值留间隙，负值过盈）', 'Clearance/interference (mm); positive = clearance, negative = interference') : tr('沿法向偏移 mm（0=贴紧）', 'Normal offset (mm); 0 = flush'))"
            />
            <button class="btn btn-sm btn-icon btn-ghost" :title="tr('删除配合', 'Delete mate')" @click="removeMate(i)"><Icon name="close" :size="12" /></button>
          </div>
          <div v-if="isFaceType(m.type)" class="ap-mate-row ap-feats">
            <label class="dim">{{ tr('a 特征', 'a feature') }}</label>
            <select v-model="m.af" class="select st-input-sm ap-feat" :title="tr('基准零件 a 上的特征面', 'Feature face on reference part a')">
              <option value="">{{ tr('请选择…', 'Select…') }}</option>
              <option v-for="f in featList(m.a, typesFor(m, 'a'))" :key="f.i" :value="Number(f.i)">{{ featLabel(f) }}</option>
            </select>
            <label class="dim">{{ tr('b 特征', 'b feature') }}</label>
            <select v-model="m.bf" class="select st-input-sm ap-feat" :title="tr('被移动零件 b 上的特征面', 'Feature face on moved part b')">
              <option value="">{{ tr('请选择…', 'Select…') }}</option>
              <option v-for="f in featList(m.b, typesFor(m, 'b'))" :key="f.i" :value="Number(f.i)">{{ featLabel(f) }}</option>
            </select>
            <span v-if="!featsOf(m.a).length || !featsOf(m.b).length" class="st-pill">{{ tr('先「保存并检查」以提取零件特征', 'Run "Save & Check" first to extract part features') }}</span>
          </div>
        </div>
      </div>
      <p class="st-note">{{ tr('配合方向：以 a 为基准移动/旋转 b。例：', 'Mates move/rotate b relative to a. Example:') }}<code>{{ itemName(mates[0]?.a || '') }}</code> {{ tr('对齐', 'aligned with') }} <code>{{ itemName(mates[0]?.b || '') }}</code> {{ tr('的 Z 轴；面级配合需先在零件上「保存并检查」提取圆柱/平面特征，再选择两侧特征面。', 'along the Z axis. For face mates, run "Save & Check" on the parts first to extract cylinder/plane features, then pick the feature faces on both sides.') }}</p>
      <div class="st-actions">
        <button class="btn btn-primary" :disabled="!!busy || !mates.length" @click="doApplyMates">
          <Icon :name="busy === 'mates' ? 'refresh' : 'link'" :size="14" :class="{ spin: busy === 'mates' }" />{{ tr('应用配合', 'Apply mates') }}
        </button>
        <button class="btn" :disabled="!mates.length" @click="clearMates">{{ tr('清空配合', 'Clear mates') }}</button>
      </div>
    </div>

    <div class="st-sec">
      <h4><Icon name="bolt" :size="15" />{{ tr('爆炸视图', 'Exploded view') }}</h4>
      <div class="st-row">
        <div class="st-field ap-factor"><label>{{ tr('爆炸系数（-1 ~ 5）', 'Explode factor (-1 to 5)') }}</label><input v-model="explode.factor" class="input" type="number" step="0.1" min="-1" max="5" /></div>
        <button class="btn" :disabled="!!busy || !items.length" @click="doExplode">
          <Icon :name="busy === 'explode' ? 'refresh' : 'bolt'" :size="14" :class="{ spin: busy === 'explode' }" />{{ tr('按质心向外爆炸并保存', 'Explode outward from centroid & save') }}
        </button>
      </div>
      <p class="st-note">{{ tr('爆炸会直接改写并保存各零件的位置坐标，可再次用「应用配合」或手动把坐标改回。', 'Exploding directly overwrites and saves each part position. You can restore coordinates with "Apply mates" or by editing them manually.') }}</p>
    </div>
  </div>
</template>

<style scoped>
.ap-add { display: flex; gap: 8px; align-items: center; margin-bottom: 10px; }
.ap-sel { border-color: var(--hud, #38bdf8) !important; box-shadow: 0 0 0 1px rgba(56, 189, 248, 0.35); }
.ap-redo { transform: rotate(180deg); }
.ap-add .select { flex: 1; min-width: 0; }
.ap-item { padding: 9px 11px; }
.ap-head { display: flex; align-items: center; gap: 6px; }
.ap-head .grow { flex: 1; }
.ap-name { width: 160px; flex: 0 1 160px; font-weight: 600; }
.ap-vis { display: inline-flex; align-items: center; gap: 4px; font-size: 12px; color: var(--text-2); cursor: pointer; white-space: nowrap; }
.ap-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(86px, 1fr)); gap: 6px; margin-top: 8px; }
.ap-props { display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 6px; margin-top: 8px; padding-top: 8px; border-top: 1px dashed var(--border); }
.ap-bom td, .ap-bom th { white-space: nowrap; }
.ap-bom td:nth-child(8) { white-space: normal; min-width: 120px; }
.ap-info { font-size: 12px; margin-top: 6px; }
.ap-total { margin-top: 10px; }
.ap-inter { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; font-size: 12.5px; }
.ap-inter :deep(svg) { color: #fbbf24; }
.ap-inter .grow { flex: 1; }
.ap-mate { display: flex; flex-direction: column; gap: 6px; }
.ap-mate-row { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.ap-mate .select, .ap-mate .input { width: auto; max-width: 150px; flex: 1 1 90px; min-width: 80px; }
.ap-feats { padding-top: 6px; border-top: 1px dashed var(--border); }
.ap-feats .ap-feat { max-width: 260px; flex: 1 1 200px; }
.ap-feats label { font-size: 12px; white-space: nowrap; }
.ap-narrow { flex: 0 0 auto !important; width: 105px !important; }
.ap-val { flex: 0 0 80px !important; width: 80px !important; }
.ap-factor { width: 160px; }
.ap-inertia { margin-top: 8px; font-size: 12px; }
.ap-inertia summary { cursor: pointer; color: var(--muted, #94a3b8); user-select: none; }
.ap-inertia table { margin-top: 6px; border-collapse: collapse; }
.ap-inertia td { padding: 2px 10px; text-align: right; border: 1px solid var(--border); }
.ap-groups { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-top: 8px; font-size: 12px; }
.ap-group-chip { cursor: pointer; border: 1px solid var(--border); background: transparent; color: inherit; }
.ap-group-chip.on { border-color: #38bdf8; color: #38bdf8; }
</style>
