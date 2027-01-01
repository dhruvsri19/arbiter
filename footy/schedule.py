"""Every match of the season for the pages about teams: played, coming up and moved.

    python3 -m footy.schedule [--out site/data/schedule.json]

The Premier League, La Liga and the Champions League come from football-data.org,
one request each. The cups are those that footy.collect_lineups saved
(footy/cups.py). Run it before footy.gameplan, which adds how each team played.
"""
import argparse
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from check_api_football import find_key
from footy import collect, cups, europe, fixtures, results
from footy.build import DEFAULT_OUT, describe, write_atomically
from footy.standings import fetch

OUT = DEFAULT_OUT.parent / "schedule.json"
# league -> (football-data.org code, time zone of its match days, team names)
LEAGUES = {**{league: (*results.LEAGUES[league][1:], fixtures.TEAM_NAMES) for league in ("E0", "SP1")},
           europe.CL: ("CL", "Europe/Paris", europe.TEAM_NAMES)}
STATUS = {"FINISHED": "played", "AWARDED": "played", "TIMED": "to come", "SCHEDULED": "to come",
          "IN_PLAY": "under way", "PAUSED": "under way", "POSTPONED": "moved", "SUSPENDED": "moved", "CANCELLED": "off"}


FIXED_DAYS = 45  # most of a round at one time, further away than this, is waiting for its television times


def without_guesses(matches, today):
    """The same list, but matches of a far round count as SCHEDULED if most of it starts at that same moment.

    football-data.org calls them TIMED, though they have the league's placeholder. A few may have been moved already.
    """
    rounds = defaultdict(list)
    for match in matches:
        rounds[match.get("stage"), match.get("matchday")].append(match["utcDate"])
    far = f"{today + pd.Timedelta(days=FIXED_DAYS):%Y-%m-%d}"

    def guessed(match):
        times = rounds[match.get("stage"), match.get("matchday")]
        same = Counter(times)[match["utcDate"]]
        return match["status"] == "TIMED" and match["utcDate"] >= far and same > 1 and same > len(times) / 2
    return [{**match, "status": "SCHEDULED"} if guessed(match) else match for match in matches]


def pair(score):
    """[home, away] goals, or None if either is unknown."""
    goals = [(score or {}).get(side) for side in ("home", "away")]
    return None if None in goals else goals


def read_match(league, match):
    """One match in our words, or None for a tie that isn't drawn yet."""
    _, zone, names = LEAGUES[league]
    home, away = (match[side]["name"] for side in ("homeTeam", "awayTeam"))
    if not home or not away:
        return None
    score, status = match["score"], STATUS.get(match["status"], "to come")
    kickoff = pd.Timestamp(match["utcDate"])
    # fullTime includes extra time and even penalties, so prefer regularTime.
    goals = pair(score.get("regularTime") or score.get("fullTime")) if status == "played" else None
    if status == "played" and goals is None:
        print(f"warning: left out {home} v {away}: finished, but no score", file=sys.stderr)
        return None
    found = {"league": league, "date": f"{kickoff.tz_convert(zone):%Y-%m-%d}",
            # SCHEDULED has a day but no kickoff time yet. The time of a moved match is the old one.
            "kickoff": f"{kickoff:%Y-%m-%dT%H:%M:%SZ}" if match["status"] not in ("SCHEDULED", "POSTPONED", "CANCELLED") else None,
            "status": status, "home": names.get(home, home), "away": names.get(away, away),
            "score": goals, "half": pair(score.get("halfTime")) if goals else None}
    return {**found, "neutral": True} if match.get("stage") == "FINAL" else found


def collect_leagues(key, today):
    """All matches that could be read, oldest first. One failing league does not take the others with it."""
    matches = []
    for league, (code, *_) in LEAGUES.items():
        try:
            matches += [found for match in without_guesses(fetch(code, key, "matches")["matches"], today)
                        if (found := read_match(league, match))]
        except Exception as error:  # networks and parsers fail in many ways
            print(f"warning: no {league} matches: {describe(error)}", file=sys.stderr)
    return matches


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=OUT)
    out = parser.parse_args(argv).out
    key = find_key("FOOTBALL_DATA_KEY")
    now = datetime.now(timezone.utc)
    matches = collect_leagues(key, now) if key else []
    if not matches:
        print("error: no matches" + ("" if key else ": FOOTBALL_DATA_KEY is missing"), file=sys.stderr)
        return 1
    matches += cups.season(collect.CACHE, now)
    matches.sort(key=lambda match: (match["date"], match["kickoff"] or "~", match["home"]))
    content = {"generated_at": f"{now:%Y-%m-%dT%H:%M:%SZ}", "matches": matches}
    write_atomically(out, json.dumps(content, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(f"Wrote {len(matches)} matches of this season")
    return 0


if __name__ == "__main__":
    sys.exit(main())
