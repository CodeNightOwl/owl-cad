<script setup lang="ts">
import { onMounted, reactive, ref, watch } from 'vue'
import { api, downloadWithName, fmtNum } from '../../api'
import { toast } from '../../toast'
import Icon from '../Icon.vue'
import { useStudio, errText } from './ctx'
import { useBlobUrl } from './craftUtil'
import { tr } from '../../i18n'

const ctx = useStudio()
const loading = ref(false)
const running = ref(false)
const error = ref('')
const items = ref<Array<{ id: string; name: string; color: string; visible: boolean }>>([])
const gifUrl = useBlobUrl()
const rec = ref<any>(null)
const timeline = ref<any[]>([])

const f = reactive({ kind: 'rotate' as 'rotate' | 'explode', frames: 24, check_every: 2, size: 420, duration: 80, yaw: 35, pitch: 25 })

async function showGif(url: string) {
  if (!url) { gifUrl.clear(); return }
  try { await gifUrl.load(url, 'image/gif') } catch (e) { error.value = errText(e, tr('GIF 加载失败', 'Failed to load GIF')) }
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const r = await api.get<any>(`/api/projects/${ctx.pid.value}/assembly/motion`)
    items.value = r.items || []
    rec.value = r.last || null
    timeline.value = []
    if (r.last?.gif_url || r.last?.token) {
      const u = r.last.gif_url || `/api/projects/${ctx.pid.value}/motion/${r.last.token}.gif`
      rec.value = { ...r.last, gif_url: u }
      await showGif(u)
    } else {
      gifUrl.clear()
    }
  } catch (e) {
    error.value = errText(e, tr('运动仿真数据加载失败', 'Failed to load motion simulation data'))
  } finally {
    loading.value = false
  }
}

async function run() {
  if (running.value) return
  running.value = true
  error.value = ''
  try {
    const r = await api.post<any>(`/api/projects/${ctx.pid.value}/assembly/motion`, {
      kind: f.kind,
      frames: Math.max(4, Math.min(72, Number(f.frames) || 24)),
      check_every: Math.max(1, Math.min(10, Number(f.check_every) || 2)),
      size: Math.max(200, Math.min(720, Number(f.size) || 420)),
      duration: Math.max(20, Math.min(300, Number(f.duration) || 80)),
      yaw: Number(f.yaw) || 35,
      pitch: Number(f.pitch) || 25,
    })
    timeline.value = r.timeline || []
    rec.value = r
    await showGif(r.gif_url)
    toast(
      r.has_collision
        ? tr(`仿真完成：${r.frames} 帧，检测到运动干涉`, `Simulation complete: ${r.frames} frames, motion interference detected`)
        : tr(`仿真完成：${r.frames} 帧，无干涉`, `Simulation complete: ${r.frames} frames, no interference`),
      r.has_collision ? 'error' : 'ok',
    )
  } catch (e) {
    error.value = errText(e, tr('运动仿真生成失败', 'Failed to generate motion simulation'))
  } finally {
    running.value = false
  }
}

function dlGif() {
  if (!rec.value?.token) return
  downloadWithName(`/api/projects/${ctx.pid.value}/motion/${rec.value.token}.gif?download=1`, 'motion.gif').catch((e) => toast(errText(e, tr('下载失败', 'Download failed')), 'error'))
}

watch(() => ctx.pid.value, load)
onMounted(load)
</script>

<template>
  <div class="st-sec">
    <div class="st-note" style="margin-bottom: 8px">
      <b>{{ tr('装配运动仿真', 'Assembly motion simulation') }}</b>{{ tr('：为装配体生成旋转 / 爆炸动画 GIF，并沿动画时间轴逐帧检查零件间干涉。先在「装配」页签添加零件，再在这里运行动画。', ': generate a rotate / explode animation GIF for the assembly and check part-to-part interference frame by frame along the timeline. Add parts in the "Assembly" tab first, then run the animation here.') }}
    </div>
    <div v-if="error" class="st-err">{{ error }}</div>

    <div class="st-card">
      <div class="st-row" style="gap: 6px; flex-wrap: wrap">
        <span class="st-pill" :class="items.length ? 'ok' : 'warn'">{{ tr(`装配零件 ${items.length} 个`, `${items.length} assembly parts`) }}</span>
        <span v-for="it in items.slice(0, 8)" :key="it.id" class="st-pill">{{ it.name || it.id }}</span>
        <span v-if="items.length > 8" class="dim">…</span>
      </div>
    </div>

    <div class="st-form" style="margin-top: 8px">
      <label class="st-field">
        <span>{{ tr('动画类型', 'Animation type') }}</span>
        <select class="select" v-model="f.kind">
          <option value="rotate">{{ tr('旋转运动（驱动件转动 / 滑动）', 'Rotation (driven part rotates / slides)') }}</option>
          <option value="explode">{{ tr('爆炸视图（零件向外分离）', 'Exploded view (parts separate outward)') }}</option>
        </select>
      </label>
      <label class="st-field"><span>{{ tr('帧数 (4–72)', 'Frames (4–72)') }}</span><input class="input" type="number" min="4" max="72" v-model.number="f.frames" /></label>
      <label class="st-field"><span>{{ tr('帧间隔检查（每 N 帧）', 'Check interval (every N frames)') }}</span><input class="input" type="number" min="1" max="10" v-model.number="f.check_every" /></label>
      <label class="st-field"><span>{{ tr('图像尺寸 (px, 200–720)', 'Image size (px, 200–720)') }}</span><input class="input" type="number" min="200" max="720" step="20" v-model.number="f.size" /></label>
      <label class="st-field"><span>{{ tr('每帧延时 (ms)', 'Frame delay (ms)') }}</span><input class="input" type="number" min="20" max="300" step="10" v-model.number="f.duration" /></label>
      <label class="st-field"><span>{{ tr('视角 yaw (°)', 'View yaw (°)') }}</span><input class="input" type="number" step="5" v-model.number="f.yaw" /></label>
      <label class="st-field"><span>{{ tr('视角 pitch (°)', 'View pitch (°)') }}</span><input class="input" type="number" step="5" v-model.number="f.pitch" /></label>
    </div>
    <div class="st-actions">
      <button class="btn btn-primary btn-sm" :disabled="running || !items.length" @click="run">
        <Icon name="play" :size="14" /> {{ running ? tr('仿真生成中…', 'Generating simulation…') : tr('生成运动仿真 GIF', 'Generate motion GIF') }}
      </button>
      <button class="btn btn-sm btn-ghost" :disabled="loading" @click="load">{{ tr('刷新装配', 'Refresh assembly') }}</button>
      <span v-if="!items.length" class="dim">{{ tr('装配为空：请先到「装配」页签添加零件', 'Assembly is empty: add parts in the "Assembly" tab first') }}</span>
    </div>

    <template v-if="rec">
      <div class="st-card" style="margin-top: 10px; background: #fff; padding: 8px; text-align: center; overflow: auto">
        <img v-if="gifUrl.url.value" :src="gifUrl.url.value" :alt="tr('运动仿真动画', 'Motion simulation animation')" style="max-width: 100%; border-radius: 8px" />
        <div v-else-if="gifUrl.loading.value" class="st-empty"><span class="spin" /> {{ tr('加载动画…', 'Loading animation…') }}</div>
      </div>
      <div class="st-row" style="margin-top: 8px; gap: 6px; flex-wrap: wrap; align-items: center">
        <span class="st-pill" :class="rec.has_collision ? 'err' : 'ok'">{{ rec.has_collision ? tr('检测到运动干涉', 'Motion interference detected') : tr('运动无干涉', 'No interference') }}</span>
        <span class="st-pill">{{ tr(`帧数 ${rec.frames}`, `Frames ${rec.frames}`) }}</span>
        <span class="st-pill">{{ tr(`时长 ${fmtNum((rec.duration_ms || 0) / 1000, 2)} s`, `Duration ${fmtNum((rec.duration_ms || 0) / 1000, 2)} s`) }}</span>
        <span v-if="rec.fps" class="st-pill">{{ fmtNum(rec.fps, 1) }} fps</span>
        <span class="st-pill">{{ fmtNum(rec.gif_kb, 0) }} KB</span>
        <span class="grow" />
        <button class="btn btn-sm" @click="dlGif"><Icon name="download" :size="14" /> {{ tr('下载 GIF', 'Download GIF') }}</button>
      </div>

      <div v-if="rec.collisions?.length" class="st-table-wrap" style="margin-top: 8px">
        <table class="st-table">
          <thead><tr><th>{{ tr('零件 A', 'Part A') }}</th><th>{{ tr('零件 B', 'Part B') }}</th><th>{{ tr('干涉帧数', 'Interfering frames') }}</th><th>{{ tr('首次 / 末次帧', 'First / last frame') }}</th><th>{{ tr('最大干涉体积', 'Max interference volume') }}</th></tr></thead>
          <tbody>
            <tr v-for="(c, i) in rec.collisions" :key="i">
              <td>{{ c.a_name || c.a }}</td>
              <td>{{ c.b_name || c.b }}</td>
              <td>{{ c.frames }}</td>
              <td>{{ c.first_frame }} / {{ c.last_frame }}</td>
              <td>{{ fmtNum(c.max_volume_mm3, 1) }} mm³</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="rec.drivers?.length" class="st-card" style="margin-top: 8px">
        <b style="font-size: 12.5px">{{ tr('驱动配置', 'Driver configuration') }}</b>
        <pre class="st-mono" style="margin-top: 6px; max-height: 160px; overflow: auto; font-size: 11.5px; white-space: pre-wrap">{{ JSON.stringify(rec.drivers, null, 2) }}</pre>
      </div>
      <div v-if="timeline.length" class="st-card" style="margin-top: 8px">
        <b style="font-size: 12.5px">{{ tr(`时间轴干涉检查（${timeline.length} 个采样帧）`, `Timeline interference check (${timeline.length} sampled frames)`) }}</b>
        <div class="st-row" style="gap: 4px; flex-wrap: wrap; margin-top: 6px">
          <span v-for="t in timeline" :key="t.frame" class="st-pill" :class="t.interferences?.length ? 'err' : 'ok'" :title="t.interferences?.length ? t.interferences.map((x: any) => `${x.a_name}×${x.b_name}`).join(tr('，', ', ')) : tr('无干涉', 'No interference')">
            #{{ t.frame }} {{ t.interferences?.length ? `×${t.interferences.length}` : '✓' }}
          </span>
        </div>
      </div>
    </template>
    <div v-else-if="!loading" class="st-empty">{{ tr('尚无运动仿真记录，点击「生成运动仿真 GIF」开始', 'No motion simulation yet. Click "Generate motion GIF" to start.') }}</div>
  </div>
</template>
