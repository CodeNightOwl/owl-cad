<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { api, fmtNum, ApiError, type ParamApplyResp, type ParamsResp, type ProjectParam } from '../api'
import { tr } from '../i18n'
import { toast } from '../toast'
import Icon from './Icon.vue'

const props = defineProps<{ pid: string; version: number; busy?: boolean }>()
const emit = defineEmits<{ (e: 'updated', resp: ParamApplyResp): void; (e: 'rebuilding', on: boolean): void }>()

const loading = ref(true)
const err = ref('')
const schema = ref<ProjectParam[]>([])
const draft = ref<Record<string, number>>({})
const applying = ref(false)
const rejected = ref<Array<{ name: string; reason: string }>>([])

async function load() {
  loading.value = true
  err.value = ''
  rejected.value = []
  try {
    const res = await api.get<ParamsResp>(`/api/projects/${props.pid}/params`)
    schema.value = res.params || []
    const d: Record<string, number> = {}
    for (const p of schema.value) d[p.name] = Number(p.value)
    draft.value = d
  } catch (e) {
    err.value = e instanceof ApiError ? e.message : tr('加载参数失败', 'Failed to load parameters')
  } finally {
    loading.value = false
  }
}

onMounted(load)
watch(() => [props.pid, props.version], load)

function base(p: ProjectParam): number {
  return Number(p.value)
}
function isChanged(p: ProjectParam): boolean {
  const v = Number(draft.value[p.name])
  return Number.isFinite(v) && Math.abs(v - base(p)) > 1e-9
}
const changedList = computed(() => schema.value.filter(isChanged))
const dirty = computed(() => changedList.value.length)

function lo(p: ProjectParam): number {
  const b = base(p)
  if (p.min !== null && p.min !== undefined && Number.isFinite(Number(p.min))) return Math.min(Number(p.min), b)
  return Math.min(0, b)
}
function hi(p: ProjectParam): number {
  const b = base(p)
  if (p.max !== null && p.max !== undefined && Number.isFinite(Number(p.max))) return Math.max(Number(p.max), b)
  return Math.max(b * 2, b + 10, lo(p) + 1)
}
function stepOf(p: ProjectParam): number {
  if (p.step) return Number(p.step)
  if (p.kind === 'int') return 1
  return Math.max(Math.abs(base(p)) * 0.005, 0.1)
}
function pct(p: ProjectParam): string {
  const l = lo(p)
  const h = hi(p)
  const v = Number(draft.value[p.name])
  const r = h > l ? ((v - l) / (h - l)) * 100 : 50
  return Math.max(0, Math.min(100, r)).toFixed(1) + '%'
}
function setVal(p: ProjectParam, raw: unknown) {
  let v = Number(raw)
  if (!Number.isFinite(v)) return
  if (p.kind === 'int') v = Math.round(v)
  draft.value[p.name] = v
}
function resetAll() {
  const d: Record<string, number> = {}
  for (const p of schema.value) d[p.name] = base(p)
  draft.value = d
  rejected.value = []
}
function resetOne(p: ProjectParam) {
  draft.value[p.name] = base(p)
}

async function apply() {
  if (!dirty.value || applying.value) return
  const changes: Record<string, number> = {}
  for (const p of changedList.value) changes[p.name] = Number(draft.value[p.name])
  applying.value = true
  emit('rebuilding', true)
  rejected.value = []
  try {
    const res = await api.post<ParamApplyResp>(`/api/projects/${props.pid}/params`, { params: changes })
    rejected.value = res.rejected || []
    if (res.changed) {
      schema.value = res.params || schema.value
      const d: Record<string, number> = {}
      for (const p of schema.value) d[p.name] = Number(p.value)
      draft.value = d
      toast(res.reply || tr('模型已重建', 'Model rebuilt'), 'ok')
      emit('updated', res)
    } else {
      toast(res.reply || tr('参数没有变化', 'No parameter changes'), 'info')
      if (!res.rejected?.length) {
        schema.value = res.params || schema.value
      }
    }
  } catch (e) {
    toast(e instanceof ApiError ? e.message : tr('应用参数失败', 'Failed to apply parameters'), 'error')
  } finally {
    applying.value = false
    emit('rebuilding', false)
  }
}

const busyAll = computed(() => applying.value || !!props.busy)
</script>

<template>
  <div class="pp">
    <div v-if="loading" class="pp-empty"><span class="pulse-dot" /> <span>{{ tr('正在读取模型参数…', 'Loading model parameters…') }}</span></div>
    <div v-else-if="err" class="pp-empty err">
      <Icon name="warn" :size="20" />
      <span>{{ err }}</span>
      <button class="btn btn-sm" @click="load"><Icon name="refresh" :size="14" /> {{ tr('重试', 'Retry') }}</button>
    </div>
    <template v-else>
      <div class="pp-head">
        <div>
          <h4>{{ tr('参数化调整', 'Parametric Adjustments') }}</h4>
          <p class="muted">{{ tr(`拖动滑块或输入数值，点击「应用并重建」即时生成新版本；当前 v${version} 保持不变。`, `Drag a slider or enter a value, then click “Apply & Rebuild” to generate a new version immediately; the current v${version} stays unchanged.`) }}</p>
        </div>
        <span class="badge badge-brand tnum">{{ tr(`${schema.length} 项`, `${schema.length} params`) }}</span>
      </div>

      <div v-if="!schema.length" class="pp-empty">
        <Icon name="sliders" :size="26" />
        <span>{{ tr('当前脚本没有可识别的顶层数字参数', 'No recognizable top-level numeric parameters in the current script') }}</span>
        <span class="muted" style="font-size: 12.5px">{{ tr('在「脚本」中用 ', 'Define variables in the “Script” editor like ') }}<code class="mono">WIDTH = 100.0  # 宽度</code>{{ tr(' 形式定义变量后即可在这里可视化调整。', ' and you can adjust them visually here.') }}</span>
      </div>

      <div v-else class="pp-list">
        <div v-for="p in schema" :key="p.name" class="pcard" :class="{ dirty: isChanged(p), glow: isChanged(p) }">
          <div class="pcard-top">
            <div class="pcard-name">
              <span class="pcard-label">{{ p.label || p.name }}</span>
              <span v-if="p.unit" class="pcard-unit">{{ p.unit }}</span>
              <code class="pcard-var mono">{{ p.name }}</code>
            </div>
            <button
              v-if="isChanged(p)"
              class="pcard-reset"
              :title="tr('还原为当前值', 'Reset to current value')"
              @click="resetOne(p)"
            >
              <Icon name="reset" :size="13" />
            </button>
          </div>
          <div class="pcard-ctrl">
            <input
              class="range"
              type="range"
              :min="lo(p)"
              :max="hi(p)"
              :step="stepOf(p)"
              :value="draft[p.name]"
              :style="{ '--pct': pct(p) }"
              :disabled="busyAll"
              @input="setVal(p, ($event.target as HTMLInputElement).value)"
            />
            <input
              class="input pcard-num mono tnum"
              type="number"
              :step="stepOf(p)"
              :value="draft[p.name]"
              :disabled="busyAll"
              @change="setVal(p, ($event.target as HTMLInputElement).value)"
              @input="setVal(p, ($event.target as HTMLInputElement).value)"
            />
          </div>
          <div class="pcard-meta">
            <span class="muted tnum">{{ tr('当前', 'Current') }} {{ fmtNum(base(p), 2) }}</span>
            <span v-if="isChanged(p)" class="delta tnum">
              <Icon name="chevron" :size="11" />
              {{ fmtNum(draft[p.name], 2) }}
              <em>({{ draft[p.name] - base(p) > 0 ? '+' : '' }}{{ fmtNum(draft[p.name] - base(p), 2) }})</em>
            </span>
            <span v-else class="muted">{{ tr('范围', 'Range') }} {{ fmtNum(lo(p), 1) }} ~ {{ fmtNum(hi(p), 1) }}</span>
          </div>
        </div>
      </div>

      <div v-if="rejected.length" class="pp-rej">
        <div v-for="r in rejected" :key="r.name"><Icon name="warn" :size="13" /> <b class="mono">{{ r.name }}</b>{{ tr('：', ': ') }}{{ r.reason }}</div>
      </div>

      <div v-if="schema.length" class="pp-foot">
        <button class="btn btn-sm" :disabled="!dirty || busyAll" @click="resetAll"><Icon name="reset" :size="14" /> {{ tr('全部还原', 'Reset all') }}</button>
        <span class="grow" />
        <span v-if="dirty" class="pp-dirty tnum">{{ tr(`${dirty} 项待应用`, `${dirty} pending`) }}</span>
        <button class="btn btn-primary" :disabled="!dirty || busyAll" @click="apply">
          <Icon :name="applying ? 'refresh' : 'bolt'" :size="15" :class="{ spin: applying }" />
          {{ applying ? tr('正在重建模型…', 'Rebuilding model…') : tr('应用并重建', 'Apply & Rebuild') }}
        </button>
      </div>
    </template>
  </div>
</template>

<style scoped>
.pp { padding: 14px 14px 18px; display: flex; flex-direction: column; gap: 12px; }
.pp-empty { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 10px; padding: 40px 20px; color: var(--text-3); text-align: center; font-size: 13.5px; }
.pp-empty.err { color: var(--err); }
.pp-head { display: flex; align-items: flex-start; gap: 10px; }
.pp-head h4 { font-size: 15px; }
.pp-head p { font-size: 12.5px; margin-top: 3px; line-height: 1.55; }
.pp-list { display: flex; flex-direction: column; gap: 10px; }
.pcard {
  padding: 11px 12px 10px; border-radius: 13px; border: 1px solid var(--border);
  background: rgba(148, 163, 184, 0.05); transition: border-color 0.18s, background 0.18s, box-shadow 0.18s;
}
.pcard.dirty { border-color: var(--brand-line); background: var(--brand-soft); box-shadow: 0 0 18px var(--brand-soft); }
.pcard-top { display: flex; align-items: center; gap: 8px; }
.pcard-name { flex: 1; min-width: 0; display: flex; align-items: baseline; gap: 6px; flex-wrap: wrap; }
.pcard-label { font-weight: 650; font-size: 13.5px; }
.pcard-unit { font-size: 11.5px; color: var(--brand-2); font-weight: 600; }
.pcard-var { font-size: 11px; color: var(--text-3); background: rgba(148, 163, 184, 0.1); padding: 1px 5px; border-radius: 5px; }
.pcard-reset { width: 24px; height: 24px; border-radius: 7px; border: 1px solid var(--border); background: transparent; color: var(--text-2); cursor: pointer; display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0; }
.pcard-reset:hover { color: var(--text); border-color: var(--border-strong); background: rgba(148, 163, 184, 0.12); }
.pcard-ctrl { display: flex; align-items: center; gap: 10px; margin-top: 8px; }
.pcard-ctrl .range { flex: 1; min-width: 0; }
.pcard-num { width: 96px; height: 32px; padding: 0 8px; text-align: right; font-size: 13px; flex-shrink: 0; }
.pcard-meta { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-top: 6px; font-size: 11.5px; min-height: 17px; }
.delta { display: inline-flex; align-items: center; gap: 1px; color: var(--brand-2); font-weight: 650; }
.delta em { font-style: normal; color: var(--ok); margin-left: 4px; }
.pp-rej { font-size: 12.5px; color: var(--warn); display: flex; flex-direction: column; gap: 4px; padding: 8px 10px; border-radius: 10px; background: var(--warn-soft); border: 1px solid rgba(251, 191, 36, 0.3); }
.pp-foot { display: flex; align-items: center; gap: 8px; padding-top: 4px; }
.pp-dirty { font-size: 12px; color: var(--brand-2); font-weight: 600; }
@media (max-width: 720px) {
  .pcard-num { width: 84px; height: 36px; font-size: 14px; }
}
</style>
