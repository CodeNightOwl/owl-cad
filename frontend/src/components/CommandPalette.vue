<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api, getToken, type ProjectSummary } from '../api'
import { THEMES, applyTheme, themeState } from '../themes'
import { tr } from '../i18n'
import { useAuthStore } from '../stores/auth'
import { toast } from '../toast'
import Icon from './Icon.vue'

const emit = defineEmits<{ (e: 'close'): void }>()
const router = useRouter()
const auth = useAuthStore()

interface Item {
  id: string
  group: string
  icon: string
  label: string
  hint?: string
  keywords?: string
  swatch?: string[]
  run: () => void
}

const q = ref('')
const active = ref(0)
const inputEl = ref<HTMLInputElement | null>(null)
const listEl = ref<HTMLDivElement | null>(null)
const projects = ref<ProjectSummary[]>([])
const projectsLoaded = ref(false)

function go(path: string) {
  emit('close')
  router.push(path)
}

const items = computed<Item[]>(() => {
  const list: Item[] = []
  list.push({ id: 'nav-home', group: tr('页面', 'Pages'), icon: 'home', label: tr('项目中心', 'Project Hub'), hint: tr('所有项目', 'All projects'), keywords: '项目中心 所有项目 首页 项目 project hub all projects home', run: () => go('/') })
  list.push({ id: 'nav-tpl', group: tr('页面', 'Pages'), icon: 'template', label: tr('模板库', 'Template Library'), hint: tr('标准件 / 行业模板', 'Standard parts / industry templates'), keywords: '模板库 模板 标准件 行业模板 template library templates standard parts', run: () => go('/templates') })
  list.push({
    id: 'new-proj',
    group: tr('操作', 'Actions'),
    icon: 'plus',
    label: tr('新建项目', 'New Project'),
    hint: tr('打开新建对话框', 'Open the new project dialog'),
    keywords: '新建项目 新建 操作 new project create action',
    run: () => {
      emit('close')
      router.push({ path: '/', query: { new: '1' } })
    },
  })
  for (const t of THEMES) {
    list.push({
      id: 'theme-' + t.key,
      group: tr('主题', 'Themes'),
      icon: 'palette',
      label: tr('切换主题 · ' + t.name, 'Switch theme · ' + t.nameEn),
      hint: themeState.key === t.key ? tr('当前', 'Current') : tr(t.desc, t.descEn),
      keywords: '主题 切换主题 当前 theme switch ' + t.name + ' ' + t.nameEn + ' ' + t.descEn,
      swatch: t.colors,
      run: () => {
        applyTheme(t.key)
        toast(tr('已切换主题：' + t.name, 'Theme switched: ' + t.nameEn), 'ok')
        emit('close')
      },
    })
  }
  for (const p of projects.value) {
    list.push({
      id: 'proj-' + p.id,
      group: tr('项目', 'Projects'),
      icon: p.category_icon || 'box',
      label: p.name,
      hint: `${p.category_name} · v${p.current_version}`,
      keywords: `${p.name} ${p.category_name || ''} 项目 project`,
      run: () => go('/p/' + p.id),
    })
  }
  const kw = q.value.trim().toLowerCase()
  if (!kw) return list
  const score = (it: Item): number => {
    const l = it.label.toLowerCase()
    const h = (it.hint || '').toLowerCase()
    if (l === kw) return 0
    if (l.startsWith(kw)) return 1
    if (l.includes(kw)) return 2
    if (h.includes(kw)) return 3
    if ((it.keywords || '').toLowerCase().includes(kw)) return 4
    if (it.id.toLowerCase().includes(kw)) return 5
    return -1
  }
  return list
    .map((it) => ({ it, s: score(it) }))
    .filter((x) => x.s >= 0)
    .sort((a, b) => a.s - b.s)
    .map((x) => x.it)
})

const grouped = computed(() => {
  const gs: Array<{ name: string; items: Array<{ it: Item; idx: number }> }> = []
  items.value.forEach((it, idx) => {
    let g = gs.find((x) => x.name === it.group)
    if (!g) {
      g = { name: it.group, items: [] }
      gs.push(g)
    }
    g.items.push({ it, idx })
  })
  return gs
})

function move(d: number) {
  const n = items.value.length
  if (!n) return
  active.value = (active.value + d + n) % n
  nextTick(() => {
    const el = listEl.value?.querySelector('.cp-item.on') as HTMLElement | null
    el?.scrollIntoView({ block: 'nearest' })
  })
}

function runActive() {
  const it = items.value[active.value] || items.value[0]
  if (it) it.run()
}

function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape') {
    e.preventDefault()
    emit('close')
  } else if (e.key === 'ArrowDown') {
    e.preventDefault()
    move(1)
  } else if (e.key === 'ArrowUp') {
    e.preventDefault()
    move(-1)
  } else if (e.key === 'Enter') {
    e.preventDefault()
    runActive()
  }
}

onMounted(async () => {
  window.addEventListener('keydown', onKey)
  nextTick(() => inputEl.value?.focus())
  if (!getToken()) return
  try {
    const res = await api.get<{ projects: ProjectSummary[] }>('/api/projects')
    projects.value = res.projects || []
  } catch {
    /* 忽略：命令面板项目搜索失败不影响其它命令 */
  } finally {
    projectsLoaded.value = true
  }
})
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))

function onInput() {
  active.value = 0
}
function doLogout() {
  emit('close')
  auth.logout()
  router.replace({ name: 'login' })
}
</script>

<template>
  <teleport to="body">
    <div class="cp-mask" @mousedown.self="emit('close')">
      <div class="cp card glow-frame" role="dialog" :aria-label="tr('命令面板', 'Command Palette')">
        <div class="cp-head">
          <Icon name="key" :size="17" />
          <input
            ref="inputEl"
            v-model="q"
            class="cp-input"
            :placeholder="tr('搜索命令、项目或主题…', 'Search commands, projects, or themes…')"
            spellcheck="false"
            autocomplete="off"
            @input="onInput"
          />
          <kbd class="cp-kbd">Esc</kbd>
        </div>
        <div ref="listEl" class="cp-list">
          <template v-for="g in grouped" :key="g.name">
            <div class="cp-group">{{ g.name }}</div>
            <button
              v-for="{ it, idx } in g.items"
              :key="it.id"
              class="cp-item"
              :class="{ on: idx === active }"
              @mouseenter="active = idx"
              @click="it.run()"
            >
              <span v-if="it.swatch" class="cp-swatch" :style="{ background: `linear-gradient(135deg, ${it.swatch[0]}, ${it.swatch[1]} 55%, ${it.swatch[2]})` }" />
              <Icon v-else :name="it.icon" :size="16" />
              <span class="cp-label ellipsis">{{ it.label }}</span>
              <span v-if="it.hint" class="cp-hint ellipsis">{{ it.hint }}</span>
            </button>
          </template>
          <div v-if="!items.length" class="empty" style="padding: 28px 16px">
            <Icon name="zoom" :size="22" />
            <span>{{ projectsLoaded ? tr('没有匹配的命令', 'No matching commands') : tr('正在搜索…', 'Searching…') }}</span>
          </div>
        </div>
        <div class="cp-foot">
          <span><kbd>↑</kbd><kbd>↓</kbd> {{ tr('选择', 'Navigate') }}</span>
          <span><kbd>Enter</kbd> {{ tr('执行', 'Run') }}</span>
          <span><kbd>Esc</kbd> {{ tr('关闭', 'Close') }}</span>
          <span class="grow" />
          <button class="cp-link" @click="doLogout"><Icon name="logout" :size="13" /> {{ tr('退出登录', 'Log Out') }}</button>
        </div>
      </div>
    </div>
  </teleport>
</template>

<style scoped>
.cp-mask {
  position: fixed; inset: 0; z-index: 1200; background: rgba(2, 5, 14, 0.62); backdrop-filter: blur(6px);
  display: flex; justify-content: center; align-items: flex-start; padding: 12vh 16px 16px;
}
.cp { width: 600px; max-width: 100%; max-height: 72vh; display: flex; flex-direction: column; overflow: hidden; animation: pop 0.18s ease; border-radius: 18px; }
.cp-head { display: flex; align-items: center; gap: 10px; padding: 12px 14px; border-bottom: 1px solid var(--border); color: var(--brand-2); }
.cp-input { flex: 1; min-width: 0; border: 0; outline: none; background: transparent; font-size: 15.5px; color: var(--text); height: 30px; }
.cp-input::placeholder { color: var(--text-3); }
.cp-kbd, kbd {
  font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 11px; padding: 2px 6px; border-radius: 6px;
  border: 1px solid var(--border-strong); background: rgba(148, 163, 184, 0.1); color: var(--text-2);
}
.cp-list { flex: 1; overflow: auto; padding: 6px 8px 10px; min-height: 0; }
.cp-group { font-size: 11.5px; font-weight: 650; letter-spacing: 0.06em; color: var(--text-3); padding: 10px 10px 4px; }
.cp-item {
  width: 100%; display: flex; align-items: center; gap: 10px; padding: 8px 10px; border-radius: 10px; border: 0;
  background: transparent; color: var(--text); cursor: pointer; text-align: left; font-size: 13.5px;
}
.cp-item.on { background: var(--brand-soft); box-shadow: 0 0 0 1px var(--brand-line) inset; }
.cp-item.on > svg { color: var(--brand-2); }
.cp-swatch { width: 16px; height: 16px; border-radius: 5px; flex-shrink: 0; box-shadow: 0 0 0 1px rgba(255, 255, 255, 0.2) inset; }
.cp-label { flex: 1; min-width: 0; font-weight: 550; }
.cp-hint { max-width: 42%; color: var(--text-3); font-size: 12px; flex-shrink: 0; }
.cp-foot { display: flex; align-items: center; gap: 14px; padding: 9px 14px; border-top: 1px solid var(--border); font-size: 12px; color: var(--text-3); }
.cp-foot kbd { margin-right: 3px; }
.cp-link { display: inline-flex; align-items: center; gap: 4px; border: 0; background: transparent; color: var(--text-2); cursor: pointer; font-size: 12px; padding: 2px 6px; border-radius: 6px; }
.cp-link:hover { color: var(--text); background: rgba(148, 163, 184, 0.12); }
@media (max-width: 640px) {
  .cp-mask { padding: 8vh 10px 10px; }
  .cp { max-height: 80vh; }
  .cp-hint { display: none; }
  .cp-input { font-size: 16px; }
  .cp-foot { gap: 8px; }
  .cp-foot > span:nth-child(2) { display: none; }
}
</style>
