<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api, ApiError, type FeatureTree, type FeatureTreeNode, type TreePick, type VersionTreeResp } from '../api'
import { tr } from '../i18n'
import Icon from './Icon.vue'

const props = defineProps<{ pid: string; version: number }>()
const emit = defineEmits<{ select: [p: TreePick | null]; collapse: [] }>()

const loading = ref(true)
const err = ref('')
const tree = ref<FeatureTree | null>(null)
const cached = ref(true)
const hintErr = ref('')
const overrides = reactive<Record<string, boolean>>({})
const forceCollapse = ref(false)
const selectedKey = ref<string | null>(null)
let seq = 0

interface Row {
  id: string
  depth: number
  node: FeatureTreeNode
  role: 'base' | 'feat' | 'plain'
  hasKids: boolean
  tool: boolean
}

async function load(manual = false) {
  const my = ++seq
  loading.value = true
  err.value = ''
  hintErr.value = ''
  selectedKey.value = null
  emit('select', null)
  for (const k of Object.keys(overrides)) delete overrides[k]
  forceCollapse.value = false
  if (!props.version) {
    loading.value = false
    tree.value = null
    return
  }
  try {
    const res = await api.get<VersionTreeResp>(`/api/projects/${props.pid}/versions/${props.version}/tree`)
    if (my !== seq) return
    tree.value = res.tree || null
    cached.value = res.cached !== false
    hintErr.value = res.error || ''
    if (manual && res.tree) cached.value = true
  } catch (e: any) {
    if (my !== seq) return
    tree.value = null
    err.value = e instanceof ApiError ? e.message : tr('加载特征树失败', 'Failed to load feature tree')
  } finally {
    if (my === seq) loading.value = false
  }
}

onMounted(() => load())
watch(() => [props.pid, props.version], () => load())

function defaultOpen(row: Row): boolean {
  if (forceCollapse.value) return false
  const k = row.node.k
  if (k === 'fn' || k === 'asm' || k === 'op') return row.depth < 2
  return false
}
function isOpen(row: Row): boolean {
  if (row.id in overrides) return overrides[row.id]
  return defaultOpen(row)
}
function toggle(row: Row) {
  overrides[row.id] = !isOpen(row)
}
function expandAll() {
  for (const k of Object.keys(overrides)) delete overrides[k]
  forceCollapse.value = false
}
function collapseAll() {
  for (const k of Object.keys(overrides)) delete overrides[k]
  forceCollapse.value = true
}

const rows = computed<Row[]>(() => {
  const out: Row[] = []
  const root = tree.value?.root
  if (root) walk(root, 0, '0', 'plain', false, out)
  return out
})

function walk(n: FeatureTreeNode, depth: number, id: string, role: Row['role'], toolCtx: boolean, out: Row[]) {
  if (n.k === 'chain') {
    ;(n.children || []).forEach((c, i) => walk(c, depth, `${id}.${i}`, i === 0 ? 'base' : 'feat', false, out))
    return
  }
  const isCut = n.k === 'feat' && n.op === '-'
  const tool = n.hlm === 'tool' || isCut || (toolCtx && n.k !== 'feat')
  const hasKids = !!(n.children && n.children.length)
  const row: Row = { id, depth, node: n, role, hasKids, tool }
  out.push(row)
  if (hasKids && isOpen(row)) {
    ;(n.children || []).forEach((c, i) => walk(c, depth + 1, `${id}.${i}`, 'plain', isCut || toolCtx, out))
  }
}

function opKey(op?: string): string {
  if (op === '+') return 'add'
  if (op === '-') return 'cut'
  if (op === '~') return 'mod'
  if (op === '&') return 'inter'
  return 'plain'
}
function opGlyph(op?: string): string {
  if (op === '-') return '−'
  if (op === '&') return '∩'
  return op || '·'
}
function opName(op?: string): string {
  if (op === '+') return tr('加料', 'Add')
  if (op === '-') return tr('切除', 'Cut')
  if (op === '~') return tr('修饰', 'Modify')
  if (op === '&') return tr('相交', 'Intersect')
  return ''
}
function iconOf(r: Row): string {
  const k = r.node.k
  if (k === 'asm') return 'package'
  if (k === 'fn') return 'box'
  if (k === 'leaf') {
    if (r.role === 'base') return 'cube'
    const fn = r.node.fn || ''
    if (/hole|cutout|slot|port|jack|window|door|grille|slots|cutter/i.test(fn)) return 'target'
    if (/cyl|boss|standoff|spacer|washer|boss_post/i.test(fn)) return 'bolt'
    if (/circle|round|arc/i.test(fn)) return 'target'
    return 'box'
  }
  return 'layers'
}
function rowLabel(r: Row): string {
  const n = r.node
  if (n.k === 'feat' && n.op === '~') return n.label || tr('修饰', 'Modify')
  if (n.label) return n.label
  if (n.fn) return n.fn
  return tr('特征', 'Feature')
}
function rowSub(r: Row): string {
  const n = r.node
  const s = (n.sub || '').trim()
  if (n.k === 'fn') return s || (n.doc || '').trim()
  return s
}
function rowTitle(r: Row): string {
  const n = r.node
  const parts: string[] = []
  if (n.doc) parts.push(n.doc)
  if (n.fn) parts.push(tr('函数：', 'Function: ') + n.fn)
  if (n.line) parts.push(tr('脚本第 ' + n.line + ' 行', 'Script line ' + n.line))
  const sids = subtreeSids(n)
  if (sids.length) {
    const hasKids = !!(n.children && n.children.length)
    if (n.sid != null) parts.push(hasKids ? tr('点击高亮该特征及其全部子级', 'Click to highlight this feature and all its children') : tr('点击在 3D 中着色高亮', 'Click to highlight in 3D'))
    else parts.push(tr('点击高亮其全部子级特征', 'Click to highlight all of its child features'))
  } else {
    parts.push(tr('该节点没有可着色的实体几何', 'This node has no solid geometry to highlight'))
  }
  return parts.join(' · ')
}
function colorOf(r: Row): string {
  if (r.tool) return '#f87171'
  const op = r.node.k === 'feat' || r.node.k === 'op' ? r.node.op : undefined
  if (op === '+') return '#34d399'
  if (op === '-') return '#f87171'
  if (op === '~') return '#a78bfa'
  if (op === '&') return '#38bdf8'
  return '#38bdf8'
}
// 节点自身及其全部后代的可着色几何编号（前序去重；父级选中时整棵子树一起高亮）
function subtreeSids(n: FeatureTreeNode | null | undefined): number[] {
  const set = new Set<number>()
  const rec = (x: FeatureTreeNode | null | undefined) => {
    if (!x || typeof x !== 'object') return
    if (x.sid != null) set.add(x.sid)
    for (const c of x.children || []) rec(c)
  }
  rec(n)
  return [...set]
}
function canPick(r: Row): boolean {
  return r.node.sid != null || (!!r.node.children && r.node.children.length > 0 && subtreeSids(r.node).length > 0)
}
function pick(r: Row) {
  const sids = subtreeSids(r.node)
  if (!sids.length) return
  if (selectedKey.value === r.id) {
    selectedKey.value = null
    emit('select', null)
    return
  }
  selectedKey.value = r.id
  emit('select', {
    key: r.id,
    sid: r.node.sid ?? sids[0] ?? null,
    sids,
    color: colorOf(r),
    mode: r.tool ? 'tool' : 'solid',
    label: rowLabel(r),
  })
}
// 供外部（3D 视区点选元素时）清除特征树高亮
function clearSelection() {
  if (selectedKey.value == null) return
  selectedKey.value = null
  emit('select', null)
}
defineExpose({ clearSelection })

const notice = computed(() => {
  if (!tree.value) return ''
  return cached.value ? '' : tr('历史版本特征树由脚本重新解析生成并已缓存。', 'The historical feature tree was re-parsed from the script and cached.')
})

const selRow = computed(() => rows.value.find((r) => r.id === selectedKey.value) || null)
// 选中父级时，自身与全部后代行一起高亮（即使后代处于折叠状态也计算在内）
const selIds = computed<Set<string>>(() => {
  const out = new Set<string>()
  const root = selRow.value
  if (!root || selectedKey.value == null) return out
  const add = (n: FeatureTreeNode, id: string) => {
    if (!n || typeof n !== 'object') return
    if (n.k === 'chain') {
      ;(n.children || []).forEach((c, i) => add(c, `${id}.${i}`))
      return
    }
    out.add(id)
    ;(n.children || []).forEach((c, i) => add(c, `${id}.${i}`))
  }
  add(root.node, root.id)
  return out
})
const hlCount = computed(() => {
  let n = 0
  const walkCount = (x: FeatureTreeNode) => {
    if (!x || typeof x !== 'object') return
    if (x.sid != null) n += 1
    for (const c of x.children || []) walkCount(c)
  }
  if (tree.value?.root) walkCount(tree.value.root)
  return n
})
</script>

<template>
  <div class="ft">
    <div class="ft-head">
      <div class="ft-title">
        <Icon name="layers" :size="15" />
        <h4>{{ tr('特征树', 'Feature Tree') }}</h4>
        <span v-if="tree" class="badge badge-brand tnum">{{ tr(`${tree.steps || 0} 步`, `${tree.steps || 0} steps`) }}</span>
        <span class="ft-sp"></span>
        <button class="ft-link" :disabled="loading || !tree" :title="tr('全部展开', 'Expand all')" @click="expandAll">{{ tr('展开', 'Expand') }}</button>
        <button class="ft-link" :disabled="loading || !tree" :title="tr('全部折叠', 'Collapse all')" @click="collapseAll">{{ tr('折叠', 'Collapse') }}</button>
        <button class="ft-refresh" :disabled="loading" :title="tr('重新解析', 'Re-parse')" @click="load(true)"><Icon name="refresh" :size="12" /></button>
        <button class="ft-refresh" :title="tr('收起特征树', 'Collapse feature tree')" @click="emit('collapse')"><Icon name="chevron" :size="12" style="transform: rotate(180deg)" /></button>
      </div>
      <div v-if="selectedKey && selRow" class="ft-sel">
        <span class="ft-sel-dot" :style="{ background: colorOf(selRow) }"></span>
        <span class="ft-sel-txt">{{ rowLabel(selRow) }}</span>
        <span v-if="opName(selRow.node.op) && selRow.node.k === 'feat'" class="ft-tag" :class="'op-' + opKey(selRow.node.op)">{{ opName(selRow.node.op) }}</span>
        <span v-if="selIds.size > 1" class="ft-sel-cnt">{{ tr(`含 ${selIds.size} 项`, `${selIds.size} items`) }}</span>
        <span class="ft-sp"></span>
        <button class="ft-link" :title="tr('清除高亮', 'Clear highlight')" @click="pick(selRow)">{{ tr('清除', 'Clear') }}</button>
      </div>
    </div>

    <div v-if="loading" class="pp-empty">
      <Icon name="activity" :size="22" />
      <span>{{ tr('正在解析构造历史…', 'Parsing construction history…') }}</span>
      <p class="small">{{ tr('历史版本首次查看需重跑一次脚本解析，通常几秒钟', 'First view of a historical version re-runs script parsing, which usually takes a few seconds') }}</p>
    </div>
    <div v-else-if="err" class="pp-empty err">
      <Icon name="warn" :size="22" />
      <span>{{ err }}</span>
      <button class="btn btn-sm" @click="load(true)"><Icon name="refresh" :size="12" />{{ tr('重试', 'Retry') }}</button>
    </div>
    <div v-else-if="!tree" class="pp-empty">
      <Icon name="layers" :size="24" />
      <b>{{ tr('没有可追踪的构造历史', 'No traceable construction history') }}</b>
      <p>{{ hintErr ? tr('该版本脚本可能使用了无法追踪的写法或尚未成功生成模型：', "This version's script may use untracked constructs or has not yet generated a model: ") + hintErr : tr('该版本脚本可能使用了无法追踪的写法或尚未成功生成模型。', "This version's script may use untracked constructs or has not yet generated a model.") }}</p>
    </div>
    <div v-else class="ft-list">
      <div
        v-for="r in rows"
        :key="r.id"
        class="ft-row"
        :class="['role-' + r.role, 'k-' + r.node.k, r.node.op ? 'op-' + opKey(r.node.op) : '', { pickable: canPick(r), sel: selIds.has(r.id), 'sel-root': selectedKey === r.id, 'sel-child': selIds.has(r.id) && selectedKey !== r.id }]"
        :style="{ paddingLeft: 4 + r.depth * 13 + 'px', '--row-hl': colorOf(r) }"
        :title="rowTitle(r)"
        @click="pick(r)"
      >
        <button v-if="r.hasKids" class="ft-caret" :class="{ open: isOpen(r) }" @click.stop="toggle(r)"><Icon name="chevron" :size="11" /></button>
        <span v-else class="ft-caret-dot"></span>
        <span class="ft-ic">
          <span v-if="r.node.k === 'feat' || r.node.k === 'op'" class="ft-op" :class="'op-' + opKey(r.node.op)">{{ opGlyph(r.node.op) }}</span>
          <Icon v-else :name="iconOf(r)" :size="13" />
        </span>
        <div class="ft-main">
          <div class="ft-line">
            <span class="ft-label">{{ rowLabel(r) }}</span>
            <span v-if="r.role === 'base'" class="ft-tag base">{{ tr('基体', 'Base') }}</span>
            <span v-else-if="r.node.k === 'feat' && opName(r.node.op)" class="ft-tag" :class="'op-' + opKey(r.node.op)">{{ opName(r.node.op) }}</span>
            <span v-if="r.node.line" class="ft-ln mono">L{{ r.node.line }}</span>
          </div>
          <div v-if="rowSub(r)" class="ft-sub">{{ rowSub(r) }}</div>
        </div>
      </div>
    </div>

    <div v-if="tree" class="ft-foot">
      <div class="ft-legend">
        <span><i style="background: #34d399"></i>{{ tr('加料', 'Add') }}</span>
        <span><i style="background: #f87171"></i>{{ tr('切除', 'Cut') }}</span>
        <span><i style="background: #a78bfa"></i>{{ tr('修饰', 'Modify') }}</span>
        <span><i style="background: #38bdf8"></i>{{ tr('基体/零件', 'Base/Part') }}</span>
      </div>
      <div class="ft-hint muted small">
        <template v-if="hlCount">{{ tr('点击节点着色高亮，父级连同全部子级一起高亮；再点一次取消', 'Click a node to highlight it; selecting a parent highlights all children too; click again to clear') }}{{ notice ? ' · ' + notice : '' }}</template>
        <template v-else>{{ notice || tr('当前脚本暂无可着色的特征几何', 'No highlightable feature geometry in this script yet') }}</template>
      </div>
    </div>
  </div>
</template>

<style scoped>
.ft { display: flex; flex-direction: column; height: 100%; min-height: 0; background: rgba(10, 15, 29, 0.8); border: 1px solid rgba(148, 163, 184, 0.24); border-radius: 12px; backdrop-filter: blur(14px) saturate(1.25); -webkit-backdrop-filter: blur(14px) saturate(1.25); box-shadow: 0 12px 34px rgba(0, 0, 0, 0.42); overflow: hidden; color: #dbe4f5; }
.ft-head { display: flex; flex-direction: column; gap: 4px; padding: 8px 8px 7px 10px; border-bottom: 1px solid rgba(148, 163, 184, 0.16); background: rgba(10, 15, 29, 0.5); flex: 0 0 auto; }
.ft-title { display: flex; align-items: center; gap: 6px; color: #38bdf8; min-width: 0; }
.ft-title h4 { font-size: 13.5px; color: #f1f5fb; font-weight: 600; white-space: nowrap; }
.ft-title .badge { height: 19px; font-size: 10.5px; padding: 0 6px; }
.ft-sp { flex: 1; }
.ft-link { background: none; border: none; padding: 2px 3px; font-size: 11.5px; color: #8ea0bf; cursor: pointer; white-space: nowrap; }
.ft-link:hover:not(:disabled) { color: #7dd3fc; }
.ft-link:disabled { opacity: 0.4; cursor: default; }
.ft-refresh { display: inline-flex; align-items: center; justify-content: center; width: 22px; height: 22px; border-radius: 6px; border: 1px solid rgba(148, 163, 184, 0.22); background: transparent; color: #9fb0cc; cursor: pointer; flex: 0 0 auto; padding: 0; }
.ft-refresh:hover:not(:disabled) { color: #7dd3fc; border-color: rgba(125, 211, 252, 0.5); }
.ft-refresh:disabled { opacity: 0.45; cursor: default; }
.ft-sel { display: flex; align-items: center; gap: 5px; padding: 3px 5px 3px 6px; border-radius: 7px; background: rgba(56, 189, 248, 0.12); border: 1px solid rgba(56, 189, 248, 0.26); min-width: 0; }
.ft-sel-dot { width: 9px; height: 9px; border-radius: 50%; flex: 0 0 auto; box-shadow: 0 0 6px currentColor; }
.ft-sel-txt { font-size: 11.5px; color: #e8f3ff; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ft-sel-cnt { flex: 0 0 auto; font-size: 10px; line-height: 1; padding: 2px 4px; border-radius: 4px; background: rgba(56, 189, 248, 0.16); color: #7dd3fc; font-weight: 600; }

.ft-list { flex: 1 1 auto; min-height: 0; overflow-y: auto; overflow-x: hidden; padding: 4px 3px 4px 2px; display: flex; flex-direction: column; gap: 1px; scrollbar-width: thin; scrollbar-color: rgba(148, 163, 184, 0.3) transparent; }
.ft-list::-webkit-scrollbar { width: 6px; }
.ft-list::-webkit-scrollbar-thumb { background: rgba(148, 163, 184, 0.3); border-radius: 3px; }
.ft-row { display: flex; align-items: flex-start; gap: 4px; padding: 3px 6px 3px 4px; border-radius: 7px; min-width: 0; border: 1px solid transparent; transition: background 0.12s, border-color 0.12s; }
.ft-row.pickable { cursor: pointer; }
.ft-row.pickable:hover { background: rgba(56, 189, 248, 0.1); }
.ft-row.sel { background: color-mix(in srgb, var(--row-hl) 22%, transparent); border-color: color-mix(in srgb, var(--row-hl) 65%, transparent); box-shadow: inset 2px 0 0 var(--row-hl); }
.ft-row.sel-child { background: color-mix(in srgb, var(--row-hl) 13%, transparent); border-color: color-mix(in srgb, var(--row-hl) 38%, transparent); box-shadow: inset 2px 0 0 var(--row-hl); }
.ft-row.role-base > .ft-main .ft-label { font-weight: 600; color: #f1f5fb; }
.ft-caret { flex: 0 0 16px; width: 16px; height: 17px; margin-top: 1px; display: inline-flex; align-items: center; justify-content: center; background: transparent; border: none; color: #7d8dab; cursor: pointer; transform: rotate(0deg); transition: transform 0.12s; padding: 0; }
.ft-caret.open { transform: rotate(90deg); }
.ft-caret:hover { color: #7dd3fc; }
.ft-caret-dot { flex: 0 0 16px; width: 16px; height: 17px; display: inline-block; position: relative; }
.ft-caret-dot::after { content: ''; position: absolute; left: 7px; top: 7px; width: 3px; height: 3px; border-radius: 50%; background: #7d8dab; opacity: 0.5; }
.ft-ic { flex: 0 0 17px; height: 17px; margin-top: 1px; display: inline-flex; align-items: center; justify-content: center; color: #9fb0cc; }
.ft-row.pickable .ft-ic { color: var(--row-hl); }
.ft-op { display: inline-flex; align-items: center; justify-content: center; width: 16px; height: 16px; border-radius: 4px; font-size: 11.5px; font-weight: 700; line-height: 1; }
.ft-main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 0; }
.ft-line { display: flex; align-items: center; gap: 5px; min-width: 0; }
.ft-label { font-size: 12.5px; color: #e3eaf6; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ft-row.sel .ft-label { color: #fff; font-weight: 600; }
.ft-row.sel-child .ft-label { font-weight: 500; color: #f1f5fb; }
.k-leaf .ft-label { font-weight: 500; }
.ft-tag { flex: 0 0 auto; font-size: 10px; line-height: 1; padding: 2px 4px; border-radius: 4px; font-weight: 600; }
.ft-tag.base { background: rgba(56, 189, 248, 0.16); color: #7dd3fc; }
.ft-tag.op-add { background: rgba(52, 211, 153, 0.16); color: #6ee7b7; }
.ft-tag.op-cut { background: rgba(248, 113, 113, 0.16); color: #fca5a5; }
.ft-tag.op-mod { background: rgba(167, 139, 250, 0.16); color: #c4b5fd; }
.ft-tag.op-inter { background: rgba(56, 189, 248, 0.16); color: #7dd3fc; }
.ft-op.op-add { background: rgba(52, 211, 153, 0.2); color: #34d399; }
.ft-op.op-cut { background: rgba(248, 113, 113, 0.2); color: #f87171; }
.ft-op.op-mod { background: rgba(167, 139, 250, 0.2); color: #a78bfa; }
.ft-op.op-inter { background: rgba(56, 189, 248, 0.2); color: #38bdf8; }
.ft-op.op-plain { background: rgba(148, 163, 184, 0.16); color: #9fb0cc; }
.ft-ln { flex: 0 0 auto; font-size: 10px; color: #6b7b9a; }
.ft-sub { font-size: 11px; color: #7f90ae; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ft-foot { flex: 0 0 auto; padding: 6px 9px 7px; border-top: 1px solid rgba(148, 163, 184, 0.16); background: rgba(10, 15, 29, 0.5); display: flex; flex-direction: column; gap: 3px; }
.ft-legend { display: flex; flex-wrap: wrap; gap: 4px 9px; font-size: 10.5px; color: #9fb0cc; }
.ft-legend span { display: inline-flex; align-items: center; gap: 3px; }
.ft-legend i { display: inline-block; width: 7px; height: 7px; border-radius: 2px; }
.ft-hint { line-height: 1.45; font-size: 10.5px; color: #6f80a0; }
.ft .pp-empty { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 7px; padding: 28px 16px; color: #8b9bb8; text-align: center; font-size: 12.5px; flex: 1; }
.ft .pp-empty p { font-size: 11px; color: #6f80a0; line-height: 1.5; }
.ft .pp-empty.err { color: #fca5a5; }
</style>
