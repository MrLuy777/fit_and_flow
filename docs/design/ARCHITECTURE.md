# Fit & Flow 技术架构文档

本文档定义 **Fit & Flow** 的目标技术架构：**FastAPI (Python) 后端 + Vue 3 (PC/Mobile Web) + uni-app / 微信原生 (微信小程序)**，同时兼顾当前本机自托管的轻量性与未来升级为公网多人平台的扩展性。

---

## 1. 架构总览

```text
+----------------------------------+    +----------------------------------+
|     PC / 手机浏览器 (apps/web)     |    |    微信小程序 (apps/miniapp 规划)    |
|  Vue 3 + TS + Tailwind CSS v4    |    |     uni-app (Vue 3) / 微信原生     |
+----------------+-----------------+    +-----------------+----------------+
                 |                                        |
                 |  HTTP/HTTPS + JSON (/api/*)            |  HTTPS + JSON (/api/*)
                 |  Authorization: Bearer <JWT>           |  wx.login() -> JWT
                 +-------------------+--------------------+
                                     |
                                     v
+--------------------------------------------------------------------------+
|                    Python + FastAPI 后端 (apps/api)                       |
|  - 生产态同时托管 apps/web/dist 静态资源（单端口自托管）                      |
|  - Swagger / OpenAPI 自动文档: /docs                                      |
|                                                                          |
|  +------------------+  +------------------+  +------------------------+  |
|  | /api/system      |  | /api/tasks       |  | 未来: /api/workouts     |  |
|  | 健康检查/局域网信息|  | 日常事项 CRUD     |  | /api/exercises /diet   |  |
|  +--------+---------+  +--------+---------+  +-----------+------------+  |
|           |                     |                        |               |
|           +---------------------+------------------------+               |
|                                 v                                        |
|           数据访问层（当前 SQLite WAL，未来可切换 PostgreSQL）              |
|                  核心业务表预留 user_id 字段实现数据隔离                     |
+--------------------------------------------------------------------------+
```

---

## 2. 技术选型与职责边界

### 2.1 后端：`apps/api`（Python 3.11+ · FastAPI · Pydantic v2 · Uvicorn）

- **为什么选择 Python + FastAPI**：
  - 个人/多人生活管理平台属于 **IO 密集型** 应用，性能瓶颈在数据库读写与网络，Python/FastAPI 异步事件循环与 Pydantic v2（Rust 内核）足以支撑高并发场景。
  - 开发迭代极快，未来接入数据分析（Pandas）、图片识别或 AI 助手时无需跨语言胶水。
  - 若未来出现重计算任务（如本地视频动作姿态识别），可通过 `pybind11` / `nanobind` 引入 **C++ 扩展模块**。
- **核心模块结构**：
  - `app/config.py`：集中管理端口、监听地址、数据库路径与静态资源目录。
  - `app/db.py`：管理 SQLite 连接（启用 `WAL` 与 `foreign_keys = ON`）以及幂等增量迁移（`schema_migrations`）。
  - `app/schemas/common.py`：统一响应信封 `{"ok": true, "data": ...}` 与 `{"ok": false, "error": {"code": ..., "message": ...}}`。
  - `app/modules/<domain>/router.py`：按业务域拆分路由（如 `system`、`tasks`）。
  - `app/main.py`：组装 FastAPI 实例、全局异常格式化、CORS 以及生产态 SPA 静态文件回退。

### 2.2 Web 前端：`apps/web`（Vue 3 · TypeScript · Vite · Tailwind CSS v4）

- **为什么选择 Vue 3**：
  - 模板语法直观、响应式心智清晰，与未来潜在的 `uni-app (Vue 3)` 小程序技术栈高度一致。
  - 与桌面端重交互场景（宽屏侧边栏、多栏 Bento 概览、键盘快捷操作）和手机端浏览器（底部 Tab 栏、大触控区域）天然契合。
- **核心目录结构**：
  - `src/components/AppShell.vue`：响应式双端壳层（桌面端左侧边栏 + 移动端底部导航）。
  - `src/modules/registry.ts`：集中式模块注册表，新增模块后导航与仪表盘自动同步。
  - `src/lib/api.ts`：统一封装 `fetch` 与 `ApiResponse<T>` 错误处理。
  - `src/stores/`：基于 Vue 3 `reactive` / `computed` 的轻量状态管理。
  - `src/views/`：业务视图（`DashboardView`、`TasksView`、`TrainingView`、`ExercisesView`、`DietView`）。

### 2.3 微信小程序端（规划：`uni-app (Vue 3)` 或 `微信原生`）

- **为什么推荐「Web 与小程序共用 FastAPI 后端、UI 各自针对端特性优化」**：
  - 电脑浏览器偏重度浏览、计划编排与长列表管理；微信小程序偏高频轻量打卡（如健身房快速记一组、拍一餐）。
  - 两者通过同一套 `/api/*` JSON 接口通信，既能避免强行一套 UI 代码带来的主包体积膨胀（微信限制主包 2MB）与样式妥协，又能复用 Vue 3 心智与数据结构。

---

## 3. 现有 API 契约

| 方法与路径 | 说明 | 模块 |
| :--- | :--- | :--- |
| `GET /api/system/health` | 健康检查 | `system` |
| `GET /api/system/info` | 返回后端框架、端口、局域网地址、运行时长与 DB 路径 | `system` |
| `GET /api/tasks` | 获取事项列表（支持 `?category=` 过滤） | `tasks` |
| `POST /api/tasks` | 创建事项（Pydantic 校验） | `tasks` |
| `PATCH /api/tasks/{task_id}` | 更新事项状态或内容 | `tasks` |
| `DELETE /api/tasks/{task_id}` | 删除事项 | `tasks` |
| `/api/exercises/*` | 自定义动作库、本地视频上传/流式播放、历史容量与 PR 查询（详见 [EXERCISE_AND_WORKOUT.md](./EXERCISE_AND_WORKOUT.md)） | `exercises` |
| `/api/imports/*` | B站链接一键拉取、离线视频上传、本机 GPU 语音转写、纯文本 LLM 拆解、片段裁切与审核入库（详见 [AI_EXERCISE_IMPORT.md](./AI_EXERCISE_IMPORT.md)） | `imports` |
| `/api/workouts/*` | 训练场次、动作条目与每组明细持久化 | `workouts` |

FastAPI 启动后还提供自动生成的交互式接口文档：`http://localhost:3000/docs`。

---

## 4. 向「多人用户 + 微信小程序」演进路线

当前代码已在架构层面预留了平滑升级能力：

1. **数据隔离（`user_id`）**：
   - `tasks` 等核心表已内置 `user_id` 列（当前单人自托管默认 `user_id = 1`）。后续新增 `exercises`、`workouts`、`diet_logs` 表时均保持携带 `user_id`。
2. **认证鉴权（JWT Bearer Token）**：
   - 微信小程序无法依赖浏览器 Cookie，后续新增 `POST /api/auth/wechat-login`（用 `wx.login()` 的 `code` 换取 `openid`）与 Web 登录接口，统一签发 JWT；客户端在请求头携带 `Authorization: Bearer <token>`，后端通过 FastAPI `Depends(get_current_user)` 注入当前用户。
3. **数据库升级（SQLite → PostgreSQL）**：
   - 本机单人阶段使用零运维的 SQLite；升级为多人公网服务后，切换至 PostgreSQL（配合连接池与 Alembic 迁移）即可支撑高并发写入。
4. **公网与 HTTPS**：
   - 微信小程序线上环境强制要求配置已备案的 HTTPS 域名，生产部署可通过云服务器 + Nginx 反向代理 + Let's Encrypt 证书提供服务。

---

## 5. 新增业务模块开发规范

1. **数据库迁移**：在 `apps/api/app/db.py` 的 `MIGRATIONS` 中追加新表 SQL（包含 `user_id` 与必要索引）。
2. **后端路由**：在 `apps/api/app/modules/<domain>/router.py` 编写 Pydantic 模型与 `APIRouter`，并在 `app/main.py` 注册。
3. **接口测试**：在 `apps/api/tests/` 补充 `pytest` 用例并执行 `pnpm test`。
4. **前端接入**：在 `apps/web/src/modules/registry.ts` 注册模块，并在 `src/views/` 与 `src/router/index.ts` 添加对应页面。
5. **全量验证**：运行 `pnpm build && pnpm test`。
