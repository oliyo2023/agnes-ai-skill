# Agnes AI API 参考

官方文档：https://agnes-ai.com/doc 。本文件汇总实际调用所需的端点、参数与已知坑。
SKILL.md 只放工作流，详细字段在这里懒加载。

## 通用

- **Base URL**: `https://apihub.agnes-ai.com/v1`
- **协议**: OpenAI 兼容 REST
- **鉴权**: 请求头 `Authorization: Bearer <API_KEY>`，Key 来自环境变量 `AGNES_API_KEY`
- **Content-Type**: `application/json`

## 模型一览

| 模型 | 用途 | 端点 | 响应方式 |
|------|------|------|----------|
| `agnes-image-2.1-flash` | 文生图（高信息密度更强） | `POST /images/generations` | 同步 |
| `agnes-image-2.0-flash` | 图生图 / 多图合成 | `POST /images/generations` | 同步 |
| `agnes-video-v2.0` | 视频生成 | `POST /video/generations` | 异步（轮询） |

## 图像生成端点

`POST https://apihub.agnes-ai.com/v1/images/generations`

### 请求参数

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `model` | string | 是 | `agnes-image-2.1-flash` 或 `agnes-image-2.0-flash` |
| `prompt` | string | 是 | 文字描述 |
| `size` | string | 是 | 如 `1024x768` |
| `return_base64` | boolean | 否 | 文生图返回 base64 时置 `true` |
| `extra_body` | object | 否 | 高级参数容器 |
| `extra_body.image` | string[] | 图生图必填 | 输入图：公开 URL 或 Data URI base64 |
| `extra_body.response_format` | string | 否 | `url` 或 `b64_json` |

### 响应

```json
{
  "created": 1780000000,
  "data": [{ "url": "https://...", "b64_json": null, "revised_prompt": null }]
}
```

取 `data[0].url` 或 `data[0].b64_json`。

## ⚠️ 官方文档已知坑（必看）

1. **`response_format` 不能放顶层**，必须放进 `extra_body`：
   ```json
   // ❌ 错
   { "model": "...", "prompt": "...", "response_format": "url" }
   // ✅ 对
   { "model": "...", "prompt": "...", "extra_body": { "response_format": "url" } }
   ```

2. **图生图不要传 `tags:["img2img"]`**，只需在 `extra_body.image[]` 提供输入图。

3. **文档对 `image` 数组的表述不一致**：有的示例把 `image` 放顶层，有的放 `extra_body` 内。实测以 **`extra_body.image`** 为准（Important Notes 一节也这么写）。脚本 `generate.py` 已按此实现。

4. **输入图必须公开可访问**：不能要登录/cookie/私有 header，否则服务端拉取失败。不可公开时改用 Data URI base64：`data:image/png;base64,...`。

5. **请求超时**：图像生成可能要几秒到几十秒，客户端超时建议 60~360s。

## 支持尺寸

- `1024x1024`（方，默认）
- `1792x1024`（横）
- `1024x1792`（竖）
- `1024x768`（官方文生图示例用过，可尝试）

## 视频生成端点（异步）

`POST https://apihub.agnes-ai.com/v1/video/generations`

### 请求

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `model` | string | 是 | `agnes-video-v2.0` |
| `prompt` | string | 是 | 文字描述 |
| `duration` | number | 否 | 时长秒数，默认 5 |

### 提交响应

```json
{ "id": "task_abc123", "status": "processing" }
```

### 轮询结果

`GET https://apihub.agnes-ai.com/v1/video/generations/<task_id>`

```json
{ "status": "completed", "url": "https://...mp4" }
```

`status` 取值：`processing` / `completed`（`succeeded`、`success`）/ `failed`（`error`、`canceled`）。
脚本 `generate.py` 已枚举这些别名并每 5 秒轮询一次，最长等待约 10 分钟。

## 推荐提示词结构

```
[主体] + [场景/环境] + [风格] + [光影] + [构图] + [质量要求]
```

例：
```
A luminous floating city above a misty canyon at sunrise,
cinematic realism, wide-angle composition, rich architectural details,
soft golden light, high visual density
```

图生图要同时说明"改什么"和"保留什么"：
```
Transform the scene into a rain-soaked cyberpunk night with neon reflections
while preserving the original composition and main subject layout.
```

## 错误排查

| 现象 | 排查 |
|------|------|
| HTTP 401 | Key 失效/过期，去控制台重置 |
| HTTP 4xx 含 `response_format` | 没放进 `extra_body`，见坑 #1 |
| 图生图报输入图无效 | URL 不公开或需登录，改用 Data URI |
| 超时 | 图像生成慢，加大客户端超时；视频改用轮询而非长连接 |
| 任务 `processing` 不结束 | 正常，最长约 5 分钟；脚本超时会返回 task_id 供重试 |
