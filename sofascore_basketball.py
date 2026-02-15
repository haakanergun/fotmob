"""
SofaScore Basketball Data Scraper
Extracts match details, statistics, lineups, odds, and historical data for basketball matches.
"""

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import pandas as pd
import json
import datetime
import numpy as np
import time

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/javascript, */*; q=0.01",
    "Accept-Language": "en-US,en;q=0.9",
}

# Retry strategy
retry_strategy = Retry(
    total=5,
    backoff_factor=1,
    status_forcelist=[429, 500, 502, 503, 504],
    allowed_methods=["GET", "POST"],
    raise_on_status=False,
)

adapter = HTTPAdapter(
    max_retries=retry_strategy,
    pool_connections=10,
    pool_maxsize=20,
)

session = requests.Session()
session.headers.update(HEADERS)
session.mount("https://", adapter)
session.mount("http://", adapter)

DEFAULT_TIMEOUT = 30


def safe_get(url, timeout=DEFAULT_TIMEOUT):
    """Safe GET request with retry logic."""
    try:
        resp = session.get(url, timeout=timeout)
        return resp
    except requests.exceptions.ConnectionError as e:
        print(f"[Connection Error] {url}: {e}")
        for attempt in range(3):
            wait_time = (attempt + 1) * 5
            print(f"  Retrying in {wait_time}s... (attempt {attempt + 1}/3)")
            time.sleep(wait_time)
            try:
                resp = session.get(url, timeout=timeout * 2)
                return resp
            except Exception:
                continue
        return None
    except requests.exceptions.Timeout as e:
        print(f"[Timeout] {url}: {e}")
        return None
    except Exception as e:
        print(f"[Request Error] {url}: {e}")
        return None


def safe_get_json(url, timeout=DEFAULT_TIMEOUT):
    """Safe GET request + JSON parse."""
    resp = safe_get(url, timeout)
    if resp is None:
        return None
    if resp.status_code == 200:
        try:
            return resp.json()
        except Exception:
            return None
    return None


# -----------------------------------------------------------------------------
# 1) Match Details
# -----------------------------------------------------------------------------
def get_basketball_match_details(match_id):
    """Get basic match information."""
    url = f"https://www.sofascore.com/api/v1/event/{match_id}"
    data = safe_get_json(url)
    if not data:
        return None
    return data.get("event", {})


# -----------------------------------------------------------------------------
# 2) Match Statistics
# -----------------------------------------------------------------------------
def get_basketball_statistics(match_id):
    """Get match statistics (points, rebounds, assists, FG%, etc.)."""
    url = f"https://www.sofascore.com/api/v1/event/{match_id}/statistics"
    data = safe_get_json(url)
    if not data:
        return {}
    
    stats = data.get("statistics", [])
    result = {"all": {}, "quarters": {}}
    
    for period in stats:
        period_name = period.get("period", "ALL")
        groups = period.get("groups", [])
        
        period_stats = {}
        for group in groups:
            group_name = group.get("groupName", "")
            for item in group.get("statisticsItems", []):
                stat_name = item.get("name", "")
                home_val = item.get("home", "")
                away_val = item.get("away", "")
                key = f"{group_name}_{stat_name}".lower().replace(" ", "_")
                period_stats[key] = {"home": home_val, "away": away_val}
        
        if period_name == "ALL":
            result["all"] = period_stats
        else:
            result["quarters"][period_name] = period_stats
    
    return result


# -----------------------------------------------------------------------------
# 3) Lineups and Player Statistics
# -----------------------------------------------------------------------------
def get_basketball_lineups(match_id):
    """Get lineups with player statistics."""
    url = f"https://www.sofascore.com/api/v1/event/{match_id}/lineups"
    data = safe_get_json(url)
    if not data:
        return {"confirmed": False, "home": [], "away": []}
    
    confirmed = data.get("confirmed", False)
    
    def extract_players(team_data):
        players = []
        for p in team_data.get("players", []):
            player = p.get("player", {})
            stats = p.get("statistics", {})
            
            players.append({
                "id": player.get("id"),
                "name": player.get("name"),
                "short_name": player.get("shortName"),
                "position": player.get("position"),
                "jersey_number": player.get("jerseyNumber"),
                "starter": p.get("substitute", False) == False,
                # Live/match stats
                "seconds_played": stats.get("secondsPlayed", 0),
                "points": stats.get("points", 0),
                "rebounds": stats.get("rebounds", 0),
                "defensive_rebounds": stats.get("defensiveRebounds", 0),
                "offensive_rebounds": stats.get("offensiveRebounds", 0),
                "assists": stats.get("assists", 0),
                "steals": stats.get("steals", 0),
                "blocks": stats.get("blocks", 0),
                "turnovers": stats.get("turnovers", 0),
                "personal_fouls": stats.get("personalFouls", 0),
                "field_goals_made": stats.get("fieldGoalsMade", 0),
                "field_goals_attempted": stats.get("fieldGoalAttempts", 0),
                "two_points_made": stats.get("twoPointsMade", 0),
                "two_points_attempted": stats.get("twoPointAttempts", 0),
                "three_points_made": stats.get("threePointsMade", 0),
                "three_points_attempted": stats.get("threePointAttempts", 0),
                "free_throws_made": stats.get("freeThrowsMade", 0),
                "free_throws_attempted": stats.get("freeThrowAttempts", 0),
                "plus_minus": stats.get("plusMinus", 0),
            })
        return players
    
    return {
        "confirmed": confirmed,
        "home": extract_players(data.get("home", {})),
        "away": extract_players(data.get("away", {})),
    }


def get_player_season_stats(player_id, tournament_id, season_id):
    """Get player's season statistics."""
    # Try 'overall' first, then 'regularSeason' (NBA uses regularSeason)
    for stat_type in ['overall', 'regularSeason']:
        url = f"https://www.sofascore.com/api/v1/player/{player_id}/unique-tournament/{tournament_id}/season/{season_id}/statistics/{stat_type}"
        data = safe_get_json(url)
        if data and data.get("statistics"):
            break
    
    if not data:
        return {}
    
    stats = data.get("statistics", {})
    seconds = stats.get("secondsPlayed", 0)
    games = stats.get("appearances", 1) or 1  # Try appearances first
    
    # If no appearances, estimate from minutes
    if games == 1 and seconds > 2400:  # More than 40 min = multiple games
        games = max(1, seconds // 1800)  # Estimate ~30 min per game
    
    # Calculate per-game averages
    def per_game(val):
        if val is None:
            return None
        return round(val / games, 1) if games > 0 else 0
    
    return {
        "games": games,
        "minutes_per_game": round((seconds / games) / 60, 1) if games > 0 else 0,
        "points_per_game": per_game(stats.get("points")),
        "rebounds_per_game": per_game(stats.get("rebounds")),
        "assists_per_game": per_game(stats.get("assists")),
        "steals_per_game": per_game(stats.get("steals")),
        "blocks_per_game": per_game(stats.get("blocks")),
        "turnovers_per_game": per_game(stats.get("turnovers")),
        "field_goal_pct": round(stats.get("fieldGoalsMade", 0) / max(1, stats.get("fieldGoalAttempts", 1)) * 100, 1) if stats.get("fieldGoalAttempts") else None,
        "three_point_pct": round(stats.get("threePointsMade", 0) / max(1, stats.get("threePointAttempts", 1)) * 100, 1) if stats.get("threePointAttempts") else None,
        "free_throw_pct": round(stats.get("freeThrowsMade", 0) / max(1, stats.get("freeThrowAttempts", 1)) * 100, 1) if stats.get("freeThrowAttempts") else None,
    }


def get_basketball_lineups_with_season_stats(match_id, tournament_id=None, season_id=None):
    """Get lineups with both live and season statistics."""
    lineups = get_basketball_lineups(match_id)
    
    if not tournament_id or not season_id:
        return lineups
    
    # Add season stats for each player
    for side in ['home', 'away']:
        for player in lineups.get(side, []):
            player_id = player.get('id')
            if player_id:
                season_stats = get_player_season_stats(player_id, tournament_id, season_id)
                player['season'] = season_stats
    
    return lineups


# -----------------------------------------------------------------------------
# 4) Pre-match Odds
# -----------------------------------------------------------------------------
def get_basketball_odds(match_id):
    """Get pre-match odds (moneyline, spread, totals)."""
    url = f"https://www.sofascore.com/api/v1/event/{match_id}/odds/1/all"
    data = safe_get_json(url)
    if not data:
        return {}
    
    odds = {
        "moneyline_home": None,
        "moneyline_away": None,
        "spread_home": None,
        "spread_home_line": None,
        "spread_away": None,
        "spread_away_line": None,
        "total_over": None,
        "total_under": None,
        "total_line": None,
    }
    
    markets = data.get("markets", [])
    for market in markets:
        market_name = market.get("marketName", "").lower()
        choices = market.get("choices", [])
        
        if "full time" in market_name and len(choices) == 2:
            # Moneyline (1X2 without draw)
            for choice in choices:
                name = choice.get("name", "")
                fractional = choice.get("fractionalValue", "")
                try:
                    # Convert fractional to decimal
                    if "/" in fractional:
                        num, den = fractional.split("/")
                        decimal_odds = 1 + float(num) / float(den)
                    else:
                        decimal_odds = float(fractional)
                except:
                    decimal_odds = None
                
                if name == "1":
                    odds["moneyline_home"] = decimal_odds
                elif name == "2":
                    odds["moneyline_away"] = decimal_odds
        
        elif "spread" in market_name or "handicap" in market_name:
            for choice in choices:
                name = choice.get("name", "")
                fractional = choice.get("fractionalValue", "")
                try:
                    if "/" in fractional:
                        num, den = fractional.split("/")
                        decimal_odds = 1 + float(num) / float(den)
                    else:
                        decimal_odds = float(fractional)
                except:
                    decimal_odds = None
                
                # Extract spread line from name (e.g., "(+5.5) Team Name")
                import re
                spread_match = re.search(r'\(([\+\-]?\d+\.?\d*)\)', name)
                spread_line = float(spread_match.group(1)) if spread_match else None
                
                if spread_line and spread_line > 0:
                    odds["spread_home"] = decimal_odds
                    odds["spread_home_line"] = spread_line
                elif spread_line and spread_line < 0:
                    odds["spread_away"] = decimal_odds
                    odds["spread_away_line"] = spread_line
        
        elif "total" in market_name:
            for choice in choices:
                name = choice.get("name", "").lower()
                fractional = choice.get("fractionalValue", "")
                try:
                    if "/" in fractional:
                        num, den = fractional.split("/")
                        decimal_odds = 1 + float(num) / float(den)
                    else:
                        decimal_odds = float(fractional)
                except:
                    decimal_odds = None
                
                # Extract total line
                import re
                total_match = re.search(r'(\d+\.?\d*)', name)
                if total_match:
                    odds["total_line"] = float(total_match.group(1))
                
                if "over" in name:
                    odds["total_over"] = decimal_odds
                elif "under" in name:
                    odds["total_under"] = decimal_odds
    
    return odds


# -----------------------------------------------------------------------------
# 5) Team Season Statistics
# -----------------------------------------------------------------------------
def get_basketball_team_stats(team_id, tournament_id, season_id):
    """Get team's season statistics."""
    # Try 'overall' first, then 'regularSeason' (NBA uses regularSeason)
    for stat_type in ['overall', 'regularSeason']:
        url = f"https://www.sofascore.com/api/v1/team/{team_id}/unique-tournament/{tournament_id}/season/{season_id}/statistics/{stat_type}"
        data = safe_get_json(url)
        if data and data.get("statistics"):
            break
    
    if not data:
        return {}
    
    stats = data.get("statistics", {})
    games = stats.get("matches", 1) or 1  # Avoid division by zero
    
    # Calculate per-game stats from totals
    points = stats.get("points", 0)
    points_against = stats.get("pointsAgainst", 0)
    rebounds = stats.get("rebounds", 0)
    assists = stats.get("assists", 0)
    steals = stats.get("steals", 0)
    blocks = stats.get("blocks", 0)
    turnovers = stats.get("turnovers", 0)
    
    return {
        "games_played": games,
        "points_per_game": round(points / games, 1) if points else None,
        "points_against_per_game": round(points_against / games, 1) if points_against else None,
        "rebounds_per_game": round(rebounds / games, 1) if rebounds else None,
        "assists_per_game": round(assists / games, 1) if assists else None,
        "steals_per_game": round(steals / games, 1) if steals else None,
        "blocks_per_game": round(blocks / games, 1) if blocks else None,
        "turnovers_per_game": round(turnovers / games, 1) if turnovers else None,
        "field_goal_pct": round(stats.get("fieldGoalsPercentage", 0), 1),
        "three_point_pct": round(stats.get("threePointsPercentage", 0), 1),
        "free_throw_pct": round(stats.get("freeThrowsPercentage", 0), 1),
    }


# -----------------------------------------------------------------------------
# 6) Last Matches (Recent Form)
# -----------------------------------------------------------------------------
def get_basketball_last_matches(team_id, count=10):
    """Get team's last matches."""
    url = f"https://www.sofascore.com/api/v1/team/{team_id}/events/last/0"
    data = safe_get_json(url)
    if not data:
        return []
    
    events = data.get("events", [])[:count]
    matches = []
    
    for e in events:
        home_team = e.get("homeTeam", {})
        away_team = e.get("awayTeam", {})
        home_score = e.get("homeScore", {}).get("current", 0)
        away_score = e.get("awayScore", {}).get("current", 0)
        
        is_home = home_team.get("id") == team_id
        team_score = home_score if is_home else away_score
        opponent_score = away_score if is_home else home_score
        opponent_name = away_team.get("name") if is_home else home_team.get("name")
        
        result = "W" if team_score > opponent_score else "L"
        
        matches.append({
            "event_id": e.get("id"),
            "date": e.get("startTimestamp"),
            "opponent": opponent_name,
            "is_home": is_home,
            "team_score": team_score,
            "opponent_score": opponent_score,
            "result": result,
            "total_points": team_score + opponent_score,
            "tournament": e.get("tournament", {}).get("name"),
        })
    
    return matches


# -----------------------------------------------------------------------------
# 7) Head-to-Head History
# -----------------------------------------------------------------------------
def get_basketball_h2h(match_id):
    """Get head-to-head history."""
    url = f"https://www.sofascore.com/api/v1/event/{match_id}/h2h"
    data = safe_get_json(url)
    if not data:
        return {"events": [], "summary": {}}
    
    events = data.get("teamDuel", {}).get("events", [])
    h2h_matches = []
    
    home_wins = 0
    away_wins = 0
    total_points = []
    
    for e in events[:10]:
        home_team = e.get("homeTeam", {}).get("name")
        away_team = e.get("awayTeam", {}).get("name")
        home_score = e.get("homeScore", {}).get("current", 0)
        away_score = e.get("awayScore", {}).get("current", 0)
        
        if home_score > away_score:
            home_wins += 1
        else:
            away_wins += 1
        
        total_points.append(home_score + away_score)
        
        h2h_matches.append({
            "date": e.get("startTimestamp"),
            "home_team": home_team,
            "away_team": away_team,
            "home_score": home_score,
            "away_score": away_score,
            "total": home_score + away_score,
        })
    
    return {
        "events": h2h_matches,
        "summary": {
            "home_wins": home_wins,
            "away_wins": away_wins,
            "avg_total": np.mean(total_points) if total_points else None,
        }
    }


# -----------------------------------------------------------------------------
# 8) Live Match Data
# -----------------------------------------------------------------------------
def get_basketball_live_data(match_id):
    """Get comprehensive live match data - formatted to match frontend expectations."""
    # Match details
    match = get_basketball_match_details(match_id)
    if not match:
        return {"success": False, "error": "Match not found"}
    
    home_score_obj = match.get("homeScore", {})
    away_score_obj = match.get("awayScore", {})
    status = match.get("status", {})
    
    # Build result in same format as football live data for frontend compatibility
    result = {
        "success": True,
        "match_id": match_id,
        "sport": "basketball",
        
        # Teams - same format as football
        "teams": {
            "home": {
                "id": match.get("homeTeam", {}).get("id"),
                "name": match.get("homeTeam", {}).get("name"),
                "shortName": match.get("homeTeam", {}).get("shortName", match.get("homeTeam", {}).get("name", "")[:3].upper())
            },
            "away": {
                "id": match.get("awayTeam", {}).get("id"),
                "name": match.get("awayTeam", {}).get("name"),
                "shortName": match.get("awayTeam", {}).get("shortName", match.get("awayTeam", {}).get("name", "")[:3].upper())
            }
        },
        
        # Score
        "score": {
            "home": home_score_obj.get("current", 0),
            "away": away_score_obj.get("current", 0),
        },
        
        # Quarters (basketball specific)
        "quarters": {
            "q1": {"home": home_score_obj.get("period1"), "away": away_score_obj.get("period1")},
            "q2": {"home": home_score_obj.get("period2"), "away": away_score_obj.get("period2")},
            "q3": {"home": home_score_obj.get("period3"), "away": away_score_obj.get("period3")},
            "q4": {"home": home_score_obj.get("period4"), "away": away_score_obj.get("period4")},
            "ot": {"home": home_score_obj.get("overtime"), "away": away_score_obj.get("overtime")},
        },
        
        # Status
        "status": {
            "code": status.get("code"),
            "description": status.get("description"),
            "type": status.get("type")
        },
        
        "tournament": match.get("tournament", {}).get("name", ""),
        "time": match.get("time", {}),
        
        # Placeholders (basketball doesn't have xG/shotmap like football)
        "shotmap": {"home": {"xg": 0, "shots": 0}, "away": {"xg": 0, "shots": 0}},
        "momentum": {"home_pressure_minutes": 0, "away_pressure_minutes": 0, "current_side": "neutral"},
        "incidents": [],
        "statistics": {},
        "odds": {},
        "lineups": {},
    }
    
    # Get live statistics
    stats_raw = get_basketball_statistics(match_id)
    all_stats = stats_raw.get("all", {})
    
    # Convert to frontend expected format
    for key, val in all_stats.items():
        if isinstance(val, dict) and "home" in val and "away" in val:
            # Create a display name
            display_name = key.replace("_", " ").title()
            result["statistics"][key] = {
                "name": display_name,
                "home": val["home"],
                "away": val["away"]
            }
    
    # Get lineups with live stats
    lineups = get_basketball_lineups(match_id)
    result["lineups"] = lineups
    
    # Get live odds
    odds = get_basketball_odds(match_id)
    if odds:
        # Format odds for frontend
        result["odds"] = {
            "moneyline": {
                "home": {"fractional": f"{odds.get('moneyline_home', 'N/A')}", "change": 0},
                "away": {"fractional": f"{odds.get('moneyline_away', 'N/A')}", "change": 0}
            },
            "spread": {
                "home": {"line": odds.get('spread_home_line'), "odds": odds.get('spread_home')},
                "away": {"line": odds.get('spread_away_line'), "odds": odds.get('spread_away')}
            },
            "total": {
                "line": odds.get('total_line'),
                "over": odds.get('total_over'),
                "under": odds.get('total_under')
            }
        }
    
    return result


# -----------------------------------------------------------------------------
# 9) Standings
# -----------------------------------------------------------------------------
def get_basketball_standings(tournament_id, season_id, home_team_id, away_team_id):
    """Get league standings for both teams."""
    url = f"https://www.sofascore.com/api/v1/unique-tournament/{tournament_id}/season/{season_id}/standings/total"
    data = safe_get_json(url)
    if not data:
        return {}
    
    standings = data.get("standings", [])
    result = {}
    
    for standing in standings:
        rows = standing.get("rows", [])
        for row in rows:
            team_id = row.get("team", {}).get("id")
            streak = row.get("streak")
            streak_val = streak.get("value") if isinstance(streak, dict) else streak
            
            if team_id == home_team_id:
                result["home_position"] = row.get("position")
                result["home_wins"] = row.get("wins")
                result["home_losses"] = row.get("losses")
                result["home_points_for"] = row.get("scoresFor")
                result["home_points_against"] = row.get("scoresAgainst")
                result["home_streak"] = streak_val
            elif team_id == away_team_id:
                result["away_position"] = row.get("position")
                result["away_wins"] = row.get("wins")
                result["away_losses"] = row.get("losses")
                result["away_points_for"] = row.get("scoresFor")
                result["away_points_against"] = row.get("scoresAgainst")
                result["away_streak"] = streak_val
    
    return result


# -----------------------------------------------------------------------------
# 10) Main Processing Function
# -----------------------------------------------------------------------------
def create_basketball_match_df(match_id):
    """Create main match DataFrame."""
    match = get_basketball_match_details(match_id)
    if not match:
        return pd.DataFrame()
    
    home_team = match.get("homeTeam", {})
    away_team = match.get("awayTeam", {})
    tournament = match.get("tournament", {})
    season = match.get("season", {})
    venue = match.get("venue", {})
    
    data = {
        "match_id": match_id,
        "home_team_id": home_team.get("id"),
        "away_team_id": away_team.get("id"),
        "home_team_name": home_team.get("name"),
        "away_team_name": away_team.get("name"),
        "tournament_name": tournament.get("name"),
        "tournament_id": tournament.get("uniqueTournament", {}).get("id"),
        "season_id": season.get("id"),
        "season_name": season.get("name"),
        "venue_name": venue.get("stadium", {}).get("name") if venue else None,
        "venue_city": venue.get("city", {}).get("name") if venue else None,
        "start_timestamp": match.get("startTimestamp"),
        "status": match.get("status", {}).get("type"),
    }
    
    return pd.DataFrame([data])


def process_basketball_match(match_id):
    """
    Process basketball match and return 3 DataFrames:
    1. df_match: Match details + odds + standings + team stats + H2H
    2. df_perf: Recent performance for both teams
    3. df_lineup: Lineups with player info
    """
    # 1. Basic match data
    df_match = create_basketball_match_df(match_id)
    if df_match.empty:
        return pd.DataFrame(), pd.DataFrame(), pd.DataFrame()
    
    tournament_id = df_match.iloc[0]["tournament_id"]
    season_id = df_match.iloc[0]["season_id"]
    home_tid = df_match.iloc[0]["home_team_id"]
    away_tid = df_match.iloc[0]["away_team_id"]
    home_team_name = df_match.iloc[0]["home_team_name"]
    away_team_name = df_match.iloc[0]["away_team_name"]
    
    # 1.1 Add odds
    odds = get_basketball_odds(match_id)
    for key, value in odds.items():
        df_match.at[0, key] = value
    
    # 1.2 Add standings
    standings = get_basketball_standings(tournament_id, season_id, home_tid, away_tid)
    for key, value in standings.items():
        df_match.at[0, key] = value
    
    # 1.3 Add team season stats
    if tournament_id and season_id:
        home_stats = get_basketball_team_stats(home_tid, tournament_id, season_id)
        for key, value in home_stats.items():
            df_match.at[0, f"home_{key}"] = value
        
        away_stats = get_basketball_team_stats(away_tid, tournament_id, season_id)
        for key, value in away_stats.items():
            df_match.at[0, f"away_{key}"] = value
    
    # 1.4 Add H2H summary
    h2h = get_basketball_h2h(match_id)
    h2h_summary = h2h.get("summary", {})
    df_match.at[0, "h2h_home_wins"] = h2h_summary.get("home_wins")
    df_match.at[0, "h2h_away_wins"] = h2h_summary.get("away_wins")
    df_match.at[0, "h2h_avg_total"] = h2h_summary.get("avg_total")
    
    # 2. Recent performance
    home_last = get_basketball_last_matches(home_tid, 10)
    away_last = get_basketball_last_matches(away_tid, 10)
    
    perf_rows = []
    for m in home_last:
        perf_rows.append({
            "team": home_team_name,
            "team_id": home_tid,
            **m
        })
    for m in away_last:
        perf_rows.append({
            "team": away_team_name,
            "team_id": away_tid,
            **m
        })
    
    df_perf = pd.DataFrame(perf_rows) if perf_rows else pd.DataFrame()
    
    # Calculate form stats
    if not df_perf.empty:
        for team_name, tid in [(home_team_name, home_tid), (away_team_name, away_tid)]:
            team_perf = df_perf[df_perf["team_id"] == tid]
            if not team_perf.empty:
                prefix = "home" if tid == home_tid else "away"
                wins = len(team_perf[team_perf["result"] == "W"])
                df_match.at[0, f"{prefix}_last10_wins"] = wins
                df_match.at[0, f"{prefix}_last10_losses"] = 10 - wins
                df_match.at[0, f"{prefix}_last10_avg_scored"] = team_perf["team_score"].mean()
                df_match.at[0, f"{prefix}_last10_avg_conceded"] = team_perf["opponent_score"].mean()
                df_match.at[0, f"{prefix}_last10_avg_total"] = team_perf["total_points"].mean()
    
    # 3. Lineups with season stats
    lineups = get_basketball_lineups_with_season_stats(match_id, tournament_id, season_id)
    lineup_rows = []
    
    for player in lineups.get("home", []):
        # Flatten season stats into player dict
        season = player.pop("season", {})
        for k, v in season.items():
            player[f"season_{k}"] = v
        lineup_rows.append({
            "team": home_team_name,
            "team_id": home_tid,
            **player
        })
    for player in lineups.get("away", []):
        season = player.pop("season", {})
        for k, v in season.items():
            player[f"season_{k}"] = v
        lineup_rows.append({
            "team": away_team_name,
            "team_id": away_tid,
            **player
        })
    
    df_lineup = pd.DataFrame(lineup_rows) if lineup_rows else pd.DataFrame()
    
    return df_match, df_perf, df_lineup


# -----------------------------------------------------------------------------
# 11) Generate Prompt Data
# -----------------------------------------------------------------------------
def generate_basketball_prompt_data(match_id):
    """Generate formatted data for the basketball analysis prompt."""
    df_match, df_perf, df_lineup = process_basketball_match(match_id)
    
    if df_match.empty:
        return None
    
    row = df_match.iloc[0]
    
    # Format match info
    prompt_data = {
        "match_info": {
            "home_team": row.get("home_team_name"),
            "away_team": row.get("away_team_name"),
            "tournament": row.get("tournament_name"),
            "venue": row.get("venue_name"),
        },
        "odds": {
            "moneyline_home": row.get("moneyline_home"),
            "moneyline_away": row.get("moneyline_away"),
            "spread_home": row.get("spread_home"),
            "spread_home_line": row.get("spread_home_line"),
            "spread_away": row.get("spread_away"),
            "spread_away_line": row.get("spread_away_line"),
            "total_over": row.get("total_over"),
            "total_under": row.get("total_under"),
            "total_line": row.get("total_line"),
        },
        "standings": {
            "home_position": row.get("home_position"),
            "home_record": f"{row.get('home_wins', 0)}-{row.get('home_losses', 0)}",
            "away_position": row.get("away_position"),
            "away_record": f"{row.get('away_wins', 0)}-{row.get('away_losses', 0)}",
        },
        "team_stats": {
            "home": {
                "ppg": row.get("home_points_per_game"),
                "opp_ppg": row.get("home_points_against_per_game"),
                "rpg": row.get("home_rebounds_per_game"),
                "apg": row.get("home_assists_per_game"),
                "fg_pct": row.get("home_field_goal_pct"),
                "three_pct": row.get("home_three_point_pct"),
            },
            "away": {
                "ppg": row.get("away_points_per_game"),
                "opp_ppg": row.get("away_points_against_per_game"),
                "rpg": row.get("away_rebounds_per_game"),
                "apg": row.get("away_assists_per_game"),
                "fg_pct": row.get("away_field_goal_pct"),
                "three_pct": row.get("away_three_point_pct"),
            },
        },
        "recent_form": {
            "home_last10": f"{row.get('home_last10_wins', 0)}-{10 - row.get('home_last10_wins', 0)}",
            "home_avg_scored": row.get("home_last10_avg_scored"),
            "home_avg_total": row.get("home_last10_avg_total"),
            "away_last10": f"{row.get('away_last10_wins', 0)}-{10 - row.get('away_last10_wins', 0)}",
            "away_avg_scored": row.get("away_last10_avg_scored"),
            "away_avg_total": row.get("away_last10_avg_total"),
        },
        "h2h": {
            "home_wins": row.get("h2h_home_wins"),
            "away_wins": row.get("h2h_away_wins"),
            "avg_total": row.get("h2h_avg_total"),
        },
        "df_match": df_match,
        "df_perf": df_perf,
        "df_lineup": df_lineup,
    }
    
    return prompt_data


if __name__ == "__main__":
    # Test with an NBA match
    match_id = 14417092
    print(f"Testing with match ID: {match_id}")
    
    df_match, df_perf, df_lineup = process_basketball_match(match_id)
    
    print(f"\ndf_match shape: {df_match.shape}")
    print(f"df_perf shape: {df_perf.shape}")
    print(f"df_lineup shape: {df_lineup.shape}")
    
    if not df_match.empty:
        print(f"\nMatch: {df_match.iloc[0]['home_team_name']} vs {df_match.iloc[0]['away_team_name']}")
        print(f"Moneyline: {df_match.iloc[0].get('moneyline_home')} / {df_match.iloc[0].get('moneyline_away')}")
