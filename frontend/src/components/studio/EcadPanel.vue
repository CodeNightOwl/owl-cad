<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api, downloadWithName, fmtNum } from '../../api'
import { tr } from '../../i18n'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import { useStudio, errText } from './ctx'
import { fileToText, pickFile, useBlobUrl } from './craftUtil'

const ctx = useStudio()
const loading = ref(false)
const error = ref('')
const pcb = ref<any>(null)
const demo = ref(false)
const text = ref('')
const fileName = ref('')
const showEditor = ref(false)
const boardSvg = useBlobUrl()

const useEnc = ref(false)
const enc = reactive({ w: 60, h: 40, d: 20 })
const opt = reactive({ clearance: 0.5, standoff: 3.0 as number | null, wall: 2.0 })

const analyzing = ref(false)
const aErr = ref('')
const result = ref<any>(null)

function fillFromSaved(r: any) {
  demo.value = !!r.demo
  pcb.value = r.pcb || null
  const e = r.enclosure
  if (Array.isArray(e) && e.length >= 3) { useEnc.value = true; enc.w = Number(e[0]); enc.h = Number(e[1]); enc.d = Number(e[2]) }
  else if (e && typeof e === 'object') { useEnc.value = true; enc.w = Number(e.w ?? 0); enc.h = Number(e.h ?? 0); enc.d = Number(e.d ?? 0) }
  if (r.clearance != null) opt.clearance = Number(r.clearance)
  if (r.standoff != null) opt.standoff = Number(r.standoff)
  if (r.wall != null) opt.wall = Number(r.wall)
}

async function showBoard() {
  if (!pcb.value) { boardSvg.clear(); return }
  try {
    await boardSvg.load(`/api/projects/${ctx.pid.value}/ecad/board.svg`, 'image/svg+xml')
  } catch (e) {
    error.value = errText(e, tr('PCB 图加载失败', 'Failed to load PCB image'))
  }
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const r = await api.get<any>(`/api/projects/${ctx.pid.value}/ecad`)
    fillFromSaved(r)
    if (r.error) error.value = r.error
    await showBoard()
  } catch (e) {
    error.value = errText(e, tr('ECAD 数据加载失败', 'Failed to load ECAD data'))
  } finally {
    loading.value = false
  }
}

async function onFile(e: Event) {
  const f = pickFile(e)
  if (!f) return
  try {
    text.value = await fileToText(f)
    fileName.value = f.name
    showEditor.value = true
    toast(tr(
      `已读取 ${f.name}（${Math.round(text.value.length / 1024)} KB），点击「解析 PCB」`,
      `Loaded ${f.name} (${Math.round(text.value.length / 1024)} KB), click "Parse PCB"`,
    ), 'info')
  } catch (err) {
    toast(errText(err, tr('文件读取失败', 'Failed to read file')), 'error')
  }
}

async function parse() {
  if (loading.value) return
  if (!text.value.trim()) { toast(tr('请粘贴或上传 .kicad_pcb 文件', 'Paste or upload a .kicad_pcb file first'), 'info'); return }
  loading.value = true
  error.value = ''
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/ecad/parse`, { text: text.value })
    pcb.value = r.pcb
    demo.value = false
    result.value = null
    await showBoard()
    toast(tr(
      `已解析：${r.pcb?.stats?.footprints ?? 0} 个元件，${r.pcb?.stats?.pads ?? 0} 个焊盘`,
      `Parsed: ${r.pcb?.stats?.footprints ?? 0} components, ${r.pcb?.stats?.pads ?? 0} pads`,
    ), 'ok')
  } catch (e) {
    error.value = errText(e, tr('PCB 解析失败', 'PCB parsing failed'))
  } finally {
    loading.value = false
  }
}

async function loadDemo() {
  if (loading.value) return
  loading.value = true
  error.value = ''
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/ecad/demo`, {})
    pcb.value = r.pcb
    demo.value = true
    result.value = null
    await showBoard()
    toast(tr('已加载演示 PCB 板', 'Demo PCB loaded'), 'ok')
  } catch (e) {
    error.value = errText(e, tr('演示板加载失败', 'Failed to load demo board'))
  } finally {
    loading.value = false
  }
}

async function analyze() {
  if (analyzing.value) return
  if (!pcb.value) { toast(tr('请先导入 PCB 或加载演示板', 'Import a PCB or load the demo board first'), 'info'); return }
  analyzing.value = true
  aErr.value = ''
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/ecad/analyze`, {
      enclosure: useEnc.value ? { w: Number(enc.w) || 0, h: Number(enc.h) || 0, d: Number(enc.d) || 0 } : null,
      clearance: Number(opt.clearance) || 0.5,
      standoff: opt.standoff === null || (opt.standoff as any) === '' ? null : Number(opt.standoff),
      wall: Number(opt.wall) || 2.0,
    })
    result.value = r.result
    const s = r.result?.summary || {}
    toast(tr(
      `板壳配合检查完成：${s.ok ?? 0} 项通过，${s.warn ?? 0} 项提醒，${s.fail ?? 0} 项失败`,
      `Board-enclosure fit check complete: ${s.ok ?? 0} passed, ${s.warn ?? 0} warnings, ${s.fail ?? 0} failed`,
    ), s.fail ? 'error' : 'ok')
  } catch (e) {
    aErr.value = errText(e, tr('配合检查失败', 'Fit check failed'))
  } finally {
    analyzing.value = false
  }
}

function dlDxf() {
  downloadWithName(`/api/projects/${ctx.pid.value}/ecad/board.dxf?download=1`, 'pcb-board.dxf').catch((e) => toast(errText(e, tr('下载失败', 'Download failed')), 'error'))
}
function dlSvg() {
  downloadWithName(`/api/projects/${ctx.pid.value}/ecad/board.svg?download=1`, 'pcb-board.svg').catch((e) => toast(errText(e, tr('下载失败', 'Download failed')), 'error'))
}

function statusCls(s: string) { return s === 'ok' ? 'ok' : s === 'fail' ? 'err' : 'warn' }
function statusTxt(s: string) { return s === 'ok' ? tr('通过', 'PASS') : s === 'fail' ? tr('失败', 'FAIL') : tr('提醒', 'WARN') }

const stats = computed(() => pcb.value?.stats || {})
const board = computed(() => pcb.value?.board || null)

watch(() => ctx.pid.value, () => { result.value = null; text.value = ''; load() })
onMounted(load)
</script>

<template>
  <div class="st-sec">
    <div class="st-note" style="margin-bottom: 8px">
      <b>{{ tr('ECAD 板壳配合', 'ECAD Board-Enclosure Fit') }}</b>{{ tr('：导入 KiCad ', ': import a KiCad ') }}<span class="st-mono">.kicad_pcb</span>{{ tr(' 文件（或加载演示板），自动提取板框、安装孔、接插件位置与元件高度，校核外壳尺寸、限高、开孔与支撑柱。', ' file (or load the demo board) to extract the board outline, mounting holes, connector positions and component heights, and check enclosure size, height clearance, cutouts and standoffs.') }}
    </div>

    <div class="st-row" style="flex-wrap: wrap; gap: 6px">
      <label class="btn btn-sm"><Icon name="upload" :size="14" /> {{ tr('上传 .kicad_pcb', 'Upload .kicad_pcb') }}<input type="file" accept=".kicad_pcb,.pcb,.txt" hidden @change="onFile" /></label>
      <button class="btn btn-sm btn-primary" :disabled="loading" @click="loadDemo"><Icon name="bolt" :size="14" /> {{ tr('加载演示板', 'Load demo board') }}</button>
      <button class="btn btn-sm" @click="showEditor = !showEditor">{{ showEditor ? tr('收起文本', 'Hide text') : tr('粘贴 PCB 文本', 'Paste PCB text') }}</button>
      <span class="grow" />
      <span v-if="demo && pcb" class="st-pill brand">{{ tr('演示板', 'Demo') }}</span>
      <span v-if="pcb" class="st-pill ok">{{ tr('已加载', 'Loaded') }}</span>
    </div>

    <div v-if="showEditor" style="margin-top: 8px">
      <textarea class="textarea st-mono" rows="5" v-model="text" :placeholder="fileName || tr('在此粘贴 .kicad_pcb 文件内容…', 'Paste .kicad_pcb file content here…')" style="font-size: 11.5px"></textarea>
      <div class="st-actions">
        <button class="btn btn-sm btn-primary" :disabled="loading || !text.trim()" @click="parse"><Icon name="refresh" :size="14" /> {{ loading ? tr('解析中…', 'Parsing…') : tr('解析 PCB', 'Parse PCB') }}</button>
        <span v-if="fileName" class="dim">{{ tr('已选文件：', 'Selected file: ') }}{{ fileName }}</span>
      </div>
    </div>
    <div v-if="error" class="st-err">{{ error }}</div>

    <template v-if="pcb">
      <div class="st-card" style="margin-top: 10px; background: #fff; padding: 8px; overflow: auto; max-height: 280px">
        <img v-if="boardSvg.url.value" :src="boardSvg.url.value" :alt="tr('PCB 板框与元件布局', 'PCB outline and component layout')" style="max-width: 100%; display: block; margin: 0 auto" />
        <div v-else-if="boardSvg.loading.value" class="st-empty"><span class="spin" /> {{ tr('加载 PCB 预览…', 'Loading PCB preview…') }}</div>
      </div>
      <div class="st-kv" style="margin-top: 8px">
        <template v-if="board">
          <div><span>{{ tr('板尺寸', 'Board size') }}</span><b>{{ fmtNum(board.w, 1) }} × {{ fmtNum(board.h, 1) }} mm</b></div>
          <div><span>{{ tr('板厚 / 面积', 'Thickness / Area') }}</span><b>{{ fmtNum(board.thickness, 2) }} mm / {{ fmtNum(board.area_cm2, 1) }} cm²</b></div>
        </template>
        <div><span>{{ tr('元件', 'Components') }}</span><b>{{ stats.footprints ?? 0 }}</b></div>
        <div><span>{{ tr('焊盘', 'Pads') }}</span><b>{{ stats.pads ?? 0 }}{{ tr('（SMD ', ' (SMD ') }}{{ stats.smd ?? 0 }}{{ tr(' / 通孔 ', ' / THT ') }}{{ stats.tht ?? 0 }}{{ tr('）', ')') }}</b></div>
        <div><span>{{ tr('网络 / 安装孔', 'Nets / Mounting holes') }}</span><b>{{ stats.nets ?? 0 }} / {{ stats.holes ?? 0 }}</b></div>
        <div><span>{{ tr('最高元件', 'Tallest component') }}</span><b>{{ fmtNum(stats.height_max, 1) }} mm</b></div>
      </div>
      <div class="st-actions">
        <button class="btn btn-sm" @click="dlDxf"><Icon name="download" :size="14" /> {{ tr('下载板框 DXF', 'Download outline DXF') }}</button>
        <button class="btn btn-sm btn-ghost" @click="dlSvg"><Icon name="download" :size="14" /> {{ tr('下载布局 SVG', 'Download layout SVG') }}</button>
      </div>

      <div class="st-card" style="margin-top: 10px">
        <b>{{ tr('外壳与配合参数', 'Enclosure & fit parameters') }}</b>
        <div class="st-row" style="margin-top: 6px; gap: 8px; flex-wrap: wrap; align-items: flex-end">
          <label class="st-row" style="gap: 6px; padding-bottom: 6px"><input type="checkbox" v-model="useEnc" /> {{ tr('指定外壳内腔尺寸', 'Specify enclosure cavity size') }}</label>
          <label class="st-field" style="width: 110px"><span>{{ tr('内腔宽 W (mm)', 'Cavity width W (mm)') }}</span><input class="input" type="number" step="0.5" v-model.number="enc.w" :disabled="!useEnc" /></label>
          <label class="st-field" style="width: 110px"><span>{{ tr('内腔高 H (mm)', 'Cavity height H (mm)') }}</span><input class="input" type="number" step="0.5" v-model.number="enc.h" :disabled="!useEnc" /></label>
          <label class="st-field" style="width: 110px"><span>{{ tr('内腔深 D (mm)', 'Cavity depth D (mm)') }}</span><input class="input" type="number" step="0.5" v-model.number="enc.d" :disabled="!useEnc" /></label>
          <label class="st-field" style="width: 110px"><span>{{ tr('安全间隙 (mm)', 'Clearance (mm)') }}</span><input class="input" type="number" step="0.1" v-model.number="opt.clearance" /></label>
          <label class="st-field" style="width: 110px"><span>{{ tr('支撑柱高 (mm)', 'Standoff height (mm)') }}</span><input class="input" type="number" step="0.5" v-model.number="opt.standoff" :placeholder="tr('自动', 'Auto')" /></label>
          <label class="st-field" style="width: 110px"><span>{{ tr('壳体壁厚 (mm)', 'Wall thickness (mm)') }}</span><input class="input" type="number" step="0.1" v-model.number="opt.wall" /></label>
        </div>
        <div class="st-actions">
          <button class="btn btn-primary btn-sm" :disabled="analyzing" @click="analyze">
            <Icon name="bolt" :size="14" /> {{ analyzing ? tr('校核中…', 'Checking…') : tr('开始配合校核', 'Run fit check') }}
          </button>
          <span class="dim">{{ tr('不指定外壳时按板框自动推算最小内腔', 'If no enclosure is specified, the minimum cavity is derived from the board outline') }}</span>
        </div>
        <div v-if="aErr" class="st-err">{{ aErr }}</div>
      </div>
    </template>

    <template v-if="result">
      <div v-if="result.summary" class="st-row" style="margin-top: 10px; gap: 8px">
        <span class="st-pill ok">{{ tr('通过 ', 'Passed ') }}{{ result.summary.ok }}</span>
        <span class="st-pill warn">{{ tr('提醒 ', 'Warnings ') }}{{ result.summary.warn }}</span>
        <span class="st-pill err">{{ tr('失败 ', 'Failed ') }}{{ result.summary.fail }}</span>
        <span class="grow" />
        <span v-if="result.enclosure" class="dim">{{ tr('内腔 ', 'Cavity ') }}{{ result.enclosure.w }} × {{ result.enclosure.h }} × {{ result.enclosure.d }} mm · {{ tr('壁厚 ', 'Wall ') }}{{ result.wall }} · {{ tr('间隙 ', 'Clearance ') }}{{ result.clearance }} · {{ tr('柱高 ', 'Standoff ') }}{{ result.standoff }}</span>
      </div>

      <div v-if="result.checks?.length" class="st-table-wrap" style="margin-top: 8px">
        <table class="st-table">
          <thead><tr><th>{{ tr('检查项', 'Check') }}</th><th>{{ tr('结果', 'Result') }}</th><th>{{ tr('说明', 'Details') }}</th></tr></thead>
          <tbody>
            <tr v-for="c in result.checks" :key="c.key">
              <td>{{ c.name }}</td>
              <td><span class="st-pill" :class="statusCls(c.status)">{{ statusTxt(c.status) }}</span></td>
              <td style="white-space: normal">{{ c.detail }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <template v-if="result.cutouts?.length">
        <h4 style="margin: 14px 0 6px; font-size: 12.5px; color: var(--text-2); font-weight: 600">{{ tr('侧壁开孔建议（', 'Side wall cutout suggestions (') }}{{ result.cutouts.length }}{{ tr('）', ')') }}</h4>
        <div class="st-table-wrap">
          <table class="st-table">
            <thead><tr><th>{{ tr('位号', 'Ref') }}</th><th>{{ tr('型号', 'Value') }}</th><th>{{ tr('侧壁', 'Side') }}</th><th>{{ tr('沿边位置', 'Pos. along edge') }}</th><th>{{ tr('开孔宽×高', 'Cutout W×H') }}</th><th>{{ tr('中心 Z', 'Center Z') }}</th><th>{{ tr('离边', 'To edge') }}</th><th>{{ tr('备注', 'Notes') }}</th></tr></thead>
            <tbody>
              <tr v-for="(c, i) in result.cutouts" :key="i">
                <td>{{ c.ref }}</td>
                <td>{{ c.value || c.lib }}</td>
                <td>{{ c.side }}</td>
                <td>{{ fmtNum(c.center_along, 1) }}</td>
                <td>{{ fmtNum(c.width, 1) }} × {{ fmtNum(c.height, 1) }} mm</td>
                <td>{{ fmtNum(c.z_center, 1) }} mm</td>
                <td>{{ fmtNum(c.dist_to_edge, 1) }}</td>
                <td style="white-space: normal">{{ c.note }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>

      <template v-if="result.standoffs?.length">
        <h4 style="margin: 14px 0 6px; font-size: 12.5px; color: var(--text-2); font-weight: 600">{{ tr('支撑柱建议（', 'Standoff suggestions (') }}{{ result.standoffs.length }}{{ tr('）', ')') }}</h4>
        <div class="st-table-wrap">
          <table class="st-table">
            <thead><tr><th>{{ tr('位号', 'Ref') }}</th><th>X</th><th>Y</th><th>{{ tr('孔径', 'Hole Ø') }}</th><th>{{ tr('螺钉', 'Screw') }}</th><th>{{ tr('柱外径', 'Boss OD') }}</th><th>{{ tr('相对板中心', 'From board center') }}</th><th>{{ tr('备注', 'Notes') }}</th></tr></thead>
            <tbody>
              <tr v-for="(s, i) in result.standoffs" :key="i">
                <td>{{ s.ref }}</td>
                <td>{{ fmtNum(s.x, 1) }}</td>
                <td>{{ fmtNum(s.y, 1) }}</td>
                <td>{{ fmtNum(s.hole_d, 1) }}</td>
                <td>{{ s.screw }}</td>
                <td>{{ fmtNum(s.boss_d, 1) }}</td>
                <td>{{ fmtNum(s.board_center_dx, 1) }}, {{ fmtNum(s.board_center_dy, 1) }}</td>
                <td style="white-space: normal">{{ s.note }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>

      <div v-if="result.warnings?.length" class="st-card" style="margin-top: 10px; border-color: #f59e0b">
        <b style="font-size: 12.5px">{{ tr('提醒', 'Warnings') }}</b>
        <ul style="margin: 6px 0 0; padding-left: 18px; font-size: 12.5px; line-height: 1.7">
          <li v-for="(w, i) in result.warnings" :key="i">{{ w }}</li>
        </ul>
      </div>
    </template>
    <div v-else-if="!loading && !pcb" class="st-empty">{{ tr('尚未导入 PCB：上传 .kicad_pcb 或点击「加载演示板」体验', 'No PCB imported yet: upload a .kicad_pcb file or click "Load demo board" to try it') }}</div>
  </div>
</template>
