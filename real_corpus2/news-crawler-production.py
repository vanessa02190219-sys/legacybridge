#!/usr/bin/env python3
"""
🦞 影掠者·新闻 - 正式采集模式
功能：同花顺新闻采集 → 合并到主库 all_news.json
"""

import json
import os
import sys
import hashlib
from datetime import datetime

WORKSPACE = os.environ.get("LB_WORKSPACE", ".") + "/workspace"
NEWS_FILE = os.path.join(WORKSPACE, 'data/news/all_news.json')

try:
    from scrapling.fetchers import Fetcher
    from scrapling.parser import Adaptor
except ImportError:
    print("⚠️ scrapling 未安装，使用 requests 替代")
    import requests

def crawl_ths_news(max_pages=3):
    """采集同花顺新闻"""
    news_list = []
    fetcher = Fetcher(
        headers={
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
        }
    )
    
    urls = [
        "https://news.10jqka.com.cn/realtimenews.html",
        "https://news.10jqka.com.cn/cjzx_list/",
        "http://stock.10jqka.com.cn/",
    ]
    
    for url in urls[:max_pages]:
        try:
            response = fetcher.get(url, timeout=15)
            if response and response.status == 200:
                # 提取新闻链接和标题
                links = response.css('a')
                for link in links:
                    title = link.text.strip() if link.text else ''
                    href = link.attrib.get('href', '')
                    if title and len(title) > 8 and href and 'http' in href:
                        news_list.append({
                            'title': title,
                            'link': href,
                            'source': '同花顺',
                            'category': '财经新闻',
                            'published': datetime.now().isoformat(),
                            'collected_at': datetime.now().isoformat(),
                            'priority': 'medium'
                        })
        except Exception as e:
            print(f"⚠️ 采集失败 {url}: {e}")
    
    # 去重
    seen = set()
    unique = []
    for n in news_list:
        key = n['title'][:50]
        if key not in seen:
            seen.add(key)
            unique.append(n)
    
    return unique

ARCHIVE_DIR = os.path.join(WORKSPACE, 'data/news/archive')
os.makedirs(ARCHIVE_DIR, exist_ok=True)

def archive_by_date(items, keep_days=30):
    """按日期归档旧新闻，保留最近 keep_days 天在主库"""
    from datetime import datetime, timedelta
    cutoff = datetime.now() - timedelta(days=keep_days)
    cutoff_str = cutoff.strftime('%Y-%m-%d')
    
    # 按日期分组
    by_date = {}
    recent = []
    for item in items:
        dt = (item.get('_published_at','') or '').split('T')[0]
        if not dt:
            # 无日期的也保留
            recent.append(item)
            continue
        if dt >= cutoff_str:
            recent.append(item)
        else:
            if dt not in by_date:
                by_date[dt] = []
            by_date[dt].append(item)
    
    # 写入归档文件
    archived_count = 0
    for date, date_items in sorted(by_date.items()):
        archive_file = os.path.join(ARCHIVE_DIR, f'news-{date}.json')
        if os.path.exists(archive_file):
            # 合并到已有归档
            with open(archive_file, 'r', encoding='utf-8') as f:
                existing = json.load(f)
            existing_ids = set(i.get('id', '') for i in existing)
            new_items = [i for i in date_items if i.get('id', '') not in existing_ids]
            existing.extend(new_items)
            archived_count += len(new_items)
            with open(archive_file, 'w', encoding='utf-8') as f:
                json.dump(existing, f, ensure_ascii=False, indent=2)
        else:
            archived_count += len(date_items)
            with open(archive_file, 'w', encoding='utf-8') as f:
                json.dump(date_items, f, ensure_ascii=False, indent=2)
    
    return recent, archived_count

def merge_to_main(new_items):
    """合并到主库，按日期归档旧新闻"""
    if os.path.exists(NEWS_FILE):
        with open(NEWS_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
    else:
        data = {'items': [], 'last_update': None}
    
    existing_titles = set(item.get('title', '')[:50] for item in data['items'])
    
    added = 0
    for item in new_items:
        item_id = hashlib.md5(item['title'].encode()).hexdigest()[:12]
        item['id'] = item_id
        if item['title'][:50] not in existing_titles:
            data['items'].append(item)
            existing_titles.add(item['title'][:50])
            added += 1
    
    # 🆕 2026-04-14 修复：按日期归档旧新闻，而非简单截断
    recent_items, archived = archive_by_date(data['items'], keep_days=30)
    data['items'] = recent_items
    
    data['last_update'] = datetime.now().isoformat()
    
    with open(NEWS_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    
    if archived > 0:
        print(f"📦 已归档 {archived} 条旧新闻到 data/news/archive/")
    
    return added

if __name__ == "__main__":
    print("🦞 影掠者·新闻 正式采集开始...")
    news = crawl_ths_news(max_pages=3)
    print(f"📰 采集到 {len(news)} 条同花顺新闻")
    
    if news:
        added = merge_to_main(news)
        print(f"✅ 新增 {added} 条到主库")
    else:
        print("⚠️ 未采集到新闻")
    
    print("🦞 影掠者·新闻 采集完成")
