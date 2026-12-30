<script setup lang="ts">
import { computed, ref } from 'vue'
import { api, fmtNum, type AiPreviewResp } from '../../api'
import { tr } from '../../i18n'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import { useStudio, errText } from './ctx'

const ctx = useStudio()

const message = ref('')
const contextText = ref('')
const sending = ref(false)
const error = ref('')
const result = ref<AiPreviewResp | null>(null)

const pick = computed(() => ctx.pick.value)

const quick = computed(() => [
  tr('把壁厚改成 2mm，保持外形不变', 'Change wall thickness to 2 mm, keep outer shape'),
  tr('在顶面加 4 个 M3 安装孔，四角对称', 'Add 4 M3 mounting holes on the top face, symmetric at the corners'),
  tr('给所有竖直边加 R2 圆角', 'Add R2 fillets to all vertical edges'),
  tr('整体高度降低 10%，并检查最小壁厚', 'Reduce overall height by 10% and check minimum wall thickness'),
])

function buildContext(): string {
  const parts: string[] = [tr(`当前版本 v${ctx.version.value}`, `Current version v${ctx.version.value}`)]
  const p = pick.value
  if (p) {
    const c = (p.center || []).map((x) => fmtNum(Number(x), 2)).join(', ')
    parts.push(tr(
      `主视图拾取：${p.kind === 'edge' ? '边' : '面'} ${p.type || ''} @(${c})${p.tags ? ' [' + p.tags + ']' : ''}`,
      `Main view selection: ${p.kind === 'edge' ? 'edge' : 'face'} ${p.type || ''} @(${c})${p.tags ? ' [' + p.tags + ']' : ''}`,
    ))
  }
  if (contextText.value.trim()) parts.push(contextText.value.trim())
  return parts.join(tr('；', '; ')).slice(0, 2000)
}

function diffClass(line: string): string {
  if (line.startsWith('+++') || line.startsWith('---')) return 'd-hunk'
  if (line.startsWith('@@')) return 'd-hunk'
  if (line.startsWith('+')) return 'd-add'
  if (line.startsWith('-')) return 'd-del'
  return 'd-ctx'
}

async function send() {
  const msg = message.value.trim()
  if (!msg) {
    toast(tr('请描述想要的修改', 'Please describe the change you want'), 'info')
    return
  }
  sending.value = true
  error.value = ''
  try {
    const p = pick.value
    const r = await api.post<AiPreviewResp>(`/api/projects/${ctx.pid.value}/ai/preview`, {
      message: msg,
      context: buildContext(),
      selected: p ? [{ kind: p.kind, type: p.type || '', center: p.center }] : [],
    })
    result.value = r
    if (r.ok && r.preview && r.code) {
      ctx.preview({
        preview: r.preview,
        code: r.code,
        source: 'ai',
        note: tr(`AI：${msg.slice(0, 60)}`, `AI: ${msg.slice(0, 60)}`),
        title: tr('AI 修改预览', 'AI change preview'),
      })
    } else if (!r.ok) {
      toast(r.reply || r.error || tr('AI 未能生成有效修改', 'AI could not produce a valid change'), 'error', 6000)
    }
  } catch (e) {
    error.value = errText(e, tr('AI 请求失败', 'AI request failed'))
    toast(error.value, 'error', 6000)
  } finally {
    sending.value = false
  }
}

function useQuick(q: string) {
  message.value = q
}
</script>

<template>
  <div class="st-sec">
    <div class="st-note">
      {{ tr('先让 AI 生成修改并预览差异与模型，确认满意后再在右侧预览栏点击「应用」。不会自动修改当前项目。', 'Let AI generate a change and preview the diff and model first. Once satisfied, click "Apply" in the preview pane on the right. The current project is never modified automatically.') }}
    </div>
    <div v-if="pick" class="st-card" style="margin-top: 8px">
      <div class="st-row">
        <span class="st-pill brand">{{ tr(`已拾取${pick.kind === 'edge' ? '边' : '面'}`, `${pick.kind === 'edge' ? 'Edge' : 'Face'} selected`) }}</span>
        <b>{{ pick.type || '—' }}</b>
        <span v-if="pick.tags" class="dim">{{ pick.tags }}</span>
        <span class="mono dim">@({{ (pick.center || []).map((x) => fmtNum(Number(x), 2)).join(', ') }})</span>
        <span class="grow" />
      </div>
      <div class="st-note">{{ tr('提示：AI 会自动带上该拾取位置作为上下文，例如“在这个面上打孔”。', 'Tip: AI automatically includes this selection as context, e.g. "drill a hole on this face".') }}</div>
    </div>

    <label class="st-field wide" style="margin-top: 10px">
      <span>{{ tr('修改描述', 'Change description') }}</span>
      <textarea
        class="textarea"
        rows="3"
        v-model="message"
        :placeholder="tr('用自然语言描述要做的修改，例如：把顶面圆角改成 R3，并把 4 个安装孔改为 M4', 'Describe the change in natural language, e.g. change the top fillets to R3 and the 4 mounting holes to M4')"
        @keydown.ctrl.enter="send"
      />
    </label>
    <div class="st-row" style="margin-top: 6px; gap: 6px; flex-wrap: wrap">
      <button v-for="q in quick" :key="q" class="btn btn-sm" @click="useQuick(q)">{{ q }}</button>
    </div>
    <label class="st-field wide" style="margin-top: 8px">
      <span>{{ tr('补充上下文（可选）', 'Additional context (optional)') }}</span>
      <input class="input st-input-sm" v-model="contextText" :placeholder="tr('例如：保持壁厚 2mm，料厚方向 Z', 'e.g. keep wall thickness at 2 mm, thickness direction Z')" />
    </label>
    <div class="st-actions">
      <button class="btn btn-primary btn-sm" :disabled="sending" @click="send">
        <Icon name="sparkle" :size="14" /> {{ sending ? tr('AI 生成中…', 'AI generating…') : tr('生成预览', 'Generate preview') }}
      </button>
      <span class="dim">{{ tr('Ctrl + Enter 发送', 'Ctrl + Enter to send') }}</span>
    </div>
    <div v-if="error" class="st-err">{{ error }}</div>

    <template v-if="result">
      <div class="st-card" style="margin-top: 10px" :class="{ active: result.ok }">
        <div class="st-row">
          <b>{{ result.ok ? tr('AI 回复', 'AI reply') : tr('未能应用', 'Not applied') }}</b>
          <span class="st-pill" :class="result.ok ? 'ok' : 'warn'">{{ result.kind || (result.ok ? 'ok' : 'fail') }}</span>
        </div>
        <div style="margin-top: 6px; white-space: pre-wrap">{{ result.reply || result.error || tr('（无回复）', '(No reply)') }}</div>
        <div v-if="result.meta" class="st-kv" style="margin-top: 8px">
          <div><span>{{ tr('外形包围盒', 'Bounding box') }}</span><b>{{ (result.meta.bbox || []).map((x) => fmtNum(Number(x), 1)).join(' × ') }} mm</b></div>
          <div><span>{{ tr('体积', 'Volume') }}</span><b>{{ fmtNum(result.meta.volume_cm3, 2) }} cm³</b></div>
          <div><span>{{ tr('估计质量', 'Est. mass') }}</span><b>{{ fmtNum(result.meta.mass_g, 1) }} g</b></div>
          <div><span>{{ tr('实体 / 孔', 'Solids / holes') }}</span><b>{{ result.meta.solids }} / {{ result.meta.holes }}</b></div>
        </div>
        <div v-if="result.ok && result.code" class="st-note" style="margin-top: 6px">
          {{ tr('结果已在右侧预览；点击「应用」会生成新版本。', 'The result is shown in the preview pane; click "Apply" to create a new version.') }}
        </div>
      </div>

      <div v-if="result.diff && result.diff.length" class="st-sec" style="margin-top: 10px">
        <b>{{ tr(`脚本差异（${result.diff.length} 行${result.diff_truncated ? '，已截断' : ''}）`, `Script diff (${result.diff.length} lines${result.diff_truncated ? ', truncated' : ''})`) }}</b>
        <div class="diff" style="margin-top: 6px; max-height: 280px; overflow: auto">
          <div v-for="(l, i) in result.diff" :key="i" :class="diffClass(l)">{{ l || ' ' }}</div>
        </div>
      </div>
    </template>
  </div>
</template>
