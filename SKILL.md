---
name: agnes-ai
description: Generate or edit images and generate videos via the Agnes AI (Sapiens AI) API. Use when the user wants to create pictures, photos, illustrations, posters, or video clips specifically with Agnes, or references "agnes" when asking for generated visuals. Supports text-to-image (agnes-image-2.1-flash), image-to-image and multi-image composition (agnes-image-2.0-flash), and async video generation (agnes-video-v2.0) via an OpenAI-compatible REST API. Do not use for general image editing that is better handled by the imagegen skill, for vector/SVG/code-native visuals, or when the user never mentions Agnes and any image generator would do.
---

# Agnes AI

通过 Agnes AI（Sapiens AI）的 OpenAI 兼容 API 生成图像与视频。纯 Python 标准库脚本，零依赖。

## 触发场景

- 用户明确提到 **Agnes / agnes-ai**，要生成图片/视频。
- 文生图、图生图/改图、多图合成、视频生成。

不触发：用户没提 Agnes 的普通出图（交给 `imagegen`）、SVG/矢量/代码绘图。

## 环境与鉴权

API Key 通过环境变量 `AGNES_API_KEY` 读取，**绝不交互索要、绝不写入文件**（同 imagegen 安全约定）。

调用前先确认 Key 存在；缺失时给用户这些步骤并停下，**不要在聊天里要密钥**：

1. 在 https://agnes-ai.com 控制台创建并复制 API Key。
2. 设置环境变量（设一次即可）：
   - Windows: `setx AGNES_API_KEY "你的key"`（之后重开终端）
   - macOS / Linux: `export AGNES_API_KEY="你的key"`（写进 `~/.zshrc` 或 `~/.bashrc`）

## 模型选择

| 用户意图 | 模型 | 端点 |
|---------|------|------|
| 文生图（默认，高信息密度更强） | `agnes-image-2.1-flash` | `POST /v1/images/generations` |
| 图生图 / 多图合成（用户提供输入图） | `agnes-image-2.0-flash` | `POST /v1/images/generations` |
| 生成视频 / 片段 / 动画 | `agnes-video-v2.0` | `POST /v1/video/generations`（异步） |

**选择规则**：用户提供了输入图 → 用 `2.0-flash`；否则文生图默认 `2.1-flash`；视频任务用 `video-v2.0`。`--model` 可显式覆盖。

## 工作流：用脚本 `scripts/generate.py`

脚本在本 skill 目录下的 `scripts/generate.py`，Python 3 标准库实现。优先用它而非裸 curl——它处理了 base64 解码、视频异步轮询、已知 API 坑。

```bash
# 文生图（默认 2.1-flash，返回 base64 自动解码写盘）
python scripts/generate.py image \
  --prompt "赛博朋克雨夜城市，霓虹倒影，电影感，广角" \
  --size 1024x1024 \
  --output poster.png

# 图生图 / 改图（传了 --image 自动切 2.0-flash）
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

输入图 `--image` 可传**公开 URL** 或**本地文件路径**（脚本自动转 Data URI）；不能传需登录的私有 URL。

## 输出约定

- 默认落到 `./output/agnes-ai/`，文件已存在时报错（除非 `--force`）。
- 生成后把文件路径告诉用户；图片能预览就预览，视频给查看/下载方式。

## 提示词结构（速查）

```
[主体] + [场景/环境] + [风格] + [光影] + [构图] + [质量要求]
```

图生图要同时说明"改什么"和"保留什么"：
```
改成雨夜赛博朋克，加霓虹和湿润路面反射，同时保留原构图与主体位置。
```

## 错误处理

脚本非 0 退出并打印 `Error: ...`。常见：
- `AGNES_API_KEY 未设置` → 见上面"环境与鉴权"指引用户。
- HTTP 401 → Key 失效，让用户去控制台重置。
- `response_format` 相关 4xx → 已在脚本里规避（放进 `extra_body`），若仍报错参考 [references/api.md](references/api.md) 坑 #1。
- 视频 `processing` 长时间不变 → 正常，最长约 5 分钟；脚本超时会返回 task_id 供重试。

## 详细 API 参数 / 端点 / 已知坑

完整请求响应字段、尺寸清单、官方文档陷阱（`response_format` 位置、图生图不用 tags、输入图须公开等）见 [references/api.md](references/api.md)。需要核对参数或排查接口问题时再读。
