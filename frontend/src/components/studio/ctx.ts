import { inject, type InjectionKey, type Ref } from 'vue'
import type { Appearance, PickInfo, PreviewInfo, VersionInfo } from '../../api'
import { tr } from '../../i18n'

/** 打开预览栏时传入的内容 */
export interface StudioPreview {
  preview: PreviewInfo
  /** 预览对应的完整脚本（点击「应用」时提交到 /code/apply） */
  code?: string
  /** 版本说明 */
  note?: string
  /** 版本来源：feature / direct / sketch / config / ai / branch ... */
  source?: string
  /** 预览栏标题 */
  title?: string
  /** 自定义应用接口（例如配置表用 /configs/{id}/apply 以写入配置摘要） */
  apply?: { url: string; body?: Record<string, unknown> }
  /** 是否允许应用（分支预览等不允许直接应用） */
  canApply?: boolean
  /** 应用按钮文案 */
  applyLabel?: string
}

export interface StudioCtx {
  pid: Ref<string>
  version: Ref<number>
  versions: Ref<VersionInfo[]>
  /** 主视图当前拾取到的面/边（可能为空） */
  pick: Ref<PickInfo | null>
  preview(s: StudioPreview): void
  /** 面板内的操作已生成新版本：把结果交给外层刷新项目 */
  applied(r: any): void
  /** 实时预览外观到主 3D 视图 */
  setAppearance(ap: Partial<Appearance> | null): void
}

export const StudioKey: InjectionKey<StudioCtx> = Symbol('owl-studio')

export function useStudio(): StudioCtx {
  const ctx = inject(StudioKey)
  if (!ctx) throw new Error('Studio context missing')
  return ctx
}

/** 统一把后端错误变成可读文本 */
export function errText(e: unknown, fallback?: string): string {
  const anyE = e as any
  if (anyE && typeof anyE.message === 'string' && anyE.message) return anyE.message
  return fallback ?? tr('操作失败', 'Operation failed')
}

/** 重置草稿对象：深拷贝（忽略响应式） */
export function clone<T>(x: T): T {
  return JSON.parse(JSON.stringify(x ?? null)) as T
}
