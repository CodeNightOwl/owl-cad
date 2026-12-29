<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api, fmtNum } from '../../api'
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

const FIX_OPTS = [
  { v: 'x-', t: 'X− 面' }, { v: 'x+', t: 'X+ 面' }, { v: 'y-', t: 'Y− 面' }, { v: 'y+', t: 'Y+ 面' },
  { v: 'z-', t: 'Z− 面（底面）' }, { v: 'z+', t: 'Z+ 面（顶面）' },
]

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
      ctx.preview({ preview: r.preview, title: '拓扑优化结果', note: `体积分数 ${fmtNum(r.result?.vol_frac, 2)}，保留 ${r.result?.solid_elements} 个单元`, source: 'topopt', canApply: false })
    }
    toast(`拓扑优化完成：保留 ${r.result?.solid_elements} 个实体单元`, 'ok')
  } catch (e) {
    error.value = errText(e, '拓扑优化失败')
  } finally {
    loading.value = false
  }
}

// ── 晶格填充 ──
const lLoading = ref(false)
const lError = ref('')
const lRes = ref<any>(null)
const lf = reactive({ kind: 'gyroid', cell: 12, thickness: 1.5, max_dim: 44 })
const KINDS = [
  { v: 'gyroid', t: 'Gyroid 三周期极小曲面' },
  { v: 'diamond', t: 'Diamond 金刚石曲面' },
  { v: 'schwarz', t: 'Schwarz P 曲面' },
  { v: 'cubic', t: '正交杆系（立方点阵）' },
]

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
      ctx.preview({ preview: r.preview, title: `晶格填充：${r.result?.kind_name || lf.kind}`, note: `胞元 ${r.result?.cell} mm，壁厚 ${r.result?.thickness} mm，实体占比 ${fmtNum((r.result?.solid_frac || 0) * 100, 1)}%`, source: 'lattice', canApply: false })
    }
    toast(`晶格生成完成：${r.result?.solid_voxels} 体素，${r.result?.tri_count} 三角面`, 'ok')
  } catch (e) {
    lError.value = errText(e, '晶格生成失败')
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
      <button :class="{ active: sub === 'topopt' }" @click="sub = 'topopt'">拓扑优化</button>
      <button :class="{ active: sub === 'lattice' }" @click="sub = 'lattice'">晶格填充</button>
    </div>

    <template v-if="sub === 'topopt'">
      <div class="st-note" style="margin-bottom: 8px">
        <b>SIMP 变密度拓扑优化</b>：在给定载荷与约束下，按体积分数目标迭代删除低效材料，得到轻量化传力路径。结果以预览形式送入 3D 视图（不会改动当前版本）。
      </div>
      <div class="st-form">
        <label class="st-field"><span>体积分数目标 (0.05–0.95)</span><input class="input" type="number" min="0.05" max="0.95" step="0.05" v-model.number="tf.vol_frac" /></label>
        <label class="st-field">
          <span>材料</span>
          <select class="select" v-model="tf.material">
            <option v-if="!mats.length" value="pla">PLA</option>
            <option v-for="m in mats" :key="m.key" :value="m.key">{{ m.name }}</option>
          </select>
        </label>
        <label class="st-field">
          <span>固定面</span>
          <select class="select" v-model="tf.fixed"><option v-for="o in FIX_OPTS" :key="o.v" :value="o.v">{{ o.t }}</option></select>
        </label>
        <label class="st-field">
          <span>加载面</span>
          <select class="select" v-model="tf.load_face">
            <option value="auto">自动（顶面 z+）</option>
            <option v-for="o in FIX_OPTS" :key="o.v" :value="o.v">{{ o.t }}</option>
          </select>
        </label>
        <label class="st-field"><span>Fx (N)</span><input class="input" type="number" step="1" v-model.number="tf.fx" /></label>
        <label class="st-field"><span>Fy (N)</span><input class="input" type="number" step="1" v-model.number="tf.fy" /></label>
        <label class="st-field"><span>Fz (N)</span><input class="input" type="number" step="1" v-model.number="tf.fz" /></label>
        <label class="st-field"><span>网格单元上限 (100–2000)</span><input class="input" type="number" min="100" max="2000" step="100" v-model.number="tf.max_elems" /></label>
        <label class="st-field"><span>迭代次数 (3–60)</span><input class="input" type="number" min="3" max="60" v-model.number="tf.iterations" /></label>
        <label class="st-field"><span>惩罚因子 (1.5–5)</span><input class="input" type="number" min="1.5" max="5" step="0.5" v-model.number="tf.penalty" /></label>
        <label class="st-field"><span>滤波半径 (0.5–4)</span><input class="input" type="number" min="0.5" max="4" step="0.1" v-model.number="tf.filter_r" /></label>
        <label class="st-field"><span>移动限 (0.05–0.5)</span><input class="input" type="number" min="0.05" max="0.5" step="0.05" v-model.number="tf.move" /></label>
        <label class="st-field"><span>实体阈值 (0.1–0.95)</span><input class="input" type="number" min="0.1" max="0.95" step="0.05" v-model.number="tf.cutoff" /></label>
        <label class="st-field"><span>重力倍数 (g)</span><input class="input" type="number" min="0" step="0.5" v-model.number="tf.gravity" /></label>
      </div>
      <div class="st-actions">
        <button class="btn btn-primary btn-sm" :disabled="loading" @click="runTopopt">
          <Icon name="target" :size="14" /> {{ loading ? '优化迭代中…' : '开始拓扑优化' }}
        </button>
      </div>
      <div v-if="error" class="st-err">{{ error }}</div>

      <template v-if="res">
        <div class="st-kv" style="margin-top: 10px">
          <div><span>体积分数</span><b>{{ fmtNum(res.vol_frac, 2) }}（阈值 {{ res.cutoff }}）</b></div>
          <div><span>保留实体单元</span><b>{{ res.solid_elements }} / {{ res.mesh?.elements }}</b></div>
          <div><span>结果体积</span><b>{{ fmtNum(res.volume_mm3, 0) }} mm³</b></div>
          <div><span>三角面数</span><b>{{ res.tri_count }}</b></div>
          <div><span>迭代</span><b>{{ res.iterations }}</b></div>
          <div><span>材料</span><b>{{ res.material?.name }}</b></div>
          <div><span>固定 / 加载</span><b>{{ res.fixed }} / {{ res.load_face }}</b></div>
          <div><span>载荷</span><b>[{{ (res.force || []).join(', ') }}] N</b></div>
          <div><span>版本</span><b>v{{ res.version }}</b></div>
        </div>
        <div v-if="history.length" class="st-card" style="margin-top: 8px">
          <div class="st-row"><b>柔度收敛历史</b><span class="dim grow" style="text-align: right">{{ fmtNum(history[0], 3) }} → {{ fmtNum(history[history.length - 1], 3) }}</span></div>
          <div class="st-row" style="gap: 3px; flex-wrap: wrap; margin-top: 6px">
            <span v-for="(h, i) in history" :key="i" class="st-pill" :title="`第 ${i + 1} 次迭代`">{{ fmtNum(h, 3) }}</span>
          </div>
        </div>
        <div v-if="res.note" class="st-note" style="margin-top: 8px">{{ res.note }}</div>
      </template>
    </template>

    <template v-else>
      <div class="st-note" style="margin-bottom: 8px">
        <b>晶格填充</b>：把当前版本的实体包络盒替换为三周期极小曲面（TPMS）或杆系点阵，得到轻量化多孔结构预览。
      </div>
      <div class="st-form">
        <label class="st-field wide">
          <span>晶格类型</span>
          <select class="select" v-model="lf.kind">
            <option v-for="k in KINDS" :key="k.v" :value="k.v">{{ k.t }}</option>
          </select>
        </label>
        <label class="st-field"><span>胞元尺寸 (mm, 2–80)</span><input class="input" type="number" min="2" max="80" step="1" v-model.number="lf.cell" /></label>
        <label class="st-field"><span>壁厚 / 杆径 (mm, 0.3–20)</span><input class="input" type="number" min="0.3" max="20" step="0.1" v-model.number="lf.thickness" /></label>
        <label class="st-field"><span>最大边长 (mm, 12–90)</span><input class="input" type="number" min="12" max="90" step="2" v-model.number="lf.max_dim" /></label>
      </div>
      <div class="st-actions">
        <button class="btn btn-primary btn-sm" :disabled="lLoading" @click="runLattice">
          <Icon name="box" :size="14" /> {{ lLoading ? '生成中…' : '生成晶格' }}
        </button>
      </div>
      <div v-if="lError" class="st-err">{{ lError }}</div>
      <template v-if="lRes">
        <div class="st-kv" style="margin-top: 10px">
          <div><span>类型</span><b>{{ lRes.kind_name }}</b></div>
          <div><span>胞元 / 壁厚</span><b>{{ lRes.cell }} mm / {{ lRes.thickness }} mm</b></div>
          <div><span>体素网格</span><b>{{ (lRes.grid || []).join('×') }}（体素 {{ fmtNum(lRes.voxel, 2) }} mm）</b></div>
          <div><span>实体体素数</span><b>{{ lRes.solid_voxels }}</b></div>
          <div><span>实体占比</span><b>{{ fmtNum((lRes.solid_frac || 0) * 100, 1) }}%</b></div>
          <div><span>体积</span><b>{{ fmtNum(lRes.volume_mm3, 0) }} mm³</b></div>
          <div><span>三角面数</span><b>{{ lRes.tri_count }}</b></div>
          <div><span>尺寸截断</span><b>{{ lRes.truncated ? '是（超过 max_dim 已缩放）' : '否' }}</b></div>
          <div><span>版本</span><b>v{{ lRes.version }}</b></div>
        </div>
      </template>
    </template>
  </div>
</template>
