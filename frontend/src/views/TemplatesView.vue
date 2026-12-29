<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api, ApiError, downloadWithName, type ProjectDetail, type ProjectSummary, type TemplateGroup, type TemplateInfo, type TemplateParam, type UserTemplate } from '../api'
import { toast } from '../toast'
import Icon from '../components/Icon.vue'
import TopBar from '../components/TopBar.vue'

const router = useRouter()
const groups = ref<TemplateGroup[]>([])
const userTemplates = ref<UserTemplate[]>([])
const loading = ref(true)
const filter = ref('all')

const current = ref<TemplateInfo | null>(null)
const values = reactive<Record<string, unknown>>({})
const projName = ref('')
const creating = ref(false)
const createErr = ref('')
const showCode = ref(false)

// 批量生成
const batchMode = ref(false)
const batchText = ref('')
const batchBusy = ref(false)
const batchErr = ref('')
const batchRes = ref<{ created: ProjectSummary[]; errors: Array<{ index: number; name: string; error: string }> } | null>(null)

// 新建代码模板
const codeOpen = ref(false)
const codeBusy = ref(false)
const codeErr = ref('')
const codeForm = reactive({ name: '', category: 'general', description: '', code: '' })

const CAT_COLORS: Record<string, string> = {
  plastic_enclosure: '#60a5fa', sheet_metal: '#fbbf24', mechanical: '#34d399', bracket: '#a78bfa', general: '#f472b6', user: '#22d3ee',
}
const CAT_ICONS: Record<string, string> = {
  plastic_enclosure: 'box', sheet_metal: 'layers', mechanical: 'gear', bracket: 'wrench', general: 'cube', user: 'save',
}

const userGroup = computed<TemplateGroup>(() => ({ category: 'user', name: '我的模板', items: userTemplates.value }))
const shownGroups = computed<TemplateGroup[]>(() => {
  if (filter.value === 'user') return userTemplates.value.length ? [userGroup.value] : []
  if (filter.value === 'all') return userTemplates.value.length ? [userGroup.value, ...groups.value] : groups.value
  return groups.value.filter((g) => g.category === filter.value)
})
const total = computed(() => groups.value.reduce((n, g) => n + g.items.length, 0) + userTemplates.value.length)
const codeCats = computed(() => {
  const list = groups.value.map((g) => ({ key: g.category, name: g.name }))
  if (!list.some((c) => c.key === 'general')) list.push({ key: 'general', name: '通用零件' })
  return list
})

async function loadUserTemplates() {
  try {
    const r = await api.get<{ templates: UserTemplate[] }>('/api/user-templates')
    userTemplates.value = r.templates || []
  } catch {
    userTemplates.value = []
  }
}

async function load() {
  loading.value = true
  try {
    const [r] = await Promise.all([
      api.get<{ templates: TemplateInfo[]; groups: TemplateGroup[] }>('/api/templates'),
      loadUserTemplates(),
    ])
    groups.value = r.groups
  } catch (e) {
    toast(e instanceof ApiError ? e.message : '加载失败', 'error')
  } finally {
    loading.value = false
  }
}

function openTpl(t: TemplateInfo) {
  current.value = t
  projName.value = ''
  createErr.value = ''
  showCode.value = false
  batchMode.value = false
  batchText.value = ''
  batchErr.value = ''
  batchRes.value = null
  Object.keys(values).forEach((k) => delete values[k])
  for (const p of t.params) {
    values[p.name] = p.type === 'select' ? String(p.default) : p.default
  }
}

function closeModal() {
  current.value = null
  batchRes.value = null
  batchErr.value = ''
  batchText.value = ''
  batchMode.value = false
  codeErr.value = ''
}

async function delUserTpl(t: TemplateInfo) {
  if (!window.confirm(`确定删除我的模板「${t.name}」吗？`)) return
  try {
    await api.del('/api/user-templates/' + t.id)
    await loadUserTemplates()
    toast('模板已删除', 'ok')
  } catch (e) {
    toast(e instanceof ApiError ? e.message : '删除失败', 'error')
  }
}

function openCodeModal() {
  codeForm.name = ''
  codeForm.category = groups.value.some((g) => g.category === 'general') ? 'general' : (groups.value[0]?.category || 'general')
  codeForm.description = ''
  codeForm.code = ''
  codeErr.value = ''
  codeOpen.value = true
}

const CODE_SAMPLE = `# 顶层数字常量会自动成为可调参数，行尾 # 注释会作为参数名/单位
L = 120.0  # 长 (mm)
W = 80.0  # 宽 (mm)
H = 30.0  # 高 (mm)
T = 2.5  # 壁厚 (mm)
`

async function saveCodeTpl() {
  if (!codeForm.name.trim()) {
    codeErr.value = '请填写模板名称'
    return
  }
  if (!codeForm.code.trim()) {
    codeErr.value = '请粘贴参数化脚本（build123d 代码）'
    return
  }
  codeBusy.value = true
  codeErr.value = ''
  try {
    await api.post('/api/user-templates', {
      name: codeForm.name.trim(), category: codeForm.category, description: codeForm.description.trim(), code: codeForm.code,
    })
    codeOpen.value = false
    await loadUserTemplates()
    filter.value = 'user'
    toast('已保存到「我的模板」', 'ok')
  } catch (e) {
    codeErr.value = e instanceof ApiError ? e.message : '保存失败'
  } finally {
    codeBusy.value = false
  }
}

// ── 批量生成 ──
interface BatchParsed {
  items: Array<{ name: string; params: Record<string, unknown> }>
  errors: Array<{ index: number; name: string; error: string }>
}

function coerceBatchValue(p: TemplateParam, rawVal: string): unknown {
  const s = rawVal.trim()
  if (p.type === 'bool') return ['true', '1', 'yes', 'y', 'on', '是', '开'].includes(s.toLowerCase())
  if (p.type === 'select') {
    const hit = (p.options || []).find((o) => String(o.value) === s || o.label === s)
    return hit ? hit.value : s
  }
  const n = p.type === 'int' ? parseInt(s, 10) : parseFloat(s)
  return Number.isFinite(n) ? n : Number(p.default)
}

function parseBatch(text: string, tpl: TemplateInfo): BatchParsed {
  const items: BatchParsed['items'] = []
  const errors: BatchParsed['errors'] = []
  const byName: Record<string, TemplateParam> = {}
  for (const p of tpl.params) byName[p.name] = p
  const lines = text.split(/\r?\n/)
  for (let ln = 0; ln < lines.length; ln++) {
    const line = lines[ln].trim()
    if (!line || line.startsWith('#')) continue
    const idx = items.length + errors.length
    const pipe = line.indexOf('|')
    const namePart = (pipe >= 0 ? line.slice(0, pipe) : line).trim().slice(0, 120)
    const params: Record<string, unknown> = {}
    let bad = ''
    if (pipe >= 0) {
      const pstr = line.slice(pipe + 1).trim()
      if (pstr) {
        for (const seg of pstr.split(/[,，;；]+/)) {
          const segT = seg.trim()
          if (!segT) continue
          const eq = segT.search(/[=:：]/)
          if (eq < 0) {
            bad = `无法识别「${segT}」（应为 参数=值）`
            break
          }
          const k = segT.slice(0, eq).trim()
          const v = segT.slice(eq + 1).trim()
          const p = byName[k]
          if (!p) {
            bad = `未知参数「${k}」（可用：${tpl.params.map((x) => x.name).join(', ') || '无'}）`
            break
          }
          if (v === '') continue
          params[k] = coerceBatchValue(p, v)
        }
      }
    }
    if (bad) {
      errors.push({ index: idx, name: namePart || `第 ${ln + 1} 行`, error: bad })
      continue
    }
    items.push({ name: namePart, params })
  }
  if (items.length > 30) {
    errors.push({ index: -1, name: '超出上限', error: `单次最多批量生成 30 个，当前解析出 ${items.length} 个，已截断` })
    items.length = 30
  }
  return { items, errors }
}

async function runBatch() {
  if (!current.value) return
  batchErr.value = ''
  batchRes.value = null
  const parsed = parseBatch(batchText.value, current.value)
  if (!parsed.items.length && !parsed.errors.length) {
    batchErr.value = '请至少填写一行，例如：小号外壳 | L=90, W=60'
    return
  }
  if (!parsed.items.length) {
    batchRes.value = { created: [], errors: parsed.errors }
    return
  }
  batchBusy.value = true
  try {
    const r = await api.post<{ ok: boolean; created: ProjectSummary[]; errors: Array<{ index: number; name: string; error: string }> }>('/api/projects/batch', {
      template_id: current.value.id, items: parsed.items,
    })
    batchRes.value = { created: r.created || [], errors: [...parsed.errors, ...(r.errors || [])] }
    if ((r.created || []).length) toast(`已批量生成 ${r.created.length} 个项目`, 'ok')
  } catch (e) {
    batchErr.value = e instanceof ApiError ? e.message : '批量生成失败'
  } finally {
    batchBusy.value = false
  }
}

function openBatchProject(id: string) {
  closeModal()
  router.push('/p/' + id)
}

function numVal(p: TemplateParam): number {
  const v = values[p.name]
  const n = p.type === 'int' ? parseInt(String(v), 10) : parseFloat(String(v))
  return Number.isFinite(n) ? n : Number(p.default)
}

function normalizedParams(): Record<string, unknown> {
  const out: Record<string, unknown> = {}
  if (!current.value) return out
  for (const p of current.value.params) {
    if (p.type === 'bool') out[p.name] = !!values[p.name]
    else if (p.type === 'select') out[p.name] = String(values[p.name])
    else out[p.name] = numVal(p)
  }
  return out
}

async function create() {
  if (!current.value) return
  creating.value = true
  createErr.value = ''
  try {
    const p = await api.post<ProjectDetail>('/api/projects/from-template', {
      template_id: current.value.id, name: projName.value.trim(), params: normalizedParams(),
    })
    current.value = null
    router.push('/p/' + p.id)
  } catch (e) {
    createErr.value = e instanceof ApiError ? e.message : '创建失败'
  } finally {
    creating.value = false
  }
}

// ── 模板包 .owlpack 导出 / 导入 ──
const packInput = ref<HTMLInputElement | null>(null)
const packBusy = ref(false)
interface PackSkipped { name?: string; index?: number; reason: string }
interface PackImportResp { ok: boolean; imported: number; skipped: PackSkipped[]; templates: TemplateInfo[] }

async function exportPack() {
  if (packBusy.value) return
  if (!userTemplates.value.length) {
    toast('「我的模板」为空，暂无可导出的模板', 'info')
    return
  }
  packBusy.value = true
  try {
    const name = await downloadWithName('/api/user-templates/export?download=1', 'owl-cad-templates.owlpack')
    toast('已导出模板包 ' + name, 'ok')
  } catch (e) {
    toast(e instanceof ApiError ? e.message : '导出失败', 'error')
  } finally {
    packBusy.value = false
  }
}

function pickPack() {
  packInput.value?.click()
}

async function onPackFile(ev: Event) {
  const inp = ev.target as HTMLInputElement
  const file = inp.files?.[0]
  inp.value = ''
  if (!file) return
  if (file.size > 20 * 1024 * 1024) {
    toast('模板包过大（超过 20 MB）', 'error')
    return
  }
  let data: any
  try {
    data = JSON.parse(await file.text())
  } catch {
    toast('文件不是有效的模板包（应为 .owlpack JSON）', 'error')
    return
  }
  if (!data || typeof data !== 'object' || data.format !== 'owlpack') {
    toast('文件格式不正确：缺少 format="owlpack"', 'error')
    return
  }
  packBusy.value = true
  try {
    const body = {
      format: data.format,
      format_version: Number(data.format_version) || 1,
      templates: Array.isArray(data.templates) ? data.templates : [],
      overwrite: false,
    }
    let r = await api.post<PackImportResp>('/api/user-templates/import', body)
    const conflicts = (r.skipped || []).filter((s) => /同名/.test(s.reason))
    if (conflicts.length && window.confirm(`有 ${conflicts.length} 个同名模板（脚本不同）。是否覆盖导入？`)) {
      r = await api.post<PackImportResp>('/api/user-templates/import', { ...body, overwrite: true })
    }
    await loadUserTemplates()
    const parts = [`已导入 ${r.imported} 个模板`]
    if (r.skipped?.length) parts.push(`跳过 ${r.skipped.length} 个`)
    toast(parts.join('，'), r.imported ? 'ok' : 'info')
  } catch (e) {
    toast(e instanceof ApiError ? e.message : '导入失败', 'error')
  } finally {
    packBusy.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="page">
    <TopBar active="templates" />
    <main class="main">
      <div class="head">
        <div class="grow">
          <h1>参数化模板库</h1>
          <p class="dim">共 {{ total }} 个模板 · 调整尺寸参数即可直接生成 3D 模型，支持一次批量生成多个规格，之后还能继续用 AI 对话修改</p>
        </div>
        <div class="row head-actions">
          <button class="btn" :disabled="packBusy || !userTemplates.length" title="把「我的模板」打包导出为 .owlpack 文件（可分享 / 备份）" @click="exportPack">
            <Icon name="download" :size="16" /><span>导出模板包</span>
          </button>
          <button class="btn" :disabled="packBusy" title="从 .owlpack 模板包导入到「我的模板」" @click="pickPack">
            <Icon :name="packBusy ? 'refresh' : 'upload'" :size="16" :class="{ spin: packBusy }" /><span>导入模板包</span>
          </button>
          <button class="btn btn-primary" @click="openCodeModal"><Icon name="plus" :size="16" /><span>新建代码模板</span></button>
          <input ref="packInput" type="file" accept=".owlpack,.json,application/json" class="hidden-input" @change="onPackFile" />
        </div>
      </div>

      <div class="filters">
        <button class="chip" :class="{ on: filter === 'all' }" @click="filter = 'all'">全部 <span>{{ total }}</span></button>
        <button v-if="userTemplates.length" class="chip" :class="{ on: filter === 'user' }" @click="filter = 'user'">
          <span class="dot" :style="{ background: CAT_COLORS.user }"></span>我的模板 <span>{{ userTemplates.length }}</span>
        </button>
        <button v-for="g in groups" :key="g.category" class="chip" :class="{ on: filter === g.category }" @click="filter = g.category">
          <span class="dot" :style="{ background: CAT_COLORS[g.category] }"></span>{{ g.name }} <span>{{ g.items.length }}</span>
        </button>
      </div>

      <div v-if="loading" class="empty"><Icon name="refresh" :size="28" class="spin" />加载模板中…</div>
      <template v-else>
        <div v-if="!shownGroups.length" class="empty card empty-card">
          <div class="empty-icon"><Icon name="template" :size="30" /></div>
          <h3>还没有自定义模板</h3>
          <p>在项目中把满意的模型「另存为模板」，或直接粘贴一段参数化脚本新建代码模板</p>
          <button class="btn btn-primary" @click="openCodeModal"><Icon name="plus" :size="16" />新建代码模板</button>
        </div>
        <section v-for="g in shownGroups" :key="g.category" class="group">
          <h2 class="gh"><span class="dot" :style="{ background: CAT_COLORS[g.category] }"></span>{{ g.name }}<span class="gh-n">{{ g.items.length }}</span></h2>
          <div class="tgrid">
            <div v-for="t in g.items" :key="t.id" class="tcard card" :class="{ user: (t as UserTemplate).user }" @click="openTpl(t)">
              <div class="thead">
                <span class="ticon" :style="{ background: CAT_COLORS[t.category] + '26', color: CAT_COLORS[t.category], borderColor: CAT_COLORS[t.category] + '44' }"><Icon :name="CAT_ICONS[t.category]" :size="19" /></span>
                <div class="grow">
                  <div class="tname">{{ t.name }} <span v-if="(t as UserTemplate).user" class="badge badge-mine">我的</span></div>
                  <div class="tgroup">{{ t.group }} · {{ t.params.length }} 个参数</div>
                </div>
                <button v-if="(t as UserTemplate).user" class="btn btn-ghost btn-icon btn-sm tdel" title="删除此模板" @click.stop="delUserTpl(t)"><Icon name="trash" :size="15" /></button>
                <Icon v-else name="chevron" :size="16" class="muted" />
              </div>
              <p class="tdesc">{{ t.desc || '（无说明）' }}</p>
              <div class="tparams">
                <span v-for="p in t.params.slice(0, 4)" :key="p.name" class="badge">{{ p.label }}</span>
                <span v-if="t.params.length > 4" class="badge">+{{ t.params.length - 4 }}</span>
              </div>
            </div>
          </div>
        </section>
      </template>
    </main>

    <teleport to="body">
      <div v-if="current" class="modal-mask" @click.self="closeModal">
        <div class="modal" style="width: 700px">
          <div class="modal-head">
            <span class="ticon" :style="{ background: CAT_COLORS[current.category] + '26', color: CAT_COLORS[current.category], border: '1px solid ' + CAT_COLORS[current.category] + '44', width: '36px', height: '34px', borderRadius: '9px', display: 'flex', alignItems: 'center', justifyContent: 'center' }"><Icon :name="CAT_ICONS[current.category]" :size="18" /></span>
            <div class="grow" style="min-width: 0">
              <h3>{{ current.name }}</h3>
              <div class="muted" style="font-size: 12.5px">{{ current.desc }}</div>
            </div>
            <button class="btn btn-ghost btn-icon btn-sm" @click="closeModal"><Icon name="close" :size="16" /></button>
          </div>
          <div class="modal-body">
            <div class="mode-tabs">
              <button class="m-tab" :class="{ on: !batchMode }" @click="batchMode = false"><Icon name="sliders" :size="15" />单个生成</button>
              <button class="m-tab" :class="{ on: batchMode }" @click="batchMode = true"><Icon name="layers" :size="15" />批量生成<span v-if="!batchMode" class="m-tab-tip">多规格</span></button>
            </div>

            <template v-if="!batchMode">
              <div class="form-grid">
                <template v-for="p in current.params" :key="p.name">
                  <label v-if="p.type === 'bool'" class="pfield check">
                    <input type="checkbox" v-model="values[p.name]" />
                    <span>{{ p.label }}</span>
                  </label>
                  <label v-else-if="p.type === 'select'" class="pfield">
                    <span>{{ p.label }}</span>
                    <select v-model="values[p.name]" class="select">
                      <option v-for="o in p.options" :key="o.value" :value="o.value">{{ o.label }}</option>
                    </select>
                  </label>
                  <label v-else class="pfield">
                    <span>{{ p.label }}<em v-if="p.unit">（{{ p.unit }}）</em></span>
                    <input type="number" class="input" :value="values[p.name]" :min="p.min" :max="p.max" :step="p.step || (p.type === 'int' ? 1 : 0.5)"
                           @input="values[p.name] = ($event.target as HTMLInputElement).value" />
                    <small v-if="p.min !== undefined || p.max !== undefined" class="muted">范围 {{ p.min }} ~ {{ p.max }}</small>
                  </label>
                </template>
              </div>
              <div class="sep"></div>
              <div class="label">项目名称（可选）</div>
              <input v-model="projName" class="input" maxlength="120" :placeholder="'留空则使用模板名称：' + current.name" />
              <div class="coderow">
                <button class="btn btn-ghost btn-sm" @click="showCode = !showCode"><Icon name="code" :size="15" />{{ showCode ? '收起脚本' : '查看生成的参数化脚本' }}</button>
              </div>
              <pre v-if="showCode && current.code" class="codebox mono">{{ current.code }}</pre>
              <div v-if="createErr" class="badge badge-err" style="height: auto; padding: 8px 10px; margin-top: 12px; white-space: normal">{{ createErr }}</div>
            </template>

            <template v-else>
              <p class="batch-hint">每行一个规格，格式：<code>名称 | 参数=值, 参数2=值</code>（不写参数则全部用默认值；以 <code>#</code> 开头的行会忽略）。单次最多 30 行。</p>
              <div class="batch-params">
                <span class="dim">可用参数：</span>
                <span v-for="p in current.params" :key="p.name" class="badge" :title="p.label">{{ p.name }}<template v-if="p.type === 'select'">（{{ (p.options || []).map((o) => o.value).join('/') }}）</template><template v-else-if="p.type === 'bool'">（true/false）</template></span>
              </div>
              <textarea v-model="batchText" class="textarea mono batch-ta" rows="8" spellcheck="false"
                        :placeholder="'小号 | ' + (current.params[0] ? current.params[0].name + '=' + current.params[0].default : '') + '\n大号 | ' + (current.params[0] ? current.params[0].name + '=200' : '')"></textarea>
              <div v-if="batchErr" class="badge badge-err" style="height: auto; padding: 8px 10px; margin-top: 10px; white-space: normal">{{ batchErr }}</div>
              <div v-if="batchRes" class="batch-res">
                <div v-if="batchRes.created.length" class="br-block">
                  <div class="label" style="color: var(--ok)"><Icon name="check" :size="14" style="margin-right: 4px" />已生成 {{ batchRes.created.length }} 个项目（点击打开）</div>
                  <div class="br-list">
                    <button v-for="p in batchRes.created" :key="p.id" class="br-item br-ok" @click="openBatchProject(p.id)">
                      <Icon name="box" :size="14" /><span class="ellipsis">{{ p.name }}</span><Icon name="chevron" :size="13" class="muted" />
                    </button>
                  </div>
                </div>
                <div v-if="batchRes.errors.length" class="br-block">
                  <div class="label" style="color: var(--warn)"><Icon name="warn" :size="14" style="margin-right: 4px" />{{ batchRes.errors.length }} 项失败</div>
                  <div class="br-list">
                    <div v-for="(er, i) in batchRes.errors" :key="i" class="br-item br-err">
                      <span class="br-name">{{ er.name || '第 ' + (er.index + 1) + ' 行' }}</span><span class="br-msg">{{ er.error }}</span>
                    </div>
                  </div>
                </div>
              </div>
            </template>
          </div>
          <div class="modal-foot">
            <button class="btn" @click="closeModal">取消</button>
            <button v-if="!batchMode" class="btn btn-primary" :disabled="creating" @click="create">
              <Icon v-if="creating" name="refresh" :size="16" class="spin" />{{ creating ? '正在生成模型…' : '按参数生成 3D 模型' }}
            </button>
            <button v-else class="btn btn-primary" :disabled="batchBusy" @click="runBatch">
              <Icon v-if="batchBusy" name="refresh" :size="16" class="spin" />{{ batchBusy ? '正在批量生成…' : '批量生成项目' }}
            </button>
          </div>
        </div>
      </div>

      <!-- 新建代码模板 -->
      <div v-if="codeOpen" class="modal-mask" @click.self="codeOpen = false">
        <div class="modal" style="width: 700px">
          <div class="modal-head">
            <h3><Icon name="code" :size="17" style="margin-right: 6px" />新建代码模板</h3>
            <button class="btn btn-ghost btn-icon btn-sm" @click="codeOpen = false"><Icon name="close" :size="16" /></button>
          </div>
          <div class="modal-body">
            <div class="form-grid">
              <label class="pfield">
                <span>模板名称</span>
                <input v-model="codeForm.name" class="input" maxlength="120" placeholder="例如：可调铰链座" />
              </label>
              <label class="pfield">
                <span>所属分类</span>
                <select v-model="codeForm.category" class="select">
                  <option v-for="c in codeCats" :key="c.key" :value="c.key">{{ c.name }}</option>
                </select>
              </label>
            </div>
            <div class="sep" style="margin: 14px 0 12px"></div>
            <div class="label">说明（可选）</div>
            <input v-model="codeForm.description" class="input" maxlength="600" placeholder="这个模板用来做什么、适用场景" />
            <div class="label" style="margin-top: 14px; display: flex; align-items: center">
              <span class="grow">参数化脚本（build123d / Python）</span>
              <button class="btn btn-ghost btn-sm" type="button" @click="codeForm.code = CODE_SAMPLE"><Icon name="template" :size="14" />填入示例</button>
            </div>
            <textarea v-model="codeForm.code" class="textarea mono batch-ta" rows="11" spellcheck="false" placeholder="把项目里「查看脚本」得到的代码粘贴到这里，顶层数字常量会自动变成可调参数"></textarea>
            <p class="batch-hint" style="margin-top: 8px">脚本中的顶层数字常量（如 <code>L = 120.0  # 长 (mm)</code>）会自动识别为参数，可在生成时调整；脚本必须能正常构建出实体。</p>
            <div v-if="codeErr" class="badge badge-err" style="height: auto; padding: 8px 10px; margin-top: 10px; white-space: normal">{{ codeErr }}</div>
          </div>
          <div class="modal-foot">
            <button class="btn" @click="codeOpen = false">取消</button>
            <button class="btn btn-primary" :disabled="codeBusy" @click="saveCodeTpl">
              <Icon v-if="codeBusy" name="refresh" :size="16" class="spin" /><Icon v-else name="save" :size="16" />{{ codeBusy ? '保存中…' : '保存模板' }}
            </button>
          </div>
        </div>
      </div>
    </teleport>
  </div>
</template>

<style scoped>
.page { min-height: 100%; }
.main { max-width: 1240px; margin: 0 auto; padding: 28px 24px 60px; }
.head { display: flex; align-items: flex-end; justify-content: space-between; gap: 14px; margin-bottom: 18px; flex-wrap: wrap; }
.head h1 { font-size: 26px; font-weight: 760; letter-spacing: 0.01em; }
.head p { margin-top: 5px; font-size: 13.5px; }
.head-actions { flex-wrap: wrap; }
.hidden-input { display: none; }
.gh-n { font-size: 12px; font-weight: 600; padding: 1px 7px; border-radius: 999px; background: rgba(148, 163, 184, 0.12); color: var(--text-3); }
.empty-card { padding: 48px 24px; }
.empty-icon { width: 68px; height: 68px; border-radius: 20px; background: var(--grad); color: #fff; display: flex; align-items: center; justify-content: center; box-shadow: var(--glow), 0 1px 0 rgba(255, 255, 255, 0.25) inset; margin-bottom: 6px; }
.empty-card h3 { color: var(--text); font-size: 17px; }
.tcard.user { border-color: rgba(34, 211, 238, 0.32); }
.tcard.user:hover { border-color: rgba(34, 211, 238, 0.7); box-shadow: 0 18px 44px rgba(0, 0, 0, 0.5), 0 0 0 1px rgba(34, 211, 238, 0.28); }
.badge-mine { font-size: 10.5px; height: 18px; padding: 0 6px; vertical-align: middle; color: #67e8f9; border-color: rgba(34, 211, 238, 0.45); background: rgba(34, 211, 238, 0.12); }
.tdel { color: var(--text-3); flex-shrink: 0; }
.tdel:hover { color: #fca5a5 !important; background: rgba(239, 68, 68, 0.16) !important; }
.mode-tabs { display: inline-flex; gap: 4px; padding: 4px; border-radius: 12px; background: rgba(148, 163, 184, 0.08); border: 1px solid var(--border); margin-bottom: 16px; }
.m-tab { display: inline-flex; align-items: center; gap: 6px; height: 32px; padding: 0 14px; border-radius: 9px; border: 0; background: transparent; color: var(--text-2); font-size: 13px; font-weight: 600; cursor: pointer; transition: all 0.15s; }
.m-tab:hover { color: var(--text); }
.m-tab.on { background: var(--grad); color: #fff; box-shadow: 0 4px 14px rgba(79, 108, 255, 0.35); }
.m-tab-tip { font-size: 10.5px; font-weight: 700; padding: 1px 5px; border-radius: 5px; background: rgba(251, 191, 36, 0.2); color: #fbbf24; }
.m-tab.on .m-tab-tip { background: rgba(255, 255, 255, 0.22); color: #fff; }
.batch-hint { font-size: 12.5px; color: var(--text-2); line-height: 1.6; margin-bottom: 10px; }
.batch-hint code { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 11.5px; padding: 1px 5px; border-radius: 5px; background: rgba(148, 163, 184, 0.14); color: var(--text); }
.batch-params { display: flex; flex-wrap: wrap; align-items: center; gap: 5px; margin-bottom: 10px; font-size: 12px; }
.batch-params .badge { font-size: 11px; height: 21px; padding: 0 7px; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
.batch-ta { width: 100%; resize: vertical; font-size: 12.5px !important; line-height: 1.6; }
.batch-res { margin-top: 14px; display: flex; flex-direction: column; gap: 12px; }
.br-block .label { margin-bottom: 6px; font-size: 12.5px; display: flex; align-items: center; }
.br-list { display: flex; flex-direction: column; gap: 5px; max-height: 180px; overflow: auto; }
.br-item { display: flex; align-items: center; gap: 7px; padding: 8px 11px; border-radius: 10px; font-size: 12.5px; text-align: left; }
.br-ok { border: 1px solid rgba(52, 211, 153, 0.3); background: rgba(52, 211, 153, 0.07); color: var(--text); cursor: pointer; }
.br-ok:hover { background: rgba(52, 211, 153, 0.14); border-color: rgba(52, 211, 153, 0.55); }
.br-err { border: 1px solid rgba(251, 191, 36, 0.28); background: rgba(251, 191, 36, 0.06); color: var(--text-2); flex-wrap: wrap; }
.br-name { font-weight: 600; color: var(--text); flex-shrink: 0; }
.br-msg { color: #fcd34d; word-break: break-word; }
.filters { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 24px; }
.chip { display: inline-flex; align-items: center; gap: 6px; height: 36px; padding: 0 15px; border-radius: 999px; border: 1px solid var(--border-strong); background: rgba(148, 163, 184, 0.07); cursor: pointer; font-weight: 600; font-size: 13.5px; color: var(--text-2); transition: border-color 0.15s, background 0.15s, color 0.15s; }
.chip span:last-child { font-size: 12px; color: var(--text-3); }
.chip:hover { border-color: var(--brand-line); color: var(--text); background: rgba(148, 163, 184, 0.12); }
.chip.on { background: var(--grad); color: #fff; border-color: transparent; box-shadow: 0 1px 0 rgba(255, 255, 255, 0.22) inset, 0 6px 18px rgba(79, 108, 255, 0.38); }
.chip.on span:last-child { color: rgba(255, 255, 255, 0.82); }
.dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
.group { margin-bottom: 28px; }
.gh { display: flex; align-items: center; gap: 9px; font-size: 16px; font-weight: 680; margin-bottom: 13px; letter-spacing: 0.01em; }
.tgrid { display: grid; grid-template-columns: repeat(auto-fill, minmax(290px, 1fr)); gap: 14px; }
.tcard { padding: 16px; cursor: pointer; transition: box-shadow 0.18s, transform 0.18s, border-color 0.18s; display: flex; flex-direction: column; gap: 10px; }
.tcard:hover { box-shadow: 0 18px 44px rgba(0, 0, 0, 0.5), 0 0 0 1px rgba(129, 140, 248, 0.22); transform: translateY(-3px); border-color: rgba(129, 140, 248, 0.55); }
.tcard:hover :deep(.muted:last-child) { color: #a5b4fc; }
.thead { display: flex; align-items: center; gap: 10px; }
.ticon { width: 40px; height: 40px; border-radius: 12px; display: flex; align-items: center; justify-content: center; flex-shrink: 0; box-shadow: 0 1px 0 rgba(255, 255, 255, 0.08) inset; }
.tname { font-weight: 650; font-size: 15px; }
.tgroup { font-size: 12px; color: var(--text-3); }
.tdesc { font-size: 13px; color: var(--text-2); line-height: 1.5; flex: 1; }
.tparams { display: flex; gap: 5px; flex-wrap: wrap; }
.tparams .badge { font-size: 11.5px; height: 21px; padding: 0 7px; }
.form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 14px 16px; }
.pfield { display: flex; flex-direction: column; gap: 5px; }
.pfield > span { font-size: 13px; font-weight: 550; color: var(--text-2); }
.pfield em { font-style: normal; font-weight: 400; color: var(--text-3); }
.pfield small { font-size: 11.5px; }
.pfield.check { flex-direction: row; align-items: center; gap: 8px; padding-top: 22px; cursor: pointer; }
.pfield.check input { width: 16px; height: 16px; accent-color: var(--brand); }
.pfield.check span { font-size: 13.5px; color: var(--text); }
.sep { height: 1px; background: var(--border); margin: 18px 0 14px; }
.label { font-size: 13px; font-weight: 600; color: var(--text-2); margin-bottom: 6px; }
.coderow { margin-top: 10px; margin-left: -8px; }
.codebox { background: #05080f; color: #cbd5f5; border: 1px solid var(--border); padding: 13px 15px; border-radius: 12px; font-size: 12px; line-height: 1.6; max-height: 240px; overflow: auto; white-space: pre; margin: 8px 0 0; }
@media (max-width: 720px) {
  .main {
    padding: 16px 12px 48px;
    padding-left: calc(12px + env(safe-area-inset-left));
    padding-right: calc(12px + env(safe-area-inset-right));
    padding-bottom: calc(48px + env(safe-area-inset-bottom));
  }
  .head { margin-bottom: 14px; align-items: stretch; gap: 12px; }
  .head h1 { font-size: 21px; }
  .head p { font-size: 13px; }
  .head > .btn { width: 100%; height: 42px; }
  .head-actions { width: 100%; }
  .head-actions .btn { flex: 1 1 auto; height: 38px; font-size: 13px; padding: 0 8px; }
  .filters {
    flex-wrap: nowrap; overflow-x: auto; margin: 0 -12px 16px; padding: 0 12px 2px;
    scrollbar-width: none; -webkit-overflow-scrolling: touch;
  }
  .filters::-webkit-scrollbar { display: none; }
  .chip { flex-shrink: 0; height: 38px; }
  .group { margin-bottom: 20px; }
  .tgrid { grid-template-columns: 1fr; gap: 12px; }
  .tcard { padding: 14px; }
  .tcard:hover { transform: none; box-shadow: var(--shadow); border-color: var(--border); }
}
@media (max-width: 640px) {
  .form-grid { grid-template-columns: 1fr; gap: 12px; }
  .pfield.check { padding-top: 0; min-height: 36px; }
  .pfield.check input { width: 20px; height: 20px; }
  .pfield .input, .pfield .select { height: 44px; font-size: 16px; }
  .modal-head > div { min-width: 0; flex: 1; }
  .codebox { max-height: 200px; }
  .mode-tabs { display: flex; }
  .m-tab { flex: 1; justify-content: center; }
  .batch-ta { font-size: 16px !important; }
}
</style>
