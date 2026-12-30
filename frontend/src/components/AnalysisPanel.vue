<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import {
  api,
  ApiError,
  copyText,
  downloadWithName,
  fmtNum,
  saveTextFile,
  type AnalysisResp,
  type DocResp,
  type VersionInfo,
} from '../api'
import { mdToHtml } from '../md'
import { tr } from '../i18n'
import { toast } from '../toast'
import Icon from './Icon.vue'

const props = defineProps<{ pid: string; version: number; versions: VersionInfo[]; projectName?: string }>()

const loading = ref(true)
const err = ref('')
const data = ref<AnalysisResp | null>(null)
const material = ref('')
const process = ref('')
const infill = ref(25)
const batch = ref(1000)

const docBusy = ref<'' | 'review' | 'process'>('')
const doc = ref<(DocResp & { title: string }) | null>(null)
const docOpen = ref(false)
const docKind = ref<'review' | 'process'>('review')
const dlBusy = ref('')

async function load(pushSelectors = false) {
  loading.value = true
  err.value = ''
  try {
    const qs = new URLSearchParams()
    qs.set('version', String(props.version))
    qs.set('infill', String(infill.value))
    qs.set('batch', String(batch.value))
    if (material.value) qs.set('material', material.value)
    if (process.value) qs.set('process', process.value)
    const res = await api.get<AnalysisResp>(`/api/projects/${props.pid}/analysis?${qs.toString()}`)
    data.value = res
    if (pushSelectors || !material.value) material.value = res.estimate.material.key
    if (pushSelectors || !process.value) process.value = res.estimate.process.key
    if (!pushSelectors) {
      infill.value = res.estimate.infill
      batch.value = Number(res.estimate.cost.batch || batch.value || 1000)
    }
  } catch (e) {
    err.value = e instanceof ApiError ? e.message : tr('加载分析数据失败', 'Failed to load analysis data')
  } finally {
    loading.value = false
  }
}

onMounted(() => load(true))
watch(
  () => [props.pid, props.version],
  () => {
    material.value = ''
    process.value = ''
    infill.value = 25
    batch.value = 1000
    load(true)
  },
)

const matGroups = computed(() => {
  const gs: Array<{ name: string; items: NonNullable<typeof data.value>['materials'] }> = []
  for (const m of data.value?.materials || []) {
    let g = gs.find((x) => x.name === m.group)
    if (!g) {
      g = { name: m.group, items: [] }
      gs.push(g)
    }
    g.items.push(m)
  }
  return gs
})

const curMat = computed(() => data.value?.materials.find((m) => m.key === material.value) || data.value?.estimate.material || null)
const curProc = computed(() => data.value?.processes.find((p) => p.key === process.value) || data.value?.estimate.process || null)
const showInfill = computed(() => ['fdm', 'sla'].includes(process.value))
const showBatch = computed(() => process.value === 'injection')

function onMaterialChange() {
  const m = data.value?.materials.find((x) => x.key === material.value)
  if (m && !m.processes.includes(process.value)) {
    process.value = m.processes[0] || process.value
  }
  load(true)
}
function onProcessChange() {
  const p = curProc.value
  const m = curMat.value
  if (p && m && !m.processes.includes(p.key)) {
    const alt = (data.value?.materials || []).find((x) => x.processes.includes(p.key))
    if (alt) material.value = alt.key
  }
  load(true)
}

const scoreColor = computed(() => {
  const s = data.value?.score ?? 0
  if (s >= 85) return 'var(--ok)'
  if (s >= 65) return 'var(--warn)'
  return 'var(--err)'
})
const RING_C = 2 * Math.PI * 27

function money(v: unknown): string {
  const n = Number(v)
  if (!Number.isFinite(n)) return '—'
  return n >= 1000 ? n.toLocaleString('zh-CN', { maximumFractionDigits: 0 }) : n.toFixed(2)
}
function fmtDuration(min: number): string {
  if (!min) return '—'
  if (min < 60) return fmtNum(min, 1) + tr(' 分钟', ' min')
  const h = Math.floor(min / 60)
  const m = Math.round(min - h * 60)
  return m ? tr(`${h} 小时 ${m} 分`, `${h} h ${m} min`) : tr(`${h} 小时`, `${h} h`)
}

const extraRows = computed(() => {
  const ex = data.value?.estimate.extra || {}
  const out: Array<{ k: string; label: string; val: string }> = []
  const add = (k: string, label: string, val: unknown, unit = '') => {
    if (val === undefined || val === null || val === '') return
    out.push({ k, label, val: fmtNum(Number(val), 2) + unit })
  }
  add('filament_g', tr('耗材用量', 'Filament used'), ex.filament_g, ' g')
  add('filament_m', tr('耗材长度', 'Filament length'), ex.filament_m, ' m')
  if (ex.stock_mass_g !== undefined) add('stock_mass_g', tr('毛坯质量', 'Stock mass'), ex.stock_mass_g, ' g')
  if (ex.removed_ratio !== undefined) {
    const r = Number(ex.removed_ratio)
    if (Number.isFinite(r)) out.push({ k: 'removed_ratio', label: tr('材料去除率', 'Material removal rate'), val: Math.round(r * 100) + '%' })
  }
  add('thickness', tr('板厚', 'Sheet thickness'), ex.thickness, ' mm')
  add('mass_g', tr('估算质量', 'Est. mass'), ex.mass_g, ' g')
  add('cycle_s', tr('成型周期', 'Cycle time'), ex.cycle_s, ' s')
  return out
})

const verInfo = computed(() => props.versions.find((v) => v.version === props.version) || null)

// 报价单沿用当前选择的材料 / 工艺 / 填充 / 批量
const quoteQs = computed(() => {
  const qs = new URLSearchParams()
  if (material.value) qs.set('material', material.value)
  if (process.value) qs.set('process', process.value)
  qs.set('infill', String(infill.value))
  qs.set('batch', String(batch.value))
  return qs.toString()
})
function quoteUrl(base: string | null | undefined): string {
  return base ? `${base}?${quoteQs.value}` : ''
}

function baseName(ext: string): string {
  const n = (props.projectName || 'model').replace(/[\\/:*?"<>|]+/g, '_').slice(0, 40)
  return `${n}-v${props.version}${ext}`
}

async function dl(key: string, url: string | null | undefined, fallback: string) {
  if (!url || dlBusy.value) return
  dlBusy.value = key
  try {
    const name = await downloadWithName(url, fallback)
    toast(tr('已下载 ', 'Downloaded ') + name, 'ok')
  } catch (e) {
    toast(e instanceof ApiError ? e.message : tr('下载失败', 'Download failed'), 'error')
  } finally {
    dlBusy.value = ''
  }
}

async function ask(kind: 'review' | 'process') {
  if (docBusy.value) return
  docBusy.value = kind
  try {
    const res = await api.post<DocResp>(`/api/projects/${props.pid}/${kind === 'review' ? 'review' : 'process-doc'}`, {
      version: props.version,
      material: material.value,
      process: process.value,
      infill: infill.value,
      batch: batch.value,
    })
    docKind.value = kind
    doc.value = { ...res, title: (kind === 'review' ? tr('DFM 审图报告', 'DFM Review Report') : tr('生产工艺文档', 'Manufacturing Process Document')) + ` · v${res.version}` }
    docOpen.value = true
  } catch (e) {
    toast(e instanceof ApiError ? e.message : tr('生成报告失败', 'Failed to generate report'), 'error')
  } finally {
    docBusy.value = ''
  }
}

function docHtml(): string {
  return doc.value ? mdToHtml(doc.value.markdown) : ''
}
async function copyDoc() {
  if (!doc.value) return
  const ok = await copyText(doc.value.markdown)
  toast(ok ? tr('已复制 Markdown', 'Markdown copied') : tr('复制失败，请手动选择文本', 'Copy failed, please select the text manually'), ok ? 'ok' : 'error')
}
function saveDoc() {
  if (!doc.value) return
  const n = (props.projectName || 'report').replace(/[\\/:*?"<>|]+/g, '_')
  const tag = docKind.value === 'review' ? 'review' : 'process'
  saveTextFile(doc.value.markdown, `${n}-v${doc.value.version}-${tag}.md`, 'text/markdown;charset=utf-8')
}
function docMeta(): string {
  if (!doc.value) return ''
  const d = new Date()
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
}

const LV_TEXT = computed<Record<string, string>>(() => ({ error: tr('严重', 'Error'), warn: tr('警告', 'Warning'), info: tr('提示', 'Info'), ok: tr('通过', 'Pass') }))
const LV_ICON: Record<string, string> = { error: 'close', warn: 'warn', info: 'info', ok: 'check' }
</script>

<template>
  <div class="ap">
    <div v-if="loading && !data" class="ap-state"><span class="pulse-dot" /> <span>{{ tr('正在进行网格 / 成本 / DFM 分析…', 'Running mesh / cost / DFM analysis…') }}</span></div>
    <div v-else-if="err && !data" class="ap-state err">
      <Icon name="warn" :size="20" />
      <span>{{ err }}</span>
      <button class="btn btn-sm" @click="load(true)"><Icon name="refresh" :size="14" /> {{ tr('重试', 'Retry') }}</button>
    </div>

    <template v-else-if="data">
      <!-- 评分头 -->
      <div class="score-card card glow-frame">
        <div class="ring-wrap">
          <svg viewBox="0 0 64 64" width="72" height="72" class="ring">
            <circle cx="32" cy="32" r="27" fill="none" stroke="rgba(148,163,184,0.18)" stroke-width="5" />
            <circle
              cx="32" cy="32" r="27" fill="none"
              :stroke="scoreColor" stroke-width="5" stroke-linecap="round"
              :stroke-dasharray="RING_C"
              :stroke-dashoffset="RING_C * (1 - Math.max(0, Math.min(100, data.score)) / 100)"
              transform="rotate(-90 32 32)"
              class="ring-val"
            />
          </svg>
          <div class="ring-num tnum" :style="{ color: scoreColor }">
            <b>{{ Math.round(data.score) }}</b><small>{{ tr('分', 'pts') }}</small>
          </div>
        </div>
        <div class="score-info">
          <div class="score-title">
            <span>{{ tr('可制造性评分', 'Manufacturability Score') }}</span>
            <span class="badge" :class="data.score >= 85 ? 'badge-ok' : data.score >= 65 ? 'badge-warn' : 'badge-err'">
              {{ data.score >= 85 ? tr('良好', 'Good') : data.score >= 65 ? tr('需关注', 'Needs attention') : tr('风险较高', 'High risk') }}
            </span>
          </div>
          <div class="score-sub">
            <span class="badge badge-brand">v{{ data.version }}</span>
            <span class="ellipsis muted">{{ data.note || tr('当前版本', 'Current version') }}</span>
          </div>
          <div class="score-counts">
            <span class="cnt c-err"><i /> {{ tr('严重', 'Error') }} <b class="tnum">{{ data.counts.error }}</b></span>
            <span class="cnt c-warn"><i /> {{ tr('警告', 'Warning') }} <b class="tnum">{{ data.counts.warn }}</b></span>
            <span class="cnt c-info"><i /> {{ tr('提示', 'Info') }} <b class="tnum">{{ data.counts.info }}</b></span>
            <span class="cnt c-ok"><i /> {{ tr('通过', 'Pass') }} <b class="tnum">{{ data.counts.ok }}</b></span>
          </div>
        </div>
      </div>

      <!-- 材料 / 工艺选择 -->
      <div class="ap-box">
        <div class="ap-grid">
          <label class="field">
            <span>{{ tr('材料', 'Material') }}</span>
            <select class="select" :value="material" @change="material = ($event.target as HTMLSelectElement).value; onMaterialChange()">
              <optgroup v-for="g in matGroups" :key="g.name" :label="g.name">
                <option v-for="m in g.items" :key="m.key" :value="m.key">{{ m.name }} · {{ tr(`${m.price} 元/kg`, `¥${m.price}/kg`) }}</option>
              </optgroup>
            </select>
          </label>
          <label class="field">
            <span>{{ tr('工艺', 'Process') }}</span>
            <select class="select" :value="process" @change="process = ($event.target as HTMLSelectElement).value; onProcessChange()">
              <option v-for="p in data.processes" :key="p.key" :value="p.key">{{ p.name }}</option>
            </select>
          </label>
        </div>
        <p v-if="curMat?.note || curProc?.note" class="ap-hint">
          <Icon name="info" :size="13" /> {{ curMat?.note }}<template v-if="curMat?.note && curProc?.note"> · </template>{{ curProc?.note }}
        </p>
        <div v-if="showInfill" class="field">
          <span>{{ tr('填充率', 'Infill') }} <b class="tnum accent">{{ infill }}%</b></span>
          <input
            v-model.number="infill"
            class="range"
            type="range" min="5" max="100" step="5"
            :style="{ '--pct': ((infill - 5) / 95) * 100 + '%' }"
            @change="load(true)"
          />
        </div>
        <div v-if="showBatch" class="field">
          <span>{{ tr('注塑批量（件）', 'Injection batch (pcs)') }}</span>
          <input v-model.number="batch" class="input tnum" type="number" min="1" max="1000000" @change="batch = Math.max(1, Number(batch) || 1); load(true)" />
        </div>
      </div>

      <!-- 指标卡 -->
      <div class="kpis">
        <div class="kpi">
          <span class="kpi-k">{{ tr('估算成本', 'Est. Cost') }}</span>
          <span class="kpi-v tnum">¥{{ money(data.estimate.cost.total) }}<small>{{ tr('/件', '/pc') }}</small></span>
          <span v-if="data.estimate.cost.mold" class="kpi-s tnum">{{ tr('模具费', 'Mold cost') }} ¥{{ money(data.estimate.cost.mold) }}</span>
          <span v-else-if="data.estimate.cost.total_batch" class="kpi-s tnum">{{ tr('批量总价', 'Batch total') }} ¥{{ money(data.estimate.cost.total_batch) }}</span>
          <span v-else class="kpi-s">{{ tr('材料', 'Material') }} ¥{{ money(data.estimate.cost.material) }} + {{ tr('加工', 'Processing') }} ¥{{ money(data.estimate.cost.process) }}</span>
        </div>
        <div class="kpi">
          <span class="kpi-k">{{ tr('估算质量', 'Est. Mass') }}</span>
          <span class="kpi-v tnum">{{ fmtNum(data.estimate.mass_g, 1) }}<small>g</small></span>
          <span class="kpi-s tnum">{{ tr('实体', 'Solid') }} {{ fmtNum(data.estimate.solid_mass_g, 1) }} g · {{ fmtNum(data.estimate.volume_cm3, 2) }} cm³</span>
        </div>
        <div class="kpi">
          <span class="kpi-k">{{ tr('加工时间', 'Processing Time') }}</span>
          <span class="kpi-v tnum">{{ data.estimate.time_min >= 60 ? fmtNum(data.estimate.time_min / 60, 1) : fmtNum(data.estimate.time_min, 1) }}<small>{{ data.estimate.time_min >= 60 ? 'h' : 'min' }}</small></span>
          <span class="kpi-s">{{ fmtDuration(data.estimate.time_min) }} · {{ tr('表面积', 'Surface area') }} {{ fmtNum(data.estimate.area_cm2, 1) }} cm²</span>
        </div>
        <div v-if="data.estimate.stl?.ok" class="kpi">
          <span class="kpi-k">{{ tr('悬垂占比', 'Overhang Ratio') }}</span>
          <span class="kpi-v tnum" :class="{ risk: (data.estimate.stl.overhang_ratio || 0) > 0.25 }">{{ Math.round((data.estimate.stl.overhang_ratio || 0) * 100) }}<small>%</small></span>
          <span class="kpi-s tnum">{{ tr('悬垂', 'Overhang') }} {{ fmtNum((data.estimate.stl.overhang_mm2 || 0) / 100, 1) }} cm² / {{ tr('总', 'Total') }} {{ fmtNum((data.estimate.stl.area_mm2 || 0) / 100, 1) }} cm²</span>
        </div>
      </div>

      <div v-if="extraRows.length" class="extra-row">
        <span v-for="r in extraRows" :key="r.k" class="badge"><span class="muted">{{ r.label }}</span>&nbsp;<b class="tnum">{{ r.val }}</b></span>
      </div>

      <!-- DFM 检查 -->
      <div class="ap-box">
        <div class="box-title"><Icon name="flask" :size="15" /> {{ tr('DFM 可制造性检查', 'DFM Manufacturability Check') }}</div>
        <div v-if="!data.dfm.length" class="ap-hint">{{ tr('未发现需要提示的问题。', 'No issues to report.') }}</div>
        <div class="dfm-list">
          <div v-for="(it, i) in data.dfm" :key="i" class="dfm" :class="'lv-' + it.level">
            <span class="dfm-ic"><Icon :name="LV_ICON[it.level] || 'info'" :size="14" /></span>
            <div class="dfm-main">
              <div class="dfm-title">
                <span>{{ it.title }}</span>
                <span class="dfm-tag">{{ LV_TEXT[it.level] || it.level }}<template v-if="it.tag"> · {{ it.tag }}</template></span>
              </div>
              <div class="dfm-detail">{{ it.detail }}</div>
            </div>
          </div>
        </div>
      </div>

      <!-- 估算说明 -->
      <div v-if="data.estimate.notes?.length" class="ap-box notes">
        <div class="box-title"><Icon name="info" :size="15" /> {{ tr('估算说明', 'Estimate Notes') }}</div>
        <ul>
          <li v-for="(n, i) in data.estimate.notes" :key="i">{{ n }}</li>
        </ul>
        <p v-if="data.estimate.disclaimer" class="muted" style="font-size: 12px; margin-top: 6px">{{ data.estimate.disclaimer }}</p>
      </div>

      <!-- 报告 -->
      <div class="ap-box">
        <div class="box-title"><Icon name="sparkle" :size="15" /> {{ tr('智能报告', 'Smart Report') }}</div>
        <div class="rep-btns">
          <button class="btn btn-primary" :disabled="!!docBusy" @click="ask('review')">
            <Icon :name="docBusy === 'review' ? 'refresh' : 'sparkle'" :size="15" :class="{ spin: docBusy === 'review' }" />
            {{ docBusy === 'review' ? tr('正在审图…', 'Reviewing…') : tr('生成 DFM 审图报告', 'Generate DFM Review Report') }}
          </button>
          <button class="btn" :disabled="!!docBusy" @click="ask('process')">
            <Icon :name="docBusy === 'process' ? 'refresh' : 'doc'" :size="15" :class="{ spin: docBusy === 'process' }" />
            {{ docBusy === 'process' ? tr('正在生成…', 'Generating…') : tr('生产工艺文档', 'Process Document') }}
          </button>
        </div>
        <p class="ap-hint">{{ tr('已配置 AI 时由大模型撰写，否则自动回退为本地规则模板；结果以 Markdown 呈现，可复制或下载。', 'Written by the LLM when AI is configured, otherwise falls back to local rule templates; the result is shown as Markdown and can be copied or downloaded.') }}</p>
      </div>

      <!-- 导出文件 -->
      <div class="ap-box">
        <div class="box-title"><Icon name="download" :size="15" /> {{ tr(`导出当前版本 v${data.version}`, `Export Current Version v${data.version}`) }}</div>
        <div class="dl-grid">
          <button class="btn btn-sm btn-dl" :disabled="!verInfo?.pdf_url || dlBusy === 'pdf'" @click="dl('pdf', verInfo?.pdf_url, baseName('-drawing.pdf'))">
            <Icon name="file" :size="14" /> {{ tr('2D 工程图 PDF', '2D Drawing PDF') }}
          </button>
          <button class="btn btn-sm btn-dl" :disabled="!verInfo?.threemf_url || dlBusy === '3mf'" @click="dl('3mf', verInfo?.threemf_url, baseName('.3mf'))">
            <Icon name="cube" :size="14" /> {{ tr('3MF 模型', '3MF Model') }}
          </button>
          <button class="btn btn-sm btn-dl" :disabled="!verInfo?.bom_url || dlBusy === 'bom'" @click="dl('bom', verInfo?.bom_url, baseName('-bom.csv'))">
            <Icon name="table" :size="14" /> {{ tr('BOM 清单 CSV', 'BOM CSV') }}
          </button>
          <button class="btn btn-sm btn-dl" :disabled="!verInfo?.quote_pdf_url || dlBusy === 'qpdf'" @click="dl('qpdf', quoteUrl(verInfo?.quote_pdf_url), baseName('-quote.pdf'))">
            <Icon name="doc" :size="14" /> {{ tr('报价单 PDF', 'Quote PDF') }}
          </button>
          <button class="btn btn-sm btn-dl" :disabled="!verInfo?.quote_csv_url || dlBusy === 'qcsv'" @click="dl('qcsv', quoteUrl(verInfo?.quote_csv_url), baseName('-quote.csv'))">
            <Icon name="table" :size="14" /> {{ tr('报价单 CSV', 'Quote CSV') }}
          </button>
          <button class="btn btn-sm btn-dl" :disabled="!verInfo?.package_url || dlBusy === 'zip'" @click="dl('zip', verInfo?.package_url, baseName('.zip'))">
            <Icon name="package" :size="14" /> {{ tr('打包下载 ZIP', 'Download ZIP Package') }}
          </button>
        </div>
        <p class="ap-hint">{{ tr('报价单与打包 ZIP 按当前所选材料 / 工艺 / 填充率 / 批量生成。', 'Quotes and ZIP packages are generated using the currently selected material / process / infill / batch.') }}</p>
      </div>
    </template>

    <!-- 报告弹窗 -->
    <teleport to="body">
      <div v-if="docOpen && doc" class="modal-mask" @mousedown.self="docOpen = false">
        <div class="modal report-modal" style="width: 780px">
          <div class="modal-head">
            <Icon name="sparkle" :size="17" style="color: var(--brand-2)" />
            <h3>{{ doc.title }}</h3>
            <span class="badge" :class="doc.ai ? 'badge-brand' : 'badge'">{{ doc.ai ? tr('AI 生成', 'AI generated') : tr('本地规则', 'Local rules') }}</span>
            <span class="badge badge-ok tnum">{{ tr(`评分 ${Math.round(doc.score)}`, `Score ${Math.round(doc.score)}`) }}</span>
            <button class="btn btn-sm btn-icon btn-ghost" :title="tr('关闭', 'Close')" @click="docOpen = false"><Icon name="close" :size="16" /></button>
          </div>
          <div class="modal-body">
            <p v-if="doc.note" class="doc-note"><Icon name="info" :size="13" /> {{ doc.note }}</p>
            <div class="md" v-html="docHtml()" />
          </div>
          <div class="modal-foot">
            <button class="btn btn-sm" @click="copyDoc"><Icon name="copy" :size="14" /> {{ tr('复制 Markdown', 'Copy Markdown') }}</button>
            <button class="btn btn-sm" @click="saveDoc"><Icon name="download" :size="14" /> {{ tr('下载 .md', 'Download .md') }}</button>
            <span class="grow" />
            <button class="btn btn-primary btn-sm" @click="docOpen = false">{{ tr('关闭', 'Close') }}</button>
          </div>
        </div>
      </div>
    </teleport>
  </div>
</template>

<style scoped>
.ap { padding: 14px; display: flex; flex-direction: column; gap: 12px; }
.ap-state { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 10px; padding: 40px 20px; color: var(--text-3); font-size: 13.5px; }
.ap-state.err { color: var(--err); }
.score-card { display: flex; align-items: center; gap: 14px; padding: 12px 14px; border-radius: 16px; }
.ring-wrap { position: relative; width: 72px; height: 72px; flex-shrink: 0; }
.ring-val { transition: stroke-dashoffset 0.6s ease; filter: drop-shadow(0 0 6px currentColor); }
.ring-num { position: absolute; inset: 0; display: flex; align-items: baseline; justify-content: center; gap: 1px; line-height: 72px; }
.ring-num b { font-size: 22px; }
.ring-num small { font-size: 10px; opacity: 0.8; }
.score-info { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 5px; }
.score-title { display: flex; align-items: center; gap: 8px; font-weight: 680; font-size: 14.5px; }
.score-sub { display: flex; align-items: center; gap: 6px; font-size: 12px; min-width: 0; }
.score-counts { display: flex; flex-wrap: wrap; gap: 4px 10px; font-size: 11.5px; color: var(--text-2); }
.cnt { display: inline-flex; align-items: center; gap: 3px; }
.cnt i { width: 6px; height: 6px; border-radius: 50%; display: inline-block; }
.c-err i { background: var(--err); } .c-err b { color: #fca5a5; }
.c-warn i { background: var(--warn); } .c-warn b { color: #fcd34d; }
.c-info i { background: var(--brand-2); } .c-info b { color: #7dd3fc; }
.c-ok i { background: var(--ok); } .c-ok b { color: #6ee7b7; }

.ap-box { padding: 12px; border-radius: 14px; border: 1px solid var(--border); background: rgba(148, 163, 184, 0.045); display: flex; flex-direction: column; gap: 9px; }
.box-title { display: flex; align-items: center; gap: 6px; font-weight: 650; font-size: 13.5px; color: var(--text); }
.box-title > svg { color: var(--brand-2); }
.ap-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.field { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: var(--text-2); }
.field > span { display: flex; justify-content: space-between; align-items: center; }
.field .accent { color: var(--brand-2); }
.field .select, .field .input { height: 34px; font-size: 13px; }
.ap-hint { margin: 0; font-size: 12px; color: var(--text-3); line-height: 1.5; display: flex; align-items: flex-start; gap: 4px; }
.ap-hint > svg { flex-shrink: 0; margin-top: 2px; }

.kpis { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; }
.kpi { padding: 10px 12px; border-radius: 13px; border: 1px solid var(--border); background: linear-gradient(180deg, rgba(148, 163, 184, 0.07), rgba(148, 163, 184, 0.02)); display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.kpi-k { font-size: 11.5px; color: var(--text-3); }
.kpi-v { font-size: 20px; font-weight: 720; letter-spacing: -0.01em; color: var(--text); }
.kpi-v small { font-size: 11.5px; font-weight: 550; color: var(--text-3); margin-left: 3px; }
.kpi-v.risk { color: var(--warn); }
.kpi-s { font-size: 11px; color: var(--text-3); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.extra-row { display: flex; flex-wrap: wrap; gap: 5px; }
.extra-row .badge { height: 24px; }

.dfm-list { display: flex; flex-direction: column; gap: 6px; }
.dfm { display: flex; gap: 8px; padding: 8px 9px; border-radius: 10px; border: 1px solid var(--border); background: rgba(3, 7, 16, 0.28); }
.dfm-ic { width: 22px; height: 22px; border-radius: 7px; display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0; margin-top: 1px; }
.lv-error { border-color: rgba(248, 113, 113, 0.3); } .lv-error .dfm-ic { background: var(--err-soft); color: #fca5a5; }
.lv-warn { border-color: rgba(251, 191, 36, 0.28); } .lv-warn .dfm-ic { background: var(--warn-soft); color: #fcd34d; }
.lv-info .dfm-ic { background: var(--brand-soft); color: var(--brand-2); }
.lv-ok .dfm-ic { background: var(--ok-soft); color: #6ee7b7; }
.dfm-main { flex: 1; min-width: 0; }
.dfm-title { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; font-weight: 620; font-size: 13px; }
.dfm-tag { font-size: 11px; color: var(--text-3); font-weight: 500; flex-shrink: 0; }
.lv-error .dfm-tag { color: #fca5a5; } .lv-warn .dfm-tag { color: #fcd34d; } .lv-ok .dfm-tag { color: #6ee7b7; }
.dfm-detail { font-size: 12.5px; color: var(--text-2); line-height: 1.55; margin-top: 2px; word-break: break-word; }
.notes ul { margin: 0; padding-left: 18px; font-size: 12.5px; color: var(--text-2); line-height: 1.65; }

.rep-btns { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.dl-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.btn-dl { justify-content: flex-start; }

.doc-note { display: flex; align-items: center; gap: 5px; font-size: 12.5px; color: var(--text-2); margin-bottom: 10px; padding: 6px 10px; border-radius: 9px; background: var(--brand-soft); border: 1px solid var(--brand-line); }
.report-modal { max-width: 100%; }

@media (max-width: 420px) {
  .kpis { grid-template-columns: 1fr 1fr; }
  .kpi-v { font-size: 17px; }
  .ap-grid { grid-template-columns: 1fr; }
  .rep-btns, .dl-grid { grid-template-columns: 1fr; }
}
</style>
