/** 高级特征（直接编辑）定义：插入特征与直接编辑共用 */
export interface OpField {
  key: string
  label: string
  def: number | string
  type: 'number' | 'select'
  options?: Array<{ value: string; label: string }>
  step?: number
  hint?: string
}

export interface OpDef {
  value: string
  label: string
  hint: string
  /** 可空字段（不提交）：默认值也作为占位提示，但不强制填写 */
  fields: OpField[]
}

const SEL_EDGE = [
  { value: 'vertical', label: '竖直边' },
  { value: 'horizontal', label: '水平边' },
  { value: 'top', label: '顶面边' },
  { value: 'bottom', label: '底面边' },
  { value: 'circle', label: '圆边' },
  { value: 'all', label: '全部边' },
]

const MODES = [
  { value: 'subtract', label: '切除' },
  { value: 'add', label: '合并（加料）' },
]

const PLANES = [
  { value: 'xz', label: 'XZ 平面' },
  { value: 'yz', label: 'YZ 平面' },
  { value: 'xy', label: 'XY 平面' },
]

export const OP_DEFS: OpDef[] = [
  {
    value: 'fillet', label: '倒圆角 Fillet', hint: '对选中的边倒圆角',
    fields: [
      { key: 'selector', label: '边选择', def: 'vertical', type: 'select', options: SEL_EDGE },
      { key: 'radius', label: '半径 mm', def: 2, type: 'number', step: 0.5 },
    ],
  },
  {
    value: 'chamfer', label: '倒角 Chamfer', hint: '对选中的边切斜角',
    fields: [
      { key: 'selector', label: '边选择', def: 'vertical', type: 'select', options: SEL_EDGE },
      { key: 'length', label: '倒角距离 mm', def: 2, type: 'number', step: 0.5 },
    ],
  },
  {
    value: 'hole', label: '打孔 Hole', hint: '从 (x,y,z) 沿坐标轴钻圆柱孔',
    fields: [
      { key: 'x', label: 'X', def: 0, type: 'number' },
      { key: 'y', label: 'Y', def: 0, type: 'number' },
      { key: 'z', label: 'Z', def: 0, type: 'number' },
      { key: 'd', label: '孔径 mm', def: 6, type: 'number', step: 0.5 },
      { key: 'depth', label: '深度 mm', def: 10, type: 'number', step: 1 },
      { key: 'axis', label: '轴向', def: 'z', type: 'select', options: [{ value: 'z', label: 'Z 轴' }, { value: 'x', label: 'X 轴' }, { value: 'y', label: 'Y 轴' }] },
    ],
  },
  {
    value: 'shell', label: '抽壳 Shell', hint: '按壁厚掏空实体，可打开顶面/底面',
    fields: [
      { key: 't', label: '壁厚 mm', def: 2, type: 'number', step: 0.5 },
      { key: 'opening', label: '开口', def: 'top', type: 'select', options: [{ value: 'top', label: '顶面' }, { value: 'bottom', label: '底面' }, { value: 'both', label: '上下都开' }, { value: 'none', label: '封闭' }] },
    ],
  },
  {
    value: 'pattern_linear', label: '线性阵列', hint: '沿方向复制现有模型',
    fields: [
      { key: 'dx', label: '步距 X', def: 20, type: 'number' },
      { key: 'dy', label: '步距 Y', def: 0, type: 'number' },
      { key: 'dz', label: '步距 Z', def: 0, type: 'number' },
      { key: 'count', label: '数量', def: 2, type: 'number', step: 1 },
    ],
  },
  {
    value: 'pattern_circular', label: '圆周阵列', hint: '绕 (cx,cy) 轴旋转复制',
    fields: [
      { key: 'count', label: '数量', def: 6, type: 'number', step: 1 },
      { key: 'cx', label: '中心 X', def: 0, type: 'number' },
      { key: 'cy', label: '中心 Y', def: 0, type: 'number' },
      { key: 'angle', label: '总角度 °', def: 360, type: 'number', step: 15 },
    ],
  },
  {
    value: 'mirror', label: '镜像 Mirror', hint: '相对基准面镜像并合并',
    fields: [{ key: 'plane', label: '基准面', def: 'yz', type: 'select', options: PLANES }],
  },
  {
    value: 'boolean_box', label: '布尔方块', hint: '加料或切除一个长方体',
    fields: [
      { key: 'x', label: 'X', def: 0, type: 'number' },
      { key: 'y', label: 'Y', def: 0, type: 'number' },
      { key: 'z', label: 'Z', def: 0, type: 'number' },
      { key: 'l', label: '长 X', def: 20, type: 'number' },
      { key: 'w', label: '宽 Y', def: 20, type: 'number' },
      { key: 'h', label: '高 Z', def: 20, type: 'number' },
      { key: 'mode', label: '方式', def: 'subtract', type: 'select', options: MODES },
    ],
  },
  {
    value: 'boolean_cylinder', label: '布尔圆柱', hint: '加料或切除一个圆柱',
    fields: [
      { key: 'x', label: 'X', def: 0, type: 'number' },
      { key: 'y', label: 'Y', def: 0, type: 'number' },
      { key: 'z', label: 'Z', def: 0, type: 'number' },
      { key: 'd', label: '直径 mm', def: 10, type: 'number' },
      { key: 'h', label: '高度 mm', def: 20, type: 'number' },
      { key: 'mode', label: '方式', def: 'subtract', type: 'select', options: MODES },
    ],
  },
  {
    value: 'push_pull', label: '推拉面 Push/Pull', hint: '把离指定点最近的面沿法线偏移',
    fields: [
      { key: 'x', label: '点 X', def: 0, type: 'number' },
      { key: 'y', label: '点 Y', def: 0, type: 'number' },
      { key: 'z', label: '点 Z', def: 0, type: 'number' },
      { key: 'delta', label: '偏移 mm（负值为切除）', def: 2, type: 'number', step: 0.5 },
    ],
  },
  {
    value: 'explode', label: '分解 Explode', hint: '把多个实体沿 X 轴散开',
    fields: [{ key: 'dx', label: '间距 mm', def: 30, type: 'number' }],
  },
  {
    value: 'merge', label: '合并 Merge', hint: '把多个实体布尔合并为一个',
    fields: [],
  },
  {
    value: 'split', label: '分割 Split', hint: '按基准面切分实体',
    fields: [{ key: 'plane', label: '基准面', def: 'xz', type: 'select', options: PLANES }],
  },
  {
    value: 'draft', label: '拔模 Draft', hint: '给侧面增加拔模斜度',
    fields: [
      { key: 'angle', label: '角度 °', def: 2, type: 'number', step: 0.5 },
      { key: 'selector', label: '面选择', def: 'vertical', type: 'select', options: [{ value: 'vertical', label: '全部面' }, { value: 'side', label: '竖直侧面' }] },
    ],
  },
]

export function findOp(kind: string): OpDef {
  return OP_DEFS.find((o) => o.value === kind) || OP_DEFS[0]
}

export function defaultForm(def: OpDef): Record<string, string> {
  const out: Record<string, string> = {}
  for (const f of def.fields) out[f.key] = String(f.def)
  return out
}

/** 把表单里的字符串值按需转换 */
export function collectParams(def: OpDef, form: Record<string, string>): Record<string, unknown> {
  const out: Record<string, unknown> = {}
  for (const f of def.fields) {
    const raw = form[f.key]
    if (raw === undefined || raw === null || raw === '') continue
    if (f.type === 'number') {
      const n = Number(raw)
      if (Number.isFinite(n)) out[f.key] = n
    } else out[f.key] = raw
  }
  return out
}
