#!/usr/bin/env python3
"""
基金数据采集脚本
数据源: 天天基金 (fundgz.1234567.com.cn) + 东方财富 (fund.eastmoney.com)
产出: ../data/funds.json
"""

import json
import re
import ssl
import urllib.request
import urllib.error
from datetime import date, datetime, timedelta
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# ============================================================
# 基金池定义
# ============================================================
FUND_POOL = [
    # --- A股 - 现有 ---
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


def http_get(url, referer=None, timeout=10):
    """Simple HTTP GET with optional Referer. Returns response body as string."""
    req = urllib.request.Request(url)
    req.add_header("User-Agent",
                   "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
    if referer:
        req.add_header("Referer", referer)

    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        return resp.read().decode("utf-8", errors="replace")


def fetch_fund_realtime(code):
    """
    从天天基金获取实时估值数据。
    接口: https://fundgz.1234567.com.cn/js/{code}.js
    返回: dict with name, gz (估值), jzrq (净值日期), dwjz (单位净值), gztime
    """
    url = f"https://fundgz.1234567.com.cn/js/{code}.js"
    try:
        text = http_get(url, timeout=8)
        # JSONP format: jsonpgz({...});
        m = re.search(r"jsonpgz\((.+)\)", text)
        if not m:
            print(f"  [WARN] {code}: unexpected response format")
            return {}
        return json.loads(m.group(1))
    except Exception as e:
        print(f"  [WARN] {code}: realtime fetch failed: {e}")
        return {}


def fetch_fund_history(code):
    """
    从东方财富获取历史净值数据。
    接口: http://fund.eastmoney.com/pingzhongdata/{code}.js
    返回: list of {date: str, nav: float}
    """
    url = f"http://fund.eastmoney.com/pingzhongdata/{code}.js"
    try:
        text = http_get(url, timeout=10)
        # JS variable: var Data_netWorthTrend = [{...}];
        m = re.search(r"Data_netWorthTrend\s*=\s*(\[.+?\]);", text, re.DOTALL)
        if not m:
            print(f"  [WARN] {code}: no Data_netWorthTrend found")
            return []
        raw = json.loads(m.group(1))
        out = []
        for pt in raw:
            # pt = {"x": "2026-05-26", "y": 1.2345, "equityReturn": 0.0123}
            out.append({
                "date": pt.get("x", ""),
                "nav": float(pt.get("y", 0)),
            })
        return out
    except Exception as e:
        print(f"  [WARN] {code}: history fetch failed: {e}")
        return []


def calc_return(history, days):
    """Calculate return over `days` trading days. Returns pct or None."""
    if not history or len(history) < days:
        return None
    latest_nav = history[-1]["nav"]
    past_nav = history[-min(days, len(history))]["nav"]
    if past_nav == 0:
        return None
    return round((latest_nav - past_nav) / past_nav * 100, 2)


def fetch_fund_info(code):
    """
    聚合单只基金的实时 + 历史数据。
    """
    rt = fetch_fund_realtime(code)
    history = fetch_fund_history(code)

    info = {}
    info["name"] = rt.get("name", "")
    info["nav"] = float(rt.get("dwjz", 0)) or None
    info["nav_date"] = rt.get("jzrq", "")
    info["est_nav"] = float(rt.get("gsz", 0)) or None          # 盘中估算净值
    info["est_change_pct"] = float(rt.get("gszzl", 0)) or 0    # 盘中估算涨跌幅
    info["daily_change_pct"] = None

    # 从历史数据推算日涨跌和区间收益
    if history and info["nav"] and info["nav"] > 0:
        # 最近一个交易日涨跌
        if len(history) >= 2:
            info["daily_change_pct"] = round(
                (history[-1]["nav"] - history[-2]["nav"]) / history[-2]["nav"] * 100, 2
            )
        info["return_1m"] = calc_return(history, 22)
        info["return_3m"] = calc_return(history, 66)
        info["return_6m"] = calc_return(history, 132)
        info["return_1y"] = calc_return(history, 252)
    else:
        info["return_1m"] = None
        info["return_3m"] = None
        info["return_6m"] = None
        info["return_1y"] = None

    if not info["name"]:
        # 从历史数据回退读名字（pingzhongdata 里也有）
        info["name"] = _try_read_name_from_pz(code)

    return info


def _try_read_name_from_pz(code):
    """Read fund name from eastmoney pingzhongdata JS."""
    try:
        text = http_get(f"http://fund.eastmoney.com/pingzhongdata/{code}.js", timeout=8)
        m = re.search(r'fS_name\s*=\s*"(.+?)"', text)
        if m:
            return m.group(1)
    except Exception:
        pass
    return ""


def main():
    print("=" * 60)
    print(f"基金数据采集 · {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    funds = []
    for i, f in enumerate(FUND_POOL):
        code = f["code"]
        print(f"\n[{i + 1}/{len(FUND_POOL)}] {code} {f['name']}")

        info = fetch_fund_info(code)

        fund_entry = {
            "code": code,
            "name": info.get("name") or f["name"],
            "category": f["category"],
            "market": f["market"],
            "type": f["type"],
            "nav": info.get("nav"),
            "nav_date": info.get("nav_date") or str(date.today()),
            "est_nav": info.get("est_nav"),
            "daily_change_pct": info.get("daily_change_pct"),
            "est_change_pct": info.get("est_change_pct"),
            "return_1m": info.get("return_1m"),
            "return_3m": info.get("return_3m"),
            "return_6m": info.get("return_6m"),
            "return_1y": info.get("return_1y"),
            "weight": f["weight"],
            "strategy": f["strategy"],
            "role": f["role"],
        }
        funds.append(fund_entry)
        print(f"  净值: {info.get('nav')} | 日涨跌: {info.get('daily_change_pct')}% | "
              f"1月: {info.get('return_1m')}% | 3月: {info.get('return_3m')}%")

    output = {
        "updated": datetime.now().strftime("%Y-%m-%dT%H:%M:%S+08:00"),
        "funds": funds,
    }

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    outpath = DATA_DIR / "funds.json"
    with open(outpath, "w", encoding="utf-8") as fh:
        json.dump(output, fh, ensure_ascii=False, indent=2)

    # Summary
    success = sum(1 for f_ in funds if f_["nav"])
    print(f"\n{'=' * 60}")
    print(f"完成: {success}/{len(funds)} 只基金获取成功 → {outpath}")
    print("=" * 60)


if __name__ == "__main__":
    main()
