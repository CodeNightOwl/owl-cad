<script setup lang="ts">
import { computed } from 'vue'
import { fmtNum, type Concept } from '../api'
import { tr } from '../i18n'
import Icon from './Icon.vue'

const props = defineProps<{ concept: Concept; confirming?: boolean; previewing?: boolean; disabled?: boolean }>()
const emit = defineEmits<{ (e: 'confirm', c: Concept): void; (e: 'preview', c: Concept): void }>()

const spec = computed(() => props.concept.spec || {})
const overall = computed(() => spec.value.overall || {})
const features = computed(() => Array.isArray(spec.value.features) ? spec.value.features : [])
const notes = computed(() => Array.isArray(spec.value.notes) ? spec.value.notes.filter((n) => typeof n === 'string') : [])

const statusText = computed(() => {
  if (props.concept.status === 'pending') return tr('待确认', 'Pending')
  if (props.concept.status === 'confirmed') return tr('已生成 v' + props.concept.version, 'Generated v' + props.concept.version)
  return tr('已失效', 'Superseded')
})
const statusClass = computed(() => {
  if (props.concept.status === 'pending') return 'badge-warn'
  if (props.concept.status === 'confirmed') return 'badge-ok'
  return ''
})

function featLine(f: Record<string, unknown>): string {
  const parts: string[] = []
  if (f.face) parts.push(String(f.face))
  if (f.w != null || f.h != null) parts.push(`${fmtNum(f.w as number)}×${fmtNum(f.h as number)}`)
  if (Array.isArray(f.features)) parts.push((f.features as unknown[]).join('/'))
  return parts.join(' · ')
}
</script>

<template>
  <div class="cc" :class="concept.status">
    <div class="cc-head">
      <span class="cc-icon"><Icon name="image" :size="16" /></span>
      <b>{{ tr('外观方案', 'Appearance Concept') }}</b>
      <span v-if="spec.product" class="cc-prod ellipsis">{{ spec.product }}</span>
      <span class="badge" :class="statusClass">{{ statusText }}</span>
    </div>
    <div class="cc-reply">{{ concept.reply }}</div>

    <div class="cc-grid">
      <div class="cc-item">
        <span>{{ tr('外形尺寸', 'Overall Size') }}</span>
        <b>{{ fmtNum(overall.length) }} × {{ fmtNum(overall.width) }} × {{ fmtNum(overall.height) }} mm</b>
      </div>
      <div class="cc-item"><span>{{ tr('壁厚 / 板厚', 'Wall / Sheet Thickness') }}</span><b>{{ spec.wall != null ? fmtNum(spec.wall) + ' mm' : '—' }}</b></div>
      <div v-if="spec.material" class="cc-item"><span>{{ tr('材质', 'Material') }}</span><b>{{ spec.material }}</b></div>
      <div v-if="spec.color" class="cc-item"><span>{{ tr('外观配色', 'Color / Finish') }}</span><b>{{ spec.color }}</b></div>
    </div>

    <div v-if="spec.description" class="cc-desc">{{ spec.description }}</div>

    <div v-if="features.length" class="cc-sec">
      <div class="cc-label">{{ tr('外观特征', 'Appearance Features') }}</div>
      <div class="cc-feats">
        <span v-for="(f, i) in features" :key="i" class="badge">
          <b>{{ f.name || tr('特征 ' + (i + 1), 'Feature ' + (i + 1)) }}</b><em v-if="featLine(f)">{{ featLine(f) }}</em>
        </span>
      </div>
    </div>

    <ul v-if="notes.length" class="cc-notes">
      <li v-for="(n, i) in notes" :key="i">{{ n }}</li>
    </ul>

    <div class="cc-actions">
      <button class="btn btn-sm" :disabled="disabled || !concept.stl_url || previewing" @click="emit('preview', concept)">
        <Icon :name="previewing ? 'refresh' : 'eye'" :size="15" :class="{ spin: previewing }" />{{ previewing ? tr('加载外观模型…', 'Loading concept model…') : tr('预览外观模型', 'Preview Concept Model') }}
      </button>
      <button v-if="concept.status === 'pending'" class="btn btn-sm btn-primary" :disabled="disabled || confirming" @click="emit('confirm', concept)">
        <Icon :name="confirming ? 'refresh' : 'check'" :size="15" :class="{ spin: confirming }" />
        {{ confirming ? tr('正在生成结构模型…', 'Generating structural model…') : tr('确认方案，生成结构模型', 'Confirm & Generate Structural Model') }}
      </button>
      <span v-else-if="concept.status === 'confirmed'" class="cc-done"><Icon name="check" :size="14" /> {{ tr(`已确认并生成版本 v${concept.version}`, `Confirmed and generated version v${concept.version}`) }}</span>
    </div>
  </div>
</template>

<style scoped>
.cc { border: 1px solid rgba(129, 140, 248, 0.42); background: linear-gradient(180deg, rgba(99, 102, 241, 0.18) 0%, rgba(15, 22, 40, 0.55) 80px); border-radius: 14px; padding: 13px 14px; margin-top: 8px; box-shadow: 0 10px 30px rgba(0, 0, 0, 0.28); }
.cc.confirmed { border-color: rgba(52, 211, 153, 0.4); background: linear-gradient(180deg, rgba(16, 185, 129, 0.16) 0%, rgba(15, 22, 40, 0.55) 80px); }
.cc.superseded { opacity: 0.66; border-color: var(--border); background: rgba(148, 163, 184, 0.05); box-shadow: none; }
.cc-head { display: flex; align-items: center; gap: 7px; font-size: 13.5px; }
.cc-icon { width: 27px; height: 27px; border-radius: 8px; background: rgba(99, 102, 241, 0.28); border: 1px solid rgba(129, 140, 248, 0.4); color: #c7d2fe; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
.cc-prod { color: var(--text-2); font-weight: 500; flex: 1; min-width: 0; }
.cc-head .badge { margin-left: auto; flex-shrink: 0; }
.cc-reply { font-size: 13.5px; line-height: 1.6; margin-top: 8px; white-space: pre-wrap; color: var(--text); }
.cc-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; margin-top: 10px; }
.cc-item { background: rgba(255, 255, 255, 0.045); border: 1px solid var(--border); border-radius: 9px; padding: 7px 9px; display: flex; flex-direction: column; gap: 1px; min-width: 0; }
.cc-item span { font-size: 11.5px; color: var(--text-3); }
.cc-item b { font-size: 12.5px; font-weight: 600; word-break: break-word; }
.cc-desc { font-size: 12.5px; color: var(--text-2); margin-top: 8px; }
.cc-sec { margin-top: 9px; }
.cc-label { font-size: 11.5px; color: var(--text-3); margin-bottom: 4px; }
.cc-feats { display: flex; flex-wrap: wrap; gap: 5px; }
.cc-feats .badge { height: auto; padding: 3px 8px; white-space: normal; display: inline-flex; gap: 5px; align-items: baseline; }
.cc-feats em { font-style: normal; font-weight: 400; color: var(--text-3); font-size: 11.5px; }
.cc-notes { margin: 9px 0 0; padding-left: 18px; font-size: 12.5px; color: var(--text-2); line-height: 1.6; }
.cc-notes li { margin-bottom: 2px; }
.cc-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 7px; margin-top: 11px; padding-top: 10px; border-top: 1px dashed var(--border); }
.cc-done { display: inline-flex; align-items: center; gap: 4px; font-size: 12.5px; color: #6ee7b7; font-weight: 550; }
</style>
