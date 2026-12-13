# MetaCubeXD fnOS App

[![GitHub release](https://img.shields.io/github/v/release/techysy/metacubexd-fnos?label=Latest&color=blue)](https://github.com/techysy/metacubexd-fnos/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/techysy/metacubexd-fnos/blob/main/LICENSE)
[![fnOS 1.1.31xx](https://img.shields.io/badge/fnOS-1.1.31xx+-orange.svg)](https://developer.fnnas.com/docs/guide)
[![requires mihomo-core >= 1.2.0](https://img.shields.io/badge/requires%20mihomo--core-%E2%89%A5%201.2.0-orange)](https://github.com/techysy/mihomo-core-fnos)

> **MetaCubeXD 面板快捷方式** —— 为飞牛 NAS (fnOS) 提供一个独立桌面窗口入口，打开 [mihomo-core](https://github.com/techysy/mihomo-core-fnos) 内置的 MetaCubeXD 面板，管理规则、节点、连接。
>
> A fnOS desktop-window **shortcut** to the MetaCubeXD panel built into [mihomo-core](https://github.com/techysy/mihomo-core-fnos).

自 v2.0.0 起本应用**不再自带面板静态文件**：面板本体由 mihomo-core 内核的 external-ui 托管（`http://<NAS>:9090/ui/`），本应用只做两件事 —— ① 反向代理内核面板与 `/_api` 控制器接口（含 WebSocket），让 fnOS 桌面窗口与外网 HTTPS 入口均可直接连接；② 通过 `config.js` 注入同源后端地址。面板版本永远等于 mihomo-core 装的版本，更新只需在 mihomo-core 状态页点一次。

---

## 前置要求 / Requirement

- **必须先安装并启动 [Mihomo Core](https://github.com/techysy/mihomo-core-fnos) ≥ v1.2.0**（内置面板版）。本应用不提供代理与面板本体，只在其未运行时显示引导提示页。
- 旧版本应用（1.271.x，自带 www）与本快捷方式互斥，先卸载旧的再装新的。

## 快速开始 / Quick Start

1. 从 [Releases](https://github.com/techysy/metacubexd-fnos/releases) 下载 `metacubexd-2.x.x.fpk`
2. 飞牛 App Center → **手动安装** → 选择 fpk 文件
3. 桌面出现 **Mihomo 面板** 图标，点击打开独立窗口（端口 9091）
4. 面板自动连接 Mihomo API（默认通过同源 `/_api` 反代连接本机内核，无需填写）

## 应用设置 / App Settings

**App Center → 应用设置** 可配置 Mihomo API 地址（一般留空即可）：

| 设置项 | 默认值 | 说明 |
|---|---|---|
| Mihomo API 地址 | 留空 | 默认留空即通过本应用 `/_api` 同源反代连接本机 `127.0.0.1:9090`（兼容外网 HTTPS 与局域网访问）；仅需直连其他机器时再填写如 `http://192.168.31.101:9090` |

修改后需**重启本应用**生效（App Center → 停止 → 启动）。

## 端口 / Port

- **快捷方式端口**：9091（本应用，代理到内核）
- **面板与 Mihomo API**：9090（mihomo-core，面板在 `/ui/`）
- **Mihomo HTTP 代理**：7890（mihomo-core）
- **mihomo-core 状态页**：9092（更新面板/内核、拉订阅都在这里）

## 工作原理 / How it works

```
fnOS 桌面 / 外网 HTTPS 入口（FN Connect）
  └─▶ :9091 本应用 cmd/server.py（反向代理）
        ├─ /config.js      本地生成：默认指向同源 window.location.origin + '/_api'
        ├─ /_api/*         同源反向代理到 http://127.0.0.1:9090/*（REST + WebSocket）
        ├─ /__version      转问 mihomo-core 状态页(:9092/api/health)
        ├─ POST /upgrade   返回指引（面板更新改在 mihomo-core 状态页做）
        └─ 其余路径        代理到 mihomo-core 内核 http://127.0.0.1:9090/ui/...
                             （SPA 前端路由 404 时回落 index.html）
```

- 面板静态文件、更新、external-ui 挂载全部由 mihomo-core 负责；本包 <1MB，不含任何面板拷贝
- 上游固定为 127.0.0.1 的 mihomo-core，不接受外部指定；路径归一并检查 `..` 防越界
- `/_api/*` 同源反代（支持 `GET/POST/PUT/PATCH/DELETE/OPTIONS` 及 `WebSocket Upgrade`），使外网 HTTPS 访问走同源 `https://.../_api` 与 `wss://.../_api`，彻底解决浏览器混合内容（Mixed Content）拦截与外网无法直连局域网 9090 的问题

## 测试 / Tests

```bash
python3 scripts/selftest.py        # 离线自测：假 mihomo /ui + 假状态页，53 项
```

覆盖：路由映射、config.js 注入（含 same-origin 与留空）、`/_api` REST 与 WebSocket 同源反代、SPA 回落与资源不回落、越界拒绝、上游不可达 502 友好页、上游 5xx 透传、状态页不可达降级、hop-by-hop 头剥离。

> 📖 面板上游项目：[MetaCubeX/metacubexd](https://github.com/MetaCubeX/metacubexd) · [在线 Demo](https://metacubex.github.io/metacubexd/)

## 相关链接 / Links

- [Mihomo Core](https://github.com/techysy/mihomo-core-fnos) — 独立 mihomo 内核服务（本面板对应的内核）
- [Hermes WebUI](https://github.com/techysy/hermes-webui-fnos) — Hermes 相关 fnOS 应用（WebUI 浏览器访问）
- [9Router](https://github.com/techysy/9router-fnos) — Hermes 相关 fnOS 应用（FREE AI 路由器 / API 代理）
- [Strava Panel](https://github.com/techysy/strava-panel-fnos) — Hermes 相关 fnOS 应用（Strava 骑行数据面板）
- [fnOS 开发者文档](https://developer.fnnas.com/docs/guide)

## License

MIT — 与 [metacubex/metacubexd](https://github.com/metacubex/metacubexd) 一致
