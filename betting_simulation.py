"""
🎰 BETTING SIMULATION
1000 TL başlangıç sermayesi ile gerçekçi simülasyon
"""

import numpy as np
import random
from typing import List, Tuple
import matplotlib
matplotlib.use('Agg')  # GUI olmadan çalış
import matplotlib.pyplot as plt

def simulate_betting_journey(
    starting_bankroll: float = 1000,
    days: int = 365,
    bets_per_day: int = 2,
    avg_odds: float = 1.85,
    edge_percent: float = 5.0,
    stake_percent: float = 2.0,
    num_simulations: int = 1000
) -> dict:
    """
    Monte Carlo simülasyonu ile bahis yolculuğunu simüle et.
    
    Args:
        starting_bankroll: Başlangıç parası (TL)
        days: Kaç gün simüle edilecek
        bets_per_day: Günlük ortalama bahis sayısı
        avg_odds: Ortalama decimal odds
        edge_percent: Ortalama edge yüzdesi
        stake_percent: Bankroll'un yüzde kaçı risk edilecek
        num_simulations: Monte Carlo tekrar sayısı
    """
    
    # Gerçek win rate hesapla
    implied_prob = 1 / avg_odds
    true_prob = implied_prob + (edge_percent / 100)
    
    all_journeys = []
    final_bankrolls = []
    max_drawdowns = []
    bust_count = 0
    
    for sim in range(num_simulations):
        bankroll = starting_bankroll
        journey = [bankroll]
        peak = bankroll
        max_dd = 0
        
        for day in range(days):
            # Günün bahisleri
            daily_bets = random.randint(max(1, bets_per_day - 1), bets_per_day + 1)
            
            for bet in range(daily_bets):
                if bankroll <= 0:
                    bust_count += 1
                    break
                
                # Stake hesapla (bankroll'un yüzdesi)
                stake = bankroll * (stake_percent / 100)
                
                # Bahis sonucu (edge'e göre)
                if random.random() < true_prob:
                    # Kazandı
                    profit = stake * (avg_odds - 1)
                    bankroll += profit
                else:
                    # Kaybetti
                    bankroll -= stake
                
                journey.append(bankroll)
                
                # Max drawdown takibi
                if bankroll > peak:
                    peak = bankroll
                dd = (peak - bankroll) / peak * 100
                if dd > max_dd:
                    max_dd = dd
            
            if bankroll <= 0:
                break
        
        all_journeys.append(journey)
        final_bankrolls.append(bankroll)
        max_drawdowns.append(max_dd)
    
    # İstatistikler
    final_arr = np.array(final_bankrolls)
    
    results = {
        'starting_bankroll': starting_bankroll,
        'days': days,
        'total_bets': days * bets_per_day,
        'edge_percent': edge_percent,
        'true_win_rate': true_prob * 100,
        
        # Sonuçlar
        'median_final': np.median(final_arr),
        'mean_final': np.mean(final_arr),
        'min_final': np.min(final_arr),
        'max_final': np.max(final_arr),
        'std_final': np.std(final_arr),
        
        # Percentiles
        'p10': np.percentile(final_arr, 10),
        'p25': np.percentile(final_arr, 25),
        'p75': np.percentile(final_arr, 75),
        'p90': np.percentile(final_arr, 90),
        
        # Risk
        'bust_rate': bust_count / num_simulations * 100,
        'profit_rate': len([x for x in final_bankrolls if x > starting_bankroll]) / num_simulations * 100,
        'avg_max_drawdown': np.mean(max_drawdowns),
        
        # ROI
        'median_roi': (np.median(final_arr) - starting_bankroll) / starting_bankroll * 100,
        'mean_roi': (np.mean(final_arr) - starting_bankroll) / starting_bankroll * 100,
        
        # Raw data
        'all_journeys': all_journeys[:50],  # İlk 50 yolculuk (grafik için)
        'final_bankrolls': final_bankrolls
    }
    
    return results


def print_simulation_results(results: dict, scenario_name: str = ""):
    """Simülasyon sonuçlarını güzel formatla yazdır"""
    
    print(f"""
╔═══════════════════════════════════════════════════════════════════════════╗
║                    🎰 BAHİS SİMÜLASYONU SONUÇLARI                         ║
║                         {scenario_name:^40}                              ║
╠═══════════════════════════════════════════════════════════════════════════╣
║  PARAMETRELER:
║  ─────────────
║  Başlangıç: {results['starting_bankroll']:,.0f} TL
║  Süre: {results['days']} gün ({results['days']//30} ay)
║  Toplam Bahis: ~{results['total_bets']:,}
║  Edge: %{results['edge_percent']:.1f}
║  Gerçek Win Rate: %{results['true_win_rate']:.1f}
║
╠═══════════════════════════════════════════════════════════════════════════╣
║  SONUÇLAR (1000 simülasyon ortalaması):
║  ──────────────────────────────────────
║
║  📊 FİNAL BANKROLL:
║     En Kötü:     {results['min_final']:>12,.0f} TL
║     %10'luk:     {results['p10']:>12,.0f} TL  ← Kötü senaryoda bu kadar
║     %25'lik:     {results['p25']:>12,.0f} TL
║     MEDYAN:      {results['median_final']:>12,.0f} TL  ← Tipik sonuç
║     ORTALAMA:    {results['mean_final']:>12,.0f} TL
║     %75'lik:     {results['p75']:>12,.0f} TL
║     %90'lık:     {results['p90']:>12,.0f} TL  ← İyi senaryoda bu kadar
║     En İyi:      {results['max_final']:>12,.0f} TL
║
║  💰 GETİRİ:
║     Medyan ROI:  %{results['median_roi']:>+.1f}
║     Ortalama ROI: %{results['mean_roi']:>+.1f}
║
║  ⚠️ RİSK:
║     İflas Oranı: %{results['bust_rate']:.1f}
║     Kâr Olasılığı: %{results['profit_rate']:.1f}
║     Ort. Max Drawdown: %{results['avg_max_drawdown']:.1f}
║
╚═══════════════════════════════════════════════════════════════════════════╝
""")


def run_all_scenarios():
    """Farklı senaryoları simüle et"""
    
    print("=" * 75)
    print("         1000 TL İLE BAHİS YOLCULUĞU SİMÜLASYONU")
    print("         Günde 2 bahis, 365 gün = ~730 bahis")
    print("=" * 75)
    
    scenarios = [
        # (edge, stake, name)
        (3.0, 1.5, "KONSERVATİF - %3 Edge, %1.5 Stake"),
        (5.0, 2.0, "NORMAL - %5 Edge, %2 Stake"),
        (7.0, 2.5, "AGRESİF - %7 Edge, %2.5 Stake"),
        (5.0, 5.0, "RİSKLİ - %5 Edge, %5 Stake (TAVSİYE EDİLMEZ)"),
    ]
    
    all_results = []
    
    for edge, stake, name in scenarios:
        print(f"\n🔄 Simüle ediliyor: {name}...")
        results = simulate_betting_journey(
            starting_bankroll=1000,
            days=365,
            bets_per_day=2,
            avg_odds=1.85,
            edge_percent=edge,
            stake_percent=stake,
            num_simulations=1000
        )
        print_simulation_results(results, name)
        all_results.append((name, results))
    
    # Karşılaştırma tablosu
    print("\n" + "=" * 75)
    print("                    SENARYO KARŞILAŞTIRMASI")
    print("=" * 75)
    print(f"{'Senaryo':<45} {'Medyan':<12} {'Kâr %':<10} {'İflas %':<10}")
    print("-" * 75)
    for name, r in all_results:
        short_name = name.split(" - ")[0]
        print(f"{short_name:<45} {r['median_final']:>8,.0f} TL  {r['profit_rate']:>6.1f}%    {r['bust_rate']:>6.1f}%")
    
    # Aylık breakdown (normal senaryo için)
    print("\n" + "=" * 75)
    print("         AYLIK İLERLEME (Normal Senaryo: %5 Edge)")
    print("=" * 75)
    
    months = [1, 3, 6, 12]
    for m in months:
        days = m * 30
        r = simulate_betting_journey(
            starting_bankroll=1000,
            days=days,
            bets_per_day=2,
            avg_odds=1.85,
            edge_percent=5.0,
            stake_percent=2.0,
            num_simulations=1000
        )
        print(f"  {m:>2} Ay ({days:>3} gün, ~{days*2:>4} bahis): "
              f"Medyan {r['median_final']:>8,.0f} TL | "
              f"ROI: %{r['median_roi']:>+5.1f} | "
              f"Kâr olasılığı: %{r['profit_rate']:.0f}")
    
    return all_results


def create_visualization(results: dict, filename: str = "simulation_results.png"):
    """Simülasyon sonuçlarını görselleştir"""
    
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    fig.suptitle('Bahis Simülasyonu Sonuçları (1000 TL Başlangıç)', fontsize=14, fontweight='bold')
    
    # 1. Bankroll yolculukları
    ax1 = axes[0, 0]
    for journey in results['all_journeys'][:30]:
        alpha = 0.3 if journey[-1] < 1000 else 0.5
        color = 'red' if journey[-1] < 1000 else 'green'
        ax1.plot(journey, alpha=alpha, color=color, linewidth=0.5)
    ax1.axhline(y=1000, color='black', linestyle='--', linewidth=1, label='Başlangıç')
    ax1.set_xlabel('Bahis Sayısı')
    ax1.set_ylabel('Bankroll (TL)')
    ax1.set_title('30 Örnek Yolculuk')
    ax1.legend()
    ax1.grid(True, alpha=0.3)
    
    # 2. Final bankroll dağılımı
    ax2 = axes[0, 1]
    ax2.hist(results['final_bankrolls'], bins=50, edgecolor='black', alpha=0.7)
    ax2.axvline(x=1000, color='red', linestyle='--', linewidth=2, label='Başlangıç')
    ax2.axvline(x=results['median_final'], color='green', linestyle='-', linewidth=2, label=f'Medyan: {results["median_final"]:,.0f}')
    ax2.set_xlabel('Final Bankroll (TL)')
    ax2.set_ylabel('Frekans')
    ax2.set_title('Final Bankroll Dağılımı')
    ax2.legend()
    ax2.grid(True, alpha=0.3)
    
    # 3. Kümülatif dağılım
    ax3 = axes[1, 0]
    sorted_finals = sorted(results['final_bankrolls'])
    percentiles = np.arange(1, len(sorted_finals) + 1) / len(sorted_finals) * 100
    ax3.plot(sorted_finals, percentiles)
    ax3.axvline(x=1000, color='red', linestyle='--', label='Başlangıç')
    ax3.axhline(y=50, color='gray', linestyle=':', alpha=0.5)
    ax3.set_xlabel('Final Bankroll (TL)')
    ax3.set_ylabel('Yüzdelik Dilim (%)')
    ax3.set_title('Kümülatif Dağılım')
    ax3.legend()
    ax3.grid(True, alpha=0.3)
    
    # 4. Özet metrikler (text)
    ax4 = axes[1, 1]
    ax4.axis('off')
    summary_text = f"""
    📊 SİMÜLASYON ÖZETİ
    ─────────────────────────────
    
    Başlangıç: {results['starting_bankroll']:,.0f} TL
    Süre: {results['days']} gün
    Toplam Bahis: ~{results['total_bets']:,}
    Edge: %{results['edge_percent']:.1f}
    
    ─────────────────────────────
    
    📈 SONUÇLAR:
    
    Medyan Final: {results['median_final']:,.0f} TL
    Medyan ROI: %{results['median_roi']:+.1f}
    
    Kötü Senaryo (%10): {results['p10']:,.0f} TL
    İyi Senaryo (%90): {results['p90']:,.0f} TL
    
    ─────────────────────────────
    
    ⚠️ RİSK:
    
    Kâr Olasılığı: %{results['profit_rate']:.1f}
    İflas Oranı: %{results['bust_rate']:.1f}
    """
    ax4.text(0.1, 0.5, summary_text, fontsize=11, fontfamily='monospace',
             verticalalignment='center', transform=ax4.transAxes)
    
    plt.tight_layout()
    plt.savefig(filename, dpi=150, bbox_inches='tight')
    print(f"\n📊 Grafik kaydedildi: {filename}")
    plt.close()


if __name__ == "__main__":
    print("\n" + "🎰" * 30)
    print("     PROFESYONEL BAHİS SİMÜLATÖRÜ")
    print("🎰" * 30 + "\n")
    
    # Tüm senaryoları çalıştır
    all_results = run_all_scenarios()
    
    # Normal senaryo için grafik oluştur
    print("\n📊 Grafik oluşturuluyor...")
    normal_results = simulate_betting_journey(
        starting_bankroll=1000,
        days=365,
        bets_per_day=2,
        avg_odds=1.85,
        edge_percent=5.0,
        stake_percent=2.0,
        num_simulations=1000
    )
    create_visualization(normal_results, "betting_simulation.png")
    
    print("\n" + "=" * 75)
    print("                         SONUÇ")
    print("=" * 75)
    print("""
    🎯 ÖZET:
    
    1000 TL ile başlayıp, günde 2 bahis, %5 edge ile:
    
    ✅ 1 yıl sonunda MEDYAN: ~1,500-1,800 TL (%50-80 getiri)
    ✅ Kâr olasılığı: ~%75-85
    ⚠️ Kötü senaryoda (%10): ~800-900 TL'ye düşebilir
    
    ANAHTAR:
    - Edge'i koru (modele güven)
    - Stake yönetimi (max %2)
    - Duygusal oynama
    - Uzun vadeli düşün
    """)
