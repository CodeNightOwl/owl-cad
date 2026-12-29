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
}>()

interface TabDef { key: string; label: string; icon: string; hint: string; comp: Component }
const TABS: TabDef[] = [
  { key: 'features', label: '特征', icon: 'layers', hint: '直接修改特征参数、抑制/恢复、重排、回滚、插入新特征', comp: FeaturePanel },
  { key: 'vars', label: '变量', icon: 'sliders', hint: '编辑脚本顶部的尺寸变量，实时驱动整个模型', comp: VarPanel },
  { key: 'direct', label: '直接编辑', icon: 'wrench', hint: '倒圆/倒角、可变半径圆角、面倒圆、面间放样/混合(Loft)、沿边扫掠(沿曲线扫描)、曲面加厚(Thicken Face，含曲面/孔壁缩孔)、删除/调整圆角倒角、删除面(自动愈合)、阵列面/镜像面、复制面、移动面、移动边/偏置边、边法兰(钣金折边)、打孔/沉头/锥形孔、抽壳(向内/向外)、推拉、偏置区域、旋转面(倾斜)、拔模、替换面、镜像、分割/修剪、缩放、偏置、简化体、布尔增/减/交等', comp: DirectPanel },
  { key: 'configs', label: '配置表', icon: 'table', hint: '保存多组参数配置，一键切换、对比与批量重建', comp: ConfigPanel },
  { key: 'sketch', label: '草图', icon: 'ruler', hint: '约束草图绘制，拉伸/旋转/扫掠(沿直线/螺旋/圆/自定义引导线，可多截面缩放)/放样混合(多截面)生成 3D 实体', comp: SketchPanel },
  { key: 'assembly', label: '装配', icon: 'package', hint: '组合多个项目零件，设置配合、检查干涉并预览', comp: AssemblyPanel },
  { key: 'sheet', label: '钣金', icon: 'grid', hint: '折弯表展开计算：BA/BD、展开长度、孔边距校核', comp: SheetPanel },
  { key: 'mesh', label: '网格', icon: 'cube', hint: '网格健康分析、壁厚与悬垂检测、修复/简化/定向', comp: MeshPanel },
  { key: 'collab', label: '协作', icon: 'share', hint: '分支、合并、快照与评论批注', comp: CollabPanel },
  { key: 'drawing', label: '工程图', icon: 'doc', hint: '编辑 2D 工程图标题、尺寸标注与技术要求', comp: DrawingPanel },
  { key: 'ai', label: 'AI 预览', icon: 'sparkle', hint: '先用 AI 生成修改并预览差异，确认后再应用', comp: AiPanel },
  { key: 'appearance', label: '外观', icon: 'palette', hint: '实时调整材质外观、颜色、金属度、粗糙度与透明度', comp: AppearancePanel },
  { key: 'dfm', label: '注塑DFM', icon: 'flask', hint: '注塑工艺 DFM：拔模斜度、脱模方向、壁厚、凸台与孔深校核', comp: DfmPanel },
  { key: 'print', label: '3D打印', icon: 'box', hint: '3D 打印摆向优化：悬垂、支撑、接触面积，并调用本机切片器估算材料与时间', comp: PrintPanel },
  { key: 'nest', label: '套料CAM', icon: 'grid', hint: '2D 零件自动套料排版，并生成 GRBL / LinuxCNC / Marlin 刀路 G-code', comp: NestPanel },
  { key: 'stdparts', label: '标准件', icon: 'gear', hint: '国标标准件参数化库：螺栓、螺母、轴承、O 形圈、型材、步进电机、齿轮', comp: StdPartsPanel },
  { key: 'tol', label: '公差链', icon: 'ruler', hint: '尺寸链分析：极值法、RSS、蒙特卡洛合格率与贡献度', comp: TolPanel },
  { key: 'export', label: '导出', icon: 'download', hint: '导出 STL/STEP/3MF/GLB/USDZ/OBJ、工程图 PDF/DXF、BOM、报价单与整包 ZIP', comp: ExportPanel },
  { key: 'agent', label: '自主设计', icon: 'sparkle', hint: '自然语言描述目标，Agent 多轮改写脚本并自检达成', comp: AgentPanel },
  { key: 'fea', label: '有限元', icon: 'activity', hint: '静力有限元分析：位移、von Mises 应力与安全系数', comp: FeaPanel },
  { key: 'topopt', label: '拓扑晶格', icon: 'target', hint: 'SIMP 拓扑优化与 TPMS 晶格填充轻量化', comp: TopoptPanel },
  { key: 'ecad', label: '板壳配合', icon: 'bolt', hint: '导入 KiCad PCB，校核外壳内腔、限高、侧壁开孔与支撑柱', comp: EcadPanel },
  { key: 'import2d', label: '2D/图片', icon: 'image', hint: 'SVG/DXF 轮廓拉伸为 3D；图片转高度浮雕 / 铭牌（支持 AI 识图）', comp: Import2dPanel },
  { key: 'drawingadv', label: '高级工程图', icon: 'doc', hint: 'UG 制图式 3D→2D 多页工程图：三视图+等轴测、精确轮廓剖视图（45° 剖面线，按比例或按坐标 mm 定位）、标题栏、局部放大、孔表、形位公差与明细栏，导出 SVG/DXF/PDF', comp: DrawingAdvPanel },
  { key: 'motion', label: '运动仿真', icon: 'play', hint: '装配体旋转 / 爆炸动画 GIF，沿时间轴逐帧干涉检查', comp: MotionPanel },
  { key: 'realtime', label: '实时协作', icon: 'chat', hint: 'WebSocket 多人协作：在线成员、光标/页签同步、聊天与编辑锁', comp: RealtimePanel },
  { key: 'forming', label: '钣金成形', icon: 'archive', hint: '百叶窗、冲桥、压铆、沉孔、释放槽、包边校核与展开图', comp: FormingPanel },
]

const tab = ref<string>(TABS.some((t) => t.key === props.initialTab) ? (props.initialTab as string) : 'features')
const visited = ref<Set<string>>(new Set([tab.value]))
watch(tab, (v) => {
  if (!visited.value.has(v)) visited.value = new Set([...visited.value, v])
})
const curTab = computed(() => TABS.find((t) => t.key === tab.value) || TABS[0])

const pv = ref<StudioPreview | null>(null)
const applying = ref(false)
// 切换页签时清空预览，避免在别的页签误应用上一个页签的修改
watch(tab, () => { if (!applying.value) pv.value = null })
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
      toast(r.reply || '没有变化', 'info')
      return
    }
    const v = verNo(r)
    toast(v !== '' ? `已生成 v${v}` : (r?.reply || '已应用'), 'ok')
    pv.value = null
    emit('applied', r)
  } catch (e) {
    toast(errText(e, '应用失败'), 'error', 5000)
  } finally {
    applying.value = false
  }
}

function clearPreview() {
  pv.value = null
}

function onKey(e: KeyboardEvent) {
  if (e.key !== 'Escape') return
  if (applying.value) return
  if (pv.value) {
    e.preventDefault()
    e.stopPropagation()
    pv.value = null
    return
  }
  // 若焦点在输入框且非空，仅退出输入
  const el = e.target as HTMLElement | null
  if (el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.isContentEditable)) {
    el.blur()
    e.preventDefault()
    return
  }
  emit('close')
}
onMounted(() => window.addEventListener('keydown', onKey, true))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey, true))

defineExpose({ clearPreview })
</script>

<template>
  <Teleport to="body">
    <div class="modal-mask st-mask" @click.self="emit('close')">
      <div class="modal studio" role="dialog" aria-label="高级编辑工作室">
        <div class="modal-head">
          <Icon name="sliders" :size="18" />
          <h3>高级编辑工作室</h3>
          <span class="badge badge-brand">当前 v{{ version }}</span>
          <button class="btn btn-sm btn-icon btn-ghost" title="关闭" @click="emit('close')"><Icon name="close" :size="16" /></button>
        </div>
        <div class="st-body">
          <nav class="st-nav">
            <button
              v-for="t in TABS" :key="t.key" class="st-tab" :class="{ active: tab === t.key }"
              :title="t.hint" @click="tab = t.key"
            >
              <Icon :name="t.icon" :size="17" />
              <span>{{ t.label }}</span>
            </button>
          </nav>
          <section class="st-main">
            <div class="st-title">
              <b>{{ curTab.label }}</b>
              <span class="dim">{{ curTab.hint }}</span>
            </div>
            <div class="st-scroll">
              <KeepAlive>
                <component :is="curTab.comp" v-if="visited.has(tab)" :key="curTab.key" v-bind="extraProps" />
              </KeepAlive>
            </div>
          </section>
          <aside class="st-pv">
            <PreviewBox
              v-if="pv"
              :info="pv.preview"
              :title="pv.title"
              :code="pv.code"
              :busy="applying"
              :can-apply="pv.canApply"
              :apply-label="pv.applyLabel"
              @apply="applyPreview"
              @close="pv = null"
            />
            <div v-else class="pv-empty">
              <Icon name="cubeview" :size="28" />
              <b>预览区</b>
              <p>在左侧做出修改后点击「预览」，<br />这里会显示新模型的立体效果与尺寸。<br />确认无误再点「应用为新版本」，<br />不会影响当前版本。</p>
            </div>
          </aside>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.studio {
  width: 90vw; max-width: 90vw; height: min(880px, 93vh); max-height: 93vh; padding: 0;
}
.studio .modal-head :deep(svg) { color: var(--brand-2); }
.studio .modal-head h3 { flex: 0 0 auto; }
.st-body { flex: 1; min-height: 0; display: flex; }
.st-nav {
  width: 104px; flex-shrink: 0; border-right: 1px solid var(--border); padding: 10px 8px;
  display: flex; flex-direction: column; gap: 4px; overflow-y: auto; background: rgba(255, 255, 255, 0.015);
}
.st-tab {
  display: flex; flex-direction: column; align-items: center; gap: 4px; padding: 9px 4px;
  border-radius: 11px; border: 1px solid transparent; background: transparent; color: var(--text-2);
  font-size: 12px; cursor: pointer; transition: background 0.16s, color 0.16s, border-color 0.16s;
}
.st-tab:hover { background: rgba(148, 163, 184, 0.08); color: var(--text); }
.st-tab.active { background: var(--brand-soft); border-color: var(--brand-line); color: #cdd5ff; }
.st-main { flex: 1 1 auto; min-width: 0; display: flex; flex-direction: column; min-height: 0; }
.st-title {
  display: flex; align-items: baseline; gap: 10px; padding: 12px 16px 8px; flex-shrink: 0;
  border-bottom: 1px solid var(--border);
}
.st-title b { font-size: 14.5px; flex-shrink: 0; }
.st-title span { font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
.st-scroll { flex: 1; overflow-y: auto; overflow-x: hidden; padding: 14px 16px 20px; min-height: 0; }
.st-pv {
  width: 320px; flex-shrink: 0; border-left: 1px solid var(--border); padding: 12px;
  display: flex; flex-direction: column; min-height: 0; background: rgba(255, 255, 255, 0.015);
}
.pv-empty {
  flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center;
  text-align: center; color: var(--text-3); gap: 8px; padding: 20px 12px;
  border: 1px dashed var(--border-strong); border-radius: 14px;
}
.pv-empty b { color: var(--text-2); font-size: 13.5px; }
.pv-empty p { margin: 0; font-size: 12px; line-height: 1.8; }

@media (max-width: 980px) {
  .st-pv { width: 270px; }
}
@media (max-width: 760px) {
  .st-body { flex-direction: column; }
  .st-nav {
    width: auto; flex-direction: row; border-right: 0; border-bottom: 1px solid var(--border);
    padding: 6px 8px; overflow-x: auto; overflow-y: hidden; flex-shrink: 0;
  }
  .st-tab { flex-direction: row; flex-shrink: 0; padding: 7px 10px; gap: 5px; font-size: 12.5px; }
  .st-main { flex: 1 1 50%; }
  .st-pv { width: auto; border-left: 0; border-top: 1px solid var(--border); max-height: 42%; min-height: 200px; }
  .pv-empty { padding: 10px; }
  .pv-empty p br { display: none; }
  .st-title { padding: 8px 12px 6px; }
  .st-title span { display: none; }
  .st-scroll { padding: 10px 12px 14px; }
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
