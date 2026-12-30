<script setup lang="ts">
import { computed, ref } from 'vue'
import { downloadFile, fmtNum, fmtTime, type VersionInfo } from '../api'
import { tr } from '../i18n'
import { toast } from '../toast'
import Icon from './Icon.vue'

const props = defineProps<{ versions: VersionInfo[]; currentVersion: number; name: string; busy?: boolean }>()
const emit = defineEmits<{ (e: 'restore', version: number): void; (e: 'compare', version: number): void }>()

const dl = ref('')

const SRC = computed<Record<string, string>>(() => ({
  default: tr('默认示例', 'Default sample'), template: tr('模板参数', 'Template params'), chat: tr('AI 对话', 'AI chat'), manual: tr('手动脚本', 'Manual script'), concept: tr('外观方案', 'Appearance concept'),
  param: tr('参数调整', 'Param tweak'), import: tr('导入备份', 'Imported backup'), restore: tr('版本恢复', 'Version restore'),
}))

function srcCls(v: VersionInfo): string {
  if (v.source === 'param') return 'badge-brand'
  if (v.source === 'restore') return 'badge-warn'
  if (v.source === 'import') return 'badge-ok'
  if (v.source === 'chat') return 'badge-brand'
  return ''
}

function dims(v: VersionInfo): string {
  const b = v.meta?.bbox
  if (!b || b.length < 3) return ''
  return `${fmtNum(b[0])}×${fmtNum(b[1])}×${fmtNum(b[2])}`
}

async function download(v: VersionInfo, kind: 'stl' | 'step') {
  const base = `${props.name || 'model'}-v${v.version}`
  const key = `${v.version}-${kind}`
  dl.value = key
  try {
    if (kind === 'stl' && v.stl_url) await downloadFile(v.stl_url, base + '.stl')
    if (kind === 'step' && v.step_url) await downloadFile(v.step_url, base + '.step')
  } catch (e: any) {
    toast(e?.message || tr('下载失败', 'Download failed'), 'error')
  } finally {
    dl.value = ''
  }
}
</script>

<template>
  <div class="vp">
    <div class="vp-tip"><Icon name="history" :size="14" /><span>{{ tr('每次 AI 修改都会生成一个新版本，可随时恢复或下载历史版本。', 'Each AI revision creates a new version; you can restore or download any historical version at any time.') }}</span></div>
    <div class="vp-list">
      <div v-for="v in [...versions].reverse()" :key="v.version" class="vitem" :class="{ cur: v.version === currentVersion }">
        <div class="vtop">
          <span class="vnum">v{{ v.version }}</span>
          <span class="badge" :class="srcCls(v)">{{ SRC[v.source] || v.source }}</span>
          <span v-if="v.version === currentVersion" class="badge badge-ok"><Icon name="check" :size="12" />{{ tr('当前', 'Current') }}</span>
          <time class="muted">{{ fmtTime(v.created_at) }}</time>
        </div>
        <div class="vnote">{{ v.note || tr('未命名版本', 'Untitled version') }}</div>
        <div class="vmeta">
          <span v-if="dims(v)"><Icon name="ruler" :size="12" />{{ dims(v) }} mm</span>
          <span v-if="v.meta?.volume"><Icon name="cube" :size="12" />{{ fmtNum((v.meta.volume || 0) / 1000, 2) }} cm³</span>
          <span v-if="v.meta?.flat" class="badge badge-warn" style="height: 18px; font-size: 11px">{{ tr('含展开图', 'Flat pattern included') }}</span>
        </div>
        <div class="vacts">
          <button class="btn btn-sm" :disabled="busy || v.version === currentVersion" @click="emit('restore', v.version)">
            <Icon name="reset" :size="14" />{{ v.version === currentVersion ? tr('当前版本', 'Current version') : tr('恢复此版本', 'Restore this version') }}
          </button>
          <button v-if="v.files?.stl && v.stl_url" class="btn btn-sm btn-ghost" :disabled="dl === v.version + '-stl'" :title="tr('下载 STL', 'Download STL')" @click="download(v, 'stl')">
            <Icon :name="dl === v.version + '-stl' ? 'refresh' : 'download'" :size="14" :class="{ spin: dl === v.version + '-stl' }" />STL
          </button>
          <button v-if="v.files?.step && v.step_url" class="btn btn-sm btn-ghost" :disabled="dl === v.version + '-step'" :title="tr('下载 STEP', 'Download STEP')" @click="download(v, 'step')">
            <Icon :name="dl === v.version + '-step' ? 'refresh' : 'download'" :size="14" :class="{ spin: dl === v.version + '-step' }" />STEP
          </button>
          <button class="btn btn-sm btn-ghost vcmp" :disabled="versions.length < 2" :title="tr('与当前版本对比尺寸 / 孔位 / 脚本差异', 'Compare dimensions / holes / script diff with the current version')" @click="emit('compare', v.version)">
            <Icon name="compare" :size="14" />{{ tr('对比', 'Compare') }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.vp { padding: 12px; display: flex; flex-direction: column; gap: 10px; }
.vp-tip { display: flex; align-items: flex-start; gap: 6px; font-size: 12px; color: var(--text-3); line-height: 1.5; padding: 0 2px; }
.vp-tip :deep(svg) { flex-shrink: 0; margin-top: 2px; }
.vp-list { display: flex; flex-direction: column; gap: 10px; position: relative; }
.vitem { position: relative; border: 1px solid var(--border); border-radius: 13px; padding: 11px 12px 11px 16px; background: rgba(148, 163, 184, 0.06); transition: border-color 0.15s, background 0.15s, box-shadow 0.18s, transform 0.18s; }
.vitem::before { content: ''; position: absolute; left: 5px; top: 12px; bottom: 12px; width: 3px; border-radius: 3px; background: linear-gradient(180deg, rgba(148, 163, 184, 0.35), rgba(148, 163, 184, 0.08)); transition: background 0.18s, box-shadow 0.18s; }
.vitem:hover { border-color: var(--border-strong); box-shadow: 0 8px 24px rgba(0, 0, 0, 0.28); }
.vitem:hover::before { background: linear-gradient(180deg, var(--brand-2), var(--brand)); box-shadow: 0 0 10px var(--brand-soft); }
.vitem.cur { border-color: rgba(52, 211, 153, 0.42); background: linear-gradient(180deg, rgba(16, 185, 129, 0.16) 0%, rgba(148, 163, 184, 0.04) 52px); }
.vitem.cur::before { background: linear-gradient(180deg, #34d399, #10b981); box-shadow: 0 0 12px rgba(52, 211, 153, 0.6); }
.vcmp { margin-left: auto; }
.vtop { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.vnum { font-weight: 750; font-size: 14.5px; margin-right: 2px; color: #fff; letter-spacing: 0.01em; }
.vitem.cur .vnum { color: #6ee7b7; }
.vtop time { margin-left: auto; font-size: 11.5px; }
.vnote { font-size: 13px; margin-top: 6px; line-height: 1.5; color: var(--text); white-space: pre-wrap; word-break: break-word; }
.vmeta { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; font-size: 12px; color: var(--text-2); margin-top: 6px; }
.vmeta span { display: inline-flex; align-items: center; gap: 3px; }
.vacts { display: flex; gap: 4px; flex-wrap: wrap; margin-top: 8px; }
</style>
