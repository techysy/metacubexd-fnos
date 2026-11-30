# TROUBLESHOOTING / 故障排除

---

## 打开图标显示「连不上 mihomo-core 的面板」

**症状**: 桌面窗口打开后不是面板，而是一页引导提示（502）。

**原因与处理**:
1. 没装 / 没启动 **Mihomo Core ≥ v1.2.0**：本应用只是快捷方式，面板本体在 mihomo-core 里。装好并启动它。
2. mihomo-core 装了但面板没挂载：打开 mihomo-core 状态页（`:9092`），「面板版本」若显示「未安装」点它装一下（会自动注入 external-ui 并重启内核一次）。
3. 端口不对：本应用默认代理 `127.0.0.1:9090/ui`。mihomo-core 改了 API 端口的话，设置环境变量 `MCXD_UPSTREAM`（或改 cmd/main 里 `MIHOMO_API_PORT`）后重启本应用。

## 面板打开但「未检测到后端 / 连不上 API」

- 快捷方式注入的后端默认是 **NAS 局域网 IP:9090**。多网卡 NAS 选错 IP 时，在 **App Center → 应用设置 → Mihomo API 地址** 显式填 `http://<对的IP>:9090`，重启本应用。
- mihomo-core 订阅里配了 `secret`：面板「密钥」栏要一并填。
- 确认内核在线：`curl http://127.0.0.1:9090/version` 应返回版本 JSON。

## 远程访问时面板报"连接被阻止 / Connection blocked"（混合内容）

**症状**: 通过 fnOS 远程访问（`https://<app>.techysy.fnos.net` / FN Connect）打开面板，报"连接被阻止 / Connection blocked"。

**原因**: 面板页面以 **HTTPS** 加载，而 Mihomo 后端是 **HTTP**（`http://192.168.31.31:9090`），浏览器因**混合内容（mixed content）**策略拦截了 HTTP 请求。

**关键点**:

- 换成 `type: "url"`（新标签页）**无法解决** —— 新标签页仍是 HTTPS 加载，混合内容拦截是浏览器级策略，与 iframe/url 无关
- 且 Mihomo 是**局域网地址**，外网设备也连不到

**可行方案**:

1. **局域网直连**：浏览器访问 `http://192.168.31.101:9091`（HTTP），页面 HTTP 加载连 HTTP 后端，无混合内容
2. **fnOS 桌面 Chrome**（fygo-browser 应用）：飞牛本机打开 `http://127.0.0.1:9091` 或 `http://192.168.31.31:9090/ui`，浏览器跑在 NAS 上，HTTP 加载 + 内网可达，完全绕过
3. **暴露公网 HTTPS**：把 Mihomo 反向代理成公网 HTTPS 地址（成本较高）

> 详尽的排查记录见 [`fnos-integration-pitfalls.md`](https://github.com/techysy/fnos-app-dev-skill/blob/main/references/fnos-integration-pitfalls.md)（私有仓库）
