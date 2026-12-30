"""Loads past results and bookmaker odds from football-data.co.uk."""
import os

import pandas as pd

# Set FOOTY_RESULTS_URL to a local path template to run without the internet.
URL = os.environ.get(
    "FOOTY_RESULTS_URL",
    "https://www.football-data.co.uk/mmz4281/{season}/{league}.csv",
)
SEASONS = ["2223", "2324", "2425", "2526", "2627"]  # 2627 = 2026/27, in progress
LEAGUES = {"E0": "Premier League", "SP1": "La Liga"}

COLUMNS = {
    "Date": "date", "HomeTeam": "home", "AwayTeam": "away",
    "FTHG": "home_goals", "FTAG": "away_goals", "FTR": "result",  # H, D or A
    # Average bookmaker odds just before kickoff ("closing" odds)
    "AvgCH": "odds_h", "AvgCD": "odds_d", "AvgCA": "odds_a",
}


# Expected goals. Only files from 2026/27 on have them; blank before that.
XG_COLUMNS = {"HxG": "home_xg", "AxG": "away_xg"}
# Shots on target. Blank if a file doesn't have them.
SHOT_COLUMNS = {"HST": "home_on_target", "AST": "away_on_target"}
EXTRA_COLUMNS = {**XG_COLUMNS, **SHOT_COLUMNS}


def load_matches(league="E0", seasons=SEASONS):
    frames = []
    for season in seasons:
        df = pd.read_csv(URL.format(season=season, league=league), encoding="utf-8-sig")
        extra = df.reindex(columns=list(EXTRA_COLUMNS)).apply(pd.to_numeric, errors="coerce")
        df = df[list(COLUMNS)].join(extra).rename(columns={**COLUMNS, **EXTRA_COLUMNS})
        df["season"] = season
        frames.append(df)
    matches = pd.concat(frames, ignore_index=True)
    matches = matches.dropna(subset=["home", "away", "home_goals", "away_goals"])
    matches["date"] = pd.to_datetime(matches["date"], dayfirst=True)
    return matches.sort_values("date").reset_index(drop=True)
