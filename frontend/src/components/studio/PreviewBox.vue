<script setup lang="ts">
import { computed, ref } from 'vue'
import type { PreviewInfo } from '../../api'
import { downloadFile, fmtNum } from '../../api'
import StlViewer from '../StlViewer.vue'
import Icon from '../Icon.vue'
import { tr } from '../../i18n'

const props = defineProps<{ info: PreviewInfo; title?: string; code?: string; busy?: boolean; canApply?: boolean; applyLabel?: string; inline?: boolean }>()
const emit = defineEmits<{ (e: 'apply'): void; (e: 'close'): void }>()

const showCode = ref(false)

const meta = computed<Record<string, any>>(() => (props.info?.meta && typeof props.info.meta === 'object' ? (props.info.meta as Record<string, any>) : {}))

function fmtBBox(): string {
  const b = meta.value.bbox
  if (Array.isArray(b) && b.length >= 3) return `${fmtNum(b[0])} × ${fmtNum(b[1])} × ${fmtNum(b[2])} mm`
  if (b && typeof b === 'object' && Array.isArray(b.min) && Array.isArray(b.max)) {
    const d = b.max.map((x: number, i: number) => Number(x) - Number(b.min[i]))
    return `${fmtNum(d[0])} × ${fmtNum(d[1])} × ${fmtNum(d[2])} mm`
  }
  return '—'
}

const stats = computed<Array<{ label: string; value: string }>>(() => {
  const m = meta.value
  const out: Array<{ label: string; value: string }> = [{ label: tr('外形尺寸', 'Bounding box'), value: fmtBBox() }]
  if (m.volume_cm3 != null) out.push({ label: tr('体积', 'Volume'), value: `${fmtNum(m.volume_cm3, 2)} cm³` })
  if (m.area_cm2 != null) out.push({ label: tr('表面积', 'Surface area'), value: `${fmtNum(m.area_cm2, 2)} cm²` })
  if (m.mass_g != null) out.push({ label: tr('估算质量', 'Est. mass'), value: `${fmtNum(m.mass_g, 1)} g` })
  if (m.solids != null) out.push({ label: tr('实体数', 'Solids'), value: String(m.solids) })
  if (m.holes != null) out.push({ label: tr('孔数量', 'Holes'), value: String(m.holes) })
  if (m.count != null && m.solids == null) out.push({ label: tr('零件数', 'Parts'), value: String(m.count) })
  return out
})

const codeLines = computed(() => (props.code || '').split('\n'))

async function dl(kind: 'stl' | 'step') {
  const url = kind === 'stl' ? props.info.stl_url : props.info.step_url
  if (!url) return
  try {
    await downloadFile(url, `preview.${kind}`)
  } catch {
    /* ignore */
  }
}
</script>

<template>
  <div class="pv" :class="{ inline }">
    <div class="pv-head">
      <Icon name="eye" :size="14" />
      <b class="ellipsis" :title="title">{{ title || tr('修改预览', 'Modification preview') }}</b>
      <button class="btn btn-sm btn-icon btn-ghost" :title="tr('关闭预览', 'Close preview')" @click="emit('close')"><Icon name="close" :size="14" /></button>
    </div>
    <div v-if="!inline" class="pv-view">
      <StlViewer :url="info.stl_url" />
    </div>
    <div class="pv-stats">
      <div v-for="s in stats" :key="s.label" class="pv-stat">
        <span>{{ s.label }}</span>
        <b class="mono">{{ s.value }}</b>
      </div>
    </div>
    <div class="pv-actions">
      <button v-if="canApply !== false" class="btn btn-primary btn-sm pv-apply" :disabled="busy" @click="emit('apply')">
        <Icon :name="busy ? 'refresh' : 'check'" :size="14" :class="{ spin: busy }" />{{ busy ? tr('正在应用…', 'Applying…') : (applyLabel || tr('应用为新版本', 'Apply as new version')) }}
      </button>
      <button class="btn btn-sm" :title="tr('下载预览 STL', 'Download preview STL')" @click="dl('stl')"><Icon name="download" :size="14" />STL</button>
      <button v-if="info.step_url" class="btn btn-sm" :title="tr('下载预览 STEP', 'Download preview STEP')" @click="dl('step')"><Icon name="download" :size="14" />STEP</button>
      <button v-if="code" class="btn btn-sm btn-ghost" :class="{ on: showCode }" :title="tr('查看预览对应的脚本', 'View script for this preview')" @click="showCode = !showCode"><Icon name="code" :size="14" />{{ tr('脚本', 'Script') }}</button>
    </div>
    <pre v-if="showCode && code" class="pv-code mono"><i v-for="(l, i) in codeLines" :key="i">{{ l || ' ' }}</i></pre>
    <div v-if="canApply === false" class="pv-note"><Icon name="info" :size="12" />{{ tr('仅预览，不会修改当前项目', 'Preview only — the current project is not modified') }}</div>
  </div>
</template>

<style scoped>
.pv { display: flex; flex-direction: column; height: 100%; min-height: 0; gap: 8px; }
.pv-head { display: flex; align-items: center; gap: 6px; font-size: 13px; color: var(--text); flex-shrink: 0; }
.pv-head :deep(svg) { color: var(--brand-2); flex-shrink: 0; }
.pv-head b { flex: 1; min-width: 0; font-weight: 600; }
.pv-view { flex: 1 1 220px; min-height: 180px; border-radius: 12px; overflow: hidden; border: 1px solid var(--border-strong); background: var(--viewer-bg); }
.pv-stats { display: grid; grid-template-columns: 1fr 1fr; gap: 5px; flex-shrink: 0; }
.pv-stat { background: rgba(148, 163, 184, 0.07); border: 1px solid var(--border); border-radius: 8px; padding: 5px 8px; display: flex; flex-direction: column; gap: 1px; min-width: 0; }
.pv-stat span { font-size: 11px; color: var(--text-3); }
.pv-stat b { font-size: 12.5px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.pv-actions { display: flex; flex-wrap: wrap; gap: 6px; flex-shrink: 0; }
.pv-apply { flex: 1 1 100%; justify-content: center; }
.pv-code { margin: 0; flex: 0 1 160px; min-height: 60px; overflow: auto; background: #05080f; border: 1px solid var(--border-strong); border-radius: 10px; padding: 8px 10px; font-size: 11.5px; line-height: 1.5; color: #cbd5e1; }
.pv-code i { display: block; font-style: normal; white-space: pre; }
.pv-note { display: flex; align-items: center; gap: 5px; font-size: 11.5px; color: var(--text-3); }

/* 内联模式：不渲染独立 3D 视口（预览直接显示在 3D 主视图），仅保留统计与操作条 */
.pv.inline { height: auto; gap: 6px; padding: 8px 10px; border-top: 1px solid var(--border); background: rgba(255, 255, 255, 0.02); flex-shrink: 0; }
.pv.inline .pv-head { font-size: 12.5px; }
.pv.inline .pv-stats { display: flex; flex-wrap: wrap; gap: 4px; }
.pv.inline .pv-stat { flex-direction: row; align-items: baseline; gap: 4px; padding: 3px 7px; }
.pv.inline .pv-stat b { font-size: 12px; }
.pv.inline .pv-actions { flex-wrap: wrap; align-items: center; gap: 5px; }
.pv.inline .pv-apply { flex: 0 1 auto; }
.pv.inline .pv-code { flex: 0 1 auto; width: 100%; max-height: 140px; }
</style>
