# Fit & Flow 文档中心

本仓文档严格拆分为 **功能使用文档（`guides/`）** 与 **技术设计文档（`design/`）** 两类，避免日常使用配置与底层架构设计混杂。

---

## 一、功能使用与配置文档（`guides/`）

面向日常使用、配置说明与排障，按左侧导航栏 Tab 一一对应：

- **部署与通用配置**：[DEPLOYMENT_AND_SETUP.md](./guides/DEPLOYMENT_AND_SETUP.md) — 安装启动（`uv` + `pnpm`）、局域网 / WSL2 访问、环境变量与 `data/` 备份迁移

| 导航栏 Tab | 路由 | 使用文档 |
| :--- | :--- | :--- |
| **总览** | `/` | [01-dashboard.md](./guides/01-dashboard.md) — 待办进度、局域网入口复制与系统状态 |
| **日常事项** | `/tasks` | [02-tasks.md](./guides/02-tasks.md) — 分类待办、打卡与删除 |
| **训练计划** | `/training` | [03-training.md](./guides/03-training.md) — 按日期记录、多度量输入与实时 PR 联动 |
| **动作库** | `/exercises` | [04-exercises.md](./guides/04-exercises.md) — 检索筛选、本地演示视频、要点/常见错误与历史容量 |
| **饮食营养** | `/diet` | [05-diet.md](./guides/05-diet.md) — 规划占位说明 |
| **AI动作库导入** | `/ai-import` | [06-ai-import.md](./guides/06-ai-import.md) — 纯文本 LLM / 本地 GPU Whisper / 抖音 Cookie 配置与审核入库全流程 |

---

## 二、技术设计与架构文档（`design/`）

面向开发者与架构演进，记录系统分层、数据库 Schema 与 API 契约：

- [ARCHITECTURE.md](./design/ARCHITECTURE.md) — 整体技术栈、模块边界、目录结构与多人/小程序演进路线
- [EXERCISE_AND_WORKOUT.md](./design/EXERCISE_AND_WORKOUT.md) — 动作库与训练记录的 4 张表 Schema、删除归档保护、PR/容量计算逻辑与 API 契约
- [AI_EXERCISE_IMPORT.md](./design/AI_EXERCISE_IMPORT.md) — AI动作库导入的高内聚/低耦合架构、`uv` 本地 GPU 转写流水线、`video_imports` / `exercise_drafts` Schema 与接口契约
