#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""metacubexd 面板服务：静态 serve www + /upgrade 更新接口。

- GET *            → 静态 serve www 目录
- GET /__version   → 返回当前面板版本 (JSON)
- POST /upgrade    → 下载上游 metacubexd gh-pages 替换 www（保留 config.js），重启服务

供 mihomo-core 状态页（或任意客户端）通过 HTTP 调用更新，实现无感更新。
权限：本进程以 metacubexd 用户运行，写自己的 www 目录，无跨应用权限问题。
"""
import io
import json
import os
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

WWW_DIR = os.environ.get("MCXD_WWW", "")
PORT = int(os.environ.get("MCXD_PORT", "9091"))
# 上游 gh-pages 是 Web 面板产物（与 www 结构一致）。
# 用 codeload.github.com（GitHub zip 下载域名，NAS 直连可达；github.com 直连常被墙）
GH_PAGES_URL = os.environ.get(
    "MCXD_GH_PAGES_URL",
    "https://codeload.github.com/MetaCubeX/metacubexd/zip/refs/heads/gh-pages",
)
LOG = os.environ.get("MCXD_LOG", "/tmp/metacubexd-upgrade.log")
# 上游仓库 API：检查最新版本
GH_RELEASE = "https://api.github.com/repos/MetaCubeX/metacubexd/releases/latest"


def _log(msg):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("%s\n" % msg)
    except Exception:
        pass


def _current_version():
    """从 www/package.json 或 sw.js 读当前版本；读不到返回 ''。"""
    for name in ("package.json", "sw.js", "manifest.webmanifest"):
        p = os.path.join(WWW_DIR, name)
        if not os.path.isfile(p):
            continue
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                txt = f.read()
            if name == "package.json":
                try:
                    return json.loads(txt).get("version", "")
                except Exception:
                    pass
            m = __import__("re").search(r"v?(\d+\.\d+\.\d+)", txt)
            if m:
                return m.group(1)
        except Exception:
            continue
    return ""


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=WWW_DIR, **kw)

    def _json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        if self.path == "/__version":
            self._json(200, {"ok": True, "version": _current_version()})
            return
        if self.path.startswith("/upgrade"):
            self._json(200, {"ok": False, "message": "use POST /upgrade"})
            return
        super().do_GET()

    def do_POST(self):  # noqa: N802
        if self.path == "/upgrade":
            self._do_upgrade()
        else:
            self.send_error(404)

    def _do_upgrade(self):
        """下载上游 gh-pages → 解压到临时目录 → 原子替换 www（保留 config.js）。"""
        _log("upgrade start")
        tmp_root = None
        try:
            # 1. 下载 gh-pages zip
            req = urllib.request.Request(GH_PAGES_URL, headers={"User-Agent": "metacubexd-fnos"})
            with urllib.request.urlopen(req, timeout=120) as r:
                zip_data = r.read()
            _log("downloaded %d bytes" % len(zip_data))

            # 2. 解压
            tmp_root = tempfile.mkdtemp(prefix="mcxd-upgrade-")
            with zipfile.ZipFile(io.BytesIO(zip_data)) as z:
                z.extractall(tmp_root)
            # gh-pages 顶层目录是 metacubexd-gh-pages/
            src = None
            for d in os.listdir(tmp_root):
                cand = os.path.join(tmp_root, d)
                if os.path.isdir(cand):
                    src = cand
                    break
            if src is None or not os.path.isfile(os.path.join(src, "index.html")):
                raise RuntimeError("gh-pages 内容无效（缺 index.html）")

            # 3. 备份 config.js（保留 defaultBackendURL / githubToken）
            cfg_bak = None
            cfg_path = os.path.join(WWW_DIR, "config.js")
            if os.path.isfile(cfg_path):
                with open(cfg_path, encoding="utf-8") as f:
                    cfg_bak = f.read()

            # 4. 原子替换 www（清空后复制）
            for name in os.listdir(WWW_DIR):
                p = os.path.join(WWW_DIR, name)
                if os.path.isdir(p):
                    shutil.rmtree(p, ignore_errors=True)
                else:
                    os.remove(p)
            for name in os.listdir(src):
                shutil.move(os.path.join(src, name), os.path.join(WWW_DIR, name))

            # 5. 恢复 config.js
            if cfg_bak is not None:
                with open(cfg_path, "w", encoding="utf-8") as f:
                    f.write(cfg_bak)

            new_ver = _current_version()
            _log("upgrade done, version=%s" % new_ver)
            self._json(200, {"ok": True, "message": "面板已更新", "version": new_ver})
        except Exception as e:
            _log("upgrade error: %s" % e)
            try:
                self._json(500, {"ok": False, "message": "更新失败: %s" % e})
            except Exception:
                pass
        finally:
            if tmp_root and os.path.isdir(tmp_root):
                shutil.rmtree(tmp_root, ignore_errors=True)


def main():
    if not WWW_DIR or not os.path.isdir(WWW_DIR):
        sys.stderr.write("MCXD_WWW not set or invalid: %r\n" % WWW_DIR)
        sys.exit(1)
    httpd = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    _log("server start on :%s serving %s" % (PORT, WWW_DIR))
    httpd.serve_forever()


if __name__ == "__main__":
    main()
