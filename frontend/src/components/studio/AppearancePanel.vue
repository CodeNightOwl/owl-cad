<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api, type Appearance, type AppearanceResp } from '../../api'
import { tr } from '../../i18n'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import { useStudio, errText, clone } from './ctx'

const ctx = useStudio()

const loading = ref(false)
const busy = ref('')
const error = ref('')
const materials = ref<Array<{ key: string; name: string; [k: string]: any }>>([])
const processes = ref<Array<{ key: string; name: string; [k: string]: any }>>([])
const draft = reactive<Appearance>({
  material: 'pla',
  process: 'fdm',
  color: '#9fc3f0',
  metalness: 0.35,
  roughness: 0.4,
  opacity: 1.0,
  infill: 25,
})
const saved = ref<Appearance | null>(null)
const dirty = ref(false)

function applyDraft(src: Partial<Appearance>) {
  if (src.material) draft.material = String(src.material)
  if (src.process) draft.process = String(src.process)
  if (src.color && /^#[0-9a-fA-F]{6}$/.test(src.color)) draft.color = src.color.toLowerCase()
  if (src.metalness != null) draft.metalness = Number(src.metalness)
  if (src.roughness != null) draft.roughness = Number(src.roughness)
  if (src.opacity != null) draft.opacity = Number(src.opacity)
  if (src.infill != null) draft.infill = Math.round(Number(src.infill))
}

function pushPreview() {
  ctx.setAppearance({ ...draft })
  dirty.value = true
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const r = await api.get<AppearanceResp>(`/api/projects/${ctx.pid.value}/appearance`)
    materials.value = r.materials || []
    processes.value = r.processes || []
    saved.value = clone(r.appearance)
    applyDraft(r.appearance)
    dirty.value = false
    ctx.setAppearance({ ...draft })
  } catch (e) {
    error.value = errText(e, tr('加载外观失败', 'Failed to load appearance'))
  } finally {
    loading.value = false
  }
}
watch(ctx.pid, load)
onMounted(load)

const curMaterial = computed(() => materials.value.find((m) => m.key === draft.material) || null)
const curProcess = computed(() => processes.value.find((p) => p.key === draft.process) || null)
const procAllowed = computed(() => {
  const m = curMaterial.value as any
  if (!m) return processes.value
  const list: string[] = Array.isArray(m.processes) ? m.processes : []
  if (!list.length) return processes.value
  return processes.value.filter((p) => list.includes(p.key))
})

function onMaterialChange() {
  // 若当前工艺不被新材料支持，切到第一个可用工艺
  const allowed = procAllowed.value
  if (allowed.length && !allowed.some((p) => p.key === draft.process)) {
    draft.process = allowed[0].key
  }
  pushPreview()
}

function onColorInput(e: Event) {
  const v = (e.target as HTMLInputElement).value
  if (/^#[0-9a-fA-F]{6}$/.test(v)) {
    draft.color = v.toLowerCase()
    pushPreview()
  }
}

function onHexInput(e: Event) {
  const v = (e.target as HTMLInputElement).value.trim()
  if (/^#[0-9a-fA-F]{6}$/.test(v)) {
    draft.color = v.toLowerCase()
    pushPreview()
  }
}

function numField(key: 'metalness' | 'roughness' | 'opacity' | 'infill', min: number, max: number) {
  const v = Number(draft[key])
  draft[key] = Number.isFinite(v) ? Math.min(max, Math.max(min, v)) : min
  pushPreview()
}

function onRange(key: 'metalness' | 'roughness' | 'opacity' | 'infill', e: Event) {
  const v = Number((e.target as HTMLInputElement).value)
  if (!Number.isFinite(v)) return
  if (key === 'infill') draft.infill = Math.round(v)
  else draft[key] = v
  pushPreview()
}

function fmt2(v: number) {
  const n = Number(v)
  return Number.isFinite(n) ? n.toFixed(2) : '—'
}

function resetDraft() {
  if (saved.value) {
    applyDraft(saved.value)
    dirty.value = false
    ctx.setAppearance({ ...draft })
  }
}

async function save() {
  busy.value = 'save'
  error.value = ''
  try {
    const r = await api.put<{ ok: boolean; appearance: Appearance }>(`/api/projects/${ctx.pid.value}/appearance`, { ...draft })
    saved.value = clone(r.appearance)
    applyDraft(r.appearance)
    dirty.value = false
    ctx.setAppearance({ ...draft })
    toast(tr('外观已保存', 'Appearance saved'), 'ok')
  } catch (e) {
    toast(errText(e, tr('保存失败', 'Save failed')), 'error', 5000)
  } finally {
    busy.value = ''
  }
}

const PRESETS = computed(() => [
  { t: tr('浅蓝', 'Light blue'), c: '#9fc3f0' },
  { t: tr('深空灰', 'Space gray'), c: '#4a5568' },
  { t: tr('工程橙', 'Engineering orange'), c: '#f08a3c' },
  { t: tr('象牙白', 'Ivory'), c: '#ece7da' },
  { t: tr('哑光黑', 'Matte black'), c: '#22262c' },
  { t: tr('金属银', 'Metallic silver'), c: '#b9c2cc' },
])

function usePreset(c: string) {
  draft.color = c
  pushPreview()
}
</script>

<template>
  <div class="st-sec">
    <div class="st-row">
      <div class="st-note grow">{{ tr('调整外观参数会实时反映到主 3D 视图；保存后下次打开项目仍然生效。', 'Appearance changes are reflected in the main 3D view in real time and persist the next time the project is opened after saving.') }}</div>
      <button class="btn btn-sm" :disabled="loading" @click="load"><Icon name="refresh" :size="14" /> {{ tr('重新加载', 'Reload') }}</button>
    </div>
    <div v-if="error" class="st-err">{{ error }}</div>

    <div class="st-row st-form" style="margin-top: 10px">
      <label class="st-field">
        <span>{{ tr('材料', 'Material') }}</span>
        <select class="select" v-model="draft.material" @change="onMaterialChange">
          <option v-for="m in materials" :key="m.key" :value="m.key">{{ m.name }}</option>
        </select>
      </label>
      <label class="st-field">
        <span>{{ tr('工艺', 'Process') }}</span>
        <select class="select" v-model="draft.process" @change="pushPreview">
          <option v-for="p in procAllowed" :key="p.key" :value="p.key">{{ p.name }}</option>
        </select>
      </label>
      <label class="st-field">
        <span>{{ tr('颜色', 'Color') }}</span>
        <div class="st-row" style="gap: 6px; flex-wrap: nowrap">
          <input type="color" :value="draft.color" @input="onColorInput" style="width: 42px; height: 32px; padding: 0; border: 1px solid var(--border); border-radius: 6px; background: transparent" />
          <input class="input st-input-sm st-mono" style="width: 96px" :value="draft.color" @change="onHexInput" placeholder="#RRGGBB" />
        </div>
      </label>
    </div>
    <div class="st-row" style="margin-top: 6px; gap: 6px; flex-wrap: wrap">
      <button v-for="p in PRESETS" :key="p.c" class="btn btn-sm" :class="{ active: draft.color === p.c }" @click="usePreset(p.c)">
        <span :style="{ display: 'inline-block', width: '12px', height: '12px', borderRadius: '3px', background: p.c, border: '1px solid rgba(0,0,0,.2)', marginRight: '4px', verticalAlign: '-1px' }" />{{ p.t }}
      </button>
    </div>

    <div class="st-card" style="margin-top: 12px">
      <b>{{ tr('材质外观', 'Material appearance') }}</b>
      <div class="st-row st-form" style="margin-top: 8px">
        <label class="st-field">
          <span>{{ tr(`金属度 ${fmt2(draft.metalness)}`, `Metalness ${fmt2(draft.metalness)}`) }}</span>
          <input type="range" min="0" max="1" step="0.01" :value="draft.metalness" @input="onRange('metalness', $event)" />
          <input class="input st-input-sm" type="number" min="0" max="1" step="0.01" v-model.number="draft.metalness" @change="numField('metalness', 0, 1)" />
        </label>
        <label class="st-field">
          <span>{{ tr(`粗糙度 ${fmt2(draft.roughness)}`, `Roughness ${fmt2(draft.roughness)}`) }}</span>
          <input type="range" min="0.02" max="1" step="0.01" :value="draft.roughness" @input="onRange('roughness', $event)" />
          <input class="input st-input-sm" type="number" min="0.02" max="1" step="0.01" v-model.number="draft.roughness" @change="numField('roughness', 0.02, 1)" />
        </label>
        <label class="st-field">
          <span>{{ tr(`不透明度 ${fmt2(draft.opacity)}`, `Opacity ${fmt2(draft.opacity)}`) }}</span>
          <input type="range" min="0.15" max="1" step="0.01" :value="draft.opacity" @input="onRange('opacity', $event)" />
          <input class="input st-input-sm" type="number" min="0.15" max="1" step="0.01" v-model.number="draft.opacity" @change="numField('opacity', 0.15, 1)" />
        </label>
      </div>
    </div>

    <div class="st-card" style="margin-top: 8px">
      <b>{{ tr('工艺参数', 'Process parameters') }}</b>
      <div class="st-row st-form" style="margin-top: 8px">
        <label class="st-field">
          <span>{{ tr(`填充率 ${draft.infill}%（仅打印工艺参考）`, `Infill ${draft.infill}% (print processes only)`) }}</span>
          <input type="range" min="5" max="100" step="1" :value="draft.infill" @input="onRange('infill', $event)" />
          <input class="input st-input-sm" type="number" min="5" max="100" step="1" v-model.number="draft.infill" @change="numField('infill', 5, 100)" />
        </label>
      </div>
      <div v-if="curMaterial" class="st-note" style="margin-top: 6px">
        {{ tr('材料：', 'Material: ') }}{{ curMaterial.name }}
        <template v-if="curMaterial.density"> · {{ tr(`密度 ${curMaterial.density} g/cm³`, `Density ${curMaterial.density} g/cm³`) }}</template>
        <template v-if="curMaterial.price"> · {{ tr(`参考价 ${curMaterial.price} 元/kg`, `Ref. price ${curMaterial.price} CNY/kg`) }}</template>
      </div>
      <div v-if="curProcess" class="st-note">{{ tr('工艺：', 'Process: ') }}{{ curProcess.name }}<template v-if="curProcess.note"> — {{ curProcess.note }}</template></div>
    </div>

    <div class="st-actions" style="margin-top: 12px">
      <button class="btn btn-primary btn-sm" :disabled="!!busy" @click="save">
        <Icon name="save" :size="14" /> {{ busy === 'save' ? tr('保存中…', 'Saving…') : tr('保存外观', 'Save appearance') }}
      </button>
      <button class="btn btn-sm" :disabled="!!busy || !dirty" @click="resetDraft"><Icon name="reset" :size="14" /> {{ tr('撤销未保存修改', 'Discard unsaved changes') }}</button>
      <span v-if="dirty" class="st-pill warn">{{ tr('预览中，尚未保存', 'Previewing (unsaved)') }}</span>
      <span v-else class="st-pill ok">{{ tr('已保存', 'Saved') }}</span>
    </div>
  </div>
</template>
