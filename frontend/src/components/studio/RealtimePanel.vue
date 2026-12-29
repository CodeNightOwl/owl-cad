<script setup lang="ts">
import { nextTick, onActivated, onBeforeUnmount, onDeactivated, ref, watch } from 'vue'
import { api, getToken, shortTime } from '../../api'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import { useStudio, errText } from './ctx'

interface Member { id: string; user?: string; name: string; color: string; tab?: string; cursor?: any; lock?: string | null; joined?: number }
interface ChatMsg { type: 'chat' | 'system'; from?: string; name?: string; color?: string; text: string; t: number }

const ctx = useStudio()
const status = ref<'idle' | 'connecting' | 'online' | 'offline'>('idle')
const error = ref('')
const you = ref<{ id: string; name: string; color: string } | null>(null)
const members = ref<Member[]>([])
const chats = ref<ChatMsg[]>([])
const lock = ref<string | null>(null)
const memTtl = ref(45)
const text = ref('')
const lockTarget = ref('code')
const TARGETS = [
  { v: 'code', t: '脚本代码' }, { v: 'params', t: '参数变量' }, { v: 'sketch', t: '草图' }, { v: 'drawing', t: '工程图' }, { v: 'sheet', t: '钣金折弯表' }, { v: 'assembly', t: '装配' },
]
const chatBox = ref<HTMLElement | null>(null)

let ws: WebSocket | null = null
let retry = 0
let retryTimer: number | null = null
let pollTimer: number | null = null
let pingTimer: number | null = null
let active = false
let closedByUs = false

function wsUrl() {
  const proto = location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${proto}//${location.host}/api/projects/${ctx.pid.value}/collab?token=${encodeURIComponent(getToken())}&tab=realtime`
}

function targetName(v: string) {
  return TARGETS.find((x) => x.v === v)?.t || v
}

function sysMsg(t: string) {
  chats.value.push({ type: 'system', text: t, t: Date.now() })
  scrollChat()
}

function scrollChat() {
  nextTick(() => { if (chatBox.value) chatBox.value.scrollTop = chatBox.value.scrollHeight })
}

function handle(msg: any) {
  switch (msg.type) {
    case 'init':
      you.value = { id: msg.you, name: msg.name, color: msg.color }
      members.value = msg.members || []
      lock.value = msg.lock || null
      chats.value = (msg.history || []).map((h: any) => ({ ...h, type: 'chat' as const }))
      scrollChat()
      break
    case 'presence': {
      members.value = msg.members || []
      if (msg.joined) sysMsg(`${msg.joined.name} 加入了协作`)
      if (msg.left) sysMsg(`${msg.left.name} 离开了协作`)
      break
    }
    case 'chat':
      chats.value.push({ type: 'chat', from: msg.from, name: msg.name, color: msg.color, text: msg.text, t: msg.t || Date.now() })
      scrollChat()
      break
    case 'lock': {
      lock.value = msg.target
      for (const m of members.value) { if (m.lock === msg.target) m.lock = null }
      const holder = members.value.find((x) => x.id === msg.from)
      if (holder) holder.lock = msg.target
      if (msg.from !== you.value?.id) sysMsg(`${msg.name} 锁定了「${targetName(msg.target)}」`)
      break
    }
    case 'unlock':
      lock.value = null
      for (const m of members.value) { if (m.lock) m.lock = null }
      sysMsg(`${msg.name || '对方'} 释放了锁定`)
      break
    case 'lock_denied':
      toast(`${msg.holder || '其他成员'} 正在编辑「${targetName(msg.target)}」，请稍后再试`, 'error')
      break
    case 'tab':
    case 'cursor': {
      const m = members.value.find((x) => x.id === msg.from)
      if (m) { if (msg.tab !== undefined) m.tab = msg.tab; if (msg.cursor !== undefined) m.cursor = msg.cursor }
      break
    }
    case 'pong':
      break
  }
}

function send(o: Record<string, any>): boolean {
  if (!ws || ws.readyState !== WebSocket.OPEN) return false
  ws.send(JSON.stringify(o))
  return true
}

function stopTimers() {
  if (retryTimer) { clearTimeout(retryTimer); retryTimer = null }
  if (pollTimer) { clearInterval(pollTimer); pollTimer = null }
  if (pingTimer) { clearInterval(pingTimer); pingTimer = null }
}

async function pollMembers() {
  try {
    const r = await api.get<any>(`/api/projects/${ctx.pid.value}/collab/members`)
    if (status.value !== 'online') members.value = r.members || []
    memTtl.value = r.ttl || 45
  } catch {
    /* 忽略轮询失败 */
  }
}

function connect() {
  if (!active) return
  closedByUs = false
  status.value = 'connecting'
  error.value = ''
  try {
    ws = new WebSocket(wsUrl())
  } catch (e) {
    status.value = 'offline'
    scheduleRetry()
    return
  }
  ws.onopen = () => {
    status.value = 'online'
    retry = 0
    if (pollTimer) { clearInterval(pollTimer); pollTimer = null }
    send({ type: 'tab', tab: 'realtime' })
    pingTimer = window.setInterval(() => send({ type: 'ping', t: Date.now() }), 20000)
  }
  ws.onmessage = (ev) => {
    try { handle(JSON.parse(ev.data)) } catch { /* 忽略非法消息 */ }
  }
  ws.onerror = () => { /* onclose 会接着触发 */ }
  ws.onclose = (ev) => {
    if (pingTimer) { clearInterval(pingTimer); pingTimer = null }
    ws = null
    if (closedByUs || !active) { status.value = 'idle'; return }
    status.value = 'offline'
    if (ev.code === 4403) {
      error.value = '鉴权失败：登录状态已失效，请重新登录后再试'
      stopTimers()
      return
    }
    if (ev.code === 4429) {
      error.value = '协作房间已满（最多 16 人）'
    } else if (ev.code !== 1000 && ev.code !== 1001) {
      error.value = `实时连接已断开（${ev.code || '网络错误'}），正在自动重连…`
    }
    if (!pollTimer) {
      pollMembers()
      pollTimer = window.setInterval(pollMembers, 10000)
    }
    scheduleRetry()
  }
}

function scheduleRetry() {
  if (!active || retryTimer) return
  const delay = Math.min(15000, 1500 * Math.pow(2, retry))
  retry = Math.min(retry + 1, 5)
  retryTimer = window.setTimeout(() => { retryTimer = null; connect() }, delay)
}

function disconnect() {
  stopTimers()
  if (ws) {
    closedByUs = true
    try { send({ type: 'leave' }) } catch { /* ignore */ }
    try { ws.close(1000, 'leave') } catch { /* ignore */ }
    ws = null
  }
  status.value = 'idle'
}

function sendChat() {
  const t = text.value.trim()
  if (!t) return
  if (!send({ type: 'chat', text: t.slice(0, 500) })) { toast('尚未连接实时协作', 'error'); return }
  text.value = ''
}

function takeLock() {
  const t = lockTarget.value
  if (!t) return
  if (lock.value && lock.value === t) return
  if (!send({ type: 'lock', target: t })) { toast('尚未连接实时协作', 'error'); return }
  // 是否成功由服务端广播的 lock / lock_denied 决定
}

function releaseLock() {
  send({ type: 'unlock' })
}

function retryNow() {
  if (status.value === 'connecting' || status.value === 'online') return
  if (retryTimer) { clearTimeout(retryTimer); retryTimer = null }
  retry = 0
  if (ws) { try { ws.close() } catch { /* ignore */ } ws = null }
  connect()
}

function statusText() {
  return ({ idle: '未连接', connecting: '连接中…', online: '已连接（实时）', offline: '已断开（轮询回退）' } as Record<string, string>)[status.value]
}

function lockHolder(): Member | null {
  if (!lock.value) return null
  return members.value.find((m) => m.lock === lock.value) || null
}

watch(() => ctx.pid.value, () => {
  if (!active) return
  disconnect()
  members.value = []
  chats.value = []
  lock.value = null
  you.value = null
  connect()
})

onActivated(() => { active = true; if (!ws) connect() })
onDeactivated(() => { active = false; disconnect() })
onBeforeUnmount(() => { active = false; disconnect() })
</script>

<template>
  <div class="st-sec">
    <div class="st-note" style="margin-bottom: 8px">
      <b>实时多人协作</b>：同一项目的在线成员实时同步所在页签、光标、聊天与编辑锁（同一目标同时只允许一人编辑）。连接断开时自动回退到成员轮询，并持续重连。
    </div>

    <div class="st-row" style="gap: 8px; flex-wrap: wrap; align-items: center">
      <span class="st-pill" :class="status === 'online' ? 'ok' : status === 'connecting' ? 'warn' : 'err'">
        <span v-if="status === 'connecting'" class="spin" style="margin-right: 4px" />{{ statusText() }}
      </span>
      <span v-if="you" class="st-row" style="gap: 5px; font-size: 12.5px">
        <span :style="{ width: '10px', height: '10px', borderRadius: '50%', background: you.color, display: 'inline-block' }"></span>
        <b>{{ you.name }}</b><span class="dim">（你）</span>
      </span>
      <span class="dim" style="font-size: 12px">在线 {{ members.length }} 人</span>
      <span class="grow" />
      <button v-if="status !== 'online'" class="btn btn-sm" @click="retryNow"><Icon name="refresh" :size="14" /> 立即重连</button>
    </div>
    <div v-if="error" class="st-err" style="margin-top: 6px">{{ error }}</div>

    <div class="st-card" style="margin-top: 10px">
      <b>编辑锁</b>
      <div class="st-row" style="gap: 8px; flex-wrap: wrap; align-items: center; margin-top: 6px">
        <span v-if="!lock" class="st-pill ok">当前无人锁定</span>
        <span v-else class="st-pill" :class="lockHolder()?.id === you?.id ? 'brand' : 'warn'">
          已锁定：{{ targetName(lock) }} · {{ lockHolder()?.id === you?.id ? '由你持有' : (lockHolder()?.name || '他人') + ' 持有' }}
        </span>
        <span class="grow" />
        <select class="select st-input-sm" style="width: 120px" v-model="lockTarget" :disabled="status !== 'online'">
          <option v-for="t in TARGETS" :key="t.v" :value="t.v">{{ t.t }}</option>
        </select>
        <button class="btn btn-sm" :disabled="status !== 'online' || !!(lock && lockHolder()?.id !== you?.id)" @click="takeLock">
          <Icon name="lock" :size="14" /> 锁定
        </button>
        <button class="btn btn-sm btn-ghost" :disabled="status !== 'online' || lockHolder()?.id !== you?.id" @click="releaseLock">释放</button>
      </div>
    </div>

    <div class="st-card" style="margin-top: 8px">
      <b>在线成员</b>
      <div v-if="!members.length" class="st-empty" style="padding: 12px">暂无在线成员</div>
      <div v-for="m in members" :key="m.id" class="st-row" style="gap: 8px; padding: 5px 0; border-bottom: 1px dashed var(--border); align-items: center">
        <span :style="{ width: '10px', height: '10px', borderRadius: '50%', background: m.color || '#999', display: 'inline-block', flex: 'none' }"></span>
        <b style="font-size: 12.5px">{{ m.name }}</b>
        <span v-if="m.id === you?.id" class="st-pill brand">你</span>
        <span v-if="m.tab" class="st-pill">{{ m.tab }}</span>
        <span v-if="m.lock" class="st-pill warn">锁定 {{ targetName(m.lock) }}</span>
        <span v-if="m.user" class="dim" style="font-size: 11.5px">@{{ m.user }}</span>
        <span class="grow" />
        <span v-if="!m.id?.startsWith?.('ws') && m.id" class="dim st-mono" style="font-size: 11px">{{ String(m.id).slice(0, 8) }}</span>
      </div>
    </div>

    <div class="st-card" style="margin-top: 8px">
      <div class="st-row"><b>协作聊天</b><span class="dim grow" style="text-align: right; font-size: 11.5px">成员心跳 TTL {{ memTtl }} s</span></div>
      <div ref="chatBox" style="height: 200px; overflow: auto; margin-top: 6px; padding: 6px; border: 1px solid var(--border); border-radius: 9px; background: rgba(148, 163, 184, 0.05)">
        <div v-if="!chats.length" class="st-empty" style="padding: 20px">还没有消息，打个招呼吧</div>
        <div v-for="(c, i) in chats" :key="i" style="margin: 4px 0; font-size: 12.5px; line-height: 1.6">
          <template v-if="c.type === 'system'">
            <span class="dim" style="font-size: 11.5px">· {{ c.text }}</span>
          </template>
          <template v-else>
            <span class="dim" style="font-size: 11px">{{ shortTime(new Date(c.t).toISOString()) }}</span>
            <b :style="{ color: c.color || 'inherit', marginLeft: '6px' }">{{ c.name || '成员' }}</b>
            <span style="margin-left: 6px; white-space: pre-wrap">{{ c.text }}</span>
          </template>
        </div>
      </div>
      <div class="st-row" style="gap: 6px; margin-top: 6px">
        <input class="input" style="flex: 1" v-model="text" maxlength="500" placeholder="输入消息，回车发送…" :disabled="status !== 'online'" @keydown.enter="sendChat" />
        <button class="btn btn-primary btn-sm" :disabled="status !== 'online' || !text.trim()" @click="sendChat"><Icon name="send" :size="14" /> 发送</button>
      </div>
    </div>
  </div>
</template>
