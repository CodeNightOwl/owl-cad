# -*- coding: utf-8 -*-
"""CADForge FastAPI 入口。"""
import logging
import os
import shutil
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import config
from .categories import category_list
from .database import Base, engine
from . import collab_ws
from .routers import advanced, auth, calc as calc_router, craft, extra, files, generate, projects, templates

log = logging.getLogger("cadforge")

APP_VERSION = "1.5.0"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    config.ensure_dirs()
    Base.metadata.create_all(bind=engine)
    seeded = auth.ensure_default_user()
    if seeded is not None:
        log.info("已创建默认账号 %s（管理员）", seeded.username)
    shutil.rmtree(config.FILES_DIR / "_staging", ignore_errors=True)
    log.info("Owl-cad 启动，数据目录 %s", config.DATA_DIR)
    yield


app = FastAPI(title="Owl-cad", version=APP_VERSION, docs_url="/api/docs", redoc_url=None,
              openapi_url="/api/openapi.json", lifespan=lifespan)

_origins = [o.strip() for o in (os.environ.get("CADFORGE_CORS") or "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def _no_cache_api(request: Request, call_next):
    resp = await call_next(request)
    if request.url.path.startswith("/api/"):
        resp.headers.setdefault("Cache-Control", "no-store")
    return resp


app.include_router(auth.router)
app.include_router(projects.router)
app.include_router(generate.router)
app.include_router(files.router)
app.include_router(templates.router)
app.include_router(extra.router)
app.include_router(calc_router.router)
app.include_router(advanced.router)
app.include_router(craft.router)
app.include_router(collab_ws.router)


@app.get("/api/health")
def health():
    ai = config.load_ai_config()
    return {"ok": True, "app": "cadforge", "version": APP_VERSION,
            "ai_configured": bool(ai.get("url") and ai.get("api_key"))}


@app.get("/api/categories")
def categories():
    return {"categories": category_list()}


@app.get("/api/meta")
def meta():
    ai = config.load_ai_config()
    return {"app": "cadforge", "version": APP_VERSION, "categories": category_list(),
            "ai_configured": bool(ai.get("url") and ai.get("api_key"))}


# ────────────────────── 前端静态资源（生产环境） ──────────────────────
def _static_root():
    cands = []
    env = os.environ.get("CADFORGE_STATIC")
    if env:
        cands.append(Path(env))
    cfg = config.load_config()
    if cfg.get("static_dir"):
        cands.append(Path(cfg["static_dir"]))
    cands.append(config.BACKEND_DIR / "web")
    cands.append(config.BACKEND_DIR.parent / "frontend" / "dist")
    for c in cands:
        try:
            r = c.resolve()
        except OSError:
            continue
        if r.is_dir() and (r / "index.html").is_file():
            return r
    return None


_STATIC = _static_root()
if _STATIC is not None:
    _assets = _STATIC / "assets"
    if _assets.is_dir():
        app.mount("/assets", StaticFiles(directory=str(_assets)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/") or full_path == "api":
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        if full_path:
            try:
                target = (_STATIC / full_path).resolve()
                if str(target).startswith(str(_STATIC) + os.sep) and target.is_file():
                    # PWA 相关文件：显式 MIME 与缓存策略（manifest / Service Worker 必须可及时更新）
                    suf = target.suffix.lower()
                    if suf == ".webmanifest":
                        return FileResponse(str(target), media_type="application/manifest+json",
                                            headers={"Cache-Control": "no-cache"})
                    if target.name == "sw.js":
                        return FileResponse(str(target), media_type="application/javascript",
                                            headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"})
                    if suf in (".png", ".svg", ".ico"):
                        return FileResponse(str(target), headers={"Cache-Control": "public, max-age=86400"})
                    return FileResponse(str(target))
            except OSError:
                pass
        return FileResponse(str(_STATIC / "index.html"), headers={"Cache-Control": "no-cache"})
else:
    @app.get("/", include_in_schema=False)
    def root():
        return {"app": "cadforge", "version": APP_VERSION, "message": "前端未构建，请使用 Vite 开发服务器或先 npm run build"}
