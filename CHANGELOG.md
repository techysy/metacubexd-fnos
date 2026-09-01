# CHANGELOG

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
