<script setup lang="ts">
import { onMounted, reactive, ref, watch } from 'vue'
import { api, downloadWithName, fmtNum, saveTextFile } from '../../api'
import { tr } from '../../i18n'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import { useStudio, errText } from './ctx'
import { fileToDataUrl, pickFile, useBlobUrl } from './craftUtil'

const ctx = useStudio()
const sub = ref<'nest' | 'cam'>('nest')

// ── 套料 ──
const nestLoading = ref(false)
const nestErr = ref('')
const nest = ref<any>(null)
const nestSvg = useBlobUrl()
const nf = reactive({
  sheet_w: 300, sheet_h: 200, gap: 3, margin: 5, qty: 1, max_sheets: 5, allow_rotate: true,
  dxf_text: '', dxf_b64: '', file_name: '',
})

async function onNestFile(e: Event) {
  const f = pickFile(e)
  if (!f) return
  try {
    nf.dxf_b64 = await fileToDataUrl(f)
    nf.dxf_text = ''
    nf.file_name = f.name
  } catch (err) {
    toast(errText(err, tr('文件读取失败', 'Failed to read file')), 'error')
  }
}

async function runNest() {
  if (nestLoading.value) return
  nestLoading.value = true
  nestErr.value = ''
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/nest`, {
      sheet_w: Number(nf.sheet_w) || 300,
      sheet_h: Number(nf.sheet_h) || 200,
      gap: Number(nf.gap) ?? 3,
      margin: Number(nf.margin) ?? 5,
      allow_rotate: !!nf.allow_rotate,
      qty: Math.max(1, Number(nf.qty) || 1),
      max_sheets: Math.max(1, Number(nf.max_sheets) || 5),
      dxf_text: nf.dxf_b64 ? '' : nf.dxf_text,
      dxf_b64: nf.dxf_b64 || '',
      version: ctx.version.value || null,
    })
    nest.value = r
    nestSvg.setText(r.svg || '', 'image/svg+xml')
    const util = fmtNum(r.result?.utilization, 1)
    const sheets = r.result?.sheet_count ?? 1
    toast(tr(`套料完成：利用率 ${util}%，共 ${sheets} 张`, `Nesting complete: ${util}% utilization, ${sheets} sheet(s)`), r.result?.failed ? 'info' : 'ok')
  } catch (e) {
    nestErr.value = errText(e, tr('套料失败', 'Nesting failed'))
  } finally {
    nestLoading.value = false
  }
}

function dlNestDxf() {
  if (!nest.value) return
  downloadWithName(nest.value.dxf_url, 'nest.dxf').catch((e) => toast(errText(e, tr('下载失败', 'Download failed')), 'error'))
}

function clearNestSource() {
  nf.dxf_b64 = ''
  nf.dxf_text = ''
  nf.file_name = ''
}

// ── CAM ──
const camLoading = ref(false)
const camErr = ref('')
const cam = ref<any>(null)
const camSvg = useBlobUrl()
const cf = reactive({
  source: 'nest', tool_d: 3.175, depth: 3.0, stepdown: 1.5, feed: 600, plunge: 200, safe_z: 5, spindle: 10000,
  post: 'grbl', dxf_text: '', dxf_b64: '', file_name: '',
})

async function onCamFile(e: Event) {
  const f = pickFile(e)
  if (!f) return
  try {
    cf.dxf_b64 = await fileToDataUrl(f)
    cf.dxf_text = ''
    cf.file_name = f.name
  } catch (err) {
    toast(errText(err, tr('文件读取失败', 'Failed to read file')), 'error')
  }
}

async function runCam() {
  if (camLoading.value) return
  camLoading.value = true
  camErr.value = ''
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/cam`, {
      source: cf.source,
      dxf_text: cf.source === 'dxf' && !cf.dxf_b64 ? cf.dxf_text : '',
      dxf_b64: cf.source === 'dxf' ? cf.dxf_b64 : '',
      version: ctx.version.value || null,
      tool_d: Number(cf.tool_d) || 3.175,
      depth: Number(cf.depth) || 3.0,
      stepdown: Number(cf.stepdown) || 1.5,
      feed: Number(cf.feed) || 600,
      plunge: Number(cf.plunge) || 200,
      safe_z: Number(cf.safe_z) || 5,
      spindle: Number(cf.spindle) || 10000,
      post: cf.post,
    })
    cam.value = r
    camSvg.setText(r.svg || '', 'image/svg+xml')
    const passes = r.info?.passes
    const mins = fmtNum(r.info?.time_s ? r.info.time_s / 60 : 0, 1)
    toast(tr(`刀路生成完成：${passes} 层，估算 ${mins} 分钟`, `Toolpath generated: ${passes} pass(es), est. ${mins} min`), 'ok')
  } catch (e) {
    camErr.value = errText(e, tr('刀路生成失败', 'Toolpath generation failed'))
  } finally {
    camLoading.value = false
  }
}

function dlNc() {
  if (!cam.value) return
  downloadWithName(cam.value.nc_url, 'toolpath.nc').catch((e) => toast(errText(e, tr('下载失败', 'Download failed')), 'error'))
}

function copyGcode() {
  if (!cam.value?.gcode) return
  saveTextFile(cam.value.gcode, 'toolpath.nc')
}

watch(() => [ctx.pid.value, ctx.version.value], () => { nest.value = null; cam.value = null; nestSvg.clear(); camSvg.clear() })
onMounted(() => { /* 手动执行 */ })
</script>

<template>
  <div class="st-sec">
    <div class="st-tabs">
      <button :class="{ active: sub === 'nest' }" @click="sub = 'nest'">{{ tr('套料排版', 'Nesting') }}</button>
      <button :class="{ active: sub === 'cam' }" @click="sub = 'cam'">{{ tr('CAM 刀路', 'CAM toolpath') }}</button>
    </div>

    <template v-if="sub === 'nest'">
      <div class="st-note" style="margin-bottom: 8px">
        {{ tr(`2D 零件自动排样（支持旋转、共边间距、多张板材）。不提供 DXF 时默认使用当前版本 v${ctx.version.value} 的展开/平面 DXF。`, `Automatic 2D part nesting (rotation, shared-edge spacing, multiple sheets). If no DXF is supplied, the flat/planar DXF from the current version v${ctx.version.value} is used by default.`) }}
      </div>
      <div class="st-form">
        <label class="st-field"><span>{{ tr('板材宽 (mm)', 'Sheet width (mm)') }}</span><input class="input" type="number" v-model.number="nf.sheet_w" /></label>
        <label class="st-field"><span>{{ tr('板材高 (mm)', 'Sheet height (mm)') }}</span><input class="input" type="number" v-model.number="nf.sheet_h" /></label>
        <label class="st-field"><span>{{ tr('零件间距 (mm)', 'Part spacing (mm)') }}</span><input class="input" type="number" step="0.5" v-model.number="nf.gap" /></label>
        <label class="st-field"><span>{{ tr('板边距 (mm)', 'Sheet margin (mm)') }}</span><input class="input" type="number" step="0.5" v-model.number="nf.margin" /></label>
        <label class="st-field"><span>{{ tr('每种数量', 'Qty per part') }}</span><input class="input" type="number" min="1" v-model.number="nf.qty" /></label>
        <label class="st-field"><span>{{ tr('最多板材数', 'Max sheets') }}</span><input class="input" type="number" min="1" max="10" v-model.number="nf.max_sheets" /></label>
        <label class="st-field" style="justify-content: flex-end">
          <span>{{ tr('允许旋转 90°', 'Allow 90° rotation') }}</span>
          <span><input type="checkbox" v-model="nf.allow_rotate" /> {{ tr('允许', 'Allow') }}</span>
        </label>
        <label class="st-field wide">
          <span>{{ tr('源 DXF（可选：上传 .dxf 或粘贴 DXF 文本；留空使用项目平面 DXF）', 'Source DXF (optional: upload .dxf or paste DXF text; leave empty to use the project planar DXF)') }}</span>
          <div class="st-row">
            <input class="input" type="file" accept=".dxf" @change="onNestFile" style="max-width: 240px" />
            <span v-if="nf.file_name" class="st-pill brand">{{ nf.file_name }}</span>
            <button v-if="nf.file_name || nf.dxf_text" class="btn btn-sm btn-ghost" @click="clearNestSource">{{ tr('清除源', 'Clear source') }}</button>
          </div>
          <textarea class="textarea st-mono" rows="3" v-model="nf.dxf_text" :disabled="!!nf.dxf_b64" :placeholder="tr('或粘贴 DXF 文本内容…', 'Or paste DXF text…')"></textarea>
        </label>
      </div>
      <div class="st-actions">
        <button class="btn btn-primary btn-sm" :disabled="nestLoading" @click="runNest">
          <Icon name="grid" :size="14" /> {{ nestLoading ? tr('套料中…', 'Nesting…') : tr('开始套料', 'Start nesting') }}
        </button>
      </div>
      <div v-if="nestErr" class="st-err">{{ nestErr }}</div>
      <template v-if="nest">
        <div class="st-kv" style="margin-top: 10px">
          <div><span>{{ tr('利用率', 'Utilization') }}</span><b>{{ fmtNum(nest.result?.utilization, 1) }}%</b></div>
          <div><span>{{ tr('已排 / 总数', 'Placed / Total') }}</span><b>{{ nest.result?.placed }} / {{ (nest.result?.placed || 0) + (nest.result?.failed || 0) }}</b></div>
          <div><span>{{ tr('板材张数', 'Sheets') }}</span><b>{{ nest.result?.sheet_count }}</b></div>
          <div><span>{{ tr('已用面积', 'Used area') }}</span><b>{{ fmtNum(nest.result?.used_area, 0) }} mm²</b></div>
          <div><span>{{ tr('板材面积', 'Sheet area') }}</span><b>{{ fmtNum(nest.result?.sheet_area, 0) }} mm²</b></div>
          <div><span>{{ tr('零件种数', 'Part types') }}</span><b>{{ nest.result?.parts?.length }}</b></div>
        </div>
        <div v-if="nest.result?.failed" class="st-pill warn" style="margin-top: 6px">{{ tr(`${nest.result.failed} 个零件未能放入（超出板材尺寸）`, `${nest.result.failed} part(s) could not be placed (exceeds sheet size)`) }}</div>
        <div class="st-card" style="margin-top: 8px; background: #fff; padding: 6px; overflow: auto; max-height: 360px">
          <img v-if="nestSvg.url.value" :src="nestSvg.url.value" :alt="tr('套料排版图', 'Nesting layout')" style="max-width: 100%; display: block; margin: 0 auto" />
        </div>
        <div class="st-actions">
          <button class="btn btn-sm" @click="dlNestDxf"><Icon name="download" :size="14" /> {{ tr('下载套料 DXF', 'Download nesting DXF') }}</button>
          <span class="dim">{{ tr('套料结果已保存，可直接切换到「CAM 刀路」用 source=套料结果 生成刀路', 'Nesting result saved. Switch to "CAM toolpath" and set source = Nested result to generate toolpaths') }}</span>
        </div>
      </template>
    </template>

    <template v-else>
      <div class="st-form">
        <label class="st-field">
          <span>{{ tr('刀路来源', 'Toolpath source') }}</span>
          <select class="select" v-model="cf.source">
            <option value="nest">{{ tr('套料结果（最近一次套料）', 'Nested result (latest nesting)') }}</option>
            <option value="version">{{ tr('当前版本平面 DXF', 'Current version planar DXF') }}</option>
            <option value="dxf">{{ tr('自定义 DXF', 'Custom DXF') }}</option>
          </select>
        </label>
        <label class="st-field"><span>{{ tr('刀具直径 (mm)', 'Tool diameter (mm)') }}</span><input class="input" type="number" step="0.05" v-model.number="cf.tool_d" /></label>
        <label class="st-field"><span>{{ tr('切削深度 (mm)', 'Cut depth (mm)') }}</span><input class="input" type="number" step="0.5" v-model.number="cf.depth" /></label>
        <label class="st-field"><span>{{ tr('每层切深 (mm)', 'Stepdown (mm)') }}</span><input class="input" type="number" step="0.1" v-model.number="cf.stepdown" /></label>
        <label class="st-field"><span>{{ tr('进给速度 (mm/min)', 'Feed rate (mm/min)') }}</span><input class="input" type="number" v-model.number="cf.feed" /></label>
        <label class="st-field"><span>{{ tr('下刀速度 (mm/min)', 'Plunge rate (mm/min)') }}</span><input class="input" type="number" v-model.number="cf.plunge" /></label>
        <label class="st-field"><span>{{ tr('安全高度 Z (mm)', 'Safe Z (mm)') }}</span><input class="input" type="number" step="0.5" v-model.number="cf.safe_z" /></label>
        <label class="st-field"><span>{{ tr('主轴转速 (rpm)', 'Spindle speed (rpm)') }}</span><input class="input" type="number" step="500" v-model.number="cf.spindle" /></label>
        <label class="st-field">
          <span>{{ tr('后处理器', 'Post-processor') }}</span>
          <select class="select" v-model="cf.post">
            <option value="grbl">GRBL</option>
            <option value="linuxcnc">LinuxCNC</option>
            <option value="marlin">Marlin</option>
          </select>
        </label>
        <label v-if="cf.source === 'dxf'" class="st-field wide">
          <span>{{ tr('自定义 DXF（上传或粘贴文本）', 'Custom DXF (upload or paste text)') }}</span>
          <div class="st-row">
            <input class="input" type="file" accept=".dxf" @change="onCamFile" style="max-width: 240px" />
            <span v-if="cf.file_name" class="st-pill brand">{{ cf.file_name }}</span>
          </div>
          <textarea class="textarea st-mono" rows="3" v-model="cf.dxf_text" :disabled="!!cf.dxf_b64" :placeholder="tr('或粘贴 DXF 文本内容…', 'Or paste DXF text…')"></textarea>
        </label>
      </div>
      <div class="st-actions">
        <button class="btn btn-primary btn-sm" :disabled="camLoading" @click="runCam">
          <Icon name="wrench" :size="14" /> {{ camLoading ? tr('生成中…', 'Generating…') : tr('生成刀路', 'Generate toolpath') }}
        </button>
      </div>
      <div v-if="camErr" class="st-err">{{ camErr }}</div>
      <template v-if="cam">
        <div class="st-kv" style="margin-top: 10px">
          <div><span>{{ tr('层数', 'Passes') }}</span><b>{{ cam.info?.passes }}</b></div>
          <div><span>{{ tr('轮廓环数', 'Contour loops') }}</span><b>{{ cam.info?.loops }}</b></div>
          <div><span>{{ tr('槽 / 孔', 'Slots / Holes') }}</span><b>{{ cam.info?.slots }}</b></div>
          <div><span>{{ tr('切削长度', 'Cut length') }}</span><b>{{ fmtNum(cam.info?.cut_length_mm, 0) }} mm</b></div>
          <div><span>{{ tr('空行程', 'Rapid travel') }}</span><b>{{ fmtNum(cam.info?.rapid_length_mm, 0) }} mm</b></div>
          <div><span>{{ tr('估算加工时间', 'Est. machining time') }}</span><b>{{ fmtNum(cam.info?.time_s ? cam.info.time_s / 60 : 0, 1) }} min</b></div>
          <div><span>{{ tr('后处理', 'Post-processor') }}</span><b>{{ cam.info?.post }}</b></div>
          <div><span>{{ tr('来源', 'Source') }}</span><b>{{ cam.source }}</b></div>
        </div>
        <div class="st-card" style="margin-top: 8px; background: #fff; padding: 6px; overflow: auto; max-height: 360px">
          <img v-if="camSvg.url.value" :src="camSvg.url.value" :alt="tr('刀路预览', 'Toolpath preview')" style="max-width: 100%; display: block; margin: 0 auto" />
        </div>
        <div class="st-actions">
          <button class="btn btn-sm" @click="dlNc"><Icon name="download" :size="14" /> {{ tr('下载 NC 程序', 'Download NC program') }}</button>
          <button class="btn btn-sm btn-ghost" @click="copyGcode"><Icon name="save" :size="14" /> {{ tr('另存 G-code 文本', 'Save G-code as text') }}</button>
        </div>
        <details style="margin-top: 8px">
          <summary style="cursor: pointer; font-size: 12.5px; color: var(--text-2)">{{ tr('查看 G-code 前 60 行', 'Show first 60 lines of G-code') }}</summary>
          <pre class="st-mono" style="margin-top: 6px; max-height: 220px; overflow: auto; font-size: 11.5px; white-space: pre; background: rgba(148, 163, 184, 0.07); border: 1px solid var(--border); border-radius: 9px; padding: 8px">{{ (cam.gcode || '').split('\n').slice(0, 60).join('\n') }}</pre>
        </details>
      </template>
    </template>
  </div>
</template>
