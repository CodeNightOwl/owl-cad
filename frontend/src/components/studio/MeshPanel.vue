<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api, downloadWithName, fmtNum, type MeshAnalysis, type MeshProcessed } from '../../api'
import { tr } from '../../i18n'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import { useStudio, errText } from './ctx'

const ctx = useStudio()

const loading = ref(false)
const analyzing = ref(false)
const error = ref('')
const data = ref<MeshAnalysis | null>(null)
const logs = ref<string[]>([])
const processed = ref<MeshProcessed | null>(null)

const ops = reactive<Record<string, boolean>>({ repair: true, simplify: false, orient: false, bed: false })
const simplifyRatio = ref(0.5)
const OP_LABELS = computed<Array<{ k: string; t: string; hint: string }>>(() => [
  { k: 'repair', t: tr('修复拓扑', 'Repair topology'), hint: tr('合并重复顶点、去退化面、补齐缺口，尽量封闭网格', 'Merge duplicate vertices, remove degenerate faces and fill gaps to make the mesh watertight where possible') },
  { k: 'simplify', t: tr('QEM 简化', 'QEM simplification'), hint: tr('按比例减少三角面，保持外形', 'Reduce triangle count by ratio while preserving shape') },
  { k: 'orient', t: tr('法向一致', 'Consistent normals'), hint: tr('统一三角面朝向为外法向', 'Make all triangle faces point outward') },
  { k: 'bed', t: tr('贴合热床', 'Snap to print bed'), hint: tr('将模型最低点移动到 Z=0 并居中 XY', 'Move the lowest point of the model to Z=0 and center it on XY') },
])

async function load() {
  loading.value = true
  error.value = ''
  try {
    const r = await api.get<MeshAnalysis>(`/api/projects/${ctx.pid.value}/mesh/analyze?version=${ctx.version.value}`)
    data.value = r
    processed.value = r.processed || null
  } catch (e) {
    error.value = errText(e, tr('网格分析失败', 'Mesh analysis failed'))
  } finally {
    loading.value = false
  }
}
watch(ctx.version, () => {
  logs.value = []
  load()
})
watch(ctx.pid, () => {
  logs.value = []
  load()
})
onMounted(load)

const selectedOps = computed(() => OP_LABELS.value.filter((o) => ops[o.k]).map((o) => o.k))

async function run(analyzeOnly = false) {
  if (analyzeOnly) {
    analyzing.value = true
    await load()
    analyzing.value = false
    return
  }
  if (!selectedOps.value.length) {
    toast(tr('请至少选择一个处理步骤', 'Select at least one processing step'), 'info')
    return
  }
  analyzing.value = true
  error.value = ''
  try {
    const r = await api.post<{ ok: boolean; result: MeshAnalysis; logs: string[]; processed: MeshProcessed }>(
      `/api/projects/${ctx.pid.value}/mesh/process`,
      {
        ops: selectedOps.value,
        simplify_ratio: Math.min(0.95, Math.max(0.05, Number(simplifyRatio.value) || 0.5)),
        version: ctx.version.value || null,
      },
    )
    const res = r.result
    data.value = { ...res, processed: r.processed, version: res.version ?? ctx.version.value }
    processed.value = r.processed
    logs.value = r.logs || []
    toast(tr(`处理完成：${r.processed.before} → ${r.processed.after} 面`, `Processing complete: ${r.processed.before} → ${r.processed.after} faces`), 'ok')
  } catch (e) {
    toast(errText(e, tr('网格处理失败', 'Mesh processing failed')), 'error', 6000)
  } finally {
    analyzing.value = false
  }
}

function previewProcessed() {
  const p = processed.value
  if (!p) return
  const after = p.after as any
  ctx.preview({
    preview: {
      token: p.token,
      stl_url: p.stl_url,
      meta: {
        bbox: Array.isArray(after?.bbox) ? after.bbox : [0, 0, 0],
        volume_cm3: Number(after?.volume ?? after?.volume_cm3 ?? 0) || 0,
        area_cm2: 0,
        mass_g: 0,
        holes: 0,
        solids: 1,
      },
    },
    title: tr('网格处理结果', 'Mesh processing result'),
    note: tr('网格处理结果（仅预览，不会修改当前项目）', 'Mesh processing result (preview only, the current project will not be modified)'),
    canApply: false,
  })
}

function downloadProcessed() {
  const p = processed.value
  if (!p) return
  downloadWithName(`/api/projects/${ctx.pid.value}/mesh/file/${p.token}.stl?download=1`, 'mesh-processed.stl')
}

const wallOk = computed(() => !!data.value?.wall?.ok)
const support = computed(() => data.value?.support || null)
const wall = computed(() => data.value?.wall || null)
const ratioPct = computed(() => {
  const r = support.value?.overhang_ratio
  return r == null ? 0 : Math.round(Number(r) * 1000) / 10
})
const processedSummary = computed(() => {
  const p = processed.value
  if (!p) return ''
  const before = typeof p.before === 'number' ? p.before : p.before?.triangles
  const after = typeof p.after === 'number' ? p.after : p.after?.triangles
  const wt = (p.after as any)?.watertight
  return tr(
    `面数 ${before} → ${after} · 水密 ${wt ? '是' : '否'} · 生成于 ${p.created_at}`,
    `Faces ${before} → ${after} · Watertight ${wt ? 'Yes' : 'No'} · Created ${p.created_at}`,
  )
})
</script>

<template>
  <div class="st-sec">
    <div class="st-row">
      <div class="st-note grow">
        {{ tr('网格体检：水密性 / 非流形边 / 壁厚 / 悬垂支撑估计，并可执行修复、简化、法向一致、贴合热床。', 'Mesh inspection: watertightness / non-manifold edges / wall thickness / overhang support estimation, plus repair, simplification, consistent normals and snap to print bed.') }}
      </div>
      <button class="btn btn-sm" :disabled="analyzing || loading" @click="run(true)">
        <Icon name="refresh" :size="14" /> {{ tr('重新分析', 'Re-analyze') }}
      </button>
    </div>
    <div v-if="error" class="st-err">{{ error }}</div>
    <div v-if="loading && !data" class="st-empty"><span class="spin" /> {{ tr('分析中（大模型可能需要几秒）…', 'Analyzing (large models may take a few seconds)…') }}</div>
    <template v-else-if="data">
      <div class="st-kv">
        <div><span>{{ tr('三角面', 'Triangles') }}</span><b>{{ data.triangles }}</b></div>
        <div><span>{{ tr('顶点', 'Vertices') }}</span><b>{{ data.vertices }}</b></div>
        <div><span>{{ tr('边', 'Edges') }}</span><b>{{ data.edges }}</b></div>
        <div><span>{{ tr('边界边（缺口）', 'Boundary edges (gaps)') }}</span><b :class="{ 'st-pill err': data.boundary_edges > 0 }">{{ data.boundary_edges }}</b></div>
        <div><span>{{ tr('非流形边', 'Non-manifold edges') }}</span><b :class="{ 'st-pill err': data.nonmanifold_edges > 0 }">{{ data.nonmanifold_edges }}</b></div>
        <div><span>{{ tr('退化面', 'Degenerate faces') }}</span><b>{{ data.degenerate }}</b></div>
        <div><span>{{ tr('重复面', 'Duplicate faces') }}</span><b>{{ data.duplicate_faces }}</b></div>
        <div>
          <span>{{ tr('水密性', 'Watertight') }}</span>
          <b><span class="st-pill" :class="data.watertight ? 'ok' : 'warn'">{{ data.watertight ? tr('水密（可直接打印）', 'Watertight (print-ready)') : tr('不水密', 'Not watertight') }}</span></b>
        </div>
        <div v-if="data.components != null"><span>{{ tr('连通分量', 'Components') }}</span><b>{{ data.components }}</b></div>
        <div v-if="data.volume != null"><span>{{ tr('体积', 'Volume') }}</span><b>{{ fmtNum(Number(data.volume), 1) }} mm³</b></div>
      </div>

      <div class="st-card" style="margin-top: 10px">
        <div class="st-row">
          <b>{{ tr('壁厚检查', 'Wall thickness check') }}</b>
          <span class="st-pill" :class="wallOk ? 'ok' : 'warn'">{{ wallOk ? tr('通过', 'Pass') : tr('偏薄/采样不足', 'Thin / insufficient samples') }}</span>
          <span class="dim grow" style="text-align: right">v{{ data.version }}</span>
        </div>
        <div v-if="wall" class="st-kv" style="margin-top: 6px">
          <div><span>{{ tr('采样', 'Samples') }}</span><b>{{ wall.samples }}</b></div>
          <div><span>{{ tr('最小壁厚', 'Min wall thickness') }}</span><b>{{ fmtNum(wall.min_mm, 2) }} mm</b></div>
          <div><span>P10</span><b>{{ fmtNum(wall.p10_mm, 2) }} mm</b></div>
          <div><span>{{ tr('中位数', 'Median') }}</span><b>{{ fmtNum(wall.median_mm, 2) }} mm</b></div>
          <div><span>{{ tr('最大', 'Max') }}</span><b>{{ fmtNum(wall.max_mm, 2) }} mm</b></div>
        </div>
      </div>

      <div class="st-card" style="margin-top: 8px">
        <div class="st-row">
          <b>{{ tr('悬垂 / 支撑估计', 'Overhang / support estimate') }}</b>
          <span class="st-pill" :class="support?.needs_support ? 'warn' : 'ok'">
            {{ support?.needs_support ? tr('需要支撑', 'Supports needed') : tr('无需支撑', 'No supports needed') }}
          </span>
        </div>
        <div v-if="support" class="st-kv" style="margin-top: 6px">
          <div><span>{{ tr('悬垂面积', 'Overhang area') }}</span><b>{{ fmtNum(support.overhang_mm2, 1) }} mm²</b></div>
          <div><span>{{ tr('总面积', 'Total area') }}</span><b>{{ fmtNum(support.total_mm2, 1) }} mm²</b></div>
          <div><span>{{ tr('悬垂占比', 'Overhang ratio') }}</span><b>{{ fmtNum(ratioPct, 1) }}%</b></div>
        </div>
        <div v-if="support?.tip" class="st-note" style="margin-top: 6px">{{ support.tip }}</div>
      </div>

      <div class="st-sec" style="margin-top: 12px">
        <b>{{ tr('网格处理', 'Mesh processing') }}</b>
        <div class="st-form" style="margin-top: 6px">
          <label v-for="o in OP_LABELS" :key="o.k" class="st-row" style="gap: 6px; align-items: flex-start">
            <input type="checkbox" v-model="ops[o.k]" />
            <span>
              <b>{{ o.t }}</b>
              <span class="dim"> — {{ o.hint }}</span>
            </span>
          </label>
        </div>
        <div class="st-row st-form" style="margin-top: 8px">
          <label class="st-field">
            <span>{{ tr(`简化比例（保留 ${Math.round(simplifyRatio * 100)}%）`, `Simplify ratio (keep ${Math.round(simplifyRatio * 100)}%)`) }}</span>
            <input class="input" type="range" min="0.05" max="0.95" step="0.05" v-model.number="simplifyRatio" :disabled="!ops.simplify" />
          </label>
        </div>
        <div class="st-actions">
          <button class="btn btn-primary btn-sm" :disabled="analyzing" @click="run(false)">
            <Icon name="bolt" :size="14" /> {{ analyzing ? tr('处理中…', 'Processing…') : tr('执行处理', 'Run processing') }}
          </button>
          <span class="dim">{{ tr('处理后生成新的 STL，可在右侧预览并下载；不会修改项目脚本和版本。', 'Generates a new STL that can be previewed and downloaded on the right; the project script and version are not modified.') }}</span>
        </div>
      </div>

      <div v-if="processed" class="st-card" style="margin-top: 10px">
        <div class="st-row">
          <b>{{ tr('最近处理结果', 'Latest result') }}</b>
          <span class="st-pill brand">v{{ processed.version }} · {{ processed.ops.join(' + ') }}</span>
          <span class="grow" />
          <button class="btn btn-sm" @click="previewProcessed"><Icon name="eye" :size="14" /> {{ tr('预览', 'Preview') }}</button>
          <button class="btn btn-sm" @click="downloadProcessed"><Icon name="download" :size="14" /> {{ tr('下载 STL', 'Download STL') }}</button>
        </div>
        <div class="st-note" style="margin-top: 4px">
          {{ processedSummary }}
        </div>
        <div v-if="(logs.length ? logs : processed.logs)?.length" class="st-mono" style="margin-top: 6px; white-space: pre-wrap">
          <div v-for="(l, i) in (logs.length ? logs : processed.logs)" :key="i">· {{ l }}</div>
        </div>
      </div>
    </template>
    <div v-else-if="!loading" class="st-empty">{{ tr('暂无网格数据', 'No mesh data') }}</div>
  </div>
</template>
