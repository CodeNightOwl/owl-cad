<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api, fmtNum } from '../../api'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import { useStudio, errText } from './ctx'
import { tr } from '../../i18n'

const ctx = useStudio()
const goal = ref('')
const maxRounds = ref(3)
const autoApply = ref(false)
const loading = ref(false)
const error = ref('')
const res = ref<any>(null)

const EXAMPLES = computed(() => [
  tr('把外壳壁厚加厚到 2.5mm 并加大圆角，保持外形尺寸不变', 'Thicken the enclosure wall to 2.5mm with larger fillets, keeping outer dimensions unchanged'),
  tr('在底板增加 4 个 M3 安装孔，孔距 40×30，离边 8mm', 'Add four M3 mounting holes to the base plate, 40×30 spacing, 8mm from the edges'),
  tr('给顶面加一块凸起的品牌铭牌区域，并做 0.5mm 深的凹槽', 'Add a raised brand nameplate area on the top face with a 0.5mm deep recess'),
])

function actionLabel(a: string) {
  return ({
    edit: tr('修改代码', 'Edit code'),
    analyze: tr('分析模型', 'Analyze model'),
    finish: tr('完成', 'Done'),
    error: tr('出错', 'Error'),
  } as Record<string, string>)[a] || a
}

async function run() {
  if (loading.value) return
  const g = goal.value.trim()
  if (!g) { toast(tr('请先描述设计目标', 'Please describe the design goal first'), 'info'); return }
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
      error.value = r.error || tr('自主设计未能在指定轮次内完成', 'Autonomous design could not be completed within the specified rounds')
      return
    }
    if (autoApply.value) {
      toast(tr(`自主设计已应用为新版本 v${r.version}`, `Autonomous design applied as new version v${r.version}`), 'ok')
      ctx.applied(r)
    } else {
      const rr = r.rounds?.length ? r.rounds[r.rounds.length - 1] : null
      ctx.preview({
        preview: r.preview,
        code: r.code,
        title: tr('自主设计结果预览', 'Autonomous design preview'),
        note: tr(`目标：${g}`, `Goal: ${g}`),
        source: 'agent',
        apply: { url: `/api/projects/${ctx.pid.value}/agent`, body: { goal: g, max_rounds: Math.max(1, Math.min(5, Number(maxRounds.value) || 3)), apply: true } },
        canApply: true,
        applyLabel: tr('应用为新版本', 'Apply as new version'),
      })
      toast(rr?.action === 'finish'
        ? tr('自主设计已完成，请在预览栏确认应用', 'Autonomous design finished. Confirm and apply in the preview panel.')
        : tr('自主设计已停止，请在预览栏确认', 'Autonomous design stopped. Please review in the preview panel.'), 'ok')
    }
  } catch (e) {
    error.value = errText(e, tr('自主设计失败', 'Autonomous design failed'))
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
      <b>{{ tr('自主设计 Agent', 'Autonomous design Agent') }}</b>{{ tr('：用自然语言描述目标，Agent 会多轮「修改参数化脚本 → 运行模型 → 读取尺寸/体积指标 → 自我修正」，直到达成目标或达到最大轮数。预览模式不会改动项目，确认后在预览栏应用。', ': describe your goal in natural language; the Agent iterates "edit parametric script → run model → read dimension/volume metrics → self-correct" until the goal is met or the max rounds are reached. Preview mode does not modify the project; confirm in the preview panel to apply.') }}
    </div>

    <div class="st-form">
      <label class="st-field wide">
        <span>{{ tr('设计目标', 'Design goal') }}</span>
        <textarea class="textarea" rows="3" maxlength="1000" v-model="goal" :placeholder="tr('例如：把壁厚改为 2.5mm 并增加 4 个 M3 安装孔…', 'e.g. Set wall thickness to 2.5mm and add four M3 mounting holes…')"></textarea>
      </label>
      <label class="st-field">
        <span>{{ tr('最大轮数（1–5）', 'Max rounds (1–5)') }}</span>
        <input class="input" type="number" min="1" max="5" v-model.number="maxRounds" />
      </label>
      <label class="st-field" style="justify-content: flex-end">
        <span>{{ tr('应用方式', 'Apply mode') }}</span>
        <span><input type="checkbox" v-model="autoApply" /> {{ tr('完成后直接应用为新版本', 'Apply as new version on completion') }}</span>
      </label>
    </div>
    <div class="st-row" style="flex-wrap: wrap; gap: 6px; margin-top: 6px">
      <span class="dim" style="font-size: 12px">{{ tr('示例：', 'Examples:') }}</span>
      <button v-for="(ex, i) in EXAMPLES" :key="i" class="btn btn-sm btn-ghost" style="font-size: 11.5px" @click="goal = ex">{{ ex }}</button>
    </div>
    <div class="st-actions">
      <button class="btn btn-primary btn-sm" :disabled="loading || !goal.trim()" @click="run">
        <Icon name="sparkle" :size="14" /> {{ loading ? tr('Agent 自主设计中…', 'Agent designing…') : tr('开始自主设计', 'Start autonomous design') }}
      </button>
      <span v-if="loading" class="dim">{{ tr('可能需要数十秒，请稍候…', 'This may take tens of seconds, please wait…') }}</span>
    </div>
    <div v-if="error" class="st-err">{{ error }}</div>

    <template v-if="res">
      <div class="st-kv" style="margin-top: 10px">
        <div><span>{{ tr('状态', 'Status') }}</span><b>{{ res.stopped }}</b></div>
        <div><span>{{ tr('耗时', 'Duration') }}</span><b>{{ fmtNum(res.duration_s, 1) }} s</b></div>
        <div><span>{{ tr('轮次', 'Rounds') }}</span><b>{{ res.rounds?.length }}</b></div>
        <div v-if="res.ok && res.meta">
          <span>{{ tr('体积', 'Volume') }}</span><b>{{ fmtNum(res.meta.volume_cm3, 2) }} cm³</b>
        </div>
        <div v-if="res.ok">
          <span>{{ tr('结果', 'Result') }}</span>
          <b :class="res.ok ? '' : ''">{{ res.ok ? (res.version ? tr(`已应用 v${res.version}`, `Applied v${res.version}`) : tr('预览就绪', 'Preview ready')) : tr('失败', 'Failed') }}</b>
        </div>
      </div>

      <div v-if="res.rounds?.length" class="st-list" style="margin-top: 10px">
        <div v-for="(r, i) in res.rounds" :key="i" class="st-card" style="padding: 8px 10px">
          <div class="st-row" style="gap: 8px; align-items: center">
            <span class="st-pill brand">{{ tr(`第 ${r.iter} 轮`, `Round ${r.iter}`) }}</span>
            <span class="st-pill" :class="r.action === 'finish' ? 'ok' : r.action === 'error' ? 'err' : 'warn'">{{ actionLabel(r.action) }}</span>
            <span v-if="r.duration_s != null" class="dim" style="font-size: 11.5px">{{ fmtNum(r.duration_s, 1) }} s</span>
            <span class="grow" />
            <span v-if="r.metrics && r.metrics.volume_cm3 != null" class="dim" style="font-size: 11.5px">{{ tr(`体积 ${fmtNum(r.metrics.volume_cm3, 2)} cm³`, `Volume ${fmtNum(r.metrics.volume_cm3, 2)} cm³`) }}</span>
          </div>
          <div v-if="r.reply" style="margin-top: 6px; font-size: 12.5px; white-space: pre-wrap; line-height: 1.6">{{ r.reply }}</div>
          <div v-if="r.error" class="st-err" style="margin-top: 6px">{{ r.error }}</div>
        </div>
      </div>

      <template v-if="res.diff">
        <h4 style="margin: 14px 0 6px; font-size: 12.5px; color: var(--text-2); font-weight: 600">{{ tr('脚本改动', 'Script changes') }}{{ res.diff_truncated ? tr('（已截断）', ' (truncated)') : '' }}</h4>
        <pre class="st-mono" style="max-height: 300px; overflow: auto; font-size: 11.5px; white-space: pre; background: rgba(148, 163, 184, 0.07); border: 1px solid var(--border); border-radius: 9px; padding: 8px; line-height: 1.5"><template v-for="(ln, i) in res.diff.split('\n')" :key="i"><span :style="{ color: ln.startsWith('+') ? '#16a34a' : ln.startsWith('-') ? '#dc2626' : ln.startsWith('@@') ? '#2563eb' : 'inherit' }">{{ ln + '\n' }}</span></template></pre>
      </template>

      <details v-if="res.code" style="margin-top: 8px">
        <summary style="cursor: pointer; font-size: 12.5px; color: var(--text-2)">{{ tr('查看生成的完整脚本', 'View full generated script') }}</summary>
        <pre class="st-mono" style="margin-top: 6px; max-height: 260px; overflow: auto; font-size: 11.5px; white-space: pre; background: rgba(148, 163, 184, 0.07); border: 1px solid var(--border); border-radius: 9px; padding: 8px">{{ res.code }}</pre>
      </details>
      <div v-if="res.ok && !autoApply" class="st-ok" style="margin-top: 8px">{{ tr('结果已送到预览栏，确认无误后点击「应用为新版本」；也可以重新运行。', 'The result has been sent to the preview panel. Click "Apply as new version" once confirmed, or run again.') }}</div>
    </template>
  </div>
</template>
