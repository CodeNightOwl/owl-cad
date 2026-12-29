/** 高级特征（直接编辑）定义：插入特征与直接编辑共用 */
export interface OpField {
  key: string
  label: string
  def: number | string
  type: 'number' | 'select'
  options?: Array<{ value: string; label: string }>
  step?: number
  hint?: string
  /** 条件显示：仅当 form[key] 的值命中 in / 不命中 notIn 时显示 */
  showIf?: { key: string; in?: string[]; notIn?: string[] }
}

export interface OpDef {
  value: string
  label: string
  hint: string
  /** 分组（下拉框按分组显示 optgroup） */
  group: string
  /** 支持拾取驱动的元素类型：edge 边 / face 任意面 / plane 仅平面 */
  pickOn?: Array<'edge' | 'face' | 'plane'>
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
  { value: 'intersect', label: '相交（取交集）' },
]

const SHELL_DIRS = [
  { value: 'inward', label: '向内（保留外形）' },
  { value: 'outward', label: '向外（外形加厚）' },
]

const PLANES = [
  { value: 'xz', label: 'XZ 平面' },
  { value: 'yz', label: 'YZ 平面' },
  { value: 'xy', label: 'XY 平面' },
]

const AXES = [
  { value: 'z', label: 'Z 轴' },
  { value: 'x', label: 'X 轴' },
  { value: 'y', label: 'Y 轴' },
]

const KEEP_SIDES = [
  { value: 'both', label: '两侧都保留' },
  { value: 'top', label: '保留正侧' },
  { value: 'bottom', label: '保留负侧' },
]

const HOLE_TYPES = [
  { value: 'simple', label: '普通孔' },
  { value: 'counterbore', label: '沉头孔（柱形沉孔）' },
  { value: 'countersink', label: '埋头孔（锥形沉孔）' },
  { value: 'thread', label: '螺纹孔（按底孔建模）' },
  { value: 'tapered', label: '锥形孔（锥销/沉孔）' },
]

const DRAFT_FACES = [
  { value: 'vertical', label: '垂直脱模方向的全部侧面' },
  { value: 'all', label: '全部平面/圆柱面/圆锥面' },
  { value: 'pick', label: '拾取的面（需在主视图拾取）' },
]

const DRAFT_DIRS = [
  { value: '+z', label: '+Z 方向' },
  { value: '-z', label: '-Z 方向' },
  { value: '+x', label: '+X 方向' },
  { value: '-x', label: '-X 方向' },
  { value: '+y', label: '+Y 方向' },
  { value: '-y', label: '-Y 方向' },
]

const DRAFT_NEUTRAL = [
  { value: 'bottom', label: '底面（最小端）' },
  { value: 'top', label: '顶面（最大端）' },
  { value: 'mid', label: '中间对称面' },
]

export const OP_DEFS: OpDef[] = [
  // ── 边 / 孔 / 壳 ──
  {
    value: 'fillet', label: '倒圆角 Fillet', group: '圆角 · 倒角 · 孔 · 壳',
    hint: '对选中的边倒圆角（拾取边或带最近边的面后自动定位）',
    pickOn: ['edge', 'face'],
    fields: [
      { key: 'selector', label: '边选择', def: 'vertical', type: 'select', options: SEL_EDGE },
      { key: 'radius', label: '半径 mm', def: 2, type: 'number', step: 0.5 },
    ],
  },
  {
    value: 'chamfer', label: '倒角 Chamfer', group: '圆角 · 倒角 · 孔 · 壳',
    hint: '对选中的边切斜角；第二个距离大于 0 时为非对称倒角',
    pickOn: ['edge', 'face'],
    fields: [
      { key: 'selector', label: '边选择', def: 'vertical', type: 'select', options: SEL_EDGE },
      { key: 'length', label: '倒角距离 mm', def: 2, type: 'number', step: 0.5 },
      { key: 'length2', label: '另一面距离 mm（0=对称）', def: 0, type: 'number', step: 0.5 },
    ],
  },
  {
    value: 'hole', label: '打孔 Hole', group: '圆角 · 倒角 · 孔 · 壳',
    hint: '从拾取平面（或坐标点）向实体内部钻孔：普通孔 / 沉头孔 / 埋头孔 / 螺纹孔 / 锥形孔，可盲孔或通孔',
    pickOn: ['plane'],
    fields: [
      { key: 'type', label: '孔类型', def: 'simple', type: 'select', options: HOLE_TYPES },
      { key: 'd', label: '孔径 mm', def: 6, type: 'number', step: 0.5 },
      { key: 'through', label: '通孔', def: 'no', type: 'select', options: [{ value: 'no', label: '盲孔（按深度）' }, { value: 'yes', label: '通孔（打穿实体）' }] },
      { key: 'depth', label: '深度 mm', def: 10, type: 'number', step: 1, showIf: { key: 'through', notIn: ['yes'] } },
      { key: 'cb_d', label: '沉头直径 mm', def: 10, type: 'number', step: 0.5, showIf: { key: 'type', in: ['counterbore'] } },
      { key: 'cb_depth', label: '沉头深度 mm', def: 3, type: 'number', step: 0.5, showIf: { key: 'type', in: ['counterbore'] } },
      { key: 'cs_d', label: '埋头直径 mm', def: 12, type: 'number', step: 0.5, showIf: { key: 'type', in: ['countersink'] } },
      { key: 'cs_angle', label: '埋头锥角 °', def: 90, type: 'number', step: 5, showIf: { key: 'type', in: ['countersink'] } },
      { key: 'pitch', label: '螺距 mm', def: 1.25, type: 'number', step: 0.25, showIf: { key: 'type', in: ['thread'] } },
      { key: 'taper', label: '锥角 °（半锥角）', def: 5, type: 'number', step: 0.5, showIf: { key: 'type', in: ['tapered'] } },
      { key: 'axis', label: '轴向', def: 'z', type: 'select', options: AXES },
      { key: 'x', label: 'X', def: 0, type: 'number' },
      { key: 'y', label: 'Y', def: 0, type: 'number' },
      { key: 'z', label: 'Z', def: 0, type: 'number' },
    ],
  },
  {
    value: 'shell', label: '抽壳 Shell', group: '圆角 · 倒角 · 孔 · 壳',
    hint: '按壁厚掏空实体（向内或向外加厚），可打开顶面/底面或直接以拾取的面作为开口',
    pickOn: ['face'],
    fields: [
      { key: 't', label: '壁厚 mm', def: 2, type: 'number', step: 0.5 },
      { key: 'direction', label: '偏置方向', def: 'inward', type: 'select', options: SHELL_DIRS },
      { key: 'opening', label: '开口', def: 'top', type: 'select', options: [
        { value: 'top', label: '顶面' }, { value: 'bottom', label: '底面' },
        { value: 'both', label: '上下都开' }, { value: 'none', label: '封闭' },
        { value: 'pick', label: '拾取的面（按法向开孔）' },
      ] },
    ],
  },
  {
    value: 'delete_blend', label: '删除圆角/倒角 Delete Blend', group: '圆角 · 倒角 · 孔 · 壳',
    hint: '拾取圆角面（圆柱面）或倒角面（平面），恢复为原来的尖角',
    pickOn: ['face'],
    fields: [
      { key: 'x', label: '点 X', def: 0, type: 'number' },
      { key: 'y', label: '点 Y', def: 0, type: 'number' },
      { key: 'z', label: '点 Z', def: 0, type: 'number' },
    ],
  },
  {
    value: 'resize_blend', label: '调整圆角/倒角 Resize Blend', group: '圆角 · 倒角 · 孔 · 壳',
    hint: '拾取圆角面或倒角面并修改尺寸：圆角用半径，倒角用倒角距离',
    pickOn: ['face'],
    fields: [
      { key: 'r', label: '圆角半径 mm（拾取圆角面时生效）', def: 2, type: 'number', step: 0.5 },
      { key: 'length', label: '倒角距离 mm（拾取倒角面时生效）', def: 2, type: 'number', step: 0.5 },
      { key: 'length2', label: '倒角另一面距离 mm（0=对称）', def: 0, type: 'number', step: 0.5 },
      { key: 'x', label: '点 X', def: 0, type: 'number' },
      { key: 'y', label: '点 Y', def: 0, type: 'number' },
      { key: 'z', label: '点 Z', def: 0, type: 'number' },
    ],
  },
  {
    value: 'variable_fillet', label: '可变半径圆角 Variable Fillet', group: '圆角 · 倒角 · 孔 · 壳',
    hint: '沿拾取的直线边做变半径圆角：从起点半径 r1 渐变到终点半径 r2',
    pickOn: ['edge'],
    fields: [
      { key: 'r1', label: '起点半径 mm', def: 1, type: 'number', step: 0.5 },
      { key: 'r2', label: '终点半径 mm', def: 4, type: 'number', step: 0.5 },
      { key: 'x', label: '点 X', def: 0, type: 'number' },
      { key: 'y', label: '点 Y', def: 0, type: 'number' },
      { key: 'z', label: '点 Z', def: 0, type: 'number' },
    ],
  },
  {
    value: 'blend_faces', label: '面倒圆 Blend Faces', group: '圆角 · 倒角 · 孔 · 壳',
    hint: '依次拾取两个相邻的面，在它们的公共边上生成圆角过渡（面间圆角）',
    pickOn: ['face'],
    fields: [
      { key: 'radius', label: '半径 mm', def: 2, type: 'number', step: 0.5 },
      { key: 'x1', label: '第 1 面点 X', def: 0, type: 'number' },
      { key: 'y1', label: '第 1 面点 Y', def: 0, type: 'number' },
      { key: 'z1', label: '第 1 面点 Z', def: 0, type: 'number' },
      { key: 'x2', label: '第 2 面点 X', def: 0, type: 'number' },
      { key: 'y2', label: '第 2 面点 Y', def: 0, type: 'number' },
      { key: 'z2', label: '第 2 面点 Z', def: 0, type: 'number' },
    ],
  },
  // ── 面编辑 ──
  {
    value: 'move_face', label: '移动面 Move Face', group: '面编辑',
    hint: '按任意矢量平移拾取的面：平面沿其法向分量移动，完整圆柱孔/凸台按矢量整体平移',
    pickOn: ['face'],
    fields: [
      { key: 'dx', label: '移动 X 分量 mm', def: 0, type: 'number', step: 1 },
      { key: 'dy', label: '移动 Y 分量 mm', def: 0, type: 'number', step: 1 },
      { key: 'dz', label: '移动 Z 分量 mm', def: 0, type: 'number', step: 1 },
      { key: 'x', label: '点 X', def: 0, type: 'number' },
      { key: 'y', label: '点 Y', def: 0, type: 'number' },
      { key: 'z', label: '点 Z', def: 0, type: 'number' },
    ],
  },
  {
    value: 'copy_face', label: '复制面（粘贴）Copy Face', group: '面编辑',
    hint: '复制拾取的平面并按位移粘贴到新位置，再沿法向加料或切除一定厚度',
    pickOn: ['plane'],
    fields: [
      { key: 'dx', label: '位移 X mm', def: 0, type: 'number', step: 1 },
      { key: 'dy', label: '位移 Y mm', def: 0, type: 'number', step: 1 },
      { key: 'dz', label: '位移 Z mm', def: 0, type: 'number', step: 1 },
      { key: 'thickness', label: '厚度/深度 mm（沿法向，正值加料方向）', def: 5, type: 'number', step: 1 },
      { key: 'mode', label: '粘贴方式', def: 'add', type: 'select', options: [
        { value: 'add', label: '加料（合并）' }, { value: 'subtract', label: '切除' },
      ] },
      { key: 'x', label: '点 X', def: 0, type: 'number' },
      { key: 'y', label: '点 Y', def: 0, type: 'number' },
      { key: 'z', label: '点 Z', def: 0, type: 'number' },
    ],
  },
  {
    value: 'push_pull', label: '推拉面 Push/Pull', group: '面编辑',
    hint: '把拾取的平面沿法线偏移（正值为长出、负值为切除）',
    pickOn: ['face'],
    fields: [
      { key: 'delta', label: '偏移 mm（负值为切除）', def: 2, type: 'number', step: 0.5 },
      { key: 'x', label: '点 X', def: 0, type: 'number' },
      { key: 'y', label: '点 Y', def: 0, type: 'number' },
      { key: 'z', label: '点 Z', def: 0, type: 'number' },
    ],
  },
  {
    value: 'draft', label: '拔模 Draft', group: '面编辑',
    hint: '给侧面或拾取的面增加拔模斜度；脱模方向与中性面可调',
    pickOn: ['face'],
    fields: [
      { key: 'angle', label: '角度 °（正=向内收）', def: 2, type: 'number', step: 0.5 },
      { key: 'selector', label: '面选择', def: 'vertical', type: 'select', options: DRAFT_FACES },
      { key: 'dir', label: '脱模方向', def: '+z', type: 'select', options: DRAFT_DIRS },
      { key: 'neutral', label: '中性面', def: 'bottom', type: 'select', options: DRAFT_NEUTRAL },
      { key: 'x', label: '点 X', def: 0, type: 'number' },
      { key: 'y', label: '点 Y', def: 0, type: 'number' },
      { key: 'z', label: '点 Z', def: 0, type: 'number' },
    ],
  },
  {
    value: 'replace_face', label: '替换面 Replace Face', group: '面编辑',
    hint: '把拾取的平面替换到沿该轴的新位置（可向外延伸或向内切除）',
    pickOn: ['plane'],
    fields: [
      { key: 'axis', label: '方向轴', def: 'z', type: 'select', options: AXES },
      { key: 'offset', label: '目标位置 mm（从原点量起）', def: '', type: 'number', hint: '留空则使用拾取点在该轴上的坐标' },
      { key: 'x', label: '点 X', def: 0, type: 'number' },
      { key: 'y', label: '点 Y', def: 0, type: 'number' },
      { key: 'z', label: '点 Z', def: 0, type: 'number' },
    ],
  },
  {
    value: 'offset_region', label: '偏置区域 Offset Region', group: '面编辑',
    hint: '偏移拾取的平面（同推拉）或完整圆柱面（改变孔/凸台半径：正=沿面外法向，孔变小/凸台变大）',
    pickOn: ['face'],
    fields: [
      { key: 'delta', label: '偏移 mm（负值反向）', def: 1, type: 'number', step: 0.5 },
      { key: 'x', label: '点 X', def: 0, type: 'number' },
      { key: 'y', label: '点 Y', def: 0, type: 'number' },
      { key: 'z', label: '点 Z', def: 0, type: 'number' },
    ],
  },
  {
    value: 'thicken_face', label: '曲面加厚 Thicken Face', group: '面编辑',
    hint: '把拾取的任意面（平面/圆柱/圆角/球面等曲面）沿法向加厚成实体并合并或切除：正厚度沿面外法向（凸台面/外表面加料，孔壁缩孔），负厚度沿面内法向（压凹/减薄）',
    pickOn: ['face'],
    fields: [
      { key: 'depth', label: '厚度 mm（正=沿面外法向，负=沿面内法向）', def: 2, type: 'number', step: 0.5 },
      { key: 'mode', label: '方式', def: 'add', type: 'select', options: [
        { value: 'add', label: '合并（加料 / 孔壁缩孔）' }, { value: 'subtract', label: '切除（压凹 / 减薄）' },
      ] },
      { key: 'x', label: '点 X', def: 0, type: 'number' },
      { key: 'y', label: '点 Y', def: 0, type: 'number' },
      { key: 'z', label: '点 Z', def: 0, type: 'number' },
    ],
  },
  {
    value: 'rotate_face', label: '旋转面（倾斜）Rotate Face', group: '面编辑',
    hint: '让拾取的平面绕通过拾取点的坐标轴旋转一个角度（右手法则，相邻面自动延伸/修剪）',
    pickOn: ['plane'],
    fields: [
      { key: 'axis', label: '旋转轴', def: 'y', type: 'select', options: AXES },
      { key: 'angle', label: '角度 °（右手法则）', def: 10, type: 'number', step: 5 },
      { key: 'x', label: '点 X', def: 0, type: 'number' },
      { key: 'y', label: '点 Y', def: 0, type: 'number' },
      { key: 'z', label: '点 Z', def: 0, type: 'number' },
    ],
  },
  {
    value: 'delete_face', label: '删除面（自动愈合）Delete Face', group: '面编辑',
    hint: '拾取要移除的面并自动愈合相邻面：支持通孔/盲孔/凸台/圆角/倒角等规则特征',
    pickOn: ['face'],
    fields: [
      { key: 'x', label: '点 X', def: 0, type: 'number' },
      { key: 'y', label: '点 Y', def: 0, type: 'number' },
      { key: 'z', label: '点 Z', def: 0, type: 'number' },
    ],
  },
  // ── 边编辑 · 钣金 ──
  {
    value: 'move_edge', label: '移动边 Move Edge', group: '边编辑 · 钣金',
    hint: '把拾取的直线边（两个平面的交线）按矢量平移，相邻两个平面随之延伸或修剪',
    pickOn: ['edge'],
    fields: [
      { key: 'dx', label: '移动 X 分量 mm', def: 0, type: 'number', step: 1 },
      { key: 'dy', label: '移动 Y 分量 mm', def: 0, type: 'number', step: 1 },
      { key: 'dz', label: '移动 Z 分量 mm', def: 0, type: 'number', step: 1 },
      { key: 'x', label: '点 X', def: 0, type: 'number' },
      { key: 'y', label: '点 Y', def: 0, type: 'number' },
      { key: 'z', label: '点 Z', def: 0, type: 'number' },
    ],
  },
  {
    value: 'offset_edge', label: '偏置边 Offset Edge', group: '边编辑 · 钣金',
    hint: '把拾取的直线边沿相邻两平面的角平分线方向偏移指定距离（负值反向）',
    pickOn: ['edge'],
    fields: [
      { key: 'distance', label: '偏置距离 mm（负值反向）', def: 2, type: 'number', step: 0.5 },
      { key: 'x', label: '点 X', def: 0, type: 'number' },
      { key: 'y', label: '点 Y', def: 0, type: 'number' },
      { key: 'z', label: '点 Z', def: 0, type: 'number' },
    ],
  },
  {
    value: 'sheet_flange', label: '边法兰（钣金折边）Sheet Flange', group: '边编辑 · 钣金',
    hint: '沿拾取的板面直线边生成折弯法兰：自动识别板厚，可设长度与折弯角度（0=共面向外延伸，90=垂直折边）',
    pickOn: ['edge'],
    fields: [
      { key: 'length', label: '法兰长度 mm', def: 20, type: 'number', step: 1 },
      { key: 'angle', label: '折弯角度 °', def: 90, type: 'number', step: 5 },
      { key: 'thickness', label: '板厚 mm（0=自动识别）', def: 0, type: 'number', step: 0.5 },
      { key: 'x', label: '点 X', def: 0, type: 'number' },
      { key: 'y', label: '点 Y', def: 0, type: 'number' },
      { key: 'z', label: '点 Z', def: 0, type: 'number' },
    ],
  },
  // ── 放样 · 扫掠 ──
  {
    value: 'loft_faces', label: '面间放样/混合 Loft', group: '放样 · 扫掠',
    hint: '依次拾取两个平面截面（可位于同一或不同实体上），在它们的外轮廓之间生成放样/混合过渡体并合并或切除（设计上相当于 UG 的通过曲线组/边界混合的简化版）',
    pickOn: ['plane', 'face'],
    fields: [
      { key: 'ruled', label: '过渡方式', def: 'no', type: 'select', options: [
        { value: 'no', label: '平滑过渡' }, { value: 'yes', label: '直纹过渡（折线）' },
      ] },
      { key: 'mode', label: '方式', def: 'add', type: 'select', options: [
        { value: 'add', label: '合并（加料）' }, { value: 'subtract', label: '切除' },
      ] },
      { key: 'x1', label: '截面 1 点 X', def: 0, type: 'number' },
      { key: 'y1', label: '截面 1 点 Y', def: 0, type: 'number' },
      { key: 'z1', label: '截面 1 点 Z', def: 0, type: 'number' },
      { key: 'x2', label: '截面 2 点 X', def: 0, type: 'number' },
      { key: 'y2', label: '截面 2 点 Y', def: 0, type: 'number' },
      { key: 'z2', label: '截面 2 点 Z', def: 0, type: 'number' },
    ],
  },
  {
    value: 'sweep_along', label: '沿边扫掠/沿曲线扫描 Sweep along Edge', group: '放样 · 扫掠',
    hint: '拾取一个平面作为截面 + 拾取一条边作为路径：路径自动沿相切的连续边（含圆弧、圆环、多段边链）延伸，截面自动对齐路径起点并垂直起点切线扫掠成实体',
    pickOn: ['face', 'edge'],
    fields: [
      { key: 'mode', label: '方式', def: 'add', type: 'select', options: [
        { value: 'add', label: '合并（加料）' }, { value: 'subtract', label: '切除' },
      ] },
      { key: 'scale', label: '末端截面缩放比例（1=等截面）', def: 1, type: 'number', step: 0.1 },
      { key: 'x1', label: '截面（面）点 X', def: 0, type: 'number' },
      { key: 'y1', label: '截面（面）点 Y', def: 0, type: 'number' },
      { key: 'z1', label: '截面（面）点 Z', def: 0, type: 'number' },
      { key: 'x2', label: '路径（边）点 X', def: 0, type: 'number' },
      { key: 'y2', label: '路径（边）点 Y', def: 0, type: 'number' },
      { key: 'z2', label: '路径（边）点 Z', def: 0, type: 'number' },
    ],
  },
  // ── 镜像 · 阵列 · 分割 ──
  {
    value: 'pattern_face', label: '阵列面 / 镜像面 Pattern Face', group: '镜像 · 阵列 · 分割',
    hint: '拾取完整圆柱孔或圆柱凸台侧面，按线性/圆周/镜像复制该特征（孔自动按通孔/盲孔延伸，凸台自动合并）',
    pickOn: ['face'],
    fields: [
      { key: 'mode', label: '阵列方式', def: 'linear', type: 'select', options: [
        { value: 'linear', label: '线性阵列' }, { value: 'circular', label: '圆周阵列' }, { value: 'mirror', label: '镜像' },
      ] },
      { key: 'count', label: '实例总数（含原特征）', def: 2, type: 'number', step: 1, showIf: { key: 'mode', in: ['linear', 'circular'] } },
      { key: 'dx', label: '步距 X mm', def: 20, type: 'number', showIf: { key: 'mode', in: ['linear'] } },
      { key: 'dy', label: '步距 Y mm', def: 0, type: 'number', showIf: { key: 'mode', in: ['linear'] } },
      { key: 'dz', label: '步距 Z mm', def: 0, type: 'number', showIf: { key: 'mode', in: ['linear'] } },
      { key: 'axis', label: '圆周阵列轴', def: 'z', type: 'select', options: AXES, showIf: { key: 'mode', in: ['circular'] } },
      { key: 'cx', label: '中心 X mm', def: 0, type: 'number', showIf: { key: 'mode', in: ['circular'] } },
      { key: 'cy', label: '中心 Y mm', def: 0, type: 'number', showIf: { key: 'mode', in: ['circular'] } },
      { key: 'cz', label: '中心 Z mm', def: 0, type: 'number', showIf: { key: 'mode', in: ['circular'] } },
      { key: 'angle', label: '总角度 °', def: 360, type: 'number', step: 15, showIf: { key: 'mode', in: ['circular'] } },
      { key: 'plane', label: '镜像基准面', def: 'yz', type: 'select', options: PLANES, showIf: { key: 'mode', in: ['mirror'] } },
      { key: 'offset', label: '基准面偏移 mm', def: 0, type: 'number', step: 1, showIf: { key: 'mode', in: ['mirror'] } },
      { key: 'x', label: '点 X', def: 0, type: 'number' },
      { key: 'y', label: '点 Y', def: 0, type: 'number' },
      { key: 'z', label: '点 Z', def: 0, type: 'number' },
    ],
  },
  {
    value: 'mirror', label: '镜像 Mirror', group: '镜像 · 阵列 · 分割',
    hint: '相对基准面（或拾取的平面）镜像；可选是否保留原实体',
    pickOn: ['plane'],
    fields: [
      { key: 'plane', label: '基准面', def: 'yz', type: 'select', options: PLANES },
      { key: 'offset', label: '基准面偏移 mm', def: 0, type: 'number', step: 1 },
      { key: 'keep_orig', label: '原实体', def: 'yes', type: 'select', options: [{ value: 'yes', label: '保留并合并' }, { value: 'no', label: '只保留镜像体' }] },
    ],
  },
  {
    value: 'pattern_linear', label: '线性阵列', group: '镜像 · 阵列 · 分割',
    hint: '沿方向复制现有模型',
    fields: [
      { key: 'dx', label: '步距 X', def: 20, type: 'number' },
      { key: 'dy', label: '步距 Y', def: 0, type: 'number' },
      { key: 'dz', label: '步距 Z', def: 0, type: 'number' },
      { key: 'count', label: '数量', def: 2, type: 'number', step: 1 },
    ],
  },
  {
    value: 'pattern_circular', label: '圆周阵列', group: '镜像 · 阵列 · 分割',
    hint: '绕 (cx,cy) 轴旋转复制',
    fields: [
      { key: 'count', label: '数量', def: 6, type: 'number', step: 1 },
      { key: 'cx', label: '中心 X', def: 0, type: 'number' },
      { key: 'cy', label: '中心 Y', def: 0, type: 'number' },
      { key: 'angle', label: '总角度 °', def: 360, type: 'number', step: 15 },
    ],
  },
  {
    value: 'split', label: '分割体 Split', group: '镜像 · 阵列 · 分割',
    hint: '用基准面（或拾取的平面）把实体切成两块，可选保留哪一侧',
    pickOn: ['plane'],
    fields: [
      { key: 'plane', label: '基准面', def: 'xz', type: 'select', options: PLANES },
      { key: 'offset', label: '基准面偏移 mm', def: 0, type: 'number', step: 1 },
      { key: 'keep', label: '保留', def: 'both', type: 'select', options: KEEP_SIDES },
    ],
  },
  {
    value: 'trim', label: '修剪体 Trim', group: '镜像 · 阵列 · 分割',
    hint: '用基准面（或拾取的平面）裁掉实体的一侧',
    pickOn: ['plane'],
    fields: [
      { key: 'plane', label: '基准面', def: 'xz', type: 'select', options: PLANES },
      { key: 'offset', label: '基准面偏移 mm', def: 0, type: 'number', step: 1 },
      { key: 'keep', label: '保留', def: 'top', type: 'select', options: KEEP_SIDES },
    ],
  },
  // ── 变形与定位 ──
  {
    value: 'scale', label: '缩放体 Scale', group: '变形 · 定位',
    hint: '按各轴比例缩放实体（相对包围盒中心或原点）',
    fields: [
      { key: 'sx', label: 'X 比例', def: 1, type: 'number', step: 0.1 },
      { key: 'sy', label: 'Y 比例', def: 1, type: 'number', step: 0.1 },
      { key: 'sz', label: 'Z 比例', def: 1, type: 'number', step: 0.1 },
      { key: 'about', label: '缩放中心', def: 'center', type: 'select', options: [{ value: 'center', label: '包围盒中心' }, { value: 'origin', label: '原点' }] },
    ],
  },
  {
    value: 'offset_body', label: '整体偏置 / 加厚 Offset', group: '变形 · 定位',
    hint: '对实体整体做等距偏置：正值为加厚外扩，负值为向内收缩',
    fields: [
      { key: 'delta', label: '偏置量 mm（正=加厚，负=收缩）', def: 2, type: 'number', step: 0.5 },
    ],
  },
  {
    value: 'move_body', label: '平移 Move', group: '变形 · 定位',
    hint: '沿 X/Y/Z 移动整个实体',
    fields: [
      { key: 'dx', label: 'X 位移 mm', def: 0, type: 'number', step: 1 },
      { key: 'dy', label: 'Y 位移 mm', def: 0, type: 'number', step: 1 },
      { key: 'dz', label: 'Z 位移 mm', def: 0, type: 'number', step: 1 },
    ],
  },
  {
    value: 'rotate_body', label: '旋转 Rotate', group: '变形 · 定位',
    hint: '绕通过指定中心的坐标轴旋转整个实体',
    fields: [
      { key: 'axis', label: '旋转轴', def: 'z', type: 'select', options: AXES },
      { key: 'angle', label: '角度 °', def: 90, type: 'number', step: 5 },
      { key: 'px', label: '中心 X', def: 0, type: 'number' },
      { key: 'py', label: '中心 Y', def: 0, type: 'number' },
      { key: 'pz', label: '中心 Z', def: 0, type: 'number' },
    ],
  },
  // ── 布尔 · 筋板 · 清理 ──
  {
    value: 'boolean_box', label: '布尔方块', group: '布尔 · 筋板 · 清理',
    hint: '加料、切除或取交集一个长方体（中心位于 x,y,z）',
    pickOn: ['edge', 'face', 'plane'],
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
    value: 'boolean_cylinder', label: '布尔圆柱', group: '布尔 · 筋板 · 清理',
    hint: '加料、切除或取交集一个圆柱（底面中心位于 x,y,z）',
    pickOn: ['edge', 'face', 'plane'],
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
    value: 'boolean_cone', label: '布尔圆锥/圆台', group: '布尔 · 筋板 · 清理',
    hint: '加料、切除或取交集一个圆锥/圆台（底面中心位于 x,y,z，沿 +Z 生长；顶径 0 为尖锥）',
    pickOn: ['edge', 'face', 'plane'],
    fields: [
      { key: 'x', label: 'X', def: 0, type: 'number' },
      { key: 'y', label: 'Y', def: 0, type: 'number' },
      { key: 'z', label: 'Z', def: 0, type: 'number' },
      { key: 'd', label: '底径 mm', def: 10, type: 'number' },
      { key: 'd2', label: '顶径 mm（0=尖顶）', def: 0, type: 'number' },
      { key: 'h', label: '高度 mm', def: 20, type: 'number' },
      { key: 'mode', label: '方式', def: 'subtract', type: 'select', options: MODES },
    ],
  },
  {
    value: 'rib', label: '筋板 Rib', group: '布尔 · 筋板 · 清理',
    hint: '在实体上生成三角形加强筋（加料或切除）',
    fields: [
      { key: 'x', label: '起点 X', def: 0, type: 'number' },
      { key: 'y', label: '起点 Y', def: 0, type: 'number' },
      { key: 'z', label: '起点 Z', def: 0, type: 'number' },
      { key: 'length', label: '底边长 mm', def: 20, type: 'number', step: 1 },
      { key: 'height', label: '高度 mm', def: 10, type: 'number', step: 1 },
      { key: 'width', label: '厚度 mm', def: 4, type: 'number', step: 0.5 },
      { key: 'axis', label: '延伸方向', def: 'x', type: 'select', options: [{ value: 'x', label: '沿 X 轴（筋在 XZ 面）' }, { value: 'y', label: '沿 Y 轴（筋在 YZ 面）' }] },
      { key: 'mode', label: '方式', def: 'add', type: 'select', options: [{ value: 'add', label: '加料（合并）' }, { value: 'subtract', label: '切除' }] },
    ],
  },
  {
    value: 'explode', label: '分解 Explode', group: '布尔 · 筋板 · 清理',
    hint: '把多个实体沿 X 轴散开',
    fields: [{ key: 'dx', label: '间距 mm', def: 30, type: 'number' }],
  },
  {
    value: 'merge', label: '合并 Merge', group: '布尔 · 筋板 · 清理',
    hint: '把多个实体布尔合并为一个',
    fields: [],
  },
  {
    value: 'simplify_body', label: '简化体（移除孔/圆角）Simplify Body', group: '布尔 · 筋板 · 清理',
    hint: '批量自动移除直径不大于阈值的小孔/凸台和半径不大于阈值的圆角倒角，适合清理导入模型',
    fields: [
      { key: 'max_hole_d', label: '最大移除孔径 mm（0=不移除孔/凸台）', def: 10, type: 'number', step: 1 },
      { key: 'max_blend_r', label: '最大移除圆角半径 mm（0=不移除圆角）', def: 3, type: 'number', step: 0.5 },
    ],
  },
  {
    value: 'clean', label: '清理几何 Clean', group: '布尔 · 筋板 · 清理',
    hint: '清理实体上多余的共面/共边（去毛刺、合并同面），不改变外形',
    fields: [],
  },
]

export const OP_GROUPS: string[] = (() => {
  const out: string[] = []
  for (const o of OP_DEFS) if (!out.includes(o.group)) out.push(o.group)
  return out
})()

export function findOp(kind: string): OpDef {
  return OP_DEFS.find((o) => o.value === kind) || OP_DEFS[0]
}

export function defaultForm(def: OpDef): Record<string, string> {
  const out: Record<string, string> = {}
  for (const f of def.fields) out[f.key] = String(f.def)
  return out
}

/** 按 showIf 条件过滤当前应显示的字段 */
export function fieldVisible(f: OpField, form: Record<string, string>): boolean {
  const c = f.showIf
  if (!c) return true
  const v = String(form[c.key] ?? '')
  if (c.in && !c.in.includes(v)) return false
  if (c.notIn && c.notIn.includes(v)) return false
  return true
}

export function visibleFields(def: OpDef, form: Record<string, string>): OpField[] {
  return def.fields.filter((f) => fieldVisible(f, form))
}

/** 把表单里的字符串值按需转换（隐藏的字段不提交） */
export function collectParams(def: OpDef, form: Record<string, string>): Record<string, unknown> {
  const out: Record<string, unknown> = {}
  for (const f of def.fields) {
    if (!fieldVisible(f, form)) continue
    const raw = form[f.key]
    if (raw === undefined || raw === null || raw === '') continue
    if (f.type === 'number') {
      const n = Number(raw)
      if (Number.isFinite(n)) out[f.key] = n
    } else out[f.key] = raw
  }
  return out
}
