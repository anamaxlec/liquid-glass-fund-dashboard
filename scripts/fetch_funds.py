#!/usr/bin/env python3
"""
基金数据采集脚本
数据源: 天天基金 (fundgz.1234567.com.cn) + 东方财富 (fund.eastmoney.com)
产出: ../data/funds.json
"""

import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.common import (
    DATA_DIR, CN_TZ, now_cn, timestamp_cn,
    is_present, to_float, merge_present, http_get,
)

FUNDS_JSON = DATA_DIR / "funds.json"

# ============================================================
# 基金池定义
# ============================================================
FUND_POOL = [
    # --- A股 ---
    {"code": "012733", "name": "易方达中证人工智能主题ETF联接A", "category": "ai_tech", "market": "a_share", "type": "指数联接", "weight": 12, "strategy": "定投 · 回调加仓", "role": "进攻"},
    {"code": "008887", "name": "华夏国证半导体芯片ETF联接A",   "category": "semiconductor", "market": "a_share", "type": "指数联接", "weight": 12, "strategy": "定投 · 回调加仓", "role": "进攻"},
    {"code": "159142","name": "景顺科创创业人工智能ETF联接",     "category": "ai_semiconductor", "market": "a_share", "type": "ETF联接", "weight": 8,  "strategy": "高弹性 · 分批", "role": "进攻"},
    {"code": "012364","name": "广发中证光伏产业ETF联接A",      "category": "energy_storage", "market": "a_share", "type": "指数联接", "weight": 8,  "strategy": "定投 · 低位布局", "role": "进攻"},
    {"code": "005834","name": "工银红利优享混合C",              "category": "dividend", "market": "a_share", "type": "主动混合", "weight": 12, "strategy": "底仓 · 长期持有", "role": "防守"},
    {"code": "007466","name": "华泰柏瑞红利低波ETF联接A",      "category": "dividend_lowvol", "market": "a_share", "type": "指数联接", "weight": 8,  "strategy": "底仓 · 长期持有", "role": "防守"},
    {"code": "013360","name": "华夏磐泰混合C",                  "category": "balanced", "market": "a_share", "type": "偏债混合", "weight": 8,  "strategy": "稳健 · 长期", "role": "防守"},
    {"code": "017314","name": "国泰利享安益短债债券A",         "category": "short_bond", "market": "a_share", "type": "短债", "weight": 10,   "strategy": "流动性储备", "role": "现金"},
    # --- 港股 ---
    {"code": "013402","name": "华夏恒生科技ETF联接A",           "category": "hstech", "market": "hk", "type": "QDII-指数", "weight": 10, "strategy": "定投 · 港股进攻", "role": "进攻"},
    {"code": "009051","name": "易方达中证红利ETF联接A",         "category": "hk_dividend", "market": "hk", "type": "指数联接", "weight": 5,  "strategy": "底仓 · 港股红利", "role": "防守"},
    # --- 美股/全球 ---
    {"code": "050025","name": "博时标普500ETF联接A",             "category": "sp500", "market": "us", "type": "QDII-指数", "weight": 10, "strategy": "底仓 · 全球配置", "role": "防守"},
    {"code": "270042","name": "广发纳斯达克100ETF联接A",        "category": "nasdaq", "market": "us", "type": "QDII-指数", "weight": 5,  "strategy": "进攻 · 全球科技", "role": "进攻"},
    # --- 黄金 ---
    {"code": "000216","name": "华安黄金易ETF联接A",             "category": "gold", "market": "commodity", "type": "商品", "weight": 5,      "strategy": "对冲 · 避险", "role": "对冲"},
    # --- 海外债 ---
    {"code": "002400","name": "南方亚洲美元债A",                "category": "overseas_bond", "market": "overseas", "type": "QDII-债券", "weight": 5, "strategy": "防守 · 海外固收", "role": "防守"},
]


# ============================================================
# 数据加载
# ============================================================

def load_existing_funds():
    if not FUNDS_JSON.exists():
        return {}
    try:
        with open(FUNDS_JSON, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception as e:
        print(f"  [WARN] existing funds.json load failed: {e}")
        return {}


def load_fund_pool():
    existing = load_existing_funds()
    funds = existing.get("funds")
    if isinstance(funds, list) and funds:
        return funds, existing
    return FUND_POOL, existing


# ============================================================
# 数据抓取
# ============================================================

def fetch_fund_realtime(code):
    """天天基金实时估值 (JSONP 接口)。"""
    url = f"https://fundgz.1234567.com.cn/js/{code}.js"
    try:
        text = http_get(url, timeout=8)
        m = re.search(r"jsonpgz\((.+)\)", text)
        if not m:
            print(f"  [WARN] {code}: unexpected response format")
            return {}
        return json.loads(m.group(1))
    except Exception as e:
        print(f"  [WARN] {code}: realtime fetch failed: {e}")
        return {}


def format_history_date(value):
    if not is_present(value):
        return ""
    if isinstance(value, (int, float)):
        from datetime import datetime
        return datetime.fromtimestamp(value / 1000, CN_TZ).date().isoformat()
    return str(value)


def fetch_fund_history(code):
    """
    东方财富基金历史净值 + 基金名称（一次 HTTP 同时解析）。
    返回: (history: list, name: str or None)
    """
    url = f"http://fund.eastmoney.com/pingzhongdata/{code}.js"
    try:
        text = http_get(url, timeout=10)
    except Exception as e:
        print(f"  [WARN] {code}: history fetch failed: {e}")
        return [], None

    # 解析净值走势
    history = []
    m = re.search(r"Data_netWorthTrend\s*=\s*(\[.+?\]);", text, re.DOTALL)
    if m:
        try:
            raw = json.loads(m.group(1))
            for pt in raw:
                history.append({
                    "date": format_history_date(pt.get("x", "")),
                    "nav": float(pt.get("y", 0)),
                })
        except Exception as e:
            print(f"  [WARN] {code}: Data_netWorthTrend parse failed: {e}")

    # 同时解析基金名称（fS_name）——省去额外 HTTP 请求
    name = None
    m2 = re.search(r'fS_name\s*=\s*"(.+?)"', text)
    if m2:
        name = m2.group(1)

    return history, name


def calc_return(history, days):
    """计算近 N 个交易日收益率 (pct)。"""
    if not history or len(history) < days:
        return None
    latest_nav = history[-1]["nav"]
    past_nav = history[-min(days, len(history))]["nav"]
    if past_nav == 0:
        return None
    return round((latest_nav - past_nav) / past_nav * 100, 2)


def fetch_fund_info(fund_def):
    """聚合单只基金的实时 + 历史数据。线程安全（无共享状态）。"""
    code = fund_def["code"]
    rt = fetch_fund_realtime(code)
    history, history_name = fetch_fund_history(code)

    info = {
        "code": code,
        "name": rt.get("name") or history_name or fund_def.get("name", ""),
        "nav": to_float(rt.get("dwjz")),
        "nav_date": rt.get("jzrq", ""),
        "est_nav": to_float(rt.get("gsz")),
        "est_change_pct": to_float(rt.get("gszzl")),
        "daily_change_pct": None,
        "return_1m": None,
        "return_3m": None,
        "return_6m": None,
        "return_1y": None,
    }

    # 历史净值兜底
    if history:
        latest = history[-1]
        if not info["nav"] and latest.get("nav"):
            info["nav"] = latest["nav"]
        if not info["nav_date"] and latest.get("date"):
            info["nav_date"] = latest["date"]

    # 区间收益
    if history and info["nav"] and info["nav"] > 0:
        if len(history) >= 2:
            info["daily_change_pct"] = round(
                (history[-1]["nav"] - history[-2]["nav"]) / history[-2]["nav"] * 100, 2
            )
        info["return_1m"] = calc_return(history, 22)
        info["return_3m"] = calc_return(history, 66)
        info["return_6m"] = calc_return(history, 132)
        info["return_1y"] = calc_return(history, 252)

    return fund_def, info


# ============================================================
# 组合计算
# ============================================================

def add_weight(bucket, key, weight):
    if not key:
        key = "未分类"
    bucket[key] = round(bucket.get(key, 0) + weight, 2)


def weighted_return(funds, field):
    weighted = 0
    covered_weight = 0
    for fund in funds:
        weight = to_float(fund.get("weight")) or 0
        value = to_float(fund.get(field))
        if weight <= 0 or value is None:
            continue
        covered_weight += weight
        weighted += weight * value
    if covered_weight <= 0:
        return None, 0
    return round(weighted / covered_weight, 2), round(covered_weight, 2)


def return_leader(funds, field, reverse=True):
    ranked = [f for f in funds if to_float(f.get(field)) is not None]
    if not ranked:
        return None
    fund = sorted(ranked, key=lambda item: to_float(item.get(field)), reverse=reverse)[0]
    return {"code": fund.get("code"), "name": fund.get("name"), "value": to_float(fund.get(field))}


def build_portfolio(funds, updated_at):
    role_weights = {}
    market_weights = {}
    total_weight = 0
    for fund in funds:
        weight = to_float(fund.get("weight")) or 0
        total_weight += weight
        add_weight(role_weights, fund.get("role"), weight)
        market_key = "cash" if fund.get("role") == "现金" else fund.get("market")
        add_weight(market_weights, market_key, weight)

    portfolio = {
        "updated": updated_at,
        "total_weight": round(total_weight, 2),
        "role_weights": role_weights,
        "market_weights": market_weights,
    }
    for field in ("return_1m", "return_3m", "return_6m", "return_1y"):
        value, coverage = weighted_return(funds, field)
        suffix = field.replace("return_", "")
        portfolio[f"weighted_return_{suffix}"] = value
        portfolio[f"coverage_weight_{suffix}"] = coverage

    portfolio["best_1m"] = return_leader(funds, "return_1m", reverse=True)
    portfolio["worst_1m"] = return_leader(funds, "return_1m", reverse=False)
    return portfolio


# ============================================================
# 主流程
# ============================================================

def main():
    print("=" * 60)
    print(f"基金数据采集 · {now_cn().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    run_started = timestamp_cn()
    pool, existing = load_fund_pool()

    # ── 并发拉取 14 只基金 ──
    funds = []
    fetched_nav_count = 0
    fetched_codes = []
    preserved_codes = []

    with ThreadPoolExecutor(max_workers=8) as ex:
        futures = {ex.submit(fetch_fund_info, fund_def): fund_def for fund_def in pool}
        for fut in as_completed(futures):
            fund_def, info = fut.result()
            code = fund_def["code"]

            if info.get("nav"):
                fetched_nav_count += 1
                fetched_codes.append(code)
            else:
                preserved_codes.append(code)

            updates = {
                "code": code,
                "name": fund_def.get("name") or info.get("name"),
                "nav": info.get("nav"),
                "nav_date": info.get("nav_date"),
                "daily_change_pct": info.get("daily_change_pct"),
                "return_1m": info.get("return_1m"),
                "return_3m": info.get("return_3m"),
                "return_6m": info.get("return_6m"),
                "return_1y": info.get("return_1y"),
            }
            if "est_nav" in fund_def:
                updates["est_nav"] = info.get("est_nav")
            if "est_change_pct" in fund_def:
                updates["est_change_pct"] = info.get("est_change_pct")

            fund_entry = merge_present(fund_def, updates)
            funds.append(fund_entry)

    # 按原序排列
    code_order = {f["code"]: i for i, f in enumerate(pool)}
    funds.sort(key=lambda f: code_order.get(f["code"], 999))

    # 打印结果
    for f in funds:
        print(f"  {f['code']} {f['name']:20s}  "
              f"净值={f.get('nav')}  日={f.get('daily_change_pct')}%  "
              f"1月={f.get('return_1m')}%  3月={f.get('return_3m')}%  6月={f.get('return_6m')}%")

    # ── 写出 ──
    output = dict(existing)
    if fetched_nav_count:
        output["updated"] = run_started
    output["funds"] = funds
    output["portfolio"] = build_portfolio(funds, run_started)
    output["_fetch"] = dict(existing.get("_fetch", {}))
    output["_fetch"]["funds"] = {
        "last_run_at": run_started,
        "source": "fundgz.1234567.com.cn + fund.eastmoney.com",
        "fetched_count": fetched_nav_count,
        "preserved_count": len(preserved_codes),
        "total_count": len(funds),
        "fetched_codes": fetched_codes,
        "preserved_codes": preserved_codes,
    }

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(FUNDS_JSON, "w", encoding="utf-8") as fh:
        json.dump(output, fh, ensure_ascii=False, indent=2)
        fh.write("\n")

    preserved_nav_count = sum(1 for f_ in funds if f_.get("nav")) - fetched_nav_count
    print(f"\n{'=' * 60}")
    print(f"完成: 本次抓到 {fetched_nav_count}/{len(funds)} 只基金净值，保留旧净值 {preserved_nav_count} 只 → {FUNDS_JSON}")
    print("=" * 60)


if __name__ == "__main__":
    main()
