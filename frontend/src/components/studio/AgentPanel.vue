<script setup lang="ts">
import { onMounted, reactive, ref, watch } from 'vue'
import { api, fmtNum } from '../../api'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import { useStudio, errText } from './ctx'

const ctx = useStudio()
const goal = ref('')
const maxRounds = ref(3)
const autoApply = ref(false)
const loading = ref(false)
const error = ref('')
const res = ref<any>(null)

const EXAMPLES = [
  '把外壳壁厚加厚到 2.5mm 并加大圆角，保持外形尺寸不变',
  '在底板增加 4 个 M3 安装孔，孔距 40×30，离边 8mm',
  '给顶面加一块凸起的品牌铭牌区域，并做 0.5mm 深的凹槽',
]

function actionLabel(a: string) {
  return ({ edit: '修改代码', analyze: '分析模型', finish: '完成', error: '出错' } as Record<string, string>)[a] || a
}

async function run() {
  if (loading.value) return
  const g = goal.value.trim()
  if (!g) { toast('请先描述设计目标', 'info'); return }
  loading.value = true
  error.value = ''
  res.value = null
  ctx.preview(null as any)
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/agent`, {
      goal: g, max_rounds: Math.max(1, Math.min(5, Number(maxRounds.value) || 3)), apply: autoApply.value,
    })
    res.value = r
    if (!r.ok) {
      error.value = r.error || '自主设计未能在指定轮次内完成'
      return
    }
    if (autoApply.value) {
      toast(`自主设计已应用为新版本 v${r.version}`, 'ok')
      ctx.applied(r)
    } else {
      const rr = r.rounds?.length ? r.rounds[r.rounds.length - 1] : null
      ctx.preview({
        preview: r.preview,
        code: r.code,
        title: '自主设计结果预览',
        note: `目标：${g}`,
        source: 'agent',
        apply: { url: `/api/projects/${ctx.pid.value}/agent`, body: { goal: g, max_rounds: Math.max(1, Math.min(5, Number(maxRounds.value) || 3)), apply: true } },
        canApply: true,
        applyLabel: '应用为新版本',
      })
      toast(rr?.action === 'finish' ? '自主设计已完成，请在预览栏确认应用' : '自主设计已停止，请在预览栏确认', 'ok')
    }
  } catch (e) {
    error.value = errText(e, '自主设计失败')
  } finally {
    loading.value = false
  }
}

watch(() => ctx.pid.value, () => { res.value = null; error.value = '' })
onMounted(() => { /* 手动触发 */ })
</script>

<template>
  <div class="st-sec">
    <div class="st-note" style="margin-bottom: 8px">
      <b>自主设计 Agent</b>：用自然语言描述目标，Agent 会多轮「修改参数化脚本 → 运行模型 → 读取尺寸/体积指标 → 自我修正」，直到达成目标或达到最大轮数。预览模式不会改动项目，确认后在预览栏应用。
    </div>

    <div class="st-form">
      <label class="st-field wide">
        <span>设计目标</span>
        <textarea class="textarea" rows="3" maxlength="1000" v-model="goal" placeholder="例如：把壁厚改为 2.5mm 并增加 4 个 M3 安装孔…"></textarea>
      </label>
      <label class="st-field">
        <span>最大轮数（1–5）</span>
        <input class="input" type="number" min="1" max="5" v-model.number="maxRounds" />
      </label>
      <label class="st-field" style="justify-content: flex-end">
        <span>应用方式</span>
        <span><input type="checkbox" v-model="autoApply" /> 完成后直接应用为新版本</span>
      </label>
    </div>
    <div class="st-row" style="flex-wrap: wrap; gap: 6px; margin-top: 6px">
      <span class="dim" style="font-size: 12px">示例：</span>
      <button v-for="(ex, i) in EXAMPLES" :key="i" class="btn btn-sm btn-ghost" style="font-size: 11.5px" @click="goal = ex">{{ ex }}</button>
    </div>
    <div class="st-actions">
      <button class="btn btn-primary btn-sm" :disabled="loading || !goal.trim()" @click="run">
        <Icon name="sparkle" :size="14" /> {{ loading ? 'Agent 自主设计中…' : '开始自主设计' }}
      </button>
      <span v-if="loading" class="dim">可能需要数十秒，请稍候…</span>
    </div>
    <div v-if="error" class="st-err">{{ error }}</div>

    <template v-if="res">
      <div class="st-kv" style="margin-top: 10px">
        <div><span>状态</span><b>{{ res.stopped }}</b></div>
        <div><span>耗时</span><b>{{ fmtNum(res.duration_s, 1) }} s</b></div>
        <div><span>轮次</span><b>{{ res.rounds?.length }}</b></div>
        <div v-if="res.ok && res.meta">
          <span>体积</span><b>{{ fmtNum(res.meta.volume_cm3, 2) }} cm³</b>
        </div>
        <div v-if="res.ok">
          <span>结果</span>
          <b :class="res.ok ? '' : ''">{{ res.ok ? (res.version ? `已应用 v${res.version}` : '预览就绪') : '失败' }}</b>
        </div>
      </div>

      <div v-if="res.rounds?.length" class="st-list" style="margin-top: 10px">
        <div v-for="(r, i) in res.rounds" :key="i" class="st-card" style="padding: 8px 10px">
          <div class="st-row" style="gap: 8px; align-items: center">
            <span class="st-pill brand">第 {{ r.iter }} 轮</span>
            <span class="st-pill" :class="r.action === 'finish' ? 'ok' : r.action === 'error' ? 'err' : 'warn'">{{ actionLabel(r.action) }}</span>
            <span v-if="r.duration_s != null" class="dim" style="font-size: 11.5px">{{ fmtNum(r.duration_s, 1) }} s</span>
            <span class="grow" />
            <span v-if="r.metrics && r.metrics.volume_cm3 != null" class="dim" style="font-size: 11.5px">体积 {{ fmtNum(r.metrics.volume_cm3, 2) }} cm³</span>
          </div>
          <div v-if="r.reply" style="margin-top: 6px; font-size: 12.5px; white-space: pre-wrap; line-height: 1.6">{{ r.reply }}</div>
          <div v-if="r.error" class="st-err" style="margin-top: 6px">{{ r.error }}</div>
        </div>
      </div>

      <template v-if="res.diff">
        <h4 style="margin: 14px 0 6px; font-size: 12.5px; color: var(--text-2); font-weight: 600">脚本改动{{ res.diff_truncated ? '（已截断）' : '' }}</h4>
        <pre class="st-mono" style="max-height: 300px; overflow: auto; font-size: 11.5px; white-space: pre; background: rgba(148, 163, 184, 0.07); border: 1px solid var(--border); border-radius: 9px; padding: 8px; line-height: 1.5"><template v-for="(ln, i) in res.diff.split('\n')" :key="i"><span :style="{ color: ln.startsWith('+') ? '#16a34a' : ln.startsWith('-') ? '#dc2626' : ln.startsWith('@@') ? '#2563eb' : 'inherit' }">{{ ln + '\n' }}</span></template></pre>
      </template>

      <details v-if="res.code" style="margin-top: 8px">
        <summary style="cursor: pointer; font-size: 12.5px; color: var(--text-2)">查看生成的完整脚本</summary>
        <pre class="st-mono" style="margin-top: 6px; max-height: 260px; overflow: auto; font-size: 11.5px; white-space: pre; background: rgba(148, 163, 184, 0.07); border: 1px solid var(--border); border-radius: 9px; padding: 8px">{{ res.code }}</pre>
      </details>
      <div v-if="res.ok && !autoApply" class="st-ok" style="margin-top: 8px">结果已送到预览栏，确认无误后点击「应用为新版本」；也可以重新运行。</div>
    </template>
  </div>
</template>
