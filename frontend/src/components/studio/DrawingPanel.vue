<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { api, downloadWithName, fetchBlob, type DrawingSpec } from '../../api'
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

const VIEWS = [
  { v: 'front', t: '主视图' },
  { v: 'top', t: '俯视图' },
  { v: 'right', t: '右视图' },
  { v: 'iso', t: '轴测图' },
]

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
    error.value = errText(e, '加载工程图预览失败')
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
    error.value = errText(e, '加载工程图配置失败')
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
    toast('最多 24 条标注', 'info')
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
    toast('最多 20 条技术要求', 'info')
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
    if (showToast) toast('工程图已更新', 'ok')
  } catch (e) {
    error.value = errText(e, '保存失败')
    toast(error.value, 'error', 6000)
  } finally {
    busy.value = ''
  }
}

async function resetAuto() {
  if (!auto.value) return
  if (!window.confirm('恢复为系统自动生成的标题、标注与说明？已保存的修改会被覆盖。')) return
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
    toast(errText(e, '下载失败'), 'error', 5000)
  } finally {
    busy.value = ''
  }
}
</script>

<template>
  <div class="st-sec">
    <div class="st-row">
      <div class="st-note grow">
        编辑 2D 工程图的标题、外形尺寸、引出标注与技术要求，保存后重新渲染图纸。
      </div>
      <button class="btn btn-sm" :disabled="!!busy" @click="load"><Icon name="refresh" :size="14" /> 重新加载</button>
    </div>
    <div v-if="error" class="st-err">{{ error }}</div>
    <div v-if="loading && !spec" class="st-empty"><span class="spin" /> 加载工程图…</div>
    <template v-else-if="spec">
      <div class="st-actions">
        <button class="btn btn-primary btn-sm" :disabled="!!busy" @click="save()">
          <Icon name="save" :size="14" /> {{ busy === 'save' ? '保存中…' : '保存并重绘' }}
        </button>
        <button class="btn btn-sm" :disabled="!!busy" @click="resetAuto"><Icon name="reset" :size="14" /> 恢复自动</button>
        <span v-if="dirty" class="st-pill warn">有未保存修改</span>
        <span class="grow" />
        <button class="btn btn-sm" :disabled="!!busy" @click="download('svg')"><Icon name="download" :size="14" /> SVG</button>
        <button class="btn btn-sm" :disabled="!!busy" @click="download('dxf')"><Icon name="download" :size="14" /> DXF</button>
        <button class="btn btn-sm" :disabled="!!busy" @click="download('pdf')"><Icon name="download" :size="14" /> PDF</button>
      </div>

      <div class="st-row st-form" style="margin-top: 10px">
        <label class="st-field">
          <span>产品名称（项目名）</span>
          <input class="input st-input-sm" :value="spec.product" disabled />
        </label>
        <label class="st-field">
          <span>图名</span>
          <input class="input st-input-sm" v-model="spec.sheetTitle" @input="touch" />
        </label>
        <label class="st-field">
          <span>图签标签</span>
          <input class="input st-input-sm" v-model="spec.sheetPill" @input="touch" />
        </label>
        <label class="st-field">
          <span>图号</span>
          <input class="input st-input-sm" v-model="spec.docNo" @input="touch" placeholder="自动生成" />
        </label>
      </div>
      <div class="st-row st-form" style="margin-top: 6px">
        <label class="st-field">
          <span>外形 长 L (mm)</span>
          <input class="input st-input-sm" type="number" step="0.1" min="0" v-model.number="spec.overall.length" @input="touch" />
        </label>
        <label class="st-field">
          <span>外形 宽 W (mm)</span>
          <input class="input st-input-sm" type="number" step="0.1" min="0" v-model.number="spec.overall.width" @input="touch" />
        </label>
        <label class="st-field">
          <span>外形 高 H (mm)</span>
          <input class="input st-input-sm" type="number" step="0.1" min="0" v-model.number="spec.overall.height" @input="touch" />
        </label>
      </div>

      <div class="st-row" style="justify-content: space-between; margin-top: 12px">
        <b>引出标注（{{ callouts.length }}/24）</b>
        <button class="btn btn-sm" @click="addCallout"><Icon name="plus" :size="14" /> 添加标注</button>
      </div>
      <div v-if="!callouts.length" class="st-empty">暂无标注</div>
      <div v-for="(c, i) in callouts" :key="i" class="st-card">
        <div class="st-row st-form">
          <label class="st-field">
            <span>视图</span>
            <select class="select" v-model="c.view" @change="touch">
              <option v-for="v in VIEWS" :key="v.v" :value="v.v">{{ v.t }}</option>
            </select>
          </label>
          <label class="st-field wide">
            <span>标注文字</span>
            <input class="input st-input-sm" v-model="c.text" @input="touch" placeholder="例如 Ø8.0 通" />
          </label>
          <label class="st-field">
            <span>锚点 u</span>
            <input class="input st-input-sm" type="number" step="0.5" v-model.number="c.u" @input="touch" />
          </label>
          <label class="st-field">
            <span>锚点 v</span>
            <input class="input st-input-sm" type="number" step="0.5" v-model.number="c.v" @input="touch" />
          </label>
          <label class="st-field">
            <span>偏移 dx</span>
            <input class="input st-input-sm" type="number" step="0.5" v-model.number="c.dx" @input="touch" />
          </label>
          <label class="st-field">
            <span>偏移 dy</span>
            <input class="input st-input-sm" type="number" step="0.5" v-model.number="c.dy" @input="touch" />
          </label>
          <button class="btn btn-sm btn-ghost btn-icon" title="删除标注" @click="removeCallout(i)"><Icon name="trash" :size="14" /></button>
        </div>
      </div>

      <div class="st-row" style="justify-content: space-between; margin-top: 12px">
        <b>技术要求（{{ notes.length }}/20）</b>
        <button class="btn btn-sm" @click="addNote"><Icon name="plus" :size="14" /> 添加条目</button>
      </div>
      <div v-if="!notes.length" class="st-empty">暂无技术要求</div>
      <div v-for="(n, i) in notes" :key="'n' + i" class="st-row" style="margin-top: 4px; gap: 6px">
        <span class="dim" style="width: 20px">{{ i + 1 }}.</span>
        <input class="input st-input-sm grow" v-model="spec.notes[i]" @input="touch" />
        <button class="btn btn-sm btn-ghost btn-icon" title="删除条目" @click="removeNote(i)"><Icon name="trash" :size="14" /></button>
      </div>

      <div v-if="svgUrl" class="st-sec" style="margin-top: 12px">
        <b>图纸预览（v{{ version }}）</b>
        <div style="margin-top: 6px; background: #fff; border: 1px solid var(--border); border-radius: 8px; padding: 6px">
          <img :src="svgUrl" alt="2D 工程图" style="display: block; width: 100%; height: auto" />
        </div>
      </div>
    </template>
    <div v-else-if="!loading" class="st-empty">暂无工程图数据</div>
  </div>
</template>
