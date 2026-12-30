// 轻量多语言支持：无第三方依赖，语言持久化到 localStorage
// 新增语言：在 LANGUAGES 中追加一项，并为界面文案补充对应翻译（tr 的第二参数为英文，作为其他语言的回退）
import { ref } from 'vue'

export type Lang = 'zh' | 'en'
const KEY = 'owl_lang'

export interface LanguageOption {
  code: Lang
  /** 本地名称（语言下拉框中显示） */
  native: string
  /** 英文名称 */
  english: string
  /** 短标签（窄屏触发按钮上显示） */
  short: string
  /** html[lang] 属性值 */
  htmlLang: string
  /** 带有该语言文案的切换提示 */
  switchHint: string
}

export const LANGUAGES: LanguageOption[] = [
  { code: 'en', native: 'English', english: 'English', short: 'EN', htmlLang: 'en', switchHint: 'Switch to English' },
  { code: 'zh', native: '简体中文', english: 'Simplified Chinese', short: '中', htmlLang: 'zh-CN', switchHint: '切换到简体中文' },
]

function detect(): Lang {
  try {
    const v = localStorage.getItem(KEY)
    if (v === 'zh' || v === 'en') return v
  } catch { /* ignore */ }
  // 默认英语；用户手动选择其他语言后会持久化到 localStorage
  return 'en'
}

export const lang = ref<Lang>(detect())

export function currentLanguage(): LanguageOption {
  return LANGUAGES.find((l) => l.code === lang.value) || LANGUAGES[0]
}

function applyHtmlLang(l: Lang) {
  try {
    const opt = LANGUAGES.find((x) => x.code === l) || LANGUAGES[0]
    document.documentElement.lang = opt.htmlLang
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
