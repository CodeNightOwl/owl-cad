# -*- coding: utf-8 -*-
"""CADForge 后端配置：路径、AI 接口、JWT 密钥。"""
import json
import os
import secrets
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
BACKEND_DIR = APP_DIR.parent
CONFIG_PATH = Path(os.environ.get("CADFORGE_CONFIG") or (BACKEND_DIR / "config.json"))
DATA_DIR = Path(os.environ.get("CADFORGE_DATA_DIR") or (BACKEND_DIR / "data"))
FILES_DIR = DATA_DIR / "files"
DB_PATH = DATA_DIR / "cadforge.db"
WORKER_PATH = APP_DIR / "worker.py"

# 默认账号：启动时若不存在则自动创建（设为空字符串可关闭自动创建）
DEFAULT_USERNAME = os.environ.get("CADFORGE_DEFAULT_USER", "admin").strip()
DEFAULT_PASSWORD = os.environ.get("CADFORGE_DEFAULT_PASSWORD", "admin123")

TOKEN_TTL_HOURS = 24 * 30
WORKER_TIMEOUT = 60          # 执行脚本超时（秒）
MAX_DIM_MM = 2000.0          # 模型包围盒最大边长
MAX_ATTEMPTS = 2             # 生成失败时最多尝试次数（含自动修正一次）
AI_TIMEOUT = 180


def ensure_dirs():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    FILES_DIR.mkdir(parents=True, exist_ok=True)


def load_config():
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg = json.load(f) or {}
    except (OSError, ValueError):
        cfg = {}
    return cfg if isinstance(cfg, dict) else {}


def load_ai_config():
    cfg = load_config()
    ai = cfg.get("ai_api") if isinstance(cfg.get("ai_api"), dict) else {}
    env_key = os.environ.get("CADFORGE_AI_KEY")
    if env_key:
        ai = dict(ai)
        ai["api_key"] = env_key
    env_url = os.environ.get("CADFORGE_AI_URL")
    if env_url:
        ai = dict(ai)
        ai["url"] = env_url
    return ai


def jwt_secret():
    ensure_dirs()
    key_file = DATA_DIR / "jwt_secret.key"
    env = os.environ.get("CADFORGE_JWT_SECRET")
    if env:
        return env
    try:
        if key_file.is_file():
            s = key_file.read_text(encoding="utf-8").strip()
            if len(s) >= 32:
                return s
    except OSError:
        pass
    s = secrets.token_hex(32)
    try:
        key_file.write_text(s, encoding="utf-8")
        try:
            os.chmod(key_file, 0o600)
        except OSError:
            pass
    except OSError:
        pass
    return s
