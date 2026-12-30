<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api, downloadWithName, fmtNum, type ConfigItem, type ConfigsResp, type ProjectParam } from '../../api'
import { tr } from '../../i18n'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import { useStudio, errText } from './ctx'

const ctx = useStudio()

const loading = ref(false)
const error = ref('')
const configs = ref<ConfigItem[]>([])
const schema = ref<ProjectParam[]>([])
const busy = ref('')

// 表单
const editingId = ref<number | null>(null)
const fName = ref('')
const fNote = ref('')
const fValues = reactive<Record<string, string>>({})
const showForm = ref(false)

// 对比
const compareData = ref<any | null>(null)
const comparing = ref(false)
const showCompare = ref(false)

// 批量重建
const rebuildRes = ref<Array<Record<string, any>> | null>(null)
const rebuilding = ref(false)

function fillValues(src?: Record<string, unknown>) {
  for (const k of Object.keys(fValues)) delete fValues[k]
  for (const s of schema.value) {
    const v = src && src[s.name] !== undefined ? src[s.name] : s.value
    fValues[s.name] = v === undefined || v === null ? '' : String(v)
  }
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const r = await api.get<ConfigsResp>(`/api/projects/${ctx.pid.value}/configs`)
    configs.value = r.configs || []
    schema.value = r.schema || []
    if (showForm.value && editingId.value != null) {
      const cur = configs.value.find((c) => c.id === editingId.value)
      if (!cur) {
        showForm.value = false
        editingId.value = null
      }
    }
  } catch (e) {
    error.value = errText(e, tr('加载参数配置失败', 'Failed to load parameter configs'))
  } finally {
    loading.value = false
  }
}
watch(ctx.version, load)
watch(ctx.pid, load)
onMounted(load)

function startNew() {
  editingId.value = null
  fName.value = ''
  fNote.value = ''
  fillValues()
  showForm.value = true
}

function startEdit(c: ConfigItem) {
  editingId.value = c.id
  fName.value = c.name
  fNote.value = c.note || ''
  fillValues(c.values || {})
  showForm.value = true
}

function collectValues(): Record<string, number> {
  const out: Record<string, number> = {}
  for (const s of schema.value) {
    const raw = fValues[s.name]
    if (raw === undefined || raw === '') continue
    const n = Number(raw)
    if (Number.isFinite(n)) out[s.name] = n
  }
  return out
}

async function saveForm() {
  if (!fName.value.trim()) {
    toast(tr('请填写配置名称', 'Please enter a config name'), 'info')
    return
  }
  busy.value = 'save'
  try {
    const body = { name: fName.value.trim(), values: collectValues(), note: fNote.value.trim() }
    if (editingId.value != null) await api.patch(`/api/projects/${ctx.pid.value}/configs/${editingId.value}`, body)
    else await api.post(`/api/projects/${ctx.pid.value}/configs`, body)
    toast(tr('配置已保存', 'Config saved'), 'ok')
    showForm.value = false
    editingId.value = null
    await load()
  } catch (e) {
    toast(errText(e, tr('保存失败', 'Save failed')), 'error', 5000)
  } finally {
    busy.value = ''
  }
}

async function removeConfig(c: ConfigItem) {
  if (!window.confirm(tr(`删除参数配置「${c.name}」？`, `Delete parameter config "${c.name}"?`))) return
  busy.value = `del:${c.id}`
  try {
    await api.del(`/api/projects/${ctx.pid.value}/configs/${c.id}`)
    toast(tr('已删除', 'Deleted'), 'ok')
    if (editingId.value === c.id) {
      showForm.value = false
      editingId.value = null
    }
    await load()
  } catch (e) {
    toast(errText(e, tr('删除失败', 'Delete failed')), 'error')
  } finally {
    busy.value = ''
  }
}

async function previewApply(c: ConfigItem) {
  busy.value = `pv:${c.id}`
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/configs/${c.id}/apply?preview=1`, {})
    ctx.preview({
      preview: r.preview, code: r.code, source: 'config', title: tr(`配置：${c.name}`, `Config: ${c.name}`),
      note: tr(`参数配置：${c.name}`, `Parameter config: ${c.name}`),
      apply: { url: `/api/projects/${ctx.pid.value}/configs/${c.id}/apply`, body: {} },
    })
  } catch (e) {
    toast(errText(e, tr('预览失败', 'Preview failed')), 'error', 5000)
  } finally {
    busy.value = ''
  }
}

async function applyNow(c: ConfigItem) {
  busy.value = `ap:${c.id}`
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/configs/${c.id}/apply`, {})
    if (r.changed === false) {
      toast(r.reply || tr('没有变化', 'No changes'), 'info')
      return
    }
    toast(r.reply || tr('已应用配置', 'Config applied'), 'ok')
    ctx.applied(r)
  } catch (e) {
    toast(errText(e, tr('应用失败', 'Apply failed')), 'error', 5000)
  } finally {
    busy.value = ''
  }
}

async function compare() {
  if (!configs.value.length) {
    toast(tr('请先新建至少一个参数配置', 'Create at least one parameter config first'), 'info')
    return
  }
  comparing.value = true
  showCompare.value = true
  try {
    compareData.value = await api.post<any>(`/api/projects/${ctx.pid.value}/configs/compare`, {})
  } catch (e) {
    toast(errText(e, tr('对比失败', 'Comparison failed')), 'error', 5000)
  } finally {
    comparing.value = false
  }
}

function cmpCols(): Array<Record<string, any>> {
  return compareData.value?.columns || []
}
function cmpRows(): Array<Record<string, any>> {
  const d = compareData.value || {}
  return [...(d.param_rows || []), ...(d.metric_rows || [])]
}
function fmtCell(v: unknown): string {
  if (v === null || v === undefined || v === '') return '—'
  if (typeof v === 'number') return fmtNum(v, 2)
  return String(v)
}

async function rebuildAll() {
  if (!configs.value.length) {
    toast(tr('还没有参数配置', 'No parameter configs yet'), 'info')
    return
  }
  if (!window.confirm(tr(`依次按 ${configs.value.length} 个配置重建，每个有变化的配置都会生成一个新版本，继续？`, `Rebuild with ${configs.value.length} configs in sequence? Each changed config will create a new version. Continue?`))) return
  rebuilding.value = true
  rebuildRes.value = null
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/configs/rebuild-all`, {})
    rebuildRes.value = r.results || []
    toast(tr('批量重建完成', 'Batch rebuild complete'), 'ok')
    ctx.applied(r)
  } catch (e) {
    toast(errText(e, tr('批量重建失败', 'Batch rebuild failed')), 'error', 5000)
  } finally {
    rebuilding.value = false
  }
}

async function exportCsv() {
  try {
    const name = await downloadWithName(`/api/projects/${ctx.pid.value}/configs/export.csv`, 'configs.csv')
    toast(tr(`已导出 ${name}`, `Exported ${name}`), 'ok')
  } catch (e) {
    toast(errText(e, tr('导出失败', 'Export failed')), 'error')
  }
}

const hasMeta = computed(() => configs.value.some((c) => c.meta && Object.keys(c.meta).length))
</script>

<template>
  <div class="cp">
    <div v-if="error" class="st-err">{{ error }}</div>
    <div class="st-sec">
      <h4>
        <Icon name="table" :size="15" />{{ tr('参数配置', 'Parameter configs') }}
        <span class="st-pill">{{ tr(`${configs.length} 个`, `${configs.length} config${configs.length === 1 ? '' : 's'}`) }}</span>
        <span class="grow"></span>
        <button class="btn btn-sm" :title="tr('刷新', 'Refresh')" :disabled="loading" @click="load"><Icon name="refresh" :size="13" :class="{ spin: loading }" /></button>
        <button class="btn btn-sm" :title="tr('导出全部配置为 CSV', 'Export all configs as CSV')" :disabled="!configs.length" @click="exportCsv"><Icon name="download" :size="13" />CSV</button>
        <button class="btn btn-sm" :title="tr('对比各配置的尺寸、体积、质量与成本', 'Compare size, volume, mass and cost across configs')" :disabled="!configs.length || comparing" @click="compare"><Icon name="compare" :size="13" />{{ tr('对比', 'Compare') }}</button>
        <button class="btn btn-sm" :title="tr('依次按每个配置重建项目', 'Rebuild the project with each config in sequence')" :disabled="!configs.length || rebuilding" @click="rebuildAll"><Icon name="refresh" :size="13" :class="{ spin: rebuilding }" />{{ tr('全部重建', 'Rebuild all') }}</button>
        <button class="btn btn-sm btn-primary" @click="startNew"><Icon name="plus" :size="13" />{{ tr('新建配置', 'New config') }}</button>
      </h4>

      <div v-if="editingId === null && showForm" class="st-card cp-form">
        <h5><Icon name="plus" :size="14" />{{ tr('新建参数配置', 'New parameter config') }}</h5>
        <div class="st-form">
          <div class="st-field"><label>{{ tr('配置名称', 'Config name') }}</label><input v-model="fName" class="input" :placeholder="tr('如 加大款 / 薄壁版', 'e.g. Oversized / Thin-wall')" /></div>
          <div class="st-field"><label>{{ tr('备注（可选）', 'Note (optional)') }}</label><input v-model="fNote" class="input" :placeholder="tr('说明用途', 'Describe the purpose')" /></div>
        </div>
        <div v-if="schema.length" class="st-form cp-vals">
          <div v-for="s in schema" :key="s.name" class="st-field">
            <label :title="s.name">{{ s.label || s.name }} <span class="unit">{{ s.unit }}</span></label>
            <input v-model="fValues[s.name]" class="input" type="number" step="any" :min="s.min ?? undefined" :max="s.max ?? undefined" />
          </div>
        </div>
        <div v-else class="st-note">{{ tr('当前脚本没有可识别的顶层参数（形如 ', 'The current script has no recognizable top-level parameters (constants like ') }}<code>L = 100  # {{ tr('长度', 'length') }}</code>{{ tr(' 的常量），新建的配置暂无可调参数。', '); a new config has no adjustable parameters yet.') }}</div>
        <div class="st-actions">
          <button class="btn btn-primary" :disabled="!!busy" @click="saveForm"><Icon name="check" :size="14" />{{ tr('保存配置', 'Save config') }}</button>
          <button class="btn" @click="showForm = false">{{ tr('取消', 'Cancel') }}</button>
        </div>
      </div>

      <div v-if="loading && !configs.length" class="st-empty"><span class="dots">{{ tr('正在读取配置…', 'Loading configs…') }}</span></div>
      <div v-else-if="!configs.length" class="st-empty">{{ tr('还没有参数配置。点击右上角「新建配置」为同一模型保存多组尺寸方案。', 'No parameter configs yet. Click "New config" at the top right to save multiple size variants for the same model.') }}</div>
      <div v-else class="st-list">
        <div v-for="c in configs" :key="c.id" class="st-card cp-item" :class="{ active: editingId === c.id }">
          <template v-if="editingId === c.id">
            <div class="st-form">
              <div class="st-field"><label>{{ tr('配置名称', 'Config name') }}</label><input v-model="fName" class="input" /></div>
              <div class="st-field"><label>{{ tr('备注', 'Note') }}</label><input v-model="fNote" class="input" /></div>
            </div>
            <div v-if="schema.length" class="st-form cp-vals">
              <div v-for="s in schema" :key="s.name" class="st-field">
                <label :title="s.name">{{ s.label || s.name }} <span class="unit">{{ s.unit }}</span></label>
                <input v-model="fValues[s.name]" class="input" type="number" step="any" />
              </div>
            </div>
            <div class="st-actions">
              <button class="btn btn-primary btn-sm" :disabled="!!busy" @click="saveForm"><Icon name="check" :size="13" />{{ tr('保存', 'Save') }}</button>
              <button class="btn btn-sm" @click="editingId = null">{{ tr('取消', 'Cancel') }}</button>
            </div>
          </template>
          <template v-else>
            <div class="cp-head">
              <b>{{ c.name }}</b>
              <span v-if="c.meta?.version" class="st-pill ok">{{ tr(`已重建 v${c.meta.version}`, `Rebuilt v${c.meta.version}`) }}</span>
              <span v-if="c.meta?.volume_cm3 != null" class="st-pill">{{ fmtNum(c.meta.volume_cm3, 2) }} cm³</span>
              <span v-if="c.meta?.estimate?.cost_total != null" class="st-pill">{{ tr(`成本 ${fmtNum(c.meta.estimate.cost_total, 1)} 元`, `Cost ${fmtNum(c.meta.estimate.cost_total, 1)} CNY`) }}</span>
              <span class="grow"></span>
            </div>
            <div v-if="c.note" class="dim cp-note">{{ c.note }}</div>
            <div class="cp-kv">
              <span v-for="(v, k) in c.values" :key="k" class="st-pill mono" :title="String(k)">{{ k }} = {{ v }}</span>
              <span v-if="!Object.keys(c.values || {}).length" class="dim">{{ tr('（无参数值）', '(No parameter values)') }}</span>
            </div>
            <div class="cp-actions">
              <button class="btn btn-sm" :disabled="!!busy" @click="previewApply(c)"><Icon :name="busy === 'pv:' + c.id ? 'refresh' : 'eye'" :size="13" :class="{ spin: busy === 'pv:' + c.id }" />{{ tr('预览', 'Preview') }}</button>
              <button class="btn btn-sm btn-primary" :disabled="!!busy" @click="applyNow(c)"><Icon :name="busy === 'ap:' + c.id ? 'refresh' : 'check'" :size="13" :class="{ spin: busy === 'ap:' + c.id }" />{{ tr('应用此配置', 'Apply this config') }}</button>
              <button class="btn btn-sm" @click="startEdit(c)"><Icon name="edit" :size="13" />{{ tr('编辑', 'Edit') }}</button>
              <button class="btn btn-sm btn-icon btn-danger" :disabled="!!busy" :title="tr('删除配置', 'Delete config')" @click="removeConfig(c)"><Icon name="trash" :size="13" /></button>
            </div>
          </template>
        </div>
      </div>
      <p class="st-note">{{ tr('配置表保存的是「参数名 → 数值」的组合；应用时会改写脚本对应的参数行并重建模型。切换不同配置即可快速得到多种规格的版本。', 'A config stores a set of parameter name → value pairs. Applying it rewrites the matching parameter lines in the script and rebuilds the model. Switch between configs to quickly produce versions in different specs.') }}</p>
    </div>

    <div v-if="showCompare" class="st-sec">
      <h4>
        <Icon name="compare" :size="15" />{{ tr('配置对比', 'Config comparison') }}
        <span class="grow"></span>
        <button class="btn btn-sm btn-icon btn-ghost" :title="tr('收起对比', 'Collapse comparison')" @click="showCompare = false"><Icon name="close" :size="13" /></button>
      </h4>
      <div v-if="comparing" class="st-empty"><span class="dots">{{ tr('正在重建并对比各配置…', 'Rebuilding and comparing configs…') }}</span></div>
      <div v-else-if="!cmpCols().length" class="st-empty">{{ tr('还没有可对比的配置。', 'No configs to compare yet.') }}</div>
      <div v-else class="st-table-wrap">
        <table class="st-table">
          <thead>
            <tr>
              <th>{{ tr('项目', 'Item') }}</th>
              <th v-for="c in cmpCols()" :key="c.id">
                {{ c.name }}
                <span v-if="!c.ok" class="st-pill err" :title="c.error">{{ tr('失败', 'Failed') }}</span>
              </th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in cmpRows()" :key="r.key">
              <td class="dim">{{ r.label }}</td>
              <td v-for="(v, i) in r.values" :key="i" class="mono">{{ fmtCell(v) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div v-if="rebuildRes" class="st-sec">
      <h4><Icon name="refresh" :size="15" />{{ tr('批量重建结果', 'Batch rebuild results') }}</h4>
      <div class="st-list">
        <div v-for="r in rebuildRes" :key="r.id" class="st-card cp-res">
          <b>{{ r.name }}</b>
          <span v-if="r.skipped" class="st-pill">{{ tr(`无变化（v${r.version}）`, `No changes (v${r.version})`) }}</span>
          <span v-else-if="r.ok" class="st-pill ok">→ v{{ r.version }}</span>
          <span v-else class="st-pill err">{{ tr('失败', 'Failed') }}</span>
          <span v-if="r.error" class="st-err cp-res-err">{{ r.error }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.cp-form { padding: 11px 12px; border-color: var(--brand-line); margin-bottom: 10px; }
.cp-form h5 { margin: 0 0 9px; font-size: 13px; display: flex; align-items: center; gap: 6px; }
.cp-vals { margin-top: 9px; }
.cp-item.active { border-color: var(--brand-line); }
.cp-head { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.cp-head b { font-size: 13.5px; }
.cp-head .grow { flex: 1; }
.cp-note { font-size: 12px; margin-top: 3px; }
.cp-kv { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 7px; }
.cp-actions { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 9px; align-items: center; }
.cp-res { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }
.cp-res-err { margin: 0; flex: 1 1 100%; }
</style>
