from datetime import datetime, timedelta, timezone
from typing import List, Dict, Any

def get_sofascore_match_ids_starting_soon_with_lineups() -> List[int]:
    """
    Fetches upcoming match IDs from SofaScore that are starting in approximately
    the next hour (e.g., between 55 and 65 minutes from now) and have lineups announced.

    Returns:
        List[int]: A list of match IDs.
    """
    # STEP 1: Fetch upcoming matches from SofaScore
    # This is a placeholder - actual implementation depends on SofaScore API/scraping.
    # The `fetch_all_upcoming_sofascore_matches` function needs to be implemented
    # to interact with SofaScore and retrieve the necessary data.
    try:
        upcoming_matches: List[Dict[str, Any]] = _fetch_all_upcoming_sofascore_matches()
    except Exception as e:
        print(f"Error fetching matches from SofaScore: {e}")
        return []

    if not upcoming_matches:
        print("No upcoming matches found or fetched from SofaScore.")
        return []

    now_utc = datetime.now(timezone.utc)
    # Define a practical window for "approximately 1 hour"
    # e.g., matches starting between 50 and 70 minutes from now.
    # Adjust these values as needed.
    lower_bound_time_delta = timedelta(minutes=50)
    upper_bound_time_delta = timedelta(minutes=70)

    lower_bound_time = now_utc + lower_bound_time_delta
    upper_bound_time = now_utc + upper_bound_time_delta

    target_match_ids: List[int] = []

    for match in upcoming_matches:
        try:
            match_id_any = match.get("id")
            start_time_str = match.get("startTime") # Expected ISO format string e.g., "2023-10-27T20:00:00Z"
            lineups_available = bool(match.get("lineups_available", False))

            if not match_id_any or not start_time_str:
                # print(f"Skipping match due to missing ID or startTime: {match}")
                continue
            
            match_id = int(match_id_any) # Ensure match_id is an integer

            # Parse the startTime string
            # Python 3.11+ handles 'Z' directly. For older versions (3.7-3.10), replace 'Z'.
            if start_time_str.endswith('Z'):
                start_time_str_adjusted = start_time_str[:-1] + '+00:00'
            else:
                # If 'Z' is not present, ensure it's a valid ISO format string that fromisoformat can parse
                # or handle potential timezone information if present.
                # This example assumes if not 'Z', it's either timezone-naive (assumed UTC)
                # or already has timezone info compatible with fromisoformat.
                start_time_str_adjusted = start_time_str

            match_start_time = datetime.fromisoformat(start_time_str_adjusted)

            # Ensure it's timezone-aware (UTC) for correct comparison
            if match_start_time.tzinfo is None:
                match_start_time = match_start_time.replace(tzinfo=timezone.utc)

            # Check conditions:
            # 1. Lineups are available.
            # 2. Match start time is within the defined window (e.g., 50-70 minutes from now).
            if lineups_available and lower_bound_time <= match_start_time <= upper_bound_time:
                target_match_ids.append(match_id)
        except ValueError as ve:
            # print(f"ValueError parsing data for match: {match.get('id', 'Unknown ID')}. Details: {ve}")
            continue # Skip match if startTime is invalid or ID cannot be cast to int
        except Exception as e:
            # print(f"Unexpected error processing match {match.get('id', 'Unknown ID')}: {e}")
            continue

    return target_match_ids

def _fetch_all_upcoming_sofascore_matches() -> List[Dict[str, Any]]:
    """
    Placeholder function: This function needs to be implemented by the user
    to fetch raw match data from SofaScore.

    It should return a list of dictionaries, where each dictionary
    represents a match and MUST contain at least:
    - 'id': The match ID (int or str that can be cast to int).
    - 'startTime': The match start time as an ISO 8601 string (e.g., "2023-10-27T20:00:00Z" or "2023-10-27T20:00:00+00:00").
    - 'lineups_available': A boolean (or value that can be cast to boolean)
                           indicating if lineups are confirmed.

    Example of a returned list:
    [
        {"id": 12345, "startTime": "2023-10-27T20:00:00Z", "lineups_available": True},
        {"id": 67890, "startTime": "2023-10-27T21:00:00Z", "lineups_available": False},
    ]
    This current implementation returns mock data for demonstration.
    Replace it with actual SofaScore API calls or web scraping logic.
    """
    print("WARNING: Using placeholder data from _fetch_all_upcoming_sofascore_matches(). Implement actual SofaScore data fetching.")
    
    # Mock data for testing purposes:
    now = datetime.now(timezone.utc)
    mock_matches = [
        {"id": 9001, "startTime": (now + timedelta(minutes=55)).isoformat().replace('+00:00', 'Z'), "lineups_available": True},
        {"id": 9002, "startTime": (now + timedelta(minutes=30)).isoformat().replace('+00:00', 'Z'), "lineups_available": True}, # Too soon
        {"id": 9003, "startTime": (now + timedelta(minutes=65)).isoformat().replace('+00:00', 'Z'), "lineups_available": False}, # Lineups not available
        {"id": 9004, "startTime": (now + timedelta(hours=2)).isoformat().replace('+00:00', 'Z'), "lineups_available": True},   # Too late
        {"id": "9005", "startTime": (now + timedelta(minutes=60)).isoformat().replace('+00:00', 'Z'), "lineups_available": True}, # ID as string
        {"id": 9006, "startTime": (now + timedelta(minutes=10)).isoformat().replace('+00:00', 'Z'), "lineups_available": False}, # Too soon, no lineup
        {"id": 9007, "startTime": "INVALID_DATE_FORMAT", "lineups_available": True}, # Invalid date
        {"id": 9008, "startTime": (now + timedelta(minutes=58)).isoformat(), "lineups_available": True}, # Naive datetime if Z is missing, test parsing
    ]
    return mock_matches

if __name__ == '__main__':
    # Example usage:
    print("Fetching eligible match IDs from SofaScore...")
    eligible_ids = get_sofascore_match_ids_starting_soon_with_lineups()

    if eligible_ids:
        print("\nEligible SofaScore Match IDs (starting in ~1 hour with lineups):")
        for match_id in eligible_ids:
            print(f"- {match_id}")
    else:
        print("\nNo eligible matches found on SofaScore at the moment based on the criteria.")

    print("\n--- Note on Timezone Handling ---")
    print("Match start times from SofaScore are assumed to be in UTC (often ending in 'Z').")
    print("The function converts them to timezone-aware UTC datetimes for accurate comparison.")
    print("Ensure your _fetch_all_upcoming_sofascore_matches function provides UTC times or times with clear timezone info.")

    print("\n--- Testing _fetch_all_upcoming_sofascore_matches (raw mock output) ---")
    #_mock_data_test = _fetch_all_upcoming_sofascore_matches()
    #for item in _mock_data_test:
    #    print(item) 