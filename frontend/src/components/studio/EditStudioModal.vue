<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, provide, ref, toRef, watch, type Component } from 'vue'
import { api, type Appearance, type PickInfo, type VersionInfo } from '../../api'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import PreviewBox from './PreviewBox.vue'
import { StudioKey, errText, type StudioCtx, type StudioPreview } from './ctx'
import FeaturePanel from './FeaturePanel.vue'
import VarPanel from './VarPanel.vue'
import DirectPanel from './DirectPanel.vue'
import ConfigPanel from './ConfigPanel.vue'
import SketchPanel from './SketchPanel.vue'
import AssemblyPanel from './AssemblyPanel.vue'
import SheetPanel from './SheetPanel.vue'
import MeshPanel from './MeshPanel.vue'
import CollabPanel from './CollabPanel.vue'
import DrawingPanel from './DrawingPanel.vue'
import AiPanel from './AiPanel.vue'
import AppearancePanel from './AppearancePanel.vue'
import DfmPanel from './DfmPanel.vue'
import PrintPanel from './PrintPanel.vue'
import NestPanel from './NestPanel.vue'
import StdPartsPanel from './StdPartsPanel.vue'
import TolPanel from './TolPanel.vue'
import ExportPanel from './ExportPanel.vue'
import AgentPanel from './AgentPanel.vue'
import FeaPanel from './FeaPanel.vue'
import TopoptPanel from './TopoptPanel.vue'
import EcadPanel from './EcadPanel.vue'
import Import2dPanel from './Import2dPanel.vue'
import DrawingAdvPanel from './DrawingAdvPanel.vue'
import MotionPanel from './MotionPanel.vue'
import RealtimePanel from './RealtimePanel.vue'
import FormingPanel from './FormingPanel.vue'
import { tr } from '../../i18n'

const props = defineProps<{
  pid: string
  version: number
  versions: VersionInfo[]
  pick?: PickInfo | null
  initialTab?: string
  initialOp?: string
  appearance?: Partial<Appearance> | null
}>()
const emit = defineEmits<{
  (e: 'close'): void
  (e: 'applied', r: any): void
  (e: 'appearance', ap: Partial<Appearance> | null): void
  // 预览内容变化时通知工作区：主 3D 视图直接显示预览 STL（null 表示恢复当前版本）
  (e: 'preview', pv: StudioPreview | null): void
}>()

interface TabDef { key: string; label: string; labelEn: string; icon: string; hint: string; hintEn: string; comp: Component }
const TABS: TabDef[] = [
  { key: 'features', label: '特征', labelEn: 'Features', icon: 'layers', hint: '直接修改特征参数、抑制/恢复、重排、回滚、插入新特征', hintEn: 'Edit feature parameters, suppress/unsuppress, reorder, roll back and insert new features directly', comp: FeaturePanel },
  { key: 'vars', label: '变量', labelEn: 'Variables', icon: 'sliders', hint: '编辑脚本顶部的尺寸变量，实时驱动整个模型', hintEn: 'Edit dimension variables at the top of the script to drive the whole model in real time', comp: VarPanel },
  { key: 'direct', label: '直接编辑', labelEn: 'Direct Edit', icon: 'wrench', hint: '倒圆/倒角、可变半径圆角、面倒圆、面间放样/混合(Loft)、沿边扫掠(沿曲线扫描)、曲面加厚(Thicken Face，含曲面/孔壁缩孔)、删除/调整圆角倒角、删除面(自动愈合)、阵列面/镜像面、复制面、移动面、移动边/偏置边、边法兰(钣金折边)、打孔/沉头/锥形孔、抽壳(向内/向外)、推拉、偏置区域、旋转面(倾斜)、拔模、替换面、镜像、分割/修剪、缩放、偏置、简化体、布尔增/减/交等', hintEn: 'Fillet/chamfer, variable-radius fillet, face blend, face-to-face loft/blend, sweep along edge (sweep along curve), thicken face (including curved faces and shrinking hole walls), delete/adjust fillets and chamfers, delete face (auto-heal), pattern/mirror faces, copy face, move face, move/offset edge, edge flange (sheet metal), hole/countersink/tapered hole, shell (inward/outward), push-pull, offset region, rotate face (tilt), draft, replace face, mirror, split/trim, scale, offset, simplify, boolean add/subtract/intersect, etc.', comp: DirectPanel },
  { key: 'configs', label: '配置表', labelEn: 'Configurations', icon: 'table', hint: '保存多组参数配置，一键切换、对比与批量重建', hintEn: 'Save multiple parameter sets; switch, compare and batch-rebuild in one click', comp: ConfigPanel },
  { key: 'sketch', label: '草图', labelEn: 'Sketch', icon: 'ruler', hint: '约束草图绘制，拉伸/旋转/扫掠(沿直线/螺旋/圆/自定义引导线，可多截面缩放)/放样混合(多截面)生成 3D 实体', hintEn: 'Constrained sketching; extrude/revolve/sweep (along a line/helix/circle/custom guide curve, with multi-section scaling)/loft blend (multi-section) to create 3D solids', comp: SketchPanel },
  { key: 'assembly', label: '装配', labelEn: 'Assembly', icon: 'package', hint: '组合多个项目零件，设置配合、检查干涉并预览', hintEn: 'Combine parts from multiple projects, add mates, check interference and preview', comp: AssemblyPanel },
  { key: 'sheet', label: '钣金', labelEn: 'Sheet Metal', icon: 'grid', hint: '折弯表展开计算：BA/BD、展开长度、孔边距校核', hintEn: 'Bend table flattening: BA/BD, flat length and hole-edge distance checks', comp: SheetPanel },
  { key: 'mesh', label: '网格', labelEn: 'Mesh', icon: 'cube', hint: '网格健康分析、壁厚与悬垂检测、修复/简化/定向', hintEn: 'Mesh health analysis, wall thickness and overhang detection, repair/simplify/orient', comp: MeshPanel },
  { key: 'collab', label: '协作', labelEn: 'Collaboration', icon: 'share', hint: '分支、合并、快照与评论批注', hintEn: 'Branches, merges, snapshots and review comments', comp: CollabPanel },
  { key: 'drawing', label: '工程图', labelEn: 'Drawing', icon: 'doc', hint: '编辑 2D 工程图标题、尺寸标注与技术要求', hintEn: 'Edit 2D drawing title blocks, dimensions and technical requirements', comp: DrawingPanel },
  { key: 'ai', label: 'AI 预览', labelEn: 'AI Preview', icon: 'sparkle', hint: '先用 AI 生成修改并预览差异，确认后再应用', hintEn: 'Let AI generate an edit and preview the diff first, then apply it after confirming', comp: AiPanel },
  { key: 'appearance', label: '外观', labelEn: 'Appearance', icon: 'palette', hint: '实时调整材质外观、颜色、金属度、粗糙度与透明度', hintEn: 'Adjust material appearance, color, metalness, roughness and opacity in real time', comp: AppearancePanel },
  { key: 'dfm', label: '注塑DFM', labelEn: 'Injection DFM', icon: 'flask', hint: '注塑工艺 DFM：拔模斜度、脱模方向、壁厚、凸台与孔深校核', hintEn: 'Injection molding DFM: draft angle, pull direction, wall thickness, bosses and hole depth checks', comp: DfmPanel },
  { key: 'print', label: '3D打印', labelEn: '3D Print', icon: 'box', hint: '3D 打印摆向优化：悬垂、支撑、接触面积，并调用本机切片器估算材料与时间', hintEn: 'Print orientation optimization: overhangs, supports, contact area, plus the local slicer to estimate material and time', comp: PrintPanel },
  { key: 'nest', label: '套料CAM', labelEn: 'Nesting CAM', icon: 'grid', hint: '2D 零件自动套料排版，并生成 GRBL / LinuxCNC / Marlin 刀路 G-code', hintEn: 'Automatic 2D part nesting and GRBL / LinuxCNC / Marlin toolpath G-code generation', comp: NestPanel },
  { key: 'stdparts', label: '标准件', labelEn: 'Std. Parts', icon: 'gear', hint: '国标标准件参数化库：螺栓、螺母、轴承、O 形圈、型材、步进电机、齿轮', hintEn: 'Parametric GB standard part library: bolts, nuts, bearings, O-rings, profiles, stepper motors, gears', comp: StdPartsPanel },
  { key: 'tol', label: '公差链', labelEn: 'Tolerance Stack', icon: 'ruler', hint: '尺寸链分析：极值法、RSS、蒙特卡洛合格率与贡献度', hintEn: 'Dimension chain analysis: worst-case, RSS, Monte Carlo yield and contribution', comp: TolPanel },
  { key: 'export', label: '导出', labelEn: 'Export', icon: 'download', hint: '导出 STL/STEP/3MF/GLB/USDZ/OBJ、工程图 PDF/DXF、BOM、报价单与整包 ZIP', hintEn: 'Export STL/STEP/3MF/GLB/USDZ/OBJ, drawing PDF/DXF, BOM, quotation and a full ZIP package', comp: ExportPanel },
  { key: 'agent', label: '自主设计', labelEn: 'Autonomous Design', icon: 'sparkle', hint: '自然语言描述目标，Agent 多轮改写脚本并自检达成', hintEn: 'Describe the goal in natural language; the Agent iteratively rewrites the script and self-checks', comp: AgentPanel },
  { key: 'fea', label: '有限元', labelEn: 'FEA', icon: 'activity', hint: '静力有限元分析：位移、von Mises 应力与安全系数', hintEn: 'Static finite element analysis: displacement, von Mises stress and safety factor', comp: FeaPanel },
  { key: 'topopt', label: '拓扑晶格', labelEn: 'Topology & Lattice', icon: 'target', hint: 'SIMP 拓扑优化与 TPMS 晶格填充轻量化', hintEn: 'SIMP topology optimization and TPMS lattice infill for lightweighting', comp: TopoptPanel },
  { key: 'ecad', label: '板壳配合', labelEn: 'PCB Fit', icon: 'bolt', hint: '导入 KiCad PCB，校核外壳内腔、限高、侧壁开孔与支撑柱', hintEn: 'Import KiCad PCB; check enclosure cavity, height clearance, side-wall cutouts and standoffs', comp: EcadPanel },
  { key: 'import2d', label: '2D/图片', labelEn: '2D / Image', icon: 'image', hint: 'SVG/DXF 轮廓拉伸为 3D；图片转高度浮雕 / 铭牌（支持 AI 识图）', hintEn: 'Extrude SVG/DXF contours to 3D; convert images to height relief / nameplates (AI vision supported)', comp: Import2dPanel },
  { key: 'drawingadv', label: '高级工程图', labelEn: 'Advanced Drawing', icon: 'doc', hint: 'UG 制图式 3D→2D 多页工程图：三视图+等轴测、精确轮廓剖视图（45° 剖面线，按比例或按坐标 mm 定位）、标题栏、局部放大、孔表、形位公差与明细栏，导出 SVG/DXF/PDF', hintEn: 'UG-style 3D→2D multi-page drawings: three views + isometric, accurate section views (45° hatching, scaled or positioned by mm coordinates), title block, detail views, hole table, GD&T and BOM; export SVG/DXF/PDF', comp: DrawingAdvPanel },
  { key: 'motion', label: '运动仿真', labelEn: 'Motion', icon: 'play', hint: '装配体旋转 / 爆炸动画 GIF，沿时间轴逐帧干涉检查', hintEn: 'Assembly rotation / exploded-view animation GIF with frame-by-frame interference checks along the timeline', comp: MotionPanel },
  { key: 'realtime', label: '实时协作', labelEn: 'Real-time Collab', icon: 'chat', hint: 'WebSocket 多人协作：在线成员、光标/页签同步、聊天与编辑锁', hintEn: 'WebSocket multiplayer: online members, cursor/tab sync, chat and edit locks', comp: RealtimePanel },
  { key: 'forming', label: '钣金成形', labelEn: 'Sheet Forming', icon: 'archive', hint: '百叶窗、冲桥、压铆、沉孔、释放槽、包边校核与展开图', hintEn: 'Louvers, bridges, clinching, countersinks, relief slots, hemming checks and flat patterns', comp: FormingPanel },
]
const tabs = computed(() => TABS.map((t) => ({ ...t, label: tr(t.label, t.labelEn), hint: tr(t.hint, t.hintEn) })))

const tab = ref<string>(TABS.some((t) => t.key === props.initialTab) ? (props.initialTab as string) : 'features')
const visited = ref<Set<string>>(new Set([tab.value]))
watch(tab, (v) => {
  if (!visited.value.has(v)) visited.value = new Set([...visited.value, v])
})
const curTab = computed(() => tabs.value.find((t) => t.key === tab.value) || tabs.value[0])

const pv = ref<StudioPreview | null>(null)
const applying = ref(false)
// 切换页签时清空预览，避免在别的页签误应用上一个页签的修改
watch(tab, () => { if (!applying.value) pv.value = null })
// 预览内容变化 → 通知工作区把主 3D 视图切到预览 STL（或恢复当前版本）
watch(pv, (v) => emit('preview', v))
const op = ref<string>(props.initialOp || 'fillet')
watch(() => props.initialOp, (v) => { if (v) { op.value = v; tab.value = 'direct' } })
watch(() => props.initialTab, (v) => { if (v && TABS.some((t) => t.key === v)) tab.value = v })

const version = toRef(props, 'version')
const versions = toRef(props, 'versions')
const pidRef = toRef(props, 'pid')
const pickRef = computed<PickInfo | null>(() => props.pick || null)

const ctx: StudioCtx = {
  pid: pidRef,
  version,
  versions,
  pick: pickRef,
  preview(s: StudioPreview) {
    pv.value = s
  },
  applied(r: any) {
    pv.value = null
    emit('applied', r)
  },
  setAppearance(ap: Partial<Appearance> | null) {
    emit('appearance', ap)
  },
}
provide(StudioKey, ctx)

const extraProps = computed<Record<string, unknown>>(() => {
  if (tab.value === 'direct') return { initialOp: op.value }
  return {}
})

function verNo(r: any): number | string {
  if (!r) return ''
  if (typeof r.version === 'number') return r.version
  if (r.version && typeof r.version.version === 'number') return r.version.version
  return ''
}

async function applyPreview() {
  const cur = pv.value
  if (!cur || applying.value) return
  applying.value = true
  try {
    let r: any
    if (cur.apply) r = await api.post(cur.apply.url, cur.apply.body || {})
    else r = await api.post(`/api/projects/${props.pid}/code/apply`, { code: cur.code || '', note: cur.note || '', source: cur.source || 'manual' })
    if (r && r.changed === false) {
      toast(r.reply || tr('没有变化', 'No changes'), 'info')
      return
    }
    const v = verNo(r)
    toast(v !== '' ? tr(`已生成 v${v}`, `Generated v${v}`) : (r?.reply || tr('已应用', 'Applied')), 'ok')
    pv.value = null
    emit('applied', r)
  } catch (e) {
    toast(errText(e, tr('应用失败', 'Apply failed')), 'error', 5000)
  } finally {
    applying.value = false
  }
}

function clearPreview() {
  pv.value = null
}

// 面板收起 / 展开（与特征树一致，收起后在左侧留一个小按钮）
const collapsed = ref(false)
function expand() {
  collapsed.value = false
}
// 拖动右边缘调整面板宽度
const dockW = ref(480)
try {
  const w = Number(localStorage.getItem('owl-studio-w'))
  if (w >= 340 && w <= 900) dockW.value = w
} catch { /* ignore */ }
function startResize(e: PointerEvent) {
  if (e.button !== 0) return
  e.preventDefault()
  const sx = e.clientX
  const sw = dockW.value
  const move = (ev: PointerEvent) => {
    const maxW = Math.max(340, (window.innerWidth || 1440) - 24)
    dockW.value = Math.round(Math.max(340, Math.min(900, maxW, sw + ev.clientX - sx)))
  }
  const up = () => {
    window.removeEventListener('pointermove', move)
    window.removeEventListener('pointerup', up)
    try { localStorage.setItem('owl-studio-w', String(dockW.value)) } catch { /* ignore */ }
  }
  window.addEventListener('pointermove', move)
  window.addEventListener('pointerup', up)
}

const rootEl = ref<HTMLElement | null>(null)
function onKey(e: KeyboardEvent) {
  if (e.key !== 'Escape') return
  if (applying.value) return
  if (pv.value) {
    e.preventDefault()
    e.stopPropagation()
    pv.value = null
    return
  }
  // 若焦点在输入框，仅退出输入
  const el = e.target as HTMLElement | null
  if (el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.isContentEditable)) {
    el.blur()
    e.preventDefault()
    return
  }
  // 非模态浮动面板：仅当焦点在面板内（或页面上无焦点）时 Esc 才关闭，避免影响 3D 视区操作
  const active = document.activeElement
  if (active === document.body || (rootEl.value && rootEl.value.contains(active))) emit('close')
}
onMounted(() => window.addEventListener('keydown', onKey, true))
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKey, true)
  emit('preview', null)
})

defineExpose({ clearPreview, expand, applyPreview })
</script>

<template>
  <div ref="rootEl" class="studio-dock" :class="{ collapsed }">
    <div v-show="!collapsed" class="studio-panel" :style="{ width: dockW + 'px' }" role="region" :aria-label="tr('高级编辑工作室', 'Advanced Edit Studio')">
      <div class="sd-head">
        <Icon name="sliders" :size="16" />
        <b>{{ tr('高级编辑工作室', 'Advanced Edit Studio') }}</b>
        <span class="badge badge-brand">v{{ version }}</span>
        <span v-if="pv" class="sd-pv-flag" :title="tr('主 3D 视图正在显示未应用的修改预览', 'The main 3D view is showing an unapplied preview')"><i></i>{{ tr('预览中', 'Previewing') }}</span>
        <span class="sd-grow"></span>
        <button class="btn btn-sm btn-icon btn-ghost" :title="tr('收起工作室（Esc 关闭）', 'Collapse studio (Esc to close)')" @click="collapsed = true"><Icon name="back" :size="15" /></button>
        <button class="btn btn-sm btn-icon btn-ghost" :title="tr('关闭工作室', 'Close studio')" @click="emit('close')"><Icon name="close" :size="15" /></button>
      </div>
      <div class="sd-body">
        <nav class="st-nav">
          <button
            v-for="t in tabs" :key="t.key" class="st-tab" :class="{ active: tab === t.key }"
            :title="t.hint" @click="tab = t.key"
          >
            <Icon :name="t.icon" :size="16" />
            <span>{{ t.label }}</span>
          </button>
        </nav>
        <section class="sd-main">
          <div class="sd-title">
            <b>{{ curTab.label }}</b>
            <span class="dim" :title="curTab.hint">{{ curTab.hint }}</span>
          </div>
          <div class="st-scroll">
            <KeepAlive>
              <component :is="curTab.comp" v-if="visited.has(tab)" :key="curTab.key" v-bind="extraProps" />
            </KeepAlive>
          </div>
        </section>
      </div>
      <PreviewBox
        v-if="pv"
        inline
        :info="pv.preview"
        :title="pv.title"
        :code="pv.code"
        :busy="applying"
        :can-apply="pv.canApply"
        :apply-label="pv.applyLabel"
        @apply="applyPreview"
        @close="clearPreview"
      />
      <div v-else class="sd-tip"><Icon name="cubeview" :size="12" />{{ tr('修改后点「预览」，效果直接在主 3D 视图实时显示，确认后再应用为新版本', 'Click "Preview" after editing to see changes live in the main 3D view, then apply them as a new version') }}</div>
      <div class="sd-resize" :title="tr('拖动调整面板宽度', 'Drag to resize panel')" @pointerdown="startResize"></div>
    </div>
    <button v-if="collapsed" class="sd-open" :title="tr('展开高级编辑工作室', 'Expand Advanced Edit Studio')" @click="collapsed = false">
      <Icon name="sliders" :size="15" /><span>{{ tr('高级编辑', 'Edit Studio') }}</span>
      <i v-if="pv" class="sd-open-dot"></i>
    </button>
  </div>
</template>

<style scoped>
/* 浮动工作室：停靠在 3D 视区左侧（与特征树同位），不遮挡右侧 3D 交互 */
.studio-dock {
  position: absolute; left: 12px; top: 12px; bottom: 12px; z-index: 8;
  display: flex; flex-direction: column; align-items: flex-start;
  max-width: calc(100% - 24px); pointer-events: none;
}
.studio-panel {
  position: relative; pointer-events: auto; height: 100%; min-height: 0; max-width: 100%;
  display: flex; flex-direction: column; overflow: hidden;
  border-radius: 14px; border: 1px solid rgba(148, 163, 184, 0.26);
  background: rgba(10, 15, 29, 0.9); backdrop-filter: blur(16px) saturate(1.25); -webkit-backdrop-filter: blur(16px) saturate(1.25);
  box-shadow: 0 14px 36px rgba(0, 0, 0, 0.48);
}
.sd-head {
  display: flex; align-items: center; gap: 6px; height: 44px; padding: 0 6px 0 12px; flex-shrink: 0;
  border-bottom: 1px solid var(--border);
}
.sd-head > :deep(svg) { color: var(--brand-2); flex-shrink: 0; }
.sd-head b { font-size: 13.5px; font-weight: 650; white-space: nowrap; }
.sd-head .badge { flex-shrink: 0; }
.sd-grow { flex: 1; min-width: 0; }
.sd-head .btn-icon { width: 28px; height: 28px; flex-shrink: 0; }
.sd-pv-flag { display: inline-flex; align-items: center; gap: 4px; font-size: 11px; color: #fcd34d; white-space: nowrap; }
.sd-pv-flag i { width: 6px; height: 6px; border-radius: 50%; background: #fbbf24; box-shadow: 0 0 6px #fbbf24; }
.sd-body { flex: 1; min-height: 0; display: flex; }
.st-nav {
  width: 88px; flex-shrink: 0; border-right: 1px solid var(--border); padding: 6px 5px;
  display: flex; flex-direction: column; gap: 2px; overflow-y: auto; background: rgba(255, 255, 255, 0.015);
  scrollbar-width: thin;
}
.st-tab {
  display: flex; flex-direction: column; align-items: center; gap: 3px; padding: 7px 2px; flex-shrink: 0;
  border-radius: 9px; border: 1px solid transparent; background: transparent; color: var(--text-2);
  font-size: 11.5px; cursor: pointer; transition: background 0.16s, color 0.16s, border-color 0.16s; white-space: nowrap;
}
.st-tab:hover { background: rgba(148, 163, 184, 0.08); color: var(--text); }
.st-tab.active { background: var(--brand-soft); border-color: var(--brand-line); color: #cdd5ff; }
.sd-main { flex: 1 1 auto; min-width: 0; display: flex; flex-direction: column; min-height: 0; }
.sd-title {
  display: flex; align-items: baseline; gap: 8px; padding: 9px 12px 7px; flex-shrink: 0;
  border-bottom: 1px solid var(--border);
}
.sd-title b { font-size: 13.5px; flex-shrink: 0; }
.sd-title span { font-size: 11.5px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
.st-scroll { flex: 1; overflow-y: auto; overflow-x: hidden; padding: 12px 12px 18px; min-height: 0; }
.sd-tip {
  display: flex; align-items: center; gap: 6px; flex-shrink: 0; padding: 7px 10px;
  border-top: 1px solid var(--border); background: rgba(255, 255, 255, 0.02);
  font-size: 11.5px; color: var(--text-3); line-height: 1.5;
}
.sd-tip :deep(svg) { color: var(--brand-2); flex-shrink: 0; }
.sd-resize { position: absolute; top: 0; right: 0; bottom: 0; width: 8px; cursor: col-resize; touch-action: none; }
.sd-resize:hover { background: linear-gradient(90deg, transparent, rgba(125, 211, 252, 0.28)); }
.sd-open {
  pointer-events: auto; display: inline-flex; align-items: center; gap: 6px; height: 32px; padding: 0 11px;
  border-radius: 10px; border: 1px solid rgba(129, 140, 248, 0.35); background: rgba(10, 15, 29, 0.84);
  backdrop-filter: blur(14px) saturate(1.25); -webkit-backdrop-filter: blur(14px) saturate(1.25);
  color: #dbe4f5; font-size: 12.5px; cursor: pointer; box-shadow: 0 8px 22px rgba(0, 0, 0, 0.38);
  transition: border-color 0.14s, color 0.14s;
}
.sd-open:hover { border-color: rgba(125, 211, 252, 0.6); color: #fff; }
.sd-open :deep(svg) { color: #a5b4fc; }
.sd-open-dot { width: 8px; height: 8px; border-radius: 50%; background: #fbbf24; box-shadow: 0 0 6px #fbbf24; }

@media (max-width: 760px) {
  .studio-dock { left: 8px; right: 8px; top: 8px; bottom: 8px; max-width: none; }
  .studio-panel { width: 100% !important; max-width: none; }
  .sd-resize { display: none; }
  .sd-body { flex-direction: column; }
  .st-nav {
    width: auto; flex-direction: row; border-right: 0; border-bottom: 1px solid var(--border);
    padding: 5px 6px; overflow-x: auto; overflow-y: hidden; flex-shrink: 0;
  }
  .st-tab { flex-direction: row; padding: 6px 9px; gap: 4px; font-size: 12px; }
  .sd-title { padding: 7px 10px 5px; }
  .sd-title span { display: none; }
  .st-scroll { padding: 10px 10px 14px; }
}
</style>

<!-- 面板共用样式（仅作用于 .st- 前缀类） -->
<style>
.st-sec { margin-bottom: 16px; }
.st-sec > h4 {
  margin: 0 0 8px; font-size: 13px; font-weight: 600; color: var(--text);
  display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
}
.st-sec > h4 .grow { flex: 1; }
.st-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.st-form { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 10px 12px; }
.st-field { display: flex; flex-direction: column; gap: 4px; min-width: 0; }
.st-field > label { font-size: 11.5px; color: var(--text-3); display: flex; align-items: center; gap: 4px; }
.st-field > label .unit { color: var(--text-3); font-weight: 400; }
.st-field.wide { grid-column: 1 / -1; }
.st-field .input, .st-field .select, .st-field .textarea { width: 100%; min-width: 0; }
.st-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-top: 10px; }
.st-note { font-size: 12px; color: var(--text-3); line-height: 1.6; margin: 6px 0 0; }
.st-err { font-size: 12.5px; color: #fca5a5; background: rgba(239, 68, 68, 0.1); border: 1px solid rgba(239, 68, 68, 0.3); border-radius: 9px; padding: 8px 10px; margin-top: 8px; white-space: pre-wrap; word-break: break-word; }
.st-ok { font-size: 12.5px; color: #86efac; background: rgba(34, 197, 94, 0.1); border: 1px solid rgba(34, 197, 94, 0.3); border-radius: 9px; padding: 8px 10px; margin-top: 8px; white-space: pre-wrap; }
.st-empty { text-align: center; color: var(--text-3); font-size: 13px; padding: 26px 10px; border: 1px dashed var(--border-strong); border-radius: 12px; }
.st-list { display: flex; flex-direction: column; gap: 6px; }
.st-card { border: 1px solid var(--border); border-radius: 11px; padding: 9px 11px; background: rgba(148, 163, 184, 0.04); }
.st-card.active { border-color: var(--brand-line); background: var(--brand-soft); }
.st-mono { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
.st-pill { display: inline-flex; align-items: center; gap: 4px; font-size: 11px; padding: 1px 7px; border-radius: 99px; background: rgba(148, 163, 184, 0.14); color: var(--text-2); white-space: nowrap; }
.st-pill.ok { background: rgba(34, 197, 94, 0.16); color: #86efac; }
.st-pill.warn { background: rgba(245, 158, 11, 0.16); color: #fcd34d; }
.st-pill.err { background: rgba(239, 68, 68, 0.16); color: #fca5a5; }
.st-pill.brand { background: var(--brand-soft); color: #b9c3ff; }
.st-table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
.st-table th, .st-table td { text-align: left; padding: 6px 8px; border-bottom: 1px solid var(--border); white-space: nowrap; }
.st-table th { color: var(--text-3); font-weight: 500; font-size: 11.5px; position: sticky; top: 0; background: var(--panel); }
.st-table-wrap { overflow: auto; border: 1px solid var(--border); border-radius: 11px; max-height: 340px; }
.st-kv { display: grid; grid-template-columns: repeat(auto-fill, minmax(128px, 1fr)); gap: 6px; }
.st-kv > div { background: rgba(148, 163, 184, 0.07); border: 1px solid var(--border); border-radius: 9px; padding: 6px 8px; display: flex; flex-direction: column; gap: 1px; min-width: 0; }
.st-kv span { font-size: 11px; color: var(--text-3); }
.st-kv b { font-size: 12.5px; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.st-tabs { display: flex; gap: 4px; border-bottom: 1px solid var(--border); margin-bottom: 12px; overflow-x: auto; }
.st-tabs button {
  background: transparent; border: 0; border-bottom: 2px solid transparent; color: var(--text-3);
  padding: 7px 12px; font-size: 13px; cursor: pointer; white-space: nowrap;
}
.st-tabs button:hover { color: var(--text); }
.st-tabs button.active { color: var(--text); border-bottom-color: var(--brand); }
.st-input-sm { padding: 4px 6px; font-size: 12px; height: 28px; }
</style>
