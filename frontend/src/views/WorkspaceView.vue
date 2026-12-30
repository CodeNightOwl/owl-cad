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
import LangSelect from '../components/LangSelect.vue'
import { tr } from '../i18n'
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
  return p.kind === 'edge' ? tr(`边 · ${p.type}`, `Edge · ${p.type}`) : tr(`面 · ${p.type}`, `Face · ${p.type}`)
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
  toast(tr('已将拾取元素带入 AI 对话上下文', 'Picked element added to the AI chat context'), 'info')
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
    toast(tr('请先返回当前模型，再进行编辑', 'Please return to the current model before editing'), 'info')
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
    toast(tr(`已创建新项目「${r.detail.name || ''}」`, `Created new project "${r.detail.name || ''}"`), 'ok')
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
    { key: 'pdf', label: tr('PDF 工程图', 'PDF Drawing'), icon: 'doc', url: v.pdf_url || '', fallback: base + '-工程图.pdf', hint: tr('矢量 PDF，可直接打印 / 发送', 'Vector PDF, ready to print / share') },
    { key: '3mf', label: tr('3MF 模型', '3MF Model'), icon: 'package', url: v.threemf_url || '', fallback: base + '.3mf', hint: tr('3D 打印切片软件用', 'For 3D printing slicer software') },
    { key: 'bom', label: tr('BOM 物料清单 (CSV)', 'BOM (CSV)'), icon: 'table', url: v.bom_url || '', fallback: base + '-BOM.csv', hint: tr('材料 / 标准件 / 外购件明细', 'Materials / standard parts / purchased parts list') },
    { key: 'zip', label: tr('打包下载 ZIP', 'Download ZIP Package'), icon: 'archive', url: v.package_url || '', fallback: base + '-all.zip', hint: tr('STL / STEP / 图纸 / BOM 全部文件', 'All files: STL / STEP / drawings / BOM') },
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
  if (m.valid === false) out.push({ text: tr('几何无效', 'Invalid geometry'), cls: 'badge-err' })
  if (m.watertight === false) out.push({ text: m.free_edges ? tr(`非水密（${m.free_edges} 条自由边）`, `Not watertight (${m.free_edges} free edges)`) : tr('非水密', 'Not watertight'), cls: 'badge-warn' })
  if (!out.length) out.push({ text: tr('几何有效 · 水密', 'Valid geometry · Watertight'), cls: 'badge-ok' })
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
  if (v.dxf_url) out.push({ label: tr('下载 DXF', 'Download DXF'), url: v.dxf_url, filename: `${p.name}-v${v.version}-展开图.dxf`, primary: true })
  if (v.flat_svg_url) out.push({ label: tr('下载 SVG', 'Download SVG'), url: v.flat_svg_url, filename: `${p.name}-v${v.version}-展开图.svg`, primary: !v.dxf_url })
  return out
})
const drawingDownloads = computed<SvgDownload[]>(() => {
  const v = curVersion.value
  const p = proj.value
  if (!v || !p || !v.drawing_url) return []
  const out: SvgDownload[] = []
  if (v.drawing_dxf_url) out.push({ label: tr('下载 DXF (CAD)', 'Download DXF (CAD)'), url: v.drawing_dxf_url, filename: `${p.name}-v${v.version}-工程图.dxf`, primary: true })
  out.push({ label: tr('下载 SVG', 'Download SVG'), url: v.drawing_url, filename: `${p.name}-v${v.version}-工程图.svg`, primary: !v.drawing_dxf_url })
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
    loadErr.value = e instanceof ApiError ? e.message : tr('加载失败', 'Failed to load')
  } finally {
    loading.value = false
  }
}

function errMsg(e: unknown, fallback?: string): string {
  return e instanceof ApiError ? e.message : (e as any)?.message || fallback || tr('操作失败', 'Operation failed')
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
  busyLabel.value = mode === 'concept' ? tr('AI 正在设计外观方案', 'AI is designing appearance concepts') : tr('AI 正在编写并验证模型', 'AI is writing and validating the model')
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
      toast(tr(`已生成新版本 v${r.version?.version}`, `New version v${r.version?.version} created`), 'ok')
    } else {
      appendMessages(r.user_message, r.assistant_message)
      if (r.concept) upsertConcept(r.concept)
      if (r.kind === 'error') toast(r.reply || tr('生成失败', 'Generation failed'), 'error')
    }
  } catch (e) {
    toast(errMsg(e, tr('请求失败', 'Request failed')), 'error')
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
  busyLabel.value = tr('AI 正在根据外观方案生成结构模型', 'AI is generating a structural model from the concept')
  tab.value = 'chat'
  try {
    const r = await api.post<ConfirmResp>(`/api/projects/${pid.value}/concepts/${c.id}/confirm`)
    if (r.changed) {
      await loadProject(true)
      toast(tr(`结构模型已生成：v${r.version?.version}`, `Structural model generated: v${r.version?.version}`), 'ok')
    } else {
      if (r.concept) upsertConcept(r.concept)
      appendMessages(r.assistant_message)
      toast(r.reply || tr('结构模型生成失败', 'Failed to generate structural model'), 'error')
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
    toast(tr('该外观方案没有可预览的模型', 'This concept has no previewable model'), 'error')
    return
  }
  previewingId.value = c.id
  clearStudioPreview()
  treeSel.value = null
  viewerPick.value = null
  const cname = c.spec?.product || '#' + c.id
  previewMode.value = { conceptId: c.id, label: tr(`外观方案 · ${cname}`, `Concept · ${cname}`) }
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
      toast(r.reply || tr(`已恢复到版本 v${version}`, `Restored to version v${version}`), 'ok')
    } else {
      toast(r.reply || tr(`当前已经是版本 v${version}`, `Already at version v${version}`), 'info')
    }
  } catch (e) {
    toast(errMsg(e, tr('恢复失败', 'Restore failed')), 'error')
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
  toast(tr(`脚本运行成功，已生成版本 v${v.version}`, `Script ran successfully, version v${v.version} created`), 'ok')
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
    toast(errMsg(e, tr('下载失败', 'Download failed')), 'error')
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
    toast(tr('已开始下载 DXF 工程图，可用 CAD 软件直接打开', 'DXF drawing download started — it opens directly in CAD software'), 'ok')
  } catch (e) {
    toast(errMsg(e, tr('下载失败', 'Download failed')), 'error')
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
    toast(tr('至少需要两个版本才能对比，先用 AI 修改一次生成新版本吧', 'At least two versions are needed to compare — make a change with AI first to create a new version'), 'info')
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
    toast(tr(`已下载${label}`, `Downloaded ${label}`), 'ok')
  } catch (e) {
    toast(errMsg(e, tr('下载失败', 'Download failed')), 'error')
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
    toast(tr('已导出项目备份（含全部版本与脚本）', 'Project backup exported (all versions and scripts included)'), 'ok')
  } catch (e) {
    toast(errMsg(e, tr('导出失败', 'Export failed')), 'error')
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
    toast(tr('请填写模板名称', 'Please enter a template name'), 'error')
    return
  }
  tplBusy.value = true
  try {
    const r = await api.post<{ ok: boolean; template: { id: string; name: string } }>(`/api/projects/${pid.value}/save-template`, {
      name: nm, description: tplDesc.value.trim(),
    })
    tplOpen.value = false
    toast(tr(`已保存为我的模板：${r.template?.name || nm}`, `Saved to My Templates: ${r.template?.name || nm}`), 'ok')
  } catch (e) {
    toast(errMsg(e, tr('保存失败', 'Save failed')), 'error')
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
    toast(tr('已重命名', 'Renamed'), 'ok')
  } catch (e) {
    toast(errMsg(e, tr('重命名失败', 'Rename failed')), 'error')
  } finally {
    savingName.value = false
  }
}

function fmtVal(v: unknown): string {
  if (v === null || v === undefined) return ''
  if (typeof v === 'number') return fmtNum(v, 2)
  if (typeof v === 'string') return v
  if (typeof v === 'boolean') return v ? tr('是', 'Yes') : tr('否', 'No')
  return JSON.stringify(v)
}

function featExtra(f: Record<string, unknown>): string {
  const skip = new Set(['name', 'face', 'w', 'h', 'x', 'z'])
  const parts: string[] = []
  for (const [k, v] of Object.entries(f)) {
    if (skip.has(k) || v === null || v === undefined) continue
    parts.push(`${k}: ${fmtVal(v)}`)
  }
  if (f.x != null || f.z != null) parts.unshift(tr(`位置 x=${fmtNum(f.x as number)} · z=${fmtNum(f.z as number)}`, `position x=${fmtNum(f.x as number)} · z=${fmtNum(f.z as number)}`))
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
      <span>{{ tr('正在加载项目…', 'Loading project…') }}</span>
    </div>

    <!-- 加载失败 -->
    <div v-else-if="loadErr || !proj || !cat" class="ws-state err">
      <Icon name="warn" :size="30" />
      <span>{{ loadErr || tr('项目不存在', 'Project not found') }}</span>
      <button class="btn" @click="router.push('/')"><Icon name="back" :size="16" />{{ tr('返回项目列表', 'Back to Projects') }}</button>
    </div>

    <template v-else>
      <!-- 顶栏：标题栏 + 类 SolidWorks / UG 功能区（Ribbon） -->
      <header class="ws-head">
        <div class="ws-titlebar">
          <button class="ws-back" :title="tr('返回项目列表', 'Back to projects')" @click="router.push('/')"><Icon name="back" :size="18" /></button>
          <span class="cat-ic" :style="{ background: cat.color + '26', color: cat.color, border: '1px solid ' + cat.color + '44' }"><Icon :name="cat.icon" :size="17" /></span>
          <div class="title-wrap">
            <template v-if="editingName">
              <input ref="nameInput" v-model="nameDraft" class="input name-input" maxlength="120" @keydown.enter="saveName" @keydown.esc="editingName = false" @blur="saveName" />
            </template>
            <template v-else>
              <h1 class="pname ellipsis" :title="tr('双击重命名', 'Double-click to rename')" @dblclick="startEditName">{{ proj.name }}</h1>
              <button class="ws-rename" :title="tr('重命名', 'Rename')" @click="startEditName"><Icon name="edit" :size="13" /></button>
            </template>
          </div>
          <span class="badge cat-badge" :style="{ background: cat.color + '1f', borderColor: cat.color + '55', color: cat.color }">{{ cat.name }}</span>
          <span class="badge badge-brand">v{{ proj.current_version }}</span>
          <span v-if="meta.flat" class="badge badge-warn">{{ tr('含展开图', 'Has flat pattern') }}</span>
          <div class="grow"></div>
          <LangSelect compact />
        </div>

        <div class="ws-ribbon" role="toolbar" :aria-label="tr('建模与导出工具', 'Modeling and export tools')">
          <div class="rb-group">
            <div class="rb-items">
              <button class="rb-btn rb-primary" :title="tr('高级编辑：特征 / 变量 / 直接编辑 / 配置表 / 草图 / 装配 / 钣金 / 网格 / 协作 / 工程图 / AI 预览 / 外观', 'Advanced edit: features / variables / direct edit / configurations / sketch / assembly / sheet metal / mesh / collaboration / drawing / AI preview / appearance')" @click="openStudio()">
                <span class="rb-ic"><Icon name="wrench" :size="18" /></span>
                <span class="rb-lbl">{{ tr('编辑', 'Edit') }}</span>
              </button>
              <button class="rb-btn rb-accent" :title="tr('草图建模：绘制草图（矩形/圆/圆弧/槽口/多边形/连续线）→ 拉伸 / 旋转 / 扫掠（沿直线/螺旋/圆/自定义引导线，可多截面）/ 放样混合（多截面），支持加料/减料/相交', 'Sketch modeling: draw a sketch (rectangle/circle/arc/slot/polygon/polyline) → extrude / revolve / sweep (along line/helix/circle/custom guide, multi-section) / loft blend (multi-section); add, cut or intersect')" @click="openStudio('sketch')">
                <span class="rb-ic"><Icon name="ruler" :size="18" /></span>
                <span class="rb-lbl">{{ tr('草图建模', 'Sketch') }}</span>
              </button>
            </div>
            <div class="rb-cap">{{ tr('建模', 'Model') }}</div>
          </div>

          <span class="rb-sep"></span>

          <div class="rb-group">
            <div class="rb-items">
              <button class="rb-btn" :disabled="!curVersion?.drawing_url" :title="tr('查看/下载 2D 带尺寸标注工程图（可下载 DXF 在 CAD 中打开，或 SVG 预览）', 'View/download the dimensioned 2D drawing (DXF for CAD, or SVG preview)')" @click="modal = 'drawing'">
                <span class="rb-ic"><Icon name="ruler" :size="18" /></span>
                <span class="rb-lbl">{{ tr('2D 工程图', '2D Drawing') }}</span>
              </button>
              <button class="rb-btn rb-indigo" :disabled="!curVersion?.drawing_dxf_url || dlKey === 'dxf'" :title="tr('导出 2D 工程图 DXF（AutoCAD / 中望 / 浩辰 / SolidWorks 可直接打开并另存为 DWG）', 'Export 2D drawing DXF (opens directly in AutoCAD / ZWCAD / GstarCAD / SolidWorks and can be saved as DWG)')" @click="downloadDrawingDxf">
                <span class="rb-ic"><Icon :name="dlKey === 'dxf' ? 'refresh' : 'download'" :size="18" :class="{ spin: dlKey === 'dxf' }" /></span>
                <span class="rb-lbl">DXF (CAD)</span>
              </button>
              <button class="rb-btn" :disabled="!curVersion?.files?.stl" :title="tr('剖面图：沿 X/Y/Z 平面（或 3D 剖切当前位置）精确剖切模型，生成带 45° 剖面线、尺寸与标题栏的 2D 剖面图，可下载 SVG / DXF / PDF', 'Section view: cut the model precisely along X/Y/Z planes (or the current 3D section position) and generate a 2D section view with 45° hatching, dimensions and title block; download as SVG / DXF / PDF')" @click="modal = 'section'">
                <span class="rb-ic"><Icon name="layers" :size="18" /></span>
                <span class="rb-lbl">{{ tr('剖面图', 'Section') }}</span>
              </button>
              <button class="rb-btn" :title="tr('UG 制图式 3D→2D 高级工程图：四视图 / 剖视图 / 局部放大 / 孔表 / 形位公差 / 明细栏 BOM，多页 SVG / DXF / PDF', 'UG-style 3D→2D advanced drawing: four views / sections / detail views / hole table / GD&T / BOM, multi-page SVG / DXF / PDF')" @click="openStudio('drawingadv')">
                <span class="rb-ic"><Icon name="doc" :size="18" /></span>
                <span class="rb-lbl">{{ tr('高级工程图', 'Adv. Drawing') }}</span>
              </button>
              <button class="rb-btn" :disabled="!hasFlat" :title="tr('查看/下载钣金展开图', 'View/download sheet metal flat pattern')" @click="modal = 'flat'">
                <span class="rb-ic"><Icon name="layers" :size="18" /></span>
                <span class="rb-lbl">{{ tr('展开图', 'Flat Pattern') }}</span>
              </button>
            </div>
            <div class="rb-cap">{{ tr('工程图', 'Drawing') }}</div>
          </div>

          <span class="rb-sep"></span>

          <div class="rb-group">
            <div class="rb-items">
              <button class="rb-btn" :disabled="!curVersion?.files?.stl || dlKey === 'stl'" :title="tr('下载 STL 模型', 'Download STL model')" @click="downloadModel('stl')">
                <span class="rb-ic"><Icon :name="dlKey === 'stl' ? 'refresh' : 'download'" :size="18" :class="{ spin: dlKey === 'stl' }" /></span>
                <span class="rb-lbl">STL</span>
              </button>
              <button class="rb-btn" :disabled="!curVersion?.files?.step || dlKey === 'step'" :title="tr('下载 STEP 模型（可导入 SolidWorks / UG / Fusion 等）', 'Download STEP model (imports into SolidWorks / UG / Fusion, etc.)')" @click="downloadModel('step')">
                <span class="rb-ic"><Icon :name="dlKey === 'step' ? 'refresh' : 'download'" :size="18" :class="{ spin: dlKey === 'step' }" /></span>
                <span class="rb-lbl">STEP</span>
              </button>
              <button class="rb-btn" :title="tr('查看/编辑参数化脚本', 'View/edit the parametric script')" @click="modal = 'code'">
                <span class="rb-ic"><Icon name="code" :size="18" /></span>
                <span class="rb-lbl">{{ tr('脚本', 'Script') }}</span>
              </button>
            </div>
            <div class="rb-cap">{{ tr('导出', 'Export') }}</div>
          </div>

          <span class="rb-sep"></span>

          <div class="rb-group">
            <div class="rb-items">
              <button class="rb-btn" :title="tr('生成只读分享链接 / 二维码，把当前版本发给同事或客户查看', 'Create a read-only share link / QR code to send this version to colleagues or clients')" @click="openShare">
                <span class="rb-ic"><Icon name="share" :size="18" /></span>
                <span class="rb-lbl">{{ tr('分享', 'Share') }}</span>
              </button>
              <button class="rb-btn" :disabled="proj.versions.length < 2" :title="tr('对比任意两个版本的尺寸、孔位与脚本差异', 'Compare dimensions, hole positions and script differences between any two versions')" @click="openCompare()">
                <span class="rb-ic"><Icon name="compare" :size="18" /></span>
                <span class="rb-lbl">{{ tr('对比', 'Compare') }}</span>
              </button>
              <button class="rb-btn rb-more" :class="{ on: moreOpen }" :title="tr('更多导出与操作', 'More exports and actions')" @click="openMore">
                <span class="rb-ic"><Icon name="more" :size="18" /></span>
                <span class="rb-lbl">{{ tr('更多', 'More') }}<Icon name="down" :size="11" /></span>
              </button>
            </div>
            <div class="rb-cap">{{ tr('协作与更多', 'Tools') }}</div>
          </div>
        </div>
      </header>

      <!-- 移动端面板切换（桌面端隐藏） -->
      <nav class="m-switch no-bar">
        <button :class="{ on: mPane === 'model' }" @click="mShowModel()"><Icon name="cube" :size="15" /><span>{{ tr('3D 模型', '3D Model') }}</span></button>
        <button :class="{ on: mPane === 'panel' && tab === 'chat' }" @click="mShowPanel('chat')"><Icon name="chat" :size="15" /><span>{{ tr('AI 对话', 'AI Chat') }}</span></button>
        <button :class="{ on: mPane === 'panel' && tab === 'versions' }" @click="mShowPanel('versions')"><Icon name="history" :size="15" /><span>{{ tr('版本', 'Versions') }}</span><em>{{ proj.versions.length }}</em></button>
        <button :class="{ on: mPane === 'panel' && tab === 'params' }" @click="mShowPanel('params')"><Icon name="sliders" :size="15" /><span>{{ tr('参数', 'Params') }}</span></button>
        <button :class="{ on: mPane === 'panel' && tab === 'analysis' }" @click="mShowPanel('analysis')"><Icon name="flask" :size="15" /><span>{{ tr('分析', 'Analysis') }}</span></button>
        <button :class="{ on: mPane === 'panel' && tab === 'spec' }" @click="mShowPanel('spec')"><Icon name="doc" :size="15" /><span>{{ tr('规格', 'Spec') }}</span></button>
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
              <button v-if="treeCollapsed" class="tree-dock-open" :title="tr('展开特征树', 'Expand feature tree')" @click="treeCollapsed = false">
                <Icon name="layers" :size="15" /><span>{{ tr('特征树', 'Feature Tree') }}</span>
                <i v-if="treeSel" class="tree-dock-dot" :style="{ background: treeSel.color }"></i>
              </button>
            </div>
            <!-- 拾取动作条：点选 3D 模型的面/边后出现在右上角 -->
            <div v-if="viewerPick && !previewMode && !studioPv" class="pick-bar">
              <span class="pick-info" :title="viewerPick.tags && viewerPick.tags.length ? tr('标签：', 'Tags: ') + viewerPick.tags.join(tr('、', ', ')) : undefined">
                <Icon name="target" :size="13" />
                <b>{{ pickLabel }}</b>
                <em v-if="viewerPick.tags && viewerPick.tags.length">{{ viewerPick.tags.join(tr('、', ', ')) }}</em>
                <span class="mono dim">{{ pickCoord(viewerPick) }}</span>
              </span>
              <template v-if="pickIsEdge">
                <button class="btn btn-sm" :title="tr('对拾取的边做倒圆角（可在工作室里改半径）', 'Fillet the picked edge (radius can be adjusted in the studio)')" @click="openStudio('direct', 'fillet')"><Icon name="ruler" :size="14" /><span>{{ tr('倒圆', 'Fillet') }}</span></button>
                <button class="btn btn-sm" :title="tr('对拾取的边做倒角（可在工作室里改倒角距离）', 'Chamfer the picked edge (distance can be adjusted in the studio)')" @click="openStudio('direct', 'chamfer')"><Icon name="ruler" :size="14" /><span>{{ tr('倒角', 'Chamfer') }}</span></button>
                <button class="btn btn-sm" :title="tr('沿起点→终点渐变半径倒圆角（可变圆角）', 'Fillet with a radius varying from start to end (variable-radius fillet)')" @click="openStudio('direct', 'variable_fillet')"><Icon name="ruler" :size="14" /><span>{{ tr('可变圆角', 'Var. Fillet') }}</span></button>
                <button class="btn btn-sm" :title="tr('按矢量平移拾取的直线边（相邻两平面随之延伸/修剪）', 'Translate the picked straight edge by a vector (adjacent faces extend/trim accordingly)')" @click="openStudio('direct', 'move_edge')"><Icon name="edges" :size="14" /><span>{{ tr('移动边', 'Move Edge') }}</span></button>
                <button class="btn btn-sm" :title="tr('沿两侧平面的角平分线方向偏置拾取的直线边', 'Offset the picked straight edge along the bisector of the two adjacent faces')" @click="openStudio('direct', 'offset_edge')"><Icon name="edges" :size="14" /><span>{{ tr('偏置边', 'Offset Edge') }}</span></button>
                <button class="btn btn-sm" :title="tr('沿板面直线边生成折弯法兰（钣金折边）', 'Create a bent flange along a straight edge of the sheet face (sheet metal hem)')" @click="openStudio('direct', 'sheet_flange')"><Icon name="box" :size="14" /><span>{{ tr('边法兰', 'Edge Flange') }}</span></button>
                <button class="btn btn-sm" :title="tr('沿边扫掠：把拾取的边作为路径，再拾取一个平面作为截面，沿相切边链/圆弧/圆环扫掠成实体', 'Sweep along edge: use the picked edge as the path, then pick a face as the profile and sweep along the tangent edge chain / arc / ring into a solid')" @click="openStudio('direct', 'sweep_along')"><Icon name="rotate" :size="14" /><span>{{ tr('沿边扫掠', 'Sweep Edge') }}</span></button>
              </template>
              <template v-if="pickIsPlane">
                <button class="btn btn-sm" :title="tr('在拾取的平面上打孔（可选沉头/埋头/螺纹孔/通孔）', 'Drill a hole on the picked planar face (countersink / counterbore / threaded / through hole)')" @click="openStudio('direct', 'hole')"><Icon name="target" :size="14" /><span>{{ tr('打孔', 'Hole') }}</span></button>
                <button class="btn btn-sm" :title="tr('把拾取的平面沿法线推拉偏移', 'Push/pull the picked planar face along its normal')" @click="openStudio('direct', 'push_pull')"><Icon name="layers" :size="14" /><span>{{ tr('推拉', 'Push/Pull') }}</span></button>
                <button class="btn btn-sm" :title="tr('让拾取的平面绕坐标轴倾斜一个角度（旋转面）', 'Tilt the picked planar face by an angle around an axis (rotate face)')" @click="openStudio('direct', 'rotate_face')"><Icon name="edit" :size="14" /><span>{{ tr('倾斜', 'Tilt') }}</span></button>
                <button class="btn btn-sm" :title="tr('把拾取的平面替换到新的位置', 'Replace the picked planar face to a new position')" @click="openStudio('direct', 'replace_face')"><Icon name="edit" :size="14" /><span>{{ tr('替换面', 'Replace Face') }}</span></button>
                <button class="btn btn-sm" :title="tr('复制拾取的平面并按位移粘贴到新位置（加料或切除）', 'Copy the picked planar face and paste it at an offset position (add or cut)')" @click="openStudio('direct', 'copy_face')"><Icon name="copy" :size="14" /><span>{{ tr('复制面', 'Copy Face') }}</span></button>
                <button class="btn btn-sm" :title="tr('以拾取的平面为镜像面对镜像', 'Mirror the body about the picked planar face')" @click="openStudio('direct', 'mirror')"><Icon name="layers" :size="14" /><span>{{ tr('镜像', 'Mirror') }}</span></button>
                <button class="btn btn-sm" :title="tr('面间放样/混合：依次拾取两个平面截面，在它们之间生成放样过渡体', 'Loft/blend between faces: pick two planar sections in turn to create a lofted transition between them')" @click="openStudio('direct', 'loft_faces')"><Icon name="layers" :size="14" /><span>{{ tr('放样/混合', 'Loft/Blend') }}</span></button>
              </template>
              <template v-if="pickIsFace">
                <button class="btn btn-sm" :title="tr('按矢量平移拾取的面：平面沿法向分量移动，完整圆柱孔/凸台整体平移', 'Move the picked face by a vector: planar faces move along their normal component, full cylindrical holes/bosses translate as a whole')" @click="openStudio('direct', 'move_face')"><Icon name="rotate" :size="14" /><span>{{ tr('移动面', 'Move Face') }}</span></button>
                <button class="btn btn-sm" :title="tr('依次拾取两个相邻的面，在公共边上生成圆角过渡（面倒圆）', 'Pick two adjacent faces in turn to create a fillet transition along their shared edge (face blend)')" @click="openStudio('direct', 'blend_faces')"><Icon name="ruler" :size="14" /><span>{{ tr('面倒圆', 'Face Blend') }}</span></button>
                <button class="btn btn-sm" :title="tr('偏置拾取的面：平面推拉偏移，完整圆柱面改变孔/凸台半径', 'Offset the picked face: planar faces push/pull, full cylindrical faces change hole/boss radius')" @click="openStudio('direct', 'offset_region')"><Icon name="layers" :size="14" /><span>{{ tr('偏置区域', 'Offset Region') }}</span></button>
                <button class="btn btn-sm" :title="tr('曲面加厚：把拾取的面（含圆角/圆柱/球面等曲面）沿法向加厚成实体并合并或切除', 'Thicken face: thicken the picked face (including fillets / cylinders / spheres) along its normal into a solid, then merge or cut')" @click="openStudio('direct', 'thicken_face')"><Icon name="layers" :size="14" /><span>{{ tr('曲面加厚', 'Thicken Face') }}</span></button>
                <button v-if="pickIsCylinder" class="btn btn-sm" :title="tr('把拾取的圆柱孔或圆柱凸台复制到阵列/镜像位置', 'Copy the picked cylindrical hole or boss to pattern/mirror positions')" @click="openStudio('direct', 'pattern_face')"><Icon name="layers" :size="14" /><span>{{ tr('阵列面', 'Pattern Face') }}</span></button>
                <button class="btn btn-sm" :title="tr('删除拾取的面并自动愈合（通孔/盲孔/凸台/圆角/倒角等）', 'Delete the picked face and auto-heal (through holes / blind holes / bosses / fillets / chamfers, etc.)')" @click="openStudio('direct', 'delete_face')"><Icon name="close" :size="14" /><span>{{ tr('删除面', 'Delete Face') }}</span></button>
                <button v-if="pickIsBlend" class="btn btn-sm" :title="tr('删除拾取的圆角（圆柱面）或倒角（平面），恢复尖角', 'Delete the picked fillet (cylindrical face) or chamfer (planar face) to restore the sharp edge')" @click="openStudio('direct', 'delete_blend')"><Icon name="edges" :size="14" /><span>{{ tr('删圆角', 'Remove Fillet') }}</span></button>
                <button v-if="pickIsBlend" class="btn btn-sm" :title="tr('调整拾取的圆角半径或倒角距离', 'Resize the picked fillet radius or chamfer distance')" @click="openStudio('direct', 'resize_blend')"><Icon name="ruler" :size="14" /><span>{{ tr('改圆角', 'Resize') }}</span></button>
                <button class="btn btn-sm" :title="tr('以拾取的面作为开口抽壳', 'Shell the body using the picked face as the opening')" @click="openStudio('direct', 'shell')"><Icon name="box" :size="14" /><span>{{ tr('抽壳', 'Shell') }}</span></button>
              </template>
              <button v-if="pickIsFace && pickCanDraft" class="btn btn-sm" :title="tr('对拾取的面拔模（可改角度/脱模方向/中性面）', 'Apply draft to the picked face (angle / pull direction / neutral face adjustable)')" @click="openStudio('direct', 'draft')"><Icon name="ruler" :size="14" /><span>{{ tr('拔模', 'Draft') }}</span></button>
              <button class="btn btn-sm" :title="tr('打开直接编辑（拾取驱动）', 'Open direct edit (pick-driven)')" @click="openStudio('direct', '')"><Icon name="wrench" :size="14" /><span>{{ tr('直接编辑', 'Direct Edit') }}</span></button>
              <button class="btn btn-sm" :title="tr('把拾取元素带入 AI 对话上下文，让 AI 针对该元素修改', 'Add the picked element to the AI chat context so AI can edit it')" @click="usePickInChat"><Icon name="chat" :size="14" /><span>{{ tr('问 AI', 'Ask AI') }}</span></button>
              <button class="btn btn-sm btn-icon btn-ghost" :title="tr('取消拾取', 'Clear selection')" @click="viewerRef?.clearSel()"><Icon name="close" :size="14" /></button>
            </div>
            <div v-if="previewMode" class="preview-bar">
              <span class="badge badge-brand"><Icon name="eye" :size="13" />{{ tr(`正在预览 ${previewMode.label}（非当前结构模型）`, `Previewing ${previewMode.label} (not the current structural model)`) }}</span>
              <button class="btn btn-sm" @click="backToCurrent"><Icon name="back" :size="14" />{{ tr('返回当前模型', 'Back to Current Model') }}</button>
            </div>
            <!-- 工作室预览标记：主 3D 视图正在显示未应用的修改 -->
            <div v-if="studioPv && !previewMode" class="pv-flag" :title="tr('当前 3D 视图显示的是高级编辑工作室的预览，尚未应用为新版本', 'The 3D view is showing a preview from the Advanced Edit Studio, not yet applied as a new version')">
              <Icon name="eye" :size="13" /><b>{{ tr('预览中', 'Previewing') }}</b><span class="dim">{{ studioPv.title || tr('未应用的修改', 'Unapplied changes') }}</span>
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
              <span>{{ tr('外形尺寸', 'Overall Size') }}</span>
              <b class="mono">{{ bbox.length ? `${fmtNum(bbox[0])} × ${fmtNum(bbox[1])} × ${fmtNum(bbox[2])} mm` : '—' }}</b>
            </div>
            <div class="stat">
              <span>{{ tr('体积', 'Volume') }}</span>
              <b class="mono">{{ meta.volume ? fmtNum(meta.volume / 1000, 2) + ' cm³' : '—' }}</b>
            </div>
            <div class="stat">
              <span>{{ tr('实体数', 'Solids') }}</span>
              <b class="mono">{{ meta.solids ?? '—' }}</b>
            </div>
            <div class="stat">
              <span>{{ tr('几何检查', 'Geometry Check') }}</span>
              <b><span v-for="g in geomBadges" :key="g.text" class="badge" :class="g.cls" style="height: 21px; font-size: 11.5px">{{ g.text }}</span></b>
            </div>
            <div class="stat grow-stat">
              <span>{{ tr('当前版本', 'Current Version') }} v{{ curVersion?.version ?? proj.current_version }}</span>
              <b class="ellipsis" :title="curVersion?.note">{{ curVersion?.note || '—' }}</b>
            </div>
          </div>
        </section>

        <aside v-show="!sideCollapsed" class="side card" :class="{ 'm-hide': mPane !== 'panel' }">
          <div class="tabs">
            <button :class="{ on: tab === 'chat' }" :title="tr('AI 对话修改模型', 'Modify the model via AI chat')" @click="setTab('chat')"><Icon name="chat" :size="15" /><span>{{ tr('对话', 'Chat') }}</span></button>
            <button :class="{ on: tab === 'versions' }" :title="tr('版本历史', 'Version history')" @click="setTab('versions')"><Icon name="history" :size="15" /><span>{{ tr('版本', 'Versions') }}</span><em>{{ proj.versions.length }}</em></button>
            <button :class="{ on: tab === 'params' }" :title="tr('参数化驱动：拖动滑块直接改尺寸并重新生成', 'Parametric control: drag sliders to change dimensions and regenerate')" @click="setTab('params')"><Icon name="sliders" :size="15" /><span>{{ tr('参数', 'Params') }}</span></button>
            <button :class="{ on: tab === 'analysis' }" :title="tr('材料 / 工艺 / 成本 / DFM 分析与审图报告', 'Material / process / cost / DFM analysis and review report')" @click="setTab('analysis')"><Icon name="flask" :size="15" /><span>{{ tr('分析', 'Analysis') }}</span></button>
            <button :class="{ on: tab === 'spec' }" :title="tr('外观方案规格', 'Appearance concept specification')" @click="setTab('spec')"><Icon name="doc" :size="15" /><span>{{ tr('规格', 'Spec') }}</span></button>
            <button class="side-toggle" :title="tr('向右收起面板', 'Collapse panel to the right')" @click="sideCollapsed = true"><Icon name="chevron" :size="14" /></button>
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
                  <div class="sp-prod">{{ spec.product || tr('当前外观方案规格', 'Current Concept Specification') }}</div>
                  <div v-if="spec.description" class="dim">{{ spec.description }}</div>
                </div>
                <div class="sp-grid">
                  <div class="sp-item"><span>{{ tr('外形尺寸', 'Overall Size') }}</span><b>{{ specOverall.length != null ? `${fmtNum(specOverall.length)} × ${fmtNum(specOverall.width)} × ${fmtNum(specOverall.height)} mm` : '—' }}</b></div>
                  <div class="sp-item"><span>{{ tr('壁厚 / 板厚', 'Wall / Sheet Thickness') }}</span><b>{{ spec.wall != null ? fmtNum(spec.wall) + ' mm' : '—' }}</b></div>
                  <div class="sp-item"><span>{{ tr('建议材质', 'Suggested Material') }}</span><b>{{ spec.material || '—' }}</b></div>
                  <div class="sp-item"><span>{{ tr('外观配色', 'Color') }}</span><b>{{ spec.color || '—' }}</b></div>
                </div>

                <div v-if="specPcb" class="sp-sec">
                  <div class="sp-label">{{ tr('PCB 尺寸', 'PCB Size') }}</div>
                  <div class="sp-pcb">
                    <span v-if="specPcb.length != null || specPcb.width != null" class="badge">PCB {{ fmtNum(specPcb.length as number) }} × {{ fmtNum(specPcb.width as number) }}<template v-if="specPcb.thickness != null"> × {{ fmtNum(specPcb.thickness as number) }}</template> mm</span>
                    <span v-if="specPcb.z_bottom != null" class="badge">{{ tr(`离底 ${fmtNum(specPcb.z_bottom as number)} mm`, `${fmtNum(specPcb.z_bottom as number)} mm above bottom`) }}</span>
                    <span v-if="Array.isArray(specPcb.mounting_holes) && specPcb.mounting_holes.length" class="badge">{{ tr(`${(specPcb.mounting_holes as unknown[]).length} 个安装孔`, `${(specPcb.mounting_holes as unknown[]).length} mounting holes`) }}</span>
                    <span v-for="(cn, i) in (Array.isArray(specPcb.connectors) ? specPcb.connectors as Array<Record<string, unknown>> : [])" :key="'cn' + i" class="badge badge-brand">{{ cn.name || tr('接口', 'Connector') }} · {{ cn.edge || '' }} · {{ fmtNum(cn.w as number) }}×{{ fmtNum(cn.h as number) }}</span>
                  </div>
                </div>

                <div v-if="specFeatures.length" class="sp-sec">
                  <div class="sp-label">{{ tr(`外观特征（${specFeatures.length}）`, `Appearance Features (${specFeatures.length})`) }}</div>
                  <div v-for="(f, i) in specFeatures" :key="'f' + i" class="sp-feat">
                    <div class="sp-feat-h">
                      <b>{{ f.name || tr('特征 ' + (i + 1), 'Feature ' + (i + 1)) }}</b>
                      <span v-if="f.face" class="badge">{{ f.face }}</span>
                      <span v-if="f.w != null || f.h != null" class="dim mono">{{ fmtNum(f.w as number) }} × {{ fmtNum(f.h as number) }} mm</span>
                    </div>
                    <div v-if="featExtra(f)" class="muted small">{{ featExtra(f) }}</div>
                  </div>
                </div>

                <div v-if="specNotes.length" class="sp-sec">
                  <div class="sp-label">{{ tr('设计说明', 'Design Notes') }}</div>
                  <ul class="sp-notes"><li v-for="(n, i) in specNotes" :key="'n' + i">{{ n }}</li></ul>
                </div>
              </div>
              <div v-else class="spec-empty">
                <Icon name="doc" :size="26" />
                <b>{{ tr('还没有外观方案规格', 'No concept specification yet') }}</b>
                <p v-if="cat.supports_concept">{{ tr('在「AI 对话」中切换到', 'Switch to') }} <b>{{ tr('先出外观方案', 'Concept First') }}</b> {{ tr('模式，生成并确认外观方案后，这里会显示产品尺寸、PCB 布局、外观特征等详细规格。', 'mode in AI Chat. After a concept is generated and confirmed, product dimensions, PCB layout, appearance features and other details will appear here.') }}</p>
                <p v-else>{{ tr('当前分类没有外观方案流程，直接描述修改要求即可；模型的尺寸参数可在「脚本」中查看和编辑。', 'This category has no concept workflow — just describe the changes you want. Model dimension parameters can be viewed and edited in the Script.') }}</p>
              </div>

              <div v-if="tplParams.length" class="sp-sec">
                <div class="sp-label">{{ tr('模板参数', 'Template Parameters') }}</div>
                <div class="sp-tpl">
                  <span v-for="[k, v] in tplParams" :key="k" class="badge"><b>{{ k }}</b> = {{ fmtVal(v) }}</span>
                </div>
              </div>

              <div class="sp-sec">
                <div class="sp-label">{{ tr('几何信息', 'Geometry') }}</div>
                <div class="sp-geo mono">
                  <div><span>{{ tr('包围盒', 'Bounding Box') }}</span>{{ bbox.length ? bbox.map((x) => fmtNum(x, 2)).join(' × ') + ' mm' : '—' }}</div>
                  <div><span>{{ tr('体积', 'Volume') }}</span>{{ meta.volume ? fmtNum(meta.volume, 1) + ' mm³' + tr('（' + fmtNum(meta.volume / 1000, 3) + ' cm³）', ' (' + fmtNum(meta.volume / 1000, 3) + ' cm³)') : '—' }}</div>
                  <div><span>{{ tr('实体数', 'Solids') }}</span>{{ meta.solids ?? '—' }}</div>
                  <div v-if="meta.flat !== undefined"><span>{{ tr('钣金展开', 'Flat Pattern') }}</span>{{ meta.flat ? tr('已生成', 'Generated') : tr('无', 'None') }}</div>
                </div>
              </div>
            </div>
          </div>
        </aside>
        <!-- 右侧面板收起后的窄条，点击展开 -->
        <button v-if="sideCollapsed" class="side-open" :title="tr('展开右侧面板（对话 / 版本 / 参数 / 分析 / 规格）', 'Expand the right panel (Chat / Versions / Params / Analysis / Spec)')" @click="sideCollapsed = false">
          <Icon name="chevron" :size="14" style="transform: rotate(180deg)" />
          <span>{{ tr('展开面板', 'Expand Panel') }}</span>
          <i v-if="busy" class="side-open-dot"></i>
        </button>
      </div>

      <!-- 2D 工程图 -->
      <SvgModal
        v-if="modal === 'drawing' && curVersion?.drawing_url"
        :title="tr(`2D 工程图 · v${curVersion.version}`, `2D Drawing · v${curVersion.version}`)"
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
        :title="tr(`钣金展开图 · v${curVersion.version}`, `Sheet Metal Flat Pattern · v${curVersion.version}`)"
        :subtitle="tr(`${proj.name} · 下料尺寸以展开图为准，折弯系数见脚本 K_FACTOR`, `${proj.name} · Cut dimensions follow the flat pattern; see K_FACTOR in the script for bend allowance`)"
        :url="curVersion.flat_svg_url"
        :downloads="flatDownloads"
        @close="modal = ''"
      />
      <teleport v-else-if="modal === 'flat' && curVersion && curVersion.dxf_url" to="body">
        <div class="modal-mask" @click.self="modal = ''">
          <div class="modal" style="width: 460px">
            <div class="modal-head"><Icon name="layers" :size="18" /><h3>{{ tr('钣金展开图', 'Sheet Metal Flat Pattern') }}</h3><button class="btn btn-sm btn-icon" @click="modal = ''"><Icon name="close" :size="16" /></button></div>
            <div class="modal-body">
              <p class="dim">{{ tr('该版本已生成 DXF 展开图文件，可直接下载用于激光切割/下料。', 'A DXF flat pattern has been generated for this version — download it directly for laser cutting / blanking.') }}</p>
              <div class="row" style="margin-top: 12px; gap: 8px">
                <button v-for="d in flatDownloads" :key="d.label" class="btn btn-primary" @click="downloadFile(d.url, d.filename).catch((e) => toast(e?.message || tr('下载失败', 'Download failed'), 'error'))">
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
              <h3>{{ tr('另存为我的模板', 'Save as My Template') }}</h3>
              <button class="btn btn-sm btn-icon btn-ghost" @click="tplOpen = false"><Icon name="close" :size="16" /></button>
            </div>
            <div class="modal-body" style="display: flex; flex-direction: column; gap: 12px">
              <div>
                <div class="dim" style="font-size: 13px; line-height: 1.6">{{ tr(`将当前版本的参数化脚本（v${proj.current_version}）保存为可复用模板，之后可在模板库「我的模板」里改参数快速生成，也支持批量生成。`, `Save the parametric script of the current version (v${proj.current_version}) as a reusable template. Later you can adjust its parameters in Templates → My Templates to generate quickly, including batch generation.`) }}</div>
              </div>
              <label class="tpl-field">
                <span>{{ tr('模板名称', 'Template Name') }}</span>
                <input v-model="tplName" class="input" maxlength="80" :placeholder="tr('例如：我的温控器外壳', 'e.g. My Thermostat Enclosure')" @keyup.enter="saveTpl" />
              </label>
              <label class="tpl-field">
                <span>{{ tr('模板说明（可选）', 'Template Description (optional)') }}</span>
                <textarea v-model="tplDesc" class="textarea" rows="2" maxlength="300" :placeholder="tr('适用场景、关键尺寸说明等', 'Use cases, key dimension notes, etc.')"></textarea>
              </label>
            </div>
            <div class="modal-foot">
              <button class="btn" @click="tplOpen = false">{{ tr('取消', 'Cancel') }}</button>
              <button class="btn btn-primary" :disabled="tplBusy" @click="saveTpl">
                <Icon v-if="tplBusy" name="refresh" :size="15" class="spin" /><Icon v-else name="save" :size="15" />{{ tplBusy ? tr('保存中…', 'Saving…') : tr('保存模板', 'Save Template') }}
              </button>
            </div>
          </div>
        </div>
      </teleport>

      <!-- 更多导出菜单 -->
      <teleport to="body">
        <div v-if="moreOpen" class="more-mask" @click="moreOpen = false"></div>
        <div v-if="moreOpen" class="more-menu card" :style="{ top: moreTop + 'px', right: moreRight + 'px' }">
          <div class="mm-title"><Icon name="package" :size="13" />{{ tr('导出与更多', 'Export & More') }}</div>
          <button v-for="f in extraFiles" :key="f.key" class="mm-item" :disabled="!f.url || !!dlKey" :title="f.hint" @click="dlExtra(f.url, f.fallback, f.label, f.key)">
            <Icon :name="dlKey === f.key ? 'refresh' : f.icon" :size="16" :class="{ spin: dlKey === f.key }" />
            <span class="mm-txt"><b>{{ f.label }}</b><em>{{ f.url ? f.hint : tr('当前版本无此文件', 'Not available for this version') }}</em></span>
          </button>
          <div class="mm-sep"></div>
          <button class="mm-item" :title="tr('把当前模型另存为参数化模板，可从模板库再次实例化', 'Save the current model as a parametric template that can be instantiated again from Templates')" @click="openSaveTpl">
            <Icon name="template" :size="16" /><span class="mm-txt"><b>{{ tr('另存为我的模板', 'Save as My Template') }}</b><em>{{ tr('按当前脚本与参数创建一个模板', 'Create a template from the current script and parameters') }}</em></span>
          </button>
          <button class="mm-item" :disabled="!!dlKey" :title="tr('导出完整项目备份 JSON，可在项目中心导入恢复', 'Export a full project backup JSON that can be restored by importing it in Projects')" @click="downloadBackup">
            <Icon :name="dlKey === 'backup' ? 'refresh' : 'download'" :size="16" :class="{ spin: dlKey === 'backup' }" /><span class="mm-txt"><b>{{ tr('导出项目备份', 'Export Project Backup') }}</b><em>{{ tr('.cadforge.json（含全部版本）', '.cadforge.json (all versions included)') }}</em></span>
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

/* 顶栏：标题栏 + Ribbon 功能区 */
.ws-head {
  flex-shrink: 0; position: relative; z-index: 5;
  background: linear-gradient(180deg, rgba(14, 21, 40, 0.92) 0%, rgba(8, 12, 24, 0.86) 100%);
  backdrop-filter: blur(20px) saturate(1.5); -webkit-backdrop-filter: blur(20px) saturate(1.5);
  border-bottom: 1px solid var(--border);
  box-shadow: 0 10px 30px rgba(0, 0, 0, 0.22);
}
.ws-head::after {
  content: ''; position: absolute; left: 0; right: 0; bottom: -1px; height: 1px; pointer-events: none;
  background: linear-gradient(90deg, transparent, var(--brand-line) 18%, var(--brand-2) 50%, var(--brand-line) 82%, transparent);
  opacity: 0.45;
}
.ws-titlebar { display: flex; align-items: center; gap: 8px; height: 44px; padding: 0 14px; }
.ws-back { width: 30px; height: 30px; border-radius: 9px; display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0; border: 1px solid transparent; background: transparent; color: var(--text-2); cursor: pointer; transition: background 0.15s, color 0.15s, border-color 0.15s; }
.ws-back:hover { background: rgba(148, 163, 184, 0.12); border-color: var(--border); color: #fff; }
.cat-ic { width: 30px; height: 30px; border-radius: 9px; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
.title-wrap { display: flex; align-items: center; gap: 2px; min-width: 0; max-width: 360px; }
.pname { font-size: 15.5px; font-weight: 700; cursor: text; letter-spacing: 0.1px; }
.name-input { height: 30px; width: 260px; font-size: 14.5px; font-weight: 600; padding: 0 8px; }
.ws-rename { width: 26px; height: 26px; border-radius: 7px; border: 0; background: transparent; color: var(--text-3); display: inline-flex; align-items: center; justify-content: center; cursor: pointer; flex-shrink: 0; opacity: 0; transition: opacity 0.15s, background 0.15s, color 0.15s; }
.title-wrap:hover .ws-rename, .ws-rename:focus-visible { opacity: 1; }
.ws-rename:hover { background: rgba(148, 163, 184, 0.14); color: var(--text); }
.cat-badge { font-weight: 600; }

.ws-ribbon { display: flex; align-items: stretch; padding: 5px 10px 4px; border-top: 1px solid rgba(148, 163, 184, 0.09); overflow-x: auto; scrollbar-width: none; -webkit-overflow-scrolling: touch; }
.ws-ribbon::-webkit-scrollbar { display: none; }
.rb-group { display: flex; flex-direction: column; align-items: stretch; padding: 0 8px; flex-shrink: 0; }
.rb-items { display: flex; align-items: stretch; gap: 3px; flex: 1 1 auto; }
.rb-cap { text-align: center; font-size: 9.5px; font-weight: 650; letter-spacing: 0.1em; text-transform: uppercase; color: var(--text-3); opacity: 0.8; margin-top: 2px; line-height: 1.2; white-space: nowrap; }
.rb-sep { width: 1px; align-self: stretch; margin: 4px 4px 16px; background: linear-gradient(180deg, transparent, var(--border-strong), transparent); flex-shrink: 0; }
.rb-btn {
  position: relative; display: inline-flex; flex-direction: column; align-items: center; justify-content: center; gap: 3px;
  min-width: 62px; height: 42px; padding: 0 8px; border-radius: 10px;
  border: 1px solid transparent; background: transparent; color: var(--text-2);
  font-size: 11px; font-weight: 600; line-height: 1.15; cursor: pointer; white-space: nowrap;
  transition: background 0.15s, border-color 0.15s, color 0.15s, transform 0.12s, box-shadow 0.15s;
}
.rb-ic { display: inline-flex; align-items: center; justify-content: center; color: var(--text-2); transition: color 0.15s, transform 0.15s; }
.rb-lbl { display: inline-flex; align-items: center; gap: 2px; }
.rb-btn:hover:not(:disabled) { background: rgba(148, 163, 184, 0.11); border-color: var(--border); color: #fff; }
.rb-btn:hover:not(:disabled) .rb-ic { color: var(--brand-2); transform: translateY(-1px); }
.rb-btn:active:not(:disabled) { transform: translateY(1px); }
.rb-btn:disabled { opacity: 0.34; cursor: not-allowed; }
.rb-btn:focus-visible { outline: none; border-color: var(--brand-line); box-shadow: 0 0 0 3px var(--brand-soft); }
.rb-btn.rb-primary { background: linear-gradient(135deg, rgba(56, 189, 248, 0.2), rgba(129, 140, 248, 0.26)); border-color: rgba(125, 211, 252, 0.45); color: #e0ecff; }
.rb-btn.rb-primary .rb-ic { color: #7dd3fc; }
.rb-btn.rb-primary:hover:not(:disabled) { background: linear-gradient(135deg, rgba(56, 189, 248, 0.32), rgba(129, 140, 248, 0.42)); border-color: rgba(125, 211, 252, 0.85); color: #fff; }
.rb-btn.rb-primary:hover:not(:disabled) .rb-ic { color: #bae6fd; }
.rb-btn.rb-accent .rb-ic { color: var(--brand-2); }
.rb-btn.rb-indigo { background: rgba(99, 102, 241, 0.16); border-color: rgba(129, 140, 248, 0.45); color: #c7d2fe; }
.rb-btn.rb-indigo .rb-ic { color: #a5b4fc; }
.rb-btn.rb-indigo:hover:not(:disabled) { background: rgba(99, 102, 241, 0.3); border-color: rgba(129, 140, 248, 0.8); color: #fff; }
.rb-btn.rb-indigo:hover:not(:disabled) .rb-ic { color: #c7d2fe; }
.rb-btn.rb-more.on { background: var(--brand-soft); border-color: var(--brand-line); color: #fff; }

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
  .ws-body { flex-direction: column; }
  .viewer-card { height: 52vh; flex: none; }
  .side { width: 100%; height: 74vh; }
}
/* 手机：整页固定高度，3D 模型 / 对话面板通过 m-switch 切换，不再上下堆叠 */
@media (max-width: 720px) {
  .ws { height: 100vh; height: 100dvh; min-height: 0; overflow: hidden; }
  .ws-titlebar {
    height: 48px; gap: 6px; padding: 0 calc(10px + env(safe-area-inset-right)) 0 calc(10px + env(safe-area-inset-left));
  }
  .ws-titlebar > .badge { flex-shrink: 0; }
  .cat-ic { display: none; }
  .cat-badge { display: none; }
  .title-wrap { flex: 1 1 0; max-width: none; }
  .pname { font-size: 15px; }
  .name-input { width: 100%; min-width: 0; height: 34px; font-size: 16px; }
  .ws-rename { opacity: 1; }
  .ws-ribbon { padding: 4px 6px 4px; }
  .rb-group { padding: 0 4px; }
  .rb-cap { display: none; }
  .rb-sep { margin: 4px 2px; }
  .rb-btn { height: 44px; min-width: 58px; padding: 0 9px; font-size: 11.5px; }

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
