# CHANGELOG

## v2.0.2 (2026-12-13)

### 修复 / Fix
- **外网 HTTPS / FN Connect 混合内容访问问题**（[#1](https://github.com/techysy/metacubexd-fnos/issues/1)）：
  - 在 `cmd/server.py` 新增 `/_api/*` 同源反向代理，支持 `GET`/`HEAD`/`POST`/`PUT`/`PATCH`/`DELETE`/`OPTIONS` 与 `WebSocket Upgrade`（基于标准库 `socket` + `select` 双向透传）转发至固定本机上游 `127.0.0.1:9090`，保留 `Authorization` 鉴权头与 query 参数，拒绝 `..` / `%2e%2e` / `\` 越界路径
  - 在 `cmd/main` 与 `cmd/server.py` 中将未填写 `mihomo_api` 时的默认值改为 `same-origin`，`/config.js` 动态生成 `window.location.origin + '/_api'`（在 HTTPS 外网环境下自动走 `https://` 与 `wss://`）；若显式配置了 `http://` 后端地址而在 HTTPS 下打开，也会自动回退到同源 `/_api`
  - 同步更新 `wizard/config`、`README.md`、`README.en.md` 与 `TROUBLESHOOTING.md`，补充老版本升级清缓存与 Mihomo `secret` 鉴权提示
  - `scripts/selftest.py` 扩充至 53 项离线自测，覆盖 REST 全方法、204、`Authorization`、越界拒绝、WebSocket 101 握手与双向透传及 502 容错

## v2.0.1 (2026-11-30)

### 修复（装机实测后，随 2.0.0 一并验证）
- 见下方 2.0.0 的「修复（装机实测后）」两条（server.py 定位、陈旧 mihomo_api 探测）：2.0.0 的 fpk 是在这两条修复提交之前构建的，装了会「打不开」；本版本重新构建，请直接装 2.0.1

## v2.0.0 (2026-11-30) 快捷方式版

### 修复（装机实测后）
- **首装打不开（「独立面板打不开」真因）**：fnOS 运行 `cmd/main` 时 `TRIM_APPDEST` 指向 `…/target`（里面只有 config 与 ui），而 `cmd/server.py` 实际在 `…/cmd/` —— 旧查找全按 `APP_DIR` 拼候选，必然找不到，日志刷 `[error] server.py missing`。现在先按**脚本自身所在目录**（`BASH_SOURCE` 的 dirname）定位，再回退各候选布局
- **陈旧 mihomo_api 导致「未检测到后端」**：旧安装可能留下 root 写的 `mihomo_api`（实测指向别的机器 `192.168.31.31:9090`）。现在使用前先探测 `<api>/version` 确认是 mihomo 在应答，无应答则回退本机局域网 IP 探测并在日志说明；应用设置留空保存即删除该文件

### 重大变更 / Breaking
- **不再自带面板静态文件**：删除 `app/www`（8MB 的第二份拷贝，会过期、更新要各装各的）。面板本体改由 [mihomo-core](https://github.com/techysy/mihomo-core-fnos) ≥ v1.2.0 内置（内核 external-ui 托管在 `http://<NAS>:9090/ui/`），本应用退化为**纯快捷方式**：
  - `cmd/server.py` 重写为反向代理：所有请求转发到 `127.0.0.1:9090/ui`（固定上游，不接受外部指定；路径归一后校验必须落在 /ui/ 子树内，拒绝越界）
  - `config.js` 本地动态生成：`defaultBackendURL` 注入 NAS 局域网 IP:9090（fnOS 桌面窗口把端口隧道到访问者自己的 127.0.0.1，面板按同源探测会落到访问者机器上连不上 —— 与旧版 sed 写盘同一思路，改为不落盘每次现算；应用设置可显式指定，留空自动探测）
  - SPA 回落：无扩展名的前端路由在上游 404 时回落 index.html；带扩展名的资源保持 404
  - 上游不可达时返回友好提示页（引导检查 mihomo-core 是否安装/面板是否已挂载），自身不崩；上游报错如实透传
  - `GET /__version` 转问 mihomo-core 状态页（9092/api/health），面板版本永远等于内核装的版本
  - `POST /upgrade` 不再自更新，返回指引（在 mihomo-core 状态页点「面板版本」，两个入口同时更新）
- **收益**：fpk 从 ~10MB 降到 <1MB；面板更新只需在 mihomo-core 里点一次；桌面仍保有独立 fnOS 窗口入口
- **依赖**：需要 mihomo-core ≥ 1.2.0（内置面板版）。旧版 metacubexd（1.271.x，自带 www）与之互斥安装，先卸旧再装新
- 桌面图标标题改为「Mihomo 面板」，图标沿用 MetaCubeXD 官方立方体 logo；`type: iframe` 保留独立 fnOS 窗口
- 新增 `scripts/selftest.py` 离线自测（假 mihomo /ui + 假状态页，31 项）与 CI 工作流（x86/arm 双架构 fpk）

## v1.271.1 (2026-09-02)

### 更新 / Update
- **面板更新接口**：服务端由 `python3 -m http.server` 改为自定义 `server.py`，新增 `POST /upgrade`（下载上游 metacubexd gh-pages 替换 www，保留 config.js）与 `GET /__version`（返回面板版本），供 mihomo-core 状态页 / 任意客户端无感触发面板更新
- **下载源**：gh-pages 改用 `codeload.github.com`（GitHub zip 下载域名，NAS 直连可达；`github.com` 直连常被墙），可用环境变量 `MCXD_GH_PAGES_URL` 覆盖
- **defaultBackendURL 动态化**：cmd/main 不再硬编码 IP，优先读 `mihomo_api` 文件，否则动态取本机局域网 IP 拼 9090（替代原 `192.168.31.31` 硬编码，适配任意 NAS / 局域网访问）
- 详见 `docs/` 说明

## 2026-08-03 (文档更新)

### 文档 / Docs
- README 新增「远程访问注意事项」—— 通过 fnOS HTTPS 远程访问时面板连 HTTP Mihomo 被混合内容拦截；url 版不解决；提供局域网直连 / fnOS 桌面 Chrome / 公网 HTTPS 三种方案

## v1.271.0 (2026-08-01)

### 更新 / Update

- 上游版本升级至 MetaCubeXD v1.271.0
- Upstream upgraded to MetaCubeXD v1.271.0
- 重打 url + iframe 两个 fpk（构建目录 `/vol1/1000/fnOS App/build/metacubexd-fnos`）
- Rebuilt url + iframe fpk variants (build dir `/vol1/1000/fnOS App/build/metacubexd-fnos`)
- 图标沿用官方（轻微圆角，对齐 fnOS app 圆角规范 ~2%）
- Icon kept official (slight rounded corners, matches fnOS app corner convention ~2%)

## v1.270.6 (2026-08-01)

### 初始版本 / Initial Release

- 首次打包 MetaCubeXD v1.270.6 为 fnOS 应用 / First fpk package
- 端口 9091，Python http.server，iframe 桌面窗口
- Mihomo API: http://192.168.31.31:9090
