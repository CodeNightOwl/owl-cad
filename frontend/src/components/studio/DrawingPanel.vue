<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { api, downloadWithName, fetchBlob, type DrawingSpec } from '../../api'
import { tr } from '../../i18n'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import { useStudio, errText, clone } from './ctx'

const ctx = useStudio()

const loading = ref(false)
const busy = ref('')
const error = ref('')
const spec = ref<DrawingSpec | null>(null)
const auto = ref<DrawingSpec | null>(null)
const version = ref<number>(ctx.version.value || 1)
const dirty = ref(false)
const svgUrl = ref('')
const urls = ref<{ svg_url: string; dxf_url: string; pdf_url: string } | null>(null)

const VIEWS = computed(() => [
  { v: 'front', t: tr('主视图', 'Front') },
  { v: 'top', t: tr('俯视图', 'Top') },
  { v: 'right', t: tr('右视图', 'Right') },
  { v: 'iso', t: tr('轴测图', 'Isometric') },
])

function revoke() {
  if (svgUrl.value) {
    URL.revokeObjectURL(svgUrl.value)
    svgUrl.value = ''
  }
}

async function loadSvg(path: string) {
  try {
    const blob = await fetchBlob(path)
    const next = URL.createObjectURL(blob)
    revoke()
    svgUrl.value = next
  } catch (e) {
    error.value = errText(e, tr('加载工程图预览失败', 'Failed to load drawing preview'))
  }
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const r = await api.get<{ spec: DrawingSpec; auto: DrawingSpec; version: number; product: string }>(
      `/api/projects/${ctx.pid.value}/drawing?version=${ctx.version.value}`,
    )
    spec.value = clone(r.spec)
    auto.value = clone(r.auto)
    version.value = r.version
    dirty.value = false
    urls.value = null
    const base = `/api/projects/${ctx.pid.value}/versions/${r.version}/drawing.svg`
    await loadSvg(base)
  } catch (e) {
    error.value = errText(e, tr('加载工程图配置失败', 'Failed to load drawing settings'))
  } finally {
    loading.value = false
  }
}
watch(ctx.version, load)
watch(ctx.pid, load)
onMounted(load)
onBeforeUnmount(revoke)

function touch() {
  dirty.value = true
}

const callouts = computed(() => spec.value?.callouts || [])
const notes = computed(() => spec.value?.notes || [])

function addCallout() {
  if (!spec.value) return
  if (callouts.value.length >= 24) {
    toast(tr('最多 24 条标注', 'Up to 24 callouts allowed'), 'info')
    return
  }
  spec.value.callouts.push({ view: 'front', u: 0, v: 0, text: '', dx: 10, dy: 10 })
  touch()
}

function removeCallout(i: number) {
  if (!spec.value) return
  spec.value.callouts.splice(i, 1)
  touch()
}

function addNote() {
  if (!spec.value) return
  if (notes.value.length >= 20) {
    toast(tr('最多 20 条技术要求', 'Up to 20 technical notes allowed'), 'info')
    return
  }
  spec.value.notes.push('')
  touch()
}

function removeNote(i: number) {
  if (!spec.value) return
  spec.value.notes.splice(i, 1)
  touch()
}

async function save(showToast = true) {
  if (!spec.value) return
  busy.value = 'save'
  error.value = ''
  try {
    const s = clone(spec.value)
    s.notes = (s.notes || []).map((x) => String(x || '').trim()).filter((x) => x)
    s.callouts = (s.callouts || []).map((c) => ({ ...c, text: String(c.text ?? '') }))
    const r = await api.put<{ ok: boolean; spec: DrawingSpec; version: number; token: number; svg_url: string; dxf_url: string; pdf_url: string }>(
      `/api/projects/${ctx.pid.value}/drawing?version=${version.value}`,
      { spec: s },
    )
    spec.value = clone(r.spec)
    urls.value = { svg_url: r.svg_url, dxf_url: r.dxf_url, pdf_url: r.pdf_url }
    dirty.value = false
    await loadSvg(r.svg_url)
    if (showToast) toast(tr('工程图已更新', 'Drawing updated'), 'ok')
  } catch (e) {
    error.value = errText(e, tr('保存失败', 'Save failed'))
    toast(error.value, 'error', 6000)
  } finally {
    busy.value = ''
  }
}

async function resetAuto() {
  if (!auto.value) return
  if (!window.confirm(tr('恢复为系统自动生成的标题、标注与说明？已保存的修改会被覆盖。', 'Restore the system-generated title, callouts and notes? Saved changes will be overwritten.'))) return
  spec.value = clone(auto.value)
  dirty.value = true
  await save()
}

async function download(kind: 'svg' | 'dxf' | 'pdf') {
  if (!spec.value) return
  if (dirty.value || !urls.value) {
    await save(false)
  }
  const u = urls.value
  if (!u) return
  const product = (spec.value.product || 'drawing').replace(/[\\/:*?"<>|\s]+/g, '_')
  const path = kind === 'svg' ? u.svg_url : kind === 'dxf' ? u.dxf_url : u.pdf_url
  busy.value = `dl:${kind}`
  try {
    await downloadWithName(path, `${product}.${kind}`)
  } catch (e) {
    toast(errText(e, tr('下载失败', 'Download failed')), 'error', 5000)
  } finally {
    busy.value = ''
  }
}
</script>

<template>
  <div class="st-sec">
    <div class="st-row">
      <div class="st-note grow">
        {{ tr('编辑 2D 工程图的标题、外形尺寸、引出标注与技术要求，保存后重新渲染图纸。', 'Edit the title, overall dimensions, callouts and technical notes of the 2D drawing. The sheet is re-rendered after saving.') }}
      </div>
      <button class="btn btn-sm" :disabled="!!busy" @click="load"><Icon name="refresh" :size="14" /> {{ tr('重新加载', 'Reload') }}</button>
    </div>
    <div v-if="error" class="st-err">{{ error }}</div>
    <div v-if="loading && !spec" class="st-empty"><span class="spin" /> {{ tr('加载工程图…', 'Loading drawing…') }}</div>
    <template v-else-if="spec">
      <div class="st-actions">
        <button class="btn btn-primary btn-sm" :disabled="!!busy" @click="save()">
          <Icon name="save" :size="14" /> {{ busy === 'save' ? tr('保存中…', 'Saving…') : tr('保存并重绘', 'Save & redraw') }}
        </button>
        <button class="btn btn-sm" :disabled="!!busy" @click="resetAuto"><Icon name="reset" :size="14" /> {{ tr('恢复自动', 'Restore auto') }}</button>
        <span v-if="dirty" class="st-pill warn">{{ tr('有未保存修改', 'Unsaved changes') }}</span>
        <span class="grow" />
        <button class="btn btn-sm" :disabled="!!busy" @click="download('svg')"><Icon name="download" :size="14" /> SVG</button>
        <button class="btn btn-sm" :disabled="!!busy" @click="download('dxf')"><Icon name="download" :size="14" /> DXF</button>
        <button class="btn btn-sm" :disabled="!!busy" @click="download('pdf')"><Icon name="download" :size="14" /> PDF</button>
      </div>

      <div class="st-row st-form" style="margin-top: 10px">
        <label class="st-field">
          <span>{{ tr('产品名称（项目名）', 'Product name (project name)') }}</span>
          <input class="input st-input-sm" :value="spec.product" disabled />
        </label>
        <label class="st-field">
          <span>{{ tr('图名', 'Sheet title') }}</span>
          <input class="input st-input-sm" v-model="spec.sheetTitle" @input="touch" />
        </label>
        <label class="st-field">
          <span>{{ tr('图签标签', 'Title block tag') }}</span>
          <input class="input st-input-sm" v-model="spec.sheetPill" @input="touch" />
        </label>
        <label class="st-field">
          <span>{{ tr('图号', 'Drawing no.') }}</span>
          <input class="input st-input-sm" v-model="spec.docNo" @input="touch" :placeholder="tr('自动生成', 'Auto-generated')" />
        </label>
      </div>
      <div class="st-row st-form" style="margin-top: 6px">
        <label class="st-field">
          <span>{{ tr('外形 长 L (mm)', 'Overall length L (mm)') }}</span>
          <input class="input st-input-sm" type="number" step="0.1" min="0" v-model.number="spec.overall.length" @input="touch" />
        </label>
        <label class="st-field">
          <span>{{ tr('外形 宽 W (mm)', 'Overall width W (mm)') }}</span>
          <input class="input st-input-sm" type="number" step="0.1" min="0" v-model.number="spec.overall.width" @input="touch" />
        </label>
        <label class="st-field">
          <span>{{ tr('外形 高 H (mm)', 'Overall height H (mm)') }}</span>
          <input class="input st-input-sm" type="number" step="0.1" min="0" v-model.number="spec.overall.height" @input="touch" />
        </label>
      </div>

      <div class="st-row" style="justify-content: space-between; margin-top: 12px">
        <b>{{ tr('引出标注（', 'Callouts (') }}{{ callouts.length }}/24{{ tr('）', ')') }}</b>
        <button class="btn btn-sm" @click="addCallout"><Icon name="plus" :size="14" /> {{ tr('添加标注', 'Add callout') }}</button>
      </div>
      <div v-if="!callouts.length" class="st-empty">{{ tr('暂无标注', 'No callouts yet') }}</div>
      <div v-for="(c, i) in callouts" :key="i" class="st-card">
        <div class="st-row st-form">
          <label class="st-field">
            <span>{{ tr('视图', 'View') }}</span>
            <select class="select" v-model="c.view" @change="touch">
              <option v-for="v in VIEWS" :key="v.v" :value="v.v">{{ v.t }}</option>
            </select>
          </label>
          <label class="st-field wide">
            <span>{{ tr('标注文字', 'Callout text') }}</span>
            <input class="input st-input-sm" v-model="c.text" @input="touch" :placeholder="tr('例如 Ø8.0 通', 'e.g. Ø8.0 THRU')" />
          </label>
          <label class="st-field">
            <span>{{ tr('锚点 u', 'Anchor u') }}</span>
            <input class="input st-input-sm" type="number" step="0.5" v-model.number="c.u" @input="touch" />
          </label>
          <label class="st-field">
            <span>{{ tr('锚点 v', 'Anchor v') }}</span>
            <input class="input st-input-sm" type="number" step="0.5" v-model.number="c.v" @input="touch" />
          </label>
          <label class="st-field">
            <span>{{ tr('偏移 dx', 'Offset dx') }}</span>
            <input class="input st-input-sm" type="number" step="0.5" v-model.number="c.dx" @input="touch" />
          </label>
          <label class="st-field">
            <span>{{ tr('偏移 dy', 'Offset dy') }}</span>
            <input class="input st-input-sm" type="number" step="0.5" v-model.number="c.dy" @input="touch" />
          </label>
          <button class="btn btn-sm btn-ghost btn-icon" :title="tr('删除标注', 'Delete callout')" @click="removeCallout(i)"><Icon name="trash" :size="14" /></button>
        </div>
      </div>

      <div class="st-row" style="justify-content: space-between; margin-top: 12px">
        <b>{{ tr('技术要求（', 'Technical notes (') }}{{ notes.length }}/20{{ tr('）', ')') }}</b>
        <button class="btn btn-sm" @click="addNote"><Icon name="plus" :size="14" /> {{ tr('添加条目', 'Add note') }}</button>
      </div>
      <div v-if="!notes.length" class="st-empty">{{ tr('暂无技术要求', 'No technical notes yet') }}</div>
      <div v-for="(n, i) in notes" :key="'n' + i" class="st-row" style="margin-top: 4px; gap: 6px">
        <span class="dim" style="width: 20px">{{ i + 1 }}.</span>
        <input class="input st-input-sm grow" v-model="spec.notes[i]" @input="touch" />
        <button class="btn btn-sm btn-ghost btn-icon" :title="tr('删除条目', 'Delete note')" @click="removeNote(i)"><Icon name="trash" :size="14" /></button>
      </div>

      <div v-if="svgUrl" class="st-sec" style="margin-top: 12px">
        <b>{{ tr('图纸预览（', 'Drawing preview (') }}v{{ version }}{{ tr('）', ')') }}</b>
        <div style="margin-top: 6px; background: #fff; border: 1px solid var(--border); border-radius: 8px; padding: 6px">
          <img :src="svgUrl" :alt="tr('2D 工程图', '2D drawing')" style="display: block; width: 100%; height: auto" />
        </div>
      </div>
    </template>
    <div v-else-if="!loading" class="st-empty">{{ tr('暂无工程图数据', 'No drawing data') }}</div>
  </div>
</template>
