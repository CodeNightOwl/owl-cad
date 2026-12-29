<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { api, downloadWithName, fmtNum } from '../../api'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import { useStudio, errText } from './ctx'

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

const items: Item[] = [
  { key: 'stl', label: 'STL', desc: '3D 打印 / 切片通用网格', ext: 'stl', group: '三维模型', path: () => `${base()}/model.stl?download=1` },
  { key: 'step', label: 'STEP', desc: 'CAD 交换格式（带精确曲面）', ext: 'step', group: '三维模型', path: () => `${base()}/model.step?download=1` },
  { key: '3mf', label: '3MF', desc: '现代打印格式（未着色）', ext: '3mf', group: '三维模型', path: () => `${base()}/model.3mf?download=1` },
  { key: '3mfc', label: '3MF 彩色', desc: '带颜色与材料信息', ext: '3mf', group: '三维模型', path: () => `${base()}/model.3mf?download=1&colored=1&color=${encodeURIComponent(opt.color)}` },
  { key: 'glb', label: 'GLB', desc: '网页 / AR 快速查看（单文件，带颜色）', ext: 'glb', group: '三维模型', path: () => `${base()}/model.glb?download=1&color=${encodeURIComponent(opt.color)}` },
  { key: 'gltf', label: 'glTF', desc: '网页 3D 场景（JSON + 内嵌数据）', ext: 'gltf', group: '三维模型', path: () => `${base()}/model.gltf?download=1&color=${encodeURIComponent(opt.color)}` },
  { key: 'usdz', label: 'USDZ', desc: 'iOS AR Quick Look 增强现实', ext: 'usdz', group: '三维模型', path: () => `${base()}/model.usdz?download=1&color=${encodeURIComponent(opt.color)}` },
  { key: 'obj', label: 'OBJ', desc: '通用网格格式（配套 MTL）', ext: 'obj', group: '三维模型', path: () => `${base()}/model.obj?download=1&color=${encodeURIComponent(opt.color)}` },
  { key: 'mtl', label: 'MTL', desc: 'OBJ 材质库', ext: 'mtl', group: '三维模型', path: () => `${base()}/model.mtl?color=${encodeURIComponent(opt.color)}` },
  { key: 'flat_dxf', label: '平面 DXF', desc: '2D 展开 / 轮廓（激光切割、套料）', ext: 'dxf', group: '二维图形', path: () => `${base()}/flat.dxf?download=1` },
  { key: 'flat_svg', label: '平面 SVG', desc: '2D 展开 / 轮廓（矢量）', ext: 'svg', group: '二维图形', path: () => `${base()}/flat.svg?download=1` },
  { key: 'dwg_svg', label: '工程图 SVG', desc: '三视图 + 尺寸标注（矢量）', ext: 'svg', group: '工程图', path: () => `${base()}/drawing.svg?download=1` },
  { key: 'dwg_dxf', label: '工程图 DXF', desc: '工程图 CAD 交换', ext: 'dxf', group: '工程图', path: () => `${base()}/drawing.dxf?download=1` },
  { key: 'dwg_pdf', label: '工程图 PDF', desc: '可直接打印 / 发图', ext: 'pdf', group: '工程图', path: () => `${base()}/drawing.pdf?download=1` },
  { key: 'dwg_json', label: '工程图数据 JSON', desc: '视图与标注数据（二次开发）', ext: 'json', group: '工程图', path: () => `${base()}/drawing.json` },
  { key: 'bom', label: 'BOM 清单 CSV', desc: '材料 / 加工方式随外观设置', ext: 'csv', group: '报价与清单', path: () => `${base()}/bom.csv?download=1&${q({ material: opt.material })}` },
  { key: 'quote_csv', label: '报价单 CSV', desc: '含材料、工艺、填充率与批量', ext: 'csv', group: '报价与清单', path: () => `${base()}/quote.csv?download=1&${q({ material: opt.material, process: opt.process, infill: opt.infill, batch: opt.batch })}` },
  { key: 'quote_pdf', label: '报价单 PDF', desc: '可发给客户 / 采购', ext: 'pdf', group: '报价与清单', path: () => `${base()}/quote.pdf?download=1&${q({ material: opt.material, process: opt.process, infill: opt.infill, batch: opt.batch })}` },
  { key: 'pkg', label: '整包 ZIP', desc: '模型 + 工程图 + 报价 + 参数一键打包', ext: 'zip', group: '整包', path: () => `${base()}/package.zip?${q({ material: opt.material, process: opt.process, infill: opt.infill, batch: opt.batch })}` },
]

const groups = computed(() => {
  const m: Array<{ name: string; list: Item[] }> = []
  for (const it of items) {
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
    toast(`已下载 ${name}`, 'ok')
  } catch (e) {
    error.value = `${it.label}：${errText(e, '下载失败')}`
    toast(error.value, 'error')
  } finally {
    busy.value = ''
  }
}
</script>

<template>
  <div class="st-sec">
    <div class="st-note" style="margin-bottom: 10px">
      导出当前版本（<b>v{{ ver }}</b>）的模型、二维图、工程图与报价文件。三维格式会按下方颜色着色；报价与整包使用材料 / 工艺 / 填充率 / 批量参数。
    </div>

    <div class="st-form">
      <label class="st-field">
        <span>材料（BOM / 报价）</span>
        <select class="select" v-model="opt.material">
          <option value="">默认</option>
          <option v-for="m in materials" :key="m.key" :value="m.key">{{ m.name }}</option>
        </select>
      </label>
      <label class="st-field">
        <span>工艺（报价）</span>
        <select class="select" v-model="opt.process">
          <option value="">默认</option>
          <option v-for="p in processes" :key="p.key" :value="p.key">{{ p.name }}</option>
        </select>
      </label>
      <label class="st-field">
        <span>着色（3MF 彩色 / GLB / OBJ）</span>
        <div class="st-row" style="gap: 6px">
          <input type="color" v-model="opt.color" style="width: 36px; height: 28px; padding: 0; border: 0; background: none" />
          <input class="input st-mono" v-model="opt.color" style="flex: 1" />
        </div>
      </label>
      <label class="st-field">
        <span>填充率 (%)（报价）</span>
        <input class="input" type="number" min="5" max="100" step="5" v-model.number="opt.infill" />
      </label>
      <label class="st-field">
        <span>批量 (件)（报价）</span>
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
            {{ busy === it.key ? '导出中…' : '下载' }}
          </button>
        </div>
      </div>
    </template>
    <div class="dim" style="margin-top: 10px; font-size: 11.5px">
      当前报价参数：材料 {{ opt.material || '默认' }} · 工艺 {{ opt.process || '默认' }} · 填充 {{ fmtNum(opt.infill, 0) }}% · 批量 {{ fmtNum(opt.batch, 0) }} 件
    </div>
  </div>
</template>
