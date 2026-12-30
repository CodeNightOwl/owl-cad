<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { api, ApiError, type PreviewInfo, type VersionInfo } from '../api'
import { toast } from '../toast'
import Icon from './Icon.vue'
import PreviewBox from './studio/PreviewBox.vue'
import { tr } from '../i18n'

const props = defineProps<{ pid: string; version: number; code: string }>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'done', v: VersionInfo): void }>()

const code = ref(props.code || '')
const note = ref(tr('手动编辑脚本', 'Manual script edit'))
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
    err.value = e instanceof ApiError ? e.message : tr('预览失败', 'Preview failed')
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
      note: note.value.trim() || tr('手动编辑脚本', 'Manual script edit'),
      source: 'manual',
    })
    emit('done', r.version)
  } catch (e: any) {
    err.value = e instanceof ApiError ? e.message : tr('应用失败', 'Apply failed')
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
      code: code.value, note: note.value.trim() || tr('手动编辑脚本', 'Manual script edit'),
    })
    emit('done', r.version)
  } catch (e: any) {
    err.value = e instanceof ApiError ? e.message : tr('运行失败', 'Run failed')
  } finally {
    running.value = false
  }
}

function onReset() {
  if (running.value || previewing.value || applying.value) return
  if (code.value === props.code) return
  setCode(props.code || '')
  toast(tr('已还原为当前版本脚本（可撤销）', 'Restored to current version script (undoable)'), 'info')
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
          <h3>{{ tr('参数化脚本', 'Parametric Script') }} <span class="sub">{{ tr(`当前 v${version} · 可直接编辑后运行生成新版本`, `Current v${version} · Edit and run to generate a new version`) }}</span></h3>
          <button class="btn btn-sm btn-icon" :disabled="busy()" @click="emit('close')"><Icon name="close" :size="17" /></button>
        </div>
        <div class="modal-body code-body">
          <div class="code-tip">
            <Icon name="info" :size="14" />
            <span>{{ tr('使用 Python 建模脚本，可用库：', 'Write modeling scripts in Python. Available libraries: ') }}<b>build123d</b>{{ tr('、', ', ') }}<b>cadlib</b>{{ tr('、', ', ') }}<b>sheetlib</b>{{ tr('、', ', ') }}<b>mechlib</b>{{ tr('、', ', ') }}<b>gb</b>{{ tr(' 及标准 math。把最终实体赋值给 ', ' and standard math. Assign the final solid to ') }}<code>result</code>{{ tr('；钣金件可额外设置 ', '; for sheet metal parts you can also set ') }}<code>flat</code>{{ tr(' 展开实体。脚本在安全沙箱中执行，失败不会影响当前版本。', ' as the flat pattern solid. Scripts run in a secure sandbox; failures do not affect the current version.') }}</span>
          </div>
          <div class="code-main">
            <div class="code-col">
              <div class="code-bar">
                <button class="btn btn-sm" :disabled="!undoStack.length || busy()" :title="tr('撤销 (Ctrl+Z)', 'Undo (Ctrl+Z)')" @click="undo">
                  <Icon name="back" :size="14" /> {{ tr('撤销', 'Undo') }}
                </button>
                <button class="btn btn-sm" :disabled="!redoStack.length || busy()" :title="tr('重做 (Ctrl+Y)', 'Redo (Ctrl+Y)')" @click="redo">
                  <Icon name="refresh" :size="14" /> {{ tr('重做', 'Redo') }}
                </button>
                <button class="btn btn-sm" :disabled="code === (props.code || '') || busy()" :title="tr('还原为当前版本脚本', 'Restore to current version script')" @click="onReset">
                  <Icon name="reset" :size="14" /> {{ tr('还原', 'Restore') }}
                </button>
                <span class="grow" />
                <span class="dim code-lines">{{ tr(`${code.split('\n').length} 行`, `${code.split('\n').length} line${code.split('\n').length === 1 ? '' : 's'}`) }}</span>
                <button class="btn btn-sm" :disabled="busy() || !code.trim()" :title="tr('先在沙箱构建并预览 3D 模型，确认无误再应用', 'Build and preview the 3D model in the sandbox before applying')" @click="preview">
                  <Icon :name="previewing ? 'refresh' : 'eye'" :size="14" :class="{ spin: previewing }" /> {{ previewing ? tr('预览中…', 'Previewing…') : tr('预览', 'Preview') }}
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
                :title="tr('脚本修改预览', 'Script modification preview')"
                :code="pvCode"
                :busy="applying"
                :apply-label="tr('应用并生成新版本', 'Apply and generate new version')"
                @apply="applyPreview"
                @close="clearPreview"
              />
            </div>
          </div>
          <div v-if="err" class="code-err"><Icon name="warn" :size="15" /><pre>{{ err }}</pre></div>
        </div>
        <div class="modal-foot">
          <div class="note-wrap">
            <span class="muted">{{ tr('版本说明', 'Version note') }}</span>
            <input v-model="note" class="input" maxlength="200" :disabled="busy()" :placeholder="tr('这次修改了什么', 'What changed in this revision?')" />
          </div>
          <button class="btn" :disabled="busy()" @click="emit('close')">{{ tr('取消', 'Cancel') }}</button>
          <button class="btn btn-primary" :disabled="busy() || !code.trim()" @click="run">
            <Icon :name="running ? 'refresh' : 'play'" :size="15" :class="{ spin: running }" />
            {{ running ? tr('正在沙箱中运行…', 'Running in sandbox…') : tr('运行并生成新版本', 'Run and generate new version') }}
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
