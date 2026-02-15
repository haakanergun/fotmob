import requests
import pandas as pd
import json

# Define the headers to mimic a browser request
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Referer": "https://www.fotmob.com/tr/matches/arsenal-vs-fulham/37l643",
    "sec-ch-ua": '"Google Chrome";v="131", "Chromium";v="131", "Not_A Brand";v="24"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Windows"',
    "Accept": "application/json, text/javascript, */*; q=0.01",
    "Accept-Encoding": "gzip, deflate, br",
    "Accept-Language": "en-US,en;q=0.9",
    "Connection": "keep-alive",
    # Include the 'x-mas' header as provided
    "x-mas": "eyJib2R5Ijp7InVybCI6Ii9hcGkvbWF0Y2hEZXRhaWxzP21hdGNoSWQ9NDU4NzY2OSZzaG93TmV3VWVmYUJyYWNrZXQ9dHJ1ZSIsImNvZGUiOjE3MzcxODk5MTcyODAsImZvbyI6IjkzNGY1NzE4NiJ9LCJzaWduYXR1cmUiOiIxMTAxQ0U4NkMyMERBREQ3Nzg1QjExQTlGRDM4Q0RCRSJ9"
}

# Optional: Define cookies if required
COOKIES = {
    # "sessionid": "YOUR_SESSION_ID",
    # Add other necessary cookies here if needed
}

# Initialize a session for persistent parameters across requests
session = requests.Session()
session.headers.update(HEADERS)


# If using cookies, uncomment and update the following line
# session.cookies.update(COOKIES)

# -------------------------------
# Maç detaylarını çeken fonksiyon
# -------------------------------
def get_match_details(match_id):
    url = f"https://www.fotmob.com/api/matchDetails?matchId={match_id}&showNewUefaBracket=true"
    response = session.get(url)

    if response.status_code == 200:
        return response.json()
    else:
        print(f"Maç detayları alınamadı. Durum Kodu: {response.status_code}")
        return None


# -------------------------------------
# Maçtaki takımların ID'lerini çeken fonksiyon
# -------------------------------------
def get_team_ids(match_id):
    match_data = get_match_details(match_id)

    if match_data:
        home_team_id = match_data['general']['homeTeam']['id']
        away_team_id = match_data['general']['awayTeam']['id']
        home_team_name = match_data['general']['homeTeam']['name']
        away_team_name = match_data['general']['awayTeam']['name']
        countrycode = match_data['general']['countryCode']

        return home_team_id, away_team_id, home_team_name, away_team_name, countrycode
    else:
        print(f"Maç ID için veri alınamadı: {match_id}")
        return None, None, None, None, None


# ---------------------------------------------------
# Maçtaki oyuncuların ID'lerini çeken fonksiyon (lineup2 > starters)
# ---------------------------------------------------
def get_player_ids_from_lineup(match_data):
    if "lineup" in match_data['content']:
        home_players = [player['id'] for player in match_data['content']['lineup']['homeTeam']['starters']]
        away_players = [player['id'] for player in match_data['content']['lineup']['awayTeam']['starters']]
        return home_players, away_players
    return None, None


# ------------------------------------------------------------------
# Takımın oyuncularının ID'lerini çeken fonksiyon (alternatif yöntem)
# ------------------------------------------------------------------
def get_team_lineup(team_id, country_code):
    url = f"https://www.fotmob.com/api/teams?id={team_id}&ccode3={country_code}"
    response = session.get(url)

    if response.status_code == 200:
        return response.json()
    else:
        print(f"Takım dizilişi alınamadı. Takım ID: {team_id}, Durum Kodu: {response.status_code}")
        return None


def get_starting_players(team_id, country_code):
    team_data = get_team_lineup(team_id, country_code)

    if team_data:
        last_lineup_stats = team_data.get('overview', {}).get('lastLineupStats', {})
        starters = last_lineup_stats.get('starters', [])

        player_ids = [player['id'] for player in starters]
        return player_ids
    else:
        print(f"Takım dizilişi alınamadı. Takım ID: {team_id}")
        return None


# ------------------------------------
# Oyuncu verilerini çeken fonksiyon
# ------------------------------------
def get_player_data(player_id):
    url = f"https://www.fotmob.com/api/playerData?id={player_id}"
    response = session.get(url)

    if response.status_code == 200:
        return response.json()
    else:
        print(f"Oyuncu verileri alınamadı. Oyuncu ID: {player_id}, Durum Kodu: {response.status_code}")
        return None


# --------------------------------------------------------------
# Main League stats kısmını JSON formatında saklayan fonksiyon
# (sadece title ve value)
# --------------------------------------------------------------
def get_main_league_as_json(main_league):
    """
    mainLeague verisini JSON formatında saklar, sadece stats kısmındaki title'ı key ve value'yu değer olarak kullanır.
    Eğer mainLeague eksikse veya stats kısmı None ise None döner.
    """
    if main_league and isinstance(main_league, dict) and 'stats' in main_league and main_league['stats']:
        filtered_stats = {stat.get('title', 'Unknown'): stat.get('value', None) for stat in main_league['stats']}
        return json.dumps(filtered_stats)
    return None


# --------------------------------------------------------------
# Traits verisini JSON formatında saklayan fonksiyon
# (sadece items içindeki title ve value)
# --------------------------------------------------------------
def get_traits_as_json(traits):
    """
    traits verisini JSON formatında saklar, sadece items içindeki title'ı key ve value'yu değer olarak kullanır.
    Eğer traits veya items kısmı eksikse None döner.
    """
    if traits and isinstance(traits, dict) and 'items' in traits and traits['items']:
        filtered_traits = {item.get('title', 'Unknown'): item.get('value', None) for item in traits['items']}
        return json.dumps(filtered_traits)
    return None


# --------------------------------------------------------------
# Stats kısmını JSON formatında saklayan fonksiyon
# (sadece title ve statValue)
# --------------------------------------------------------------
def get_stats_as_json(stats):
    """
    stats verisini JSON formatında saklar, sadece title'ı key ve statValue'yu değer olarak kullanır.
    Eğer stats eksikse veya topStatCard items yoksa None döner.
    """
    if stats and isinstance(stats, dict) and 'topStatCard' in stats and 'items' in stats['topStatCard']:
        filtered_stats = {item.get('title', 'Unknown'): item.get('statValue', None) for item in
                          stats['topStatCard']['items']}
        return json.dumps(filtered_stats)
    return None


# --------------------------------------------------------------
# Player Information kısmını JSON formatında saklayan fonksiyon
# --------------------------------------------------------------
def get_player_information_as_json(player_information):
    """
    playerInformation listesindeki title'ı key ve fallback'ı değer olarak kullanır.
    Eğer playerInformation eksikse statik bir yapı döner.
    """
    if player_information and isinstance(player_information, list):
        filtered_info = {
            info.get('title', 'Unknown'): info.get('value', {}).get('fallback', None)
            for info in player_information
        }
        return json.dumps(filtered_info)

    # Eğer playerInformation verisi yoksa, statik bir yapı döneriz
    static_info = {
        'Height': None,
        'Shirt': None,
        'Age': None,
        'Preferred foot': None,
        'Country': None,
        'Market value': None
    }
    return json.dumps(static_info)


# --------------------------------------------------------------------
# Oyuncu verilerini işleyen ve DataFrame'e ekleyen fonksiyon
# --------------------------------------------------------------------
def create_player_dataframe(player_ids, team_name):
    data = []

    for player_id in player_ids:
        player_data = get_player_data(player_id)

        if player_data:
            # Kesin olarak almak istediğimiz alanlar
            flat_player_data = {
                'name': player_data.get('name', None),
                'birthDate': player_data.get('birthDate', {}).get('utcTime', None),
                'position': player_data.get('positionDescription', {}).get('primaryPosition', {}).get('label', None),
                'Team': team_name,
                'ID': player_id
            }

            # Main League, Traits, Stats ve Player Information verilerini JSON formatında saklama
            flat_player_data['mainLeague'] = get_main_league_as_json(player_data.get('mainLeague', None))
            flat_player_data['traits'] = get_traits_as_json(player_data.get('traits', None))
            flat_player_data['stats'] = get_stats_as_json(player_data.get('firstSeasonStats', {}))
            flat_player_data['playerInformation'] = get_player_information_as_json(
                player_data.get('playerInformation', None)
            )

            data.append(flat_player_data)

    # Tüm oyuncuların verilerini bir DataFrame'e dönüştürüyoruz
    df = pd.DataFrame(data)
    return df


# ------------------------------------------------
# Dataframe oluşturma fonksiyonu
# ------------------------------------------------
def create_df(match_id):
    pd.set_option('display.max_columns', None)

    match_data = get_match_details(match_id)

    if not match_data:
        print(f"Maç detayları alınamadı. Maç ID: {match_id}")
        return None

    # lineup2'den oyuncu ID'lerini alalım
    home_players, away_players = get_player_ids_from_lineup(match_data)

    if not home_players or not away_players:
        # Eğer lineup2 yoksa eski yönteme dönelim
        team_ids = get_team_ids(match_id)
        if not all(team_ids):
            print("Takım ID'leri alınamadı.")
            return None
        home_team_id, away_team_id, home_team_name, away_team_name, country_code = team_ids
        home_players = get_starting_players(home_team_id, country_code)
        away_players = get_starting_players(away_team_id, country_code)

    # Home ve away takım oyuncu bilgilerini dataframe'e ekleyelim
    # Eğer lineup2 varsa, takım isimlerine zaten sahibiz; yoksa tekrar alalım
    if home_players and away_players:
        # Takım isimlerini yeniden almak yerine, match_data'dan alabiliriz
        home_team_name = match_data['general']['homeTeam']['name']
        away_team_name = match_data['general']['awayTeam']['name']
    else:
        print("Oyuncu ID'leri alınamadı.")
        return None

    df_home_players = create_player_dataframe(home_players, home_team_name)
    df_away_players = create_player_dataframe(away_players, away_team_name)

    # İki dataframe'i birleştirelim
    df_all_players = pd.concat([df_home_players, df_away_players], ignore_index=True)

    return df_all_players


# ------------------
# Ana yürütme bloğu
# ------------------
if __name__ == "__main__":
    match_id = 4549788  # Gerçek maç ID'niz ile değiştirin
    df = create_df(match_id)

    if df is not None:
        print(df)
    else:
        print("DataFrame oluşturulamadı.")
