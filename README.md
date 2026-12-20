# Fit & Flow

个人及可扩展至多用户的生活管理平台，涵盖日常事项、训练计划、健身动作库与饮食营养管理。支持本机自托管，通过电脑浏览器、手机浏览器以及未来的微信小程序统一接入同一套后端服务。

---

## 技术栈概览

- **后端服务 (`apps/api`)**：Python 3.11+ · **FastAPI** · Pydantic v2 · Uvicorn · SQLite（支持平滑迁移至 PostgreSQL）
- **Web 前端 (`apps/web`)**：**Vue 3** · TypeScript · Vite · Tailwind CSS v4 · Vue Router
- **微信小程序 (`apps/miniapp`，规划扩展)**：**uni-app (Vue 3)** 或 **微信原生开发**，复用同一套 FastAPI `/api/*` 接口与 JWT 鉴权

---

## 快速开始

### 环境要求

- **Python** `>= 3.11` 与 **uv**（管理 Python 虚拟环境与依赖）
- **Node.js** `>= 20.0.0` 与 **pnpm** `>= 9.0.0`

### 安装与启动

```bash
# 1. 安装后端 Python 依赖
cd apps/api && uv sync && cd ../..

# 2. 安装前端依赖并构建静态资源
pnpm install
pnpm build

# 3. 启动服务（单端口 3000 同时提供 API 与 Web 页面）
pnpm start
```

启动后在电脑访问 `http://localhost:3000`，手机同 Wi-Fi 下访问仪表盘显示的局域网地址（例如 `http://192.168.1.101:3000`）。

### 常用脚本

| 命令 | 说明 |
| :--- | :--- |
| `pnpm dev` | 并行启动 FastAPI 热更新 (`3000`) 与 Vite 前端热更新 (`5173` 代理 `/api`) |
| `pnpm build` | 执行 Vue 3 类型检查 (`vue-tsc`) 与 Vite 生产打包 |
| `pnpm start` | 启动 FastAPI 生产服务，单端口托管 API 与 `apps/web/dist` |
| `pnpm typecheck` | 前端 TypeScript 类型检查 |
| `pnpm test` | 运行 FastAPI `pytest` 接口集成测试 |

---

## 仓库目录

```text
fit-and-flow/
├── apps/
│   ├── api/             # Python + FastAPI 后端服务、SQLite 迁移与 pytest 测试
│   └── web/             # Vue 3 + Vite + Tailwind CSS v4 桌面/移动端 Web 应用
├── docs/
│   ├── README.md                          # 文档中心总索引（使用指南 vs 技术设计）
│   ├── guides/                            # 功能使用与配置文档（按左侧导航栏 Tab 拆分）
│   │   ├── DEPLOYMENT_AND_SETUP.md        # 安装启动、局域网/WSL2 访问、环境变量与数据备份
│   │   ├── 01-dashboard.md                # 总览使用指南
│   │   ├── 02-tasks.md                    # 日常事项使用指南
│   │   ├── 03-training.md                 # 训练计划使用指南
│   │   ├── 04-exercises.md                # 动作库使用指南
│   │   ├── 05-diet.md                     # 饮食营养说明
│   │   └── 06-ai-import.md                # AI动作库导入配置与使用指南
│   └── design/                            # 技术设计与架构文档
│       ├── ARCHITECTURE.md                # 技术架构文档（FastAPI + Vue 3 + 微信小程序演进）
│       ├── EXERCISE_AND_WORKOUT.md        # 动作库与训练记录设计文档（Schema、交互与 API）
│       └── AI_EXERCISE_IMPORT.md          # AI动作库导入技术框架与设计文档
├── data/                # 运行时 SQLite 数据库目录（已 gitignore）
├── package.json
├── pnpm-workspace.yaml
└── tsconfig.base.json
```

---

## 文档导航

- [文档中心索引 (docs/README.md)](./docs/README.md) — **推荐入口**：按「功能使用指南」与「技术设计文档」分类导航。
- **使用与配置指南**：[部署与备份](./docs/guides/DEPLOYMENT_AND_SETUP.md) · [总览](./docs/guides/01-dashboard.md) · [日常事项](./docs/guides/02-tasks.md) · [训练计划](./docs/guides/03-training.md) · [动作库](./docs/guides/04-exercises.md) · [饮食营养](./docs/guides/05-diet.md) · [AI动作库导入](./docs/guides/06-ai-import.md)
- **技术设计与架构**：[技术架构](./docs/design/ARCHITECTURE.md) · [动作库与训练记录设计](./docs/design/EXERCISE_AND_WORKOUT.md) · [AI动作库导入设计](./docs/design/AI_EXERCISE_IMPORT.md)
