// 主题系统：通过 html[data-theme] 切换 CSS 变量
import { reactive } from 'vue'

export interface ThemeDef {
  key: string
  name: string
  desc: string
  nameEn: string
  descEn: string
  colors: string[]
  bg: string
}

export const THEMES: ThemeDef[] = [
  { key: 'aurora', name: '深空极光', desc: '靛蓝 × 青 · 默认', nameEn: 'Deep Space Aurora', descEn: 'Indigo × Cyan · Default', colors: ['#6366f1', '#22d3ee', '#a78bfa'], bg: '#070b16' },
  { key: 'quantum', name: '量子青绿', desc: '翡翠霓虹', nameEn: 'Quantum Teal', descEn: 'Emerald Neon', colors: ['#10b981', '#22d3ee', '#34d399'], bg: '#04120f' },
  { key: 'cyber', name: '赛博紫红', desc: '紫红霓虹', nameEn: 'Cyber Magenta', descEn: 'Magenta Neon', colors: ['#d946ef', '#fb7185', '#8b5cf6'], bg: '#100612' },
  { key: 'holo', name: '全息蓝', desc: '冷蓝 HUD', nameEn: 'Holo Blue', descEn: 'Cool Blue HUD', colors: ['#3b82f6', '#38bdf8', '#60a5fa'], bg: '#050b16' },
]

const KEY = 'cadforge_theme'

export const themeState = reactive({ key: 'aurora' })

function valid(key: string | null | undefined): string {
  return THEMES.some((t) => t.key === key) ? (key as string) : 'aurora'
}

export function getTheme(): string {
  try {
    return valid(localStorage.getItem(KEY))
  } catch {
    return 'aurora'
  }
}

export function applyTheme(key: string) {
  const k = valid(key)
  themeState.key = k
  const el = document.documentElement
  el.dataset.theme = k
  try {
    localStorage.setItem(KEY, k)
  } catch {
    /* ignore */
  }
  const t = THEMES.find((x) => x.key === k)
  const meta = document.querySelector('meta[name="theme-color"]')
  if (meta && t) meta.setAttribute('content', t.bg)
  window.dispatchEvent(new CustomEvent('cadforge-theme', { detail: k }))
}

export function themeLabel(t: ThemeDef, en = false): string {
  return en ? t.nameEn : t.name
}

export function themeDesc(t: ThemeDef, en = false): string {
  return en ? t.descEn : t.desc
}

export function cycleTheme(): string {
  const i = THEMES.findIndex((t) => t.key === themeState.key)
  const next = THEMES[(i + 1) % THEMES.length]
  applyTheme(next.key)
  return next.name
}

export function initTheme() {
  applyTheme(getTheme())
}
