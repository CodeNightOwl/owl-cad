<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api, downloadWithName, fmtNum } from '../../api'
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
    error.value = errText(e, '高级工程图配置加载失败')
  } finally {
    loading.value = false
  }
}

function toggleView(k: string) {
  const i = spec.views.indexOf(k)
  if (i >= 0) { if (spec.views.length > 1) spec.views.splice(i, 1) } else spec.views.push(k)
}

async function build() {
  if (building.value) return
  if (!spec.views.length) { toast('请至少保留一个视图', 'info'); return }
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
    toast(`高级工程图已生成：${r.pages?.length ?? 1} 张图纸，${r.edge_count} 条投影边`, 'ok')
  } catch (e) {
    error.value = errText(e, '高级工程图生成失败')
  } finally {
    building.value = false
  }
}

function dlSvg() {
  if (!built.value) return
  downloadWithName(built.value.svg_url.replace(/\/preview\/([^/]+)\.svg$/, '.svg?download=1&version=' + builtVersion.value), 'drawing-adv.svg')
    .catch((e) => toast(errText(e, '下载失败'), 'error'))
}
function dlDxf() {
  if (!built.value) return
  downloadWithName(built.value.dxf_url, 'drawing-adv.dxf').catch((e) => toast(errText(e, '下载失败'), 'error'))
}
function dlPdf() {
  if (!built.value || !built.value.pdf_url) return
  downloadWithName(built.value.pdf_url, 'drawing-adv.pdf').catch((e) => toast(errText(e, '下载失败'), 'error'))
}

const pages = computed(() => built.value?.pages || [])
const title = computed(() => built.value?.title || null)
const projTxt = computed(() => (spec.projection === 'third' ? '第三角投影' : '第一角投影'))

watch(() => [ctx.pid.value, ctx.version.value], () => { built.value = null; svgUrl.clear(); load() })
onMounted(load)
</script>

<template>
  <div class="st-sec">
    <div class="st-note" style="margin-bottom: 8px">
      <b>高级工程图</b>：UG 制图式 3D→2D 多页工程图 —— 三视图 + 等轴测、精确轮廓剖视图（A—A，含 45° 剖面线，可按比例或按坐标 mm 定位）、标题栏、图框、技术要求、局部放大、孔表、形位公差与明细栏（BOM），可输出 SVG / DXF / PDF。
    </div>
    <div v-if="error" class="st-err">{{ error }}</div>

    <div class="st-form">
      <label class="st-field"><span>图名</span><input class="input" v-model="spec.title" placeholder="默认项目名" /></label>
      <label class="st-field"><span>图号</span><input class="input" v-model="spec.doc_no" placeholder="例如 OWL-001" /></label>
      <label class="st-field"><span>材料</span><input class="input" v-model="spec.material" placeholder="例如 PLA / 6061-T6" /></label>
      <label class="st-field"><span>设计</span><input class="input" v-model="spec.designer" /></label>
      <label class="st-field"><span>单位 / 公司</span><input class="input" v-model="spec.company" /></label>
      <label class="st-field"><span>日期</span><input class="input" type="date" v-model="spec.date" /></label>
      <label class="st-field">
        <span>投影法</span>
        <select class="select" v-model="spec.projection">
          <option value="first">第一角（国标 GB）</option>
          <option value="third">第三角（ISO-E / 美标）</option>
        </select>
      </label>
      <label class="st-field"><span>明细栏标题</span><input class="input" v-model="spec.bom_title" placeholder="默认 明细栏" /></label>
      <label class="st-field wide">
        <span>视图（至少选 1 个）</span>
        <div class="st-row" style="flex-wrap: wrap; gap: 6px">
          <label v-for="v in views" :key="v.key" class="st-row" style="gap: 4px; font-size: 12.5px; padding: 3px 8px; border: 1px solid var(--border); border-radius: 8px; cursor: pointer">
            <input type="checkbox" :checked="spec.views.includes(v.key)" @change="toggleView(v.key)" /> {{ v.name }}
          </label>
        </div>
      </label>
      <label class="st-field wide">
        <span>剖视图</span>
        <div class="st-row" style="flex-wrap: wrap; gap: 10px; align-items: center">
          <label class="st-row" style="gap: 5px"><input type="checkbox" v-model="spec.section.enabled" /> 启用剖视（A—A）</label>
          <select class="select st-input-sm" v-model="spec.section.axis" :disabled="!spec.section.enabled">
            <option value="x">沿 X 轴剖切（YZ 平面）</option>
            <option value="y">沿 Y 轴剖切（XZ 平面）</option>
            <option value="z">沿 Z 轴剖切（XY 平面）</option>
          </select>
          <select class="select st-input-sm" :value="secMode" :disabled="!spec.section.enabled" @change="setSecMode(($event.target as HTMLSelectElement).value as 'frac' | 'pos')">
            <option value="frac">按比例定位</option>
            <option value="pos">按坐标 mm 定位</option>
          </select>
          <template v-if="secMode === 'frac'">
            <span class="dim">位置 {{ fmtNum(spec.section.frac, 2) }}</span>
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
            <span v-else class="dim">生成一次后可按模型坐标定位</span>
          </template>
        </div>
      </label>
      <label class="st-field" style="justify-content: flex-end">
        <span>附加内容</span>
        <span class="st-row" style="gap: 10px">
          <label class="st-row" style="gap: 4px"><input type="checkbox" v-model="spec.detail" /> 局部放大</label>
          <label class="st-row" style="gap: 4px"><input type="checkbox" v-model="spec.holes_table" /> 孔表</label>
        </span>
      </label>
      <label class="st-field wide">
        <span>技术要求（每行一条）</span>
        <textarea class="textarea" rows="3" v-model="notesText" placeholder="1. 未注圆角 R1&#10;2. 未注公差按 GB/T 1804-m"></textarea>
      </label>
    </div>
    <div class="st-actions">
      <button class="btn btn-primary btn-sm" :disabled="building || loading" @click="build">
        <Icon name="doc" :size="14" /> {{ building ? '生成中…' : '生成高级工程图' }}
      </button>
      <button class="btn btn-sm btn-ghost" :disabled="loading" @click="load">重新载入已保存配置</button>
      <span class="dim">基于当前版本 v{{ ctx.version.value }} · {{ projTxt }}</span>
    </div>

    <template v-if="built">
      <div class="st-row" style="margin-top: 10px; gap: 6px; flex-wrap: wrap">
        <span class="st-pill brand">v{{ built.version }}</span>
        <span class="st-pill">{{ pages.length }} 张图纸</span>
        <span class="st-pill">{{ built.edge_count }} 条投影边</span>
        <span v-if="built.edge_count === 0" class="st-pill warn">未识别到实体边（请检查当前版本模型）</span>
        <span class="grow" />
        <button class="btn btn-sm" @click="dlSvg"><Icon name="download" :size="14" /> 下载 SVG</button>
        <button class="btn btn-sm" @click="dlDxf"><Icon name="download" :size="14" /> 下载 DXF</button>
        <button class="btn btn-sm" :disabled="!built.pdf_url" title="由 DXF 矢量渲染的 PDF 工程图（A3 横向，可多页）" @click="dlPdf"><Icon name="download" :size="14" /> 下载 PDF</button>
      </div>

      <div class="st-card" style="margin-top: 8px; background: #fff; padding: 8px; overflow: auto; max-height: 520px">
        <img v-if="svgUrl.url.value" :src="svgUrl.url.value" alt="高级工程图预览" style="max-width: 100%; display: block; margin: 0 auto" />
      </div>

      <div v-if="title" class="st-kv" style="margin-top: 10px">
        <div><span>图名</span><b>{{ title.title }}</b></div>
        <div><span>图号</span><b>{{ title.doc_no || '—' }}</b></div>
        <div><span>材料</span><b>{{ title.material || '—' }}</b></div>
        <div><span>设计 / 单位</span><b>{{ title.designer || '—' }} / {{ title.company || '—' }}</b></div>
        <div><span>日期</span><b>{{ title.date || '—' }}</b></div>
        <div><span>投影法</span><b>{{ title.projection }}</b></div>
        <div><span>比例</span><b>{{ title.scale }}</b></div>
        <div><span>估算重量</span><b>{{ fmtNum(title.weight_g, 1) }} g</b></div>
        <div><span>体积</span><b>{{ fmtNum(title.volume_cm3, 2) }} cm³</b></div>
      </div>

      <template v-if="built.holes?.length">
        <h4 style="margin: 14px 0 6px; font-size: 12.5px; color: var(--text-2); font-weight: 600">孔表（{{ built.holes.length }}）</h4>
        <div class="st-table-wrap">
          <table class="st-table">
            <thead><tr><th>序号</th><th>直径</th><th>类型</th><th>轴向</th><th>数量</th><th>规格</th></tr></thead>
            <tbody>
              <tr v-for="h in built.holes" :key="h.no">
                <td>{{ h.no }}</td>
                <td>{{ fmtNum(h.d, 2) }} mm</td>
                <td>{{ h.through ? '通孔' : '盲孔' }}</td>
                <td>{{ h.axis }}</td>
                <td>{{ h.count }}</td>
                <td style="white-space: normal">{{ h.spec }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>

      <template v-if="built.gdt?.length">
        <h4 style="margin: 14px 0 6px; font-size: 12.5px; color: var(--text-2); font-weight: 600">形位公差（{{ built.gdt.length }}）</h4>
        <div class="st-table-wrap">
          <table class="st-table">
            <thead><tr><th>要素</th><th>符号</th><th>公差值</th><th>基准</th></tr></thead>
            <tbody>
              <tr v-for="(g, i) in built.gdt" :key="i">
                <td>{{ g.feature }}</td><td>{{ g.symbol }}</td><td>{{ g.tol }}</td><td>{{ g.datum || '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>

      <template v-if="built.bom?.length">
        <h4 style="margin: 14px 0 6px; font-size: 12.5px; color: var(--text-2); font-weight: 600">明细栏 BOM（{{ built.bom.length }}）</h4>
        <div class="st-table-wrap">
          <table class="st-table">
            <thead><tr><th>序号</th><th>名称</th><th>数量</th><th>材料 / 规格</th></tr></thead>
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
        <b>剖视图未生成</b>：{{ built.section_error }}（可调整剖切位置或轴向后重新生成）
      </div>
      <div v-if="built.section" class="dim" style="margin-top: 8px; font-size: 12px">
        剖视：{{ built.section.plane_label || built.section.plane || built.section.axis }} · 位置 {{ fmtNum(built.section.pos, 2) }} mm · 剖面面积 {{ fmtNum(built.section.area, 2) }} mm² · {{ built.section.closed ? '闭合' : '开放' }}轮廓 {{ (built.section.loops || []).length }} 个
        · 局部放大：{{ built.detail ? `已启用（中心 ${(built.detail.center || []).map((v: number) => fmtNum(v, 1)).join(', ')}，倍率 ${built.detail.scale}×）` : '未启用' }}
      </div>
      <div v-if="built.title?.notes?.length" class="st-note" style="margin-top: 8px">
        <b>技术要求</b>
        <div v-for="(n, i) in built.title.notes" :key="i">{{ n }}</div>
      </div>
    </template>
    <div v-else-if="!loading" class="st-empty">调整参数后点击「生成高级工程图」</div>
  </div>
</template>
