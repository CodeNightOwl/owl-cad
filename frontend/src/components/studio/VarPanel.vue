<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api, fmtNum, type FeatureVar } from '../../api'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import { useStudio, errText } from './ctx'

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
    error.value = errText(e, '加载变量失败')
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
    toast('表达式不能为空', 'info')
    return
  }
  busy.value = v.name
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/variables`, { name: v.name, expr, preview })
    if (preview) {
      ctx.preview({
        preview: r.preview, code: r.code, title: `${v.name} = ${expr}`, source: 'direct',
        note: `变量 ${v.name} = ${expr}（= ${fmtNum(r.value, 3)}）`,
        apply: { url: `/api/projects/${ctx.pid.value}/variables`, body: { name: v.name, expr } },
      })
    } else {
      toast(r.reply || '已应用', 'ok')
      ctx.applied(r)
    }
  } catch (e) {
    toast(errText(e, '修改变量失败'), 'error', 5000)
  } finally {
    busy.value = ''
  }
}

async function applyAll() {
  if (!dirty.value.length) {
    toast('没有修改的变量', 'info')
    return
  }
  for (const v of dirty.value) {
    const expr = (drafts[v.name] ?? v.expr).trim()
    if (!expr) {
      toast(`${v.name} 的表达式不能为空`, 'info')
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
      toast(errText(e, '修改变量失败'), 'error', 5000)
      break
    } finally {
      busy.value = ''
    }
  }
  toast('变量已更新并生成新版本', 'ok')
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
        <Icon name="sliders" :size="15" />脚本变量
        <span class="st-pill">{{ vars.length }} 个</span>
        <span class="grow"></span>
        <button class="btn btn-sm" :disabled="!dirty.length || !!busy" @click="resetAll"><Icon name="reset" :size="13" />重置</button>
        <button class="btn btn-sm btn-icon" title="刷新" :disabled="loading" @click="load"><Icon name="refresh" :size="14" :class="{ spin: loading }" /></button>
      </h4>
      <div v-if="loading && !vars.length" class="st-empty"><span class="dots">正在读取变量…</span></div>
      <div v-else-if="!vars.length" class="st-empty">当前脚本没有顶层数字常量变量。</div>
      <div v-else class="vp-list">
        <div v-for="v in vars" :key="v.name" class="st-card vp-item" :class="{ changed: (drafts[v.name] ?? v.expr) !== v.expr }">
          <div class="vp-top">
            <b class="mono vp-name">{{ v.name }}</b>
            <span class="dim vp-label ellipsis" :title="v.label">{{ v.label }}</span>
            <span class="st-pill mono" title="当前值">{{ fmtNum(v.value, 3) }}</span>
            <span class="grow"></span>
            <span class="dim mono vp-line" title="定义所在行">L{{ v.line }}</span>
          </div>
          <div class="vp-edit">
            <input
              class="input mono" :value="drafts[v.name] ?? v.expr" :disabled="!!busy"
              placeholder="数字或表达式，如 W / 2 + 4"
              @input="drafts[v.name] = ($event.target as HTMLInputElement).value"
              @keydown.enter="doSet(v, true)"
            />
            <span v-if="previewFormula(v)" class="st-pill brand mono" title="按当前变量表估算">≈ {{ previewFormula(v) }}</span>
          </div>
          <div class="vp-actions">
            <button class="btn btn-sm" :disabled="!!busy" title="预览变量修改后的模型" @click="doSet(v, true)">
              <Icon name="eye" :size="13" />预览
            </button>
            <button class="btn btn-sm btn-primary" :disabled="!!busy" title="直接生成新版本" @click="doSet(v, false)">
              <Icon name="check" :size="13" />应用
            </button>
          </div>
        </div>
      </div>
      <p class="st-note">表达式支持四则运算、括号、幂 ** 以及已定义的其他变量，例如 <code>W / 2 + 4</code>。修改后会同步改写脚本顶部的赋值行并生成新版本。</p>
      <div v-if="dirty.length > 1" class="st-actions">
        <button class="btn btn-primary" :disabled="!!busy" @click="applyAll">
          <Icon :name="busy === 'all' ? 'refresh' : 'check'" :size="14" :class="{ spin: busy === 'all' }" />依次应用全部 {{ dirty.length }} 项修改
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
