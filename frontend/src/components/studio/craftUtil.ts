import { onBeforeUnmount, ref } from 'vue'
import { fetchBlob } from '../../api'
import { tr } from '../../i18n'

/** 带鉴权拉取二进制/文本资源并转成 blob URL，组件卸载时自动释放。 */
export function useBlobUrl() {
  const url = ref('')
  const loading = ref(false)
  const error = ref('')
  let cur = ''
  function clear() {
    if (cur) {
      URL.revokeObjectURL(cur)
      cur = ''
    }
    url.value = ''
  }
  async function load(path: string, type?: string) {
    clear()
    loading.value = true
    error.value = ''
    try {
      const blob = await fetchBlob(path)
      cur = URL.createObjectURL(type ? new Blob([blob], { type }) : blob)
      url.value = cur
    } catch (e: any) {
      error.value = e?.message || tr('加载失败', 'Load failed')
    } finally {
      loading.value = false
    }
  }
  function setText(text: string, type: string) {
    clear()
    cur = URL.createObjectURL(new Blob([text], { type }))
    url.value = cur
  }
  onBeforeUnmount(clear)
  return { url, loading, error, load, setText, clear }
}

export function fileToText(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const r = new FileReader()
    r.onload = () => resolve(String(r.result || ''))
    r.onerror = () => reject(new Error(tr('文件读取失败', 'Failed to read file')))
    r.readAsText(file)
  })
}

export function fileToDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const r = new FileReader()
    r.onload = () => resolve(String(r.result || ''))
    r.onerror = () => reject(new Error(tr('文件读取失败', 'Failed to read file')))
    r.readAsDataURL(file)
  })
}

/** 从 <input type=file> 事件取第一个文件并清空 value，便于重复选择同一文件。 */
export function pickFile(e: Event): File | null {
  const el = e.target as HTMLInputElement | null
  const f = el?.files && el.files.length ? el.files[0] : null
  if (el) el.value = ''
  return f
}

export function pct(v: any, digits = 1): string {
  const n = Number(v)
  if (!Number.isFinite(n)) return '—'
  return (n * 100).toFixed(digits) + '%'
}
