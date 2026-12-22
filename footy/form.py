"""Recent team form and head-to-head history from past league results."""
import pandas as pd


def _format_date(value) -> str:
    return f"{pd.Timestamp(value):%Y-%m-%d}"


def _match_result(goals_for: int, goals_against: int) -> str:
    if goals_for > goals_against:
        return "W"
    if goals_for < goals_against:
        return "L"
    return "D"


def recent_form(matches: pd.DataFrame, team: str, limit: int = 10) -> list[dict]:
    """Return the team's latest league matches, newest first, across seasons."""
    if limit <= 0 or matches.empty:
        return []

    involves_team = (matches["home"] == team) | (matches["away"] == team)
    team_matches = matches[involves_team]
    if team_matches.empty:
        return []

    # Reverse before a stable descending sort so same-day ties stay deterministic.
    ordered = team_matches.iloc[::-1].sort_values("date", ascending=False, kind="stable")
    entries = []
    for row in ordered.head(limit).itertuples():
        is_home = row.home == team
        goals_for = int(row.home_goals if is_home else row.away_goals)
        goals_against = int(row.away_goals if is_home else row.home_goals)
        entries.append({
            "date": _format_date(row.date),
            "opponent": row.away if is_home else row.home,
            "venue": "H" if is_home else "A",
            "goals_for": goals_for,
            "goals_against": goals_against,
            "result": _match_result(goals_for, goals_against),
        })
    return entries


def head_to_head(matches: pd.DataFrame, team_a: str, team_b: str, limit: int = 5) -> list[dict]:
    """Return the latest meetings between two teams at either ground, newest first."""
    if limit <= 0 or matches.empty:
        return []

    meeting = (
        ((matches["home"] == team_a) & (matches["away"] == team_b))
        | ((matches["home"] == team_b) & (matches["away"] == team_a))
    )
    h2h = matches[meeting]
    if h2h.empty:
        return []

    ordered = h2h.iloc[::-1].sort_values("date", ascending=False, kind="stable")
    return [
        {
            "date": _format_date(row.date),
            "home": row.home,
            "away": row.away,
            "home_goals": int(row.home_goals),
            "away_goals": int(row.away_goals),
        }
        for row in ordered.head(limit).itertuples()
    ]
