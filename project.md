# FotMob Data Scraper

## Project Overview
This project is a Python-based web scraper designed to extract detailed match and player data from FotMob.com. It provides functionality to gather comprehensive information about football matches, teams, and players using FotMob's API endpoints.

## Features
- Match details extraction
- Team lineup retrieval
- Player statistics collection
- Data transformation into pandas DataFrame
- JSON-based data storage for complex statistics

## Core Components

### 1. API Interaction
- Custom headers configuration for API requests
- Session management for consistent requests
- Error handling for API responses

### 2. Data Collection Functions
- `get_match_details()`: Retrieves detailed match information
- `get_team_ids()`: Extracts team identifiers and names
- `get_player_ids_from_lineup()`: Gets player IDs from match lineup
- `get_team_lineup()`: Alternative method for team lineup retrieval
- `get_player_data()`: Fetches detailed player statistics

### 3. Data Processing
- JSON data transformation for:
  - Main league statistics
  - Player traits
  - Match statistics
  - Player information
- DataFrame creation and management

## Technical Details

### Dependencies
- requests: For API interactions
- pandas: For data manipulation and DataFrame operations
- json: For JSON data handling

### Data Structure
The project collects and organizes the following data points:
- Player basic information (name, birth date, position)
- Team affiliations
- League statistics
- Player traits and characteristics
- Match-specific statistics
- Detailed player information

### Output Format
Data is structured in a pandas DataFrame with the following main columns:
- name
- birthDate
- position
- Team
- ID
- mainLeague (JSON)
- traits (JSON)
- stats (JSON)
- playerInformation (JSON)

## Usage
1. Set the match ID for the desired game
2. Run the script
3. Retrieve a pandas DataFrame with comprehensive player and match data

## Error Handling
The project includes robust error handling for:
- Failed API requests
- Missing data fields
- Invalid responses
- Alternative data retrieval methods

## Future Improvements
- Add data export functionality
- Implement rate limiting
- Add more detailed error logging
- Include match event tracking
- Add historical data collection 