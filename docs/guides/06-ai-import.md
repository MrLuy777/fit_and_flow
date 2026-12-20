# AI动作库导入（AI Import）配置与使用指南

- **侧边栏名称**：AI动作库导入
- **访问路径**：`/ai-import`

---

## 1. 功能定位与两种导入入口

「AI动作库导入」支持以下两种导入方式，拿到视频后统一交由 **本机 GPU (`faster-whisper large-v3-turbo`) + 纯文本 LLM + `ffmpeg` 切片** 自动拆解成动作清单，并由你人工审核入库：

1. **方式一：B站视频一键导入（推荐日常刷教程）**
   - 直接粘贴 B站视频链接（`https://www.bilibili.com/video/BV...`、`b23.tv/...` 或多 P 链接 `?p=2`）。
   - 后端自动固定拉取 **480p–720p H.264（MP4）** 视频（并自动先后尝试「带环境代理」与「去代理直连」），同时提取视频标题、简介和 UP 主章节标记（Chapters）喂给 LLM，大幅提升拆解精度。
2. **方式二：离线 MP4 视频导入（用于抖音 / 小红书 / 本地视频）**
   - 直接拖拽或选择本地 `.mp4` / `.mov` / `.webm` / `.m4v` 文件（最大 200MB），不限来源平台，不受外网接口风控影响。

```text
B站链接一键拉取  ──┐
                    ├──▶ 本机 GPU 提取语音时间轴 ──▶ 纯文本 LLM 拆解 ──▶ ffmpeg 切片 ──▶ 人工审核入库
离线 MP4 本地上传 ──┘     （不向大模型上传视频）   （仅传文字时间轴）
```

---

## 2. 如何把抖音视频保存为离线 MP4（方式二实操）

由于抖音网页端采用音视频分离分片流并限制第三方工具直接抓取，建议用以下两种最稳定的方式保存成完整 `.mp4` 后拖入本页：

### 方法一：手机抖音 App「保存本地」（最简单）
1. 在手机抖音 App 打开目标健身教学视频，点击右下角 **分享图标**。
2. 点击底部菜单 **「保存本地」**，视频会自动保存到手机相册（自带完整画面与音轨）。
3. 随后任选一种方式上传：
   - 直接用手机浏览器打开「总览」页显示的局域网地址（例如 `http://192.168.1.x:3000/ai-import`），从相册上传；
   - 或通过微信文件传输助手发到电脑，直接拖进本页上传。

### 方法二：禁止下载的视频用系统录屏（100% 兜底）
1. 如果个别视频被作者关闭了「保存本地」，可在电脑播放时使用系统录屏（Windows 按 **`Win + Alt + R`** 开始/结束录制，或使用 OBS 录制窗口 + 桌面音频）。
2. 录完生成的 `.mp4` 直接拖入本页，本机 Whisper 一样能精确识别语音讲解并切分动作片段。

---

## 3. AI 模型配置（页面右上角「AI 模型设置」）

点击 `/ai-import` 页面右上角的 **「AI 模型设置」**，配置纯文本 LLM（仅保存在本机 `data/ai_import_config.json`，不会上传云端）：

### 3.1 配置纯文本 LLM

#### 方式 A：OpenAI 兼容纯文本（支持国产大模型与本机 Ollama）
在「模型提供方」选择 **`OpenAI 兼容接口（DeepSeek / 通义千问 / Ollama / GPT）`**：

| 服务商 | 模型名称（Model） | 自定义 Base URL | API Key |
| :--- | :--- | :--- | :--- |
| **DeepSeek** | `deepseek-chat` | `https://api.deepseek.com/v1` | 填入 DeepSeek Key |
| **通义千问 (DashScope)** | `qwen-plus` 或 `qwen-turbo` | `https://dashscope.aliyuncs.com/compatible-mode/v1` | 填入阿里云百炼 Key |
| **OpenAI** | `gpt-4o-mini` | 留空（默认 `https://api.openai.com/v1`） | 填入 OpenAI Key |
| **本机 Ollama** | 你拉取的模型名（如 `qwen2.5:7b`） | `http://localhost:11434/v1` | **可留空**（本地地址免 Key） |

#### 方式 B：Google Gemini（纯文本模式）
1. 打开 [Google AI Studio API Keys](https://aistudio.google.com/apikey) 创建一个 API Key。
2. 在「模型提供方」选择 **`Google Gemini（纯文本）`**。
3. 「模型名称」填 `gemini-2.5-flash`（留空也默认使用该模型，也可按需填其他 Gemini 模型）。
4. 「API Key」粘贴生成的 Key；「自定义 Base URL」留空即可（如需本地代理中转地址再填写）。

> 注意：Google One AI Pro 消费端订阅额度与 Google AI Studio 的 Gemini Developer API 额度相互独立。使用 AI Studio Key 仅发送纯文本时间轴，日常测试在免费层额度内即可满足。

### 3.2 本机 GPU 语音模型（仅支持手动预先下载）

为避免在线请求时卡在 HuggingFace 大文件拉取，**本仓语音识别仅支持本地离线加载（`local_files_only=True`），不会在运行时自动联网下载模型**。请在使用前手动下载好模型权重：

- **默认模型**：`large-v3-turbo`（HuggingFace 仓库：`mobiuslabsgmbh/faster-whisper-large-v3-turbo`）
- **下载存放位置（默认缓存目录）**：
  - Linux / WSL2：`~/.cache/huggingface/hub/models--mobiuslabsgmbh--faster-whisper-large-v3-turbo/`
  - 完整权重位于其 `snapshots/<commit_hash>/` 子目录下，需包含 `model.bin`（约 1.6GB）、`config.json`、`tokenizer.json`、`vocabulary.json`、`preprocessor_config.json`。
  - 若自定义了 HuggingFace 缓存路径（如 `HF_HOME`），则会存放在 `$HF_HOME/hub/` 下。
- **本仓调用位置与链路**：
  1. [config.py](../../apps/api/app/config.py) 读取 `ASR_MODEL`（默认 `large-v3-turbo`）与 `ASR_DEVICE`（默认 `cuda`），并使用 `apps/api/.venv` 内的 `uv` Python（`sys.executable`）。
  2. [asr.py](../../apps/api/app/modules/imports/asr.py) 先用 `ffmpeg` 提取 16kHz 单声道音频，再拉起独立子进程 [whisper_worker.py](../../apps/api/app/modules/imports/whisper_worker.py)。
  3. `whisper_worker.py` 自动从 `apps/api/.venv` 加载 CUDA 12 / cuDNN 9 动态库，并以 `local_files_only=True` 从上述 `~/.cache/huggingface/hub` 目录读取模型完成转写，任务结束即退出释放显存。

#### 手动下载命令（二选一）

```bash
# 推荐：使用国内镜像加速下载到 ~/.cache/huggingface/hub
cd /workspace/fit-and-flow/apps/api && HF_ENDPOINT=https://hf-mirror.com uv run python -c "from faster_whisper import download_model; print(download_model('large-v3-turbo'))"

# 或：直连 HuggingFace 官方源
cd /workspace/fit-and-flow/apps/api && uv run python -c "from faster_whisper import download_model; print(download_model('large-v3-turbo'))"
```

#### 检查模型是否已完整落盘
```bash
ls -lh ~/.cache/huggingface/hub/models--mobiuslabsgmbh--faster-whisper-large-v3-turbo/snapshots/*/model.bin
```
能看到约 `1.5G–1.6G` 的 `model.bin` 即表示模型已就绪。

---

## 4. 审核与微调操作

1. **查看语音时间轴**：点击任务卡片上的 **「本机语音识别时间轴」** 可展开每句解说的精确起止秒数（如 `[5.2s - 18.4s]`）。
2. **预览自动切片**：每条动作草稿内嵌了 `ffmpeg` 自动切好的片段视频，点击即可播放预览。
3. **修改与重切（推荐在入库前微调）**：点击草稿卡片上的 **「编辑 / 微调时间」**，编辑区内置了 **完整原视频播放器**（默认自动定位到当前 `startSec`），你可以直接拖动进度条并：
   - 点击 **「设为开始」** / **「设为结束」** 一键把当前播放时刻填入开始/结束秒数；
   - 点击 **「跳到开始」** / **「跳到结束」** 快速核对入点/出点画面；
   - 使用 **「-1」** / **「+1」** 按钮或输入框做 1 秒/小数级微调；
   - 同时可修改动作名称、主肌群、器械、度量方式、要点、常见错误与备注，点击 **「保存修改并重新切片」** 即刻按新时间段重切。
4. **已入库后继续修剪**：如果动作已经入库，可在动作详情页视频下方点击 **「裁剪片头/片尾」**，同样支持播放定位 `设为起点` / `设为终点` 并调用 `POST /api/exercises/{id}/trim` 裁剪已保存的视频。
4. **重复提醒**：如果动作库已存在同名动作，卡片会提示注意防重。
5. **入库或忽略**：
   - 单条点击 **「通过并入库」** 或 **「忽略」**；
   - 确认全部无误时可直接点击 **「剩余全部通过入库」**。

---

## 5. 常见问题排查

| 状态 / 提示 | 原因 | 解决方法 |
| :--- | :--- | :--- |
| `B站视频拉取失败（已尝试代理与直连）` | 链接无效、视频需登录大会员或网络临时受限 | 核对 B站链接是否公开可访问；若仍受限可改用「方式二：离线 MP4 视频导入」 |
| `未在视频音频中识别到语音讲解内容` | 视频为纯背景音乐、无口播解说 | 当前版本依赖语音讲解生成纯文本时间轴；无声视频建议直接在「动作库」手动新增动作并上传视频 |
| `待配置 AI 模型` (`needs_ai_config`) | 视频与本机时间轴已生成，但尚未配置纯文本 LLM Key | 点右上角「AI 模型设置」填入配置后，直接点击该卡片右上角 **「AI 重新拆解」**（无需重复拉取与转写） |
| `纯文本 LLM 解析失败` | API Key 无效、额度不足或网络无法访问所填 Base URL | 核对 Key / 模型名 / Base URL 是否正确，保存后点 **「AI 重新拆解」** |
