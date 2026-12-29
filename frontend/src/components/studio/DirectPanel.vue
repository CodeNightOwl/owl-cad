<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { api, fmtNum } from '../../api'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import { useStudio, errText } from './ctx'
import { OP_DEFS, OP_GROUPS, collectParams, defaultForm, findOp, visibleFields, type OpDef, type OpField } from './ops'

const props = defineProps<{ initialOp?: string }>()
const ctx = useStudio()

const op = ref(props.initialOp || 'fillet')
const form = reactive<Record<string, string>>({})
const usePick = ref(true)
const note = ref('')
const busy = ref('')
const resultInfo = ref('')

const EDGE_OPS = ['fillet', 'chamfer', 'move_edge', 'offset_edge', 'variable_fillet', 'sheet_flange']
// 面倒圆需要依次拾取两个相邻的面：记录两个拾取点
const twoPts = ref<number[][]>([])

const def = computed(() => findOp(op.value))
const pick = computed(() => ctx.pick.value)
const grouped = computed(() => OP_GROUPS.map((g) => ({ name: g, ops: OP_DEFS.filter((o) => o.group === g) })))

/** 当前操作是否支持按拾取的元素类型驱动 */
function pickSupports(d: OpDef, p: typeof pick.value): boolean {
  if (!p || !d.pickOn || !d.pickOn.length) return false
  if (p.kind === 'edge') return d.pickOn.includes('edge')
  const isPlane = p.meta?.t === 'plane'
  if (isPlane && d.pickOn.includes('plane')) return true
  if (!d.pickOn.includes('face')) return false
  if (EDGE_OPS.includes(d.value)) return Array.isArray(p.meta?.edge_center)
  return true
}

const pickCapable = computed(() => pickSupports(def.value, pick.value))
const usePickNow = computed(() => pickCapable.value && usePick.value)

function setXYZ(base: Record<string, string>, c: number[]) {
  base.x = String(Number(fmtNum(c[0], 2)))
  base.y = String(Number(fmtNum(c[1], 2)))
  base.z = String(Number(fmtNum(c[2], 2)))
}

function resetForm() {
  const d = findOp(op.value)
  for (const k of Object.keys(form)) delete form[k]
  const base = defaultForm(d)
  // 拾取模式下用拾取点预填坐标/方向
  const p = pick.value
  if (p && usePickNow.value) {
    if (['push_pull', 'boolean_box', 'boolean_cylinder', 'boolean_cone', 'draft', 'replace_face', 'hole', 'offset_region', 'rotate_face', 'delete_blend', 'resize_blend', 'delete_face', 'pattern_face', 'move_face', 'copy_face', 'move_edge', 'offset_edge', 'variable_fillet', 'sheet_flange'].includes(op.value)) {
      const c = pickCenter()
      setXYZ(base, c)
    }
    if (op.value === 'blend_faces') {
      const [p1, p2] = twoPts.value
      if (p1) { base.x1 = String(Number(fmtNum(p1[0], 2))); base.y1 = String(Number(fmtNum(p1[1], 2))); base.z1 = String(Number(fmtNum(p1[2], 2))) }
      if (p2) { base.x2 = String(Number(fmtNum(p2[0], 2))); base.y2 = String(Number(fmtNum(p2[1], 2))); base.z2 = String(Number(fmtNum(p2[2], 2))) }
    }
    if (EDGE_OPS.includes(op.value)) {
      // 按拾取边（或点面时附带的最近边）的长度给出安全的默认倒圆半径 / 倒角距离
      const len = Number(p.meta?.edge_len) || 0
      const key = op.value === 'fillet' ? 'radius' : 'length'
      if (len > 0) base[key] = String(Math.max(0.1, Math.min(2, Math.floor(len * 0.25 * 100) / 100)))
    }
    const nrm = Array.isArray(p.meta?.nrm) ? (p.meta?.nrm as number[]).map((x) => Number(x) || 0) : null
    if (op.value === 'hole' && p.kind === 'face' && nrm) {
      // 打孔轴向默认取拾取平面法向的主轴
      const n = nrm.map((x) => Math.abs(x))
      base.axis = ['x', 'y', 'z'][n.indexOf(Math.max(n[0], n[1], n[2]))]
    }
    if (op.value === 'replace_face' && nrm) {
      // 方向轴取拾取面法向的主轴，目标位置预填拾取点在该轴上的坐标
      const n = nrm.map((x) => Math.abs(x))
      const ai = n.indexOf(Math.max(n[0], n[1], n[2]))
      base.axis = ['x', 'y', 'z'][ai]
      base.offset = String(Number(fmtNum(pickCenter()[ai], 2)))
    }
    if (op.value === 'rotate_face' && nrm) {
      // 旋转轴默认取与拾取面主法向垂直的水平轴：顶/底面(z)→y，侧面(y)→x，侧面(x)→y
      const n = nrm.map((x) => Math.abs(x))
      const ai = n.indexOf(Math.max(n[0], n[1], n[2]))
      base.axis = ['y', 'x', 'y'][ai]
    }
    if (op.value === 'shell' && p.kind === 'face') base.opening = 'pick'
    if (op.value === 'draft') base.selector = 'pick'
  }
  Object.assign(form, base)
}

resetForm()
watch(() => props.initialOp, (v) => {
  if (v && OP_DEFS.some((o) => o.value === v)) {
    op.value = v
  }
})
watch(op, () => {
  resultInfo.value = ''
  twoPts.value = []
  resetForm()
})
watch(() => ctx.pick.value, (p: any) => {
  if (op.value === 'blend_faces' && p && p.kind === 'face' && Array.isArray(p.center)) {
    const c = [Number(p.center[0]) || 0, Number(p.center[1]) || 0, Number(p.center[2]) || 0]
    const arr = twoPts.value
    const last = arr[arr.length - 1]
    const same = !!last && Math.hypot(last[0] - c[0], last[1] - c[1], last[2] - c[2]) < 0.05
    if (!same) {
      if (arr.length >= 2) arr.splice(0, arr.length, arr[1], c)
      else arr.push(c)
    }
  }
  resetForm()
}, { deep: true })
watch(usePick, () => resetForm())

const fields = computed<OpField[]>(() => {
  const d = def.value
  let list = visibleFields(d, form)
  if (usePickNow.value) {
    if (EDGE_OPS.includes(op.value)) list = list.filter((f) => f.key !== 'selector')
    else if (op.value === 'hole') list = list.filter((f) => !['x', 'y', 'z'].includes(f.key))
    else if (op.value === 'draft') list = list.filter((f) => !['selector', 'x', 'y', 'z'].includes(f.key))
    else if (op.value === 'replace_face') list = list.filter((f) => !['x', 'y', 'z', 'axis'].includes(f.key))
    else if (op.value === 'rotate_face') list = list.filter((f) => !['x', 'y', 'z', 'axis'].includes(f.key))
    else if (op.value === 'blend_faces') list = list.filter((f) => !['x1', 'y1', 'z1', 'x2', 'y2', 'z2'].includes(f.key))
    else if (['delete_blend', 'offset_region', 'delete_face', 'pattern_face', 'move_face', 'copy_face', 'move_edge', 'offset_edge', 'variable_fillet', 'sheet_flange'].includes(op.value)) list = list.filter((f) => !['x', 'y', 'z'].includes(f.key))
    else if (op.value === 'resize_blend') {
      // 圆角面只显示半径，倒角面只显示倒角距离
      const isCyl = pick.value?.meta?.t === 'cylinder'
      list = list.filter((f) => {
        if (['x', 'y', 'z'].includes(f.key)) return false
        if (isCyl) return f.key === 'r'
        return f.key === 'length' || f.key === 'length2'
      })
    }
    else if (['mirror', 'split', 'trim'].includes(op.value)) list = list.filter((f) => !['plane', 'offset'].includes(f.key))
    else if (op.value === 'shell') list = list.filter((f) => f.key !== 'opening')
  }
  return list
})

function pickCenter(): [number, number, number] {
  const p = pick.value
  if (!p) return [0, 0, 0]
  const ec = p.meta?.edge_center
  if (EDGE_OPS.includes(op.value) && Array.isArray(ec) && ec.length >= 3) {
    return [Number(ec[0]), Number(ec[1]), Number(ec[2])]
  }
  return p.center
}

function pickSummary(): string {
  const p = pick.value
  if (!p) return ''
  const tags = (p.tags || []).join(' / ')
  const c = p.kind === 'edge' ? pickCenter() : p.center
  return `${p.kind === 'edge' ? '边' : '面'} · ${p.type}${tags ? ' · ' + tags : ''} @ (${fmtNum(c[0], 1)}, ${fmtNum(c[1], 1)}, ${fmtNum(c[2], 1)})`
}

async function run(preview: boolean) {
  if (busy.value) return
  const d = def.value
  busy.value = preview ? 'preview' : 'apply'
  resultInfo.value = ''
  try {
    const base = collectParams(d, form)
    let r: any
    if (usePickNow.value && pick.value) {
      const p = pick.value
      const params: Record<string, unknown> = { ...base }
      if (op.value === 'blend_faces') {
        if (twoPts.value.length < 2) {
          const m = `面倒圆需要依次拾取两个相邻的面（当前 ${twoPts.value.length}/2）`
          resultInfo.value = m
          toast(m, 'error', 4000)
          return
        }
        const [p1, p2] = twoPts.value
        params.x1 = p1[0]; params.y1 = p1[1]; params.z1 = p1[2]
        params.x2 = p2[0]; params.y2 = p2[1]; params.z2 = p2[2]
      }
      r = await api.post<any>(`/api/projects/${ctx.pid.value}/pick-op`, {
        kind: op.value,
        pick: { type: p.kind, center: pickCenter(), meta: p.meta || {} },
        params,
        after_line: null,
        note: note.value.trim(),
        preview,
      })
    } else {
      r = await api.post<any>(`/api/projects/${ctx.pid.value}/direct-op`, {
        op: op.value,
        params: base,
        note: note.value.trim(),
        preview,
      })
    }
    if (preview) {
      ctx.preview({
        preview: r.preview, code: r.code, source: 'direct', title: `${d.label} 预览`,
        note: note.value.trim() || (usePickNow.value ? `拾取编辑：${d.label}` : `直接编辑：${d.label}`),
      })
    } else {
      toast(r.reply || '已应用', 'ok')
      ctx.applied(r)
    }
  } catch (e) {
    const msg = errText(e, '操作失败')
    resultInfo.value = msg
    toast(msg, 'error', 5000)
  } finally {
    busy.value = ''
  }
}
</script>

<template>
  <div class="dp">
    <div class="st-sec">
      <h4><Icon name="wrench" :size="15" />直接编辑操作</h4>
      <div class="st-form">
        <div class="st-field">
          <label>操作类型</label>
          <select v-model="op" class="select">
            <optgroup v-for="g in grouped" :key="g.name" :label="g.name">
              <option v-for="o in g.ops" :key="o.value" :value="o.value">{{ o.label }}</option>
            </optgroup>
          </select>
        </div>
        <div v-for="fld in fields" :key="fld.key" class="st-field" :class="{ wide: fld.type === 'select' && fields.length <= 2 }">
          <label>{{ fld.label }}</label>
          <select v-if="fld.type === 'select'" v-model="form[fld.key]" class="select">
            <option v-for="op2 in fld.options" :key="op2.value" :value="op2.value">{{ op2.label }}</option>
          </select>
          <input v-else v-model="form[fld.key]" class="input" type="number" step="any" :placeholder="fld.hint" :title="fld.hint" />
        </div>
      </div>

      <div v-if="pick" class="dp-pick" :class="{ on: usePickNow }">
        <Icon :name="pick.kind === 'edge' ? 'edges' : 'target'" :size="15" />
        <div class="dp-pick-txt">
          <b>当前拾取</b>
          <span class="mono ellipsis" :title="pickSummary()">{{ pickSummary() }}</span>
        </div>
        <label v-if="pickCapable" class="dp-switch">
          <input v-model="usePick" type="checkbox" />按拾取位置操作
        </label>
        <span v-else class="st-pill">该操作不使用拾取</span>
      </div>
      <div v-else class="dp-pick">
        <Icon name="target" :size="15" />
        <span class="dim">尚未拾取面/边：可在主 3D 视图里点击选中面或边，或直接在参数里填写坐标。</span>
      </div>
      <div v-if="op === 'blend_faces' && usePickNow" class="dp-pick" :class="{ on: twoPts.length >= 2 }">
        <Icon name="target" :size="15" />
        <div class="dp-pick-txt">
          <b>面倒圆拾取（依次点击两个相邻的面）</b>
          <span class="mono ellipsis">{{ twoPts.length ? twoPts.map((c, i) => `面${i + 1} @ (${fmtNum(c[0], 1)}, ${fmtNum(c[1], 1)}, ${fmtNum(c[2], 1)})`).join(' → ') : '尚未拾取' }}</span>
        </div>
        <span class="st-pill" :class="{ ok: twoPts.length >= 2 }">{{ twoPts.length }}/2</span>
        <button class="btn btn-sm btn-icon" title="清空已拾取的面并重新选择" @click="twoPts = []; resetForm()"><Icon name="refresh" :size="13" /></button>
      </div>

      <div class="st-actions">
        <button class="btn btn-primary" :disabled="!!busy" @click="run(true)">
          <Icon :name="busy === 'preview' ? 'refresh' : 'eye'" :size="14" :class="{ spin: busy === 'preview' }" />预览
        </button>
        <button class="btn" :disabled="!!busy" @click="run(false)">
          <Icon :name="busy === 'apply' ? 'refresh' : 'check'" :size="14" :class="{ spin: busy === 'apply' }" />直接应用为新版本
        </button>
      </div>
      <div class="st-field dp-note">
        <label>版本说明（可选）</label>
        <input v-model="note" class="input" placeholder="留空使用默认说明，例如：顶部倒圆 R2" />
      </div>
      <p class="st-note">{{ def.hint }}。操作会以代码片段形式追加到当前脚本末尾，生成一个新的版本，原版本保持在版本历史中可随时对比/回退。</p>
      <div v-if="resultInfo" class="st-err">{{ resultInfo }}</div>
    </div>
  </div>
</template>

<style scoped>
.dp-pick {
  display: flex; align-items: center; gap: 9px; margin-top: 12px; padding: 9px 11px;
  border: 1px solid var(--border); border-radius: 11px; background: rgba(148, 163, 184, 0.05);
  font-size: 12.5px; color: var(--text-2); flex-wrap: wrap;
}
.dp-pick :deep(svg) { color: var(--text-3); flex-shrink: 0; }
.dp-pick.on { border-color: var(--brand-line); background: var(--brand-soft); }
.dp-pick.on :deep(svg) { color: var(--brand-2); }
.dp-pick-txt { display: flex; flex-direction: column; gap: 1px; min-width: 0; flex: 1 1 160px; }
.dp-pick-txt b { font-size: 12px; color: var(--text); }
.dp-pick-txt span { font-size: 12px; }
.dp-switch { display: inline-flex; align-items: center; gap: 5px; font-size: 12px; color: var(--text); cursor: pointer; white-space: nowrap; }
.dp-note { margin-top: 12px; }
</style>
