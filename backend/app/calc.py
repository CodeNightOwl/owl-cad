# -*- coding: utf-8 -*-
"""机械设计选型校核计算器（纯 Python，经验公式，供前端「计算工具」调用）。

每个计算器:
  {"key","name","group","desc","inputs":[{"key","label","default","min","max","step","unit","type"?,"options"?}],"run": func}
compute(key, inputs) 返回:
  {"key","name","summary":[{"label","value","unit"}],"verdict":{"level":"ok|warn|bad","text"},
   "steps":[str], "notes":[str], "inputs":{...}, "disclaimer": str}
"""
from __future__ import annotations

import math

from . import gb

DISCLAIMER = "以上为简化工程估算，用于方案选型参考，实际设计请以国家标准/有限元分析/厂家样本为准。"

# 粗牙螺纹公称应力截面积 As (mm²)
BOLT_AS = {
    "M3": 5.03, "M4": 8.78, "M5": 14.2, "M6": 20.1, "M8": 36.6, "M10": 58.0,
    "M12": 84.3, "M14": 115.0, "M16": 157.0, "M18": 192.0, "M20": 245.0,
    "M22": 303.0, "M24": 353.0, "M27": 459.0, "M30": 561.0,
}
# 性能等级 → (屈服强度 Rp0.2, 抗拉强度 Rm) MPa
BOLT_CLASSES = {
    "4.8": (320.0, 400.0), "5.8": (400.0, 500.0), "6.8": (480.0, 600.0),
    "8.8": (640.0, 800.0), "10.9": (940.0, 1040.0), "12.9": (1100.0, 1220.0),
}
SHAFT_MATS = {
    "45": {"name": "45 钢（调质）", "tau": 40.0, "G": 81000.0},
    "40cr": {"name": "40Cr（调质）", "tau": 52.0, "G": 81000.0},
    "q235": {"name": "Q235", "tau": 25.0, "G": 79000.0},
    "40cr_ni": {"name": "40CrNi（高强度）", "tau": 75.0, "G": 81000.0},
}
GEAR_MATS = {
    "45": {"name": "45 钢（调质）", "sf": 240.0, "sh": 580.0},
    "40cr": {"name": "40Cr（调质）", "sf": 310.0, "sh": 680.0},
    "20crmnti": {"name": "20CrMnTi（渗碳淬火）", "sf": 460.0, "sh": 1200.0},
    "40cr_qt": {"name": "40Cr（表面淬火）", "sf": 360.0, "sh": 1100.0},
}
SPRING_MATS = {
    "carbon": {"name": "碳素弹簧钢丝（C 级）", "tau": 700.0, "G": 79000.0},
    "si_mn": {"name": "60Si2Mn 弹簧钢", "tau": 800.0, "G": 79000.0},
    "piano": {"name": "琴钢丝", "tau": 900.0, "G": 79000.0},
    "sst": {"name": "304/316 不锈钢弹簧丝", "tau": 600.0, "G": 71000.0},
}


def _f(inp: dict, key: str, default: float, mn: float | None = None, mx: float | None = None) -> float:
    try:
        v = float(inp.get(key, default))
    except (TypeError, ValueError):
        v = float(default)
    if not math.isfinite(v):
        v = float(default)
    if mn is not None and v < mn:
        v = mn
    if mx is not None and v > mx:
        v = mx
    return v


def _fmt(v: float, nd: int = 2) -> str:
    if v is None or not math.isfinite(v):
        return "-"
    av = abs(v)
    if av >= 1e6 or (0 < av < 1e-3):
        return "%.3e" % v
    if av >= 1000:
        return "%.1f" % v
    return ("%." + str(nd) + "f") % v


def _sel(inp: dict, key: str, options: dict, default: str) -> str:
    v = str(inp.get(key, default) or default)
    return v if v in options else default


def _verdict(ratio_limit: float) -> str:
    """ratio = 计算值 / 许用值。"""
    if ratio_limit <= 0.85:
        return "ok"
    if ratio_limit <= 1.0:
        return "warn"
    return "bad"


def _num_input(key: str, label: str, default: float, mn: float, mx: float, step: float = 1.0,
               unit: str = "") -> dict:
    return {"key": key, "label": label, "default": default, "min": mn, "max": mx, "step": step, "unit": unit}


def _sel_input(key: str, label: str, default: str, options: dict) -> dict:
    return {"key": key, "label": label, "default": default, "type": "sel",
            "options": [{"value": k, "label": v["name"] if isinstance(v, dict) else str(v)} for k, v in options.items()]}


# ─────────────────────────── 1. 滚动轴承寿命 ───────────────────────────

def _bearing_life(inp: dict) -> dict:
    C = _f(inp, "C", 25500.0, 100.0, 1e7)        # 基本额定动载荷 N
    P = _f(inp, "P", 2450.0, 1.0, 1e6)           # 当量动载荷 N
    n = _f(inp, "n", 1450.0, 1.0, 60000.0)       # 转速 r/min
    kind = _sel(inp, "kind", {"ball": "球轴承 (ε=3)", "roller": "滚子轴承 (ε=10/3)"}, "ball")
    req = _f(inp, "req", 20000.0, 0.0, 2e6)      # 期望寿命 h
    eps = 3.0 if kind == "ball" else 10.0 / 3.0
    L10 = (C / P) ** eps                         # 百万转
    L10h = 1e6 * L10 / (60.0 * n)                # 小时
    ratio = req / L10h if L10h > 0 and req > 0 else 0.0
    level = "ok" if ratio <= 0.85 else ("warn" if ratio <= 1.0 else "bad")
    if L10h >= req and level != "bad":
        text = "计算寿命 %.0f h，满足期望寿命 %.0f h（安全系数 %.2f）" % (L10h, req, L10h / req if req else 0)
    else:
        text = "计算寿命 %.0f h，低于期望寿命 %.0f h，建议增大轴承规格或降低载荷" % (L10h, req)
    return {
        "summary": [
            {"label": "基本额定寿命 L10", "value": _fmt(L10, 1), "unit": "百万转"},
            {"label": "额定寿命 L10h", "value": _fmt(L10h, 0), "unit": "h"},
            {"label": "载荷比 C/P", "value": _fmt(C / P, 2), "unit": ""},
            {"label": "可靠性系数 a1=1", "value": "90%", "unit": "可靠度"},
        ],
        "verdict": {"level": level, "text": text},
        "steps": [
            "L10 = (C / P)^ε = (%s / %s)^%.3f = %s 百万转" % (_fmt(C, 0), _fmt(P, 0), eps, _fmt(L10, 2)),
            "L10h = 10^6 × L10 / (60 × n) = 10^6 × %s / (60 × %s) = %s h" % (_fmt(L10, 2), _fmt(n, 0), _fmt(L10h, 0)),
        ],
        "notes": [
            "球轴承寿命指数 ε=3，滚子轴承 ε=10/3；当量动载荷 P 应已计入径向/轴向载荷系数 X、Y。",
            "若载荷为冲击或高温工况，应引入载荷系数 fp 与温度系数 ft。",
        ],
    }


# ─────────────────────────── 2. 螺栓预紧力与拧紧扭矩 ───────────────────────────

def _bolt_torque(inp: dict) -> dict:
    size = str(inp.get("size", "M8") or "M8")
    if size not in BOLT_AS:
        size = "M8"
    cls = str(inp.get("cls", "8.8") or "8.8")
    if cls not in BOLT_CLASSES:
        cls = "8.8"
    util = _f(inp, "util", 0.7, 0.1, 0.95)       # 预紧利用系数（F / Rp0.2·As）
    K = _f(inp, "K", 0.20, 0.08, 0.40)           # 拧紧扭矩系数
    As = BOLT_AS[size]
    Rp, Rm = BOLT_CLASSES[cls]
    d = float(size[1:])
    F = util * Rp * As                            # 预紧力 N
    T = K * F * d / 1000.0                        # N·m
    sigma = F / As                                # MPa
    ratio = sigma / Rp
    level = "ok" if ratio <= 0.72 else ("warn" if ratio <= 0.85 else "bad")
    text = "预紧力 %.1f kN，拧紧扭矩 %.1f N·m，螺栓应力 %.0f MPa（%.0f%% Rp0.2）" % (
        F / 1000.0, T, sigma, ratio * 100.0)
    # 公称直径对应的建议拧紧扭矩（0.2 系数，0.7 利用）作参考
    return {
        "summary": [
            {"label": "公称应力截面积 As", "value": _fmt(As, 2), "unit": "mm²"},
            {"label": "预紧力 F", "value": _fmt(F / 1000.0, 2), "unit": "kN"},
            {"label": "拧紧扭矩 T", "value": _fmt(T, 2), "unit": "N·m"},
            {"label": "螺栓拉应力 σ", "value": _fmt(sigma, 0), "unit": "MPa"},
            {"label": "屈服强度 Rp0.2", "value": _fmt(Rp, 0), "unit": "MPa"},
        ],
        "verdict": {"level": level, "text": text},
        "steps": [
            "As(%s) = %s mm²，性能等级 %s：Rp0.2 = %s MPa，Rm = %s MPa" % (size, _fmt(As, 2), cls, _fmt(Rp, 0), _fmt(Rm, 0)),
            "F = φ × Rp0.2 × As = %s × %s × %s = %s N" % (_fmt(util, 2), _fmt(Rp, 0), _fmt(As, 2), _fmt(F, 1)),
            "T = K × F × d = %s × %s × %s / 1000 = %s N·m" % (_fmt(K, 2), _fmt(F, 1), _fmt(d, 1), _fmt(T, 2)),
            "σ = F / As = %s / %s = %s MPa，利用率 σ/Rp0.2 = %.0f%%" % (_fmt(F, 1), _fmt(As, 2), _fmt(sigma, 1), ratio * 100),
        ],
        "notes": [
            "预紧利用系数一般取 0.6~0.8；扭矩系数 K：钢-钢干摩擦 0.2，涂润滑脂 0.15~0.18，达克罗 0.22~0.28。",
            "紧固扭矩离散度较大，关键连接建议采用扭矩-转角法或液压拉伸，并做防松处理。",
        ],
    }


# ─────────────────────────── 3. 轴扭转强度与刚度 ───────────────────────────

def _shaft_torsion(inp: dict) -> dict:
    P = _f(inp, "P", 5.0, 0.0, 5000.0)           # kW
    n = _f(inp, "n", 1450.0, 1.0, 100000.0)      # r/min
    d = _f(inp, "d", 25.0, 1.0, 2000.0)          # 外径 mm
    di = _f(inp, "di", 0.0, 0.0, 1999.0)         # 内径 mm（空心轴）
    L = _f(inp, "L", 200.0, 1.0, 20000.0)        # 轴段长度 mm
    allow_twist = _f(inp, "allow_twist", 0.5, 0.05, 5.0)  # 许用扭转角 °/m
    mat_key = _sel(inp, "mat", SHAFT_MATS, "45")
    mat = SHAFT_MATS[mat_key]
    if di >= d * 0.95:
        di = 0.0
    alpha = di / d if di > 0 else 0.0
    T = 9550.0 * P / n * 1000.0                  # N·mm
    Wt = math.pi * d ** 3 * (1 - alpha ** 4) / 16.0
    Ip = math.pi * d ** 4 * (1 - alpha ** 4) / 32.0
    tau = T / Wt
    theta = T * 1000.0 / (mat["G"] * Ip) * 180.0 / math.pi  # °/m
    d_min = (16.0 * T / (math.pi * mat["tau"] * (1 - alpha ** 4))) ** (1.0 / 3.0)
    r_tau = tau / mat["tau"]
    r_th = theta / allow_twist
    worst = max(r_tau, r_th)
    level = _verdict(worst)
    ok = r_tau <= 1.0 and r_th <= 1.0
    if ok:
        text = "扭转切应力 %s MPa ≤ %s MPa，扭转角 %s °/m ≤ %s °/m，满足要求" % (
            _fmt(tau, 1), _fmt(mat["tau"], 0), _fmt(theta, 3), _fmt(allow_twist, 2))
    else:
        bad = []
        if r_tau > 1.0:
            bad.append("强度不足（最小轴径应 ≥ %s mm）" % _fmt(d_min, 1))
        if r_th > 1.0:
            bad.append("扭转角超限")
        text = "校核不通过：" + "；".join(bad)
    return {
        "summary": [
            {"label": "扭矩 T", "value": _fmt(T / 1000.0, 2), "unit": "N·m"},
            {"label": "抗扭截面系数 Wt", "value": _fmt(Wt, 1), "unit": "mm³"},
            {"label": "扭转切应力 τ", "value": _fmt(tau, 2), "unit": "MPa"},
            {"label": "许用切应力 [τ]", "value": _fmt(mat["tau"], 0), "unit": "MPa"},
            {"label": "扭转角 θ", "value": _fmt(theta, 4), "unit": "°/m"},
            {"label": "按强度最小轴径", "value": _fmt(d_min, 2), "unit": "mm"},
            {"label": "该轴段总扭转角", "value": _fmt(theta * L / 1000.0, 4), "unit": "°"},
        ],
        "verdict": {"level": level, "text": text},
        "steps": [
            "T = 9550 × P / n = 9550 × %s / %s = %s N·m" % (_fmt(P, 2), _fmt(n, 0), _fmt(T / 1000.0, 2)),
            "α = di/d = %s / %s = %s；Wt = πd³(1-α⁴)/16 = %s mm³" % (_fmt(di, 1), _fmt(d, 1), _fmt(alpha, 3), _fmt(Wt, 1)),
            "τ = T / Wt = %s MPa；Ip = πd⁴(1-α⁴)/32 = %s mm⁴" % (_fmt(tau, 2), _fmt(Ip, 1)),
            "θ = T / (G·Ip) = %s / (%s × %s) = %s °/m" % (_fmt(T, 0), _fmt(mat["G"], 0), _fmt(Ip, 1), _fmt(theta, 5)),
            "按强度：d ≥ (16T / (π[τ](1-α⁴)))^(1/3) = %s mm" % _fmt(d_min, 2),
        ],
        "notes": [
            "材料：%s，许用切应力取 %s MPa，剪切模量 G = %s MPa。" % (mat["name"], _fmt(mat["tau"], 0), _fmt(mat["G"], 0)),
            "一般传动轴许用扭转角 [θ] 取 0.5~1 °/m，精密轴取 0.25~0.5 °/m；未计入弯矩与键槽削弱（单键槽轴径宜增大 5%~7%）。",
        ],
    }


# ─────────────────────────── 4. 直齿圆柱齿轮简化校核 ───────────────────────────

def _gear_check(inp: dict) -> dict:
    m = _f(inp, "m", 2.0, 0.1, 50.0)             # 模数 mm
    z1 = _f(inp, "z1", 20.0, 6.0, 200.0)
    z2 = _f(inp, "z2", 40.0, 6.0, 500.0)
    b = _f(inp, "b", 20.0, 1.0, 1000.0)          # 齿宽 mm
    T = _f(inp, "T", 50.0, 0.0, 1e7)             # 小齿轮扭矩 N·m
    KA = _f(inp, "KA", 1.25, 0.5, 3.0)           # 使用系数
    mat_key = _sel(inp, "mat", GEAR_MATS, "45")
    mat = GEAR_MATS[mat_key]
    SH = _f(inp, "SH", 1.1, 0.5, 3.0)            # 接触安全系数要求
    SF = _f(inp, "SF", 1.25, 0.5, 3.0)           # 弯曲安全系数要求
    d1 = m * z1
    d2 = m * z2
    u = z2 / z1
    Ft = 2.0 * T * 1000.0 / d1                   # N
    # 简化：动载/齿向载荷系数合并 KV·KFβ ≈ 1.3
    K = KA * 1.3
    YFa, YSa = 2.80, 1.55                        # 标准齿形（z≈20）近似
    sigmaF = K * Ft * YFa * YSa / (b * m)        # MPa
    ZE, ZH, Zeps = 189.8, 2.5, 0.88
    sigmaH = ZE * ZH * Zeps * math.sqrt(K * Ft / (b * d1) * (u + 1.0) / u)
    SF_calc = mat["sf"] / sigmaF if sigmaF > 0 else 99
    SH_calc = mat["sh"] / sigmaH if sigmaH > 0 else 99
    okF = SF_calc >= SF
    okH = SH_calc >= SH
    ratio = max(SF / SF_calc if SF_calc > 0 else 9, SH / SH_calc if SH_calc > 0 else 9)
    level = "ok" if (okF and okH and ratio <= 0.9) else ("warn" if (okF and okH) else "bad")
    if okF and okH:
        text = "齿根弯曲与齿面接触强度均满足：SF=%.2f（≥%s），SH=%.2f（≥%s）" % (SF_calc, _fmt(SF, 2), SH_calc, _fmt(SH, 2))
    else:
        bad = []
        if not okF:
            bad.append("齿根弯曲不足 SF=%.2f < %s（建议增大模数/齿宽）" % (SF_calc, _fmt(SF, 2)))
        if not okH:
            bad.append("齿面接触不足 SH=%.2f < %s（建议增大齿宽/直径或提高材料）" % (SH_calc, _fmt(SH, 2)))
        text = "校核不通过：" + "；".join(bad)
    return {
        "summary": [
            {"label": "分度圆直径 d1 / d2", "value": "%s / %s" % (_fmt(d1, 2), _fmt(d2, 2)), "unit": "mm"},
            {"label": "传动比 u", "value": _fmt(u, 3), "unit": ""},
            {"label": "圆周力 Ft", "value": _fmt(Ft, 1), "unit": "N"},
            {"label": "齿根弯曲应力 σF", "value": _fmt(sigmaF, 1), "unit": "MPa"},
            {"label": "弯曲安全系数 SF", "value": _fmt(SF_calc, 2), "unit": ""},
            {"label": "齿面接触应力 σH", "value": _fmt(sigmaH, 1), "unit": "MPa"},
            {"label": "接触安全系数 SH", "value": _fmt(SH_calc, 2), "unit": ""},
        ],
        "verdict": {"level": level, "text": text},
        "steps": [
            "d1 = m·z1 = %s × %s = %s mm；d2 = m·z2 = %s mm；u = z2/z1 = %s" % (
                _fmt(m, 2), _fmt(z1, 0), _fmt(d1, 2), _fmt(d2, 2), _fmt(u, 3)),
            "Ft = 2T / d1 = 2 × %s N·m / %s mm = %s N" % (_fmt(T, 2), _fmt(d1, 2), _fmt(Ft, 1)),
            "K = KA × 1.3 = %s；σF = K·Ft·YFa·YSa/(b·m) = %s × %s × 2.80 × 1.55 / (%s × %s) = %s MPa" % (
                _fmt(K, 3), _fmt(K, 3), _fmt(Ft, 1), _fmt(b, 1), _fmt(m, 2), _fmt(sigmaF, 1)),
            "σH = ZE·ZH·Zε·√(K·Ft/(b·d1)·(u+1)/u) = %s MPa" % _fmt(sigmaH, 1),
            "SF = σFlim/σF = %s / %s = %s；SH = σHlim/σH = %s / %s = %s" % (
                _fmt(mat["sf"], 0), _fmt(sigmaF, 1), _fmt(SF_calc, 2), _fmt(mat["sh"], 0), _fmt(sigmaH, 1), _fmt(SH_calc, 2)),
        ],
        "notes": [
            "材料：%s（σFlim=%s MPa，σHlim=%s MPa）。" % (mat["name"], _fmt(mat["sf"], 0), _fmt(mat["sh"], 0)),
            "简化算法：动载与齿向载荷系数合并取 1.3，YFa/YSa 取标准齿形近似值 2.80/1.55，接触强度系数取 ZE=189.8、ZH=2.5、Zε=0.88；未计入重合度、变位与齿面粗糙度。",
            "重要齿轮请按 GB/T 3480（ISO 6336）逐项精确校核。",
        ],
    }


# ─────────────────────────── 5. 圆柱螺旋压缩弹簧 ───────────────────────────

def _spring_check(inp: dict) -> dict:
    d = _f(inp, "d", 1.5, 0.1, 60.0)             # 弹簧丝直径 mm
    D = _f(inp, "D", 12.0, 0.5, 600.0)           # 中径 mm
    n = _f(inp, "n", 8.0, 0.5, 500.0)            # 有效圈数
    F = _f(inp, "F", 50.0, 0.0, 1e6)             # 工作载荷 N
    mat_key = _sel(inp, "mat", SPRING_MATS, "carbon")
    mat = SPRING_MATS[mat_key]
    if D <= d * 1.5:
        D = d * 1.5
    C = D / d
    K = (4 * C - 1) / (4 * C - 4) + 0.615 / C    # Wahl 系数
    G = mat["G"]
    k = G * d ** 4 / (8.0 * D ** 3 * n)          # N/mm
    f = F / k if k > 0 else 0.0
    tau = K * 8.0 * F * D / (math.pi * d ** 3)
    Ls = (n + 2.0) * d                           # 压并高度（两端并紧磨平）
    tau_allow = mat["tau"]
    ratio = tau / tau_allow
    level = _verdict(ratio)
    if ratio <= 1.0:
        text = "最大切应力 %s MPa ≤ %s MPa（利用率 %.0f%%），弹簧刚度 %s N/mm，工作变形 %s mm" % (
            _fmt(tau, 1), _fmt(tau_allow, 0), ratio * 100, _fmt(k, 3), _fmt(f, 2))
    else:
        text = "切应力 %s MPa 超过许用 %s MPa，建议增大丝径或减小中径/载荷" % (_fmt(tau, 1), _fmt(tau_allow, 0))
    return {
        "summary": [
            {"label": "旋绕比 C = D/d", "value": _fmt(C, 2), "unit": ""},
            {"label": "Wahl 曲度系数 K", "value": _fmt(K, 3), "unit": ""},
            {"label": "弹簧刚度 k", "value": _fmt(k, 3), "unit": "N/mm"},
            {"label": "工作变形 f", "value": _fmt(f, 2), "unit": "mm"},
            {"label": "最大切应力 τ", "value": _fmt(tau, 1), "unit": "MPa"},
            {"label": "许用切应力 [τ]", "value": _fmt(tau_allow, 0), "unit": "MPa"},
            {"label": "压并高度 Hs≈", "value": _fmt(Ls, 2), "unit": "mm"},
            {"label": "自由长度参考（压并+变形+余量）", "value": _fmt(Ls + f + n * 0.5 + 2 * d, 1), "unit": "mm"},
        ],
        "verdict": {"level": level, "text": text},
        "steps": [
            "C = D/d = %s；K = (4C-1)/(4C-4) + 0.615/C = %s" % (_fmt(C, 3), _fmt(K, 4)),
            "k = G·d⁴/(8·D³·n) = %s × %s⁴ / (8 × %s³ × %s) = %s N/mm" % (
                _fmt(G, 0), _fmt(d, 2), _fmt(D, 2), _fmt(n, 1), _fmt(k, 3)),
            "f = F/k = %s / %s = %s mm" % (_fmt(F, 1), _fmt(k, 3), _fmt(f, 2)),
            "τ = K·8FD/(πd³) = %s × 8 × %s × %s / (π × %s³) = %s MPa" % (
                _fmt(K, 4), _fmt(F, 1), _fmt(D, 2), _fmt(d, 2), _fmt(tau, 1)),
        ],
        "notes": [
            "材料：%s，取许用切应力 %s MPa、G = %s MPa。" % (mat["name"], _fmt(tau_allow, 0), _fmt(G, 0)),
            "推荐旋绕比 C = 4~10（常用 5~8）；压并高度估算按两端并紧磨平（总圈数 n+2）。疲劳寿命、共振与稳定性需按 GB/T 23935 进一步校核。",
        ],
    }


# ─────────────────────────── 6. 梁弯曲挠度与应力 ───────────────────────────

def _beam_deflection(inp: dict) -> dict:
    support = _sel(inp, "support", {
        "simple_center": "简支梁 · 跨中集中力",
        "simple_uniform": "简支梁 · 均布载荷",
        "cantilever_end": "悬臂梁 · 自由端集中力",
        "cantilever_uniform": "悬臂梁 · 均布载荷",
    }, "simple_center")
    L = _f(inp, "L", 500.0, 1.0, 100000.0)       # 跨度 mm
    F = _f(inp, "F", 500.0, 0.0, 1e7)            # 集中力 N
    w = _f(inp, "w", 1.0, 0.0, 1e5)              # 均布载荷 N/mm
    b = _f(inp, "b", 20.0, 0.1, 5000.0)          # 截面宽 mm
    h = _f(inp, "h", 40.0, 0.1, 5000.0)          # 截面高 mm
    E = _f(inp, "E", 206.0, 1.0, 1000.0) * 1000.0  # GPa → MPa
    allow_sigma = _f(inp, "allow_sigma", 235.0, 1.0, 5000.0)
    allow_ratio = _f(inp, "allow_ratio", 250.0, 50.0, 5000.0)  # L/allow_ratio
    I = b * h ** 3 / 12.0
    W = b * h ** 2 / 6.0
    if support == "simple_center":
        M = F * L / 4.0
        delta = F * L ** 3 / (48.0 * E * I)
        formula = "M = FL/4，δ = FL³/(48EI)"
    elif support == "simple_uniform":
        M = w * L ** 2 / 8.0
        delta = 5.0 * w * L ** 4 / (384.0 * E * I)
        formula = "M = wL²/8，δ = 5wL⁴/(384EI)"
    elif support == "cantilever_end":
        M = F * L
        delta = F * L ** 3 / (3.0 * E * I)
        formula = "M = FL，δ = FL³/(3EI)"
    else:
        M = w * L ** 2 / 2.0
        delta = w * L ** 4 / (8.0 * E * I)
        formula = "M = wL²/2，δ = wL⁴/(8EI)"
    sigma = M / W
    delta_allow = L / allow_ratio
    r_s = sigma / allow_sigma
    r_d = delta / delta_allow
    ok_s, ok_d = r_s <= 1.0, r_d <= 1.0
    worst = max(r_s, r_d)
    level = _verdict(worst)
    if ok_s and ok_d:
        text = "最大弯曲应力 %s MPa ≤ %s MPa，最大挠度 %s mm ≤ %s mm（L/%s），满足要求" % (
            _fmt(sigma, 1), _fmt(allow_sigma, 0), _fmt(delta, 3), _fmt(delta_allow, 3), _fmt(allow_ratio, 0))
    else:
        bad = []
        if not ok_s:
            bad.append("弯曲强度不足（需 W ≥ %s mm³）" % _fmt(M / allow_sigma, 1))
        if not ok_d:
            bad.append("挠度超限（需 I ≥ %s mm⁴）" % _fmt(I * r_d, 1))
        text = "校核不通过：" + "；".join(bad)
    return {
        "summary": [
            {"label": "截面惯性矩 I", "value": _fmt(I, 1), "unit": "mm⁴"},
            {"label": "抗弯截面系数 W", "value": _fmt(W, 1), "unit": "mm³"},
            {"label": "最大弯矩 M", "value": _fmt(M / 1000.0, 2), "unit": "N·m"},
            {"label": "最大弯曲应力 σ", "value": _fmt(sigma, 2), "unit": "MPa"},
            {"label": "最大挠度 δ", "value": _fmt(delta, 4), "unit": "mm"},
            {"label": "许用挠度 L/%s" % _fmt(allow_ratio, 0), "value": _fmt(delta_allow, 4), "unit": "mm"},
        ],
        "verdict": {"level": level, "text": text},
        "steps": [
            "I = b·h³/12 = %s × %s³ / 12 = %s mm⁴；W = b·h²/6 = %s mm³" % (
                _fmt(b, 1), _fmt(h, 1), _fmt(I, 1), _fmt(W, 1)),
            formula,
            "M = %s N·mm；σ = M/W = %s MPa ≤ [σ] = %s MPa" % (_fmt(M, 0), _fmt(sigma, 2), _fmt(allow_sigma, 0)),
            "δ = %s mm（E = %s MPa），许用 δ = L/%s = %s mm" % (_fmt(delta, 4), _fmt(E, 0), _fmt(allow_ratio, 0), _fmt(delta_allow, 4)),
        ],
        "notes": [
            "矩形截面：Q235 [σ]≈140~160 MPa（按安全系数），此处默认 [σ]=235 MPa 为材料屈服强度上限；工程中宜取 0.6~0.7 倍屈服强度作为许用应力。",
            "一般梁许用挠度取 L/250，精密或跨度过大场合取 L/500~L/1000；未计入剪切变形、自重与应力集中。",
        ],
    }


def _registry() -> list[dict]:
    return [
        {"key": "bearing_life", "name": "滚动轴承寿命", "group": "传动件",
         "desc": "按基本额定动载荷计算 L10 / L10h 寿命并校核期望寿命。",
         "inputs": [
             _num_input("C", "基本额定动载荷 C", 30500, 100, 1e7, 100, "N"),
             _num_input("P", "当量动载荷 P", 2450, 1, 1e6, 10, "N"),
             _num_input("n", "转速 n", 1450, 1, 60000, 10, "r/min"),
             {"key": "kind", "label": "轴承类型", "default": "ball", "type": "sel",
              "options": [{"value": "ball", "label": "球轴承 (ε=3)"}, {"value": "roller", "label": "滚子轴承 (ε=10/3)"}]},
             _num_input("req", "期望寿命", 15000, 0, 2e6, 100, "h"),
         ], "run": _bearing_life},
        {"key": "bolt_torque", "name": "螺栓预紧力 / 拧紧扭矩", "group": "紧固件",
         "desc": "按性能等级估算预紧力、拧紧扭矩与螺栓应力（扭紧力矩法）。",
         "inputs": [
             {"key": "size", "label": "螺纹规格", "default": "M8", "type": "sel",
              "options": [{"value": k, "label": k} for k in BOLT_AS]},
             {"key": "cls", "label": "性能等级", "default": "8.8", "type": "sel",
              "options": [{"value": k, "label": "%s（Rp0.2=%d MPa）" % (k, v[0])} for k, v in BOLT_CLASSES.items()]},
             _num_input("util", "预紧利用系数 φ", 0.7, 0.1, 0.95, 0.05, ""),
             _num_input("K", "扭矩系数 K", 0.20, 0.08, 0.40, 0.01, ""),
         ], "run": _bolt_torque},
        {"key": "shaft_torsion", "name": "轴扭转强度 / 刚度", "group": "传动件",
         "desc": "按功率/转速计算扭矩，校核实心或空心轴的切应力与扭转角。",
         "inputs": [
             _num_input("P", "传递功率 P", 5.0, 0, 5000, 0.1, "kW"),
             _num_input("n", "转速 n", 1450, 1, 100000, 10, "r/min"),
             _num_input("d", "轴外径 d", 25, 1, 2000, 0.5, "mm"),
             _num_input("di", "轴内径 di（0=实心）", 0, 0, 1999, 0.5, "mm"),
             _num_input("L", "轴段长度 L", 200, 1, 20000, 10, "mm"),
             _sel_input("mat", "材料", "45", SHAFT_MATS),
             _num_input("allow_twist", "许用扭转角 [θ]", 1.0, 0.05, 5, 0.05, "°/m"),
         ], "run": _shaft_torsion},
        {"key": "gear_check", "name": "直齿圆柱齿轮简化校核", "group": "传动件",
         "desc": "估算齿根弯曲应力与齿面接触应力，给出弯曲/接触安全系数。",
         "inputs": [
             _num_input("m", "模数 m", 2.0, 0.1, 50, 0.1, "mm"),
             _num_input("z1", "小齿轮齿数 z1", 20, 6, 200, 1, ""),
             _num_input("z2", "大齿轮齿数 z2", 40, 6, 500, 1, ""),
             _num_input("b", "齿宽 b", 25, 1, 1000, 1, "mm"),
             _num_input("T", "小齿轮扭矩 T", 10, 0, 1e7, 1, "N·m"),
             _num_input("KA", "使用系数 KA", 1.25, 0.5, 3, 0.05, ""),
             _sel_input("mat", "齿轮材料", "45", GEAR_MATS),
             _num_input("SH", "要求接触安全系数 SH", 1.1, 0.5, 3, 0.05, ""),
             _num_input("SF", "要求弯曲安全系数 SF", 1.25, 0.5, 3, 0.05, ""),
         ], "run": _gear_check},
        {"key": "spring_check", "name": "圆柱螺旋压缩弹簧", "group": "弹性元件",
         "desc": "计算弹簧刚度、变形、最大切应力（含 Wahl 系数）与压并高度。",
         "inputs": [
             _num_input("d", "弹簧丝直径 d", 1.5, 0.1, 60, 0.1, "mm"),
             _num_input("D", "弹簧中径 D", 12, 0.5, 600, 0.5, "mm"),
             _num_input("n", "有效圈数 n", 8, 0.5, 500, 0.5, ""),
             _num_input("F", "工作载荷 F", 50, 0, 1e6, 1, "N"),
             _sel_input("mat", "材料", "carbon", SPRING_MATS),
         ], "run": _spring_check},
        {"key": "beam_deflection", "name": "梁弯曲强度 / 挠度", "group": "结构",
         "desc": "简支梁/悬臂梁在集中力或均布载荷下的最大弯矩、应力与挠度。",
         "inputs": [
             {"key": "support", "label": "支承与载荷形式", "default": "simple_center", "type": "sel",
              "options": [{"value": "simple_center", "label": "简支梁 · 跨中集中力"},
                          {"value": "simple_uniform", "label": "简支梁 · 均布载荷"},
                          {"value": "cantilever_end", "label": "悬臂梁 · 自由端集中力"},
                          {"value": "cantilever_uniform", "label": "悬臂梁 · 均布载荷"}]},
             _num_input("L", "跨度 L", 500, 1, 100000, 10, "mm"),
             _num_input("F", "集中力 F（均布时忽略）", 500, 0, 1e7, 10, "N"),
             _num_input("w", "均布载荷 w（集中力时忽略）", 1.0, 0, 1e5, 0.1, "N/mm"),
             _num_input("b", "截面宽 b", 20, 0.1, 5000, 1, "mm"),
             _num_input("h", "截面高 h", 40, 0.1, 5000, 1, "mm"),
             _num_input("E", "弹性模量 E", 206, 1, 1000, 1, "GPa"),
             _num_input("allow_sigma", "许用弯曲应力 [σ]", 235, 1, 5000, 5, "MPa"),
             _num_input("allow_ratio", "许用挠度 L/n", 250, 50, 5000, 10, ""),
         ], "run": _beam_deflection},
    ]


CALCULATORS = _registry()
_BY_KEY = {c["key"]: c for c in CALCULATORS}


def list_calculators() -> list[dict]:
    return [{"key": c["key"], "name": c["name"], "group": c["group"], "desc": c["desc"],
             "inputs": c["inputs"]} for c in CALCULATORS]


def compute(key: str, inputs: dict | None = None) -> dict | None:
    c = _BY_KEY.get(key)
    if c is None:
        return None
    raw = inputs if isinstance(inputs, dict) else {}
    # 先以 schema 默认值补齐，再用用户输入覆盖，保证各计算器内部默认与界面一致
    inp = {spec["key"]: spec.get("default") for spec in c["inputs"]}
    inp.update({k: v for k, v in raw.items() if v is not None})
    res = c["run"](inp)
    out = {"key": c["key"], "name": c["name"], "group": c["group"], "desc": c["desc"]}
    out.update(res)
    out["disclaimer"] = DISCLAIMER
    # 回填清洗后的输入值，便于前端回显
    cleaned = {}
    for spec in c["inputs"]:
        k = spec["key"]
        if spec.get("type") == "sel":
            opts = {o["value"] for o in spec.get("options") or []}
            v = str(raw.get(k, spec.get("default", "")) or spec.get("default", ""))
            cleaned[k] = v if v in opts else spec.get("default", "")
        else:
            cleaned[k] = _f(raw, k, float(spec.get("default", 0.0)),
                            spec.get("min"), spec.get("max"))
    out["inputs"] = cleaned
    return out
