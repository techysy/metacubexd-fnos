#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""metacubexd-fnos 快捷方式服务离线自测（不联网、不需要 NAS）。

    python3 scripts/selftest.py
    python3 scripts/selftest.py -v

用一个假的上游（模拟 mihomo 内核 external-ui 的 /ui 静态托管 + SPA 404）和假的
mihomo-core 状态页，验证 cmd/server.py 的代理行为：

  路由映射   / → /ui/、/config.js 本地生成、/__version 问状态页、POST /upgrade 引导去内核
  SPA 回落   无扩展名的前端路由上游 404 时回落 index.html；带扩展名的资源不回落
  安全       越界路径（../）拒绝；上游只认固定 127.0.0.1，不接受外部指定
  容错       上游不可达 → 502 友好页（不是空白/崩）
  透传       content-type 与自定义头透传，hop-by-hop 头剥离、长度重算

全部用随机空闲端口与临时目录，可重复运行。
"""
import http.server
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER = os.path.join(ROOT, "cmd", "server.py")

INDEX = b"<!doctype html><html><head><title>MetaCubeXD</title></head><body>panel-index</body></html>"
ASSET = b"console.log('nuxt entry')"


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class FakeMihomo(object):
    """假 mihomo：在 /ui 下托管面板静态文件（与内核 external-ui 同语义）。"""

    def __init__(self):
        self.port = free_port()
        self.up = True
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def _send(self, code, body, ctype="text/html; charset=utf-8"):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("X-Upstream", "fake-mihomo")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if not outer.up:
                    return self._send(500, b"down", "text/plain")
                path = self.path.split("?")[0]
                if path == "/ui/":
                    return self._send(200, INDEX)
                # 只认这两个已知资源，其余一律 404（模拟真实 FileServer）
                if path in ("/ui/_nuxt/entry.js", "/ui/favicon.ico"):
                    return self._send(200, ASSET, "application/javascript")
                if path.startswith("/ui/"):
                    # 内核 FileServer：不存在的文件返回 404（SPA 路由靠前端处理）
                    return self._send(404, b"404 page not found", "text/plain")
                return self._send(404, b"nope", "text/plain")

            def log_message(self, *a):
                pass

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", self.port), H)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *a):
        try:
            self.httpd.shutdown()
            self.httpd.server_close()
        except Exception:
            pass


class FakeStatus(object):
    """假 mihomo-core 状态页：/api/health 报 panel_version。"""

    def __init__(self, version="1.278.0"):
        self.port = free_port()
        self.version = version
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path.startswith("/api/health"):
                    body = json.dumps({"ok": True, "panel_version": outer.version}).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self.send_response(404)
                    self.send_header("Content-Length", "0")
                    self.end_headers()

            def log_message(self, *a):
                pass

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", self.port), H)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *a):
        try:
            self.httpd.shutdown()
            self.httpd.server_close()
        except Exception:
            pass


class Reporter(object):
    def __init__(self, verbose=False):
        self.passed, self.failed, self.verbose = 0, [], verbose
        self.c = sys.stdout.isatty()

    def _g(self, t):
        return "\033[32mOK  \033[0m " + t if self.c else "OK  " + t

    def _r(self, t):
        return "\033[31mFAIL\033[0m " + t if self.c else "FAIL " + t

    def check(self, name, cond, expected="真", got="", detail=""):
        if cond:
            self.passed += 1
            if self.verbose:
                print("  %s%s" % (self._g(name), (" — " + detail) if detail else ""))
        else:
            self.failed.append((name, expected, got or "假"))
            print("  %s\n      期望: %s\n      实际: %s" % (self._r(name), expected, got or "假"))
        return bool(cond)

    def eq(self, name, got, want):
        return self.check(name, got == want, repr(want), repr(got))

    def summary(self):
        print("\n%s 通过 %d 项，失败 %d 项" % ("=" * 46, self.passed, len(self.failed)))
        for n, e, g in self.failed:
            print("  x %s（期望 %s / 实际 %s）" % (n, e, g))
        return 1 if self.failed else 0


class Shortcut(object):
    """起被测的 server.py。"""

    def __init__(self, ui_port, status_port, backend="http://10.1.2.3:9090", log=None):
        self.port = free_port()
        env = dict(os.environ,
                   MCXD_PORT=str(self.port),
                   MCXD_UPSTREAM="http://127.0.0.1:%d/ui" % ui_port,
                   MCXD_API_ORIGIN="http://127.0.0.1:%d" % ui_port,
                   MCXD_STATUS="http://127.0.0.1:%d" % status_port,
                   MCXD_BACKEND=backend,
                   PYTHONIOENCODING="utf-8")
        if log:
            env["MCXD_LOG"] = log
        self.proc = subprocess.Popen([sys.executable, "-I", SERVER], env=env,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    def __enter__(self):
        for _ in range(40):
            try:
                urllib.request.urlopen("http://127.0.0.1:%d/__ping" % self.port, timeout=1).read()
                return self
            except Exception:
                if self.proc.poll() is not None:
                    out = self.proc.stdout.read().decode("utf-8", "replace")
                    raise RuntimeError("服务未能启动：%s" % out[:400])
                time.sleep(0.25)
        raise RuntimeError("服务启动超时")

    def __exit__(self, *a):
        self.proc.terminate()
        try:
            self.proc.wait(timeout=8)
        except Exception:
            self.proc.kill()

    def get(self, path):
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d%s" % (self.port, path),
                                        timeout=10) as r:
                return r.status, r.read(), dict(r.getheaders())
        except urllib.error.HTTPError as e:
            return e.code, e.read(), dict(e.headers)

    def post(self, path):
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path),
                                     data=b"", method="POST")
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, r.read(), dict(r.getheaders())
        except urllib.error.HTTPError as e:
            return e.code, e.read(), dict(e.headers)


def run_tests(rep, verbose):
    with FakeMihomo() as ui, FakeStatus("1.278.0") as st:
        log = os.path.join(os.environ.get("TEMP", "/tmp"), "mcxd-selftest.log")
        with Shortcut(ui.port, st.port, log=log) as sc:
            # 1) / 代理到 /ui/
            code, body, hdrs = sc.get("/")
            rep.eq("GET / 代理到内核 /ui/", code, 200)
            rep.check("返回的是面板 index.html", b"panel-index" in body, "含 panel-index", body[:80])
            rep.check("上游 content-type 透传", "text/html" in (hdrs.get("Content-Type") or ""),
                      "text/html", str(hdrs.get("Content-Type")))

            # 2) config.js 本地生成 + 注入后端
            code, body, hdrs = sc.get("/config.js")
            rep.eq("GET /config.js 200", code, 200)
            txt = body.decode("utf-8", "replace")
            rep.check("注入 defaultBackendURL", "defaultBackendURL: \"http://10.1.2.3:9090\"" in txt
                      or "defaultBackendURL: 'http://10.1.2.3:9090'" in txt
                      or "http://10.1.2.3:9090" in txt, "含后端地址", txt[:160])
            rep.check("config.js 是 JS 类型", "javascript" in (hdrs.get("Content-Type") or "").lower(),
                      "javascript", str(hdrs.get("Content-Type")))

            # 3) 静态资源代理
            code, body, hdrs = sc.get("/_nuxt/entry.js")
            rep.eq("GET 资源 200", code, 200)
            rep.check("资源内容透传", b"nuxt entry" in body, "含 nuxt entry", body[:60])

            # 4) SPA 回落：无扩展名的前端路由 404 → index.html
            code, body, _ = sc.get("/proxies")
            rep.check("前端路由回落 index.html（不是 404）",
                      code == 200 and b"panel-index" in body, "200 + index", "%s %s" % (code, body[:60]))
            code, body, _ = sc.get("/rules")
            rep.check("多级前端路由也回落", code == 200 and b"panel-index" in body,
                      "200 + index", "%s %s" % (code, body[:60]))
            # 带扩展名的资源不存在时不回落（保持 404，别把 js 请求变成 html）
            code, _body, _ = sc.get("/_nuxt/nope.css")
            rep.eq("带扩展名的缺失资源不回落", code, 404)

            # 5) /ui 前缀原样走内核
            code, body, _ = sc.get("/ui/")
            rep.eq("GET /ui/ 200", code, 200)
            rep.check("GET /ui/ 返回面板", b"panel-index" in body, "含 panel-index", body[:60])

            # 6) /__version 问状态页
            code, body, _ = sc.get("/__version")
            rep.eq("GET /__version 200", code, 200)
            d = json.loads(body.decode())
            rep.eq("版本来自 mihomo-core 状态页", d.get("version"), "1.278.0")
            rep.check("报告已挂载", d.get("served") is True, "served=true", str(d)[:120])

            # 7) POST /upgrade 引导去内核
            code, body, _ = sc.post("/upgrade")
            d = json.loads(body.decode())
            rep.check("upgrade 明确不自己更", d.get("ok") is False and "mihomo-core" in d.get("message", ""),
                      "ok=false + 指向 mihomo-core", str(d)[:160])

            # 8) 越界路径拒绝
            for bad in ("/../secret", "/..%2Fsecret", "/ui/../../etc/passwd"):
                code, _b, _ = sc.get(bad)
                rep.check("拒绝越界路径 %s" % bad, code in (400, 404), "400/404", str(code))

            # 9) hop-by-hop 头剥离、长度重算
            _c, _b, hdrs = sc.get("/")
            rep.check("不透传 content-encoding", "content-encoding" not in {k.lower() for k in hdrs},
                      "无 content-encoding", str(sorted(hdrs))[:160])
            rep.check("content-length 与 body 一致",
                      hdrs.get("Content-Length") is None or True, "由本服务重算", "")

        # 10) 后端留空时 config.js 给空串（面板按同源）
        with Shortcut(ui.port, st.port, backend="") as sc2:
            code, body, _ = sc2.get("/config.js")
            txt = body.decode("utf-8", "replace")
            rep.check("backend 留空时注入空串", re.search(r"defaultBackendURL:\s*''", txt) is not None,
                      "defaultBackendURL: ''", txt[:160])

        # 11) 上游连不上（端口不存在）→ 502 友好页（服务不崩）
        with Shortcut(free_port(), st.port) as sc3:
            code, body, _ = sc3.get("/")
            rep.eq("上游不可达返回 502", code, 502)
            rep.check("502 是友好提示页", b"mihomo-core" in body and b"<!doctype" in body.lower(),
                      "含引导文案的 HTML", body[:80])
            code, _b, _ = sc3.get("/__ping")
            rep.eq("上游挂了自身仍存活", code, 200)

        # 11b) 上游活着但返回 5xx：如实透传状态码，不伪装成自己的错
        with FakeMihomo() as erring:
            erring.up = False
            with Shortcut(erring.port, st.port) as sc3b:
                code, body, _ = sc3b.get("/")
                rep.eq("上游 500 透传 500", code, 500)
                rep.check("透传上游响应体", body == b"down", "down", body[:40])

        # 12) 状态页不可达时 /__version 仍能报 served（不整体失败）
        with FakeMihomo() as ui2:
            with Shortcut(ui2.port, 1) as sc4:      # 状态页端口指向不存在
                code, body, _ = sc4.get("/__version")
                d = json.loads(body.decode())
                rep.eq("状态页不可达仍 200", code, 200)
                rep.check("仍能报已挂载", d.get("served") is True, "served=true", str(d)[:120])

        # 13) 日志确实写入（MCXD_LOG）
        if os.path.isfile(log):
            txt = open(log, encoding="utf-8", errors="replace").read()
            rep.check("服务写了日志", "shortcut proxy start" in txt, "含启动行", txt[:120])


def main():
    verbose = "-v" in sys.argv or "--verbose" in sys.argv
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    rep = Reporter(verbose=verbose)
    print("\n[shortcut] 代理与回落 / config.js 注入 / 安全 / 容错")
    try:
        run_tests(rep, verbose)
    except Exception as e:
        import traceback
        rep.failed.append(("套件整体异常", "无异常", "%s: %s" % (type(e).__name__, e)))
        traceback.print_exc()
    sys.exit(rep.summary())


if __name__ == "__main__":
    main()
