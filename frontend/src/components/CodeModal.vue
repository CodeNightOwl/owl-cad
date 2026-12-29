<script setup lang="ts">
import { ref } from 'vue'
import { api, ApiError, type VersionInfo } from '../api'
import Icon from './Icon.vue'

const props = defineProps<{ pid: string; version: number; code: string }>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'done', v: VersionInfo): void }>()

const code = ref(props.code || '')
const note = ref('手动编辑脚本')
const running = ref(false)
const err = ref('')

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

function onKey(e: KeyboardEvent) {
  if (e.key === 'Tab') {
    e.preventDefault()
    const el = e.target as HTMLTextAreaElement
    const s = el.selectionStart, en = el.selectionEnd
    code.value = code.value.slice(0, s) + '    ' + code.value.slice(en)
    requestAnimationFrame(() => { el.selectionStart = el.selectionEnd = s + 4 })
  }
}
</script>

<template>
  <teleport to="body">
    <div class="modal-mask" @click.self="!running && emit('close')">
      <div class="modal" style="width: 900px; height: 88vh">
        <div class="modal-head">
          <Icon name="code" :size="18" />
          <h3>参数化脚本 <span class="sub">当前 v{{ version }} · 可直接编辑后运行生成新版本</span></h3>
          <button class="btn btn-sm btn-icon" :disabled="running" @click="emit('close')"><Icon name="close" :size="17" /></button>
        </div>
        <div class="modal-body code-body">
          <div class="code-tip">
            <Icon name="info" :size="14" />
            <span>使用 Python 建模脚本，可用库：<b>build123d</b>、<b>cadlib</b>、<b>sheetlib</b>、<b>mechlib</b>、<b>gb</b> 及标准 math。把最终实体赋值给 <code>result</code>；钣金件可额外设置 <code>flat</code> 展开实体。脚本在安全沙箱中执行，失败不会影响当前版本。</span>
          </div>
          <textarea
            v-model="code"
            class="code-editor mono"
            spellcheck="false"
            autocapitalize="off"
            autocomplete="off"
            autocorrect="off"
            :disabled="running"
            @keydown="onKey"
          ></textarea>
          <div v-if="err" class="code-err"><Icon name="warn" :size="15" /><pre>{{ err }}</pre></div>
        </div>
        <div class="modal-foot">
          <div class="note-wrap">
            <span class="muted">版本说明</span>
            <input v-model="note" class="input" maxlength="200" :disabled="running" placeholder="这次修改了什么" />
          </div>
          <button class="btn" :disabled="running" @click="emit('close')">取消</button>
          <button class="btn btn-primary" :disabled="running || !code.trim()" @click="run">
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
.code-editor { flex: 1; min-height: 0; width: 100%; resize: none; border: 1px solid var(--border-strong); border-radius: 12px; background: #05080f; color: #dbe4f8; padding: 13px 15px; font-size: 12.5px; line-height: 1.6; outline: none; tab-size: 4; white-space: pre; overflow: auto; }
.code-editor:focus { border-color: var(--brand-line); box-shadow: 0 0 0 3px rgba(109, 124, 255, 0.22); }
.code-err { display: flex; gap: 8px; align-items: flex-start; background: var(--err-soft); border: 1px solid rgba(248, 113, 113, 0.38); color: #fca5a5; border-radius: 10px; padding: 9px 11px; font-size: 12.5px; max-height: 120px; overflow: auto; flex-shrink: 0; }
.code-err pre { margin: 0; white-space: pre-wrap; word-break: break-word; font-family: inherit; }
.note-wrap { flex: 1; display: flex; align-items: center; gap: 8px; min-width: 0; }
.note-wrap span { flex-shrink: 0; font-size: 12.5px; }
.note-wrap .input { height: 34px; }

@media (max-width: 640px) {
  .sub { display: block; margin-left: 0; font-size: 12px; }
  .code-body { padding: 8px 10px; gap: 8px; }
  .code-tip { font-size: 12px; max-height: 76px; overflow: auto; }
  .code-editor { font-size: 13px; padding: 10px 12px; }
  .note-wrap { flex: 1 1 100%; }
  .note-wrap .input { height: 40px; font-size: 16px; }
}
</style>
