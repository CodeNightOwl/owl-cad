<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { api, ApiError, fmtNum, fmtTime, type CompareResp, type VersionInfo } from '../api'
import Icon from './Icon.vue'

const props = defineProps<{
  pid: string
  versions: VersionInfo[]
  currentVersion: number
  initialA?: number
  initialB?: number
}>()
const emit = defineEmits<{ (e: 'close'): void }>()

const asc = computed(() => [...props.versions].sort((x, y) => x.version - y.version))
const verA = ref(props.initialA || 0)
const verB = ref(props.initialB || 0)
const loading = ref(true)
const err = ref('')
const data = ref<CompareResp | null>(null)
const showDiff = ref(true)
const swapped = ref(false)

function initPair() {
  const nums = asc.value.map((v) => v.version)
  if (!nums.length) return
  let b = props.initialB || props.currentVersion || nums[nums.length - 1]
  if (!nums.includes(b)) b = nums[nums.length - 1]
  let a = props.initialA || 0
  if (!a || !nums.includes(a) || a === b) {
    const prev = nums.filter((n) => n < b)
    a = prev.length ? prev[prev.length - 1] : nums.find((n) => n !== b) || b
  }
  verA.value = a
  verB.value = b
}

async function load() {
  if (!verA.value || !verB.value) {
    loading.value = false
    return
  }
  loading.value = true
  err.value = ''
  try {
    data.value = await api.get<CompareResp>(`/api/projects/${props.pid}/compare?a=${verA.value}&b=${verB.value}`)
  } catch (e) {
    err.value = e instanceof ApiError ? e.message : '加载对比数据失败'
    data.value = null
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  initPair()
  load()
})
watch([verA, verB], load)

function swap() {
  const t = verA.value
  verA.value = verB.value
  verB.value = t
  swapped.value = !swapped.value
}

function cellDiff(row: CompareResp['rows'][number]): string {
  if (!row.changed || row.delta === null || row.delta === undefined) return ''
  const n = Number(row.delta)
  return (n > 0 ? '+' : '') + fmtNum(n, 2)
}
function pctText(row: CompareResp['rows'][number]): string {
  if (row.pct === null || row.pct === undefined) return ''
  const n = Number(row.pct)
  return (n > 0 ? '+' : '') + fmtNum(n, 1) + '%'
}
function lineCls(ln: string): string {
  if (ln.startsWith('+++') || ln.startsWith('---') || ln.startsWith('@@')) return 'd-hunk'
  if (ln.startsWith('+')) return 'd-add'
  if (ln.startsWith('-')) return 'd-del'
  return 'd-ctx'
}
const diffCount = computed(() => {
  const d = data.value?.diff || []
  let add = 0
  let del = 0
  for (const l of d) {
    if (l.startsWith('+') && !l.startsWith('+++')) add++
    else if (l.startsWith('-') && !l.startsWith('---')) del++
  }
  return { add, del }
})
</script>

<template>
  <teleport to="body">
    <div class="modal-mask" @mousedown.self="emit('close')">
      <div class="modal" style="width: 760px">
        <div class="modal-head">
          <Icon name="compare" :size="17" style="color: var(--brand-2)" />
          <h3>版本对比</h3>
          <span class="grow" />
          <button class="btn btn-sm btn-icon btn-ghost" title="关闭" @click="emit('close')"><Icon name="close" :size="16" /></button>
        </div>
        <div class="modal-body">
          <div class="cmp-pick">
            <label class="field">
              <span>基准版本 A</span>
              <select v-model.number="verA" class="select">
                <option v-for="v in asc" :key="v.version" :value="v.version">v{{ v.version }} · {{ v.note || '未命名' }}</option>
              </select>
            </label>
            <button class="btn btn-sm btn-icon cmp-swap" title="交换 A / B" @click="swap"><Icon name="compare" :size="16" /></button>
            <label class="field">
              <span>对比版本 B</span>
              <select v-model.number="verB" class="select">
                <option v-for="v in asc" :key="v.version" :value="v.version">v{{ v.version }} · {{ v.note || '未命名' }}</option>
              </select>
            </label>
          </div>

          <div v-if="loading" class="cmp-state"><span class="pulse-dot" /> 正在对比…</div>
          <div v-else-if="err" class="cmp-state err"><Icon name="warn" :size="18" /> {{ err }}</div>
          <template v-else-if="data">
            <div class="cmp-heads">
              <div class="cmp-ver">
                <b>v{{ data.a.version }}</b>
                <span class="muted ellipsis">{{ data.a.note || '未命名' }}</span>
                <span class="muted">{{ fmtTime(data.a.created_at) }}</span>
              </div>
              <div class="cmp-ver b">
                <b>v{{ data.b.version }}</b>
                <span class="muted ellipsis">{{ data.b.note || '未命名' }}</span>
                <span class="muted">{{ fmtTime(data.b.created_at) }}</span>
              </div>
            </div>

            <div class="cmp-table-wrap">
              <table class="cmp-table">
                <thead>
                  <tr><th>指标</th><th>A · v{{ data.a.version }}</th><th>B · v{{ data.b.version }}</th><th>变化</th></tr>
                </thead>
                <tbody>
                  <tr v-for="r in data.rows" :key="r.key" :class="{ ch: r.changed }">
                    <td class="lab">{{ r.label }}<small v-if="r.unit"> · {{ r.unit }}</small></td>
                    <td class="tnum mono">{{ r.a === null || r.a === undefined ? '—' : fmtNum(Number(r.a), 2) }}</td>
                    <td class="tnum mono">{{ r.b === null || r.b === undefined ? '—' : fmtNum(Number(r.b), 2) }}</td>
                    <td class="tnum mono delta">
                      <template v-if="r.changed">
                        <span class="badge badge-brand">{{ cellDiff(r) || '变化' }}</span>
                        <em v-if="pctText(r)">{{ pctText(r) }}</em>
                      </template>
                      <span v-else class="muted">不变</span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>

            <!-- 圆柱 / 孔特征变化 -->
            <div class="cmp-sec">
              <div class="sec-title"><Icon name="target" :size="15" /> 孔 / 圆柱特征变化
                <span class="muted tnum" style="font-weight: 400">（A {{ data.cyl.count_a }} 个 → B {{ data.cyl.count_b }} 个）</span>
              </div>
              <div v-if="!data.cyl.added.length && !data.cyl.removed.length && !data.cyl.qty.length" class="cmp-state small">孔位与圆柱特征没有变化。</div>
              <div v-else class="cyl-list">
                <span v-for="(c, i) in data.cyl.added" :key="'a' + i" class="badge badge-ok cyl-badge"><Icon name="plus" :size="12" /> 新增 {{ c.text }}<template v-if="c.count && c.count > 1"> ×{{ c.count }}</template></span>
                <span v-for="(c, i) in data.cyl.removed" :key="'r' + i" class="badge badge-err cyl-badge"><Icon name="close" :size="12" /> 移除 {{ c.text }}<template v-if="c.count && c.count > 1"> ×{{ c.count }}</template></span>
                <span v-for="(c, i) in data.cyl.qty" :key="'q' + i" class="badge badge-warn cyl-badge"><Icon name="refresh" :size="12" /> {{ c.label }}：{{ c.a }} → {{ c.b }}</span>
              </div>
            </div>

            <!-- 脚本 diff -->
            <div class="cmp-sec">
              <div class="sec-title">
                <Icon name="code" :size="15" /> 脚本差异
                <span v-if="data.code_changed" class="muted tnum" style="font-weight: 400">
                  <span style="color: var(--ok)">+{{ diffCount.add }}</span> / <span style="color: var(--err)">-{{ diffCount.del }}</span> 行
                </span>
                <span class="grow" />
                <button v-if="data.code_changed" class="btn btn-sm btn-ghost" @click="showDiff = !showDiff">
                  {{ showDiff ? '收起' : '展开' }}
                </button>
              </div>
              <div v-if="!data.code_changed" class="cmp-state small">两个版本的脚本代码完全一致（仅参数或元数据不同）。</div>
              <template v-else-if="showDiff">
                <div class="diff">
                  <div v-for="(ln, i) in data.diff" :key="i" :class="lineCls(ln)">{{ ln || ' ' }}</div>
                </div>
                <p v-if="data.diff_truncated" class="muted" style="font-size: 12px; margin-top: 6px">差异过长，仅显示前 600 行。</p>
              </template>
            </div>
          </template>
          <div v-else class="cmp-state">暂无可对比的版本。</div>
        </div>
        <div class="modal-foot">
          <button class="btn" @click="emit('close')">关闭</button>
        </div>
      </div>
    </div>
  </teleport>
</template>

<style scoped>
.cmp-pick { display: flex; align-items: flex-end; gap: 8px; margin-bottom: 12px; }
.cmp-pick .field { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: var(--text-2); }
.cmp-swap { flex-shrink: 0; height: 38px; width: 38px; }
.cmp-state { display: flex; align-items: center; justify-content: center; gap: 8px; padding: 26px 12px; color: var(--text-3); font-size: 13px; text-align: center; }
.cmp-state.small { padding: 10px 8px; justify-content: flex-start; font-size: 12.5px; }
.cmp-state.err { color: var(--err); }
.cmp-heads { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-bottom: 10px; }
.cmp-ver { display: flex; flex-direction: column; gap: 1px; padding: 8px 10px; border-radius: 11px; border: 1px solid var(--border); background: rgba(148, 163, 184, 0.05); font-size: 12px; min-width: 0; }
.cmp-ver b { font-size: 14px; color: var(--text); }
.cmp-ver.b { border-color: var(--brand-line); background: var(--brand-soft); }
.cmp-ver.b b { color: var(--brand-2); }
.cmp-table-wrap { border: 1px solid var(--border); border-radius: 12px; overflow: auto; }
.cmp-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.cmp-table th { text-align: left; padding: 8px 10px; font-size: 12px; color: var(--text-3); font-weight: 600; border-bottom: 1px solid var(--border); background: rgba(148, 163, 184, 0.06); white-space: nowrap; }
.cmp-table td { padding: 7px 10px; border-bottom: 1px solid var(--border); white-space: nowrap; }
.cmp-table tr:last-child td { border-bottom: 0; }
.cmp-table tr.ch td { background: rgba(109, 124, 255, 0.07); }
.cmp-table td.lab { font-weight: 600; }
.cmp-table td.lab small { color: var(--text-3); font-weight: 400; }
.cmp-table td.delta em { font-style: normal; color: var(--text-3); font-size: 11.5px; margin-left: 5px; }
.cmp-sec { margin-top: 14px; }
.sec-title { display: flex; align-items: center; gap: 6px; font-weight: 650; font-size: 13.5px; margin-bottom: 7px; }
.sec-title > svg { color: var(--brand-2); }
.cyl-list { display: flex; flex-wrap: wrap; gap: 6px; }
.cyl-badge { height: 26px; font-size: 12px; }
@media (max-width: 640px) {
  .cmp-pick { flex-wrap: wrap; }
  .cmp-heads { grid-template-columns: 1fr; }
}
</style>
