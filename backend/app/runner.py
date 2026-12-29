# -*- coding: utf-8 -*-
"""沙箱执行：在受限子进程中运行 build123d 脚本并收集导出文件。"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import config


def _worker_env(workdir):
    env = {}
    for k in ("PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "LD_LIBRARY_PATH",
              "USERPROFILE", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP"):
        if k in os.environ:
            env[k] = os.environ[k]
    env.update({
        "HOME": workdir,
        "LANG": "C.UTF-8",
        "PYTHONIOENCODING": "utf-8",
        "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
    })
    return env


def _strip_tree_sids(node, keep=None):
    if not isinstance(node, dict):
        return
    sid = node.get("sid")
    if sid is not None and (keep is None or sid not in keep):
        node.pop("sid", None)
        node.pop("hlm", None)
    for c in node.get("children") or []:
        _strip_tree_sids(c, keep)


def run_code(code, stl_path=None, step_path=None, dxf_path=None, flat_svg_path=None, drawing_path=None, hl_dir=None,
             pick_path=None, timeout=None, input_files=None):
    """执行脚本。

    成功返回 (meta, None)；失败返回 (None, 错误信息)。
    meta 含 volume/bbox/cyl/arcs/bmin/valid/watertight/free_edges/solids 以及 flat/flat_dxf/flat_svg/drawing 标记。
    给出 stl_path/step_path/dxf_path/flat_svg_path/drawing_path 时，对应文件会移动到这些位置（仅当其存在）。
    给出 hl_dir 时，特征树各节点对应的着色高亮 STL 会移动为该目录下的 hl_<sid>.stl。
    给出 pick_path 时，3D 面/边拾取数据（CFPK 二进制）会移动到该位置。
    给出 input_files（{工作目录内文件名: 本地源路径}）时，先把输入文件复制到沙箱工作目录供脚本读取（如 import_step）。
    """
    workdir = tempfile.mkdtemp(prefix="cadforge_job_")
    try:
        if input_files:
            for name, src in input_files.items():
                base = os.path.basename(str(name))
                if not base or base in (".", "..") or base == "code.py":
                    continue
                if not src or not os.path.isfile(str(src)):
                    continue
                try:
                    shutil.copyfile(str(src), os.path.join(workdir, base))
                except OSError:
                    pass
        code_file = os.path.join(workdir, "code.py")
        out_stl = os.path.join(workdir, "out.stl")
        out_step = os.path.join(workdir, "out.step")
        out_dxf = os.path.join(workdir, "out.dxf")
        out_flat_svg = os.path.join(workdir, "out.flat.svg")
        out_drawing = os.path.join(workdir, "out.drawing.json")
        out_pick = os.path.join(workdir, "out.pick.bin")
        with open(code_file, "w", encoding="utf-8") as f:
            f.write(code)
        try:
            proc = subprocess.run(
                [sys.executable, "-I", str(config.WORKER_PATH), code_file, out_stl, workdir,
                 out_step, out_dxf, out_flat_svg, out_drawing, out_pick],
                cwd=workdir, capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=timeout or config.WORKER_TIMEOUT, env=_worker_env(workdir),
            )
        except subprocess.TimeoutExpired:
            return None, "脚本运行超时（超过 %s 秒）" % (timeout or config.WORKER_TIMEOUT)

        result = None
        for line in (proc.stdout or "").splitlines():
            if line.startswith("___RESULT___"):
                try:
                    result = json.loads(line[len("___RESULT___"):])
                except ValueError:
                    result = None
        if not result:
            tail = ((proc.stderr or "") + "\n" + (proc.stdout or "")).strip()[-800:]
            return None, "执行器异常：" + (tail or ("退出码 %s" % proc.returncode))
        if not result.get("ok"):
            return None, str(result.get("error") or "未知错误")

        vol = float(result.get("volume") or 0)
        bbox = [float(x) for x in (result.get("bbox") or [])]
        if vol <= 0 or len(bbox) != 3 or min(bbox) <= 0:
            return None, "生成了空实体或退化几何"
        if max(bbox) > config.MAX_DIM_MM:
            return None, "模型尺寸 %.0fmm 超出上限（最大 %.0fmm）" % (max(bbox), config.MAX_DIM_MM)

        def _move(src, dst):
            if dst and os.path.isfile(src) and os.path.getsize(src) > 0:
                d = Path(dst)
                d.parent.mkdir(parents=True, exist_ok=True)
                try:
                    shutil.move(src, str(d))
                except Exception:  # noqa: BLE001
                    shutil.copyfile(src, str(d))
                return True
            return False

        has_stl = _move(out_stl, stl_path)
        has_step = _move(out_step, step_path)
        has_dxf = _move(out_dxf, dxf_path) and bool(result.get("flat_dxf"))
        has_flat_svg = _move(out_flat_svg, flat_svg_path) and bool(result.get("flat_svg"))
        has_drawing = _move(out_drawing, drawing_path) and bool(result.get("drawing"))
        has_pick = bool(result.get("pick")) and _move(out_pick, pick_path)

        hl_count = 0
        hl_keep = None
        if hl_dir:
            hl_keep = set()
            try:
                hd = Path(hl_dir)
                if hd.is_dir():
                    for old in hd.glob("hl_*.stl"):
                        try:
                            old.unlink()
                        except OSError:
                            pass
                for name in sorted(os.listdir(workdir)):
                    if not (name.startswith("out.hl.") and name.endswith(".stl")):
                        continue
                    mid = name[len("out.hl."):-len(".stl")]
                    if not mid.isdigit():
                        continue
                    hd.mkdir(parents=True, exist_ok=True)
                    if _move(os.path.join(workdir, name), str(hd / ("hl_%s.stl" % mid))):
                        hl_keep.add(int(mid))
            except Exception:  # noqa: BLE001
                hl_keep = set()
            hl_count = len(hl_keep)

        meta = {"volume": round(vol, 2), "bbox": [round(x, 2) for x in bbox]}
        area = result.get("area")
        if isinstance(area, (int, float)) and area > 0:
            meta["area"] = round(float(area), 2)
        cent = result.get("centroid")
        if isinstance(cent, list) and len(cent) == 3:
            meta["centroid"] = [round(float(x), 2) for x in cent]
        cyl = result.get("cyl")
        if isinstance(cyl, list) and cyl:
            meta["cyl"] = cyl
        arcs = result.get("arcs")
        if isinstance(arcs, list) and arcs:
            meta["arcs"] = arcs
        bmin = result.get("bmin")
        if isinstance(bmin, list) and len(bmin) == 3:
            meta["bmin"] = [round(float(x), 2) for x in bmin]
        if result.get("valid") is False:
            meta["valid"] = False
        if result.get("watertight") is False:
            meta["watertight"] = False
            fe = result.get("free_edges")
            if isinstance(fe, int):
                meta["free_edges"] = fe
        if isinstance(result.get("solids"), int):
            meta["solids"] = result["solids"]
        if result.get("flat") or has_dxf or has_flat_svg:
            meta["flat"] = True
        if has_dxf or result.get("flat_dxf"):
            meta["flat_dxf"] = True
        if has_flat_svg or result.get("flat_svg"):
            meta["flat_svg"] = True
        if has_drawing:
            meta["drawing"] = True
        if has_pick:
            try:
                meta["pick"] = result.get("pick")
            except Exception:  # noqa: BLE001
                meta["pick"] = True
        meta["has_step"] = bool(has_step)
        meta["has_stl"] = bool(has_stl)
        tree = result.get("tree")
        if isinstance(tree, dict) and isinstance(tree.get("root"), dict):
            try:
                # 只保留已成功保存高亮文件的节点 sid，避免前端请求不存在的高亮几何
                _strip_tree_sids(tree.get("root"), hl_keep if hl_dir else None)
                tree["hl"] = hl_count
                if len(json.dumps(tree, ensure_ascii=False)) <= 300 * 1024:
                    meta["tree"] = tree
            except (TypeError, ValueError):
                pass
        return meta, None
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
