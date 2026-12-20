# AI动作库导入模块 — 技术框架与设计文档

本文档定义 **Fit & Flow** 新增模块「**AI动作库导入** (`/ai-import`)」的技术架构、模块边界（高内聚 / 低耦合）、数据库 Schema、接口契约及交互流程。

---

## 1. 架构原则：模块化 · 高内聚 · 低耦合

为保障后续扩展更多识别方式以及二期联动自动生成训练计划时不产生耦合，前后端按**业务域**严格分层隔离：

```text
+------------------------------------------------------------------------------+
| 前端 Vue 3 (apps/web)                                                        |
|  - modules/registry.ts              : 注册「AI动作库导入」（位于饮食营养之后）   |
|  - modules/ai-import/api.ts         : 模块独立 API Client                     |
|  - views/AiImportView.vue           : 本地视频上传 + 解析任务与审核编排         |
|  - components/ExerciseDraftReviewCard.vue : 单条待审核动作卡片（预览/编辑/入库）|
|  - components/AiImportConfigModal.vue     : 纯文本 LLM 与本地 ASR 模型配置     |
+---------------------------------------+--------------------------------------+
                                        | HTTP / JSON + Multipart
                                        v
+------------------------------------------------------------------------------+
| 后端 FastAPI (apps/api)                                                      |
|                                                                              |
|  +------------------------------+      +----------------------------------+  |
|  | modules/imports/             |      | modules/exercises/               |  |
|  |  - router.py   (HTTP 边界)   | ---> |  - service.py (Domain Service)   |  |
|  |  - service.py  (流程编排)    | 调用 |    create_exercise_with_source_video |
|  |  - bilibili.py (B站视频拉取) | 契约 |    find_exercise_by_name          |  |
|  |  - asr.py + whisper_worker.py|      |  - router.py  (动作库 CRUD/PR)   |  |
|  |    (本机GPU音频时间轴提取)   |      +----------------+-----------------+  |
|  |  - analyzer.py (纯文本LLM适配)|                        |                    |
|  +--------------+---------------+                        |                    |
|                 |                                        |                    |
|                 +--------------------+-------------------+                    |
|                                      v                                        |
|  +------------------------------------------------------------------------+  |
|  | utils/media.py (无状态基础设施层)                                       |  |
|  |  - stream_media_file (HTTP 206 Range 流式播放)                          |  |
|  |  - probe_video / generate_thumbnail / trim_or_copy_video (ffprobe/ffmpeg)| |
|  |  - safe_remove_file (防路径穿越安全删文件)                                |  |
|  +------------------------------------------------------------------------+  |
+------------------------------------------------------------------------------+
```

### 关键解耦约束
1. **跨模块禁止直写他表 SQL**：`imports` 模块通过 `exercises.service` 暴露的 `find_exercise_by_name()` 与 `create_exercise_with_source_video()` 进行查重与正式入库，不直接写入 `exercises` 表或 `data/uploads/videos/`。
2. **「本地语音时间轴 + 纯文本 LLM」低成本解耦流水线（全 `uv` 统一环境）**：
   - **音频提取与本地转写（`imports/asr.py` + `whisper_worker.py`）**：`faster-whisper` 与 CUDA 12 / cuDNN 9 运行时库（`nvidia-cublas-cu12`、`nvidia-cudnn-cu12`、`nvidia-cuda-nvrtc-cu12`）全部统一声明于 [pyproject.toml](../../apps/api/pyproject.toml) 并由 `uv` 管理。使用 `ffmpeg` 抽取 16kHz 单声道音频，以短生命周期子进程在本机 GPU 上运行 `faster-whisper`（固定采用 `large-v3-turbo`，且严格设置 `local_files_only=True`，只从 `~/.cache/huggingface/hub/models--mobiuslabsgmbh--faster-whisper-large-v3-turbo` 读取手动预下载的本地权重，不在运行时自动联网拉取），输出 `[开始秒 - 结束秒] 文本` 时间轴，任务结束自动释放显存。
   - **纯文本输入给 LLM（`imports/analyzer.py`）**：**完全不上传视频或图片给外部大模型**，只把「提示词 + 标题 + 语音时间轴纯文字」发给 OpenAI 兼容纯文本接口（DeepSeek / 通义千问 / 本地 Ollama / GPT）或 Gemini 纯文本接口。
3. **媒体处理统一下沉（`utils/media.py`）**：Range 分片播放、封面提取、片段裁切与安全删文件由公共层统一提供。

---

## 2. 核心业务流（B站一键导入 / 离线 MP4 → 本地时间轴 → 纯文本 LLM → 人工审核）

```text
1A. B站链接一键导入（bilibili.py）
    ├── 提取 BV/av/b23.tv 链接（保留 ?p= 分P参数）
    ├── 固定 480p-720p H.264 (avc) + AAC 格式封装 MP4
    └── 先尝试默认代理环境，失败后自动切换 --proxy "" 直连重试；提取章节 Chapters 与简介
1B. 离线 MP4 上传（抖音等平台视频）
    └── ffprobe 探测时长/分辨率 + ffmpeg 生成缩略图
        │
        ▼
2. 本机 GPU 提取语音时间轴（imports/asr.py + whisper_worker.py）
   ├── ffmpeg 抽取 16kHz 单声道 WAV
   └── faster-whisper large-v3-turbo (CUDA) 生成带起止秒数的中文讲解时间轴 -> transcript_json
        │
        ▼
3. 纯文本 LLM 动作拆解 & 本地自动切片（imports/analyzer.py + ffmpeg）
   ├── 仅发送 Prompt + 标题 + 章节/简介(如有) + 语音时间轴（纯文字）给 LLM
   ├── 识别动作名称/主肌群/器械/度量方式/要点/常见错误/起止秒数
   ├── 调用 find_exercise_by_name() 检测动作库是否已有同名动作
   └── ffmpeg 按 [startSec, endSec] 自动将原视频裁切为每条动作独立的短视频预览片段
        │
        ▼
4. 人工审核界面（AiImportView.vue + ExerciseDraftReviewCard.vue）
   ├── 可展开对照「本机语音识别时间轴」
   ├── 逐条预览切片视频与识别字段，支持在线编辑（修改时间段会自动重新切片）
   ├── 单条决策：「通过并入库」或「忽略」
   └── 批量操作：「剩余全部通过入库」
```

> 若服务端暂未配置纯文本 LLM Key，视频与本地转写依然会完成并保存 `transcript_json`（状态为 `needs_ai_config`）；配置完成后点击「AI 重新拆解」会直接复用已保存的时间轴秒出草稿，无需重复跑语音识别。

---

## 3. 数据库 Schema

### 3.1 `video_imports`（迁移 `003` + `005` + `006` + `007_add_import_progress`）

（迁移定义于 [db.py](../../apps/api/app/db.py)）

| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `id` | INTEGER PK | 导入任务 ID |
| `user_id` | INTEGER | 默认 `1`（预留多用户隔离） |
| `source_type` | TEXT | `'bilibili_url'` \| `'upload'` |
| `share_text` / `source_url` / `resolved_url` | TEXT | B站原始输入、规范链接与解析链接 |
| `title` / `author` | TEXT | 视频主题标题或 UP 主 |
| `status` | TEXT | `'pending'` \| `'downloading'` \| `'transcribing'` \| `'analyzing'` \| `'needs_ai_config'` \| `'analysis_failed'` \| `'ready_for_review'` \| `'completed'` \| `'failed'` |
| `error_message` | TEXT | 诊断提示或错误信息 |
| `video_path` / `video_mime` / `thumbnail_path` | TEXT | 位于 `data/uploads/imports/` 的源视频、MIME 与封面图 |
| `duration_sec` / `width` / `height` / `file_size_bytes` | REAL / INT | `ffprobe` 探测的媒体属性 |
| `transcript_json` | TEXT | 本机 Whisper 转写的时间轴数组 `[{start, end, text}]` |
| `metadata_json` | TEXT | 额外元数据（B站简介 `description` 与章节 `chapters`） |
| `progress_message` / `progress_logs_json` | TEXT | 实时处理状态文案与带时间戳的阶段日志数组 |

### 3.2 `exercise_drafts`（迁移 `004_create_exercise_drafts`）

（迁移定义于 [db.py](../../apps/api/app/db.py)）

| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `id` | INTEGER PK | 待审核动作草稿 ID |
| `user_id` | INTEGER | 默认 `1` |
| `import_id` | INTEGER FK | 关联 `video_imports(id)`（`ON DELETE CASCADE`） |
| `sort_order` | INTEGER | 视频内动作出现顺序 |
| `name` / `muscle_group` / `equipment` / `metric_type` | TEXT | AI 识别并允许人工修改的基础属性 |
| `cues_json` / `common_mistakes_json` / `notes` | TEXT | 动作要点、常见错误与备注 |
| `start_sec` / `end_sec` | REAL | 该动作在源视频中的起止秒数 |
| `clip_path` | TEXT | `ffmpeg` 自动切出的该动作短视频文件名 |
| `matched_exercise_id` | INTEGER FK | 查重命中的已有动作 ID（可空） |
| `review_status` | TEXT | `'pending'`（待审核）\| `'approved'`（已入库）\| `'rejected'`（已忽略） |
| `approved_exercise_id` | INTEGER FK | 审核通过后写入 `exercises` 的正式动作 ID |

---

## 4. API 契约（`/api/imports`）

| 方法与路径 | 说明 |
| :--- | :--- |
| `GET /api/imports` | 获取导入任务列表（附带各自的 `drafts` 待审核清单） |
| `POST /api/imports/bilibili` | 提交 B站链接，后台拉取 480p-720p H.264 视频（代理/直连双试）并执行拆解 |
| `POST /api/imports/upload` | 上传本地离线视频文件（`multipart/form-data`，最大 200MB），后台执行本机转写 + AI 拆解 + 切片 |
| `GET /api/imports/{id}` | 查询单个导入任务及草稿清单 |
| `POST /api/imports/{id}/analyze` | 对已上传的视频手动触发/重新执行 AI 拆解 |
| `POST /api/imports/{id}/approve-all` | 一键将所有 `pending` 草稿全部入库到动作库 |
| `DELETE /api/imports/{id}` | 删除导入任务及关联源视频、封面与所有草稿切片文件 |
| `PATCH /api/imports/drafts/{draft_id}` | 审核前修改动作字段；若改动 `startSec`/`endSec` 会自动重新切片 |
| `POST /api/imports/drafts/{draft_id}/approve` | 审核通过单条草稿，调用 `exercises` 领域服务正式入库 |
| `POST /api/imports/drafts/{draft_id}/reject` | 忽略单条草稿，不写入动作库 |
| `GET /api/imports/media/{filename}` | 源视频、切片视频（HTTP 206 Range）与封面图流式输出 |
| `GET / PUT /api/imports/config` | 查询与保存本机纯文本 LLM 配置（不回传明文 Key） |
