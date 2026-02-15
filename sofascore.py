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

# Retry stratejisi: DNS, connection, timeout hatalarında otomatik tekrar dene
retry_strategy = Retry(
    total=5,  # Toplam 5 deneme
    backoff_factor=1,  # 1s, 2s, 4s, 8s, 16s bekleme
    status_forcelist=[429, 500, 502, 503, 504],  # Bu HTTP kodlarında tekrar dene
    allowed_methods=["GET", "POST"],  # GET ve POST için geçerli
    raise_on_status=False,  # Hata fırlatma, response dön
)

adapter = HTTPAdapter(
    max_retries=retry_strategy,
    pool_connections=10,  # Connection pool boyutu
    pool_maxsize=20,  # Max connection sayısı
)

session = requests.Session()
session.headers.update(HEADERS)
session.mount("https://", adapter)
session.mount("http://", adapter)

# Request timeout (saniye)
DEFAULT_TIMEOUT = 30


def safe_get(url, timeout=DEFAULT_TIMEOUT):
    """
    Güvenli GET isteği - DNS/connection hatalarını yakalar ve retry yapar.
    """
    try:
        resp = session.get(url, timeout=timeout)
        return resp
    except requests.exceptions.ConnectionError as e:
        print(f"[Connection Error] {url}: {e}")
        # Manuel retry with longer wait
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
    """
    Güvenli GET isteği + JSON parse. None veya dict döner.
    """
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
# 1) Maç Detayları (event/{match_id}) ve Pregame-Form (event/{match_id}/pregame-form)
# -----------------------------------------------------------------------------
def get_match_details(match_id):
    url = f"https://www.sofascore.com/api/v1/event/{match_id}"
    resp = safe_get(url)
    if resp is None:
        return None
    if resp.status_code == 200:
        return resp.json()
    else:
        print(f"[get_match_details] HTTP {resp.status_code}")
        return None


def get_pregame_form(match_id):
    url = f"https://www.sofascore.com/api/v1/event/{match_id}/pregame-form"
    resp = safe_get(url)
    if resp is None:
        return None
    if resp.status_code == 200:
        return resp.json()
    else:
        print(f"[get_pregame_form] HTTP {resp.status_code}")
        return None


# -----------------------------------------------------------------------------
# 2) Tek maça ait JSON'ları "anlamlı" analiz DataFrame'ine dönüştürme
# -----------------------------------------------------------------------------
def parse_match_and_pregame_data(match_data, pregame_data):
    """
    - match_data: /event/{match_id} -> {"event": {...}}
    - pregame_data: /event/{match_id}/pregame-form -> {"homeTeam": {...}, "awayTeam": {...}, ...}

    Burada "event" JSON'unu parse ederek:
      - match_id, start_timestamp, league, takımların isimleri, skor, hakem, stat vs.
    Pregame JSON'unu parse ederek:
      - form (W, D, L dizisi),
      - position, value (puan gibi)...

    Tek satırlık bir dict döndürür, daha sonra DataFrame'de satır olarak kullanılabilir.
    """
    if not match_data or "event" not in match_data:
        return {}

    event = match_data["event"]

    # -----------------------------
    # A) Temel maç bilgileri
    # -----------------------------
    match_id = event.get("id")
    start_ts = event.get("startTimestamp")  # Unix time
    # Okunabilir tarih-saat (opsiyonel)
    start_dt = (datetime.datetime.utcfromtimestamp(start_ts) if start_ts else None)

    status_info = event.get("status", {})
    status_code = status_info.get("code")
    status_description = status_info.get("description", "")

    # Turnuva bilgisi
    tournament = event.get("tournament", {})
    tournament_id = tournament.get("id")
    league_name = tournament.get("name")
    unique_tourn = tournament.get("uniqueTournament", {})
    unique_tournament_id = unique_tourn.get("id")

    # Sezon bilgisi
    season_dict = event.get("season", {})
    season_id = season_dict.get("id")
    season_name = season_dict.get("name")

    # Hakem
    referee = event.get("referee", {})
    referee_name = referee.get("name", "")
    referee_country = referee.get("country", {}).get("name", "")
    
    # Hakem istatistikleri
    referee_games = referee.get("games", 0)
    referee_yellow_cards = referee.get("yellowCards", 0)
    referee_red_cards = referee.get("redCards", 0)
    referee_yellow_red_cards = referee.get("yellowRedCards", 0)
    
    # Maç başına kart ortalamaları (games > 0 kontrolü)
    referee_yellow_per_game = round(referee_yellow_cards / referee_games, 2) if referee_games > 0 else 0
    referee_red_per_game = round(referee_red_cards / referee_games, 2) if referee_games > 0 else 0
    referee_yellow_red_per_game = round(referee_yellow_red_cards / referee_games, 2) if referee_games > 0 else 0

    # Stat bilgisi
    venue = event.get("venue", {})
    venue_name = venue.get("name", "")
    venue_city = venue.get("city", {}).get("name", "")
    venue_capacity = venue.get("capacity")

    # Skor (homeScore, awayScore) => Bazı maçlar başlamamış olabilir
    home_score_data = event.get("homeScore", {})
    away_score_data = event.get("awayScore", {})

    home_score = home_score_data.get("current")
    away_score = away_score_data.get("current")

    # Takım bilgileri
    home_team = event.get("homeTeam", {})
    away_team = event.get("awayTeam", {})

    home_team_name = home_team.get("name", "")
    away_team_name = away_team.get("name", "")
    home_team_id = home_team.get("id")
    away_team_id = away_team.get("id")
    
    # Menajer bilgileri
    home_manager = home_team.get("manager", {}).get("name", "")
    away_manager = away_team.get("manager", {}).get("name", "")

    # -----------------------------
    # B) Pregame form verileri
    # -----------------------------
    # Örnek format:
    # {
    #   "homeTeam": {
    #       "avgRating": "6.92",
    #       "position": 5,
    #       "value": "30",
    #       "form": ["W","L","D","D","L"]
    #    },
    #   "awayTeam": {...},
    #   "label": "Pts"
    # }
    if pregame_data:
        home_pregame = pregame_data.get("homeTeam", {})
        away_pregame = pregame_data.get("awayTeam", {})

        home_form_list = home_pregame.get("form", [])
        away_form_list = away_pregame.get("form", [])

        # Diziyi string'e çevirebiliriz ("W,L,D" gibi) ya da list olarak bırakabiliriz
        home_form = ",".join(home_form_list) if home_form_list else None
        away_form = ",".join(away_form_list) if away_form_list else None

        home_position = home_pregame.get("position")
        away_position = away_pregame.get("position")

        home_value = home_pregame.get("value")
        away_value = away_pregame.get("value")
    else:
        # pregame_data yoksa None atayalım
        home_form = None
        away_form = None
        home_position = None
        away_position = None
        home_value = None
        away_value = None

    # -----------------------------
    # C) Tek satırlık analiz dict'i
    # -----------------------------
    row = {
        "match_id": match_id,
        "start_timestamp": start_ts,
        "start_datetime_utc": start_dt,
        "status_code": status_code,
        "status_description": status_description,

        "league_name": league_name,
        "unique_tournament_id": unique_tournament_id,
        "season_id": season_id,
        "season_name": season_name,

        "referee_name": referee_name,
        "referee_country": referee_country,
        "referee_total_games": referee_games,
        "referee_total_yellow_cards": referee_yellow_cards,
        "referee_total_red_cards": referee_red_cards,
        "referee_total_yellow_red_cards": referee_yellow_red_cards,
        "referee_yellow_cards_per_game": referee_yellow_per_game,
        "referee_red_cards_per_game": referee_red_per_game,
        "referee_yellow_red_cards_per_game": referee_yellow_red_per_game,
        
        "venue_name": venue_name,
        "venue_city": venue_city,
        "venue_capacity": venue_capacity,

        "home_team_id": home_team_id,
        "home_team_name": home_team_name,
        "home_manager": home_manager,
        "home_score": home_score,
        "home_form": home_form,
        "home_position": home_position,
        "home_value": home_value,

        "away_team_id": away_team_id,
        "away_team_name": away_team_name,
        "away_manager": away_manager,
        "away_score": away_score,
        "away_form": away_form,
        "away_position": away_position,
        "away_value": away_value,
    }
    return row


def create_match_analysis_df(match_id):
    """
    Tüm verileri çekip parse_match_and_pregame_data ile
    anlamlı bir analiz DataFrame'ine dönüştürür (tek satır).
    """
    match_data = get_match_details(match_id)
    pregame_data = get_pregame_form(match_id)

    row = parse_match_and_pregame_data(match_data, pregame_data)
    df = pd.DataFrame([row])  # Tek satırlık DF
    return df


# -----------------------------------------------------------------------------
# 2.1) Bahis Oranları: /event/{id}/odds/1/featured
# -----------------------------------------------------------------------------
def get_match_odds(match_id):
    """
    Maç için 1X2 bahis oranlarını çeker.
    Döndürülen dict: home_odds, draw_odds, away_odds + initial değerler + movement
    """
    url = f"https://www.sofascore.com/api/v1/event/{match_id}/odds/1/featured"
    resp = safe_get(url)
    if resp is None or resp.status_code != 200:
        return {}
    
    data = resp.json()
    featured = data.get("featured", {}).get("default", {})
    choices = featured.get("choices", [])
    
    result = {}
    
    for choice in choices:
        name = choice.get("name")  # "1", "X", "2"
        frac_value = choice.get("fractionalValue", "")
        initial_frac = choice.get("initialFractionalValue", "")
        change = choice.get("change", 0)  # -1, 0, 1 (düşüş, sabit, yükseliş)
        
        # Fractional to decimal conversion (e.g., "19/10" -> 2.9)
        def frac_to_decimal(frac_str):
            if not frac_str or "/" not in frac_str:
                return None
            try:
                num, denom = frac_str.split("/")
                return round(1 + float(num) / float(denom), 2)
            except:
                return None
        
        decimal_odds = frac_to_decimal(frac_value)
        initial_decimal = frac_to_decimal(initial_frac)
        
        if name == "1":
            result["odds_home"] = decimal_odds
            result["odds_home_initial"] = initial_decimal
            result["odds_home_change"] = change
        elif name == "X":
            result["odds_draw"] = decimal_odds
            result["odds_draw_initial"] = initial_decimal
            result["odds_draw_change"] = change
        elif name == "2":
            result["odds_away"] = decimal_odds
            result["odds_away_initial"] = initial_decimal
            result["odds_away_change"] = change
    
    # Implied probabilities hesapla
    if result.get("odds_home") and result.get("odds_draw") and result.get("odds_away"):
        total = (1/result["odds_home"]) + (1/result["odds_draw"]) + (1/result["odds_away"])
        result["implied_prob_home"] = round((1/result["odds_home"]) / total, 4)
        result["implied_prob_draw"] = round((1/result["odds_draw"]) / total, 4)
        result["implied_prob_away"] = round((1/result["odds_away"]) / total, 4)
    
    return result


# -----------------------------------------------------------------------------
# 2.2) Lig Sıralaması: /unique-tournament/{id}/season/{id}/standings/total
# -----------------------------------------------------------------------------
def get_standings(tournament_id, season_id, home_team_id, away_team_id):
    """
    Lig sıralamasından her iki takımın puan durumunu çeker.
    Döndürülen dict: home_standing_*, away_standing_* prefix'li sütunlar
    """
    url = f"https://www.sofascore.com/api/v1/unique-tournament/{tournament_id}/season/{season_id}/standings/total"
    resp = safe_get(url)
    if resp is None or resp.status_code != 200:
        return {}
    
    standings = resp.json().get("standings", [])
    if not standings:
        return {}
    
    rows = standings[0].get("rows", [])
    
    result = {}
    
    for row in rows:
        team_id = row.get("team", {}).get("id")
        
        if team_id == home_team_id:
            prefix = "home_standing_"
        elif team_id == away_team_id:
            prefix = "away_standing_"
        else:
            continue
        
        result[f"{prefix}position"] = row.get("position")
        result[f"{prefix}points"] = row.get("points")
        result[f"{prefix}wins"] = row.get("wins")
        result[f"{prefix}draws"] = row.get("draws")
        result[f"{prefix}losses"] = row.get("losses")
        result[f"{prefix}goals_for"] = row.get("scoresFor")
        result[f"{prefix}goals_against"] = row.get("scoresAgainst")
        result[f"{prefix}goal_diff"] = (row.get("scoresFor", 0) or 0) - (row.get("scoresAgainst", 0) or 0)
        result[f"{prefix}matches_played"] = row.get("matches")
        
        # Ek: PPG (points per game)
        matches = row.get("matches", 0) or 0
        points = row.get("points", 0) or 0
        if matches > 0:
            result[f"{prefix}ppg"] = round(points / matches, 2)
    
    return result


# -----------------------------------------------------------------------------
# 2.3) Takım Sezon İstatistikleri
# -----------------------------------------------------------------------------
def get_team_season_stats(team_id, tournament_id, season_id):
    """
    Takımın sezonluk istatistiklerini çeker: gol, şut, vb.
    Ayrıca taktik feature'ları da hesaplar.
    """
    url = f"https://www.sofascore.com/api/v1/team/{team_id}/unique-tournament/{tournament_id}/season/{season_id}/statistics/overall"
    resp = safe_get(url)
    if resp is None or resp.status_code != 200:
        return {}
    
    stats = resp.json().get("statistics", {})
    matches = stats.get("matches", 1) or 1
    
    # Temel istatistikler
    result = {
        "goals_scored": stats.get("goalsScored"),
        "goals_conceded": stats.get("goalsConceded"),
        "total_shots": stats.get("shots"),
        "shots_on_target": stats.get("shotsOnTarget"),
        "penalty_goals": stats.get("penaltyGoals"),
        "penalties_taken": stats.get("penaltiesTaken"),
        "free_kick_goals": stats.get("freeKickGoals"),
        "own_goals": stats.get("ownGoals"),
        "yellow_cards": stats.get("yellowCards"),
        "red_cards": stats.get("redCards"),
        "avg_possession": stats.get("averageBallPossession"),
        "big_chances_created": stats.get("bigChancesCreated"),
        "big_chances_missed": stats.get("bigChancesMissed"),
        "accurate_passes_pct": stats.get("accuratePassesPercentage"),
        "successful_dribbles_pct": stats.get("successfulDribblesPercentage"),
        "tackles_won_pct": stats.get("tacklesWonPercentage"),
        "clean_sheets": stats.get("cleanSheets"),
    }
    
    # ===========================================
    # TAKTİK FEATURE ENGINEERING
    # ===========================================
    
    # Ofansif stil metrikleri
    total_passes = stats.get("totalPasses", 1) or 1
    total_shots = stats.get("shots", 1) or 1
    goals_scored = stats.get("goalsScored", 1) or 1
    
    # Direct play oranı (uzun paslar / toplam pas)
    long_balls = stats.get("totalLongBalls", 0) or 0
    result["tactic_direct_play_ratio"] = round(long_balls / total_passes, 4)
    
    # Orta yapma eğilimi
    total_crosses = stats.get("totalCrosses", 0) or 0
    result["tactic_crossing_per_game"] = round(total_crosses / matches, 2)
    
    # Kontra atak eğilimi
    fast_break_goals = stats.get("fastBreakGoals", 0) or 0
    result["tactic_counter_attack_ratio"] = round(fast_break_goals / goals_scored, 4) if goals_scored > 0 else 0
    
    # Şut mesafesi eğilimi (dışarıdan şutlar / toplam şut)
    shots_outside = stats.get("shotsFromOutsideTheBox", 0) or 0
    result["tactic_long_shot_ratio"] = round(shots_outside / total_shots, 4) if total_shots > 0 else 0
    
    # Pressing yoğunluğu (son 1/3'te top kazanma)
    possession_won_att = stats.get("possessionWonAttThird", 0) or 0
    result["tactic_pressing_intensity"] = round(possession_won_att / matches, 2)
    
    # Defansif stil metrikleri
    
    # Yüksek çizgi göstergesi (rakibe verilen ofsaytlar)
    offsides_against = stats.get("offsidesAgainst", 0) or 0
    result["tactic_high_line_indicator"] = round(offsides_against / matches, 2)
    
    # Düello hakimiyeti
    result["tactic_ground_duels_won_pct"] = stats.get("groundDuelsWonPercentage", 0)
    result["tactic_aerial_duels_won_pct"] = stats.get("aerialDuelsWonPercentage", 0)
    
    # Top kontrolü metrikleri
    result["tactic_possession_avg"] = stats.get("averageBallPossession", 50)
    result["tactic_pass_accuracy"] = stats.get("accuratePassesPercentage", 0)
    
    # Maç başı metrikler
    result["tactic_shots_per_game"] = round((stats.get("shots", 0) or 0) / matches, 2)
    result["tactic_shots_on_target_per_game"] = round((stats.get("shotsOnTarget", 0) or 0) / matches, 2)
    result["tactic_big_chances_per_game"] = round((stats.get("bigChances", 0) or 0) / matches, 2)
    result["tactic_fouls_per_game"] = round((stats.get("fouls", 0) or 0) / matches, 2)
    
    # Defansif yoğunluk
    result["tactic_tackles_per_game"] = round((stats.get("tackles", 0) or 0) / matches, 2)
    result["tactic_interceptions_per_game"] = round((stats.get("interceptions", 0) or 0) / matches, 2)
    result["tactic_clearances_per_game"] = round((stats.get("clearances", 0) or 0) / matches, 2)
    
    # ===========================================
    # KORNER METRİKLERİ
    # ===========================================
    corners_for = stats.get("corners", 0) or 0
    corners_against = stats.get("cornersAgainst", 0) or 0
    
    result["corners_total"] = corners_for
    result["corners_against_total"] = corners_against
    result["corners_per_game"] = round(corners_for / matches, 2)
    result["corners_against_per_game"] = round(corners_against / matches, 2)
    
    # Korner oranı (>1 = ofansif baskı, <1 = savunmada)
    if corners_against > 0:
        result["corner_ratio"] = round(corners_for / corners_against, 2)
    else:
        result["corner_ratio"] = round(corners_for, 2) if corners_for > 0 else 1.0
    
    # Toplam korner beklentisi (kendi + rakip)
    result["corners_total_per_game"] = round((corners_for + corners_against) / matches, 2)
    
    # ===========================================
    # KART METRİKLERİ
    # ===========================================
    fouls = stats.get("fouls", 0) or 0
    yellow_cards = stats.get("yellowCards", 0) or 0
    red_cards = stats.get("redCards", 0) or 0
    yellow_red_cards = stats.get("yellowRedCards", 0) or 0
    
    # Kendi kartları
    result["fouls_total"] = fouls
    result["fouls_per_game"] = round(fouls / matches, 2)
    result["yellow_cards_per_game"] = round(yellow_cards / matches, 2)
    result["red_cards_per_game"] = round(red_cards / matches, 2)
    result["total_cards"] = yellow_cards + red_cards + yellow_red_cards
    result["cards_per_game"] = round((yellow_cards + red_cards + yellow_red_cards) / matches, 2)
    
    # Faul başına kart oranı (disiplin göstergesi)
    if fouls > 0:
        result["cards_per_foul_ratio"] = round((yellow_cards + red_cards) / fouls, 4)
    else:
        result["cards_per_foul_ratio"] = 0
    
    # Rakibe verilen kartlar (rakip agresifliği)
    yellow_against = stats.get("yellowCardsAgainst", 0) or 0
    red_against = stats.get("redCardsAgainst", 0) or 0
    result["opponent_cards_per_game"] = round((yellow_against + red_against) / matches, 2)
    
    return result


# -----------------------------------------------------------------------------
# 2.4) H2H Geçmişi
# -----------------------------------------------------------------------------
def get_h2h_summary(match_id):
    """
    İki takım arasındaki karşılıklı geçmişi özetler.
    """
    url = f"https://www.sofascore.com/api/v1/event/{match_id}/h2h/events"
    resp = safe_get(url)
    if resp is None or resp.status_code != 200:
        return {}
    
    events = resp.json().get("events", [])
    if not events:
        return {}
    
    # İlk maçtan takım ID'lerini al
    first_event = events[0]
    team1_id = first_event.get("homeTeam", {}).get("id")
    team2_id = first_event.get("awayTeam", {}).get("id")
    
    team1_wins = 0
    team2_wins = 0
    draws = 0
    team1_goals = 0
    team2_goals = 0
    
    for ev in events[:10]:  # Son 10 maç
        home_id = ev.get("homeTeam", {}).get("id")
        away_id = ev.get("awayTeam", {}).get("id")
        home_score = ev.get("homeScore", {}).get("current", 0) or 0
        away_score = ev.get("awayScore", {}).get("current", 0) or 0
        winner = ev.get("winnerCode")  # 1=home, 2=away, 3=draw
        
        # Hangi takım hangi tarafta?
        if home_id == team1_id:
            team1_goals += home_score
            team2_goals += away_score
            if winner == 1:
                team1_wins += 1
            elif winner == 2:
                team2_wins += 1
            else:
                draws += 1
        else:
            team1_goals += away_score
            team2_goals += home_score
            if winner == 2:
                team1_wins += 1
            elif winner == 1:
                team2_wins += 1
            else:
                draws += 1
    
    total = len(events[:10])
    
    return {
        "h2h_total_matches": total,
        "h2h_home_wins": team1_wins,  # İlk takım (genelde home)
        "h2h_away_wins": team2_wins,
        "h2h_draws": draws,
        "h2h_home_goals_avg": round(team1_goals / total, 2) if total > 0 else None,
        "h2h_away_goals_avg": round(team2_goals / total, 2) if total > 0 else None,
    }


# -----------------------------------------------------------------------------
# 2.5) Dinlenme Günü Hesaplama
# -----------------------------------------------------------------------------
def get_rest_days(team_id, current_match_timestamp):
    """
    Takımın son maçından bu maça kaç gün dinlendiğini hesaplar.
    """
    url = f"https://www.sofascore.com/api/v1/team/{team_id}/events/last/0"
    resp = safe_get(url)
    if resp is None or resp.status_code != 200:
        return None
    
    events = resp.json().get("events", [])
    if not events:
        return None
    
    # En son oynanan maçı bul (status = finished)
    for ev in events:
        ev_status = ev.get("status", {}).get("code", 0)
        if ev_status == 100:  # 100 = Finished
            last_match_ts = ev.get("startTimestamp")
            if last_match_ts and current_match_timestamp:
                rest_seconds = current_match_timestamp - last_match_ts
                rest_days = rest_seconds / (24 * 3600)
                return round(rest_days, 1)
    
    return None


# -----------------------------------------------------------------------------
# 2.6) Oyuncu Geçmiş Rakip Analizi
# -----------------------------------------------------------------------------
def get_player_opponent_history(player_id, n_matches=5):
    """
    Oyuncunun son N maçındaki rakip oyuncuları ve onların özelliklerini çeker.
    
    Returns:
        dict: Özet bilgiler - karşılaştığı oyuncu tipleri, ortalama rakip kalitesi vb.
    """
    # Oyuncunun son maçlarını al
    url = f"https://www.sofascore.com/api/v1/player/{player_id}/events/last/0"
    resp = safe_get(url)
    if resp is None or resp.status_code != 200:
        return {}
    
    events = resp.json().get("events", [])[:n_matches]
    if not events:
        return {}
    
    opponent_ratings = []
    opponent_heights = []
    opponent_ages = []
    opponent_market_values = []
    opponent_positions = []
    
    for ev in events:
        event_id = ev.get("id")
        home_team_id = ev.get("homeTeam", {}).get("id")
        away_team_id = ev.get("awayTeam", {}).get("id")
        
        # Oyuncunun hangi takımda olduğunu bul
        # Lineup'ı çek
        lineup_url = f"https://www.sofascore.com/api/v1/event/{event_id}/lineups"
        lineup_resp = safe_get(lineup_url)
        if lineup_resp is None or lineup_resp.status_code != 200:
            continue
        
        lineup_data = lineup_resp.json()
        
        # Oyuncunun takımını belirle
        player_team = None
        for side in ["home", "away"]:
            players = lineup_data.get(side, {}).get("players", [])
            for p in players:
                if p.get("player", {}).get("id") == player_id:
                    player_team = side
                    break
            if player_team:
                break
        
        if not player_team:
            continue
        
        # Rakip takımın oyuncularını al
        opponent_side = "away" if player_team == "home" else "home"
        opponent_players = lineup_data.get(opponent_side, {}).get("players", [])
        
        for opp in opponent_players:
            if opp.get("substitute", True):
                continue  # Sadece ilk 11
            
            opp_info = opp.get("player", {})
            
            # Rating
            avg_rating = opp.get("avgRating")
            if avg_rating:
                try:
                    opponent_ratings.append(float(avg_rating))
                except:
                    pass
            
            # Height
            height = opp_info.get("height")
            if height:
                opponent_heights.append(height)
            
            # Market value
            mv = opp_info.get("proposedMarketValueRaw", {}).get("value")
            if mv:
                opponent_market_values.append(mv)
            
            # Position
            pos = opp.get("position")
            if pos:
                opponent_positions.append(pos)
    
    # Özet hesapla
    result = {}
    
    if opponent_ratings:
        result["opp_avg_rating"] = round(sum(opponent_ratings) / len(opponent_ratings), 2)
        result["opp_max_rating"] = round(max(opponent_ratings), 2)
    
    if opponent_heights:
        result["opp_avg_height"] = round(sum(opponent_heights) / len(opponent_heights), 1)
    
    if opponent_market_values:
        result["opp_avg_market_value"] = round(sum(opponent_market_values) / len(opponent_market_values))
        result["opp_total_market_value_faced"] = sum(opponent_market_values)
    
    # Pozisyon dağılımı
    if opponent_positions:
        from collections import Counter
        pos_counts = Counter(opponent_positions)
        total_pos = len(opponent_positions)
        result["opp_defenders_faced_pct"] = round(sum(pos_counts.get(p, 0) for p in ['G', 'D']) / total_pos, 2)
        result["opp_midfielders_faced_pct"] = round(pos_counts.get('M', 0) / total_pos, 2)
        result["opp_forwards_faced_pct"] = round(pos_counts.get('F', 0) / total_pos, 2)
    
    result["opp_matches_analyzed"] = len(events)
    
    return result


# -----------------------------------------------------------------------------
# 3) Takım Performans Grafiği: /team-performance-graph-data
# -----------------------------------------------------------------------------
def get_team_performance_graph_data(tournament_id, season_id, team_id):
    url = (
        f"https://www.sofascore.com/api/v1"
        f"/team/{team_id}"
        f"/events/last/0"
    )
    resp = safe_get(url)
    if resp is not None and resp.status_code == 200:
        return resp.json()
    else:
        status = resp.status_code if resp else "None"
        print(f"[get_team_performance_graph_data] HTTP {status}")
        return None


def parse_team_performance_graph(perf_data):
    """
    Yeni endpoint yanıtı örneği:

    {
        "events": [ { ... event object ... }, ... ]
    }

    Artık 'graphData' yok. Doğrudan 'events' listesini satırlara dönüştürür.
    add_statistics_to_df için gerekli alanlar: event_id, home_team_name, away_team_name.
    """
    if not perf_data or "events" not in perf_data:
        return pd.DataFrame()

    rows = []
    for ev in perf_data.get("events", []):
        try:
            event_id = ev.get("id")
            home_team = ev.get("homeTeam", {}) or {}
            away_team = ev.get("awayTeam", {}) or {}
            home_score_obj = ev.get("homeScore", {}) or {}
            away_score_obj = ev.get("awayScore", {}) or {}

            start_ts = ev.get("startTimestamp")
            start_dt = (datetime.datetime.utcfromtimestamp(start_ts) if start_ts else None)

            row = {
                "event_id": event_id,
                "home_team_name": home_team.get("name", ""),
                "away_team_name": away_team.get("name", ""),
                "home_score": home_score_obj.get("current"),
                "away_score": away_score_obj.get("current"),
                "winner_code": ev.get("winnerCode"),
                "status_description": (ev.get("status", {}) or {}).get("description", ""),
                "event_start_ts": start_ts,
                "event_start_datetime": start_dt,
                "tournament_id": (ev.get("tournament", {}) or {}).get("id"),
                "season_id": (ev.get("season", {}) or {}).get("id"),
            }
            rows.append(row)
        except Exception:
            # Sessizce geç; bozuk event satırı DF'i bozmasın
            continue

    return pd.DataFrame(rows)

# Legacy implementation (graphData-based) kept for reference:
# def parse_team_performance_graph(perf_data):
#     """
#     perf_data = {"graphData": [ { "week": 1, "position": 14, "events": [...], ... }, ... ] }
#
#     'graphData' bir liste, her eleman 1 hafta veya 1 dönem temsil eder.
#     Bu fonksiyon, her "hafta" için 1 satır oluşturacak.
#     İçindeki "events" bazen tek bir maç, bazen birden fazla olabilir (kupa + lig).
#     Örnek olarak bu "events" listesindeki ilk maçı parse ederek tabloya koyacağız.
#
#     İhtiyaca göre "events" listesindeki tüm maçları yine alt alta ekleyebilirsiniz.
#     Şimdilik 'ilk event' mantığıyla örnek sunuyorum.
#     """
#     if not perf_data or "graphData" not in perf_data:
#         return pd.DataFrame()
#
#     rows = []
#     for item in perf_data["graphData"]:
#         week = item.get("week")
#         position = item.get("position")
#         tf_start = item.get("timeframeStart")
#         tf_end = item.get("timeframeEnd")
#
#         # "events" -> list
#         events = item.get("events", [])
#         # Örnek: sadece ilk event'i parse edelim
#         if events:
#             ev = events[0]
#             # Maç ID, takımlar, skor vs.
#             event_id = ev.get("id")
#             home_team = ev.get("homeTeam", {})
#             away_team = ev.get("awayTeam", {})
#             home_name = home_team.get("name", "")
#             away_name = away_team.get("name", "")
#             home_score = ev.get("homeScore", {}).get("current")
#             away_score = ev.get("awayScore", {}).get("current")
#             winner_code = ev.get("winnerCode")
#             start_ts = ev.get("startTimestamp")
#             # Okunabilir tarih
#             start_dt = (datetime.datetime.utcfromtimestamp(start_ts) if start_ts else None)
#             status_desc = ev.get("status", {}).get("description", "")
#
#             row = {
#                 "week": week,
#                 "position": position,
#                 "timeframe_start_ts": tf_start,
#                 "timeframe_end_ts": tf_end,
#                 "event_id": event_id,
#                 "home_team_name": home_name,
#                 "away_team_name": away_name,
#                 "home_score": home_score,
#                 "away_score": away_score,
#                 "winner_code": winner_code,
#                 "status_description": status_desc,
#                 "event_start_ts": start_ts,
#                 "event_start_datetime": start_dt
#             }
#             rows.append(row)
#         else:
#             # Hiç event yoksa da en azından hafta bazlı veri ekleyebiliriz
#             row = {
#                 "week": week,
#                 "position": position,
#                 "timeframe_start_ts": tf_start,
#                 "timeframe_end_ts": tf_end,
#                 "event_id": None,
#                 "home_team_name": None,
#                 "away_team_name": None,
#                 "home_score": None,
#                 "away_score": None,
#                 "winner_code": None,
#                 "status_description": None,
#                 "event_start_ts": None,
#                 "event_start_datetime": None
#             }
#             rows.append(row)
#
#     df = pd.DataFrame(rows)
#     return df
def create_team_performance_graph_df(unique_tournament_id, season_id, team_id):
    """
    Belirtilen uniqueTournament + season + takım için
    get_team_performance_graph_data -> parse_team_performance_graph
    ve DataFrame döndür.
    """
    perf_data = get_team_performance_graph_data(unique_tournament_id, season_id, team_id)
    df = parse_team_performance_graph(perf_data)
    return df


# -----------------------------------------------------------------------------
# 4) Maç İstatistikleri: /event/{event_id}/statistics
# -----------------------------------------------------------------------------
def get_event_statistics(event_id):
    """
    Belirli bir event_id (maç ID) için
    SofaScore'dan /api/v1/event/{event_id}/statistics
    verisini JSON olarak döndürür.
    """
    url = f"https://www.sofascore.com/api/v1/event/{int(event_id)}/statistics"
    resp = safe_get(url)
    if resp is not None and resp.status_code == 200:
        return resp.json()
    else:
        status = resp.status_code if resp else "None"
        print(f"[get_event_statistics] HTTP {status} - event_id={event_id}")
        return None


def extract_match_statistics(stat_data):
    """
    Maç istatistiklerinden xG, korner, kart ve faul değerlerini çıkarır.
    Döner: dict with xg, corners, cards, fouls
    """
    if not stat_data or "statistics" not in stat_data:
        return {}
    
    result = {}
    
    for period_stats in stat_data.get("statistics", []):
        # Sadece "ALL" periyodunu al
        if period_stats.get("period") != "ALL":
            continue
        
        for group in period_stats.get("groups", []):
            for item in group.get("statisticsItems", []):
                name = item.get("name", "").lower()
                home_val = item.get("home")
                away_val = item.get("away")
                
                # Expected goals
                if "expected goals" in name or name == "xg":
                    try:
                        result["xg_home"] = float(home_val) if home_val else None
                        result["xg_away"] = float(away_val) if away_val else None
                    except (ValueError, TypeError):
                        pass
                
                # Big chances
                if "big chances" in name and "created" not in name and "missed" not in name:
                    try:
                        result["big_chances_home"] = int(home_val or 0)
                        result["big_chances_away"] = int(away_val or 0)
                    except (ValueError, TypeError):
                        pass
                
                # Kornerler
                if "corner" in name:
                    try:
                        result["corners_home"] = int(home_val or 0)
                        result["corners_away"] = int(away_val or 0)
                    except (ValueError, TypeError):
                        pass
                
                # Fauller
                if name == "fouls":
                    try:
                        result["fouls_home"] = int(home_val or 0)
                        result["fouls_away"] = int(away_val or 0)
                    except (ValueError, TypeError):
                        pass
                
                # Sarı kartlar
                if "yellow" in name and "card" in name:
                    try:
                        result["yellow_cards_home"] = int(home_val or 0)
                        result["yellow_cards_away"] = int(away_val or 0)
                    except (ValueError, TypeError):
                        pass
                
                # Kırmızı kartlar
                if "red" in name and "card" in name:
                    try:
                        result["red_cards_home"] = int(home_val or 0)
                        result["red_cards_away"] = int(away_val or 0)
                    except (ValueError, TypeError):
                        pass
    
    # Toplam kartlar
    if "yellow_cards_home" in result:
        result["total_cards_home"] = result.get("yellow_cards_home", 0) + result.get("red_cards_home", 0)
        result["total_cards_away"] = result.get("yellow_cards_away", 0) + result.get("red_cards_away", 0)
        result["total_cards_match"] = result["total_cards_home"] + result["total_cards_away"]
    
    # Toplam kornerler
    if "corners_home" in result:
        result["corners_total_match"] = result.get("corners_home", 0) + result.get("corners_away", 0)
    
    return result


# Eski fonksiyon için uyumluluk
def extract_xg_from_statistics(stat_data):
    """Eski fonksiyon - extract_match_statistics'e yönlendir"""
    return extract_match_statistics(stat_data)


def get_event_graph(event_id):
    """
    Belirli bir event_id için /event/{id}/graph verisini döndürür.
    İçerik: { "graphPoints": [{"minute": float, "value": int}], "periodTime": int, ... }
    """
    url = f"https://www.sofascore.com/api/v1/event/{int(event_id)}/graph"
    resp = safe_get(url)
    if resp is not None and resp.status_code == 200:
        return resp.json()
    else:
        status = resp.status_code if resp else "None"
        print(f"[get_event_graph] HTTP {status} - event_id={event_id}")
        return None


def summarize_event_graph(graph_data):
    """
    graph_data -> özet metrikler üretir.
    Dönen anahtarlar 'graph_' prefix'i ile başlar ki seçimde kolay dahil edilsin.
    """
    summary = {
        "graph_points_count": 0,
        "graph_max_value": None,
        "graph_min_value": None,
        "graph_abs_max_value": None,
        "graph_mean_value": None,
        "graph_sum_pos": None,
        "graph_sum_neg": None,
        "graph_pos_share": None,
        "graph_first_half_mean": None,
        "graph_second_half_mean": None,
        "graph_overtime_mean": None,
        # compact extras
        "graph_bins_9": None,           # 9x10'luk ortalamalar (int, virgülle ayrılmış)
        "graph_peaks3": None,           # en büyük |value| üç zirve: "m:val|m:val|m:val"
        "graph_run_pos_max_len": None,
        "graph_run_pos_max_mean": None,
        "graph_run_neg_max_len": None,
        "graph_run_neg_max_mean": None,
        "graph_first5_mean": None,
        "graph_last5_mean": None,
    }

    if not graph_data or "graphPoints" not in graph_data:
        return summary

    pts = graph_data.get("graphPoints", []) or []
    summary["graph_points_count"] = len(pts)

    values = [p.get("value") for p in pts if p.get("value") is not None]
    minutes = [p.get("minute") for p in pts if p.get("minute") is not None]

    if not values:
        return summary

    summary["graph_max_value"] = max(values)
    summary["graph_min_value"] = min(values)
    summary["graph_abs_max_value"] = max([abs(v) for v in values])
    summary["graph_mean_value"] = round(sum(values) / len(values), 3)

    # 9-bin (10 dakikalık) ortalamalar
    try:
        # Bin indeksini 0..8 aralığında tutalım
        bin_sums = [0.0] * 9
        bin_counts = [0] * 9
        for m, v in zip(minutes, values):
            if m is None or v is None:
                continue
            idx = int(min(8, max(0, (float(m) // 10))))
            bin_sums[idx] += float(v)
            bin_counts[idx] += 1
        bin_means = [int(round(bin_sums[i] / bin_counts[i])) if bin_counts[i] > 0 else 0 for i in range(9)]
        summary["graph_bins_9"] = ",".join(str(x) for x in bin_means)
    except Exception:
        summary["graph_bins_9"] = None

    # En yüksek |value| 3 zirve (minute:value)
    try:
        ranked = sorted([(abs(v), m, v) for m, v in zip(minutes, values) if v is not None and m is not None], reverse=True)
        top3 = ranked[:3]
        def _fmt_min(m):
            return ("%g" % float(m))
        peaks_str = "|".join(f"{_fmt_min(m)}:{int(round(v))}" for _, m, v in top3) if top3 else None
        summary["graph_peaks3"] = peaks_str
    except Exception:
        summary["graph_peaks3"] = None

    # Koşular (runs): ardışık pozitif/negatif maksimum uzunluk ve ortalama
    try:
        max_pos_len = 0; max_pos_sum = 0.0
        max_neg_len = 0; max_neg_sum = 0.0
        cur_len = 0; cur_sum = 0.0; cur_sign = 0
        for v in values:
            sign = 1 if v > 0 else (-1 if v < 0 else 0)
            if sign == 0:
                # run sonlandır
                if cur_sign > 0 and cur_len > max_pos_len:
                    max_pos_len = cur_len; max_pos_sum = cur_sum
                if cur_sign < 0 and cur_len > max_neg_len:
                    max_neg_len = cur_len; max_neg_sum = cur_sum
                cur_len = 0; cur_sum = 0.0; cur_sign = 0
                continue
            if cur_len == 0 or sign == cur_sign:
                cur_len += 1; cur_sum += v; cur_sign = sign
            else:
                # run değişti
                if cur_sign > 0 and cur_len > max_pos_len:
                    max_pos_len = cur_len; max_pos_sum = cur_sum
                if cur_sign < 0 and cur_len > max_neg_len:
                    max_neg_len = cur_len; max_neg_sum = cur_sum
                cur_len = 1; cur_sum = v; cur_sign = sign
        # kuyruğu kapat
        if cur_sign > 0 and cur_len > max_pos_len:
            max_pos_len = cur_len; max_pos_sum = cur_sum
        if cur_sign < 0 and cur_len > max_neg_len:
            max_neg_len = cur_len; max_neg_sum = cur_sum
        summary["graph_run_pos_max_len"] = int(max_pos_len) if max_pos_len else 0
        summary["graph_run_pos_max_mean"] = (round(max_pos_sum / max_pos_len, 3) if max_pos_len else None)
        summary["graph_run_neg_max_len"] = int(max_neg_len) if max_neg_len else 0
        summary["graph_run_neg_max_mean"] = (round(max_neg_sum / max_neg_len, 3) if max_neg_len else None)
    except Exception:
        pass

    # Başlangıç/bitis kısa özetler
    try:
        first5 = values[:5]
        last5 = values[-5:]
        summary["graph_first5_mean"] = (round(sum(first5)/len(first5), 3) if first5 else None)
        summary["graph_last5_mean"] = (round(sum(last5)/len(last5), 3) if last5 else None)
    except Exception:
        pass

    sum_pos = sum(v for v in values if v > 0)
    sum_neg = sum(v for v in values if v < 0)
    summary["graph_sum_pos"] = sum_pos
    summary["graph_sum_neg"] = sum_neg
    denom = (sum_pos + abs(sum_neg))
    summary["graph_pos_share"] = round(sum_pos / denom, 4) if denom > 0 else None

    period_time = graph_data.get("periodTime") or 45
    # ikinci yarı için eşik 2 * period_time
    first_half_vals = [p.get("value") for p in pts if p.get("minute") is not None and p.get("minute") <= period_time]
    second_half_vals = [p.get("value") for p in pts if p.get("minute") is not None and period_time < p.get("minute") <= 2 * period_time]
    overtime_vals = [p.get("value") for p in pts if p.get("minute") is not None and p.get("minute") > 2 * period_time]

    summary["graph_first_half_mean"] = (round(sum(first_half_vals) / len(first_half_vals), 3) if first_half_vals else None)
    summary["graph_second_half_mean"] = (round(sum(second_half_vals) / len(second_half_vals), 3) if second_half_vals else None)
    summary["graph_overtime_mean"] = (round(sum(overtime_vals) / len(overtime_vals), 3) if overtime_vals else None)

    return summary

def add_statistics_to_df(df_perf):
    """
    df_perf içinde event_id'leri olan satırlara istatistik sütunları ekler.
    Her bir istatistik için _home ve _away sütunları oluşturur.
    Tüm periyodlar (ALL, 1ST, 2ND) için istatistikleri ayrı sütunlarda tutar.
    """
    # Dinamik olarak sütunları oluşturacağız
    stat_columns = set()
    
    # Önce tüm event'leri dolaşıp mevcut tüm istatistik tiplerini bulalım
    for idx, row in df_perf.iterrows():
        event_id = row["event_id"]
        if pd.notna(event_id):
            stat_data = get_event_statistics(event_id)
            if stat_data is not None:
                try:
                    # Tüm periyodlar için istatistikleri topla
                    for period_stats in stat_data["statistics"]:
                        period = period_stats["period"].lower()  # "ALL", "1ST", "2ND"
                        for group in period_stats["groups"]:
                            for item in group.get("statisticsItems", []):
                                name = item.get("name", "").lower().replace(" ", "_")
                                # Her metrik için hem home hem away sütunu oluştur
                                stat_columns.add(f"{name}_{period}_home")
                                stat_columns.add(f"{name}_{period}_away")
                except Exception as e:
                    print(f"Error collecting statistics for event_id={event_id}: {str(e)}")
    
    # Bulunan tüm sütunları DataFrame'e ekle
    for col_name in stat_columns:
        df_perf[col_name] = np.nan

    # Şimdi tüm event'ler için istatistikleri doldur
    for idx, row in df_perf.iterrows():
        event_id = row["event_id"]
        if pd.notna(event_id):
            stat_data = get_event_statistics(event_id)
            if stat_data is not None:
                try:
                    # Tüm periyodlar için değerleri doldur
                    for period_stats in stat_data["statistics"]:
                        period = period_stats["period"].lower()  # "ALL", "1ST", "2ND"
                        for group in period_stats["groups"]:
                            for item in group.get("statisticsItems", []):
                                name = item.get("name", "").lower().replace(" ", "_")
                                home_val = item.get("home")
                                away_val = item.get("away")
                                
                                # Sütun adlarını oluştur
                                home_col = f"{name}_{period}_home"
                                away_col = f"{name}_{period}_away"
                                
                                # Değerleri ekle
                                if home_col in stat_columns:
                                    df_perf.at[idx, home_col] = home_val
                                if away_col in stat_columns:
                                    df_perf.at[idx, away_col] = away_val
                except Exception as e:
                    print(f"Error parsing statistics for event_id={event_id}: {str(e)}")

    return df_perf


def add_event_graph_to_df(df_perf):
    """
    df_perf içindeki her event_id için grafik metriklerini ekler.
    Sütunlar 'graph_' prefix'i ile eklenir ve ayrıca 'graph_points_json' saklanır.
    """
    graph_columns = [
        "graph_points_count",
        "graph_max_value",
        "graph_min_value",
        "graph_abs_max_value",
        "graph_mean_value",
        "graph_sum_pos",
        "graph_sum_neg",
        "graph_pos_share",
        "graph_first_half_mean",
        "graph_second_half_mean",
        "graph_overtime_mean",
        # compact
        "graph_bins_9",
        "graph_peaks3",
        "graph_run_pos_max_len",
        "graph_run_pos_max_mean",
        "graph_run_neg_max_len",
        "graph_run_neg_max_mean",
        "graph_first5_mean",
        "graph_last5_mean",
    ]

    for col in graph_columns:
        if col not in df_perf.columns:
            df_perf[col] = np.nan

    for idx, row in df_perf.iterrows():
        event_id = row.get("event_id")
        if pd.notna(event_id):
            g = get_event_graph(event_id)
            s = summarize_event_graph(g)
            for k, v in s.items():
                df_perf.at[idx, k] = v

    return df_perf


def add_match_stats_to_df(df_perf):
    """
    df_perf içindeki her event için xG, korner, kart metriklerini ekler.
    """
    stat_columns = [
        "xg_home", "xg_away", 
        "big_chances_home", "big_chances_away",
        "corners_home", "corners_away", "corners_total_match",
        "fouls_home", "fouls_away",
        "yellow_cards_home", "yellow_cards_away",
        "red_cards_home", "red_cards_away",
        "total_cards_home", "total_cards_away", "total_cards_match"
    ]
    
    for col in stat_columns:
        if col not in df_perf.columns:
            df_perf[col] = np.nan
    
    for idx, row in df_perf.iterrows():
        event_id = row.get("event_id")
        if pd.notna(event_id):
            stat_data = get_event_statistics(event_id)
            match_stats = extract_match_statistics(stat_data)
            for k, v in match_stats.items():
                df_perf.at[idx, k] = v
    
    return df_perf


# Eski fonksiyon için uyumluluk
def add_xg_to_df(df_perf):
    """Eski fonksiyon - add_match_stats_to_df'e yönlendir"""
    return add_match_stats_to_df(df_perf)


# -----------------------------------------------------------------------------
# 5) Maç Kadroları ve Oyuncu İstatistikleri
# -----------------------------------------------------------------------------
def get_match_lineups(match_id):
    """
    Belirli bir maç için ilk 11 ve yedek oyuncuların bilgilerini çeker.
    """
    url = f"https://www.sofascore.com/api/v1/event/{match_id}/lineups"
    resp = safe_get(url)
    if resp is not None and resp.status_code == 200:
        return resp.json()
    else:
        status = resp.status_code if resp else "None"
        print(f"[get_match_lineups] HTTP {status} - match_id={match_id}")
        return None


def get_player_statistics(player_id, tournament_id, season_id):
    """
    Belirli bir oyuncunun sezon istatistiklerini çeker.
    """
    url = f"https://www.sofascore.com/api/v1/player/{player_id}/unique-tournament/{tournament_id}/season/{season_id}/statistics/overall"
    resp = safe_get(url)
    if resp is not None and resp.status_code == 200:
        return resp.json()
    else:
        status = resp.status_code if resp else "None"
        print(f"[get_player_statistics] HTTP {status} - player_id={player_id}")
        return None


def get_player_heatmap_overall(player_id, tournament_id, season_id):
    """
    Oyuncunun sezonluk ısı haritası (overall) noktalarını döndürür.
    Endpoint: /player/{player_id}/unique-tournament/{tournament_id}/season/{season_id}/heatmap/overall
    """
    url = (
        f"https://www.sofascore.com/api/v1/player/{player_id}/unique-tournament/"
        f"{tournament_id}/season/{season_id}/heatmap/overall"
    )
    resp = safe_get(url)
    if resp is not None and resp.status_code == 200:
        return resp.json()
    else:
        status = resp.status_code if resp else "None"
        print(f"[get_player_heatmap_overall] HTTP {status} - player_id={player_id}")
        return None


def summarize_heatmap_points(points):
    """
    Basit özet: toplam nokta sayısı, toplam count, ağırlıklı centroid (x,y),
    yoğunluk bbox (min/max x,y). points: [{x:int, y:int, count:int}, ...]
    """
    if not points:
        return {
            "heatmap_points": 0,
            "heatmap_total_count": 0,
            "heatmap_centroid_x": None,
            "heatmap_centroid_y": None,
            "heatmap_min_x": None,
            "heatmap_min_y": None,
            "heatmap_max_x": None,
            "heatmap_max_y": None,
            "hm_final_third_share": None,
            "hm_left_share": None,
            "hm_center_share": None,
            "hm_right_share": None,
            "hm_def_share": None,
            "hm_mid_share": None,
            "hm_att_share": None,
            "hm_grid_3x3": None,
            "hm_top_zone": None,
            "hm_top_zone_share": None,
        }

    total_points = 0
    total_count = 0
    sum_x = 0.0
    sum_y = 0.0
    min_x = None
    min_y = None
    max_x = None
    max_y = None

    # 3x3 grid buckets (def/mid/att x left/center/right)
    grid_counts = [0] * 9  # row-major: def-left, def-center, def-right, mid-left, ..., att-right
    left_count = 0
    center_count = 0
    right_count = 0
    def_count = 0
    mid_count = 0
    att_count = 0

    def _x_bucket(x_val: float) -> int:
        # 0:left, 1:center, 2:right on [0,100]
        if x_val <= 33.3333:
            return 0
        if x_val <= 66.6666:
            return 1
        return 2

    def _y_bucket(y_val: float) -> int:
        # 0:defensive third, 1:middle third, 2:attacking third
        if y_val <= 33.3333:
            return 0
        if y_val <= 66.6666:
            return 1
        return 2

    for p in points:
        x = p.get("x")
        y = p.get("y")
        c = p.get("count", 1) or 0
        if x is None or y is None:
            continue
        total_points += 1
        total_count += c
        sum_x += x * c
        sum_y += y * c
        min_x = x if (min_x is None or x < min_x) else min_x
        min_y = y if (min_y is None or y < min_y) else min_y
        max_x = x if (max_x is None or x > max_x) else max_x
        max_y = y if (max_y is None or y > max_y) else max_y

        xb = _x_bucket(float(x))
        yb = _y_bucket(float(y))
        grid_counts[yb * 3 + xb] += c
        # horizontal shares
        if xb == 0:
            left_count += c
        elif xb == 1:
            center_count += c
        else:
            right_count += c
        # vertical shares
        if yb == 0:
            def_count += c
        elif yb == 1:
            mid_count += c
        else:
            att_count += c

    centroid_x = round(sum_x / total_count, 2) if total_count > 0 else None
    centroid_y = round(sum_y / total_count, 2) if total_count > 0 else None

    # shares
    if total_count > 0:
        left_share = round(left_count / total_count, 4)
        center_share = round(center_count / total_count, 4)
        right_share = round(right_count / total_count, 4)
        def_share = round(def_count / total_count, 4)
        mid_share = round(mid_count / total_count, 4)
        att_share = round(att_count / total_count, 4)
        final_third_share = att_share
        # top zone id & share
        top_idx = int(np.argmax(grid_counts)) if any(grid_counts) else 0
        top_share = round((grid_counts[top_idx] / total_count) if total_count else 0.0, 4)
        zone_names = [
            "def_left", "def_center", "def_right",
            "mid_left", "mid_center", "mid_right",
            "att_left", "att_center", "att_right",
        ]
        top_zone = zone_names[top_idx]
        # compact 3x3 grid string (percent integers 0-100, row-major)
        grid_perc = [int(round(100 * (gc / total_count))) for gc in grid_counts]
        grid_str = ",".join(str(v) for v in grid_perc)
    else:
        left_share = center_share = right_share = None
        def_share = mid_share = att_share = None
        final_third_share = None
        top_zone = None
        top_share = None
        grid_str = None

    return {
        "heatmap_points": total_points,
        "heatmap_total_count": total_count,
        "heatmap_centroid_x": centroid_x,
        "heatmap_centroid_y": centroid_y,
        "heatmap_min_x": min_x,
        "heatmap_min_y": min_y,
        "heatmap_max_x": max_x,
        "heatmap_max_y": max_y,
        "hm_final_third_share": final_third_share,
        "hm_left_share": left_share,
        "hm_center_share": center_share,
        "hm_right_share": right_share,
        "hm_def_share": def_share,
        "hm_mid_share": mid_share,
        "hm_att_share": att_share,
        "hm_grid_3x3": grid_str,
        "hm_top_zone": top_zone,
        "hm_top_zone_share": top_share,
    }

# -----------------------------------------------------------------------------
# 5.1) Oyuncu Detay Fonksiyonları (Zenginleştirme)
# -----------------------------------------------------------------------------
def get_player_details(player_id):
    """
    Oyuncunun temel bilgilerini çeker: yaş, tercih ayak, kontrat bitiş, pozisyon detayları.
    """
    url = f"https://www.sofascore.com/api/v1/player/{player_id}"
    resp = safe_get(url)
    if resp is not None and resp.status_code == 200:
        return resp.json().get("player", {})
    return {}


def get_player_attributes(player_id):
    """
    Oyuncunun yetkinlik skorlarını çeker: attacking, technical, tactical, defending, creativity (0-100).
    """
    url = f"https://www.sofascore.com/api/v1/player/{player_id}/attribute-overviews"
    resp = safe_get(url)
    if resp is not None and resp.status_code == 200:
        data = resp.json()
        # En güncel yearShift=0 olanı al
        player_attrs = data.get("playerAttributeOverviews", [])
        for attr in player_attrs:
            if attr.get("yearShift") == 0:
                return {
                    "attr_attacking": attr.get("attacking"),
                    "attr_technical": attr.get("technical"),
                    "attr_tactical": attr.get("tactical"),
                    "attr_defending": attr.get("defending"),
                    "attr_creativity": attr.get("creativity"),
                }
    return {}


def get_player_characteristics(player_id):
    """
    Oyuncunun güçlü/zayıf yönlerini ve pozisyon detaylarını çeker.
    """
    url = f"https://www.sofascore.com/api/v1/player/{player_id}/characteristics"
    resp = safe_get(url)
    if resp is not None and resp.status_code == 200:
        data = resp.json()
        positive_types = [p.get("type") for p in data.get("positive", [])]
        negative_types = [n.get("type") for n in data.get("negative", [])]
        positions = data.get("positions", [])
        return {
            "char_positive_types": ",".join(map(str, positive_types)) if positive_types else None,
            "char_negative_types": ",".join(map(str, negative_types)) if negative_types else None,
            "positions_detailed": ",".join(positions) if positions else None,
        }
    return {}


def get_player_recent_form(player_id, n=5, current_match_timestamp=None):
    """
    Oyuncunun son N maçtaki performansını çeker: rating, gol, asist, dakika.
    Ayrıca oyuncu bazlı dinlenme günü hesaplar.
    """
    import time
    
    url = f"https://www.sofascore.com/api/v1/player/{player_id}/events/last/0"
    resp = safe_get(url)
    if resp is None or resp.status_code != 200:
        return {}
    
    events = resp.json().get("events", [])[:n]
    if not events:
        return {}
    
    ratings = []
    goals = 0
    assists = 0
    minutes = 0
    shots = 0
    matches_with_rating = 0
    
    # Oyuncu bazlı dinlenme günü - son maçın timestamp'i
    player_rest_days = None
    last_match_ts = events[0].get("startTimestamp") if events else None
    
    if last_match_ts:
        # Eğer current_match_timestamp verilmişse onu kullan, yoksa şu anki zamanı
        reference_ts = current_match_timestamp if current_match_timestamp else time.time()
        rest_seconds = reference_ts - last_match_ts
        if rest_seconds > 0:
            player_rest_days = round(rest_seconds / (24 * 3600), 1)
    
    for ev in events:
        event_id = ev.get("id")
        stat_url = f"https://www.sofascore.com/api/v1/event/{event_id}/player/{player_id}/statistics"
        stat_resp = safe_get(stat_url)
        if stat_resp is not None and stat_resp.status_code == 200:
            stats = stat_resp.json().get("statistics", {})
            if stats.get("rating"):
                ratings.append(float(stats.get("rating")))
                matches_with_rating += 1
            goals += stats.get("goals", 0) or 0
            assists += stats.get("goalAssist", 0) or 0
            minutes += stats.get("minutesPlayed", 0) or 0
            shots += stats.get("totalShots", 0) or 0
    
    avg_rating = round(sum(ratings) / len(ratings), 2) if ratings else None
    
    return {
        "form_last5_avg_rating": avg_rating,
        "form_last5_goals": goals,
        "form_last5_assists": assists,
        "form_last5_minutes": minutes,
        "form_last5_shots": shots,
        "form_last5_matches": matches_with_rating,
        "player_rest_days": player_rest_days,
    }


def calculate_per90_stats(player_info):
    """
    Mevcut sezon istatistiklerini 90 dakikaya normalize eder.
    """
    minutes = player_info.get("stat_minutesPlayed", 0) or 0
    if minutes < 90:
        return {}
    
    per90_factor = 90 / minutes
    
    return {
        "per90_goals": round((player_info.get("stat_goals", 0) or 0) * per90_factor, 3),
        "per90_assists": round((player_info.get("stat_assists", 0) or 0) * per90_factor, 3),
        "per90_shots": round((player_info.get("stat_totalShots", 0) or 0) * per90_factor, 3),
        "per90_key_passes": round((player_info.get("stat_keyPasses", 0) or 0) * per90_factor, 3),
        "per90_tackles": round((player_info.get("stat_tackles", 0) or 0) * per90_factor, 3),
        "per90_interceptions": round((player_info.get("stat_interceptions", 0) or 0) * per90_factor, 3),
        "per90_fouls": round((player_info.get("stat_fouls", 0) or 0) * per90_factor, 3),
        "per90_dribbles": round((player_info.get("stat_successfulDribbles", 0) or 0) * per90_factor, 3),
        "per90_duels_won": round((player_info.get("stat_totalDuelsWon", 0) or 0) * per90_factor, 3),
        "per90_aerial_won": round((player_info.get("stat_aerialDuelsWon", 0) or 0) * per90_factor, 3),
    }


def create_lineup_df(match_id, tournament_id, season_id, home_team_name=None, away_team_name=None, match_timestamp=None):
    """
    Maçın her iki takımının ilk 11'lerini ve oyuncu istatistiklerini içeren DataFrame oluşturur.
    Zenginleştirilmiş veriler: yaş, tercih ayak, yetkinlik skorları, son form, per-90 metrikler.
    
    Args:
        home_team_name: Ev sahibi takım adı (lineup API'de olmayabilir)
        away_team_name: Deplasman takım adı (lineup API'de olmayabilir)
        match_timestamp: Maç başlangıç zamanı (oyuncu rest days hesabı için)
    """
    lineup_data = get_match_lineups(match_id)
    if not lineup_data:
        return pd.DataFrame()

    # Takım isimlerini hazırla
    team_names = {
        "home": home_team_name or "",
        "away": away_team_name or ""
    }

    # Oyuncu bilgilerini toplayacağımız liste
    players_data = []

    # Her iki takım için döngü
    for team in ["home", "away"]:
        team_data = lineup_data.get(team, {})
        # Lineup API'den team name gelmezse parametre olarak geçileni kullan
        team_name = team_data.get("team", {}).get("name") or team_names.get(team, "")
        team_formation = team_data.get("formation", "")
        
        # İlk 11'deki oyuncular için döngü
        players = team_data.get("players", [])
        for player in players:
            # Sadece ilk 11'dekileri al
            if player.get("substitute", True):
                continue

            player_id = player.get("player", {}).get("id")
            
            player_info = {
                "team": team_name,
                "team_side": team,
                "team_formation": team_formation,
                "player_id": player_id,
                "player_name": player.get("player", {}).get("name"),
                "player_slug": player.get("player", {}).get("slug"),
                "shirt_number": player.get("shirtNumber"),
                "position": player.get("position"),
                "height": player.get("player", {}).get("height"),
                "country": player.get("player", {}).get("country", {}).get("name"),
                "market_value": player.get("player", {}).get("proposedMarketValueRaw", {}).get("value"),
                "market_value_currency": player.get("player", {}).get("proposedMarketValueRaw", {}).get("currency"),
            }
            
            if player_id:
                # 1. Oyuncu detayları (yaş, tercih ayak, kontrat)
                details = get_player_details(player_id)
                if details:
                    birth_ts = details.get("dateOfBirthTimestamp")
                    if birth_ts:
                        import time
                        age = int((time.time() - birth_ts) / (365.25 * 24 * 3600))
                        player_info["age"] = age
                    player_info["preferred_foot"] = details.get("preferredFoot")
                    contract_ts = details.get("contractUntilTimestamp")
                    if contract_ts:
                        player_info["contract_until_year"] = datetime.datetime.utcfromtimestamp(contract_ts).year
                
                # 2. Yetkinlik skorları
                attrs = get_player_attributes(player_id)
                player_info.update(attrs)
                
                # 3. Karakteristikler (güçlü/zayıf yönler)
                chars = get_player_characteristics(player_id)
                player_info.update(chars)
                
                # 4. Sezon istatistikleri
                stats = get_player_statistics(player_id, tournament_id, season_id)
                if stats and "statistics" in stats:
                    stat_data = stats["statistics"]
                    for key, value in stat_data.items():
                        stat_key = f"stat_{key}"
                        player_info[stat_key] = value
                
                # 5. Per-90 normalize metrikler
                per90 = calculate_per90_stats(player_info)
                player_info.update(per90)
                
                # 6. Son 5 maç formu + oyuncu bazlı dinlenme günü
                form = get_player_recent_form(player_id, n=5, current_match_timestamp=match_timestamp)
                player_info.update(form)
                
                # 7. Isı haritası
                heatmap = get_player_heatmap_overall(player_id, tournament_id, season_id)
                if heatmap and isinstance(heatmap, dict):
                    pts = heatmap.get("points", [])
                    hm_summary = summarize_heatmap_points(pts)
                    player_info.update(hm_summary)
                
                # 8. Geçmiş rakip analizi (son 3 maç - hız için sınırlı)
                opp_history = get_player_opponent_history(player_id, n_matches=3)
                player_info.update(opp_history)

            players_data.append(player_info)

    # DataFrame oluştur
    df = pd.DataFrame(players_data)
    return df


def process_match(match_id):
    """
    Verilen maç ID'si için tüm analizleri sırasıyla yapar ve 3 DataFrame döndürür:
    1. df_match: Maç detayları + oranlar + sıralama + takım istatistikleri + H2H
    2. df_perf: Her iki takımın son maçlarının performans ve istatistikleri
    3. df_lineup: Her iki takımın ilk 11'leri ve oyuncuların sezon istatistikleri
    """
    # 1. Maç analizi
    df_match = create_match_analysis_df(match_id)
    if df_match.empty:
        return pd.DataFrame(), pd.DataFrame(), pd.DataFrame()
    
    # ID'leri ve takım isimlerini al (henüz column row eklenmedi, iloc[0])
    ut_id = df_match.iloc[0]["unique_tournament_id"]
    s_id = df_match.iloc[0]["season_id"]
    home_tid = df_match.iloc[0]["home_team_id"]
    away_tid = df_match.iloc[0]["away_team_id"]
    home_team_name = df_match.iloc[0]["home_team_name"]
    away_team_name = df_match.iloc[0]["away_team_name"]
    
    # 1.1 Bahis oranları ekle
    odds = get_match_odds(match_id)
    for key, value in odds.items():
        df_match.at[0, key] = value
    
    # 1.2 Lig sıralaması ekle
    standings = get_standings(ut_id, s_id, home_tid, away_tid)
    for key, value in standings.items():
        df_match.at[0, key] = value
    
    # 1.3 Takım sezon istatistikleri ekle
    home_stats = get_team_season_stats(home_tid, ut_id, s_id)
    for key, value in home_stats.items():
        df_match.at[0, f"home_team_{key}"] = value
    
    away_stats = get_team_season_stats(away_tid, ut_id, s_id)
    for key, value in away_stats.items():
        df_match.at[0, f"away_team_{key}"] = value
    
    # 1.4 H2H özeti ekle
    h2h = get_h2h_summary(match_id)
    for key, value in h2h.items():
        df_match.at[0, key] = value
    
    # 1.5 Dinlenme günü hesapla
    match_timestamp = df_match.iloc[0]["start_timestamp"]
    home_rest = get_rest_days(home_tid, match_timestamp)
    away_rest = get_rest_days(away_tid, match_timestamp)
    df_match.at[0, "home_rest_days"] = home_rest
    df_match.at[0, "away_rest_days"] = away_rest
    
    # Dinlenme avantajı (pozitif = ev sahibi daha dinlenmiş)
    if home_rest is not None and away_rest is not None:
        df_match.at[0, "rest_advantage"] = round(home_rest - away_rest, 1)
    
    # Sütun isimlerini ilk satır yap
    column_row = pd.DataFrame([df_match.columns], columns=df_match.columns)
    df_match = pd.concat([column_row, df_match]).reset_index(drop=True)
    
    # 2. Performans analizi
    # Her iki takımın performans grafiklerini al
    df_perf_home = create_team_performance_graph_df(ut_id, s_id, home_tid)
    df_perf_away = create_team_performance_graph_df(ut_id, s_id, away_tid)
    
    # Birleştir
    df_perf = pd.concat([df_perf_home, df_perf_away], ignore_index=True)
    
    if not df_perf.empty:
        # Momentum grafiği ekle
        df_perf = add_event_graph_to_df(df_perf)
        
        # xG verilerini ekle
        df_perf = add_xg_to_df(df_perf)

        minimal_cols = [
            'event_id', 'event_start_ts', 'home_team_name', 'away_team_name',
            'home_score', 'away_score', 'graph_mean_value', 'graph_pos_share',
            'xg_home', 'xg_away'  # xG sütunları eklendi
        ]
        minimal_cols = [c for c in minimal_cols if c in df_perf.columns]
        df_perf = df_perf[minimal_cols]

        # Takım bazlı xG ortalamaları hesapla ve df_match'e ekle
        # Home takımının ev sahibi olduğu maçlar
        home_as_home = df_perf[df_perf['home_team_name'] == home_team_name]['xg_home'].dropna()
        home_as_away = df_perf[df_perf['away_team_name'] == home_team_name]['xg_away'].dropna()
        
        # Away takımının deplasman olduğu maçlar
        away_as_away = df_perf[df_perf['away_team_name'] == away_team_name]['xg_away'].dropna()
        away_as_home = df_perf[df_perf['home_team_name'] == away_team_name]['xg_home'].dropna()
        
        # Home takım xG ortalamaları
        if len(home_as_home) > 0:
            df_match.at[1, 'home_team_xg_for_avg'] = round(home_as_home.astype(float).mean(), 2)
        home_conceded_home = df_perf[df_perf['home_team_name'] == home_team_name]['xg_away'].dropna()
        if len(home_conceded_home) > 0:
            df_match.at[1, 'home_team_xg_against_avg'] = round(home_conceded_home.astype(float).mean(), 2)
        
        # Away takım xG ortalamaları
        if len(away_as_away) > 0:
            df_match.at[1, 'away_team_xg_for_avg'] = round(away_as_away.astype(float).mean(), 2)
        away_conceded_away = df_perf[df_perf['away_team_name'] == away_team_name]['xg_home'].dropna()
        if len(away_conceded_away) > 0:
            df_match.at[1, 'away_team_xg_against_avg'] = round(away_conceded_away.astype(float).mean(), 2)

        # Sütun isimlerini ilk satır yap (prompt ile uyumlu)
        column_row = pd.DataFrame([df_perf.columns], columns=df_perf.columns)
        df_perf = pd.concat([column_row, df_perf]).reset_index(drop=True)
    
    # 3. İlk 11 analizi (takım isimlerini ve maç zamanını geç - oyuncu rest days için)
    df_lineup = create_lineup_df(match_id, ut_id, s_id, home_team_name, away_team_name, match_timestamp)
    if not df_lineup.empty:
        # Sütun isimlerini ilk satır yap
        column_row = pd.DataFrame([df_lineup.columns], columns=df_lineup.columns)
        df_lineup = pd.concat([column_row, df_lineup]).reset_index(drop=True)
    
    return df_match, df_perf, df_lineup


# -----------------------------------------------------------------------------
# 6) Örnek Kullanım
# -----------------------------------------------------------------------------
if __name__ == "__main__":
    # ÖRNEK 1: Tek maçın analiz DF'i
    match_id_example = 12436440
    df_match = create_match_analysis_df(match_id_example)
    
    # df_match'in başına sütun isimlerini ekle
    column_row = pd.DataFrame([df_match.columns], columns=df_match.columns)
    df_match = pd.concat([column_row, df_match]).reset_index(drop=True)

    # ÖRNEK 2: Elde ettiğimiz DataFrame'den uniqueTournament, season ve team ID'lerini çekip
    #          hem ev sahibi hem deplasman takımının performans grafiklerini parse edelim.
    if not df_match.empty:
        ut_id = df_match.iloc[1]["unique_tournament_id"]  # iloc[1] çünkü ilk satır artık sütun isimleri
        s_id = df_match.iloc[1]["season_id"]
        home_tid = df_match.iloc[1]["home_team_id"]
        away_tid = df_match.iloc[1]["away_team_id"]
        home_team_name = df_match.iloc[1]["home_team_name"]
        away_team_name = df_match.iloc[1]["away_team_name"]

        # Ev sahibi takımın performans grafiği
        df_perf_home = create_team_performance_graph_df(ut_id, s_id, home_tid)

        # Deplasman takımının performans grafiği
        df_perf_away = create_team_performance_graph_df(ut_id, s_id, away_tid)

        # İki DataFrame'i birleştir
        df_perf = pd.concat([df_perf_home, df_perf_away], ignore_index=True)

        # ÖRNEK 3: Performans grafiğindeki maçların istatistiklerini çekelim
        if not df_perf.empty:
            df_perf = add_statistics_to_df(df_perf)
            
            # İstatistik sütunlarını seç
            stat_columns = [col for col in df_perf.columns if any(x in col for x in ['_home', '_away'])]
            df_perf = df_perf[['event_id', 'home_team_name', 'away_team_name'] + stat_columns]
            
            # df_perf'in başına sütun isimlerini ekle
            column_row = pd.DataFrame([df_perf.columns], columns=df_perf.columns)
            df_perf = pd.concat([column_row, df_perf]).reset_index(drop=True)

            # ÖRNEK 4: Maçın ilk 11'lerini ve oyuncu istatistiklerini çekelim
            df_lineup = create_lineup_df(match_id_example, ut_id, s_id, home_team_name, away_team_name)
            
            # df_lineup'ın başına sütun isimlerini ekle
            if not df_lineup.empty:
                column_row = pd.DataFrame([df_lineup.columns], columns=df_lineup.columns)
                df_lineup = pd.concat([column_row, df_lineup]).reset_index(drop=True)
                print(df_lineup)
