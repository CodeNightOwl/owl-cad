<script setup lang="ts">
import { onMounted, reactive, ref, watch } from 'vue'
import { api, fmtNum } from '../../api'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import { useStudio, errText } from './ctx'
import { pct } from './craftUtil'
import { tr } from '../../i18n'

const ctx = useStudio()
const analyzing = ref(false)
const slicing = ref(false)
const error = ref('')
const sliceErr = ref('')
const ana = ref<any>(null)
const sl = ref<any>(null)
const slicers = ref<Array<{ name: string; path: string }>>([])
const form = reactive({ slicer: '' })

async function loadSlicers() {
  try {
    const r = await api.get<any>(`/api/projects/${ctx.pid.value}/print3d/slicers`)
    slicers.value = r.slicers || []
  } catch {
    slicers.value = []
  }
}

async function analyze() {
  if (analyzing.value) return
  analyzing.value = true
  error.value = ''
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/print3d/analyze`, {
      version: ctx.version.value || null,
      limit: 24,
    })
    ana.value = r
    if (r.slicers) slicers.value = r.slicers
    const sz = r.best?.size ? r.best.size.map((x: number) => fmtNum(x, 1)).join('×') : ''
    toast(tr(`摆向分析完成：推荐 ${sz} mm，得分 ${fmtNum(r.best?.score, 2)}`, `Orientation analysis complete: recommended ${sz} mm, score ${fmtNum(r.best?.score, 2)}`), 'ok')
  } catch (e) {
    error.value = errText(e, tr('摆向分析失败', 'Orientation analysis failed'))
  } finally {
    analyzing.value = false
  }
}

async function slice() {
  if (slicing.value) return
  slicing.value = true
  sliceErr.value = ''
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/print3d/slice`, {
      slicer: form.slicer || null,
      version: ctx.version.value || null,
    })
    sl.value = r
    if (r.available) slicers.value = r.available.map((n: string) => ({ name: n, path: '' }))
    if (r.ok) toast(tr('切片完成', 'Slicing complete'), 'ok')
    else toast(r.reason || tr('切片不可用', 'Slicing unavailable'), 'info', 4500)
  } catch (e) {
    sliceErr.value = errText(e, tr('切片失败', 'Slicing failed'))
  } finally {
    slicing.value = false
  }
}

watch(() => ctx.version.value, () => { ana.value = null; sl.value = null })
watch(() => ctx.pid.value, () => { ana.value = null; sl.value = null; loadSlicers() })
onMounted(loadSlicers)
</script>

<template>
  <div class="st-sec">
    <div class="st-note" style="margin-bottom: 10px">
      {{ tr('3D 打印前处理：在 24 个候选摆向中推荐悬垂最小、底面接触最稳的放置方向；并可调用本机切片器（Cura / PrusaSlicer / OrcaSlicer / Bambu Studio / ideaMaker 等）估算打印时间与耗材。', '3D printing prep: picks the best of 24 candidate orientations with minimal overhang and most stable bed contact; also calls a local slicer (Cura / PrusaSlicer / OrcaSlicer / Bambu Studio / ideaMaker, etc.) to estimate print time and material usage.') }}
    </div>

    <div class="st-card">
      <div class="st-row">
        <b>{{ tr('① 摆向与支撑分析', '① Orientation & support analysis') }}</b>
        <span class="grow" />
        <button class="btn btn-primary btn-sm" :disabled="analyzing" @click="analyze">
          <Icon name="rotate" :size="14" /> {{ analyzing ? tr('分析中…', 'Analyzing…') : tr('分析最佳摆向', 'Find best orientation') }}
        </button>
      </div>
      <div v-if="error" class="st-err">{{ error }}</div>
      <template v-if="ana">
        <div class="st-kv" style="margin-top: 8px">
          <div><span>{{ tr('推荐评分', 'Recommended score') }}</span><b>{{ fmtNum(ana.best?.score, 2) }}</b></div>
          <div><span>{{ tr('模型尺寸 (mm)', 'Model size (mm)') }}</span><b>{{ (ana.best?.size || []).map((x: number) => fmtNum(x, 1)).join(' × ') }}</b></div>
          <div><span>{{ tr('打印高度', 'Print height') }}</span><b>{{ fmtNum(ana.best?.height, 1) }} mm</b></div>
          <div><span>{{ tr('悬垂面积', 'Overhang area') }}</span><b>{{ fmtNum(ana.best?.overhang_area, 1) }} mm²</b></div>
          <div><span>{{ tr('悬垂占比', 'Overhang ratio') }}</span><b>{{ pct(ana.best?.overhang_ratio) }}</b></div>
          <div><span>{{ tr('底面接触面积', 'Bed contact area') }}</span><b>{{ fmtNum(ana.best?.contact_area, 1) }} mm²</b></div>
          <div><span>{{ tr('支撑高度估计', 'Est. support height') }}</span><b>{{ fmtNum(ana.best?.support_height, 1) }} mm</b></div>
          <div><span>{{ tr('占地', 'Footprint') }}</span><b>{{ fmtNum(ana.best?.footprint, 1) }} mm²</b></div>
        </div>
        <div v-if="ana.candidates?.length" class="st-table-wrap" style="margin-top: 8px">
          <table class="st-table">
            <thead><tr><th>#</th><th>{{ tr('评分', 'Score') }}</th><th>{{ tr('高度', 'Height') }}</th><th>{{ tr('尺寸 X×Y×Z', 'Size X×Y×Z') }}</th><th>{{ tr('悬垂面积', 'Overhang area') }}</th><th>{{ tr('悬垂占比', 'Overhang ratio') }}</th><th>{{ tr('接触面积', 'Contact area') }}</th><th>{{ tr('支撑高度', 'Support height') }}</th></tr></thead>
            <tbody>
              <tr v-for="c in ana.candidates" :key="c.index" :class="{ active: c.index === ana.best?.index }">
                <td>{{ c.index === ana.best?.index ? '★' : '' }} {{ c.index }}</td>
                <td>{{ fmtNum(c.score, 2) }}</td>
                <td>{{ fmtNum(c.height, 1) }}</td>
                <td class="st-mono">{{ (c.size || []).map((x: number) => fmtNum(x, 1)).join('×') }}</td>
                <td>{{ fmtNum(c.overhang_area, 1) }}</td>
                <td>{{ pct(c.overhang_ratio) }}</td>
                <td>{{ fmtNum(c.contact_area, 1) }}</td>
                <td>{{ fmtNum(c.support_height, 1) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <div class="st-note" style="margin-top: 6px">{{ tr('推荐摆向适用于导出 STL 后的手动摆放；导出 STL 时可在提示中按推荐方向旋转。', 'The recommended orientation is for manual placement after STL export; when exporting STL it can be rotated to the recommended direction as prompted.') }}</div>
      </template>
    </div>

    <div class="st-card" style="margin-top: 10px">
      <div class="st-row">
        <b>{{ tr('② 本机切片估算', '② Local slicing estimate') }}</b>
        <span class="grow" />
      </div>
      <div class="st-form" style="margin-top: 8px">
        <label class="st-field">
          <span>{{ tr('切片器', 'Slicer') }}</span>
          <select class="select" v-model="form.slicer">
            <option value="">{{ tr('自动选择', 'Auto select') }}</option>
            <option v-for="s in slicers" :key="s.name" :value="s.name">{{ s.name }}</option>
          </select>
        </label>
      </div>
      <div class="st-actions">
        <button class="btn btn-primary btn-sm" :disabled="slicing" @click="slice">
          <Icon name="layers" :size="14" /> {{ slicing ? tr('切片中…', 'Slicing…') : tr('开始切片估算', 'Estimate slice') }}
        </button>
        <span class="dim">{{ tr(`检测到 ${slicers.length} 个切片器`, `${slicers.length} slicer(s) detected`) }}{{ slicers.length ? tr(`：${slicers.map((s) => s.name).join('、')}`, `: ${slicers.map((s) => s.name).join(', ')}`) : tr('（未检测到则不可用）', ' (unavailable if none detected)') }}</span>
      </div>
      <div v-if="sliceErr" class="st-err">{{ sliceErr }}</div>
      <template v-if="sl">
        <div v-if="sl.ok" class="st-kv" style="margin-top: 8px">
          <div><span>{{ tr('切片器', 'Slicer') }}</span><b>{{ sl.slicer }}</b></div>
          <div><span>{{ tr('预计时间', 'Estimated time') }}</span><b>{{ fmtNum(sl.time_s ? sl.time_s / 3600 : 0, 2) }} h</b></div>
          <div><span>{{ tr('耗材长度', 'Filament length') }}</span><b>{{ fmtNum(sl.filament_m, 2) }} m</b></div>
          <div><span>{{ tr('耗材重量', 'Filament weight') }}</span><b>{{ fmtNum(sl.weight_g, 1) }} g</b></div>
          <div><span>{{ tr('体积', 'Volume') }}</span><b>{{ fmtNum(sl.volume_cm3, 2) }} cm³</b></div>
          <div><span>{{ tr('G-code 大小', 'G-code size') }}</span><b>{{ fmtNum(sl.gcode_kb, 1) }} KB</b></div>
          <div><span>{{ tr('层数', 'Layers') }}</span><b>{{ sl.layers ?? '—' }}</b></div>
          <div><span>{{ tr('版本', 'Version') }}</span><b>v{{ sl.version }}</b></div>
        </div>
        <div v-else class="st-err" style="background: rgba(245, 158, 11, 0.1); border-color: rgba(245, 158, 11, 0.3); color: #fcd34d">
          {{ tr('切片不可用：', 'Slicing unavailable: ') }}{{ sl.reason || tr('未检测到本机切片器', 'No local slicer detected') }}
          <template v-if="sl.available?.length">{{ tr(`（可用：${sl.available.join('、')}）`, ` (available: ${sl.available.join(', ')})`) }}</template>
        </div>
      </template>
    </div>
  </div>
</template>
