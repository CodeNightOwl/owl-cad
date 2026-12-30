<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api, downloadFile, fmtNum } from '../api'
import { toast } from '../toast'
import Icon from './Icon.vue'
import { useBlobUrl } from './studio/craftUtil'
import { tr } from '../i18n'

type Axis = 'x' | 'y' | 'z'
const props = defineProps<{
  pid: string
  version: number
  name: string
  initial?: { axis: Axis; pos: number } | null
}>()
const emit = defineEmits<{ (e: 'close'): void }>()

const AXES: Array<{ k: Axis; label: string }> = [
  { k: 'x', label: 'X' },
  { k: 'y', label: 'Y' },
  { k: 'z', label: 'Z' },
]

const axis = ref<Axis>(props.initial?.axis || 'x')
const pos = ref<number | null>(props.initial ? props.initial.pos : null)
const ranges = ref<Record<string, [number, number]> | null>(null)
const res = ref<any>(null)
const loading = ref(false)
const err = ref('')
const zoom = ref(1)
const dl = ref('')
const svgUrl = useBlobUrl()
let seq = 0

const range = computed<[number, number] | null>(() => {
  const r = ranges.value?.[axis.value]
  if (Array.isArray(r) && r.length === 2) return r
  return null
})
const step = computed(() => {
  const r = range.value
  const len = r ? Math.abs(r[1] - r[0]) : 1
  return Math.max(0.01, Math.round((Math.max(len, 1) / 200) * 100) / 100)
})
const canDownload = computed(() => !!res.value && !loading.value)

function clamp(v: number): number {
  const r = range.value
  if (!r) return Math.round(v * 100) / 100
  const lo = Math.min(r[0], r[1])
  const hi = Math.max(r[0], r[1])
  return Math.round(Math.min(hi, Math.max(lo, v)) * 100) / 100
}

async function build() {
  const my = ++seq
  loading.value = true
  err.value = ''
  try {
    const body: Record<string, unknown> = { axis: axis.value, version: props.version || null }
    if (pos.value != null && Number.isFinite(pos.value)) body.pos = clamp(pos.value)
    else body.frac = 0.5
    const r = await api.post<any>(`/api/projects/${props.pid}/section`, body)
    if (my !== seq) return
    res.value = r
    if (r.ranges) ranges.value = r.ranges
    if (typeof r.pos === 'number') pos.value = Math.round(r.pos * 100) / 100
    if (r.axis === 'x' || r.axis === 'y' || r.axis === 'z') axis.value = r.axis
    if (r.svg) svgUrl.setText(r.svg, 'image/svg+xml')
  } catch (e: any) {
    if (my !== seq) return
    err.value = e?.message || tr('剖面图生成失败', 'Failed to generate section view')
    res.value = null
    svgUrl.clear()
  } finally {
    if (my === seq) loading.value = false
  }
}

function setAxis(a: Axis) {
  if (a === axis.value && res.value) return
  axis.value = a
  const r = ranges.value?.[a]
  pos.value = Array.isArray(r) && r.length === 2 ? clamp((r[0] + r[1]) / 2) : null
  build()
}

function onPosInput(e: Event) {
  const el = e.target as HTMLInputElement
  const v = el.valueAsNumber
  if (!Number.isFinite(v)) {
    el.value = pos.value != null ? pos.value.toFixed(2) : ''
    return
  }
  pos.value = clamp(v)
  el.value = pos.value.toFixed(2)
  build()
}

function onSlide(e: Event) {
  const v = (e.target as HTMLInputElement).valueAsNumber
  if (Number.isFinite(v)) pos.value = clamp(v)
}

function setZoom(z: number) {
  zoom.value = Math.min(8, Math.max(0.4, Math.round(z * 100) / 100))
}

async function doDownload(kind: 'svg' | 'dxf' | 'pdf') {
  const r = res.value
  if (!r) return
  const url = kind === 'svg' ? r.svg_url : kind === 'dxf' ? r.dxf_url : r.pdf_url
  if (!url) return
  dl.value = kind
  try {
    await downloadFile(url, tr(`${props.name || 'model'}-剖面图-v${props.version}.${kind}`, `${props.name || 'model'}-section-v${props.version}.${kind}`))
  } catch (e: any) {
    toast(e?.message || tr('下载失败', 'Download failed'), 'error')
  } finally {
    dl.value = ''
  }
}

onMounted(build)
</script>

<template>
  <teleport to="body">
    <div class="modal-mask" @click.self="emit('close')">
      <div class="modal svg-modal sec-modal">
        <div class="modal-head">
          <Icon name="layers" :size="18" />
          <h3>
            {{ tr('剖面图', 'Section View') }}<span class="sub">{{ name }} · v{{ version }}</span>
          </h3>
          <div class="zoom">
            <button class="btn btn-sm btn-icon" :title="tr('缩小', 'Zoom out')" @click="setZoom(zoom - 0.25)"><span style="font-size: 16px; line-height: 1">−</span></button>
            <span class="zval mono">{{ Math.round(zoom * 100) }}%</span>
            <button class="btn btn-sm btn-icon" :title="tr('放大', 'Zoom in')" @click="setZoom(zoom + 0.25)"><span style="font-size: 16px; line-height: 1">+</span></button>
            <button class="btn btn-sm" :title="tr('适应窗口', 'Fit to window')" @click="setZoom(1)">{{ tr('适应', 'Fit') }}</button>
          </div>
          <button class="btn btn-sm" :class="{ 'btn-primary': true }" :disabled="!canDownload || dl === 'svg'" :title="tr('下载 SVG 矢量剖面图', 'Download SVG vector section view')" @click="doDownload('svg')">
            <Icon :name="dl === 'svg' ? 'refresh' : 'download'" :size="15" :class="{ spin: dl === 'svg' }" />SVG
          </button>
          <button class="btn btn-sm" :disabled="!canDownload || dl === 'dxf'" :title="tr('下载 DXF（AutoCAD / 中望 / 浩辰 / UG 可打开）', 'Download DXF (opens in AutoCAD / ZWCAD / GstarCAD / UG)')" @click="doDownload('dxf')">
            <Icon :name="dl === 'dxf' ? 'refresh' : 'download'" :size="15" :class="{ spin: dl === 'dxf' }" />DXF
          </button>
          <button class="btn btn-sm" :disabled="!canDownload || dl === 'pdf'" :title="tr('下载 A3 单页 PDF 剖面图', 'Download A3 single-page PDF section view')" @click="doDownload('pdf')">
            <Icon :name="dl === 'pdf' ? 'refresh' : 'download'" :size="15" :class="{ spin: dl === 'pdf' }" />PDF
          </button>
          <button class="btn btn-sm btn-icon" :title="tr('关闭', 'Close')" @click="emit('close')"><Icon name="close" :size="17" /></button>
        </div>

        <div class="sec-ctrl">
          <span class="lbl">{{ tr('剖切面', 'Section plane') }}</span>
          <div class="axes">
            <button v-for="a in AXES" :key="a.k" class="ax" :class="{ on: axis === a.k }" :title="tr(`沿 ${a.label} 轴垂直剖切（${a.k === 'x' ? 'YZ' : a.k === 'y' ? 'XZ' : 'XY'} 平面）`, `Cut perpendicular to the ${a.label} axis (${a.k === 'x' ? 'YZ' : a.k === 'y' ? 'XZ' : 'XY'} plane)`)" @click="setAxis(a.k)">{{ a.label }}</button>
          </div>
          <span class="lbl">{{ axis.toUpperCase() }} =</span>
          <input
            class="num mono tnum"
            type="number"
            :min="range ? range[0] : undefined"
            :max="range ? range[1] : undefined"
            :step="step"
            :value="pos != null ? pos.toFixed(2) : ''"
            :disabled="loading || !range"
            @change="onPosInput"
          />
          <span class="unit">mm</span>
          <input
            v-if="range"
            class="rng"
            type="range"
            :min="range[0]"
            :max="range[1]"
            :step="step"
            :value="pos != null ? pos : (range[0] + range[1]) / 2"
            :disabled="loading"
            @input="onSlide"
            @change="build"
          />
          <span v-if="range" class="rngtxt mono tnum">{{ fmtNum(range[0], 1) }} ~ {{ fmtNum(range[1], 1) }} mm</span>
        </div>

        <div class="svg-body">
          <div v-if="loading && !svgUrl.url.value" class="svg-state"><Icon name="refresh" :size="24" class="spin" />{{ tr('正在计算剖面…', 'Computing section…') }}</div>
          <div v-else-if="err" class="svg-state err"><Icon name="warn" :size="20" />{{ err }}</div>
          <div v-else-if="svgUrl.url.value" class="svg-scroll">
            <img :src="svgUrl.url.value" :style="{ width: zoom * 100 + '%' }" :alt="tr('剖面图预览', 'Section view preview')" draggable="false" />
          </div>
          <div v-else class="svg-state">{{ tr('暂无可显示的剖面', 'No section to display') }}</div>
          <div v-if="loading && svgUrl.url.value" class="sec-busy"><Icon name="refresh" :size="18" class="spin" />{{ tr('正在更新剖面…', 'Updating section…') }}</div>
        </div>

        <div v-if="res" class="sec-info">
          <span class="pill strong">{{ res.plane_label || res.plane }}</span>
          <span class="pill">{{ tr('剖面面积', 'Section area') }} <b class="mono tnum">{{ fmtNum(res.area, 2) }}</b> mm²</span>
          <span class="pill">{{ res.closed ? tr('闭合轮廓', 'Closed contours') : tr('开放轮廓', 'Open contours') }} <b class="mono tnum">{{ res.loops }}</b>{{ tr(' 个', '') }}</span>
          <span class="pill">{{ tr('轮廓段', 'Contour segments') }} <b class="mono tnum">{{ res.segments }}</b></span>
          <span class="pill">{{ tr('45° 剖面线', '45° hatch lines') }} <b class="mono tnum">{{ res.hatch }}</b>{{ tr(' 条', '') }}</span>
          <span class="grow"></span>
          <span class="dim">{{ tr('平面-三角网格精确求交 · 与 3D 视图「剖切」联动的剖切位置一致', 'Exact plane–triangle mesh intersection · Shares the cut position with "Section" in the 3D view') }}</span>
        </div>
      </div>
    </div>
  </teleport>
</template>

<style scoped>
.sec-modal { width: 92vw; height: 92vh; max-width: 96vw; max-height: 96vh; }
.sec-modal .modal-head { flex-wrap: wrap; row-gap: 8px; }
.sec-modal .modal-head h3 { min-width: 0; }
.sub { font-weight: 400; color: var(--text-3); font-size: 12.5px; margin-left: 8px; }
.zoom { display: flex; align-items: center; gap: 4px; margin-right: 4px; }
.zval { font-size: 12px; width: 44px; text-align: center; color: var(--text-2); }

.sec-ctrl {
  display: flex; align-items: center; flex-wrap: wrap; gap: 8px;
  padding: 8px 14px; border-bottom: 1px solid var(--border); background: var(--bg-2, rgba(148, 163, 184, 0.06));
}
.sec-ctrl .lbl { font-size: 12.5px; color: var(--text-2); }
.axes { display: inline-flex; border: 1px solid var(--border); border-radius: 8px; overflow: hidden; }
.ax {
  border: 0; background: transparent; color: var(--text-2); font: inherit; font-size: 12.5px; font-weight: 600;
  padding: 4px 12px; cursor: pointer; line-height: 1.5;
}
.ax + .ax { border-left: 1px solid var(--border); }
.ax.on { background: var(--brand, #4f8cff); color: #fff; }
.num {
  width: 84px; height: 28px; padding: 0 8px; font-size: 12.5px; color: var(--text);
  background: var(--bg-1, transparent); border: 1px solid var(--border); border-radius: 7px; outline: none;
}
.num:focus { border-color: var(--brand, #4f8cff); }
.unit { font-size: 12px; color: var(--text-3); margin-left: -4px; }
.rng { flex: 1 1 160px; min-width: 120px; accent-color: var(--brand, #4f8cff); }
.rngtxt { font-size: 12px; color: var(--text-3); white-space: nowrap; }

.svg-body {
  position: relative; flex: 1; min-height: 0; overflow: hidden; display: flex;
  background-color: #070b14;
  background-image: radial-gradient(rgba(148, 163, 184, 0.16) 1px, transparent 1px);
  background-size: 22px 22px;
}
.svg-scroll { flex: 1; overflow: auto; padding: 16px; display: flex; align-items: flex-start; justify-content: flex-start; }
.svg-scroll img { display: block; height: auto; margin: 0 auto; background: #fff; box-shadow: 0 16px 50px rgba(0, 0, 0, 0.6), 0 0 0 1px rgba(148, 163, 184, 0.2); border-radius: 6px; flex-shrink: 0; }
.svg-state { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 10px; color: var(--text-2); }
.svg-state.err { color: var(--err); }
.sec-busy {
  position: absolute; top: 12px; right: 14px; display: inline-flex; align-items: center; gap: 6px;
  padding: 5px 10px; border-radius: 8px; background: rgba(7, 11, 20, 0.82); color: #fff; font-size: 12px;
  border: 1px solid rgba(148, 163, 184, 0.3); pointer-events: none;
}

.sec-info {
  display: flex; align-items: center; flex-wrap: wrap; gap: 6px 8px;
  padding: 8px 14px; border-top: 1px solid var(--border); font-size: 12px; color: var(--text-2);
}
.sec-info .pill {
  display: inline-flex; align-items: center; gap: 4px; padding: 2px 9px; border-radius: 999px;
  border: 1px solid var(--border); background: rgba(148, 163, 184, 0.08); white-space: nowrap;
}
.sec-info .pill.strong { color: var(--text); font-weight: 600; border-color: rgba(79, 140, 255, 0.45); background: rgba(79, 140, 255, 0.12); }
.sec-info .pill b { font-weight: 600; color: var(--text); }
.sec-info .grow { flex: 1; }
.sec-info .dim { color: var(--text-3); }

@media (max-width: 640px) {
  .sec-modal .modal-head { gap: 6px; padding: 10px 12px; padding-top: calc(10px + env(safe-area-inset-top)); }
  .sec-modal .modal-head h3 { flex: 1 1 calc(100% - 40px); min-width: 0; font-size: 14px; line-height: 1.4; }
  .sub { display: block; margin-left: 0; font-size: 12px; }
  .zoom { margin-right: auto; gap: 3px; }
  .zoom .btn { height: 36px; }
  .sec-modal .modal-head > .btn { height: 36px; min-height: 36px; }
  .sec-ctrl { padding: 8px 10px; gap: 6px; }
  .rng { flex-basis: 100%; order: 10; }
  .rngtxt { order: 11; }
  .svg-scroll { padding: 8px; }
  .sec-info { padding: 8px 10px; }
  .sec-info .dim { display: none; }
}
</style>
