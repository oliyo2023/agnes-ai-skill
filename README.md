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
