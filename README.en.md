# MetaCubeXD for fnOS — panel shortcut

A fnOS desktop-window **shortcut** to the MetaCubeXD panel built into [mihomo-core](https://github.com/techysy/mihomo-core-fnos). Manage rules, nodes and connections in its own window.

[![GitHub release](https://img.shields.io/github/v/release/techysy/metacubexd-fnos?label=Release&color=blue)](https://github.com/techysy/metacubexd-fnos/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/techysy/metacubexd-fnos/blob/main/LICENSE)
[![fnOS 1.1.31xx](https://img.shields.io/badge/fnOS-1.1.31xx+-orange.svg)](https://developer.fnnas.com/docs/guide)
[![requires mihomo-core >= 1.2.0](https://img.shields.io/badge/requires%20mihomo--core-%E2%89%A5%201.2.0-orange)](https://github.com/techysy/mihomo-core-fnos)

> Since **v2.0.0** this app ships **no panel files**: the panel itself is served by the mihomo core's `external-ui` at `http://<NAS>:9090/ui/`. This package only ① reverse-proxies the panel UI and `/_api` controller endpoints (HTTP + WebSocket) so both fnOS desktop windows and external HTTPS access work out of the box, and ② injects the same-origin backend URL via `config.js`. The panel version always equals whatever mihomo-core has installed — one update click there refreshes both entries.

- [中文 README](./README.md)

---

## Requirement

- **Install and start [Mihomo Core](https://github.com/techysy/mihomo-core-fnos) ≥ v1.2.0 first** (the built-in-panel release). This app provides no proxy and no panel of its own; without the core it shows a guidance page.
- The old self-contained app (1.271.x, bundled `www/`) is mutually exclusive with this shortcut — uninstall it before installing v2.

## Quick Install

1. Download `metacubexd-2.x.x.fpk` from [Releases](https://github.com/techysy/metacubexd-fnos/releases)
2. fnOS **App Center → Manual Install** → select the fpk
3. Click the **Mihomo 面板** desktop icon (port 9091) — a standalone fnOS window opens the panel
4. The panel auto-connects to the Mihomo API via the built-in same-origin `/_api` proxy (nothing to fill in)

## App Settings

Optionally set the Mihomo API address in **App Center → App Settings** (leave empty for auto):

| Setting | Default | Description |
|---------|---------|-------------|
| Mihomo API address | empty | Leave empty to connect via the built-in `/_api` same-origin proxy to `127.0.0.1:9090` (works for both external HTTPS and LAN). Only fill in if connecting directly to another machine, e.g. `http://192.168.31.101:9090` |

**Restart** the app to apply (App Center → Stop → Start).

## Ports

| Service | Port | Owner |
|---------|------|-------|
| This shortcut | 9091 | metacubexd (proxy) |
| Panel + Mihomo API | 9090 (`/ui/`) | mihomo-core |
| Mihomo HTTP proxy | 7890 | mihomo-core |
| mihomo-core status page | 9092 | mihomo-core |

## How it works

```
fnOS desktop / external HTTPS (FN Connect)
  └─▶ :9091 cmd/server.py (reverse proxy)
        ├─ /config.js     generated locally: defaults to window.location.origin + '/_api'
        ├─ /_api/*        same-origin reverse proxy to http://127.0.0.1:9090/* (REST + WebSocket)
        ├─ /__version     asks mihomo-core status page (:9092/api/health)
        ├─ POST /upgrade  returns guidance (panel updates happen in mihomo-core)
        └─ everything else proxied to http://127.0.0.1:9090/ui/...
                             (SPA routes fall back to index.html on 404)
```

The upstream is pinned to the local mihomo core (never caller-controlled); paths are normalized and traversal (`..`) is rejected. The `/_api/*` same-origin proxy (`GET/POST/PUT/PATCH/DELETE/OPTIONS` + `WebSocket Upgrade`) routes external HTTPS access through `https://.../_api` and `wss://.../_api`, avoiding browser Mixed Content blocks and unreachable LAN IPs.

## Tests

```bash
python3 scripts/selftest.py   # offline: fake mihomo /ui + fake status page, 53 checks
```

## Remote Access Note (FN Connect / HTTPS)

Since **v2.0.2**, external HTTPS access (e.g. FN Connect) works directly via the built-in `/_api` same-origin proxy without exposing port 9090. If upgrading from an older version and the browser still remembers a stale `http://192.168.x.x:9090` endpoint in `localStorage`, switch the backend in the panel settings to the current origin's `/_api` URL or clear site data. Set a Mihomo `secret` when enabling remote access. Details: [TROUBLESHOOTING.md](./TROUBLESHOOTING.md).

## Related

- [mihomo-core-fnos](https://github.com/techysy/mihomo-core-fnos) — the core + built-in panel this shortcuts to
- [MetaCubeX/metacubexd](https://github.com/MetaCubeX/metacubexd) — panel upstream · [live demo](https://metacubex.github.io/metacubexd/)
- [fnOS Developer Docs](https://developer.fnnas.com/docs/guide)

## License

MIT — same as [MetaCubeX/metacubexd](https://github.com/MetaCubeX/metacubexd)
