"""
公共工具模块 — HTTP 请求、数据清洗、时区处理
被 fetch_funds.py / fetch_market.py / fetch_sectors.py 共享引用。
"""

import json
import ssl
import subprocess
import time
import urllib.request
import urllib.error
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

# ============================================================
# 常量
# ============================================================

DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"
CN_TZ = ZoneInfo("Asia/Shanghai")
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# ============================================================
# 时间工具
# ============================================================

def now_cn():
    return datetime.now(CN_TZ)


def timestamp_cn():
    return now_cn().isoformat(timespec="seconds")


# ============================================================
# 数据清洗
# ============================================================

def is_present(value):
    """非 None、非空字符串、非 '-' 视为有效值。"""
    return value is not None and value != "" and value != "-"


def to_float(value):
    """安全转换为 float，失败返回 None。"""
    if not is_present(value):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def scaled(value, decimals=2):
    """东方财富 push2 多数字段按 f59 小数位缩放。"""
    if not is_present(value):
        return None
    try:
        return round(float(value) / (10 ** int(decimals)), int(decimals))
    except (TypeError, ValueError):
        return None


def merge_present(base, updates):
    """合并字典：仅当 updates 中值为 is_present 时才覆盖 base。"""
    merged = dict(base or {})
    for key, value in updates.items():
        if is_present(value):
            merged[key] = value
    return merged


# ============================================================
# HTTP 请求
# ============================================================

def _build_request(url, referer=None):
    req = urllib.request.Request(url)
    req.add_header("User-Agent", USER_AGENT)
    if referer:
        req.add_header("Referer", referer)
    return req


def http_get(url, referer=None, timeout=10, retries=2, encoding="utf-8"):
    """HTTP GET 返回字符串，带重试和 SSL 上下文。"""
    req = _build_request(url, referer)
    ctx = ssl.create_default_context()
    last_error = None
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                return resp.read().decode(encoding, errors="replace")
        except Exception as e:
            last_error = e
            if attempt < retries:
                time.sleep(0.8 * (attempt + 1))
    raise last_error


def http_get_json(url, referer=None, timeout=10, retries=2):
    """HTTP GET 返回解析后的 JSON dict，urllib 失败时用 curl 回退。"""
    try:
        text = http_get(url, referer=referer, timeout=timeout, retries=retries)
        # 处理 UTF-8 BOM（部分东方财富 API 返回带 BOM 的 JSON）
        if text.startswith("\ufeff"):
            text = text[1:]
        return json.loads(text)
    except Exception as e:
        last_error = e
    # curl 回退
    try:
        return _curl_json(url, referer=referer, timeout=timeout)
    except Exception:
        raise last_error


def _curl_json(url, referer=None, timeout=10):
    args = [
        "curl", "-sS", "-L", "--compressed",
        "--max-time", str(timeout),
        "-A", USER_AGENT,
    ]
    if referer:
        args.extend(["-e", referer])
    args.append(url)
    proc = subprocess.run(args, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"curl exit {proc.returncode}")
    return json.loads(proc.stdout)
