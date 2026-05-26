#!/bin/bash
# 基金实盘调研 - 多轮搜索脚本
# 用法: bash research.sh

OUTDIR="/Users/max333/Documents/claude/投资/data/research"
mkdir -p "$OUTDIR"

echo "===== 基金实盘调研 ====="
echo "开始时间: $(date)"
echo ""

# 1. AI/半导体/科技 ETF 联接基金 - 近1年排行
echo "[1/6] 搜索: AI半导体科技ETF联接基金..."
dokobot read --local 'https://www.google.com/search?q=2026%E5%B9%B4+AI%E5%8D%8A%E5%AF%BC%E4%BD%93+%E7%A7%91%E6%8A%80ETF%E8%81%94%E6%8E%A5+%E5%9F%BA%E9%87%91+%E6%8E%A8%E8%8D%90+%E4%BB%A3%E7%A0%81+site:eastmoney.com' > "$OUTDIR/01-ai-tech-search.txt" 2>&1
echo "  完成"

# 2. 红利/低波 防守型基金推荐
echo "[2/6] 搜索: 红利低波防守型基金..."
dokobot read --local 'https://www.google.com/search?q=2026%E5%B9%B4+%E7%BA%A2%E5%88%A9%E4%BD%8E%E6%B3%A2+%E9%98%B2%E5%AE%88%E5%9E%8B+%E5%9F%BA%E9%87%91+%E6%8E%A8%E8%8D%90+%E4%BB%A3%E7%A0%81' > "$OUTDIR/02-dividend-search.txt" 2>&1
echo "  完成"

# 3. QDII 基金排行 (恒生科技/标普500/纳斯达克)
echo "[3/6] 搜索: QDII基金 恒生科技 标普500 纳斯达克..."
dokobot read --local 'https://www.google.com/search?q=2026%E5%B9%B4+QDII+ETF%E8%81%94%E6%8E%A5+%E6%81%92%E7%94%9F%E7%A7%91%E6%8A%80+%E6%A0%87%E6%99%AE500+%E7%BA%B3%E6%96%AF%E8%BE%BE%E5%85%8B+%E5%9F%BA%E9%87%91+%E6%8E%A8%E8%8D%90' > "$OUTDIR/03-qdii-search.txt" 2>&1
echo "  完成"

# 4. 黄金ETF/海外债 对冲品种
echo "[4/6] 搜索: 黄金ETF联接 海外债 对冲基金..."
dokobot read --local 'https://www.google.com/search?q=2026%E5%B9%B4+%E9%BB%84%E9%87%91ETF%E8%81%94%E6%8E%A5+%E6%B5%B7%E5%A4%96%E5%80%BAQDII+%E5%AF%B9%E5%86%B2+%E5%9F%BA%E9%87%91+%E6%8E%A8%E8%8D%90+%E4%BB%A3%E7%A0%81' > "$OUTDIR/04-gold-bond-search.txt" 2>&1
echo "  完成"

# 5. 东方财富基金排行 - 获取具体数据
echo "[5/6] 抓取: 东方财富基金排行..."
dokobot read --local 'https://fund.eastmoney.com/data/rankhandler.aspx?op=ph&dt=kf&ft=all&rs=&gs=0&sc=1nzf&st=desc&pi=1&pn=20&dx=1' > "$OUTDIR/05-eastmoney-rank.txt" 2>&1
echo "  完成"

# 6. 跨市场配置方案
echo "[6/6] 搜索: 2026跨市场基金配置方案..."
dokobot read --local 'https://www.google.com/search?q=2026%E5%B9%B4+%E5%9C%BA%E5%A4%96%E5%9F%BA%E9%87%91+%E8%B7%A8%E5%B8%82%E5%9C%BA+%E9%85%8D%E7%BD%AE+%E7%BB%84%E5%90%88+%E6%8E%A8%E8%8D%90' > "$OUTDIR/06-allocation-search.txt" 2>&1
echo "  完成"

echo ""
echo "===== 全部完成 ====="
echo "结果保存在: $OUTDIR/"
ls -la "$OUTDIR/"
