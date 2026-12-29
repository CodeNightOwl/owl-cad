<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { api, ApiError, type PreviewInfo, type VersionInfo } from '../api'
import { toast } from '../toast'
import Icon from './Icon.vue'
import PreviewBox from './studio/PreviewBox.vue'

const props = defineProps<{ pid: string; version: number; code: string }>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'done', v: VersionInfo): void }>()

const code = ref(props.code || '')
const note = ref('手动编辑脚本')
const running = ref(false)
const previewing = ref(false)
const applying = ref(false)
const err = ref('')

// 预览
const pv = ref<PreviewInfo | null>(null)
const pvCode = ref('')

// 撤销 / 重做
const undoStack = ref<string[]>([])
const redoStack = ref<string[]>([])
const MAX_HISTORY = 100

function pushHistory(prev: string) {
  const st = undoStack.value
  if (st.length && st[st.length - 1] === prev) return
  st.push(prev)
  if (st.length > MAX_HISTORY) st.shift()
  redoStack.value = []
}

function onInput(e: Event) {
  const next = (e.target as HTMLTextAreaElement).value
  if (next === code.value) return
  pushHistory(code.value)
  code.value = next
  if (pv.value) clearPreview()
}

function setCode(next: string, record = true) {
  if (next === code.value) return
  if (record) pushHistory(code.value)
  code.value = next
  if (pv.value) clearPreview()
}

function undo() {
  const st = undoStack.value
  if (!st.length || running.value || previewing.value || applying.value) return
  redoStack.value.push(code.value)
  code.value = st.pop() as string
  if (pv.value) clearPreview()
}

function redo() {
  const st = redoStack.value
  if (!st.length || running.value || previewing.value || applying.value) return
  undoStack.value.push(code.value)
  code.value = st.pop() as string
  if (pv.value) clearPreview()
}

function clearPreview() {
  pv.value = null
  pvCode.value = ''
}

function onKey(e: KeyboardEvent) {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') {
    e.preventDefault()
    if (e.shiftKey) redo()
    else undo()
    return
  }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'y') {
    e.preventDefault()
    redo()
    return
  }
  if (e.key === 'Tab') {
    e.preventDefault()
    const el = e.target as HTMLTextAreaElement
    const s = el.selectionStart, en = el.selectionEnd
    setCode(code.value.slice(0, s) + '    ' + code.value.slice(en))
    requestAnimationFrame(() => { el.selectionStart = el.selectionEnd = s + 4 })
  }
}

function onEsc(e: KeyboardEvent) {
  if (e.key !== 'Escape') return
  if (running.value) return
  if (pv.value) {
    clearPreview()
    return
  }
  emit('close')
}

async function preview() {
  if (!code.value.trim() || previewing.value) return
  previewing.value = true
  err.value = ''
  try {
    const r = await api.post<{ ok: boolean; preview: PreviewInfo }>(`/api/projects/${props.pid}/code/preview`, { code: code.value })
    pv.value = r.preview
    pvCode.value = code.value
  } catch (e: any) {
    err.value = e instanceof ApiError ? e.message : '预览失败'
  } finally {
    previewing.value = false
  }
}

async function applyPreview() {
  if (!pv.value || applying.value || running.value) return
  applying.value = true
  err.value = ''
  try {
    const r = await api.post<{ ok: boolean; version: VersionInfo; reply?: string }>(`/api/projects/${props.pid}/code/apply`, {
      code: pvCode.value,
      note: note.value.trim() || '手动编辑脚本',
      source: 'manual',
    })
    emit('done', r.version)
  } catch (e: any) {
    err.value = e instanceof ApiError ? e.message : '应用失败'
  } finally {
    applying.value = false
  }
}

async function run() {
  if (!code.value.trim() || running.value) return
  running.value = true
  err.value = ''
  try {
    const r = await api.post<{ ok: boolean; version: VersionInfo }>(`/api/projects/${props.pid}/run`, {
      code: code.value, note: note.value.trim() || '手动编辑脚本',
    })
    emit('done', r.version)
  } catch (e: any) {
    err.value = e instanceof ApiError ? e.message : '运行失败'
  } finally {
    running.value = false
  }
}

function onReset() {
  if (running.value || previewing.value || applying.value) return
  if (code.value === props.code) return
  setCode(props.code || '')
  toast('已还原为当前版本脚本（可撤销）', 'info')
}

const busy = () => running.value || previewing.value || applying.value

onMounted(() => window.addEventListener('keydown', onEsc))
onBeforeUnmount(() => window.removeEventListener('keydown', onEsc))
</script>

<template>
  <teleport to="body">
    <div class="modal-mask" @click.self="!busy() && emit('close')">
      <div class="modal code-modal" :class="{ 'with-pv': !!pv }" style="width: 900px; height: 88vh">
        <div class="modal-head">
          <Icon name="code" :size="18" />
          <h3>参数化脚本 <span class="sub">当前 v{{ version }} · 可直接编辑后运行生成新版本</span></h3>
          <button class="btn btn-sm btn-icon" :disabled="busy()" @click="emit('close')"><Icon name="close" :size="17" /></button>
        </div>
        <div class="modal-body code-body">
          <div class="code-tip">
            <Icon name="info" :size="14" />
            <span>使用 Python 建模脚本，可用库：<b>build123d</b>、<b>cadlib</b>、<b>sheetlib</b>、<b>mechlib</b>、<b>gb</b> 及标准 math。把最终实体赋值给 <code>result</code>；钣金件可额外设置 <code>flat</code> 展开实体。脚本在安全沙箱中执行，失败不会影响当前版本。</span>
          </div>
          <div class="code-main">
            <div class="code-col">
              <div class="code-bar">
                <button class="btn btn-sm" :disabled="!undoStack.length || busy()" title="撤销 (Ctrl+Z)" @click="undo">
                  <Icon name="back" :size="14" /> 撤销
                </button>
                <button class="btn btn-sm" :disabled="!redoStack.length || busy()" title="重做 (Ctrl+Y)" @click="redo">
                  <Icon name="refresh" :size="14" /> 重做
                </button>
                <button class="btn btn-sm" :disabled="code === (props.code || '') || busy()" title="还原为当前版本脚本" @click="onReset">
                  <Icon name="reset" :size="14" /> 还原
                </button>
                <span class="grow" />
                <span class="dim code-lines">{{ code.split('\n').length }} 行</span>
                <button class="btn btn-sm" :disabled="busy() || !code.trim()" title="先在沙箱构建并预览 3D 模型，确认无误再应用" @click="preview">
                  <Icon :name="previewing ? 'refresh' : 'eye'" :size="14" :class="{ spin: previewing }" /> {{ previewing ? '预览中…' : '预览' }}
                </button>
              </div>
              <textarea
                :value="code"
                class="code-editor mono"
                spellcheck="false"
                autocapitalize="off"
                autocomplete="off"
                autocorrect="off"
                :disabled="busy()"
                @input="onInput"
                @keydown="onKey"
              ></textarea>
            </div>
            <div v-if="pv" class="code-pv">
              <PreviewBox
                :info="pv"
                title="脚本修改预览"
                :code="pvCode"
                :busy="applying"
                apply-label="应用并生成新版本"
                @apply="applyPreview"
                @close="clearPreview"
              />
            </div>
          </div>
          <div v-if="err" class="code-err"><Icon name="warn" :size="15" /><pre>{{ err }}</pre></div>
        </div>
        <div class="modal-foot">
          <div class="note-wrap">
            <span class="muted">版本说明</span>
            <input v-model="note" class="input" maxlength="200" :disabled="busy()" placeholder="这次修改了什么" />
          </div>
          <button class="btn" :disabled="busy()" @click="emit('close')">取消</button>
          <button class="btn btn-primary" :disabled="busy() || !code.trim()" @click="run">
            <Icon :name="running ? 'refresh' : 'play'" :size="15" :class="{ spin: running }" />
            {{ running ? '正在沙箱中运行…' : '运行并生成新版本' }}
          </button>
        </div>
      </div>
    </div>
  </teleport>
</template>

<style scoped>
.sub { font-weight: 400; color: var(--text-3); font-size: 12.5px; margin-left: 8px; }
.code-body { display: flex; flex-direction: column; gap: 10px; padding: 12px 16px; overflow: hidden; }
.code-tip { display: flex; gap: 7px; font-size: 12.5px; color: var(--text-2); background: rgba(99, 102, 241, 0.1); border: 1px solid rgba(129, 140, 248, 0.24); border-radius: 10px; padding: 9px 11px; line-height: 1.55; flex-shrink: 0; }
.code-tip :deep(svg) { flex-shrink: 0; margin-top: 2px; color: #a5b4fc; }
.code-tip code { background: rgba(148, 163, 184, 0.2); color: #e2e8f0; padding: 0 5px; border-radius: 5px; font-size: 12px; }
.code-main { flex: 1; min-height: 0; display: flex; gap: 10px; }
.code-col { flex: 1; min-width: 0; min-height: 0; display: flex; flex-direction: column; gap: 6px; }
.code-bar { display: flex; align-items: center; gap: 6px; flex-shrink: 0; }
.code-lines { font-size: 12px; }
.code-pv { width: 46%; min-width: 300px; min-height: 0; display: flex; flex-direction: column; border: 1px solid var(--border); border-radius: 12px; overflow: hidden; background: rgba(6, 10, 20, 0.5); padding: 8px; }
.code-pv :deep(.pv) { height: 100%; }
.code-editor { flex: 1; min-height: 0; width: 100%; resize: none; border: 1px solid var(--border-strong); border-radius: 12px; background: #05080f; color: #dbe4f8; padding: 13px 15px; font-size: 12.5px; line-height: 1.6; outline: none; tab-size: 4; white-space: pre; overflow: auto; }
.code-editor:focus { border-color: var(--brand-line); box-shadow: 0 0 0 3px rgba(109, 124, 255, 0.22); }
.code-err { display: flex; gap: 8px; align-items: flex-start; background: var(--err-soft); border: 1px solid rgba(248, 113, 113, 0.38); color: #fca5a5; border-radius: 10px; padding: 9px 11px; font-size: 12.5px; max-height: 120px; overflow: auto; flex-shrink: 0; }
.code-err pre { margin: 0; white-space: pre-wrap; word-break: break-word; font-family: inherit; }
.note-wrap { flex: 1; display: flex; align-items: center; gap: 8px; min-width: 0; }
.note-wrap span { flex-shrink: 0; font-size: 12.5px; }
.note-wrap .input { height: 34px; }

@media (max-width: 640px) {
  .sub { display: block; margin-left: 0; font-size: 12px; }
  .code-body { padding: 8px 10px; gap: 8px; position: relative; }
  .code-tip { font-size: 12px; max-height: 76px; overflow: auto; }
  .code-editor { font-size: 13px; padding: 10px 12px; }
  .code-pv { position: absolute; inset: 0; width: auto; min-width: 0; z-index: 5; background: #070b16; border-radius: 0; border: 0; padding: 10px; }
  .note-wrap { flex: 1 1 100%; }
  .note-wrap .input { height: 40px; font-size: 16px; }
  .code-bar { flex-wrap: wrap; }
}
</style>
