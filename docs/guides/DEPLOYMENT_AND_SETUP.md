# 部署启动、局域网访问与数据备份

本文档面向日常使用与本机部署，说明如何安装依赖、启动服务、通过手机/电脑浏览器访问，以及备份与迁移本地数据。

---

## 1. 环境准备与安装

- **Python** `>= 3.11` 与 **uv**（后端依赖与 GPU 推理环境均由 `uv` 统一管理）
- **Node.js** `>= 20.0.0` 与 **pnpm** `>= 9.0.0`
- **ffmpeg / ffprobe**：用于本地视频探测、音频提取、封面抽帧与动作片段裁切（确保命令行可直接执行 `ffmpeg` 和 `ffprobe`）

```bash
# 1. 安装后端 Python 依赖（包含 yt-dlp、faster-whisper 及 CUDA 12 运行时）
cd apps/api && uv sync && cd ../..

# 2. 安装前端依赖
pnpm install
```

---

## 2. 启动方式

### 生产 / 自托管模式（日常推荐）

单端口同时托管后端 API 与前端静态页面：

```bash
pnpm build   # 首次运行或修改前端代码后执行
pnpm start   # 默认监听 0.0.0.0:3000
```

### 开发调试模式

支持后端与前端双端热更新：

```bash
pnpm dev
```

- 前端 Vite 运行在 `http://localhost:5173`，并将 `/api/*` 自动代理到 `http://localhost:3000`。
- 后端 FastAPI 开启 `--reload`，修改 Python 代码自动重启。
- 自动接口文档地址：`http://localhost:3000/docs`。

---

## 3. 电脑与手机局域网访问

### 电脑访问
- 自托管模式打开 `http://localhost:3000`（开发模式为 `http://localhost:5173`）。
- 若无法访问局域网 IP，请检查系统代理是否将本地网段（如 `192.168.1.0/24`）加入绕过列表。

### 手机 / 平板访问
1. 手机与电脑连接同一 Wi-Fi（路由器未开启 AP 隔离）。
2. 在电脑打开 **总览** 页面 `/`，在「手机 / 平板局域网访问」卡片点击复制局域网 URL，在手机浏览器打开即可使用。

### Windows 11 WSL2 防火墙放行
若服务运行在 WSL2 中导致手机连不进来，请在 Windows **管理员 PowerShell** 执行：

```powershell
New-NetFirewallRule -DisplayName "FitAndFlow 3000" -Direction Inbound -LocalPort 3000 -Protocol TCP -Action Allow
```

若使用镜像网络仍被 Hyper-V 防火墙拦截，可执行：

```powershell
Set-NetFirewallHyperVVMSetting -Name '{40E0AC32-46A5-438A-A0B2-2B479E8F2E90}' -DefaultInboundAction Allow
```

---

## 4. 环境变量参考

| 变量名 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `PORT` | `3000` | 服务监听端口 |
| `HOST` | `0.0.0.0` | 监听网卡地址 |
| `DATA_DIR` | `<repoRoot>/data` | 数据根目录 |
| `DB_PATH` | `<DATA_DIR>/fit-and-flow.db` | SQLite 数据库文件路径 |
| `DOUYIN_COOKIES_FILE` | `<DATA_DIR>/douyin_cookies.txt` | 抖音 Cookie 文件路径 |
| `AI_PROVIDER` | `openai` | 纯文本 LLM 提供方（`openai` / `gemini`） |
| `OPENAI_API_KEY` / `GEMINI_API_KEY` | 无 | 也可直接在前端「AI 与 Cookie 设置」弹窗保存 |
| `OPENAI_BASE_URL` / `AI_MODEL` | 无 | 自定义 API 地址与模型名 |
| `ASR_MODEL` | `small` | 本地 `faster-whisper` 模型（`small` / `medium` / `large-v3-turbo`） |
| `ASR_DEVICE` | `cuda` | 语音识别设备（`cuda` 或 `cpu`） |

> 提示：与 AI 导入相关的模型 Key、抖音 Cookie 均可在网页端可视化配置并持久化到 `data/` 目录，无需每次手动写环境变量。

---

## 5. 数据备份与迁移

所有持久化数据与媒体文件均位于 `data/` 目录（该目录已加入 `.gitignore`）：

- `data/fit-and-flow.db`（启用 WAL 模式，可能伴随 `.db-wal` / `.db-shm`）
- `data/uploads/videos/`：动作库中各个动作关联的视频文件
- `data/uploads/imports/`：AI 导入拉取的原视频、缩略图与切片文件
- `data/ai_import_config.json` 与 `data/douyin_cookies.txt`：本地 AI 模型与抖音 Cookie 配置

停掉服务后直接备份或拷贝整个 `data/` 目录即可完整迁移到新机器。
