"""
Football Betting Analyzer - Flask Application
Professional betting analysis with Kelly Calculator
"""

from flask import Flask, render_template, request, jsonify
from flask.json.provider import DefaultJSONProvider
import pandas as pd
import numpy as np
import os
import math
import requests
import json
from sofascore import process_match
from sofascore_basketball import process_basketball_match


class CustomJSONProvider(DefaultJSONProvider):
    """Custom JSON provider that handles NaN, Infinity, Timestamps"""
    
    @staticmethod
    def default(obj):
        if isinstance(obj, float):
            if math.isnan(obj) or math.isinf(obj):
                return None
        if hasattr(obj, 'isoformat'):  # datetime/Timestamp
            return obj.isoformat()
        if isinstance(obj, (np.integer,)):
            return int(obj)
        if isinstance(obj, (np.floating,)):
            if np.isnan(obj) or np.isinf(obj):
                return None
            return float(obj)
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        return super().default(obj)
    
    def dumps(self, obj, **kwargs):
        kwargs.setdefault('default', self.default)
        kwargs.setdefault('allow_nan', False)
        return json.dumps(obj, **kwargs)


app = Flask(__name__)
app.json = CustomJSONProvider(app)

# Session for API calls
api_session = requests.Session()
api_session.headers.update({
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
})

def load_prompt_template(version="v4"):
    """
    Load prompt template
    version: "v4" (pre-match default), "v2" (legacy), or "live" (in-play)
    """
    if version == "live":
        prompt_path = os.path.join(os.path.dirname(__file__), "prompts", "live_match_analyst.md")
    elif version == "v2":
        prompt_path = os.path.join(os.path.dirname(__file__), "prompts", "betting_analyst_v2.md")
    else:
        prompt_path = os.path.join(os.path.dirname(__file__), "prompts", "betting_analyst_v4.md")
    
    try:
        with open(prompt_path, "r", encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        return f"# Prompt template not found: {e}"


def load_basketball_prompt_template(version="prematch"):
    """
    Load basketball prompt template
    version: "prematch" or "live"
    """
    if version == "live":
        prompt_path = os.path.join(os.path.dirname(__file__), "prompts", "basketball_live_analyst.md")
    else:
        prompt_path = os.path.join(os.path.dirname(__file__), "prompts", "basketball_analyst.md")
    
    try:
        with open(prompt_path, "r", encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        return f"# Basketball prompt template not found: {e}"


def format_match_summary(df_match):
    """Create match summary"""
    if df_match.empty:
        return {}
    
    row = df_match.iloc[0]
    
    def safe_get(key, default='N/A'):
        val = row.get(key, default)
        return val if pd.notna(val) else default
    
    def safe_pct(val):
        try:
            return f"{float(val)*100:.1f}%"
        except:
            return str(val)
    
    return {
        'home_team': safe_get('home_team_name'),
        'away_team': safe_get('away_team_name'),
        'venue': safe_get('venue_name'),
        'venue_city': safe_get('venue_city'),
        'league': safe_get('league_name'),
        'referee': safe_get('referee_name'),
        'referee_yellows': safe_get('referee_yellowCardsPerGame'),
        'referee_reds': safe_get('referee_redCardsPerGame'),
        'odds_home': safe_get('odds_home'),
        'odds_draw': safe_get('odds_draw'),
        'odds_away': safe_get('odds_away'),
        'implied_home': safe_pct(safe_get('implied_prob_home', 0)),
        'implied_draw': safe_pct(safe_get('implied_prob_draw', 0)),
        'implied_away': safe_pct(safe_get('implied_prob_away', 0)),
        'home_position': safe_get('home_standing_position'),
        'away_position': safe_get('away_standing_position'),
        'home_ppg': safe_get('home_standing_ppg'),
        'away_ppg': safe_get('away_standing_ppg'),
        'home_form': safe_get('home_form'),
        'away_form': safe_get('away_form'),
    }


def generate_full_prompt(match_id):
    """Generate full prompt for a match"""
    try:
        df_match, df_perf, df_lineup = process_match(match_id)
        
        prompt_template = load_prompt_template()
        
        df_match_str = df_match.to_csv(index=False)
        df_perf_str = df_perf.to_csv(index=False)
        df_lineup_str = df_lineup.to_csv(index=False)
        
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
        
        summary = format_match_summary(df_match)
        
        def clean_for_json(df):
            """Replace NaN/inf/Timestamp values for JSON serialization"""
            # First, replace all NaN values at DataFrame level
            df = df.fillna(value=np.nan).replace([np.nan, np.inf, -np.inf], None)
            
            # Then convert to records and clean each value
            records = df.to_dict('records')
            
            def clean_value(x):
                if x is None:
                    return None
                # Check for float nan/inf (Python native)
                if isinstance(x, float):
                    if x != x or x == float('inf') or x == float('-inf'):  # NaN check: NaN != NaN
                        return None
                    return x
                # Handle numpy types
                if isinstance(x, (np.floating, np.float64, np.float32)):
                    if np.isnan(x) or np.isinf(x):
                        return None
                    return float(x)
                if isinstance(x, (np.integer, np.int64, np.int32)):
                    return int(x)
                # Handle Timestamp/datetime
                if hasattr(x, 'isoformat'):
                    return x.isoformat()
                # Handle pandas NA
                if pd.isna(x):
                    return None
                return x
            
            cleaned_records = []
            for record in records:
                cleaned_record = {k: clean_value(v) for k, v in record.items()}
                cleaned_records.append(cleaned_record)
            
            return cleaned_records
        
        match_records = clean_for_json(df_match)
        perf_records = clean_for_json(df_perf)
        lineup_records = clean_for_json(df_lineup)
        
        return {
            'success': True,
            'prompt': full_prompt,
            'summary': summary,
            'match_data': match_records,
            'perf_data': perf_records,
            'lineup_data': lineup_records,
            'prompt_length': len(full_prompt)
        }
        
    except Exception as e:
        import traceback
        return {
            'success': False,
            'error': str(e),
            'traceback': traceback.format_exc()
        }


def calculate_kelly(probability, odds, bankroll):
    """Calculate Kelly Criterion"""
    prob = probability / 100
    implied_prob = 1 / odds
    edge = prob - implied_prob
    fair_odds = 1 / prob if prob > 0 else 0
    
    # Kelly formula
    b = odds - 1
    q = 1 - prob
    kelly_full = (b * prob - q) / b if b > 0 else 0
    kelly_full = max(0, kelly_full)
    
    kelly_quarter = kelly_full * 0.25
    kelly_half = kelly_full * 0.5
    
    # Thresholds
    green_threshold = fair_odds * 1.10
    
    if odds >= green_threshold:
        zone = 'green'
    elif odds >= fair_odds:
        zone = 'yellow'
    else:
        zone = 'red'
    
    return {
        'probability': probability,
        'odds': odds,
        'bankroll': bankroll,
        'implied_prob': implied_prob * 100,
        'edge': edge * 100,
        'fair_odds': fair_odds,
        'kelly_full': kelly_full * 100,
        'kelly_half': kelly_half * 100,
        'kelly_quarter': kelly_quarter * 100,
        'stake_full': bankroll * kelly_full,
        'stake_half': bankroll * kelly_half,
        'stake_quarter': bankroll * kelly_quarter,
        'green_threshold': green_threshold,
        'zone': zone,
        'has_edge': edge > 0
    }


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/kelly')
def kelly_page():
    # Redirect to main page - it's now SPA
    return render_template('index.html')


@app.route('/api/analyze', methods=['POST'])
def analyze():
    data = request.get_json()
    match_id = data.get('match_id')
    
    if not match_id:
        return jsonify({'success': False, 'error': 'Match ID required'})
    
    try:
        match_id = int(match_id)
        result = generate_full_prompt(match_id)
        return jsonify(result)
    except ValueError:
        return jsonify({'success': False, 'error': 'Invalid Match ID'})


# =============================================================================
# BASKETBALL ENDPOINTS
# =============================================================================

def generate_basketball_prompt(match_id):
    """Generate full analysis prompt for basketball match."""
    try:
        df_match, df_perf, df_lineup = process_basketball_match(match_id)
        
        if df_match.empty:
            return {
                'success': False,
                'error': 'Could not fetch basketball match data'
            }
        
        # Load prompt template
        prompt_template = load_basketball_prompt_template("prematch")
        
        # Safe format helper
        def fmt(val, decimals=1):
            if val is None or (isinstance(val, float) and (val != val)):
                return 'N/A'
            try:
                return f"{float(val):.{decimals}f}"
            except:
                return str(val)
        
        # Format match summary
        row = df_match.iloc[0]
        summary = {
            'home_team': row.get('home_team_name', 'N/A'),
            'away_team': row.get('away_team_name', 'N/A'),
            'tournament': row.get('tournament_name', 'N/A'),
            'venue': row.get('venue_name', 'N/A'),
            'moneyline_home': row.get('moneyline_home'),
            'moneyline_away': row.get('moneyline_away'),
            'spread_line': row.get('spread_away_line'),
            'total_line': row.get('total_line'),
        }
        
        # Calculate records
        home_l10_wins = int(row.get('home_last10_wins', 0) or 0)
        away_l10_wins = int(row.get('away_last10_wins', 0) or 0)
        
        # Build data section
        data_section = f"""

---

# INPUT DATA

## MATCH INFORMATION
- **Home Team**: {summary['home_team']}
- **Away Team**: {summary['away_team']}
- **Tournament**: {summary['tournament']}
- **Venue**: {summary['venue']}

## BETTING ODDS
| Market | Home | Away |
|--------|------|------|
| Moneyline | {fmt(row.get('moneyline_home'), 2)} | {fmt(row.get('moneyline_away'), 2)} |
| Spread | {fmt(row.get('spread_home_line'))} @ {fmt(row.get('spread_home'), 2)} | {fmt(row.get('spread_away_line'))} @ {fmt(row.get('spread_away'), 2)} |
| Total | O {fmt(row.get('total_line'))} @ {fmt(row.get('total_over'), 2)} | U {fmt(row.get('total_line'))} @ {fmt(row.get('total_under'), 2)} |

## STANDINGS
| Team | Position | Record | Streak |
|------|----------|--------|--------|
| {summary['home_team']} | {row.get('home_position', 'N/A')} | {row.get('home_wins', 0)}-{row.get('home_losses', 0)} | {row.get('home_streak', 'N/A')} |
| {summary['away_team']} | {row.get('away_position', 'N/A')} | {row.get('away_wins', 0)}-{row.get('away_losses', 0)} | {row.get('away_streak', 'N/A')} |

## TEAM SEASON STATISTICS
### {summary['home_team']} (Home)
| Stat | Value |
|------|-------|
| Points Per Game | {fmt(row.get('home_points_per_game'))} |
| Points Against | {fmt(row.get('home_points_against_per_game'))} |
| Rebounds Per Game | {fmt(row.get('home_rebounds_per_game'))} |
| Assists Per Game | {fmt(row.get('home_assists_per_game'))} |
| FG% | {fmt(row.get('home_field_goal_pct'))} |
| 3P% | {fmt(row.get('home_three_point_pct'))} |
| FT% | {fmt(row.get('home_free_throw_pct'))} |

### {summary['away_team']} (Away)
| Stat | Value |
|------|-------|
| Points Per Game | {fmt(row.get('away_points_per_game'))} |
| Points Against | {fmt(row.get('away_points_against_per_game'))} |
| Rebounds Per Game | {fmt(row.get('away_rebounds_per_game'))} |
| Assists Per Game | {fmt(row.get('away_assists_per_game'))} |
| FG% | {fmt(row.get('away_field_goal_pct'))} |
| 3P% | {fmt(row.get('away_three_point_pct'))} |
| FT% | {fmt(row.get('away_free_throw_pct'))} |

## RECENT FORM (Last 10)
| Team | Record | Avg Scored | Avg Conceded | Avg Total |
|------|--------|------------|--------------|-----------|
| {summary['home_team']} | {home_l10_wins}-{10 - home_l10_wins} | {fmt(row.get('home_last10_avg_scored'))} | {fmt(row.get('home_last10_avg_conceded'))} | {fmt(row.get('home_last10_avg_total'))} |
| {summary['away_team']} | {away_l10_wins}-{10 - away_l10_wins} | {fmt(row.get('away_last10_avg_scored'))} | {fmt(row.get('away_last10_avg_conceded'))} | {fmt(row.get('away_last10_avg_total'))} |

## HEAD-TO-HEAD
| H2H Wins | Avg Total |
|----------|-----------|
| {summary['home_team']}: {row.get('h2h_home_wins', 0)} | {fmt(row.get('h2h_avg_total'))} |
| {summary['away_team']}: {row.get('h2h_away_wins', 0)} | |

"""
        
        # Add player season stats as formatted tables
        if not df_lineup.empty:
            # Separate by team
            home_players = df_lineup[df_lineup['team'] == summary['home_team']].copy()
            away_players = df_lineup[df_lineup['team'] == summary['away_team']].copy()
            
            # Sort by PPG
            if 'season_points_per_game' in home_players.columns:
                home_players = home_players.sort_values('season_points_per_game', ascending=False, na_position='last')
                away_players = away_players.sort_values('season_points_per_game', ascending=False, na_position='last')
            
            data_section += f"""
## PLAYER SEASON STATISTICS (For Player Props Analysis)

### {summary['home_team']} - Key Players
| Player | MPG | PPG | RPG | APG | FG% | 3P% | FT% |
|--------|-----|-----|-----|-----|-----|-----|-----|
"""
            for _, p in home_players.head(10).iterrows():
                data_section += f"| {p.get('name', 'N/A')} | {fmt(p.get('season_minutes_per_game'))} | {fmt(p.get('season_points_per_game'))} | {fmt(p.get('season_rebounds_per_game'))} | {fmt(p.get('season_assists_per_game'))} | {fmt(p.get('season_field_goal_pct'))} | {fmt(p.get('season_three_point_pct'))} | {fmt(p.get('season_free_throw_pct'))} |\n"
            
            data_section += f"""
### {summary['away_team']} - Key Players
| Player | MPG | PPG | RPG | APG | FG% | 3P% | FT% |
|--------|-----|-----|-----|-----|-----|-----|-----|
"""
            for _, p in away_players.head(10).iterrows():
                data_section += f"| {p.get('name', 'N/A')} | {fmt(p.get('season_minutes_per_game'))} | {fmt(p.get('season_points_per_game'))} | {fmt(p.get('season_rebounds_per_game'))} | {fmt(p.get('season_assists_per_game'))} | {fmt(p.get('season_field_goal_pct'))} | {fmt(p.get('season_three_point_pct'))} | {fmt(p.get('season_free_throw_pct'))} |\n"
        
        # Add recent performance data
        if not df_perf.empty:
            data_section += "\n## RECENT MATCHES (Last 10 per team)\n```csv\n"
            data_section += df_perf.to_csv(index=False)
            data_section += "```\n"
        
        full_prompt = prompt_template + data_section
        
        # Clean for JSON
        def clean_for_json(df):
            df = df.fillna(value=np.nan).replace([np.nan, np.inf, -np.inf], None)
            records = df.to_dict('records')
            
            def clean_value(x):
                if x is None:
                    return None
                if isinstance(x, float):
                    if x != x or x == float('inf') or x == float('-inf'):
                        return None
                    return x
                if isinstance(x, (np.floating, np.float64, np.float32)):
                    if np.isnan(x) or np.isinf(x):
                        return None
                    return float(x)
                if isinstance(x, (np.integer, np.int64, np.int32)):
                    return int(x)
                if hasattr(x, 'isoformat'):
                    return x.isoformat()
                if pd.isna(x):
                    return None
                return x
            
            return [{k: clean_value(v) for k, v in record.items()} for record in records]
        
        return {
            'success': True,
            'prompt': full_prompt,
            'summary': summary,
            'match_data': clean_for_json(df_match),
            'perf_data': clean_for_json(df_perf),
            'lineup_data': clean_for_json(df_lineup),
            'prompt_length': len(full_prompt)
        }
        
    except Exception as e:
        import traceback
        return {
            'success': False,
            'error': str(e),
            'traceback': traceback.format_exc()
        }


@app.route('/api/analyze/basketball', methods=['POST'])
def analyze_basketball():
    """Analyze basketball match."""
    data = request.get_json()
    match_id = data.get('match_id')
    
    if not match_id:
        return jsonify({'success': False, 'error': 'Match ID required'})
    
    try:
        match_id = int(match_id)
        result = generate_basketball_prompt(match_id)
        return jsonify(result)
    except ValueError:
        return jsonify({'success': False, 'error': 'Invalid Match ID'})


def generate_basketball_live_prompt(live_data, prematch_data=None):
    """Generate live analysis prompt for basketball with historical context."""
    prompt_template = load_basketball_prompt_template("live")
    
    # Extract live data
    teams = live_data.get('teams', {})
    score = live_data.get('score', {})
    status = live_data.get('status', {})
    quarters = live_data.get('quarters', {})
    stats = live_data.get('statistics', {})
    lineups = live_data.get('lineups', {})
    odds = live_data.get('odds', {})
    
    home_team = teams.get('home', {}).get('name', 'Home')
    away_team = teams.get('away', {}).get('name', 'Away')
    home_score = score.get('home', 0)
    away_score = score.get('away', 0)
    
    # Format quarter scores
    quarter_display = ""
    for q in ['q1', 'q2', 'q3', 'q4']:
        q_data = quarters.get(q, {})
        if q_data.get('home') is not None:
            quarter_display += f"| {q.upper()} | {q_data.get('home', '-')} | {q_data.get('away', '-')} |\n"
    
    # Format player stats (live)
    home_players = lineups.get('home', [])
    away_players = lineups.get('away', [])
    
    def format_players(players):
        if not players:
            return "| No data | - | - | - | - | - |"
        lines = []
        for p in sorted(players, key=lambda x: x.get('points', 0), reverse=True)[:10]:
            mins = p.get('seconds_played', 0)
            min_str = f"{mins//60}:{mins%60:02d}" if mins else "0:00"
            lines.append(f"| {p.get('name', 'N/A')} | {p.get('points', 0)} | {p.get('rebounds', 0)} | {p.get('assists', 0)} | {p.get('personal_fouls', 0)} | {min_str} |")
        return "\n".join(lines)
    
    # Format live statistics
    def format_stat(key):
        s = stats.get(key, {})
        return s.get('home', 'N/A'), s.get('away', 'N/A')
    
    # Build live data section
    data_section = f"""

---

# LIVE MATCH DATA

## CURRENT SCORE
**{home_team} {home_score} - {away_score} {away_team}**

Status: {status.get('type', 'Unknown')} - {status.get('description', '')}
Total Points: {home_score + away_score}

## QUARTER SCORES
| Quarter | {home_team} | {away_team} |
|---------|-------------|-------------|
{quarter_display}

## LIVE GAME STATISTICS
| Stat | {home_team} | {away_team} |
|------|-------------|-------------|
| Field Goals | {format_stat('scoring_field_goals')[0]} | {format_stat('scoring_field_goals')[1]} |
| 2-Pointers | {format_stat('scoring_2_pointers')[0]} | {format_stat('scoring_2_pointers')[1]} |
| 3-Pointers | {format_stat('scoring_3_pointers')[0]} | {format_stat('scoring_3_pointers')[1]} |
| Free Throws | {format_stat('scoring_free_throws')[0]} | {format_stat('scoring_free_throws')[1]} |
| Rebounds | {format_stat('other_rebounds')[0]} | {format_stat('other_rebounds')[1]} |
| Assists | {format_stat('other_assists')[0]} | {format_stat('other_assists')[1]} |
| Turnovers | {format_stat('other_turnovers')[0]} | {format_stat('other_turnovers')[1]} |
| Steals | {format_stat('other_steals')[0]} | {format_stat('other_steals')[1]} |
| Blocks | {format_stat('other_blocks')[0]} | {format_stat('other_blocks')[1]} |

## LIVE ODDS
| Market | Home | Away |
|--------|------|------|
| Moneyline | {odds.get('moneyline', {}).get('home', {}).get('fractional', 'N/A')} | {odds.get('moneyline', {}).get('away', {}).get('fractional', 'N/A')} |
| Spread | {odds.get('spread', {}).get('home', {}).get('line', 'N/A')} | {odds.get('spread', {}).get('away', {}).get('line', 'N/A')} |
| Total O/U | {odds.get('total', {}).get('line', 'N/A')} | Over: {odds.get('total', {}).get('over', 'N/A')} / Under: {odds.get('total', {}).get('under', 'N/A')} |

## LIVE PLAYER STATISTICS

### {home_team}
| Player | PTS | REB | AST | PF | MIN |
|--------|-----|-----|-----|----|----|
{format_players(home_players)}

### {away_team}
| Player | PTS | REB | AST | PF | MIN |
|--------|-----|-----|-----|----|----|
{format_players(away_players)}
"""
    
    # Add historical/pre-match data if available
    if prematch_data and prematch_data.get('success'):
        match_row = prematch_data.get('match_data', [{}])[0] if prematch_data.get('match_data') else {}
        
        # Helper for safe values
        def safe(val, fmt=".1f"):
            if val is None:
                return "N/A"
            try:
                if fmt:
                    return f"{float(val):{fmt}}"
                return str(val)
            except:
                return str(val)
        
        historical_section = f"""

---

# HISTORICAL DATA (Pre-Match Context)

## TEAM SEASON STATISTICS (Use for regression analysis!)

### {home_team} - Season Averages
| Stat | Value |
|------|-------|
| Points Per Game | {safe(match_row.get('home_points_per_game'))} |
| Points Against | {safe(match_row.get('home_points_against_per_game'))} |
| Rebounds/Game | {safe(match_row.get('home_rebounds_per_game'))} |
| Assists/Game | {safe(match_row.get('home_assists_per_game'))} |
| FG% | {safe(match_row.get('home_field_goal_pct'))} |
| 3P% | {safe(match_row.get('home_three_point_pct'))} |
| FT% | {safe(match_row.get('home_free_throw_pct'))} |
| Record | {safe(match_row.get('home_wins'), None)}-{safe(match_row.get('home_losses'), None)} |
| Last 10 | {safe(match_row.get('home_last10_wins'), None)}-{10 - int(match_row.get('home_last10_wins', 0) or 0)} |
| Last 10 Avg Scored | {safe(match_row.get('home_last10_avg_scored'))} |
| Last 10 Avg Total | {safe(match_row.get('home_last10_avg_total'))} |

### {away_team} - Season Averages
| Stat | Value |
|------|-------|
| Points Per Game | {safe(match_row.get('away_points_per_game'))} |
| Points Against | {safe(match_row.get('away_points_against_per_game'))} |
| Rebounds/Game | {safe(match_row.get('away_rebounds_per_game'))} |
| Assists/Game | {safe(match_row.get('away_assists_per_game'))} |
| FG% | {safe(match_row.get('away_field_goal_pct'))} |
| 3P% | {safe(match_row.get('away_three_point_pct'))} |
| FT% | {safe(match_row.get('away_free_throw_pct'))} |
| Record | {safe(match_row.get('away_wins'), None)}-{safe(match_row.get('away_losses'), None)} |
| Last 10 | {safe(match_row.get('away_last10_wins'), None)}-{10 - int(match_row.get('away_last10_wins', 0) or 0)} |
| Last 10 Avg Scored | {safe(match_row.get('away_last10_avg_scored'))} |
| Last 10 Avg Total | {safe(match_row.get('away_last10_avg_total'))} |

## PRE-MATCH ODDS (Compare to live odds for movement)
| Market | Value |
|--------|-------|
| Home Moneyline | {safe(match_row.get('moneyline_home'), ".2f")} |
| Away Moneyline | {safe(match_row.get('moneyline_away'), ".2f")} |
| Spread Line | {safe(match_row.get('spread_away_line'), ".1f")} |
| Total Line | {safe(match_row.get('total_line'), ".1f")} |

## HEAD-TO-HEAD
| H2H | Value |
|-----|-------|
| {home_team} Wins | {safe(match_row.get('h2h_home_wins'), None)} |
| {away_team} Wins | {safe(match_row.get('h2h_away_wins'), None)} |
| Avg Total in H2H | {safe(match_row.get('h2h_avg_total'))} |

"""
        # Add player season stats
        lineup_data = prematch_data.get('lineup_data', [])
        if lineup_data:
            # Separate by team
            home_players_hist = [p for p in lineup_data if p.get('team') == home_team]
            away_players_hist = [p for p in lineup_data if p.get('team') == away_team]
            
            # Sort by season PPG (top scorers first)
            home_players_hist.sort(key=lambda x: x.get('season_points_per_game') or 0, reverse=True)
            away_players_hist.sort(key=lambda x: x.get('season_points_per_game') or 0, reverse=True)
            
            historical_section += f"""
## PLAYER SEASON AVERAGES (For player prop analysis)

### {home_team} - Key Players
| Player | MPG | PPG | RPG | APG | FG% | 3P% |
|--------|-----|-----|-----|-----|-----|-----|
"""
            for p in home_players_hist[:8]:
                historical_section += f"| {p.get('name', 'N/A')} | {safe(p.get('season_minutes_per_game'))} | {safe(p.get('season_points_per_game'))} | {safe(p.get('season_rebounds_per_game'))} | {safe(p.get('season_assists_per_game'))} | {safe(p.get('season_field_goal_pct'))} | {safe(p.get('season_three_point_pct'))} |\n"
            
            historical_section += f"""
### {away_team} - Key Players
| Player | MPG | PPG | RPG | APG | FG% | 3P% |
|--------|-----|-----|-----|-----|-----|-----|
"""
            for p in away_players_hist[:8]:
                historical_section += f"| {p.get('name', 'N/A')} | {safe(p.get('season_minutes_per_game'))} | {safe(p.get('season_points_per_game'))} | {safe(p.get('season_rebounds_per_game'))} | {safe(p.get('season_assists_per_game'))} | {safe(p.get('season_field_goal_pct'))} | {safe(p.get('season_three_point_pct'))} |\n"
        
        # Add recent performance CSV if available
        perf_data = prematch_data.get('perf_data', [])
        if perf_data:
            historical_section += "\n## RECENT MATCHES (Last 10 per team)\n```csv\n"
            import io
            import csv
            output = io.StringIO()
            if perf_data:
                writer = csv.DictWriter(output, fieldnames=perf_data[0].keys())
                writer.writeheader()
                for row in perf_data:
                    writer.writerow(row)
            historical_section += output.getvalue()
            historical_section += "```\n"
        
        data_section += historical_section
    
    data_section += """

---

**ANALYSIS INSTRUCTIONS:**
1. Compare LIVE shooting % to SEASON AVERAGES above to identify regression opportunities
2. Calculate expected final total using season pace data
3. Project player stats based on current performance vs season averages
4. Consider spread value based on shooting sustainability

Provide betting recommendations with clear edge calculations based on data comparison.
"""
    
    return prompt_template + data_section


@app.route('/api/live/basketball/<int:match_id>')
def get_basketball_live_data_endpoint(match_id):
    """Get live basketball match data with historical context."""
    from sofascore_basketball import get_basketball_live_data as fetch_bb_live
    
    # Get live data
    result = fetch_bb_live(match_id)
    
    if result.get('success'):
        # Also fetch pre-match data for historical context
        try:
            prematch_data = generate_basketball_prompt(match_id)
        except Exception as e:
            prematch_data = {'success': False, 'error': str(e)}
        
        # Generate prompt with both live and historical data
        result['prompt'] = generate_basketball_live_prompt(result, prematch_data)
        result['prematch_data'] = prematch_data
    
    return jsonify(result)


@app.route('/api/kelly', methods=['POST'])
def kelly_calculate():
    data = request.get_json()
    
    try:
        probability = float(data.get('probability', 55))
        odds = float(data.get('odds', 2.0))
        bankroll = float(data.get('bankroll', 1000))
        
        result = calculate_kelly(probability, odds, bankroll)
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': str(e)})


def fetch_live_match_data(match_id, include_prematch=True):
    """Fetch comprehensive live match data from SofaScore, optionally with pre-match context"""
    base_url = 'https://www.sofascore.com/api/v1'
    
    result = {
        'success': False,
        'match_id': match_id,
        'status': {},
        'score': {},
        'teams': {},
        'statistics': {},
        'incidents': [],
        'momentum': {},
        'shotmap': {},
        'odds': {},
        'lineups': {},
        'prematch': None,  # Will hold pre-match context
        'prematch_full': None  # Will hold full pre-match data (df_match, df_perf, df_lineup as CSV)
    }
    
    try:
        # 1. Basic event info
        resp = api_session.get(f'{base_url}/event/{match_id}', timeout=10)
        if resp.status_code != 200:
            return {'success': False, 'error': f'Match not found (status {resp.status_code})'}
        
        event = resp.json().get('event', {})
        status = event.get('status', {})
        
        result['status'] = {
            'code': status.get('code'),
            'description': status.get('description'),
            'type': status.get('type')
        }
        
        result['score'] = {
            'home': event.get('homeScore', {}).get('current', 0),
            'away': event.get('awayScore', {}).get('current', 0),
            'period1_home': event.get('homeScore', {}).get('period1', 0),
            'period1_away': event.get('awayScore', {}).get('period1', 0)
        }
        
        result['teams'] = {
            'home': {
                'id': event.get('homeTeam', {}).get('id'),
                'name': event.get('homeTeam', {}).get('name'),
                'shortName': event.get('homeTeam', {}).get('shortName')
            },
            'away': {
                'id': event.get('awayTeam', {}).get('id'),
                'name': event.get('awayTeam', {}).get('name'),
                'shortName': event.get('awayTeam', {}).get('shortName')
            }
        }
        
        result['tournament'] = event.get('tournament', {}).get('name', '')
        result['time'] = event.get('time', {})
        
        # 2. Live Statistics
        resp = api_session.get(f'{base_url}/event/{match_id}/statistics', timeout=10)
        if resp.status_code == 200:
            stats_data = resp.json()
            for period in stats_data.get('statistics', []):
                if period.get('period') == 'ALL':
                    for group in period.get('groups', []):
                        for item in group.get('statisticsItems', []):
                            key = item.get('key')
                            result['statistics'][key] = {
                                'name': item.get('name'),
                                'home': item.get('home'),
                                'away': item.get('away'),
                                'homeValue': item.get('homeValue'),
                                'awayValue': item.get('awayValue')
                            }
        
        # 3. Incidents (goals, cards, subs)
        resp = api_session.get(f'{base_url}/event/{match_id}/incidents', timeout=10)
        if resp.status_code == 200:
            for inc in resp.json().get('incidents', []):
                inc_type = inc.get('incidentType')
                if inc_type in ['goal', 'card', 'substitution', 'varDecision', 'period']:
                    time_val = inc.get('time')
                    minute = time_val if isinstance(time_val, int) else (time_val.get('normalTime') if isinstance(time_val, dict) else None)
                    
                    incident = {
                        'type': inc_type,
                        'minute': minute,
                        'isHome': inc.get('isHome'),
                        'text': inc.get('text', '')
                    }
                    
                    if inc_type == 'goal':
                        incident['player'] = inc.get('player', {}).get('name', '')
                        incident['homeScore'] = inc.get('homeScore')
                        incident['awayScore'] = inc.get('awayScore')
                        incident['goalType'] = inc.get('goalType', 'regular')
                    elif inc_type == 'card':
                        incident['player'] = inc.get('player', {}).get('name', '')
                        incident['cardType'] = inc.get('incidentClass', 'yellow')
                    elif inc_type == 'substitution':
                        incident['playerIn'] = inc.get('playerIn', {}).get('name', '')
                        incident['playerOut'] = inc.get('playerOut', {}).get('name', '')
                    
                    result['incidents'].append(incident)
        
        # 4. Momentum Graph
        resp = api_session.get(f'{base_url}/event/{match_id}/graph', timeout=10)
        if resp.status_code == 200:
            points = resp.json().get('graphPoints', [])
            if points:
                home_pressure = sum(1 for p in points if p.get('value', 0) > 0)
                away_pressure = sum(1 for p in points if p.get('value', 0) < 0)
                last_value = points[-1].get('value', 0) if points else 0
                
                result['momentum'] = {
                    'total_minutes': len(points),
                    'home_pressure_minutes': home_pressure,
                    'away_pressure_minutes': away_pressure,
                    'current_value': last_value,
                    'current_side': 'home' if last_value > 0 else ('away' if last_value < 0 else 'neutral'),
                    'points': points[-10:] if len(points) > 10 else points  # Last 10 points
                }
        
        # 5. Shotmap with xG
        resp = api_session.get(f'{base_url}/event/{match_id}/shotmap', timeout=10)
        if resp.status_code == 200:
            shots = resp.json().get('shotmap', [])
            home_shots = [s for s in shots if s.get('isHome')]
            away_shots = [s for s in shots if not s.get('isHome')]
            
            home_xg = sum(s.get('xg', s.get('expectedGoals', 0)) or 0 for s in home_shots)
            away_xg = sum(s.get('xg', s.get('expectedGoals', 0)) or 0 for s in away_shots)
            
            result['shotmap'] = {
                'home': {
                    'shots': len(home_shots),
                    'xg': round(home_xg, 2),
                    'goals': sum(1 for s in home_shots if s.get('shotType') == 'goal')
                },
                'away': {
                    'shots': len(away_shots),
                    'xg': round(away_xg, 2),
                    'goals': sum(1 for s in away_shots if s.get('shotType') == 'goal')
                }
            }
        
        # 6. Live Odds
        resp = api_session.get(f'{base_url}/event/{match_id}/odds/1/all', timeout=10)
        if resp.status_code == 200:
            for market in resp.json().get('markets', []):
                market_id = market.get('marketId')
                market_name = market.get('marketName', '')
                
                if market_id == 1:  # 1X2
                    result['odds']['1x2'] = {}
                    for choice in market.get('choices', []):
                        name = choice.get('name', '')
                        result['odds']['1x2'][name] = {
                            'fractional': choice.get('fractionalValue', ''),
                            'change': choice.get('change', 0)
                        }
                elif market_id == 8:  # Next Goal
                    result['odds']['nextGoal'] = {}
                    for choice in market.get('choices', []):
                        name = choice.get('name', '')
                        result['odds']['nextGoal'][name] = {
                            'fractional': choice.get('fractionalValue', ''),
                            'change': choice.get('change', 0)
                        }
                elif market_id == 5:  # BTTS
                    result['odds']['btts'] = {}
                    for choice in market.get('choices', []):
                        name = choice.get('name', '')
                        result['odds']['btts'][name] = {
                            'fractional': choice.get('fractionalValue', ''),
                            'change': choice.get('change', 0)
                        }
                elif market_id == 9:  # Over/Under
                    result['odds']['goals'] = {}
                    for choice in market.get('choices', []):
                        name = choice.get('name', '')
                        result['odds']['goals'][name] = {
                            'fractional': choice.get('fractionalValue', ''),
                            'change': choice.get('change', 0)
                        }
        
        # 7. Live Lineups with ratings
        resp = api_session.get(f'{base_url}/event/{match_id}/lineups', timeout=10)
        if resp.status_code == 200:
            lineups_data = resp.json()
            for side in ['home', 'away']:
                players = lineups_data.get(side, {}).get('players', [])
                result['lineups'][side] = []
                for p in players[:11]:  # Starting 11
                    stats = p.get('statistics', {})
                    result['lineups'][side].append({
                        'name': p.get('player', {}).get('name', ''),
                        'position': p.get('position', ''),
                        'rating': stats.get('rating'),
                        'minutesPlayed': stats.get('minutesPlayed', 0),
                        'goals': stats.get('goals', 0),
                        'assists': stats.get('goalAssist', 0),
                        'shots': stats.get('totalShots', 0),
                        'passes': f"{stats.get('accuratePass', 0)}/{stats.get('totalPass', 0)}",
                        'duelsWon': stats.get('wonContest', 0)
                    })
        
        # 8. Pre-match context (optional but valuable for AI analysis)
        if include_prematch:
            try:
                prematch = {}
                
                # Get pre-match odds for comparison
                resp = api_session.get(f'{base_url}/event/{match_id}/odds/1/featured', timeout=10)
                if resp.status_code == 200:
                    odds_data = resp.json()
                    for market in odds_data.get('featuredOdds', []):
                        if market.get('marketId') == 1:  # 1X2
                            prematch['prematch_odds'] = {}
                            for choice in market.get('choices', []):
                                prematch['prematch_odds'][choice.get('name', '')] = choice.get('fractionalValue', '')
                
                # Get standings
                home_id = result['teams']['home']['id']
                away_id = result['teams']['away']['id']
                tournament_id = event.get('tournament', {}).get('uniqueTournament', {}).get('id')
                season_id = event.get('season', {}).get('id')
                
                if tournament_id and season_id:
                    resp = api_session.get(f'{base_url}/unique-tournament/{tournament_id}/season/{season_id}/standings/total', timeout=10)
                    if resp.status_code == 200:
                        standings = resp.json().get('standings', [])
                        if standings:
                            rows = standings[0].get('rows', [])
                            for row in rows:
                                team_id = row.get('team', {}).get('id')
                                if team_id == home_id:
                                    prematch['home_standing'] = {
                                        'position': row.get('position'),
                                        'played': row.get('matches'),
                                        'won': row.get('wins'),
                                        'drawn': row.get('draws'),
                                        'lost': row.get('losses'),
                                        'goals_for': row.get('scoresFor'),
                                        'goals_against': row.get('scoresAgainst'),
                                        'points': row.get('points'),
                                        'form': ''.join([f['value'] for f in row.get('form', [])[-5:]])
                                    }
                                elif team_id == away_id:
                                    prematch['away_standing'] = {
                                        'position': row.get('position'),
                                        'played': row.get('matches'),
                                        'won': row.get('wins'),
                                        'drawn': row.get('draws'),
                                        'lost': row.get('losses'),
                                        'goals_for': row.get('scoresFor'),
                                        'goals_against': row.get('scoresAgainst'),
                                        'points': row.get('points'),
                                        'form': ''.join([f['value'] for f in row.get('form', [])[-5:]])
                                    }
                
                # Get team season stats (xG, etc.)
                for side, team_id in [('home', home_id), ('away', away_id)]:
                    if tournament_id and season_id and team_id:
                        resp = api_session.get(f'{base_url}/team/{team_id}/unique-tournament/{tournament_id}/season/{season_id}/statistics/overall', timeout=10)
                        if resp.status_code == 200:
                            team_stats = resp.json().get('statistics', {})
                            prematch[f'{side}_season_stats'] = {
                                'goals_per_game': team_stats.get('goalsScored', 0) / max(team_stats.get('matches', 1), 1),
                                'conceded_per_game': team_stats.get('goalsConceded', 0) / max(team_stats.get('matches', 1), 1),
                                'xg_per_game': team_stats.get('expectedGoals', 0) / max(team_stats.get('matches', 1), 1) if team_stats.get('expectedGoals') else None,
                                'possession_avg': team_stats.get('ballPossession'),
                                'shots_per_game': team_stats.get('shotsTotal', 0) / max(team_stats.get('matches', 1), 1) if team_stats.get('shotsTotal') else None,
                                'corners_per_game': team_stats.get('cornerKicks', 0) / max(team_stats.get('matches', 1), 1) if team_stats.get('cornerKicks') else None,
                            }
                
                # Get H2H
                resp = api_session.get(f'{base_url}/event/{match_id}/h2h/events', timeout=10)
                if resp.status_code == 200:
                    h2h_events = resp.json().get('events', [])[:5]
                    prematch['h2h'] = []
                    for evt in h2h_events:
                        prematch['h2h'].append({
                            'home': evt.get('homeTeam', {}).get('name'),
                            'away': evt.get('awayTeam', {}).get('name'),
                            'home_score': evt.get('homeScore', {}).get('current'),
                            'away_score': evt.get('awayScore', {}).get('current'),
                            'date': evt.get('startTimestamp')
                        })
                
                result['prematch'] = prematch
                
            except Exception as e:
                # Pre-match data is optional, don't fail if it errors
                result['prematch'] = {'error': str(e)}
            
            # Also fetch full pre-match data using process_match (same as pre-match analyzer)
            try:
                df_match, df_perf, df_lineup = process_match(match_id)
                result['prematch_full'] = {
                    'match_csv': df_match.to_csv(index=False),
                    'perf_csv': df_perf.to_csv(index=False),
                    'lineup_csv': df_lineup.to_csv(index=False)
                }
            except Exception as e:
                result['prematch_full'] = {'error': str(e)}
        
        result['success'] = True
        return result
        
    except Exception as e:
        import traceback
        return {
            'success': False,
            'error': str(e),
            'traceback': traceback.format_exc()
        }


def generate_live_prompt(live_data):
    """Generate a prompt for live match analysis using the live prompt template"""
    if not live_data.get('success'):
        return None
    
    teams = live_data.get('teams', {})
    home_name = teams.get('home', {}).get('name', 'Home')
    away_name = teams.get('away', {}).get('name', 'Away')
    score = live_data.get('score', {})
    status = live_data.get('status', {})
    stats = live_data.get('statistics', {})
    momentum = live_data.get('momentum', {})
    shotmap = live_data.get('shotmap', {})
    odds = live_data.get('odds', {})
    incidents = live_data.get('incidents', [])
    lineups = live_data.get('lineups', {})
    
    # Load the live prompt template
    prompt_template = load_prompt_template("live")
    
    # Format statistics
    stats_text = ""
    key_stats = ['ballPossession', 'expectedGoals', 'totalShotsOnGoal', 'shotsOnGoal', 
                 'cornerKicks', 'fouls', 'yellowCards', 'redCards', 'passes', 'accuratePasses']
    for key in key_stats:
        if key in stats:
            s = stats[key]
            stats_text += f"| {s['name']} | {s['home']} | {s['away']} |\n"
    
    # Format incidents
    incidents_text = ""
    for inc in incidents:
        if inc['type'] == 'goal':
            side = home_name if inc.get('isHome') else away_name
            incidents_text += f"- {inc['minute']}' GOAL ({side}): {inc['player']} [{inc['homeScore']}-{inc['awayScore']}]\n"
        elif inc['type'] == 'card':
            card_type = "YELLOW" if inc.get('cardType') == 'yellow' else "RED"
            side = home_name if inc.get('isHome') else away_name
            incidents_text += f"- {inc['minute']}' {card_type} CARD ({side}): {inc['player']}\n"
        elif inc['type'] == 'substitution':
            side = home_name if inc.get('isHome') else away_name
            incidents_text += f"- {inc['minute']}' SUB ({side}): {inc['playerOut']} OUT, {inc['playerIn']} IN\n"
    
    # Format odds
    odds_text = ""
    if '1x2' in odds:
        odds_text += "1X2 Market:\n"
        for name, data in odds['1x2'].items():
            direction = "rising" if data['change'] > 0 else ("falling" if data['change'] < 0 else "stable")
            odds_text += f"  - {name}: {data['fractional']} ({direction})\n"
    if 'nextGoal' in odds:
        odds_text += "Next Goal Market:\n"
        for name, data in odds['nextGoal'].items():
            direction = "rising" if data['change'] > 0 else ("falling" if data['change'] < 0 else "stable")
            odds_text += f"  - {name}: {data['fractional']} ({direction})\n"
    if 'goals' in odds:
        odds_text += "Goals O/U Market:\n"
        for name, data in odds['goals'].items():
            direction = "rising" if data['change'] > 0 else ("falling" if data['change'] < 0 else "stable")
            odds_text += f"  - {name}: {data['fractional']} ({direction})\n"
    if 'btts' in odds:
        odds_text += "BTTS Market:\n"
        for name, data in odds['btts'].items():
            direction = "rising" if data['change'] > 0 else ("falling" if data['change'] < 0 else "stable")
            odds_text += f"  - {name}: {data['fractional']} ({direction})\n"
    
    # Format lineups with ratings
    lineups_text = ""
    for side in ['home', 'away']:
        team_name = home_name if side == 'home' else away_name
        players = lineups.get(side, [])
        if players:
            lineups_text += f"\n{team_name}:\n"
            for p in players[:11]:
                rating = p.get('rating', '-')
                lineups_text += f"  - {p['name']} ({p['position']}): Rating {rating}, {p.get('shots', 0)} shots, {p.get('passes', '0/0')} passes\n"
    
    # Calculate xG rate
    home_xg = shotmap.get('home', {}).get('xg', 0)
    away_xg = shotmap.get('away', {}).get('xg', 0)
    total_minutes = momentum.get('total_minutes', 45) or 45
    home_xg_rate = (home_xg / total_minutes) * 90 if total_minutes > 0 else 0
    away_xg_rate = (away_xg / total_minutes) * 90 if total_minutes > 0 else 0
    
    # Pre-match context
    prematch = live_data.get('prematch', {}) or {}
    
    prematch_section = ""
    if prematch and not prematch.get('error'):
        # Standings
        home_stand = prematch.get('home_standing', {})
        away_stand = prematch.get('away_standing', {})
        if home_stand or away_stand:
            prematch_section += f"""
## PRE-MATCH STANDINGS
| Team | Pos | P | W | D | L | GF | GA | Pts | Form |
|------|-----|---|---|---|---|----|----|-----|------|
| {home_name} | {home_stand.get('position', '-')} | {home_stand.get('played', '-')} | {home_stand.get('won', '-')} | {home_stand.get('drawn', '-')} | {home_stand.get('lost', '-')} | {home_stand.get('goals_for', '-')} | {home_stand.get('goals_against', '-')} | {home_stand.get('points', '-')} | {home_stand.get('form', '-')} |
| {away_name} | {away_stand.get('position', '-')} | {away_stand.get('played', '-')} | {away_stand.get('won', '-')} | {away_stand.get('drawn', '-')} | {away_stand.get('lost', '-')} | {away_stand.get('goals_for', '-')} | {away_stand.get('goals_against', '-')} | {away_stand.get('points', '-')} | {away_stand.get('form', '-')} |
"""
        
        # Season stats
        home_stats = prematch.get('home_season_stats', {}) or {}
        away_stats = prematch.get('away_season_stats', {}) or {}
        if home_stats or away_stats:
            def fmt(val, decimals=2):
                """Safely format a value"""
                if val is None:
                    return 'N/A'
                try:
                    return f"{float(val):.{decimals}f}"
                except:
                    return str(val) if val else 'N/A'
            
            prematch_section += f"""
## SEASON AVERAGES (Pre-Match Context)
| Metric | {home_name} | {away_name} |
|--------|-------------|-------------|
| Goals/game | {fmt(home_stats.get('goals_per_game'))} | {fmt(away_stats.get('goals_per_game'))} |
| Conceded/game | {fmt(home_stats.get('conceded_per_game'))} | {fmt(away_stats.get('conceded_per_game'))} |
| xG/game | {fmt(home_stats.get('xg_per_game'))} | {fmt(away_stats.get('xg_per_game'))} |
| Possession | {home_stats.get('possession_avg') or 'N/A'}% | {away_stats.get('possession_avg') or 'N/A'}% |
| Shots/game | {fmt(home_stats.get('shots_per_game'), 1)} | {fmt(away_stats.get('shots_per_game'), 1)} |
| Corners/game | {fmt(home_stats.get('corners_per_game'), 1)} | {fmt(away_stats.get('corners_per_game'), 1)} |
"""
        
        # H2H
        h2h = prematch.get('h2h', [])
        if h2h:
            prematch_section += "\n## HEAD TO HEAD (Last 5)\n"
            for match in h2h:
                prematch_section += f"- {match.get('home')} {match.get('home_score')}-{match.get('away_score')} {match.get('away')}\n"
        
        # Pre-match odds comparison
        prematch_odds = prematch.get('prematch_odds', {})
        if prematch_odds:
            prematch_section += f"""
## ODDS MOVEMENT (Pre-Match → Live)
Pre-match 1X2: 1={prematch_odds.get('1', 'N/A')} | X={prematch_odds.get('X', 'N/A')} | 2={prematch_odds.get('2', 'N/A')}
*Compare with current live odds to see market reaction*
"""
    
    # Build the data section
    data_section = f"""
---

# LIVE MATCH DATA

## MATCH INFO
- **Match:** {home_name} vs {away_name}
- **Score:** {score.get('home', 0)} - {score.get('away', 0)}
- **Status:** {status.get('description', 'Unknown')}
- **Tournament:** {live_data.get('tournament', '')}
- **Minutes Played:** ~{total_minutes}

## xG DATA (CRITICAL)
| Team | xG | Shots | Goals | xG/90 Rate |
|------|-----|-------|-------|------------|
| {home_name} | {home_xg:.2f} | {shotmap.get('home', {}).get('shots', 0)} | {score.get('home', 0)} | {home_xg_rate:.2f} |
| {away_name} | {away_xg:.2f} | {shotmap.get('away', {}).get('shots', 0)} | {score.get('away', 0)} | {away_xg_rate:.2f} |

**xG Verdict:** {home_name} {'OVERPERFORMING' if score.get('home', 0) > home_xg else 'UNDERPERFORMING' if score.get('home', 0) < home_xg - 0.3 else 'FAIR'} | {away_name} {'OVERPERFORMING' if score.get('away', 0) > away_xg else 'UNDERPERFORMING' if score.get('away', 0) < away_xg - 0.3 else 'FAIR'}

## LIVE STATISTICS
| Stat | {home_name} | {away_name} |
|------|-------------|-------------|
{stats_text}

## MOMENTUM
- Home pressure minutes: {momentum.get('home_pressure_minutes', 0)}
- Away pressure minutes: {momentum.get('away_pressure_minutes', 0)}
- Current momentum: **{momentum.get('current_side', 'neutral').upper()}** (value: {momentum.get('current_value', 0)})
- Momentum trend: {'Home dominating' if momentum.get('home_pressure_minutes', 0) > momentum.get('away_pressure_minutes', 0) * 1.5 else 'Away dominating' if momentum.get('away_pressure_minutes', 0) > momentum.get('home_pressure_minutes', 0) * 1.5 else 'Balanced'}

## KEY INCIDENTS
{incidents_text if incidents_text else "No major incidents yet"}

## LIVE ODDS (with direction)
{odds_text if odds_text else "Odds not available"}

## PLAYER RATINGS (Live)
{lineups_text if lineups_text else "Ratings not available"}
{prematch_section}
---

Now analyze this LIVE match data and provide betting recommendations following the framework above.
Focus on:
1. xG vs Score mismatch (is the result fair?)
2. Live performance vs season averages (over/underperforming?)
3. Momentum and current pressure
4. Odds movement from pre-match to now
5. Time-sensitive opportunities
"""
    
    # Add full pre-match historical data (same as pre-match analyzer)
    prematch_full = live_data.get('prematch_full', {})
    if prematch_full and not prematch_full.get('error'):
        historical_section = f"""

---

# HISTORICAL DATA (Pre-Match Context)

## FULL MATCH DETAILS
```csv
{prematch_full.get('match_csv', '')}
```

## RECENT PERFORMANCE HISTORY (Last matches with xG, corners, cards)
```csv
{prematch_full.get('perf_csv', '')}
```

## LINEUP & PLAYER STATS (Season stats, per90 metrics, attributes)
```csv
{prematch_full.get('lineup_csv', '')}
```

---

Use this historical data together with the live data above for comprehensive analysis.
Consider how current live performance compares to historical averages.
"""
        return prompt_template + data_section + historical_section
    
    return prompt_template + data_section


@app.route('/api/live/<int:match_id>')
def get_live_data(match_id):
    """Get live match data"""
    result = fetch_live_match_data(match_id)
    
    if result.get('success'):
        # Add generated prompt
        result['prompt'] = generate_live_prompt(result)
    
    return jsonify(result)


def check_lineup_confirmed(match_id):
    """Check if lineups are confirmed for a match"""
    try:
        url = f'https://www.sofascore.com/api/v1/event/{match_id}/lineups'
        resp = api_session.get(url, timeout=5)
        if resp.status_code == 200:
            data = resp.json()
            return data.get('confirmed', False)
    except:
        pass
    return False


@app.route('/api/upcoming')
def get_upcoming_matches():
    """Get upcoming matches from SofaScore with lineup info
    
    Query params:
    - date: YYYY-MM-DD (default: today)
    - sport: 'football' or 'basketball' (default: football)
    """
    from datetime import datetime, timedelta
    import concurrent.futures
    
    try:
        # Get params
        date_param = request.args.get('date')
        sport = request.args.get('sport', 'football').lower()
        
        if sport not in ('football', 'basketball'):
            sport = 'football'
        
        if date_param:
            target_date = date_param
        else:
            target_date = datetime.now().strftime('%Y-%m-%d')
        
        url = f'https://www.sofascore.com/api/v1/sport/{sport}/scheduled-events/{target_date}'
        resp = api_session.get(url, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        
        events = data.get('events', [])
        now = datetime.now().timestamp()
        
        # Process events
        matches = []
        matches_to_check_lineups = []
        
        for e in events:
            status_type = e.get('status', {}).get('type', '')
            start_ts = e.get('startTimestamp', 0)
            
            # Get match info
            match_info = {
                'id': e.get('id'),
                'home_team': e.get('homeTeam', {}).get('name', ''),
                'away_team': e.get('awayTeam', {}).get('name', ''),
                'home_team_id': e.get('homeTeam', {}).get('id'),
                'away_team_id': e.get('awayTeam', {}).get('id'),
                'tournament': e.get('tournament', {}).get('name', ''),
                'tournament_category': e.get('tournament', {}).get('category', {}).get('name', ''),
                'start_timestamp': start_ts,
                'status': status_type,
                'has_lineups': False,  # Will be checked separately
                'home_score': e.get('homeScore', {}).get('current'),
                'away_score': e.get('awayScore', {}).get('current'),
                'sport': sport,
            }
            
            # For basketball, add quarter scores
            if sport == 'basketball':
                home_score_obj = e.get('homeScore', {})
                away_score_obj = e.get('awayScore', {})
                match_info['quarters'] = {
                    'q1': {'home': home_score_obj.get('period1'), 'away': away_score_obj.get('period1')},
                    'q2': {'home': home_score_obj.get('period2'), 'away': away_score_obj.get('period2')},
                    'q3': {'home': home_score_obj.get('period3'), 'away': away_score_obj.get('period3')},
                    'q4': {'home': home_score_obj.get('period4'), 'away': away_score_obj.get('period4')},
                }
            
            # Format start time
            if match_info['start_timestamp']:
                match_info['start_time'] = datetime.fromtimestamp(match_info['start_timestamp']).strftime('%H:%M')
                match_info['start_date'] = datetime.fromtimestamp(match_info['start_timestamp']).strftime('%Y-%m-%d')
            else:
                match_info['start_time'] = ''
                match_info['start_date'] = ''
            
            matches.append(match_info)
            
            # Check lineups for upcoming matches starting within 3 hours
            if status_type == 'notstarted' and start_ts > 0:
                hours_until = (start_ts - now) / 3600
                if hours_until <= 3 and hours_until > -0.5:
                    matches_to_check_lineups.append(match_info)
        
        # Check lineups in parallel for football
        if matches_to_check_lineups:
            with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
                future_to_match = {
                    executor.submit(check_lineup_confirmed, m['id']): m 
                    for m in matches_to_check_lineups
                }
                for future in concurrent.futures.as_completed(future_to_match):
                    match = future_to_match[future]
                    try:
                        match['has_lineups'] = future.result()
                    except:
                        pass
        
        # Sort option: 'time' or 'tournament'
        sort_by = request.args.get('sort', 'time')
        
        if sort_by == 'tournament':
            # Sort by tournament category, then tournament name, then time
            matches.sort(key=lambda x: (
                x.get('tournament_category', ''),
                x.get('tournament', ''),
                x.get('start_timestamp', 0)
            ))
        else:
            # Sort by start time (default)
            matches.sort(key=lambda x: x.get('start_timestamp', 0))
        
        # Group by status
        upcoming = [m for m in matches if m['status'] == 'notstarted']
        live = [m for m in matches if m['status'] in ('inprogress', 'halftime', 'in_progress', '1st_quarter', '2nd_quarter', '3rd_quarter', '4th_quarter', 'overtime')]
        finished = [m for m in matches if m['status'] == 'finished']
        
        # Filter upcoming to only show future matches (not past)
        upcoming = [m for m in upcoming if m.get('start_timestamp', 0) > now - 300]  # Allow 5 min buffer
        
        return jsonify({
            'success': True,
            'sport': sport,
            'date': target_date,
            'sort': sort_by,
            'total': len(matches),
            'upcoming': upcoming,
            'live': live,
            'finished': finished,
            'counts': {
                'upcoming': len(upcoming),
                'live': len(live),
                'finished': len(finished),
                'with_lineups': len([m for m in upcoming if m['has_lineups']])
            }
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


if __name__ == '__main__':
    # Create templates folder if not exists
    templates_dir = os.path.join(os.path.dirname(__file__), 'templates')
    os.makedirs(templates_dir, exist_ok=True)
    
    # Use PORT from environment (for cloud deployment) or default to 5000
    port = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('FLASK_DEBUG', 'true').lower() == 'true'
    app.run(debug=debug, host='0.0.0.0', port=port)
