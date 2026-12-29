<script setup lang="ts">
import { onMounted, reactive, ref, watch } from 'vue'
import { api, fmtNum } from '../../api'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import { useStudio, errText } from './ctx'
import { pct } from './craftUtil'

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
    toast(`摆向分析完成：推荐 ${r.best?.size ? r.best.size.map((x: number) => fmtNum(x, 1)).join('×') : ''} mm，得分 ${fmtNum(r.best?.score, 2)}`, 'ok')
  } catch (e) {
    error.value = errText(e, '摆向分析失败')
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
    if (r.ok) toast('切片完成', 'ok')
    else toast(r.reason || '切片不可用', 'info', 4500)
  } catch (e) {
    sliceErr.value = errText(e, '切片失败')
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
      3D 打印前处理：在 24 个候选摆向中推荐悬垂最小、底面接触最稳的放置方向；并可调用本机切片器（Cura / PrusaSlicer / OrcaSlicer / Bambu Studio / ideaMaker 等）估算打印时间与耗材。
    </div>

    <div class="st-card">
      <div class="st-row">
        <b>① 摆向与支撑分析</b>
        <span class="grow" />
        <button class="btn btn-primary btn-sm" :disabled="analyzing" @click="analyze">
          <Icon name="rotate" :size="14" /> {{ analyzing ? '分析中…' : '分析最佳摆向' }}
        </button>
      </div>
      <div v-if="error" class="st-err">{{ error }}</div>
      <template v-if="ana">
        <div class="st-kv" style="margin-top: 8px">
          <div><span>推荐评分</span><b>{{ fmtNum(ana.best?.score, 2) }}</b></div>
          <div><span>模型尺寸 (mm)</span><b>{{ (ana.best?.size || []).map((x: number) => fmtNum(x, 1)).join(' × ') }}</b></div>
          <div><span>打印高度</span><b>{{ fmtNum(ana.best?.height, 1) }} mm</b></div>
          <div><span>悬垂面积</span><b>{{ fmtNum(ana.best?.overhang_area, 1) }} mm²</b></div>
          <div><span>悬垂占比</span><b>{{ pct(ana.best?.overhang_ratio) }}</b></div>
          <div><span>底面接触面积</span><b>{{ fmtNum(ana.best?.contact_area, 1) }} mm²</b></div>
          <div><span>支撑高度估计</span><b>{{ fmtNum(ana.best?.support_height, 1) }} mm</b></div>
          <div><span>占地</span><b>{{ fmtNum(ana.best?.footprint, 1) }} mm²</b></div>
        </div>
        <div v-if="ana.candidates?.length" class="st-table-wrap" style="margin-top: 8px">
          <table class="st-table">
            <thead><tr><th>#</th><th>评分</th><th>高度</th><th>尺寸 X×Y×Z</th><th>悬垂面积</th><th>悬垂占比</th><th>接触面积</th><th>支撑高度</th></tr></thead>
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
        <div class="st-note" style="margin-top: 6px">推荐摆向适用于导出 STL 后的手动摆放；导出 STL 时可在提示中按推荐方向旋转。</div>
      </template>
    </div>

    <div class="st-card" style="margin-top: 10px">
      <div class="st-row">
        <b>② 本机切片估算</b>
        <span class="grow" />
      </div>
      <div class="st-form" style="margin-top: 8px">
        <label class="st-field">
          <span>切片器</span>
          <select class="select" v-model="form.slicer">
            <option value="">自动选择</option>
            <option v-for="s in slicers" :key="s.name" :value="s.name">{{ s.name }}</option>
          </select>
        </label>
      </div>
      <div class="st-actions">
        <button class="btn btn-primary btn-sm" :disabled="slicing" @click="slice">
          <Icon name="layers" :size="14" /> {{ slicing ? '切片中…' : '开始切片估算' }}
        </button>
        <span class="dim">检测到 {{ slicers.length }} 个切片器{{ slicers.length ? '：' + slicers.map((s) => s.name).join('、') : '（未检测到则不可用）' }}</span>
      </div>
      <div v-if="sliceErr" class="st-err">{{ sliceErr }}</div>
      <template v-if="sl">
        <div v-if="sl.ok" class="st-kv" style="margin-top: 8px">
          <div><span>切片器</span><b>{{ sl.slicer }}</b></div>
          <div><span>预计时间</span><b>{{ fmtNum(sl.time_s ? sl.time_s / 3600 : 0, 2) }} h</b></div>
          <div><span>耗材长度</span><b>{{ fmtNum(sl.filament_m, 2) }} m</b></div>
          <div><span>耗材重量</span><b>{{ fmtNum(sl.weight_g, 1) }} g</b></div>
          <div><span>体积</span><b>{{ fmtNum(sl.volume_cm3, 2) }} cm³</b></div>
          <div><span>G-code 大小</span><b>{{ fmtNum(sl.gcode_kb, 1) }} KB</b></div>
          <div><span>层数</span><b>{{ sl.layers ?? '—' }}</b></div>
          <div><span>版本</span><b>v{{ sl.version }}</b></div>
        </div>
        <div v-else class="st-err" style="background: rgba(245, 158, 11, 0.1); border-color: rgba(245, 158, 11, 0.3); color: #fcd34d">
          切片不可用：{{ sl.reason || '未检测到本机切片器' }}
          <template v-if="sl.available?.length">（可用：{{ sl.available.join('、') }}）</template>
        </div>
      </template>
    </div>
  </div>
</template>
