<script setup lang="ts">
import { onMounted, reactive, ref, watch } from 'vue'
import { api, downloadWithName, fmtNum, saveTextFile } from '../../api'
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
    toast(errText(err, '文件读取失败'), 'error')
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
    toast(`套料完成：利用率 ${fmtNum(r.result?.utilization, 1)}%，共 ${r.result?.sheet_count ?? 1} 张`, r.result?.failed ? 'info' : 'ok')
  } catch (e) {
    nestErr.value = errText(e, '套料失败')
  } finally {
    nestLoading.value = false
  }
}

function dlNestDxf() {
  if (!nest.value) return
  downloadWithName(nest.value.dxf_url, 'nest.dxf').catch((e) => toast(errText(e, '下载失败'), 'error'))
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
    toast(errText(err, '文件读取失败'), 'error')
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
    toast(`刀路生成完成：${r.info?.passes} 层，估算 ${fmtNum(r.info?.time_s ? r.info.time_s / 60 : 0, 1)} 分钟`, 'ok')
  } catch (e) {
    camErr.value = errText(e, '刀路生成失败')
  } finally {
    camLoading.value = false
  }
}

function dlNc() {
  if (!cam.value) return
  downloadWithName(cam.value.nc_url, 'toolpath.nc').catch((e) => toast(errText(e, '下载失败'), 'error'))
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
      <button :class="{ active: sub === 'nest' }" @click="sub = 'nest'">套料排版</button>
      <button :class="{ active: sub === 'cam' }" @click="sub = 'cam'">CAM 刀路</button>
    </div>

    <template v-if="sub === 'nest'">
      <div class="st-note" style="margin-bottom: 8px">
        2D 零件自动排样（支持旋转、共边间距、多张板材）。不提供 DXF 时默认使用当前版本 v{{ ctx.version.value }} 的展开/平面 DXF。
      </div>
      <div class="st-form">
        <label class="st-field"><span>板材宽 (mm)</span><input class="input" type="number" v-model.number="nf.sheet_w" /></label>
        <label class="st-field"><span>板材高 (mm)</span><input class="input" type="number" v-model.number="nf.sheet_h" /></label>
        <label class="st-field"><span>零件间距 (mm)</span><input class="input" type="number" step="0.5" v-model.number="nf.gap" /></label>
        <label class="st-field"><span>板边距 (mm)</span><input class="input" type="number" step="0.5" v-model.number="nf.margin" /></label>
        <label class="st-field"><span>每种数量</span><input class="input" type="number" min="1" v-model.number="nf.qty" /></label>
        <label class="st-field"><span>最多板材数</span><input class="input" type="number" min="1" max="10" v-model.number="nf.max_sheets" /></label>
        <label class="st-field" style="justify-content: flex-end">
          <span>允许旋转 90°</span>
          <span><input type="checkbox" v-model="nf.allow_rotate" /> 允许</span>
        </label>
        <label class="st-field wide">
          <span>源 DXF（可选：上传 .dxf 或粘贴 DXF 文本；留空使用项目平面 DXF）</span>
          <div class="st-row">
            <input class="input" type="file" accept=".dxf" @change="onNestFile" style="max-width: 240px" />
            <span v-if="nf.file_name" class="st-pill brand">{{ nf.file_name }}</span>
            <button v-if="nf.file_name || nf.dxf_text" class="btn btn-sm btn-ghost" @click="clearNestSource">清除源</button>
          </div>
          <textarea class="textarea st-mono" rows="3" v-model="nf.dxf_text" :disabled="!!nf.dxf_b64" placeholder="或粘贴 DXF 文本内容…"></textarea>
        </label>
      </div>
      <div class="st-actions">
        <button class="btn btn-primary btn-sm" :disabled="nestLoading" @click="runNest">
          <Icon name="grid" :size="14" /> {{ nestLoading ? '套料中…' : '开始套料' }}
        </button>
      </div>
      <div v-if="nestErr" class="st-err">{{ nestErr }}</div>
      <template v-if="nest">
        <div class="st-kv" style="margin-top: 10px">
          <div><span>利用率</span><b>{{ fmtNum(nest.result?.utilization, 1) }}%</b></div>
          <div><span>已排 / 总数</span><b>{{ nest.result?.placed }} / {{ (nest.result?.placed || 0) + (nest.result?.failed || 0) }}</b></div>
          <div><span>板材张数</span><b>{{ nest.result?.sheet_count }}</b></div>
          <div><span>已用面积</span><b>{{ fmtNum(nest.result?.used_area, 0) }} mm²</b></div>
          <div><span>板材面积</span><b>{{ fmtNum(nest.result?.sheet_area, 0) }} mm²</b></div>
          <div><span>零件种数</span><b>{{ nest.result?.parts?.length }}</b></div>
        </div>
        <div v-if="nest.result?.failed" class="st-pill warn" style="margin-top: 6px">{{ nest.result.failed }} 个零件未能放入（超出板材尺寸）</div>
        <div class="st-card" style="margin-top: 8px; background: #fff; padding: 6px; overflow: auto; max-height: 360px">
          <img v-if="nestSvg.url.value" :src="nestSvg.url.value" alt="套料排版图" style="max-width: 100%; display: block; margin: 0 auto" />
        </div>
        <div class="st-actions">
          <button class="btn btn-sm" @click="dlNestDxf"><Icon name="download" :size="14" /> 下载套料 DXF</button>
          <span class="dim">套料结果已保存，可直接切换到「CAM 刀路」用 source=套料结果 生成刀路</span>
        </div>
      </template>
    </template>

    <template v-else>
      <div class="st-form">
        <label class="st-field">
          <span>刀路来源</span>
          <select class="select" v-model="cf.source">
            <option value="nest">套料结果（最近一次套料）</option>
            <option value="version">当前版本平面 DXF</option>
            <option value="dxf">自定义 DXF</option>
          </select>
        </label>
        <label class="st-field"><span>刀具直径 (mm)</span><input class="input" type="number" step="0.05" v-model.number="cf.tool_d" /></label>
        <label class="st-field"><span>切削深度 (mm)</span><input class="input" type="number" step="0.5" v-model.number="cf.depth" /></label>
        <label class="st-field"><span>每层切深 (mm)</span><input class="input" type="number" step="0.1" v-model.number="cf.stepdown" /></label>
        <label class="st-field"><span>进给速度 (mm/min)</span><input class="input" type="number" v-model.number="cf.feed" /></label>
        <label class="st-field"><span>下刀速度 (mm/min)</span><input class="input" type="number" v-model.number="cf.plunge" /></label>
        <label class="st-field"><span>安全高度 Z (mm)</span><input class="input" type="number" step="0.5" v-model.number="cf.safe_z" /></label>
        <label class="st-field"><span>主轴转速 (rpm)</span><input class="input" type="number" step="500" v-model.number="cf.spindle" /></label>
        <label class="st-field">
          <span>后处理器</span>
          <select class="select" v-model="cf.post">
            <option value="grbl">GRBL</option>
            <option value="linuxcnc">LinuxCNC</option>
            <option value="marlin">Marlin</option>
          </select>
        </label>
        <label v-if="cf.source === 'dxf'" class="st-field wide">
          <span>自定义 DXF（上传或粘贴文本）</span>
          <div class="st-row">
            <input class="input" type="file" accept=".dxf" @change="onCamFile" style="max-width: 240px" />
            <span v-if="cf.file_name" class="st-pill brand">{{ cf.file_name }}</span>
          </div>
          <textarea class="textarea st-mono" rows="3" v-model="cf.dxf_text" :disabled="!!cf.dxf_b64" placeholder="或粘贴 DXF 文本内容…"></textarea>
        </label>
      </div>
      <div class="st-actions">
        <button class="btn btn-primary btn-sm" :disabled="camLoading" @click="runCam">
          <Icon name="wrench" :size="14" /> {{ camLoading ? '生成中…' : '生成刀路' }}
        </button>
      </div>
      <div v-if="camErr" class="st-err">{{ camErr }}</div>
      <template v-if="cam">
        <div class="st-kv" style="margin-top: 10px">
          <div><span>层数</span><b>{{ cam.info?.passes }}</b></div>
          <div><span>轮廓环数</span><b>{{ cam.info?.loops }}</b></div>
          <div><span>槽 / 孔</span><b>{{ cam.info?.slots }}</b></div>
          <div><span>切削长度</span><b>{{ fmtNum(cam.info?.cut_length_mm, 0) }} mm</b></div>
          <div><span>空行程</span><b>{{ fmtNum(cam.info?.rapid_length_mm, 0) }} mm</b></div>
          <div><span>估算加工时间</span><b>{{ fmtNum(cam.info?.time_s ? cam.info.time_s / 60 : 0, 1) }} min</b></div>
          <div><span>后处理</span><b>{{ cam.info?.post }}</b></div>
          <div><span>来源</span><b>{{ cam.source }}</b></div>
        </div>
        <div class="st-card" style="margin-top: 8px; background: #fff; padding: 6px; overflow: auto; max-height: 360px">
          <img v-if="camSvg.url.value" :src="camSvg.url.value" alt="刀路预览" style="max-width: 100%; display: block; margin: 0 auto" />
        </div>
        <div class="st-actions">
          <button class="btn btn-sm" @click="dlNc"><Icon name="download" :size="14" /> 下载 NC 程序</button>
          <button class="btn btn-sm btn-ghost" @click="copyGcode"><Icon name="save" :size="14" /> 另存 G-code 文本</button>
        </div>
        <details style="margin-top: 8px">
          <summary style="cursor: pointer; font-size: 12.5px; color: var(--text-2)">查看 G-code 前 60 行</summary>
          <pre class="st-mono" style="margin-top: 6px; max-height: 220px; overflow: auto; font-size: 11.5px; white-space: pre; background: rgba(148, 163, 184, 0.07); border: 1px solid var(--border); border-radius: 9px; padding: 8px">{{ (cam.gcode || '').split('\n').slice(0, 60).join('\n') }}</pre>
        </details>
      </template>
    </template>
  </div>
</template>
