#!/usr/bin/env python3
"""flomo 笔记分析看板 —— 本地服务 & 命令行。

用法：
    python3 app.py demo            # 生成样例数据（第一次跑用这个）
    python3 app.py import 导出.zip  # 导入真实导出（zip 或 html）
    python3 app.py serve           # 启动看板 http://127.0.0.1:8770
    python3 app.py build           # 仅重算 dashboard.json
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import threading
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
sys.path.insert(0, os.path.join(BASE_DIR, "vendor"))

from core import analysis, parser, store  # noqa: E402

DATA_DIR = os.environ.get("FLOMO_DATA_DIR") or os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "flomo.sqlite")
JSON_PATH = os.path.join(DATA_DIR, "dashboard.json")
WEB_DIR = os.path.join(BASE_DIR, "web")
MAX_UPLOAD = 200 * 1024 * 1024

_rebuild_lock = threading.Lock()


# ---------------------------------------------------------------------------
# 业务
# ---------------------------------------------------------------------------

def rebuild(conn=None) -> dict:
    conn = conn or store.connect(DB_PATH)
    memos = store.load_memos(conn)
    row = conn.execute("SELECT value FROM meta WHERE key='mode'").fetchone()
    mode = row["value"] if row else "real"
    data = analysis.build_analysis(memos, mode=mode)
    with _rebuild_lock:
        tmp = JSON_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, JSON_PATH)
    return data


def import_file(path: str, replace: bool = False, display_name: str | None = None) -> dict:
    parsed = parser.parse_file(path)
    memos = parsed["memos"]
    conn = store.connect(DB_PATH)
    row = conn.execute("SELECT value FROM meta WHERE key='mode'").fetchone()
    current_mode = row["value"] if row else "real"
    demo_rows = conn.execute("SELECT COUNT(*) AS n FROM memos WHERE id LIKE 'demo_%'").fetchone()["n"]
    cleared = False
    if replace or (current_mode == "demo" and demo_rows):
        store.clear_all(conn)
        cleared = True
    added, updated, total = store.upsert_memos(conn, memos)
    store.log_import(conn, display_name or os.path.basename(path), parsed["source_kind"], added, updated, total)
    conn.execute(
        "INSERT INTO meta(key,value) VALUES('mode','real') ON CONFLICT(key) DO UPDATE SET value='real'"
    )
    conn.commit()
    data = rebuild(conn)
    return {
        "added": added,
        "updated": updated,
        "total": total,
        "cleared": cleared,
        "count": data["meta"]["count"],
        "first": data["meta"]["first"],
        "last": data["meta"]["last"],
    }


def load_demo() -> dict:
    from core import demo

    memos = demo.generate_memos()
    out_dir = os.path.join(BASE_DIR, "data", "demo")
    os.makedirs(out_dir, exist_ok=True)
    html_path = os.path.join(out_dir, "biji.html")
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(demo.render_html(memos))

    conn = store.connect(DB_PATH)
    store.clear_all(conn)
    added, _, total = store.upsert_memos(conn, memos)
    store.log_import(conn, "biji.html（样例）", "demo", added, 0, total)
    conn.execute(
        "INSERT INTO meta(key,value) VALUES('mode','demo') ON CONFLICT(key) DO UPDATE SET value='demo'"
    )
    conn.commit()
    rebuild(conn)
    return {"added": added, "total": total}


def build_only() -> dict:
    conn = store.connect(DB_PATH)
    return rebuild(conn)


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    server_version = "flomo-dashboard/1.0"

    def log_message(self, fmt, *args):  # 安静一点
        if os.environ.get("FLOMO_DEBUG"):
            super().log_message(fmt, *args)

    # -- helpers ---------------------------------------------------------
    def _json(self, payload: dict, status: int = 200):
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path: str, content_type: str | None = None):
        if not os.path.isfile(path):
            self._json({"error": "not found"}, 404)
            return
        with open(path, "rb") as f:
            body = f.read()
        self.send_response(200)
        self.send_header("Content-Type", content_type or _guess_type(path))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Filename")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.send_header("Content-Length", "0")
        self.end_headers()

    # -- routes ----------------------------------------------------------
    def do_GET(self):
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            return self._file(os.path.join(WEB_DIR, "index.html"), "text/html; charset=utf-8")
        if path == "/api/status":
            conn = store.connect(DB_PATH)
            row = conn.execute("SELECT value FROM meta WHERE key='mode'").fetchone()
            return self._json(
                {
                    "mode": row["value"] if row else "empty",
                    "count": store.count_memos(conn),
                    "last_import": store.last_import(conn),
                }
            )
        if path == "/api/random":
            return self._random_memo()
        if path == "/api/data":
            if not os.path.exists(JSON_PATH):
                return self._json({"error": "请先导入数据", "hint": "python3 app.py demo 或导入导出文件"}, 404)
            return self._file(JSON_PATH, "application/json; charset=utf-8")
        # 静态资源
        rel = path.lstrip("/")
        target = os.path.normpath(os.path.join(WEB_DIR, rel))
        if not target.startswith(WEB_DIR):
            return self._json({"error": "forbidden"}, 403)
        return self._file(target)

    def _random_memo(self):
        qs = parse_qs(urlparse(self.path).query)
        exclude = (qs.get("exclude") or [""])[0]
        conn = store.connect(DB_PATH)
        row = conn.execute(
            "SELECT id, created_at, content, tags, chars, images FROM memos "
            "WHERE id != ? ORDER BY RANDOM() LIMIT 1",
            (exclude,),
        ).fetchone()
        if row is None:
            self._json({"error": "还没有笔记"}, 404)
            return
        self._json(
            {
                "note": {
                    "id": row["id"],
                    "created_at": row["created_at"],
                    "content": row["content"],
                    "tags": json.loads(row["tags"] or "[]"),
                    "chars": row["chars"],
                    "images": row["images"],
                },
                "total": store.count_memos(conn),
            }
        )

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/api/import":
            return self._handle_import()
        if path == "/api/demo":
            data = load_demo()
            return self._json({"ok": True, **data})
        if path == "/api/rebuild":
            data = build_only()
            return self._json({"ok": True, "count": data["meta"]["count"]})
        self._json({"error": "not found"}, 404)

    def _handle_import(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return self._json({"error": "空文件"}, 400)
        if length > MAX_UPLOAD:
            return self._json(
                {
                    "error": "文件超过 200MB。导出包通常大部分是图片/录音，看板只需要其中的 HTML。"
                             "请在终端执行：python3 app.py import \"文件路径\""
                },
                413,
            )
        filename = unquote((self.headers.get("X-Filename") or "upload.html")).strip()
        filename = os.path.basename(filename).replace("\n", "").replace("\r", "")
        ext = os.path.splitext(filename)[1].lower() or ".html"
        if ext not in (".html", ".htm", ".zip", ".json"):
            return self._json({"error": "只支持 .zip / .html / .json"}, 400)

        body = self.rfile.read(length)
        tmpdir = tempfile.mkdtemp(prefix="flomo_upload_")
        tmp = os.path.join(tmpdir, "upload" + ext)
        with open(tmp, "wb") as f:
            f.write(body)
        try:
            result = import_file(tmp, replace=False, display_name=filename)
        except Exception as exc:  # noqa: BLE001
            return self._json({"error": str(exc)}, 400)
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
        self._json({"ok": True, **result, "filename": filename})


def _guess_type(path: str) -> str:
    import mimetypes

    ctype, _ = mimetypes.guess_type(path)
    if path.endswith((".js", ".mjs")):
        return "application/javascript; charset=utf-8"
    if path.endswith(".css"):
        return "text/css; charset=utf-8"
    if path.endswith(".html"):
        return "text/html; charset=utf-8"
    return ctype or "application/octet-stream"


def serve(port: int, host: str, open_browser: bool):
    httpd = ThreadingHTTPServer((host, port), Handler)
    url = f"http://{host}:{port}"
    print(f"  flomo 笔记分析看板  ->  {url}")
    print("  Ctrl+C 停止\n")
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n  已停止")


# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="flomo 笔记分析看板")
    sub = ap.add_subparsers(dest="cmd")

    p_serve = sub.add_parser("serve", help="启动看板")
    p_serve.add_argument("--port", type=int, default=8770)
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--open", action="store_true")

    p_import = sub.add_parser("import", help="导入 flomo 导出文件")
    p_import.add_argument("path")
    p_import.add_argument("--replace", action="store_true", help="清空现有数据后导入")

    sub.add_parser("demo", help="生成并载入样例数据")
    sub.add_parser("build", help="重算看板数据")

    args = ap.parse_args()
    cmd = args.cmd or "serve"
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)

    if cmd == "demo":
        result = load_demo()
        print(f"  已生成样例数据：{result['total']} 条")
    elif cmd == "import":
        result = import_file(args.path, replace=args.replace)
        print(
            f"  导入完成：新增 {result['added']}，更新 {result['updated']}，"
            f"当前共 {result['count']} 条（{result['first']} ~ {result['last']}）"
        )
        if result["cleared"]:
            print("  已清空原有样例/旧数据")
    elif cmd == "build":
        data = build_only()
        print(f"  已重算：{data['meta']['count']} 条")
    else:
        serve(getattr(args, "port", 8770), getattr(args, "host", "127.0.0.1"), getattr(args, "open", False))


if __name__ == "__main__":
    main()
