# Fit & Flow 使用指南

本文档面向日常使用与本机部署，介绍如何启动 FastAPI + Vue 3 服务、在电脑与手机端访问以及管理本地数据。

---

## 1. 首次安装

```bash
# 安装后端 Python 依赖
cd apps/api && uv sync && cd ../..

# 安装前端 Node 依赖
pnpm install
```

---

## 2. 运行模式

### 生产/自托管模式（日常推荐）

单端口同时提供后端 API 与前端页面：

```bash
pnpm build   # 首次运行或修改前端代码后执行
pnpm start   # 启动 FastAPI 服务，默认监听 0.0.0.0:3000
```

### 开发调试模式

支持后端与前端双端热更新：

```bash
pnpm dev
```

- 前端 Vite 运行在 `http://localhost:5173`，并将 `/api/*` 自动代理至 `http://localhost:3000`。
- 后端 FastAPI 开启 `--reload`，修改 Python 代码自动重启。
- 交互式 API 文档地址：`http://localhost:3000/docs`。

---

## 3. 电脑与手机浏览器访问

### 电脑访问

- 打开 `http://localhost:3000`（开发模式为 `http://localhost:5173`）。
- 若访问局域网 IP 失败，请检查系统代理是否将 `192.168.1.0/24` 加入绕过列表。

### 手机 / 平板访问

1. 手机与电脑连接同一 Wi-Fi（未开启 AP 隔离）。
2. 在电脑打开仪表盘 `/`，查看「手机 / 平板局域网访问」卡片中的地址（支持点击复制），在手机浏览器打开即可。

### Windows 11 WSL2 防火墙放行

如果服务运行在 WSL2 中且手机无法连入，请在 Windows **管理员 PowerShell** 执行：

```powershell
New-NetFirewallRule -DisplayName "FitAndFlow 3000" -Direction Inbound -LocalPort 3000 -Protocol TCP -Action Allow
```

若使用镜像网络仍被 Hyper-V 防火墙拦截，可执行：

```powershell
Set-NetFirewallHyperVVMSetting -Name '{40E0AC32-46A5-438A-A0B2-2B479E8F2E90}' -DefaultInboundAction Allow
```

---

## 4. 环境变量

| 变量名 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `PORT` | `3000` | 服务监听端口 |
| `HOST` | `0.0.0.0` | 监听网卡地址 |
| `DATA_DIR` | `<repoRoot>/data` | 数据目录 |
| `DB_PATH` | `<DATA_DIR>/fit-and-flow.db` | SQLite 数据库文件路径 |

---

## 5. 数据备份

所有已持久化的数据保存在 `data/fit-and-flow.db`（启用 WAL 模式），本地上传的动作视频保存在 `data/uploads/videos/`。停止服务后直接备份整个 `data/` 目录即可完成完整备份或迁移。
