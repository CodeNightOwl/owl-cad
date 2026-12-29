<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import type { Category, Concept, Message, PickInfo } from '../api'
import { fmtNum, shortTime } from '../api'
import Icon from './Icon.vue'
import ConceptCard from './ConceptCard.vue'

const props = defineProps<{
  messages: Message[]
  concepts: Concept[]
  cat: Category
  busy: boolean
  busyLabel: string
  confirmingId: number | null
  previewingId: number | null
  pick?: PickInfo | null
  version?: number
}>()
interface ChatContext {
  context: string
  selected: Array<{ kind: 'face' | 'edge'; type: string; center: number[] }>
}
const emit = defineEmits<{
  (e: 'send', text: string, mode: 'model' | 'concept', ctx: ChatContext): void
  (e: 'confirm', c: Concept): void
  (e: 'preview', c: Concept): void
}>()

const text = ref('')
const mode = ref<'model' | 'concept'>('model')
const useContext = ref(true)
watch(() => props.pick, (p) => { if (p) useContext.value = true })
const scroller = ref<HTMLDivElement | null>(null)
const inputEl = ref<HTMLTextAreaElement | null>(null)

const conceptMap = computed(() => {
  const m: Record<number, Concept> = {}
  for (const c of props.concepts) m[c.id] = c
  return m
})

function scrollBottom(smooth = false) {
  nextTick(() => {
    const el = scroller.value
    if (!el) return
    el.scrollTo({ top: el.scrollHeight, behavior: smooth ? 'smooth' : 'auto' })
  })
}

function autoGrow() {
  const el = inputEl.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = Math.min(el.scrollHeight, 150) + 'px'
}

const pickActive = computed<PickInfo | null>(() => (useContext.value && props.pick ? props.pick : null))

const pickLabel = computed(() => {
  const p = pickActive.value
  if (!p) return ''
  const c = (p.center || []).map((x) => fmtNum(Number(x), 2)).join(', ')
  return `${p.kind === 'edge' ? '边' : '面'} ${p.type || ''} @(${c})`
})

function buildContext(): ChatContext {
  const parts: string[] = []
  if (props.version) parts.push(`当前版本 v${props.version}`)
  const p = pickActive.value
  if (p) parts.push(`主视图拾取：${pickLabel.value}${p.tags ? ' [' + p.tags + ']' : ''}`)
  return {
    context: parts.join('；').slice(0, 2000),
    selected: p ? [{ kind: p.kind, type: p.type || '', center: p.center }] : [],
  }
}

function submit() {
  const t = text.value.trim()
  if (!t || props.busy) return
  const m = props.cat.supports_concept ? mode.value : 'model'
  emit('send', t, m, buildContext())
  text.value = ''
  nextTick(autoGrow)
}

function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
    e.preventDefault()
    submit()
  }
}

function useChip(c: string) {
  if (props.busy) return
  // “出外观方案”类快捷词直接按外观方案模式发送
  if (props.cat.supports_concept && /外观方案|效果图|外观设计/.test(c) && !/不要外观/.test(c)) {
    emit('send', c, 'concept', buildContext())
    return
  }
  if (props.cat.supports_concept && c === '加一个顶盖') {
    text.value = c
    inputEl.value?.focus()
    nextTick(autoGrow)
    return
  }
  emit('send', c, 'model', buildContext())
}

function setMode(m: 'model' | 'concept') {
  mode.value = m
}

function kindLabel(kind: string): string {
  if (kind === 'model') return '模型已更新'
  if (kind === 'confirm') return '结构模型已生成'
  if (kind === 'template') return '模板创建'
  if (kind === 'error') return '生成失败'
  return ''
}

watch(() => props.messages.length, () => scrollBottom(true))
watch(() => props.busy, (b) => { if (b) scrollBottom(true) })
watch(() => props.cat.key, () => { mode.value = 'model' })
</script>

<template>
  <div class="chat">
    <div ref="scroller" class="chat-scroll">
      <!-- 欢迎语 -->
      <div class="welcome">
        <div class="welcome-ic" :style="{ background: cat.color + '26', color: cat.color, border: '1px solid ' + cat.color + '44' }"><Icon :name="cat.icon" :size="18" /></div>
        <div class="grow">
          <div class="welcome-txt">{{ cat.welcome }}</div>
          <div v-if="cat.note" class="welcome-note"><Icon name="info" :size="13" />{{ cat.note }}</div>
        </div>
      </div>

      <div v-for="m in messages" :key="m.id" class="msg" :class="[m.role, m.kind]">
        <template v-if="m.role === 'user'">
          <div class="bubble user-b">{{ m.content }}</div>
        </template>
        <template v-else>
          <div v-if="m.kind === 'concept' && conceptMap[m.ref_id]" class="msg-ai wide">
            <div class="ai-tag"><Icon name="image" :size="13" /><span>外观方案</span><time>{{ shortTime(m.created_at) }}</time></div>
            <ConceptCard
              :concept="conceptMap[m.ref_id]"
              :confirming="confirmingId === m.ref_id"
              :previewing="previewingId === m.ref_id"
              :disabled="busy"
              @confirm="(c) => emit('confirm', c)"
              @preview="(c) => emit('preview', c)"
            />
          </div>
          <div v-else class="msg-ai" :class="{ wide: m.kind === 'confirm' || m.kind === 'template' }">
            <div class="ai-tag">
              <Icon :name="m.kind === 'error' ? 'warn' : m.kind === 'model' || m.kind === 'confirm' ? 'check' : 'chat'" :size="13" :class="m.kind === 'error' ? 'err' : m.kind === 'model' || m.kind === 'confirm' ? 'ok' : ''" />
              <span>{{ kindLabel(m.kind) || '建模助手' }}</span>
              <span v-if="(m.kind === 'model' || m.kind === 'confirm') && m.ref_id" class="badge badge-ok vpill">v{{ m.ref_id }}</span>
              <time>{{ shortTime(m.created_at) }}</time>
            </div>
            <div class="bubble ai-b" :class="{ err: m.kind === 'error' }">{{ m.content }}</div>
          </div>
        </template>
      </div>

      <div v-if="busy" class="msg assistant">
        <div class="msg-ai">
          <div class="ai-tag busy-tag"><Icon name="sparkle" :size="13" class="busy-ic" /><span class="busy-txt">{{ busyLabel || 'AI 正在思考' }}<span class="dots"></span><span class="caret"></span></span></div>
          <div class="thinking">
            <span class="tdot"></span><span class="tdot"></span><span class="tdot"></span>
            <em>通常需要 10 ~ 90 秒，请稍候</em>
          </div>
        </div>
      </div>
    </div>

    <!-- 输入区 -->
    <div class="composer">
      <div v-if="cat.chips?.length" class="chips">
        <button v-for="c in cat.chips" :key="c" class="qchip" :disabled="busy" @click="useChip(c)">{{ c }}</button>
      </div>
      <div v-if="version || pickLabel" class="ctx-bar">
        <span class="ctx-chip" title="AI 会参考当前版本"><Icon name="history" :size="12" />v{{ version }}</span>
        <button v-if="pickLabel" class="ctx-chip pick" :class="{ off: !useContext }" :title="useContext ? '点击不再引用拾取位置' : '点击引用当前拾取位置'" @click="useContext = !useContext">
          <Icon :name="useContext ? 'target' : 'plus'" :size="12" />{{ pickLabel }}
        </button>
      </div>
      <div class="inputbox" :class="{ focus: false }">
        <div v-if="cat.supports_concept" class="modes">
          <button class="mbtn" :class="{ on: mode === 'model' }" :disabled="busy" @click="setMode('model')"><Icon name="cube" :size="14" />直接建模 / 修改</button>
          <button class="mbtn" :class="{ on: mode === 'concept' }" :disabled="busy" @click="setMode('concept')" :title="cat.concept_hint || ''"><Icon name="image" :size="14" />先出外观方案</button>
        </div>
        <div v-if="cat.supports_concept && mode === 'concept'" class="mode-hint"><Icon name="info" :size="13" />{{ cat.concept_hint || '先出外观方案，确认后再生成结构模型' }}</div>
        <textarea
          ref="inputEl"
          v-model="text"
          class="ta"
          rows="1"
          enterkeyhint="send"
          autocapitalize="off"
          :placeholder="busy ? 'AI 正在生成，请稍候…' : cat.placeholder"
          :disabled="busy"
          @input="autoGrow"
          @keydown="onKeydown"
        ></textarea>
        <div class="composer-foot">
          <span class="muted tip">Enter 发送 · Shift+Enter 换行</span>
          <button class="send-btn" :disabled="busy || !text.trim()" @click="submit">
            <Icon v-if="busy" name="refresh" :size="16" class="spin" />
            <Icon v-else name="send" :size="16" />
            <span>{{ busy ? '生成中' : '发送' }}</span>
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.chat { display: flex; flex-direction: column; height: 100%; min-height: 0; }
.chat-scroll { flex: 1; min-height: 0; overflow-y: auto; padding: 14px 14px 8px; display: flex; flex-direction: column; gap: 12px; }
.welcome { display: flex; gap: 11px; background: linear-gradient(135deg, rgba(99, 102, 241, 0.14), rgba(34, 211, 238, 0.06) 60%, rgba(148, 163, 184, 0.04)); border: 1px solid rgba(129, 140, 248, 0.28); border-radius: 14px; padding: 13px; }
.welcome-ic { width: 34px; height: 34px; border-radius: 10px; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
.welcome-txt { font-size: 13px; line-height: 1.6; color: var(--text); white-space: pre-wrap; }
.welcome-note { display: flex; align-items: flex-start; gap: 5px; margin-top: 7px; font-size: 12px; color: var(--text-2); line-height: 1.5; }
.welcome-note :deep(svg) { flex-shrink: 0; margin-top: 2px; }

.msg { display: flex; }
.msg.user { justify-content: flex-end; }
.msg.assistant { justify-content: flex-start; }
.bubble { max-width: 88%; padding: 9px 13px; border-radius: 14px; font-size: 13.5px; line-height: 1.6; white-space: pre-wrap; word-break: break-word; }
.user-b { background: var(--grad); color: #fff; border-bottom-right-radius: 5px; box-shadow: 0 6px 18px rgba(79, 108, 255, 0.28); font-weight: 500; }
.ai-b { background: rgba(148, 163, 184, 0.1); border: 1px solid var(--border); color: var(--text); border-bottom-left-radius: 5px; }
.ai-b.err { background: var(--err-soft); border-color: rgba(248, 113, 113, 0.4); color: #fca5a5; }
.msg-ai { max-width: 92%; min-width: 0; }
.msg-ai.wide { width: 100%; max-width: 100%; }
.ai-tag { display: flex; align-items: center; gap: 5px; font-size: 12px; color: var(--text-3); margin-bottom: 5px; }
.ai-tag time { margin-left: auto; font-size: 11px; color: var(--text-3); }
.ai-tag .ok { color: var(--ok); }
.ai-tag .err { color: var(--err); }
.vpill { height: 18px; font-size: 11px; padding: 0 6px; }
.busy-tag { color: var(--brand-2); }
.busy-ic { color: var(--brand-2); animation: busy-spin 2.4s linear infinite; filter: drop-shadow(0 0 5px var(--brand-soft)); }
.busy-txt { display: inline-flex; align-items: center; }
@keyframes busy-spin { to { transform: rotate(360deg); } }
.thinking { position: relative; display: inline-flex; align-items: center; gap: 6px; background: linear-gradient(135deg, rgba(99, 102, 241, 0.16), rgba(34, 211, 238, 0.07)); border: 1px solid var(--brand-line); border-radius: 14px; padding: 12px 16px; overflow: hidden; }
.thinking::after { content: ''; position: absolute; inset: 0; background: linear-gradient(100deg, transparent 20%, rgba(255, 255, 255, 0.1) 45%, transparent 70%); transform: translateX(-100%); animation: think-shine 2.2s ease-in-out infinite; pointer-events: none; }
@keyframes think-shine { 0% { transform: translateX(-100%); } 60%, 100% { transform: translateX(120%); } }
.thinking em { font-style: normal; font-size: 12px; color: var(--text-3); margin-left: 6px; }
.tdot { width: 7px; height: 7px; border-radius: 50%; background: var(--brand-2); box-shadow: 0 0 10px var(--brand-2); animation: blink 1.1s infinite ease-in-out; }
.tdot:nth-child(2) { animation-delay: 0.16s; }
.tdot:nth-child(3) { animation-delay: 0.32s; }
@keyframes blink { 0%, 80%, 100% { opacity: 0.22; transform: scale(0.7); box-shadow: 0 0 0 transparent; } 40% { opacity: 1; transform: scale(1.25); box-shadow: 0 0 12px var(--brand-2); } }

.composer { border-top: 1px solid var(--border); padding: 10px 12px 12px; background: rgba(8, 12, 24, 0.5); flex-shrink: 0; }
.chips { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 8px; }
.qchip { height: 28px; padding: 0 11px; border-radius: 999px; border: 1px solid var(--border-strong); background: rgba(148, 163, 184, 0.07); color: var(--text-2); font-size: 12.5px; cursor: pointer; transition: all 0.14s; }
.qchip:hover:not(:disabled) { border-color: var(--brand-line); background: rgba(99, 102, 241, 0.18); color: #c7d0ff; }
.qchip:disabled { opacity: 0.5; cursor: not-allowed; }
.ctx-bar { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin-bottom: 6px; }
.ctx-chip { display: inline-flex; align-items: center; gap: 4px; height: 24px; padding: 0 8px; border-radius: 999px; border: 1px solid var(--border); background: rgba(148, 163, 184, 0.08); color: var(--text-2); font-size: 11.5px; cursor: default; white-space: nowrap; max-width: 100%; overflow: hidden; text-overflow: ellipsis; }
.ctx-chip.pick { cursor: pointer; border-color: var(--brand-line); background: rgba(99, 102, 241, 0.16); color: #c7d2fe; }
.ctx-chip.pick.off { border-color: var(--border); background: rgba(148, 163, 184, 0.06); color: var(--text-3); }
.inputbox { border: 1px solid var(--border-strong); border-radius: 14px; padding: 8px 8px 6px 10px; background: rgba(6, 10, 20, 0.6); transition: border-color 0.15s, box-shadow 0.15s; }
.inputbox:focus-within { border-color: var(--brand-line); box-shadow: 0 0 0 3px rgba(109, 124, 255, 0.2); }
.modes { display: inline-flex; background: rgba(148, 163, 184, 0.08); border: 1px solid var(--border); border-radius: 10px; padding: 2px; gap: 2px; margin-bottom: 6px; }
.mbtn { display: inline-flex; align-items: center; gap: 4px; height: 27px; padding: 0 10px; border: 0; border-radius: 8px; background: transparent; color: var(--text-2); font-size: 12.5px; cursor: pointer; font-weight: 500; transition: color 0.14s, background 0.14s; }
.mbtn:hover:not(:disabled) { color: var(--text); }
.mbtn.on { background: rgba(99, 102, 241, 0.3); color: #dbe0ff; box-shadow: 0 1px 0 rgba(255, 255, 255, 0.08) inset, 0 2px 8px rgba(0, 0, 0, 0.25); font-weight: 600; }
.mbtn:disabled { opacity: 0.55; cursor: not-allowed; }
.mode-hint { display: flex; align-items: center; gap: 5px; font-size: 12px; color: #c7d2fe; background: rgba(99, 102, 241, 0.16); border: 1px solid rgba(129, 140, 248, 0.25); border-radius: 8px; padding: 5px 9px; margin-bottom: 6px; }
.ta { width: 100%; border: 0; outline: none; resize: none; background: transparent; font-size: 14px; line-height: 1.5; padding: 2px 2px 4px; min-height: 24px; max-height: 150px; display: block; color: var(--text); }
.ta::placeholder { color: var(--text-3); }
.composer-foot { display: flex; align-items: center; justify-content: space-between; margin-top: 2px; }
.tip { font-size: 11.5px; }
.send-btn { display: inline-flex; align-items: center; gap: 5px; height: 33px; padding: 0 15px; border: 0; border-radius: 10px; background: var(--grad); color: #fff; font-weight: 600; font-size: 13px; cursor: pointer; box-shadow: var(--glow); transition: filter 0.15s, opacity 0.15s; }
.send-btn:hover:not(:disabled) { filter: brightness(1.12); }
.send-btn:disabled { opacity: 0.45; cursor: not-allowed; box-shadow: none; }

@media (max-width: 720px) {
  .chat-scroll { padding: 10px 10px 6px; gap: 10px; }
  .bubble { font-size: 14px; }
  .composer { padding: 8px 10px 10px; }
  .chips {
    flex-wrap: nowrap; overflow-x: auto; margin: 0 -10px 8px; padding: 0 10px 2px;
    scrollbar-width: none; -webkit-overflow-scrolling: touch;
  }
  .chips::-webkit-scrollbar { display: none; }
  .qchip { flex-shrink: 0; height: 34px; padding: 0 12px; }
  .modes { display: flex; width: 100%; }
  .mbtn { flex: 1; justify-content: center; height: 34px; font-size: 13px; }
  .ta { font-size: 16px; }
  .send-btn { height: 40px; padding: 0 16px; font-size: 14px; }
  .composer-foot { justify-content: flex-end; }
  .tip { display: none; }
}
</style>
