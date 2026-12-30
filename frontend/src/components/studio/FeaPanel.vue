<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api, fmtNum } from '../../api'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import { useStudio, errText } from './ctx'
import { tr } from '../../i18n'

const ctx = useStudio()
const materials = ref<Array<{ key: string; name: string; kind: string; E: number; nu: number; yield: number; rho: number }>>([])
const faces = ref<any[]>([])
const loading = ref(false)
const error = ref('')
const res = ref<any>(null)
const f = reactive({ material: 'pla', fixed: 'auto', load_face: 'auto', fx: 0, fy: 0, fz: -10, max_elems: 1200, gravity: 0 })

const FIX_OPTS = computed(() => [
  { v: 'auto', t: tr('自动（底面 x-）', 'Auto (bottom face x-)') },
  { v: 'x-', t: tr('X− 面', 'X− face') }, { v: 'x+', t: tr('X+ 面', 'X+ face') }, { v: 'y-', t: tr('Y− 面', 'Y− face') }, { v: 'y+', t: tr('Y+ 面', 'Y+ face') },
  { v: 'z-', t: tr('Z− 面（底面）', 'Z− face (bottom)') }, { v: 'z+', t: tr('Z+ 面（顶面）', 'Z+ face (top)') },
])

const faceOpts = computed(() => {
  const out: Array<{ v: string; t: string }> = [{ v: 'auto', t: tr('自动（顶面 z+）', 'Auto (top face z+)') }]
  for (const x of faces.value) {
    const id = typeof x === 'string' ? x : (x?.face || x?.id || x?.key)
    if (id == null) continue
    const label = typeof x === 'string' ? x : (x?.label || x?.name || String(id))
    const tag = x?.area != null ? tr(`（${fmtNum(x.area, 0)} mm²）`, ` (${fmtNum(x.area, 0)} mm²)`) : ''
    out.push({ v: String(id), t: `${label}${tag}` })
  }
  return out
})

async function init() {
  error.value = ''
  try {
    const r = await api.get<any>(`/api/projects/${ctx.pid.value}/fea/materials`)
    materials.value = r.materials || []
    faces.value = r.faces || []
    if (materials.value.length && !materials.value.some((m) => m.key === f.material)) f.material = materials.value[0].key
  } catch (e) {
    error.value = errText(e, tr('材料库加载失败', 'Failed to load material library'))
  }
}

async function run() {
  if (loading.value) return
  loading.value = true
  error.value = ''
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/fea`, {
      material: f.material,
      fixed: f.fixed,
      load_face: f.load_face,
      force: [Number(f.fx) || 0, Number(f.fy) || 0, Number(f.fz) || 0],
      max_elems: Math.max(100, Math.min(3000, Number(f.max_elems) || 1200)),
      gravity: Number(f.gravity) || 0,
      version: ctx.version.value || null,
    })
    res.value = r
    toast(tr(`静力分析完成：${r.verdict}`, `Static analysis complete: ${r.verdict}`), r.safety_factor != null && r.safety_factor < 1 ? 'error' : 'ok')
  } catch (e) {
    error.value = errText(e, tr('有限元分析失败', 'FEA failed'))
  } finally {
    loading.value = false
  }
}

const histMax = computed(() => {
  const h = res.value?.vm_hist
  return Array.isArray(h) && h.length ? Math.max(1, ...h) : 1
})
const verdictCls = computed(() => {
  const s = String(res.value?.verdict || '')
  if (/安全|合格|通过|ok/i.test(s)) return 'ok'
  if (/危|失|不|fail|危险/i.test(s)) return 'err'
  return 'warn'
})

watch(() => ctx.pid.value, () => { res.value = null; init() })
onMounted(init)
</script>

<template>
  <div class="st-sec">
    <div class="st-note" style="margin-bottom: 8px">
      {{ tr('体素化四面体/六面体有限元静力分析：指定固定面、加载面与载荷（N），计算最大位移、最大 von Mises 应力与安全系数。适合快速校核外壳/支架的强度与刚度。', 'Voxelized tetrahedral/hexahedral static FEA: specify the fixed face, load face and load (N) to compute max displacement, max von Mises stress and safety factor. Ideal for quick strength and stiffness checks on enclosures and brackets.') }}
    </div>

    <div class="st-form">
      <label class="st-field">
        <span>{{ tr('材料', 'Material') }}</span>
        <select class="select" v-model="f.material">
          <option v-for="m in materials" :key="m.key" :value="m.key">{{ m.name }}{{ tr(`（E=${fmtNum(m.E / 1000, 1)} GPa，σy=${m.yield} MPa）`, ` (E=${fmtNum(m.E / 1000, 1)} GPa, σy=${m.yield} MPa)`) }}</option>
        </select>
      </label>
      <label class="st-field">
        <span>{{ tr('固定面', 'Fixed face') }}</span>
        <select class="select" v-model="f.fixed">
          <option v-for="o in FIX_OPTS" :key="o.v" :value="o.v">{{ o.t }}</option>
        </select>
      </label>
      <label class="st-field">
        <span>{{ tr('加载面', 'Load face') }}</span>
        <select class="select" v-model="f.load_face">
          <option v-for="o in faceOpts" :key="o.v" :value="o.v">{{ o.t }}</option>
        </select>
      </label>
      <label class="st-field"><span>Fx (N)</span><input class="input" type="number" step="1" v-model.number="f.fx" /></label>
      <label class="st-field"><span>Fy (N)</span><input class="input" type="number" step="1" v-model.number="f.fy" /></label>
      <label class="st-field"><span>Fz (N)</span><input class="input" type="number" step="1" v-model.number="f.fz" /></label>
      <label class="st-field"><span>{{ tr('网格单元上限', 'Max mesh elements') }}</span><input class="input" type="number" min="100" max="3000" step="100" v-model.number="f.max_elems" /></label>
      <label class="st-field"><span>{{ tr('重力倍数 (g)', 'Gravity factor (g)') }}</span><input class="input" type="number" min="0" step="0.5" v-model.number="f.gravity" /></label>
    </div>
    <div class="st-actions">
      <button class="btn btn-primary btn-sm" :disabled="loading" @click="run">
        <Icon name="activity" :size="14" /> {{ loading ? tr('求解中…', 'Solving…') : tr('开始分析', 'Run analysis') }}
      </button>
      <span class="dim">{{ tr(`基于当前版本 v${ctx.version.value} 的几何体`, `Geometry of current version v${ctx.version.value}`) }}</span>
    </div>
    <div v-if="error" class="st-err">{{ error }}</div>

    <template v-if="res">
      <div class="st-card" style="margin-top: 10px">
        <div class="st-row" style="gap: 8px; align-items: center">
          <span class="st-pill" :class="verdictCls">{{ res.verdict }}</span>
          <span class="dim">{{ tr('安全系数', 'Safety factor') }}</span>
          <b style="font-size: 18px">{{ fmtNum(res.safety_factor, 2) }}</b>
          <span class="grow" />
          <span class="dim" style="font-size: 12px">{{ res.material?.name }}</span>
        </div>
      </div>
      <div class="st-kv" style="margin-top: 8px">
        <div><span>{{ tr('最大位移', 'Max displacement') }}</span><b>{{ fmtNum(res.max_disp, 4) }} mm</b></div>
        <div><span>{{ tr('最大应力 (vM)', 'Max stress (vM)') }}</span><b>{{ fmtNum(res.max_vm_mpa, 2) }} MPa</b></div>
        <div><span>{{ tr('最大应力位置', 'Max stress location') }}</span><b>{{ (res.max_vm_center || []).map((v: number) => fmtNum(v, 1)).join(', ') }}</b></div>
        <div><span>{{ tr('材料屈服', 'Yield strength') }}</span><b>{{ res.material?.yield }} MPa</b></div>
        <div><span>{{ tr('弹性模量', 'Elastic modulus') }}</span><b>{{ fmtNum(res.material?.E, 0) }} MPa</b></div>
        <div><span>{{ tr('泊松比', "Poisson's ratio") }}</span><b>{{ res.material?.nu }}</b></div>
        <div><span>{{ tr('网格', 'Mesh') }}</span><b>{{ tr(`${res.mesh?.elements} 单元 / ${res.mesh?.nodes} 节点`, `${res.mesh?.elements} elements / ${res.mesh?.nodes} nodes`) }}</b></div>
        <div><span>{{ tr('网格尺寸', 'Mesh size') }}</span><b>{{ fmtNum(res.mesh?.h, 2) }} mm{{ tr(`（${(res.mesh?.grid || []).join('×')}）`, ` (${(res.mesh?.grid || []).join('×')})`) }}</b></div>
        <div><span>{{ tr('固定 / 加载', 'Fixed / Load') }}</span><b>{{ res.fixed }} / {{ res.load_face }}</b></div>
        <div><span>{{ tr('载荷', 'Load') }}</span><b>[{{ (res.force || []).join(', ') }}] N</b></div>
        <div><span>{{ tr('重力', 'Gravity') }}</span><b>{{ res.gravity }} g</b></div>
        <div><span>{{ tr('版本', 'Version') }}</span><b>v{{ res.version }}</b></div>
      </div>

      <div v-if="res.vm_hist?.length" class="st-card" style="margin-top: 8px">
        <div class="st-row"><b>{{ tr(`von Mises 应力分布（${res.vm_hist.length} 档）`, `von Mises stress distribution (${res.vm_hist.length} bins)`) }}</b></div>
        <div style="display: flex; align-items: flex-end; gap: 4px; height: 80px; margin-top: 8px">
          <div v-for="(h, i) in res.vm_hist" :key="i" :title="tr(`${h} 个单元`, `${h} elements`)" style="flex: 1; background: var(--brand); border-radius: 3px 3px 0 0; opacity: 0.85" :style="{ height: Math.max(2, (h / histMax) * 100) + '%' }"></div>
        </div>
      </div>

      <div v-if="res.reaction" class="st-kv" style="margin-top: 8px">
        <div><span>{{ tr('支反力', 'Reaction force') }}</span><b class="st-mono">{{ typeof res.reaction === 'object' ? JSON.stringify(res.reaction) : res.reaction }}</b></div>
      </div>
      <div v-if="res.warnings?.length" class="st-card" style="margin-top: 8px; border-color: #f59e0b">
        <b style="font-size: 12.5px">{{ tr('提示', 'Notes') }}</b>
        <ul style="margin: 6px 0 0; padding-left: 18px; font-size: 12.5px; line-height: 1.7">
          <li v-for="(w, i) in res.warnings" :key="i">{{ w }}</li>
        </ul>
      </div>
      <div v-if="res.voxels?.length" class="dim" style="margin-top: 8px; font-size: 11.5px">{{ tr(`已返回 ${res.voxels.length} 个采样单元用于着色显示。`, `${res.voxels.length} sampled elements returned for color display.`) }}</div>
    </template>
  </div>
</template>
