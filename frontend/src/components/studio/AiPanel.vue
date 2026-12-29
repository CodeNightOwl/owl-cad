<script setup lang="ts">
import { computed, ref } from 'vue'
import { api, fmtNum, type AiPreviewResp } from '../../api'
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

const quick = [
  '把壁厚改成 2mm，保持外形不变',
  '在顶面加 4 个 M3 安装孔，四角对称',
  '给所有竖直边加 R2 圆角',
  '整体高度降低 10%，并检查最小壁厚',
]

function buildContext(): string {
  const parts: string[] = [`当前版本 v${ctx.version.value}`]
  const p = pick.value
  if (p) {
    const c = (p.center || []).map((x) => fmtNum(Number(x), 2)).join(', ')
    parts.push(`主视图拾取：${p.kind === 'edge' ? '边' : '面'} ${p.type || ''} @(${c})${p.tags ? ' [' + p.tags + ']' : ''}`)
  }
  if (contextText.value.trim()) parts.push(contextText.value.trim())
  return parts.join('；').slice(0, 2000)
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
    toast('请描述想要的修改', 'info')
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
        note: `AI：${msg.slice(0, 60)}`,
        title: 'AI 修改预览',
      })
    } else if (!r.ok) {
      toast(r.reply || r.error || 'AI 未能生成有效修改', 'error', 6000)
    }
  } catch (e) {
    error.value = errText(e, 'AI 请求失败')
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
      先让 AI 生成修改并预览差异与模型，确认满意后再在右侧预览栏点击「应用」。不会自动修改当前项目。
    </div>
    <div v-if="pick" class="st-card" style="margin-top: 8px">
      <div class="st-row">
        <span class="st-pill brand">已拾取{{ pick.kind === 'edge' ? '边' : '面' }}</span>
        <b>{{ pick.type || '—' }}</b>
        <span v-if="pick.tags" class="dim">{{ pick.tags }}</span>
        <span class="mono dim">@({{ (pick.center || []).map((x) => fmtNum(Number(x), 2)).join(', ') }})</span>
        <span class="grow" />
      </div>
      <div class="st-note">提示：AI 会自动带上该拾取位置作为上下文，例如“在这个面上打孔”。</div>
    </div>

    <label class="st-field wide" style="margin-top: 10px">
      <span>修改描述</span>
      <textarea
        class="textarea"
        rows="3"
        v-model="message"
        placeholder="用自然语言描述要做的修改，例如：把顶面圆角改成 R3，并把 4 个安装孔改为 M4"
        @keydown.ctrl.enter="send"
      />
    </label>
    <div class="st-row" style="margin-top: 6px; gap: 6px; flex-wrap: wrap">
      <button v-for="q in quick" :key="q" class="btn btn-sm" @click="useQuick(q)">{{ q }}</button>
    </div>
    <label class="st-field wide" style="margin-top: 8px">
      <span>补充上下文（可选）</span>
      <input class="input st-input-sm" v-model="contextText" placeholder="例如：保持壁厚 2mm，料厚方向 Z" />
    </label>
    <div class="st-actions">
      <button class="btn btn-primary btn-sm" :disabled="sending" @click="send">
        <Icon name="sparkle" :size="14" /> {{ sending ? 'AI 生成中…' : '生成预览' }}
      </button>
      <span class="dim">Ctrl + Enter 发送</span>
    </div>
    <div v-if="error" class="st-err">{{ error }}</div>

    <template v-if="result">
      <div class="st-card" style="margin-top: 10px" :class="{ active: result.ok }">
        <div class="st-row">
          <b>{{ result.ok ? 'AI 回复' : '未能应用' }}</b>
          <span class="st-pill" :class="result.ok ? 'ok' : 'warn'">{{ result.kind || (result.ok ? 'ok' : 'fail') }}</span>
        </div>
        <div style="margin-top: 6px; white-space: pre-wrap">{{ result.reply || result.error || '（无回复）' }}</div>
        <div v-if="result.meta" class="st-kv" style="margin-top: 8px">
          <div><span>外形包围盒</span><b>{{ (result.meta.bbox || []).map((x) => fmtNum(Number(x), 1)).join(' × ') }} mm</b></div>
          <div><span>体积</span><b>{{ fmtNum(result.meta.volume_cm3, 2) }} cm³</b></div>
          <div><span>估计质量</span><b>{{ fmtNum(result.meta.mass_g, 1) }} g</b></div>
          <div><span>实体 / 孔</span><b>{{ result.meta.solids }} / {{ result.meta.holes }}</b></div>
        </div>
        <div v-if="result.ok && result.code" class="st-note" style="margin-top: 6px">
          结果已在右侧预览；点击「应用」会生成新版本。
        </div>
      </div>

      <div v-if="result.diff && result.diff.length" class="st-sec" style="margin-top: 10px">
        <b>脚本差异（{{ result.diff.length }} 行{{ result.diff_truncated ? '，已截断' : '' }}）</b>
        <div class="diff" style="margin-top: 6px; max-height: 280px; overflow: auto">
          <div v-for="(l, i) in result.diff" :key="i" :class="diffClass(l)">{{ l || ' ' }}</div>
        </div>
      </div>
    </template>
  </div>
</template>
