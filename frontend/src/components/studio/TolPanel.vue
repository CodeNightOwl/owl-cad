<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { api, fmtNum } from '../../api'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import { useStudio, errText } from './ctx'

interface DimRow { name: string; nominal: number; plus: number; minus: number; dist: string; sens: number }

const ctx = useStudio()
const dims = ref<DimRow[]>([
  { name: 'A', nominal: 20, plus: 0.1, minus: 0.1, dist: 'normal', sens: 1 },
  { name: 'B', nominal: 15, plus: 0.08, minus: 0.08, dist: 'normal', sens: 1 },
])
const useTarget = ref(false)
const target = reactive({ nominal: 35, plus: 0.3, minus: 0.3 })
const samples = ref(20000)
const loading = ref(false)
const error = ref('')
const res = ref<any>(null)

const DISTS: Array<{ k: string; t: string }> = [
  { k: 'normal', t: '正态' },
  { k: 'uniform', t: '均匀' },
  { k: 'triangular', t: '三角' },
]

function addRow() {
  const n = String.fromCharCode(65 + (dims.value.length % 26))
  dims.value.push({ name: n, nominal: 10, plus: 0.1, minus: 0.1, dist: 'normal', sens: 1 })
}
function delRow(i: number) {
  if (dims.value.length <= 1) return
  dims.value.splice(i, 1)
}

const histMax = computed(() => {
  const h = res.value?.mc?.hist
  return Array.isArray(h) && h.length ? Math.max(1, ...h) : 1
})

async function run() {
  if (loading.value) return
  if (!dims.value.length) { toast('请至少添加一个尺寸', 'info'); return }
  loading.value = true
  error.value = ''
  try {
    const stack: any = {
      dims: dims.value.map((d) => ({
        name: d.name, nominal: Number(d.nominal) || 0, plus: Math.abs(Number(d.plus) || 0),
        minus: Math.abs(Number(d.minus) || 0), dist: d.dist, sens: Number(d.sens) || 1,
      })),
    }
    if (useTarget.value) stack.target = { nominal: Number(target.nominal) || 0, plus: Math.abs(Number(target.plus) || 0), minus: Math.abs(Number(target.minus) || 0) }
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/tolerance`, { stack, samples: Math.max(2000, Math.min(100000, Number(samples.value) || 20000)) })
    res.value = r
    toast(useTarget.value ? `公差链分析完成：合格率 ${fmtNum(r.yield, 2)}%` : '公差链分析完成', 'ok')
  } catch (e) {
    error.value = errText(e, '公差链分析失败')
  } finally {
    loading.value = false
  }
}

onMounted(() => { /* 手动运行 */ })
</script>

<template>
  <div class="st-sec">
    <div class="st-note" style="margin-bottom: 8px">
      尺寸链分析：极值法（WC）、均方根法（RSS）与蒙特卡洛仿真（MC），给出合格率、PPM、Cp/Cpk 与各尺寸贡献度。公差可不对称；灵敏度 sens 表示该尺寸对封闭环的影响方向（±1）。
    </div>

    <div class="st-table-wrap">
      <table class="st-table">
        <thead>
          <tr><th>名称</th><th>基本尺寸</th><th>上偏差 +</th><th>下偏差 −</th><th>分布</th><th>灵敏度</th><th></th></tr>
        </thead>
        <tbody>
          <tr v-for="(d, i) in dims" :key="i">
            <td><input class="input st-input-sm" style="width: 70px" v-model="d.name" /></td>
            <td><input class="input st-input-sm" style="width: 84px" type="number" step="0.1" v-model.number="d.nominal" /></td>
            <td><input class="input st-input-sm" style="width: 76px" type="number" step="0.01" v-model.number="d.plus" /></td>
            <td><input class="input st-input-sm" style="width: 76px" type="number" step="0.01" v-model.number="d.minus" /></td>
            <td>
              <select class="select st-input-sm" style="width: 76px" v-model="d.dist">
                <option v-for="x in DISTS" :key="x.k" :value="x.k">{{ x.t }}</option>
              </select>
            </td>
            <td><input class="input st-input-sm" style="width: 58px" type="number" step="0.5" v-model.number="d.sens" /></td>
            <td><button class="btn btn-sm btn-ghost btn-icon" title="删除" :disabled="dims.length <= 1" @click="delRow(i)"><Icon name="trash" :size="14" /></button></td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="st-actions">
      <button class="btn btn-sm" @click="addRow"><Icon name="plus" :size="14" /> 添加尺寸</button>
    </div>

    <div class="st-card" style="margin-top: 10px">
      <div class="st-row">
        <label class="st-row" style="gap: 6px"><input type="checkbox" v-model="useTarget" /> <b>校核目标（封闭环）</b></label>
        <span class="grow" />
        <label class="st-row" style="gap: 6px"><span class="dim">仿真样本</span><input class="input st-input-sm" style="width: 90px" type="number" min="2000" max="100000" step="1000" v-model.number="samples" /></label>
      </div>
      <div v-if="useTarget" class="st-form" style="margin-top: 8px">
        <label class="st-field"><span>目标基本尺寸</span><input class="input" type="number" step="0.1" v-model.number="target.nominal" /></label>
        <label class="st-field"><span>目标上偏差 +</span><input class="input" type="number" step="0.01" v-model.number="target.plus" /></label>
        <label class="st-field"><span>目标下偏差 −</span><input class="input" type="number" step="0.01" v-model.number="target.minus" /></label>
      </div>
      <div class="st-actions">
        <button class="btn btn-primary btn-sm" :disabled="loading" @click="run">
          <Icon name="ruler" :size="14" /> {{ loading ? '计算中…' : '开始分析' }}
        </button>
      </div>
      <div v-if="error" class="st-err">{{ error }}</div>
    </div>

    <template v-if="res">
      <div v-if="useTarget && res.target" class="st-card" style="margin-top: 10px">
        <div class="st-row">
          <b>目标校核</b>
          <span class="st-pill" :class="res.pass ? 'ok' : (res.mc_pass ? 'warn' : 'err')">{{ res.pass ? '合格' : (res.mc_pass ? '部分方法合格' : '不合格') }}</span>
          <span class="st-pill" :class="res.wc_pass ? 'ok' : 'err'">极值法 {{ res.wc_pass ? '通过' : '超差' }}</span>
          <span class="st-pill" :class="res.rss_pass ? 'ok' : 'err'">RSS {{ res.rss_pass ? '通过' : '超差' }}</span>
          <span class="st-pill" :class="res.mc_pass ? 'ok' : 'err'">蒙特卡洛 {{ res.mc_pass ? '通过' : '超差' }}</span>
        </div>
        <div class="st-kv" style="margin-top: 8px">
          <div><span>合格率</span><b>{{ fmtNum(res.yield, 2) }}%</b></div>
          <div><span>不良 PPM</span><b>{{ fmtNum(res.ppm, 0) }}</b></div>
          <div><span>Cp</span><b>{{ fmtNum(res.cp, 2) }}</b></div>
          <div><span>Cpk</span><b>{{ fmtNum(res.cpk, 2) }}</b></div>
        </div>
      </div>

      <div class="st-kv" style="margin-top: 10px">
        <div><span>名义值</span><b>{{ fmtNum(res.nominal, 3) }}</b></div>
        <div><span>极值范围</span><b>{{ fmtNum(res.wc?.min, 3) }} ~ {{ fmtNum(res.wc?.max, 3) }}</b></div>
        <div><span>极值公差带</span><b>±{{ fmtNum((res.wc?.range || 0) / 2, 3) }}</b></div>
        <div><span>RSS 公差</span><b>±{{ fmtNum(res.rss?.tol, 3) }}</b></div>
        <div><span>RSS 范围</span><b>{{ fmtNum(res.rss?.min, 3) }} ~ {{ fmtNum(res.rss?.max, 3) }}</b></div>
        <div><span>MC 均值 / σ</span><b>{{ fmtNum(res.mc?.mean, 3) }} / {{ fmtNum(res.mc?.std, 4) }}</b></div>
        <div><span>MC 范围</span><b>{{ fmtNum(res.mc?.min, 3) }} ~ {{ fmtNum(res.mc?.max, 3) }}</b></div>
        <div><span>MC 上下限概率</span><b>低 {{ fmtNum((res.mc?.p_lo || 0) * 100, 2) }}% / 高 {{ fmtNum((res.mc?.p_hi || 0) * 100, 2) }}%</b></div>
      </div>

      <div v-if="res.mc?.hist?.length" class="st-card" style="margin-top: 8px">
        <div class="st-row"><b>蒙特卡洛分布</b><span class="dim grow" style="text-align: right">{{ fmtNum(res.mc.hist_min, 3) }} ~ {{ fmtNum(res.mc.hist_max, 3) }}（{{ res.samples }} 样本）</span></div>
        <div style="display: flex; align-items: flex-end; gap: 3px; height: 90px; margin-top: 8px">
          <div v-for="(h, i) in res.mc.hist" :key="i" :title="`${h} 次`" style="flex: 1; min-width: 4px; background: var(--brand); border-radius: 3px 3px 0 0; opacity: 0.85" :style="{ height: Math.max(2, (h / histMax) * 100) + '%' }"></div>
        </div>
      </div>

      <div v-if="res.contributors?.length" class="st-sec" style="margin-top: 12px">
        <h4>贡献度（按方差占比排序）</h4>
        <div class="st-table-wrap">
          <table class="st-table">
            <thead><tr><th>尺寸</th><th>基本尺寸</th><th>公差</th><th>分布</th><th>灵敏度</th><th>总公差</th><th>极值占比</th><th>方差占比</th><th>σ</th></tr></thead>
            <tbody>
              <tr v-for="c in res.contributors" :key="c.name">
                <td>{{ c.name }}</td>
                <td>{{ fmtNum(c.nominal, 3) }}</td>
                <td>+{{ fmtNum(c.plus, 3) }} / −{{ fmtNum(c.minus, 3) }}</td>
                <td>{{ (DISTS.find((d) => d.k === c.dist) || { t: c.dist }).t }}</td>
                <td>{{ c.sens }}</td>
                <td>{{ fmtNum(c.tol_total, 3) }}</td>
                <td>{{ fmtNum(c.wc_pct, 1) }}%</td>
                <td><b>{{ fmtNum(c.var_pct, 1) }}%</b></td>
                <td>{{ fmtNum(c.std, 4) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <pre v-if="res.summary" class="st-mono" style="margin-top: 10px; white-space: pre-wrap; font-size: 12px; line-height: 1.7; background: rgba(148, 163, 184, 0.07); border: 1px solid var(--border); border-radius: 9px; padding: 10px">{{ res.summary }}</pre>
    </template>
  </div>
</template>
