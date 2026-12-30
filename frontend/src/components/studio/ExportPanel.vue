<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { api, downloadWithName, fmtNum } from '../../api'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import { useStudio, errText } from './ctx'
import { tr } from '../../i18n'

const ctx = useStudio()
const busy = ref('')
const error = ref('')
const materials = ref<Array<{ key: string; name: string }>>([])
const processes = ref<Array<{ key: string; name: string }>>([])
const opt = reactive({
  material: '', process: '', color: '#9fc3f0', infill: 25, batch: 1000,
})

const ver = computed(() => ctx.version.value)

onMounted(async () => {
  try {
    const r = await api.get<any>(`/api/projects/${ctx.pid.value}/appearance`)
    materials.value = r.materials || []
    processes.value = r.processes || []
    if (r.appearance?.material) opt.material = r.appearance.material
    if (r.appearance?.process) opt.process = r.appearance.process
    if (r.appearance?.color) opt.color = r.appearance.color
  } catch {
    /* 材料列表加载失败不阻塞导出 */
  }
})

const base = () => `/api/projects/${ctx.pid.value}/versions/${ver.value}`
const q = (obj: Record<string, any>) => {
  const p = new URLSearchParams()
  for (const [k, v] of Object.entries(obj)) {
    if (v !== '' && v != null) p.set(k, String(v))
  }
  return p.toString()
}

interface Item {
  key: string
  label: string
  desc: string
  ext: string
  path: () => string
  group: string
}

const items = computed<Item[]>(() => [
  { key: 'stl', label: 'STL', desc: tr('3D 打印 / 切片通用网格', 'Universal mesh for 3D printing / slicing'), ext: 'stl', group: tr('三维模型', '3D Models'), path: () => `${base()}/model.stl?download=1` },
  { key: 'step', label: 'STEP', desc: tr('CAD 交换格式（带精确曲面）', 'CAD exchange format (exact surfaces)'), ext: 'step', group: tr('三维模型', '3D Models'), path: () => `${base()}/model.step?download=1` },
  { key: '3mf', label: '3MF', desc: tr('现代打印格式（未着色）', 'Modern print format (uncolored)'), ext: '3mf', group: tr('三维模型', '3D Models'), path: () => `${base()}/model.3mf?download=1` },
  { key: '3mfc', label: tr('3MF 彩色', '3MF Color'), desc: tr('带颜色与材料信息', 'Includes color and material info'), ext: '3mf', group: tr('三维模型', '3D Models'), path: () => `${base()}/model.3mf?download=1&colored=1&color=${encodeURIComponent(opt.color)}` },
  { key: 'glb', label: 'GLB', desc: tr('网页 / AR 快速查看（单文件，带颜色）', 'Quick web / AR viewing (single file, colored)'), ext: 'glb', group: tr('三维模型', '3D Models'), path: () => `${base()}/model.glb?download=1&color=${encodeURIComponent(opt.color)}` },
  { key: 'gltf', label: 'glTF', desc: tr('网页 3D 场景（JSON + 内嵌数据）', 'Web 3D scenes (JSON + embedded data)'), ext: 'gltf', group: tr('三维模型', '3D Models'), path: () => `${base()}/model.gltf?download=1&color=${encodeURIComponent(opt.color)}` },
  { key: 'usdz', label: 'USDZ', desc: tr('iOS AR Quick Look 增强现实', 'iOS AR Quick Look augmented reality'), ext: 'usdz', group: tr('三维模型', '3D Models'), path: () => `${base()}/model.usdz?download=1&color=${encodeURIComponent(opt.color)}` },
  { key: 'obj', label: 'OBJ', desc: tr('通用网格格式（配套 MTL）', 'Universal mesh format (with MTL)'), ext: 'obj', group: tr('三维模型', '3D Models'), path: () => `${base()}/model.obj?download=1&color=${encodeURIComponent(opt.color)}` },
  { key: 'mtl', label: 'MTL', desc: tr('OBJ 材质库', 'OBJ material library'), ext: 'mtl', group: tr('三维模型', '3D Models'), path: () => `${base()}/model.mtl?color=${encodeURIComponent(opt.color)}` },
  { key: 'flat_dxf', label: tr('平面 DXF', 'Flat pattern DXF'), desc: tr('2D 展开 / 轮廓（激光切割、套料）', '2D unfold / outline (laser cutting, nesting)'), ext: 'dxf', group: tr('二维图形', '2D Graphics'), path: () => `${base()}/flat.dxf?download=1` },
  { key: 'flat_svg', label: tr('平面 SVG', 'Flat pattern SVG'), desc: tr('2D 展开 / 轮廓（矢量）', '2D unfold / outline (vector)'), ext: 'svg', group: tr('二维图形', '2D Graphics'), path: () => `${base()}/flat.svg?download=1` },
  { key: 'dwg_svg', label: tr('工程图 SVG', 'Drawing SVG'), desc: tr('三视图 + 尺寸标注（矢量）', 'Three views + dimensions (vector)'), ext: 'svg', group: tr('工程图', 'Drawings'), path: () => `${base()}/drawing.svg?download=1` },
  { key: 'dwg_dxf', label: tr('工程图 DXF', 'Drawing DXF'), desc: tr('工程图 CAD 交换', 'Drawing CAD exchange'), ext: 'dxf', group: tr('工程图', 'Drawings'), path: () => `${base()}/drawing.dxf?download=1` },
  { key: 'dwg_pdf', label: tr('工程图 PDF', 'Drawing PDF'), desc: tr('可直接打印 / 发图', 'Print-ready / share-ready'), ext: 'pdf', group: tr('工程图', 'Drawings'), path: () => `${base()}/drawing.pdf?download=1` },
  { key: 'dwg_json', label: tr('工程图数据 JSON', 'Drawing data JSON'), desc: tr('视图与标注数据（二次开发）', 'Views and annotations data (for custom integrations)'), ext: 'json', group: tr('工程图', 'Drawings'), path: () => `${base()}/drawing.json` },
  { key: 'bom', label: tr('BOM 清单 CSV', 'BOM CSV'), desc: tr('材料 / 加工方式随外观设置', 'Material / process follow appearance settings'), ext: 'csv', group: tr('报价与清单', 'Quotes & BOM'), path: () => `${base()}/bom.csv?download=1&${q({ material: opt.material })}` },
  { key: 'quote_csv', label: tr('报价单 CSV', 'Quote CSV'), desc: tr('含材料、工艺、填充率与批量', 'Includes material, process, infill and batch'), ext: 'csv', group: tr('报价与清单', 'Quotes & BOM'), path: () => `${base()}/quote.csv?download=1&${q({ material: opt.material, process: opt.process, infill: opt.infill, batch: opt.batch })}` },
  { key: 'quote_pdf', label: tr('报价单 PDF', 'Quote PDF'), desc: tr('可发给客户 / 采购', 'Ready to send to customers / purchasing'), ext: 'pdf', group: tr('报价与清单', 'Quotes & BOM'), path: () => `${base()}/quote.pdf?download=1&${q({ material: opt.material, process: opt.process, infill: opt.infill, batch: opt.batch })}` },
  { key: 'pkg', label: tr('整包 ZIP', 'Full package ZIP'), desc: tr('模型 + 工程图 + 报价 + 参数一键打包', 'Models + drawings + quote + parameters in one bundle'), ext: 'zip', group: tr('整包', 'Bundle'), path: () => `${base()}/package.zip?${q({ material: opt.material, process: opt.process, infill: opt.infill, batch: opt.batch })}` },
])

const groups = computed(() => {
  const m: Array<{ name: string; list: Item[] }> = []
  for (const it of items.value) {
    let g = m.find((x) => x.name === it.group)
    if (!g) { g = { name: it.group, list: [] }; m.push(g) }
    g.list.push(it)
  }
  return m
})

async function dl(it: Item) {
  if (busy.value) return
  busy.value = it.key
  error.value = ''
  try {
    const name = await downloadWithName(it.path(), `v${ver.value}.${it.ext}`)
    toast(tr(`已下载 ${name}`, `Downloaded ${name}`), 'ok')
  } catch (e) {
    const msg = errText(e, tr('下载失败', 'Download failed'))
    error.value = tr(`${it.label}：${msg}`, `${it.label}: ${msg}`)
    toast(error.value, 'error')
  } finally {
    busy.value = ''
  }
}
</script>

<template>
  <div class="st-sec">
    <div class="st-note" style="margin-bottom: 10px">
      {{ tr('导出当前版本（', 'Export the current version (') }}<b>v{{ ver }}</b>{{ tr('）的模型、二维图、工程图与报价文件。三维格式会按下方颜色着色；报价与整包使用材料 / 工艺 / 填充率 / 批量参数。', '): models, 2D graphics, drawings and quote files. 3D formats use the color below; quotes and bundles use the material / process / infill / batch settings.') }}
    </div>

    <div class="st-form">
      <label class="st-field">
        <span>{{ tr('材料（BOM / 报价）', 'Material (BOM / quote)') }}</span>
        <select class="select" v-model="opt.material">
          <option value="">{{ tr('默认', 'Default') }}</option>
          <option v-for="m in materials" :key="m.key" :value="m.key">{{ m.name }}</option>
        </select>
      </label>
      <label class="st-field">
        <span>{{ tr('工艺（报价）', 'Process (quote)') }}</span>
        <select class="select" v-model="opt.process">
          <option value="">{{ tr('默认', 'Default') }}</option>
          <option v-for="p in processes" :key="p.key" :value="p.key">{{ p.name }}</option>
        </select>
      </label>
      <label class="st-field">
        <span>{{ tr('着色（3MF 彩色 / GLB / OBJ）', 'Color (3MF Color / GLB / OBJ)') }}</span>
        <div class="st-row" style="gap: 6px">
          <input type="color" v-model="opt.color" style="width: 36px; height: 28px; padding: 0; border: 0; background: none" />
          <input class="input st-mono" v-model="opt.color" style="flex: 1" />
        </div>
      </label>
      <label class="st-field">
        <span>{{ tr('填充率 (%)（报价）', 'Infill (%) (quote)') }}</span>
        <input class="input" type="number" min="5" max="100" step="5" v-model.number="opt.infill" />
      </label>
      <label class="st-field">
        <span>{{ tr('批量 (件)（报价）', 'Batch qty (pcs) (quote)') }}</span>
        <input class="input" type="number" min="1" max="1000000" v-model.number="opt.batch" />
      </label>
    </div>
    <div v-if="error" class="st-err" style="margin-top: 8px">{{ error }}</div>

    <template v-for="g in groups" :key="g.name">
      <h4 style="margin: 14px 0 6px; font-size: 12.5px; color: var(--text-2); font-weight: 600">{{ g.name }}</h4>
      <div class="st-list">
        <div v-for="it in g.list" :key="it.key" class="st-card" style="display: flex; align-items: center; gap: 10px; padding: 8px 10px">
          <div style="flex: 1; min-width: 0">
            <div style="font-weight: 600; font-size: 13px">{{ it.label }} <span class="st-pill" style="margin-left: 4px">.{{ it.ext }}</span></div>
            <div class="dim" style="font-size: 11.5px; margin-top: 2px">{{ it.desc }}</div>
          </div>
          <button class="btn btn-sm" :disabled="!!busy" @click="dl(it)">
            <span v-if="busy === it.key" class="spin" />
            <Icon v-else name="download" :size="14" />
            {{ busy === it.key ? tr('导出中…', 'Exporting…') : tr('下载', 'Download') }}
          </button>
        </div>
      </div>
    </template>
    <div class="dim" style="margin-top: 10px; font-size: 11.5px">
      {{ tr('当前报价参数：材料', 'Current quote settings: material') }} {{ opt.material || tr('默认', 'Default') }} · {{ tr('工艺', 'process') }} {{ opt.process || tr('默认', 'Default') }} · {{ tr('填充', 'infill') }} {{ fmtNum(opt.infill, 0) }}% · {{ tr('批量', 'batch') }} {{ fmtNum(opt.batch, 0) }} {{ tr('件', 'pcs') }}
    </div>
  </div>
</template>
