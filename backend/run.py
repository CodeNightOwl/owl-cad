# -*- coding: utf-8 -*-
"""本地/服务器启动入口：python run.py [--port 8000]"""
import argparse
import os

import uvicorn

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default=os.environ.get("CADFORGE_HOST", "127.0.0.1"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("CADFORGE_PORT", "8000")))
    args = ap.parse_args()
    uvicorn.run("app.main:app", host=args.host, port=args.port, log_level="info")
