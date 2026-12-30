<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { api, fmtNum } from '../../api'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import { useStudio, errText } from './ctx'
import { OP_DEFS, OP_GROUPS, collectParams, defaultForm, findOp, visibleFields, groupLabel, type OpDef, type OpField } from './ops'
import { tr } from '../../i18n'

const props = defineProps<{ initialOp?: string }>()
const ctx = useStudio()

const op = ref(props.initialOp || 'fillet')
const form = reactive<Record<string, string>>({})
const usePick = ref(true)
const note = ref('')
const busy = ref('')
const resultInfo = ref('')

const EDGE_OPS = ['fillet', 'chamfer', 'move_edge', 'offset_edge', 'variable_fillet', 'sheet_flange']
// 需要两次拾取的操作：面倒圆（两相邻面）/ 面间放样（两平面截面）/ 沿边扫掠（平面截面 + 路径边）
const MULTI_OPS = ['blend_faces', 'loft_faces', 'sweep_along']
interface PickPt { kind: 'face' | 'edge'; center: number[] }
const multiPts = ref<PickPt[]>([])

function multiFaces(): number[][] {
  return multiPts.value.filter((x) => x.kind === 'face').map((x) => x.center)
}
function multiRoles(): { face: number[] | null; edge: number[] | null } {
  const pf = multiPts.value.find((x) => x.kind === 'face')
  const pe = multiPts.value.find((x) => x.kind === 'edge')
  return { face: pf ? pf.center : null, edge: pe ? pe.center : null }
}
function fillMulti(base: Record<string, string>) {
  const put = (n: number, c: number[] | null | undefined) => {
    if (!c) return
    base[`x${n}`] = String(Number(fmtNum(c[0], 2)))
    base[`y${n}`] = String(Number(fmtNum(c[1], 2)))
    base[`z${n}`] = String(Number(fmtNum(c[2], 2)))
  }
  if (op.value === 'sweep_along') {
    const { face, edge } = multiRoles()
    put(1, face)
    put(2, edge)
  } else {
    const fs = multiFaces()
    put(1, fs[0])
    put(2, fs[1])
  }
}
const multiReady = computed(() => {
  if (op.value === 'sweep_along') {
    const { face, edge } = multiRoles()
    return !!face && !!edge
  }
  return multiFaces().length >= 2
})
const multiCount = computed(() => {
  if (op.value === 'sweep_along') {
    if (multiReady.value) return 2
    return multiPts.value.length ? 1 : 0
  }
  return Math.min(2, multiFaces().length)
})
const multiTitle = computed(() => {
  if (op.value === 'sweep_along') return tr('沿边扫掠拾取（先点平面作为截面，再点边作为路径）', 'Sweep along edge pick (click a plane as the section, then an edge as the path)')
  if (op.value === 'loft_faces') return tr('面间放样拾取（依次点击两个平面截面）', 'Loft pick (click two planar sections in turn)')
  return tr('面倒圆拾取（依次点击两个相邻的面）', 'Blend faces pick (click two adjacent faces in turn)')
})
function fmtPt(c: number[]) {
  return `(${fmtNum(c[0], 1)}, ${fmtNum(c[1], 1)}, ${fmtNum(c[2], 1)})`
}
const multiText = computed(() => {
  const pts = multiPts.value
  if (!pts.length) return tr('尚未拾取', 'Nothing picked yet')
  if (op.value === 'sweep_along') {
    const { face, edge } = multiRoles()
    const f = face ? fmtPt(face) : tr('未拾取', 'not picked')
    const e = edge ? fmtPt(edge) : tr('未拾取', 'not picked')
    return tr(`截面（面）: ${f} → 路径（边）: ${e}`, `Section (face): ${f} → Path (edge): ${e}`)
  }
  return multiFaces().map((c, i) => tr(`截面${i + 1} @ ${fmtPt(c)}`, `Section ${i + 1} @ ${fmtPt(c)}`)).join(' → ')
})

const def = computed(() => findOp(op.value))
const pick = computed(() => ctx.pick.value)
const grouped = computed(() => OP_GROUPS.map((g) => ({ name: groupLabel(g), ops: OP_DEFS.filter((o) => o.group === g) })))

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
    if (['push_pull', 'boolean_box', 'boolean_cylinder', 'boolean_cone', 'draft', 'replace_face', 'hole', 'offset_region', 'rotate_face', 'delete_blend', 'resize_blend', 'delete_face', 'pattern_face', 'move_face', 'copy_face', 'thicken_face', 'move_edge', 'offset_edge', 'variable_fillet', 'sheet_flange'].includes(op.value)) {
      const c = pickCenter()
      setXYZ(base, c)
    }
    if (MULTI_OPS.includes(op.value)) fillMulti(base)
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
  multiPts.value = []
  resetForm()
})
watch(() => ctx.pick.value, (p: any) => {
  if (MULTI_OPS.includes(op.value) && p && Array.isArray(p.center)) {
    const k: 'face' | 'edge' = p.kind === 'edge' ? 'edge' : 'face'
    const c = [Number(p.center[0]) || 0, Number(p.center[1]) || 0, Number(p.center[2]) || 0]
    if (op.value === 'sweep_along') {
      // 截面（面）与路径（边）各占一个角色，重复拾取同一角色则替换
      const idx = multiPts.value.findIndex((x) => x.kind === k)
      const pt: PickPt = { kind: k, center: c }
      if (idx >= 0) multiPts.value.splice(idx, 1, pt)
      else multiPts.value.push(pt)
    } else if (k === 'face') {
      const arr = multiFaces()
      const last = arr[arr.length - 1]
      const same = !!last && Math.hypot(last[0] - c[0], last[1] - c[1], last[2] - c[2]) < 0.05
      if (!same) {
        const next = arr.length >= 2 ? [arr[1], c] : [...arr, c]
        multiPts.value = next.map((cc) => ({ kind: 'face' as const, center: cc }))
      }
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
    else if (MULTI_OPS.includes(op.value)) list = list.filter((f) => !['x1', 'y1', 'z1', 'x2', 'y2', 'z2'].includes(f.key))
    else if (['delete_blend', 'offset_region', 'delete_face', 'pattern_face', 'move_face', 'copy_face', 'thicken_face', 'move_edge', 'offset_edge', 'variable_fillet', 'sheet_flange'].includes(op.value)) list = list.filter((f) => !['x', 'y', 'z'].includes(f.key))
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
  const kind = p.kind === 'edge' ? tr('边', 'Edge') : tr('面', 'Face')
  return `${kind} · ${p.type}${tags ? ' · ' + tags : ''} @ (${fmtNum(c[0], 1)}, ${fmtNum(c[1], 1)}, ${fmtNum(c[2], 1)})`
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
      if (MULTI_OPS.includes(op.value)) {
        if (!multiReady.value) {
          let m = ''
          if (op.value === 'sweep_along') {
            const { face, edge } = multiRoles()
            m = tr(
              `沿边扫掠需要先拾取一个平面作为截面、再拾取一条边作为路径（${face ? '截面✓' : '截面✗'}，${edge ? '路径✓' : '路径✗'}）`,
              `Sweep along edge requires picking a plane as the section, then an edge as the path (${face ? 'section✓' : 'section✗'}, ${edge ? 'path✓' : 'path✗'})`,
            )
          } else {
            const nm = op.value === 'loft_faces' ? tr('面间放样', 'Loft between faces') : tr('面倒圆', 'Blend faces')
            const req = op.value === 'loft_faces' ? tr('平面截面', 'planar sections') : tr('相邻的面', 'adjacent faces')
            const cur = multiFaces().length
            m = tr(`${nm}需要依次拾取两个${req}（当前 ${cur}/2）`, `${nm} requires picking two ${req} in turn (currently ${cur}/2)`)
          }
          resultInfo.value = m
          toast(m, 'error', 4000)
          return
        }
        const put = (n: number, c: number[]) => {
          params[`x${n}`] = c[0]; params[`y${n}`] = c[1]; params[`z${n}`] = c[2]
        }
        if (op.value === 'sweep_along') {
          const { face, edge } = multiRoles()
          put(1, face as number[])
          put(2, edge as number[])
        } else {
          const fs = multiFaces()
          put(1, fs[0])
          put(2, fs[1])
        }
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
        preview: r.preview, code: r.code, source: 'direct', title: tr(`${d.label} 预览`, `${d.label} Preview`),
        note: note.value.trim() || (usePickNow.value ? tr(`拾取编辑：${d.label}`, `Pick edit: ${d.label}`) : tr(`直接编辑：${d.label}`, `Direct edit: ${d.label}`)),
      })
    } else {
      toast(r.reply || tr('已应用', 'Applied'), 'ok')
      ctx.applied(r)
    }
  } catch (e) {
    const msg = errText(e, tr('操作失败', 'Operation failed'))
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
      <h4><Icon name="wrench" :size="15" />{{ tr('直接编辑操作', 'Direct edit operations') }}</h4>
      <div class="st-form">
        <div class="st-field">
          <label>{{ tr('操作类型', 'Operation type') }}</label>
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
          <b>{{ tr('当前拾取', 'Current pick') }}</b>
          <span class="mono ellipsis" :title="pickSummary()">{{ pickSummary() }}</span>
        </div>
        <label v-if="pickCapable" class="dp-switch">
          <input v-model="usePick" type="checkbox" />{{ tr('按拾取位置操作', 'Apply at picked position') }}
        </label>
        <span v-else class="st-pill">{{ tr('该操作不使用拾取', 'This operation does not use picking') }}</span>
      </div>
      <div v-else class="dp-pick">
        <Icon name="target" :size="15" />
        <span class="dim">{{ tr('尚未拾取面/边：可在主 3D 视图里点击选中面或边，或直接在参数里填写坐标。', 'No face/edge picked yet: click a face or edge in the main 3D view, or enter coordinates directly in the parameters.') }}</span>
      </div>
      <div v-if="MULTI_OPS.includes(op) && usePickNow" class="dp-pick" :class="{ on: multiReady }">
        <Icon name="target" :size="15" />
        <div class="dp-pick-txt">
          <b>{{ multiTitle }}</b>
          <span class="mono ellipsis">{{ multiText }}</span>
        </div>
        <span class="st-pill" :class="{ ok: multiReady }">{{ multiCount }}/2</span>
        <button class="btn btn-sm btn-icon" :title="tr('清空已拾取的元素并重新选择', 'Clear picked elements and select again')" @click="multiPts = []; resetForm()"><Icon name="refresh" :size="13" /></button>
      </div>

      <div class="st-actions">
        <button class="btn btn-primary" :disabled="!!busy" @click="run(true)">
          <Icon :name="busy === 'preview' ? 'refresh' : 'eye'" :size="14" :class="{ spin: busy === 'preview' }" />{{ tr('预览', 'Preview') }}
        </button>
        <button class="btn" :disabled="!!busy" @click="run(false)">
          <Icon :name="busy === 'apply' ? 'refresh' : 'check'" :size="14" :class="{ spin: busy === 'apply' }" />{{ tr('直接应用为新版本', 'Apply as new version') }}
        </button>
      </div>
      <div class="st-field dp-note">
        <label>{{ tr('版本说明（可选）', 'Version note (optional)') }}</label>
        <input v-model="note" class="input" :placeholder="tr('留空使用默认说明，例如：顶部倒圆 R2', 'Leave blank for default note, e.g. top fillet R2')" />
      </div>
      <p class="st-note">{{ def.hint }}{{ tr('。操作会以代码片段形式追加到当前脚本末尾，生成一个新的版本，原版本保持在版本历史中可随时对比/回退。', '. The operation is appended to the end of the current script as a code snippet to create a new version; the original version stays in version history for comparison or rollback at any time.') }}</p>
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
