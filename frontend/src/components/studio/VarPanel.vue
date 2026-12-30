<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api, fmtNum, type FeatureVar } from '../../api'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import { useStudio, errText } from './ctx'
import { tr } from '../../i18n'

const ctx = useStudio()

const loading = ref(false)
const error = ref('')
const vars = ref<FeatureVar[]>([])
const drafts = reactive<Record<string, string>>({})
const busy = ref('')

const dirty = computed(() => vars.value.filter((v) => (drafts[v.name] ?? v.expr) !== v.expr))

async function load() {
  loading.value = true
  error.value = ''
  try {
    const r = await api.get<{ variables: FeatureVar[]; code: string }>(`/api/projects/${ctx.pid.value}/variables`)
    vars.value = r.variables || []
    for (const k of Object.keys(drafts)) delete drafts[k]
    for (const v of vars.value) drafts[v.name] = v.expr
  } catch (e) {
    error.value = errText(e, tr('加载变量失败', 'Failed to load variables'))
  } finally {
    loading.value = false
  }
}
watch(ctx.version, load)
watch(ctx.pid, load)
onMounted(load)

function previewFormula(v: FeatureVar) {
  const seen = new Set<string>()
  let cur = v.name
  let expr = (drafts[cur] ?? v.expr).trim()
  const names: Record<string, string> = {}
  for (const x of vars.value) names[x.name] = String(x.value)
  try {
    // 仅用于界面上的粗略估算：把已知变量代入后按算术语法求值
    const replaced = expr.replace(/\b[A-Za-z_][A-Za-z0-9_]*\b/g, (m) => (m in names ? `(${names[m]})` : m))
    if (!/^[0-9+\-*/().\s%*]+$/.test(replaced)) return ''
    // eslint-disable-next-line no-new-func
    const n = Function(`"use strict"; return (${replaced})`)()
    return Number.isFinite(n) ? String(Number(Number(n).toFixed(4))) : ''
  } catch {
    return ''
  }
}

async function doSet(v: FeatureVar, preview: boolean) {
  const expr = (drafts[v.name] ?? v.expr).trim()
  if (!expr) {
    toast(tr('表达式不能为空', 'Expression cannot be empty'), 'info')
    return
  }
  busy.value = v.name
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/variables`, { name: v.name, expr, preview })
    if (preview) {
      ctx.preview({
        preview: r.preview, code: r.code, title: `${v.name} = ${expr}`, source: 'direct',
        note: tr(`变量 ${v.name} = ${expr}（= ${fmtNum(r.value, 3)}）`, `Variable ${v.name} = ${expr} (= ${fmtNum(r.value, 3)})`),
        apply: { url: `/api/projects/${ctx.pid.value}/variables`, body: { name: v.name, expr } },
      })
    } else {
      toast(r.reply || tr('已应用', 'Applied'), 'ok')
      ctx.applied(r)
    }
  } catch (e) {
    toast(errText(e, tr('修改变量失败', 'Failed to update variable')), 'error', 5000)
  } finally {
    busy.value = ''
  }
}

async function applyAll() {
  if (!dirty.value.length) {
    toast(tr('没有修改的变量', 'No modified variables'), 'info')
    return
  }
  for (const v of dirty.value) {
    const expr = (drafts[v.name] ?? v.expr).trim()
    if (!expr) {
      toast(tr(`${v.name} 的表达式不能为空`, `Expression for ${v.name} cannot be empty`), 'info')
      return
    }
    busy.value = 'all'
    try {
      await api.post<any>(`/api/projects/${ctx.pid.value}/variables`, { name: v.name, expr, preview: false })
      for (const k of Object.keys(drafts)) delete drafts[k]
      // 只取最后一次（含最新 detail）
      const last = await api.get<{ variables: FeatureVar[] }>(`/api/projects/${ctx.pid.value}/variables`)
      vars.value = last.variables || []
      for (const x of vars.value) drafts[x.name] = x.expr
    } catch (e) {
      toast(errText(e, tr('修改变量失败', 'Failed to update variable')), 'error', 5000)
      break
    } finally {
      busy.value = ''
    }
  }
  toast(tr('变量已更新并生成新版本', 'Variables updated; new version generated'), 'ok')
  ctx.applied({ created: false })
}

function resetAll() {
  for (const v of vars.value) drafts[v.name] = v.expr
}
</script>

<template>
  <div class="vp">
    <div v-if="error" class="st-err">{{ error }}</div>
    <div class="st-sec">
      <h4>
        <Icon name="sliders" :size="15" />{{ tr('脚本变量', 'Script Variables') }}
        <span class="st-pill">{{ tr(`${vars.length} 个`, `${vars.length} variable${vars.length === 1 ? '' : 's'}`) }}</span>
        <span class="grow"></span>
        <button class="btn btn-sm" :disabled="!dirty.length || !!busy" @click="resetAll"><Icon name="reset" :size="13" />{{ tr('重置', 'Reset') }}</button>
        <button class="btn btn-sm btn-icon" :title="tr('刷新', 'Refresh')" :disabled="loading" @click="load"><Icon name="refresh" :size="14" :class="{ spin: loading }" /></button>
      </h4>
      <div v-if="loading && !vars.length" class="st-empty"><span class="dots">{{ tr('正在读取变量…', 'Loading variables…') }}</span></div>
      <div v-else-if="!vars.length" class="st-empty">{{ tr('当前脚本没有顶层数字常量变量。', 'This script has no top-level numeric constant variables.') }}</div>
      <div v-else class="vp-list">
        <div v-for="v in vars" :key="v.name" class="st-card vp-item" :class="{ changed: (drafts[v.name] ?? v.expr) !== v.expr }">
          <div class="vp-top">
            <b class="mono vp-name">{{ v.name }}</b>
            <span class="dim vp-label ellipsis" :title="v.label">{{ v.label }}</span>
            <span class="st-pill mono" :title="tr('当前值', 'Current value')">{{ fmtNum(v.value, 3) }}</span>
            <span class="grow"></span>
            <span class="dim mono vp-line" :title="tr('定义所在行', 'Definition line')">L{{ v.line }}</span>
          </div>
          <div class="vp-edit">
            <input
              class="input mono" :value="drafts[v.name] ?? v.expr" :disabled="!!busy"
              :placeholder="tr('数字或表达式，如 W / 2 + 4', 'Number or expression, e.g. W / 2 + 4')"
              @input="drafts[v.name] = ($event.target as HTMLInputElement).value"
              @keydown.enter="doSet(v, true)"
            />
            <span v-if="previewFormula(v)" class="st-pill brand mono" :title="tr('按当前变量表估算', 'Estimated from current variable values')">≈ {{ previewFormula(v) }}</span>
          </div>
          <div class="vp-actions">
            <button class="btn btn-sm" :disabled="!!busy" :title="tr('预览变量修改后的模型', 'Preview model with modified variable')" @click="doSet(v, true)">
              <Icon name="eye" :size="13" />{{ tr('预览', 'Preview') }}
            </button>
            <button class="btn btn-sm btn-primary" :disabled="!!busy" :title="tr('直接生成新版本', 'Generate a new version directly')" @click="doSet(v, false)">
              <Icon name="check" :size="13" />{{ tr('应用', 'Apply') }}
            </button>
          </div>
        </div>
      </div>
      <p class="st-note">{{ tr('表达式支持四则运算、括号、幂 ** 以及已定义的其他变量，例如', 'Expressions support arithmetic, parentheses, power ** and other defined variables, e.g.') }} <code>W / 2 + 4</code>{{ tr('。修改后会同步改写脚本顶部的赋值行并生成新版本。', '. Saving rewrites the top-level assignment lines in the script and generates a new version.') }}</p>
      <div v-if="dirty.length > 1" class="st-actions">
        <button class="btn btn-primary" :disabled="!!busy" @click="applyAll">
          <Icon :name="busy === 'all' ? 'refresh' : 'check'" :size="14" :class="{ spin: busy === 'all' }" />{{ tr(`依次应用全部 ${dirty.length} 项修改`, `Apply all ${dirty.length} changes sequentially`) }}
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.vp-list { display: flex; flex-direction: column; gap: 8px; }
.vp-item.changed { border-color: var(--brand-line); background: var(--brand-soft); }
.vp-top { display: flex; align-items: center; gap: 7px; min-width: 0; }
.vp-name { font-size: 13px; color: #c7d2fe; flex-shrink: 0; }
.vp-label { font-size: 12px; min-width: 0; flex: 0 1 auto; max-width: 180px; }
.vp-line { font-size: 11px; flex-shrink: 0; }
.vp-edit { display: flex; align-items: center; gap: 8px; margin-top: 7px; }
.vp-edit .input { flex: 1; min-width: 0; height: 34px; }
.vp-actions { display: flex; gap: 6px; margin-top: 7px; }
</style>
