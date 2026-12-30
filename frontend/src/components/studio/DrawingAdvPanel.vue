<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api, downloadWithName, fmtNum } from '../../api'
import { tr } from '../../i18n'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import { useStudio, errText } from './ctx'
import { useBlobUrl } from './craftUtil'

const ctx = useStudio()
const loading = ref(false)
const building = ref(false)
const error = ref('')
const views = ref<Array<{ key: string; name: string }>>([])
const scales = ref<any[]>([])
const ranges = ref<Record<string, [number, number]> | null>(null)
const secMode = ref<'frac' | 'pos'>('frac')
const spec = reactive<any>({
  title: '', doc_no: '', material: '', designer: '', company: '', date: '', projection: 'first',
  notes: [], views: ['front', 'top', 'right', 'iso'], section: { enabled: true, axis: 'x', frac: 0.5, pos: null, normal: null },
  detail: false, holes_table: false, bom: [], gdt: [], bom_title: '',
})
const notesText = ref('')
const built = ref<any>(null)
const svgUrl = useBlobUrl()
const builtVersion = ref<number>(ctx.version.value)

function applySpec(s: any) {
  if (!s) return
  for (const k of ['title', 'doc_no', 'material', 'designer', 'company', 'date', 'projection', 'views', 'detail', 'holes_table', 'bom', 'gdt', 'bom_title']) {
    if (s[k] !== undefined) spec[k] = JSON.parse(JSON.stringify(s[k]))
  }
  const sec = s.section || {}
  const pv = sec.pos === null || sec.pos === undefined || sec.pos === '' ? null : Number(sec.pos)
  spec.section = {
    enabled: sec.enabled !== undefined ? !!sec.enabled : true,
    axis: ['x', 'y', 'z'].includes(String(sec.axis || '').toLowerCase()) ? String(sec.axis).toLowerCase() : 'x',
    frac: Number.isFinite(Number(sec.frac)) ? Number(sec.frac ?? 0.5) : 0.5,
    pos: pv !== null && Number.isFinite(pv) ? pv : null,
    normal: Array.isArray(sec.normal) && sec.normal.length === 3 ? sec.normal.map((x: any) => Number(x)) : null,
  }
  secMode.value = spec.section.pos !== null ? 'pos' : 'frac'
  spec.views = Array.isArray(s.views) && s.views.length ? [...s.views] : ['front', 'top', 'right', 'iso']
  spec.bom = Array.isArray(s.bom) ? JSON.parse(JSON.stringify(s.bom)) : []
  spec.gdt = Array.isArray(s.gdt) ? JSON.parse(JSON.stringify(s.gdt)) : []
  notesText.value = (s.notes || []).join('\n')
}

const secRange = computed<[number, number] | null>(() => {
  const r = ranges.value?.[spec.section.axis]
  return Array.isArray(r) && r.length === 2 ? (r as [number, number]) : null
})
const secStep = computed(() => {
  const r = secRange.value
  const len = r ? Math.abs(r[1] - r[0]) : 1
  return Math.max(0.01, Math.round((Math.max(len, 1) / 200) * 100) / 100)
})
function setSecMode(m: 'frac' | 'pos') {
  if (m === secMode.value) return
  if (m === 'pos') {
    const r = secRange.value
    const cur = Number(spec.section.pos)
    if (r && (spec.section.pos === null || !Number.isFinite(cur) || cur < Math.min(r[0], r[1]) || cur > Math.max(r[0], r[1]))) {
      spec.section.pos = Math.round((r[0] + (r[1] - r[0]) * Number(spec.section.frac ?? 0.5)) * 100) / 100
    }
  }
  secMode.value = m
}
watch(() => spec.section.axis, (ax) => {
  if (secMode.value !== 'pos') return
  const r = ranges.value?.[ax]
  if (!Array.isArray(r) || r.length !== 2) return
  const cur = Number(spec.section.pos)
  if (spec.section.pos === null || !Number.isFinite(cur) || cur < Math.min(r[0], r[1]) || cur > Math.max(r[0], r[1])) {
    spec.section.pos = Math.round(((r[0] + r[1]) / 2) * 100) / 100
  }
})

function payloadSpec() {
  const sp: any = {
    ...JSON.parse(JSON.stringify(spec)),
    notes: notesText.value.split('\n').map((x) => x.trim()).filter(Boolean),
    projection: spec.projection === 'third' ? 'third' : 'first',
  }
  if (sp.section) {
    if (secMode.value === 'frac') sp.section.pos = null
    else {
      const p = Number(sp.section.pos)
      sp.section.pos = sp.section.pos === null || sp.section.pos === '' || !Number.isFinite(p) ? null : p
    }
    if (!Array.isArray(sp.section.normal) || sp.section.normal.length !== 3) sp.section.normal = null
  }
  return sp
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const r = await api.get<any>(`/api/projects/${ctx.pid.value}/drawing-adv?version=${ctx.version.value}`)
    views.value = r.views || []
    scales.value = r.scales || []
    ranges.value = r.ranges || null
    applySpec(r.spec || r.default)
  } catch (e) {
    error.value = errText(e, tr('高级工程图配置加载失败', 'Failed to load advanced drawing settings'))
  } finally {
    loading.value = false
  }
}

function viewLabel(v: { key: string; name: string }) {
  const first = spec.projection !== 'third'
  if (v.key === 'front') return tr('主视图', 'Front')
  if (v.key === 'top') return tr('俯视图', 'Top')
  if (v.key === 'right') return first ? tr('左视图', 'Left') : tr('右视图', 'Right')
  if (v.key === 'iso') return tr('轴测图', 'Isometric')
  return v.name
}

const importingBom = ref(false)
async function importBomFromAssembly() {
  if (importingBom.value) return
  importingBom.value = true
  try {
    const r = await api.get<any>(`/api/projects/${ctx.pid.value}/assembly`)
    const rows = Array.isArray(r.bom) ? r.bom : []
    if (!rows.length) {
      toast(tr('装配为空或没有可见零件，请先在装配面板添加零件并填写图号/材料', 'Assembly is empty or has no visible parts. Add parts and fill in Part No. / Material in the Assembly panel first.'), 'info', 4500)
      return
    }
    spec.bom = rows.map((b: any, i: number) => ({
      no: b.no ?? i + 1,
      part_no: b.part_no || '',
      name: b.name || '',
      qty: Number(b.qty) || 1,
      material: b.material || '',
      mass_g: b.unit_mass_g ?? b.mass_g ?? '',
      remark: [b.part_no ? `图号 ${b.part_no}` : '', b.supplier || '', b.note || ''].filter(Boolean).join('；'),
    }))
    toast(tr(`已从装配导入 ${spec.bom.length} 行 BOM，点击「生成高级工程图」后输出到第 3 页`, `Imported ${spec.bom.length} BOM line(s) from assembly; click "Generate advanced drawing" to output page 3`), 'ok', 4500)
  } catch (e) {
    toast(errText(e, tr('导入装配 BOM 失败', 'Failed to import assembly BOM')), 'error', 5500)
  } finally {
    importingBom.value = false
  }
}

function clearBom() {
  spec.bom = []
}

function toggleView(k: string) {
  const i = spec.views.indexOf(k)
  if (i >= 0) { if (spec.views.length > 1) spec.views.splice(i, 1) } else spec.views.push(k)
}

async function build() {
  if (building.value) return
  if (!spec.views.length) { toast(tr('请至少保留一个视图', 'Keep at least one view'), 'info'); return }
  building.value = true
  error.value = ''
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/drawing-adv`, { spec: payloadSpec(), version: ctx.version.value || null })
    built.value = r
    builtVersion.value = r.version
    if (r.ranges) ranges.value = r.ranges
    if (r.section && typeof r.section.pos === 'number') {
      if (secMode.value === 'pos') spec.section.pos = Math.round(r.section.pos * 100) / 100
    }
    svgUrl.setText(r.svg || '', 'image/svg+xml')
    const nPages = r.pages?.length ?? 1
    toast(tr(`高级工程图已生成：${nPages} 张图纸，${r.edge_count} 条投影边`, `Advanced drawing generated: ${nPages} sheet(s), ${r.edge_count} projected edge(s)`), 'ok')
  } catch (e) {
    error.value = errText(e, tr('高级工程图生成失败', 'Failed to generate advanced drawing'))
  } finally {
    building.value = false
  }
}

function dlSvg() {
  if (!built.value) return
  downloadWithName(built.value.svg_url.replace(/\/preview\/([^/]+)\.svg$/, '.svg?download=1&version=' + builtVersion.value), 'drawing-adv.svg')
    .catch((e) => toast(errText(e, tr('下载失败', 'Download failed')), 'error'))
}
function dlDxf() {
  if (!built.value) return
  downloadWithName(built.value.dxf_url, 'drawing-adv.dxf').catch((e) => toast(errText(e, tr('下载失败', 'Download failed')), 'error'))
}
function dlPdf() {
  if (!built.value || !built.value.pdf_url) return
  downloadWithName(built.value.pdf_url, 'drawing-adv.pdf').catch((e) => toast(errText(e, tr('下载失败', 'Download failed')), 'error'))
}

const pages = computed(() => built.value?.pages || [])
const title = computed(() => built.value?.title || null)
const projTxt = computed(() => (spec.projection === 'third' ? tr('第三角投影', 'Third-angle projection') : tr('第一角投影', 'First-angle projection')))
const sectionSummary = computed(() => {
  const s = built.value?.section
  if (!s) return ''
  const label = s.plane_label || s.plane || s.axis
  const pos = fmtNum(s.pos, 2)
  const area = fmtNum(s.area, 2)
  const loops = (s.loops || []).length
  const closedZh = s.closed ? '闭合' : '开放'
  const closedEn = s.closed ? 'Closed' : 'Open'
  return tr(
    `剖视：${label} · 位置 ${pos} mm · 剖面面积 ${area} mm² · ${closedZh}轮廓 ${loops} 个`,
    `Section: ${label} · position ${pos} mm · area ${area} mm² · ${closedEn} contour${loops === 1 ? '' : 's'}: ${loops}`,
  )
})
const detailSummary = computed(() => {
  const d = built.value?.detail
  if (!d) return tr('未启用', 'Disabled')
  const center = (d.center || []).map((v: number) => fmtNum(v, 1)).join(', ')
  return tr(`已启用（中心 ${center}，倍率 ${d.scale}×）`, `Enabled (center ${center}, scale ${d.scale}×)`)
})

watch(() => [ctx.pid.value, ctx.version.value], () => { built.value = null; svgUrl.clear(); load() })
onMounted(load)
</script>

<template>
  <div class="st-sec">
    <div class="st-note" style="margin-bottom: 8px">
      <b>{{ tr('高级工程图', 'Advanced drawing') }}</b>{{ tr('：UG 制图式 3D→2D 多页工程图 —— 三视图 + 等轴测、精确轮廓剖视图（A—A，含 45° 剖面线，可按比例或按坐标 mm 定位）、标题栏、图框、技术要求、局部放大、孔表、形位公差与明细栏（BOM），可输出 SVG / DXF / PDF。', ': UG-style 3D→2D multi-sheet engineering drawings — three orthographic views + isometric, accurate contour section view (A—A, with 45° hatching, positioned by ratio or by mm coordinate), title block, drawing border, technical notes, detail view, hole table, geometric tolerances and bill of materials (BOM). Exports SVG / DXF / PDF.') }}
    </div>
    <div v-if="error" class="st-err">{{ error }}</div>

    <div class="st-form">
      <label class="st-field"><span>{{ tr('图名', 'Title') }}</span><input class="input" v-model="spec.title" :placeholder="tr('默认项目名', 'Default: project name')" /></label>
      <label class="st-field"><span>{{ tr('图号', 'Drawing No.') }}</span><input class="input" v-model="spec.doc_no" :placeholder="tr('例如 OWL-001', 'e.g. OWL-001')" /></label>
      <label class="st-field"><span>{{ tr('材料', 'Material') }}</span><input class="input" v-model="spec.material" :placeholder="tr('例如 PLA / 6061-T6', 'e.g. PLA / 6061-T6')" /></label>
      <label class="st-field"><span>{{ tr('设计', 'Designer') }}</span><input class="input" v-model="spec.designer" /></label>
      <label class="st-field"><span>{{ tr('单位 / 公司', 'Company') }}</span><input class="input" v-model="spec.company" /></label>
      <label class="st-field"><span>{{ tr('日期', 'Date') }}</span><input class="input" type="date" v-model="spec.date" /></label>
      <label class="st-field">
        <span>{{ tr('投影法', 'Projection') }}</span>
        <select class="select" v-model="spec.projection">
          <option value="first">{{ tr('第一角（国标 GB）', 'First angle (GB)') }}</option>
          <option value="third">{{ tr('第三角（ISO-E / 美标）', 'Third angle (ISO-E / ASME)') }}</option>
        </select>
      </label>
      <label class="st-field"><span>{{ tr('明细栏标题', 'BOM title') }}</span><input class="input" v-model="spec.bom_title" :placeholder="tr('默认 明细栏', 'Default: BOM')" /></label>
      <label class="st-field wide">
        <span>{{ tr('视图（至少选 1 个）', 'Views (select at least 1)') }}</span>
        <div class="st-row" style="flex-wrap: wrap; gap: 6px">
          <label v-for="v in views" :key="v.key" class="st-row" style="gap: 4px; font-size: 12.5px; padding: 3px 8px; border: 1px solid var(--border); border-radius: 8px; cursor: pointer">
            <input type="checkbox" :checked="spec.views.includes(v.key)" @change="toggleView(v.key)" /> {{ viewLabel(v) }}
          </label>
        </div>
      </label>
      <label class="st-field wide">
        <span>{{ tr('剖视图', 'Section view') }}</span>
        <div class="st-row" style="flex-wrap: wrap; gap: 10px; align-items: center">
          <label class="st-row" style="gap: 5px"><input type="checkbox" v-model="spec.section.enabled" /> {{ tr('启用剖视（A—A）', 'Enable section (A—A)') }}</label>
          <select class="select st-input-sm" v-model="spec.section.axis" :disabled="!spec.section.enabled">
            <option value="x">{{ tr('沿 X 轴剖切（YZ 平面）', 'Section along X axis (YZ plane)') }}</option>
            <option value="y">{{ tr('沿 Y 轴剖切（XZ 平面）', 'Section along Y axis (XZ plane)') }}</option>
            <option value="z">{{ tr('沿 Z 轴剖切（XY 平面）', 'Section along Z axis (XY plane)') }}</option>
          </select>
          <select class="select st-input-sm" :value="secMode" :disabled="!spec.section.enabled" @change="setSecMode(($event.target as HTMLSelectElement).value as 'frac' | 'pos')">
            <option value="frac">{{ tr('按比例定位', 'Position by ratio') }}</option>
            <option value="pos">{{ tr('按坐标 mm 定位', 'Position by mm coordinate') }}</option>
          </select>
          <template v-if="secMode === 'frac'">
            <span class="dim">{{ tr('位置', 'Position') }} {{ fmtNum(spec.section.frac, 2) }}</span>
            <input type="range" min="0.15" max="0.85" step="0.05" v-model.number="spec.section.frac" :disabled="!spec.section.enabled" />
          </template>
          <template v-else>
            <span class="dim">{{ spec.section.axis.toUpperCase() }} =</span>
            <input
              class="input st-input-sm mono tnum"
              style="width: 96px"
              type="number"
              :min="secRange ? secRange[0] : undefined"
              :max="secRange ? secRange[1] : undefined"
              :step="secStep"
              v-model.number="spec.section.pos"
              :disabled="!spec.section.enabled || !secRange"
            />
            <span class="dim">mm</span>
            <input
              v-if="secRange"
              type="range"
              :min="secRange[0]"
              :max="secRange[1]"
              :step="secStep"
              v-model.number="spec.section.pos"
              :disabled="!spec.section.enabled"
            />
            <span v-if="secRange" class="dim mono tnum">{{ fmtNum(secRange[0], 1) }} ~ {{ fmtNum(secRange[1], 1) }} mm</span>
            <span v-else class="dim">{{ tr('生成一次后可按模型坐标定位', 'Generate once to position by model coordinates') }}</span>
          </template>
        </div>
      </label>
      <label class="st-field" style="justify-content: flex-end">
        <span>{{ tr('附加内容', 'Extras') }}</span>
        <span class="st-row" style="gap: 10px">
          <label class="st-row" style="gap: 4px"><input type="checkbox" v-model="spec.detail" /> {{ tr('局部放大', 'Detail view') }}</label>
          <label class="st-row" style="gap: 4px"><input type="checkbox" v-model="spec.holes_table" /> {{ tr('孔表', 'Hole table') }}</label>
        </span>
      </label>
      <label class="st-field wide">
        <span>{{ tr('技术要求（每行一条）', 'Technical notes (one per line)') }}</span>
        <textarea class="textarea" rows="3" v-model="notesText" :placeholder="tr('1. 未注圆角 R1\n2. 未注公差按 GB/T 1804-m', '1. Unspecified fillets R1\n2. Unspecified tolerances per GB/T 1804-m')"></textarea>
      </label>
    </div>
    <div class="st-actions">
      <button class="btn btn-primary btn-sm" :disabled="building || loading" @click="build">
        <Icon name="doc" :size="14" /> {{ building ? tr('生成中…', 'Generating…') : tr('生成高级工程图', 'Generate advanced drawing') }}
      </button>
      <button class="btn btn-sm" :disabled="importingBom" :title="tr('读取本项目装配体的明细表（图号/名称/数量/材料/单重）并填入 BOM', 'Read this project\'s assembly BOM (Part No./Name/Qty/Material/Unit mass) into the drawing BOM')" @click="importBomFromAssembly">
        <Icon :name="importingBom ? 'refresh' : 'package'" :size="14" :class="{ spin: importingBom }" /> {{ tr('从装配导入 BOM', 'Import BOM from assembly') }}
      </button>
      <button v-if="spec.bom.length" class="btn btn-sm btn-ghost" @click="clearBom">{{ tr(`清空 BOM（${spec.bom.length}）`, `Clear BOM (${spec.bom.length})`) }}</button>
      <button class="btn btn-sm btn-ghost" :disabled="loading" @click="load">{{ tr('重新载入已保存配置', 'Reload saved settings') }}</button>
      <span class="dim">{{ tr('基于当前版本', 'Based on current version') }} v{{ ctx.version.value }} · {{ projTxt }}</span>
    </div>

    <div v-if="spec.bom.length" class="st-table-wrap" style="margin-top: 8px">
      <table class="st-table">
        <thead><tr><th>{{ tr('序号', 'No.') }}</th><th>{{ tr('图号', 'Part No.') }}</th><th>{{ tr('名称', 'Name') }}</th><th>{{ tr('数量', 'Qty') }}</th><th>{{ tr('材料', 'Material') }}</th><th>{{ tr('单重 (g)', 'Unit mass (g)') }}</th></tr></thead>
        <tbody>
          <tr v-for="(b, i) in spec.bom" :key="i">
            <td>{{ b.no ?? i + 1 }}</td><td class="mono">{{ b.part_no || '—' }}</td><td>{{ b.name }}</td>
            <td class="mono">{{ b.qty }}</td><td>{{ b.material || '—' }}</td><td class="mono">{{ b.mass_g !== '' && b.mass_g != null ? fmtNum(b.mass_g, 2) : '—' }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <template v-if="built">
      <div class="st-row" style="margin-top: 10px; gap: 6px; flex-wrap: wrap">
        <span class="st-pill brand">v{{ built.version }}</span>
        <span class="st-pill">{{ tr(`${pages.length} 张图纸`, `${pages.length} sheet${pages.length === 1 ? '' : 's'}`) }}</span>
        <span class="st-pill">{{ tr(`${built.edge_count} 条投影边`, `${built.edge_count} projected edge${built.edge_count === 1 ? '' : 's'}`) }}</span>
        <span v-if="built.edge_count === 0" class="st-pill warn">{{ tr('未识别到实体边（请检查当前版本模型）', 'No solid edges detected (check the model for the current version)') }}</span>
        <span class="grow" />
        <button class="btn btn-sm" @click="dlSvg"><Icon name="download" :size="14" /> {{ tr('下载 SVG', 'Download SVG') }}</button>
        <button class="btn btn-sm" @click="dlDxf"><Icon name="download" :size="14" /> {{ tr('下载 DXF', 'Download DXF') }}</button>
        <button class="btn btn-sm" :disabled="!built.pdf_url" :title="tr('由 DXF 矢量渲染的 PDF 工程图（A3 横向，可多页）', 'PDF drawing rendered from DXF vectors (A3 landscape, multi-page)')" @click="dlPdf"><Icon name="download" :size="14" /> {{ tr('下载 PDF', 'Download PDF') }}</button>
      </div>

      <div class="st-card" style="margin-top: 8px; background: #fff; padding: 8px; overflow: auto; max-height: 520px">
        <img v-if="svgUrl.url.value" :src="svgUrl.url.value" :alt="tr('高级工程图预览', 'Advanced drawing preview')" style="max-width: 100%; display: block; margin: 0 auto" />
      </div>

      <div v-if="title" class="st-kv" style="margin-top: 10px">
        <div><span>{{ tr('图名', 'Title') }}</span><b>{{ title.title }}</b></div>
        <div><span>{{ tr('图号', 'Drawing No.') }}</span><b>{{ title.doc_no || '—' }}</b></div>
        <div><span>{{ tr('材料', 'Material') }}</span><b>{{ title.material || '—' }}</b></div>
        <div><span>{{ tr('设计 / 单位', 'Designer / Company') }}</span><b>{{ title.designer || '—' }} / {{ title.company || '—' }}</b></div>
        <div><span>{{ tr('日期', 'Date') }}</span><b>{{ title.date || '—' }}</b></div>
        <div><span>{{ tr('投影法', 'Projection') }}</span><b>{{ title.projection }}</b></div>
        <div><span>{{ tr('比例', 'Scale') }}</span><b>{{ title.scale }}</b></div>
        <div><span>{{ tr('估算重量', 'Est. weight') }}</span><b>{{ fmtNum(title.weight_g, 1) }} g</b></div>
        <div><span>{{ tr('体积', 'Volume') }}</span><b>{{ fmtNum(title.volume_cm3, 2) }} cm³</b></div>
      </div>

      <template v-if="built.holes?.length">
        <h4 style="margin: 14px 0 6px; font-size: 12.5px; color: var(--text-2); font-weight: 600">{{ tr(`孔表（${built.holes.length}）`, `Hole table (${built.holes.length})`) }}</h4>
        <div class="st-table-wrap">
          <table class="st-table">
            <thead><tr><th>{{ tr('序号', 'No.') }}</th><th>{{ tr('直径', 'Diameter') }}</th><th>{{ tr('类型', 'Type') }}</th><th>{{ tr('轴向', 'Axis') }}</th><th>{{ tr('数量', 'Qty') }}</th><th>{{ tr('规格', 'Spec') }}</th></tr></thead>
            <tbody>
              <tr v-for="h in built.holes" :key="h.no">
                <td>{{ h.no }}</td>
                <td>{{ fmtNum(h.d, 2) }} mm</td>
                <td>{{ h.through ? tr('通孔', 'Through') : tr('盲孔', 'Blind') }}</td>
                <td>{{ h.axis }}</td>
                <td>{{ h.count }}</td>
                <td style="white-space: normal">{{ h.spec }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>

      <template v-if="built.gdt?.length">
        <h4 style="margin: 14px 0 6px; font-size: 12.5px; color: var(--text-2); font-weight: 600">{{ tr(`形位公差（${built.gdt.length}）`, `Geometric tolerances (${built.gdt.length})`) }}</h4>
        <div class="st-table-wrap">
          <table class="st-table">
            <thead><tr><th>{{ tr('要素', 'Feature') }}</th><th>{{ tr('符号', 'Symbol') }}</th><th>{{ tr('公差值', 'Tolerance') }}</th><th>{{ tr('基准', 'Datum') }}</th></tr></thead>
            <tbody>
              <tr v-for="(g, i) in built.gdt" :key="i">
                <td>{{ g.feature }}</td><td>{{ g.symbol }}</td><td>{{ g.tol }}</td><td>{{ g.datum || '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>

      <template v-if="built.bom?.length">
        <h4 style="margin: 14px 0 6px; font-size: 12.5px; color: var(--text-2); font-weight: 600">{{ tr(`明细栏 BOM（${built.bom.length}）`, `BOM (${built.bom.length})`) }}</h4>
        <div class="st-table-wrap">
          <table class="st-table">
            <thead><tr><th>{{ tr('序号', 'No.') }}</th><th>{{ tr('名称', 'Name') }}</th><th>{{ tr('数量', 'Qty') }}</th><th>{{ tr('材料 / 规格', 'Material / Spec') }}</th></tr></thead>
            <tbody>
              <tr v-for="(b, i) in built.bom" :key="i">
                <td>{{ b.no ?? i + 1 }}</td>
                <td>{{ b.name ?? b.title ?? '' }}</td>
                <td>{{ b.qty ?? b.count ?? 1 }}</td>
                <td style="white-space: normal">{{ b.material || b.spec || b.note || '' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>

      <div v-if="built.section_error" class="st-note" style="margin-top: 8px; border-color: rgba(245, 158, 11, 0.5)">
        <b>{{ tr('剖视图未生成', 'Section view not generated') }}</b>{{ tr('：', ': ') }}{{ built.section_error }}{{ tr('（可调整剖切位置或轴向后重新生成）', ' (adjust the section position or axis and regenerate)') }}
      </div>
      <div v-if="built.section" class="dim" style="margin-top: 8px; font-size: 12px">
        {{ sectionSummary }} · {{ tr('局部放大：', 'Detail view: ') }}{{ detailSummary }}
      </div>
      <div v-if="built.title?.notes?.length" class="st-note" style="margin-top: 8px">
        <b>{{ tr('技术要求', 'Technical notes') }}</b>
        <div v-for="(n, i) in built.title.notes" :key="i">{{ n }}</div>
      </div>
    </template>
    <div v-else-if="!loading" class="st-empty">{{ tr('调整参数后点击「生成高级工程图」', 'Adjust the settings, then click "Generate advanced drawing"') }}</div>
  </div>
</template>
