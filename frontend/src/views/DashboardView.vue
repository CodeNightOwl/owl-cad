<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  api, ApiError, copyText, fmtNum, fmtTime, shortTime,
  type ActivityItem, type Category, type ProjectDetail, type ProjectSummary, type TokenItem, type WebhookItem,
} from '../api'
import { tr } from '../i18n'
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
    toast(e instanceof ApiError ? e.message : tr('加载失败', 'Failed to load'), 'error')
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
    createErr.value = e instanceof ApiError ? e.message : tr('创建失败', 'Failed to create')
  } finally {
    creating.value = false
  }
}

async function remove(p: ProjectSummary) {
  if (!window.confirm(tr(`确定删除项目「${p.name}」吗？所有版本与文件将一并删除，无法恢复。`, `Delete project "${p.name}"? All versions and files will be permanently removed.`))) return
  try {
    await api.del('/api/projects/' + p.id)
    projects.value = projects.value.filter((x) => x.id !== p.id)
    toast(tr('项目已删除', 'Project deleted'), 'ok')
  } catch (e) {
    toast(e instanceof ApiError ? e.message : tr('删除失败', 'Failed to delete'), 'error')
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
    toast(tr('备份文件过大（超过 30 MB）', 'Backup file too large (over 30 MB)'), 'error')
    return
  }
  let data: unknown
  try {
    data = JSON.parse(await file.text())
  } catch {
    toast(tr('文件不是有效的 JSON 备份（应为 .cadforge.json）', 'Not a valid JSON backup (expected .cadforge.json)'), 'error')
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
    toast(tr(`已导入项目「${importResult.value.name}」`, `Imported project "${importResult.value.name}"`), 'ok')
    await load()
  } catch (e) {
    toast(e instanceof ApiError ? e.message : tr('导入失败', 'Import failed'), 'error')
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
    toast(tr('仅支持 .step / .stp / .stl 文件', 'Only .step / .stp / .stl files are supported'), 'error')
    return
  }
  if (file.size > 40 * 1024 * 1024) {
    toast(tr('模型文件过大（超过 40 MB）', 'Model file too large (over 40 MB)'), 'error')
    return
  }
  if (!file.size) {
    toast(tr('文件为空', 'File is empty'), 'error')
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
    fr.onerror = () => reject(new Error(tr('读取文件失败', 'Failed to read file')))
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
    toast(tr(`已导入模型「${r.project?.name || fname}」`, `Imported model "${r.project?.name || fname}"`), 'ok')
    await load()
    if (r.project?.id) router.push('/p/' + r.project.id)
  } catch (e) {
    modelErr.value = e instanceof ApiError ? e.message : tr('导入模型失败', 'Failed to import model')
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

// 功能详细说明弹窗（API Token / Webhook）
const helpDoc = ref<'token' | 'webhook' | null>(null)
const apiOrigin = typeof window !== 'undefined' ? window.location.origin : 'https://your-host'

async function loadWebhooks() {
  whLoading.value = true
  try {
    const r = await api.get<{ webhooks: WebhookItem[] }>('/api/webhooks')
    webhooks.value = r.webhooks || []
  } catch (e) {
    toast(e instanceof ApiError ? e.message : tr('加载 Webhook 失败', 'Failed to load webhooks'), 'error')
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
    toast(tr('请填写 Webhook 地址', 'Please enter a webhook URL'), 'error')
    return
  }
  whBusy.value = true
  try {
    await api.post('/api/webhooks', { url, events: whEvents.value.trim() || '*', secret: whSecret.value.trim() })
    whUrl.value = ''
    whEvents.value = '*'
    whSecret.value = ''
    await loadWebhooks()
    toast(tr('Webhook 已添加', 'Webhook added'), 'ok')
  } catch (e) {
    toast(e instanceof ApiError ? e.message : tr('添加 Webhook 失败', 'Failed to add webhook'), 'error')
  } finally {
    whBusy.value = false
  }
}

async function delWebhook(w: WebhookItem) {
  if (!window.confirm(tr(`确定删除 Webhook「${w.url}」吗？`, `Delete webhook "${w.url}"?`))) return
  try {
    await api.del('/api/webhooks/' + w.id)
    await loadWebhooks()
    toast(tr('Webhook 已删除', 'Webhook deleted'), 'ok')
  } catch (e) {
    toast(e instanceof ApiError ? e.message : tr('删除失败', 'Failed to delete'), 'error')
  }
}

async function testWebhook(w: WebhookItem) {
  if (whTesting.value) return
  whTesting.value = w.id
  try {
    const r = await api.post<{ ok: boolean; status: number; message: string }>(`/api/webhooks/${w.id}/test`, {})
    toast(r.ok
      ? tr(`测试推送成功（HTTP ${r.status}）`, `Test push succeeded (HTTP ${r.status})`)
      : tr(`测试推送失败：${r.message || 'HTTP ' + r.status}`, `Test push failed: ${r.message || 'HTTP ' + r.status}`), r.ok ? 'ok' : 'error')
  } catch (e) {
    toast(e instanceof ApiError ? e.message : tr('测试失败', 'Test failed'), 'error')
  } finally {
    whTesting.value = 0
  }
}

// ── 操作日志 ──
const actOpen = ref(false)
const actLoading = ref(false)
const acts = ref<ActivityItem[]>([])
const actKind = ref('all')
const ACT_KIND_OPTIONS = computed<Array<{ key: string; label: string }>>(() => [
  { key: 'all', label: tr('全部', 'All') },
  { key: 'create', label: tr('新建项目', 'New project') },
  { key: 'param', label: tr('参数调整', 'Parameter change') },
  { key: 'template', label: tr('模板创建', 'Template created') },
  { key: 'chat', label: tr('AI 对话', 'AI chat') },
  { key: 'export', label: tr('导出', 'Export') },
  { key: 'share', label: tr('分享', 'Share') },
  { key: 'review', label: tr('审图', 'Drawing review') },
  { key: 'process', label: tr('工艺文档', 'Process doc') },
  { key: 'import', label: tr('导入', 'Import') },
  { key: 'webhook', label: 'Webhook' },
  { key: 'delete', label: tr('删除', 'Delete') },
])
const ACT_META = computed<Record<string, { label: string; icon: string; color: string }>>(() => ({
  create: { label: tr('新建项目', 'New project'), icon: 'plus', color: '#34d399' },
  param: { label: tr('参数调整', 'Parameter change'), icon: 'sliders', color: '#818cf8' },
  template: { label: tr('模板创建', 'Template created'), icon: 'template', color: '#60a5fa' },
  export: { label: tr('导出文件', 'Export file'), icon: 'download', color: '#22d3ee' },
  import: { label: tr('导入备份', 'Import backup'), icon: 'upload', color: '#34d399' },
  share: { label: tr('分享', 'Share'), icon: 'share', color: '#a78bfa' },
  token: { label: 'API Token', icon: 'key', color: '#fbbf24' },
  review: { label: tr('审图报告', 'Review report'), icon: 'target', color: '#f472b6' },
  process: { label: tr('工艺文档', 'Process doc'), icon: 'doc', color: '#f472b6' },
  delete: { label: tr('删除项目', 'Delete project'), icon: 'trash', color: '#f87171' },
  chat: { label: tr('AI 对话', 'AI chat'), icon: 'chat', color: '#818cf8' },
  concept: { label: tr('外观方案', 'Concept design'), icon: 'image', color: '#c084fc' },
  restore: { label: tr('版本恢复', 'Version restore'), icon: 'reset', color: '#fbbf24' },
  run: { label: tr('脚本运行', 'Script run'), icon: 'play', color: '#22d3ee' },
  webhook: { label: 'Webhook', icon: 'link', color: '#38bdf8' },
}))

function actMeta(kind: string) {
  return ACT_META.value[kind] || { label: kind || tr('操作', 'Action'), icon: 'dot', color: '#94a3b8' }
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
    toast(e instanceof ApiError ? e.message : tr('加载操作日志失败', 'Failed to load activity log'), 'error')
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
    toast(e instanceof ApiError ? e.message : tr('加载 Token 失败', 'Failed to load tokens'), 'error')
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
    toast(e instanceof ApiError ? e.message : tr('创建 Token 失败', 'Failed to create token'), 'error')
  } finally {
    tokBusy.value = false
  }
}

async function copyTok() {
  if (!tokNew.value) return
  const ok = await copyText(tokNew.value.token)
  toast(ok ? tr('Token 已复制到剪贴板', 'Token copied to clipboard') : tr('复制失败，请手动选择复制', 'Copy failed, please select and copy manually'), ok ? 'ok' : 'error')
}

async function delToken(t: TokenItem) {
  if (!window.confirm(tr(`确定吊销 Token「${t.name}」吗？使用它的脚本或集成将立即失效。`, `Revoke token "${t.name}"? Scripts or integrations using it will stop working immediately.`))) return
  try {
    await api.del('/api/tokens/' + t.id)
    if (tokNew.value?.item.id === t.id) tokNew.value = null
    await loadTokens()
    toast(tr('Token 已吊销', 'Token revoked'), 'ok')
  } catch (e) {
    toast(e instanceof ApiError ? e.message : tr('吊销失败', 'Failed to revoke'), 'error')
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
          <h1>{{ tr('我的项目', 'My Projects') }}</h1>
          <p class="dim">{{ tr(`共 ${projects.length} 个项目 · 描述需求即可让 AI 生成并持续修改 3D 模型`, `${projects.length} projects · Describe your requirements and let AI generate and refine 3D models`) }}</p>
        </div>
        <div class="row">
          <div class="search">
            <Icon name="zoom" :size="16" />
            <input v-model="q" :placeholder="tr('搜索项目…', 'Search projects…')" />
          </div>
          <button class="btn" :disabled="importing" :title="tr('导入 .cadforge.json 项目备份文件', 'Import a .cadforge.json project backup')" @click="pickImport">
            <Icon :name="importing ? 'refresh' : 'upload'" :size="16" :class="{ spin: importing }" /><span>{{ importing ? tr('导入中…', 'Importing…') : tr('导入备份', 'Import backup') }}</span>
          </button>
          <button class="btn" :title="tr('导入 STEP / STP / STL 外部模型为新项目', 'Import an external STEP / STP / STL model as a new project')" @click="pickModel">
            <Icon name="cube" :size="16" /><span>{{ tr('导入模型', 'Import model') }}</span>
          </button>
          <button class="btn" :title="tr('查看最近的操作记录', 'View recent activity')" @click="openActs"><Icon name="activity" :size="16" /><span>{{ tr('操作日志', 'Activity Log') }}</span></button>
          <button class="btn" :title="tr('管理 API Token（用于脚本 / 自动化调用）', 'Manage API tokens (for scripts / automation)')" @click="openTokens"><Icon name="key" :size="16" /><span>API Token</span></button>
          <button class="btn" :title="tr('配置 Webhook：项目活动自动推送到外部系统', 'Configure webhooks: push project activity to external systems')" @click="openWebhooks"><Icon name="link" :size="16" /><span>Webhook</span></button>
          <button class="btn" @click="router.push('/templates')"><Icon name="template" :size="16" /><span>{{ tr('从模板创建', 'New from Template') }}</span></button>
          <button class="btn btn-primary" @click="openNew()"><Icon name="plus" :size="16" /><span>{{ tr('新建项目', 'New Project') }}</span></button>
          <input ref="importInput" type="file" accept=".json,application/json" class="hidden-input" @change="onImportFile" />
          <input ref="modelInput" type="file" accept=".step,.stp,.stl,model/step,model/stl" class="hidden-input" @change="onModelFile" />
        </div>
      </div>

      <div v-if="loading" class="empty"><Icon name="refresh" :size="28" class="spin" />{{ tr('加载中…', 'Loading…') }}</div>
      <div v-else-if="!projects.length" class="empty card empty-card">
        <div class="empty-icon"><Icon name="box" :size="34" /></div>
        <h3>{{ tr('还没有项目', 'No projects yet') }}</h3>
        <p>{{ tr('选择一个分类开始：塑胶外壳、钣金外壳、机械零件、支架或任意通用零件', 'Pick a category to get started: plastic enclosure, sheet metal enclosure, mechanical part, bracket, or any general part') }}</p>
        <div class="row" style="margin-top: 8px">
          <button v-for="c in categories" :key="c.key" class="btn btn-sm" @click="openNew(c.key)">
            <span class="dot" :style="{ background: c.color }"></span>{{ c.name }}
          </button>
        </div>
      </div>
      <div v-else-if="!filtered.length" class="empty card empty-card"><p>{{ tr(`没有匹配「${q}」的项目`, `No projects matching "${q}"`) }}</p></div>
      <div v-else class="grid">
        <div v-for="p in filtered" :key="p.id" class="pcard card" @click="open(p)">
          <div class="pcard-top">
            <span class="picon" :style="{ background: p.category_color + '26', color: p.category_color, border: '1px solid ' + p.category_color + '44' }"><Icon :name="p.category_icon" :size="20" /></span>
            <div class="grow">
              <div class="pname ellipsis" :title="p.name">{{ p.name }}</div>
              <div class="row" style="gap: 6px; margin-top: 2px">
                <span class="badge" :style="{ color: p.category_color, borderColor: p.category_color + '55', background: p.category_color + '12' }">{{ p.category_name }}</span>
                <span class="badge">v{{ p.current_version }}</span>
                <span v-if="p.has_flat" class="badge badge-warn">{{ tr('含展开图', 'Flat pattern') }}</span>
              </div>
            </div>
            <button class="btn btn-ghost btn-icon btn-sm del" :title="tr('删除项目', 'Delete project')" @click.stop="remove(p)"><Icon name="trash" :size="15" /></button>
          </div>
          <p class="pdesc">{{ p.description || tr('（无备注）', '(No notes)') }}</p>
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
            <h3>{{ tr('新建项目', 'New Project') }}</h3>
            <button class="btn btn-ghost btn-icon btn-sm" @click="showNew = false"><Icon name="close" :size="16" /></button>
          </div>
          <div class="modal-body">
            <div class="label">{{ tr('选择产品分类', 'Choose a product category') }}</div>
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
            <div class="label" style="margin-top: 16px">{{ tr('项目名称', 'Project name') }}</div>
            <input v-model="newName" class="input" maxlength="120" :placeholder="selectedCat ? tr('留空则自动命名，例如：', 'Leave blank to auto-name, e.g. ') + selectedCat.name + ' 01-01 12:00' : tr('项目名称', 'Project name')" @keyup.enter="create" />
            <div class="label" style="margin-top: 12px">{{ tr('备注 / 需求说明（可选，会提供给 AI 作为背景）', 'Notes / requirements (optional, given to AI as context)') }}</div>
            <textarea v-model="newDesc" class="textarea" rows="2" maxlength="4000" :placeholder="tr('例如：壁挂式温控器外壳，正面 OLED 窗 + 三个按键，右侧 USB-C 口，用 M3 自攻螺丝固定顶盖', 'e.g. Wall-mounted thermostat enclosure, front OLED window + 3 buttons, USB-C port on the right, top cover fixed with M3 self-tapping screws')"></textarea>
            <div v-if="createErr" class="badge badge-err" style="height: auto; padding: 8px 10px; margin-top: 12px; white-space: normal">{{ createErr }}</div>
          </div>
          <div class="modal-foot">
            <div class="dim" style="flex: 1; font-size: 13px; align-self: center">{{ tr('创建后先按该分类的默认示例生成 v1 模型，再在对话里修改', 'Creates a v1 model from the category default, then refine it in chat') }}</div>
            <button class="btn" @click="showNew = false">{{ tr('取消', 'Cancel') }}</button>
            <button class="btn btn-primary" :disabled="creating" @click="create">
              <Icon v-if="creating" name="refresh" :size="16" class="spin" />{{ creating ? tr('正在生成示例模型…', 'Generating sample model…') : tr('创建项目', 'Create Project') }}
            </button>
          </div>
        </div>
      </div>

      <!-- 导入结果 -->
      <div v-if="importResult" class="modal-mask" @click.self="importResult = null">
        <div class="modal" style="width: 520px">
          <div class="modal-head">
            <h3><Icon name="check" :size="17" style="color: var(--ok); margin-right: 6px" />{{ tr('导入完成', 'Import Complete') }}</h3>
            <button class="btn btn-ghost btn-icon btn-sm" @click="importResult = null"><Icon name="close" :size="16" /></button>
          </div>
          <div class="modal-body">
            <div class="imp-card card">
              <div class="imp-icon"><Icon name="box" :size="22" /></div>
              <div class="grow">
                <div class="imp-name ellipsis" :title="importResult.name">{{ importResult.name }}</div>
                <div class="dim" style="font-size: 12.5px; margin-top: 3px">{{ tr(`成功恢复 ${importResult.versions} 个版本（历史版本与参数已一并导入）`, `Restored ${importResult.versions} versions (version history and parameters included)`) }}</div>
              </div>
            </div>
            <div v-if="importResult.errors.length" class="imp-errs">
              <div class="label" style="margin-bottom: 6px"><Icon name="warn" :size="14" style="color: var(--warn); margin-right: 4px" />{{ tr(`部分内容未能导入（${importResult.errors.length} 项）`, `Some items could not be imported (${importResult.errors.length})`) }}</div>
              <ul>
                <li v-for="(er, i) in importResult.errors" :key="i">{{ er }}</li>
              </ul>
            </div>
          </div>
          <div class="modal-foot">
            <button class="btn" @click="importResult = null">{{ tr('留在列表', 'Back to List') }}</button>
            <button v-if="importResult.id" class="btn btn-primary" @click="router.push('/p/' + importResult.id)"><Icon name="cube" :size="16" />{{ tr('打开项目', 'Open Project') }}</button>
          </div>
        </div>
      </div>

      <!-- 操作日志 -->
      <div v-if="actOpen" class="modal-mask" @click.self="actOpen = false">
        <div class="modal" style="width: 660px">
          <div class="modal-head">
            <h3><Icon name="activity" :size="17" style="margin-right: 6px" />{{ tr('操作日志', 'Activity Log') }}</h3>
            <button class="btn btn-ghost btn-icon btn-sm" @click="actOpen = false"><Icon name="close" :size="16" /></button>
          </div>
          <div class="modal-body">
            <div class="act-chips">
              <button v-for="o in ACT_KIND_OPTIONS" :key="o.key" class="chip" :class="{ on: actKind === o.key }" @click="setActKind(o.key)">{{ o.label }}</button>
            </div>
            <div v-if="actLoading" class="empty" style="padding: 36px 0"><Icon name="refresh" :size="22" class="spin" />{{ tr('加载中…', 'Loading…') }}</div>
            <div v-else-if="!acts.length" class="empty" style="padding: 36px 0"><Icon name="activity" :size="26" />{{ tr('暂无相关操作记录', 'No matching activity') }}</div>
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
            <div class="dim" style="flex: 1; font-size: 12.5px; align-self: center">{{ tr(`显示最近 ${acts.length} 条记录`, `Showing latest ${acts.length} records`) }}</div>
            <button class="btn" :disabled="actLoading" @click="loadActs"><Icon name="refresh" :size="15" :class="{ spin: actLoading }" />{{ tr('刷新', 'Refresh') }}</button>
            <button class="btn btn-primary" @click="actOpen = false">{{ tr('关闭', 'Close') }}</button>
          </div>
        </div>
      </div>

      <!-- API Token -->
      <div v-if="tokOpen" class="modal-mask" @click.self="tokOpen = false">
        <div class="modal" style="width: 600px">
          <div class="modal-head">
            <h3><Icon name="key" :size="17" style="margin-right: 6px" />API Token<button class="help-ic" :title="tr('查看 API Token 功能详细说明', 'View detailed API Token guide')" @click="helpDoc = 'token'"><Icon name="info" :size="15" /></button></h3>
            <button class="btn btn-ghost btn-icon btn-sm" @click="tokOpen = false"><Icon name="close" :size="16" /></button>
          </div>
          <div class="modal-body">
            <p class="tok-hint">{{ tr('用于脚本 / 自动化 / CI 调用开放接口。请求时在请求头携带 ', 'For scripts / automation / CI calling the open API. Send ') }}<code>Authorization: Bearer &lt;token&gt;</code>{{ tr('（与登录态等效，请妥善保管）。', ' in the request header (equivalent to a signed-in session; keep it safe).') }}</p>
            <div class="tok-form">
              <input v-model="tokName" class="input" maxlength="60" :placeholder="tr('Token 名称（可选），例如：CI 构建脚本', 'Token name (optional), e.g. CI build script')" @keyup.enter="createToken" />
              <button class="btn btn-primary" :disabled="tokBusy" @click="createToken">
                <Icon :name="tokBusy ? 'refresh' : 'plus'" :size="16" :class="{ spin: tokBusy }" />{{ tr('生成 Token', 'Generate Token') }}
              </button>
            </div>
            <div v-if="tokNew" class="tok-new">
              <div class="tok-new-head"><Icon name="warn" :size="14" /><span>{{ tr('请立即复制保存，明文仅显示这一次，关闭后无法再次查看', 'Copy and save it now — the plaintext is shown only once and cannot be viewed again after closing') }}</span></div>
              <div class="tok-new-row">
                <code class="tok-plain">{{ tokNew.token }}</code>
                <button class="btn btn-sm" @click="copyTok"><Icon name="copy" :size="14" />{{ tr('复制', 'Copy') }}</button>
              </div>
            </div>
            <div class="label" style="margin-top: 16px">{{ tr('已有 Token', 'Existing Tokens') }}</div>
            <div v-if="tokLoading" class="empty" style="padding: 28px 0"><Icon name="refresh" :size="22" class="spin" />{{ tr('加载中…', 'Loading…') }}</div>
            <div v-else-if="!tokens.length" class="empty" style="padding: 28px 0"><Icon name="key" :size="24" />{{ tr('还没有创建任何 Token', 'No tokens created yet') }}</div>
            <div v-else class="tok-list">
              <div v-for="t in tokens" :key="t.id" class="tok-item">
                <div class="grow">
                  <div class="tok-name"><Icon name="key" :size="14" />{{ t.name }}<code class="tok-prefix">{{ t.prefix }}…</code></div>
                  <div class="tok-meta">
                    <span><Icon name="clock" :size="12" />{{ tr(`创建于 ${fmtTime(t.created_at)}`, `Created ${fmtTime(t.created_at)}`) }}</span>
                    <span><Icon name="activity" :size="12" />{{ tr('上次使用：', 'Last used: ') }}{{ t.last_used ? fmtTime(t.last_used) : tr('从未', 'Never') }}</span>
                  </div>
                </div>
                <button class="btn btn-sm btn-ghost tok-del" :title="tr('吊销此 Token', 'Revoke this token')" @click="delToken(t)"><Icon name="trash" :size="14" />{{ tr('吊销', 'Revoke') }}</button>
              </div>
            </div>
          </div>
          <div class="modal-foot">
            <button class="btn btn-primary" @click="tokOpen = false">{{ tr('完成', 'Done') }}</button>
          </div>
        </div>
      </div>

      <!-- 导入 STEP / STL 模型 -->
      <div v-if="modelOpen" class="modal-mask" @click.self="!modelBusy && (modelOpen = false)">
        <div class="modal" style="width: 520px">
          <div class="modal-head">
            <h3><Icon name="cube" :size="17" style="margin-right: 6px" />{{ tr('导入外部模型', 'Import External Model') }}</h3>
            <button class="btn btn-ghost btn-icon btn-sm" :disabled="modelBusy" @click="modelOpen = false"><Icon name="close" :size="16" /></button>
          </div>
          <div class="modal-body" style="display: flex; flex-direction: column; gap: 12px">
            <div class="imp-card card">
              <div class="imp-icon"><Icon name="file" :size="22" /></div>
              <div class="grow">
                <div class="imp-name ellipsis" :title="modelFile?.name">{{ modelFile?.name }}</div>
                <div class="dim" style="font-size: 12.5px; margin-top: 3px">{{ modelSizeMB.toFixed(2) }} MB · {{ /\.stl$/i.test(modelFile?.name || '') ? tr('STL 网格模型（仅预览与导出，无参数化脚本）', 'STL mesh (preview and export only, no parametric script)') : tr('STEP 实体模型（可测量、导出与剖分）', 'STEP solid model (measure, export and slice)') }}</div>
              </div>
            </div>
            <label class="field">
              <span class="label" style="margin-bottom: 0">{{ tr('项目名称', 'Project name') }}</span>
              <input v-model="modelName" class="input" maxlength="120" :placeholder="tr('导入后的项目名称', 'Project name after import')" />
            </label>
            <div>
              <div class="label">{{ tr('分类', 'Category') }}</div>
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
              <span class="label" style="margin-bottom: 0">{{ tr('备注（可选）', 'Notes (optional)') }}</span>
              <textarea v-model="modelDesc" class="textarea" rows="2" maxlength="2000" :placeholder="tr('来源、材料、用途等说明', 'Source, material, intended use, etc.')" />
            </label>
            <p class="tok-hint" style="margin: 0">
              <Icon name="info" :size="13" /> {{ tr('导入后生成 v1 版本：STEP 支持在线查看、测量、STL 导出与报价；STL 仅支持查看、重新切片与导出。导入的模型不支持参数重建 / AI 改码。', 'Creates a v1 version on import: STEP supports online viewing, measurement, STL export and quoting; STL supports viewing, re-slicing and export only. Imported models do not support parametric rebuild / AI code edits.') }}
            </p>
            <div v-if="modelErr" class="badge badge-err" style="height: auto; padding: 8px 10px; white-space: normal">{{ modelErr }}</div>
          </div>
          <div class="modal-foot">
            <button class="btn" :disabled="modelBusy" @click="modelOpen = false">{{ tr('取消', 'Cancel') }}</button>
            <button class="btn btn-primary" :disabled="modelBusy" @click="submitModelImport">
              <Icon :name="modelBusy ? 'refresh' : 'upload'" :size="16" :class="{ spin: modelBusy }" />{{ modelBusy ? tr('正在导入解析…', 'Importing and parsing…') : tr('导入为新项目', 'Import as New Project') }}
            </button>
          </div>
        </div>
      </div>

      <!-- Webhook -->
      <div v-if="whOpen" class="modal-mask" @click.self="whOpen = false">
        <div class="modal" style="width: 640px">
          <div class="modal-head">
            <h3><Icon name="link" :size="17" style="margin-right: 6px" />Webhook<button class="help-ic" :title="tr('查看 Webhook 功能详细说明', 'View detailed Webhook guide')" @click="helpDoc = 'webhook'"><Icon name="info" :size="15" /></button></h3>
            <button class="btn btn-ghost btn-icon btn-sm" @click="whOpen = false"><Icon name="close" :size="16" /></button>
          </div>
          <div class="modal-body">
            <p class="tok-hint">
              {{ tr('项目活动（新建、参数调整、导出、分享、审图、导入等）发生时，以 HTTP POST 推送 JSON 到你的地址。事件填 ', 'When project activity occurs (create, parameter change, export, share, review, import, etc.), JSON is pushed to your URL via HTTP POST. Use ') }}<code>*</code>{{ tr(' 表示全部，或用逗号分隔指定类型（如 ', ' for all events, or a comma-separated list of types (e.g. ') }}<code>create,param,export</code>{{ tr('）。配置密钥后，请求头会带 ', '). If a secret is set, the request includes the header ') }}<code>{{ tr('X-OwlCAD-Signature: sha256=<HMAC-SHA256(请求体)>', 'X-OwlCAD-Signature: sha256=<HMAC-SHA256(request body)>') }}</code>{{ tr('。', '.') }}
            </p>
            <div class="wh-form">
              <input v-model="whUrl" class="input" maxlength="500" placeholder="https://example.com/hooks/owlcad" @keyup.enter="createWebhook" />
              <input v-model="whEvents" class="input" maxlength="300" :placeholder="tr('事件：* 或 create,param,export', 'Events: * or create,param,export')" />
              <input v-model="whSecret" class="input" maxlength="120" type="password" :placeholder="tr('签名密钥（可选）', 'Signing secret (optional)')" autocomplete="new-password" />
              <button class="btn btn-primary" :disabled="whBusy" @click="createWebhook">
                <Icon :name="whBusy ? 'refresh' : 'plus'" :size="16" :class="{ spin: whBusy }" />{{ tr('添加', 'Add') }}
              </button>
            </div>
            <div class="label" style="margin-top: 16px">{{ tr('已配置的 Webhook', 'Configured Webhooks') }}</div>
            <div v-if="whLoading" class="empty" style="padding: 28px 0"><Icon name="refresh" :size="22" class="spin" />{{ tr('加载中…', 'Loading…') }}</div>
            <div v-else-if="!webhooks.length" class="empty" style="padding: 28px 0"><Icon name="link" :size="24" />{{ tr('还没有配置任何 Webhook', 'No webhooks configured yet') }}</div>
            <div v-else class="tok-list">
              <div v-for="w in webhooks" :key="w.id" class="tok-item">
                <div class="grow" style="min-width: 0">
                  <div class="tok-name"><Icon name="link" :size="14" /><span class="ellipsis" :title="w.url">{{ w.url }}</span></div>
                  <div class="tok-meta">
                    <span><Icon name="activity" :size="12" />{{ tr('事件：', 'Events: ') }}{{ w.events || '*' }}</span>
                    <span><Icon name="lock" :size="12" />{{ w.secret_set ? tr('已配置签名密钥', 'Secret configured') : tr('无签名', 'Unsigned') }}</span>
                    <span><Icon name="clock" :size="12" />{{ fmtTime(w.created_at) }}</span>
                  </div>
                </div>
                <button class="btn btn-sm" :disabled="whTesting === w.id" :title="tr('发送一条测试事件', 'Send a test event')" @click="testWebhook(w)">
                  <Icon :name="whTesting === w.id ? 'refresh' : 'send'" :size="14" :class="{ spin: whTesting === w.id }" />{{ tr('测试', 'Test') }}
                </button>
                <button class="btn btn-sm btn-ghost tok-del" :title="tr('删除此 Webhook', 'Delete this webhook')" @click="delWebhook(w)"><Icon name="trash" :size="14" />{{ tr('删除', 'Delete') }}</button>
              </div>
            </div>
          </div>
          <div class="modal-foot">
            <button class="btn btn-primary" @click="whOpen = false">{{ tr('完成', 'Done') }}</button>
          </div>
        </div>
      </div>

      <!-- API Token / Webhook 功能详细说明 -->
      <div v-if="helpDoc" class="modal-mask" @click.self="helpDoc = null">
        <div class="modal help-modal" style="width: 720px">
          <div class="modal-head">
            <h3>
              <Icon :name="helpDoc === 'token' ? 'key' : 'link'" :size="17" style="margin-right: 6px" />
              {{ helpDoc === 'token' ? 'API Token' : 'Webhook' }} · {{ tr('功能详细说明', 'Feature Guide') }}
            </h3>
            <button class="btn btn-ghost btn-icon btn-sm" @click="helpDoc = null"><Icon name="close" :size="16" /></button>
          </div>
          <div class="modal-body">
            <div class="help-tabs">
              <button class="help-tab" :class="{ on: helpDoc === 'token' }" @click="helpDoc = 'token'"><Icon name="key" :size="14" />API Token</button>
              <button class="help-tab" :class="{ on: helpDoc === 'webhook' }" @click="helpDoc = 'webhook'"><Icon name="link" :size="14" />Webhook</button>
            </div>

            <template v-if="helpDoc === 'token'">
              <p class="help-lead">
                {{ tr('API Token 是一串以 ', 'An API Token is a credential starting with ') }}<code>cf_</code>{{ tr(' 开头的访问令牌，用于脚本、CLI、CI/CD 流水线或第三方系统调用 Owl-cad 的开放接口。它等同于你的登录态，但无需输入账号密码，也不会随登录过期。', ' used by scripts, CLIs, CI/CD pipelines or third-party systems to call the Owl-cad API. It is equivalent to your signed-in session, but needs no username/password and does not expire with your login.') }}
              </p>

              <div class="help-sec">
                <h4><Icon name="bolt" :size="15" />{{ tr('它能做什么', 'What it can do') }}</h4>
                <ul class="help-list">
                  <li>{{ tr('以你的身份调用任意需要登录的 API（项目、版本、参数、模板、分享、导出、操作日志等），权限与网页登录完全一致。', 'Call any signed-in API (projects, versions, parameters, templates, sharing, export, activity log, etc.) as you — with exactly the same permissions as the web session.') }}</li>
                  <li>{{ tr('适合自动化建模、批量生成、定时备份、对接内部系统或 MCP / AI 客户端。', 'Ideal for automated modeling, batch generation, scheduled backups, internal system integration, or MCP / AI clients.') }}</li>
                  <li>{{ tr('可为不同脚本分别创建多个 Token，单独吊销，互不影响。', 'Create multiple tokens for different scripts and revoke them independently.') }}</li>
                </ul>
              </div>

              <div class="help-sec">
                <h4><Icon name="play" :size="15" />{{ tr('使用方法', 'How to use') }}</h4>
                <ol class="help-list">
                  <li>{{ tr('在上方输入名称（如「CI 构建」）并点击「生成 Token」。', 'Enter a name above (e.g. "CI build") and click "Generate Token".') }}</li>
                  <li>{{ tr('立即复制明文 Token —— 它只显示这一次；服务器仅保存 SHA-256 哈希，关闭后无法找回，只能重新生成。', 'Copy the plaintext token immediately — it is shown only once. The server stores only a SHA-256 hash, so it cannot be recovered after closing; create a new one instead.') }}</li>
                  <li>{{ tr('在请求头中携带 ', 'Send it in the request header: ') }}<code>Authorization: Bearer &lt;token&gt;</code>{{ tr(' 调用接口即可。', '.') }}</li>
                </ol>
                <pre class="help-pre">curl -H "Authorization: Bearer cf_xxxxxxxxxxxxxxxx" \
     {{ apiOrigin }}/api/projects</pre>
              </div>

              <div class="help-sec">
                <h4><Icon name="lock" :size="15" />{{ tr('列表与安全', 'List & security') }}</h4>
                <ul class="help-list">
                  <li>{{ tr('列表中仅显示 Token 名称、前缀（前 10 位）、创建时间与上次使用时间，不会显示完整明文。', 'The list shows only the token name, prefix (first 10 characters), creation time and last-used time — never the full plaintext.') }}</li>
                  <li>{{ tr('点击「吊销」会立即永久删除该 Token，使用它的脚本或集成会马上失效，且无法恢复。', 'Clicking "Revoke" permanently deletes the token immediately; scripts or integrations using it stop working at once and it cannot be restored.') }}</li>
                  <li>{{ tr('Token 本身不会自动过期，请像密码一样妥善保管：不要提交到公开仓库、不要发到聊天群；泄露后请第一时间吊销并重新生成。', 'Tokens do not expire automatically. Keep them like passwords: never commit them to public repositories or post them in chat groups; if leaked, revoke and regenerate immediately.') }}</li>
                  <li>{{ tr('创建与吊销操作都会记录在「操作日志」中，方便审计。', 'Creation and revocation are recorded in the Activity Log for auditing.') }}</li>
                </ul>
              </div>
            </template>

            <template v-else>
              <p class="help-lead">
                {{ tr('Webhook 让 Owl-cad 在项目活动发生时，自动向你指定的地址发送 HTTP POST 请求（JSON 格式）。你可以用它把建模动态推送到飞书 / 钉钉 / 企业微信群机器人、n8n、Zapier 或自建服务。', 'Webhooks let Owl-cad automatically send an HTTP POST (JSON) to your URL whenever project activity happens. Use it to push modeling events to Feishu / DingTalk / WeCom bots, n8n, Zapier or your own service.') }}
              </p>

              <div class="help-sec">
                <h4><Icon name="sliders" :size="15" />{{ tr('配置项说明', 'Configuration') }}</h4>
                <ul class="help-list">
                  <li><b>{{ tr('地址', 'URL') }}</b>：{{ tr('接收推送的完整 ', 'Full ') }}<code>http://</code> {{ tr('或', 'or ') }}<code>https://</code>{{ tr(' 地址，服务器会向它发送 POST 请求。', ' URL that receives the POST requests.') }}</li>
                  <li><b>{{ tr('事件', 'Events') }}</b>：{{ tr('填 ', 'Use ') }}<code>*</code>{{ tr(' 表示订阅全部活动；也可填逗号分隔的类型列表，例如 ', ' for all activity, or a comma-separated list such as ') }}<code>create,param,export</code>{{ tr('，只推送匹配的类型（不区分大小写）。', ' to receive only matching kinds (case-insensitive).') }}</li>
                  <li><b>{{ tr('签名密钥', 'Signing secret') }}</b>：{{ tr('可选。填写后每次推送都会带 HMAC-SHA256 签名头，用于接收方校验请求确实来自 Owl-cad 且内容未被篡改。密钥保存在服务端，不会回传明文。', 'Optional. When set, every push carries an HMAC-SHA256 signature header so the receiver can verify the request came from Owl-cad and was not tampered with. The secret is stored server-side and never returned.') }}</li>
                  <li><b>{{ tr('测试', 'Test') }}</b>：{{ tr('点击「测试」会立即向该地址发送一条 ', 'Click "Test" to immediately send a test event with ') }}<code>event: "test"</code>{{ tr('，并显示对方返回的 HTTP 状态码，建议添加后先测试。', ' and show the HTTP status returned — test right after adding.') }}</li>
                  <li><b>{{ tr('删除', 'Delete') }}</b>：{{ tr('移除后不再推送。', 'Removes the webhook; no more pushes will be sent.') }}</li>
                </ul>
              </div>

              <div class="help-sec">
                <h4><Icon name="activity" :size="15" />{{ tr('可订阅的事件类型（kind）', 'Event kinds') }}</h4>
                <div class="help-events">
                  <span class="help-ev"><code>create</code>{{ tr('新建项目', 'New project') }}</span>
                  <span class="help-ev"><code>param</code>{{ tr('参数调整', 'Parameter change') }}</span>
                  <span class="help-ev"><code>run</code>{{ tr('运行脚本', 'Run script') }}</span>
                  <span class="help-ev"><code>edit</code>{{ tr('应用代码', 'Apply code') }}</span>
                  <span class="help-ev"><code>feature</code>{{ tr('特征编辑', 'Feature edit') }}</span>
                  <span class="help-ev"><code>variable</code>{{ tr('修改变量', 'Variable change') }}</span>
                  <span class="help-ev"><code>sketch</code>{{ tr('草图建模', 'Sketch') }}</span>
                  <span class="help-ev"><code>config</code>{{ tr('参数配置', 'Preset config') }}</span>
                  <span class="help-ev"><code>export</code>{{ tr('导出 / 备份', 'Export / backup') }}</span>
                  <span class="help-ev"><code>import</code>{{ tr('导入', 'Import') }}</span>
                  <span class="help-ev"><code>share</code>{{ tr('分享链接', 'Share link') }}</span>
                  <span class="help-ev"><code>review</code>{{ tr('审图报告', 'Design review') }}</span>
                  <span class="help-ev"><code>process</code>{{ tr('工艺单', 'Process doc') }}</span>
                  <span class="help-ev"><code>drawing</code>{{ tr('工程图', 'Drawing') }}</span>
                  <span class="help-ev"><code>template</code>{{ tr('模板', 'Template') }}</span>
                  <span class="help-ev"><code>delete</code>{{ tr('删除项目', 'Delete project') }}</span>
                  <span class="help-ev"><code>branch</code>{{ tr('分支操作', 'Branch') }}</span>
                  <span class="help-ev"><code>snapshot</code>{{ tr('快照', 'Snapshot') }}</span>
                  <span class="help-ev"><code>mesh</code>{{ tr('网格处理', 'Mesh') }}</span>
                  <span class="help-ev"><code>appearance</code>{{ tr('外观材料', 'Appearance') }}</span>
                  <span class="help-ev"><code>chat / agent / concept</code>{{ tr('AI 生成', 'AI generation') }}</span>
                </div>
                <p class="help-p">{{ tr('以上为常见类型，实际以操作日志中的 kind 为准；填写未列出的 kind 也可以精确订阅。', 'These are the common kinds; any kind present in the activity log can be subscribed to.') }}</p>
              </div>

              <div class="help-sec">
                <h4><Icon name="send" :size="15" />{{ tr('推送请求格式', 'Request format') }}</h4>
                <ul class="help-list">
                  <li>{{ tr('方法：', 'Method: ') }}<code>POST</code>，{{ tr('请求体为 UTF-8 JSON；每次只推送一个事件。', 'body is UTF-8 JSON; one event per request.') }}</li>
                  <li>{{ tr('固定请求头：', 'Fixed headers: ') }}<code>X-OwlCAD-Event: activity</code>{{ tr('；配置密钥时额外附带 ', '; when a secret is configured, also ') }}<code>X-OwlCAD-Signature: sha256=&lt;hex&gt;</code>{{ tr('。', '.') }}</li>
                </ul>
                <pre class="help-pre">POST /your-webhook HTTP/1.1
Content-Type: application/json; charset=utf-8
User-Agent: Owl-cad-Webhook/1.0
X-OwlCAD-Event: activity
X-OwlCAD-Signature: sha256=&lt;hex&gt;

{
  "event": "activity",
  "kind": "param",
  "text": "{{ tr('参数调整：外壳（v3）', 'Parameter change: enclosure (v3)') }}",
  "project_id": "12",
  "timestamp": "2026-01-01T08:00:00+00:00"
}</pre>
                <p class="help-p" style="margin-top: 8px">{{ tr('字段含义：event 固定为 activity（测试消息为 test）；kind 事件类型；text 人类可读的描述；project_id 关联项目 ID（无关联时为空字符串）；timestamp UTC 时间（ISO 8601）。', 'Fields: event is always activity (test for test messages); kind is the event type; text is a human-readable description; project_id is the related project ID (empty if none); timestamp is UTC in ISO 8601.') }}</p>
              </div>

              <div class="help-sec">
                <h4><Icon name="lock" :size="15" />{{ tr('签名校验（配置密钥时）', 'Verifying the signature (when a secret is set)') }}</h4>
                <p class="help-p">{{ tr('用相同的密钥对「原始请求体字节」计算 HMAC-SHA256，十六进制编码后加上 ', 'Compute HMAC-SHA256 over the raw request body bytes with the same secret, hex-encode it, prefix with ') }}<code>sha256=</code>{{ tr('，再与请求头做恒定时间比较：', ' and compare in constant time against the header:') }}</p>
                <pre class="help-pre">import hashlib, hmac

secret = "your-signing-secret"
body = raw_request_body   # {{ tr('原始字节，不要先解析再序列化', 'raw bytes; do not parse and re-serialize') }}
expected = "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
ok = hmac.compare_digest(expected, request.headers.get("X-OwlCAD-Signature", ""))</pre>
              </div>

              <div class="help-sec">
                <h4><Icon name="clock" :size="15" />{{ tr('投递规则与注意事项', 'Delivery rules & notes') }}</h4>
                <ul class="help-list">
                  <li>{{ tr('事件在后台线程异步推送，不阻塞你的操作；单次请求超时 5 秒，请让接收端尽快返回 2xx。', 'Events are delivered asynchronously in a background thread so your work is never blocked. Each request times out after 5 seconds — make your endpoint return 2xx quickly.') }}</li>
                  <li>{{ tr('推送失败（超时、非 2xx、网络错误）只记录服务端日志，不会自动重试，也不会影响主流程；建议在接收端做幂等与补偿。', 'Failed deliveries (timeout, non-2xx, network error) are only logged server-side; there is no automatic retry and the main flow is unaffected. Make your receiver idempotent and add your own compensation if needed.') }}</li>
                  <li>{{ tr('添加 / 删除 Webhook 本身（kind webhook）不会触发推送，避免循环。', 'Adding/deleting a webhook itself (kind webhook) does not trigger a push, preventing loops.') }}</li>
                  <li>{{ tr('生产环境请使用 HTTPS 地址；签名密钥只保存在服务端且不回显，若怀疑泄露可删除后重新添加。', 'Use HTTPS in production. Signing secrets are stored server-side and never echoed back; if leaked, delete and re-add the webhook.') }}</li>
                </ul>
                <div class="help-callout">
                  <Icon name="warn" :size="15" class="ic" />
                  <span>{{ tr('Webhook 推送的是你的项目动态摘要，请只配置可信的接收地址，避免把项目信息发送给未经授权的第三方。', 'Webhooks send summaries of your project activity — only point them at trusted endpoints so project details are not sent to unauthorized third parties.') }}</span>
                </div>
              </div>
            </template>
          </div>
          <div class="modal-foot">
            <button class="btn btn-primary" @click="helpDoc = null">{{ tr('我知道了', 'Got it') }}</button>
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
.help-ic { display: inline-flex; align-items: center; justify-content: center; width: 26px; height: 26px; margin-left: 8px; border-radius: 999px; border: 1px solid var(--border); background: rgba(148, 163, 184, 0.08); color: var(--text-2); cursor: pointer; vertical-align: middle; transition: all 0.15s; }
.help-ic:hover { color: var(--text); border-color: var(--brand-line); background: var(--brand-soft, rgba(109, 124, 255, 0.16)); }
.help-tabs { display: flex; gap: 6px; margin-bottom: 16px; padding: 4px; border-radius: 12px; background: rgba(148, 163, 184, 0.06); border: 1px solid var(--border); }
.help-tab { flex: 1; display: inline-flex; align-items: center; justify-content: center; gap: 6px; height: 34px; border-radius: 9px; border: 1px solid transparent; background: transparent; color: var(--text-2); font-size: 13px; font-weight: 600; cursor: pointer; transition: all 0.15s; }
.help-tab:hover { color: var(--text); }
.help-tab.on { background: var(--brand-soft, rgba(109, 124, 255, 0.16)); border-color: var(--brand-line); color: var(--text); }
.help-lead { font-size: 13.5px; color: var(--text-2); line-height: 1.7; margin: 0 0 4px; }
.help-lead code, .help-list code, .help-p code, .help-ev code, .help-callout code { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 12px; padding: 1px 5px; border-radius: 5px; background: rgba(148, 163, 184, 0.14); color: var(--text); }
.help-sec { margin-top: 18px; }
.help-sec h4 { display: flex; align-items: center; gap: 6px; font-size: 13.5px; font-weight: 700; color: var(--text); margin: 0 0 8px; }
.help-sec h4 svg { color: var(--brand, #818cf8); flex-shrink: 0; }
.help-list { margin: 0; padding-left: 20px; display: flex; flex-direction: column; gap: 6px; font-size: 13px; color: var(--text-2); line-height: 1.65; }
.help-list b { color: var(--text); font-weight: 600; }
.help-p { font-size: 13px; color: var(--text-2); line-height: 1.65; margin: 0 0 8px; }
.help-pre { margin: 8px 0 0; padding: 11px 13px; border-radius: 11px; background: rgba(6, 10, 20, 0.62); border: 1px solid var(--border); overflow-x: auto; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 12px; line-height: 1.65; color: var(--text); white-space: pre; }
.help-events { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 8px; }
.help-ev { display: inline-flex; align-items: center; gap: 5px; padding: 3px 8px; border-radius: 8px; border: 1px solid var(--border); background: rgba(148, 163, 184, 0.05); font-size: 12px; color: var(--text-2); }
.help-ev code { padding: 0; background: transparent; color: var(--brand, #818cf8); font-weight: 600; }
.help-callout { margin-top: 14px; padding: 10px 12px; border-radius: 11px; background: rgba(251, 191, 36, 0.07); border: 1px solid rgba(251, 191, 36, 0.28); font-size: 12.5px; color: var(--text-2); line-height: 1.6; display: flex; gap: 8px; align-items: flex-start; }
.help-callout .ic { color: #fbbf24; flex-shrink: 0; margin-top: 2px; }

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
