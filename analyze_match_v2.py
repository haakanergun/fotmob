import pandas as pd
import numpy as np
from sofascore import process_match
import os

# Claude API için gerekli importlar
# pip install anthropic
try:
    import anthropic
    ANTHROPIC_AVAILABLE = True
except ImportError:
    ANTHROPIC_AVAILABLE = False


def load_prompt_template(version="v4"):
    """
    Prompt şablonunu yükler.
    version: "v4" (Poisson-xG, default), "v3" (Monte Carlo simulation), "v2" (klasik)
    """
    if version == "v3":
        prompt_path = os.path.join(os.path.dirname(__file__), "prompts", "betting_analyst_v3_simulation.md")
    elif version == "v2":
        prompt_path = os.path.join(os.path.dirname(__file__), "prompts", "betting_analyst_v2.md")
    else:
        prompt_path = os.path.join(os.path.dirname(__file__), "prompts", "betting_analyst_v4.md")
    
    with open(prompt_path, "r", encoding="utf-8") as f:
        return f.read()


def generate_predictions_with_claude(prompt_text: str, api_key: str = None):
    """
    Verilen prompt ile Claude API'sine istek gönderir ve sonuçları yazdırır.
    """
    if not ANTHROPIC_AVAILABLE:
        print("Hata: anthropic kütüphanesi yüklü değil.")
        print("Lütfen 'pip install anthropic' ile yükleyin.")
        return None
        
    if not api_key:
        api_key = os.environ.get("ANTHROPIC_API_KEY")
    
    if not api_key:
        print("Hata: ANTHROPIC_API_KEY bulunamadı.")
        print("Lütfen API anahtarınızı environment variable olarak ayarlayın.")
        return None

    try:
        client = anthropic.Anthropic(api_key=api_key)
        
        print("\n=== CLAUDE ANALİZİ BAŞLIYOR ===\n")
        
        # Stream response for real-time output
        with client.messages.stream(
            model="claude-sonnet-4-20250514",
            max_tokens=8192,
            messages=[
                {
                    "role": "user",
                    "content": prompt_text
                }
            ]
        ) as stream:
            full_response = ""
            for text in stream.text_stream:
                print(text, end="", flush=True)
                full_response += text
        
        print("\n\n=== CLAUDE ANALİZİ SONA ERDİ ===")
        return full_response

    except Exception as e:
        print(f"Claude API çağrısı sırasında bir hata oluştu: {e}")
        return None


def calculate_edge(my_prob: float, implied_prob: float) -> float:
    """Edge hesapla (yüzde olarak)"""
    return round((my_prob - implied_prob) * 100, 2)


def implied_to_fair_odds(prob: float) -> float:
    """Olasılığı fair odds'a çevir"""
    if prob <= 0:
        return float('inf')
    return round(1 / prob, 2)


def safe_pct(val):
    """Olasılık değerini yüzde formatına çevir"""
    try:
        return f"{float(val)*100:.1f}%"
    except:
        return str(val)


def safe_int(val, default=0):
    """Değeri güvenli şekilde int'e çevir"""
    try:
        return int(float(val))
    except:
        return default


def format_match_summary(df_match: pd.DataFrame) -> str:
    """Maç özeti oluştur"""
    row = df_match.iloc[0]
    
    # Değerleri güvenli şekilde al
    home_team = row.get('home_team_name', 'N/A')
    away_team = row.get('away_team_name', 'N/A')
    venue = row.get('venue_name', 'N/A')
    venue_city = row.get('venue_city', 'N/A')
    league = row.get('league_name', 'N/A')
    season = row.get('season_name', 'N/A')
    
    home_pos = row.get('home_standing_position', 'N/A')
    home_pts = row.get('home_standing_points', 'N/A')
    away_pos = row.get('away_standing_position', 'N/A')
    away_pts = row.get('away_standing_points', 'N/A')
    
    home_form = row.get('home_form', 'N/A')
    away_form = row.get('away_form', 'N/A')
    
    odds_h = row.get('odds_home', 'N/A')
    odds_d = row.get('odds_draw', 'N/A')
    odds_a = row.get('odds_away', 'N/A')
    
    impl_h = safe_pct(row.get('implied_prob_home', 'N/A'))
    impl_d = safe_pct(row.get('implied_prob_draw', 'N/A'))
    impl_a = safe_pct(row.get('implied_prob_away', 'N/A'))
    
    home_change = safe_int(row.get('odds_home_change', 0))
    draw_change = safe_int(row.get('odds_draw_change', 0))
    away_change = safe_int(row.get('odds_away_change', 0))
    
    home_arrow = '+' if home_change > 0 else ('-' if home_change < 0 else '=')
    draw_arrow = '+' if draw_change > 0 else ('-' if draw_change < 0 else '=')
    away_arrow = '+' if away_change > 0 else ('-' if away_change < 0 else '=')
    
    referee = row.get('referee_name', 'N/A')
    ref_country = row.get('referee_country', 'N/A')
    ref_yellow = row.get('referee_yellow_cards_per_game', 'N/A')
    ref_red = row.get('referee_red_cards_per_game', 'N/A')
    
    h2h_home = row.get('h2h_home_wins', 'N/A')
    h2h_draw = row.get('h2h_draws', 'N/A')
    h2h_away = row.get('h2h_away_wins', 'N/A')
    
    summary = f"""
============================================================
                     MAC OZETI
============================================================
{home_team} vs {away_team}
Venue: {venue} ({venue_city})
League: {league} - {season}

LIG DURUMU:
   Ev: {home_pos}. sira ({home_pts} puan)
   Dep: {away_pos}. sira ({away_pts} puan)

SON FORM:
   Ev: {home_form}
   Dep: {away_form}

BAHIS ORANLARI (1X2):
   Ev Kazanir: {odds_h} (implied: {impl_h})
   Beraberlik: {odds_d} (implied: {impl_d})
   Dep Kazanir: {odds_a} (implied: {impl_a})

ORAN HAREKETI:
   Ev: {home_arrow} | Beraberlik: {draw_arrow} | Deplasman: {away_arrow}

HAKEM: {referee} ({ref_country})
   Mac basina sari kart: {ref_yellow}
   Mac basina kirmizi kart: {ref_red}

H2H (Son 10):
   Ev kazandi: {h2h_home} | Berabere: {h2h_draw} | Dep kazandi: {h2h_away}
============================================================
"""
    return summary


def main(match_id: int, use_claude: bool = False, api_key: str = None):
    """
    Ana analiz fonksiyonu.
    
    Args:
        match_id: SofaScore maç ID'si
        use_claude: True ise Claude API'yi çağır, False ise sadece prompt oluştur
        api_key: Claude API anahtarı (opsiyonel, environment variable'dan da alınabilir)
    """
    print(f"Mac verisi cekiliyor: {match_id}")
    
    try:
        df_match, df_perf, df_lineup = process_match(match_id)
    except Exception as e:
        print(f"process_match fonksiyonu cagirilirken hata olustu: {e}")
        return

    # Pandas ayarları
    pd.set_option('display.max_rows', None)
    pd.set_option('display.max_columns', None)
    pd.set_option('display.width', 2000)
    pd.set_option('display.max_colwidth', None)

    # Maç özetini göster
    print(format_match_summary(df_match))

    # CSV formatına çevir
    df_match_str = df_match.to_csv(index=False)
    df_perf_str = df_perf.to_csv(index=False)
    df_lineup_str = df_lineup.to_csv(index=False)

    # Prompt şablonunu yükle
    prompt_template = load_prompt_template()

    # Veriyi promptla birleştir
    full_prompt = f"""{prompt_template}

---

# MATCH DATA FOR ANALYSIS

## MATCH DETAILS
```csv
{df_match_str}
```

## PERFORMANCE HISTORY
```csv
{df_perf_str}
```

## LINEUPS AND PLAYER STATS
```csv
{df_lineup_str}
```

---

Now analyze this match data and provide your betting recommendations following the framework above.
"""

    if use_claude:
        # Claude API'yi çağır
        print("\nClaude API'sine istek gonderiliyor...")
        response = generate_predictions_with_claude(full_prompt, api_key)
        
        if response:
            # Yanıtı dosyaya kaydet
            output_file = f"analysis_{match_id}.md"
            with open(output_file, "w", encoding="utf-8") as f:
                f.write(f"# Match Analysis: {match_id}\n\n")
                f.write(format_match_summary(df_match))
                f.write("\n\n---\n\n")
                f.write(response)
            print(f"\nAnaliz kaydedildi: {output_file}")
    else:
        # Sadece promptu göster
        print("\n=== OLUSTURULAN PROMPT ===\n")
        print(full_prompt[:3000])  # İlk 3000 karakter
        print(f"\n... [prompt devam ediyor, toplam {len(full_prompt)} karakter] ...")
        print("\n=== PROMPT SONU ===\n")
        
        # Promptu dosyaya kaydet
        prompt_file = f"prompt_{match_id}.txt"
        with open(prompt_file, "w", encoding="utf-8") as f:
            f.write(full_prompt)
        print(f"Prompt kaydedildi: {prompt_file}")


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Football Match Betting Analyzer")
    parser.add_argument("match_id", type=int, help="SofaScore match ID")
    parser.add_argument("--claude", action="store_true", help="Use Claude API for analysis")
    parser.add_argument("--api-key", type=str, help="Claude API key (optional)")
    
    args = parser.parse_args()
    
    main(
        match_id=args.match_id,
        use_claude=args.claude,
        api_key=args.api_key
    )
