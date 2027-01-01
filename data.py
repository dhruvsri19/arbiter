"""Loads past results, with expected goals where we have them. footy/results.py says from where."""
import pandas as pd

from footy import results

SEASONS = ["2223", "2324", "2425", "2526", "2627"]  # 2627 = 2026/27, in progress
LEAGUES = {"E0": "Premier League", "SP1": "La Liga"}

COLUMNS = {
    "Date": "date", "HomeTeam": "home", "AwayTeam": "away",
    "FTHG": "home_goals", "FTAG": "away_goals", "FTR": "result",  # H, D or A
    # Average bookmaker odds just before kickoff ("closing" odds). Only in files
    # of your own (see FOOTY_RESULTS_URL): our sources have none, so these stay blank.
    "AvgCH": "odds_h", "AvgCD": "odds_d", "AvgCA": "odds_a",
}


# Expected goals. Only from 2026/27 on; blank before that.
XG_COLUMNS = {"HxG": "home_xg", "AxG": "away_xg"}
# Shots on target. Blank if a file doesn't have them.
SHOT_COLUMNS = {"HST": "home_on_target", "AST": "away_on_target"}
EXTRA_COLUMNS = {**XG_COLUMNS, **SHOT_COLUMNS}


def load_matches(league="E0", seasons=SEASONS):
    frames = []
    for season in seasons:
        df = results.read(season, league)
        extra = df.reindex(columns=list(EXTRA_COLUMNS)).apply(pd.to_numeric, errors="coerce")
        df = df.reindex(columns=list(COLUMNS)).join(extra).rename(columns={**COLUMNS, **EXTRA_COLUMNS})
        df["season"] = season
        frames.append(df)
    matches = pd.concat(frames, ignore_index=True)
    matches = matches.dropna(subset=["home", "away", "home_goals", "away_goals"])
    matches["date"] = pd.to_datetime(matches["date"], dayfirst=True)
    return matches.sort_values("date").reset_index(drop=True)
