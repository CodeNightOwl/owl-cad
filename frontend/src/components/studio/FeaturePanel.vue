<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api, type FeatureItem, type FeatureListResp } from '../../api'
import { tr } from '../../i18n'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import { useStudio, errText } from './ctx'
import { OP_DEFS, OP_GROUPS, collectParams, defaultForm, findOp, groupLabel, visibleFields } from './ops'

const ctx = useStudio()

const loading = ref(false)
const error = ref('')
const features = ref<FeatureItem[]>([])
const code = ref('')
const onlyFeatures = ref(true)
const expanded = ref<Set<number>>(new Set())
const drafts = reactive<Record<string, string>>({})
const busy = ref('')

const shown = computed(() => (onlyFeatures.value ? features.value.filter((f) => f.is_feature) : features.value))

function keyOf(f: FeatureItem, id: string) {
  return `${f.line}:${id}`
}
function valOf(f: FeatureItem, n: { id: string; value: number }) {
  const k = keyOf(f, n.id)
  return drafts[k] !== undefined ? drafts[k] : String(n.value)
}
function onInput(f: FeatureItem, n: { id: string; value: number }, v: string) {
  drafts[keyOf(f, n.id)] = v
}
function resetDrafts() {
  for (const k of Object.keys(drafts)) delete drafts[k]
  for (const f of features.value) {
    for (const n of f.numeric) drafts[keyOf(f, n.id)] = String(n.value)
  }
}
function changedValues(f: FeatureItem): Record<string, number> {
  const out: Record<string, number> = {}
  for (const n of f.numeric) {
    const raw = drafts[keyOf(f, n.id)]
    if (raw === undefined || raw === '') continue
    const v = Number(raw)
    if (Number.isFinite(v) && v !== n.value) out[n.id] = v
  }
  return out
}
function toggle(f: FeatureItem) {
  const s = new Set(expanded.value)
  if (s.has(f.line)) s.delete(f.line)
  else s.add(f.line)
  expanded.value = s
}

function applyResp(r: FeatureListResp | any) {
  if (r.features) features.value = r.features
  if (typeof r.code === 'string') code.value = r.code
  resetDrafts()
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const r = await api.get<FeatureListResp>(`/api/projects/${ctx.pid.value}/features`)
    code.value = r.code || ''
    features.value = r.features || []
    resetDrafts()
  } catch (e) {
    error.value = errText(e, tr('加载特征失败', 'Failed to load features'))
  } finally {
    loading.value = false
  }
}
watch(ctx.version, load)
watch(ctx.pid, load)
onMounted(load)

async function editFeature(f: FeatureItem, preview: boolean) {
  const values = changedValues(f)
  if (!Object.keys(values).length) {
    toast(tr('没有修改数值', 'No values changed'), 'info')
    return
  }
  busy.value = `edit:${f.line}`
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/features/edit`, { line: f.line, values, preview })
    if (r.changed === false) {
      toast(r.reply || tr('没有变化', 'No changes'), 'info')
      return
    }
    if (preview) {
      ctx.preview({
        preview: r.preview, code: r.code,
        note: tr(`特征编辑：修改第 ${f.line} 行特征`, `Feature edit: modify feature on line ${f.line}`),
        source: 'feature',
        title: tr(`第 ${f.line} 行 · ${f.call}`, `Line ${f.line} · ${f.call}`),
      })
    } else {
      toast(r.reply || tr('已应用', 'Applied'), 'ok')
      ctx.applied(r)
    }
  } catch (e) {
    toast(errText(e, tr('修改失败', 'Edit failed')), 'error', 5000)
  } finally {
    busy.value = ''
  }
}

async function suppressFeature(f: FeatureItem, sup: boolean) {
  busy.value = `sup:${f.line}`
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/features/edit`, { line: f.line, suppress: sup, preview: true })
    if (r.changed === false) {
      toast(r.reply || tr('没有变化', 'No changes'), 'info')
      return
    }
    ctx.preview({
      preview: r.preview, code: r.code,
      note: tr(
        `特征编辑：${sup ? '抑制' : '恢复'}第 ${f.line} 行特征`,
        `Feature edit: ${sup ? 'suppress' : 'unsuppress'} feature on line ${f.line}`,
      ),
      source: 'feature',
      title: tr(
        `${sup ? '抑制' : '恢复'}特征 · ${f.call}`,
        `${sup ? 'Suppress' : 'Unsuppress'} feature · ${f.call}`,
      ),
    })
  } catch (e) {
    toast(errText(e, tr('操作失败', 'Operation failed')), 'error', 5000)
  } finally {
    busy.value = ''
  }
}

async function moveFeature(f: FeatureItem, direction: 'up' | 'down') {
  busy.value = `move:${f.line}`
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/features/reorder`, { line: f.line, direction, preview: true })
    ctx.preview({
      preview: r.preview, code: r.code,
      note: tr(
        `特征重排：第 ${f.line} 行${direction === 'up' ? '上移' : '下移'}`,
        `Feature reorder: move line ${f.line} ${direction === 'up' ? 'up' : 'down'}`,
      ),
      source: 'feature',
      title: tr(`移动 ${f.call}`, `Move ${f.call}`),
    })
  } catch (e) {
    toast(errText(e, tr('移动失败', 'Move failed')), 'error', 5000)
  } finally {
    busy.value = ''
  }
}

async function rollbackFeature(f: FeatureItem) {
  busy.value = `rb:${f.line}`
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/features/rollback`, { line: f.line })
    const pv = r.preview || {}
    ctx.preview({
      preview: pv, code: pv.code,
      note: tr(`回滚到特征：第 ${f.line} 行 ${f.call}`, `Roll back to feature: line ${f.line} ${f.call}`),
      source: 'feature',
      title: tr(`回滚预览 · 第 ${f.line} 行`, `Rollback preview · Line ${f.line}`),
    })
  } catch (e) {
    toast(errText(e, tr('回滚失败', 'Rollback failed')), 'error', 5000)
  } finally {
    busy.value = ''
  }
}

// ── 插入新特征 ──
const afterLine = ref<number | null>(null)
const insertKind = ref('fillet')
const insertForm = reactive<Record<string, string>>({})
const insertBusy = ref('')

function setKind(kind: string) {
  insertKind.value = kind
  const def = findOp(kind)
  for (const k of Object.keys(insertForm)) delete insertForm[k]
  Object.assign(insertForm, defaultForm(def))
}
setKind('fillet')

const insertDef = computed(() => findOp(insertKind.value))
const insertGroups = computed(() => OP_GROUPS.map((g) => ({ name: g, label: groupLabel(g), ops: OP_DEFS.filter((o) => o.group === g) })))
const insertFields = computed(() => visibleFields(insertDef.value, insertForm))
const lineOptions = computed(() => features.value)

async function insertPreview() {
  const def = insertDef.value
  const params = collectParams(def, insertForm)
  insertBusy.value = 'preview'
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/features/insert`, {
      after_line: afterLine.value, kind: def.value, params, preview: true,
    })
    ctx.preview({
      preview: r.preview, code: r.code, source: 'feature',
      note: tr(
        `插入特征：${def.label}${afterLine.value != null ? `（第 ${afterLine.value} 行后）` : '（脚本末尾）'}`,
        `Insert feature: ${def.label}${afterLine.value != null ? ` (after line ${afterLine.value})` : ' (end of script)'}`,
      ),
      title: tr(`插入 ${def.label} 预览`, `Insert ${def.label} preview`),
    })
  } catch (e) {
    toast(errText(e, tr('预览失败', 'Preview failed')), 'error', 5000)
  } finally {
    insertBusy.value = ''
  }
}

async function insertApply() {
  const def = insertDef.value
  const params = collectParams(def, insertForm)
  insertBusy.value = 'apply'
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/features/insert`, {
      after_line: afterLine.value, kind: def.value, params, preview: false,
    })
    toast(r.reply || tr('已插入特征', 'Feature inserted'), 'ok')
    ctx.applied(r)
  } catch (e) {
    toast(errText(e, tr('插入失败', 'Insert failed')), 'error', 5000)
  } finally {
    insertBusy.value = ''
  }
}
</script>

<template>
  <div class="fp">
    <div v-if="error" class="st-err">{{ error }}</div>
    <div class="st-sec">
      <h4>
        <Icon name="layers" :size="15" />{{ tr('特征列表', 'Feature List') }}
        <span class="st-pill">{{ tr(`${shown.length} 个`, `${shown.length} items`) }}</span>
        <span class="grow"></span>
        <label class="fp-check"><input v-model="onlyFeatures" type="checkbox" />{{ tr('只看特征', 'Features only') }}</label>
        <button class="btn btn-sm btn-icon" :title="tr('刷新', 'Refresh')" :disabled="loading" @click="load"><Icon name="refresh" :size="14" :class="{ spin: loading }" /></button>
      </h4>
      <div v-if="loading && !features.length" class="st-empty"><span class="dots">{{ tr('正在读取特征…', 'Loading features…') }}</span></div>
      <div v-else-if="!shown.length" class="st-empty">{{ tr('当前脚本没有可编辑的特征，可在下方插入高级特征。', 'The current script has no editable features. You can insert an advanced feature below.') }}</div>
      <div v-else class="st-list">
        <div v-for="f in shown" :key="f.line + ':' + f.call" class="st-card fp-item" :class="{ suppressed: f.suppressed }">
          <div class="fp-head">
            <span class="st-pill brand mono">#{{ f.line }}</span>
            <b class="mono fp-call">{{ f.call }}</b>
            <span v-if="f.target" class="dim fp-target ellipsis" :title="f.target">{{ f.target }}</span>
            <span v-if="f.suppressed" class="st-pill warn">{{ tr('已抑制', 'Suppressed') }}</span>
            <span v-if="!f.is_feature" class="st-pill">{{ tr('辅助语句', 'Helper statement') }}</span>
            <span class="grow"></span>
            <button class="btn btn-sm btn-ghost btn-icon" :title="expanded.has(f.line) ? tr('收起代码', 'Hide code') : tr('查看代码', 'Show code')" @click="toggle(f)"><Icon name="code" :size="14" /></button>
          </div>
          <pre v-if="expanded.has(f.line)" class="fp-code st-mono"><i v-for="(l, i) in f.text.split('\n')" :key="i">{{ l || ' ' }}</i></pre>
          <div v-if="f.numeric.length" class="fp-nums">
            <div v-for="n in f.numeric" :key="n.id" class="fp-num">
              <label :title="tr('第 ' + n.line + ' 行 ' + n.label, 'Line ' + n.line + ' ' + n.label)">{{ n.label }}</label>
              <input
                class="input st-input-sm mono" type="number" step="any"
                :value="valOf(f, n)"
                :disabled="!!busy"
                @input="onInput(f, n, ($event.target as HTMLInputElement).value)"
                @keydown.enter="editFeature(f, true)"
              />
            </div>
          </div>
          <div class="fp-actions">
            <button class="btn btn-sm" :disabled="!!busy" :title="tr('预览修改效果', 'Preview changes')" @click="editFeature(f, true)">
              <Icon name="eye" :size="13" />{{ tr('预览', 'Preview') }}
            </button>
            <button class="btn btn-sm btn-primary" :disabled="!!busy" :title="tr('直接生成新版本（跳过预览）', 'Create a new version directly (skip preview)')" @click="editFeature(f, false)">
              <Icon name="check" :size="13" />{{ tr('应用', 'Apply') }}
            </button>
            <button v-if="!f.suppressed" class="btn btn-sm" :disabled="!!busy" :title="tr('抑制该特征（不删除代码）', 'Suppress this feature (code is kept)')" @click="suppressFeature(f, true)">
              <Icon name="stop" :size="13" />{{ tr('抑制', 'Suppress') }}
            </button>
            <button v-else class="btn btn-sm btn-ok" :disabled="!!busy" :title="tr('恢复该特征', 'Unsuppress this feature')" @click="suppressFeature(f, false)">
              <Icon name="play" :size="13" />{{ tr('恢复', 'Unsuppress') }}
            </button>
            <button v-if="f.is_feature" class="btn btn-sm btn-icon" :disabled="!!busy || f.suppressed" :title="tr('上移', 'Move up')" @click="moveFeature(f, 'up')"><Icon name="chevron" :size="14" class="up" /></button>
            <button v-if="f.is_feature" class="btn btn-sm btn-icon" :disabled="!!busy || f.suppressed" :title="tr('下移', 'Move down')" @click="moveFeature(f, 'down')"><Icon name="chevron" :size="14" /></button>
            <button class="btn btn-sm btn-icon" :disabled="!!busy" :title="tr('回滚预览：只保留到此特征', 'Rollback preview: keep features up to this one')" @click="rollbackFeature(f)"><Icon name="history" :size="14" /></button>
          </div>
        </div>
      </div>
      <p class="st-note">{{ tr('修改数值后可直接点「应用」生成新版本，或先「预览」查看效果再确认；抑制 / 上移 / 下移 / 回滚都会先给出预览，确认后才会写入当前项目。', 'After editing values, click "Apply" to create a new version, or "Preview" to inspect the result first. Suppress / move up / move down / rollback also show a preview and are written to the project only after you confirm.') }}</p>
    </div>

    <div class="st-sec">
      <h4><Icon name="plus" :size="15" />{{ tr('插入新特征', 'Insert New Feature') }}</h4>
      <div class="st-form">
        <div class="st-field">
          <label>{{ tr('特征类型', 'Feature type') }}</label>
          <select class="select" :value="insertKind" @change="setKind(($event.target as HTMLSelectElement).value)">
            <optgroup v-for="g in insertGroups" :key="g.name" :label="g.label">
              <option v-for="o in g.ops" :key="o.value" :value="o.value">{{ o.label }}</option>
            </optgroup>
          </select>
        </div>
        <div class="st-field">
          <label>{{ tr('插入位置', 'Insert position') }}</label>
          <select class="select" :value="afterLine === null ? '' : String(afterLine)" @change="afterLine = ($event.target as HTMLSelectElement).value === '' ? null : Number(($event.target as HTMLSelectElement).value)">
            <option value="">{{ tr('脚本末尾（追加）', 'End of script (append)') }}</option>
            <option v-for="f in lineOptions" :key="f.line" :value="String(f.line)">{{ tr(`第 ${f.line} 行之后`, `After line ${f.line}`) }} · {{ f.call }}</option>
          </select>
        </div>
        <div v-for="fld in insertFields" :key="fld.key" class="st-field">
          <label>{{ fld.label }}</label>
          <select v-if="fld.type === 'select'" v-model="insertForm[fld.key]" class="select">
            <option v-for="op in fld.options" :key="op.value" :value="op.value">{{ op.label }}</option>
          </select>
          <input v-else v-model="insertForm[fld.key]" class="input" type="number" step="any" :placeholder="fld.hint" :title="fld.hint" />
        </div>
      </div>
      <p class="st-note">{{ insertDef.hint }}</p>
      <div class="st-actions">
        <button class="btn btn-primary" :disabled="!!insertBusy" @click="insertPreview">
          <Icon :name="insertBusy === 'preview' ? 'refresh' : 'eye'" :size="14" :class="{ spin: insertBusy === 'preview' }" />{{ tr('预览', 'Preview') }}
        </button>
        <button class="btn" :disabled="!!insertBusy" @click="insertApply">
          <Icon :name="insertBusy === 'apply' ? 'refresh' : 'check'" :size="14" :class="{ spin: insertBusy === 'apply' }" />{{ tr('直接应用为新版本', 'Apply as new version') }}
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.fp-check { display: inline-flex; align-items: center; gap: 4px; font-size: 12px; color: var(--text-2); font-weight: 400; cursor: pointer; }
.fp-item.suppressed { opacity: 0.72; border-style: dashed; }
.fp-head { display: flex; align-items: center; gap: 6px; min-width: 0; }
.fp-call { font-size: 13px; color: #c7d2fe; flex-shrink: 0; }
.fp-target { font-size: 12px; min-width: 0; flex: 1 1 60px; max-width: 260px; }
.fp-head .grow { flex: 1 0 0; }
.fp-code { margin: 6px 0 0; padding: 8px 10px; background: #05080f; border: 1px solid var(--border-strong); border-radius: 9px; font-size: 11.5px; line-height: 1.5; color: #cbd5e1; overflow-x: auto; max-height: 180px; overflow-y: auto; }
.fp-code i { display: block; font-style: normal; white-space: pre; }
.fp-nums { display: flex; flex-wrap: wrap; gap: 6px 8px; margin-top: 8px; }
.fp-num { display: flex; flex-direction: column; gap: 2px; width: 88px; }
.fp-num label { font-size: 11px; color: var(--text-3); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.fp-actions { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 8px; align-items: center; }
.fp-actions .up { transform: rotate(180deg); }
.up { transform: rotate(180deg); }
</style>
