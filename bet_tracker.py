"""
Football Betting Tracker - Edge & CLV Tracking System
Profesyonel bahisçilerin kullandığı kayıt sistemi
"""

import pandas as pd
import numpy as np
from datetime import datetime
import os
import json

# Veri dosyası
BETS_FILE = "betting_history.csv"

def initialize_tracker():
    """Tracker dosyasını oluştur (yoksa)"""
    if not os.path.exists(BETS_FILE):
        df = pd.DataFrame(columns=[
            # Maç bilgileri
            'match_id', 'date', 'home_team', 'away_team', 'league',
            # Bahis bilgileri
            'bet_type', 'selection', 'stake', 'odds_at_bet', 'odds_closing',
            # Model tahminleri
            'model_prob', 'implied_prob', 'edge_at_bet',
            # Sonuçlar
            'result', 'profit_loss', 'clv', 'status',
            # Notlar
            'risk_level', 'confidence', 'notes'
        ])
        df.to_csv(BETS_FILE, index=False)
        print(f"✅ Tracker initialized: {BETS_FILE}")
    else:
        print(f"📂 Tracker already exists: {BETS_FILE}")


def add_bet(
    match_id: int,
    date: str,
    home_team: str,
    away_team: str,
    league: str,
    bet_type: str,  # '1X2', 'Over/Under', 'BTTS', 'Player Prop'
    selection: str,  # 'Home Win', 'Under 2.5', 'BTTS Yes', 'Player X Goal'
    stake: float,
    odds_at_bet: float,
    model_prob: float,
    risk_level: str = 'MEDIUM',
    confidence: int = 3,
    notes: str = ''
):
    """Yeni bahis ekle"""
    df = pd.read_csv(BETS_FILE)
    
    # Edge hesapla
    implied_prob = 1 / odds_at_bet
    edge_at_bet = (model_prob - implied_prob) * 100
    
    new_bet = {
        'match_id': match_id,
        'date': date,
        'home_team': home_team,
        'away_team': away_team,
        'league': league,
        'bet_type': bet_type,
        'selection': selection,
        'stake': stake,
        'odds_at_bet': odds_at_bet,
        'odds_closing': None,  # Maç başlamadan önce güncelle
        'model_prob': model_prob,
        'implied_prob': round(implied_prob, 4),
        'edge_at_bet': round(edge_at_bet, 2),
        'result': 'PENDING',
        'profit_loss': 0,
        'clv': None,
        'status': 'OPEN',
        'risk_level': risk_level,
        'confidence': confidence,
        'notes': notes
    }
    
    df = pd.concat([df, pd.DataFrame([new_bet])], ignore_index=True)
    df.to_csv(BETS_FILE, index=False)
    
    print(f"""
╔══════════════════════════════════════════════════════════════╗
║                     BET ADDED ✅                              ║
╠══════════════════════════════════════════════════════════════╣
║  {home_team} vs {away_team}
║  Selection: {selection} @ {odds_at_bet}
║  Stake: ${stake:.2f}
║  
║  Model Prob: {model_prob*100:.1f}% | Edge: {edge_at_bet:+.1f}%
║  Risk: {risk_level} | Confidence: {'★' * confidence}{'☆' * (5-confidence)}
╚══════════════════════════════════════════════════════════════╝
""")
    return new_bet


def update_closing_odds(match_id: int, selection: str, closing_odds: float):
    """Closing odds güncelle (maç başlamadan hemen önce)"""
    df = pd.read_csv(BETS_FILE)
    mask = (df['match_id'] == match_id) & (df['selection'] == selection)
    
    if mask.sum() == 0:
        print(f"❌ Bet not found: {match_id} - {selection}")
        return
    
    df.loc[mask, 'odds_closing'] = closing_odds
    
    # CLV hesapla
    odds_at_bet = df.loc[mask, 'odds_at_bet'].values[0]
    clv = ((1/closing_odds) - (1/odds_at_bet)) / (1/odds_at_bet) * 100
    df.loc[mask, 'clv'] = round(clv, 2)
    
    df.to_csv(BETS_FILE, index=False)
    
    print(f"""
📊 CLV Update: {selection}
   Opening: {odds_at_bet} → Closing: {closing_odds}
   CLV: {clv:+.2f}% {'✅ POSITIVE' if clv > 0 else '❌ NEGATIVE'}
""")


def settle_bet(match_id: int, selection: str, won: bool):
    """Bahis sonucunu kaydet"""
    df = pd.read_csv(BETS_FILE)
    mask = (df['match_id'] == match_id) & (df['selection'] == selection)
    
    if mask.sum() == 0:
        print(f"❌ Bet not found: {match_id} - {selection}")
        return
    
    stake = df.loc[mask, 'stake'].values[0]
    odds = df.loc[mask, 'odds_at_bet'].values[0]
    
    if won:
        profit = stake * (odds - 1)
        df.loc[mask, 'result'] = 'WON'
    else:
        profit = -stake
        df.loc[mask, 'result'] = 'LOST'
    
    df.loc[mask, 'profit_loss'] = round(profit, 2)
    df.loc[mask, 'status'] = 'SETTLED'
    
    df.to_csv(BETS_FILE, index=False)
    
    print(f"""
{'🎉 WON!' if won else '❌ Lost'}
   Selection: {selection}
   P/L: ${profit:+.2f}
""")


def get_stats():
    """Genel istatistikleri göster"""
    df = pd.read_csv(BETS_FILE)
    settled = df[df['status'] == 'SETTLED']
    
    if settled.empty:
        print("📊 No settled bets yet.")
        return
    
    total_bets = len(settled)
    wins = len(settled[settled['result'] == 'WON'])
    losses = len(settled[settled['result'] == 'LOST'])
    win_rate = wins / total_bets * 100
    
    total_staked = settled['stake'].sum()
    total_profit = settled['profit_loss'].sum()
    roi = total_profit / total_staked * 100 if total_staked > 0 else 0
    
    avg_edge = settled['edge_at_bet'].mean()
    avg_clv = settled['clv'].mean() if 'clv' in settled.columns else 0
    
    # Edge breakdown
    positive_edge = settled[settled['edge_at_bet'] > 0]
    pe_wins = len(positive_edge[positive_edge['result'] == 'WON'])
    pe_total = len(positive_edge)
    
    print(f"""
╔══════════════════════════════════════════════════════════════╗
║                    BETTING STATISTICS                         ║
╠══════════════════════════════════════════════════════════════╣
║  OVERALL PERFORMANCE
║  ───────────────────
║  Total Bets: {total_bets}
║  Win Rate: {win_rate:.1f}% ({wins}W - {losses}L)
║  Total Staked: ${total_staked:.2f}
║  Total Profit: ${total_profit:+.2f}
║  ROI: {roi:+.2f}%
║
║  EDGE ANALYSIS
║  ─────────────
║  Average Edge at Bet: {avg_edge:+.2f}%
║  Average CLV: {avg_clv:+.2f}%
║  
║  +Edge Bets: {pe_total} ({pe_wins}W = {pe_wins/pe_total*100:.1f}% win rate)
║
║  KEY INSIGHT:
║  {'✅ Positive CLV = Long-term winner!' if avg_clv > 0 else '⚠️ Work on finding better lines'}
╚══════════════════════════════════════════════════════════════╝
""")
    
    return {
        'total_bets': total_bets,
        'win_rate': win_rate,
        'roi': roi,
        'avg_edge': avg_edge,
        'avg_clv': avg_clv,
        'profit': total_profit
    }


def get_edge_performance():
    """Edge bazlı performans analizi"""
    df = pd.read_csv(BETS_FILE)
    settled = df[df['status'] == 'SETTLED']
    
    if settled.empty:
        return
    
    # Edge aralıklarına göre grupla
    bins = [-100, 0, 3, 5, 10, 100]
    labels = ['Negative', '0-3%', '3-5%', '5-10%', '10%+']
    settled['edge_group'] = pd.cut(settled['edge_at_bet'], bins=bins, labels=labels)
    
    print("\n📊 PERFORMANCE BY EDGE SIZE:")
    print("=" * 50)
    
    for group in labels:
        group_df = settled[settled['edge_group'] == group]
        if len(group_df) > 0:
            wins = len(group_df[group_df['result'] == 'WON'])
            total = len(group_df)
            profit = group_df['profit_loss'].sum()
            print(f"  {group:12s}: {wins}/{total} ({wins/total*100:.0f}%) | P/L: ${profit:+.2f}")


# KELLY CRITERION CALCULATOR
def kelly_stake(edge: float, odds: float, bankroll: float, fraction: float = 0.25) -> float:
    """
    Kelly Criterion stake hesapla
    
    Args:
        edge: Edge yüzdesi (örn: 0.06 = %6)
        odds: Decimal odds (örn: 1.75)
        bankroll: Mevcut bakiye
        fraction: Kelly fraksiyonu (0.25 = quarter Kelly, daha güvenli)
    
    Returns:
        Önerilen stake miktarı
    """
    if edge <= 0:
        return 0
    
    # Full Kelly = edge / (odds - 1)
    full_kelly = edge / (odds - 1)
    
    # Fractional Kelly (daha güvenli)
    recommended = full_kelly * fraction * bankroll
    
    # Maximum %5 cap
    max_stake = bankroll * 0.05
    
    return min(recommended, max_stake)


if __name__ == "__main__":
    # Tracker'ı başlat
    initialize_tracker()
    
    # Örnek bahis ekle (Wolves vs Newcastle maçı için)
    print("\n📝 Example: Adding bets from Wolves vs Newcastle analysis")
    
    # Newcastle Win
    add_bet(
        match_id=14025092,
        date="2026-01-18",
        home_team="Wolverhampton",
        away_team="Newcastle United",
        league="Premier League",
        bet_type="1X2",
        selection="Away Win",
        stake=17.50,  # 1000$ bankroll x 1.75%
        odds_at_bet=1.75,
        model_prob=0.599,
        risk_level="MEDIUM",
        confidence=4,
        notes="Massive season gap, Newcastle creators active, Strand Larsen benched"
    )
    
    # Under 2.5
    add_bet(
        match_id=14025092,
        date="2026-01-18",
        home_team="Wolverhampton",
        away_team="Newcastle United",
        league="Premier League",
        bet_type="Over/Under",
        selection="Under 2.5",
        stake=20.00,  # 1000$ bankroll x 2%
        odds_at_bet=2.20,
        model_prob=0.506,
        risk_level="MEDIUM-HIGH",
        confidence=3,
        notes="Wolves attack bottom-tier, Newcastle can win professionally"
    )
    
    # İstatistikleri göster
    print("\n📊 Current Stats:")
    get_stats()
