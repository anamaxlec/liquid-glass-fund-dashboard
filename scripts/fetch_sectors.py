#!/usr/bin/env python3
"""
行业板块数据采集脚本
数据源: 东方财富 push2 板块行情 + push2his K线 + 腾讯 K线
产出: ../data/sectors.json
  - industries: 行业板块（当日涨跌 + 近一月收益 + group 分类）
  - concepts_top20: 概念板块 Top20（当日涨跌）
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.common import (
    DATA_DIR, now_cn, timestamp_cn, is_present, to_float, scaled,
    merge_present, http_get_json,
)

SECTORS_JSON = DATA_DIR / "sectors.json"

# ============================================================
# 板块映射
# ============================================================
BOARD_MAPPINGS = {
    "消费电子":   {"source_code": "BK1037", "source_name": "消费电子"},
    "芯片产业":   {"source_code": "BK1036", "source_name": "半导体"},
    "科创AI":     {"source_code": "BK0800", "source_name": "人工智能"},
    "通信设备":   {"source_code": "BK0448", "source_name": "通信设备"},
    "新能源车":   {"source_code": "BK0900", "source_name": "新能源车"},
    "CS计算机":   {"source_code": "BK0735", "source_name": "计算机设备"},
    "机器人":     {"source_code": "BK1090", "source_name": "机器人概念"},
    "云计算":     {"source_code": "BK0579", "source_name": "云计算"},
    "细分化工":   {"source_code": "BK0512", "source_name": "化工原料"},
    "卫星产业":   {"source_code": "BK0921", "source_name": "卫星互联网"},
    "红利质量":   {"source_code": "BK1641", "source_name": "红利股"},
    "房地产":     {"source_code": "BK0451", "source_name": "房地产开发"},
    "恒生科技":   {"source_tencent": "hkHSTECH", "source_name": "恒生科技指数"},
    "保险":       {"source_code": "BK0474", "source_name": "保险Ⅱ"},
    "CS食品饮":   {"source_code": "BK1280", "source_name": "食品加工"},
    "中证银行":   {"source_code": "BK0475", "source_name": "银行Ⅱ"},
    "中证白酒":   {"source_code": "BK0896", "source_name": "白酒"},
    # 概念板块
    "AI服务器":   {"source_code": "BK1134", "source_name": "算力概念"},
    "CPO光通信":  {"source_code": "BK1128", "source_name": "CPO概念"},
    "HBM存储":    {"source_code": "BK1152", "source_name": "高带宽内存"},
    "先进封装":   {"source_code": "BK1101", "source_name": "先进封装"},
    "液冷散热":   {"source_code": "BK1138", "source_name": "液冷概念"},
    "低空经济":   {"source_code": "BK1166", "source_name": "低空经济"},
    "固态电池":   {"source_code": "BK0968", "source_name": "固态电池"},
    "核能":       {"source_code": "BK0577", "source_name": "核能核电"},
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


def classify_group(change_pct, fallback=None):
    if not is_present(change_pct):
        return fallback
    try:
        change_pct = float(change_pct)
    except (TypeError, ValueError):
        return fallback
    if change_pct >= 10:
        return "hot"
    if change_pct >= 8:
        return "warm"
    return "cool"


# ============================================================
# push2 实时板块行情
# ============================================================

def fetch_sectors(board_type="m:90+t:2", count=120):
    """东方财富 push2 板块实时行情。"""
    url = (
        f"https://push2.eastmoney.com/api/qt/clist/get"
        f"?pn=1&pz={count}&po=1&np=1&fid=f3&fs={board_type}"
        f"&fields=f2,f3,f4,f12,f14"
    )
    try:
        data = http_get_json(url, referer="https://quote.eastmoney.com/", timeout=10)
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
            })
        return sectors
    except Exception as e:
        print(f"  [ERROR] sector fetch failed: {e}")
        return []


# ============================================================
# K 线 — 近一月收益（并发，无 sleep）
# ============================================================

def parse_kline(row):
    """解析东方财富 push2his K 线单行数据。"""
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
    }


def _fetch_one_kline(item, lookback=22):
    """
    拉单个板块的近一月 K 线，返回 update dict 或 None。
    优先 source_tencent（腾讯），回退 source_code（东方财富）。
    """
    # ── 腾讯 K 线 ──
    tencent_sym = item.get("source_tencent")
    if tencent_sym:
        url = (
            f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
            f"?param={tencent_sym},day,,,{max(lookback + 12, 35)},qfq"
        )
        try:
            data = http_get_json(url, referer="https://gu.qq.com/", timeout=12)
            records = data.get("data", {}).get(tencent_sym, {}).get("day", [])
            if len(records) >= 2:
                latest_close = to_float(records[-1][2] if len(records[-1]) > 2 else None)
                base_close = to_float(records[-min(lookback, len(records))][2] if len(records[-min(lookback, len(records))]) > 2 else None)
                if latest_close is not None and base_close:
                    return {
                        "price": latest_close,
                        "return_1m": round((latest_close - base_close) / base_close * 100, 2),
                        "as_of": records[-1][0],
                    }
        except Exception as e:
            print(f"  [WARN] {tencent_sym}: tencent kline failed: {e}")

    # ── 东方财富 K 线 ──
    source_code = item.get("source_code")
    if not source_code:
        return None
    secid = item.get("source_secid") or f"90.{source_code}"
    url = (
        f"https://push2his.eastmoney.com/api/qt/stock/kline/get"
        f"?secid={secid}&klt=101&fqt=1"
        f"&lmt={max(lookback + 12, 35)}&end=20500101"
        f"&fields1=f1,f2,f3,f4,f5,f6"
        f"&fields2=f51,f52,f53,f54,f55,f56,f57,f58"
    )
    try:
        data = http_get_json(url, referer="https://quote.eastmoney.com/", timeout=10, retries=1)
        raw_klines = data.get("data", {}).get("klines", []) if data.get("data") else []
        klines = [p for p in (parse_kline(r) for r in raw_klines) if p]
        if len(klines) >= 2:
            latest = klines[-1]
            base = klines[-min(lookback, len(klines))]
            if base.get("close"):
                return {
                    "price": latest.get("close"),
                    "return_1m": round((latest["close"] - base["close"]) / base["close"] * 100, 2),
                    "as_of": latest.get("date"),
                    "source_secid": secid,
                }
    except Exception as e:
        print(f"  [WARN] {secid}: kline fetch failed: {e}")

    return None


def fetch_klines_concurrent(industries, max_workers=4):
    """并发拉取所有有映射的板块 K 线。"""
    tasks = []
    for item in industries:
        source_code = item.get("source_code")
        source_tencent = item.get("source_tencent")
        if source_code or source_tencent:
            tasks.append(item)

    if not tasks:
        return

    print(f"  并发拉取 K 线: {len(tasks)} 个板块 ({max_workers} 线程)...")
    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        futures = {ex.submit(_fetch_one_kline, item): item for item in tasks}
        for fut in as_completed(futures):
            item = futures[fut]
            try:
                result = fut.result()
                if result:
                    for k, v in result.items():
                        if is_present(v) and k not in ("source_secid",):
                            item[k] = v
                    if "source_secid" in result:
                        item["source_secid"] = result["source_secid"]
            except Exception as e:
                print(f"  [WARN] {item.get('name')}: kline task failed: {e}")


# ============================================================
# 合并逻辑
# ============================================================

def merge_with_existing(existing_items, fetched_items):
    """用 push2 实时数据更新已有板块列表。"""
    by_code = {item["code"]: item for item in fetched_items if item.get("code")}
    by_name = {item["name"]: item for item in fetched_items if item.get("name")}

    if not existing_items:
        result = []
        for item in fetched_items:
            mapping = BOARD_MAPPINGS.get(item.get("name", ""))
            if mapping:
                item["source_code"] = mapping.get("source_code", item.get("source_code"))
                item["source_name"] = mapping.get("source_name", item.get("source_name"))
                if mapping.get("source_tencent"):
                    item["source_tencent"] = mapping["source_tencent"]
            item["group"] = classify_group(item.get("change_pct"))
            result.append(item)
        return result, len(result), len(result), []

    updated = []
    mapped_count = 0
    unmapped = []

    for existing in existing_items:
        name = existing.get("name", "")
        mapping = BOARD_MAPPINGS.get(name, {})

        source_code = existing.get("source_code") or mapping.get("source_code")
        source_name = existing.get("source_name") or mapping.get("source_name")
        source_tencent = existing.get("source_tencent") or mapping.get("source_tencent")

        fetched = None
        for key in (source_code, existing.get("code")):
            if key and key in by_code:
                fetched = by_code[key]
                break
        if not fetched:
            for key in (source_name, name):
                if key and key in by_name:
                    fetched = by_name[key]
                    break

        if source_code or source_tencent:
            mapped_count += 1
        else:
            unmapped.append(name)

        merged = merge_present(existing, {
            "source_code": source_code,
            "source_name": source_name,
            "source_tencent": source_tencent,
            "code": existing.get("code") or (fetched.get("code") if fetched else None),
            "name": name or (fetched.get("name") if fetched else None),
            "price": fetched.get("price") if fetched else None,
            "change_pct": fetched.get("change_pct") if fetched else None,
            "change": fetched.get("change") if fetched else None,
        })
        merged["group"] = classify_group(merged.get("change_pct"), existing.get("group"))
        updated.append(merged)

    return updated, len([i for i in updated if i.get("change_pct") is not None]), mapped_count, unmapped


# ============================================================
# 主流程
# ============================================================

def main():
    print("=" * 60)
    print(f"行业板块数据采集 · {now_cn().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    run_started = timestamp_cn()
    existing = load_existing_sectors()

    # ── 1. 行业板块实时行情 ──
    print("\n--- 行业板块 ---")
    fetched_industries = fetch_sectors("m:90+t:2", 120)
    existing_industries = existing.get("industries") if isinstance(existing.get("industries"), list) else []
    industries, n_updated, n_mapped, unmapped = merge_with_existing(existing_industries, fetched_industries)

    # ── 2. 并发拉行业板块 K 线（近一月收益）──
    fetch_klines_concurrent(industries)

    for item in industries:
        if item.get("change_pct") is not None:
            direction = "+" if item["change_pct"] > 0 else ""
            ret_1m = f" 1M={item['return_1m']:+.1f}%" if item.get("return_1m") is not None else ""
            print(f"  {item['name']:12s} {direction}{item['change_pct']:6.2f}%  [{item.get('group', '-')}]{ret_1m}")
    print(f"  更新: {n_updated}/{len(industries)} | 已映射: {n_mapped}/{len(industries)}")
    if unmapped:
        print(f"  未映射: {unmapped}")

    # ── 3. 概念板块 Top20（仅实时涨跌，不拉 K 线）──
    print("\n--- 概念板块 Top20 ---")
    fetched_concepts = fetch_sectors("m:90+t:3", 120)
    concepts_sorted = sorted(
        [c for c in fetched_concepts if c.get("change_pct") is not None],
        key=lambda x: x["change_pct"], reverse=True
    )
    existing_concepts = existing.get("concepts_top20") if isinstance(existing.get("concepts_top20"), list) else []
    concept_limit = max(len(existing_concepts), 20)
    concepts_top = []
    for concept in concepts_sorted[:concept_limit]:
        mapping = BOARD_MAPPINGS.get(concept.get("name", ""))
        entry = dict(concept)
        if mapping:
            entry["source_code"] = mapping.get("source_code", entry.get("source_code"))
            entry["source_name"] = mapping.get("source_name", entry.get("source_name"))
        entry["group"] = classify_group(entry.get("change_pct"))
        concepts_top.append(entry)

    for c in concepts_top[:10]:
        if c.get("change_pct") is not None:
            direction = "+" if c["change_pct"] > 0 else ""
            print(f"  {c['name']:12s} {direction}{c['change_pct']:.2f}%  [{c.get('group', '-')}]")

    # ── 4. 写出 ──
    output = dict(existing)
    if n_updated or not existing_industries:
        output["updated"] = run_started
    output["industries"] = industries
    output["concepts_top20"] = concepts_top

    kline_count = sum(1 for item in industries if item.get("return_1m") is not None)
    output["_fetch"] = dict(existing.get("_fetch", {}))
    output["_fetch"]["sectors"] = {
        "last_run_at": run_started,
        "source": "push2.eastmoney.com + push2his.eastmoney.com + web.ifzq.gtimg.cn",
        "industry_total": len(industries),
        "industry_updated": n_updated,
        "industry_mapped": n_mapped,
        "industry_kline": kline_count,
        "concept_total": len(concepts_top),
        "unmapped": unmapped,
    }

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(SECTORS_JSON, "w", encoding="utf-8") as fh:
        json.dump(output, fh, ensure_ascii=False, indent=2)
        fh.write("\n")

    print(f"\n{'=' * 60}")
    print(f"完成 → {SECTORS_JSON}")
    print(f"行业板块: {len(industries)} 个 (K线 {kline_count}) | 概念板块 Top{concept_limit}: {len(concepts_top)} 个")
    print("=" * 60)


if __name__ == "__main__":
    main()
