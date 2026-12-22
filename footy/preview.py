"""Writes a match report for each upcoming fixture on the website.

    python3 -m footy.preview [--predictions FILE] [--out FILE] [--cache DIR]

Run footy.collect_current first (lineups) and footy.build (score predictions).
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

import data
from footy import highlightly, style, tactics
from footy.build import CURRENT_SEASON, describe, write_atomically
from footy.build import DEFAULT_OUT as PREDICTIONS
from footy.collect import CACHE, RECENT_MATCHES, teams_of
from footy.report import COMMON_NOTES, collect_facts, describe_team, find_insights

DEFAULT_OUT = PREDICTIONS.with_name("previews.json")
SEASON = "2026/27"
MIN_MATCHES = 3  # fewer than this says nothing useful about a team


def match_id(code, fixture):
    return f"{code}_{fixture['home']}_{fixture['away']}".replace(" ", "-").replace("'", "")


def last_played(fixtures, team):
    return next((f["fixture"] for f in reversed(fixtures) if team in teams_of(f)), None)


def write_notes(names, teams, matches, fixtures, left_out):
    notes = ["Uses only matches from this season, played before this one.", *COMMON_NOTES,
             "Expected goals (xG) measure how good a team's chances were. They cover its last league matches, which can be "
             "more matches than the lineups cover.",
             "Pressing is estimated from tackles, interceptions and fouls anywhere on the pitch, so it is only a rough guide."]
    for team, name in zip(teams, names):
        if len(matches[team]) < RECENT_MATCHES:
            notes.append(f"Only {len(matches[team])} recent matches are downloaded for {name}, so treat its numbers with care.")
        latest = last_played(fixtures, team)
        if latest["id"] != matches[team][-1].id:
            notes.append(f"{name}'s latest match, on {latest['date'][:10]}, is not included yet.")
    for fixture, reason in left_out:
        if teams_of(fixture) & set(teams):
            sides = fixture["teams"]
            notes.append(f"Left out {sides['home']['name']} v {sides['away']['name']} on "
                         f"{fixture['fixture']['date'][:10]}: {reason}.")
    return notes


def build_preview(league, prediction, fixtures, history, left_out, ids, already_listed=(), results=None):
    """One report, or None if either team has too few downloaded matches.

    already_listed: teams with an earlier upcoming match. A red card last time
    normally rules a player out of that one, not this one.
    """
    names = (prediction["home"], prediction["away"])
    teams = [ids[name] for name in names]
    history = [m for m in history if m.kickoff[:10] < prediction["date"]]
    matches = {team: tactics.recent(history, team) for team in teams}
    if min(map(len, matches.values())) < MIN_MATCHES:
        return None
    previous = tactics.previous_ids(fixtures)
    described = [describe_team(team, name, side, history, previous, None if name in already_listed else last_played(fixtures, team)["id"])[0]
                 for team, name, side in zip(teams, names, ("home", "away"))]
    home, away = (collect_facts(matches[team], team, name) for team, name in zip(teams, names))
    day = pd.Timestamp(prediction["date"])
    chances = [None if results is None else style.chance_quality(results, name, day) for name in names]
    average = style.league_xg(results, day) if any(chances) else None
    styles = style.league_styles(history)
    home_style, away_style = (style.describe_style(styles, team) for team in teams)
    for entry, facts, chance, team_style in zip(described, (home, away), chances, (home_style, away_style)):
        style.use_chances(facts, chance, average)
        entry["chances"], entry["style"] = chance, team_style
    # Two teams meet at most once before in a season: too few for a pattern.
    described[0]["insights"] = (find_insights(home, away, []) + style.luck_insights(chances[0])
                                + style.matchup_insights(home_style, away_style, *names))
    described[1]["insights"] = (find_insights(away, home, []) + style.luck_insights(chances[1])
                                + style.matchup_insights(away_style, home_style, *reversed(names)))
    return {
        "id": match_id(league["code"], prediction),
        "kind": "upcoming",
        "match": {"competition": league["name"], "season": SEASON, "date": prediction["date"],
                  "home": names[0], "away": names[1]},
        "data_through": max(m[-1].kickoff[:10] for m in matches.values()),
        "prediction": {
            key: prediction[key]
            for key in ("probs", "expected_goals", "likely_score", "top_scores")
            if key in prediction
        },
        "head_to_head": prediction["head_to_head"],
        "teams": described,
        "lineup_test": tactics.lineup_test(history, previous),
        "actual": None,
        "notes": write_notes(names, teams, matches, fixtures, left_out),
    }


def read_xg(code):
    """This season's results with xG, or None: a preview is still useful without."""
    try:
        return data.load_matches(code, [CURRENT_SEASON])
    except Exception as error:  # networks and parsers fail in many ways
        print(f"warning: no xG for {code}: {describe(error)}", file=sys.stderr)
        return None


def build(predictions, cache):
    previews = []
    for league in predictions["leagues"]:
        fixtures, history, left_out = highlightly.load_history(cache, league["code"])
        ids = {side["name"]: side["id"] for f in fixtures for side in f["teams"].values()}
        results = read_xg(league["code"]) if history else None
        made, listed = 0, set()
        for prediction in league["fixtures"]:
            unknown = {prediction["home"], prediction["away"]} - set(ids)
            if unknown:
                if fixtures:  # a naming gap, not just a league we haven't collected
                    print(f"warning: no Highlightly team called {sorted(unknown)}; known: {sorted(ids)}",
                          file=sys.stderr)
                continue
            preview = build_preview(league, prediction, fixtures, history, left_out, ids, listed, results)
            listed |= {prediction["home"], prediction["away"]}
            if preview:
                previews.append(preview)
                made += 1
        print(f"{league['name']}: {made} of {len(league['fixtures'])} fixtures have a preview "
              f"({len(history)} matches used, {len(left_out)} left out)")
    return {"generated_at": f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}", "previews": previews}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--predictions", type=Path, default=PREDICTIONS)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--cache", type=Path, default=CACHE)
    args = parser.parse_args(argv)
    try:
        predictions = json.loads(args.predictions.read_text(encoding="utf-8"))
        result = build(predictions, args.cache)
        write_atomically(args.out, json.dumps(result, ensure_ascii=False, allow_nan=False) + "\n")
    except (OSError, ValueError, KeyError) as error:
        print(f"error: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
