// 轻量双语（简体中文 / English）支持：无第三方依赖，语言持久化到 localStorage
import { ref } from 'vue'

export type Lang = 'zh' | 'en'
const KEY = 'owl_lang'

function detect(): Lang {
  try {
    const v = localStorage.getItem(KEY)
    if (v === 'zh' || v === 'en') return v
  } catch { /* ignore */ }
  try {
    const n = (navigator.language || '').toLowerCase()
    if (n.startsWith('en')) return 'en'
  } catch { /* ignore */ }
  return 'zh'
}

export const lang = ref<Lang>(detect())

function applyHtmlLang(l: Lang) {
  try {
    document.documentElement.lang = l === 'en' ? 'en' : 'zh-CN'
    document.title = l === 'en' ? 'Owl-cad · AI 3D Modeling' : 'Owl-cad · AI 3D 建模'
    const md = document.querySelector('meta[name="description"]')
    if (md) {
      md.setAttribute('content', l === 'en'
        ? 'AI-powered 3D modeling workbench: plastic enclosures, sheet-metal enclosures and mechanical parts — describe what you need, then generate and export STL / STEP / flat patterns / 2D drawings'
        : 'AI 驱动的 3D 建模工作台：塑胶外壳、钣金外壳、机械零件，描述需求即可生成并导出 STL / STEP / 展开图 / 2D 工程图')
    }
  } catch { /* ignore */ }
}
applyHtmlLang(lang.value)

export function setLang(l: Lang) {
  lang.value = l
  applyHtmlLang(l)
  try { localStorage.setItem(KEY, l) } catch { /* ignore */ }
}
export function toggleLang() {
  setLang(lang.value === 'en' ? 'zh' : 'en')
}
export function isEn(): boolean {
  return lang.value === 'en'
}

/** 双语文本：第一个参数为中文，第二个参数为英文 */
export function tr(zh: string, en: string): string {
  return lang.value === 'en' ? en : zh
}
export const t = tr
