<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { api, fmtNum } from '../../api'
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
    toast(`已读取 ${f.name}`, 'info')
  } catch (err) {
    toast(errText(err, '文件读取失败'), 'error')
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
  if (!dxfB64.value && !t2.value.trim()) { toast(k2.value === 'svg' ? '请上传或粘贴 SVG' : '请上传或粘贴 DXF', 'info'); return }
  loading2.value = true
  err2.value = ''
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/import/2d`, body2(apply))
    info2.value = r.info
    warnings2.value = r.warnings || []
    if (apply) {
      toast(`已导入为新版本 v${r.version}（${r.loops} 个轮廓）`, 'ok')
      ctx.applied(r)
    } else {
      ctx.preview({
        preview: r.preview,
        code: r.code,
        title: '2D 轮廓导入预览',
        note: `导入 ${r.loops} 个闭合轮廓，拉伸 ${i2.thickness} mm`,
        source: 'import2d',
        apply: { url: `/api/projects/${ctx.pid.value}/import/2d`, body: body2(true) },
        canApply: true,
        applyLabel: '导入为新版本',
      })
      toast(`已识别 ${r.loops} 个闭合轮廓，请在预览栏确认`, 'ok')
    }
  } catch (e) {
    err2.value = errText(e, '2D 导入失败')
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
  if (!/^image\//.test(file.type)) { toast('请选择图片文件（PNG/JPG/WebP 等）', 'error'); return }
  if (file.size > 8 * 1024 * 1024) { toast('图片过大（建议 < 8MB）', 'error'); return }
  try {
    imgData.value = await fileToDataUrl(file)
    imgName.value = file.name
    imgUrl.setText(imgData.value, file.type)
    if (!f.name) f.name = file.name.replace(/\.[^.]+$/, '').slice(0, 30)
    infoImg.value = null
    reply.value = ''
  } catch (err) {
    toast(errText(err, '图片读取失败'), 'error')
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
  if (!imgData.value) { toast('请先选择图片', 'info'); return }
  loadingImg.value = true
  errImg.value = ''
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/image-to-model`, imgBody())
    infoImg.value = r.info
    ctx.preview({
      preview: r.preview,
      title: `图片转模型：${f.mode === 'relief' ? '高度浮雕' : '平面凸起'}（${infoImg.value?.grid?.join('×')} 网格）`,
      note: `${imgName.value} · 宽 ${f.width_mm} mm · 高 ${f.max_height} mm · 底板 ${f.base} mm`,
      source: 'image',
      canApply: false,
    })
    toast('图片模型已生成，请在 3D 预览中查看', 'ok')
  } catch (e) {
    errImg.value = errText(e, '图片转模型失败')
  } finally {
    loadingImg.value = false
  }
}

async function askAi() {
  if (loadingAi.value) return
  if (!imgData.value) { toast('请先选择图片', 'info'); return }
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
      ctx.preview({ preview: r.preview, title: 'AI 识图结果预览', note: reply.value, source: 'image', canApply: false })
    }
    toast('AI 已推荐参数并生成预览', 'ok')
  } catch (e) {
    errImg.value = errText(e, 'AI 识图失败（请确认已配置 AI 接口）')
  } finally {
    loadingAi.value = false
  }
}

onMounted(() => { /* 手动操作 */ })
</script>

<template>
  <div class="st-sec">
    <div class="st-tabs">
      <button :class="{ active: sub === 'shape' }" @click="sub = 'shape'">2D 轮廓 → 3D</button>
      <button :class="{ active: sub === 'image' }" @click="sub = 'image'">图片 → 浮雕/铭牌</button>
    </div>

    <template v-if="sub === 'shape'">
      <div class="st-note" style="margin-bottom: 8px">
        导入 SVG（path / polygon / polyline / rect / circle / ellipse）或 DXF（闭合多段线 / 圆 / 弧 / 样条），自动区分外轮廓与内孔并拉伸为 3D 实体。
      </div>
      <div class="st-form">
        <label class="st-field">
          <span>格式</span>
          <select class="select" v-model="k2" :disabled="!!dxfB64">
            <option value="svg">SVG（文本）</option>
            <option value="dxf">DXF（文件 / 文本）</option>
          </select>
        </label>
        <label class="st-field"><span>拉伸厚度 (mm)</span><input class="input" type="number" min="0.2" max="200" step="0.5" v-model.number="i2.thickness" /></label>
        <label class="st-field"><span>零件名称</span><input class="input" v-model="i2.name" placeholder="默认取文件名或项目名" /></label>
        <label class="st-field wide">
          <span>选择文件（.svg / .dxf）</span>
          <div class="st-row">
            <label class="btn btn-sm"><Icon name="upload" :size="14" /> 选择文件<input type="file" accept=".svg,.dxf" hidden @change="onFile2" /></label>
            <span v-if="fileName2" class="st-pill brand">{{ fileName2 }}</span>
          </div>
        </label>
        <label v-if="!dxfB64" class="st-field wide">
          <span>{{ k2 === 'svg' ? 'SVG 源码' : 'DXF 文本' }}（可直接粘贴）</span>
          <textarea class="textarea st-mono" rows="6" v-model="t2" :placeholder="k2 === 'svg' ? '<svg viewBox=&quot;0 0 100 60&quot;>…</svg>' : '0\nSECTION…'" style="font-size: 11.5px"></textarea>
        </label>
      </div>
      <div class="st-actions">
        <button class="btn btn-primary btn-sm" :disabled="loading2" @click="run2(false)">
          <Icon name="eye" :size="14" /> {{ loading2 ? '解析中…' : '预览' }}
        </button>
        <button class="btn btn-sm" :disabled="loading2" @click="run2(true)">
          <Icon name="plus" :size="14" /> 直接导入为新版本
        </button>
      </div>
      <div v-if="err2" class="st-err">{{ err2 }}</div>
      <template v-if="info2">
        <div class="st-kv" style="margin-top: 10px">
          <div><span>闭合轮廓</span><b>{{ info2.parts }}</b></div>
          <div><span>总面积</span><b>{{ fmtNum(info2.area_mm2, 1) }} mm²</b></div>
          <div><span>厚度</span><b>{{ i2.thickness }} mm</b></div>
        </div>
        <div v-if="info2.part_list?.length" class="st-table-wrap" style="margin-top: 8px">
          <table class="st-table">
            <thead><tr><th>#</th><th>外轮廓点数</th><th>内孔数</th><th>面积 (mm²)</th></tr></thead>
            <tbody>
              <tr v-for="(p, i) in info2.part_list" :key="i">
                <td>{{ i + 1 }}</td><td>{{ p.outer_pts }}</td><td>{{ p.holes }}</td><td>{{ fmtNum(p.area_mm2, 1) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>
      <div v-if="warnings2.length" class="st-card" style="margin-top: 8px; border-color: #f59e0b">
        <b style="font-size: 12.5px">提示</b>
        <ul style="margin: 6px 0 0; padding-left: 18px; font-size: 12.5px; line-height: 1.7">
          <li v-for="(w, i) in warnings2" :key="i">{{ w }}</li>
        </ul>
      </div>
    </template>

    <template v-else>
      <div class="st-note" style="margin-bottom: 8px">
        把照片 / Logo / 文字图片转成可 3D 打印的模型：<b>高度浮雕</b>按灰度生成连续起伏；<b>平面凸起</b>按阈值二值化生成铭牌 / 印章。可用 AI 识图自动推荐参数。
      </div>
      <div class="st-row" style="flex-wrap: wrap; gap: 8px; align-items: center">
        <label class="btn btn-sm"><Icon name="upload" :size="14" /> 选择图片<input type="file" accept="image/*" hidden @change="onImg" /></label>
        <span v-if="imgName" class="st-pill brand">{{ imgName }}</span>
      </div>
      <div v-if="imgUrl.url.value" class="st-card" style="margin-top: 8px; background: #fff; padding: 8px; text-align: center">
        <img :src="imgUrl.url.value" alt="源图片" style="max-width: 100%; max-height: 200px; display: inline-block" />
      </div>

      <div class="st-form" style="margin-top: 8px">
        <label class="st-field">
          <span>模式</span>
          <select class="select" v-model="f.mode">
            <option value="relief">高度浮雕（照片 / 灰度）</option>
            <option value="plate">平面凸起（Logo / 文字 / 印章）</option>
          </select>
        </label>
        <label class="st-field"><span>模型宽度 (mm, 5–2000)</span><input class="input" type="number" min="5" max="2000" v-model.number="f.width_mm" /></label>
        <label class="st-field"><span>{{ f.mode === 'relief' ? '浮雕高度' : '凸起高度' }} (mm)</span><input class="input" type="number" min="0.1" max="100" step="0.1" v-model.number="f.max_height" /></label>
        <label class="st-field"><span>底板厚度 (mm)</span><input class="input" type="number" min="0.2" max="50" step="0.1" v-model.number="f.base" /></label>
        <label class="st-field"><span>采样分辨率 (px, 16–160)</span><input class="input" type="number" min="16" max="160" v-model.number="f.max_px" /></label>
        <label v-if="f.mode === 'plate'" class="st-field"><span>二值阈值 (0–255，留空自动)</span><input class="input" type="number" min="0" max="255" v-model.number="f.threshold" placeholder="自动" /></label>
        <label class="st-field"><span>零件名称</span><input class="input" v-model="f.name" placeholder="默认取文件名" /></label>
        <label class="st-field" style="justify-content: flex-end">
          <span>反转明暗</span>
          <span><input type="checkbox" v-model="f.invert" /> 反转（深色变高）</span>
        </label>
      </div>

      <div class="st-card" style="margin-top: 8px">
        <div class="st-row" style="gap: 6px; flex-wrap: wrap">
          <input class="input" style="flex: 1; min-width: 180px" v-model="msg" placeholder="告诉 AI 你想要的效果（可选），例如：做成 2mm 厚的白色文字铭牌" />
          <button class="btn btn-sm" :disabled="loadingAi || !imgData" @click="askAi">
            <Icon name="sparkle" :size="14" /> {{ loadingAi ? '识图中…' : 'AI 推荐参数并预览' }}
          </button>
        </div>
        <div v-if="reply" class="st-ok" style="margin-top: 6px">{{ reply }}</div>
      </div>

      <div class="st-actions">
        <button class="btn btn-primary btn-sm" :disabled="loadingImg || !imgData" @click="runImg">
          <Icon name="image" :size="14" /> {{ loadingImg ? '生成中…' : '生成模型预览' }}
        </button>
        <span class="dim">生成结果送入 3D 预览（不修改当前版本）</span>
      </div>
      <div v-if="errImg" class="st-err">{{ errImg }}</div>

      <div v-if="infoImg" class="st-kv" style="margin-top: 10px">
        <div><span>模式</span><b>{{ infoImg.mode === 'relief' ? '高度浮雕' : '平面凸起' }}</b></div>
        <div v-if="infoImg.grid"><span>网格</span><b>{{ infoImg.grid.join(' × ') }}</b></div>
        <div v-if="infoImg.width_mm != null"><span>外形尺寸</span><b>{{ fmtNum(infoImg.width_mm, 1) }} × {{ fmtNum(infoImg.height_mm, 1) }} mm</b></div>
        <div v-if="infoImg.raised_ratio != null"><span>凸起占比</span><b>{{ fmtNum(infoImg.raised_ratio * 100, 1) }}%</b></div>
        <div v-if="infoImg.height_range"><span>高度范围</span><b>{{ infoImg.height_range[0] }} ~ {{ infoImg.height_range[1] }} mm</b></div>
        <div v-if="infoImg.threshold != null"><span>阈值</span><b>{{ infoImg.threshold }}</b></div>
        <div v-if="infoImg.triangles != null"><span>三角面</span><b>{{ infoImg.triangles }}</b></div>
        <div v-if="infoImg.volume_mm3 != null"><span>体积</span><b>{{ fmtNum(infoImg.volume_mm3, 0) }} mm³</b></div>
      </div>
    </template>
  </div>
</template>
