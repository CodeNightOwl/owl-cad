<script setup lang="ts">
import { onMounted, reactive, ref, watch } from 'vue'
import { api, fmtNum } from '../../api'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import { useStudio, errText } from './ctx'
import { pct } from './craftUtil'

const ctx = useStudio()
const form = reactive({ draft_min: 1.0, max_wall: 4.0, min_wall: 0.8 })
const loading = ref(false)
const error = ref('')
const data = ref<any>(null)

async function run() {
  if (loading.value) return
  loading.value = true
  error.value = ''
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/dfm/mold`, {
      draft_min: Number(form.draft_min) || 1.0,
      max_wall: Number(form.max_wall) || 4.0,
      min_wall: Number(form.min_wall) || 0.8,
      version: ctx.version.value || null,
    })
    data.value = r
    toast(`注塑 DFM 完成：综合分 ${r.score}`, r.score >= 80 ? 'ok' : 'info')
  } catch (e) {
    error.value = errText(e, '注塑 DFM 分析失败')
  } finally {
    loading.value = false
  }
}

watch(() => ctx.version.value, () => { data.value = null })
watch(() => ctx.pid.value, () => { data.value = null })
onMounted(() => { /* 手动触发，避免进入面板即耗时计算 */ })

function scoreClass(s: any): string {
  const n = Number(s) || 0
  return n >= 80 ? 'ok' : n >= 60 ? 'warn' : 'err'
}
</script>

<template>
  <div class="st-sec">
    <div class="st-note" style="margin-bottom: 10px">
      注塑件可制造性分析：脱模方向评分、拔模角、倒扣、壁厚均匀性、BOSS 柱与开孔校核。分析基于当前版本 v{{ ctx.version.value }} 的三角网格。
    </div>
    <div class="st-form">
      <label class="st-field"><span>最小拔模角 (°)</span><input class="input" type="number" step="0.1" v-model.number="form.draft_min" /></label>
      <label class="st-field"><span>最大壁厚 (mm)</span><input class="input" type="number" step="0.1" v-model.number="form.max_wall" /></label>
      <label class="st-field"><span>最小壁厚 (mm)</span><input class="input" type="number" step="0.05" v-model.number="form.min_wall" /></label>
    </div>
    <div class="st-actions">
      <button class="btn btn-primary btn-sm" :disabled="loading" @click="run">
        <Icon name="flask" :size="14" /> {{ loading ? '分析中…' : '开始分析' }}
      </button>
      <span class="dim">首次分析大模型可能需要数秒</span>
    </div>
    <div v-if="error" class="st-err">{{ error }}</div>

    <template v-if="data">
      <div class="st-card" style="margin-top: 12px">
        <div class="st-row">
          <b>综合评分</b>
          <span class="st-pill" :class="scoreClass(data.score)">{{ data.score }} / 100</span>
          <span class="st-pill brand">推荐方向 {{ data.best?.direction || '—' }}</span>
          <span class="dim grow" style="text-align: right">v{{ data.version }}</span>
        </div>
        <div v-if="data.tips?.length" class="st-list" style="margin-top: 8px">
          <div v-for="(t, i) in data.tips" :key="i" class="st-note" style="margin: 0">· {{ t }}</div>
        </div>
        <div class="st-kv" style="margin-top: 8px">
          <div><span>倒扣面积</span><b>{{ fmtNum(data.best?.undercut_area, 1) }} mm²</b></div>
          <div><span>倒扣占比</span><b>{{ pct(data.best?.undercut_ratio) }}</b></div>
          <div><span>拔模不足面积</span><b>{{ fmtNum(data.best?.draft_area, 1) }} mm²</b></div>
          <div><span>拔模不足占比</span><b>{{ pct(data.best?.draft_ratio) }}</b></div>
          <div><span>面数 / 总面积</span><b>{{ data.best?.face_total }} / {{ fmtNum(data.best?.area_total, 0) }} mm²</b></div>
          <div><span>脱模方向数</span><b>{{ data.candidates?.length || 0 }}</b></div>
        </div>
      </div>

      <div v-if="data.candidates?.length" class="st-sec" style="margin-top: 12px">
        <h4>候选脱模方向</h4>
        <div class="st-table-wrap">
          <table class="st-table">
            <thead><tr><th>方向</th><th>评分</th><th>倒扣面积</th><th>倒扣占比</th><th>拔模不足占比</th><th>倒扣面</th><th>拔模面</th></tr></thead>
            <tbody>
              <tr v-for="(c, i) in data.candidates" :key="i" :class="{ 'st-card active': c.direction === data.best?.direction }">
                <td class="st-mono">{{ c.direction }}</td>
                <td>{{ c.score }}</td>
                <td>{{ fmtNum(c.undercut_area, 1) }}</td>
                <td>{{ pct(c.undercut_ratio) }}</td>
                <td>{{ pct(c.draft_ratio) }}</td>
                <td>{{ c.undercut_faces }}</td>
                <td>{{ c.draft_faces }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div v-if="data.thick" class="st-card" style="margin-top: 8px">
        <div class="st-row">
          <b>壁厚检查</b>
          <span class="st-pill" :class="(data.thick.thick_ratio || 0) > 0.05 ? 'warn' : 'ok'">偏厚占比 {{ pct(data.thick.thick_ratio) }}</span>
          <span class="st-pill" :class="(data.thick.thin_area || 0) > 0 ? 'warn' : 'ok'">偏薄面积 {{ fmtNum(data.thick.thin_area, 1) }} mm²</span>
        </div>
        <div class="st-kv" style="margin-top: 6px">
          <div><span>最大壁厚</span><b>{{ fmtNum(data.thick.max_wall, 2) }} mm</b></div>
          <div><span>偏厚面积</span><b>{{ fmtNum(data.thick.thick_area, 1) }} mm²</b></div>
          <div><span>采样面数</span><b>{{ data.thick.faces }}</b></div>
          <div><span>总面数</span><b>{{ data.faces }}</b></div>
        </div>
        <div v-if="data.thick.per_face" class="st-kv" style="margin-top: 6px">
          <div><span>面壁厚最小</span><b>{{ fmtNum(data.thick.per_face.min, 2) }}</b></div>
          <div><span>P10</span><b>{{ fmtNum(data.thick.per_face.p10, 2) }}</b></div>
          <div><span>中位数</span><b>{{ fmtNum(data.thick.per_face.median, 2) }}</b></div>
          <div><span>均值</span><b>{{ fmtNum(data.thick.per_face.mean, 2) }}</b></div>
          <div><span>最大</span><b>{{ fmtNum(data.thick.per_face.max, 2) }}</b></div>
        </div>
      </div>

      <div v-if="data.bosses?.length || data.boss_checks?.length" class="st-sec" style="margin-top: 12px">
        <h4>BOSS 柱 / 螺丝柱</h4>
        <div v-if="data.bosses?.length" class="st-table-wrap">
          <table class="st-table">
            <thead><tr><th>#</th><th>外径</th><th>高度</th><th>轴向</th><th>中心</th><th>状态</th><th>提示</th></tr></thead>
            <tbody>
              <tr v-for="(b, i) in data.bosses" :key="i">
                <td>{{ i + 1 }}</td>
                <td>Ø{{ fmtNum(b.d, 2) }}</td>
                <td>{{ fmtNum(b.h, 2) }}</td>
                <td>{{ b.axis }}</td>
                <td class="st-mono">{{ (b.c || []).map((x: number) => fmtNum(x, 1)).join(', ') }}</td>
                <td><span class="st-pill" :class="b.ok ? 'ok' : 'warn'">{{ b.ok ? '通过' : '注意' }}</span></td>
                <td style="white-space: normal">{{ b.tip }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-if="data.boss_checks?.length" class="st-table-wrap" style="margin-top: 8px">
          <table class="st-table">
            <thead><tr><th>#</th><th>柱外径</th><th>孔径</th><th>壁厚</th><th>状态</th><th>提示</th></tr></thead>
            <tbody>
              <tr v-for="(b, i) in data.boss_checks" :key="i">
                <td>{{ i + 1 }}</td>
                <td>Ø{{ fmtNum(b.boss_d, 2) }}</td>
                <td>Ø{{ fmtNum(b.hole_d, 2) }}</td>
                <td>{{ fmtNum(b.wall, 2) }}</td>
                <td><span class="st-pill" :class="b.ok ? 'ok' : 'warn'">{{ b.ok ? '通过' : '注意' }}</span></td>
                <td style="white-space: normal">{{ b.tip }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div v-if="data.holes?.length" class="st-sec" style="margin-top: 12px">
        <h4>开孔（{{ data.holes.length }}）</h4>
        <div class="st-table-wrap">
          <table class="st-table">
            <thead><tr><th>#</th><th>直径</th><th>轴向</th><th>中心</th><th>深度/长度</th></tr></thead>
            <tbody>
              <tr v-for="(h, i) in data.holes" :key="i">
                <td>{{ i + 1 }}</td>
                <td>Ø{{ fmtNum(h.d, 2) }}</td>
                <td>{{ h.axis }}</td>
                <td class="st-mono">{{ (h.c || []).map((x: number) => fmtNum(x, 1)).join(', ') }}</td>
                <td>{{ fmtNum(h.len, 2) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </template>
    <div v-else-if="!loading && !error" class="st-empty" style="margin-top: 12px">配置参数后点击「开始分析」查看注塑 DFM 报告</div>
  </div>
</template>
