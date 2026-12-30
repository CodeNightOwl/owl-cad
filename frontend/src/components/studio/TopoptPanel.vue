<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api, fmtNum } from '../../api'
import { tr } from '../../i18n'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import { useStudio, errText } from './ctx'

const ctx = useStudio()
const sub = ref<'topopt' | 'lattice'>('topopt')

// ── 拓扑优化 ──
const mats = ref<Array<{ key: string; name: string; kind: string; E: number; nu: number; yield: number; rho: number }>>([])
const loading = ref(false)
const error = ref('')
const res = ref<any>(null)
const tf = reactive({
  vol_frac: 0.4, material: 'pla', fixed: 'x-', load_face: 'auto', fx: 0, fy: 0, fz: -10,
  max_elems: 900, iterations: 18, penalty: 3.0, filter_r: 1.6, move: 0.2, cutoff: 0.5, gravity: 0,
})

const FIX_OPTS = computed(() => [
  { v: 'x-', t: tr('X− 面', 'X− face') }, { v: 'x+', t: tr('X+ 面', 'X+ face') },
  { v: 'y-', t: tr('Y− 面', 'Y− face') }, { v: 'y+', t: tr('Y+ 面', 'Y+ face') },
  { v: 'z-', t: tr('Z− 面（底面）', 'Z− face (bottom)') }, { v: 'z+', t: tr('Z+ 面（顶面）', 'Z+ face (top)') },
])

async function loadMats() {
  try {
    const r = await api.get<any>(`/api/projects/${ctx.pid.value}/fea/materials`)
    mats.value = r.materials || []
  } catch {
    /* 忽略 */
  }
}

async function runTopopt() {
  if (loading.value) return
  loading.value = true
  error.value = ''
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/topopt`, {
      vol_frac: Number(tf.vol_frac) || 0.4, material: tf.material, fixed: tf.fixed, load_face: tf.load_face,
      force: [Number(tf.fx) || 0, Number(tf.fy) || 0, Number(tf.fz) || 0],
      max_elems: Math.max(100, Math.min(2000, Number(tf.max_elems) || 900)),
      iterations: Math.max(3, Math.min(60, Number(tf.iterations) || 18)),
      penalty: Math.max(1.5, Math.min(5, Number(tf.penalty) || 3)),
      filter_r: Math.max(0.5, Math.min(4, Number(tf.filter_r) || 1.6)),
      move: Math.max(0.05, Math.min(0.5, Number(tf.move) || 0.2)),
      cutoff: Math.max(0.1, Math.min(0.95, Number(tf.cutoff) || 0.5)),
      gravity: Number(tf.gravity) || 0,
      version: ctx.version.value || null,
    })
    res.value = r.result
    if (r.preview) {
      ctx.preview({
        preview: r.preview,
        title: tr('拓扑优化结果', 'Topology Optimization Result'),
        note: tr(
          `体积分数 ${fmtNum(r.result?.vol_frac, 2)}，保留 ${r.result?.solid_elements} 个单元`,
          `Volume fraction ${fmtNum(r.result?.vol_frac, 2)}, ${r.result?.solid_elements} elements retained`,
        ),
        source: 'topopt', canApply: false,
      })
    }
    toast(tr(`拓扑优化完成：保留 ${r.result?.solid_elements} 个实体单元`, `Topology optimization complete: ${r.result?.solid_elements} solid elements retained`), 'ok')
  } catch (e) {
    error.value = errText(e, tr('拓扑优化失败', 'Topology optimization failed'))
  } finally {
    loading.value = false
  }
}

// ── 晶格填充 ──
const lLoading = ref(false)
const lError = ref('')
const lRes = ref<any>(null)
const lf = reactive({ kind: 'gyroid', cell: 12, thickness: 1.5, max_dim: 44 })
const KINDS = computed(() => [
  { v: 'gyroid', t: tr('Gyroid 三周期极小曲面', 'Gyroid TPMS') },
  { v: 'diamond', t: tr('Diamond 金刚石曲面', 'Diamond TPMS') },
  { v: 'schwarz', t: tr('Schwarz P 曲面', 'Schwarz P surface') },
  { v: 'cubic', t: tr('正交杆系（立方点阵）', 'Orthogonal truss (cubic lattice)') },
])

async function runLattice() {
  if (lLoading.value) return
  lLoading.value = true
  lError.value = ''
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/lattice`, {
      kind: lf.kind,
      cell: Math.max(2, Math.min(80, Number(lf.cell) || 12)),
      thickness: Math.max(0.3, Math.min(20, Number(lf.thickness) || 1.5)),
      max_dim: Math.max(12, Math.min(90, Number(lf.max_dim) || 44)),
      version: ctx.version.value || null,
    })
    lRes.value = r.result
    if (r.preview) {
      ctx.preview({
        preview: r.preview,
        title: tr(`晶格填充：${r.result?.kind_name || lf.kind}`, `Lattice infill: ${r.result?.kind_name || lf.kind}`),
        note: tr(
          `胞元 ${r.result?.cell} mm，壁厚 ${r.result?.thickness} mm，实体占比 ${fmtNum((r.result?.solid_frac || 0) * 100, 1)}%`,
          `Cell ${r.result?.cell} mm, wall ${r.result?.thickness} mm, solid fraction ${fmtNum((r.result?.solid_frac || 0) * 100, 1)}%`,
        ),
        source: 'lattice', canApply: false,
      })
    }
    toast(tr(`晶格生成完成：${r.result?.solid_voxels} 体素，${r.result?.tri_count} 三角面`, `Lattice generated: ${r.result?.solid_voxels} voxels, ${r.result?.tri_count} triangles`), 'ok')
  } catch (e) {
    lError.value = errText(e, tr('晶格生成失败', 'Lattice generation failed'))
  } finally {
    lLoading.value = false
  }
}

const history = computed<number[]>(() => {
  const h = res.value?.history
  if (!Array.isArray(h)) return []
  return h.map((x: any) => (typeof x === 'number' ? x : Number(x?.compliance ?? x?.c ?? x?.objective ?? 0)))
})

watch(() => ctx.pid.value, () => { res.value = null; lRes.value = null })
onMounted(loadMats)
</script>

<template>
  <div class="st-sec">
    <div class="st-tabs">
      <button :class="{ active: sub === 'topopt' }" @click="sub = 'topopt'">{{ tr('拓扑优化', 'Topology Optimization') }}</button>
      <button :class="{ active: sub === 'lattice' }" @click="sub = 'lattice'">{{ tr('晶格填充', 'Lattice Infill') }}</button>
    </div>

    <template v-if="sub === 'topopt'">
      <div class="st-note" style="margin-bottom: 8px">
        <b>{{ tr('SIMP 变密度拓扑优化', 'SIMP density-based topology optimization') }}</b>{{ tr('：在给定载荷与约束下，按体积分数目标迭代删除低效材料，得到轻量化传力路径。结果以预览形式送入 3D 视图（不会改动当前版本）。', ': iteratively removes inefficient material toward a target volume fraction under the given loads and constraints to produce a lightweight load path. The result is sent to the 3D view as a preview (the current version is not modified).') }}
      </div>
      <div class="st-form">
        <label class="st-field"><span>{{ tr('体积分数目标 (0.05–0.95)', 'Target volume fraction (0.05–0.95)') }}</span><input class="input" type="number" min="0.05" max="0.95" step="0.05" v-model.number="tf.vol_frac" /></label>
        <label class="st-field">
          <span>{{ tr('材料', 'Material') }}</span>
          <select class="select" v-model="tf.material">
            <option v-if="!mats.length" value="pla">PLA</option>
            <option v-for="m in mats" :key="m.key" :value="m.key">{{ m.name }}</option>
          </select>
        </label>
        <label class="st-field">
          <span>{{ tr('固定面', 'Fixed face') }}</span>
          <select class="select" v-model="tf.fixed"><option v-for="o in FIX_OPTS" :key="o.v" :value="o.v">{{ o.t }}</option></select>
        </label>
        <label class="st-field">
          <span>{{ tr('加载面', 'Load face') }}</span>
          <select class="select" v-model="tf.load_face">
            <option value="auto">{{ tr('自动（顶面 z+）', 'Auto (top face z+)') }}</option>
            <option v-for="o in FIX_OPTS" :key="o.v" :value="o.v">{{ o.t }}</option>
          </select>
        </label>
        <label class="st-field"><span>Fx (N)</span><input class="input" type="number" step="1" v-model.number="tf.fx" /></label>
        <label class="st-field"><span>Fy (N)</span><input class="input" type="number" step="1" v-model.number="tf.fy" /></label>
        <label class="st-field"><span>Fz (N)</span><input class="input" type="number" step="1" v-model.number="tf.fz" /></label>
        <label class="st-field"><span>{{ tr('网格单元上限 (100–2000)', 'Max mesh elements (100–2000)') }}</span><input class="input" type="number" min="100" max="2000" step="100" v-model.number="tf.max_elems" /></label>
        <label class="st-field"><span>{{ tr('迭代次数 (3–60)', 'Iterations (3–60)') }}</span><input class="input" type="number" min="3" max="60" v-model.number="tf.iterations" /></label>
        <label class="st-field"><span>{{ tr('惩罚因子 (1.5–5)', 'Penalty factor (1.5–5)') }}</span><input class="input" type="number" min="1.5" max="5" step="0.5" v-model.number="tf.penalty" /></label>
        <label class="st-field"><span>{{ tr('滤波半径 (0.5–4)', 'Filter radius (0.5–4)') }}</span><input class="input" type="number" min="0.5" max="4" step="0.1" v-model.number="tf.filter_r" /></label>
        <label class="st-field"><span>{{ tr('移动限 (0.05–0.5)', 'Move limit (0.05–0.5)') }}</span><input class="input" type="number" min="0.05" max="0.5" step="0.05" v-model.number="tf.move" /></label>
        <label class="st-field"><span>{{ tr('实体阈值 (0.1–0.95)', 'Solid threshold (0.1–0.95)') }}</span><input class="input" type="number" min="0.1" max="0.95" step="0.05" v-model.number="tf.cutoff" /></label>
        <label class="st-field"><span>{{ tr('重力倍数 (g)', 'Gravity factor (g)') }}</span><input class="input" type="number" min="0" step="0.5" v-model.number="tf.gravity" /></label>
      </div>
      <div class="st-actions">
        <button class="btn btn-primary btn-sm" :disabled="loading" @click="runTopopt">
          <Icon name="target" :size="14" /> {{ loading ? tr('优化迭代中…', 'Optimizing…') : tr('开始拓扑优化', 'Run topology optimization') }}
        </button>
      </div>
      <div v-if="error" class="st-err">{{ error }}</div>

      <template v-if="res">
        <div class="st-kv" style="margin-top: 10px">
          <div><span>{{ tr('体积分数', 'Volume fraction') }}</span><b>{{ fmtNum(res.vol_frac, 2) }}{{ tr('（阈值 ', ' (threshold ') }}{{ res.cutoff }}{{ tr('）', ')') }}</b></div>
          <div><span>{{ tr('保留实体单元', 'Solid elements retained') }}</span><b>{{ res.solid_elements }} / {{ res.mesh?.elements }}</b></div>
          <div><span>{{ tr('结果体积', 'Result volume') }}</span><b>{{ fmtNum(res.volume_mm3, 0) }} mm³</b></div>
          <div><span>{{ tr('三角面数', 'Triangles') }}</span><b>{{ res.tri_count }}</b></div>
          <div><span>{{ tr('迭代', 'Iterations') }}</span><b>{{ res.iterations }}</b></div>
          <div><span>{{ tr('材料', 'Material') }}</span><b>{{ res.material?.name }}</b></div>
          <div><span>{{ tr('固定 / 加载', 'Fixed / Load') }}</span><b>{{ res.fixed }} / {{ res.load_face }}</b></div>
          <div><span>{{ tr('载荷', 'Load') }}</span><b>[{{ (res.force || []).join(', ') }}] N</b></div>
          <div><span>{{ tr('版本', 'Version') }}</span><b>v{{ res.version }}</b></div>
        </div>
        <div v-if="history.length" class="st-card" style="margin-top: 8px">
          <div class="st-row"><b>{{ tr('柔度收敛历史', 'Compliance convergence') }}</b><span class="dim grow" style="text-align: right">{{ fmtNum(history[0], 3) }} → {{ fmtNum(history[history.length - 1], 3) }}</span></div>
          <div class="st-row" style="gap: 3px; flex-wrap: wrap; margin-top: 6px">
            <span v-for="(h, i) in history" :key="i" class="st-pill" :title="tr(`第 ${i + 1} 次迭代`, `Iteration ${i + 1}`)">{{ fmtNum(h, 3) }}</span>
          </div>
        </div>
        <div v-if="res.note" class="st-note" style="margin-top: 8px">{{ res.note }}</div>
      </template>
    </template>

    <template v-else>
      <div class="st-note" style="margin-bottom: 8px">
        <b>{{ tr('晶格填充', 'Lattice Infill') }}</b>{{ tr('：把当前版本的实体包络盒替换为三周期极小曲面（TPMS）或杆系点阵，得到轻量化多孔结构预览。', ': replaces the solid bounding box of the current version with a triply periodic minimal surface (TPMS) or truss lattice to preview a lightweight porous structure.') }}
      </div>
      <div class="st-form">
        <label class="st-field wide">
          <span>{{ tr('晶格类型', 'Lattice type') }}</span>
          <select class="select" v-model="lf.kind">
            <option v-for="k in KINDS" :key="k.v" :value="k.v">{{ k.t }}</option>
          </select>
        </label>
        <label class="st-field"><span>{{ tr('胞元尺寸 (mm, 2–80)', 'Cell size (mm, 2–80)') }}</span><input class="input" type="number" min="2" max="80" step="1" v-model.number="lf.cell" /></label>
        <label class="st-field"><span>{{ tr('壁厚 / 杆径 (mm, 0.3–20)', 'Wall / strut thickness (mm, 0.3–20)') }}</span><input class="input" type="number" min="0.3" max="20" step="0.1" v-model.number="lf.thickness" /></label>
        <label class="st-field"><span>{{ tr('最大边长 (mm, 12–90)', 'Max edge length (mm, 12–90)') }}</span><input class="input" type="number" min="12" max="90" step="2" v-model.number="lf.max_dim" /></label>
      </div>
      <div class="st-actions">
        <button class="btn btn-primary btn-sm" :disabled="lLoading" @click="runLattice">
          <Icon name="box" :size="14" /> {{ lLoading ? tr('生成中…', 'Generating…') : tr('生成晶格', 'Generate lattice') }}
        </button>
      </div>
      <div v-if="lError" class="st-err">{{ lError }}</div>
      <template v-if="lRes">
        <div class="st-kv" style="margin-top: 10px">
          <div><span>{{ tr('类型', 'Type') }}</span><b>{{ lRes.kind_name }}</b></div>
          <div><span>{{ tr('胞元 / 壁厚', 'Cell / Wall') }}</span><b>{{ lRes.cell }} mm / {{ lRes.thickness }} mm</b></div>
          <div><span>{{ tr('体素网格', 'Voxel grid') }}</span><b>{{ (lRes.grid || []).join('×') }}{{ tr('（体素 ', ' (voxel ') }}{{ fmtNum(lRes.voxel, 2) }} mm{{ tr('）', ')') }}</b></div>
          <div><span>{{ tr('实体体素数', 'Solid voxels') }}</span><b>{{ lRes.solid_voxels }}</b></div>
          <div><span>{{ tr('实体占比', 'Solid fraction') }}</span><b>{{ fmtNum((lRes.solid_frac || 0) * 100, 1) }}%</b></div>
          <div><span>{{ tr('体积', 'Volume') }}</span><b>{{ fmtNum(lRes.volume_mm3, 0) }} mm³</b></div>
          <div><span>{{ tr('三角面数', 'Triangles') }}</span><b>{{ lRes.tri_count }}</b></div>
          <div><span>{{ tr('尺寸截断', 'Size truncated') }}</span><b>{{ lRes.truncated ? tr('是（超过 max_dim 已缩放）', 'Yes (exceeded max_dim, scaled)') : tr('否', 'No') }}</b></div>
          <div><span>{{ tr('版本', 'Version') }}</span><b>v{{ lRes.version }}</b></div>
        </div>
      </template>
    </template>
  </div>
</template>
