<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { api, fmtNum } from '../../api'
import { tr } from '../../i18n'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import { useStudio, errText } from './ctx'
import { fileToDataUrl, fileToText, pickFile, useBlobUrl } from './craftUtil'

const ctx = useStudio()
const sub = ref<'shape' | 'image'>('shape')

// ── 2D 轮廓导入 ──
const k2 = ref<'svg' | 'dxf'>('svg')
const t2 = ref('')
const dxfB64 = ref('')
const fileName2 = ref('')
const i2 = reactive({ thickness: 5.0, name: '' })
const loading2 = ref(false)
const err2 = ref('')
const info2 = ref<any>(null)
const warnings2 = ref<string[]>([])

async function onFile2(e: Event) {
  const f = pickFile(e)
  if (!f) return
  try {
    const ext = (f.name.split('.').pop() || '').toLowerCase()
    fileName2.value = f.name
    if (ext === 'dxf') {
      k2.value = 'dxf'
      dxfB64.value = await fileToDataUrl(f)
      t2.value = ''
    } else {
      k2.value = 'svg'
      t2.value = await fileToText(f)
      dxfB64.value = ''
    }
    if (!i2.name) i2.name = f.name.replace(/\.[^.]+$/, '').slice(0, 30)
    info2.value = null
    toast(tr(`已读取 ${f.name}`, `Loaded ${f.name}`), 'info')
  } catch (err) {
    toast(errText(err, tr('文件读取失败', 'Failed to read file')), 'error')
  }
}

function body2(apply: boolean) {
  return {
    kind: k2.value,
    text: dxfB64.value ? '' : t2.value,
    dxf_b64: dxfB64.value || '',
    thickness: Number(i2.thickness) || 5.0,
    name: i2.name.trim(),
    apply,
  }
}

async function run2(apply: boolean) {
  if (loading2.value) return
  if (!dxfB64.value && !t2.value.trim()) { toast(k2.value === 'svg' ? tr('请上传或粘贴 SVG', 'Please upload or paste SVG') : tr('请上传或粘贴 DXF', 'Please upload or paste DXF'), 'info'); return }
  loading2.value = true
  err2.value = ''
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/import/2d`, body2(apply))
    info2.value = r.info
    warnings2.value = r.warnings || []
    if (apply) {
      toast(tr(`已导入为新版本 v${r.version}（${r.loops} 个轮廓）`, `Imported as new version v${r.version} (${r.loops} contours)`), 'ok')
      ctx.applied(r)
    } else {
      ctx.preview({
        preview: r.preview,
        code: r.code,
        title: tr('2D 轮廓导入预览', '2D outline import preview'),
        note: tr(`导入 ${r.loops} 个闭合轮廓，拉伸 ${i2.thickness} mm`, `Importing ${r.loops} closed contours, extruded ${i2.thickness} mm`),
        source: 'import2d',
        apply: { url: `/api/projects/${ctx.pid.value}/import/2d`, body: body2(true) },
        canApply: true,
        applyLabel: tr('导入为新版本', 'Import as new version'),
      })
      toast(tr(`已识别 ${r.loops} 个闭合轮廓，请在预览栏确认`, `Recognized ${r.loops} closed contours; confirm in the preview pane`), 'ok')
    }
  } catch (e) {
    err2.value = errText(e, tr('2D 导入失败', '2D import failed'))
  } finally {
    loading2.value = false
  }
}

// ── 图片转模型 ──
const imgData = ref('')
const imgName = ref('')
const imgUrl = useBlobUrl()
const msg = ref('')
const loadingImg = ref(false)
const loadingAi = ref(false)
const errImg = ref('')
const reply = ref('')
const infoImg = ref<any>(null)
const f = reactive({
  mode: 'relief' as 'relief' | 'plate', width_mm: 60, max_height: 3, base: 1, max_px: 72,
  threshold: null as number | null, invert: false, name: '',
})

async function onImg(e: Event) {
  const file = pickFile(e)
  if (!file) return
  if (!/^image\//.test(file.type)) { toast(tr('请选择图片文件（PNG/JPG/WebP 等）', 'Please select an image file (PNG/JPG/WebP, etc.)'), 'error'); return }
  if (file.size > 8 * 1024 * 1024) { toast(tr('图片过大（建议 < 8MB）', 'Image too large (recommended < 8 MB)'), 'error'); return }
  try {
    imgData.value = await fileToDataUrl(file)
    imgName.value = file.name
    imgUrl.setText(imgData.value, file.type)
    if (!f.name) f.name = file.name.replace(/\.[^.]+$/, '').slice(0, 30)
    infoImg.value = null
    reply.value = ''
  } catch (err) {
    toast(errText(err, tr('图片读取失败', 'Failed to read image')), 'error')
  }
}

function imgBody() {
  return {
    image: imgData.value, mode: f.mode, width_mm: Number(f.width_mm) || 60, max_height: Number(f.max_height) || 3,
    base: Number(f.base) || 1, max_px: Math.max(16, Math.min(160, Number(f.max_px) || 72)),
    threshold: f.mode === 'plate' && f.threshold != null && String(f.threshold) !== '' ? Number(f.threshold) : null,
    invert: !!f.invert, name: f.name.trim(),
  }
}

async function runImg() {
  if (loadingImg.value) return
  if (!imgData.value) { toast(tr('请先选择图片', 'Please select an image first'), 'info'); return }
  loadingImg.value = true
  errImg.value = ''
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/image-to-model`, imgBody())
    infoImg.value = r.info
    ctx.preview({
      preview: r.preview,
      title: tr(`图片转模型：${f.mode === 'relief' ? '高度浮雕' : '平面凸起'}（${infoImg.value?.grid?.join('×')} 网格）`, `Image to model: ${f.mode === 'relief' ? 'Height relief' : 'Flat relief'} (${infoImg.value?.grid?.join('×')} grid)`),
      note: tr(`${imgName.value} · 宽 ${f.width_mm} mm · 高 ${f.max_height} mm · 底板 ${f.base} mm`, `${imgName.value} · Width ${f.width_mm} mm · Height ${f.max_height} mm · Base ${f.base} mm`),
      source: 'image',
      canApply: false,
    })
    toast(tr('图片模型已生成，请在 3D 预览中查看', 'Image model generated; check the 3D preview'), 'ok')
  } catch (e) {
    errImg.value = errText(e, tr('图片转模型失败', 'Image-to-model failed'))
  } finally {
    loadingImg.value = false
  }
}

async function askAi() {
  if (loadingAi.value) return
  if (!imgData.value) { toast(tr('请先选择图片', 'Please select an image first'), 'info'); return }
  loadingAi.value = true
  errImg.value = ''
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/ai/image-to-model`, { image: imgData.value, message: msg.value.trim() })
    reply.value = r.reply || ''
    const p = r.params || {}
    if (p.mode === 'relief' || p.mode === 'plate') f.mode = p.mode
    if (p.width_mm != null) f.width_mm = Number(p.width_mm)
    if (p.max_height != null) f.max_height = Number(p.max_height)
    if (p.base != null) f.base = Number(p.base)
    if (p.invert != null) f.invert = !!p.invert
    if (p.threshold != null) f.threshold = Number(p.threshold)
    if (p.max_px != null) f.max_px = Number(p.max_px)
    if (r.info) infoImg.value = r.info
    if (r.preview) {
      ctx.preview({ preview: r.preview, title: tr('AI 识图结果预览', 'AI image analysis preview'), note: reply.value, source: 'image', canApply: false })
    }
    toast(tr('AI 已推荐参数并生成预览', 'AI suggested parameters and generated a preview'), 'ok')
  } catch (e) {
    errImg.value = errText(e, tr('AI 识图失败（请确认已配置 AI 接口）', 'AI image analysis failed (check that the AI endpoint is configured)'))
  } finally {
    loadingAi.value = false
  }
}

onMounted(() => { /* 手动操作 */ })
</script>

<template>
  <div class="st-sec">
    <div class="st-tabs">
      <button :class="{ active: sub === 'shape' }" @click="sub = 'shape'">{{ tr('2D 轮廓 → 3D', '2D outline → 3D') }}</button>
      <button :class="{ active: sub === 'image' }" @click="sub = 'image'">{{ tr('图片 → 浮雕/铭牌', 'Image → relief / nameplate') }}</button>
    </div>

    <template v-if="sub === 'shape'">
      <div class="st-note" style="margin-bottom: 8px">
        {{ tr('导入 SVG（path / polygon / polyline / rect / circle / ellipse）或 DXF（闭合多段线 / 圆 / 弧 / 样条），自动区分外轮廓与内孔并拉伸为 3D 实体。', 'Import SVG (path / polygon / polyline / rect / circle / ellipse) or DXF (closed polylines / circles / arcs / splines). Outer contours and inner holes are detected automatically and extruded into a 3D solid.') }}
      </div>
      <div class="st-form">
        <label class="st-field">
          <span>{{ tr('格式', 'Format') }}</span>
          <select class="select" v-model="k2" :disabled="!!dxfB64">
            <option value="svg">{{ tr('SVG（文本）', 'SVG (text)') }}</option>
            <option value="dxf">{{ tr('DXF（文件 / 文本）', 'DXF (file / text)') }}</option>
          </select>
        </label>
        <label class="st-field"><span>{{ tr('拉伸厚度 (mm)', 'Extrude thickness (mm)') }}</span><input class="input" type="number" min="0.2" max="200" step="0.5" v-model.number="i2.thickness" /></label>
        <label class="st-field"><span>{{ tr('零件名称', 'Part name') }}</span><input class="input" v-model="i2.name" :placeholder="tr('默认取文件名或项目名', 'Defaults to file or project name')" /></label>
        <label class="st-field wide">
          <span>{{ tr('选择文件（.svg / .dxf）', 'Choose file (.svg / .dxf)') }}</span>
          <div class="st-row">
            <label class="btn btn-sm"><Icon name="upload" :size="14" /> {{ tr('选择文件', 'Choose file') }}<input type="file" accept=".svg,.dxf" hidden @change="onFile2" /></label>
            <span v-if="fileName2" class="st-pill brand">{{ fileName2 }}</span>
          </div>
        </label>
        <label v-if="!dxfB64" class="st-field wide">
          <span>{{ tr(k2 === 'svg' ? 'SVG 源码' : 'DXF 文本', k2 === 'svg' ? 'SVG source' : 'DXF text') }}{{ tr('（可直接粘贴）', ' (paste directly)') }}</span>
          <textarea class="textarea st-mono" rows="6" v-model="t2" :placeholder="k2 === 'svg' ? '<svg viewBox=&quot;0 0 100 60&quot;>…</svg>' : '0\nSECTION…'" style="font-size: 11.5px"></textarea>
        </label>
      </div>
      <div class="st-actions">
        <button class="btn btn-primary btn-sm" :disabled="loading2" @click="run2(false)">
          <Icon name="eye" :size="14" /> {{ loading2 ? tr('解析中…', 'Parsing…') : tr('预览', 'Preview') }}
        </button>
        <button class="btn btn-sm" :disabled="loading2" @click="run2(true)">
          <Icon name="plus" :size="14" /> {{ tr('直接导入为新版本', 'Import directly as new version') }}
        </button>
      </div>
      <div v-if="err2" class="st-err">{{ err2 }}</div>
      <template v-if="info2">
        <div class="st-kv" style="margin-top: 10px">
          <div><span>{{ tr('闭合轮廓', 'Closed contours') }}</span><b>{{ info2.parts }}</b></div>
          <div><span>{{ tr('总面积', 'Total area') }}</span><b>{{ fmtNum(info2.area_mm2, 1) }} mm²</b></div>
          <div><span>{{ tr('厚度', 'Thickness') }}</span><b>{{ i2.thickness }} mm</b></div>
        </div>
        <div v-if="info2.part_list?.length" class="st-table-wrap" style="margin-top: 8px">
          <table class="st-table">
            <thead><tr><th>#</th><th>{{ tr('外轮廓点数', 'Outer points') }}</th><th>{{ tr('内孔数', 'Holes') }}</th><th>{{ tr('面积 (mm²)', 'Area (mm²)') }}</th></tr></thead>
            <tbody>
              <tr v-for="(p, i) in info2.part_list" :key="i">
                <td>{{ i + 1 }}</td><td>{{ p.outer_pts }}</td><td>{{ p.holes }}</td><td>{{ fmtNum(p.area_mm2, 1) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>
      <div v-if="warnings2.length" class="st-card" style="margin-top: 8px; border-color: #f59e0b">
        <b style="font-size: 12.5px">{{ tr('提示', 'Notes') }}</b>
        <ul style="margin: 6px 0 0; padding-left: 18px; font-size: 12.5px; line-height: 1.7">
          <li v-for="(w, i) in warnings2" :key="i">{{ w }}</li>
        </ul>
      </div>
    </template>

    <template v-else>
      <div class="st-note" style="margin-bottom: 8px">
        {{ tr('把照片 / Logo / 文字图片转成可 3D 打印的模型：', 'Turn photos, logos, or text images into 3D-printable models: ') }}<b>{{ tr('高度浮雕', 'height relief') }}</b>{{ tr('按灰度生成连续起伏；', ' builds continuous relief from grayscale; ') }}<b>{{ tr('平面凸起', 'flat relief') }}</b>{{ tr('按阈值二值化生成铭牌 / 印章。可用 AI 识图自动推荐参数。', ' thresholds the image into a nameplate or stamp. AI image analysis can suggest parameters automatically.') }}
      </div>
      <div class="st-row" style="flex-wrap: wrap; gap: 8px; align-items: center">
        <label class="btn btn-sm"><Icon name="upload" :size="14" /> {{ tr('选择图片', 'Choose image') }}<input type="file" accept="image/*" hidden @change="onImg" /></label>
        <span v-if="imgName" class="st-pill brand">{{ imgName }}</span>
      </div>
      <div v-if="imgUrl.url.value" class="st-card" style="margin-top: 8px; background: #fff; padding: 8px; text-align: center">
        <img :src="imgUrl.url.value" :alt="tr('源图片', 'Source image')" style="max-width: 100%; max-height: 200px; display: inline-block" />
      </div>

      <div class="st-form" style="margin-top: 8px">
        <label class="st-field">
          <span>{{ tr('模式', 'Mode') }}</span>
          <select class="select" v-model="f.mode">
            <option value="relief">{{ tr('高度浮雕（照片 / 灰度）', 'Height relief (photo / grayscale)') }}</option>
            <option value="plate">{{ tr('平面凸起（Logo / 文字 / 印章）', 'Flat relief (logo / text / stamp)') }}</option>
          </select>
        </label>
        <label class="st-field"><span>{{ tr('模型宽度 (mm, 5–2000)', 'Model width (mm, 5–2000)') }}</span><input class="input" type="number" min="5" max="2000" v-model.number="f.width_mm" /></label>
        <label class="st-field"><span>{{ tr(f.mode === 'relief' ? '浮雕高度' : '凸起高度', f.mode === 'relief' ? 'Relief height' : 'Raised height') }} (mm)</span><input class="input" type="number" min="0.1" max="100" step="0.1" v-model.number="f.max_height" /></label>
        <label class="st-field"><span>{{ tr('底板厚度 (mm)', 'Base thickness (mm)') }}</span><input class="input" type="number" min="0.2" max="50" step="0.1" v-model.number="f.base" /></label>
        <label class="st-field"><span>{{ tr('采样分辨率 (px, 16–160)', 'Sampling resolution (px, 16–160)') }}</span><input class="input" type="number" min="16" max="160" v-model.number="f.max_px" /></label>
        <label v-if="f.mode === 'plate'" class="st-field"><span>{{ tr('二值阈值 (0–255，留空自动)', 'Threshold (0–255, blank = auto)') }}</span><input class="input" type="number" min="0" max="255" v-model.number="f.threshold" :placeholder="tr('自动', 'Auto')" /></label>
        <label class="st-field"><span>{{ tr('零件名称', 'Part name') }}</span><input class="input" v-model="f.name" :placeholder="tr('默认取文件名', 'Defaults to file name')" /></label>
        <label class="st-field" style="justify-content: flex-end">
          <span>{{ tr('反转明暗', 'Invert') }}</span>
          <span><input type="checkbox" v-model="f.invert" /> {{ tr('反转（深色变高）', 'Invert (darker = higher)') }}</span>
        </label>
      </div>

      <div class="st-card" style="margin-top: 8px">
        <div class="st-row" style="gap: 6px; flex-wrap: wrap">
          <input class="input" style="flex: 1; min-width: 180px" v-model="msg" :placeholder="tr('告诉 AI 你想要的效果（可选），例如：做成 2mm 厚的白色文字铭牌', 'Tell AI the effect you want (optional), e.g. a 2 mm thick white text nameplate')" />
          <button class="btn btn-sm" :disabled="loadingAi || !imgData" @click="askAi">
            <Icon name="sparkle" :size="14" /> {{ loadingAi ? tr('识图中…', 'Analyzing…') : tr('AI 推荐参数并预览', 'AI suggest & preview') }}
          </button>
        </div>
        <div v-if="reply" class="st-ok" style="margin-top: 6px">{{ reply }}</div>
      </div>

      <div class="st-actions">
        <button class="btn btn-primary btn-sm" :disabled="loadingImg || !imgData" @click="runImg">
          <Icon name="image" :size="14" /> {{ loadingImg ? tr('生成中…', 'Generating…') : tr('生成模型预览', 'Generate model preview') }}
        </button>
        <span class="dim">{{ tr('生成结果送入 3D 预览（不修改当前版本）', 'The result is sent to the 3D preview (current version is not modified)') }}</span>
      </div>
      <div v-if="errImg" class="st-err">{{ errImg }}</div>

      <div v-if="infoImg" class="st-kv" style="margin-top: 10px">
        <div><span>{{ tr('模式', 'Mode') }}</span><b>{{ tr(infoImg.mode === 'relief' ? '高度浮雕' : '平面凸起', infoImg.mode === 'relief' ? 'Height relief' : 'Flat relief') }}</b></div>
        <div v-if="infoImg.grid"><span>{{ tr('网格', 'Grid') }}</span><b>{{ infoImg.grid.join(' × ') }}</b></div>
        <div v-if="infoImg.width_mm != null"><span>{{ tr('外形尺寸', 'Dimensions') }}</span><b>{{ fmtNum(infoImg.width_mm, 1) }} × {{ fmtNum(infoImg.height_mm, 1) }} mm</b></div>
        <div v-if="infoImg.raised_ratio != null"><span>{{ tr('凸起占比', 'Raised ratio') }}</span><b>{{ fmtNum(infoImg.raised_ratio * 100, 1) }}%</b></div>
        <div v-if="infoImg.height_range"><span>{{ tr('高度范围', 'Height range') }}</span><b>{{ infoImg.height_range[0] }} ~ {{ infoImg.height_range[1] }} mm</b></div>
        <div v-if="infoImg.threshold != null"><span>{{ tr('阈值', 'Threshold') }}</span><b>{{ infoImg.threshold }}</b></div>
        <div v-if="infoImg.triangles != null"><span>{{ tr('三角面', 'Triangles') }}</span><b>{{ infoImg.triangles }}</b></div>
        <div v-if="infoImg.volume_mm3 != null"><span>{{ tr('体积', 'Volume') }}</span><b>{{ fmtNum(infoImg.volume_mm3, 0) }} mm³</b></div>
      </div>
    </template>
  </div>
</template>
