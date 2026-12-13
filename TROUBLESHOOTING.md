# TROUBLESHOOTING / 故障排除

---

## 打开图标显示「连不上 mihomo-core 的面板」

**症状**: 桌面窗口打开后不是面板，而是一页引导提示（502）。

**原因与处理**:
1. 没装 / 没启动 **Mihomo Core ≥ v1.2.0**：本应用只是快捷方式，面板本体在 mihomo-core 里。装好并启动它。
2. mihomo-core 装了但面板没挂载：打开 mihomo-core 状态页（`:9092`），「面板版本」若显示「未安装」点它装一下（会自动注入 external-ui 并重启内核一次）。
3. 端口不对：本应用默认代理 `127.0.0.1:9090/ui`。mihomo-core 改了 API 端口的话，设置环境变量 `MCXD_UPSTREAM`（或改 cmd/main 里 `MIHOMO_API_PORT`）后重启本应用。

## 面板打开但「未检测到后端 / 连不上 API」

- 默认通过本应用内置的 `/_api` 同源反代连接本机 `127.0.0.1:9090`，一般无需填写后端地址。若要连其他机器的 Mihomo，可在 **App Center → 应用设置 → Mihomo API 地址** 显式填写；留空则使用同源代理。
- mihomo-core 订阅里配了 `secret`：面板「密钥」栏要一并填（反代会透传 `Authorization` 头）。
- 确认内核在线：`curl http://127.0.0.1:9090/version` 应返回版本 JSON。

## 远程访问时面板报"连接被阻止 / Connection blocked"（混合内容）

**症状**: 在旧版本中通过 fnOS 远程访问（`https://<app>.techysy.fnos.net` / FN Connect）打开面板，报"连接被阻止 / Connection blocked"。

**原因**: 面板页面以 **HTTPS** 加载，旧版注入的 Mihomo 后端是 **HTTP**（`http://<局域网IP>:9090`），浏览器因**混合内容（mixed content）**策略拦截了 HTTP 请求，且外网无法直接访问局域网 IP。

**处理方法**:

1. **升级到包含同源反代的版本**：本应用已在 `:9091` 新增 `/_api` 同源 HTTP + WebSocket 反向代理，`/config.js` 在 HTTPS 页面或默认模式下自动指向 `window.location.origin + '/_api'`（即同源 `https://.../_api` 与 `wss://.../_api`），无需额外公网暴露 9090 端口。
2. **清理旧缓存后端地址**：如从旧版本升级后浏览器 `localStorage` 中仍记住老的 `http://192.168.x.x:9090` 后端，请在面板设置中切换后端为当前页面的 `/_api` 地址（或清除该站点浏览器缓存后刷新）。
3. **安全提示**：开启外网访问时，建议在 Mihomo 配置中设置 `secret`，避免未授权调用。
4. **若外部网关限制 WebSocket**：部分极简穿透网关如不透传 WebSocket Upgrade，REST 管理操作仍可用，实时流量/日志流受限时可切换局域网 HTTP 直连（`http://<NAS-IP>:9091`）或 fnOS 桌面浏览器。

> 详尽的排查记录见 [`fnos-integration-pitfalls.md`](https://github.com/techysy/fnos-app-dev-skill/blob/main/references/fnos-integration-pitfalls.md)（私有仓库）
