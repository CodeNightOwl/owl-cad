<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api, fmtNum, type AssemblyFeature, type AssemblyItem, type AssemblyMate, type AssemblyPayload } from '../../api'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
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
    error.value = errText(e, '加载装配失败')
  } finally {
    loading.value = false
  }
}
watch(ctx.pid, load)
onMounted(load)

function applyResult(r: AssemblyPayload) {
  const keepProjects = projects.value
  data.value = { ...r, projects: r.projects || keepProjects }
  if (r.projects) projects.value = r.projects
  // payload.items 带有服务端重新提取的 feats / center，优先使用；saved.items 不带这些字段
  if (r.items && r.items.length) items.value = clone(r.items)
  else if (r.saved?.items) items.value = clone(r.saved.items)
  if (r.mates && r.mates.length) mates.value = clone(r.mates)
  else if (r.saved?.mates) mates.value = clone(r.saved.mates)
}

const total = computed(() => data.value?.total || { count: 0, volume_cm3: 0, mass_g: 0, centroid: [0, 0, 0], bbox: { min: [0, 0, 0], max: [0, 0, 0] } })
const interferences = computed(() => data.value?.interferences || [])

function addItem() {
  const p = projects.value.find((x) => x.id === addId.value)
  if (!p) {
    toast('请选择要添加的项目', 'info')
    return
  }
  if (items.value.length >= 40) {
    toast('装配零件数量不能超过 40', 'info')
    return
  }
  items.value.push({
    id: 'it' + Date.now().toString(36) + Math.floor(Math.random() * 1000).toString(36),
    name: p.name, project: p.id, version: p.version, color: '', density: 1,
    x: 0, y: 0, z: 0, rx: 0, ry: 0, rz: 0, visible: true,
  })
  toast('已添加零件，调整位置后点击「保存并检查」', 'ok')
}

function dupItem(it: AssemblyItem, i: number) {
  const c = clone(it)
  c.id = 'it' + Date.now().toString(36) + Math.floor(Math.random() * 1000).toString(36)
  c.name = it.name + ' 副本'
  c.x = Number(it.x || 0) + 10
  items.value.splice(i + 1, 0, c)
}

function removeItem(i: number) {
  const it = items.value[i]
  items.value.splice(i, 1)
  mates.value = mates.value.filter((m) => m.a !== it.id && m.b !== it.id)
}

function addMate() {
  if (items.value.length < 2) {
    toast('至少需要两个零件才能添加配合', 'info')
    return
  }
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
    return `#${f.i} 圆柱${f.boss ? '凸台' : '孔'} Ø${d} @(${fmtNum(f.p[0], 1)}, ${fmtNum(f.p[1], 1)}, ${fmtNum(f.p[2], 1)})`
  }
  const n = f.n || [0, 0, 0]
  return `#${f.i} 平面 @(${fmtNum(f.p[0], 1)}, ${fmtNum(f.p[1], 1)}, ${fmtNum(f.p[2], 1)}) 法向(${fmtNum(n[0], 0)}, ${fmtNum(n[1], 0)}, ${fmtNum(n[2], 0)})`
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
      if (r.interferences?.length) toast(`已保存，但检测到 ${r.interferences.length} 处干涉`, 'error', 4500)
      else toast(r.items?.length ? '装配已保存，未检测到干涉' : '装配为空（已清空）', 'ok')
    }
    return r
  } catch (e) {
    toast(errText(e, '保存失败'), 'error', 5500)
    return null
  } finally {
    busy.value = ''
  }
}

async function doExplode() {
  const f = Number(explode.factor)
  if (!Number.isFinite(f)) {
    toast('爆炸系数无效', 'info')
    return
  }
  busy.value = 'explode'
  try {
    // 先保存当前编辑，再爆炸
    const saved = await api.put<AssemblyPayload>(`/api/projects/${ctx.pid.value}/assembly`, { items: items.value, mates: mates.value, check: false })
    applyResult(saved)
    if (!items.value.length) {
      toast('装配为空', 'info')
      return
    }
    const r = await api.post<AssemblyPayload>(`/api/projects/${ctx.pid.value}/assembly/explode`, { factor: f })
    applyResult(r)
    toast('已爆炸视图并保存', 'ok')
  } catch (e) {
    toast(errText(e, '爆炸失败'), 'error', 5500)
  } finally {
    busy.value = ''
  }
}

async function doApplyMates() {
  if (!mates.value.length) {
    toast('还没有配合', 'info')
    return
  }
  busy.value = 'mates'
  try {
    const r = await api.post<AssemblyPayload>(`/api/projects/${ctx.pid.value}/assembly/mates/apply`, { items: items.value, mates: mates.value })
    applyResult(r)
    toast('已按配合关系重新定位零件', 'ok')
  } catch (e) {
    toast(errText(e, '配合失败'), 'error', 5500)
  } finally {
    busy.value = ''
  }
}

function clearMates() {
  mates.value = []
}

async function preview() {
  busy.value = 'pv'
  try {
    if (items.value.length) {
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
      title: `装配预览（${r.triangles} 三角面）`,
      canApply: false,
    })
  } catch (e) {
    toast(errText(e, '预览失败'), 'error', 5500)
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
        <Icon name="package" :size="15" />装配零件
        <span class="st-pill">{{ items.length }} 个</span>
        <span class="grow"></span>
        <button class="btn btn-sm btn-icon" title="刷新" :disabled="loading" @click="load"><Icon name="refresh" :size="14" :class="{ spin: loading }" /></button>
      </h4>
      <div class="ap-add">
        <select v-model="addId" class="select">
          <option v-if="!projects.length" value="">没有其他项目可引用</option>
          <option v-for="p in projects" :key="p.id" :value="p.id">{{ p.name }} · v{{ p.version }}</option>
        </select>
        <button class="btn btn-sm btn-primary" :disabled="!projects.length" @click="addItem"><Icon name="plus" :size="13" />添加零件</button>
      </div>
      <div v-if="loading && !items.length" class="st-empty"><span class="dots">正在读取装配…</span></div>
      <div v-else-if="!items.length" class="st-empty">装配为空。从上方选择项目添加零件（最多 40 个），再设置位置与配合关系。</div>
      <div v-else class="st-list">
        <div v-for="(it, i) in items" :key="it.id" class="st-card ap-item">
          <div class="ap-head">
            <input v-model="it.name" class="input st-input-sm ap-name" title="零件名称" />
            <span class="st-pill mono" title="引用项目 / 版本">v{{ it.version }}</span>
            <span class="grow"></span>
            <label class="ap-vis" title="是否参与预览与统计"><input v-model="it.visible" type="checkbox" />显示</label>
            <button class="btn btn-sm btn-icon btn-ghost" title="复制零件" @click="dupItem(it, i)"><Icon name="copy" :size="13" /></button>
            <button class="btn btn-sm btn-icon btn-ghost" title="移除零件" @click="removeItem(i)"><Icon name="trash" :size="13" /></button>
          </div>
          <div class="ap-grid">
            <div class="st-field"><label>X</label><input v-model.number="it.x" class="input st-input-sm" type="number" step="any" /></div>
            <div class="st-field"><label>Y</label><input v-model.number="it.y" class="input st-input-sm" type="number" step="any" /></div>
            <div class="st-field"><label>Z</label><input v-model.number="it.z" class="input st-input-sm" type="number" step="any" /></div>
            <div class="st-field"><label>旋转 X°</label><input v-model.number="it.rx" class="input st-input-sm" type="number" step="any" /></div>
            <div class="st-field"><label>旋转 Y°</label><input v-model.number="it.ry" class="input st-input-sm" type="number" step="any" /></div>
            <div class="st-field"><label>旋转 Z°</label><input v-model.number="it.rz" class="input st-input-sm" type="number" step="any" /></div>
            <div class="st-field"><label>密度 g/cm³</label><input v-model.number="it.density" class="input st-input-sm" type="number" step="any" min="0" /></div>
            <div class="st-field"><label>颜色（可空）</label><input v-model="it.color" class="input st-input-sm mono" placeholder="#9fc3f0" /></div>
          </div>
          <div v-if="it.volume_cm3 != null" class="ap-info dim">
            体积 {{ fmtNum(it.volume_cm3, 2) }} cm³ · 质量 {{ fmtNum(it.mass_g, 1) }} g
            <template v-if="Array.isArray(it.centroid)"> · 质心 ({{ fmtNum(it.centroid[0], 1) }}, {{ fmtNum(it.centroid[1], 1) }}, {{ fmtNum(it.centroid[2], 1) }})</template>
          </div>
        </div>
      </div>

      <div class="st-kv ap-total">
        <div><span>零件数</span><b class="mono">{{ total.count }}</b></div>
        <div><span>总体积</span><b class="mono">{{ fmtNum(total.volume_cm3, 2) }} cm³</b></div>
        <div><span>总质量</span><b class="mono">{{ fmtNum(total.mass_g, 1) }} g</b></div>
        <div>
          <span>包围盒</span>
          <b class="mono" v-if="total.bbox">
            {{ fmtNum(total.bbox.max[0] - total.bbox.min[0], 1) }} × {{ fmtNum(total.bbox.max[1] - total.bbox.min[1], 1) }} × {{ fmtNum(total.bbox.max[2] - total.bbox.min[2], 1) }}
          </b>
          <b v-else>—</b>
        </div>
      </div>

      <div class="st-actions">
        <button class="btn btn-primary" :disabled="!!busy" @click="saveCheck()">
          <Icon :name="busy === 'save' ? 'refresh' : 'save'" :size="14" :class="{ spin: busy === 'save' }" />保存并检查干涉
        </button>
        <button class="btn" :disabled="!!busy || !items.length" @click="preview">
          <Icon :name="busy === 'pv' ? 'refresh' : 'eye'" :size="14" :class="{ spin: busy === 'pv' }" />预览装配
        </button>
      </div>
    </div>

    <div class="st-sec">
      <h4>
        <Icon name="warn" :size="15" />干涉检查
        <span v-if="interferences.length" class="st-pill err">{{ interferences.length }} 处干涉</span>
        <span v-else-if="data" class="st-pill ok">无干涉</span>
      </h4>
      <div v-if="!data" class="st-empty">尚未计算。</div>
      <div v-else-if="!interferences.length" class="st-ok">当前装配各零件之间没有检测到体积重叠。</div>
      <div v-else class="st-list">
        <div v-for="(x, i) in interferences" :key="i" class="st-card ap-inter">
          <Icon name="warn" :size="14" />
          <b>{{ x.a_name }}</b> × <b>{{ x.b_name }}</b>
          <span class="st-pill err mono">{{ fmtNum(x.volume_mm3, 2) }} mm³</span>
          <span class="grow"></span>
          <span class="dim">调整位置或配合后重新检查</span>
        </div>
      </div>
    </div>

    <div class="st-sec">
      <h4>
        <Icon name="link" :size="15" />配合关系
        <span class="st-pill">{{ mates.length }} 条</span>
        <span class="grow"></span>
        <button class="btn btn-sm" :disabled="items.length < 2" @click="addMate"><Icon name="plus" :size="13" />添加配合</button>
      </h4>
      <div v-if="!mates.length" class="st-empty">还没有配合。轴向配合：对齐（align：b 与 a 在指定轴坐标相同）/ 距离（distance：b = a + 值）。面级配合：同轴/同心（两圆柱面轴线重合）/ 相切（圆柱-圆柱外切或内切、圆柱-平面）/ 贴合（两平面共面贴紧）。</div>
      <div v-else class="st-list">
        <div v-for="(m, i) in mates" :key="i" class="st-card ap-mate">
          <div class="ap-mate-row">
            <select v-model="m.a" class="select st-input-sm" title="基准零件 a" @change="onItemChange(m, 'a')">
              <option v-for="it in items" :key="it.id" :value="it.id">{{ it.name }}</option>
            </select>
            <select v-model="m.type" class="select st-input-sm ap-narrow" title="配合类型" @change="onTypeChange(m)">
              <option value="align">对齐 align</option>
              <option value="distance">距离 distance</option>
              <option value="coaxial">同轴/同心 coaxial</option>
              <option value="tangent">相切 tangent</option>
              <option value="flush">贴合 flush</option>
            </select>
            <select v-if="!isFaceType(m.type)" v-model="m.axis" class="select st-input-sm ap-narrow">
              <option value="x">X 轴</option>
              <option value="y">Y 轴</option>
              <option value="z">Z 轴</option>
            </select>
            <select v-model="m.b" class="select st-input-sm" title="被移动/旋转的零件 b" @change="onItemChange(m, 'b')">
              <option v-for="it in items" :key="it.id" :value="it.id">{{ it.name }}</option>
            </select>
            <template v-if="!isFaceType(m.type)">
              <input v-if="m.type === 'distance'" v-model.number="m.value" class="input st-input-sm ap-val" type="number" step="any" title="距离 mm" />
              <span v-else class="st-pill">同 {{ String(m.axis).toUpperCase() }} 坐标</span>
            </template>
            <input
              v-else v-model.number="m.value" class="input st-input-sm ap-val" type="number" step="any"
              :title="m.type === 'coaxial' ? '沿轴偏移 mm（0=两特征点对齐）' : (m.type === 'tangent' ? '间隙/过盈 mm（正值留间隙，负值过盈）' : '沿法向偏移 mm（0=贴紧）')"
            />
            <button class="btn btn-sm btn-icon btn-ghost" title="删除配合" @click="mates.splice(i, 1)"><Icon name="close" :size="12" /></button>
          </div>
          <div v-if="isFaceType(m.type)" class="ap-mate-row ap-feats">
            <label class="dim">a 特征</label>
            <select v-model="m.af" class="select st-input-sm ap-feat" title="基准零件 a 上的特征面">
              <option value="">请选择…</option>
              <option v-for="f in featList(m.a, typesFor(m, 'a'))" :key="f.i" :value="Number(f.i)">{{ featLabel(f) }}</option>
            </select>
            <label class="dim">b 特征</label>
            <select v-model="m.bf" class="select st-input-sm ap-feat" title="被移动零件 b 上的特征面">
              <option value="">请选择…</option>
              <option v-for="f in featList(m.b, typesFor(m, 'b'))" :key="f.i" :value="Number(f.i)">{{ featLabel(f) }}</option>
            </select>
            <span v-if="!featsOf(m.a).length || !featsOf(m.b).length" class="st-pill">先「保存并检查」以提取零件特征</span>
          </div>
        </div>
      </div>
      <p class="st-note">配合方向：以 a 为基准移动/旋转 b。例：<code>{{ itemName(mates[0]?.a || '') }}</code> 对齐 <code>{{ itemName(mates[0]?.b || '') }}</code> 的 Z 轴；面级配合需先在零件上「保存并检查」提取圆柱/平面特征，再选择两侧特征面。</p>
      <div class="st-actions">
        <button class="btn btn-primary" :disabled="!!busy || !mates.length" @click="doApplyMates">
          <Icon :name="busy === 'mates' ? 'refresh' : 'link'" :size="14" :class="{ spin: busy === 'mates' }" />应用配合
        </button>
        <button class="btn" :disabled="!mates.length" @click="clearMates">清空配合</button>
      </div>
    </div>

    <div class="st-sec">
      <h4><Icon name="bolt" :size="15" />爆炸视图</h4>
      <div class="st-row">
        <div class="st-field ap-factor"><label>爆炸系数（-1 ~ 5）</label><input v-model="explode.factor" class="input" type="number" step="0.1" min="-1" max="5" /></div>
        <button class="btn" :disabled="!!busy || !items.length" @click="doExplode">
          <Icon :name="busy === 'explode' ? 'refresh' : 'bolt'" :size="14" :class="{ spin: busy === 'explode' }" />按质心向外爆炸并保存
        </button>
      </div>
      <p class="st-note">爆炸会直接改写并保存各零件的位置坐标，可再次用「应用配合」或手动把坐标改回。</p>
    </div>
  </div>
</template>

<style scoped>
.ap-add { display: flex; gap: 8px; align-items: center; margin-bottom: 10px; }
.ap-add .select { flex: 1; min-width: 0; }
.ap-item { padding: 9px 11px; }
.ap-head { display: flex; align-items: center; gap: 6px; }
.ap-head .grow { flex: 1; }
.ap-name { width: 160px; flex: 0 1 160px; font-weight: 600; }
.ap-vis { display: inline-flex; align-items: center; gap: 4px; font-size: 12px; color: var(--text-2); cursor: pointer; white-space: nowrap; }
.ap-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(86px, 1fr)); gap: 6px; margin-top: 8px; }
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
</style>
