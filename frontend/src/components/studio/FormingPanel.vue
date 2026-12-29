<script setup lang="ts">
import { onMounted, reactive, ref, watch } from 'vue'
import { api, downloadWithName, fmtNum } from '../../api'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import { useStudio, errText } from './ctx'
import { useBlobUrl } from './craftUtil'

const ctx = useStudio()
const MATS = [
  { v: 'spcc', t: 'SPCC 冷轧钢板' }, { v: 'sgcc', t: 'SGCC 镀锌板' }, { v: 'secc', t: 'SECC 电镀锌板' },
  { v: 'al5052', t: 'AL5052 铝板' }, { v: 'al6061', t: 'AL6061 铝板' }, { v: 'sus304', t: 'SUS304 不锈钢' }, { v: 'sus301', t: 'SUS301 不锈钢' },
]
const THREADS = ['M2.5', 'M3', 'M4', 'M5', 'M6', 'M8', 'M10']
const SCREWS = ['M2', 'M2.5', 'M3', 'M4', 'M5', 'M6', 'M8', 'M10']

const thickness = ref(1.5)
const material = ref('spcc')
const bendR = ref<number | null>(null)

interface Slot { length: number | null; width: number | null; count: number; bridge: number | null; edge: number | null }
interface Pem { thread: string; type: 'nut' | 'stud'; hole_d: number | null; sheet_t: number | null; edge: number | null; pitch: number | null }
interface Csk { screw: string; kind: 'csink' | 'cbore'; sheet_t: number | null; head_d: number | null; angle: number | null }
interface Relief { kind: 'round' | 'rect'; t: number | null; r: number | null }
interface Hem { kind: 'closed' | 'teardrop' | 'open'; t: number | null; r: number | null; hem_len: number | null }

const louvers = ref<Slot[]>([])
const bridges = ref<Slot[]>([])
const pem = ref<Pem[]>([])
const csk = ref<Csk[]>([])
const reliefs = ref<Relief[]>([])
const hems = ref<Hem[]>([])

const loading = ref(false)
const error = ref('')
const res = ref<any>(null)

function num(v: any): number | null {
  if (v === null || v === undefined || v === '') return null
  const n = Number(v)
  return Number.isFinite(n) ? n : null
}
function compact(o: Record<string, any>) {
  const out: Record<string, any> = {}
  for (const [k, v] of Object.entries(o)) {
    if (v !== null && v !== undefined && v !== '') out[k] = v
  }
  return out
}

function addSlot(list: Slot[]) { list.push({ length: 20, width: 5, count: 4, bridge: null, edge: null }) }
function addPem() { pem.value.push({ thread: 'M3', type: 'nut', hole_d: null, sheet_t: null, edge: null, pitch: null }) }
function addCsk() { csk.value.push({ screw: 'M4', kind: 'csink', sheet_t: null, head_d: null, angle: null }) }
function addRelief() { reliefs.value.push({ kind: 'round', t: null, r: null }) }
function addHem() { hems.value.push({ kind: 'closed', t: null, r: null, hem_len: 10 }) }

function buildPayload() {
  return {
    thickness: Number(thickness.value) || 1.5,
    material: material.value,
    bend_r: num(bendR.value),
    louvers: louvers.value.map((r) => compact({ length: num(r.length), width: num(r.width), count: num(r.count), bridge: num(r.bridge), edge: num(r.edge) })),
    bridges: bridges.value.map((r) => compact({ length: num(r.length), width: num(r.width), count: num(r.count), bridge: num(r.bridge), edge: num(r.edge) })),
    pem: pem.value.map((r) => compact({ thread: r.thread, type: r.type, hole_d: num(r.hole_d), sheet_t: num(r.sheet_t), edge: num(r.edge), pitch: num(r.pitch) })),
    countersinks: csk.value.map((r) => compact({ screw: r.screw, kind: r.kind, sheet_t: num(r.sheet_t), head_d: num(r.head_d), angle: num(r.angle) })),
    reliefs: reliefs.value.map((r) => compact({ kind: r.kind, t: num(r.t), r: num(r.r) })),
    hems: hems.value.map((r) => compact({ kind: r.kind, t: num(r.t), r: num(r.r), hem_len: num(r.hem_len) })),
  }
}

async function calc() {
  if (loading.value) return
  loading.value = true
  error.value = ''
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/sheet/forming-calc`, buildPayload())
    res.value = r
    const s = r.summary || {}
    toast(`成形校核完成：${s.total ?? 0} 项结构，${s.warnings ?? 0} 条提醒`, s.warnings ? 'info' : 'ok')
  } catch (e) {
    error.value = errText(e, '成形校核失败')
  } finally {
    loading.value = false
  }
}

// ── 展开图 ──
const uLoading = ref(false)
const uError = ref('')
const unf = ref<any>(null)
const uSvg = useBlobUrl()
const useFormTable = ref(true)

async function runUnfold() {
  if (uLoading.value) return
  uLoading.value = true
  uError.value = ''
  try {
    const table = useFormTable.value
      ? compact({ thickness: Number(thickness.value) || 1.5, material: material.value, bend_r: num(bendR.value) })
      : null
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/sheet/unfold`, { table })
    unf.value = r
    uSvg.setText(r.svg || '', 'image/svg+xml')
    toast(`展开完成：毛坯 ${fmtNum(r.unfold?.blank_w, 1)} × ${fmtNum(r.unfold?.blank_h, 1)} mm`, r.unfold?.warnings?.length ? 'info' : 'ok')
  } catch (e) {
    uError.value = errText(e, '展开失败')
  } finally {
    uLoading.value = false
  }
}

function dlUnfoldDxf() {
  downloadWithName(`/api/projects/${ctx.pid.value}/sheet/unfold.dxf?download=1`, 'unfold.dxf').catch((e) => toast(errText(e, '下载失败'), 'error'))
}
function dlUnfoldSvg() {
  downloadWithName(`/api/projects/${ctx.pid.value}/sheet/unfold.svg?download=1`, 'unfold.svg').catch((e) => toast(errText(e, '下载失败'), 'error'))
}

const sections = ref({ louver: true, bridge: false, pem: true, csk: true, relief: true, hem: true })
watch(() => ctx.pid.value, () => { res.value = null; unf.value = null; uSvg.clear() })
onMounted(() => {
  // 默认示例：一个百叶窗、一个压铆螺母、一个沉头孔，方便一键体验
  addSlot(louvers.value)
  addPem()
  addCsk()
})
</script>

<template>
  <div class="st-sec">
    <div class="st-note" style="margin-bottom: 8px">
      <b>钣金成形校核</b>：百叶窗、冲桥、压铆螺母/螺柱、沉头孔/沉孔、折弯释放槽与包边（压死边/水滴边/开边）的最小板厚、边距、节距与展开余量校核；并可按折弯表生成展开图 SVG / DXF。
    </div>

    <div class="st-form">
      <label class="st-field"><span>板厚 t (mm)</span><input class="input" type="number" min="0.3" step="0.1" v-model.number="thickness" /></label>
      <label class="st-field">
        <span>材料</span>
        <select class="select" v-model="material"><option v-for="m in MATS" :key="m.v" :value="m.v">{{ m.t }}</option></select>
      </label>
      <label class="st-field"><span>折弯内 R (mm，留空自动)</span><input class="input" type="number" min="0.1" step="0.1" v-model.number="bendR" placeholder="自动" /></label>
    </div>

    <!-- 百叶窗 -->
    <div class="st-card" style="margin-top: 10px">
      <div class="st-row"><b>百叶窗（louvers）</b><span class="grow" /><button class="btn btn-sm btn-ghost" @click="addSlot(louvers)"><Icon name="plus" :size="13" /> 添加</button></div>
      <div v-if="!louvers.length" class="dim" style="font-size: 12px; margin-top: 4px">未添加</div>
      <div v-for="(r, i) in louvers" :key="i" class="st-row" style="gap: 6px; flex-wrap: wrap; margin-top: 6px; align-items: center">
        <span class="dim" style="width: 18px">#{{ i + 1 }}</span>
        <label class="st-row" style="gap: 3px; font-size: 11.5px">长<input class="input st-input-sm" style="width: 62px" type="number" v-model.number="r.length" /></label>
        <label class="st-row" style="gap: 3px; font-size: 11.5px">宽<input class="input st-input-sm" style="width: 56px" type="number" v-model.number="r.width" /></label>
        <label class="st-row" style="gap: 3px; font-size: 11.5px">数量<input class="input st-input-sm" style="width: 50px" type="number" min="1" v-model.number="r.count" /></label>
        <label class="st-row" style="gap: 3px; font-size: 11.5px">肋宽<input class="input st-input-sm" style="width: 56px" type="number" placeholder="自动" v-model.number="r.bridge" /></label>
        <label class="st-row" style="gap: 3px; font-size: 11.5px">端距<input class="input st-input-sm" style="width: 56px" type="number" placeholder="自动" v-model.number="r.edge" /></label>
        <button class="btn btn-sm btn-ghost btn-icon" title="删除" @click="louvers.splice(i, 1)"><Icon name="trash" :size="13" /></button>
      </div>
    </div>

    <!-- 冲桥 -->
    <div class="st-card" style="margin-top: 8px">
      <div class="st-row"><b>冲桥（bridges）</b><span class="grow" /><button class="btn btn-sm btn-ghost" @click="addSlot(bridges)"><Icon name="plus" :size="13" /> 添加</button></div>
      <div v-if="!bridges.length" class="dim" style="font-size: 12px; margin-top: 4px">未添加</div>
      <div v-for="(r, i) in bridges" :key="i" class="st-row" style="gap: 6px; flex-wrap: wrap; margin-top: 6px; align-items: center">
        <span class="dim" style="width: 18px">#{{ i + 1 }}</span>
        <label class="st-row" style="gap: 3px; font-size: 11.5px">长<input class="input st-input-sm" style="width: 62px" type="number" v-model.number="r.length" /></label>
        <label class="st-row" style="gap: 3px; font-size: 11.5px">宽<input class="input st-input-sm" style="width: 56px" type="number" v-model.number="r.width" /></label>
        <label class="st-row" style="gap: 3px; font-size: 11.5px">数量<input class="input st-input-sm" style="width: 50px" type="number" min="1" v-model.number="r.count" /></label>
        <label class="st-row" style="gap: 3px; font-size: 11.5px">肋宽<input class="input st-input-sm" style="width: 56px" type="number" placeholder="自动" v-model.number="r.bridge" /></label>
        <label class="st-row" style="gap: 3px; font-size: 11.5px">端距<input class="input st-input-sm" style="width: 56px" type="number" placeholder="自动" v-model.number="r.edge" /></label>
        <button class="btn btn-sm btn-ghost btn-icon" title="删除" @click="bridges.splice(i, 1)"><Icon name="trash" :size="13" /></button>
      </div>
    </div>

    <!-- 压铆 -->
    <div class="st-card" style="margin-top: 8px">
      <div class="st-row"><b>压铆螺母 / 螺柱（PEM）</b><span class="grow" /><button class="btn btn-sm btn-ghost" @click="addPem"><Icon name="plus" :size="13" /> 添加</button></div>
      <div v-if="!pem.length" class="dim" style="font-size: 12px; margin-top: 4px">未添加</div>
      <div v-for="(r, i) in pem" :key="i" class="st-row" style="gap: 6px; flex-wrap: wrap; margin-top: 6px; align-items: center">
        <span class="dim" style="width: 18px">#{{ i + 1 }}</span>
        <select class="select st-input-sm" style="width: 70px" v-model="r.thread"><option v-for="t in THREADS" :key="t" :value="t">{{ t }}</option></select>
        <select class="select st-input-sm" style="width: 76px" v-model="r.type"><option value="nut">螺母</option><option value="stud">螺柱</option></select>
        <label class="st-row" style="gap: 3px; font-size: 11.5px">孔径<input class="input st-input-sm" style="width: 56px" type="number" step="0.1" placeholder="推荐" v-model.number="r.hole_d" /></label>
        <label class="st-row" style="gap: 3px; font-size: 11.5px">局部板厚<input class="input st-input-sm" style="width: 56px" type="number" step="0.1" placeholder="t" v-model.number="r.sheet_t" /></label>
        <label class="st-row" style="gap: 3px; font-size: 11.5px">孔边距<input class="input st-input-sm" style="width: 56px" type="number" step="0.5" placeholder="—" v-model.number="r.edge" /></label>
        <label class="st-row" style="gap: 3px; font-size: 11.5px">孔间距<input class="input st-input-sm" style="width: 56px" type="number" step="0.5" placeholder="—" v-model.number="r.pitch" /></label>
        <button class="btn btn-sm btn-ghost btn-icon" title="删除" @click="pem.splice(i, 1)"><Icon name="trash" :size="13" /></button>
      </div>
    </div>

    <!-- 沉孔 -->
    <div class="st-card" style="margin-top: 8px">
      <div class="st-row"><b>沉头 / 沉孔（countersinks）</b><span class="grow" /><button class="btn btn-sm btn-ghost" @click="addCsk"><Icon name="plus" :size="13" /> 添加</button></div>
      <div v-if="!csk.length" class="dim" style="font-size: 12px; margin-top: 4px">未添加</div>
      <div v-for="(r, i) in csk" :key="i" class="st-row" style="gap: 6px; flex-wrap: wrap; margin-top: 6px; align-items: center">
        <span class="dim" style="width: 18px">#{{ i + 1 }}</span>
        <select class="select st-input-sm" style="width: 70px" v-model="r.screw"><option v-for="t in SCREWS" :key="t" :value="t">{{ t }}</option></select>
        <select class="select st-input-sm" style="width: 92px" v-model="r.kind"><option value="csink">沉头（锥形）</option><option value="cbore">沉孔（圆柱）</option></select>
        <label class="st-row" style="gap: 3px; font-size: 11.5px">局部板厚<input class="input st-input-sm" style="width: 56px" type="number" step="0.1" placeholder="t" v-model.number="r.sheet_t" /></label>
        <label class="st-row" style="gap: 3px; font-size: 11.5px">头径<input class="input st-input-sm" style="width: 56px" type="number" step="0.1" placeholder="推荐" v-model.number="r.head_d" /></label>
        <label class="st-row" style="gap: 3px; font-size: 11.5px">锥角<input class="input st-input-sm" style="width: 56px" type="number" step="5" placeholder="90" v-model.number="r.angle" /></label>
        <button class="btn btn-sm btn-ghost btn-icon" title="删除" @click="csk.splice(i, 1)"><Icon name="trash" :size="13" /></button>
      </div>
    </div>

    <!-- 释放槽 -->
    <div class="st-card" style="margin-top: 8px">
      <div class="st-row"><b>折弯释放槽（reliefs）</b><span class="grow" /><button class="btn btn-sm btn-ghost" @click="addRelief"><Icon name="plus" :size="13" /> 添加</button></div>
      <div v-if="!reliefs.length" class="dim" style="font-size: 12px; margin-top: 4px">未添加</div>
      <div v-for="(r, i) in reliefs" :key="i" class="st-row" style="gap: 6px; flex-wrap: wrap; margin-top: 6px; align-items: center">
        <span class="dim" style="width: 18px">#{{ i + 1 }}</span>
        <select class="select st-input-sm" style="width: 92px" v-model="r.kind"><option value="round">圆头槽</option><option value="rect">矩形槽</option></select>
        <label class="st-row" style="gap: 3px; font-size: 11.5px">板厚<input class="input st-input-sm" style="width: 56px" type="number" step="0.1" placeholder="t" v-model.number="r.t" /></label>
        <label class="st-row" style="gap: 3px; font-size: 11.5px">内 R<input class="input st-input-sm" style="width: 56px" type="number" step="0.1" placeholder="R" v-model.number="r.r" /></label>
        <button class="btn btn-sm btn-ghost btn-icon" title="删除" @click="reliefs.splice(i, 1)"><Icon name="trash" :size="13" /></button>
      </div>
    </div>

    <!-- 包边 -->
    <div class="st-card" style="margin-top: 8px">
      <div class="st-row"><b>包边 / 压死边（hems）</b><span class="grow" /><button class="btn btn-sm btn-ghost" @click="addHem"><Icon name="plus" :size="13" /> 添加</button></div>
      <div v-if="!hems.length" class="dim" style="font-size: 12px; margin-top: 4px">未添加</div>
      <div v-for="(r, i) in hems" :key="i" class="st-row" style="gap: 6px; flex-wrap: wrap; margin-top: 6px; align-items: center">
        <span class="dim" style="width: 18px">#{{ i + 1 }}</span>
        <select class="select st-input-sm" style="width: 104px" v-model="r.kind"><option value="closed">压死边（180°）</option><option value="teardrop">水滴边</option><option value="open">开式包边</option></select>
        <label class="st-row" style="gap: 3px; font-size: 11.5px">板厚<input class="input st-input-sm" style="width: 56px" type="number" step="0.1" placeholder="t" v-model.number="r.t" /></label>
        <label class="st-row" style="gap: 3px; font-size: 11.5px">内 R<input class="input st-input-sm" style="width: 56px" type="number" step="0.1" placeholder="自动" v-model.number="r.r" /></label>
        <label class="st-row" style="gap: 3px; font-size: 11.5px">包边长度<input class="input st-input-sm" style="width: 64px" type="number" step="0.5" v-model.number="r.hem_len" /></label>
        <button class="btn btn-sm btn-ghost btn-icon" title="删除" @click="hems.splice(i, 1)"><Icon name="trash" :size="13" /></button>
      </div>
    </div>

    <div class="st-actions" style="margin-top: 10px">
      <button class="btn btn-primary btn-sm" :disabled="loading" @click="calc">
        <Icon name="archive" :size="14" /> {{ loading ? '校核中…' : '开始成形校核' }}
      </button>
      <button class="btn btn-sm" @click="sections.louver = sections.bridge = sections.pem = sections.csk = sections.relief = sections.hem = true">展开全部结果</button>
    </div>
    <div v-if="error" class="st-err">{{ error }}</div>

    <template v-if="res">
      <div class="st-row" style="margin-top: 8px; gap: 6px; flex-wrap: wrap">
        <span class="st-pill brand">t = {{ res.thickness }} mm</span>
        <span class="st-pill">{{ res.material?.toUpperCase?.() || res.material }}</span>
        <span class="st-pill">折弯内 R {{ res.bend_r }} mm</span>
        <span class="st-pill" :class="res.summary?.warnings ? 'warn' : 'ok'">{{ res.summary?.total ?? 0 }} 项结构 / {{ res.summary?.warnings ?? 0 }} 条提醒</span>
      </div>

      <template v-if="res.louvers?.length">
        <h4 style="margin: 12px 0 6px; font-size: 12.5px; color: var(--text-2); font-weight: 600">百叶窗</h4>
        <div class="st-table-wrap">
          <table class="st-table">
            <thead><tr><th>#</th><th>长×宽</th><th>数量</th><th>节距</th><th>总长 / 总跨</th><th>翻边高度范围</th><th>展开切口≈</th><th>结果</th></tr></thead>
            <tbody>
              <tr v-for="r in res.louvers" :key="r.index">
                <td>{{ r.index }}</td><td>{{ r.length }} × {{ r.width }}</td><td>{{ r.count }}</td><td>{{ r.pitch }}</td>
                <td>{{ r.total_len }} / {{ r.span }}</td><td>{{ (r.height_range || []).join(' ~ ') }}</td><td>{{ r.cut_length_est }}</td>
                <td><span class="st-pill" :class="r.ok ? 'ok' : 'err'">{{ r.ok ? '通过' : '提醒' }}</span><div v-for="(w, k) in r.warnings" :key="k" style="font-size: 11.5px; color: var(--err, #dc2626); margin-top: 2px; white-space: normal">{{ w }}</div></td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>

      <template v-if="res.bridges?.length">
        <h4 style="margin: 12px 0 6px; font-size: 12.5px; color: var(--text-2); font-weight: 600">冲桥</h4>
        <div class="st-table-wrap">
          <table class="st-table">
            <thead><tr><th>#</th><th>长×宽</th><th>数量</th><th>节距</th><th>总长 / 总跨</th><th>桥高范围</th><th>结果</th></tr></thead>
            <tbody>
              <tr v-for="r in res.bridges" :key="r.index">
                <td>{{ r.index }}</td><td>{{ r.length }} × {{ r.width }}</td><td>{{ r.count }}</td><td>{{ r.pitch }}</td>
                <td>{{ r.total_len }} / {{ r.span }}</td><td>{{ (r.height_range || []).join(' ~ ') }}</td>
                <td><span class="st-pill" :class="r.ok ? 'ok' : 'err'">{{ r.ok ? '通过' : '提醒' }}</span><div v-for="(w, k) in r.warnings" :key="k" style="font-size: 11.5px; color: var(--err, #dc2626); margin-top: 2px; white-space: normal">{{ w }}</div></td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>

      <template v-if="res.pem?.length">
        <h4 style="margin: 12px 0 6px; font-size: 12.5px; color: var(--text-2); font-weight: 600">压铆螺母 / 螺柱</h4>
        <div class="st-table-wrap">
          <table class="st-table">
            <thead><tr><th>#</th><th>规格</th><th>类型</th><th>孔径 / 推荐</th><th>板厚 / 最小</th><th>最小边距 / 间距</th><th>结果</th></tr></thead>
            <tbody>
              <tr v-for="r in res.pem" :key="r.index">
                <td>{{ r.index }}</td><td>{{ r.thread }}</td><td>{{ r.type === 'stud' ? '螺柱' : '螺母' }}</td>
                <td>{{ r.hole_d ?? '—' }} / {{ r.rec_hole_d ?? '—' }}</td><td>{{ r.sheet_t ?? '—' }} / {{ r.min_t ?? '—' }}</td>
                <td>{{ r.min_edge ?? '—' }} / {{ r.min_pitch ?? '—' }}</td>
                <td><span class="st-pill" :class="r.ok ? 'ok' : 'err'">{{ r.ok ? '通过' : '提醒' }}</span><div v-for="(w, k) in r.warnings" :key="k" style="font-size: 11.5px; color: var(--err, #dc2626); margin-top: 2px; white-space: normal">{{ w }}</div></td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>

      <template v-if="res.countersinks?.length">
        <h4 style="margin: 12px 0 6px; font-size: 12.5px; color: var(--text-2); font-weight: 600">沉头 / 沉孔</h4>
        <div class="st-table-wrap">
          <table class="st-table">
            <thead><tr><th>#</th><th>螺钉</th><th>类型</th><th>通孔</th><th>头径 / 沉孔径</th><th>深度</th><th>剩余板厚</th><th>结果</th></tr></thead>
            <tbody>
              <tr v-for="r in res.countersinks" :key="r.index">
                <td>{{ r.index }}</td><td>{{ r.screw }}</td><td>{{ r.kind === 'cbore' ? '沉孔' : '沉头' }}</td>
                <td>{{ r.hole_d ?? '—' }}</td><td>{{ r.head_d ?? r.cbore_d ?? '—' }}{{ r.angle ? ' / ' + r.angle + '°' : '' }}</td>
                <td>{{ r.depth ?? '—' }}</td><td>{{ r.remaining ?? '—' }} / {{ r.sheet_t ?? '—' }}</td>
                <td><span class="st-pill" :class="r.ok ? 'ok' : 'err'">{{ r.ok ? '通过' : '提醒' }}</span><div v-for="(w, k) in r.warnings" :key="k" style="font-size: 11.5px; color: var(--err, #dc2626); margin-top: 2px; white-space: normal">{{ w }}</div></td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>

      <template v-if="res.reliefs?.length">
        <h4 style="margin: 12px 0 6px; font-size: 12.5px; color: var(--text-2); font-weight: 600">折弯释放槽</h4>
        <div class="st-table-wrap">
          <table class="st-table">
            <thead><tr><th>#</th><th>类型</th><th>板厚</th><th>内 R</th><th>建议槽宽</th><th>建议槽深</th><th>圆角</th><th>结果</th></tr></thead>
            <tbody>
              <tr v-for="r in res.reliefs" :key="r.index">
                <td>{{ r.index }}</td><td>{{ r.kind === 'rect' ? '矩形槽' : '圆头槽' }}</td><td>{{ r.t }}</td><td>{{ r.r }}</td>
                <td>{{ r.width }}</td><td>{{ r.depth }}</td><td>{{ r.radius }}</td>
                <td><span class="st-pill" :class="r.ok ? 'ok' : 'err'">{{ r.ok ? '通过' : '提醒' }}</span><div v-for="(w, k) in r.warnings" :key="k" style="font-size: 11.5px; color: var(--err, #dc2626); margin-top: 2px; white-space: normal">{{ w }}</div></td>
              </tr>
            </tbody>
          </table>
        </div>
        <div class="dim" style="font-size: 11.5px; margin-top: 4px">{{ res.reliefs[0]?.note }}</div>
      </template>

      <template v-if="res.hems?.length">
        <h4 style="margin: 12px 0 6px; font-size: 12.5px; color: var(--text-2); font-weight: 600">包边 / 压死边</h4>
        <div class="st-table-wrap">
          <table class="st-table">
            <thead><tr><th>#</th><th>类型</th><th>板厚 / R</th><th>包边长度</th><th>扣除量</th><th>展开增加 / 弧长 BA</th><th>结果</th></tr></thead>
            <tbody>
              <tr v-for="r in res.hems" :key="r.index">
                <td>{{ r.index }}</td><td>{{ r.kind === 'closed' ? '压死边' : r.kind === 'teardrop' ? '水滴边' : '开式包边' }}</td>
                <td>{{ r.t }} / {{ r.r }}</td><td>{{ r.hem_len }}</td><td>{{ r.allowance }}</td>
                <td>{{ r.flat_len }}{{ r.arc_ba != null ? ' / ' + r.arc_ba : '' }}</td>
                <td><span class="st-pill" :class="r.ok ? 'ok' : 'err'">{{ r.ok ? '通过' : '提醒' }}</span><div v-for="(w, k) in r.warnings" :key="k" style="font-size: 11.5px; color: var(--err, #dc2626); margin-top: 2px; white-space: normal">{{ w }}</div></td>
              </tr>
            </tbody>
          </table>
        </div>
        <div class="dim" style="font-size: 11.5px; margin-top: 4px">{{ res.hems[0]?.note }}</div>
      </template>

      <div v-if="res.warnings?.length" class="st-card" style="margin-top: 10px; border-color: #f59e0b">
        <b style="font-size: 12.5px">全部提醒（{{ res.warnings.length }}）</b>
        <ul style="margin: 6px 0 0; padding-left: 18px; font-size: 12.5px; line-height: 1.7">
          <li v-for="(w, i) in res.warnings" :key="i">{{ w }}</li>
        </ul>
      </div>
    </template>

    <!-- 展开图 -->
    <div class="st-card" style="margin-top: 14px">
      <b>展开图（按折弯表）</b>
      <div class="st-row" style="margin-top: 6px; gap: 10px; flex-wrap: wrap; align-items: center">
        <label class="st-row" style="gap: 5px; font-size: 12.5px"><input type="radio" :value="true" v-model="useFormTable" /> 使用上方板厚 / 材料 / 折弯 R</label>
        <label class="st-row" style="gap: 5px; font-size: 12.5px"><input type="radio" :value="false" v-model="useFormTable" /> 使用项目已保存的钣金折弯表</label>
      </div>
      <div class="st-actions">
        <button class="btn btn-primary btn-sm" :disabled="uLoading" @click="runUnfold">
          <Icon name="grid" :size="14" /> {{ uLoading ? '展开中…' : '生成展开图' }}
        </button>
        <button class="btn btn-sm" @click="dlUnfoldDxf"><Icon name="download" :size="14" /> 下载项目展开 DXF</button>
        <button class="btn btn-sm btn-ghost" @click="dlUnfoldSvg"><Icon name="download" :size="14" /> 下载项目展开 SVG</button>
      </div>
      <div v-if="uError" class="st-err">{{ uError }}</div>
      <template v-if="unf">
        <div class="st-kv" style="margin-top: 8px">
          <div><span>材料 / 板厚</span><b>{{ unf.unfold?.material }} / {{ unf.unfold?.thickness }} mm</b></div>
          <div><span>毛坯尺寸</span><b>{{ fmtNum(unf.unfold?.blank_w, 1) }} × {{ fmtNum(unf.unfold?.blank_h, 1) }} mm</b></div>
          <div><span>折弯线</span><b>{{ unf.unfold?.lines?.length ?? 0 }} 条</b></div>
          <div><span>K 因子</span><b>{{ unf.table?.k_factor ?? '—' }}</b></div>
          <div><span>折弯内 R</span><b>{{ unf.table?.bend_r ?? '—' }}</b></div>
        </div>
        <div v-if="unf.unfold?.lines?.length" class="st-table-wrap" style="margin-top: 6px">
          <table class="st-table">
            <thead><tr><th>折弯名</th><th>位置 (mm)</th><th>方向</th><th>角度</th><th>内 R</th><th>BA</th></tr></thead>
            <tbody>
              <tr v-for="(l, i) in unf.unfold.lines" :key="i">
                <td>{{ l.name }}</td><td>{{ fmtNum(l.pos, 2) }}</td><td>{{ l.dir === 'down' ? '向下折' : '向上折' }}</td>
                <td>{{ l.angle }}°</td><td>{{ l.r }}</td><td>{{ fmtNum(l.ba, 3) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-if="unf.unfold?.warnings?.length" class="st-card" style="margin-top: 8px; border-color: #f59e0b">
          <ul style="margin: 0; padding-left: 18px; font-size: 12.5px; line-height: 1.7"><li v-for="(w, i) in unf.unfold.warnings" :key="i">{{ w }}</li></ul>
        </div>
        <div v-if="uSvg.url.value" class="st-card" style="margin-top: 8px; background: #fff; padding: 8px; overflow: auto; max-height: 340px">
          <img :src="uSvg.url.value" alt="钣金展开图" style="max-width: 100%; display: block; margin: 0 auto" />
        </div>
        <div v-if="unf.unfold?.note" class="dim" style="font-size: 11.5px; margin-top: 6px">{{ unf.unfold.note }}</div>
      </template>
    </div>
  </div>
</template>
