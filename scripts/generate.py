#!/usr/bin/env python3
"""Agnes AI 生成脚本（文生图 / 图生图 / 视频生成）。

纯 Python 标准库实现，零外部依赖。封装 Agnes AI（Sapiens AI）的
OpenAI 兼容 REST API：图像走同步返回，视频走异步轮询。

用法见 SKILL.md；API 细节见 references/api.md。
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

# --- 常量 ----------------------------------------------------------------

BASE_URL = "https://apihub.agnes-ai.com/v1"
KEY_ENV = "AGNES_API_KEY"

MODEL_IMAGE_TXT2IMG = "agnes-image-2.1-flash"   # 默认文生图
MODEL_IMAGE_IMG2IMG = "agnes-image-2.0-flash"   # 图生图 / 多图合成
MODEL_VIDEO = "agnes-video-v2.0"                # 视频生成

DEFAULT_OUTPUT_DIR = "output/agnes-ai"

VIDEO_POLL_INTERVAL = 5      # 视频轮询间隔（秒）
VIDEO_MAX_WAIT = 600         # 视频最长等待（秒，约 5 分钟 + 余量）
HTTP_TIMEOUT = 360           # 图像请求超时（图像生成可能较慢）
HTTP_RETRY_MAX = 5           # 网络抖动（SSL EOF / 连接重置 / 超时）重试次数
HTTP_RETRY_BACKOFF = 3       # 重试间隔基数（秒），第 n 次睡 n*backoff

SUPPORTED_SIZES = {"1024x1024", "1792x1024", "1024x1792", "1024x768"}

# --- 工具函数 ------------------------------------------------------------

def _die(msg: str, code: int = 1) -> None:
    """打印错误到 stderr 并退出。"""
    print(f"Error: {msg}", file=sys.stderr)
    raise SystemExit(code)


def _warn(msg: str) -> None:
    print(f"Warning: {msg}", file=sys.stderr)


def _info(msg: str) -> None:
    print(msg, file=sys.stderr)


def _ensure_api_key(dry_run: bool) -> str:
    """读取 API Key。缺失则打印设置指引并退出（绝不交互索要）。"""
    key = os.getenv(KEY_ENV)
    if key:
        return key
    if dry_run:
        _warn(f"{KEY_ENV} 未设置；dry-run 模式不会真正调用 API。")
        return ""
    _die(
        f"{KEY_ENV} 未设置。请先配置 API Key：\n"
        f"  Windows:   setx {KEY_ENV} \"你的key\"  （然后重开终端）\n"
        f"  macOS/Linux: export {KEY_ENV}=\"你的key\"\n"
        f"Key 在 https://agnes-ai.com 控制台获取。"
    )


def _resolve_output(output: str | None, default_name: str) -> Path:
    """解析输出路径。无 --output 时落到默认目录下。"""
    if output:
        p = Path(output)
    else:
        p = Path(DEFAULT_OUTPUT_DIR) / default_name
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _write_bytes(path: Path, data: bytes, force: bool) -> None:
    """写字节到文件，已存在则按 force 决定。"""
    if path.exists() and not force:
        _die(f"输出文件已存在：{path}（用 --force 覆盖）")
    path.write_bytes(data)
    _info(f"已写入：{path}")


# --- HTTP 请求 ------------------------------------------------------------

def _is_transient(err: Exception) -> bool:
    """是否为可重试的瞬时网络错误（SSL EOF / 连接重置 / 超时等）。"""
    if isinstance(err, urllib.error.HTTPError):
        return err.code in (408, 409, 425, 429, 500, 502, 503, 504)
    if isinstance(err, (urllib.error.URLError, ConnectionError, TimeoutError, OSError)):
        return True
    msg = str(err).lower()
    return any(s in msg for s in (
        "eof", "reset", "timed out", "timeout", "broken pipe",
        "unexpected_eof", "remotedisconnected", "connection aborted"))


def _retry(fn, *, what: str):
    """对网络调用 fn() 做重试。HTTP/URLError 中的 4xx 不可重试错误直接 _die。"""
    last_err: Exception | None = None
    for attempt in range(1, HTTP_RETRY_MAX + 1):
        try:
            return fn()
        except SystemExit:
            raise
        except Exception as e:
            last_err = e
            if not _is_transient(e):
                _die(f"{what}失败：{e}")
            if attempt < HTTP_RETRY_MAX:
                wait = attempt * HTTP_RETRY_BACKOFF
                _warn(f"{what}遇到瞬时错误（{type(e).__name__}: {e}），"
                      f"{wait}s 后重试（{attempt}/{HTTP_RETRY_MAX}）……")
                time.sleep(wait)
    _die(f"{what}重试 {HTTP_RETRY_MAX} 次仍失败：{last_err}")


def _post_json(url: str, key: str, payload: dict, *, timeout: int = HTTP_TIMEOUT) -> dict:
    """POST JSON，返回解析后的响应。非 200 抛错并带响应体；瞬时错误自动重试。"""
    body = json.dumps(payload).encode("utf-8")

    def _do() -> dict:
        req = urllib.request.Request(
            url, data=body, method="POST",
            headers={"Authorization": f"Bearer {key}",
                     "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            err_body = ""
            try:
                err_body = e.read().decode("utf-8", errors="replace")
            except Exception:
                pass
            # 把 HTTP 错误体拼进异常，便于 _is_transient 判断 + _die 打印。
            e.reason = f"HTTP {e.code}：{err_body or e.reason}"
            raise
    return _retry(_do, what="API 请求")


def _get_json(url: str, key: str, *, timeout: int = 60) -> dict:
    def _do() -> dict:
        req = urllib.request.Request(url, method="GET",
                                     headers={"Authorization": f"Bearer {key}"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            err_body = ""
            try:
                err_body = e.read().decode("utf-8", errors="replace")
            except Exception:
                pass
            e.reason = f"HTTP {e.code}：{err_body or e.reason}"
            raise
    return _retry(_do, what="API 轮询")


def _download(url: str, dest: Path, key: str | None, force: bool) -> None:
    """下载 URL 到本地。Agnes 返回的 URL 通常公开（签名 URL），带 key 反而可能
    被拒，因此先无鉴权请求，401/403 时再用 Bearer 头重试；瞬时错误自动重试。"""
    def _fetch(hdrs: dict) -> bytes:
        req = urllib.request.Request(url, headers=hdrs)
        try:
            with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            err_body = ""
            try:
                err_body = e.read().decode("utf-8", errors="replace")
            except Exception:
                pass
            e.reason = f"HTTP {e.code}：{err_body or e.reason}"
            raise

    # 401/403 不在 _is_transient 里，需先无鉴权试，被拒再带 Bearer。
    def _do() -> bytes:
        try:
            return _fetch({})
        except urllib.error.HTTPError as e:
            if e.code in (401, 403) and key:
                _info("无鉴权下载被拒，带 Bearer 重试……")
                return _fetch({"Authorization": f"Bearer {key}"})
            raise
    data = _retry(_do, what="下载")
    _write_bytes(dest, data, force)


def _load_image_as_data_uri(path: str) -> str:
    """本地图片转 Data URI（图生图输入）。官方文档同时支持公开 URL 直接传。"""
    p = Path(path)
    if not p.exists():
        _die(f"输入图片不存在：{path}")
    suffix = p.suffix.lower().lstrip(".")
    mime = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
            "webp": "image/webp", "gif": "image/gif"}.get(suffix, "image/png")
    b64 = base64.b64encode(p.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


# --- 图像生成 --------------------------------------------------------------

def generate_image(args: argparse.Namespace) -> int:
    key = _ensure_api_key(args.dry_run)

    # 模型选择：显式 --model 优先；否则有 --image 走图生图模型。
    if args.model:
        model = args.model
    elif args.image:
        model = MODEL_IMAGE_IMG2IMG
    else:
        model = MODEL_IMAGE_TXT2IMG

    # 构造请求体。
    payload: dict = {
        "model": model,
        "prompt": args.prompt,
        "size": args.size,
    }

    # 图生图：输入图放进 extra_body.image[]（注意：不要放顶层，也不要传 tags）。
    image_inputs: list[str] = []
    for src in args.image or []:
        if src.startswith(("http://", "https://", "data:")):
            image_inputs.append(src)
        else:
            image_inputs.append(_load_image_as_data_uri(src))
    if image_inputs:
        payload["extra_body"] = {
            "image": image_inputs,
            "response_format": "url",
        }
    else:
        # 文生图：用 return_base64 直接拿 base64，省一次下载。
        payload["return_base64"] = True

    if args.dry_run:
        _info("dry-run：不调用 API。将发送的 payload：")
        safe = {k: (v if k != "extra_body" else {**v, "image": ["<...>"]})
                for k, v in payload.items()}
        print(json.dumps(safe, ensure_ascii=False, indent=2))
        return 0

    _info(f"调用图像 API（模型 {model}）。可能需要几十秒……")
    started = time.time()
    resp = _post_json(f"{BASE_URL}/images/generations", key, payload)
    _info(f"生成完成，用时 {time.time() - started:.1f}s。")

    data_list = resp.get("data") or []
    if not data_list:
        _die(f"响应里没有图像数据：{json.dumps(resp, ensure_ascii=False)}")

    item = data_list[0]
    out = _resolve_output(args.output, _default_image_name(args))

    if item.get("b64_json"):
        _write_bytes(out, base64.b64decode(item["b64_json"]), args.force)
    elif item.get("url"):
        _info("结果为 URL，开始下载……")
        _download(item["url"], out, key, args.force)
    else:
        _die(f"响应项既无 b64_json 也无 url：{json.dumps(item, ensure_ascii=False)}")

    return 0


def _default_image_name(args: argparse.Namespace) -> str:
    """根据 size 推断默认文件名/扩展名（默认 png）。"""
    return "agnes.png"


# --- 视频生成 --------------------------------------------------------------

def generate_video(args: argparse.Namespace) -> int:
    key = _ensure_api_key(args.dry_run)

    payload: dict = {
        "model": args.model or MODEL_VIDEO,
        "prompt": args.prompt,
        "duration": args.duration,
    }

    if args.dry_run:
        _info("dry-run：不调用 API。将发送的 payload：")
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    _info(f"提交视频生成任务（模型 {payload['model']}，时长 {args.duration}s）……")
    resp = _post_json(f"{BASE_URL}/video/generations", key, payload)

    task_id = resp.get("id") or resp.get("task_id")
    if not task_id:
        # 某些响应直接返回结果，兜底处理。
        if resp.get("url") or resp.get("output"):
            out = _resolve_output(args.output, "agnes.mp4")
            url = resp.get("url") or resp.get("output")
            _download(url, out, key, args.force)
            return 0
        _die(f"未拿到任务 id，且响应无结果：{json.dumps(resp, ensure_ascii=False)}")

    _info(f"任务已提交：{task_id}。轮询进度（最长 ~{VIDEO_MAX_WAIT}s）……")
    out = _resolve_output(args.output, "agnes.mp4")
    deadline = time.time() + VIDEO_MAX_WAIT
    last_status = None
    while time.time() < deadline:
        status_resp = _get_json(f"{BASE_URL}/video/generations/{task_id}", key)

        # Agnes 的视频状态字段不统一：可能是 data.status（completed/SUCCESS）、
        # 外层 status、或外层 code（"success"）。统一规范化为小写判断。
        data_obj = status_resp.get("data") or {}
        if isinstance(data_obj, dict):
            raw_status = (data_obj.get("status")
                          or status_resp.get("status")
                          or ("success" if str(status_resp.get("code", "")).lower()
                              == "success" else ""))
        else:
            raw_status = status_resp.get("status", "")
        status = str(raw_status or "").lower()
        # 进度信息（若有）一并打印，便于看到推进。
        progress = (data_obj.get("progress") if isinstance(data_obj, dict) else None) \
            or status_resp.get("progress")
        shown = status or (f"{progress}" if progress else "(未知)")
        if shown != last_status:
            _info(f"状态：{shown}")
            last_status = shown

        if status in ("completed", "succeeded", "success", "100%"):
            # 结果 URL 候选：data.result_url（鉴权中转）、
            # data.data.remixed_from_video_id（直链 mp4）、data.url / data.data.url
            # 等多种历史字段，按可用性依次尝试。
            inner = data_obj.get("data") if isinstance(data_obj, dict) else None
            if not isinstance(inner, dict):
                inner = {}
            url = (data_obj.get("result_url")
                   or inner.get("remixed_from_video_id")
                   or inner.get("url")
                   or data_obj.get("url")
                   or status_resp.get("url")
                   or status_resp.get("output"))
            if not url:
                _die(f"任务完成但无 url：{json.dumps(status_resp, ensure_ascii=False)}")
            _info("下载视频……")
            _download(url, out, key, args.force)
            return 0
        if status in ("failed", "error", "canceled", "cancelled"):
            fail_reason = data_obj.get("fail_reason") if isinstance(data_obj, dict) else ""
            _die(f"视频生成失败：{fail_reason or json.dumps(status_resp, ensure_ascii=False)}")
        time.sleep(VIDEO_POLL_INTERVAL)

    _die(f"视频生成超时（{VIDEO_MAX_WAIT}s）。可稍后用任务 id 重试：{task_id}")


# --- 参数解析 --------------------------------------------------------------

def _validate_size(value: str) -> str:
    if value not in SUPPORTED_SIZES:
        _warn(f"尺寸 {value} 不在常用清单 {sorted(SUPPORTED_SIZES)} 中，仍尝试提交。")
    return value


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--prompt", required=True, help="生成内容的文字描述")
    parser.add_argument("--output", help="输出文件路径；默认落到 %s/" % DEFAULT_OUTPUT_DIR)
    parser.add_argument("--force", action="store_true", help="输出已存在时覆盖")
    parser.add_argument("--dry-run", action="store_true",
                        help="不真正调用 API，仅打印将发送的请求")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="generate.py",
        description="Agnes AI 图像 / 视频生成（标准库实现，零依赖）",
    )
    sub = p.add_subparsers(dest="command", required=True)

    img = sub.add_parser("image", help="生成或编辑图像")
    _add_common(img)
    img.add_argument("--size", default="1024x1024", type=_validate_size,
                     help="输出尺寸，如 1024x1024 / 1792x1024 / 1024x1792")
    img.add_argument("--image", action="append", default=None,
                     help="图生图输入图（可多次，传公开 URL 或本地文件路径）；"
                          "提供后自动切换到 %s 模型" % MODEL_IMAGE_IMG2IMG)
    img.add_argument("--model", default=None,
                     help="覆盖模型名；不传则按是否有 --image 自动选择")
    img.set_defaults(func=generate_image)

    vid = sub.add_parser("video", help="生成视频（异步，自动轮询）")
    _add_common(vid)
    vid.add_argument("--duration", type=int, default=5,
                     help="视频时长（秒），默认 5")
    vid.add_argument("--model", default=None,
                     help="覆盖模型名；默认 %s" % MODEL_VIDEO)
    vid.set_defaults(func=generate_video)

    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
