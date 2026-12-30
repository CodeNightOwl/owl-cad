<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api, ApiError, copyText, fmtTime, type ShareInfo, type VersionInfo } from '../api'
import { tr } from '../i18n'
import { toast } from '../toast'
import Icon from './Icon.vue'

const props = defineProps<{ pid: string; projectName: string; versions: VersionInfo[]; currentVersion: number }>()
const emit = defineEmits<{ (e: 'close'): void }>()

const loading = ref(true)
const shares = ref<ShareInfo[]>([])
const ver = ref(props.currentVersion || 1)
const expires = ref(0)
const title = ref('')
const creating = ref(false)
const justToken = ref('')
const qrId = ref<number | null>(null)
const busyId = ref<number | null>(null)

const verOptions = computed(() => [...props.versions].sort((a, b) => b.version - a.version))

async function load() {
  loading.value = true
  try {
    const res = await api.get<{ shares: ShareInfo[] }>(`/api/projects/${props.pid}/shares`)
    shares.value = res.shares || []
  } catch (e) {
    toast(e instanceof ApiError ? e.message : tr('加载分享列表失败', 'Failed to load share links'), 'error')
  } finally {
    loading.value = false
  }
}
onMounted(load)

function linkOf(s: ShareInfo): string {
  if (s.url && /^https?:\/\//.test(s.url)) return s.url
  return location.origin + s.path
}
function qrOf(s: ShareInfo): string {
  return `/api/public/share/${s.token}/qr.svg?origin=${encodeURIComponent(location.origin)}`
}

async function create() {
  if (creating.value) return
  creating.value = true
  try {
    const res = await api.post<{ ok: boolean; share: ShareInfo }>(`/api/projects/${props.pid}/shares`, {
      version: ver.value,
      expires_days: expires.value || 0,
      title: title.value.trim(),
    })
    shares.value.unshift(res.share)
    justToken.value = res.share.token
    qrId.value = res.share.id
    title.value = ''
    toast(tr('分享链接已创建', 'Share link created'), 'ok')
  } catch (e) {
    toast(e instanceof ApiError ? e.message : tr('创建分享失败', 'Failed to create share link'), 'error')
  } finally {
    creating.value = false
  }
}

async function revoke(s: ShareInfo) {
  if (busyId.value) return
  busyId.value = s.id
  try {
    await api.del(`/api/projects/${props.pid}/shares/${s.id}`)
    s.revoked = true
    s.active = false
    if (qrId.value === s.id) qrId.value = null
    toast(tr('已撤销该分享链接', 'Share link revoked'), 'ok')
  } catch (e) {
    toast(e instanceof ApiError ? e.message : tr('撤销失败', 'Failed to revoke share link'), 'error')
  } finally {
    busyId.value = null
  }
}

async function copyLink(s: ShareInfo) {
  const ok = await copyText(linkOf(s))
  toast(ok ? tr('链接已复制', 'Link copied') : tr('复制失败，请长按/手动复制', 'Copy failed, please long-press or copy manually'), ok ? 'ok' : 'error')
}

async function copyToken(s: ShareInfo) {
  const ok = await copyText(s.token)
  toast(ok ? tr('提取码（Token）已复制', 'Access token copied') : tr('复制失败', 'Copy failed'), ok ? 'ok' : 'error')
}

async function downloadQr(s: ShareInfo) {
  try {
    const res = await fetch(qrOf(s))
    if (!res.ok) throw new Error('QR ' + res.status)
    const blob = await res.blob()
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `share-${s.token.slice(0, 8)}-qr.svg`
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 4000)
  } catch {
    toast(tr('二维码下载失败', 'Failed to download QR code'), 'error')
  }
}

function statusOf(s: ShareInfo): { text: string; cls: string } {
  if (s.revoked) return { text: tr('已撤销', 'Revoked'), cls: 'badge-err' }
  if (s.expired) return { text: tr('已过期', 'Expired'), cls: 'badge-warn' }
  return { text: tr('有效', 'Active'), cls: 'badge-ok' }
}
</script>

<template>
  <teleport to="body">
    <div class="modal-mask" @mousedown.self="emit('close')">
      <div class="modal" style="width: 640px">
        <div class="modal-head">
          <Icon name="share" :size="17" style="color: var(--brand-2)" />
          <h3>{{ tr('分享只读链接', 'Share Read-Only Link') }}</h3>
          <span class="badge badge-brand ellipsis" style="max-width: 200px">{{ projectName }}</span>
          <span class="grow" />
          <button class="btn btn-sm btn-icon btn-ghost" :title="tr('关闭', 'Close')" @click="emit('close')"><Icon name="close" :size="16" /></button>
        </div>
        <div class="modal-body">
          <div class="sm-form">
            <label class="field">
              <span>{{ tr('分享版本', 'Version to Share') }}</span>
              <select v-model.number="ver" class="select">
                <option v-for="v in verOptions" :key="v.version" :value="v.version">
                  v{{ v.version }} · {{ v.note || tr('未命名', 'Untitled') }}
                </option>
              </select>
            </label>
            <label class="field">
              <span>{{ tr('有效期', 'Expires In') }}</span>
              <select v-model.number="expires" class="select">
                <option :value="0">{{ tr('长期有效', 'Never expires') }}</option>
                <option :value="1">{{ tr('1 天', '1 day') }}</option>
                <option :value="7">{{ tr('7 天', '7 days') }}</option>
                <option :value="30">{{ tr('30 天', '30 days') }}</option>
                <option :value="90">{{ tr('90 天', '90 days') }}</option>
                <option :value="365">{{ tr('1 年', '1 year') }}</option>
              </select>
            </label>
            <label class="field sm-title">
              <span>{{ tr('标题（可选）', 'Title (optional)') }}</span>
              <input v-model="title" class="input" maxlength="160" :placeholder="tr('例如：给结构同事评审用', 'e.g. For mechanical review')" @keyup.enter="create" />
            </label>
            <button class="btn btn-primary sm-create" :disabled="creating" @click="create">
              <Icon :name="creating ? 'refresh' : 'link'" :size="15" :class="{ spin: creating }" />
              {{ creating ? tr('正在生成…', 'Generating…') : tr('生成分享链接', 'Create Share Link') }}
            </button>
          </div>
          <p class="sm-note">
            <Icon name="info" :size="13" />
            <span>{{ tr('任何拿到链接的人都能以只读方式查看该版本的 3D 模型与下载文件，无需登录；不包含脚本源码。可随时撤销或等待过期。', 'Anyone with the link can view this version’s 3D model and downloadable files in read-only mode without logging in; the script source is not included. You can revoke it at any time or let it expire.') }}</span>
          </p>

          <div v-if="loading" class="sm-state"><span class="pulse-dot" /> {{ tr('正在加载…', 'Loading…') }}</div>
          <div v-else-if="!shares.length" class="sm-state">{{ tr('还没有分享链接，点击上方按钮创建第一条。', 'No share links yet. Click the button above to create the first one.') }}</div>
          <div v-else class="sm-list">
            <div v-for="s in shares" :key="s.id" class="scard" :class="{ dead: !s.active, fresh: s.token === justToken }">
              <div class="scard-top">
                <span class="scard-title ellipsis">{{ s.title || projectName }}</span>
                <span class="badge badge-brand">v{{ s.version }}</span>
                <span class="badge" :class="statusOf(s).cls">{{ statusOf(s).text }}</span>
                <span class="grow" />
                <span class="scard-views tnum" :title="tr('浏览次数', 'Views')"><Icon name="eye" :size="13" /> {{ s.views }}</span>
              </div>
              <div class="scard-link">
                <input class="input sm-link mono" readonly :value="linkOf(s)" @focus="($event.target as HTMLInputElement).select()" />
                <button class="btn btn-sm" :disabled="!s.active" :title="tr('复制链接', 'Copy link')" @click="copyLink(s)"><Icon name="copy" :size="14" /> {{ tr('复制', 'Copy') }}</button>
                <button class="btn btn-sm btn-icon" :disabled="!s.active" :title="tr('复制 Token', 'Copy token')" @click="copyToken(s)"><Icon name="key" :size="14" /></button>
                <a v-if="s.active" class="btn btn-sm btn-icon" :href="s.path" target="_blank" rel="noopener" :title="tr('打开分享页', 'Open share page')"><Icon name="eye" :size="14" /></a>
                <button class="btn btn-sm btn-icon" :class="{ active: qrId === s.id }" :disabled="!s.active" :title="tr('显示二维码', 'Show QR code')" @click="qrId = qrId === s.id ? null : s.id"><Icon name="qr" :size="14" /></button>
                <button v-if="s.active" class="btn btn-sm btn-icon btn-danger" :disabled="busyId === s.id" :title="tr('撤销链接', 'Revoke link')" @click="revoke(s)"><Icon :name="busyId === s.id ? 'refresh' : 'trash'" :size="14" :class="{ spin: busyId === s.id }" /></button>
              </div>
              <div class="scard-meta">
                <span>{{ tr('创建', 'Created') }} {{ fmtTime(s.created_at) }}</span>
                <span>·</span>
                <span>{{ s.expires_at ? tr('到期 ', 'Expires ') + fmtTime(s.expires_at) : tr('长期有效', 'Never expires') }}</span>
              </div>
              <div v-if="qrId === s.id && s.active" class="scard-qr">
                <img :src="qrOf(s)" :alt="tr('分享二维码', 'Share QR code')" width="164" height="164" loading="lazy" />
                <div class="qr-side">
                  <b>{{ tr('扫码或转发访问', 'Scan or forward to view') }}</b>
                  <span class="muted">{{ tr('二维码内为完整分享地址，可直接保存发到群里。', 'The QR code contains the full share URL; save and send it to your team.') }}</span>
                  <button class="btn btn-sm" @click="downloadQr(s)"><Icon name="download" :size="14" /> {{ tr('下载二维码 SVG', 'Download QR SVG') }}</button>
                </div>
              </div>
            </div>
          </div>
        </div>
        <div class="modal-foot">
          <button class="btn" @click="emit('close')">{{ tr('关闭', 'Close') }}</button>
        </div>
      </div>
    </div>
  </teleport>
</template>

<style scoped>
.sm-form { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; align-items: end; }
.field { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: var(--text-2); }
.sm-title { grid-column: 1 / -1; }
.sm-create { grid-column: 1 / -1; height: 40px; }
.sm-note { display: flex; gap: 6px; align-items: flex-start; font-size: 12px; color: var(--text-3); margin: 12px 0 4px; line-height: 1.55; }
.sm-note > svg { flex-shrink: 0; margin-top: 2px; }
.sm-state { display: flex; align-items: center; justify-content: center; gap: 8px; padding: 28px 12px; color: var(--text-3); font-size: 13px; }
.sm-list { display: flex; flex-direction: column; gap: 10px; margin-top: 10px; }
.scard { padding: 11px 12px; border-radius: 14px; border: 1px solid var(--border); background: rgba(148, 163, 184, 0.05); display: flex; flex-direction: column; gap: 7px; }
.scard.fresh { border-color: var(--brand-line); box-shadow: 0 0 22px var(--brand-soft); }
.scard.dead { opacity: 0.62; }
.scard-top { display: flex; align-items: center; gap: 6px; min-width: 0; }
.scard-title { font-weight: 650; font-size: 13.5px; max-width: 42%; }
.scard-views { display: inline-flex; align-items: center; gap: 3px; font-size: 12px; color: var(--text-2); }
.scard-link { display: flex; gap: 5px; align-items: center; }
.sm-link { flex: 1; min-width: 0; height: 32px; font-size: 12px; }
.scard-link .btn { flex-shrink: 0; height: 32px; }
.scard-meta { display: flex; gap: 6px; font-size: 11.5px; color: var(--text-3); flex-wrap: wrap; }
.scard-qr { display: flex; gap: 14px; align-items: center; padding: 10px; border-radius: 12px; background: #fff; color: #0b1020; }
.scard-qr img { width: 148px; height: 148px; flex-shrink: 0; image-rendering: pixelated; border-radius: 8px; }
.qr-side { display: flex; flex-direction: column; gap: 6px; align-items: flex-start; min-width: 0; }
.qr-side .muted { color: #4b5563; font-size: 12px; line-height: 1.5; }
.qr-side .btn { color: #0b1020; border-color: rgba(11, 16, 32, 0.25); background: rgba(11, 16, 32, 0.06); }
.qr-side .btn:hover { background: rgba(11, 16, 32, 0.14); }
@media (max-width: 640px) {
  .sm-form { grid-template-columns: 1fr; }
  .scard-title { max-width: 50%; }
  .scard-qr { flex-direction: column; align-items: stretch; }
  .scard-qr img { align-self: center; }
}
</style>
