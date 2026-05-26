#!/usr/bin/env python3
"""
行业板块数据采集脚本
数据源: 东方财富 push2 板块行情接口
产出: ../data/sectors.json
"""

import json
import ssl
import urllib.request
import urllib.error
from datetime import datetime
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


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


def fetch_sectors(board_type="m:90+t2", count=60):
    """
    获取东方财富行业板块涨跌数据。
    board_type: m:90+t2 = 行业板块, m:90+t1 = 概念板块
    返回: list of {name, code, change_pct, change, }
    """
    url = (
        f"https://push2.eastmoney.com/api/qt/clist/get"
        f"?pn=1&pz={count}&np=1&fid=f3&fs={board_type}"
        f"&fields=f2,f3,f4,f12,f14,f15,f16,f17,f18,f20,f104,f105,f128,f140,f136"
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
                "price": r.get("f2", None),
                "change_pct": float(change_pct) if change_pct is not None and change_pct != "-" else None,
                "change": r.get("f4", None),
                "volume": r.get("f5", None),
                "turnover": r.get("f6", None),
                "high": r.get("f15", None),
                "low": r.get("f16", None),
                "amplitude": r.get("f17", None),   # 振幅
                "turnover_rate": r.get("f20", None), # 换手率
            })
        return sectors
    except Exception as e:
        print(f"  [ERROR] sector fetch failed: {e}")
        return []


def main():
    print("=" * 60)
    print(f"行业板块数据采集 · {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    # 行业板块
    print("\n--- 行业板块 ---")
    industries = fetch_sectors("m:90+t2", 60)
    for s in industries:
        if s["change_pct"] is not None:
            direction = "+" if s["change_pct"] > 0 else ""
            print(f"  {s['name']:12s} {direction}{s['change_pct']:6.2f}%")

    # 概念板块 (取top涨跌幅)
    print("\n--- 概念板块 (前20涨幅) ---")
    concepts = fetch_sectors("m:90+t1", 80)
    # 按涨跌幅排序
    concepts_sorted = sorted(
        [c for c in concepts if c["change_pct"] is not None],
        key=lambda x: x["change_pct"], reverse=True
    )
    for c in concepts_sorted[:20]:
        print(f"  {c['name']:12s} +{c['change_pct']:.2f}%")

    output = {
        "updated": datetime.now().strftime("%Y-%m-%dT%H:%M:%S+08:00"),
        "industries": industries,
        "concepts_top20": concepts_sorted[:20],
    }

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    outpath = DATA_DIR / "sectors.json"
    with open(outpath, "w", encoding="utf-8") as fh:
        json.dump(output, fh, ensure_ascii=False, indent=2)

    print(f"\n{'=' * 60}")
    print(f"完成 → {outpath}")
    print(f"行业板块: {len(industries)} 个 | 概念板块 Top20: {len(concepts_sorted[:20])} 个")
    print("=" * 60)


if __name__ == "__main__":
    main()
