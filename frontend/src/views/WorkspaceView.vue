<script setup lang="ts">
import { computed, nextTick, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  api, ApiError, downloadFile, downloadWithName, fmtNum,
  type Appearance, type AppearanceResp, type ChatResp, type Concept, type ConfirmResp, type HighlightSpec, type Message, type ParamApplyResp,
  type PickInfo, type ProjectDetail, type ProjectResult, type SvgDownload, type TreePick, type VersionInfo,
} from '../api'
import { toast } from '../toast'
import Icon from '../components/Icon.vue'
import StlViewer from '../components/StlViewer.vue'
import ChatPanel from '../components/ChatPanel.vue'
import VersionPanel from '../components/VersionPanel.vue'
import SvgModal from '../components/SvgModal.vue'
import SectionViewModal from '../components/SectionViewModal.vue'
import CodeModal from '../components/CodeModal.vue'
import ParamPanel from '../components/ParamPanel.vue'
import FeatureTreePanel from '../components/FeatureTreePanel.vue'
import AnalysisPanel from '../components/AnalysisPanel.vue'
import ShareModal from '../components/ShareModal.vue'
import CompareModal from '../components/CompareModal.vue'
import EditStudioModal from '../components/studio/EditStudioModal.vue'
import type { StudioPreview } from '../components/studio/ctx'

const route = useRoute()
const router = useRouter()
const pid = computed(() => String(route.params.id))

type TabKey = 'chat' | 'versions' | 'spec' | 'params' | 'analysis'

const proj = ref<ProjectDetail | null>(null)
const loading = ref(true)
const loadErr = ref('')
const tab = ref<TabKey>('chat')
// 参数 / 分析面板首次打开时才挂载，避免每次进入工作台都发分析请求
const visited = reactive({ params: false, analysis: false })
function setTab(t: TabKey) {
  tab.value = t
  if (t === 'params') visited.params = true
  if (t === 'analysis') visited.analysis = true
}
// 移动端（≤720px）同一时间只显示一个面板：3D 模型 或 对话/版本/规格
const mPane = ref<'model' | 'panel'>('model')
function mShowModel() {
  mPane.value = 'model'
}
function mShowPanel(t: TabKey) {
  mPane.value = 'panel'
  setTab(t)
}

// 3D 查看器
const viewerUrl = ref<string | null>(null)
const previewMode = ref<{ conceptId: number; label: string } | null>(null)
let urlSeq = 0

// 左侧浮动特征树 + 点击着色高亮
const treeCollapsed = ref(typeof window !== 'undefined' && window.innerWidth <= 720)
const treeSel = ref<TreePick | null>(null)
const viewerRef = ref<InstanceType<typeof StlViewer> | null>(null)
const treeRef = ref<InstanceType<typeof FeatureTreePanel> | null>(null)
// 3D 视区当前拾取的面/边元素（用于 ChatPanel 上下文与拾取驱动编辑）
const viewerPick = ref<PickInfo | null>(null)
// 3D 视区剖切状态（由 StlViewer 的 section 事件同步，用于剖面图弹窗默认位置与 3D/2D 联动）
const viewerSection = ref<{ enabled: boolean; axis: 'x' | 'y' | 'z'; pos: number; flip: boolean } | null>(null)
function onTreeSelect(p: TreePick | null) {
  treeSel.value = p
  // 特征树高亮与 3D 元素点选高亮互斥：选中特征树节点时先清掉面/边点选高亮
  if (p) {
    viewerRef.value?.clearSel()
    viewerPick.value = null
  }
}
// 3D 视区点到面/边元素时，先清掉特征树高亮
function onViewerPick(p: PickInfo | null) {
  viewerPick.value = p
  if (!p) return
  if (treeSel.value) treeSel.value = null
  treeRef.value?.clearSelection()
}
const pickLabel = computed(() => {
  const p = viewerPick.value
  if (!p) return ''
  return `${p.kind === 'edge' ? '边' : '面'} · ${p.type}`
})
function pickCoord(p: PickInfo): string {
  const c = Array.isArray(p.center) ? p.center : []
  return `(${fmtNum(Number(c[0]) || 0)}, ${fmtNum(Number(c[1]) || 0)}, ${fmtNum(Number(c[2]) || 0)})`
}
// 动作条按拾取元素类型给出可用操作：倒圆/倒角只对边有效，打孔/推拉/替换面/镜像只对平面有效，抽壳/拔模对各类面有效
const pickIsEdge = computed(() => viewerPick.value?.kind === 'edge')
const pickIsFace = computed(() => viewerPick.value?.kind === 'face')
const pickIsPlane = computed(() => {
  const p = viewerPick.value
  return !!p && p.kind === 'face' && p.meta?.t === 'plane'
})
// 圆角面是圆柱面、倒角面是平面：可做删除/调整圆角倒角
const pickIsBlend = computed(() => {
  const p = viewerPick.value
  if (!p || p.kind !== 'face') return false
  return p.meta?.t === 'cylinder' || p.meta?.t === 'plane'
})
const pickIsCylinder = computed(() => viewerPick.value?.kind === 'face' && viewerPick.value?.meta?.t === 'cylinder')
// 竖直侧面（法向近似水平）才能按默认 +Z 脱模方向拔模；曲面（圆柱/圆锥等）也可拔模
const pickCanDraft = computed(() => {
  const p = viewerPick.value
  if (!p || p.kind !== 'face') return false
  const n = p.meta?.nrm
  if (!Array.isArray(n) || n.length < 3) return true
  return Math.abs(Number(n[2]) || 0) < 0.9
})
function usePickInChat() {
  mPane.value = 'panel'
  setTab('chat')
  toast('已将拾取元素带入 AI 对话上下文', 'info')
}
// v1.3 高级编辑工作室（左侧浮动面板，预览直接显示在主 3D 视图）/ 外观覆盖
const studioOpen = ref(false)
const studioTab = ref('features')
const studioOp = ref('')
const studioRef = ref<InstanceType<typeof EditStudioModal> | null>(null)
// 工作室当前预览（未应用的修改）：非空时主 3D 视图改显示预览 STL
const studioPv = ref<StudioPreview | null>(null)
const appearance = ref<Partial<Appearance> | null>(null)
// 右侧面板（对话/版本/参数/分析/规格）是否向右收起
const sideCollapsed = ref(false)
function openStudio(tabKey = 'features', op = '') {
  if (!proj.value) return
  if (previewMode.value) {
    toast('请先返回当前模型，再进行编辑', 'info')
    return
  }
  studioTab.value = tabKey
  studioOp.value = op
  studioOpen.value = true
  // 若工作室处于收起状态，再次点击「编辑」时自动展开
  nextTick(() => studioRef.value?.expand())
}
function clearStudioPreview() {
  studioRef.value?.clearPreview()
  studioPv.value = null
}
function onStudioPreview(p: StudioPreview | null) {
  studioPv.value = p
  if (p) {
    // 预览期间主视图不再是当前版本模型：清掉特征树高亮与面/边拾取
    treeSel.value = null
    viewerPick.value = null
    treeRef.value?.clearSelection()
  }
}
// 主 3D 视图实际显示的模型：工作室预览优先（外观方案预览与之互斥）
const displayViewerUrl = computed<string | null>(() => {
  const p = studioPv.value
  if (p && p.preview && p.preview.stl_url && !previewMode.value) return p.preview.stl_url
  return viewerUrl.value
})
function closeStudio() {
  const hadPv = !!studioPv.value
  studioOpen.value = false
  studioPv.value = null
  studioOp.value = ''
  if (hadPv) setViewerToCurrent(false)
  loadAppearance()
}
async function loadAppearance() {
  const id = pid.value
  if (!id) return
  try {
    const r = await api.get<AppearanceResp>(`/api/projects/${id}/appearance`)
    if (pid.value === id) appearance.value = r.appearance ? { ...r.appearance } : null
  } catch {
    /* 外观读取失败不影响主流程 */
  }
}
function onStudioAppearance(ap: Partial<Appearance> | null) {
  appearance.value = ap ? { ...ap } : null
}
function onStudioApplied(r: ProjectResult | null) {
  if (!r) return
  studioPv.value = null
  if (r.created && r.detail?.id) {
    studioOpen.value = false
    toast(`已创建新项目「${r.detail.name || ''}」`, 'ok')
    router.push('/p/' + r.detail.id)
    return
  }
  if (r.detail) {
    proj.value = r.detail
    setViewerToCurrent(!!r.changed || r.changed === undefined)
  } else {
    loadProject(true).catch(() => { /* ignore */ })
  }
}
const hlOverlay = computed<HighlightSpec | null>(() => {
  const s = treeSel.value
  const p = proj.value
  if (!s || !s.sids.length || !p || previewMode.value || studioPv.value) return null
  const base = `/api/projects/${p.id}/versions/${p.current_version}/tree/hl`
  return {
    id: `${p.id}:${p.current_version}:${s.key}:${s.sids.join(',')}`,
    urls: s.sids.map((sid) => `${base}/${sid}.stl`),
    color: s.color,
    mode: s.mode,
  }
})
// 3D 视区面/边点选数据（与当前版本 model.stl 同坐标系；预览外观方案时不提供）
const pickUrl = computed<string | null>(() => {
  const p = proj.value
  if (!p || previewMode.value || studioPv.value) return null
  return `/api/projects/${p.id}/versions/${p.current_version}/pick.bin`
})

// 进行中的操作
const busyKind = ref<'' | 'chat' | 'confirm'>('')
const busyLabel = ref('')
const confirmingId = ref<number | null>(null)
const previewingId = ref<number | null>(null)
const restoring = ref(false)

// 弹窗
const modal = ref<'' | 'drawing' | 'section' | 'flat' | 'code'>('')
const dlKey = ref('')

// v1.1：分享 / 版本对比 / 更多导出 / 另存模板 / 参数重建
const shareOpen = ref(false)
const cmpOpen = ref(false)
const cmpA = ref(0)
const cmpB = ref(0)
const moreOpen = ref(false)
const moreTop = ref(0)
const moreRight = ref(12)
const tplOpen = ref(false)
const tplName = ref('')
const tplDesc = ref('')
const tplBusy = ref(false)
const paramRebuilding = ref(false)

const extraFiles = computed(() => {
  const v = curVersion.value
  const p = proj.value
  if (!v || !p) return []
  const base = `${p.name}-v${v.version}`
  return [
    { key: 'pdf', label: 'PDF 工程图', icon: 'doc', url: v.pdf_url || '', fallback: base + '-工程图.pdf', hint: '矢量 PDF，可直接打印 / 发送' },
    { key: '3mf', label: '3MF 模型', icon: 'package', url: v.threemf_url || '', fallback: base + '.3mf', hint: '3D 打印切片软件用' },
    { key: 'bom', label: 'BOM 物料清单 (CSV)', icon: 'table', url: v.bom_url || '', fallback: base + '-BOM.csv', hint: '材料 / 标准件 / 外购件明细' },
    { key: 'zip', label: '打包下载 ZIP', icon: 'archive', url: v.package_url || '', fallback: base + '-all.zip', hint: 'STL / STEP / 图纸 / BOM 全部文件' },
  ]
})

// 重命名
const editingName = ref(false)
const nameDraft = ref('')
const nameInput = ref<HTMLInputElement | null>(null)
const savingName = ref(false)

const cat = computed(() => proj.value?.category_info)
const curVersion = computed<VersionInfo | null>(() => proj.value?.current || null)
const meta = computed(() => curVersion.value?.meta || proj.value?.meta || {})
const busy = computed(() => busyKind.value !== '')
const bbox = computed<number[]>(() => {
  const b = meta.value.bbox
  return Array.isArray(b) && b.length >= 3 ? b : []
})
const hasFlat = computed(() => !!(curVersion.value?.flat_svg_url || curVersion.value?.dxf_url))

const geomBadges = computed(() => {
  const m = meta.value
  const out: Array<{ text: string; cls: string }> = []
  if (m.valid === false) out.push({ text: '几何无效', cls: 'badge-err' })
  if (m.watertight === false) out.push({ text: `非水密${m.free_edges ? '（' + m.free_edges + ' 条自由边）' : ''}`, cls: 'badge-warn' })
  if (!out.length) out.push({ text: '几何有效 · 水密', cls: 'badge-ok' })
  return out
})

const spec = computed(() => proj.value?.spec || {})
const specKeys = computed(() => Object.keys(spec.value).filter((k) => {
  const v = (spec.value as Record<string, unknown>)[k]
  return v !== null && v !== undefined && !(Array.isArray(v) && v.length === 0) && !(typeof v === 'object' && !Array.isArray(v) && Object.keys(v as object).length === 0)
}))
const specOverall = computed(() => spec.value.overall || {})
const specFeatures = computed<Array<Record<string, unknown>>>(() => Array.isArray(spec.value.features) ? spec.value.features : [])
const specNotes = computed<string[]>(() => Array.isArray(spec.value.notes) ? spec.value.notes.filter((n) => typeof n === 'string') : [])
const specPcb = computed<Record<string, unknown> | null>(() => {
  const p = spec.value.pcb
  return p && typeof p === 'object' && !Array.isArray(p) ? (p as Record<string, unknown>) : null
})
const tplParams = computed(() => {
  const tp = proj.value?.template_params || {}
  return Object.entries(tp)
})

const flatDownloads = computed<SvgDownload[]>(() => {
  const v = curVersion.value
  const p = proj.value
  if (!v || !p) return []
  const out: SvgDownload[] = []
  if (v.dxf_url) out.push({ label: '下载 DXF', url: v.dxf_url, filename: `${p.name}-v${v.version}-展开图.dxf`, primary: true })
  if (v.flat_svg_url) out.push({ label: '下载 SVG', url: v.flat_svg_url, filename: `${p.name}-v${v.version}-展开图.svg`, primary: !v.dxf_url })
  return out
})
const drawingDownloads = computed<SvgDownload[]>(() => {
  const v = curVersion.value
  const p = proj.value
  if (!v || !p || !v.drawing_url) return []
  const out: SvgDownload[] = []
  if (v.drawing_dxf_url) out.push({ label: '下载 DXF (CAD)', url: v.drawing_dxf_url, filename: `${p.name}-v${v.version}-工程图.dxf`, primary: true })
  out.push({ label: '下载 SVG', url: v.drawing_url, filename: `${p.name}-v${v.version}-工程图.svg`, primary: !v.drawing_dxf_url })
  return out
})

function setViewerToCurrent(bust = false) {
  previewMode.value = null
  treeSel.value = null
  viewerPick.value = null
  treeRef.value?.clearSelection()
  const v = curVersion.value
  if (v && v.files?.stl && v.stl_url && proj.value?.has_stl) {
    viewerUrl.value = v.stl_url + (bust ? '?t=' + (++urlSeq) : '')
  } else {
    viewerUrl.value = null
  }
}

async function loadProject(bustViewer = false) {
  const d = await api.get<ProjectDetail>(`/api/projects/${pid.value}`)
  proj.value = d
  setViewerToCurrent(bustViewer)
  loadAppearance()
}

async function initialLoad() {
  loading.value = true
  loadErr.value = ''
  proj.value = null
  previewMode.value = null
  viewerUrl.value = null
  tab.value = 'chat'
  mPane.value = 'model'
  visited.params = false
  visited.analysis = false
  treeSel.value = null
  viewerPick.value = null
  studioOpen.value = false
  studioOp.value = ''
  studioPv.value = null
  sideCollapsed.value = false
  appearance.value = null
  treeCollapsed.value = typeof window !== 'undefined' && window.innerWidth <= 720
  shareOpen.value = false
  cmpOpen.value = false
  moreOpen.value = false
  tplOpen.value = false
  paramRebuilding.value = false
  try {
    await loadProject(false)
  } catch (e: any) {
    loadErr.value = e instanceof ApiError ? e.message : '加载失败'
  } finally {
    loading.value = false
  }
}

function errMsg(e: unknown, fallback = '操作失败'): string {
  return e instanceof ApiError ? e.message : (e as any)?.message || fallback
}

function appendMessages(...ms: Array<Message | undefined | null>) {
  const p = proj.value
  if (!p) return
  for (const m of ms) {
    if (m && !p.messages.some((x) => x.id === m.id)) p.messages.push(m)
  }
}

function upsertConcept(c: Concept) {
  const p = proj.value
  if (!p) return
  const i = p.concepts.findIndex((x) => x.id === c.id)
  if (i >= 0) p.concepts.splice(i, 1, c)
  else p.concepts.push(c)
  if (c.status !== 'pending') return
  for (let k = 0; k < p.concepts.length; k++) {
    if (p.concepts[k].id !== c.id && p.concepts[k].status === 'pending') {
      p.concepts.splice(k, 1, { ...p.concepts[k], status: 'superseded' })
    }
  }
}

interface ChatSendCtx {
  context?: string
  selected?: Array<{ kind: 'face' | 'edge'; type: string; center: number[] }>
}

async function onSend(text: string, mode: 'model' | 'concept', ctx?: ChatSendCtx) {
  if (!proj.value || busy.value) return
  busyKind.value = 'chat'
  busyLabel.value = mode === 'concept' ? 'AI 正在设计外观方案' : 'AI 正在编写并验证模型'
  tab.value = 'chat'
  try {
    const r = await api.post<ChatResp>(`/api/projects/${pid.value}/chat`, {
      message: text,
      mode,
      context: ctx?.context || '',
      selected: ctx?.selected || [],
    })
    if (r.changed) {
      await loadProject(true)
      toast(`已生成新版本 v${r.version?.version}`, 'ok')
    } else {
      appendMessages(r.user_message, r.assistant_message)
      if (r.concept) upsertConcept(r.concept)
      if (r.kind === 'error') toast(r.reply || '生成失败', 'error')
    }
  } catch (e) {
    toast(errMsg(e, '请求失败'), 'error')
    // 用户消息可能已入库，刷新一次对话记录
    try { const d = await api.get<ProjectDetail>(`/api/projects/${pid.value}`); proj.value = d } catch { /* ignore */ }
  } finally {
    busyKind.value = ''
    busyLabel.value = ''
  }
}

async function onConfirm(c: Concept) {
  if (!proj.value || busy.value) return
  confirmingId.value = c.id
  busyKind.value = 'confirm'
  busyLabel.value = 'AI 正在根据外观方案生成结构模型'
  tab.value = 'chat'
  try {
    const r = await api.post<ConfirmResp>(`/api/projects/${pid.value}/concepts/${c.id}/confirm`)
    if (r.changed) {
      await loadProject(true)
      toast(`结构模型已生成：v${r.version?.version}`, 'ok')
    } else {
      if (r.concept) upsertConcept(r.concept)
      appendMessages(r.assistant_message)
      toast(r.reply || '结构模型生成失败', 'error')
    }
  } catch (e) {
    toast(errMsg(e), 'error')
    try { const d = await api.get<ProjectDetail>(`/api/projects/${pid.value}`); proj.value = d } catch { /* ignore */ }
  } finally {
    confirmingId.value = null
    busyKind.value = ''
    busyLabel.value = ''
  }
}

function onPreview(c: Concept) {
  if (!c.stl_url) {
    toast('该外观方案没有可预览的模型', 'error')
    return
  }
  previewingId.value = c.id
  clearStudioPreview()
  treeSel.value = null
  viewerPick.value = null
  previewMode.value = { conceptId: c.id, label: `外观方案 · ${c.spec?.product || '#' + c.id}` }
  viewerUrl.value = c.stl_url + '?t=' + (++urlSeq)
  mPane.value = 'model' // 移动端切到 3D 视图查看预览
}

function backToCurrent() {
  setViewerToCurrent(true)
}

function onViewerDone() {
  previewingId.value = null
}

async function onRestore(version: number) {
  if (!proj.value || restoring.value) return
  restoring.value = true
  try {
    const r = await api.post<{ ok: boolean; reply: string; changed: boolean; version: VersionInfo }>(`/api/projects/${pid.value}/restore`, { version })
    if (r.changed) {
      clearStudioPreview()
      await loadProject(true)
      toast(r.reply || `已恢复到版本 v${version}`, 'ok')
    } else {
      toast(r.reply || `当前已经是版本 v${version}`, 'info')
    }
  } catch (e) {
    toast(errMsg(e, '恢复失败'), 'error')
  } finally {
    restoring.value = false
  }
}

async function onCodeDone(v: VersionInfo) {
  modal.value = ''
  mPane.value = 'model'
  clearStudioPreview()
  try {
    await loadProject(true)
  } catch { /* ignore */ }
  toast(`脚本运行成功，已生成版本 v${v.version}`, 'ok')
}

async function downloadModel(kind: 'stl' | 'step') {
  const v = curVersion.value
  const p = proj.value
  if (!v || !p) return
  const url = kind === 'stl' ? v.stl_url : v.step_url
  if (!url) return
  dlKey.value = kind
  try {
    await downloadFile(url, `${p.name}-v${v.version}.${kind}`)
  } catch (e) {
    toast(errMsg(e, '下载失败'), 'error')
  } finally {
    dlKey.value = ''
  }
}

async function downloadDrawingDxf() {
  const v = curVersion.value
  const p = proj.value
  if (!v?.drawing_dxf_url || !p) return
  dlKey.value = 'dxf'
  try {
    await downloadFile(v.drawing_dxf_url, `${p.name}-v${v.version}-工程图.dxf`)
    toast('已开始下载 DXF 工程图，可用 CAD 软件直接打开', 'ok')
  } catch (e) {
    toast(errMsg(e, '下载失败'), 'error')
  } finally {
    dlKey.value = ''
  }
}

function openShare() {
  if (!proj.value) return
  shareOpen.value = true
}

function openCompare(version?: number) {
  const p = proj.value
  if (!p) return
  if (p.versions.length < 2) {
    toast('至少需要两个版本才能对比，先用 AI 修改一次生成新版本吧', 'info')
    return
  }
  const nums = p.versions.map((v) => v.version).sort((a, b) => a - b)
  const cur = p.current_version
  if (version && version !== cur && nums.includes(version)) {
    cmpA.value = version
    cmpB.value = cur
  } else {
    const i = nums.indexOf(cur)
    cmpB.value = cur
    cmpA.value = i > 0 ? nums[i - 1] : nums.find((n) => n !== cur) || cur
  }
  cmpOpen.value = true
}

function openMore(ev: MouseEvent) {
  const el = ev.currentTarget as HTMLElement | null
  if (!el) return
  const r = el.getBoundingClientRect()
  moreTop.value = Math.round(r.bottom + 6)
  moreRight.value = Math.max(8, Math.round(window.innerWidth - r.right))
  moreOpen.value = !moreOpen.value
}

async function dlExtra(path: string, fallback: string, label: string, key: string) {
  moreOpen.value = false
  if (!path || !proj.value || dlKey.value) return
  dlKey.value = key
  try {
    await downloadWithName(path, fallback)
    toast(`已下载${label}`, 'ok')
  } catch (e) {
    toast(errMsg(e, '下载失败'), 'error')
  } finally {
    dlKey.value = ''
  }
}

async function downloadBackup() {
  moreOpen.value = false
  const p = proj.value
  if (!p || dlKey.value) return
  dlKey.value = 'backup'
  try {
    await downloadWithName(`/api/projects/${pid.value}/export?download=1`, `${p.name}.cadforge.json`)
    toast('已导出项目备份（含全部版本与脚本）', 'ok')
  } catch (e) {
    toast(errMsg(e, '导出失败'), 'error')
  } finally {
    dlKey.value = ''
  }
}

function openSaveTpl() {
  moreOpen.value = false
  if (!proj.value) return
  tplName.value = proj.value.name
  tplDesc.value = proj.value.description || ''
  tplOpen.value = true
}

async function saveTpl() {
  if (!proj.value || tplBusy.value) return
  const nm = tplName.value.trim()
  if (!nm) {
    toast('请填写模板名称', 'error')
    return
  }
  tplBusy.value = true
  try {
    const r = await api.post<{ ok: boolean; template: { id: string; name: string } }>(`/api/projects/${pid.value}/save-template`, {
      name: nm, description: tplDesc.value.trim(),
    })
    tplOpen.value = false
    toast(`已保存为我的模板：${r.template?.name || nm}`, 'ok')
  } catch (e) {
    toast(errMsg(e, '保存失败'), 'error')
  } finally {
    tplBusy.value = false
  }
}

function onParamRebuilding(on: boolean) {
  paramRebuilding.value = on
}

async function onParamUpdated(resp: ParamApplyResp) {
  previewMode.value = null
  clearStudioPreview()
  if (resp.detail) {
    proj.value = resp.detail
    setViewerToCurrent(!!resp.changed)
  } else {
    try { await loadProject(!!resp.changed) } catch { /* ignore */ }
  }
}

function startEditName() {
  if (!proj.value) return
  nameDraft.value = proj.value.name
  editingName.value = true
  nextTick(() => {
    nameInput.value?.focus()
    nameInput.value?.select()
  })
}

async function saveName() {
  if (!editingName.value || savingName.value || !proj.value) return
  const nm = nameDraft.value.trim()
  editingName.value = false
  if (!nm || nm === proj.value.name) return
  savingName.value = true
  try {
    const d = await api.patch<ProjectDetail>(`/api/projects/${pid.value}`, { name: nm })
    if (proj.value) proj.value.name = d.name
    toast('已重命名', 'ok')
  } catch (e) {
    toast(errMsg(e, '重命名失败'), 'error')
  } finally {
    savingName.value = false
  }
}

function fmtVal(v: unknown): string {
  if (v === null || v === undefined) return ''
  if (typeof v === 'number') return fmtNum(v, 2)
  if (typeof v === 'string') return v
  if (typeof v === 'boolean') return v ? '是' : '否'
  return JSON.stringify(v)
}

function featExtra(f: Record<string, unknown>): string {
  const skip = new Set(['name', 'face', 'w', 'h', 'x', 'z'])
  const parts: string[] = []
  for (const [k, v] of Object.entries(f)) {
    if (skip.has(k) || v === null || v === undefined) continue
    parts.push(`${k}: ${fmtVal(v)}`)
  }
  if (f.x != null || f.z != null) parts.unshift(`位置 x=${fmtNum(f.x as number)} · z=${fmtNum(f.z as number)}`)
  return parts.join(' · ')
}

watch(() => route.params.id, (n, o) => { if (n && n !== o) initialLoad() })
onMounted(initialLoad)
</script>

<template>
  <div class="ws">
    <!-- 加载中 -->
    <div v-if="loading" class="ws-state">
      <Icon name="refresh" :size="28" class="spin" />
      <span>正在加载项目…</span>
    </div>

    <!-- 加载失败 -->
    <div v-else-if="loadErr || !proj || !cat" class="ws-state err">
      <Icon name="warn" :size="30" />
      <span>{{ loadErr || '项目不存在' }}</span>
      <button class="btn" @click="router.push('/')"><Icon name="back" :size="16" />返回项目列表</button>
    </div>

    <template v-else>
      <!-- 顶栏 -->
      <header class="ws-head">
        <button class="btn btn-ghost btn-icon btn-sm" title="返回项目列表" @click="router.push('/')"><Icon name="back" :size="18" /></button>
        <span class="cat-ic" :style="{ background: cat.color + '26', color: cat.color, border: '1px solid ' + cat.color + '44' }"><Icon :name="cat.icon" :size="18" /></span>
        <div class="title-wrap">
          <template v-if="editingName">
            <input ref="nameInput" v-model="nameDraft" class="input name-input" maxlength="120" @keydown.enter="saveName" @keydown.esc="editingName = false" @blur="saveName" />
          </template>
          <template v-else>
            <h1 class="pname ellipsis" title="双击重命名" @dblclick="startEditName">{{ proj.name }}</h1>
            <button class="btn btn-ghost btn-sm btn-icon" title="重命名" @click="startEditName"><Icon name="edit" :size="14" /></button>
          </template>
        </div>
        <span class="badge cat-badge" :style="{ background: cat.color + '1f', borderColor: cat.color + '55', color: cat.color }">{{ cat.name }}</span>
        <span class="badge badge-brand">v{{ proj.current_version }}</span>
        <span v-if="meta.flat" class="badge badge-warn">含展开图</span>

        <div class="grow"></div>

        <div class="hactions">
          <button class="btn btn-sm btn-studio" title="高级编辑：特征 / 变量 / 直接编辑 / 配置表 / 草图 / 装配 / 钣金 / 网格 / 协作 / 工程图 / AI 预览 / 外观" @click="openStudio()">
            <Icon name="wrench" :size="15" /><span>编辑</span>
          </button>
          <button class="btn btn-sm btn-primary" title="草图建模：绘制草图（矩形/圆/圆弧/槽口/多边形/连续线）→ 拉伸 / 旋转 / 扫掠（沿直线/螺旋/圆/自定义引导线，可多截面）/ 放样混合（多截面），支持加料/减料/相交" @click="openStudio('sketch')">
            <Icon name="ruler" :size="15" /><span>草图建模</span>
          </button>
          <button class="btn btn-sm" :disabled="!curVersion?.drawing_url" title="查看/下载 2D 带尺寸标注工程图（可下载 DXF 在 CAD 中打开，或 SVG 预览）" @click="modal = 'drawing'">
            <Icon name="ruler" :size="15" /><span>2D 工程图</span>
          </button>
          <button class="btn btn-sm btn-dxf" :disabled="!curVersion?.drawing_dxf_url || dlKey === 'dxf'" title="导出 2D 工程图 DXF（AutoCAD / 中望 / 浩辰 / SolidWorks 可直接打开并另存为 DWG）" @click="downloadDrawingDxf">
            <Icon :name="dlKey === 'dxf' ? 'refresh' : 'download'" :size="15" :class="{ spin: dlKey === 'dxf' }" /><span>DXF (CAD)</span>
          </button>
          <button class="btn btn-sm" :disabled="!curVersion?.files?.stl" title="剖面图：沿 X/Y/Z 平面（或 3D 剖切当前位置）精确剖切模型，生成带 45° 剖面线、尺寸与标题栏的 2D 剖面图，可下载 SVG / DXF / PDF" @click="modal = 'section'">
            <Icon name="layers" :size="15" /><span>剖面图</span>
          </button>
          <button class="btn btn-sm" title="UG 制图式 3D→2D 高级工程图：四视图 / 剖视图 / 局部放大 / 孔表 / 形位公差 / 明细栏 BOM，多页 SVG / DXF / PDF" @click="openStudio('drawingadv')">
            <Icon name="doc" :size="15" /><span>高级工程图</span>
          </button>
          <button class="btn btn-sm" :disabled="!hasFlat" title="查看/下载钣金展开图" @click="modal = 'flat'">
            <Icon name="layers" :size="15" /><span>展开图</span>
          </button>
          <span class="vsep"></span>
          <button class="btn btn-sm" :disabled="!curVersion?.files?.stl || dlKey === 'stl'" title="下载 STL 模型" @click="downloadModel('stl')">
            <Icon :name="dlKey === 'stl' ? 'refresh' : 'download'" :size="15" :class="{ spin: dlKey === 'stl' }" /><span>STL</span>
          </button>
          <button class="btn btn-sm" :disabled="!curVersion?.files?.step || dlKey === 'step'" title="下载 STEP 模型（可导入 SolidWorks / UG / Fusion 等）" @click="downloadModel('step')">
            <Icon :name="dlKey === 'step' ? 'refresh' : 'download'" :size="15" :class="{ spin: dlKey === 'step' }" /><span>STEP</span>
          </button>
          <button class="btn btn-sm" title="查看/编辑参数化脚本" @click="modal = 'code'">
            <Icon name="code" :size="15" /><span>脚本</span>
          </button>
          <span class="vsep"></span>
          <button class="btn btn-sm" title="生成只读分享链接 / 二维码，把当前版本发给同事或客户查看" @click="openShare">
            <Icon name="share" :size="15" /><span>分享</span>
          </button>
          <button class="btn btn-sm" :disabled="proj.versions.length < 2" title="对比任意两个版本的尺寸、孔位与脚本差异" @click="openCompare()">
            <Icon name="compare" :size="15" /><span>对比</span>
          </button>
          <button class="btn btn-sm btn-more" :class="{ on: moreOpen }" title="更多导出与操作" @click="openMore">
            <Icon name="more" :size="15" /><span>更多</span><Icon name="chevron" :size="12" style="transform: rotate(90deg)" />
          </button>
        </div>
      </header>

      <!-- 移动端面板切换（桌面端隐藏） -->
      <nav class="m-switch no-bar">
        <button :class="{ on: mPane === 'model' }" @click="mShowModel()"><Icon name="cube" :size="15" /><span>3D 模型</span></button>
        <button :class="{ on: mPane === 'panel' && tab === 'chat' }" @click="mShowPanel('chat')"><Icon name="chat" :size="15" /><span>AI 对话</span></button>
        <button :class="{ on: mPane === 'panel' && tab === 'versions' }" @click="mShowPanel('versions')"><Icon name="history" :size="15" /><span>版本</span><em>{{ proj.versions.length }}</em></button>
        <button :class="{ on: mPane === 'panel' && tab === 'params' }" @click="mShowPanel('params')"><Icon name="sliders" :size="15" /><span>参数</span></button>
        <button :class="{ on: mPane === 'panel' && tab === 'analysis' }" @click="mShowPanel('analysis')"><Icon name="flask" :size="15" /><span>分析</span></button>
        <button :class="{ on: mPane === 'panel' && tab === 'spec' }" @click="mShowPanel('spec')"><Icon name="doc" :size="15" /><span>规格</span></button>
      </nav>

      <!-- 主体 -->
      <div class="ws-body">
        <section class="stage" :class="{ 'm-hide': mPane !== 'model' }">
          <div class="viewer-card card">
            <StlViewer ref="viewerRef" :url="displayViewerUrl" :loading="busy || loading || paramRebuilding" :highlight="hlOverlay" :pick-url="pickUrl" :appearance="appearance" @loaded="onViewerDone" @error="onViewerDone" @pick="onViewerPick" @section="viewerSection = $event" />
            <!-- 浮动模型树（UG / Pro/E 风格，停靠 3D 视区左侧） -->
            <div v-if="!previewMode && !studioOpen" class="tree-dock" :class="{ collapsed: treeCollapsed }">
              <div v-show="!treeCollapsed" class="tree-dock-panel">
                <FeatureTreePanel ref="treeRef" :pid="proj.id" :version="proj.current_version" @select="onTreeSelect" @collapse="treeCollapsed = true" />
              </div>
              <button v-if="treeCollapsed" class="tree-dock-open" title="展开特征树" @click="treeCollapsed = false">
                <Icon name="layers" :size="15" /><span>特征树</span>
                <i v-if="treeSel" class="tree-dock-dot" :style="{ background: treeSel.color }"></i>
              </button>
            </div>
            <!-- 拾取动作条：点选 3D 模型的面/边后出现在右上角 -->
            <div v-if="viewerPick && !previewMode && !studioPv" class="pick-bar">
              <span class="pick-info" :title="viewerPick.tags && viewerPick.tags.length ? '标签：' + viewerPick.tags.join('、') : undefined">
                <Icon name="target" :size="13" />
                <b>{{ pickLabel }}</b>
                <em v-if="viewerPick.tags && viewerPick.tags.length">{{ viewerPick.tags.join('、') }}</em>
                <span class="mono dim">{{ pickCoord(viewerPick) }}</span>
              </span>
              <template v-if="pickIsEdge">
                <button class="btn btn-sm" title="对拾取的边做倒圆角（可在工作室里改半径）" @click="openStudio('direct', 'fillet')"><Icon name="ruler" :size="14" /><span>倒圆</span></button>
                <button class="btn btn-sm" title="对拾取的边做倒角（可在工作室里改倒角距离）" @click="openStudio('direct', 'chamfer')"><Icon name="ruler" :size="14" /><span>倒角</span></button>
                <button class="btn btn-sm" title="沿起点→终点渐变半径倒圆角（可变圆角）" @click="openStudio('direct', 'variable_fillet')"><Icon name="ruler" :size="14" /><span>可变圆角</span></button>
                <button class="btn btn-sm" title="按矢量平移拾取的直线边（相邻两平面随之延伸/修剪）" @click="openStudio('direct', 'move_edge')"><Icon name="edges" :size="14" /><span>移动边</span></button>
                <button class="btn btn-sm" title="沿两侧平面的角平分线方向偏置拾取的直线边" @click="openStudio('direct', 'offset_edge')"><Icon name="edges" :size="14" /><span>偏置边</span></button>
                <button class="btn btn-sm" title="沿板面直线边生成折弯法兰（钣金折边）" @click="openStudio('direct', 'sheet_flange')"><Icon name="box" :size="14" /><span>边法兰</span></button>
                <button class="btn btn-sm" title="沿边扫掠：把拾取的边作为路径，再拾取一个平面作为截面，沿相切边链/圆弧/圆环扫掠成实体" @click="openStudio('direct', 'sweep_along')"><Icon name="rotate" :size="14" /><span>沿边扫掠</span></button>
              </template>
              <template v-if="pickIsPlane">
                <button class="btn btn-sm" title="在拾取的平面上打孔（可选沉头/埋头/螺纹孔/通孔）" @click="openStudio('direct', 'hole')"><Icon name="target" :size="14" /><span>打孔</span></button>
                <button class="btn btn-sm" title="把拾取的平面沿法线推拉偏移" @click="openStudio('direct', 'push_pull')"><Icon name="layers" :size="14" /><span>推拉</span></button>
                <button class="btn btn-sm" title="让拾取的平面绕坐标轴倾斜一个角度（旋转面）" @click="openStudio('direct', 'rotate_face')"><Icon name="edit" :size="14" /><span>倾斜</span></button>
                <button class="btn btn-sm" title="把拾取的平面替换到新的位置" @click="openStudio('direct', 'replace_face')"><Icon name="edit" :size="14" /><span>替换面</span></button>
                <button class="btn btn-sm" title="复制拾取的平面并按位移粘贴到新位置（加料或切除）" @click="openStudio('direct', 'copy_face')"><Icon name="copy" :size="14" /><span>复制面</span></button>
                <button class="btn btn-sm" title="以拾取的平面为镜像面对镜像" @click="openStudio('direct', 'mirror')"><Icon name="layers" :size="14" /><span>镜像</span></button>
                <button class="btn btn-sm" title="面间放样/混合：依次拾取两个平面截面，在它们之间生成放样过渡体" @click="openStudio('direct', 'loft_faces')"><Icon name="layers" :size="14" /><span>放样/混合</span></button>
              </template>
              <template v-if="pickIsFace">
                <button class="btn btn-sm" title="按矢量平移拾取的面：平面沿法向分量移动，完整圆柱孔/凸台整体平移" @click="openStudio('direct', 'move_face')"><Icon name="rotate" :size="14" /><span>移动面</span></button>
                <button class="btn btn-sm" title="依次拾取两个相邻的面，在公共边上生成圆角过渡（面倒圆）" @click="openStudio('direct', 'blend_faces')"><Icon name="ruler" :size="14" /><span>面倒圆</span></button>
                <button class="btn btn-sm" title="偏置拾取的面：平面推拉偏移，完整圆柱面改变孔/凸台半径" @click="openStudio('direct', 'offset_region')"><Icon name="layers" :size="14" /><span>偏置区域</span></button>
                <button class="btn btn-sm" title="曲面加厚：把拾取的面（含圆角/圆柱/球面等曲面）沿法向加厚成实体并合并或切除" @click="openStudio('direct', 'thicken_face')"><Icon name="layers" :size="14" /><span>曲面加厚</span></button>
                <button v-if="pickIsCylinder" class="btn btn-sm" title="把拾取的圆柱孔或圆柱凸台复制到阵列/镜像位置" @click="openStudio('direct', 'pattern_face')"><Icon name="layers" :size="14" /><span>阵列面</span></button>
                <button class="btn btn-sm" title="删除拾取的面并自动愈合（通孔/盲孔/凸台/圆角/倒角等）" @click="openStudio('direct', 'delete_face')"><Icon name="close" :size="14" /><span>删除面</span></button>
                <button v-if="pickIsBlend" class="btn btn-sm" title="删除拾取的圆角（圆柱面）或倒角（平面），恢复尖角" @click="openStudio('direct', 'delete_blend')"><Icon name="edges" :size="14" /><span>删圆角</span></button>
                <button v-if="pickIsBlend" class="btn btn-sm" title="调整拾取的圆角半径或倒角距离" @click="openStudio('direct', 'resize_blend')"><Icon name="ruler" :size="14" /><span>改圆角</span></button>
                <button class="btn btn-sm" title="以拾取的面作为开口抽壳" @click="openStudio('direct', 'shell')"><Icon name="box" :size="14" /><span>抽壳</span></button>
              </template>
              <button v-if="pickIsFace && pickCanDraft" class="btn btn-sm" title="对拾取的面拔模（可改角度/脱模方向/中性面）" @click="openStudio('direct', 'draft')"><Icon name="ruler" :size="14" /><span>拔模</span></button>
              <button class="btn btn-sm" title="打开直接编辑（拾取驱动）" @click="openStudio('direct', '')"><Icon name="wrench" :size="14" /><span>直接编辑</span></button>
              <button class="btn btn-sm" title="把拾取元素带入 AI 对话上下文，让 AI 针对该元素修改" @click="usePickInChat"><Icon name="chat" :size="14" /><span>问 AI</span></button>
              <button class="btn btn-sm btn-icon btn-ghost" title="取消拾取" @click="viewerRef?.clearSel()"><Icon name="close" :size="14" /></button>
            </div>
            <div v-if="previewMode" class="preview-bar">
              <span class="badge badge-brand"><Icon name="eye" :size="13" />正在预览 {{ previewMode.label }}（非当前结构模型）</span>
              <button class="btn btn-sm" @click="backToCurrent"><Icon name="back" :size="14" />返回当前模型</button>
            </div>
            <!-- 工作室预览标记：主 3D 视图正在显示未应用的修改 -->
            <div v-if="studioPv && !previewMode" class="pv-flag" title="当前 3D 视图显示的是高级编辑工作室的预览，尚未应用为新版本">
              <Icon name="eye" :size="13" /><b>预览中</b><span class="dim">{{ studioPv.title || '未应用的修改' }}</span>
            </div>
            <!-- 高级编辑工作室：左侧浮动面板（与特征树同位，不遮挡右侧 3D 操作） -->
            <EditStudioModal
              v-if="studioOpen"
              ref="studioRef"
              :pid="proj.id"
              :version="proj.current_version"
              :versions="proj.versions"
              :pick="studioPv ? null : viewerPick"
              :initial-tab="studioTab"
              :initial-op="studioOp"
              :appearance="appearance"
              @close="closeStudio"
              @applied="onStudioApplied"
              @appearance="onStudioAppearance"
              @preview="onStudioPreview"
            />
          </div>

          <div class="stats card">
            <div class="stat">
              <span>外形尺寸</span>
              <b class="mono">{{ bbox.length ? `${fmtNum(bbox[0])} × ${fmtNum(bbox[1])} × ${fmtNum(bbox[2])} mm` : '—' }}</b>
            </div>
            <div class="stat">
              <span>体积</span>
              <b class="mono">{{ meta.volume ? fmtNum(meta.volume / 1000, 2) + ' cm³' : '—' }}</b>
            </div>
            <div class="stat">
              <span>实体数</span>
              <b class="mono">{{ meta.solids ?? '—' }}</b>
            </div>
            <div class="stat">
              <span>几何检查</span>
              <b><span v-for="g in geomBadges" :key="g.text" class="badge" :class="g.cls" style="height: 21px; font-size: 11.5px">{{ g.text }}</span></b>
            </div>
            <div class="stat grow-stat">
              <span>当前版本 v{{ curVersion?.version ?? proj.current_version }}</span>
              <b class="ellipsis" :title="curVersion?.note">{{ curVersion?.note || '—' }}</b>
            </div>
          </div>
        </section>

        <aside v-show="!sideCollapsed" class="side card" :class="{ 'm-hide': mPane !== 'panel' }">
          <div class="tabs">
            <button :class="{ on: tab === 'chat' }" title="AI 对话修改模型" @click="setTab('chat')"><Icon name="chat" :size="15" /><span>对话</span></button>
            <button :class="{ on: tab === 'versions' }" title="版本历史" @click="setTab('versions')"><Icon name="history" :size="15" /><span>版本</span><em>{{ proj.versions.length }}</em></button>
            <button :class="{ on: tab === 'params' }" title="参数化驱动：拖动滑块直接改尺寸并重新生成" @click="setTab('params')"><Icon name="sliders" :size="15" /><span>参数</span></button>
            <button :class="{ on: tab === 'analysis' }" title="材料 / 工艺 / 成本 / DFM 分析与审图报告" @click="setTab('analysis')"><Icon name="flask" :size="15" /><span>分析</span></button>
            <button :class="{ on: tab === 'spec' }" title="外观方案规格" @click="setTab('spec')"><Icon name="doc" :size="15" /><span>规格</span></button>
            <button class="side-toggle" title="向右收起面板" @click="sideCollapsed = true"><Icon name="chevron" :size="14" /></button>
          </div>
          <div class="side-body">
            <ChatPanel
              v-show="tab === 'chat'"
              :messages="proj.messages"
              :concepts="proj.concepts"
              :cat="cat"
              :busy="busy"
              :busy-label="busyLabel"
              :confirming-id="confirmingId"
              :previewing-id="previewingId"
              :pick="previewMode ? null : viewerPick"
              :version="proj.current_version"
              @send="onSend"
              @confirm="onConfirm"
              @preview="onPreview"
            />

            <div v-if="tab === 'versions'" class="scrollpane">
              <VersionPanel :versions="proj.versions" :current-version="proj.current_version" :name="proj.name" :busy="restoring || busy" @restore="onRestore" @compare="openCompare" />
            </div>

            <div v-if="visited.params" v-show="tab === 'params'" class="scrollpane">
              <ParamPanel
                :pid="proj.id"
                :version="proj.current_version"
                :busy="busy"
                @updated="onParamUpdated"
                @rebuilding="onParamRebuilding"
              />
            </div>

            <div v-if="visited.analysis" v-show="tab === 'analysis'" class="scrollpane">
              <AnalysisPanel :pid="proj.id" :version="proj.current_version" :versions="proj.versions" :project-name="proj.name" />
            </div>

            <div v-if="tab === 'spec'" class="scrollpane">
              <div v-if="specKeys.length" class="spec">
                <div v-if="spec.product || spec.description" class="sp-head">
                  <div class="sp-prod">{{ spec.product || '当前外观方案规格' }}</div>
                  <div v-if="spec.description" class="dim">{{ spec.description }}</div>
                </div>
                <div class="sp-grid">
                  <div class="sp-item"><span>外形尺寸</span><b>{{ specOverall.length != null ? `${fmtNum(specOverall.length)} × ${fmtNum(specOverall.width)} × ${fmtNum(specOverall.height)} mm` : '—' }}</b></div>
                  <div class="sp-item"><span>壁厚 / 板厚</span><b>{{ spec.wall != null ? fmtNum(spec.wall) + ' mm' : '—' }}</b></div>
                  <div class="sp-item"><span>建议材质</span><b>{{ spec.material || '—' }}</b></div>
                  <div class="sp-item"><span>外观配色</span><b>{{ spec.color || '—' }}</b></div>
                </div>

                <div v-if="specPcb" class="sp-sec">
                  <div class="sp-label">PCB 尺寸</div>
                  <div class="sp-pcb">
                    <span v-if="specPcb.length != null || specPcb.width != null" class="badge">PCB {{ fmtNum(specPcb.length as number) }} × {{ fmtNum(specPcb.width as number) }}<template v-if="specPcb.thickness != null"> × {{ fmtNum(specPcb.thickness as number) }}</template> mm</span>
                    <span v-if="specPcb.z_bottom != null" class="badge">离底 {{ fmtNum(specPcb.z_bottom as number) }} mm</span>
                    <span v-if="Array.isArray(specPcb.mounting_holes) && specPcb.mounting_holes.length" class="badge">{{ (specPcb.mounting_holes as unknown[]).length }} 个安装孔</span>
                    <span v-for="(cn, i) in (Array.isArray(specPcb.connectors) ? specPcb.connectors as Array<Record<string, unknown>> : [])" :key="'cn' + i" class="badge badge-brand">{{ cn.name || '接口' }} · {{ cn.edge || '' }} · {{ fmtNum(cn.w as number) }}×{{ fmtNum(cn.h as number) }}</span>
                  </div>
                </div>

                <div v-if="specFeatures.length" class="sp-sec">
                  <div class="sp-label">外观特征（{{ specFeatures.length }}）</div>
                  <div v-for="(f, i) in specFeatures" :key="'f' + i" class="sp-feat">
                    <div class="sp-feat-h">
                      <b>{{ f.name || ('特征 ' + (i + 1)) }}</b>
                      <span v-if="f.face" class="badge">{{ f.face }}</span>
                      <span v-if="f.w != null || f.h != null" class="dim mono">{{ fmtNum(f.w as number) }} × {{ fmtNum(f.h as number) }} mm</span>
                    </div>
                    <div v-if="featExtra(f)" class="muted small">{{ featExtra(f) }}</div>
                  </div>
                </div>

                <div v-if="specNotes.length" class="sp-sec">
                  <div class="sp-label">设计说明</div>
                  <ul class="sp-notes"><li v-for="(n, i) in specNotes" :key="'n' + i">{{ n }}</li></ul>
                </div>
              </div>
              <div v-else class="spec-empty">
                <Icon name="doc" :size="26" />
                <b>还没有外观方案规格</b>
                <p v-if="cat.supports_concept">在「AI 对话」中切换到 <b>先出外观方案</b> 模式，生成并确认外观方案后，这里会显示产品尺寸、PCB 布局、外观特征等详细规格。</p>
                <p v-else>当前分类没有外观方案流程，直接描述修改要求即可；模型的尺寸参数可在「脚本」中查看和编辑。</p>
              </div>

              <div v-if="tplParams.length" class="sp-sec">
                <div class="sp-label">模板参数</div>
                <div class="sp-tpl">
                  <span v-for="[k, v] in tplParams" :key="k" class="badge"><b>{{ k }}</b> = {{ fmtVal(v) }}</span>
                </div>
              </div>

              <div class="sp-sec">
                <div class="sp-label">几何信息</div>
                <div class="sp-geo mono">
                  <div><span>包围盒</span>{{ bbox.length ? bbox.map((x) => fmtNum(x, 2)).join(' × ') + ' mm' : '—' }}</div>
                  <div><span>体积</span>{{ meta.volume ? fmtNum(meta.volume, 1) + ' mm³（' + fmtNum(meta.volume / 1000, 3) + ' cm³）' : '—' }}</div>
                  <div><span>实体数</span>{{ meta.solids ?? '—' }}</div>
                  <div v-if="meta.flat !== undefined"><span>钣金展开</span>{{ meta.flat ? '已生成' : '无' }}</div>
                </div>
              </div>
            </div>
          </div>
        </aside>
        <!-- 右侧面板收起后的窄条，点击展开 -->
        <button v-if="sideCollapsed" class="side-open" title="展开右侧面板（对话 / 版本 / 参数 / 分析 / 规格）" @click="sideCollapsed = false">
          <Icon name="chevron" :size="14" style="transform: rotate(180deg)" />
          <span>展开面板</span>
          <i v-if="busy" class="side-open-dot"></i>
        </button>
      </div>

      <!-- 2D 工程图 -->
      <SvgModal
        v-if="modal === 'drawing' && curVersion?.drawing_url"
        :title="`2D 工程图 · v${curVersion.version}`"
        :subtitle="proj.name"
        :url="curVersion.drawing_url"
        :downloads="drawingDownloads"
        @close="modal = ''"
      />

      <!-- 剖面图（3D 剖切 → 2D 剖面图，与 3D 视区「剖切」联动） -->
      <SectionViewModal
        v-if="modal === 'section' && curVersion"
        :pid="proj.id"
        :version="curVersion.version"
        :name="proj.name"
        :initial="viewerSection && viewerSection.enabled ? { axis: viewerSection.axis, pos: viewerSection.pos } : null"
        @close="modal = ''"
      />

      <!-- 展开图 -->
      <SvgModal
        v-if="modal === 'flat' && curVersion?.flat_svg_url"
        :title="`钣金展开图 · v${curVersion.version}`"
        :subtitle="`${proj.name} · 下料尺寸以展开图为准，折弯系数见脚本 K_FACTOR`"
        :url="curVersion.flat_svg_url"
        :downloads="flatDownloads"
        @close="modal = ''"
      />
      <teleport v-else-if="modal === 'flat' && curVersion && curVersion.dxf_url" to="body">
        <div class="modal-mask" @click.self="modal = ''">
          <div class="modal" style="width: 460px">
            <div class="modal-head"><Icon name="layers" :size="18" /><h3>钣金展开图</h3><button class="btn btn-sm btn-icon" @click="modal = ''"><Icon name="close" :size="16" /></button></div>
            <div class="modal-body">
              <p class="dim">该版本已生成 DXF 展开图文件，可直接下载用于激光切割/下料。</p>
              <div class="row" style="margin-top: 12px; gap: 8px">
                <button v-for="d in flatDownloads" :key="d.label" class="btn btn-primary" @click="downloadFile(d.url, d.filename).catch((e) => toast(e?.message || '下载失败', 'error'))">
                  <Icon name="download" :size="15" />{{ d.label }}
                </button>
              </div>
            </div>
          </div>
        </div>
      </teleport>

      <!-- 脚本 -->
      <CodeModal
        v-if="modal === 'code'"
        :pid="proj.id"
        :version="proj.current_version"
        :code="proj.code"
        @close="modal = ''"
        @done="onCodeDone"
      />

      <!-- 分享 -->
      <ShareModal
        v-if="shareOpen"
        :pid="proj.id"
        :project-name="proj.name"
        :versions="proj.versions"
        :current-version="proj.current_version"
        @close="shareOpen = false"
      />

      <!-- 版本对比 -->
      <CompareModal
        v-if="cmpOpen"
        :pid="proj.id"
        :versions="proj.versions"
        :current-version="proj.current_version"
        :initial-a="cmpA"
        :initial-b="cmpB"
        @close="cmpOpen = false"
      />

      <!-- 另存为模板 -->
      <teleport to="body">
        <div v-if="tplOpen" class="modal-mask" @mousedown.self="tplOpen = false">
          <div class="modal" style="width: 460px">
            <div class="modal-head">
              <Icon name="template" :size="18" />
              <h3>另存为我的模板</h3>
              <button class="btn btn-sm btn-icon btn-ghost" @click="tplOpen = false"><Icon name="close" :size="16" /></button>
            </div>
            <div class="modal-body" style="display: flex; flex-direction: column; gap: 12px">
              <div>
                <div class="dim" style="font-size: 13px; line-height: 1.6">将当前版本的参数化脚本（v{{ proj.current_version }}）保存为可复用模板，之后可在模板库「我的模板」里改参数快速生成，也支持批量生成。</div>
              </div>
              <label class="tpl-field">
                <span>模板名称</span>
                <input v-model="tplName" class="input" maxlength="80" placeholder="例如：我的温控器外壳" @keyup.enter="saveTpl" />
              </label>
              <label class="tpl-field">
                <span>模板说明（可选）</span>
                <textarea v-model="tplDesc" class="textarea" rows="2" maxlength="300" placeholder="适用场景、关键尺寸说明等"></textarea>
              </label>
            </div>
            <div class="modal-foot">
              <button class="btn" @click="tplOpen = false">取消</button>
              <button class="btn btn-primary" :disabled="tplBusy" @click="saveTpl">
                <Icon v-if="tplBusy" name="refresh" :size="15" class="spin" /><Icon v-else name="save" :size="15" />{{ tplBusy ? '保存中…' : '保存模板' }}
              </button>
            </div>
          </div>
        </div>
      </teleport>

      <!-- 更多导出菜单 -->
      <teleport to="body">
        <div v-if="moreOpen" class="more-mask" @click="moreOpen = false"></div>
        <div v-if="moreOpen" class="more-menu card" :style="{ top: moreTop + 'px', right: moreRight + 'px' }">
          <div class="mm-title"><Icon name="package" :size="13" />导出与更多</div>
          <button v-for="f in extraFiles" :key="f.key" class="mm-item" :disabled="!f.url || !!dlKey" :title="f.hint" @click="dlExtra(f.url, f.fallback, f.label, f.key)">
            <Icon :name="dlKey === f.key ? 'refresh' : f.icon" :size="16" :class="{ spin: dlKey === f.key }" />
            <span class="mm-txt"><b>{{ f.label }}</b><em>{{ f.url ? f.hint : '当前版本无此文件' }}</em></span>
          </button>
          <div class="mm-sep"></div>
          <button class="mm-item" title="把当前模型另存为参数化模板，可从模板库再次实例化" @click="openSaveTpl">
            <Icon name="template" :size="16" /><span class="mm-txt"><b>另存为我的模板</b><em>按当前脚本与参数创建一个模板</em></span>
          </button>
          <button class="mm-item" :disabled="!!dlKey" title="导出完整项目备份 JSON，可在项目中心导入恢复" @click="downloadBackup">
            <Icon :name="dlKey === 'backup' ? 'refresh' : 'download'" :size="16" :class="{ spin: dlKey === 'backup' }" /><span class="mm-txt"><b>导出项目备份</b><em>.cadforge.json（含全部版本）</em></span>
          </button>
        </div>
      </teleport>
    </template>
  </div>
</template>

<style scoped>
.ws { height: 100vh; display: flex; flex-direction: column; overflow: hidden; background: transparent; }
.ws-state { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 12px; color: var(--text-2); font-size: 14px; }
.ws-state.err { color: var(--err); }

.ws-head { display: flex; align-items: center; gap: 8px; height: 58px; padding: 0 16px; background: var(--glass); backdrop-filter: blur(18px) saturate(1.4); -webkit-backdrop-filter: blur(18px) saturate(1.4); border-bottom: 1px solid var(--border); flex-shrink: 0; position: relative; z-index: 5; }
.cat-ic { width: 34px; height: 34px; border-radius: 10px; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
.title-wrap { display: flex; align-items: center; gap: 2px; min-width: 0; max-width: 340px; }
.pname { font-size: 16px; cursor: text; }
.name-input { height: 32px; width: 260px; font-size: 15px; font-weight: 600; padding: 0 8px; }
.cat-badge { font-weight: 600; }
.hactions { display: flex; align-items: center; gap: 6px; }
.vsep { width: 1px; height: 20px; background: var(--border); margin: 0 2px; }
.btn-dxf { background: rgba(99, 102, 241, 0.18); border-color: rgba(129, 140, 248, 0.55); color: #c7d2fe; }
.btn-dxf:hover:not(:disabled) { background: rgba(99, 102, 241, 0.32); border-color: rgba(129, 140, 248, 0.8); color: #fff; }
.btn-studio { background: linear-gradient(135deg, rgba(56, 189, 248, 0.2), rgba(129, 140, 248, 0.24)); border-color: rgba(125, 211, 252, 0.5); color: #dbeafe; font-weight: 600; }
.btn-studio:hover:not(:disabled) { background: linear-gradient(135deg, rgba(56, 189, 248, 0.32), rgba(129, 140, 248, 0.4)); border-color: rgba(125, 211, 252, 0.85); color: #fff; }
.btn-studio :deep(svg) { color: #7dd3fc; }

/* 拾取动作条（3D 视区右上角） */
.pick-bar { position: absolute; right: 12px; top: 12px; z-index: 8; display: flex; flex-wrap: wrap; align-items: center; justify-content: flex-end; gap: 5px; max-width: calc(100% - 300px); padding: 5px 6px; border-radius: 12px; background: rgba(10, 15, 29, 0.86); backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px); border: 1px solid rgba(251, 191, 36, 0.4); box-shadow: 0 10px 28px rgba(0, 0, 0, 0.4); }
.pick-info { display: inline-flex; align-items: center; gap: 5px; flex-wrap: wrap; font-size: 12px; color: var(--text); padding: 0 4px; min-width: 0; }
.pick-info :deep(svg) { color: #fbbf24; flex-shrink: 0; }
.pick-info b { font-weight: 650; white-space: nowrap; }
.pick-info em { font-style: normal; font-size: 11px; color: #c7d2fe; background: rgba(99, 102, 241, 0.25); border: 1px solid rgba(129, 140, 248, 0.45); border-radius: 999px; padding: 1px 6px; white-space: nowrap; }
.pick-info .mono { font-size: 11px; white-space: nowrap; }
.pick-bar .btn { height: 28px; padding: 0 8px; font-size: 12px; background: rgba(148, 163, 184, 0.14); border-color: rgba(148, 163, 184, 0.22); color: var(--text); }
.pick-bar .btn:hover { background: rgba(148, 163, 184, 0.26); border-color: rgba(148, 163, 184, 0.4); color: #fff; }
.pick-bar .btn-icon { width: 28px; padding: 0; }

.ws-body { flex: 1; min-height: 0; display: flex; gap: 10px; padding: 10px; }
.stage { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 10px; min-height: 0; }
.viewer-card { flex: 1; min-height: 0; overflow: hidden; position: relative; background: var(--viewer-bg); border-color: rgba(148, 163, 184, 0.16); }
.preview-bar { position: absolute; left: 12px; top: 12px; display: flex; align-items: center; gap: 8px; z-index: 6; background: rgba(10, 15, 29, 0.86); backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px); padding: 4px 6px 4px 4px; border-radius: 12px; border: 1px solid rgba(129, 140, 248, 0.35); }
.preview-bar .badge { background: rgba(99, 102, 241, 0.32); border-color: rgba(129, 140, 248, 0.6); color: #e0e7ff; height: 28px; }
.preview-bar .btn { background: rgba(148, 163, 184, 0.16); border-color: transparent; color: var(--text); }
.preview-bar .btn:hover { background: rgba(148, 163, 184, 0.26); }
/* 浮动特征树：停靠在 3D 视区左上，底部留出比例尺与提示条 */
.tree-dock { position: absolute; left: 12px; top: 12px; bottom: 60px; width: 272px; z-index: 7; display: flex; flex-direction: column; align-items: flex-start; pointer-events: none; }
.tree-dock-panel { width: 100%; height: 100%; min-height: 0; pointer-events: auto; }
.tree-dock-open { pointer-events: auto; display: inline-flex; align-items: center; gap: 6px; height: 32px; padding: 0 11px; border-radius: 10px; border: 1px solid rgba(148, 163, 184, 0.26); background: rgba(10, 15, 29, 0.82); backdrop-filter: blur(14px) saturate(1.25); -webkit-backdrop-filter: blur(14px) saturate(1.25); color: #dbe4f5; font-size: 12.5px; cursor: pointer; box-shadow: 0 8px 22px rgba(0, 0, 0, 0.38); transition: border-color 0.14s, color 0.14s; }
.tree-dock-open:hover { border-color: rgba(125, 211, 252, 0.55); color: #fff; }
.tree-dock-open :deep(svg) { color: #38bdf8; }
.tree-dock-dot { width: 8px; height: 8px; border-radius: 50%; box-shadow: 0 0 6px currentColor; }

.stats { display: flex; align-items: center; gap: 0; padding: 10px 6px; flex-shrink: 0; background: linear-gradient(180deg, rgba(23, 32, 56, 0.72), rgba(13, 19, 36, 0.82)); }
.stat { display: flex; flex-direction: column; gap: 2px; padding: 0 14px; border-right: 1px solid var(--border); min-width: 0; }
.stat:last-child { border-right: 0; }
.stat > span { font-size: 11.5px; color: var(--text-3); }
.stat > b { font-size: 13px; font-weight: 600; display: flex; gap: 5px; align-items: center; white-space: nowrap; }
.grow-stat { flex: 1; min-width: 0; border-right: 0; }
.grow-stat > b { display: block; font-weight: 500; color: var(--text-2); font-size: 12.5px; }

.side { width: 440px; flex-shrink: 0; display: flex; flex-direction: column; min-height: 0; overflow: hidden; background: linear-gradient(180deg, rgba(21, 30, 54, 0.88), rgba(11, 17, 32, 0.94)); }
.side-toggle { flex: 0 0 30px !important; width: 30px; color: var(--text-3) !important; }
.side-toggle:hover { color: #fff !important; }
.side-open {
  flex: 0 0 30px; align-self: stretch; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 8px;
  padding: 12px 0; border-radius: 12px; cursor: pointer;
  border: 1px solid var(--border); background: linear-gradient(180deg, rgba(21, 30, 54, 0.88), rgba(11, 17, 32, 0.94));
  color: var(--text-2); transition: border-color 0.14s, color 0.14s, background 0.14s;
}
.side-open:hover { border-color: var(--brand-line); color: #fff; background: linear-gradient(180deg, rgba(30, 41, 72, 0.92), rgba(14, 21, 40, 0.96)); }
.side-open :deep(svg) { color: var(--brand-2); }
.side-open span { writing-mode: vertical-rl; letter-spacing: 3px; font-size: 12px; font-weight: 600; }
.side-open-dot { width: 7px; height: 7px; border-radius: 50%; background: #38bdf8; box-shadow: 0 0 6px #38bdf8; }
.pv-flag { position: absolute; right: 12px; top: 12px; z-index: 7; display: inline-flex; align-items: center; gap: 5px; max-width: calc(100% - 300px); height: 30px; padding: 0 10px; border-radius: 10px; font-size: 12px; color: #fde68a; background: rgba(10, 15, 29, 0.86); backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px); border: 1px solid rgba(251, 191, 36, 0.42); box-shadow: 0 8px 22px rgba(0, 0, 0, 0.36); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.pv-flag b { font-weight: 650; flex-shrink: 0; }
.pv-flag span { overflow: hidden; text-overflow: ellipsis; color: #fef3c7; }
.btn-more { display: inline-flex; align-items: center; gap: 4px; }
.btn-more.on { background: var(--brand-soft); border-color: var(--brand-line); color: #fff; }
.more-mask { position: fixed; inset: 0; z-index: 90; }
.more-menu { position: fixed; z-index: 91; width: 300px; max-width: calc(100vw - 16px); padding: 8px; display: flex; flex-direction: column; gap: 2px; box-shadow: 0 22px 60px rgba(0, 0, 0, 0.6), 0 0 0 1px rgba(129, 140, 248, 0.25); background: linear-gradient(180deg, rgba(24, 34, 62, 0.98), rgba(12, 18, 34, 0.99)); border-radius: 14px; }
.mm-title { display: flex; align-items: center; gap: 6px; font-size: 11.5px; font-weight: 650; color: var(--text-3); letter-spacing: 0.04em; padding: 4px 8px 6px; }
.mm-item { display: flex; align-items: flex-start; gap: 10px; padding: 8px 9px; border: 0; border-radius: 10px; background: transparent; color: var(--text); text-align: left; cursor: pointer; transition: background 0.14s; }
.mm-item:hover:not(:disabled) { background: rgba(148, 163, 184, 0.12); }
.mm-item:disabled { opacity: 0.42; cursor: not-allowed; }
.mm-item > svg { flex-shrink: 0; margin-top: 2px; color: var(--brand-2); }
.mm-txt { display: flex; flex-direction: column; gap: 1px; min-width: 0; }
.mm-txt b { font-size: 13.5px; font-weight: 600; }
.mm-txt em { font-style: normal; font-size: 11.5px; color: var(--text-3); line-height: 1.4; }
.mm-sep { height: 1px; background: var(--border); margin: 5px 4px; }
.tpl-field { display: flex; flex-direction: column; gap: 6px; font-size: 13px; color: var(--text-2); font-weight: 550; }

.tabs { display: flex; padding: 6px 4px 0; gap: 0; border-bottom: 1px solid var(--border); flex-shrink: 0; }
.tabs button { flex: 1; min-width: 0; display: inline-flex; align-items: center; justify-content: center; gap: 4px; height: 40px; padding: 0 2px; border: 0; background: transparent; color: var(--text-2); font-weight: 600; font-size: 13px; cursor: pointer; border-bottom: 2px solid transparent; margin-bottom: -1px; transition: color 0.15s, border-color 0.15s; white-space: nowrap; }
.tabs button:hover { color: var(--text); }
.tabs button.on { color: #a5b4fc; border-bottom-color: #818cf8; background: linear-gradient(180deg, transparent 40%, rgba(99, 102, 241, 0.12) 100%); }
.tabs em { font-style: normal; font-size: 11.5px; background: rgba(148, 163, 184, 0.1); border: 1px solid var(--border); border-radius: 999px; padding: 0 6px; color: var(--text-3); line-height: 1.5; }
.tabs button.on em { background: rgba(99, 102, 241, 0.28); border-color: var(--brand-line); color: #c7d0ff; }
.side-body { flex: 1; min-height: 0; position: relative; display: flex; flex-direction: column; }
.side-body > :deep(.chat) { flex: 1; min-height: 0; }
.scrollpane { flex: 1; min-height: 0; overflow-y: auto; }

/* 规格 */
.spec { padding: 12px 14px 0; }
.sp-head { margin-bottom: 10px; }
.sp-prod { font-size: 15px; font-weight: 650; }
.sp-head .dim { font-size: 12.5px; margin-top: 2px; }
.sp-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
.sp-item { background: rgba(148, 163, 184, 0.07); border: 1px solid var(--border); border-radius: 10px; padding: 8px 10px; display: flex; flex-direction: column; gap: 1px; min-width: 0; }
.sp-item span { font-size: 11.5px; color: var(--text-3); }
.sp-item b { font-size: 12.5px; font-weight: 600; word-break: break-word; }
.sp-sec { margin-top: 14px; }
.sp-label { font-size: 12px; font-weight: 600; color: var(--text-3); margin-bottom: 6px; letter-spacing: 0.02em; }
.sp-pcb { display: flex; flex-wrap: wrap; gap: 5px; }
.sp-pcb .badge { height: auto; padding: 3px 8px; white-space: normal; }
.sp-feat { border: 1px solid var(--border); border-radius: 9px; padding: 7px 9px; margin-bottom: 6px; }
.sp-feat-h { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; font-size: 13px; }
.sp-feat-h .badge { height: 20px; font-size: 11.5px; }
.sp-feat-h .mono { font-size: 12px; }
.small { font-size: 12px; margin-top: 3px; line-height: 1.5; }
.sp-notes { margin: 0; padding-left: 18px; font-size: 13px; color: var(--text-2); line-height: 1.65; }
.sp-tpl { display: flex; flex-wrap: wrap; gap: 5px; }
.sp-tpl .badge { height: auto; padding: 3px 8px; white-space: normal; }
.sp-geo { background: rgba(148, 163, 184, 0.07); border: 1px solid var(--border); border-radius: 10px; padding: 9px 11px; font-size: 12.5px; display: flex; flex-direction: column; gap: 4px; }
.sp-geo div { display: flex; gap: 8px; }
.sp-geo span { color: var(--text-3); width: 76px; flex-shrink: 0; }
.spec-empty { padding: 36px 18px 10px; display: flex; flex-direction: column; align-items: center; gap: 8px; text-align: center; color: var(--text-3); }
.spec-empty b { color: var(--text-2); font-size: 14px; }
.spec-empty p { font-size: 12.5px; line-height: 1.6; max-width: 320px; }

.m-switch { display: none; }

@media (max-width: 1024px) {
  .ws { height: auto; min-height: 100vh; overflow: visible; }
  .ws-head { flex-wrap: wrap; height: auto; padding: 8px 10px; }
  .ws-body { flex-direction: column; }
  .viewer-card { height: 52vh; flex: none; }
  .side { width: 100%; height: 74vh; }
  .hactions { flex-wrap: wrap; }
}
/* 手机：整页固定高度，3D 模型 / 对话面板通过 m-switch 切换，不再上下堆叠 */
@media (max-width: 720px) {
  .ws { height: 100vh; height: 100dvh; min-height: 0; overflow: hidden; }
  .ws-head {
    flex-wrap: wrap; height: auto; gap: 4px; padding: 6px 10px;
    padding-left: calc(10px + env(safe-area-inset-left));
    padding-right: calc(10px + env(safe-area-inset-right));
  }
  .ws-head > .grow { display: none; }
  .ws-head > .badge { flex-shrink: 0; }
  .cat-ic { display: none; }
  .cat-badge { display: none; }
  .title-wrap { flex: 1 1 0; max-width: none; }
  .pname { font-size: 15px; }
  .name-input { width: 100%; min-width: 0; height: 36px; font-size: 16px; }
  .hactions {
    order: 10; flex: 1 1 100%; flex-wrap: nowrap; overflow-x: auto; gap: 6px;
    scrollbar-width: none; -webkit-overflow-scrolling: touch;
    margin: 2px -10px 0; padding: 0 10px 2px;
  }
  .hactions::-webkit-scrollbar { display: none; }
  .hactions .btn { flex-shrink: 0; }
  .vsep { display: none; }

  .m-switch {
    display: flex; gap: 4px; flex-shrink: 0; padding: 6px 8px;
    padding-left: calc(8px + env(safe-area-inset-left));
    padding-right: calc(8px + env(safe-area-inset-right));
    background: var(--glass); backdrop-filter: blur(18px) saturate(1.4); -webkit-backdrop-filter: blur(18px) saturate(1.4); border-bottom: 1px solid var(--border);
    overflow-x: auto; scrollbar-width: none; -webkit-overflow-scrolling: touch;
  }
  .m-switch::-webkit-scrollbar { display: none; }
  .m-switch.no-bar { scrollbar-width: none; }
  .m-switch button {
    flex: 1 0 auto; min-width: 0; display: inline-flex; align-items: center; justify-content: center; gap: 4px; padding: 0 11px;
    height: 38px; padding: 0 11px; border-radius: 10px; border: 1px solid transparent; background: transparent;
    color: var(--text-2); font-weight: 600; font-size: 12.5px; cursor: pointer; white-space: nowrap;
  }
  .m-switch button.on { background: var(--grad); border-color: transparent; color: #fff; box-shadow: 0 4px 14px rgba(79, 108, 255, 0.35); }
  .m-switch em { font-style: normal; font-size: 10.5px; background: rgba(148, 163, 184, 0.12); border: 1px solid var(--border); border-radius: 999px; padding: 0 5px; color: var(--text-3); line-height: 1.5; }
  .m-switch button.on em { background: rgba(255, 255, 255, 0.22); border-color: transparent; color: #fff; }

  .ws-body {
    flex-direction: column; flex: 1; min-height: 0; gap: 8px; padding: 8px;
    padding-left: calc(8px + env(safe-area-inset-left));
    padding-right: calc(8px + env(safe-area-inset-right));
    padding-bottom: calc(8px + env(safe-area-inset-bottom));
  }
  .stage.m-hide, .side.m-hide { display: none; }
  .stage { flex: 1; min-height: 0; gap: 8px; }
  .viewer-card { flex: 1 1 0; height: auto; min-height: 0; }
  .side { width: 100%; height: auto; flex: 1 1 0; min-height: 0; }
  .side .tabs { display: none; }
  .preview-bar { left: 8px; right: 8px; top: 8px; flex-wrap: wrap; }
  .pick-bar { left: 8px; right: 8px; top: 46px; max-width: none; justify-content: flex-start; }
  .pick-info .mono { display: none; }
  .tree-dock { left: 8px; top: 8px; bottom: 88px; width: min(232px, 52vw); }
  .tree-dock-open { height: 30px; padding: 0 9px; font-size: 12px; }
  .side-open, .side-toggle { display: none !important; }
  .pv-flag { left: 8px; right: 8px; top: 8px; max-width: none; }

  .stats {
    flex-wrap: nowrap; gap: 0; padding: 8px 2px; overflow-x: auto;
    scrollbar-width: none; -webkit-overflow-scrolling: touch;
  }
  .stats::-webkit-scrollbar { display: none; }
  .stat { flex-shrink: 0; padding: 0 12px; }
  .grow-stat { flex: 1 0 auto; }
}
</style>
