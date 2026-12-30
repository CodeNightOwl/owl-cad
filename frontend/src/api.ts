// Owl-cad API 客户端与类型定义
import { tr } from './i18n'
export interface User {
  id: number
  username: string
  display_name: string
  is_admin: boolean
}

export interface Category {
  key: string
  name: string
  icon: string
  color: string
  desc: string
  welcome: string
  placeholder: string
  chips: string[]
  note: string
  supports_concept: boolean
  concept_hint?: string
}

export interface TemplateParam {
  name: string
  label: string
  type: 'number' | 'int' | 'select' | 'bool'
  default: unknown
  min?: number
  max?: number
  step?: number
  unit?: string
  options?: Array<{ value: string; label: string }>
}

export interface TemplateInfo {
  id: string
  name: string
  category: string
  group: string
  desc: string
  params: TemplateParam[]
  category_name?: string
  category_color?: string
  code?: string
}

export interface TemplateGroup {
  name: string
  category: string
  items: TemplateInfo[]
}

export interface CylInfo {
  axis?: string
  d?: number
  c?: number[]
}

export interface FeatureTreeNode {
  k: string // leaf | fn | asm | op | feat | chain
  label?: string
  sub?: string
  doc?: string
  line?: number
  fn?: string
  op?: string
  /** 着色高亮几何编号（对应 tree/hl/<sid>.stl），无则为 undefined */
  sid?: number
  /** solid=实体着色叠加；tool=切除/工具体，穿透显示 */
  hlm?: 'solid' | 'tool' | string
  children?: FeatureTreeNode[]
}

export interface FeatureTree {
  v?: number
  root: FeatureTreeNode
  steps?: number
  hl?: number
}

export interface TreePick {
  key: string
  sid: number | null
  /** 一起着色的全部几何编号（父级节点包含其自身与全部子级，已去重） */
  sids: number[]
  color: string
  mode: 'solid' | 'tool'
  label: string
}

export interface HighlightSpec {
  id: string
  urls: string[]
  color: string
  mode: 'solid' | 'tool'
}

export interface VersionTreeResp {
  version: number
  tree: FeatureTree | null
  cached?: boolean
  error?: string
}

export interface Meta {
  tree?: FeatureTree
  volume?: number
  bbox?: number[]
  bmin?: number[]
  cyl?: CylInfo[]
  arcs?: CylInfo[]
  valid?: boolean
  watertight?: boolean
  free_edges?: number
  solids?: number
  flat?: boolean
  flat_dxf?: boolean
  flat_svg?: boolean
  drawing?: boolean
  has_step?: boolean
  has_stl?: boolean
}

export interface VersionFiles {
  stl: boolean
  step: boolean
  dxf: boolean
  flat_svg: boolean
  drawing: boolean
}

export interface VersionInfo {
  version: number
  note: string
  source: string
  concept_id: number
  created_at: string
  meta: Meta
  files: VersionFiles
  stl_url: string | null
  step_url: string | null
  dxf_url: string | null
  flat_svg_url: string | null
  drawing_url: string | null
  drawing_dxf_url: string | null
  pdf_url?: string | null
  threemf_url?: string | null
  bom_url?: string | null
  package_url?: string | null
  quote_csv_url?: string | null
  quote_pdf_url?: string | null
}

// ── v1.2 新增类型：选型校核计算器 / Webhook ──
export interface CalcInputSpec {
  key: string
  label: string
  default: number | string
  min?: number
  max?: number
  step?: number
  unit?: string
  type?: 'sel' | string
  options?: Array<{ value: string; label: string }>
}

export interface CalcInfo {
  key: string
  name: string
  group: string
  desc: string
  inputs: CalcInputSpec[]
}

export interface CalcSummaryItem {
  label: string
  value: string
  unit: string
}

export interface CalcResult {
  key: string
  name: string
  group: string
  desc: string
  summary: CalcSummaryItem[]
  verdict: { level: 'ok' | 'warn' | 'bad' | string; text: string }
  steps: string[]
  notes: string[]
  disclaimer: string
  inputs: Record<string, number | string>
}

export interface WebhookItem {
  id: number
  url: string
  events: string
  secret_set: boolean
  enabled: boolean
  created_at: string
}

// ── v1.1 新增类型 ──
export interface ProjectParam {
  name: string
  label: string
  value: number
  kind: string
  unit: string
  min: number | null
  max: number | null
  step: number | null
  line?: number
}

export interface ParamsResp {
  project_id: string
  version: number
  params: ProjectParam[]
  template_id: string
  has_params: boolean
}

export interface ParamApplyResp {
  ok: boolean
  changed: boolean
  reply: string
  applied: string[]
  rejected: Array<{ name: string; reason: string }>
  version: VersionInfo | null
  project: ProjectSummary
  params: ProjectParam[]
  detail?: ProjectDetail
}

export interface MaterialInfo {
  key: string
  name: string
  group: string
  density: number
  price: number
  processes: string[]
  note?: string
}

export interface ProcessInfo {
  key: string
  name: string
  rate: number
  note?: string
}

export interface MaterialsResp {
  materials: MaterialInfo[]
  processes: ProcessInfo[]
}

export interface EstimateCost {
  material: number
  process: number
  total: number
  mold?: number
  batch?: number
  unit?: number
  total_batch?: number
}

export interface EstimateInfo {
  material: MaterialInfo
  process: ProcessInfo
  category: string
  volume_cm3: number
  solid_mass_g: number
  mass_g: number
  area_cm2: number
  infill: number
  cost: EstimateCost
  time_min: number
  extra?: Record<string, unknown>
  notes: string[]
  stl?: { ok: boolean; area_mm2?: number; overhang_mm2?: number; overhang_ratio?: number; zmin?: number; zmax?: number }
  disclaimer?: string
}

export interface DfmItem {
  level: 'error' | 'warn' | 'info' | 'ok' | string
  title: string
  detail: string
  tag: string
}

export interface AnalysisResp {
  project_id: string
  version: number
  note: string
  meta: Meta
  schema: ProjectParam[]
  spec: ConceptSpec
  estimate: EstimateInfo
  dfm: DfmItem[]
  counts: { error: number; warn: number; info: number; ok: number }
  score: number
  materials: MaterialInfo[]
  processes: ProcessInfo[]
  project: ProjectSummary
}

export interface DocResp {
  markdown: string
  ai: boolean
  note: string
  version: number
  score: number
  counts: { error: number; warn: number; info: number; ok: number }
}

export interface CompareRow {
  key: string
  label: string
  unit: string
  a: number | string
  b: number | string
  delta: number
  pct: number
  changed: boolean
}

export interface CylChange {
  kind: string
  label: string
  d?: number
  through?: boolean
  count?: number
  text: string
}

export interface CompareResp {
  a: { version: number; note: string; source: string; created_at: string; meta: Meta }
  b: { version: number; note: string; source: string; created_at: string; meta: Meta }
  rows: CompareRow[]
  cyl: {
    added: CylChange[]
    removed: CylChange[]
    qty: Array<{ key: string; label: string; a: number; b: number; delta: number }>
    count_a: number
    count_b: number
  }
  diff: string[]
  diff_truncated: boolean
  code_changed: boolean
  versions: number[]
}

export interface ShareInfo {
  id: number
  token: string
  path: string
  url?: string
  title: string
  project_id: string
  project_name: string
  version: number
  created_at: string
  expires_at: string | null
  expired: boolean
  revoked: boolean
  views: number
  active: boolean
}

export interface PublicShareInfo {
  title: string
  project_name: string
  description: string
  category: string
  category_name: string
  category_color: string
  category_icon: string
  version: number
  note: string
  version_created_at: string
  shared_at: string
  expires_at: string | null
  views: number
  meta: Meta
  spec: ConceptSpec
  stl_url: string
  step_url: string
  drawing_url?: string | null
  flat_svg_url?: string | null
  glb_url?: string | null
  usdz_url?: string | null
  downloads: Array<{ key: string; label: string; ext: string; url: string }>
}

export interface TokenItem {
  id: number
  name: string
  prefix: string
  created_at: string
  last_used: string | null
}

export interface ActivityItem {
  id: number
  user_id: number
  project_id: string | null
  kind: string
  text: string
  created_at: string
  project_name?: string | null
}

export interface UserTemplate extends TemplateInfo {
  user?: boolean
  created_at?: string
}

export interface Message {
  id: number
  role: 'user' | 'assistant'
  content: string
  kind: string
  ref_id: number
  created_at: string
}

export interface ConceptSpec {
  product?: string
  description?: string
  overall?: { length?: number; width?: number; height?: number }
  wall?: number
  material?: string
  color?: string
  pcb?: Record<string, unknown>
  features?: Array<Record<string, unknown>>
  callouts?: Array<Record<string, unknown> | string>
  notes?: string[]
  [k: string]: unknown
}

export interface Concept {
  id: number
  reply: string
  spec: ConceptSpec
  code: string
  status: 'pending' | 'confirmed' | 'superseded' | string
  version: number
  base_version: number
  created_at: string
  stl_url: string | null
}

export interface ProjectSummary {
  id: string
  name: string
  category: string
  category_name: string
  category_color: string
  category_icon: string
  description: string
  current_version: number
  template_id: string
  bbox?: number[] | null
  volume?: number | null
  has_flat: boolean
  has_stl: boolean
  created_at: string
  updated_at: string
}

export interface ProjectDetail extends ProjectSummary {
  category_info: Category
  code: string
  meta: Meta
  spec: ConceptSpec
  template_params: Record<string, unknown>
  messages: Message[]
  versions: VersionInfo[]
  concepts: Concept[]
  current: VersionInfo | null
}

export interface SvgDownload {
  label: string
  url: string
  filename: string
  primary?: boolean
}

export interface TokenResp {
  token: string
  user: User
}

export interface ChatResp {
  kind: string
  reply: string
  changed: boolean
  version: VersionInfo | null
  user_message?: Message
  assistant_message?: Message
  concept?: Concept | null
  project?: ProjectSummary
}

export interface ConfirmResp {
  kind: string
  reply: string
  changed: boolean
  version: VersionInfo | null
  assistant_message?: Message
  concept?: Concept
  project?: ProjectSummary
}

// ── v1.3 新增类型：高级编辑（特征 / 变量 / 配置 / 草图 / 装配 / 钣金 / 网格 / 协作 / 工程图 / AI 预览 / 外观）──
export interface ModelBrief {
  bbox: number[]
  volume_cm3: number
  area_cm2: number
  mass_g: number
  holes: number
  solids: number
  [k: string]: unknown
}

export interface PreviewInfo {
  token: string
  stl_url: string
  step_url?: string
  meta: ModelBrief | Record<string, any>
  code?: string
  line?: number
}

export interface FeatureNumeric {
  id: string
  label: string
  value: number
  line: number
}

export interface FeatureItem {
  index: number
  line: number
  end_line: number
  call: string
  target: string
  text: string
  numeric: FeatureNumeric[]
  is_feature: boolean
  suppressed: boolean
  deps: string[]
  uses: string[]
  stores: string[]
}

export interface FeatureVar {
  name: string
  expr: string
  value: number
  line: number
  label: string
  is_const: boolean
}

export interface FeatureListResp {
  code: string
  features: FeatureItem[]
  variables: FeatureVar[]
  version: number
}

export interface PickInfo {
  kind: 'face' | 'edge'
  type: string
  tags?: string[]
  center: [number, number, number]
  meta?: Record<string, any>
}

export interface ConfigItem {
  id: number
  name: string
  values: Record<string, number>
  note: string
  meta: Record<string, any>
  created_at: string
  updated_at: string
}

export interface ConfigsResp {
  configs: ConfigItem[]
  schema: ProjectParam[]
}

export interface SketchPoint {
  id: string
  x: number
  y: number
}

export interface SketchEntity {
  id: string
  type: 'line' | 'circle' | 'arc' | string
  p1?: string
  p2?: string
  center?: string
  r?: number
}

export interface SketchConstraint {
  type: string
  [k: string]: any
}

export interface Sketch {
  points: SketchPoint[]
  entities: SketchEntity[]
  constraints: SketchConstraint[]
  plane?: string
  offset?: number
  path_sketch?: Sketch
  /** 放样/混合的额外截面（主草图之后的第 2、3… 个截面，各自带平面偏移） */
  loft_sections?: Sketch[]
  /** 多截面扫掠的额外截面（各自带沿路径位置 t：0~1，主草图位于 0） */
  sweep_sections?: Sketch[]
  /** 多截面扫掠时该截面在引导线上的位置参数（0~1） */
  t?: number
}

export interface AssemblyItem {
  id: string
  name: string
  project: string
  version: number
  ref_name?: string
  color?: string
  density?: number
  x: number
  y: number
  z: number
  rx?: number
  ry?: number
  rz?: number
  visible?: boolean
  volume_cm3?: number
  area_cm2?: number
  mass_g?: number
  centroid?: number[]
  bbox?: any
  /** 模型旋转中心（模型局部坐标，用于面级配合） */
  center?: number[]
  /** 从 STEP 提取的面级配合特征：完整圆柱面（孔/凸台）与平面 */
  feats?: AssemblyFeature[]
  /** 图号 / 零件号（用于 BOM 归类） */
  part_no?: string
  /** 材料（如 6061-T6 / PLA） */
  material?: string
  /** 供应来源 / 供应商 */
  supplier?: string
  /** 备注 */
  note?: string
  /** 子装配 / 分组名（同组零件拖拽时整体移动） */
  group?: string
  /** 惯性张量（质心处，g·mm²）与主惯性矩 */
  inertia?: number[][]
  principal?: number[]
}

export interface AssemblyBomRow {
  no: number
  part_no: string
  name: string
  qty: number
  material: string
  supplier: string
  density?: number
  unit_mass_g: number
  total_mass_g: number
  mass_g?: number
  volume_cm3: number
  total_volume_cm3?: number
  note: string
  project?: string
  version?: number
  ref_name?: string
  spec?: string
}

export interface AssemblyFeature {
  i: number
  k: 'cyl' | 'plane' | string
  p: number[]
  a?: number[]
  n?: number[]
  r?: number
  boss?: boolean
  area?: number
}

export interface AssemblyMate {
  a: string
  b: string
  type: 'distance' | 'align' | 'coaxial' | 'tangent' | 'flush' | string
  axis: 'x' | 'y' | 'z' | string
  value?: number
  /** 面级配合：a / b 侧特征下标（见 AssemblyFeature.i） */
  af?: number | '' | null
  bf?: number | '' | null
  /** 相切配合：internal = 内切（默认外切） */
  mode?: string
}

export interface AssemblyInterference {
  a: string
  b: string
  a_name: string
  b_name: string
  volume_mm3: number
  bbox?: any
}

export interface AssemblyPayload {
  items: AssemblyItem[]
  mates: AssemblyMate[]
  interferences: AssemblyInterference[]
  total: {
    count: number
    volume_cm3: number
    mass_g: number
    centroid?: number[]
    bbox?: { min: number[]; max: number[] }
    inertia?: number[][]
    principal?: number[]
  }
  ok: boolean
  saved: { items: AssemblyItem[]; mates: AssemblyMate[] }
  projects: Array<{ id: string; name: string; version: number; category: string }>
  /** 装配明细表（同图号/名称/材料合并数量） */
  bom?: AssemblyBomRow[]
  /** 子装配 / 分组汇总 */
  groups?: Array<{ name: string; count: number; volume_cm3: number; mass_g: number; centroid: number[]; ids: string[] }>
}

export interface SketchViolation {
  index: number
  type: string
  residual: number
}

export interface SheetBendIn {
  name: string
  angle: number
  r: number
  k: number
  flange_a: number
  flange_b: number
  pos?: number
}

export interface SheetTable {
  material: string
  thickness: number
  k_factor: number
  bend_r: number
  bends: SheetBendIn[]
  holes: Array<{ name: string; d: number; to_bend: number | string }>
  [k: string]: unknown
}

export interface SheetCompute {
  ok: boolean
  material: string
  thickness: number
  k_factor: number
  bend_r: number
  bends: Array<Record<string, any>>
  holes: Array<Record<string, any>>
  total_ba: number
  total_bd: number
  flat_length_chain: number
  flat_length_sum: number
  warnings: string[]
  min_bend_r: number
  formula: Record<string, string>
}

export interface MeshWall {
  ok: boolean
  samples: number
  min_mm: number
  p10_mm: number
  median_mm: number
  max_mm: number
}

export interface MeshSupport {
  ok: boolean
  overhang_mm2: number
  total_mm2: number
  overhang_ratio: number
  needs_support: boolean
  tip: string
}

export interface MeshProcessed {
  token: string
  version: number
  ops: string[]
  logs: string[]
  before: number | Record<string, any>
  after: number | Record<string, any>
  stl_url: string
  created_at: string
}

export interface MeshAnalysis {
  ok: boolean
  triangles: number
  vertices: number
  edges: number
  boundary_edges: number
  nonmanifold_edges: number
  degenerate: number
  duplicate_faces: number
  watertight: boolean
  components?: number
  volume?: number
  wall: MeshWall
  support: MeshSupport
  version: number
  processed: MeshProcessed | null
}

export interface BranchItem {
  id: number
  name: string
  code: string
  base_code?: string
  base_version?: number
  note?: string
  is_default: boolean
  merged_into?: number | null
  created_at: string
  updated_at: string
  lines?: number
}

export interface SnapshotItem {
  id: number
  name: string
  note?: string
  version: number
  code: string
  created_at: string
  lines?: number
}

export interface CommentItem {
  id: number
  version: number
  body: string
  resolved: boolean
  line?: number | null
  author?: string
  created_at: string
}

export interface DrawingSpec {
  product: string
  sheetTitle: string
  sheetPill: string
  docNo: string
  overall: { length: number; width: number; height: number }
  callouts: Array<Record<string, any>>
  notes: string[]
  [k: string]: unknown
}

export interface Appearance {
  material: string
  process: string
  color: string
  metalness: number
  roughness: number
  opacity: number
  infill: number
}

export interface AppearanceResp {
  appearance: Appearance
  materials: Array<{ key: string; name: string; [k: string]: any }>
  processes: Array<{ key: string; name: string; [k: string]: any }>
}

export interface AiPreviewResp {
  ok: boolean
  kind: string
  reply: string
  error?: string
  code?: string
  diff?: string[]
  diff_truncated?: boolean
  meta?: ModelBrief
  preview?: PreviewInfo
}

export interface ProjectResult {
  ok: boolean
  changed?: boolean
  version?: VersionInfo | null
  project?: ProjectSummary
  detail?: ProjectDetail
  code?: string
  features?: FeatureItem[]
  variables?: FeatureVar[]
  reply?: string
  preview?: PreviewInfo
  [k: string]: any
}

const TOKEN_KEY = 'cadforge_token'
const USER_KEY = 'cadforge_user'

export function getToken(): string {
  return localStorage.getItem(TOKEN_KEY) || ''
}

export function setAuth(token: string, user: User) {
  localStorage.setItem(TOKEN_KEY, token)
  localStorage.setItem(USER_KEY, JSON.stringify(user))
}

export function clearAuth() {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(USER_KEY)
}

export function cachedUser(): User | null {
  try {
    const s = localStorage.getItem(USER_KEY)
    return s ? (JSON.parse(s) as User) : null
  } catch {
    return null
  }
}

export class ApiError extends Error {
  status: number
  /** 响应体（如 409 合并冲突的 conflicts 数组） */
  data: any
  constructor(status: number, message: string, data: any = null) {
    super(message)
    this.status = status
    this.data = data
  }
}

function errText(detail: unknown): string {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail.map((d: { msg?: string }) => d?.msg || JSON.stringify(d)).join('；')
  }
  if (detail && typeof detail === 'object') return JSON.stringify(detail)
  return ''
}

let onUnauthorized: (() => void) | null = null
export function setUnauthorizedHandler(fn: () => void) {
  onUnauthorized = fn
}

export async function request<T>(method: string, path: string, body?: unknown, opts?: { raw?: boolean }): Promise<T> {
  const headers: Record<string, string> = {}
  const token = getToken()
  if (token) headers['Authorization'] = 'Bearer ' + token
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  let res: Response
  try {
    res = await fetch(path, { method, headers, body: body !== undefined ? JSON.stringify(body) : undefined })
  } catch (e) {
    throw new ApiError(0, tr('网络错误：无法连接服务器', 'Network error: cannot reach the server'))
  }
  if (res.status === 401 && !opts?.raw) {
    clearAuth()
    if (onUnauthorized) onUnauthorized()
    throw new ApiError(401, tr('登录已过期，请重新登录', 'Session expired, please sign in again'))
  }
  let data: any = null
  const ct = res.headers.get('content-type') || ''
  if (ct.includes('application/json')) {
    data = await res.json().catch(() => null)
  }
  if (!res.ok) {
    const msg = errText(data?.detail) || tr(`请求失败（HTTP ${res.status}）`, `Request failed (HTTP ${res.status})`)
    throw new ApiError(res.status, msg, data)
  }
  return data as T
}

export const api = {
  get: <T>(path: string, opts?: { raw?: boolean }) => request<T>('GET', path, undefined, opts),
  post: <T>(path: string, body?: unknown) => request<T>('POST', path, body ?? {}),
  put: <T>(path: string, body?: unknown) => request<T>('PUT', path, body ?? {}),
  patch: <T>(path: string, body?: unknown) => request<T>('PATCH', path, body ?? {}),
  del: <T>(path: string) => request<T>('DELETE', path),
}

/** 带鉴权拉取二进制资源并返回 Blob */
export async function fetchBlob(path: string): Promise<Blob> {
  const token = getToken()
  const headers: Record<string, string> = {}
  if (token) headers['Authorization'] = 'Bearer ' + token
  const res = await fetch(path, { headers })
  if (res.status === 401) {
    clearAuth()
    if (onUnauthorized) onUnauthorized()
    throw new ApiError(401, tr('登录已过期，请重新登录', 'Session expired, please sign in again'))
  }
  if (!res.ok) {
    let msg = tr(`加载失败（HTTP ${res.status}）`, `Load failed (HTTP ${res.status})`)
    try {
      const j = await res.json()
      msg = errText(j?.detail) || msg
    } catch {
      /* ignore */
    }
    throw new ApiError(res.status, msg)
  }
  return res.blob()
}

export async function downloadFile(path: string, filename: string): Promise<void> {
  const blob = await fetchBlob(path)
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 5000)
}

function saveBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 5000)
}

/** 从 Content-Disposition 解析文件名（优先 filename*） */
export function parseDisposition(cd: string): string {
  if (!cd) return ''
  const star = cd.match(/filename\*=UTF-8''([^;]+)/i)
  if (star) {
    try {
      return decodeURIComponent(star[1].trim().replace(/^"|"$/g, ''))
    } catch {
      return star[1].trim()
    }
  }
  const plain = cd.match(/filename="?([^";]+)"?/i)
  return plain ? plain[1].trim() : ''
}

/** 带鉴权下载，文件名取服务端 Content-Disposition，缺失时回退 fallback；返回实际文件名 */
export async function downloadWithName(path: string, fallback: string): Promise<string> {
  const token = getToken()
  const headers: Record<string, string> = {}
  if (token) headers['Authorization'] = 'Bearer ' + token
  const res = await fetch(path, { headers })
  if (res.status === 401) {
    clearAuth()
    if (onUnauthorized) onUnauthorized()
    throw new ApiError(401, tr('登录已过期，请重新登录', 'Session expired, please sign in again'))
  }
  if (!res.ok) {
    let msg = tr(`下载失败（HTTP ${res.status}）`, `Download failed (HTTP ${res.status})`)
    try {
      const j = await res.json()
      msg = errText(j?.detail) || msg
    } catch {
      /* ignore */
    }
    throw new ApiError(res.status, msg)
  }
  const name = parseDisposition(res.headers.get('content-disposition') || '') || fallback
  saveBlob(await res.blob(), name)
  return name
}

/** 将文本保存为本地文件（Markdown 等） */
export function saveTextFile(text: string, filename: string, mime = 'text/plain;charset=utf-8') {
  saveBlob(new Blob([text], { type: mime }), filename)
}

export async function copyText(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text)
      return true
    }
  } catch {
    /* fallthrough */
  }
  try {
    const ta = document.createElement('textarea')
    ta.value = text
    ta.style.position = 'fixed'
    ta.style.opacity = '0'
    document.body.appendChild(ta)
    ta.select()
    const ok = document.execCommand('copy')
    ta.remove()
    return ok
  } catch {
    return false
  }
}

export function fmtNum(v: number | undefined | null, digits = 1): string {
  if (v === undefined || v === null || Number.isNaN(Number(v))) return '—'
  const n = Number(v)
  const r = Math.round(n * 10 ** digits) / 10 ** digits
  return String(r)
}

export function fmtTime(s: string): string {
  if (!s) return ''
  const d = new Date(s)
  if (Number.isNaN(d.getTime())) return s
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
}

export function shortTime(s: string): string {
  if (!s) return ''
  const d = new Date(s)
  if (Number.isNaN(d.getTime())) return s
  const p = (n: number) => String(n).padStart(2, '0')
  const now = new Date()
  if (d.toDateString() === now.toDateString()) return `${p(d.getHours())}:${p(d.getMinutes())}`
  return `${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
}
