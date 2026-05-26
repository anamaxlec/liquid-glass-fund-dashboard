#!/usr/bin/env python3
"""
市场宏观指标采集脚本
数据源: 东方财富 push2 API + datacenter API
产出: ../data/market.json
"""

import json
import ssl
import urllib.request
import urllib.error
from datetime import datetime, date, timedelta
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# ============================================================
# 指数映射 (东方财富 secid)
# ============================================================
INDICES = {
    "sh_comp":      {"secid": "1.000001", "name": "上证指数", "short": "上证"},
    "csi300":       {"secid": "1.000300", "name": "沪深300", "short": "沪深300"},
    "csi500":       {"secid": "1.000905", "name": "中证500", "short": "中证500"},
    "gem":          {"secid": "0.399006", "name": "创业板指", "short": "创业板指"},
    "star50":       {"secid": "1.000688", "name": "科创50", "short": "科创50"},
    "csi_all":      {"secid": "1.000985", "name": "中证全指", "short": "中证全指"},
    "hsi":          {"secid": "100.HSI", "name": "恒生指数", "short": "恒指"},
    "hstech":       {"secid": "100.HSTECH","name": "恒生科技", "short": "恒科"},
    "sp500":        {"secid": "100.SPX",  "name": "标普500", "short": "标普500"},
    "nasdaq":       {"secid": "100.NDX",  "name": "纳斯达克100", "short": "纳指100"},
}


def http_get(url, referer=None, timeout=10):
    req = urllib.request.Request(url)
    req.add_header("User-Agent",
                   "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
    if referer:
        req.add_header("Referer", referer)
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def fetch_index_quote(secid):
    """
    东方财富 push2 行情接口
    字段: f43=现价 f44=最高 f45=最低 f57=代码 f58=名称
          f162=PE(动态) f167=PE(TTM) f169=PB f170=总市值(亿)
          f50=涨跌额 f51=涨跌幅
    """
    url = (
        f"https://push2.eastmoney.com/api/qt/stock/get"
        f"?secid={secid}"
        f"&fields=f43,f44,f45,f50,f51,f57,f58,f162,f167,f169,f170"
    )
    try:
        data = http_get(url, referer="https://quote.eastmoney.com/", timeout=8)
        d = data.get("data", {})
        if not d:
            return {}
        return {
            "name": d.get("f58", ""),
            "price": d.get("f43", None),             # 指数点位
            "high": d.get("f44", None),
            "low": d.get("f45", None),
            "change": d.get("f50", None),            # 涨跌额
            "change_pct": d.get("f51", None),        # 涨跌幅 %
            "pe_ttm": d.get("f167", None),           # PE TTM
            "pe_dynamic": d.get("f162", None),       # PE 动态
            "pb": d.get("f169", None),               # PB
            "total_mv": d.get("f170", None),         # 总市值(亿)
        }
    except Exception as e:
        print(f"  [WARN] {secid}: quote fetch failed: {e}")
        return {}


def fetch_index_pe_history(secid, days=1250):
    """
    从东方财富 datacenter 获取指数历史 PE 数据，用于计算 PE 分位。
    约 5 年数据 = 1250 个交易日。
    """
    # 东方财富 datacenter 指数估值接口
    # 对于 A 股指数，使用 RPT_INDEX_MARKET
    index_code = secid.split(".")[-1]
    market_code = secid.split(".")[0]

    # A 股指数 PE 历史
    if market_code in ("1", "0"):
        url = (
            f"https://datacenter.eastmoney.com/api/data/v1/get"
            f"?reportName=RPT_INDEX_MARKET"
            f"&columns=TRADE_DATE,CLOSE_POINT,PE,PB,TOTAL_MV"
            f"&filter=(INDEX_CODE=%22{index_code}%22)"
            f"&pageSize={days}&sortColumns=TRADE_DATE&sortTypes=-1&source=WEB&client=WEB"
        )
        try:
            data = http_get(url, referer="https://data.eastmoney.com/", timeout=15)
            result = data.get("result", {})
            records = result.get("data", []) if result else []
            pe_list = []
            for r in records:
                pe = r.get("PE")
                if pe is not None and pe > 0:
                    pe_list.append(float(pe))
            return pe_list
        except Exception as e:
            print(f"  [WARN] {secid}: PE history fetch failed: {e}")
            return []
    return []


def calc_percentile(current_pe, pe_history):
    """计算当前 PE 在历史中的分位 (0-100)"""
    if not current_pe or not pe_history or current_pe <= 0:
        return None
    count_below = sum(1 for p in pe_history if p < current_pe)
    return round(count_below / len(pe_history) * 100, 2)


def fetch_macro():
    """宏观指标: 两融、成交等。部分数据可能需要手动补充。"""
    macro = {}

    # 两融余额 (从东方财富获取)
    try:
        url = (
            "https://datacenter.eastmoney.com/api/data/v1/get"
            "?reportName=RPT_MONTH_MARGINTRADE"
            "&columns=TRADE_DATE,MARGIN_BALANCE"
            "&pageSize=1&sortColumns=TRADE_DATE&sortTypes=-1&source=WEB&client=WEB"
        )
        data = http_get(url, referer="https://data.eastmoney.com/", timeout=10)
        result = data.get("result", {})
        records = result.get("data", []) if result else []
        if records:
            macro["margin_balance"] = float(records[0].get("MARGIN_BALANCE", 0)) / 1e8  # 转换为亿
    except Exception as e:
        print(f"  [WARN] margin balance fetch failed: {e}")

    return macro


def main():
    print("=" * 60)
    print(f"市场指标采集 · {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    indices_out = {}
    for key, idx in INDICES.items():
        print(f"\n{idx['name']} ({idx['secid']})")
        quote = fetch_index_quote(idx["secid"])
        print(f"  点位: {quote.get('price')} | PE(TTM): {quote.get('pe_ttm')} | "
              f"PB: {quote.get('pb')} | 涨跌幅: {quote.get('change_pct')}%")

        # 尝试获取 PE 分位
        if quote.get("pe_ttm"):
            pe_hist = fetch_index_pe_history(idx["secid"])
            pe_pct = calc_percentile(quote["pe_ttm"], pe_hist)
        else:
            pe_pct = None

        level = "normal"
        if pe_pct is not None:
            if pe_pct >= 85:
                level = "hot"
            elif pe_pct >= 60:
                level = "warm"
            elif pe_pct <= 15:
                level = "cold"

        indices_out[key] = {
            "name": idx["name"],
            "short": idx["short"],
            "price": quote.get("price"),
            "change_pct": quote.get("change_pct"),
            "pe_ttm": quote.get("pe_ttm"),
            "pb": quote.get("pb"),
            "pe_percentile": pe_pct,
            "level": level,
            "total_mv": quote.get("total_mv"),
        }

    # 宏观指标
    print("\n--- 宏观指标 ---")
    macro = fetch_macro()
    print(f"  两融余额: {macro.get('margin_balance', 'N/A')} 亿")

    output = {
        "updated": datetime.now().strftime("%Y-%m-%dT%H:%M:%S+08:00"),
        "indices": indices_out,
        "macro": macro,
    }

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    outpath = DATA_DIR / "market.json"
    with open(outpath, "w", encoding="utf-8") as fh:
        json.dump(output, fh, ensure_ascii=False, indent=2)

    print(f"\n{'=' * 60}")
    print(f"完成 → {outpath}")
    print("=" * 60)


if __name__ == "__main__":
    main()
