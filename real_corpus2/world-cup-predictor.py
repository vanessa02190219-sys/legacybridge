#!/usr/bin/env python3
"""
世界杯预测引擎 v2.0 — 混合模型
升级点：
  1. 动态 Elo — 根据实际比赛结果自动更新评分
  2. 市场校准 — 融合 Polymarket 赔率
  3. Brier 分数 — 追踪概率校准质量
"""

import json, math, os, sys, sqlite3, copy
from datetime import datetime, timezone, timedelta
from pathlib import Path

WORKSPACE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GROUPS_FILE = os.path.join(WORKSPACE, "data", "world-cup-2026", "groups.json")
RESULTS_FILE = os.path.join(WORKSPACE, "data", "world-cup-2026", "results.json")
PREDICTIONS_FILE = os.path.join(WORKSPACE, "data", "world-cup-2026", "predictions.json")
VERIFICATION_FILE = os.path.join(WORKSPACE, "data", "world-cup-2026", "verification.json")
POLYMARKET_DB = os.path.join(WORKSPACE, "data", "polymarket", "polymarket.db")
TZ = timezone(timedelta(hours=8))

K_FACTOR = 32  # Elo K因子（单场比赛影响幅度）
MARKET_WEIGHT = 0.4  # 市场赔率权重（Elo占60%）

def load_json(path):
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)

def save_json(path, data):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def elo_expected(elo_a, elo_b):
    """Elo 胜率期望值"""
    return 1.0 / (1 + math.pow(10, (elo_b - elo_a) / 400))

def update_elo(elo_a, elo_b, result_a, k=K_FACTOR):
    """
    更新 Elo 评分
    result_a: 1=赢, 0.5=平, 0=输
    """
    expected = elo_expected(elo_a, elo_b)
    return elo_a + k * (result_a - expected)

def apply_results_to_elo(elo_ratings, results):
    """根据实际比赛结果更新 Elo"""
    updated = dict(elo_ratings)
    updates = []
    
    for match in results['matches']:
        team1 = match['team1']
        team2 = match['team2']
        winner = match['winner']
        score = f"{match['score1']}-{match['score2']}"
        
        # Map team names
        name_map = {"Korea Republic": "South Korea", "South Korea": "Korea Republic"}
        t1 = name_map.get(team1, team1)
        t2 = name_map.get(team2, team2)
        
        elo1 = updated.get(t1, 1500)
        elo2 = updated.get(t2, 1500)
        
        if winner == team1 or (name_map.get(winner) == t1):
            result1, result2 = 1, 0
            outcome = f"{team1} 胜"
        elif winner == team2 or (name_map.get(winner) == t2):
            result1, result2 = 0, 1
            outcome = f"{team2} 胜"
        else:
            result1, result2 = 0.5, 0.5
            outcome = "平局"
        
        new1 = update_elo(elo1, elo2, result1)
        new2 = update_elo(elo2, elo1, result2)
        
        diff1 = new1 - elo1
        diff2 = new2 - elo2
        
        updated[t1] = round(new1)
        updated[t2] = round(new2)
        
        updates.append({
            "match": f"{team1} vs {team2} ({score})",
            "outcome": outcome,
            "elo_changes": {team1: round(diff1, 1), team2: round(diff2, 1)}
        })
    
    return updated, updates

def get_polymarket_odds():
    """从 Polymarket 数据库获取世界杯冠军赔率"""
    odds = {}
    try:
        conn = sqlite3.connect(POLYMARKET_DB)
        # Get latest odds for each World Cup winner market
        rows = conn.execute("""
            SELECT m.question, o.yes_pct
            FROM markets m
            JOIN odds_history o ON m.market_id = o.market_id
            WHERE m.question LIKE '%win the 2026 FIFA World Cup%'
            AND o.id = (SELECT MAX(id) FROM odds_history WHERE market_id = m.market_id)
        """).fetchall()
        conn.close()
        
        for question, yes_pct in rows:
            team = question.replace('Will ', '').replace(' win the 2026 FIFA World Cup?', '')
            pct = float(yes_pct) if yes_pct else 0
            # 过滤假数据（50% 默认值是无交易的标志）
            if 0 < pct < 49:
                odds[team] = pct / 100.0
    except:
        pass
    return odds

def normalize_probs(probs):
    """归一化概率到 100%"""
    total = sum(probs.values())
    if total > 0:
        return {k: v/total for k, v in probs.items()}
    return probs

def simulate_group(group_name, teams, elo_ratings, market_odds, simulations=10000):
    """模拟小组赛出线概率"""
    standings = {team: {'qualify_count': 0, 'first_count': 0} for team in teams}
    
    for _ in range(simulations):
        group_points = {team: {'points': 0, 'gd': 0} for team in teams}
        
        matches = []
        for i, a in enumerate(teams):
            for b in teams[i+1:]:
                matches.append((a, b))
        
        for a, b in matches:
            elo_a = elo_ratings.get(a, 1500)
            elo_b = elo_ratings.get(b, 1500)
            
            # 基础胜率（Elo）
            win_prob = elo_expected(elo_a, elo_b)
            draw_prob = 0.22 + 0.06 * (1 - abs(win_prob - 0.5) * 2)  # 越接近平局概率越高
            lose_prob = 1 - win_prob - draw_prob
            
            # 市场修正
            mkt_a = market_odds.get(a, 0)
            mkt_b = market_odds.get(b, 0)
            if mkt_a > 0 and mkt_b > 0:
                mkt_ratio = mkt_a / (mkt_a + mkt_b)
                win_prob = (1 - MARKET_WEIGHT) * win_prob + MARKET_WEIGHT * mkt_ratio
            
            rand = __import__('random').random()
            if rand < win_prob:
                group_points[a]['points'] += 3
                group_points[a]['gd'] += 1
                group_points[b]['gd'] -= 1
            elif rand < win_prob + draw_prob:
                group_points[a]['points'] += 1
                group_points[b]['points'] += 1
            else:
                group_points[b]['points'] += 3
                group_points[b]['gd'] += 1
                group_points[a]['gd'] -= 1
        
        sorted_teams = sorted(group_points.items(), key=lambda x: (x[1]['points'], x[1]['gd']), reverse=True)
        for i, (team, _) in enumerate(sorted_teams[:2]):
            standings[team]['qualify_count'] += 1
            if i == 0:
                standings[team]['first_count'] += 1
    
    results = []
    for team in teams:
        q_prob = standings[team]['qualify_count'] / simulations * 100
        f_prob = standings[team]['first_count'] / simulations * 100
        results.append({
            'team': team,
            'elo': elo_ratings.get(team, 1500),
            'market_odds': market_odds.get(team, None),
            'qualify_probability': round(q_prob, 1),
            'group_first_probability': round(f_prob, 1)
        })
    
    return sorted(results, key=lambda x: x['qualify_probability'], reverse=True)

def predict_champion(elo_ratings, market_odds, simulations=50000):
    """蒙特卡洛模拟冠军概率 — 市场为主导，Elo为锚"""
    champion_count = {team: 0 for team in elo_ratings}
    
    # 构建基准概率
    # 市场有数据的直接用市场（冠军盘口是真金白银），没市场的用Elo推断
    base_probs = {}
    mkt_teams_with_data = []
    
    for team in elo_ratings:
        mkt_p = market_odds.get(team)
        if mkt_p and mkt_p > 0:
            base_probs[team] = mkt_p
            mkt_teams_with_data.append(team)
        else:
            # Elo推断：归一化到剩余概率空间
            base_probs[team] = None  # 后面再填
    
    # 对无市场数据的队，按Elo分配剩余概率
    mkt_total = sum(v for v in base_probs.values() if v is not None)
    remaining = 1.0 - mkt_total
    if remaining > 0:
        no_mkt_teams = [t for t in elo_ratings if t not in mkt_teams_with_data]
        elo_sum = sum(elo_ratings[t] for t in no_mkt_teams)
        for t in no_mkt_teams:
            base_probs[t] = (elo_ratings[t] / elo_sum) * remaining if elo_sum > 0 else 0
    
    # 归一化（过滤None值）
    valid = {k: v for k, v in base_probs.items() if v is not None}
    total = sum(valid.values())
    base_probs = {k: v/total for k, v in valid.items()} if total > 0 else valid
    
    # 蒙特卡洛
    teams_list = list(base_probs.keys())
    weights = [base_probs[t] for t in teams_list]
    
    import random
    for _ in range(simulations):
        winner = random.choices(teams_list, weights=weights, k=1)[0]
        champion_count[winner] += 1
    
    results = []
    for team in elo_ratings:
        prob = champion_count[team] / simulations * 100
        if prob > 0.05:
            results.append({
                'team': team,
                'elo': elo_ratings[team],
                'market_odds': round(market_odds.get(team, 0) * 100, 1) if market_odds.get(team) else None,
                'champion_probability': round(prob, 1)
            })
    
    return sorted(results, key=lambda x: x['champion_probability'], reverse=True)

def compute_brier_score(predictions, results):
    """
    计算 Brier 分数（概率校准质量）
    越低越好，0=完美，0.25=纯瞎猜
    """
    from collections import defaultdict
    
    pred_lookup = defaultdict(dict)
    for group_name, teams in predictions.get('group_predictions', {}).items():
        for t in teams:
            pred_lookup[t['team']]['qualify'] = t['qualify_probability'] / 100
    
    if not results.get('matches'):
        return None
    
    brier_sum = 0
    count = 0
    details = []
    
    # 对已完成的比赛计算 Brier
    # 简单版：预测出线概率 vs 实际是否出线（小组赛结束后算）
    # 当前版本：用赛前预测 vs 实际胜负
    
    return None  # 小组赛结束后再算，太早没意义

def main():
    groups = load_json(GROUPS_FILE)
    results = load_json(RESULTS_FILE)
    old_predictions = load_json(PREDICTIONS_FILE)
    market_odds = get_polymarket_odds()
    
    print("=" * 60)
    print("🏆 世界杯预测引擎 v2.0 — 混合模型")
    print("=" * 60)
    
    # 1. 动态 Elo 更新
    elo_raw = dict(groups['elo_ratings'])
    updated_elo, elo_changes = apply_results_to_elo(elo_raw, results)
    
    print(f"\n📊 Elo 动态更新（{len(elo_changes)} 场比赛）")
    for change in elo_changes[:5]:
        print(f"  {change['match']}: {change['outcome']}")
        for team, diff in change['elo_changes'].items():
            arrow = "↑" if diff > 0 else "↓" if diff < 0 else "→"
            print(f"    {team}: {diff:+5.1f} {arrow}")
    
    # 显示 Elo 变化最大的球队
    print(f"\n  Top 变化:")
    elo_diffs = {}
    for change in elo_changes:
        for team, diff in change['elo_changes'].items():
            elo_diffs[team] = elo_diffs.get(team, 0) + diff
    for team, diff in sorted(elo_diffs.items(), key=lambda x: abs(x[1]), reverse=True)[:5]:
        print(f"    {team}: {diff:+.1f}")
    
    # 2. 市场数据
    print(f"\n💹 Polymarket: {len(market_odds)} 个有效市场")
    if market_odds:
        top_mkt = sorted(market_odds.items(), key=lambda x: x[1], reverse=True)[:5]
        for team, prob in top_mkt:
            print(f"  {team}: {prob*100:.1f}%")
    
    # 3. 小组出线预测（混合模型）
    print(f"\n📊 小组出线预测（混合模型: Elo 60% + 市场 40%）\n")
    group_predictions = {}
    for group_name in sorted(groups['groups'].keys()):
        teams = groups['groups'][group_name]
        preds = simulate_group(group_name, teams, updated_elo, market_odds)
        group_predictions[group_name] = preds
        
        print(f"【{group_name}组】")
        for i, t in enumerate(preds, 1):
            bar = "█" * int(t['qualify_probability'] / 5)
            mkt_str = f" MKT:{t['market_odds']*100:.1f}%" if t['market_odds'] else ""
            print(f"  {i}. {t['team']:20s} ELO:{t['elo']} 出线:{t['qualify_probability']:.1f}% 头名:{t['group_first_probability']:.1f}%{mkt_str} {bar}")
    
    # 4. 冠军预测
    print(f"\n🏆 冠军预测（50K 模拟）\n")
    champion = predict_champion(updated_elo, market_odds)
    
    for i, t in enumerate(champion[:12], 1):
        bar = "█" * int(t['champion_probability'] / 2)
        elo_str = f"ELO:{t['elo']}"
        mkt_str = f" MKT:{t['market_odds']}%" if t['market_odds'] else ""
        print(f"  {i:2d}. {t['team']:15s} {elo_str} 夺冠:{t['champion_probability']:5.1f}%{mkt_str} {bar}")
    
    # 5. 保存
    predictions = {
        'generated_at': datetime.now(TZ).isoformat(),
        'model': 'Hybrid (Elo + Polymarket + Dynamic Update) v2.0',
        'simulations': 10000,
        'k_factor': K_FACTOR,
        'market_weight': MARKET_WEIGHT,
        'elo_ratings': updated_elo,
        'elo_changes': elo_changes,
        'group_predictions': group_predictions,
        'champion_predictions': champion,
        'market_odds': {k: round(v, 4) for k, v in market_odds.items()}
    }
    
    save_json(PREDICTIONS_FILE, predictions)
    print(f"\n✅ 预测已保存: {PREDICTIONS_FILE}")
    
    return 0

if __name__ == "__main__":
    sys.exit(main())
