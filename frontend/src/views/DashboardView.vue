<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  api, ApiError, copyText, fmtNum, fmtTime, shortTime,
  type ActivityItem, type Category, type ProjectDetail, type ProjectSummary, type TokenItem, type WebhookItem,
} from '../api'
import { useAuthStore } from '../stores/auth'
import { toast } from '../toast'
import Icon from '../components/Icon.vue'
import TopBar from '../components/TopBar.vue'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const categories = ref<Category[]>([])
const projects = ref<ProjectSummary[]>([])
const loading = ref(true)
const q = ref('')

const showNew = ref(false)
const newCat = ref('plastic_enclosure')
const newName = ref('')
const newDesc = ref('')
const creating = ref(false)
const createErr = ref('')

const filtered = computed(() => {
  const s = q.value.trim().toLowerCase()
  if (!s) return projects.value
  return projects.value.filter((p) => (p.name + ' ' + p.description + ' ' + p.category_name).toLowerCase().includes(s))
})

const selectedCat = computed(() => categories.value.find((c) => c.key === newCat.value) || null)

async function load() {
  loading.value = true
  try {
    const [c, p] = await Promise.all([
      api.get<{ categories: Category[] }>('/api/categories'),
      api.get<{ projects: ProjectSummary[] }>('/api/projects'),
    ])
    categories.value = c.categories
    projects.value = p.projects
  } catch (e) {
    toast(e instanceof ApiError ? e.message : '加载失败', 'error')
  } finally {
    loading.value = false
  }
}

function openNew(cat?: string) {
  newCat.value = cat || categories.value[0]?.key || 'plastic_enclosure'
  newName.value = ''
  newDesc.value = ''
  createErr.value = ''
  showNew.value = true
}

async function create() {
  creating.value = true
  createErr.value = ''
  try {
    const p = await api.post<ProjectDetail>('/api/projects', {
      name: newName.value.trim(), category: newCat.value, description: newDesc.value.trim(),
    })
    showNew.value = false
    router.push('/p/' + p.id)
  } catch (e) {
    createErr.value = e instanceof ApiError ? e.message : '创建失败'
  } finally {
    creating.value = false
  }
}

async function remove(p: ProjectSummary) {
  if (!window.confirm(`确定删除项目「${p.name}」吗？所有版本与文件将一并删除，无法恢复。`)) return
  try {
    await api.del('/api/projects/' + p.id)
    projects.value = projects.value.filter((x) => x.id !== p.id)
    toast('项目已删除', 'ok')
  } catch (e) {
    toast(e instanceof ApiError ? e.message : '删除失败', 'error')
  }
}

function open(p: ProjectSummary) {
  router.push('/p/' + p.id)
}

// ── 导入备份 ──
const importInput = ref<HTMLInputElement | null>(null)
const importing = ref(false)
const importResult = ref<{ id: string; name: string; versions: number; errors: string[] } | null>(null)

function pickImport() {
  importInput.value?.click()
}

async function onImportFile(ev: Event) {
  const inp = ev.target as HTMLInputElement
  const file = inp.files?.[0]
  inp.value = ''
  if (!file) return
  if (file.size > 30 * 1024 * 1024) {
    toast('备份文件过大（超过 30 MB）', 'error')
    return
  }
  let data: unknown
  try {
    data = JSON.parse(await file.text())
  } catch {
    toast('文件不是有效的 JSON 备份（应为 .cadforge.json）', 'error')
    return
  }
  importing.value = true
  try {
    const r = await api.post<{ ok: boolean; project: ProjectDetail; imported_versions: number; errors: string[] }>('/api/projects/import', { filename: file.name, data })
    importResult.value = {
      id: r.project?.id || '',
      name: r.project?.name || file.name,
      versions: r.imported_versions || 0,
      errors: r.errors || [],
    }
    toast(`已导入项目「${importResult.value.name}」`, 'ok')
    await load()
  } catch (e) {
    toast(e instanceof ApiError ? e.message : '导入失败', 'error')
  } finally {
    importing.value = false
  }
}

// ── 导入外部模型（STEP / STL）──
const modelInput = ref<HTMLInputElement | null>(null)
const modelOpen = ref(false)
const modelFile = ref<File | null>(null)
const modelName = ref('')
const modelCat = ref('general')
const modelDesc = ref('')
const modelBusy = ref(false)
const modelErr = ref('')
const modelSizeMB = computed(() => (modelFile.value ? modelFile.value.size / 1024 / 1024 : 0))

function pickModel() {
  modelInput.value?.click()
}

function onModelFile(ev: Event) {
  const inp = ev.target as HTMLInputElement
  const file = inp.files?.[0]
  inp.value = ''
  if (!file) return
  const lower = file.name.toLowerCase()
  if (!/\.(step|stp|stl)$/.test(lower)) {
    toast('仅支持 .step / .stp / .stl 文件', 'error')
    return
  }
  if (file.size > 40 * 1024 * 1024) {
    toast('模型文件过大（超过 40 MB）', 'error')
    return
  }
  if (!file.size) {
    toast('文件为空', 'error')
    return
  }
  modelFile.value = file
  modelName.value = file.name.replace(/\.[^.]+$/, '').slice(0, 100)
  modelCat.value = 'general'
  modelDesc.value = ''
  modelErr.value = ''
  modelOpen.value = true
}

function readAsBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const fr = new FileReader()
    fr.onload = () => {
      const s = String(fr.result || '')
      const i = s.indexOf(',')
      resolve(i >= 0 ? s.slice(i + 1) : s)
    }
    fr.onerror = () => reject(new Error('读取文件失败'))
    fr.readAsDataURL(file)
  })
}

async function submitModelImport() {
  if (!modelFile.value || modelBusy.value) return
  modelBusy.value = true
  modelErr.value = ''
  try {
    const data_b64 = await readAsBase64(modelFile.value)
    const r = await api.post<{ ok: boolean; project: ProjectDetail }>('/api/projects/import-model', {
      filename: modelFile.value.name,
      data_b64,
      name: modelName.value.trim(),
      category: modelCat.value,
      description: modelDesc.value.trim(),
    })
    const fname = modelFile.value.name
    modelOpen.value = false
    modelFile.value = null
    toast(`已导入模型「${r.project?.name || fname}」`, 'ok')
    await load()
    if (r.project?.id) router.push('/p/' + r.project.id)
  } catch (e) {
    modelErr.value = e instanceof ApiError ? e.message : '导入模型失败'
  } finally {
    modelBusy.value = false
  }
}

// ── Webhook ──
const whOpen = ref(false)
const whLoading = ref(false)
const webhooks = ref<WebhookItem[]>([])
const whUrl = ref('')
const whEvents = ref('*')
const whSecret = ref('')
const whBusy = ref(false)
const whTesting = ref(0)

async function loadWebhooks() {
  whLoading.value = true
  try {
    const r = await api.get<{ webhooks: WebhookItem[] }>('/api/webhooks')
    webhooks.value = r.webhooks || []
  } catch (e) {
    toast(e instanceof ApiError ? e.message : '加载 Webhook 失败', 'error')
  } finally {
    whLoading.value = false
  }
}

function openWebhooks() {
  whOpen.value = true
  whUrl.value = ''
  whEvents.value = '*'
  whSecret.value = ''
  loadWebhooks()
}

async function createWebhook() {
  const url = whUrl.value.trim()
  if (!url) {
    toast('请填写 Webhook 地址', 'error')
    return
  }
  whBusy.value = true
  try {
    await api.post('/api/webhooks', { url, events: whEvents.value.trim() || '*', secret: whSecret.value.trim() })
    whUrl.value = ''
    whEvents.value = '*'
    whSecret.value = ''
    await loadWebhooks()
    toast('Webhook 已添加', 'ok')
  } catch (e) {
    toast(e instanceof ApiError ? e.message : '添加 Webhook 失败', 'error')
  } finally {
    whBusy.value = false
  }
}

async function delWebhook(w: WebhookItem) {
  if (!window.confirm(`确定删除 Webhook「${w.url}」吗？`)) return
  try {
    await api.del('/api/webhooks/' + w.id)
    await loadWebhooks()
    toast('Webhook 已删除', 'ok')
  } catch (e) {
    toast(e instanceof ApiError ? e.message : '删除失败', 'error')
  }
}

async function testWebhook(w: WebhookItem) {
  if (whTesting.value) return
  whTesting.value = w.id
  try {
    const r = await api.post<{ ok: boolean; status: number; message: string }>(`/api/webhooks/${w.id}/test`, {})
    toast(r.ok ? `测试推送成功（HTTP ${r.status}）` : `测试推送失败：${r.message || 'HTTP ' + r.status}`, r.ok ? 'ok' : 'error')
  } catch (e) {
    toast(e instanceof ApiError ? e.message : '测试失败', 'error')
  } finally {
    whTesting.value = 0
  }
}

// ── 操作日志 ──
const actOpen = ref(false)
const actLoading = ref(false)
const acts = ref<ActivityItem[]>([])
const actKind = ref('all')
const ACT_KIND_OPTIONS: Array<{ key: string; label: string }> = [
  { key: 'all', label: '全部' },
  { key: 'create', label: '新建项目' },
  { key: 'param', label: '参数调整' },
  { key: 'template', label: '模板创建' },
  { key: 'chat', label: 'AI 对话' },
  { key: 'export', label: '导出' },
  { key: 'share', label: '分享' },
  { key: 'review', label: '审图' },
  { key: 'process', label: '工艺文档' },
  { key: 'import', label: '导入' },
  { key: 'webhook', label: 'Webhook' },
  { key: 'delete', label: '删除' },
]
const ACT_META: Record<string, { label: string; icon: string; color: string }> = {
  create: { label: '新建项目', icon: 'plus', color: '#34d399' },
  param: { label: '参数调整', icon: 'sliders', color: '#818cf8' },
  template: { label: '模板创建', icon: 'template', color: '#60a5fa' },
  export: { label: '导出文件', icon: 'download', color: '#22d3ee' },
  import: { label: '导入备份', icon: 'upload', color: '#34d399' },
  share: { label: '分享', icon: 'share', color: '#a78bfa' },
  token: { label: 'API Token', icon: 'key', color: '#fbbf24' },
  review: { label: '审图报告', icon: 'target', color: '#f472b6' },
  process: { label: '工艺文档', icon: 'doc', color: '#f472b6' },
  delete: { label: '删除项目', icon: 'trash', color: '#f87171' },
  chat: { label: 'AI 对话', icon: 'chat', color: '#818cf8' },
  concept: { label: '外观方案', icon: 'image', color: '#c084fc' },
  restore: { label: '版本恢复', icon: 'reset', color: '#fbbf24' },
  run: { label: '脚本运行', icon: 'play', color: '#22d3ee' },
  webhook: { label: 'Webhook', icon: 'link', color: '#38bdf8' },
}

function actMeta(kind: string) {
  return ACT_META[kind] || { label: kind || '操作', icon: 'dot', color: '#94a3b8' }
}

async function loadActs() {
  actLoading.value = true
  try {
    const qs = new URLSearchParams()
    qs.set('limit', '150')
    if (actKind.value !== 'all') qs.set('kind', actKind.value)
    const r = await api.get<{ activities: ActivityItem[] }>('/api/activity?' + qs.toString())
    acts.value = r.activities || []
  } catch (e) {
    toast(e instanceof ApiError ? e.message : '加载操作日志失败', 'error')
  } finally {
    actLoading.value = false
  }
}

function openActs() {
  actOpen.value = true
  actKind.value = 'all'
  loadActs()
}

function setActKind(k: string) {
  actKind.value = k
  loadActs()
}

// ── API Token ──
const tokOpen = ref(false)
const tokLoading = ref(false)
const tokens = ref<TokenItem[]>([])
const tokName = ref('')
const tokBusy = ref(false)
const tokNew = ref<{ token: string; item: TokenItem } | null>(null)

async function loadTokens() {
  tokLoading.value = true
  try {
    const r = await api.get<{ tokens: TokenItem[] }>('/api/tokens')
    tokens.value = r.tokens || []
  } catch (e) {
    toast(e instanceof ApiError ? e.message : '加载 Token 失败', 'error')
  } finally {
    tokLoading.value = false
  }
}

function openTokens() {
  tokOpen.value = true
  tokNew.value = null
  tokName.value = ''
  loadTokens()
}

async function createToken() {
  const nm = tokName.value.trim() || 'API Token'
  tokBusy.value = true
  try {
    const r = await api.post<{ ok: boolean; token: string; item: TokenItem }>('/api/tokens', { name: nm })
    tokNew.value = { token: r.token, item: r.item }
    tokName.value = ''
    await loadTokens()
  } catch (e) {
    toast(e instanceof ApiError ? e.message : '创建 Token 失败', 'error')
  } finally {
    tokBusy.value = false
  }
}

async function copyTok() {
  if (!tokNew.value) return
  const ok = await copyText(tokNew.value.token)
  toast(ok ? 'Token 已复制到剪贴板' : '复制失败，请手动选择复制', ok ? 'ok' : 'error')
}

async function delToken(t: TokenItem) {
  if (!window.confirm(`确定吊销 Token「${t.name}」吗？使用它的脚本或集成将立即失效。`)) return
  try {
    await api.del('/api/tokens/' + t.id)
    if (tokNew.value?.item.id === t.id) tokNew.value = null
    await loadTokens()
    toast('Token 已吊销', 'ok')
  } catch (e) {
    toast(e instanceof ApiError ? e.message : '吊销失败', 'error')
  }
}

// 命令面板「新建项目」通过 ?new=1 跳转过来
function maybeOpenNew() {
  if (route.query.new === '1' && categories.value.length && !showNew.value) {
    openNew()
    router.replace({ path: '/', query: {} })
  }
}

watch(() => route.query.new, (v) => {
  if (v === '1') maybeOpenNew()
})

onMounted(() => {
  auth.refreshMe()
  load().then(() => maybeOpenNew())
})
</script>

<template>
  <div class="page">
    <TopBar active="projects" />
    <main class="main">
      <div class="head">
        <div>
          <h1>我的项目</h1>
          <p class="dim">共 {{ projects.length }} 个项目 · 描述需求即可让 AI 生成并持续修改 3D 模型</p>
        </div>
        <div class="row">
          <div class="search">
            <Icon name="zoom" :size="16" />
            <input v-model="q" placeholder="搜索项目…" />
          </div>
          <button class="btn" :disabled="importing" title="导入 .cadforge.json 项目备份文件" @click="pickImport">
            <Icon :name="importing ? 'refresh' : 'upload'" :size="16" :class="{ spin: importing }" /><span>{{ importing ? '导入中…' : '导入备份' }}</span>
          </button>
          <button class="btn" title="导入 STEP / STP / STL 外部模型为新项目" @click="pickModel">
            <Icon name="cube" :size="16" /><span>导入模型</span>
          </button>
          <button class="btn" title="查看最近的操作记录" @click="openActs"><Icon name="activity" :size="16" /><span>操作日志</span></button>
          <button class="btn" title="管理 API Token（用于脚本 / 自动化调用）" @click="openTokens"><Icon name="key" :size="16" /><span>API Token</span></button>
          <button class="btn" title="配置 Webhook：项目活动自动推送到外部系统" @click="openWebhooks"><Icon name="link" :size="16" /><span>Webhook</span></button>
          <button class="btn" @click="router.push('/templates')"><Icon name="template" :size="16" /><span>从模板创建</span></button>
          <button class="btn btn-primary" @click="openNew()"><Icon name="plus" :size="16" /><span>新建项目</span></button>
          <input ref="importInput" type="file" accept=".json,application/json" class="hidden-input" @change="onImportFile" />
          <input ref="modelInput" type="file" accept=".step,.stp,.stl,model/step,model/stl" class="hidden-input" @change="onModelFile" />
        </div>
      </div>

      <div v-if="loading" class="empty"><Icon name="refresh" :size="28" class="spin" />加载中…</div>
      <div v-else-if="!projects.length" class="empty card empty-card">
        <div class="empty-icon"><Icon name="box" :size="34" /></div>
        <h3>还没有项目</h3>
        <p>选择一个分类开始：塑胶外壳、钣金外壳、机械零件、支架或任意通用零件</p>
        <div class="row" style="margin-top: 8px">
          <button v-for="c in categories" :key="c.key" class="btn btn-sm" @click="openNew(c.key)">
            <span class="dot" :style="{ background: c.color }"></span>{{ c.name }}
          </button>
        </div>
      </div>
      <div v-else-if="!filtered.length" class="empty card empty-card"><p>没有匹配「{{ q }}」的项目</p></div>
      <div v-else class="grid">
        <div v-for="p in filtered" :key="p.id" class="pcard card" @click="open(p)">
          <div class="pcard-top">
            <span class="picon" :style="{ background: p.category_color + '26', color: p.category_color, border: '1px solid ' + p.category_color + '44' }"><Icon :name="p.category_icon" :size="20" /></span>
            <div class="grow">
              <div class="pname ellipsis" :title="p.name">{{ p.name }}</div>
              <div class="row" style="gap: 6px; margin-top: 2px">
                <span class="badge" :style="{ color: p.category_color, borderColor: p.category_color + '55', background: p.category_color + '12' }">{{ p.category_name }}</span>
                <span class="badge">v{{ p.current_version }}</span>
                <span v-if="p.has_flat" class="badge badge-warn">含展开图</span>
              </div>
            </div>
            <button class="btn btn-ghost btn-icon btn-sm del" title="删除项目" @click.stop="remove(p)"><Icon name="trash" :size="15" /></button>
          </div>
          <p class="pdesc">{{ p.description || '（无备注）' }}</p>
          <div class="pmeta">
            <span v-if="p.bbox && p.bbox.length === 3"><Icon name="ruler" :size="13" />{{ fmtNum(p.bbox[0]) }} × {{ fmtNum(p.bbox[1]) }} × {{ fmtNum(p.bbox[2]) }} mm</span>
            <span><Icon name="history" :size="13" />{{ shortTime(p.updated_at) }}</span>
          </div>
        </div>
      </div>
    </main>

    <teleport to="body">
      <div v-if="showNew" class="modal-mask" @click.self="showNew = false">
        <div class="modal" style="width: 760px">
          <div class="modal-head">
            <h3>新建项目</h3>
            <button class="btn btn-ghost btn-icon btn-sm" @click="showNew = false"><Icon name="close" :size="16" /></button>
          </div>
          <div class="modal-body">
            <div class="label">选择产品分类</div>
            <div class="cat-grid">
              <div v-for="c in categories" :key="c.key" class="cat card" :class="{ on: newCat === c.key }" :style="newCat === c.key ? { borderColor: c.color, boxShadow: '0 0 0 3px ' + c.color + '22' } : {}" @click="newCat = c.key">
                <div class="cat-head">
                  <span class="picon" :style="{ background: c.color + '26', color: c.color, border: '1px solid ' + c.color + '44' }"><Icon :name="c.icon" :size="19" /></span>
                  <b>{{ c.name }}</b>
                  <Icon v-if="newCat === c.key" name="check" :size="17" :style="{ color: c.color, marginLeft: 'auto' }" />
                </div>
                <p>{{ c.desc }}</p>
              </div>
            </div>
            <div class="label" style="margin-top: 16px">项目名称</div>
            <input v-model="newName" class="input" maxlength="120" :placeholder="selectedCat ? '留空则自动命名，例如：' + selectedCat.name + ' 01-01 12:00' : '项目名称'" @keyup.enter="create" />
            <div class="label" style="margin-top: 12px">备注 / 需求说明（可选，会提供给 AI 作为背景）</div>
            <textarea v-model="newDesc" class="textarea" rows="2" maxlength="4000" placeholder="例如：壁挂式温控器外壳，正面 OLED 窗 + 三个按键，右侧 USB-C 口，用 M3 自攻螺丝固定顶盖"></textarea>
            <div v-if="createErr" class="badge badge-err" style="height: auto; padding: 8px 10px; margin-top: 12px; white-space: normal">{{ createErr }}</div>
          </div>
          <div class="modal-foot">
            <div class="dim" style="flex: 1; font-size: 13px; align-self: center">创建后先按该分类的默认示例生成 v1 模型，再在对话里修改</div>
            <button class="btn" @click="showNew = false">取消</button>
            <button class="btn btn-primary" :disabled="creating" @click="create">
              <Icon v-if="creating" name="refresh" :size="16" class="spin" />{{ creating ? '正在生成示例模型…' : '创建项目' }}
            </button>
          </div>
        </div>
      </div>

      <!-- 导入结果 -->
      <div v-if="importResult" class="modal-mask" @click.self="importResult = null">
        <div class="modal" style="width: 520px">
          <div class="modal-head">
            <h3><Icon name="check" :size="17" style="color: var(--ok); margin-right: 6px" />导入完成</h3>
            <button class="btn btn-ghost btn-icon btn-sm" @click="importResult = null"><Icon name="close" :size="16" /></button>
          </div>
          <div class="modal-body">
            <div class="imp-card card">
              <div class="imp-icon"><Icon name="box" :size="22" /></div>
              <div class="grow">
                <div class="imp-name ellipsis" :title="importResult.name">{{ importResult.name }}</div>
                <div class="dim" style="font-size: 12.5px; margin-top: 3px">成功恢复 {{ importResult.versions }} 个版本（历史版本与参数已一并导入）</div>
              </div>
            </div>
            <div v-if="importResult.errors.length" class="imp-errs">
              <div class="label" style="margin-bottom: 6px"><Icon name="warn" :size="14" style="color: var(--warn); margin-right: 4px" />部分内容未能导入（{{ importResult.errors.length }} 项）</div>
              <ul>
                <li v-for="(er, i) in importResult.errors" :key="i">{{ er }}</li>
              </ul>
            </div>
          </div>
          <div class="modal-foot">
            <button class="btn" @click="importResult = null">留在列表</button>
            <button v-if="importResult.id" class="btn btn-primary" @click="router.push('/p/' + importResult.id)"><Icon name="cube" :size="16" />打开项目</button>
          </div>
        </div>
      </div>

      <!-- 操作日志 -->
      <div v-if="actOpen" class="modal-mask" @click.self="actOpen = false">
        <div class="modal" style="width: 660px">
          <div class="modal-head">
            <h3><Icon name="activity" :size="17" style="margin-right: 6px" />操作日志</h3>
            <button class="btn btn-ghost btn-icon btn-sm" @click="actOpen = false"><Icon name="close" :size="16" /></button>
          </div>
          <div class="modal-body">
            <div class="act-chips">
              <button v-for="o in ACT_KIND_OPTIONS" :key="o.key" class="chip" :class="{ on: actKind === o.key }" @click="setActKind(o.key)">{{ o.label }}</button>
            </div>
            <div v-if="actLoading" class="empty" style="padding: 36px 0"><Icon name="refresh" :size="22" class="spin" />加载中…</div>
            <div v-else-if="!acts.length" class="empty" style="padding: 36px 0"><Icon name="activity" :size="26" />暂无相关操作记录</div>
            <div v-else class="act-list">
              <div v-for="a in acts" :key="a.id" class="act-item">
                <span class="act-ic" :style="{ color: actMeta(a.kind).color, background: actMeta(a.kind).color + '1c', border: '1px solid ' + actMeta(a.kind).color + '3a' }"><Icon :name="actMeta(a.kind).icon" :size="15" /></span>
                <div class="grow act-body">
                  <div class="act-text">{{ a.text || actMeta(a.kind).label }}</div>
                  <div class="act-sub">
                    <span class="act-kind" :style="{ color: actMeta(a.kind).color }">{{ actMeta(a.kind).label }}</span>
                    <button v-if="a.project_id && a.project_name" class="act-proj" @click="actOpen = false; router.push('/p/' + a.project_id)"><Icon name="box" :size="12" />{{ a.project_name }}</button>
                    <span class="act-time"><Icon name="clock" :size="12" />{{ fmtTime(a.created_at) }}</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
          <div class="modal-foot">
            <div class="dim" style="flex: 1; font-size: 12.5px; align-self: center">显示最近 {{ acts.length }} 条记录</div>
            <button class="btn" :disabled="actLoading" @click="loadActs"><Icon name="refresh" :size="15" :class="{ spin: actLoading }" />刷新</button>
            <button class="btn btn-primary" @click="actOpen = false">关闭</button>
          </div>
        </div>
      </div>

      <!-- API Token -->
      <div v-if="tokOpen" class="modal-mask" @click.self="tokOpen = false">
        <div class="modal" style="width: 600px">
          <div class="modal-head">
            <h3><Icon name="key" :size="17" style="margin-right: 6px" />API Token</h3>
            <button class="btn btn-ghost btn-icon btn-sm" @click="tokOpen = false"><Icon name="close" :size="16" /></button>
          </div>
          <div class="modal-body">
            <p class="tok-hint">用于脚本 / 自动化 / CI 调用开放接口。请求时在请求头携带 <code>Authorization: Bearer &lt;token&gt;</code>（与登录态等效，请妥善保管）。</p>
            <div class="tok-form">
              <input v-model="tokName" class="input" maxlength="60" placeholder="Token 名称（可选），例如：CI 构建脚本" @keyup.enter="createToken" />
              <button class="btn btn-primary" :disabled="tokBusy" @click="createToken">
                <Icon :name="tokBusy ? 'refresh' : 'plus'" :size="16" :class="{ spin: tokBusy }" />生成 Token
              </button>
            </div>
            <div v-if="tokNew" class="tok-new">
              <div class="tok-new-head"><Icon name="warn" :size="14" /><span>请立即复制保存，明文仅显示这一次，关闭后无法再次查看</span></div>
              <div class="tok-new-row">
                <code class="tok-plain">{{ tokNew.token }}</code>
                <button class="btn btn-sm" @click="copyTok"><Icon name="copy" :size="14" />复制</button>
              </div>
            </div>
            <div class="label" style="margin-top: 16px">已有 Token</div>
            <div v-if="tokLoading" class="empty" style="padding: 28px 0"><Icon name="refresh" :size="22" class="spin" />加载中…</div>
            <div v-else-if="!tokens.length" class="empty" style="padding: 28px 0"><Icon name="key" :size="24" />还没有创建任何 Token</div>
            <div v-else class="tok-list">
              <div v-for="t in tokens" :key="t.id" class="tok-item">
                <div class="grow">
                  <div class="tok-name"><Icon name="key" :size="14" />{{ t.name }}<code class="tok-prefix">{{ t.prefix }}…</code></div>
                  <div class="tok-meta">
                    <span><Icon name="clock" :size="12" />创建于 {{ fmtTime(t.created_at) }}</span>
                    <span><Icon name="activity" :size="12" />上次使用：{{ t.last_used ? fmtTime(t.last_used) : '从未' }}</span>
                  </div>
                </div>
                <button class="btn btn-sm btn-ghost tok-del" title="吊销此 Token" @click="delToken(t)"><Icon name="trash" :size="14" />吊销</button>
              </div>
            </div>
          </div>
          <div class="modal-foot">
            <button class="btn btn-primary" @click="tokOpen = false">完成</button>
          </div>
        </div>
      </div>

      <!-- 导入 STEP / STL 模型 -->
      <div v-if="modelOpen" class="modal-mask" @click.self="!modelBusy && (modelOpen = false)">
        <div class="modal" style="width: 520px">
          <div class="modal-head">
            <h3><Icon name="cube" :size="17" style="margin-right: 6px" />导入外部模型</h3>
            <button class="btn btn-ghost btn-icon btn-sm" :disabled="modelBusy" @click="modelOpen = false"><Icon name="close" :size="16" /></button>
          </div>
          <div class="modal-body" style="display: flex; flex-direction: column; gap: 12px">
            <div class="imp-card card">
              <div class="imp-icon"><Icon name="file" :size="22" /></div>
              <div class="grow">
                <div class="imp-name ellipsis" :title="modelFile?.name">{{ modelFile?.name }}</div>
                <div class="dim" style="font-size: 12.5px; margin-top: 3px">{{ modelSizeMB.toFixed(2) }} MB · {{ /\.stl$/i.test(modelFile?.name || '') ? 'STL 网格模型（仅预览与导出，无参数化脚本）' : 'STEP 实体模型（可测量、导出与剖分）' }}</div>
              </div>
            </div>
            <label class="field">
              <span class="label" style="margin-bottom: 0">项目名称</span>
              <input v-model="modelName" class="input" maxlength="120" placeholder="导入后的项目名称" />
            </label>
            <div>
              <div class="label">分类</div>
              <div class="cat-grid">
                <div v-for="c in categories" :key="c.key" class="cat card" :class="{ on: modelCat === c.key }" :style="modelCat === c.key ? { borderColor: c.color, boxShadow: '0 0 0 2px ' + c.color + '33' } : {}" @click="modelCat = c.key">
                  <div class="cat-head">
                    <span class="picon" :style="{ background: c.color + '26', color: c.color, border: '1px solid ' + c.color + '44' }"><Icon :name="c.icon" :size="16" /></span>
                    <b style="font-size: 13px">{{ c.name }}</b>
                  </div>
                </div>
              </div>
            </div>
            <label class="field">
              <span class="label" style="margin-bottom: 0">备注（可选）</span>
              <textarea v-model="modelDesc" class="textarea" rows="2" maxlength="2000" placeholder="来源、材料、用途等说明" />
            </label>
            <p class="tok-hint" style="margin: 0">
              <Icon name="info" :size="13" /> 导入后生成 v1 版本：STEP 支持在线查看、测量、STL 导出与报价；STL 仅支持查看、重新切片与导出。导入的模型不支持参数重建 / AI 改码。
            </p>
            <div v-if="modelErr" class="badge badge-err" style="height: auto; padding: 8px 10px; white-space: normal">{{ modelErr }}</div>
          </div>
          <div class="modal-foot">
            <button class="btn" :disabled="modelBusy" @click="modelOpen = false">取消</button>
            <button class="btn btn-primary" :disabled="modelBusy" @click="submitModelImport">
              <Icon :name="modelBusy ? 'refresh' : 'upload'" :size="16" :class="{ spin: modelBusy }" />{{ modelBusy ? '正在导入解析…' : '导入为新项目' }}
            </button>
          </div>
        </div>
      </div>

      <!-- Webhook -->
      <div v-if="whOpen" class="modal-mask" @click.self="whOpen = false">
        <div class="modal" style="width: 640px">
          <div class="modal-head">
            <h3><Icon name="link" :size="17" style="margin-right: 6px" />Webhook</h3>
            <button class="btn btn-ghost btn-icon btn-sm" @click="whOpen = false"><Icon name="close" :size="16" /></button>
          </div>
          <div class="modal-body">
            <p class="tok-hint">
              项目活动（新建、参数调整、导出、分享、审图、导入等）发生时，以 HTTP POST 推送 JSON 到你的地址。事件填 <code>*</code> 表示全部，或用逗号分隔指定类型（如 <code>create,param,export</code>）。配置密钥后，请求头会带 <code>X-OwlCAD-Signature: sha256=&lt;HMAC-SHA256(请求体)&gt;</code>。
            </p>
            <div class="wh-form">
              <input v-model="whUrl" class="input" maxlength="500" placeholder="https://example.com/hooks/owlcad" @keyup.enter="createWebhook" />
              <input v-model="whEvents" class="input" maxlength="300" placeholder="事件：* 或 create,param,export" />
              <input v-model="whSecret" class="input" maxlength="120" type="password" placeholder="签名密钥（可选）" autocomplete="new-password" />
              <button class="btn btn-primary" :disabled="whBusy" @click="createWebhook">
                <Icon :name="whBusy ? 'refresh' : 'plus'" :size="16" :class="{ spin: whBusy }" />添加
              </button>
            </div>
            <div class="label" style="margin-top: 16px">已配置的 Webhook</div>
            <div v-if="whLoading" class="empty" style="padding: 28px 0"><Icon name="refresh" :size="22" class="spin" />加载中…</div>
            <div v-else-if="!webhooks.length" class="empty" style="padding: 28px 0"><Icon name="link" :size="24" />还没有配置任何 Webhook</div>
            <div v-else class="tok-list">
              <div v-for="w in webhooks" :key="w.id" class="tok-item">
                <div class="grow" style="min-width: 0">
                  <div class="tok-name"><Icon name="link" :size="14" /><span class="ellipsis" :title="w.url">{{ w.url }}</span></div>
                  <div class="tok-meta">
                    <span><Icon name="activity" :size="12" />事件：{{ w.events || '*' }}</span>
                    <span><Icon name="lock" :size="12" />{{ w.secret_set ? '已配置签名密钥' : '无签名' }}</span>
                    <span><Icon name="clock" :size="12" />{{ fmtTime(w.created_at) }}</span>
                  </div>
                </div>
                <button class="btn btn-sm" :disabled="whTesting === w.id" title="发送一条测试事件" @click="testWebhook(w)">
                  <Icon :name="whTesting === w.id ? 'refresh' : 'send'" :size="14" :class="{ spin: whTesting === w.id }" />测试
                </button>
                <button class="btn btn-sm btn-ghost tok-del" title="删除此 Webhook" @click="delWebhook(w)"><Icon name="trash" :size="14" />删除</button>
              </div>
            </div>
          </div>
          <div class="modal-foot">
            <button class="btn btn-primary" @click="whOpen = false">完成</button>
          </div>
        </div>
      </div>
    </teleport>
  </div>
</template>

<style scoped>
.page { min-height: 100%; }
.main { max-width: 1240px; margin: 0 auto; padding: 28px 24px 60px; }
.head { display: flex; align-items: flex-end; justify-content: space-between; gap: 16px; margin-bottom: 22px; flex-wrap: wrap; }
.head h1 { font-size: 26px; font-weight: 760; letter-spacing: 0.01em; }
.head p { margin-top: 5px; font-size: 13.5px; }
.search { display: flex; align-items: center; gap: 7px; height: 38px; padding: 0 12px; border: 1px solid var(--border-strong); border-radius: 11px; background: rgba(6, 10, 20, 0.55); color: var(--text-3); width: 220px; transition: border-color 0.15s, box-shadow 0.15s; }
.search input { border: 0; outline: 0; background: transparent; width: 100%; color: var(--text); }
.search:focus-within { border-color: var(--brand-line); box-shadow: 0 0 0 3px rgba(109, 124, 255, 0.22); }
.empty-card { padding: 56px 24px; }
.empty-icon { width: 72px; height: 72px; border-radius: 22px; background: var(--grad); color: #fff; display: flex; align-items: center; justify-content: center; box-shadow: var(--glow), 0 1px 0 rgba(255, 255, 255, 0.25) inset; }
.empty-card h3 { color: var(--text); font-size: 17px; }
.dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(330px, 1fr)); gap: 16px; }
.pcard { padding: 18px; cursor: pointer; transition: box-shadow 0.18s, transform 0.18s, border-color 0.18s; display: flex; flex-direction: column; gap: 12px; position: relative; overflow: hidden; }
.pcard::before { content: ''; position: absolute; left: 0; right: 0; top: 0; height: 1px; background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.18), transparent); opacity: 0; transition: opacity 0.18s; }
.pcard:hover { box-shadow: 0 18px 44px rgba(0, 0, 0, 0.5), 0 0 0 1px rgba(129, 140, 248, 0.25); transform: translateY(-3px); border-color: rgba(129, 140, 248, 0.55); }
.pcard:hover::before { opacity: 1; }
.pcard-top { display: flex; gap: 12px; align-items: flex-start; }
.picon { width: 42px; height: 42px; border-radius: 12px; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
.pname { font-size: 16px; font-weight: 650; }
.pdesc { color: var(--text-2); font-size: 13.5px; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; min-height: 40px; }
.pmeta { display: flex; align-items: center; gap: 16px; font-size: 12.5px; color: var(--text-3); border-top: 1px solid var(--border); padding-top: 10px; }
.pmeta span { display: inline-flex; align-items: center; gap: 4px; }
.del { color: var(--text-3); opacity: 0.6; }
.pcard:hover .del { opacity: 1; }
.del:hover { color: #fca5a5 !important; background: rgba(239, 68, 68, 0.16) !important; }
.label { font-size: 13px; font-weight: 600; color: var(--text-2); margin-bottom: 8px; }
.cat-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(210px, 1fr)); gap: 10px; }
.cat { padding: 12px; cursor: pointer; box-shadow: none; background: rgba(148, 163, 184, 0.05); border-color: var(--border); transition: border-color 0.15s, box-shadow 0.15s, background 0.15s; }
.cat:hover { border-color: var(--border-strong); background: rgba(148, 163, 184, 0.09); }
.cat.on { background: linear-gradient(180deg, rgba(148, 163, 184, 0.12), rgba(148, 163, 184, 0.04)); }
.cat-head { display: flex; align-items: center; gap: 8px; margin-bottom: 6px; }
.cat-head .picon { width: 32px; height: 32px; border-radius: 9px; }
.cat p { font-size: 12.5px; color: var(--text-2); line-height: 1.45; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.hidden-input { display: none; }
.spin { animation: dash-spin 0.9s linear infinite; }
@keyframes dash-spin { to { transform: rotate(360deg); } }
.imp-card { display: flex; align-items: center; gap: 12px; padding: 14px; box-shadow: none; }
.imp-icon { width: 44px; height: 44px; border-radius: 12px; background: rgba(52, 211, 153, 0.14); color: var(--ok); border: 1px solid rgba(52, 211, 153, 0.35); display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
.imp-name { font-size: 15px; font-weight: 650; }
.imp-errs { margin-top: 12px; padding: 12px 14px; border-radius: 12px; background: rgba(251, 191, 36, 0.08); border: 1px solid rgba(251, 191, 36, 0.3); }
.imp-errs ul { margin: 0; padding-left: 18px; font-size: 12.5px; color: var(--text-2); display: flex; flex-direction: column; gap: 3px; max-height: 160px; overflow: auto; }
.act-chips { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 14px; }
.act-chips .chip { height: 28px; padding: 0 11px; border-radius: 999px; border: 1px solid var(--border); background: rgba(148, 163, 184, 0.06); color: var(--text-2); font-size: 12.5px; cursor: pointer; transition: all 0.15s; }
.act-chips .chip:hover { border-color: var(--border-strong); color: var(--text); }
.act-chips .chip.on { background: var(--brand-soft, rgba(109, 124, 255, 0.16)); border-color: var(--brand-line); color: var(--text); }
.act-list { display: flex; flex-direction: column; gap: 6px; max-height: 52vh; overflow: auto; padding-right: 2px; }
.act-item { display: flex; gap: 11px; align-items: flex-start; padding: 10px 12px; border-radius: 11px; background: rgba(148, 163, 184, 0.045); border: 1px solid var(--border); transition: background 0.15s, border-color 0.15s; }
.act-item:hover { background: rgba(148, 163, 184, 0.08); border-color: var(--border-strong); }
.act-ic { width: 30px; height: 30px; border-radius: 9px; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
.act-body { min-width: 0; }
.act-text { font-size: 13.5px; color: var(--text); line-height: 1.45; word-break: break-word; }
.act-sub { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin-top: 4px; font-size: 12px; color: var(--text-3); }
.act-kind { font-weight: 600; }
.act-proj { display: inline-flex; align-items: center; gap: 3px; border: 0; background: transparent; padding: 0; font-size: 12px; color: var(--brand, #818cf8); cursor: pointer; }
.act-proj:hover { text-decoration: underline; }
.act-time { display: inline-flex; align-items: center; gap: 3px; }
.tok-hint { font-size: 13px; color: var(--text-2); line-height: 1.6; margin-bottom: 12px; }
.tok-hint code { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 12px; padding: 1px 5px; border-radius: 5px; background: rgba(148, 163, 184, 0.14); color: var(--text); }
.tok-form { display: flex; gap: 8px; }
.tok-form .input { flex: 1; }
.tok-new { margin-top: 12px; padding: 12px; border-radius: 12px; background: rgba(52, 211, 153, 0.08); border: 1px solid rgba(52, 211, 153, 0.35); }
.tok-new-head { display: flex; align-items: center; gap: 6px; font-size: 12.5px; color: #6ee7b7; margin-bottom: 8px; }
.tok-new-row { display: flex; align-items: center; gap: 8px; }
.tok-plain { flex: 1; min-width: 0; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 12.5px; padding: 8px 10px; border-radius: 9px; background: rgba(6, 10, 20, 0.65); border: 1px solid var(--border-strong); color: var(--text); overflow-x: auto; white-space: nowrap; user-select: all; }
.tok-list { display: flex; flex-direction: column; gap: 6px; max-height: 36vh; overflow: auto; }
.tok-item { display: flex; align-items: center; gap: 10px; padding: 10px 12px; border-radius: 11px; background: rgba(148, 163, 184, 0.045); border: 1px solid var(--border); }
.tok-name { display: flex; align-items: center; gap: 6px; font-size: 13.5px; font-weight: 600; color: var(--text); }
.tok-prefix { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 11.5px; font-weight: 400; color: var(--text-3); padding: 1px 5px; border-radius: 5px; background: rgba(148, 163, 184, 0.12); }
.tok-meta { display: flex; flex-wrap: wrap; gap: 12px; margin-top: 4px; font-size: 12px; color: var(--text-3); }
.tok-meta span { display: inline-flex; align-items: center; gap: 3px; }
.tok-del { color: #fca5a5; }
.tok-del:hover { background: rgba(239, 68, 68, 0.16) !important; }
.wh-form { display: grid; grid-template-columns: 1fr 150px; gap: 8px; }
.wh-form .input:first-child { grid-column: 1 / -1; }
.wh-form .input[type='password'] { grid-column: 1 / 2; }
.wh-form .btn { grid-column: 2 / 3; justify-content: center; }
.tok-item .btn { flex-shrink: 0; }

@media (max-width: 720px) {
  .main {
    padding: 16px 12px 48px;
    padding-left: calc(12px + env(safe-area-inset-left));
    padding-right: calc(12px + env(safe-area-inset-right));
    padding-bottom: calc(48px + env(safe-area-inset-bottom));
  }
  .head { align-items: stretch; gap: 12px; margin-bottom: 16px; }
  .head h1 { font-size: 21px; }
  .head p { font-size: 13px; }
  .head .row { flex: 1 1 100%; flex-wrap: wrap; }
  .search { flex: 1 1 100%; width: auto; height: 44px; padding: 0 12px; }
  .search input { font-size: 16px; }
  .head .row { gap: 8px; }
  .head .row .btn { flex: 1 1 calc(50% - 4px); font-size: 13.5px; padding: 0 8px; }
  .tok-form { flex-wrap: wrap; }
  .tok-form .btn { flex: 1 1 100%; }
  .wh-form { grid-template-columns: 1fr; }
  .wh-form .input:first-child, .wh-form .input[type='password'], .wh-form .btn { grid-column: 1 / -1; }
  .tok-item { flex-wrap: wrap; }
  .grid { grid-template-columns: 1fr; gap: 12px; }
  .pcard { padding: 14px; }
  .pcard:hover { transform: none; box-shadow: var(--shadow); border-color: var(--border); }
  .del { opacity: 1; }
  .empty-card { padding: 40px 16px; }
  .empty-card .row { flex-wrap: wrap; justify-content: center; }
}
@media (max-width: 640px) {
  .cat-grid { grid-template-columns: 1fr; }
  .modal-foot .dim { flex: 1 1 100% !important; font-size: 12.5px !important; }
}
@media (hover: none) {
  .del { opacity: 1; }
}
</style>
