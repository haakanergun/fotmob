"""
Football Match Betting Analyzer - Web UI
Streamlit ile basit bir arayüz
"""

import streamlit as st
import pandas as pd
import io
import sys
from contextlib import redirect_stdout
from sofascore import process_match
import os

# Sayfa ayarları
st.set_page_config(
    page_title="⚽ Football Betting Analyzer",
    page_icon="⚽",
    layout="wide"
)

# CSS
st.markdown("""
<style>
    .main-header {
        font-size: 2.5rem;
        font-weight: bold;
        text-align: center;
        color: #1f77b4;
        margin-bottom: 1rem;
    }
    .stTextArea textarea {
        font-family: 'Consolas', 'Monaco', monospace;
        font-size: 12px;
    }
    .metric-box {
        background-color: #f0f2f6;
        border-radius: 10px;
        padding: 20px;
        margin: 10px 0;
    }
</style>
""", unsafe_allow_html=True)

def load_prompt_template(version="v4"):
    """
    Prompt şablonunu yükle
    version: "v4" (Poisson-xG, default), "v3" (Monte Carlo simulation), "v2" (classic)
    """
    if version == "v4":
        prompt_path = os.path.join(os.path.dirname(__file__), "prompts", "betting_analyst_v4.md")
    elif version == "v3":
        prompt_path = os.path.join(os.path.dirname(__file__), "prompts", "betting_analyst_v3_simulation.md")
    else:
        prompt_path = os.path.join(os.path.dirname(__file__), "prompts", "betting_analyst_v2.md")
    
    try:
        with open(prompt_path, "r", encoding="utf-8") as f:
            return f.read()
    except:
        return "# Prompt template not found"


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
    if df_match.empty:
        return "No match data available"
    
    row = df_match.iloc[0]
    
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
    
    summary = f"""
╔══════════════════════════════════════════════════════════════╗
║                        MATCH SUMMARY                          ║
╠══════════════════════════════════════════════════════════════╣
║  {home_team} vs {away_team}
║  🏟️ {venue} ({venue_city})
║  🏆 {league} - {season}
╠══════════════════════════════════════════════════════════════╣
║  STANDINGS:
║    Home: {home_pos}. position ({home_pts} points)
║    Away: {away_pos}. position ({away_pts} points)
║
║  RECENT FORM:
║    Home: {home_form}
║    Away: {away_form}
║
║  BETTING ODDS (1X2):
║    Home Win: {odds_h} (implied: {impl_h})
║    Draw: {odds_d} (implied: {impl_d})
║    Away Win: {odds_a} (implied: {impl_a})
╚══════════════════════════════════════════════════════════════╝
"""
    return summary


def generate_full_prompt(match_id: int, version: str = "v3"):
    """Maç ID'si için tam prompt oluştur"""
    
    # Veriyi çek
    with st.spinner(f"🔄 Fetching data for match {match_id}..."):
        try:
            df_match, df_perf, df_lineup = process_match(match_id)
        except Exception as e:
            return None, None, None, f"Error: {str(e)}"
    
    # CSV'lere çevir
    df_match_str = df_match.to_csv(index=False)
    df_perf_str = df_perf.to_csv(index=False)
    df_lineup_str = df_lineup.to_csv(index=False)
    
    # Prompt şablonunu yükle
    prompt_template = load_prompt_template(version)
    
    # Tam promptu oluştur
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
    
    return df_match, df_perf, df_lineup, full_prompt


# Ana başlık
st.markdown('<div class="main-header">⚽ Football Betting Analyzer</div>', unsafe_allow_html=True)
st.markdown("---")

# Input bölümü
col1, col2 = st.columns([1, 3])

with col1:
    st.subheader("🔍 Match ID")
    match_id = st.number_input(
        "Enter SofaScore Match ID:",
        min_value=1,
        value=14025092,
        step=1,
        help="You can find the match ID in the SofaScore URL"
    )
    
    st.subheader("🧠 Analysis Mode")
    prompt_version = st.radio(
        "Select prompt version:",
        options=["v4", "v3", "v2"],
        format_func=lambda x: "📊 Poisson-xG Analyst (v4)" if x == "v4" else ("🔮 Monte Carlo Simulation (v3)" if x == "v3" else "📋 Classic Analysis (v2)"),
        help="v4: League-tier calibrated Poisson-xG model (recommended)\nv3: Mental simulation approach\nv2: Classic statistical analysis"
    )
    
    analyze_btn = st.button("🚀 Analyze Match", type="primary", use_container_width=True)

with col2:
    st.subheader("ℹ️ How to find Match ID")
    st.info("""
    1. Go to [SofaScore.com](https://www.sofascore.com)
    2. Click on a match
    3. Copy the number from the URL (e.g., sofascore.com/match/**14025092**)
    """)

st.markdown("---")

# Analiz bölümü
if analyze_btn:
    df_match, df_perf, df_lineup, result = generate_full_prompt(match_id, prompt_version)
    
    if df_match is not None:
        # Maç özeti
        st.subheader("📊 Match Summary")
        match_summary = format_match_summary(df_match)
        st.code(match_summary, language=None)
        
        # Tab'lar
        tab1, tab2, tab3, tab4 = st.tabs(["📋 Full Prompt", "🏠 Match Details", "📈 Performance", "👥 Lineups"])
        
        with tab1:
            mode_label = "🔮 Monte Carlo Simulation" if prompt_version == "v3" else "📊 Classic Analysis"
            st.subheader(f"Full Prompt for Claude/GPT ({mode_label})")
            st.caption("Click the copy icon (📋) on the right to copy the full prompt →")
            
            # st.code ile otomatik kopyalama butonu
            st.code(result, language=None)
            
            # Ayrıca indirme butonu
            st.download_button(
                label="📥 Download Prompt as TXT",
                data=result,
                file_name=f"prompt_{match_id}.txt",
                mime="text/plain"
            )
        
        with tab2:
            st.subheader("Match Details")
            st.dataframe(df_match.T, use_container_width=True)
        
        with tab3:
            st.subheader("Performance History")
            # Home ve Away takımları ayır
            if not df_perf.empty:
                home_team = df_match.iloc[0].get('home_team_name', 'Home')
                away_team = df_match.iloc[0].get('away_team_name', 'Away')
                
                # Kolon seçimi
                display_cols = ['event_id', 'home_team_name', 'away_team_name', 'home_score', 'away_score', 'graph_mean_value', 'graph_pos_share']
                available_cols = [c for c in display_cols if c in df_perf.columns]
                
                st.dataframe(df_perf[available_cols], use_container_width=True)
        
        with tab4:
            st.subheader("Lineups & Player Stats")
            if not df_lineup.empty:
                # Takım filtresi
                teams = df_lineup['team'].unique().tolist() if 'team' in df_lineup.columns else []
                selected_team = st.selectbox("Select Team:", ["All"] + teams)
                
                if selected_team != "All":
                    filtered_df = df_lineup[df_lineup['team'] == selected_team]
                else:
                    filtered_df = df_lineup
                
                # Önemli kolonlar
                key_cols = ['team', 'player_name', 'position', 'stat_goals', 'stat_assists', 
                           'stat_rating', 'per90_goals', 'per90_shots', 'form_last5_avg_rating']
                available_key_cols = [c for c in key_cols if c in filtered_df.columns]
                
                st.dataframe(filtered_df[available_key_cols], use_container_width=True)
        
        st.success(f"✅ Analysis complete! Prompt length: {len(result):,} characters")
        
    else:
        st.error(f"❌ {result}")

# Kelly Calculator Section
st.markdown("---")
st.markdown("## 🎰 Kelly Criterion Calculator")

kelly_col1, kelly_col2, kelly_col3 = st.columns([1, 1, 2])

with kelly_col1:
    probability = st.number_input(
        "Your Probability (%)",
        min_value=1.0,
        max_value=99.0,
        value=55.0,
        step=1.0,
        help="Enter your estimated probability of winning (from model output)"
    )

with kelly_col2:
    odds = st.number_input(
        "Market Odds (Decimal)",
        min_value=1.01,
        max_value=100.0,
        value=2.00,
        step=0.05,
        help="Enter the decimal odds from the betting site"
    )

with kelly_col3:
    bankroll = st.number_input(
        "Your Bankroll (TL)",
        min_value=100.0,
        max_value=1000000.0,
        value=1000.0,
        step=100.0,
        help="Enter your total bankroll"
    )

# Kelly Hesaplama
prob = probability / 100
implied_prob = 1 / odds
edge = prob - implied_prob

# Fair odds
fair_odds = 1 / prob if prob > 0 else 0

# Kelly formula: (bp - q) / b where b = odds - 1, p = prob, q = 1 - prob
b = odds - 1
q = 1 - prob
kelly_full = (b * prob - q) / b if b > 0 else 0
kelly_full = max(0, kelly_full)  # Can't be negative

kelly_quarter = kelly_full * 0.25
kelly_half = kelly_full * 0.5

# Display results
st.markdown("### 📊 Results")

result_col1, result_col2, result_col3, result_col4 = st.columns(4)

with result_col1:
    st.metric("Edge", f"{edge*100:+.2f}%", delta=None)
    if edge > 0:
        st.success("✅ Positive Edge")
    else:
        st.error("❌ No Edge")

with result_col2:
    st.metric("Fair Odds", f"{fair_odds:.2f}")
    if odds >= fair_odds:
        st.success("✅ Value Bet")
    else:
        st.warning("⚠️ Below Fair")

with result_col3:
    st.metric("Full Kelly", f"{kelly_full*100:.1f}%")
    st.caption(f"= {bankroll * kelly_full:.2f} TL")

with result_col4:
    st.metric("1/4 Kelly (Recommended)", f"{kelly_quarter*100:.2f}%")
    st.caption(f"= {bankroll * kelly_quarter:.2f} TL")

# Recommendation box
if edge > 0:
    st.markdown(f"""
    ### 🎯 Betting Recommendation
    
    | Metric | Value |
    |--------|-------|
    | **Your Probability** | {probability:.1f}% |
    | **Market Odds** | {odds:.2f} |
    | **Implied Probability** | {implied_prob*100:.1f}% |
    | **Edge** | **{edge*100:+.2f}%** |
    | **Fair Odds** | {fair_odds:.2f} |
    
    | Kelly Type | % of Bankroll | Amount (TL) |
    |------------|---------------|-------------|
    | Full Kelly | {kelly_full*100:.1f}% | {bankroll * kelly_full:.2f} TL |
    | 1/2 Kelly | {kelly_half*100:.2f}% | {bankroll * kelly_half:.2f} TL |
    | **1/4 Kelly (Safe)** | **{kelly_quarter*100:.2f}%** | **{bankroll * kelly_quarter:.2f} TL** |
    
    ✅ **Recommendation**: Bet **{bankroll * kelly_quarter:.2f} TL** (1/4 Kelly)
    """)
    
    # Odds threshold
    green_threshold = fair_odds * 1.10
    st.markdown(f"""
    ### 🚦 Odds Thresholds
    
    | Zone | Odds Range | Action |
    |------|------------|--------|
    | 🟢 Green | ≥ {green_threshold:.2f} | BET with confidence |
    | 🟡 Yellow | {fair_odds:.2f} - {green_threshold:.2f} | Consider small stake |
    | 🔴 Red | < {fair_odds:.2f} | PASS |
    
    Current odds **{odds:.2f}** is in **{"🟢 GREEN" if odds >= green_threshold else "🟡 YELLOW" if odds >= fair_odds else "🔴 RED"}** zone
    """)
else:
    st.markdown(f"""
    ### ❌ No Bet Recommendation
    
    | Metric | Value |
    |--------|-------|
    | **Your Probability** | {probability:.1f}% |
    | **Market Odds** | {odds:.2f} |
    | **Implied Probability** | {implied_prob*100:.1f}% |
    | **Edge** | **{edge*100:+.2f}%** (NEGATIVE) |
    | **Fair Odds Needed** | ≥ {fair_odds:.2f} |
    
    ⚠️ **Do not bet!** Your probability ({probability:.1f}%) is lower than the implied probability ({implied_prob*100:.1f}%).
    
    To have value, you need odds of at least **{fair_odds:.2f}** (currently {odds:.2f})
    """)

# Footer
st.markdown("---")
st.markdown("""
<div style='text-align: center; color: #666;'>
    <p>Built with ❤️ for professional betting analysis</p>
    <p>Remember: No edge = No bet</p>
</div>
""", unsafe_allow_html=True)
