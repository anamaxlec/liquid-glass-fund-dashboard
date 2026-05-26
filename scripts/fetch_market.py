#!/usr/bin/env python3
"""
市场宏观指标采集脚本
数据源: 东方财富 push2 API + datacenter API
产出: ../data/market.json
"""

import json
import ssl
import time
import urllib.request
import urllib.error
from datetime import datetime, date, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
MARKET_JSON = DATA_DIR / "market.json"
CN_TZ = ZoneInfo("Asia/Shanghai")


def load_existing_market():
    if not MARKET_JSON.exists():
        return {}
    try:
        with open(MARKET_JSON, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception as e:
        print(f"  [WARN] existing market.json load failed: {e}")
        return {}


def is_present(value):
    return value is not None and value != "" and value != "-"


def scaled(value, decimals=2):
    """东方财富 push2 多数字段按 f59 小数位缩放。"""
    if not is_present(value):
        return None
    try:
        return round(float(value) / (10 ** int(decimals)), int(decimals))
    except Exception:
        return None


def positive_or_none(value):
    if not is_present(value):
        return None
    try:
        value = float(value)
    except Exception:
        return None
    return value if value > 0 else None


def merge_present(base, updates):
    merged = dict(base or {})
    for key, value in updates.items():
        if is_present(value):
            merged[key] = value
    return merged


def to_float(value):
    if not is_present(value):
        return None
    try:
        return float(value)
    except Exception:
        return None


def format_number(value, decimals=1):
    value = to_float(value)
    if value is None:
        return "--"
    text = f"{value:.{decimals}f}"
    if "." in text:
        return text.rstrip("0").rstrip(".")
    return text


def format_pct(value, decimals=1):
    value = to_float(value)
    if value is None:
        return "--"
    sign = "+" if value > 0 else ""
    return f"{sign}{format_number(value, decimals)}%"


def normalise_margin_trillion(value):
    value = to_float(value)
    if value is None:
        return None
    # 历史静态数据用“万亿”，东方财富接口返回“亿”，两种都兼容。
    if value >= 1000:
        return value / 10000
    return value


def now_cn():
    return datetime.now(CN_TZ)


def timestamp_cn():
    return now_cn().isoformat(timespec="seconds")

# ============================================================
# 指数映射 (东方财富 secid)
# ============================================================
INDICES = {
    "sh_comp":      {"secid": "1.000001", "tencent": "sh000001", "name": "上证指数", "short": "上证"},
    "csi300":       {"secid": "1.000300", "tencent": "sh000300", "name": "沪深300", "short": "沪深300"},
    "csi500":       {"secid": "1.000905", "tencent": "sh000905", "name": "中证500", "short": "中证500"},
    "gem":          {"secid": "0.399006", "tencent": "sz399006", "name": "创业板指", "short": "创业板指"},
    "star50":       {"secid": "1.000688", "tencent": "sh000688", "name": "科创50", "short": "科创50"},
    "csi_all":      {"secid": "1.000985", "tencent": "sh000985", "name": "中证全指", "short": "中证全指"},
    "hsi":          {"secid": "100.HSI", "tencent": "hkHSI", "name": "恒生指数", "short": "恒指"},
    "hstech":       {"secid": "100.HSTECH", "tencent": "hkHSTECH", "name": "恒生科技", "short": "恒科"},
    "sp500":        {"secid": "100.SPX", "tencent": "usINX", "name": "标普500", "short": "标普500"},
    "nasdaq":       {"secid": "100.NDX", "tencent": "usNDX", "name": "纳斯达克100", "short": "纳指100"},
}


def http_get(url, referer=None, timeout=10, retries=2):
    req = urllib.request.Request(url)
    req.add_header("User-Agent",
                   "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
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
    raise last_error


def text_get(url, referer=None, timeout=10, retries=2, encoding="gbk"):
    req = urllib.request.Request(url)
    req.add_header("User-Agent",
                   "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
    if referer:
        req.add_header("Referer", referer)
    last_error = None
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode(encoding, errors="replace")
        except Exception as e:
            last_error = e
            if attempt < retries:
                time.sleep(0.8 * (attempt + 1))
    raise last_error


def parse_float(value):
    if not is_present(value):
        return None
    try:
        parsed = float(value)
    except Exception:
        return None
    return parsed if parsed != 0 else 0


def parse_tencent_quote(raw):
    parts = raw.strip().strip('"').split("~")
    if len(parts) < 35:
        return {}

    out = {
        "name": parts[1],
        "price": parse_float(parts[3]),
        "change": parse_float(parts[31]) if len(parts) > 31 else None,
        "change_pct": parse_float(parts[32]) if len(parts) > 32 else None,
        "high": parse_float(parts[33]) if len(parts) > 33 else None,
        "low": parse_float(parts[34]) if len(parts) > 34 else None,
    }
    if parts[0] in ("1", "51") and len(parts) > 39:
        out["pe_ttm"] = positive_or_none(parts[39])
    out["source"] = "tencent"
    return out


def fetch_tencent_quotes():
    symbol_to_key = {
        idx["tencent"]: key
        for key, idx in INDICES.items()
        if idx.get("tencent")
    }
    url = "https://qt.gtimg.cn/q=" + ",".join(symbol_to_key.keys())
    try:
        text = text_get(url, referer="https://gu.qq.com/", timeout=10)
    except Exception as e:
        print(f"  [WARN] tencent batch quote fetch failed: {e}")
        return {}

    quotes = {}
    for line in text.splitlines():
        if "=" not in line:
            continue
        var_name, raw = line.split("=", 1)
        symbol = var_name.replace("v_", "").strip()
        key = symbol_to_key.get(symbol)
        if not key:
            continue
        quote = parse_tencent_quote(raw.rstrip(";"))
        if quote:
            quotes[key] = quote
    return quotes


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
        f"&fields=f43,f44,f45,f57,f58,f59,f60,f162,f167,f169,f170"
    )
    try:
        data = http_get(url, referer="https://quote.eastmoney.com/", timeout=8)
        d = data.get("data", {})
        if not d:
            return {}
        decimals = d.get("f59", 2)
        return {
            "name": d.get("f58", ""),
            "price": scaled(d.get("f43"), decimals),      # 指数点位
            "high": scaled(d.get("f44"), decimals),
            "low": scaled(d.get("f45"), decimals),
            "change": scaled(d.get("f169"), decimals),    # 涨跌额
            "change_pct": scaled(d.get("f170"), 2),       # 涨跌幅 %
            "pe_ttm": positive_or_none(d.get("f167")),    # PE TTM；无值时东方财富常返回 0
            "pe_dynamic": positive_or_none(d.get("f162")),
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


def percentile_signal(label, percentile):
    percentile = to_float(percentile)
    if percentile is None:
        return None
    if percentile >= 85:
        level, desc = "bad", "极高"
    elif percentile >= 60:
        level, desc = "warn", "偏高"
    elif percentile <= 20:
        level, desc = "good", "低位"
    else:
        level, desc = "good", "中性"
    return {
        "label": label,
        "value": f"{format_number(percentile, 1)}% {desc}",
        "level": level,
    }


def generate_signals(market):
    indices = market.get("indices", {}) if isinstance(market.get("indices"), dict) else {}
    macro = market.get("macro", {}) if isinstance(market.get("macro"), dict) else {}
    us = market.get("us_macro", {}) if isinstance(market.get("us_macro"), dict) else {}
    signals = []

    candidates = [
        percentile_signal("A股估值分位", indices.get("csi_all", {}).get("pe_percentile")),
        percentile_signal("沪深300估值分位", indices.get("csi300", {}).get("pe_percentile")),
        percentile_signal("标普500 PE分位", us.get("sp500_pe_percentile") or indices.get("sp500", {}).get("pe_percentile")),
    ]
    signals.extend(item for item in candidates if item)

    margin = normalise_margin_trillion(macro.get("margin_balance"))
    if margin is not None:
        if margin >= 2.5:
            level, desc = "bad", "高位"
        elif margin >= 2:
            level, desc = "warn", "偏高"
        else:
            level, desc = "good", "温和"
        signals.append({
            "label": "融资融券余额",
            "value": f"{format_number(margin, 2)}万亿 {desc}",
            "level": level,
        })

    accounts = to_float(macro.get("new_accounts"))
    if accounts is not None:
        if accounts >= 400:
            level, desc = "bad", "过热"
        elif accounts >= 250:
            level, desc = "warn", "偏热"
        else:
            level, desc = "good", "温和"
        signals.append({
            "label": "新开户数",
            "value": f"{format_number(accounts, 0)}万 {desc}",
            "level": level,
        })

    erp = to_float(macro.get("erp"))
    if erp is not None:
        if erp >= 3:
            level, desc = "good", "有吸引力"
        elif erp >= 2:
            level, desc = "warn", "中性"
        else:
            level, desc = "bad", "偏低"
        signals.append({
            "label": "股债性价比 (ERP)",
            "value": f"{format_number(erp, 2)}% {desc}",
            "level": level,
        })

    fed_rate = str(us.get("fed_rate", "")).strip()
    if fed_rate:
        rate_numbers = [to_float(part) for part in fed_rate.replace("%", "").split("-")]
        rate_numbers = [part for part in rate_numbers if part is not None]
        upper_rate = max(rate_numbers) if rate_numbers else None
        if upper_rate is not None and upper_rate >= 5:
            level, desc = "bad", "紧缩"
        elif upper_rate is not None and upper_rate >= 3.5:
            level, desc = "warn", us.get("fed_next") or "高位"
        else:
            level, desc = "good", "宽松"
        signals.append({
            "label": "美联储利率",
            "value": f"{fed_rate}% {desc}",
            "level": level,
        })

    vix = to_float(us.get("vix"))
    if vix is not None:
        if vix >= 30:
            level, desc = "bad", "恐慌"
        elif vix >= 20:
            level, desc = "warn", "波动抬升"
        elif vix < 15:
            level, desc = "warn", "过低"
        else:
            level, desc = "good", "平稳"
        signals.append({
            "label": "VIX 恐慌指数",
            "value": f"{format_number(vix, 1)} {desc}",
            "level": level,
        })

    for label, value in (
        ("中国PMI", macro.get("pmi")),
        ("美国ISM PMI", us.get("us_pmi_ism")),
    ):
        pmi = to_float(value)
        if pmi is None:
            continue
        if pmi >= 50.5:
            level, desc = "good", "扩张"
        elif pmi >= 49:
            level, desc = "warn", "临界"
        else:
            level, desc = "bad", "收缩"
        signals.append({
            "label": label,
            "value": f"{format_number(pmi, 1)} {desc}",
            "level": level,
        })

    return signals


def generate_verdict(market):
    indices = market.get("indices", {}) if isinstance(market.get("indices"), dict) else {}
    macro = market.get("macro", {}) if isinstance(market.get("macro"), dict) else {}
    us = market.get("us_macro", {}) if isinstance(market.get("us_macro"), dict) else {}
    signals = generate_signals(market)
    bad_count = sum(1 for item in signals if item.get("level") == "bad")
    warn_count = sum(1 for item in signals if item.get("level") == "warn")

    if bad_count >= 4:
        state = "整体偏热"
        action = "不建议一次性重仓，组合以定投和回调加仓为主，保留现金等待估值分位回落。"
    elif bad_count >= 2 or warn_count >= 4:
        state = "估值偏贵"
        action = "可以继续分批配置，但新增仓位要放慢节奏，优先等回撤或盈利改善确认。"
    else:
        state = "中性偏稳"
        action = "可以按目标仓位分批执行，继续跟踪估值和流动性变化。"

    csi_all_pct = indices.get("csi_all", {}).get("pe_percentile")
    sp500_pct = us.get("sp500_pe_percentile") or indices.get("sp500", {}).get("pe_percentile")
    pmi = macro.get("pmi")
    us_pmi = us.get("us_pmi_ism")

    facts = []
    if csi_all_pct is not None:
        facts.append(f"A股中证全指PE处于{format_number(csi_all_pct, 1)}%分位")
    if sp500_pct is not None:
        facts.append(f"标普500 PE处于{format_number(sp500_pct, 1)}%分位")
    if pmi is not None and us_pmi is not None:
        facts.append(f"中美PMI分别为{format_number(pmi, 1)}和{format_number(us_pmi, 1)}")

    fact_text = "，".join(facts) if facts else "关键指标已按最新可用数据刷新"
    return f"全球市场{state}。{fact_text}。{action}"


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
    print(f"市场指标采集 · {now_cn().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    run_started = timestamp_cn()
    existing = load_existing_market()
    existing_indices = existing.get("indices", {}) if isinstance(existing.get("indices"), dict) else {}
    tencent_quotes = fetch_tencent_quotes()
    print(f"腾讯批量行情: {len(tencent_quotes)}/{len(INDICES)}")

    indices_out = {}
    fetched_keys = []
    preserved_keys = []
    for key, idx in INDICES.items():
        print(f"\n{idx['name']} ({idx['secid']})")
        quote = tencent_quotes.get(key) or fetch_index_quote(idx["secid"])
        print(f"  点位: {quote.get('price')} | PE(TTM): {quote.get('pe_ttm')} | "
              f"涨跌幅: {quote.get('change_pct')}% | 来源: {quote.get('source', 'eastmoney')}")

        # 尝试获取 PE 分位
        if quote.get("pe_ttm"):
            pe_hist = fetch_index_pe_history(idx["secid"])
            pe_pct = calc_percentile(quote["pe_ttm"], pe_hist)
        else:
            pe_pct = None

        existing_item = existing_indices.get(key, {})
        level = existing_item.get("level", "normal")
        if pe_pct is not None:
            if pe_pct >= 85:
                level = "hot"
            elif pe_pct >= 60:
                level = "warm"
            elif pe_pct <= 15:
                level = "cold"

        updates = {
            "name": quote.get("name") or idx["name"],
            "short": idx["short"],
            "price": quote.get("price"),
            "change_pct": quote.get("change_pct"),
            "pe_ttm": quote.get("pe_ttm"),
            "pe_percentile": pe_pct,
            "level": level,
        }
        indices_out[key] = merge_present(existing_item, updates)
        if any(is_present(quote.get(field)) for field in ("price", "change_pct", "pe_ttm")):
            fetched_keys.append(key)
        else:
            preserved_keys.append(key)

    # 宏观指标
    print("\n--- 宏观指标 ---")
    macro = fetch_macro()
    print(f"  两融余额: {macro.get('margin_balance', 'N/A')} 亿")

    output = dict(existing)
    if fetched_keys or macro:
        output["updated"] = run_started
    output["indices"] = indices_out
    output["macro"] = merge_present(existing.get("macro", {}), macro)
    output["signals"] = generate_signals(output)
    output["verdict"] = generate_verdict(output)
    output["_fetch"] = dict(existing.get("_fetch", {}))
    output["_fetch"]["market"] = {
        "last_run_at": run_started,
        "source": "qt.gtimg.cn primary + push2.eastmoney.com fallback + datacenter.eastmoney.com",
        "fetched_count": len(fetched_keys),
        "preserved_count": len(preserved_keys),
        "total_count": len(indices_out),
        "fetched_keys": fetched_keys,
        "preserved_keys": preserved_keys,
        "macro_updated": sorted(macro.keys()),
        "signals_generated": True,
    }

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(MARKET_JSON, "w", encoding="utf-8") as fh:
        json.dump(output, fh, ensure_ascii=False, indent=2)
        fh.write("\n")

    print(f"\n{'=' * 60}")
    print(f"完成 → {MARKET_JSON}")
    print("=" * 60)


if __name__ == "__main__":
    main()
