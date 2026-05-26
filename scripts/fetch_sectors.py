#!/usr/bin/env python3
"""
行业板块数据采集脚本
数据源: 东方财富 push2 板块行情接口
产出: ../data/sectors.json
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

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
SECTORS_JSON = DATA_DIR / "sectors.json"
CN_TZ = ZoneInfo("Asia/Shanghai")
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


DEFAULT_BOARD_MAPPINGS = {
    # 行业热力图
    "消费电子": {"source_code": "BK1037", "source_name": "消费电子"},
    "芯片产业": {"source_code": "BK1036", "source_name": "半导体"},
    "科创AI": {"source_code": "BK0800", "source_name": "人工智能"},
    "通信设备": {"source_code": "BK0448", "source_name": "通信设备"},
    "新能源车": {"source_code": "BK0900", "source_name": "新能源车"},
    "CS计算机": {"source_code": "BK0735", "source_name": "计算机设备"},
    "机器人": {"source_code": "BK1090", "source_name": "机器人概念"},
    "云计算": {"source_code": "BK0579", "source_name": "云计算"},
    "细分化工": {"source_code": "BK0512", "source_name": "化工原料"},
    "卫星产业": {"source_code": "BK0921", "source_name": "卫星互联网"},
    "红利质量": {"source_code": "BK1641", "source_name": "红利股"},
    "房地产": {"source_code": "BK0451", "source_name": "房地产开发"},
    "恒生科技": {"source_tencent": "hkHSTECH", "source_name": "恒生科技指数"},
    "保险": {"source_code": "BK0474", "source_name": "保险Ⅱ"},
    "CS食品饮": {"source_code": "BK1280", "source_name": "食品加工"},
    "中证银行": {"source_code": "BK0475", "source_name": "银行Ⅱ"},
    "中证白酒": {"source_code": "BK0896", "source_name": "白酒"},
    # 概念热力图
    "AI服务器": {"source_code": "BK1134", "source_name": "算力概念"},
    "CPO光通信": {"source_code": "BK1128", "source_name": "CPO概念"},
    "HBM存储": {"source_code": "BK1152", "source_name": "高带宽内存"},
    "先进封装": {"source_code": "BK1101", "source_name": "先进封装"},
    "液冷散热": {"source_code": "BK1138", "source_name": "液冷概念"},
    "低空经济": {"source_code": "BK1166", "source_name": "低空经济"},
    "卫星互联网": {"source_code": "BK0921", "source_name": "卫星互联网"},
    "固态电池": {"source_code": "BK0968", "source_name": "固态电池"},
    "核能": {"source_code": "BK0577", "source_name": "核能核电"},
}


def load_existing_sectors():
    if not SECTORS_JSON.exists():
        return {}
    try:
        with open(SECTORS_JSON, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception as e:
        print(f"  [WARN] existing sectors.json load failed: {e}")
        return {}


def is_present(value):
    return value is not None and value != "" and value != "-"


def to_float(value):
    if not is_present(value):
        return None
    try:
        return float(value)
    except Exception:
        return None


def scaled(value, decimals=2):
    value = to_float(value)
    if value is None:
        return None
    return round(value / (10 ** decimals), decimals)


def merge_present(base, updates):
    merged = dict(base or {})
    for key, value in updates.items():
        if is_present(value):
            merged[key] = value
    return merged


def now_cn():
    return datetime.now(CN_TZ)


def timestamp_cn():
    return now_cn().isoformat(timespec="seconds")


def index_items(items):
    by_code = {}
    by_name = {}
    for item in items:
        code = item.get("code")
        name = item.get("name")
        if code:
            by_code[code] = item
        if name:
            by_name[name] = item
    return by_code, by_name


def find_fetched_item(item, by_code, by_name):
    for key in (item.get("source_code"), item.get("code")):
        if key and key in by_code:
            return by_code[key]

    names = []
    if item.get("source_name"):
        names.append(item["source_name"])
    if item.get("name"):
        names.append(item["name"])
    aliases = item.get("aliases", [])
    if isinstance(aliases, list):
        names.extend(alias for alias in aliases if alias)

    for name in names:
        if name in by_name:
            return by_name[name]
    return {}


def apply_default_mapping(item):
    mapped = dict(item or {})
    default = DEFAULT_BOARD_MAPPINGS.get(mapped.get("name"))
    if not default:
        return mapped
    if default.get("source_code") and not mapped.get("source_code"):
        mapped["source_code"] = default["source_code"]
    if not mapped.get("source_name"):
        mapped["source_name"] = default["source_name"]
    if default.get("source_tencent") and not mapped.get("source_tencent"):
        mapped["source_tencent"] = default["source_tencent"]
    return mapped


def classify_group(change_pct, fallback=None):
    if not is_present(change_pct):
        return fallback
    try:
        change_pct = float(change_pct)
    except Exception:
        return fallback
    if change_pct >= 10:
        return "hot"
    if change_pct >= 8:
        return "warm"
    return "cool"


def parse_kline(row):
    parts = str(row).split(",")
    if len(parts) < 3:
        return None
    close = to_float(parts[2])
    if close is None:
        return None
    return {
        "date": parts[0],
        "open": to_float(parts[1]),
        "close": close,
        "high": to_float(parts[3]) if len(parts) > 3 else None,
        "low": to_float(parts[4]) if len(parts) > 4 else None,
        "volume": to_float(parts[5]) if len(parts) > 5 else None,
        "turnover": to_float(parts[6]) if len(parts) > 6 else None,
        "amplitude": to_float(parts[7]) if len(parts) > 7 else None,
    }


def fetch_tencent_period_return(symbol, lookback=22):
    url = (
        "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
        f"?param={symbol},day,,,{max(lookback + 12, 35)},qfq"
    )
    data = http_get(url, referer="https://gu.qq.com/", timeout=12)
    records = data.get("data", {}).get(symbol, {}).get("day", [])
    if len(records) < 2:
        return {}
    latest = records[-1]
    base = records[-min(lookback, len(records))]
    latest_close = to_float(latest[2] if len(latest) > 2 else None)
    base_close = to_float(base[2] if len(base) > 2 else None)
    if latest_close is None or not base_close:
        return {}
    change_pct = round((latest_close - base_close) / base_close * 100, 2)
    return {
        "price": latest_close,
        "change_pct": change_pct,
        "return_1m": change_pct,
        "as_of": latest[0],
        "source_tencent": symbol,
    }


def fetch_board_period_return(item, lookback=22):
    source_tencent = item.get("source_tencent")
    if source_tencent:
        try:
            return fetch_tencent_period_return(source_tencent, lookback=lookback)
        except Exception as e:
            print(f"  [WARN] {source_tencent}: tencent kline fetch failed: {e}")
            return {}
        finally:
            time.sleep(0.2)

    source_secid = item.get("source_secid")
    source_code = item.get("source_code")
    if not source_secid and source_code:
        source_secid = f"90.{source_code}"
    if not source_secid:
        return {}

    url = (
        "https://push2his.eastmoney.com/api/qt/stock/kline/get"
        f"?secid={source_secid}"
        "&klt=101&fqt=1"
        f"&lmt={max(lookback + 12, 35)}&end=20500101"
        "&fields1=f1,f2,f3,f4,f5,f6"
        "&fields2=f51,f52,f53,f54,f55,f56,f57,f58"
    )
    try:
        data = http_get(url, referer="https://quote.eastmoney.com/", timeout=8, retries=0)
        raw_klines = data.get("data", {}).get("klines", []) if data.get("data") else []
        klines = [parsed for parsed in (parse_kline(row) for row in raw_klines) if parsed]
        if len(klines) < 2:
            return {}
        latest = klines[-1]
        base = klines[-min(lookback, len(klines))]
        if not base.get("close"):
            return {}
        change_pct = round((latest["close"] - base["close"]) / base["close"] * 100, 2)
        return {
            "price": latest.get("close"),
            "change_pct": change_pct,
            "return_1m": change_pct,
            "as_of": latest.get("date"),
            "source_secid": source_secid,
        }
    except Exception as e:
        print(f"  [WARN] {source_secid}: kline fetch failed: {e}")
        return {}
    finally:
        time.sleep(0.2)


def update_existing_items(existing_items, fetched_items, limit=None, update_group=False):
    if not existing_items:
        return fetched_items[:limit] if limit else fetched_items, len(fetched_items), 0, []

    by_code, by_name = index_items(fetched_items)
    updated = []
    updated_count = 0
    mapped_count = 0
    unmapped = []
    for raw_item in existing_items:
        item = apply_default_mapping(raw_item)
        fetched = find_fetched_item(item, by_code, by_name)
        source_code = item.get("source_code") or fetched.get("code")
        source_name = item.get("source_name") or fetched.get("name")
        mapped_item = dict(item)
        if source_code:
            mapped_item["source_code"] = source_code
        if source_name:
            mapped_item["source_name"] = source_name

        if source_code or mapped_item.get("source_secid") or mapped_item.get("source_tencent"):
            mapped_count += 1
        else:
            unmapped.append(item.get("name", ""))

        period = fetch_board_period_return(mapped_item)
        if period:
            updated_count += 1

        merged = merge_present(item, {
            "source_code": source_code,
            "source_name": source_name,
            "daily_change_pct": fetched.get("change_pct"),
            "daily_change": fetched.get("change"),
            "volume": fetched.get("volume"),
            "turnover": fetched.get("turnover"),
            "turnover_rate": fetched.get("turnover_rate"),
            "price": period.get("price") or fetched.get("price"),
            "change_pct": period.get("change_pct"),
            "return_1m": period.get("return_1m"),
            "as_of": period.get("as_of"),
            "source_secid": period.get("source_secid"),
            "source_tencent": period.get("source_tencent") or mapped_item.get("source_tencent"),
        })
        if update_group and "group" in item:
            group = classify_group(merged.get("change_pct"), item.get("group"))
            if group:
                merged["group"] = group
        updated.append(merged)
    return updated, updated_count, mapped_count, unmapped


def http_get(url, referer=None, timeout=10, retries=2):
    req = urllib.request.Request(url)
    req.add_header("User-Agent", USER_AGENT)
    if referer:
        req.add_header("Referer", referer)
    ctx = ssl.create_default_context()
    last_error = None
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                return json.loads(resp.read().decode("utf-8", errors="replace"))
        except Exception as e:
            last_error = e
            if attempt < retries:
                time.sleep(0.8 * (attempt + 1))
    try:
        return curl_get(url, referer=referer, timeout=timeout)
    except Exception:
        raise last_error


def curl_get(url, referer=None, timeout=10):
    args = [
        "curl",
        "-sS",
        "-L",
        "--compressed",
        "--max-time",
        str(timeout),
        "-A",
        USER_AGENT,
    ]
    if referer:
        args.extend(["-e", referer])
    args.append(url)
    proc = subprocess.run(args, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"curl exit {proc.returncode}")
    return json.loads(proc.stdout)


def fetch_sectors(board_type="m:90+t:2", count=60):
    """
    获取东方财富行业板块涨跌数据。
    board_type: m:90+t2 = 行业板块, m:90+t1 = 概念板块
    返回: list of {name, code, change_pct, change, }
    """
    url = (
        f"https://push2.eastmoney.com/api/qt/clist/get"
        f"?pn=1&pz={count}&po=1&np=1&fid=f3&fs={board_type}"
        f"&fields=f2,f3,f4,f5,f6,f12,f14,f15,f16,f17,f18,f20,f104,f105,f128,f140,f136"
    )
    try:
        data = http_get(url, referer="https://quote.eastmoney.com/", timeout=10)
        result = data.get("data", {})
        records = result.get("diff", []) if result else []
        sectors = []
        for r in records:
            change_pct = r.get("f3", None)
            sectors.append({
                "code": r.get("f12", ""),
                "name": r.get("f14", ""),
                "price": scaled(r.get("f2"), 2),
                "change_pct": scaled(change_pct, 2),
                "change": scaled(r.get("f4"), 2),
                "volume": r.get("f5", None),
                "turnover": r.get("f6", None),
                "high": scaled(r.get("f15"), 2),
                "low": scaled(r.get("f16"), 2),
                "amplitude": scaled(r.get("f17"), 2),   # 振幅
                "turnover_rate": r.get("f20", None), # 换手率
            })
        return sectors
    except Exception as e:
        print(f"  [ERROR] sector fetch failed: {e}")
        return []


def main():
    print("=" * 60)
    print(f"行业板块数据采集 · {now_cn().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    run_started = timestamp_cn()
    existing = load_existing_sectors()

    # 行业板块
    print("\n--- 行业板块 ---")
    fetched_industries = fetch_sectors("m:90+t:2", 120)
    existing_industries = existing.get("industries") if isinstance(existing.get("industries"), list) else []
    industries, industry_updates, industry_mapped, unmapped_industries = update_existing_items(
        existing_industries,
        fetched_industries,
        update_group=True,
    )
    for s in industries:
        if s["change_pct"] is not None:
            direction = "+" if s["change_pct"] > 0 else ""
            print(f"  {s['name']:12s} {direction}{s['change_pct']:6.2f}%")
    print(f"  K线更新: {industry_updates}/{len(industries)} | 已映射: {industry_mapped}/{len(industries)}")

    # 概念板块 (取top涨跌幅)
    print("\n--- 概念板块 (前20涨幅) ---")
    fetched_concepts = fetch_sectors("m:90+t:3", 120)
    # 按涨跌幅排序
    concepts_sorted = sorted(
        [c for c in fetched_concepts if c["change_pct"] is not None],
        key=lambda x: x["change_pct"], reverse=True
    )
    existing_concepts = existing.get("concepts_top20") if isinstance(existing.get("concepts_top20"), list) else []
    concept_limit = len(existing_concepts) if existing_concepts else 20
    concepts_top, concept_updates, concept_mapped, unmapped_concepts = update_existing_items(
        existing_concepts,
        concepts_sorted,
        limit=concept_limit,
    )
    for c in concepts_top:
        if c.get("change_pct") is not None:
            direction = "+" if c["change_pct"] > 0 else ""
            print(f"  {c['name']:12s} {direction}{c['change_pct']:.2f}%")
    print(f"  K线更新: {concept_updates}/{len(concepts_top)} | 已映射: {concept_mapped}/{len(concepts_top)}")

    output = dict(existing)
    if industry_updates or concept_updates or (not existing_industries and fetched_industries):
        output["updated"] = run_started
    output["industries"] = industries
    output["concepts_top20"] = concepts_top
    industry_available = sum(1 for item in industries if item.get("return_1m") is not None)
    concept_available = sum(1 for item in concepts_top if item.get("return_1m") is not None)
    output["_fetch"] = dict(existing.get("_fetch", {}))
    output["_fetch"]["sectors"] = {
        "last_run_at": run_started,
        "source": "push2.eastmoney.com + push2his.eastmoney.com",
        "period": "近22个交易日",
        "industry_matches": industry_updates,
        "industry_total": len(industries),
        "industry_mapped": industry_mapped,
        "industry_available": industry_available,
        "unmapped_industries": unmapped_industries,
        "concept_matches": concept_updates,
        "concept_total": len(concepts_top),
        "concept_mapped": concept_mapped,
        "concept_available": concept_available,
        "unmapped_concepts": unmapped_concepts,
        "supports_manual_mapping": ["source_code", "source_name", "source_secid", "source_tencent", "aliases"],
    }

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(SECTORS_JSON, "w", encoding="utf-8") as fh:
        json.dump(output, fh, ensure_ascii=False, indent=2)
        fh.write("\n")

    print(f"\n{'=' * 60}")
    print(f"完成 → {SECTORS_JSON}")
    print(f"行业板块: {len(industries)} 个 | 概念板块: {len(concepts_top)} 个")
    print("=" * 60)


if __name__ == "__main__":
    main()
