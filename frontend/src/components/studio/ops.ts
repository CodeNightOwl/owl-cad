/** 高级特征（直接编辑）定义：插入特征与直接编辑共用 */
import { tr } from '../../i18n'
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
  { value: 'vertical', get label() { return tr('竖直边', 'Vertical edges') } },
  { value: 'horizontal', get label() { return tr('水平边', 'Horizontal edges') } },
  { value: 'top', get label() { return tr('顶面边', 'Top-face edges') } },
  { value: 'bottom', get label() { return tr('底面边', 'Bottom-face edges') } },
  { value: 'circle', get label() { return tr('圆边', 'Circular edges') } },
  { value: 'all', get label() { return tr('全部边', 'All edges') } },
]

const MODES = [
  { value: 'subtract', get label() { return tr('切除', 'Cut') } },
  { value: 'add', get label() { return tr('合并（加料）', 'Join (add material)') } },
  { value: 'intersect', get label() { return tr('相交（取交集）', 'Intersect (common)') } },
]

const SHELL_DIRS = [
  { value: 'inward', get label() { return tr('向内（保留外形）', 'Inward (keep outer size)') } },
  { value: 'outward', get label() { return tr('向外（外形加厚）', 'Outward (thicken outer)') } },
]

const PLANES = [
  { value: 'xz', get label() { return tr('XZ 平面', 'XZ plane') } },
  { value: 'yz', get label() { return tr('YZ 平面', 'YZ plane') } },
  { value: 'xy', get label() { return tr('XY 平面', 'XY plane') } },
]

const AXES = [
  { value: 'z', get label() { return tr('Z 轴', 'Z axis') } },
  { value: 'x', get label() { return tr('X 轴', 'X axis') } },
  { value: 'y', get label() { return tr('Y 轴', 'Y axis') } },
]

const KEEP_SIDES = [
  { value: 'both', get label() { return tr('两侧都保留', 'Keep both sides') } },
  { value: 'top', get label() { return tr('保留正侧', 'Keep positive side') } },
  { value: 'bottom', get label() { return tr('保留负侧', 'Keep negative side') } },
]

const HOLE_TYPES = [
  { value: 'simple', get label() { return tr('普通孔', 'Simple hole') } },
  { value: 'counterbore', get label() { return tr('沉头孔（柱形沉孔）', 'Counterbore hole') } },
  { value: 'countersink', get label() { return tr('埋头孔（锥形沉孔）', 'Countersink hole') } },
  { value: 'thread', get label() { return tr('螺纹孔（按底孔建模）', 'Threaded hole (tap-drill size)') } },
  { value: 'tapered', get label() { return tr('锥形孔（锥销/沉孔）', 'Tapered hole (taper pin/countersink)') } },
]

const DRAFT_FACES = [
  { value: 'vertical', get label() { return tr('垂直脱模方向的全部侧面', 'All side walls perpendicular to pull direction') } },
  { value: 'all', get label() { return tr('全部平面/圆柱面/圆锥面', 'All planar/cylindrical/conical faces') } },
  { value: 'pick', get label() { return tr('拾取的面（需在主视图拾取）', 'Picked face (pick in main view)') } },
]

const DRAFT_DIRS = [
  { value: '+z', get label() { return tr('+Z 方向', '+Z direction') } },
  { value: '-z', get label() { return tr('-Z 方向', '-Z direction') } },
  { value: '+x', get label() { return tr('+X 方向', '+X direction') } },
  { value: '-x', get label() { return tr('-X 方向', '-X direction') } },
  { value: '+y', get label() { return tr('+Y 方向', '+Y direction') } },
  { value: '-y', get label() { return tr('-Y 方向', '-Y direction') } },
]

const DRAFT_NEUTRAL = [
  { value: 'bottom', get label() { return tr('底面（最小端）', 'Bottom face (small end)') } },
  { value: 'top', get label() { return tr('顶面（最大端）', 'Top face (large end)') } },
  { value: 'mid', get label() { return tr('中间对称面', 'Mid-plane (symmetric)') } },
]

export const OP_DEFS: OpDef[] = [
  // ── 边 / 孔 / 壳 ──
  {
    value: 'fillet', get label() { return tr('倒圆角 Fillet', 'Fillet') }, group: '圆角 · 倒角 · 孔 · 壳',
    get hint() { return tr('对选中的边倒圆角（拾取边或带最近边的面后自动定位）', 'Round the selected edges (auto-located after picking an edge, or a face with its nearest edge)') },
    pickOn: ['edge', 'face'],
    fields: [
      { key: 'selector', get label() { return tr('边选择', 'Edge selection') }, def: 'vertical', type: 'select', options: SEL_EDGE },
      { key: 'radius', get label() { return tr('半径 mm', 'Radius (mm)') }, def: 2, type: 'number', step: 0.5 },
    ],
  },
  {
    value: 'chamfer', get label() { return tr('倒角 Chamfer', 'Chamfer') }, group: '圆角 · 倒角 · 孔 · 壳',
    get hint() { return tr('对选中的边切斜角；第二个距离大于 0 时为非对称倒角', 'Bevel the selected edges; a second distance > 0 gives an asymmetric chamfer') },
    pickOn: ['edge', 'face'],
    fields: [
      { key: 'selector', get label() { return tr('边选择', 'Edge selection') }, def: 'vertical', type: 'select', options: SEL_EDGE },
      { key: 'length', get label() { return tr('倒角距离 mm', 'Chamfer distance (mm)') }, def: 2, type: 'number', step: 0.5 },
      { key: 'length2', get label() { return tr('另一面距离 mm（0=对称）', 'Second-side distance (mm, 0 = symmetric)') }, def: 0, type: 'number', step: 0.5 },
    ],
  },
  {
    value: 'hole', get label() { return tr('打孔 Hole', 'Hole') }, group: '圆角 · 倒角 · 孔 · 壳',
    get hint() { return tr('从拾取平面（或坐标点）向实体内部钻孔：普通孔 / 沉头孔 / 埋头孔 / 螺纹孔 / 锥形孔，可盲孔或通孔', 'Drill into the body from the picked plane (or coordinate point): simple / counterbore / countersink / threaded / tapered, blind or through') },
    pickOn: ['plane'],
    fields: [
      { key: 'type', get label() { return tr('孔类型', 'Hole type') }, def: 'simple', type: 'select', options: HOLE_TYPES },
      { key: 'd', get label() { return tr('孔径 mm', 'Diameter (mm)') }, def: 6, type: 'number', step: 0.5 },
      { key: 'through', get label() { return tr('通孔', 'Through hole') }, def: 'no', type: 'select', options: [{ value: 'no', get label() { return tr('盲孔（按深度）', 'Blind (by depth)') } }, { value: 'yes', get label() { return tr('通孔（打穿实体）', 'Through (all the way)') } }] },
      { key: 'depth', get label() { return tr('深度 mm', 'Depth (mm)') }, def: 10, type: 'number', step: 1, showIf: { key: 'through', notIn: ['yes'] } },
      { key: 'cb_d', get label() { return tr('沉头直径 mm', 'Counterbore diameter (mm)') }, def: 10, type: 'number', step: 0.5, showIf: { key: 'type', in: ['counterbore'] } },
      { key: 'cb_depth', get label() { return tr('沉头深度 mm', 'Counterbore depth (mm)') }, def: 3, type: 'number', step: 0.5, showIf: { key: 'type', in: ['counterbore'] } },
      { key: 'cs_d', get label() { return tr('埋头直径 mm', 'Countersink diameter (mm)') }, def: 12, type: 'number', step: 0.5, showIf: { key: 'type', in: ['countersink'] } },
      { key: 'cs_angle', get label() { return tr('埋头锥角 °', 'Countersink angle (°)') }, def: 90, type: 'number', step: 5, showIf: { key: 'type', in: ['countersink'] } },
      { key: 'pitch', get label() { return tr('螺距 mm', 'Pitch (mm)') }, def: 1.25, type: 'number', step: 0.25, showIf: { key: 'type', in: ['thread'] } },
      { key: 'taper', get label() { return tr('锥角 °（半锥角）', 'Taper angle (°, half-angle)') }, def: 5, type: 'number', step: 0.5, showIf: { key: 'type', in: ['tapered'] } },
      { key: 'axis', get label() { return tr('轴向', 'Axis') }, def: 'z', type: 'select', options: AXES },
      { key: 'x', get label() { return tr('X', 'X') }, def: 0, type: 'number' },
      { key: 'y', get label() { return tr('Y', 'Y') }, def: 0, type: 'number' },
      { key: 'z', get label() { return tr('Z', 'Z') }, def: 0, type: 'number' },
    ],
  },
  {
    value: 'shell', get label() { return tr('抽壳 Shell', 'Shell') }, group: '圆角 · 倒角 · 孔 · 壳',
    get hint() { return tr('按壁厚掏空实体（向内或向外加厚），可打开顶面/底面或直接以拾取的面作为开口', 'Hollow the body by wall thickness (inward or outward), with top/bottom open or the picked face as the opening') },
    pickOn: ['face'],
    fields: [
      { key: 't', get label() { return tr('壁厚 mm', 'Wall thickness (mm)') }, def: 2, type: 'number', step: 0.5 },
      { key: 'direction', get label() { return tr('偏置方向', 'Offset direction') }, def: 'inward', type: 'select', options: SHELL_DIRS },
      { key: 'opening', get label() { return tr('开口', 'Opening') }, def: 'top', type: 'select', options: [
        { value: 'top', get label() { return tr('顶面', 'Top face') } }, { value: 'bottom', get label() { return tr('底面', 'Bottom face') } },
        { value: 'both', get label() { return tr('上下都开', 'Open top & bottom') } }, { value: 'none', get label() { return tr('封闭', 'Closed') } },
        { value: 'pick', get label() { return tr('拾取的面（按法向开孔）', 'Picked face (open along normal)') } },
      ] },
    ],
  },
  {
    value: 'delete_blend', get label() { return tr('删除圆角/倒角 Delete Blend', 'Delete Blend') }, group: '圆角 · 倒角 · 孔 · 壳',
    get hint() { return tr('拾取圆角面（圆柱面）或倒角面（平面），恢复为原来的尖角', 'Pick a fillet face (cylinder) or chamfer face (plane) to restore the original sharp edge') },
    pickOn: ['face'],
    fields: [
      { key: 'x', get label() { return tr('点 X', 'Point X') }, def: 0, type: 'number' },
      { key: 'y', get label() { return tr('点 Y', 'Point Y') }, def: 0, type: 'number' },
      { key: 'z', get label() { return tr('点 Z', 'Point Z') }, def: 0, type: 'number' },
    ],
  },
  {
    value: 'resize_blend', get label() { return tr('调整圆角/倒角 Resize Blend', 'Resize Blend') }, group: '圆角 · 倒角 · 孔 · 壳',
    get hint() { return tr('拾取圆角面或倒角面并修改尺寸：圆角用半径，倒角用倒角距离', 'Pick a fillet or chamfer face and resize it: radius for fillets, distance for chamfers') },
    pickOn: ['face'],
    fields: [
      { key: 'r', get label() { return tr('圆角半径 mm（拾取圆角面时生效）', 'Fillet radius (mm, applies to picked fillet faces)') }, def: 2, type: 'number', step: 0.5 },
      { key: 'length', get label() { return tr('倒角距离 mm（拾取倒角面时生效）', 'Chamfer distance (mm, applies to picked chamfer faces)') }, def: 2, type: 'number', step: 0.5 },
      { key: 'length2', get label() { return tr('倒角另一面距离 mm（0=对称）', 'Chamfer second-side distance (mm, 0 = symmetric)') }, def: 0, type: 'number', step: 0.5 },
      { key: 'x', get label() { return tr('点 X', 'Point X') }, def: 0, type: 'number' },
      { key: 'y', get label() { return tr('点 Y', 'Point Y') }, def: 0, type: 'number' },
      { key: 'z', get label() { return tr('点 Z', 'Point Z') }, def: 0, type: 'number' },
    ],
  },
  {
    value: 'variable_fillet', get label() { return tr('可变半径圆角 Variable Fillet', 'Variable Fillet') }, group: '圆角 · 倒角 · 孔 · 壳',
    get hint() { return tr('沿拾取的直线边做变半径圆角：从起点半径 r1 渐变到终点半径 r2', 'Variable-radius fillet along the picked straight edge: blends from start radius r1 to end radius r2') },
    pickOn: ['edge'],
    fields: [
      { key: 'r1', get label() { return tr('起点半径 mm', 'Start radius (mm)') }, def: 1, type: 'number', step: 0.5 },
      { key: 'r2', get label() { return tr('终点半径 mm', 'End radius (mm)') }, def: 4, type: 'number', step: 0.5 },
      { key: 'x', get label() { return tr('点 X', 'Point X') }, def: 0, type: 'number' },
      { key: 'y', get label() { return tr('点 Y', 'Point Y') }, def: 0, type: 'number' },
      { key: 'z', get label() { return tr('点 Z', 'Point Z') }, def: 0, type: 'number' },
    ],
  },
  {
    value: 'blend_faces', get label() { return tr('面倒圆 Blend Faces', 'Blend Faces') }, group: '圆角 · 倒角 · 孔 · 壳',
    get hint() { return tr('依次拾取两个相邻的面，在它们的公共边上生成圆角过渡（面间圆角）', 'Pick two adjacent faces in turn to create a fillet transition along their shared edge') },
    pickOn: ['face'],
    fields: [
      { key: 'radius', get label() { return tr('半径 mm', 'Radius (mm)') }, def: 2, type: 'number', step: 0.5 },
      { key: 'x1', get label() { return tr('第 1 面点 X', 'Face 1 point X') }, def: 0, type: 'number' },
      { key: 'y1', get label() { return tr('第 1 面点 Y', 'Face 1 point Y') }, def: 0, type: 'number' },
      { key: 'z1', get label() { return tr('第 1 面点 Z', 'Face 1 point Z') }, def: 0, type: 'number' },
      { key: 'x2', get label() { return tr('第 2 面点 X', 'Face 2 point X') }, def: 0, type: 'number' },
      { key: 'y2', get label() { return tr('第 2 面点 Y', 'Face 2 point Y') }, def: 0, type: 'number' },
      { key: 'z2', get label() { return tr('第 2 面点 Z', 'Face 2 point Z') }, def: 0, type: 'number' },
    ],
  },
  // ── 面编辑 ──
  {
    value: 'move_face', get label() { return tr('移动面 Move Face', 'Move Face') }, group: '面编辑',
    get hint() { return tr('按任意矢量平移拾取的面：平面沿其法向分量移动，完整圆柱孔/凸台按矢量整体平移', 'Translate the picked face by any vector: planar faces move along their normal component, full cylindrical holes/bosses move as a whole') },
    pickOn: ['face'],
    fields: [
      { key: 'dx', get label() { return tr('移动 X 分量 mm', 'Move X (mm)') }, def: 0, type: 'number', step: 1 },
      { key: 'dy', get label() { return tr('移动 Y 分量 mm', 'Move Y (mm)') }, def: 0, type: 'number', step: 1 },
      { key: 'dz', get label() { return tr('移动 Z 分量 mm', 'Move Z (mm)') }, def: 0, type: 'number', step: 1 },
      { key: 'x', get label() { return tr('点 X', 'Point X') }, def: 0, type: 'number' },
      { key: 'y', get label() { return tr('点 Y', 'Point Y') }, def: 0, type: 'number' },
      { key: 'z', get label() { return tr('点 Z', 'Point Z') }, def: 0, type: 'number' },
    ],
  },
  {
    value: 'copy_face', get label() { return tr('复制面（粘贴）Copy Face', 'Copy Face (Paste)') }, group: '面编辑',
    get hint() { return tr('复制拾取的平面并按位移粘贴到新位置，再沿法向加料或切除一定厚度', 'Copy the picked planar face, paste it at the offset location, then add or cut material along the normal by the given thickness') },
    pickOn: ['plane'],
    fields: [
      { key: 'dx', get label() { return tr('位移 X mm', 'Offset X (mm)') }, def: 0, type: 'number', step: 1 },
      { key: 'dy', get label() { return tr('位移 Y mm', 'Offset Y (mm)') }, def: 0, type: 'number', step: 1 },
      { key: 'dz', get label() { return tr('位移 Z mm', 'Offset Z (mm)') }, def: 0, type: 'number', step: 1 },
      { key: 'thickness', get label() { return tr('厚度/深度 mm（沿法向，正值加料方向）', 'Thickness/depth (mm, along normal, positive = add)') }, def: 5, type: 'number', step: 1 },
      { key: 'mode', get label() { return tr('粘贴方式', 'Paste mode') }, def: 'add', type: 'select', options: [
        { value: 'add', get label() { return tr('加料（合并）', 'Add (join)') } }, { value: 'subtract', get label() { return tr('切除', 'Cut') } },
      ] },
      { key: 'x', get label() { return tr('点 X', 'Point X') }, def: 0, type: 'number' },
      { key: 'y', get label() { return tr('点 Y', 'Point Y') }, def: 0, type: 'number' },
      { key: 'z', get label() { return tr('点 Z', 'Point Z') }, def: 0, type: 'number' },
    ],
  },
  {
    value: 'push_pull', get label() { return tr('推拉面 Push/Pull', 'Push/Pull') }, group: '面编辑',
    get hint() { return tr('把拾取的平面沿法线偏移（正值为长出、负值为切除）', 'Offset the picked planar face along its normal (positive = protrude, negative = cut)') },
    pickOn: ['face'],
    fields: [
      { key: 'delta', get label() { return tr('偏移 mm（负值为切除）', 'Offset (mm, negative = cut)') }, def: 2, type: 'number', step: 0.5 },
      { key: 'x', get label() { return tr('点 X', 'Point X') }, def: 0, type: 'number' },
      { key: 'y', get label() { return tr('点 Y', 'Point Y') }, def: 0, type: 'number' },
      { key: 'z', get label() { return tr('点 Z', 'Point Z') }, def: 0, type: 'number' },
    ],
  },
  {
    value: 'draft', get label() { return tr('拔模 Draft', 'Draft') }, group: '面编辑',
    get hint() { return tr('给侧面或拾取的面增加拔模斜度；脱模方向与中性面可调', 'Add draft angle to side faces or the picked face; pull direction and neutral plane are configurable') },
    pickOn: ['face'],
    fields: [
      { key: 'angle', get label() { return tr('角度 °（正=向内收）', 'Angle (°, positive = inward)') }, def: 2, type: 'number', step: 0.5 },
      { key: 'selector', get label() { return tr('面选择', 'Face selection') }, def: 'vertical', type: 'select', options: DRAFT_FACES },
      { key: 'dir', get label() { return tr('脱模方向', 'Pull direction') }, def: '+z', type: 'select', options: DRAFT_DIRS },
      { key: 'neutral', get label() { return tr('中性面', 'Neutral plane') }, def: 'bottom', type: 'select', options: DRAFT_NEUTRAL },
      { key: 'x', get label() { return tr('点 X', 'Point X') }, def: 0, type: 'number' },
      { key: 'y', get label() { return tr('点 Y', 'Point Y') }, def: 0, type: 'number' },
      { key: 'z', get label() { return tr('点 Z', 'Point Z') }, def: 0, type: 'number' },
    ],
  },
  {
    value: 'replace_face', get label() { return tr('替换面 Replace Face', 'Replace Face') }, group: '面编辑',
    get hint() { return tr('把拾取的平面替换到沿该轴的新位置（可向外延伸或向内切除）', 'Move the picked planar face to a new position along the axis (extend outward or cut inward)') },
    pickOn: ['plane'],
    fields: [
      { key: 'axis', get label() { return tr('方向轴', 'Axis') }, def: 'z', type: 'select', options: AXES },
      { key: 'offset', get label() { return tr('目标位置 mm（从原点量起）', 'Target position (mm, from origin)') }, def: '', type: 'number', get hint() { return tr('留空则使用拾取点在该轴上的坐标', 'Leave blank to use the picked point\'s coordinate on this axis') } },
      { key: 'x', get label() { return tr('点 X', 'Point X') }, def: 0, type: 'number' },
      { key: 'y', get label() { return tr('点 Y', 'Point Y') }, def: 0, type: 'number' },
      { key: 'z', get label() { return tr('点 Z', 'Point Z') }, def: 0, type: 'number' },
    ],
  },
  {
    value: 'offset_region', get label() { return tr('偏置区域 Offset Region', 'Offset Region') }, group: '面编辑',
    get hint() { return tr('偏移拾取的平面（同推拉）或完整圆柱面（改变孔/凸台半径：正=沿面外法向，孔变小/凸台变大）', 'Offset the picked planar face (like Push/Pull) or a full cylindrical face (changes hole/boss radius: positive = along outward normal, hole shrinks / boss grows)') },
    pickOn: ['face'],
    fields: [
      { key: 'delta', get label() { return tr('偏移 mm（负值反向）', 'Offset (mm, negative reverses)') }, def: 1, type: 'number', step: 0.5 },
      { key: 'x', get label() { return tr('点 X', 'Point X') }, def: 0, type: 'number' },
      { key: 'y', get label() { return tr('点 Y', 'Point Y') }, def: 0, type: 'number' },
      { key: 'z', get label() { return tr('点 Z', 'Point Z') }, def: 0, type: 'number' },
    ],
  },
  {
    value: 'thicken_face', get label() { return tr('曲面加厚 Thicken Face', 'Thicken Face') }, group: '面编辑',
    get hint() { return tr('把拾取的任意面（平面/圆柱/圆角/球面等曲面）沿法向加厚成实体并合并或切除：正厚度沿面外法向（凸台面/外表面加料，孔壁缩孔），负厚度沿面内法向（压凹/减薄）', 'Thicken any picked face (planar/cylindrical/fillet/spherical) into a solid along its normal and join or cut: positive thickness follows the outward normal (adds material on boss/outer faces, shrinks holes), negative follows the inward normal (recess/thin)') },
    pickOn: ['face'],
    fields: [
      { key: 'depth', get label() { return tr('厚度 mm（正=沿面外法向，负=沿面内法向）', 'Thickness (mm, positive = outward normal, negative = inward normal)') }, def: 2, type: 'number', step: 0.5 },
      { key: 'mode', get label() { return tr('方式', 'Mode') }, def: 'add', type: 'select', options: [
        { value: 'add', get label() { return tr('合并（加料 / 孔壁缩孔）', 'Join (add material / shrink hole walls)') } }, { value: 'subtract', get label() { return tr('切除（压凹 / 减薄）', 'Cut (recess / thin)') } },
      ] },
      { key: 'x', get label() { return tr('点 X', 'Point X') }, def: 0, type: 'number' },
      { key: 'y', get label() { return tr('点 Y', 'Point Y') }, def: 0, type: 'number' },
      { key: 'z', get label() { return tr('点 Z', 'Point Z') }, def: 0, type: 'number' },
    ],
  },
  {
    value: 'rotate_face', get label() { return tr('旋转面（倾斜）Rotate Face', 'Rotate Face (Tilt)') }, group: '面编辑',
    get hint() { return tr('让拾取的平面绕通过拾取点的坐标轴旋转一个角度（右手法则，相邻面自动延伸/修剪）', 'Rotate the picked planar face about an axis through the picked point (right-hand rule; adjacent faces extend/trim automatically)') },
    pickOn: ['plane'],
    fields: [
      { key: 'axis', get label() { return tr('旋转轴', 'Rotation axis') }, def: 'y', type: 'select', options: AXES },
      { key: 'angle', get label() { return tr('角度 °（右手法则）', 'Angle (°, right-hand rule)') }, def: 10, type: 'number', step: 5 },
      { key: 'x', get label() { return tr('点 X', 'Point X') }, def: 0, type: 'number' },
      { key: 'y', get label() { return tr('点 Y', 'Point Y') }, def: 0, type: 'number' },
      { key: 'z', get label() { return tr('点 Z', 'Point Z') }, def: 0, type: 'number' },
    ],
  },
  {
    value: 'delete_face', get label() { return tr('删除面（自动愈合）Delete Face', 'Delete Face (Auto-heal)') }, group: '面编辑',
    get hint() { return tr('拾取要移除的面并自动愈合相邻面：支持通孔/盲孔/凸台/圆角/倒角等规则特征', 'Pick the face to remove and auto-heal adjacent faces: supports through/blind holes, bosses, fillets, chamfers and similar regular features') },
    pickOn: ['face'],
    fields: [
      { key: 'x', get label() { return tr('点 X', 'Point X') }, def: 0, type: 'number' },
      { key: 'y', get label() { return tr('点 Y', 'Point Y') }, def: 0, type: 'number' },
      { key: 'z', get label() { return tr('点 Z', 'Point Z') }, def: 0, type: 'number' },
    ],
  },
  // ── 边编辑 · 钣金 ──
  {
    value: 'move_edge', get label() { return tr('移动边 Move Edge', 'Move Edge') }, group: '边编辑 · 钣金',
    get hint() { return tr('把拾取的直线边（两个平面的交线）按矢量平移，相邻两个平面随之延伸或修剪', 'Translate the picked straight edge (intersection of two planes) by a vector; both adjacent planes extend or trim accordingly') },
    pickOn: ['edge'],
    fields: [
      { key: 'dx', get label() { return tr('移动 X 分量 mm', 'Move X (mm)') }, def: 0, type: 'number', step: 1 },
      { key: 'dy', get label() { return tr('移动 Y 分量 mm', 'Move Y (mm)') }, def: 0, type: 'number', step: 1 },
      { key: 'dz', get label() { return tr('移动 Z 分量 mm', 'Move Z (mm)') }, def: 0, type: 'number', step: 1 },
      { key: 'x', get label() { return tr('点 X', 'Point X') }, def: 0, type: 'number' },
      { key: 'y', get label() { return tr('点 Y', 'Point Y') }, def: 0, type: 'number' },
      { key: 'z', get label() { return tr('点 Z', 'Point Z') }, def: 0, type: 'number' },
    ],
  },
  {
    value: 'offset_edge', get label() { return tr('偏置边 Offset Edge', 'Offset Edge') }, group: '边编辑 · 钣金',
    get hint() { return tr('把拾取的直线边沿相邻两平面的角平分线方向偏移指定距离（负值反向）', 'Offset the picked straight edge along the angle bisector of the two adjacent planes by the given distance (negative reverses)') },
    pickOn: ['edge'],
    fields: [
      { key: 'distance', get label() { return tr('偏置距离 mm（负值反向）', 'Offset distance (mm, negative reverses)') }, def: 2, type: 'number', step: 0.5 },
      { key: 'x', get label() { return tr('点 X', 'Point X') }, def: 0, type: 'number' },
      { key: 'y', get label() { return tr('点 Y', 'Point Y') }, def: 0, type: 'number' },
      { key: 'z', get label() { return tr('点 Z', 'Point Z') }, def: 0, type: 'number' },
    ],
  },
  {
    value: 'sheet_flange', get label() { return tr('边法兰（钣金折边）Sheet Flange', 'Sheet Flange') }, group: '边编辑 · 钣金',
    get hint() { return tr('沿拾取的板面直线边生成折弯法兰：自动识别板厚，可设长度与折弯角度（0=共面向外延伸，90=垂直折边）', 'Create a sheet-metal flange along the picked straight edge of a plate face: plate thickness auto-detected; length and bend angle configurable (0 = coplanar extension, 90 = perpendicular bend)') },
    pickOn: ['edge'],
    fields: [
      { key: 'length', get label() { return tr('法兰长度 mm', 'Flange length (mm)') }, def: 20, type: 'number', step: 1 },
      { key: 'angle', get label() { return tr('折弯角度 °', 'Bend angle (°)') }, def: 90, type: 'number', step: 5 },
      { key: 'thickness', get label() { return tr('板厚 mm（0=自动识别）', 'Plate thickness (mm, 0 = auto)') }, def: 0, type: 'number', step: 0.5 },
      { key: 'x', get label() { return tr('点 X', 'Point X') }, def: 0, type: 'number' },
      { key: 'y', get label() { return tr('点 Y', 'Point Y') }, def: 0, type: 'number' },
      { key: 'z', get label() { return tr('点 Z', 'Point Z') }, def: 0, type: 'number' },
    ],
  },
  // ── 放样 · 扫掠 ──
  {
    value: 'loft_faces', get label() { return tr('面间放样/混合 Loft', 'Loft Between Faces') }, group: '放样 · 扫掠',
    get hint() { return tr('依次拾取两个平面截面（可位于同一或不同实体上），在它们的外轮廓之间生成放样/混合过渡体并合并或切除（设计上相当于 UG 的通过曲线组/边界混合的简化版）', 'Pick two planar sections in turn (on the same or different bodies) to loft/blend a transition body between their outer profiles, then join or cut (a simplified version of NX Through Curves / Boundary Blend)') },
    pickOn: ['plane', 'face'],
    fields: [
      { key: 'ruled', get label() { return tr('过渡方式', 'Transition') }, def: 'no', type: 'select', options: [
        { value: 'no', get label() { return tr('平滑过渡', 'Smooth transition') } }, { value: 'yes', get label() { return tr('直纹过渡（折线）', 'Ruled transition (straight)') } },
      ] },
      { key: 'mode', get label() { return tr('方式', 'Mode') }, def: 'add', type: 'select', options: [
        { value: 'add', get label() { return tr('合并（加料）', 'Join (add material)') } }, { value: 'subtract', get label() { return tr('切除', 'Cut') } },
      ] },
      { key: 'x1', get label() { return tr('截面 1 点 X', 'Section 1 point X') }, def: 0, type: 'number' },
      { key: 'y1', get label() { return tr('截面 1 点 Y', 'Section 1 point Y') }, def: 0, type: 'number' },
      { key: 'z1', get label() { return tr('截面 1 点 Z', 'Section 1 point Z') }, def: 0, type: 'number' },
      { key: 'x2', get label() { return tr('截面 2 点 X', 'Section 2 point X') }, def: 0, type: 'number' },
      { key: 'y2', get label() { return tr('截面 2 点 Y', 'Section 2 point Y') }, def: 0, type: 'number' },
      { key: 'z2', get label() { return tr('截面 2 点 Z', 'Section 2 point Z') }, def: 0, type: 'number' },
    ],
  },
  {
    value: 'sweep_along', get label() { return tr('沿边扫掠/沿曲线扫描 Sweep along Edge', 'Sweep along Edge') }, group: '放样 · 扫掠',
    get hint() { return tr('拾取一个平面作为截面 + 拾取一条边作为路径：路径自动沿相切的连续边（含圆弧、圆环、多段边链）延伸，截面自动对齐路径起点并垂直起点切线扫掠成实体', 'Pick a plane as the section + an edge as the path: the path follows tangent-continuous edges (arcs, rings, edge chains); the section aligns to the path start and sweeps perpendicular to the start tangent into a solid') },
    pickOn: ['face', 'edge'],
    fields: [
      { key: 'mode', get label() { return tr('方式', 'Mode') }, def: 'add', type: 'select', options: [
        { value: 'add', get label() { return tr('合并（加料）', 'Join (add material)') } }, { value: 'subtract', get label() { return tr('切除', 'Cut') } },
      ] },
      { key: 'scale', get label() { return tr('末端截面缩放比例（1=等截面）', 'End section scale (1 = constant section)') }, def: 1, type: 'number', step: 0.1 },
      { key: 'x1', get label() { return tr('截面（面）点 X', 'Section (face) point X') }, def: 0, type: 'number' },
      { key: 'y1', get label() { return tr('截面（面）点 Y', 'Section (face) point Y') }, def: 0, type: 'number' },
      { key: 'z1', get label() { return tr('截面（面）点 Z', 'Section (face) point Z') }, def: 0, type: 'number' },
      { key: 'x2', get label() { return tr('路径（边）点 X', 'Path (edge) point X') }, def: 0, type: 'number' },
      { key: 'y2', get label() { return tr('路径（边）点 Y', 'Path (edge) point Y') }, def: 0, type: 'number' },
      { key: 'z2', get label() { return tr('路径（边）点 Z', 'Path (edge) point Z') }, def: 0, type: 'number' },
    ],
  },
  // ── 镜像 · 阵列 · 分割 ──
  {
    value: 'pattern_face', get label() { return tr('阵列面 / 镜像面 Pattern Face', 'Pattern / Mirror Face') }, group: '镜像 · 阵列 · 分割',
    get hint() { return tr('拾取完整圆柱孔或圆柱凸台侧面，按线性/圆周/镜像复制该特征（孔自动按通孔/盲孔延伸，凸台自动合并）', 'Pick the side of a full cylindrical hole or boss to copy it linearly/circularly/mirrored (holes extend as through or blind, bosses merge automatically)') },
    pickOn: ['face'],
    fields: [
      { key: 'mode', get label() { return tr('阵列方式', 'Pattern mode') }, def: 'linear', type: 'select', options: [
        { value: 'linear', get label() { return tr('线性阵列', 'Linear pattern') } }, { value: 'circular', get label() { return tr('圆周阵列', 'Circular pattern') } }, { value: 'mirror', get label() { return tr('镜像', 'Mirror') } },
      ] },
      { key: 'count', get label() { return tr('实例总数（含原特征）', 'Total instances (including original)') }, def: 2, type: 'number', step: 1, showIf: { key: 'mode', in: ['linear', 'circular'] } },
      { key: 'dx', get label() { return tr('步距 X mm', 'Spacing X (mm)') }, def: 20, type: 'number', showIf: { key: 'mode', in: ['linear'] } },
      { key: 'dy', get label() { return tr('步距 Y mm', 'Spacing Y (mm)') }, def: 0, type: 'number', showIf: { key: 'mode', in: ['linear'] } },
      { key: 'dz', get label() { return tr('步距 Z mm', 'Spacing Z (mm)') }, def: 0, type: 'number', showIf: { key: 'mode', in: ['linear'] } },
      { key: 'axis', get label() { return tr('圆周阵列轴', 'Circular pattern axis') }, def: 'z', type: 'select', options: AXES, showIf: { key: 'mode', in: ['circular'] } },
      { key: 'cx', get label() { return tr('中心 X mm', 'Center X (mm)') }, def: 0, type: 'number', showIf: { key: 'mode', in: ['circular'] } },
      { key: 'cy', get label() { return tr('中心 Y mm', 'Center Y (mm)') }, def: 0, type: 'number', showIf: { key: 'mode', in: ['circular'] } },
      { key: 'cz', get label() { return tr('中心 Z mm', 'Center Z (mm)') }, def: 0, type: 'number', showIf: { key: 'mode', in: ['circular'] } },
      { key: 'angle', get label() { return tr('总角度 °', 'Total angle (°)') }, def: 360, type: 'number', step: 15, showIf: { key: 'mode', in: ['circular'] } },
      { key: 'plane', get label() { return tr('镜像基准面', 'Mirror plane') }, def: 'yz', type: 'select', options: PLANES, showIf: { key: 'mode', in: ['mirror'] } },
      { key: 'offset', get label() { return tr('基准面偏移 mm', 'Plane offset (mm)') }, def: 0, type: 'number', step: 1, showIf: { key: 'mode', in: ['mirror'] } },
      { key: 'x', get label() { return tr('点 X', 'Point X') }, def: 0, type: 'number' },
      { key: 'y', get label() { return tr('点 Y', 'Point Y') }, def: 0, type: 'number' },
      { key: 'z', get label() { return tr('点 Z', 'Point Z') }, def: 0, type: 'number' },
    ],
  },
  {
    value: 'mirror', get label() { return tr('镜像 Mirror', 'Mirror') }, group: '镜像 · 阵列 · 分割',
    get hint() { return tr('相对基准面（或拾取的平面）镜像；可选是否保留原实体', 'Mirror about a datum plane (or the picked plane); optionally keep the original body') },
    pickOn: ['plane'],
    fields: [
      { key: 'plane', get label() { return tr('基准面', 'Datum plane') }, def: 'yz', type: 'select', options: PLANES },
      { key: 'offset', get label() { return tr('基准面偏移 mm', 'Plane offset (mm)') }, def: 0, type: 'number', step: 1 },
      { key: 'keep_orig', get label() { return tr('原实体', 'Original body') }, def: 'yes', type: 'select', options: [{ value: 'yes', get label() { return tr('保留并合并', 'Keep and merge') } }, { value: 'no', get label() { return tr('只保留镜像体', 'Keep mirrored body only') } }] },
    ],
  },
  {
    value: 'pattern_linear', get label() { return tr('线性阵列', 'Linear pattern') }, group: '镜像 · 阵列 · 分割',
    get hint() { return tr('沿方向复制现有模型', 'Copy the existing model along a direction') },
    fields: [
      { key: 'dx', get label() { return tr('步距 X', 'Spacing X') }, def: 20, type: 'number' },
      { key: 'dy', get label() { return tr('步距 Y', 'Spacing Y') }, def: 0, type: 'number' },
      { key: 'dz', get label() { return tr('步距 Z', 'Spacing Z') }, def: 0, type: 'number' },
      { key: 'count', get label() { return tr('数量', 'Count') }, def: 2, type: 'number', step: 1 },
    ],
  },
  {
    value: 'pattern_circular', get label() { return tr('圆周阵列', 'Circular pattern') }, group: '镜像 · 阵列 · 分割',
    get hint() { return tr('绕 (cx,cy) 轴旋转复制', 'Circular copy around the (cx,cy) axis') },
    fields: [
      { key: 'count', get label() { return tr('数量', 'Count') }, def: 6, type: 'number', step: 1 },
      { key: 'cx', get label() { return tr('中心 X', 'Center X') }, def: 0, type: 'number' },
      { key: 'cy', get label() { return tr('中心 Y', 'Center Y') }, def: 0, type: 'number' },
      { key: 'angle', get label() { return tr('总角度 °', 'Total angle (°)') }, def: 360, type: 'number', step: 15 },
    ],
  },
  {
    value: 'split', get label() { return tr('分割体 Split', 'Split Body') }, group: '镜像 · 阵列 · 分割',
    get hint() { return tr('用基准面（或拾取的平面）把实体切成两块，可选保留哪一侧', 'Split the body into two with a datum plane (or picked plane), choosing which side to keep') },
    pickOn: ['plane'],
    fields: [
      { key: 'plane', get label() { return tr('基准面', 'Datum plane') }, def: 'xz', type: 'select', options: PLANES },
      { key: 'offset', get label() { return tr('基准面偏移 mm', 'Plane offset (mm)') }, def: 0, type: 'number', step: 1 },
      { key: 'keep', get label() { return tr('保留', 'Keep') }, def: 'both', type: 'select', options: KEEP_SIDES },
    ],
  },
  {
    value: 'trim', get label() { return tr('修剪体 Trim', 'Trim Body') }, group: '镜像 · 阵列 · 分割',
    get hint() { return tr('用基准面（或拾取的平面）裁掉实体的一侧', 'Cut away one side of the body with a datum plane (or picked plane)') },
    pickOn: ['plane'],
    fields: [
      { key: 'plane', get label() { return tr('基准面', 'Datum plane') }, def: 'xz', type: 'select', options: PLANES },
      { key: 'offset', get label() { return tr('基准面偏移 mm', 'Plane offset (mm)') }, def: 0, type: 'number', step: 1 },
      { key: 'keep', get label() { return tr('保留', 'Keep') }, def: 'top', type: 'select', options: KEEP_SIDES },
    ],
  },
  // ── 变形与定位 ──
  {
    value: 'scale', get label() { return tr('缩放体 Scale', 'Scale') }, group: '变形 · 定位',
    get hint() { return tr('按各轴比例缩放实体（相对包围盒中心或原点）', 'Scale the body per axis (about the bounding-box center or origin)') },
    fields: [
      { key: 'sx', get label() { return tr('X 比例', 'X scale') }, def: 1, type: 'number', step: 0.1 },
      { key: 'sy', get label() { return tr('Y 比例', 'Y scale') }, def: 1, type: 'number', step: 0.1 },
      { key: 'sz', get label() { return tr('Z 比例', 'Z scale') }, def: 1, type: 'number', step: 0.1 },
      { key: 'about', get label() { return tr('缩放中心', 'Scale center') }, def: 'center', type: 'select', options: [{ value: 'center', get label() { return tr('包围盒中心', 'Bounding-box center') } }, { value: 'origin', get label() { return tr('原点', 'Origin') } }] },
    ],
  },
  {
    value: 'offset_body', get label() { return tr('整体偏置 / 加厚 Offset', 'Offset Body') }, group: '变形 · 定位',
    get hint() { return tr('对实体整体做等距偏置：正值为加厚外扩，负值为向内收缩', 'Offset the whole body evenly: positive thickens outward, negative shrinks inward') },
    fields: [
      { key: 'delta', get label() { return tr('偏置量 mm（正=加厚，负=收缩）', 'Offset (mm, positive = thicken, negative = shrink)') }, def: 2, type: 'number', step: 0.5 },
    ],
  },
  {
    value: 'move_body', get label() { return tr('平移 Move', 'Move') }, group: '变形 · 定位',
    get hint() { return tr('沿 X/Y/Z 移动整个实体', 'Move the whole body along X/Y/Z') },
    fields: [
      { key: 'dx', get label() { return tr('X 位移 mm', 'X offset (mm)') }, def: 0, type: 'number', step: 1 },
      { key: 'dy', get label() { return tr('Y 位移 mm', 'Y offset (mm)') }, def: 0, type: 'number', step: 1 },
      { key: 'dz', get label() { return tr('Z 位移 mm', 'Z offset (mm)') }, def: 0, type: 'number', step: 1 },
    ],
  },
  {
    value: 'rotate_body', get label() { return tr('旋转 Rotate', 'Rotate') }, group: '变形 · 定位',
    get hint() { return tr('绕通过指定中心的坐标轴旋转整个实体', 'Rotate the whole body about an axis through the specified center') },
    fields: [
      { key: 'axis', get label() { return tr('旋转轴', 'Rotation axis') }, def: 'z', type: 'select', options: AXES },
      { key: 'angle', get label() { return tr('角度 °', 'Angle (°)') }, def: 90, type: 'number', step: 5 },
      { key: 'px', get label() { return tr('中心 X', 'Center X') }, def: 0, type: 'number' },
      { key: 'py', get label() { return tr('中心 Y', 'Center Y') }, def: 0, type: 'number' },
      { key: 'pz', get label() { return tr('中心 Z', 'Center Z') }, def: 0, type: 'number' },
    ],
  },
  // ── 布尔 · 筋板 · 清理 ──
  {
    value: 'boolean_box', get label() { return tr('布尔方块', 'Boolean Box') }, group: '布尔 · 筋板 · 清理',
    get hint() { return tr('加料、切除或取交集一个长方体（中心位于 x,y,z）', 'Add, cut or intersect a box (centered at x,y,z)') },
    pickOn: ['edge', 'face', 'plane'],
    fields: [
      { key: 'x', get label() { return tr('X', 'X') }, def: 0, type: 'number' },
      { key: 'y', get label() { return tr('Y', 'Y') }, def: 0, type: 'number' },
      { key: 'z', get label() { return tr('Z', 'Z') }, def: 0, type: 'number' },
      { key: 'l', get label() { return tr('长 X', 'Length X') }, def: 20, type: 'number' },
      { key: 'w', get label() { return tr('宽 Y', 'Width Y') }, def: 20, type: 'number' },
      { key: 'h', get label() { return tr('高 Z', 'Height Z') }, def: 20, type: 'number' },
      { key: 'mode', get label() { return tr('方式', 'Mode') }, def: 'subtract', type: 'select', options: MODES },
    ],
  },
  {
    value: 'boolean_cylinder', get label() { return tr('布尔圆柱', 'Boolean Cylinder') }, group: '布尔 · 筋板 · 清理',
    get hint() { return tr('加料、切除或取交集一个圆柱（底面中心位于 x,y,z）', 'Add, cut or intersect a cylinder (base center at x,y,z)') },
    pickOn: ['edge', 'face', 'plane'],
    fields: [
      { key: 'x', get label() { return tr('X', 'X') }, def: 0, type: 'number' },
      { key: 'y', get label() { return tr('Y', 'Y') }, def: 0, type: 'number' },
      { key: 'z', get label() { return tr('Z', 'Z') }, def: 0, type: 'number' },
      { key: 'd', get label() { return tr('直径 mm', 'Diameter (mm)') }, def: 10, type: 'number' },
      { key: 'h', get label() { return tr('高度 mm', 'Height (mm)') }, def: 20, type: 'number' },
      { key: 'mode', get label() { return tr('方式', 'Mode') }, def: 'subtract', type: 'select', options: MODES },
    ],
  },
  {
    value: 'boolean_cone', get label() { return tr('布尔圆锥/圆台', 'Boolean Cone/Frustum') }, group: '布尔 · 筋板 · 清理',
    get hint() { return tr('加料、切除或取交集一个圆锥/圆台（底面中心位于 x,y,z，沿 +Z 生长；顶径 0 为尖锥）', 'Add, cut or intersect a cone/frustum (base center at x,y,z, growing along +Z; top diameter 0 = pointed tip)') },
    pickOn: ['edge', 'face', 'plane'],
    fields: [
      { key: 'x', get label() { return tr('X', 'X') }, def: 0, type: 'number' },
      { key: 'y', get label() { return tr('Y', 'Y') }, def: 0, type: 'number' },
      { key: 'z', get label() { return tr('Z', 'Z') }, def: 0, type: 'number' },
      { key: 'd', get label() { return tr('底径 mm', 'Base diameter (mm)') }, def: 10, type: 'number' },
      { key: 'd2', get label() { return tr('顶径 mm（0=尖顶）', 'Top diameter (mm, 0 = pointed)') }, def: 0, type: 'number' },
      { key: 'h', get label() { return tr('高度 mm', 'Height (mm)') }, def: 20, type: 'number' },
      { key: 'mode', get label() { return tr('方式', 'Mode') }, def: 'subtract', type: 'select', options: MODES },
    ],
  },
  {
    value: 'rib', get label() { return tr('筋板 Rib', 'Rib') }, group: '布尔 · 筋板 · 清理',
    get hint() { return tr('在实体上生成三角形加强筋（加料或切除）', 'Create a triangular reinforcing rib on the body (add or cut)') },
    fields: [
      { key: 'x', get label() { return tr('起点 X', 'Start X') }, def: 0, type: 'number' },
      { key: 'y', get label() { return tr('起点 Y', 'Start Y') }, def: 0, type: 'number' },
      { key: 'z', get label() { return tr('起点 Z', 'Start Z') }, def: 0, type: 'number' },
      { key: 'length', get label() { return tr('底边长 mm', 'Base length (mm)') }, def: 20, type: 'number', step: 1 },
      { key: 'height', get label() { return tr('高度 mm', 'Height (mm)') }, def: 10, type: 'number', step: 1 },
      { key: 'width', get label() { return tr('厚度 mm', 'Thickness (mm)') }, def: 4, type: 'number', step: 0.5 },
      { key: 'axis', get label() { return tr('延伸方向', 'Extrusion direction') }, def: 'x', type: 'select', options: [{ value: 'x', get label() { return tr('沿 X 轴（筋在 XZ 面）', 'Along X axis (rib in XZ plane)') } }, { value: 'y', get label() { return tr('沿 Y 轴（筋在 YZ 面）', 'Along Y axis (rib in YZ plane)') } }] },
      { key: 'mode', get label() { return tr('方式', 'Mode') }, def: 'add', type: 'select', options: [{ value: 'add', get label() { return tr('加料（合并）', 'Add (join)') } }, { value: 'subtract', get label() { return tr('切除', 'Cut') } }] },
    ],
  },
  {
    value: 'explode', get label() { return tr('分解 Explode', 'Explode') }, group: '布尔 · 筋板 · 清理',
    get hint() { return tr('把多个实体沿 X 轴散开', 'Spread multiple bodies apart along X') },
    fields: [{ key: 'dx', get label() { return tr('间距 mm', 'Spacing (mm)') }, def: 30, type: 'number' }],
  },
  {
    value: 'merge', get label() { return tr('合并 Merge', 'Merge') }, group: '布尔 · 筋板 · 清理',
    get hint() { return tr('把多个实体布尔合并为一个', 'Boolean-merge multiple bodies into one') },
    fields: [],
  },
  {
    value: 'simplify_body', get label() { return tr('简化体（移除孔/圆角）Simplify Body', 'Simplify Body (Remove Holes/Fillets)') }, group: '布尔 · 筋板 · 清理',
    get hint() { return tr('批量自动移除直径不大于阈值的小孔/凸台和半径不大于阈值的圆角倒角，适合清理导入模型', 'Automatically remove small holes/bosses up to a diameter threshold and fillets/chamfers up to a radius threshold; ideal for cleaning imported models') },
    fields: [
      { key: 'max_hole_d', get label() { return tr('最大移除孔径 mm（0=不移除孔/凸台）', 'Max hole diameter to remove (mm, 0 = keep holes/bosses)') }, def: 10, type: 'number', step: 1 },
      { key: 'max_blend_r', get label() { return tr('最大移除圆角半径 mm（0=不移除圆角）', 'Max fillet radius to remove (mm, 0 = keep fillets)') }, def: 3, type: 'number', step: 0.5 },
    ],
  },
  {
    value: 'clean', get label() { return tr('清理几何 Clean', 'Clean Geometry') }, group: '布尔 · 筋板 · 清理',
    get hint() { return tr('清理实体上多余的共面/共边（去毛刺、合并同面），不改变外形', 'Remove redundant coplanar/shared edges (deburr, merge faces) without changing the shape') },
    fields: [],
  },
]


/** 操作分组名称（group 字段保持中文键，界面显示时翻译） */
export const OP_GROUP_EN: Record<string, string> = {
  '圆角 · 倒角 · 孔 · 壳': 'Fillets · Chamfers · Holes · Shell',
  '面编辑': 'Face Editing',
  '边编辑 · 钣金': 'Edge Editing · Sheet Metal',
  '放样 · 扫掠': 'Loft · Sweep',
  '镜像 · 阵列 · 分割': 'Mirror · Pattern · Split',
  '变形 · 定位': 'Deform · Position',
  '布尔 · 筋板 · 清理': 'Boolean · Rib · Cleanup',
}

export function groupLabel(g: string): string {
  return tr(g, OP_GROUP_EN[g] || g)
}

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
