#!/usr/bin/env python3
"""
市场宏观指标采集脚本
数据源: 腾讯行情 (qt.gtimg.cn) + 东方财富 push2 + datacenter
产出: ../data/market.json

自动抓取字段: 指数行情/PE分位 · 两融余额 · CPI/PMI/PPI · VIX
手填保留字段: avg_volume / new_accounts / 美国宏观(CPI/PMI/利率/失业率等)
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.common import (
    DATA_DIR, CN_TZ, now_cn, timestamp_cn,
    is_present, to_float, scaled, merge_present,
    http_get, http_get_json,
)

MARKET_JSON = DATA_DIR / "market.json"

# ============================================================
# 指数映射
# ============================================================
INDICES = {
    "sh_comp":  {"secid": "1.000001", "tencent": "sh000001", "name": "上证指数",   "short": "上证"},
    "csi300":   {"secid": "1.000300", "tencent": "sh000300", "name": "沪深300",    "short": "沪深300"},
    "csi500":   {"secid": "1.000905", "tencent": "sh000905", "name": "中证500",    "short": "中证500"},
    "gem":      {"secid": "0.399006", "tencent": "sz399006", "name": "创业板指",   "short": "创业板指"},
    "star50":   {"secid": "1.000688", "tencent": "sh000688", "name": "科创50",    "short": "科创50"},
    "csi_all":  {"secid": "1.000985", "tencent": "sh000985", "name": "中证全指",   "short": "中证全指"},
    "hsi":      {"secid": "100.HSI",  "tencent": "hkHSI",    "name": "恒生指数",   "short": "恒指"},
    "hstech":   {"secid": "100.HSTECH","tencent":"hkHSTECH",  "name": "恒生科技",   "short": "恒科"},
    "sp500":    {"secid": "100.SPX",  "tencent": "usINX",    "name": "标普500",    "short": "标普500"},
    "nasdaq":   {"secid": "100.NDX",  "tencent": "usNDX",    "name": "纳斯达克100","short": "纳指100"},
}

# ============================================================
# 工具函数
# ============================================================

def positive_or_none(value):
    if not is_present(value):
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if v > 0 else None


def format_number(value, decimals=1):
    v = to_float(value)
    if v is None:
        return "--"
    text = f"{v:.{decimals}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def format_pct(value, decimals=1):
    v = to_float(value)
    if v is None:
        return "--"
    sign = "+" if v > 0 else ""
    return f"{sign}{format_number(v, decimals)}%"


def normalise_margin_trillion(value):
    v = to_float(value)
    if v is None:
        return None
    if v >= 1000:
        return v / 10000
    return v


def load_existing_market():
    if not MARKET_JSON.exists():
        return {}
    try:
        with open(MARKET_JSON, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception as e:
        print(f"  [WARN] existing market.json load failed: {e}")
        return {}


# ============================================================
# 腾讯批量行情
# ============================================================

def parse_float_t(value):
    if not is_present(value):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def parse_tencent_quote(raw):
    """解析腾讯 qt.gtimg.cn 返回的单条行情。"""
    parts = raw.strip().strip('"').split("~")
    if len(parts) < 10:
        return {}

    out = {
        "name": parts[1],
        "price": parse_float_t(parts[3]),
        "change_pct": parse_float_t(parts[32]) if len(parts) > 32 else None,
        "source": "tencent",
    }
    # PE(TTM) — 仅 A 股指数和美股指数有此字段
    if parts[0] in ("1", "51") and len(parts) > 39:
        out["pe_ttm"] = positive_or_none(parts[39])
    return out


def fetch_tencent_quotes():
    """批量拉取腾讯行情（含 VIX）。"""
    symbol_to_key = {
        idx["tencent"]: key
        for key, idx in INDICES.items()
        if idx.get("tencent")
    }
    # 追加 VIX
    symbol_to_key["usVIX"] = "_vix"

    url = "https://qt.gtimg.cn/q=" + ",".join(symbol_to_key.keys())
    try:
        text = http_get(url, referer="https://gu.qq.com/", timeout=10, encoding="gbk")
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


# ============================================================
# 东方财富 push2 单指数行情（腾讯失败时的回退）
# ============================================================

def fetch_index_quote(secid):
    url = (
        f"https://push2.eastmoney.com/api/qt/stock/get"
        f"?secid={secid}"
        f"&fields=f43,f44,f45,f57,f58,f59,f60,f162,f167,f169,f170"
    )
    try:
        data = http_get_json(url, referer="https://quote.eastmoney.com/", timeout=8)
        d = data.get("data", {})
        if not d:
            return {}
        decimals = d.get("f59", 2)
        return {
            "name": d.get("f58", ""),
            "price": scaled(d.get("f43"), decimals),
            "change_pct": scaled(d.get("f170"), 2),
            "pe_ttm": positive_or_none(d.get("f167")),
            "source": "eastmoney",
        }
    except Exception as e:
        print(f"  [WARN] {secid}: quote fetch failed: {e}")
        return {}


# ============================================================
# PE 分位历史（并发）
# ============================================================

def fetch_index_pe_history(secid, days=1250):
    """获取指数历史 PE 列表。优先 datacenter，失败尝试 funddb。"""
    index_code = secid.split(".")[-1]
    market_code = secid.split(".")[0]
    if market_code not in ("1", "0"):
        return []

    # 尝试 datacenter API
    url = (
        f"https://datacenter.eastmoney.com/api/data/v1/get"
        f"?reportName=RPT_INDEX_MARKET"
        f"&columns=TRADE_DATE,CLOSE_POINT,PE,PB,TOTAL_MV"
        f"&filter=(INDEX_CODE=%22{index_code}%22)"
        f"&pageSize={days}&sortColumns=TRADE_DATE&sortTypes=-1&source=WEB&client=WEB"
    )
    try:
        data = http_get_json(url, referer="https://data.eastmoney.com/", timeout=15)
        if data.get("success") and data.get("result"):
            records = data["result"].get("data", []) or []
            return [float(r["PE"]) for r in records if r.get("PE") and float(r["PE"]) > 0]
    except Exception:
        pass

    # 回退：funddb API
    try:
        url2 = (
            f"https://funddb.eastmoney.com/api/data/v1/get"
            f"?reportName=RPT_INDEX_PE"
            f"&columns=INDEX_CODE,TRADE_DATE,PE,PB"
            f"&filter=(INDEX_CODE=%22{index_code}%22)"
            f"&pageSize={days}&sortColumns=TRADE_DATE&sortTypes=-1&source=WEB&client=WEB"
        )
        data = http_get_json(url2, referer="https://funddb.eastmoney.com/", timeout=15)
        if data.get("success") and data.get("result"):
            records = data["result"].get("data", []) or []
            return [float(r["PE"]) for r in records if r.get("PE") and float(r["PE"]) > 0]
    except Exception:
        pass

    return []


def calc_percentile(current_pe, pe_history):
    if not current_pe or not pe_history or current_pe <= 0:
        return None
    count_below = sum(1 for p in pe_history if p < current_pe)
    return round(count_below / len(pe_history) * 100, 2)


def fetch_pe_percentiles(quotes):
    """并发拉取所有需要 PE 分位的指数历史数据。"""
    tasks = {}
    for key, quote in quotes.items():
        idx = INDICES.get(key)
        if idx and quote.get("pe_ttm"):
            tasks[key] = idx["secid"]

    if not tasks:
        return {}

    results = {}
    with ThreadPoolExecutor(max_workers=6) as ex:
        futures = {ex.submit(fetch_index_pe_history, secid): key for key, secid in tasks.items()}
        for fut in as_completed(futures):
            key = futures[fut]
            try:
                pe_hist = fut.result()
                quote = quotes.get(key, {})
                pct = calc_percentile(quote.get("pe_ttm"), pe_hist)
                results[key] = pct
            except Exception as e:
                print(f"  [WARN] {key}: PE percentile calc failed: {e}")
    return results


# ============================================================
# 宏观数据 — eastmoney datacenter
# ============================================================

def _datacenter_latest(report_name, columns, value_key, label):
    """通用：从 eastmoney datacenter 取最新一条记录的值。"""
    url = (
        f"https://datacenter.eastmoney.com/api/data/v1/get"
        f"?reportName={report_name}"
        f"&columns={columns}"
        f"&pageSize=1&sortColumns=REPORT_DATE&sortTypes=-1&source=WEB&client=WEB"
    )
    try:
        data = http_get_json(url, referer="https://data.eastmoney.com/", timeout=10)
        records = data.get("result", {}).get("data", []) if data.get("result") else []
        if records:
            return float(records[0].get(value_key, 0))
    except Exception as e:
        print(f"  [WARN] {label} fetch failed: {e}")
    return None


def fetch_cpi():
    return _datacenter_latest(
        "RPT_ECONOMY_CPI", "REPORT_DATE,NATIONAL_SAME", "NATIONAL_SAME", "CPI"
    )


def fetch_pmi():
    return _datacenter_latest(
        "RPT_ECONOMY_PMI", "REPORT_DATE,MAKE_INDEX", "MAKE_INDEX", "PMI"
    )


def fetch_ppi():
    return _datacenter_latest(
        "RPT_ECONOMY_PPI", "REPORT_DATE,BASE_SAME", "BASE_SAME", "PPI"
    )


def fetch_margin_balance():
    """两融余额（亿）。"""
    return _datacenter_latest(
        "RPT_MONTH_MARGINTRADE", "TRADE_DATE,MARGIN_BALANCE",
        "MARGIN_BALANCE", "margin_balance"
    )


def fetch_all_macro():
    """并发拉取所有 datacenter 宏观指标。"""
    tasks = {
        "margin_balance": fetch_margin_balance,
        "cpi": fetch_cpi,
        "pmi": fetch_pmi,
        "ppi": fetch_ppi,
    }
    macro = {}
    with ThreadPoolExecutor(max_workers=4) as ex:
        futures = {ex.submit(fn): key for key, fn in tasks.items()}
        for fut in as_completed(futures):
            key = futures[fut]
            try:
                val = fut.result()
                if val is not None:
                    # margin_balance 从亿转为万亿单位（与手填数据兼容）
                    if key == "margin_balance":
                        macro[key] = val / 1e8
                    else:
                        macro[key] = val
            except Exception as e:
                print(f"  [WARN] {key} fetch failed: {e}")
    return macro


# ============================================================
# 信号与研判
# ============================================================

def percentile_signal(label, percentile):
    pct = to_float(percentile)
    if pct is None:
        return None
    if pct >= 85:
        level, desc = "bad", "极高"
    elif pct >= 60:
        level, desc = "warn", "偏高"
    elif pct <= 20:
        level, desc = "good", "低位"
    else:
        level, desc = "good", "中性"
    return {"label": label, "value": f"{format_number(pct, 1)}% {desc}", "level": level}


def generate_signals(market):
    indices = market.get("indices", {}) if isinstance(market.get("indices"), dict) else {}
    macro = market.get("macro", {}) if isinstance(market.get("macro"), dict) else {}
    us = market.get("us_macro", {}) if isinstance(market.get("us_macro"), dict) else {}
    signals = []

    for item in [
        percentile_signal("A股估值分位", indices.get("csi_all", {}).get("pe_percentile")),
        percentile_signal("沪深300估值分位", indices.get("csi300", {}).get("pe_percentile")),
        percentile_signal("标普500 PE分位",
                          us.get("sp500_pe_percentile") or indices.get("sp500", {}).get("pe_percentile")),
    ]:
        if item:
            signals.append(item)

    margin = normalise_margin_trillion(macro.get("margin_balance"))
    if margin is not None:
        if margin >= 2.5:
            lvl, desc = "bad", "高位"
        elif margin >= 2:
            lvl, desc = "warn", "偏高"
        else:
            lvl, desc = "good", "温和"
        signals.append({"label": "融资融券余额", "value": f"{format_number(margin, 2)}万亿 {desc}", "level": lvl})

    accounts = to_float(macro.get("new_accounts"))
    if accounts is not None:
        if accounts >= 400:
            lvl, desc = "bad", "过热"
        elif accounts >= 250:
            lvl, desc = "warn", "偏热"
        else:
            lvl, desc = "good", "温和"
        signals.append({"label": "新开户数", "value": f"{format_number(accounts, 0)}万 {desc}", "level": lvl})

    erp = to_float(macro.get("erp"))
    if erp is not None:
        if erp >= 3:
            lvl, desc = "good", "有吸引力"
        elif erp >= 2:
            lvl, desc = "warn", "中性"
        else:
            lvl, desc = "bad", "偏低"
        signals.append({"label": "股债性价比 (ERP)", "value": f"{format_number(erp, 2)}% {desc}", "level": lvl})

    fed_rate = str(us.get("fed_rate", "")).strip()
    if fed_rate:
        rate_nums = [to_float(p) for p in fed_rate.replace("%", "").split("-")]
        rate_nums = [p for p in rate_nums if p is not None]
        upper = max(rate_nums) if rate_nums else None
        if upper is not None and upper >= 5:
            lvl, desc = "bad", "紧缩"
        elif upper is not None and upper >= 3.5:
            lvl, desc = "warn", us.get("fed_next") or "高位"
        else:
            lvl, desc = "good", "宽松"
        signals.append({"label": "美联储利率", "value": f"{fed_rate}% {desc}", "level": lvl})

    vix = to_float(us.get("vix"))
    if vix is not None:
        if vix >= 30:
            lvl, desc = "bad", "恐慌"
        elif vix >= 20:
            lvl, desc = "warn", "波动抬升"
        elif vix < 15:
            lvl, desc = "warn", "过低"
        else:
            lvl, desc = "good", "平稳"
        signals.append({"label": "VIX 恐慌指数", "value": f"{format_number(vix, 1)} {desc}", "level": lvl})

    for label, val in (("中国PMI", macro.get("pmi")), ("美国ISM PMI", us.get("us_pmi_ism"))):
        pmi = to_float(val)
        if pmi is None:
            continue
        if pmi >= 50.5:
            lvl, desc = "good", "扩张"
        elif pmi >= 49:
            lvl, desc = "warn", "临界"
        else:
            lvl, desc = "bad", "收缩"
        signals.append({"label": label, "value": f"{format_number(pmi, 1)} {desc}", "level": lvl})

    return signals


def generate_verdict(market):
    indices = market.get("indices", {}) if isinstance(market.get("indices"), dict) else {}
    macro = market.get("macro", {}) if isinstance(market.get("macro"), dict) else {}
    us = market.get("us_macro", {}) if isinstance(market.get("us_macro"), dict) else {}
    signals = generate_signals(market)
    bad_count = sum(1 for s in signals if s.get("level") == "bad")
    warn_count = sum(1 for s in signals if s.get("level") == "warn")

    if bad_count >= 4:
        state, action = "整体偏热", "不建议一次性重仓，组合以定投和回调加仓为主，保留现金等待估值分位回落。"
    elif bad_count >= 2 or warn_count >= 4:
        state, action = "估值偏贵", "可以继续分批配置，但新增仓位要放慢节奏，优先等回撤或盈利改善确认。"
    else:
        state, action = "中性偏稳", "可以按目标仓位分批执行，继续跟踪估值和流动性变化。"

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


# ============================================================
# 主流程
# ============================================================

def main():
    print("=" * 60)
    print(f"市场指标采集 · {now_cn().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    run_started = timestamp_cn()
    existing = load_existing_market()
    existing_indices = existing.get("indices", {}) if isinstance(existing.get("indices"), dict) else {}

    # ── 1. 腾讯批量行情（含 VIX）──
    tencent_quotes = fetch_tencent_quotes()
    vix_quote = tencent_quotes.pop("_vix", {})
    print(f"腾讯批量行情: {len(tencent_quotes)}/{len(INDICES)} 指数 + VIX")

    # ── 2. PE 分位（并发）──
    # 先把腾讯行情补到 quotes dict 中；缺失的用 eastmoney 回退
    quotes_for_pe = {}
    for key, idx in INDICES.items():
        q = tencent_quotes.get(key)
        if not q or not q.get("price"):
            q = fetch_index_quote(idx["secid"])
        quotes_for_pe[key] = q

    pe_percentiles = fetch_pe_percentiles(quotes_for_pe)
    if not any(v is not None for v in pe_percentiles.values()):
        print("  [INFO] PE 分位历史 API 暂不可用，保留已有分位数据")

    # ── 3. 宏观指标（并发 CPI/PMI/PPI/两融）──
    macro_fetched = fetch_all_macro()
    print(f"\n--- 宏观指标 ---")
    for k, v in macro_fetched.items():
        print(f"  {k}: {v}")

    # ── 4. 组装输出 ──
    indices_out = {}
    fetched_keys = []
    preserved_keys = []

    for key, idx in INDICES.items():
        quote = quotes_for_pe.get(key, {})
        pe_pct = pe_percentiles.get(key)

        existing_item = existing_indices.get(key, {})
        level = "normal"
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

        if any(is_present(quote.get(f)) for f in ("price", "change_pct", "pe_ttm")):
            fetched_keys.append(key)
        else:
            preserved_keys.append(key)

        print(f"  {idx['name']:8s}  {quote.get('price')}  "
              f"PE(TTM)={quote.get('pe_ttm')}  PE分位={pe_pct}%  {level}  [{quote.get('source', '?')}]")

    # ── 5. 合并 US macro（VIX 自动 + 其余手填保留）──
    us_macro = dict(existing.get("us_macro", {}))
    if vix_quote.get("price"):
        us_macro["vix"] = vix_quote["price"]

    # ── 6. 合并 macro（自动抓取字段不覆盖手填值）──
    #  手填值优先；自动抓取只在字段缺失时补充
    existing_macro = existing.get("macro", {}) if isinstance(existing.get("macro"), dict) else {}
    for k in ("margin_balance", "cpi", "pmi", "ppi"):
        if k in macro_fetched and not is_present(existing_macro.get(k)):
            existing_macro[k] = macro_fetched[k]
    macro = dict(existing_macro)

    # ── 7. 计算 ERP（如果缺少）──
    if not is_present(macro.get("erp")):
        csi300_pe = indices_out.get("csi300", {}).get("pe_ttm")
        bond_yield = to_float(existing_macro.get("bond_10y"))  # 手填国债收益率
        if csi300_pe and csi300_pe > 0 and bond_yield:
            macro["erp"] = round(1 / csi300_pe * 100 - bond_yield, 2)

    # ── 8. 写出 ──
    output = dict(existing)
    if fetched_keys or macro_fetched:
        output["updated"] = run_started
    output["indices"] = indices_out
    output["macro"] = macro
    output["us_macro"] = us_macro
    output["signals"] = generate_signals(output)
    output["verdict"] = generate_verdict(output)

    auto_keys = sorted(macro_fetched.keys())
    output["_fetch"] = dict(existing.get("_fetch", {}))
    output["_fetch"]["market"] = {
        "last_run_at": run_started,
        "source": "qt.gtimg.cn + push2.eastmoney.com + datacenter.eastmoney.com",
        "fetched_count": len(fetched_keys),
        "preserved_count": len(preserved_keys),
        "total_count": len(indices_out),
        "macro_auto": auto_keys,
        "vix_auto": bool(vix_quote.get("price")),
        "signals_generated": True,
    }

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(MARKET_JSON, "w", encoding="utf-8") as fh:
        json.dump(output, fh, ensure_ascii=False, indent=2)
        fh.write("\n")

    print(f"\n{'=' * 60}")
    print(f"完成 → {MARKET_JSON}")
    print(f"自动抓取: 指数 {len(fetched_keys)}/{len(INDICES)} + 宏观 {auto_keys} + VIX")
    print("=" * 60)


if __name__ == "__main__":
    main()
