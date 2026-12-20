#!/usr/bin/env python3
"""
📊 Truth Market 金融数据消化脚本
功能：自动采集最新金融数据，生成消化报告，记录到记忆系统
触发：每次影掠者·金融采集完成后自动执行
"""

import json
import os
import glob
from datetime import datetime, timedelta
from typing import Dict, List

RETENTION_DAYS = 7  # 时间戳文件保留天数

WORKSPACE = os.path.expanduser("~/.openclaw/workspace")
DATA_DIR = f"{WORKSPACE}/data/truthmarket"
MEMORY_DIR = f"{WORKSPACE}/memory/financial-digest"

# 确保目录存在
os.makedirs(MEMORY_DIR, exist_ok=True)

def load_latest_data(category: str) -> Dict:
    """加载最新数据"""
    latest_file = f"{DATA_DIR}/{category}/latest.json"
    if os.path.exists(latest_file):
        with open(latest_file, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}

def generate_digest() -> Dict:
    """生成消化报告"""
    digest = {
        "timestamp": datetime.now().isoformat(),
        "markets": {}
    }
    
    # A 股数据
    cn_stocks = load_latest_data("stocks/cn")
    if cn_stocks.get('data'):
        digest['markets']['CN_STOCKS'] = {
            "update_time": cn_stocks.get('updated_at'),
            "data": cn_stocks['data'],
            "summary": f"A 股采集成功：{len(cn_stocks['data'])} 个标的"
        }
    
    # 美股数据
    us_stocks = load_latest_data("stocks/us")
    if us_stocks.get('data'):
        digest['markets']['US_STOCKS'] = {
            "update_time": us_stocks.get('updated_at'),
            "data": us_stocks['data'],
            "summary": f"美股采集成功：{len(us_stocks['data'])} 个标的"
        }
    
    # 期货数据
    futures = load_latest_data("futures/cn")
    if futures.get('data'):
        digest['markets']['FUTURES_CN'] = {
            "update_time": futures.get('updated_at'),
            "data": futures['data'],
            "summary": f"期货采集成功：{len(futures['data'])} 个合约"
        }
    
    # 加密货币数据
    crypto = load_latest_data("crypto")
    if crypto.get('data'):
        digest['markets']['CRYPTO'] = {
            "update_time": crypto.get('updated_at'),
            "data": crypto['data'],
            "summary": f"加密货币采集成功：{len(crypto['data'])} 个币种"
        }
    
    return digest

def save_digest(digest: Dict) -> str:
    """保存消化报告"""
    date_str = datetime.now().strftime("%Y%m%d")
    time_str = datetime.now().strftime("%H%M")
    filename = f"financial-digest-{date_str}-{time_str}.json"
    filepath = f"{MEMORY_DIR}/{filename}"
    
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(digest, f, ensure_ascii=False, indent=2)
    
    # 更新最新消化报告
    latest_path = f"{MEMORY_DIR}/latest-digest.json"
    with open(latest_path, 'w', encoding='utf-8') as f:
        json.dump(digest, f, ensure_ascii=False, indent=2)
    
    return filepath

def generate_markdown_summary(digest: Dict) -> str:
    """生成 Markdown 格式摘要"""
    md = f"# 📊 Truth Market 金融数据消化报告\n\n"
    md += f"**生成时间**: {digest['timestamp']}\n\n"
    md += "---\n\n"
    
    for market, info in digest['markets'].items():
        md += f"## {market}\n\n"
        md += f"**更新时间**: {info['update_time']}\n\n"
        md += f"**摘要**: {info['summary']}\n\n"
        
        if info['data']:
            md += "| 标的 | 价格/数值 | 其他数据 |\n"
            md += "|------|----------|---------|\n"
            
            for item in info['data'][:10]:  # 最多显示 10 个
                symbol = item.get('symbol', item.get('id', 'N/A'))
                
                # 检查是否有错误
                if 'error' in item:
                    md += f"| {symbol} | ❌ 采集失败 | {item['error'][:50]}... |\n"
                    continue
                
                price = item.get('current', item.get('price', item.get('price_usd', 'N/A')))
                
                # 提取其他关键数据
                extra = []
                if 'change_percent' in item:
                    extra.append(f"涨跌：{item['change_percent']:+.2f}%")
                if '24h_change' in item:
                    extra.append(f"24h：{item['24h_change']:+.2f}%")
                
                extra_str = ', '.join(extra) if extra else '-'
                md += f"| {symbol} | {price} | {extra_str} |\n"
        
        md += "\n"
    
    return md

def cleanup_old_files() -> int:
    """清理超过保留天数的时间戳文件，保留 latest-* 文件"""
    cutoff = datetime.now() - timedelta(days=RETENTION_DAYS)
    removed = 0
    for fname in os.listdir(MEMORY_DIR):
        # 跳过 latest-* 文件
        if fname.startswith('latest-'):
            continue
        filepath = os.path.join(MEMORY_DIR, fname)
        try:
            mtime = datetime.fromtimestamp(os.path.getmtime(filepath))
            if mtime < cutoff:
                os.remove(filepath)
                removed += 1
        except OSError:
            pass
    return removed

def main():
    """主函数"""
    print("=" * 60)
    print("📊 Truth Market 金融数据消化")
    print("=" * 60)
    
    # 生成消化报告
    print("\n🔍 加载最新数据...")
    digest = generate_digest()
    
    print(f"✅ 加载成功：{len(digest['markets'])} 个市场")
    for market, info in digest['markets'].items():
        print(f"   - {market}: {info['summary']}")
    
    # 保存 JSON 报告
    print("\n💾 保存消化报告...")
    json_path = save_digest(digest)
    print(f"✅ JSON 报告：{json_path}")
    
    # 生成 Markdown 摘要
    print("\n📝 生成 Markdown 摘要...")
    md_content = generate_markdown_summary(digest)
    
    date_str = datetime.now().strftime("%Y%m%d")
    time_str = datetime.now().strftime("%H%M")
    md_filename = f"financial-digest-{date_str}-{time_str}.md"
    md_path = f"{MEMORY_DIR}/{md_filename}"
    
    with open(md_path, 'w', encoding='utf-8') as f:
        f.write(md_content)
    print(f"✅ Markdown 摘要：{md_path}")
    
    # 更新最新摘要
    latest_md_path = f"{MEMORY_DIR}/latest-digest.md"
    with open(latest_md_path, 'w', encoding='utf-8') as f:
        f.write(md_content)
    
    # 清理旧文件
    print("\n🧹 清理旧文件...")
    removed = cleanup_old_files()
    remaining = len(glob.glob(os.path.join(MEMORY_DIR, "financial-digest-*")))
    print(f"✅ 清理 {removed} 个过期文件，剩余 {remaining} 个")
    
    print("\n" + "=" * 60)
    print("✅ 金融数据消化完成")
    print("=" * 60)
    
    return digest

if __name__ == "__main__":
    main()
