# Agnes AI Skill

通过 [Agnes AI（Sapiens AI）](https://agnes-ai.com) 的 OpenAI 兼容 API 生成图像与视频。
纯 Python 标准库脚本，**零外部依赖**，封装了文生图、图生图/多图合成、视频生成三条工作流。

> 本项目最初是 ZCode / Codex 的一个 skill，这里作为独立仓库发布，便于他人安装与二次开发。

## 功能

| 能力 | 模型 | 端点 | 响应 |
|------|------|------|------|
| 文生图 | `agnes-image-2.1-flash` | `POST /v1/images/generations` | 同步 |
| 图生图 / 多图合成 | `agnes-image-2.0-flash` | `POST /v1/images/generations` | 同步 |
| 视频生成 | `agnes-video-v2.0` | `POST /v1/video/generations` | 异步（自动轮询） |

核心脚本 [`scripts/generate.py`](scripts/generate.py) 处理了：

- 文生图默认走 base64，URL 回退时自动下载
- 图生图输入图支持公开 URL 或本地文件（自动转 Data URI）
- 视频异步任务的轮询、进度上报与结果下载
- **瞬时网络错误自动重试**（SSL EOF / 连接重置 / 超时，最多 5 次递增退避）
- 视频状态字段不统一的兼容（`data.status` / 外层 `status` / `code:"success"`，大小写无关）
- 多种结果 URL 字段的兜底取值（`result_url` / 直链 mp4 / `url` 等）
- 下载签名 URL 时先无鉴权、401/403 再带 Bearer 重试

## 环境与鉴权

API Key 通过环境变量 `AGNES_API_KEY` 读取，**绝不交互索要、绝不写入文件**。

1. 在 https://agnes-ai.com 控制台创建并复制 API Key。
2. 设置环境变量：
   - Windows：`setx AGNES_API_KEY "你的key"`（之后重开终端）
   - macOS / Linux：`export AGNES_API_KEY="你的key"`（写进 `~/.zshrc` 或 `~/.bashrc`）

## 用法

```bash
# 文生图（默认 1024x1024）
python scripts/generate.py image \
  --prompt "赛博朋克雨夜城市，霓虹倒影，电影感，广角" \
  --size 1024x1024 \
  --output poster.png

# 图生图 / 改图（传了 --image 自动切到图生图模型）
python scripts/generate.py image \
  --prompt "把场景改成雨夜赛博朋克，保留原构图" \
  --image input.png \
  --output edited.png

# 多图合成
python scripts/generate.py image \
  --prompt "把两张人物合成到同一个场景" \
  --image person_a.png person_b.png \
  --output merged.png

# 视频生成（自动轮询异步任务，完成后下载 mp4）
python scripts/generate.py video \
  --prompt "海浪拍打沙滩，夕阳，慢镜头" \
  --duration 5 \
  --output wave.mp4
```

通用参数：`--force`（覆盖已存在输出）、`--dry-run`（不调 API，只打印将发送的 payload）、`--model`（覆盖模型名）。

默认输出目录 `./output/agnes-ai/`，文件已存在时报错（除非 `--force`）。

## 提示词结构（速查）

```
[主体] + [场景/环境] + [风格] + [光影] + [构图] + [质量要求]
```

图生图要同时说明"改什么"和"保留什么"：

```
改成雨夜赛博朋克，加霓虹和湿润路面反射，同时保留原构图与主体位置。
```

## 目录结构

```
.
├── SKILL.md            # Skill 触发与工作流描述（供 ZCode/Codex 加载）
├── README.md           # 本文件
├── LICENSE
├── agents/
│   └── openai.yaml     # Skill 界面元数据
├── references/
│   └── api.md          # 详细 API 参数 / 端点 / 已知坑
└── scripts/
    └── generate.py     # 核心生成脚本（零依赖标准库）
```

## 在其他 agent 工具中使用（Claude Code / Pi）

本 skill 遵循开放的 [Agent Skills 规范](https://agentskills.io/specification)：一个目录 + 一个带 YAML frontmatter（`name` + `description`）的 `SKILL.md`，外加可执行脚本。因此除了原生的 ZCode / Codex，也能直接在同样遵循该规范的工具里加载。

> 约束：frontmatter 的 `name` 必须与父目录名一致——本 skill 的 `name: agnes-ai` 与目录名 `agnes-ai` 已匹配，**安装时请保持目录名为 `agnes-ai`，不要改名**。

### 通用前置：配置 API Key

无论在哪个工具里，先设好环境变量（见上文"环境与鉴权"）。脚本通过 `AGNES_API_KEY` 读取，不依赖工具自身的配置。

### Claude Code

```bash
# 个人级（所有项目可用）
git clone https://github.com/oliyo2023/agnes-ai-skill ~/.claude/skills/agnes-ai

# 或项目级（仅当前项目）
mkdir -p .claude/skills
git clone https://github.com/oliyo2023/agnes-ai-skill .claude/skills/agnes-ai
```

克隆后重启 Claude Code 会话，skill 会被自动发现。`agents/openai.yaml` 是 ZCode 专用元数据，Claude Code 会忽略它，无害。

### Pi（earendil-works/pi）

```bash
# 放进 Pi 的 skills 目录（默认 ~/.pi/skills/，可在配置中覆盖）
git clone https://github.com/oliyo2023/agnes-ai-skill ~/.pi/skills/agnes-ai
```

重启 Pi 会话后即可触发。Pi 同样遵循 Agent Skills 规范，frontmatter 字段已兼容。

### 触发方式

安装后无需手动调用——在对话里提到 "Agnes" 或明确要用 Agnes 出图/出视频时，agent 会按 `description` 自动加载本 skill 并执行 `scripts/generate.py`。示例：

```
用 agnes 生成一张赛博朋克城市夜景
用 agnes 生成一段 5 秒的海浪视频
```

### 工具兼容性小结

| 工具 | 可用 | 备注 |
|------|------|------|
| ZCode / Codex | ✅ 原生 | 含 `agents/openai.yaml` 元数据 |
| Claude Code | ✅ | 放进 `~/.claude/skills/` 或项目 `.claude/skills/` |
| Pi | ✅ | 放进 `~/.pi/skills/` |

## 错误排查

| 现象 | 排查 |
|------|------|
| `AGNES_API_KEY 未设置` | 按上面"环境与鉴权"设置环境变量并重开终端 |
| HTTP 401 | Key 失效，去控制台重置 |
| `response_format` 相关 4xx | 必须放进 `extra_body`，详见 [references/api.md](references/api.md) 坑 #1 |
| 图生图报输入图无效 | URL 不公开或需登录，改用本地文件（脚本自动转 Data URI） |
| 视频任务 `processing` 长时间不变 | 正常，最长约 5 分钟；脚本超时会返回 task_id 供重试 |
| 下载/请求偶发 SSL EOF | 脚本已自动重试；持续失败检查网络 |

## 许可证

[MIT](LICENSE)
