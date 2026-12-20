# 动作库与训练记录设计文档

本文档记录 **Fit & Flow** 的「动作库 (`/exercises`)」与「训练计划 (`/training`)」模块的数据库 Schema、数据交互逻辑、API 契约及前端页面设计。

---

## 1. 设计目标

- **完全自定义动作库**：初始化为空库，用户按需创建、编辑、归档/删除自己的动作档案。
- **简洁清晰的分类维度**：采用「主肌群 + 器械」二级过滤，配合顶部关键词搜索。
- **多度量类型支持**：支持 `weighted_reps`（负重×次数）、`bodyweight_reps`（自重/附加负重×次数）、`duration`（计时秒数）、`distance_duration`（距离+时长）。
- **本地教学视频**：仅支持本地上传视频文件（`.mp4/.mov/.webm/.m4v`），服务端通过 HTTP `Range` 分片流式返回，点击即可在 PC/手机浏览器直接播放。
- **动作详情与训练联动**：动作详情页展示视频、动作要点、常见错误、个人备注、历史容量（组数/重量/时长/距离）与个人最佳记录（PR）。

---

## 2. 数据库 Schema（SQLite）

迁移编号：`002_create_exercises_and_workouts`（定义于 [db.py](../../apps/api/app/db.py)）。所有核心表均预留 `user_id` 列（默认 `1`），并开启 `PRAGMA foreign_keys = ON`。

```text
exercises (动作库主表)
   ▲
   │  exercise_id (ON DELETE RESTRICT)
   │
workout_entries (单次训练中的动作条目) ──▶ workout_sessions (训练场次/日期)
   ▲                                         (ON DELETE CASCADE)
   │  entry_id (ON DELETE CASCADE)
   │
workout_sets (每组训练明细)
```

### 2.1 `exercises`（动作库主表）

| 字段 | 类型 | 约束/默认 | 说明 |
| :--- | :--- | :--- | :--- |
| `id` | INTEGER | PK AUTOINCREMENT | 动作 ID |
| `user_id` | INTEGER | NOT NULL DEFAULT 1 | 用户隔离标识 |
| `name` | TEXT | NOT NULL | 动作名称 |
| `muscle_group` | TEXT | NOT NULL | 主肌群（`chest`/`back`/`legs`/`shoulders`/`arms`/`core`/`full_body`/`cardio`） |
| `equipment` | TEXT | NOT NULL | 器械（`杠铃`/`哑铃`/`器械`/`龙门架`/`自重`/`壶铃`/`弹力带`/`有氧器械`/`其他`） |
| `metric_type` | TEXT | NOT NULL DEFAULT `'weighted_reps'` | 度量方式：`weighted_reps` / `bodyweight_reps` / `duration` / `distance_duration` |
| `cues_json` | TEXT | NOT NULL DEFAULT `'[]'` | 动作要点（JSON 字符串数组） |
| `common_mistakes_json` | TEXT | NOT NULL DEFAULT `'[]'` | 常见错误（JSON 字符串数组） |
| `notes` | TEXT | NOT NULL DEFAULT `''` | 个人备注 |
| `video_path` | TEXT | NULL | 本地视频文件名（相对 `data/uploads/videos/`） |
| `video_mime` | TEXT | NULL | 视频 MIME 类型 |
| `is_archived` | INTEGER | NOT NULL DEFAULT 0 | `0` 正常 / `1` 已归档 |
| `created_at` | TEXT | NOT NULL | 创建时间 |
| `updated_at` | TEXT | NOT NULL | 更新时间 |

### 2.2 `workout_sessions`（训练场次表）

| 字段 | 类型 | 约束/默认 | 说明 |
| :--- | :--- | :--- | :--- |
| `id` | INTEGER | PK AUTOINCREMENT | 场次 ID |
| `user_id` | INTEGER | NOT NULL DEFAULT 1 | 用户隔离标识 |
| `session_date` | TEXT | NOT NULL | 训练日期（`YYYY-MM-DD`，与 `user_id` 构成唯一键） |
| `title` | TEXT | NOT NULL DEFAULT `'今日训练'` | 场次标题 |
| `notes` | TEXT | NOT NULL DEFAULT `''` | 训练备注 |
| `created_at` / `updated_at` | TEXT | NOT NULL | 时间戳 |

### 2.3 `workout_entries`（训练动作条目表）

| 字段 | 类型 | 约束/默认 | 说明 |
| :--- | :--- | :--- | :--- |
| `id` | INTEGER | PK AUTOINCREMENT | 条目 ID |
| `user_id` | INTEGER | NOT NULL DEFAULT 1 | 用户隔离标识 |
| `session_id` | INTEGER | FK → `workout_sessions(id)` CASCADE | 所属训练场次 |
| `exercise_id` | INTEGER | FK → `exercises(id)` RESTRICT | 关联动作 |
| `sort_order` | INTEGER | NOT NULL DEFAULT 1 | 在当次训练中的排序 |

### 2.4 `workout_sets`（每组训练明细表）

| 字段 | 类型 | 约束/默认 | 说明 |
| :--- | :--- | :--- | :--- |
| `id` | INTEGER | PK AUTOINCREMENT | 组 ID |
| `user_id` | INTEGER | NOT NULL DEFAULT 1 | 用户隔离标识 |
| `entry_id` | INTEGER | FK → `workout_entries(id)` CASCADE | 所属训练动作条目 |
| `set_order` | INTEGER | NOT NULL DEFAULT 1 | 组序号 |
| `weight_kg` | REAL | NULL | 重量（kg，负重或附加负重） |
| `reps` | INTEGER | NULL | 次数 |
| `duration_sec` | INTEGER | NULL | 持续时间（秒） |
| `distance_m` | REAL | NULL | 距离（米） |
| `completed` | INTEGER | NOT NULL DEFAULT 0 | `0` 未完成 / `1` 已完成 |
| `created_at` / `updated_at` | TEXT | NOT NULL | 时间戳 |

---

## 3. 核心 DB 交互逻辑

1. **本地视频落盘与清理**
   - 视频文件统一存放在 `data/uploads/videos/`，文件名格式 `ex_<id>_<random>.<ext>`（最大 200MB），数据库仅保存相对文件名，避免数据库文件膨胀。
   - 替换或移除视频时，事务更新 `exercises.video_path` 后自动删除旧文件。
   - `GET /api/exercises/media/{filename}` 解析 HTTP `Range` 请求头，返回 `206 Partial Content` 分片流，保证桌面和手机浏览器原生 `<video>` 可拖动进度条播放。

2. **删除保护与软归档**
   - 删除动作时检查 `workout_entries` 是否存在外键引用：
     - **无引用**：直接物理删除 `exercises` 记录，并清理磁盘上的视频文件。
     - **有历史训练引用**：自动转为归档（`is_archived = 1`），动作库默认列表隐藏该动作，但历史训练场次和容量明细仍可完整展示其名称和度量信息。

3. **历史容量聚合口径**
   - 仅统计 `completed = 1` 的组记录，按 `session_date` 倒序分组计算每次训练的组数与容量：
     - `weighted_reps`：$\sum (\text{weight\_kg} \times \text{reps})$（kg）
     - `bodyweight_reps`：总次数 $\sum \text{reps}$（含附加负重时同步计算附加容量）
     - `duration`：累计秒数 $\sum \text{duration\_sec}$
     - `distance_duration`：累计距离 $\sum \text{distance\_m}$ 与累计时长 $\sum \text{duration\_sec}$

4. **PR（Personal Record）动态计算**
   - PR 不静态写死在 `exercises` 表，而是从已完成的 `workout_sets` 实时计算，确保用户修正或删除历史组记录后 PR 自动回正：
     - `weighted_reps`：最大 `weight_kg`（同重量取最大 `reps`），同时计算估算 1RM（Epley：`weight * (1 + reps / 30)`）。
     - `bodyweight_reps`：最大附加 `weight_kg`（同负重或无负重时取最大 `reps`）。
     - `duration`：单组最长 `duration_sec`。
     - `distance_duration`：单组最长 `distance_m`（同距离取更长 `duration_sec`）。
   - 训练页读取场次时，同时返回 `baselinePr`（剔除当天日期后的历史最佳）与 `currentPr`，用于在打卡完成时即时标出 `PR!` 徽章。

5. **加入训练的参数预填**
   - 从动作库或训练页添加动作时，查询该动作最近一次 `completed = 1` 的组记录作为第一组默认值；若无历史记录，则按 `metric_type` 填入默认起始值。

---

## 4. API 契约

### 4.1 动作库与媒体 (`/api/exercises`)

| 方法与路径 | 说明 |
| :--- | :--- |
| `GET /api/exercises` | 检索动作列表（支持 `?q=`、`?muscleGroup=`、`?equipment=`、`?metricType=`、`?includeArchived=`） |
| `POST /api/exercises` | 创建自定义动作 |
| `GET /api/exercises/{id}` | 获取动作详情（含 PR、累计统计与按日期聚合的历史容量列表） |
| `PATCH /api/exercises/{id}` | 更新动作属性、要点、常见错误、个人备注或归档状态 |
| `DELETE /api/exercises/{id}` | 无历史引用时物理删除；有历史引用时自动归档 |
| `POST /api/exercises/{id}/video` | 上传/替换动作本地视频（`multipart/form-data`） |
| `DELETE /api/exercises/{id}/video` | 删除动作本地视频 |
| `GET /api/exercises/media/{filename}` | 视频流式播放（支持 `Range` 断点续传） |

### 4.2 训练场次与组记录 (`/api/workouts`)

| 方法与路径 | 说明 |
| :--- | :--- |
| `GET /api/workouts/session?date=YYYY-MM-DD` | 获取指定日期（默认今天）的训练场次与动作组明细 |
| `PATCH /api/workouts/sessions/{id}` | 更新训练场次标题或备注 |
| `POST /api/workouts/entries` | 将动作加入指定日期训练（自动创建当日场次与预填首组） |
| `DELETE /api/workouts/entries/{id}` | 移除当次训练中的某个动作（级联删除其组） |
| `POST /api/workouts/entries/{id}/sets` | 为动作追加一组（复制上一组参数） |
| `PATCH /api/workouts/sets/{id}` | 更新单组的重量/次数/时长/距离或完成状态 |
| `DELETE /api/workouts/sets/{id}` | 删除单组（若该动作组数清零则自动移除该动作条目） |

---

## 5. 前端页面与路由

- `/exercises`（[ExercisesView.vue](../../apps/web/src/views/ExercisesView.vue)）：顶部搜索框 + 主肌群/器械分类筛选，动作卡片采用**单列一行一卡**布局，点击整卡进入详情页。
- `/exercises/:id`（[ExerciseDetailView.vue](../../apps/web/src/views/ExerciseDetailView.vue)）：独立详情页，顶部操作栏（编辑、删除/归档、加入今日训练）+ 原生 `<video controls>` 直放播放器 + PR/累计容量概览 + 动作要点/常见错误 + 可直接保存的个人备注 + 历史容量与组数明细。
- `/training`（[TrainingView.vue](../../apps/web/src/views/TrainingView.vue)）：按日期记录训练，依据 `metric_type` 自适应渲染输入列，实时保存并联动动作库 PR 与历史容量。
