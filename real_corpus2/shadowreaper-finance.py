#!/usr/bin/env python3
"""
📊 影掠者·金融 (ShadowReaper Finance)
功能：采集全球金融市场数据（A 股/美股/期货/加密货币）
优势：反爬绕过、自适应解析、小时级自动采集
口号：影掠者出，数据归网
"""

import json
import os
import time
import subprocess
import requests
import urllib.request
from datetime import datetime
from typing import List, Dict, Optional

# Finnhub API 配置
FINNHUB_API_KEY = os.environ.get("FINNHUB_API_KEY", "")  # 从环境变量读取（开源脱敏 2026-12-19）
FINNHUB_BASE_URL = "https://finnhub.io/api/v1"

# 国内源直连 Session（不走代理）
DIRECT_SESSION = requests.Session()
DIRECT_SESSION.trust_env = False  # 忽略 HTTP_PROXY/HTTPS_PROXY


class ShadowReaperFinance:
    """影掠者·金融数据采集器"""
    
    def __init__(self, use_stealth: bool = False):
        self.use_stealth = use_stealth
        # Scrapling Fetcher 初始化卡住（v0.2 deprecation 卡死），跳过，仅 requests 采集
        self.fetcher = None
        self.stealth_fetcher = None
        
        self.base_dir = os.path.expanduser("~/.openclaw/workspace/data/truthmarket")
        self.log_file = os.path.expanduser("~/.openclaw/workspace/logs/shadowreaper-finance.log")
        
        for subdir in ["stocks/cn", "stocks/us", "futures/cn", "crypto"]:
            os.makedirs(f"{self.base_dir}/{subdir}", exist_ok=True)
        os.makedirs(os.path.dirname(self.log_file), exist_ok=True)
        
        self.stats = {
            'total_requests': 0,
            'successful_requests': 0,
            'failed_requests': 0,
            'data_points': 0
        }
        
        self.sources = {
            "stocks_cn": {
                "name": "A 股市场",
                "symbols": ["sh000001", "sz399001", "sh000300", "sh518880"]
            },
            "stocks_us": {
                "name": "美股市场",
                "symbols": ["^GSPC", "^IXIC", "^DJI", "GLD"]
            },
            "futures_cn": {
                "name": "中国期货",
                "symbols": ["au2606", "ag2606", "cu2606"]
            },
            "crypto": {
                "name": "加密货币",
                "symbols": ["bitcoin", "ethereum", "solana"]
            }
        }
    
    def log(self, message: str):
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        log_entry = f"[{timestamp}] {message}\n"
        print(log_entry.strip())
        with open(self.log_file, "a", encoding="utf-8") as f:
            f.write(log_entry)
    
    def fetch_page(self, url: str, timeout: int = 30, max_retries: int = 2):
        """抓取网页（Scrapling 初始化卡死，改为 requests 直连）"""
        self.log(f"⏭️  Scrapling 已跳过，使用 requests 替代: {url}")
        from requests.sessions import Session
        s = Session()
        s.trust_env = False  # 国内源直连
        try:
            r = s.get(url, timeout=timeout)
            if r.status_code == 200:
                self.stats['successful_requests'] += 1
                return r
            else:
                return None
        except:
            return None
    
    def collect_cn_stocks(self) -> List[Dict]:
        """采集 A 股数据（腾讯财经 API - 直连，不走代理）"""
        self.log("=" * 60)
        self.log("🇨🇳 采集 A 股市场数据")
        self.log("=" * 60)
        
        stocks = []
        targets = {
            'sh000001': '上证指数',
            'sz399001': '深证成指',
            'sh000300': '沪深 300',
            'sh518880': '黄金 ETF'
        }
        
        codes = ','.join(targets.keys())
        url = f"http://qt.gtimg.cn/q={codes}"
        
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Referer': 'http://stock.gtimg.cn/',
            'Accept': '*/*'
        }
        
        try:
            self.log(f"📊 采集：腾讯财经 API（直连）")
            response = DIRECT_SESSION.get(url, headers=headers, timeout=15)
            self.stats['total_requests'] += 1
            
            if response.status_code == 200:
                self.stats['successful_requests'] += 1
                text = response.content.decode('gbk', errors='ignore')
                lines = text.strip().split(';')
                
                for line in lines:
                    if '=' in line and '"' in line:
                        try:
                            code = line.split('=')[0].replace('v_', '').strip()
                            content = line.split('"')[1]
                            fields = content.split('~')
                            
                            if len(fields) >= 36 and code in targets:
                                name = targets[code]
                                current = float(fields[3]) if fields[3] else 0
                                prev_close = float(fields[4]) if fields[4] else 0
                                today_open = float(fields[5]) if fields[5] else 0
                                volume = int(float(fields[6])) if fields[6] else 0
                                change_amt = float(fields[31]) if len(fields) > 31 and fields[31] else (current - prev_close)
                                change_pct = float(fields[32]) if len(fields) > 32 and fields[32] else ((current - prev_close) / prev_close * 100 if prev_close else 0)
                                high = float(fields[33]) if len(fields) > 33 and fields[33] else 0
                                low = float(fields[34]) if len(fields) > 34 and fields[34] else 0
                                composite = fields[35] if len(fields) > 35 else ""
                                turnover = 0
                                if "/" in composite:
                                    parts = composite.split("/")
                                    if len(parts) >= 3:
                                        try:
                                            turnover = float(parts[2])
                                        except:
                                            pass
                                stocks.append({
                                    "symbol": code,
                                    "name": name,
                                    "current": current,
                                    "prev_close": prev_close,
                                    "open": today_open,
                                    "high": high,
                                    "low": low,
                                    "change": change_amt,
                                    "change_pct": change_pct,
                                    "volume": volume,
                                    "turnover": turnover,
                                    "timestamp": datetime.now().isoformat()
                                })
                                self.stats['data_points'] += 1
                                vol_str = f"{volume/10000:.0f}万手" if volume > 0 else "N/A"
                                self.log(f"✅ {code}: {name} - {current} ({change_pct:+.2f}%) vol={vol_str}")
                        except Exception as e:
                            self.log(f"⚠️ 解析失败：{code} - {e}")
                
                if len(stocks) < len(targets):
                    for code, name in targets.items():
                        if not any(s['symbol'] == code for s in stocks):
                            stocks.append({"symbol": code, "name": name, "current": "N/A", "timestamp": datetime.now().isoformat()})
                            self.log(f"⚠️ {code}: 无数据")
            else:
                self.stats['failed_requests'] += 1
                self.log(f"❌ HTTP {response.status_code}")
                for code, name in targets.items():
                    stocks.append({"symbol": code, "name": name, "current": f"HTTP {response.status_code}", "timestamp": datetime.now().isoformat()})
                    
        except Exception as e:
            self.stats['failed_requests'] += 1
            self.log(f"❌ A 股采集异常：{e}")
            for code, name in targets.items():
                stocks.append({"symbol": code, "name": name, "current": f"错误：{e}", "timestamp": datetime.now().isoformat()})
        
        return stocks
    
    def _curl_get(self, url: str, timeout: int = 15) -> tuple:
        """通过 curl + 代理获取国外源数据"""
        cmd = ['curl', '-s', '--max-time', str(timeout),
               '-x', 'http://192.168.96.1:7897', url]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout+5)
            if r.returncode == 0 and r.stdout:
                return True, r.stdout
            return False, r.stderr[:200] if r.stderr else 'empty'
        except subprocess.TimeoutExpired:
            return False, 'timeout'
        except Exception as e:
            return False, str(e)

    def collect_us_stocks(self) -> List[Dict]:
        """采集美股数据（Finnhub API - curl走代理）"""
        self.log("=" * 60)
        self.log("🇺🇸 采集美股市场数据")
        self.log("=" * 60)
        
        stocks = []
        symbol_map = {
            "^GSPC": "SPY",
            "^IXIC": "QQQ",
            "^DJI": "DIA",
            "GLD": "GLD",
        }
        
        for symbol in self.sources["stocks_us"]["symbols"]:
            try:
                finnhub_symbol = symbol_map.get(symbol, symbol)
                url = f"{FINNHUB_BASE_URL}/quote?symbol={finnhub_symbol}&token={FINNHUB_API_KEY}"
                
                self.log(f"📊 采集：{symbol} ({finnhub_symbol})（curl代理）")
                ok, raw = self._curl_get(url)
                self.stats['total_requests'] += 1
                
                if ok:
                    data = json.loads(raw)
                    if data.get('c'):
                        stocks.append({
                            "symbol": symbol,
                            "name": symbol,
                            "price": data['c'],
                            "change": data['d'],
                            "change_percent": data['dp'],
                            "high": data['h'],
                            "low": data['l'],
                            "open": data['o'],
                            "prev_close": data['pc'],
                            "timestamp": datetime.now().isoformat()
                        })
                        self.stats['successful_requests'] += 1
                        self.stats['data_points'] += 1
                        self.log(f"✅ {symbol}: ${data['c']} ({data['dp']:+.2f}%)")
                    else:
                        self.log(f"⚠️ {symbol}: 市场已关闭")
                        stocks.append({"symbol": symbol, "name": symbol, "price": "N/A", "timestamp": datetime.now().isoformat()})
                else:
                    self.stats['failed_requests'] += 1
                    self.log(f"❌ {symbol}: {raw}")
                    stocks.append({"symbol": symbol, "error": f"代理断联: {raw}"})
                
                time.sleep(0.1)
            except Exception as e:
                self.stats['failed_requests'] += 1
                self.log(f"❌ {symbol}: {e}")
                stocks.append({"symbol": symbol, "error": str(e)})
        
        return stocks
    
    def collect_futures_cn(self) -> List[Dict]:
        """采集中国期货数据（新浪财经 API - 直连，不走代理）"""
        self.log("=" * 60)
        self.log("📊 采集中国期货数据")
        self.log("=" * 60)
        
        futures = []
        
        sina_symbols = {
            "au2606": "AU2606",
            "ag2606": "AG2606",
            "cu2606": "CU2606",
            "cu2605": "CU2605",
            "al2605": "AL2605",
            "zn2605": "ZN2605",
        }
        
        symbols_str = ",".join([f"nf_{v}" for v in sina_symbols.values()])
        url = f"https://hq.sinajs.cn/list={symbols_str}"
        
        try:
            self.log(f"📊 采集：新浪财经 API（直连）")
            req = urllib.request.Request(url, headers={
                "Referer": "https://finance.sina.com.cn",
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            })
            resp = urllib.request.urlopen(req, timeout=15)
            lines = resp.read().decode('gbk').strip().split('\n')
            
            for line in lines:
                if '=' not in line or '""' in line:
                    continue
                var_name = line.split('=')[0].split('_')[-1]
                data_str = line.split('"')[1] if '"' in line else ''
                if not data_str:
                    continue
                fields = data_str.split(',')
                if len(fields) >= 8:
                    symbol_lower = var_name.lower()
                    futures.append({
                        "symbol": symbol_lower,
                        "exchange": "SHFE",
                        "price": fields[6] if len(fields) > 6 else "N/A",
                        "open": fields[2] if len(fields) > 2 else "N/A",
                        "high": fields[3] if len(fields) > 3 else "N/A",
                        "low": fields[4] if len(fields) > 4 else "N/A",
                        "close": fields[5] if len(fields) > 5 else "N/A",
                        "volume": fields[11] if len(fields) > 11 else "N/A",
                        "timestamp": datetime.now().isoformat()
                    })
                    self.stats['data_points'] += 1
                    self.log(f"✅ {symbol_lower}: ¥{fields[6] if len(fields) > 6 else 'N/A'}")
        except Exception as e:
            self.log(f"⚠️ 新浪 API 失败: {e}，逐个采集")
            for symbol in self.sources["futures_cn"]["symbols"]:
                try:
                    api_url = f"https://hq.sinajs.cn/list=nf_{symbol.upper()}"
                    req = urllib.request.Request(api_url, headers={
                        "Referer": "https://finance.sina.com.cn",
                        "User-Agent": "Mozilla/5.0"
                    })
                    resp = urllib.request.urlopen(req, timeout=15)
                    data_str = resp.read().decode('gbk')
                    if '"' in data_str:
                        fields = data_str.split('"')[1].split(',')
                        if len(fields) >= 8:
                            futures.append({
                                "symbol": symbol,
                                "exchange": "SHFE",
                                "price": fields[6],
                                "volume": fields[11] if len(fields) > 11 else "N/A",
                                "timestamp": datetime.now().isoformat()
                            })
                            self.stats['data_points'] += 1
                            self.log(f"✅ {symbol}: ¥{fields[6]}")
                except Exception as e2:
                    self.log(f"❌ {symbol}: {e2}")
                    futures.append({"symbol": symbol, "error": str(e2)})
        
        return futures
    
    def collect_crypto(self) -> List[Dict]:
        """采集加密货币数据（CoinGecko/curl 代理）"""
        self.log("=" * 60)
        self.log("₿ 采集加密货币数据")
        self.log("=" * 60)
        
        cryptos = []
        coin_ids = ",".join(self.sources["crypto"]["symbols"])
        
        # 主源：CoinGecko
        api_url = f"https://api.coingecko.com/api/v3/simple/price?ids={coin_ids}&vs_currencies=usd&include_24hr_vol=true&include_24hr_change=true"
        self.log(f"📊 CoinGecko（curl代理）...")
        ok, raw = self._curl_get(api_url)
        self.stats['total_requests'] += 1
        
        if ok:
            try:
                data = json.loads(raw)
                for coin_id in self.sources["crypto"]["symbols"]:
                    if coin_id in data:
                        coin_data = data[coin_id]
                        cryptos.append({
                            "id": coin_id,
                            "name": coin_id.capitalize(),
                            "price_usd": coin_data.get("usd", "N/A"),
                            "24h_volume": coin_data.get("usd_24h_vol", "N/A"),
                            "24h_change": coin_data.get("usd_24h_change", "N/A"),
                            "timestamp": datetime.now().isoformat()
                        })
                        self.stats['successful_requests'] += 1
                        self.stats['data_points'] += 1
                        self.log(f"✅ {coin_id}: ${coin_data.get('usd')} ({coin_data.get('usd_24h_change', 0):.2f}%)")
                    else:
                        self.log(f"⚠️ {coin_id}: 无数据")
                        cryptos.append({"id": coin_id, "name": coin_id.capitalize(), "price_usd": "N/A", "timestamp": datetime.now().isoformat()})
            except Exception as e:
                self.log(f"⚠️ 解析失败: {e}，尝试后备源")
                ok = False
        
        # 后备源（CoinGecko 失败了才走）
        if not ok:
            self.log(f"📊 后备源：Binance（curl代理）...")
            ok2, raw2 = self._curl_get('https://api.binance.com/api/v3/ticker/price?symbols=%5B%22BTCUSDT%22,%22ETHUSDT%22,%22SOLUSDT%22%5D')
            self.stats['total_requests'] += 1
            if ok2:
                try:
                    items = json.loads(raw2)
                    for item in items:
                        sym = item.get('symbol','').replace('USDT','').lower()
                        if sym in self.sources["crypto"]["symbols"]:
                            cryptos.append({
                                "id": sym,
                                "name": sym.capitalize(),
                                "price_usd": float(item.get('price',0)),
                                "24h_volume": "N/A",
                                "24h_change": "N/A",
                                "timestamp": datetime.now().isoformat(),
                                "source": "binance"
                            })
                            self.stats['successful_requests'] += 1
                            self.stats['data_points'] += 1
                            self.log(f"✅ {sym}: ${float(item.get('price',0)):,.2f} (后备:币安)")
                except Exception as e:
                    self.log(f"⚠️ 币安解析失败: {e}")
            else:
                self.stats['failed_requests'] += 1
                self.log(f"❌ CoinGecko+后备均失败: {raw}")
                for coin_id in self.sources["crypto"]["symbols"]:
                    cryptos.append({"id": coin_id, "name": coin_id.capitalize(), "price_usd": "代理断联", "timestamp": datetime.now().isoformat()})
        
        return cryptos
    
    def save_data(self, data: List[Dict], category: str):
        timestamp = datetime.now().strftime("%Y%m%d_%H%M")
        dir_name = category.split("/")[-1] if "/" in category else category

        # [2026-09-30 心跳修复] 空采集守卫。根因: 新浪期货接口对已到期合约(au2606 等)
        # 返回 hq_str_...="" 空串, 主循环 `if '=""' in line: continue` 全部略过, 且不抛异常
        # → 逐符号 fallback 不触发 → futures=[] → 这里把 [] 写进时间戳文件并覆盖 latest.json。
        # 实测 2026-09-30 06:15: latest.json 95B(data:[]), cn_20260930_0615.json 2B, 验证器
        # 报「文件太小 95B」。守卫: data 为空则只记警告、绝不落盘(保护既有好数据)。
        if not data:
            self.log(f"⚠️ {category}: 采集结果为空，跳过落盘(保护既有 latest.json)")
            return

        filepath = f"{self.base_dir}/{category}/{dir_name}_{timestamp}.json"
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        
        latest_path = f"{self.base_dir}/{category}/latest.json"
        with open(latest_path, "w", encoding="utf-8") as f:
            json.dump({
                "updated_at": datetime.now().isoformat(),
                "source": "影掠者·金融",
                "data": data
            }, f, ensure_ascii=False, indent=2)
        
        self.log(f"💾 已保存：{filepath}")
    
    def sync_to_unified_news(self, all_data: dict):
        """同步金融数据到统一新闻库"""
        unified_file = os.path.expanduser("~/.openclaw/workspace/data/news/all_news.json")
        
        try:
            unified_data = {"items": [], "sources": [], "last_updated": ""}
            if os.path.exists(unified_file):
                with open(unified_file, 'r', encoding='utf-8') as f:
                    unified_data = json.load(f)
            
            summary_parts = []
            for category, items in all_data.items():
                if items and len(items) > 0:
                    if isinstance(items[0], dict) and 'price' in items[0]:
                        summary_parts.append(f"{category}: {len(items)}项")
            
            finance_item = {
                "title": f"📊 影掠者金融数据 - {datetime.now().strftime('%Y-%m-%d %H:%M')} ({', '.join(summary_parts)})",
                "source": "影掠者·金融",
                "category": "金融数据",
                "priority": "medium",
                "collected_at": datetime.now().isoformat(),
                "data": all_data,
                "id": f"shadowreaper_finance_{datetime.now().strftime('%Y%m%d_%H%M')}"
            }
            
            unified_data["items"].append(finance_item)
            
            if "影掠者·金融" not in unified_data.get("sources", []):
                unified_data.setdefault("sources", []).append("影掠者·金融")
            
            unified_data["last_updated"] = datetime.now().isoformat()
            
            os.makedirs(os.path.dirname(unified_file), exist_ok=True)
            with open(unified_file, 'w', encoding='utf-8') as f:
                json.dump(unified_data, f, ensure_ascii=False, indent=2)
            
            self.log(f"🔄 已同步金融数据到统一新闻库")
            
        except Exception as e:
            self.log(f"⚠️ 同步到统一新闻库失败: {e}")
    
    def run_full_collection(self):
        self.log("=" * 60)
        self.log("🦞 影掠者·金融 开始采集")
        self.log("📊 数据采集 | 影掠者出，数据归网")
        self.log("=" * 60)
        
        start_time = time.time()
        
        cn_stocks = self.collect_cn_stocks()
        self.save_data(cn_stocks, "stocks/cn")
        
        us_stocks = self.collect_us_stocks()
        self.save_data(us_stocks, "stocks/us")
        
        futures_cn = self.collect_futures_cn()
        self.save_data(futures_cn, "futures/cn")
        
        crypto = self.collect_crypto()
        self.save_data(crypto, "crypto")
        
        all_data = {
            "cn_stocks": cn_stocks,
            "us_stocks": us_stocks,
            "futures_cn": futures_cn,
            "crypto": crypto
        }
        self.sync_to_unified_news(all_data)
        
        elapsed = time.time() - start_time
        
        self.log("=" * 60)
        self.log("✅ 影掠者·金融 采集完成")
        self.log(f"📊 耗时：{elapsed:.2f}秒")
        self.log(f"📊 请求：{self.stats['successful_requests']}/{self.stats['total_requests']}")
        self.log(f"📊 数据点：{self.stats['data_points']}")
        self.log("=" * 60)
        
        return {
            "status": "success",
            "elapsed_seconds": elapsed,
            "stats": self.stats,
            "timestamp": datetime.now().isoformat()
        }


if __name__ == "__main__":
    import subprocess
    
    collector = ShadowReaperFinance(use_stealth=True)
    collector.run_full_collection()
    
    print("\n📊 触发金融数据消化...")
    digest_script = os.path.join(os.path.dirname(__file__), 'financial-digest.py')
    try:
        subprocess.run(['python3', digest_script], timeout=60, check=True)
        print("✅ 金融数据消化完成")
    except Exception as e:
        print(f"⚠️ 金融数据消化失败：{e}")
