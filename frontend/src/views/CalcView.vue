<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { api, ApiError, type CalcInfo, type CalcInputSpec, type CalcResult } from '../api'
import { tr } from '../i18n'
import { toast } from '../toast'
import Icon from '../components/Icon.vue'
import TopBar from '../components/TopBar.vue'

const list = ref<CalcInfo[]>([])
const disclaimer = ref('')
const loading = ref(true)
const filter = ref('all')

const current = ref<CalcInfo | null>(null)
const values = reactive<Record<string, number | string>>({})
const result = ref<CalcResult | null>(null)
const running = ref(false)
const err = ref('')

const groups = computed(() => {
  const gs: Array<{ name: string; items: CalcInfo[] }> = []
  for (const c of list.value) {
    let g = gs.find((x) => x.name === c.group)
    if (!g) {
      g = { name: c.group, items: [] }
      gs.push(g)
    }
    g.items.push(c)
  }
  return gs
})
const shown = computed(() => {
  if (filter.value === 'all') return groups.value
  return groups.value.filter((g) => g.name === filter.value)
})

const VERDICT_META = computed<Record<string, { label: string; cls: string; icon: string }>>(() => ({
  ok: { label: tr('校核通过', 'Check passed'), cls: 'v-ok', icon: 'check' },
  warn: { label: tr('临界 / 需关注', 'Marginal / attention needed'), cls: 'v-warn', icon: 'warn' },
  bad: { label: tr('不满足', 'Not satisfied'), cls: 'v-bad', icon: 'close' },
}))
const vm = computed(() => VERDICT_META.value[result.value?.verdict?.level || ''] || { label: tr('计算结果', 'Result'), cls: 'v-warn', icon: 'info' })

function initValues(c: CalcInfo) {
  Object.keys(values).forEach((k) => delete values[k])
  for (const spec of c.inputs) {
    values[spec.key] = spec.type === 'sel' ? String(spec.default ?? '') : Number(spec.default ?? 0)
  }
}

async function run() {
  if (!current.value || running.value) return
  running.value = true
  err.value = ''
  try {
    const payload: Record<string, number | string> = {}
    for (const spec of current.value.inputs) {
      const v = values[spec.key]
      if (spec.type === 'sel') payload[spec.key] = String(v ?? '')
      else {
        const n = Number(v)
        payload[spec.key] = Number.isFinite(n) ? n : Number(spec.default ?? 0)
      }
    }
    const r = await api.post<CalcResult>('/api/calc/' + current.value.key, { inputs: payload })
    result.value = r
    // 回显服务端清洗（裁剪到范围）后的输入值
    for (const spec of current.value.inputs) {
      const v = r.inputs?.[spec.key]
      if (v !== undefined && v !== null) values[spec.key] = v as number | string
    }
  } catch (e) {
    err.value = e instanceof ApiError ? e.message : tr('计算失败', 'Calculation failed')
  } finally {
    running.value = false
  }
}

function pick(c: CalcInfo) {
  current.value = c
  result.value = null
  err.value = ''
  initValues(c)
  run()
}

function resetInputs() {
  if (!current.value) return
  initValues(current.value)
  run()
}

function stepOf(spec: CalcInputSpec): number | string {
  if (spec.step) return spec.step
  const d = Number(spec.default ?? 0)
  return Number.isInteger(d) ? 1 : 'any'
}

async function load() {
  loading.value = true
  try {
    const r = await api.get<{ calculators: CalcInfo[]; disclaimer: string }>('/api/calc')
    list.value = r.calculators || []
    disclaimer.value = r.disclaimer || ''
    const first = list.value[0]
    if (first && !current.value) pick(first)
  } catch (e) {
    toast(e instanceof ApiError ? e.message : tr('加载计算器失败', 'Failed to load calculators'), 'error')
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="page">
    <TopBar active="calc" />
    <main class="main">
      <div class="head">
        <div>
          <h1>{{ tr('选型校核计算器', 'Selection & Design Check Calculators') }}</h1>
          <p class="dim">{{ tr('轴承寿命、螺栓拧紧扭矩、轴扭转强度、齿轮接触/弯曲、圆柱弹簧、梁挠度等常用机械设计快速校核（经验公式，仅供参考）', 'Quick checks for common mechanical design tasks: bearing life, bolt tightening torque, shaft torsion, gear contact/bending, helical springs, beam deflection, and more (empirical formulas, for reference only)') }}</p>
        </div>
      </div>

      <div v-if="loading" class="empty"><Icon name="refresh" :size="28" class="spin" />{{ tr('加载计算器…', 'Loading calculators…') }}</div>

      <div v-else class="layout">
        <aside class="side">
          <div class="filters">
            <button class="chip" :class="{ on: filter === 'all' }" @click="filter = 'all'">{{ tr('全部', 'All') }} <span>{{ list.length }}</span></button>
            <button v-for="g in groups" :key="g.name" class="chip" :class="{ on: filter === g.name }" @click="filter = g.name">{{ g.name }}</button>
          </div>
          <div v-for="g in shown" :key="g.name" class="sgroup">
            <div class="sgroup-title">{{ g.name }}</div>
            <button v-for="c in g.items" :key="c.key" class="sitem" :class="{ on: current?.key === c.key }" @click="pick(c)">
              <span class="sicon"><Icon name="flask" :size="15" /></span>
              <span class="grow">
                <b>{{ c.name }}</b>
                <em>{{ c.desc }}</em>
              </span>
            </button>
          </div>
        </aside>

        <section v-if="current" class="panel card">
          <div class="ptitle">
            <h2>{{ current.name }}</h2>
            <span class="badge badge-brand">{{ current.group }}</span>
          </div>
          <p class="pdesc">{{ current.desc }}</p>

          <div class="form">
            <label v-for="spec in current.inputs" :key="spec.key" class="field">
              <span>{{ spec.label }}<template v-if="spec.unit">（{{ spec.unit }}）</template></span>
              <select v-if="spec.type === 'sel'" v-model="values[spec.key]" class="select" @change="run">
                <option v-for="o in spec.options || []" :key="o.value" :value="o.value">{{ o.label }}</option>
              </select>
              <input
                v-else
                v-model.number="values[spec.key]"
                class="input tnum"
                type="number"
                :min="spec.min"
                :max="spec.max"
                :step="stepOf(spec)"
                @keyup.enter="run"
                @change="run"
              />
            </label>
          </div>

          <div class="actions">
            <button class="btn btn-primary" :disabled="running" @click="run">
              <Icon :name="running ? 'refresh' : 'play'" :size="15" :class="{ spin: running }" />{{ running ? tr('计算中…', 'Calculating…') : tr('重新计算', 'Recalculate') }}
            </button>
            <button class="btn" @click="resetInputs"><Icon name="reset" :size="15" />{{ tr('恢复默认值', 'Restore Defaults') }}</button>
          </div>

          <div v-if="err" class="err-box"><Icon name="warn" :size="15" /> {{ err }}</div>

          <div v-if="result" class="res">
            <div class="verdict" :class="vm.cls">
              <span class="v-ic"><Icon :name="vm.icon" :size="17" /></span>
              <div class="grow">
                <div class="v-label">{{ vm.label }}</div>
                <div class="v-text">{{ result.verdict.text }}</div>
              </div>
            </div>

            <div class="sum-grid">
              <div v-for="(s, i) in result.summary" :key="i" class="sum">
                <span class="sum-k">{{ s.label }}</span>
                <span class="sum-v tnum">{{ s.value }}<small v-if="s.unit"> {{ s.unit }}</small></span>
              </div>
            </div>

            <div v-if="result.steps?.length" class="block">
              <div class="block-title"><Icon name="code" :size="14" /> {{ tr('计算过程', 'Calculation Steps') }}</div>
              <ol class="steps">
                <li v-for="(s, i) in result.steps" :key="i">{{ s }}</li>
              </ol>
            </div>

            <div v-if="result.notes?.length" class="block">
              <div class="block-title"><Icon name="info" :size="14" /> {{ tr('说明', 'Notes') }}</div>
              <ul class="notes">
                <li v-for="(n, i) in result.notes" :key="i">{{ n }}</li>
              </ul>
            </div>
          </div>
        </section>
      </div>

      <p v-if="disclaimer" class="disc"><Icon name="warn" :size="13" /> {{ disclaimer }}</p>
    </main>
  </div>
</template>

<style scoped>
.page { min-height: 100%; }
.main { max-width: 1240px; margin: 0 auto; padding: 28px 24px 60px; }
.head { margin-bottom: 18px; }
.head h1 { font-size: 26px; font-weight: 760; letter-spacing: 0.01em; }
.head p { margin-top: 5px; font-size: 13.5px; }
.layout { display: grid; grid-template-columns: 300px 1fr; gap: 18px; align-items: start; }
.side { display: flex; flex-direction: column; gap: 10px; }
.filters { display: flex; flex-wrap: wrap; gap: 6px; }
.chip { display: inline-flex; align-items: center; gap: 5px; height: 30px; padding: 0 11px; border-radius: 999px; border: 1px solid var(--border-strong); background: rgba(148, 163, 184, 0.07); cursor: pointer; font-weight: 600; font-size: 12.5px; color: var(--text-2); transition: border-color 0.15s, background 0.15s, color 0.15s; }
.chip span { font-size: 11.5px; color: var(--text-3); }
.chip:hover { border-color: var(--brand-line); color: var(--text); }
.chip.on { background: var(--grad); color: #fff; border-color: transparent; }
.chip.on span { color: rgba(255, 255, 255, 0.82); }
.sgroup { display: flex; flex-direction: column; gap: 4px; }
.sgroup-title { font-size: 11.5px; font-weight: 650; color: var(--text-3); padding: 4px 4px 2px; letter-spacing: 0.04em; }
.sitem { display: flex; align-items: flex-start; gap: 9px; padding: 9px 10px; border-radius: 12px; border: 1px solid var(--border); background: rgba(148, 163, 184, 0.045); color: var(--text); cursor: pointer; text-align: left; transition: background 0.14s, border-color 0.14s; }
.sitem:hover { background: rgba(148, 163, 184, 0.1); }
.sitem.on { background: var(--brand-soft); border-color: var(--brand-line); }
.sicon { width: 28px; height: 28px; border-radius: 9px; background: rgba(129, 140, 248, 0.16); color: var(--brand-2); display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0; }
.sitem b { display: block; font-size: 13.5px; font-weight: 650; }
.sitem em { display: block; font-style: normal; font-size: 11.5px; color: var(--text-3); line-height: 1.45; margin-top: 2px; }

.panel { padding: 18px; display: flex; flex-direction: column; gap: 12px; }
.ptitle { display: flex; align-items: center; gap: 8px; }
.ptitle h2 { font-size: 18px; font-weight: 730; }
.pdesc { margin: 0; font-size: 13px; color: var(--text-2); line-height: 1.6; }
.form { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
.field { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: var(--text-2); }
.field .input, .field .select { height: 36px; font-size: 13.5px; }
.actions { display: flex; gap: 8px; flex-wrap: wrap; }
.err-box { display: flex; align-items: center; gap: 6px; padding: 8px 10px; border-radius: 10px; background: var(--err-soft); border: 1px solid rgba(248, 113, 113, 0.36); color: #fca5a5; font-size: 13px; }

.res { display: flex; flex-direction: column; gap: 12px; border-top: 1px solid var(--border); padding-top: 14px; }
.verdict { display: flex; align-items: flex-start; gap: 10px; padding: 11px 12px; border-radius: 13px; border: 1px solid var(--border); }
.v-ic { width: 30px; height: 30px; border-radius: 9px; display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0; }
.v-ok { background: var(--ok-soft); border-color: rgba(52, 211, 153, 0.36); }
.v-ok .v-ic { background: rgba(16, 185, 129, 0.2); color: #6ee7b7; }
.v-ok .v-label { color: #6ee7b7; }
.v-warn { background: var(--warn-soft); border-color: rgba(251, 191, 36, 0.36); }
.v-warn .v-ic { background: rgba(245, 158, 11, 0.2); color: #fcd34d; }
.v-warn .v-label { color: #fcd34d; }
.v-bad { background: var(--err-soft); border-color: rgba(248, 113, 113, 0.36); }
.v-bad .v-ic { background: rgba(239, 68, 68, 0.2); color: #fca5a5; }
.v-bad .v-label { color: #fca5a5; }
.v-label { font-size: 13px; font-weight: 700; }
.v-text { font-size: 13px; color: var(--text); line-height: 1.55; margin-top: 2px; }

.sum-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 8px; }
.sum { padding: 10px 12px; border-radius: 12px; border: 1px solid var(--border); background: linear-gradient(180deg, rgba(148, 163, 184, 0.07), rgba(148, 163, 184, 0.02)); display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.sum-k { font-size: 11.5px; color: var(--text-3); }
.sum-v { font-size: 19px; font-weight: 720; color: var(--text); word-break: break-word; }
.sum-v small { font-size: 11.5px; font-weight: 550; color: var(--text-3); }

.block { display: flex; flex-direction: column; gap: 6px; }
.block-title { display: flex; align-items: center; gap: 5px; font-size: 12.5px; font-weight: 650; color: var(--text-2); }
.steps, .notes { margin: 0; padding-left: 20px; font-size: 12.5px; color: var(--text-2); line-height: 1.7; }
.steps li { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 12px; }
.disc { margin-top: 16px; display: flex; align-items: flex-start; gap: 5px; font-size: 12px; color: var(--text-3); }
.disc svg { flex-shrink: 0; margin-top: 2px; }

@media (max-width: 860px) {
  .layout { grid-template-columns: 1fr; }
  .side { flex-direction: row; flex-wrap: wrap; align-items: center; }
  .sgroup { flex-direction: row; flex-wrap: wrap; flex-basis: 100%; }
  .sgroup-title { flex-basis: 100%; }
  .sitem { width: calc(50% - 2px); }
  .form { grid-template-columns: 1fr; }
}
@media (max-width: 560px) {
  .main { padding: 16px 12px 48px; }
  .head h1 { font-size: 21px; }
  .sitem { width: 100%; }
  .sum-grid { grid-template-columns: repeat(2, 1fr); }
  .sum-v { font-size: 16px; }
}
</style>
