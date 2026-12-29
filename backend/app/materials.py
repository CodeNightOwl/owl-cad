"""材料库 / 工艺成本估算 / STL 分析 / DFM 检查（全部为工程经验估算，仅供参考）。"""
from __future__ import annotations

import math
import os
import re
import struct

# density kg/m^3 (g/cm^3 数值)， price 元/kg（大致市场价）
MATERIALS: list[dict] = [
    {"key": "pla", "name": "PLA", "group": "3D打印", "density": 1.24, "price": 120, "processes": ["fdm"], "note": "易打印、精度好，耐热约 55℃"},
    {"key": "petg", "name": "PETG", "group": "3D打印", "density": 1.27, "price": 140, "processes": ["fdm"], "note": "韧性好、耐化学，适合功能件"},
    {"key": "abs", "name": "ABS", "group": "3D打印", "density": 1.05, "price": 130, "processes": ["fdm", "injection"], "note": "耐冲击、可打磨，易翘边"},
    {"key": "tpu", "name": "TPU 95A", "group": "3D打印", "density": 1.21, "price": 320, "processes": ["fdm"], "note": "柔性弹性体"},
    {"key": "pa", "name": "尼龙 PA12", "group": "3D打印", "density": 1.01, "price": 480, "processes": ["fdm", "sla"], "note": "高强度耐磨"},
    {"key": "pc", "name": "PC", "group": "3D打印", "density": 1.20, "price": 260, "processes": ["fdm", "injection"], "note": "高耐热、透明可选"},
    {"key": "resin", "name": "光敏树脂", "group": "3D打印", "density": 1.15, "price": 260, "processes": ["sla"], "note": "表面细腻、细节好"},
    {"key": "pp", "name": "PP 注塑", "group": "注塑", "density": 0.91, "price": 14, "processes": ["injection"], "note": "耐弯折、低成本，收缩大"},
    {"key": "abs_inj", "name": "ABS 注塑", "group": "注塑", "density": 1.05, "price": 20, "processes": ["injection"], "note": "外壳最常用"},
    {"key": "pc_inj", "name": "PC 注塑", "group": "注塑", "density": 1.20, "price": 32, "processes": ["injection"], "note": "高强度、透明"},
    {"key": "pom", "name": "POM 赛钢", "group": "注塑", "density": 1.41, "price": 38, "processes": ["injection", "cnc"], "note": "低摩擦、尺寸稳定"},
    {"key": "acrylic", "name": "亚克力 PMMA", "group": "板材", "density": 1.19, "price": 36, "processes": ["sheet", "cnc"], "note": "透光、易激光切割"},
    {"key": "al6061", "name": "6061 铝合金", "group": "金属", "density": 2.70, "price": 34, "processes": ["cnc", "sheet", "turning"], "note": "通用 CNC 铝，阳极氧化"},
    {"key": "al5052", "name": "5052 铝合金板", "group": "金属", "density": 2.68, "price": 32, "processes": ["sheet", "cnc"], "note": "钣金首选，折弯性好"},
    {"key": "ss304", "name": "304 不锈钢", "group": "金属", "density": 7.93, "price": 24, "processes": ["sheet", "cnc", "turning"], "note": "耐腐蚀，加工较难"},
    {"key": "q235", "name": "Q235 碳钢", "group": "金属", "density": 7.85, "price": 6, "processes": ["sheet", "cnc", "turning"], "note": "低成本结构钢"},
    {"key": "brass", "name": "黄铜 H62", "group": "金属", "density": 8.50, "price": 68, "processes": ["cnc", "turning"], "note": "易切削、导电好"},
    {"key": "copper", "name": "紫铜 T2", "group": "金属", "density": 8.96, "price": 88, "processes": ["cnc", "sheet"], "note": "导热/导电极佳"},
    {"key": "ti", "name": "TC4 钛合金", "group": "金属", "density": 4.51, "price": 260, "processes": ["cnc", "turning"], "note": "比强度高、难加工"},
]

PROCESSES: list[dict] = [
    {"key": "fdm", "name": "FDM 3D 打印", "rate": 0, "note": "0.4 喷嘴 / 0.2 层高 / 60mm/s 估算"},
    {"key": "sla", "name": "SLA 光固化", "rate": 0, "note": "0.05 层厚估算"},
    {"key": "cnc", "name": "CNC 铣削", "rate": 90, "note": "三轴加工中心 90 元/小时（含人工）"},
    {"key": "injection", "name": "注塑", "rate": 70, "note": "按 1000 件批量分摊模具费"},
    {"key": "sheet", "name": "钣金（激光+折弯）", "rate": 0, "note": "激光切割 + 折弯估算"},
    {"key": "turning", "name": "车削（数控车）", "rate": 80, "note": "数控车 80 元/小时"},
]

MAT_BY_KEY = {m["key"]: m for m in MATERIALS}
PROC_BY_KEY = {p["key"]: p for p in PROCESSES}


def material_list() -> list[dict]:
    return [dict(m) for m in MATERIALS]


def process_list() -> list[dict]:
    return [dict(p) for p in PROCESSES]


def pick_material(key: str | None, category: str = "") -> dict:
    if key and key in MAT_BY_KEY:
        return MAT_BY_KEY[key]
    defaults = {
        "plastic_enclosure": "abs",
        "sheet_metal": "al5052",
        "mechanical": "al6061",
        "bracket": "q235",
        "general": "pla",
    }
    return MAT_BY_KEY.get(defaults.get(category, "pla"), MAT_BY_KEY["pla"])


def pick_process(key: str | None, material: dict, category: str = "") -> dict:
    if key and key in PROC_BY_KEY and key in material["processes"]:
        return PROC_BY_KEY[key]
    if key and key in PROC_BY_KEY:
        return PROC_BY_KEY[key]
    defaults = {
        "plastic_enclosure": "fdm",
        "sheet_metal": "sheet",
        "mechanical": "cnc",
        "bracket": "sheet",
        "general": "fdm",
    }
    p = defaults.get(category, material["processes"][0])
    if p not in material["processes"]:
        p = material["processes"][0]
    return PROC_BY_KEY[p]


# ─────────────────────────── STL 分析 ───────────────────────────

def analyze_stl(path: str) -> dict:
    """读取 STL（二进/ASCII），返回表面积/悬垂面积/高度等。"""
    info = {"ok": False, "triangles": 0, "area_mm2": 0.0, "overhang_mm2": 0.0,
            "overhang_ratio": 0.0, "zmin": 0.0, "zmax": 0.0, "footprint_mm2": 0.0}
    try:
        if not path or not os.path.isfile(path):
            return info
        with open(path, "rb") as f:
            data = f.read()
        tris: list[tuple] = []
        n = len(data)
        if n >= 84:
            cnt = struct.unpack_from("<I", data, 80)[0]
            if 84 + cnt * 50 == n:
                off = 84
                for _ in range(cnt):
                    tris.append(struct.unpack_from("<9f", data, off + 12))
                    off += 50
        if not tris:
            # ASCII
            txt = data.decode("utf-8", "ignore")
            nums = re.findall(r"vertex\s+([-+\d.eE]+)\s+([-+\d.eE]+)\s+([-+\d.eE]+)", txt)
            for i in range(0, len(nums) - 2, 3):
                v = [float(x) for p in nums[i:i + 3] for x in p]
                tris.append(tuple(v))
        if not tris:
            return info
        total = 0.0
        over = 0.0
        zmin = 1e18
        zmax = -1e18
        foot = 0.0
        for v in tris:
            ax, ay, az, bx, by, bz, cx, cy, cz = v
            ux, uy, uz = bx - ax, by - ay, bz - az
            vx, vy, vz = cx - ax, cy - ay, cz - az
            nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
            ln = math.sqrt(nx * nx + ny * ny + nz * nz)
            if ln <= 1e-12:
                continue
            area = 0.5 * ln
            total += area
            nz_unit = nz / ln
            zlo = min(az, bz, cz)
            if zlo < zmin:
                zmin = zlo
            zhi = max(az, bz, cz)
            if zhi > zmax:
                zmax = zhi
            # 向下法向 且 不在热床上 → 悬垂
            if nz_unit < -0.6 and zlo > zmin + 0.05:
                over += area
            if abs(nz_unit) > 0.95 and zlo <= zmin + 0.05:
                foot += area
        info.update({
            "ok": True, "triangles": len(tris), "area_mm2": round(total, 1),
            "overhang_mm2": round(over, 1),
            "overhang_ratio": round(over / total, 3) if total > 0 else 0.0,
            "zmin": round(zmin, 2), "zmax": round(zmax, 2), "height": round(zmax - zmin, 2),
            "footprint_mm2": round(foot, 1),
        })
        # 悬垂只在热床刚起步时 zmin 未定，重新计算一次
        if zmin > 0:
            pass
        return info
    except Exception:  # noqa: BLE001
        return info


def _stl_overhang(path: str) -> dict:
    """二次精确计算：先求全局 zmin，再统计低于 -0.6 法向且不在热床上的面积。"""
    res = analyze_stl(path)
    if not res.get("ok"):
        return res
    try:
        with open(path, "rb") as f:
            data = f.read()
        n = len(data)
        tris: list[tuple] = []
        if n >= 84:
            cnt = struct.unpack_from("<I", data, 80)[0]
            if 84 + cnt * 50 == n:
                off = 84
                for _ in range(cnt):
                    tris.append(struct.unpack_from("<9f", data, off + 12))
                    off += 50
        if not tris:
            txt = data.decode("utf-8", "ignore")
            nums = re.findall(r"vertex\s+([-+\d.eE]+)\s+([-+\d.eE]+)\s+([-+\d.eE]+)", txt)
            for i in range(0, len(nums) - 2, 3):
                v = [float(x) for p in nums[i:i + 3] for x in p]
                tris.append(tuple(v))
        if not tris:
            return res
        zmin = min(min(t[2], t[5], t[8]) for t in tris)
        total = 0.0
        over = 0.0
        for v in tris:
            ax, ay, az, bx, by, bz, cx, cy, cz = v
            ux, uy, uz = bx - ax, by - ay, bz - az
            vx, vy, vz = cx - ax, cy - ay, cz - az
            nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
            ln = math.sqrt(nx * nx + ny * ny + nz * nz)
            if ln <= 1e-12:
                continue
            area = 0.5 * ln
            total += area
            zlo = min(az, bz, cz)
            nz_u = nz / ln
            if nz_u < -0.6 and zlo > zmin + 0.2:
                over += area
            elif nz_u < -0.95 and zlo <= zmin + 0.2:
                # 贴热床的底面不算悬垂
                pass
        res["overhang_mm2"] = round(over, 1)
        res["overhang_ratio"] = round(over / total, 3) if total > 0 else 0.0
    except Exception:  # noqa: BLE001
        pass
    return res


# ─────────────────────────── 成本 / 时间估算 ───────────────────────────

def _f(v, d=1.0):
    return float(v) if v is not None else 0.0


def estimate(meta: dict, material_key: str | None = None, process_key: str | None = None,
             category: str = "", infill: int = 25, batch: int = 1000, stl_info: dict | None = None) -> dict:
    meta = meta or {}
    mat = pick_material(material_key, category)
    proc = pick_process(process_key, mat, category)
    vol_mm3 = max(_f(meta.get("volume")), 0.0)
    bbox = meta.get("bbox") or [100, 100, 100]
    bx, by, bz = (max(_f(x), 0.01) for x in (list(bbox) + [1, 1, 1])[:3])
    vol_cm3 = vol_mm3 / 1000.0
    density = mat["density"]
    price = mat["price"]
    infill = int(min(max(int(infill), 5), 100))
    batch = int(min(max(int(batch), 1), 1000000))
    area = None
    if stl_info and stl_info.get("ok"):
        area = _f(stl_info.get("area_mm2"))
    if not area:
        # 用外包络估算表面积
        area = 2.0 * (bx * by + by * bz + bx * bz)
    area = max(area, 1.0)

    solid_mass_g = vol_cm3 * density
    costs = {"material": 0.0, "process": 0.0, "total": 0.0}
    time_min = 0.0
    notes: list[str] = []
    extra: dict = {}

    if proc["key"] == "fdm":
        eff_vol_cm3 = vol_cm3 * (infill / 100.0) + (area / 100.0) * 0.08 + vol_cm3 * 0.08
        eff_vol_cm3 = min(eff_vol_cm3, vol_cm3 * 1.02)
        mass_g = eff_vol_cm3 * density * 1.05  # 损耗
        rate_mm3s = 0.4 * 0.2 * 60.0  # 4.8 mm^3/s
        time_min = eff_vol_cm3 * 1000.0 / rate_mm3s / 60.0 * 1.25 + 4.0
        over = (stl_info or {}).get("overhang_ratio") or 0.0
        if over > 0.12:
            time_min *= 1.0 + min(over, 0.4) * 0.8
        costs["material"] = round(mass_g / 1000.0 * price, 2)
        costs["process"] = round(time_min / 60.0 * 1.2, 2)
        costs["total"] = round(costs["material"] + costs["process"], 2)
        extra = {"infill": infill, "filament_g": round(mass_g, 1), "filament_m": round(mass_g / (math.pi * 0.875 ** 2 * density) / 100.0, 2)}
        notes.append(f"按 {infill}% 填充 + 2 圈外壁估算，耗材约 {mass_g:.0f} g（含损耗 5%）")
        notes.append("报价含 1.2 元/小时电费折旧，不含支撑特殊成本")
    elif proc["key"] == "sla":
        mass_g = vol_cm3 * density * 1.15
        time_min = vol_cm3 * 1000.0 / 6.0 / 60.0 * 1.4 + 8.0
        costs["material"] = round(mass_g / 1000.0 * price, 2)
        costs["process"] = round(time_min / 60.0 * 1.5, 2)
        costs["total"] = round(costs["material"] + costs["process"], 2)
        notes.append("树脂按实体体积 + 15% 支撑估算")
    elif proc["key"] == "cnc":
        stock = (bx + 6.0) * (by + 6.0) * (bz + 6.0)
        stock_mass_g = stock / 1000.0 * density
        removed = max(stock - vol_mm3, 0.0)
        mrr = 9000.0  # mm^3/min 粗加工+精加工综合
        time_min = removed / mrr * 1.5 + area / 2500.0 + 15.0
        costs["material"] = round(stock_mass_g / 1000.0 * price * 1.1, 2)
        costs["process"] = round(time_min / 60.0 * proc["rate"], 2)
        costs["total"] = round(costs["material"] + costs["process"], 2)
        extra = {"stock_mass_g": round(stock_mass_g, 1), "removed_ratio": round(removed / stock, 2) if stock > 0 else 0}
        notes.append(f"按毛坯 {bx + 6:.0f}×{by + 6:.0f}×{bz + 6:.0f} mm 计料，去除率 {extra['removed_ratio'] * 100:.0f}%")
        notes.append(f"机时 {time_min:.0f} 分钟（含 15 分钟装夹对刀），{proc['rate']} 元/小时")
    elif proc["key"] == "injection":
        mass_g = vol_cm3 * density
        # 模具费：按投影面积与尺寸粗略估算
        proj = sorted([bx * by, bx * bz, by * bz])[-1]
        mold = 18000.0 + proj * 0.55 * (1.0 + (bx + by + bz) / 600.0)
        mold = round(mold / 500.0) * 500.0
        cycle_s = 18.0 + vol_cm3 * 0.6
        machine = cycle_s / 3600.0 * proc["rate"]
        per_material = mass_g / 1000.0 * price + 0.3
        unit = per_material + machine + mold / batch
        costs = {"material": round(per_material, 2), "process": round(machine, 2),
                 "mold": mold, "total": round(unit, 2),
                 "batch": batch, "unit": round(unit, 2),
                 "total_batch": round(unit * batch, 2)}
        extra = {"mold": mold, "cycle_s": round(cycle_s, 1), "batch": batch}
        time_min = cycle_s / 60.0
        notes.append(f"模具费估算 {mold:.0f} 元，按 {batch} 件分摊")
        notes.append("注塑件需检查壁厚均匀性与拔模角（建议 ≥1°）")
    elif proc["key"] == "sheet":
        # 取最薄的边作为板厚参考
        t = min(bx, by, bz)
        t = min(max(t, 0.5), 6.0)
        sheet_area = 2.0 * (bx * by + by * bz + bx * bz) / 2.0  # 展开面积近似
        mass_g = sheet_area * t / 1000.0 * density
        cut_len = 2.0 * (bx + by) * 2.0
        cuts = 1.0 + len((meta.get("cyl") or []))
        time_min = cut_len / 60.0 / 60.0 + cuts * 0.4 + 2.0
        costs["material"] = round(mass_g / 1000.0 * price * 1.15, 2)
        costs["process"] = round(4.0 + cuts * 0.8 + time_min * 0.6, 2)
        costs["total"] = round(costs["material"] + costs["process"], 2)
        extra = {"thickness": round(t, 2), "mass_g": round(mass_g, 1)}
        notes.append(f"按板厚 {t:.1f} mm 展开面积估算，含 15% 排版损耗")
        notes.append("费用按 1 件起订的激光切割 + 折弯估算")
    elif proc["key"] == "turning":
        stock = math.pi * ((max(bx, by) + 4.0) / 2.0) ** 2 * (bz + 4.0)
        stock_mass_g = stock / 1000.0 * density
        removed = max(stock - vol_mm3, 0.0)
        time_min = removed / 25000.0 * 1.5 + 8.0 + area / 4000.0
        costs["material"] = round(stock_mass_g / 1000.0 * price * 1.1, 2)
        costs["process"] = round(time_min / 60.0 * proc["rate"], 2)
        costs["total"] = round(costs["material"] + costs["process"], 2)
        extra = {"stock_mass_g": round(stock_mass_g, 1)}
        notes.append(f"按棒料 Ø{max(bx, by) + 4:.0f}×{bz + 4:.0f} mm 计料，机时约 {time_min:.0f} 分钟")
    else:
        costs["material"] = round(solid_mass_g / 1000.0 * price, 2)
        costs["total"] = costs["material"]

    return {
        "material": mat,
        "process": proc,
        "category": category,
        "volume_cm3": round(vol_cm3, 2),
        "solid_mass_g": round(solid_mass_g, 1),
        "mass_g": round(solid_mass_g if proc["key"] in ("cnc", "injection", "turning") else (extra.get("filament_g") or solid_mass_g), 1),
        "area_cm2": round(area / 100.0, 1),
        "infill": infill,
        "cost": costs,
        "time_min": round(time_min, 1),
        "extra": extra,
        "notes": notes,
        "stl": stl_info or {},
        "disclaimer": "以上为经验公式估算，实际以报价为准",
    }


# ─────────────────────────── DFM 检查 ───────────────────────────

def _first_re(schema: list[dict], *keys) -> float | None:
    for p in schema:
        n = p["name"].upper()
        for k in keys:
            if k in n:
                try:
                    return float(p["value"])
                except (TypeError, ValueError):
                    pass
    return None


def dfm_checks(meta: dict, code: str = "", category: str = "", spec: dict | None = None,
               stl_info: dict | None = None, material_key: str | None = None,
               process_key: str | None = None, schema: list[dict] | None = None) -> list[dict]:
    meta = meta or {}
    spec = spec or {}
    schema = schema if schema is not None else []
    mat = pick_material(material_key, category)
    proc = pick_process(process_key, mat, category)
    out: list[dict] = []

    def add(level: str, title: str, detail: str, tag: str = ""):
        out.append({"level": level, "title": title, "detail": detail, "tag": tag})

    # 1. 几何健康
    if meta.get("valid") is False:
        add("error", "几何无效", "BRep 自检未通过，存在自相交或退化面，请检查特征/布尔运算。", "geometry")
    elif meta.get("watertight") is False or meta.get("free_edges"):
        fe = meta.get("free_edges")
        add("warn", "模型非水密", f"检测到 {fe if fe is not None else '若干'} 条开放边，可能无法直接 3D 打印或导出 3MF。", "geometry")
    else:
        add("ok", "几何闭合", "实体有效且水密，可直接切片打印。", "geometry")
    solids = meta.get("solids")
    if isinstance(solids, int) and solids > 1:
        add("warn", "多实体", f"当前模型包含 {solids} 个独立实体，主体与零件重叠或分离，建议合并或分别导出。", "geometry")

    bbox = meta.get("bbox") or [0, 0, 0]
    bx, by, bz = (float(x) for x in (list(bbox) + [0, 0, 0])[:3])
    dims = sorted([bx, by, bz])
    if dims[0] > 0 and dims[2] / dims[0] > 10:
        add("warn", "细长结构", f"最长/最短边 = {dims[2] / dims[0]:.1f}，刚性差易变形，建议增加加强筋或分段。", "geometry")
    if dims[2] > 250:
        add("info", "超出常见打印幅面", f"最大尺寸 {dims[2]:.0f} mm，超过 220mm 级桌面打印机，需分段或外协。", "process")

    # 2. 悬垂（仅 FDM/SLA）
    if stl_info and stl_info.get("ok") and proc["key"] in ("fdm", "sla"):
        ratio = float(stl_info.get("overhang_ratio") or 0)
        mm2 = float(stl_info.get("overhang_mm2") or 0)
        if ratio > 0.25 or mm2 > 3000:
            add("warn", "悬垂面积较大", f"约 {ratio * 100:.0f}%（{mm2 / 100:.0f} cm²）表面悬垂角 > 45°，可能需要支撑；建议改为倒角/斜面或翻转摆放。", "process")
        elif ratio > 0.08:
            add("info", "存在少量悬垂", f"约 {ratio * 100:.1f}%（{mm2 / 100:.1f} cm²）悬垂面，可尝试优化摆放方向减少支撑。", "process")
        else:
            add("ok", "悬垂控制良好", f"悬垂面约 {ratio * 100:.1f}%，基本可免支撑打印。", "process")

    # 3. 孔相关
    cyls = meta.get("cyl") or []
    holes = [c for c in cyls if c.get("kind") == "hole"]
    small = sorted({round(float(c.get("d") or 0), 2) for c in holes if 0 < float(c.get("d") or 0) < 1.0})
    if small:
        add("warn", "存在过小孔", f"检测到 Ø{', Ø'.join(str(x) for x in small[:6])} 的小孔；FDM 可靠最小孔径约 1.0mm，SLA 约 0.5mm，过小易堵孔。", "hole")
    deep = [c for c in holes if float(c.get("d") or 0) > 0 and (float(c.get("len") or 0) / float(c.get("d") or 1)) > 10]
    if deep and proc["key"] in ("cnc", "turning"):
        worst = max(deep, key=lambda c: float(c.get("len") or 0) / float(c.get("d") or 1))
        add("warn", "深孔加工困难", f"Ø{float(worst['d']):.1f} 孔深 {float(worst.get('len') or 0):.1f}mm（长径比 {float(worst.get('len') or 0) / float(worst['d']):.1f} > 10），钻削易偏、需分级钻或放电，建议放宽或改盲孔。", "hole")
    if holes and proc["key"] == "injection":
        blind_small = [c for c in holes if 0 < float(c.get("d") or 0) < 1.5 and not c.get("through")]
        if blind_small:
            add("info", "注塑小盲孔", "存在 Ø<1.5mm 的盲孔，注塑时型芯易断，建议深度 ≤ 2×孔径。", "hole")
    threads = re.findall(r"\b(M(?:2\.5|3|4|5|6|8|10|12))\b", code or "")
    if threads and proc["key"] == "fdm":
        add("info", "含螺纹特征", f"脚本出现 {'/'.join(sorted(set(threads)))} 螺纹规格；FDM 直接打印螺纹建议预留 0.2~0.3mm 间隙或使用热熔铜螺母。", "hole")

    # 4. 壁厚 / 板厚 / 圆角
    wall = None
    if spec:
        for k in ("wall", "thickness", "t", "WALL", "THICKNESS", "T"):
            if spec.get(k) not in (None, "", 0):
                try:
                    wall = float(spec[k])
                    break
                except (TypeError, ValueError):
                    pass
    if wall is None:
        wall = _first_re(schema, "WALL", "THICK", "PLATE_T") if schema else None
        if wall is None:
            m = re.search(r"^\s*(?:WALL|THICKNESS|THICK|PLATE_T|T)\s*=\s*([\d.]+)", code or "", re.M)
            if m:
                wall = float(m.group(1))
    if wall:
        if proc["key"] == "fdm" and wall < 1.2:
            add("warn", "壁厚偏薄（FDM）", f"壁厚 {wall:.2f}mm，FDM 打印 0.4 喷嘴建议 ≥1.2mm（3 圈外壁）以保证强度与密封。", "wall")
        elif proc["key"] in ("cnc", "sheet") and wall < 1.0:
            add("warn", "壁厚偏薄（机加工）", f"壁厚 {wall:.2f}mm，铝件铣削/折弯建议 ≥1.0~1.5mm，否则易振刀变形。", "wall")
        elif proc["key"] == "injection" and (wall < 1.0 or wall > 4.0):
            add("warn", "注塑壁厚不合理", f"壁厚 {wall:.2f}mm，注塑常用 1.5~3.0mm，过薄缺胶、过厚缩水。", "wall")
        else:
            add("ok", "壁厚合理", f"壁厚 {wall:.2f}mm 满足当前工艺（{proc['name']}）经验范围。", "wall")

    bend = None
    if spec and spec.get("bend_r") not in (None, ""):
        try:
            bend = float(spec["bend_r"])
        except (TypeError, ValueError):
            pass
    if category == "sheet_metal" and bend is not None and wall:
        if bend < wall * 0.8:
            add("warn", "折弯内圆角过小", f"折弯半径 {bend:.2f}mm < 0.8×板厚({wall * 0.8:.2f}mm)，易开裂，建议 R ≥ 板厚。", "bend")
        else:
            add("ok", "折弯半径合理", f"折弯内圆角 R{bend:.1f} 相对板厚 {wall:.1f} 合理。", "bend")
    if category == "sheet_metal" and spec:
        kfac = spec.get("k_factor")
        if kfac not in (None, "") and not (0.3 <= float(kfac) <= 0.5):
            add("info", "K 因子异常", f"K={kfac} 超出 0.3~0.5 常用范围，展开长度可能偏差。", "bend")

    # 5. 工艺通用提示
    if proc["key"] == "injection":
        add("info", "注塑拔模角", "脚本未包含拔模角信息，请确保侧壁 ≥1° 拔模、避免倒扣；必要时加滑块/斜顶。", "process")
    if proc["key"] == "sheet":
        add("info", "钣金孔边距", "激光孔到折弯线距离建议 ≥ 2.5×板厚 + 折弯半径，避免孔变形。", "process")
    if proc["key"] == "cnc" and dims[2] > 0 and dims[2] < 30 and dims[0] < 5:
        add("info", "薄小件装夹", "工件较薄，建议留工艺边或真空吸盘装夹。", "process")

    # 6. 体积占比
    bbv = bx * by * bz
    vol = float(meta.get("volume") or 0)
    if bbv > 0 and vol > 0:
        fill = vol / bbv
        if fill < 0.03:
            add("info", "薄壳/框架结构", f"实体体积仅占外包络 {fill * 100:.1f}%，确认不是漏面或空壳。", "geometry")

    order = {"error": 0, "warn": 1, "info": 2, "ok": 3}
    out.sort(key=lambda x: order.get(x["level"], 9))
    return out
