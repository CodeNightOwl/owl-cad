<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api, downloadWithName, fmtNum, type MeshAnalysis, type MeshProcessed } from '../../api'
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
const OP_LABELS: Array<{ k: string; t: string; hint: string }> = [
  { k: 'repair', t: '修复拓扑', hint: '合并重复顶点、去退化面、补齐缺口，尽量封闭网格' },
  { k: 'simplify', t: 'QEM 简化', hint: '按比例减少三角面，保持外形' },
  { k: 'orient', t: '法向一致', hint: '统一三角面朝向为外法向' },
  { k: 'bed', t: '贴合热床', hint: '将模型最低点移动到 Z=0 并居中 XY' },
]

async function load() {
  loading.value = true
  error.value = ''
  try {
    const r = await api.get<MeshAnalysis>(`/api/projects/${ctx.pid.value}/mesh/analyze?version=${ctx.version.value}`)
    data.value = r
    processed.value = r.processed || null
  } catch (e) {
    error.value = errText(e, '网格分析失败')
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

const selectedOps = computed(() => OP_LABELS.filter((o) => ops[o.k]).map((o) => o.k))

async function run(analyzeOnly = false) {
  if (analyzeOnly) {
    analyzing.value = true
    await load()
    analyzing.value = false
    return
  }
  if (!selectedOps.value.length) {
    toast('请至少选择一个处理步骤', 'info')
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
    toast(`处理完成：${r.processed.before} → ${r.processed.after} 面`, 'ok')
  } catch (e) {
    toast(errText(e, '网格处理失败'), 'error', 6000)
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
    title: '网格处理结果',
    note: '网格处理结果（仅预览，不会修改当前项目）',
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
</script>

<template>
  <div class="st-sec">
    <div class="st-row">
      <div class="st-note grow">
        网格体检：水密性 / 非流形边 / 壁厚 / 悬垂支撑估计，并可执行修复、简化、法向一致、贴合热床。
      </div>
      <button class="btn btn-sm" :disabled="analyzing || loading" @click="run(true)">
        <Icon name="refresh" :size="14" /> 重新分析
      </button>
    </div>
    <div v-if="error" class="st-err">{{ error }}</div>
    <div v-if="loading && !data" class="st-empty"><span class="spin" /> 分析中（大模型可能需要几秒）…</div>
    <template v-else-if="data">
      <div class="st-kv">
        <div><span>三角面</span><b>{{ data.triangles }}</b></div>
        <div><span>顶点</span><b>{{ data.vertices }}</b></div>
        <div><span>边</span><b>{{ data.edges }}</b></div>
        <div><span>边界边（缺口）</span><b :class="{ 'st-pill err': data.boundary_edges > 0 }">{{ data.boundary_edges }}</b></div>
        <div><span>非流形边</span><b :class="{ 'st-pill err': data.nonmanifold_edges > 0 }">{{ data.nonmanifold_edges }}</b></div>
        <div><span>退化面</span><b>{{ data.degenerate }}</b></div>
        <div><span>重复面</span><b>{{ data.duplicate_faces }}</b></div>
        <div>
          <span>水密性</span>
          <b><span class="st-pill" :class="data.watertight ? 'ok' : 'warn'">{{ data.watertight ? '水密（可直接打印）' : '不水密' }}</span></b>
        </div>
        <div v-if="data.components != null"><span>连通分量</span><b>{{ data.components }}</b></div>
        <div v-if="data.volume != null"><span>体积</span><b>{{ fmtNum(Number(data.volume), 1) }} mm³</b></div>
      </div>

      <div class="st-card" style="margin-top: 10px">
        <div class="st-row">
          <b>壁厚检查</b>
          <span class="st-pill" :class="wallOk ? 'ok' : 'warn'">{{ wallOk ? '通过' : '偏薄/采样不足' }}</span>
          <span class="dim grow" style="text-align: right">v{{ data.version }}</span>
        </div>
        <div v-if="wall" class="st-kv" style="margin-top: 6px">
          <div><span>采样</span><b>{{ wall.samples }}</b></div>
          <div><span>最小壁厚</span><b>{{ fmtNum(wall.min_mm, 2) }} mm</b></div>
          <div><span>P10</span><b>{{ fmtNum(wall.p10_mm, 2) }} mm</b></div>
          <div><span>中位数</span><b>{{ fmtNum(wall.median_mm, 2) }} mm</b></div>
          <div><span>最大</span><b>{{ fmtNum(wall.max_mm, 2) }} mm</b></div>
        </div>
      </div>

      <div class="st-card" style="margin-top: 8px">
        <div class="st-row">
          <b>悬垂 / 支撑估计</b>
          <span class="st-pill" :class="support?.needs_support ? 'warn' : 'ok'">
            {{ support?.needs_support ? '需要支撑' : '无需支撑' }}
          </span>
        </div>
        <div v-if="support" class="st-kv" style="margin-top: 6px">
          <div><span>悬垂面积</span><b>{{ fmtNum(support.overhang_mm2, 1) }} mm²</b></div>
          <div><span>总面积</span><b>{{ fmtNum(support.total_mm2, 1) }} mm²</b></div>
          <div><span>悬垂占比</span><b>{{ fmtNum(ratioPct, 1) }}%</b></div>
        </div>
        <div v-if="support?.tip" class="st-note" style="margin-top: 6px">{{ support.tip }}</div>
      </div>

      <div class="st-sec" style="margin-top: 12px">
        <b>网格处理</b>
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
            <span>简化比例（保留 {{ Math.round(simplifyRatio * 100) }}%）</span>
            <input class="input" type="range" min="0.05" max="0.95" step="0.05" v-model.number="simplifyRatio" :disabled="!ops.simplify" />
          </label>
        </div>
        <div class="st-actions">
          <button class="btn btn-primary btn-sm" :disabled="analyzing" @click="run(false)">
            <Icon name="bolt" :size="14" /> {{ analyzing ? '处理中…' : '执行处理' }}
          </button>
          <span class="dim">处理后生成新的 STL，可在右侧预览并下载；不会修改项目脚本和版本。</span>
        </div>
      </div>

      <div v-if="processed" class="st-card" style="margin-top: 10px">
        <div class="st-row">
          <b>最近处理结果</b>
          <span class="st-pill brand">v{{ processed.version }} · {{ processed.ops.join(' + ') }}</span>
          <span class="grow" />
          <button class="btn btn-sm" @click="previewProcessed"><Icon name="eye" :size="14" /> 预览</button>
          <button class="btn btn-sm" @click="downloadProcessed"><Icon name="download" :size="14" /> 下载 STL</button>
        </div>
        <div class="st-note" style="margin-top: 4px">
          面数 {{ typeof processed.before === 'number' ? processed.before : processed.before?.triangles }} →
          {{ typeof processed.after === 'number' ? processed.after : processed.after?.triangles }}
          · 水密 {{ (processed.after as any)?.watertight ? '是' : '否' }}
          · 生成于 {{ processed.created_at }}
        </div>
        <div v-if="(logs.length ? logs : processed.logs)?.length" class="st-mono" style="margin-top: 6px; white-space: pre-wrap">
          <div v-for="(l, i) in (logs.length ? logs : processed.logs)" :key="i">· {{ l }}</div>
        </div>
      </div>
    </template>
    <div v-else-if="!loading" class="st-empty">暂无网格数据</div>
  </div>
</template>
