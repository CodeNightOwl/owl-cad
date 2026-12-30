<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api } from '../../api'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import { useStudio, errText } from './ctx'
import { tr } from '../../i18n'

interface FieldDef {
  key: string
  label: string
  type: 'select' | 'select_dep' | 'number'
  options?: any[] | Record<string, any[]>
  dep?: string
  default?: any
  min?: number
  max?: number
  step?: number
}
interface GroupDef {
  key: string
  name: string
  standard: string
  sizes: any[]
  lengths: Record<string, any[]>
  dims: Record<string, Record<string, any>>
  fields: FieldDef[]
}

const ctx = useStudio()
const loading = ref(false)
const error = ref('')
const groups = ref<GroupDef[]>([])
const gkey = ref('')
const vals = reactive<Record<string, any>>({})
const building = ref(false)
const applying = ref(false)
const spec = ref('')
const code = ref('')
const warnings = ref<string[]>([])
const lastPreview = ref<any>(null)

const cur = computed<GroupDef | null>(() => groups.value.find((g) => g.key === gkey.value) || null)

function initGroup(g: GroupDef) {
  const v: Record<string, any> = {}
  for (const f of g.fields) {
    let d: any = f.default
    if (f.type === 'select_dep' && f.options && typeof f.options === 'object' && !Array.isArray(f.options)) {
      // 依赖字段：默认值缺省取所依赖规格的第一项
      const depKey = f.dep || ''
      const depVal = v[depKey]
      const list = (f.options as Record<string, any[]>)[depVal] || []
      if (d == null || !list.includes(d)) d = list[0] ?? d
    }
    v[f.key] = d
  }
  // 覆盖旧键
  for (const k of Object.keys(vals)) delete vals[k]
  Object.assign(vals, v)
}

function onSelect(g: GroupDef, f: FieldDef) {
  if (f.type !== 'select') return
  // 规格变化时，刷新依赖它的 select_dep 字段
  for (const df of g.fields) {
    if (df.type === 'select_dep' && (df.dep || '') === f.key) {
      const list = ((df.options as Record<string, any[]>) || {})[vals[f.key]] || []
      if (list.length && !list.includes(vals[df.key])) vals[df.key] = list[0]
    }
  }
}

function depOptions(f: FieldDef): any[] {
  if (!f.options || Array.isArray(f.options)) return []
  return (f.options as Record<string, any[]>)[vals[f.dep || '']] || []
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const r = await api.get<any>(`/api/projects/${ctx.pid.value}/stdparts`)
    groups.value = r.groups || []
    if (!gkey.value && groups.value.length) gkey.value = groups.value[0].key
    if (cur.value) initGroup(cur.value)
  } catch (e) {
    error.value = errText(e, tr('标准件库加载失败', 'Failed to load standard parts library'))
  } finally {
    loading.value = false
  }
}

watch(gkey, () => {
  if (cur.value) initGroup(cur.value)
  spec.value = ''
  code.value = ''
  lastPreview.value = null
})
watch(() => ctx.pid.value, load)
onMounted(load)

function buildBody(apply: boolean) {
  const g = cur.value
  if (!g) return null
  const params: Record<string, any> = {}
  let size = ''
  let length: number | null = null
  for (const f of g.fields) {
    const v = vals[f.key]
    if (f.key === 'size') size = String(v ?? '')
    else if (f.key === 'length') length = v === '' || v == null ? null : Number(v)
    else {
      if (typeof v === 'number' || typeof v === 'string') {
        const n = Number(v)
        params[f.key] = Number.isFinite(n) && f.type === 'number' ? n : (f.key === 'module' || f.key === 'teeth' || f.key === 'width' || f.key === 'bore') ? n : v
      }
    }
  }
  return { group: g.key, size, length, params, apply }
}

async function run(apply: boolean) {
  if (!cur.value) return
  if (apply) applying.value = true
  else building.value = true
  error.value = ''
  try {
    const body = buildBody(apply)
    if (!body) return
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/stdparts`, body)
    spec.value = r.spec || ''
    code.value = r.code || ''
    warnings.value = []
    if (apply) {
      lastPreview.value = null
      toast(tr(`已插入标准件：${r.spec || body.group}`, `Standard part inserted: ${r.spec || body.group}`), 'ok')
      ctx.applied(r)
    } else {
      const pb = buildBody(true)
      lastPreview.value = r
      ctx.preview({
        preview: r.preview,
        code: r.code,
        title: r.spec || tr('标准件预览', 'Standard part preview'),
        note: r.spec || '',
        source: 'stdparts',
        apply: pb ? { url: `/api/projects/${ctx.pid.value}/stdparts`, body: pb } : undefined,
        canApply: true,
        applyLabel: tr('插入为新版本', 'Insert as new version'),
      })
    }
  } catch (e) {
    error.value = errText(e, apply ? tr('插入标准件失败', 'Failed to insert standard part') : tr('生成标准件失败', 'Failed to generate standard part'))
  } finally {
    building.value = false
    applying.value = false
  }
}

const dimsRows = computed(() => {
  const g = cur.value
  if (!g) return []
  const d = g.dims?.[String(vals.size ?? '')]
  if (!d) return []
  return Object.entries(d).map(([k, v]) => ({ k, v }))
})
</script>

<template>
  <div class="st-sec">
    <div class="st-note" style="margin-bottom: 10px">
      {{ tr('国标常用标准件参数化生成：螺栓、螺钉、螺母、垫圈、轴承、O 形圈、圆柱销、铝型材、步进电机与直齿轮，可直接预览并插入为新版本。', 'Parametric generation of common standard parts: bolts, screws, nuts, washers, bearings, O-rings, dowel pins, aluminum extrusions, stepper motors and spur gears. Preview and insert as a new version directly.') }}
    </div>
    <div v-if="error" class="st-err">{{ error }}</div>
    <div v-if="loading && !groups.length" class="st-empty"><span class="spin" /> {{ tr('加载标准件库…', 'Loading standard parts library…') }}</div>
    <template v-else-if="cur">
      <div class="st-form">
        <label class="st-field">
          <span>{{ tr('类别', 'Category') }}</span>
          <select class="select" v-model="gkey">
            <option v-for="g in groups" :key="g.key" :value="g.key">{{ g.name }}{{ tr('（', ' (') }}{{ g.standard }}{{ tr('）', ')') }}</option>
          </select>
        </label>
        <template v-for="f in cur.fields" :key="f.key">
          <label class="st-field">
            <span>{{ f.label }}</span>
            <select v-if="f.type === 'select'" class="select" v-model="vals[f.key]" @change="onSelect(cur, f)">
              <option v-for="o in (f.options as any[])" :key="String(o)" :value="o">{{ o }}</option>
            </select>
            <select v-else-if="f.type === 'select_dep'" class="select" v-model="vals[f.key]">
              <option v-for="o in depOptions(f)" :key="String(o)" :value="o">{{ o }}</option>
            </select>
            <input v-else class="input" type="number" v-model.number="vals[f.key]" :min="f.min" :max="f.max" :step="f.step || 1" />
          </label>
        </template>
      </div>

      <div v-if="dimsRows.length" class="st-kv" style="margin-top: 8px">
        <div v-for="r in dimsRows" :key="r.k"><span>{{ r.k }}</span><b class="st-mono">{{ r.v }}</b></div>
      </div>

      <div class="st-actions">
        <button class="btn btn-primary btn-sm" :disabled="building || applying" @click="run(false)">
          <Icon name="eye" :size="14" /> {{ building ? tr('生成中…', 'Generating…') : tr('预览', 'Preview') }}
        </button>
        <button class="btn btn-sm" :disabled="building || applying" @click="run(true)">
          <Icon name="plus" :size="14" /> {{ applying ? tr('插入中…', 'Inserting…') : tr('直接插入为新版本', 'Insert as new version') }}
        </button>
        <span class="dim">{{ tr('预览后在右侧确认并「应用为新版本」', 'Confirm in the preview on the right and click "Apply as new version"') }}</span>
      </div>

      <div v-if="spec" class="st-ok" style="margin-top: 8px"><b>{{ spec }}</b></div>
      <details v-if="code" style="margin-top: 8px">
        <summary style="cursor: pointer; font-size: 12.5px; color: var(--text-2)">{{ tr('查看生成脚本', 'View generated script') }}</summary>
        <pre class="st-mono" style="margin-top: 6px; max-height: 260px; overflow: auto; font-size: 11.5px; white-space: pre; background: rgba(148, 163, 184, 0.07); border: 1px solid var(--border); border-radius: 9px; padding: 8px">{{ code }}</pre>
      </details>
    </template>
    <div v-else-if="!loading" class="st-empty">{{ tr('暂无标准件数据', 'No standard parts data') }}</div>
  </div>
</template>
