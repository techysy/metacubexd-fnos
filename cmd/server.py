#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""metacubexd fnOS 快捷方式服务：把面板请求与 API 代理到 mihomo-core。

本应用不再自带一份面板静态文件（那是第二个拷贝，会过期、更新要各装各的）。
现在做两件事：
  1. 静态文件反向代理到 mihomo-core 内核的 external-ui（默认 http://127.0.0.1:9090/ui），
     面板版本永远等于 mihomo-core 装的版本 —— 在 mihomo-core 状态页点一次「面板版本」，
     两个入口（9090/ui 与本窗口）同时更新。
  2. 提供同源 API 与 WebSocket 反代（/_api/* → API_ORIGIN/*），并动态注入 config.js：
     默认指向当前访问来源的 /_api（window.location.origin + '/_api'），这样无论是
     局域网 HTTP、fnOS 桌面隧道还是外网 HTTPS（如 FN Connect），都走同源协议（HTTP/WS
     或 HTTPS/WSS），彻底避免 HTTPS 页面的混合内容（Mixed Content）拦截与外网跨网段
     直连 9090 失败问题。

路由：
  GET /            → 代理 /ui/（index.html）
  GET /config.js   → 本地生成（注入 defaultBackendURL）
  GET /__version   → 问 mihomo-core 状态页要面板版本（9092/api/health）
  GET /__ping      → 本服务存活检查（cmd/main 就绪探测用）
  POST /upgrade    → 提示改由 mihomo-core 更新（兼容旧调用方）
  * /_api/*        → 同源反向代理到 API_ORIGIN/*（支持 HTTP 方法与 WebSocket Upgrade）
  GET 其余路径      → 原样代理到 /ui/<path>；无扩展名且 404 时回落 index.html（SPA）

只信任固定上游（API_ORIGIN，默认 127.0.0.1 的 mihomo），请求路径做规范化并拒绝越界，不接受外部指定上游。
"""
import http.client
import io
import json
import os
import posixpath
import re
import select
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("MCXD_PORT", "9091"))
# mihomo-core：内核 API（面板静态文件所在）与状态页（版本查询）
UPSTREAM_UI = os.environ.get("MCXD_UPSTREAM", "http://127.0.0.1:9090/ui").rstrip("/")
API_ORIGIN = os.environ.get("MCXD_API_ORIGIN", "http://127.0.0.1:9090").rstrip("/")
STATUS_API = os.environ.get("MCXD_STATUS", "http://127.0.0.1:9092").rstrip("/")
# 注入给面板的后端地址：
# - "same-origin"：始终使用 window.location.origin + '/_api'（默认，兼容 HTTPS 外网与局域网）
# - 显式 URL（如 http://...）：HTTP 下直连，HTTPS 下自动回退到同源 '/_api' 防混合内容拦截
# - ""：空串（面板按自身默认探测）
BACKEND = (os.environ.get("MCXD_BACKEND") or "").strip()
UA = "metacubexd-fnos/shortcut"
LOG = os.environ.get("MCXD_LOG", "")
MAX_BYTES = 20 * 1024 * 1024
TIMEOUT = 15

_API_PARSED = urllib.parse.urlsplit(API_ORIGIN)
API_HOST = _API_PARSED.hostname or "127.0.0.1"
API_PORT = _API_PARSED.port or (443 if _API_PARSED.scheme == "https" else 80)
API_BASE_PATH = _API_PARSED.path.rstrip("/")

# 扩展名 → MIME（代理透传时上游已带 content-type，这里只用于本地生成的文件）
HOP_BY_HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
              "te", "trailer", "transfer-encoding", "upgrade",
              "content-encoding", "content-length"}  # 长度与编码由本服务重算
REQ_HOP_BY_HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
                  "te", "trailer", "transfer-encoding", "upgrade",
                  "host", "content-length", "accept-encoding"}


def _log(msg):
    if not LOG:
        return
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            import time
            f.write("%s %s\n" % (time.strftime("%F %T"), msg))
    except Exception:
        pass


def config_js():
    """生成 config.js：面板启动时读 window.__METACUBEXD_CONFIG__。

    - BACKEND == 'same-origin'：始终指向 window.location.origin + '/_api'
    - BACKEND 为显式 URL：HTTP 环境使用配置地址，HTTPS 下若配置为 http:// 则自动切换同源 '/_api'
    - BACKEND == ''：返回空串（兼容面板自身同源探测）
    """
    if BACKEND == "same-origin":
        return (
            "(function () {\n"
            "  var origin = (typeof window !== 'undefined' && window.location && window.location.origin) ? window.location.origin : '';\n"
            "  window.__METACUBEXD_CONFIG__ = {\n"
            "    defaultBackendURL: origin ? (origin + '/_api') : '/_api',\n"
            "    githubToken: '',\n"
            "  };\n"
            "})();\n"
        ).encode("utf-8")
    if not BACKEND:
        return ("window.__METACUBEXD_CONFIG__ = {\n"
                "  defaultBackendURL: '',\n"
                "  githubToken: '',\n"
                "}\n").encode("utf-8")
    esc = BACKEND.replace("\\", "\\\\").replace("'", "\\'")
    return (
        "(function () {\n"
        "  var configured = '%s';\n"
        "  var hasWin = typeof window !== 'undefined' && window.location;\n"
        "  var isHttps = hasWin && window.location.protocol === 'https:';\n"
        "  var url = (isHttps && configured.indexOf('http://') === 0 && window.location.origin)\n"
        "    ? (window.location.origin + '/_api')\n"
        "    : configured;\n"
        "  window.__METACUBEXD_CONFIG__ = {\n"
        "    defaultBackendURL: url,\n"
        "    githubToken: '',\n"
        "  };\n"
        "})();\n" % esc
    ).encode("utf-8")


NOT_READY_PAGE = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>Mihomo 面板</title><style>body{font-family:-apple-system,'Segoe UI','Microsoft YaHei',sans-serif;
background:#f5f6f8;color:#1a1a1a;display:flex;min-height:100vh;align-items:center;justify-content:center}
.card{background:#fff;border-radius:14px;box-shadow:0 2px 10px rgba(0,0,0,.06);padding:28px 32px;max-width:520px}
h2{margin:0 0 10px}p{margin:6px 0;font-size:14px;color:#555;line-height:1.7}
code{background:#f4f5f7;border-radius:4px;padding:1px 6px}a{color:#ff6a00}</style></head>
<body><div class="card"><h2>连不上 mihomo-core 的面板</h2>
<p>本窗口是 <b>mihomo-core</b> 内置面板（MetaCubeXD）的快捷方式，面板文件由内核在
<code>http://<NAS>:9090/ui/</code> 托管，这里只做代理。</p>
<p>请先确认：</p>
<p>1. 已安装并启动 <b>Mihomo Core</b> 应用（本应用只是入口，不提供代理与面板本体）<br>
2. 内核已挂载面板：打开 mihomo-core 状态页（<code>http://<NAS>:9092</code>），
「面板版本」应显示版本号；显示「未安装」就点它装一下（会自动挂载并重启内核一次）</p>
<p>上游地址：<code>%s</code></p></div></body></html>"""


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "metacubexd-shortcut/1.0"

    def log_message(self, fmt, *args):
        _log("%s %s" % (self.address_string(), fmt % args))

    # ── 基础响应 ─────────────────────────────
    def _send(self, code, body, ctype, extra=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        try:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False), "application/json; charset=utf-8")

    @staticmethod
    def _has_traversal(raw_subpath):
        decoded = urllib.parse.unquote(raw_subpath or "/")
        if "\\" in decoded:
            return True
        for seg in decoded.split("/"):
            if seg == "..":
                return True
        return False

    # ── 路径 → 上游 URL ──────────────────────
    def _target(self, raw_path):
        """把本地请求映射到上游。不变式：代理目标永远在 API_ORIGIN 的 /ui/ 子树内。

        先对本地路径做 normpath（折叠 ../），再统一挂到 /ui 下，最后校验归一结果
        仍以 /ui/ 开头 —— 越界（../ 逃出面板根）直接拒绝。注意不能用 normpath 处理
        完整 URL：它会把 "http://" 折叠成 "http:/"，把合法地址也判成越界。
        """
        sp = urllib.parse.urlsplit(raw_path)
        if self._has_traversal(sp.path):
            return None          # 原始路径含 .. 段（含编码）：直接拒绝，不做归一后放行
        path = posixpath.normpath(sp.path or "/")
        if path == "/ui":
            path = "/ui/"
        if path in ("/", "."):
            path = "/ui/"
        elif not (path == "/ui/" or path.startswith("/ui/")):
            path = "/ui" + path
        if ".." in path.split("/") or not path.startswith("/ui/"):
            return None
        url = API_ORIGIN + path
        if sp.query:
            url = url + "?" + sp.query
        return url

    def _api_target(self, raw_path):
        """把 /_api/* 映射到上游 Mihomo API 路径（含 query）。拒绝越界。"""
        sp = urllib.parse.urlsplit(raw_path)
        if self._has_traversal(sp.path):
            return None
        path = sp.path or "/"
        if path == "/_api":
            sub = "/"
        elif path.startswith("/_api/"):
            sub = path[len("/_api"):]
        else:
            return None
        norm = posixpath.normpath(sub)
        if not norm.startswith("/"):
            norm = "/" + norm
        if sub.endswith("/") and norm != "/":
            norm += "/"
        if ".." in norm.split("/"):
            return None
        target = API_BASE_PATH + norm
        if sp.query:
            target += "?" + sp.query
        return target

    def _is_ws_upgrade(self):
        upgrade = (self.headers.get("Upgrade") or "").strip().lower()
        conn = (self.headers.get("Connection") or "").lower()
        return self.command == "GET" and upgrade == "websocket" and "upgrade" in conn

    def _handle_api(self):
        if self._is_ws_upgrade():
            return self._proxy_websocket()
        return self._proxy_api()

    def _proxy_api(self):
        target = self._api_target(self.path)
        if target is None:
            return self._send(400, "bad path", "text/plain; charset=utf-8")
        try:
            length = int(self.headers.get("Content-Length", 0) or 0)
        except ValueError:
            return self._send(400, "invalid content-length", "text/plain; charset=utf-8")
        if length < 0 or length > MAX_BYTES:
            return self._send(413, "request entity too large", "text/plain; charset=utf-8")
        body = self.rfile.read(length) if length else None

        fwd_headers = {"Host": "%s:%d" % (API_HOST, API_PORT), "Accept-Encoding": "identity"}
        for k, v in self.headers.items():
            if k.lower() not in REQ_HOP_BY_HOP:
                fwd_headers[k] = v

        conn = None
        try:
            conn = http.client.HTTPConnection(API_HOST, API_PORT, timeout=TIMEOUT)
            conn.request(self.command, target, body=body, headers=fwd_headers)
            resp = conn.getresponse()
            no_body = self.command == "HEAD" or resp.status in (204, 304) or (100 <= resp.status < 200)
            resp_body = b"" if no_body else resp.read(MAX_BYTES + 1)
            if len(resp_body) > MAX_BYTES:
                return self._send(502, "upstream response too large", "text/plain; charset=utf-8")

            self.send_response(resp.status)
            for k, v in resp.getheaders():
                if k.lower() not in HOP_BY_HOP:
                    self.send_header(k, v)
            if not no_body:
                self.send_header("Content-Length", str(len(resp_body)))
            self.end_headers()
            if resp_body and self.command != "HEAD":
                self.wfile.write(resp_body)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            _log("api proxy %s %s failed: %r" % (self.command, target, e))
            self._json({"ok": False, "message": "mihomo-core API 不可达"}, 502)
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    def _proxy_websocket(self):
        target = self._api_target(self.path)
        if target is None:
            return self._send(400, "bad path", "text/plain; charset=utf-8")

        up = None
        try:
            up = socket.create_connection((API_HOST, API_PORT), timeout=TIMEOUT)
            lines = ["GET %s HTTP/1.1" % target]
            has_host = False
            for k, v in self.headers.items():
                kl = k.lower()
                if kl.startswith("proxy-"):
                    continue
                if kl == "host":
                    lines.append("Host: %s:%d" % (API_HOST, API_PORT))
                    has_host = True
                else:
                    lines.append("%s: %s" % (k, v))
            if not has_host:
                lines.append("Host: %s:%d" % (API_HOST, API_PORT))
            req_raw = ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1", "replace")
            up.sendall(req_raw)

            buf = b""
            while b"\r\n\r\n" not in buf:
                chunk = up.recv(4096)
                if not chunk:
                    break
                buf += chunk
                if len(buf) > 65536:
                    break
            if b"\r\n\r\n" not in buf:
                return self._send(502, "bad upstream websocket handshake", "text/plain; charset=utf-8")

            head_end = buf.index(b"\r\n\r\n") + 4
            head_bytes = buf[:head_end]
            extra = buf[head_end:]

            status_line = head_bytes.split(b"\r\n", 1)[0]
            parts = status_line.split(b" ", 2)
            is_101 = len(parts) >= 2 and parts[1] == b"101"

            client_sock = self.connection
            client_sock.sendall(head_bytes)
            if extra:
                client_sock.sendall(extra)

            if not is_101:
                self.close_connection = True
                return

            self.close_connection = True
            up.settimeout(None)
            client_sock.settimeout(None)
            while True:
                rlist, _, _ = select.select([client_sock, up], [], [], 300)
                if not rlist:
                    continue
                for s in rlist:
                    data = s.recv(65536)
                    if not data:
                        return
                    dst = up if s is client_sock else client_sock
                    dst.sendall(data)
        except (BrokenPipeError, ConnectionResetError, OSError) as e:
            _log("ws proxy %s ended: %r" % (target, e))
            self.close_connection = True
        finally:
            if up is not None:
                try:
                    up.close()
                except Exception:
                    pass

    def _fetch(self, url, method="GET"):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"},
                                     method=method)
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            data = r.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                raise HttpTooBig()
            headers = {}
            ctype = r.getheader("Content-Type") or "application/octet-stream"
            for k, v in r.getheaders():
                if k.lower() not in HOP_BY_HOP:
                    headers.setdefault(k, v)
            return r.status, ctype, data, headers

    # ── GET / HEAD ───────────────────────────
    def do_GET(self):  # noqa: N802
        path = urllib.parse.urlsplit(self.path).path
        if path == "/_api" or path.startswith("/_api/"):
            return self._handle_api()
        if path == "/__ping":
            return self._json({"ok": True, "app": "metacubexd-fnos", "mode": "proxy"})
        if path == "/__version":
            return self._version()
        if path == "/config.js":
            return self._send(200, config_js(), "application/javascript; charset=utf-8")
        if path == "/upgrade":
            return self._json({"ok": False,
                               "message": "面板已内置于 mihomo-core：请在其状态页(:9092)点「面板版本」更新"})
        url = self._target(self.path)
        if url is None:
            return self._send(400, "bad path", "text/plain; charset=utf-8")
        try:
            status, ctype, data, headers = self._fetch(url)
            self._send(status, data, ctype, headers)
        except HttpTooBig:
            self._send(502, "upstream response too large", "text/plain; charset=utf-8")
        except urllib.error.HTTPError as e:
            # SPA 回落：无扩展名的前端路由 404 时给 index.html
            if e.code == 404 and "." not in posixpath.basename(path):
                try:
                    status, ctype, data, headers = self._fetch(UPSTREAM_UI + "/")
                    return self._send(status, data, ctype, headers)
                except Exception:
                    pass
            self._send(e.code, e.read()[:65536] if e.fp else b"",
                       e.headers.get("Content-Type") or "text/plain; charset=utf-8")
        except Exception as e:
            _log("proxy %s failed: %r" % (url, e))
            self._send(502, NOT_READY_PAGE % url, "text/html; charset=utf-8")

    def do_HEAD(self):  # noqa: N802
        self.do_GET()

    def do_POST(self):  # noqa: N802
        path = urllib.parse.urlsplit(self.path).path
        if path == "/_api" or path.startswith("/_api/"):
            return self._handle_api()
        try:
            length = int(self.headers.get("Content-Length", 0) or 0)
        except ValueError:
            length = 0
        if length:
            self.rfile.read(min(length, 65536))
        if path == "/upgrade":
            return self._json({"ok": False,
                               "message": "面板已内置于 mihomo-core：请在其状态页(:9092)点「面板版本」更新"})
        self._json({"ok": False, "message": "本入口只做代理，不支持 POST"}, 405)

    def _dispatch_other(self):
        path = urllib.parse.urlsplit(self.path).path
        if path == "/_api" or path.startswith("/_api/"):
            return self._handle_api()
        self._json({"ok": False, "message": "不支持的请求方法"}, 405)

    def do_PUT(self):  # noqa: N802
        self._dispatch_other()

    def do_PATCH(self):  # noqa: N802
        self._dispatch_other()

    def do_DELETE(self):  # noqa: N802
        self._dispatch_other()

    def do_OPTIONS(self):  # noqa: N802
        self._dispatch_other()

    # ── 版本查询：问 mihomo-core 状态页 ──────
    def _version(self):
        ver = ""
        served = False
        try:
            with urllib.request.urlopen(STATUS_API + "/api/health", timeout=5) as r:
                d = json.loads(r.read().decode("utf-8", "replace"))
            ver = d.get("panel_version") or ""
        except Exception as e:
            _log("version query failed: %r" % e)
        try:
            with urllib.request.urlopen(UPSTREAM_UI + "/", timeout=5) as r:
                served = r.status == 200
        except Exception:
            served = False
        self._json({"ok": bool(ver) or served, "version": ver, "served": served,
                    "upstream": UPSTREAM_UI})


class HttpTooBig(Exception):
    pass


def main():
    httpd = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    _log("shortcut proxy start :%d -> %s (backend=%r)" % (PORT, UPSTREAM_UI, BACKEND))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    sys.exit(main())
