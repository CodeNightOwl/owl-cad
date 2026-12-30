<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { api, downloadWithName, fmtNum, type SheetCompute, type SheetTable } from '../../api'
import { tr } from '../../i18n'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import { useStudio, errText, clone } from './ctx'

const ctx = useStudio()

const loading = ref(false)
const error = ref('')
const busy = ref('')
const table = ref<SheetTable>({ material: 'spcc', thickness: 1.5, k_factor: 0.4, bend_r: 1.5, bends: [], holes: [] })
const result = ref<SheetCompute | null>(null)
const dirty = ref(false)

const MATERIALS = computed(() => [
  { v: 'spcc', t: tr('SPCC 冷轧板', 'SPCC cold-rolled steel') },
  { v: 'sgcc', t: tr('SGCC 镀锌板', 'SGCC galvanized steel') },
  { v: 'secc', t: tr('SECC 电镀锌板', 'SECC electro-galvanized steel') },
  { v: 'al5052', t: tr('AL5052 铝板', 'AL5052 aluminum') },
  { v: 'al6061', t: tr('AL6061 铝板', 'AL6061 aluminum') },
  { v: 'sus304', t: tr('SUS304 不锈钢', 'SUS304 stainless steel') },
  { v: 'sus301', t: tr('SUS301 不锈钢', 'SUS301 stainless steel') },
  { v: 'brass', t: tr('黄铜', 'Brass') },
  { v: 'copper', t: tr('紫铜', 'Copper') },
])

function ensureShape(t: SheetTable) {
  if (!t.bends) t.bends = []
  if (!t.holes) t.holes = []
  return t
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const r = await api.get<{ table: SheetTable; result: SheetCompute }>(`/api/projects/${ctx.pid.value}/sheet`)
    table.value = ensureShape(clone(r.table))
    result.value = r.result
    dirty.value = false
  } catch (e) {
    error.value = errText(e, tr('加载钣金参数失败', 'Failed to load sheet metal settings'))
  } finally {
    loading.value = false
  }
}
watch(ctx.pid, load)
watch(ctx.version, () => {
  if (dirty.value) return
  load()
})
onMounted(load)

function changed() {
  dirty.value = true
}

async function calc() {
  busy.value = 'calc'
  try {
    const r = await api.post<{ ok: boolean; result: SheetCompute }>(`/api/projects/${ctx.pid.value}/sheet/calc`, { table: table.value })
    result.value = r.result
    toast(tr('已重新计算', 'Recalculated'), 'ok')
  } catch (e) {
    toast(errText(e, tr('计算失败', 'Calculation failed')), 'error', 5000)
  } finally {
    busy.value = ''
  }
}

async function save() {
  busy.value = 'save'
  try {
    const r = await api.put<{ ok: boolean; table: SheetTable; result: SheetCompute }>(`/api/projects/${ctx.pid.value}/sheet`, { table: table.value })
    table.value = ensureShape(clone(r.table))
    result.value = r.result
    dirty.value = false
    toast(tr('折弯表已保存', 'Bend table saved'), 'ok')
  } catch (e) {
    toast(errText(e, tr('保存失败', 'Save failed')), 'error', 5000)
  } finally {
    busy.value = ''
  }
}

function exportCsv() {
  downloadWithName(`/api/projects/${ctx.pid.value}/sheet/export.csv`, 'sheet.csv')
}

function addBend() {
  table.value.bends.push({
    name: tr(`折弯${table.value.bends.length + 1}`, `Bend ${table.value.bends.length + 1}`),
    angle: 90,
    r: table.value.bend_r || table.value.thickness,
    k: table.value.k_factor,
    flange_a: 30,
    flange_b: 30,
  })
  changed()
}

function removeBend(i: number) {
  table.value.bends.splice(i, 1)
  changed()
}

function addHole() {
  table.value.holes.push({ name: tr(`孔${table.value.holes.length + 1}`, `Hole ${table.value.holes.length + 1}`), d: 5, to_bend: 12 })
  changed()
}

function removeHole(i: number) {
  table.value.holes.splice(i, 1)
  changed()
}

const bendsRes = computed(() => result.value?.bends || [])
const holesRes = computed(() => result.value?.holes || [])
const warnings = computed(() => result.value?.warnings || [])
</script>

<template>
  <div class="st-sec">
    <div class="st-row">
      <div class="st-note grow">
        {{ tr('钣金折弯展开：按 K 因子计算 BA / BD / 展开长度，检查折弯间距与孔到折弯边距。', 'Sheet metal bend unfolding: computes BA / BD / flat length using the K-factor, and checks bend spacing and hole-to-bend distances.') }}
      </div>
      <button class="btn btn-sm" :disabled="!!busy" @click="exportCsv"><Icon name="download" :size="14" /> {{ tr('导出 CSV', 'Export CSV') }}</button>
    </div>
    <div v-if="error" class="st-err">{{ error }}</div>
    <div v-if="loading && !result" class="st-empty"><span class="spin" /> {{ tr('加载中…', 'Loading…') }}</div>
    <template v-else>
      <div class="st-row st-form">
        <label class="st-field">
          <span>{{ tr('材料', 'Material') }}</span>
          <select class="select" v-model="table.material" @change="changed">
            <option v-for="m in MATERIALS" :key="m.v" :value="m.v">{{ m.t }}</option>
          </select>
        </label>
        <label class="st-field">
          <span>{{ tr('板厚 T (mm)', 'Thickness T (mm)') }}</span>
          <input class="input" type="number" step="0.1" min="0.3" v-model.number="table.thickness" @input="changed" />
        </label>
        <label class="st-field">
          <span>{{ tr('默认 K 因子', 'Default K-factor') }}</span>
          <input class="input" type="number" step="0.01" min="0" max="1" v-model.number="table.k_factor" @input="changed" />
        </label>
        <label class="st-field">
          <span>{{ tr('默认内 R (mm)', 'Default inside radius (mm)') }}</span>
          <input class="input" type="number" step="0.1" min="0" v-model.number="table.bend_r" @input="changed" />
        </label>
      </div>
      <div class="st-actions">
        <button class="btn btn-sm" :disabled="!!busy" @click="calc"><Icon name="refresh" :size="14" /> {{ tr('计算', 'Calculate') }}</button>
        <button class="btn btn-primary btn-sm" :disabled="!!busy || !dirty" @click="save"><Icon name="save" :size="14" /> {{ tr('保存折弯表', 'Save bend table') }}</button>
        <span v-if="dirty" class="st-pill warn">{{ tr('有未保存修改', 'Unsaved changes') }}</span>
        <span v-if="result" class="dim">{{ tr(`推荐最小内 R：${fmtNum(result.min_bend_r, 2)} mm`, `Recommended min inside radius: ${fmtNum(result.min_bend_r, 2)} mm`) }}</span>
      </div>

      <div class="st-row" style="justify-content: space-between; margin-top: 10px">
        <b>{{ tr('折弯列表', 'Bends') }}</b>
        <button class="btn btn-sm" @click="addBend"><Icon name="plus" :size="14" /> {{ tr('添加折弯', 'Add bend') }}</button>
      </div>
      <div v-if="!table.bends.length" class="st-empty">{{ tr('暂无折弯，点击「添加折弯」。', 'No bends yet. Click "Add bend".') }}</div>
      <div v-for="(b, i) in table.bends" :key="i" class="st-card">
        <div class="st-row st-form">
          <label class="st-field">
            <span>{{ tr('名称', 'Name') }}</span>
            <input class="input st-input-sm" v-model="b.name" @input="changed" />
          </label>
          <label class="st-field">
            <span>{{ tr('角度 (°)', 'Angle (°)') }}</span>
            <input class="input st-input-sm" type="number" step="1" v-model.number="b.angle" @input="changed" />
          </label>
          <label class="st-field">
            <span>{{ tr('内 R (mm)', 'Inside R (mm)') }}</span>
            <input class="input st-input-sm" type="number" step="0.1" v-model.number="b.r" @input="changed" />
          </label>
          <label class="st-field">
            <span>{{ tr('K 因子', 'K-factor') }}</span>
            <input class="input st-input-sm" type="number" step="0.01" v-model.number="b.k" @input="changed" />
          </label>
          <label class="st-field">
            <span>{{ tr('法兰 A (mm)', 'Flange A (mm)') }}</span>
            <input class="input st-input-sm" type="number" step="1" v-model.number="b.flange_a" @input="changed" />
          </label>
          <label class="st-field">
            <span>{{ tr('法兰 B (mm)', 'Flange B (mm)') }}</span>
            <input class="input st-input-sm" type="number" step="1" v-model.number="b.flange_b" @input="changed" />
          </label>
          <button class="btn btn-sm btn-ghost btn-icon" :title="tr('删除折弯', 'Delete bend')" @click="removeBend(i)"><Icon name="trash" :size="14" /></button>
        </div>
      </div>

      <div class="st-row" style="justify-content: space-between; margin-top: 10px">
        <b>{{ tr('孔位检查', 'Hole check') }}</b>
        <button class="btn btn-sm" @click="addHole"><Icon name="plus" :size="14" /> {{ tr('添加孔', 'Add hole') }}</button>
      </div>
      <div v-if="!table.holes.length" class="st-empty">{{ tr('暂无孔位。', 'No holes yet.') }}</div>
      <div v-for="(h, i) in table.holes" :key="'h' + i" class="st-card">
        <div class="st-row st-form">
          <label class="st-field">
            <span>{{ tr('名称', 'Name') }}</span>
            <input class="input st-input-sm" v-model="h.name" @input="changed" />
          </label>
          <label class="st-field">
            <span>{{ tr('孔径 d (mm)', 'Hole diameter d (mm)') }}</span>
            <input class="input st-input-sm" type="number" step="0.5" v-model.number="h.d" @input="changed" />
          </label>
          <label class="st-field">
            <span>{{ tr('孔心到折弯线 (mm)', 'Hole center to bend line (mm)') }}</span>
            <input class="input st-input-sm" type="number" step="1" v-model.number="h.to_bend" @input="changed" />
          </label>
          <button class="btn btn-sm btn-ghost btn-icon" :title="tr('删除孔', 'Delete hole')" @click="removeHole(i)"><Icon name="trash" :size="14" /></button>
        </div>
      </div>

      <template v-if="result">
        <div class="st-kv" style="margin-top: 12px">
          <div><span>{{ tr('总 BA', 'Total BA') }}</span><b>{{ fmtNum(result.total_ba, 2) }} mm</b></div>
          <div><span>{{ tr('总 BD', 'Total BD') }}</span><b>{{ fmtNum(result.total_bd, 2) }} mm</b></div>
          <div><span>{{ tr('展开长度（外尺寸链）', 'Flat length (outer chain)') }}</span><b>{{ fmtNum(result.flat_length_chain, 2) }} mm</b></div>
          <div><span>{{ tr('展开长度（逐条累加）', 'Flat length (per-bend sum)') }}</span><b>{{ fmtNum(result.flat_length_sum, 2) }} mm</b></div>
        </div>
        <div v-if="warnings.length" class="st-sec" style="margin-top: 10px">
          <b>{{ tr(`警告（${warnings.length}）`, `Warnings (${warnings.length})`) }}</b>
          <div v-for="(w, i) in warnings" :key="i" class="st-pill err" style="margin-top: 4px; display: inline-block">{{ w }}</div>
        </div>
        <div v-else class="st-ok" style="margin-top: 8px"><Icon name="check" :size="14" /> {{ tr('未发现折弯/孔位干涉警告', 'No bend/hole interference warnings') }}</div>

        <div v-if="bendsRes.length" class="st-table-wrap" style="margin-top: 10px">
          <table class="st-table">
            <thead>
              <tr><th>#</th><th>{{ tr('名称', 'Name') }}</th><th>{{ tr('角度', 'Angle') }}</th><th>{{ tr('内 R', 'Inside R') }}</th><th>K</th><th>{{ tr('法兰 A', 'Flange A') }}</th><th>{{ tr('法兰 B', 'Flange B') }}</th><th>BA</th><th>BD</th><th>{{ tr('展开长', 'Flat length') }}</th></tr>
            </thead>
            <tbody>
              <tr v-for="b in bendsRes" :key="b.index">
                <td>{{ b.index }}</td><td>{{ b.name }}</td><td>{{ fmtNum(b.angle, 1) }}°</td><td>{{ fmtNum(b.r, 2) }}</td>
                <td>{{ fmtNum(b.k, 2) }}</td><td>{{ fmtNum(b.flange_a, 1) }}</td><td>{{ fmtNum(b.flange_b, 1) }}</td>
                <td>{{ fmtNum(b.ba, 2) }}</td><td>{{ fmtNum(b.bd, 2) }}</td><td><b>{{ fmtNum(b.flat_len, 2) }}</b></td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-if="holesRes.length" class="st-table-wrap" style="margin-top: 10px">
          <table class="st-table">
            <thead><tr><th>{{ tr('孔', 'Hole') }}</th><th>{{ tr('孔径', 'Diameter') }}</th><th>{{ tr('到折弯线', 'To bend line') }}</th><th>{{ tr('边距', 'Edge distance') }}</th><th>{{ tr('最小边距', 'Min edge distance') }}</th><th>{{ tr('结果', 'Result') }}</th></tr></thead>
            <tbody>
              <tr v-for="(h, i) in holesRes" :key="i">
                <td>{{ h.name || tr(`孔${i + 1}`, `Hole ${i + 1}`) }}</td><td>{{ fmtNum(h.d, 2) }}</td>
                <td>{{ h.dist_bend == null ? '—' : fmtNum(Number(h.dist_bend), 1) }}</td>
                <td>{{ h.edge_dist == null ? '—' : fmtNum(h.edge_dist, 2) }}</td>
                <td>{{ fmtNum(h.min_edge, 2) }}</td>
                <td><span class="st-pill" :class="h.ok ? 'ok' : 'err'">{{ h.ok ? tr('合格', 'Pass') : tr('不足', 'Insufficient') }}</span></td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-if="result.formula" class="st-note" style="margin-top: 8px">
          {{ tr(`公式：BA = ${result.formula.BA}；BD = ${result.formula.BD}；展开 = ${result.formula.flat}`, `Formula: BA = ${result.formula.BA}; BD = ${result.formula.BD}; Flat = ${result.formula.flat}`) }}
        </div>
      </template>
    </template>
  </div>
</template>
