<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, ApiError, fmtNum, fmtTime, getToken, type PublicShareInfo } from '../api'
import { THEMES, applyTheme, cycleTheme, themeState } from '../themes'
import { tr } from '../i18n'
import { toast } from '../toast'
import Icon from '../components/Icon.vue'
import StlViewer from '../components/StlViewer.vue'

const route = useRoute()
const router = useRouter()

const loading = ref(true)
const data = ref<PublicShareInfo | null>(null)
const state = ref<'' | 'gone' | 'expired' | 'error'>('')
const errMsg = ref('')
const svgOpen = ref<{ title: string; url: string; downloadName: string } | null>(null)

const token = computed(() => String(route.params.token || ''))
const logged = computed(() => !!getToken())
const themeName = computed(() => { const t = THEMES.find((x) => x.key === themeState.key); return t ? tr(t.name, t.nameEn) : '' })

const bbox = computed<number[]>(() => {
  const b = data.value?.meta?.bbox
  return Array.isArray(b) && b.length >= 3 ? b : []
})

const specFeatures = computed<Array<Record<string, unknown>>>(() => {
  const f = data.value?.spec?.features
  return Array.isArray(f) ? f : []
})

const downloads = computed(() => data.value?.downloads || [])

// iOS AR Quick Look 需要 <a rel="ar"> 内嵌 <img>，这里用内联 SVG 作为徽标
const arPoster = computed(() => 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(
  '<svg xmlns="http://www.w3.org/2000/svg" width="184" height="36" viewBox="0 0 184 36">'
  + '<rect x="0.5" y="0.5" width="183" height="35" rx="10" fill="#1d4ed8" stroke="#93c5fd"/>'
  + '<path d="M16 11l8-4.5 8 4.5v9l-8 4.5-8-4.5z" fill="none" stroke="#fff" stroke-width="1.8" stroke-linejoin="round"/>'
  + '<path d="M16 11l8 4.5 8-4.5M24 15.5v9" fill="none" stroke="#fff" stroke-width="1.8" stroke-linejoin="round"/>'
  + `<text x="40" y="22.5" font-family="-apple-system,Segoe UI,Microsoft YaHei,sans-serif" font-size="13" font-weight="600" fill="#fff">${tr('AR 查看（USDZ）', 'View in AR (USDZ)')}</text>`
  + '</svg>',
))

async function load() {
  loading.value = true
  data.value = null
  state.value = ''
  errMsg.value = ''
  if (!token.value) {
    state.value = 'gone'
    loading.value = false
    return
  }
  try {
    // 公开接口：即使本地残留过期 Token 也不触发登出逻辑
    const r = await api.get<PublicShareInfo>(`/api/public/share/${encodeURIComponent(token.value)}`, { raw: true })
    data.value = r
  } catch (e: any) {
    if (e instanceof ApiError) {
      if (e.status === 410) state.value = 'expired'
      else if (e.status === 404) state.value = 'gone'
      else state.value = 'error'
      errMsg.value = e.message
    } else {
      state.value = 'error'
      errMsg.value = tr('网络错误：无法连接服务器', 'Network error: unable to reach the server')
    }
  } finally {
    loading.value = false
  }
}

function openSvg(title: string, url: string, downloadName: string) {
  svgOpen.value = { title, url, downloadName }
}

function onCycleTheme() {
  cycleTheme()
  const t = THEMES.find((x) => x.key === themeState.key)
  toast(tr(`已切换主题：${t?.name || ''}`, `Theme switched: ${t?.nameEn || ''}`), 'info', 1600)
}

function goApp() {
  router.push(logged.value ? '/' : '/login')
}

function copyLink() {
  const url = location.href
  if (navigator.clipboard && window.isSecureContext) {
    navigator.clipboard.writeText(url).then(() => toast(tr('链接已复制', 'Link copied'), 'ok')).catch(() => toast(tr('复制失败', 'Copy failed'), 'error'))
  }
}

function toggleFull() {
  if (document.fullscreenElement) document.exitFullscreen?.().catch(() => {})
  else document.documentElement.requestFullscreen?.().catch(() => {})
}

function fmtVal(v: unknown): string {
  if (v === null || v === undefined) return ''
  if (typeof v === 'number') return fmtNum(v, 2)
  if (typeof v === 'boolean') return v ? tr('是', 'Yes') : tr('否', 'No')
  if (typeof v === 'string') return v
  return JSON.stringify(v)
}

watch(() => route.params.token, (n, o) => {
  if (n && n !== o) load()
})
onMounted(load)
</script>

<template>
  <div class="page share-page">
    <header class="s-head">
      <div class="brand">
        <span class="logo"><Icon name="cube" :size="19" /></span>
        <span class="name">Owl-cad</span>
        <span class="badge badge-brand s-tag"><Icon name="share" :size="12" />{{ tr('只读分享', 'Read-only Share') }}</span>
      </div>
      <div class="grow"></div>
      <button class="btn btn-sm btn-ghost" :title="tr('切换主题', 'Switch theme')" @click="onCycleTheme">
        <Icon name="palette" :size="15" /><span class="hide-xs">{{ themeName }}</span>
      </button>
      <button class="btn btn-sm btn-primary" @click="goApp">
        <Icon :name="logged ? 'home' : 'user'" :size="15" /><span>{{ logged ? tr('进入工作台', 'Open Workspace') : tr('登录 Owl-cad', 'Sign in to Owl-cad') }}</span>
      </button>
    </header>

    <main class="s-main">
      <div v-if="loading" class="s-state"><Icon name="refresh" :size="28" class="spin" /><span>{{ tr('正在加载分享内容…', 'Loading shared content…') }}</span></div>

      <div v-else-if="state || !data" class="s-state card s-card">
        <div class="s-state-ic" :class="state">
          <Icon :name="state === 'expired' ? 'clock' : state === 'gone' ? 'link' : 'warn'" :size="30" />
        </div>
        <h2>{{ state === 'expired' ? tr('分享链接已过期', 'Share link expired') : state === 'gone' ? tr('链接不存在或已撤销', 'Link not found or revoked') : tr('无法加载分享内容', 'Unable to load shared content') }}</h2>
        <p class="dim">{{ state === 'expired' ? tr('该分享链接已超过有效期，请联系分享者重新生成。', 'This share link has expired. Please ask the sharer to generate a new one.') : state === 'gone' ? tr('该分享可能已被撤销，或链接地址有误。', 'This share may have been revoked, or the link is incorrect.') : (errMsg || tr('请稍后重试', 'Please try again later')) }}</p>
        <button class="btn btn-primary" @click="goApp"><Icon name="home" :size="15" />{{ tr('前往 Owl-cad', 'Go to Owl-cad') }}</button>
      </div>

      <template v-else>
        <section class="s-viewer card glow-frame">
          <StlViewer v-if="data.stl_url" :url="data.stl_url" :loading="false" />
          <div v-else class="s-nostl">
            <Icon name="cube" :size="34" />
            <b>{{ tr('该版本暂无可在线预览的 3D 模型', 'No 3D model available for online preview in this version') }}</b>
            <span class="dim">{{ tr('可下载文件列表中的模型文件在本地查看', 'Download the model file from the list to view it locally') }}</span>
          </div>
          <button class="s-expand btn btn-sm" :title="tr('全屏查看', 'Fullscreen')" @click="toggleFull"><Icon name="fullscreen" :size="15" /></button>
        </section>

        <aside class="s-info card">
          <div class="s-title-row">
            <span class="cat-ic" :style="{ background: (data.category_color || '#60a5fa') + '26', color: data.category_color || '#60a5fa', border: '1px solid ' + (data.category_color || '#60a5fa') + '44' }">
              <Icon :name="data.category_icon || 'cube'" :size="19" />
            </span>
            <div class="grow" style="min-width: 0">
              <h1 class="s-title">{{ data.title || data.project_name }}</h1>
              <div class="s-sub">
                <span class="badge" :style="{ color: data.category_color || '#60a5fa', borderColor: (data.category_color || '#60a5fa') + '55', background: (data.category_color || '#60a5fa') + '12' }">{{ data.category_name || data.category }}</span>
                <span class="badge badge-brand">v{{ data.version }}</span>
                <span class="dim">{{ data.project_name }}</span>
              </div>
            </div>
          </div>

          <p v-if="data.note" class="s-note"><Icon name="info" :size="13" />{{ data.note }}</p>
          <p v-if="data.description" class="s-desc">{{ data.description }}</p>

          <div class="s-kpis">
            <div class="kpi">
              <span>{{ tr('外形尺寸', 'Overall Size') }}</span>
              <b class="mono tnum">{{ bbox.length ? `${fmtNum(bbox[0])} × ${fmtNum(bbox[1])} × ${fmtNum(bbox[2])} mm` : '—' }}</b>
            </div>
            <div class="kpi">
              <span>{{ tr('体积', 'Volume') }}</span>
              <b class="mono tnum">{{ data.meta?.volume ? fmtNum(data.meta.volume / 1000, 2) + ' cm³' : '—' }}</b>
            </div>
            <div class="kpi">
              <span>{{ tr('实体数', 'Solids') }}</span>
              <b class="mono tnum">{{ data.meta?.solids ?? '—' }}</b>
            </div>
            <div class="kpi">
              <span>{{ tr('几何检查', 'Geometry Check') }}</span>
              <b>
                <span v-if="data.meta?.valid === false" class="badge badge-err">{{ tr('几何无效', 'Invalid geometry') }}</span>
                <span v-else-if="data.meta?.watertight === false" class="badge badge-warn">{{ tr('非水密', 'Not watertight') }}</span>
                <span v-else class="badge badge-ok">{{ tr('几何有效 · 水密', 'Valid · Watertight') }}</span>
              </b>
            </div>
          </div>

          <div class="s-sec">
            <div class="s-label"><Icon name="download" :size="14" />{{ tr('文件下载', 'Downloads') }}</div>
            <div v-if="downloads.length" class="s-dls">
              <a v-for="d in downloads" :key="d.key" class="btn btn-sm s-dl" :href="d.url" :download="`${data.project_name}-v${data.version}.${d.ext}`">
                <Icon name="file" :size="14" /><span>{{ d.label }}</span><em class="mono">.{{ d.ext }}</em>
              </a>
            </div>
            <div v-else class="dim" style="font-size: 13px">{{ tr('暂无可下载文件', 'No downloadable files') }}</div>
          </div>

          <div v-if="data.usdz_url || data.glb_url" class="s-sec">
            <div class="s-label"><Icon name="cubeview" :size="14" />{{ tr('AR / 3D 查看', 'AR / 3D Viewer') }}</div>
            <div class="s-previews">
              <a v-if="data.usdz_url" rel="ar" :href="data.usdz_url" class="s-ar" :title="tr('在 iPhone / iPad 上以增强现实查看', 'View in augmented reality on iPhone / iPad')">
                <img :src="arPoster" :alt="tr('AR 查看（USDZ）', 'View in AR (USDZ)')" />
              </a>
              <a v-if="data.glb_url" class="btn btn-sm" :href="data.glb_url" :download="`${data.project_name}-v${data.version}.glb`">
                <Icon name="download" :size="14" />{{ tr('下载 GLB（网页 / Android AR）', 'Download GLB (web / Android AR)') }}
              </a>
            </div>
            <div class="dim" style="font-size: 12px; margin-top: 6px">
              {{ tr('iOS Safari 点击左侧 AR 徽标可直接进入增强现实；Android 可下载 GLB 后用 Scene Viewer 或 AR 应用打开。', 'On iOS Safari, tap the AR badge on the left to enter AR directly; on Android, download the GLB and open it with Scene Viewer or an AR app.') }}
            </div>
          </div>

          <div v-if="data.drawing_url || data.flat_svg_url" class="s-sec">
            <div class="s-label"><Icon name="ruler" :size="14" />{{ tr('图纸预览', 'Drawing Preview') }}</div>
            <div class="s-previews">
              <button v-if="data.drawing_url" class="btn btn-sm" @click="openSvg(tr('2D 工程图', '2D Engineering Drawing'), data.drawing_url, `${data.project_name}-v${data.version}` + tr('-工程图.svg', '-drawing.svg'))">
                <Icon name="eye" :size="14" />{{ tr('2D 带尺寸标注工程图', '2D Dimensioned Drawing') }}
              </button>
              <button v-if="data.flat_svg_url" class="btn btn-sm" @click="openSvg(tr('钣金展开图', 'Sheet Metal Flat Pattern'), data.flat_svg_url, `${data.project_name}-v${data.version}` + tr('-展开图.svg', '-flat-pattern.svg'))">
                <Icon name="layers" :size="14" />{{ tr('钣金展开图', 'Sheet Metal Flat Pattern') }}
              </button>
            </div>
          </div>

          <div v-if="data.spec?.product || data.spec?.description" class="s-sec">
            <div class="s-label"><Icon name="doc" :size="14" />{{ tr('产品规格', 'Product Specs') }}</div>
            <div v-if="data.spec.product" class="s-prod">{{ data.spec.product }}</div>
            <p v-if="data.spec.description" class="s-desc" style="margin-top: 2px">{{ data.spec.description }}</p>
            <div class="s-spec-grid">
              <div v-if="data.spec.overall?.length != null" class="kpi"><span>{{ tr('方案尺寸', 'Overall Size') }}</span><b class="mono">{{ fmtNum(data.spec.overall.length) }} × {{ fmtNum(data.spec.overall.width) }} × {{ fmtNum(data.spec.overall.height) }} mm</b></div>
              <div v-if="data.spec.wall != null" class="kpi"><span>{{ tr('壁厚', 'Wall Thickness') }}</span><b class="mono">{{ fmtNum(data.spec.wall) }} mm</b></div>
              <div v-if="data.spec.material" class="kpi"><span>{{ tr('建议材质', 'Recommended Material') }}</span><b>{{ data.spec.material }}</b></div>
              <div v-if="data.spec.color" class="kpi"><span>{{ tr('外观配色', 'Color Scheme') }}</span><b>{{ data.spec.color }}</b></div>
            </div>
            <div v-if="specFeatures.length" class="s-feats">
              <div v-for="(f, i) in specFeatures" :key="i" class="s-feat">
                <b>{{ f.name || tr('特征 ' + (i + 1), 'Feature ' + (i + 1)) }}</b>
                <span v-if="f.face" class="badge">{{ f.face }}</span>
                <span v-if="f.w != null || f.h != null" class="dim mono">{{ fmtVal(f.w) }} × {{ fmtVal(f.h) }} mm</span>
              </div>
            </div>
          </div>

          <div class="s-foot">
            <span><Icon name="clock" :size="13" />{{ tr(`分享于 ${fmtTime(data.shared_at)}`, `Shared ${fmtTime(data.shared_at)}`) }}</span>
            <span><Icon name="eye" :size="13" />{{ tr(`浏览 ${data.views} 次`, `${data.views} views`) }}</span>
            <span v-if="data.expires_at" class="badge badge-warn"><Icon name="clock" :size="12" />{{ tr(`${fmtTime(data.expires_at)} 到期`, `Expires ${fmtTime(data.expires_at)}`) }}</span>
            <span v-else class="badge badge-ok">{{ tr('长期有效', 'Never expires') }}</span>
            <span v-if="data.version_created_at" class="dim">{{ tr(`版本创建于 ${fmtTime(data.version_created_at)}`, `Version created ${fmtTime(data.version_created_at)}`) }}</span>
          </div>

          <div class="s-actions">
            <button class="btn btn-sm" @click="copyLink"><Icon name="link" :size="14" />{{ tr('复制本页链接', 'Copy Page Link') }}</button>
            <button class="btn btn-sm btn-primary" @click="goApp"><Icon name="bolt" :size="14" />{{ tr('用 Owl-cad 生成我的零件', 'Generate My Part with Owl-cad') }}</button>
          </div>
        </aside>
      </template>
    </main>

    <footer class="s-footer">{{ tr('由 ', 'Generated by ') }}<b>Owl-cad</b>{{ tr(' 参数化设计平台生成 · 只读分享', ' parametric design platform · Read-only share') }}</footer>

    <teleport to="body">
      <div v-if="svgOpen" class="modal-mask svg-mask" @click.self="svgOpen = null">
        <div class="svg-card card">
          <div class="svg-head">
            <b>{{ svgOpen.title }}</b>
            <span class="dim">{{ data?.project_name }} · v{{ data?.version }}</span>
            <div class="grow"></div>
            <a class="btn btn-sm" :href="svgOpen.url" :download="svgOpen.downloadName"><Icon name="download" :size="14" />{{ tr('下载 SVG', 'Download SVG') }}</a>
            <button class="btn btn-sm btn-icon" @click="svgOpen = null"><Icon name="close" :size="16" /></button>
          </div>
          <div class="svg-body">
            <img :src="svgOpen.url" :alt="svgOpen.title" />
          </div>
        </div>
      </div>
    </teleport>
  </div>
</template>

<style scoped>
.share-page { min-height: 100vh; min-height: 100dvh; display: flex; flex-direction: column; }
.s-head { position: sticky; top: 0; z-index: 50; height: 58px; display: flex; align-items: center; gap: 8px; padding: 0 20px; background: rgba(8, 12, 24, 0.72); backdrop-filter: blur(18px) saturate(1.4); -webkit-backdrop-filter: blur(18px) saturate(1.4); border-bottom: 1px solid var(--border); }
.brand { display: flex; align-items: center; gap: 9px; }
.logo { width: 32px; height: 32px; border-radius: 9px; background: var(--grad); color: #fff; display: flex; align-items: center; justify-content: center; box-shadow: 0 1px 0 rgba(255, 255, 255, 0.3) inset, 0 6px 18px rgba(99, 102, 241, 0.5); }
.name { font-size: 17px; font-weight: 780; letter-spacing: 0.2px; background: linear-gradient(90deg, #ffffff 30%, #b9c3ff 100%); -webkit-background-clip: text; background-clip: text; color: transparent; }
.s-tag { height: 24px; font-size: 11.5px; margin-left: 4px; }
.s-main { flex: 1; width: 100%; max-width: 1360px; margin: 0 auto; padding: 18px 20px 20px; display: grid; grid-template-columns: minmax(0, 1fr) 420px; gap: 16px; align-items: start; }
.s-state { grid-column: 1 / -1; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 10px; padding: 80px 20px; color: var(--text-2); }
.s-state-ic { width: 72px; height: 72px; border-radius: 22px; display: flex; align-items: center; justify-content: center; background: rgba(148, 163, 184, 0.1); border: 1px solid var(--border-strong); color: var(--text-2); }
.s-state-ic.expired { color: #fbbf24; background: rgba(251, 191, 36, 0.12); border-color: rgba(251, 191, 36, 0.35); }
.s-state-ic.gone { color: #f87171; background: rgba(248, 113, 113, 0.12); border-color: rgba(248, 113, 113, 0.35); }
.s-state h2 { font-size: 19px; color: var(--text); }
.s-state p { max-width: 360px; text-align: center; font-size: 13.5px; line-height: 1.6; }
.s-card { max-width: 520px; margin: 40px auto; }

.s-viewer { position: relative; height: calc(100vh - 120px); min-height: 460px; overflow: hidden; background: var(--viewer-bg); border-color: rgba(148, 163, 184, 0.16); padding: 0; }
.s-nostl { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 8px; color: var(--text-3); font-size: 13px; }
.s-nostl b { color: var(--text-2); font-size: 14.5px; }
.s-expand { position: absolute; right: 12px; bottom: 12px; z-index: 9; background: rgba(10, 15, 29, 0.72); backdrop-filter: blur(12px); }

.s-info { padding: 18px; display: flex; flex-direction: column; gap: 14px; max-height: calc(100vh - 120px); overflow-y: auto; }
.s-title-row { display: flex; gap: 12px; align-items: flex-start; }
.cat-ic { width: 42px; height: 42px; border-radius: 12px; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
.s-title { font-size: 19px; font-weight: 720; line-height: 1.3; word-break: break-word; }
.s-sub { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin-top: 6px; font-size: 12.5px; }
.s-note { display: flex; align-items: flex-start; gap: 6px; font-size: 13px; color: var(--text-2); line-height: 1.55; background: rgba(148, 163, 184, 0.07); border: 1px solid var(--border); border-radius: 10px; padding: 9px 11px; white-space: pre-wrap; }
.s-note :deep(svg) { flex-shrink: 0; margin-top: 2px; }
.s-desc { font-size: 13.5px; color: var(--text-2); line-height: 1.65; white-space: pre-wrap; }
.s-kpis { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.s-spec-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-top: 8px; }
.kpi { background: rgba(148, 163, 184, 0.07); border: 1px solid var(--border); border-radius: 10px; padding: 9px 11px; display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.kpi > span { font-size: 11.5px; color: var(--text-3); }
.kpi > b { font-size: 13px; font-weight: 600; word-break: break-word; display: flex; flex-wrap: wrap; gap: 4px; }
.s-sec { display: flex; flex-direction: column; gap: 8px; }
.s-label { display: flex; align-items: center; gap: 6px; font-size: 12px; font-weight: 650; color: var(--text-3); letter-spacing: 0.02em; }
.s-dls { display: flex; flex-wrap: wrap; gap: 7px; }
.s-dl { text-decoration: none; }
.s-dl em { font-style: normal; font-size: 11px; color: var(--text-3); }
.s-previews { display: flex; flex-wrap: wrap; gap: 7px; align-items: center; }
.s-ar { display: inline-flex; border-radius: 10px; line-height: 0; text-decoration: none; }
.s-ar:hover { filter: brightness(1.1); }
.s-ar img { display: block; height: 36px; width: auto; }
.s-prod { font-size: 14.5px; font-weight: 650; }
.s-feats { display: flex; flex-direction: column; gap: 6px; margin-top: 8px; }
.s-feat { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; font-size: 12.5px; border: 1px solid var(--border); border-radius: 9px; padding: 6px 9px; }
.s-feat .badge { height: 20px; font-size: 11px; }
.s-foot { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; font-size: 12px; color: var(--text-3); border-top: 1px solid var(--border); padding-top: 12px; margin-top: 2px; }
.s-foot span { display: inline-flex; align-items: center; gap: 4px; }
.s-actions { display: flex; flex-wrap: wrap; gap: 8px; }
.s-footer { text-align: center; font-size: 12px; color: var(--text-3); padding: 14px 12px calc(18px + env(safe-area-inset-bottom)); }
.s-footer b { color: var(--text-2); }

.svg-mask { z-index: 300; }
.svg-card { width: min(1000px, 94vw); height: min(760px, 88vh); display: flex; flex-direction: column; overflow: hidden; padding: 0; }
.svg-head { display: flex; align-items: center; gap: 10px; padding: 12px 14px; border-bottom: 1px solid var(--border); flex-shrink: 0; }
.svg-body { flex: 1; min-height: 0; overflow: auto; background: #fff; display: flex; align-items: flex-start; justify-content: center; padding: 16px; }
.svg-body img { max-width: 100%; height: auto; display: block; }

@media (max-width: 1024px) {
  .s-main { grid-template-columns: 1fr; }
  .s-viewer { height: 56vh; min-height: 380px; }
  .s-info { max-height: none; }
}
@media (max-width: 720px) {
  .s-head { height: calc(52px + env(safe-area-inset-top)); padding: env(safe-area-inset-top) 10px 0; padding-left: calc(10px + env(safe-area-inset-left)); padding-right: calc(10px + env(safe-area-inset-right)); }
  .name { font-size: 15px; }
  .hide-xs { display: none; }
  .s-main { padding: 10px 10px 14px; gap: 10px; }
  .s-viewer { height: 46vh; min-height: 300px; }
  .s-info { padding: 14px; }
  .s-title { font-size: 17px; }
  .s-expand { display: none; }
}
</style>
