"""How each team played in every match of this season, for the pages about past matches.

The matches and scores are those of footy/schedule.py. Shots, xG and the like come
from the results files, which can be a few days behind. footy/gameplan.py calls
this at the end of its run, because it has read those files already. Each match is
told from both sides: the verdict of footy/postmortem.py, and what was unlike the
team's matches before it.
"""
import json
import sys

import pandas as pd

from footy.build import describe, write_atomically
from footy.postmortem import has, last_matches, league_averages
from footy.preview import match_id
from footy.ratings import MIN_MATCHES, STATISTICS, by_team, values
from footy.standings import NAMES

WITH_STATISTICS = {"E0", "SP1"}  # the others have goals and half-time goals only
NUMBERS = [name for name in STATISTICS if name != "goals"]
UNUSUAL = 1.0  # standard deviations in the league between a match and the team's own average
MOST_UNUSUAL = 2
# (statistic, side) -> (title when higher, title when lower, what happened)
COMPARED = {
    ("xg", "for"): ("Better chances than usual", "Poorer chances than usual", "They made {value:.1f} xG"),
    ("xg", "against"): ("More chances allowed than usual", "Fewer chances allowed than usual", "They allowed {value:.1f} xG"),
    ("shots", "for"): ("More shots than usual", "Fewer shots than usual", "They had {value:.0f} shots"),
    ("shots", "against"): ("More shots faced than usual", "Fewer shots faced than usual", "They faced {value:.0f} shots"),
    ("corners", "for"): ("More corners than usual", "Fewer corners than usual", "They won {value:.0f} corners"),
    ("fouls", "for"): ("More fouls than usual", "Fewer fouls than usual", "They made {value:.0f} fouls"),
}


def past_id(code, row):
    """Like the id of an upcoming match, with the date: two teams can meet twice at one ground in Europe."""
    return f"{match_id(code, {'home': row['team'], 'away': row['opponent']})}_{row['date']:%Y-%m-%d}"


def unusual(row, earlier, spreads):
    """The clearest differences from this team's own earlier matches of the season, at most one per statistic."""
    found = {}
    for (name, side), (higher, lower, text) in COMPARED.items():
        field, before = f"{name}_{side}", values(earlier, f"{name}_{side}")
        if row[field] is None or len(before) < MIN_MATCHES or not spreads[name]:
            continue
        average = sum(before) / len(before)
        size = (row[field] - average) / spreads[name]
        if abs(size) >= UNUSUAL and abs(size) > abs(found.get(name, (0,))[0]):
            happened = text.format(value=row[field])
            if row[field] == 1:
                happened = happened.removesuffix("s")  # 1 corner
            found[name] = (size, {"title": higher if size > 0 else lower,
                                  "text": f"{happened}. In the {len(before)} earlier league matches we have this number for, "
                                          f"the average was {average:.1f}."})
    return [point for _, point in sorted(found.values(), key=lambda item: -abs(item[0]))[:MOST_UNUSUAL]]


def rows_of(matches, statistics):
    """One row per team and match, like footy/ratings.py's, oldest first. statistics: the rows of the results files."""
    known = {(row["team"], row["opponent"], row["venue"], row["goals_for"], row["goals_against"]): row for row in statistics}
    rows = []
    for match in matches:
        for venue, team, opponent, order in (("H", "home", "away", 1), ("A", "away", "home", -1)):
            goals, half = match["score"][::order], (match["half"] or [None, None])[::order]
            # The score has to agree too: then it is surely the same match.
            row = dict(known.get((match[team], match[opponent], venue, *goals),
                                 {f"{name}_{side}": None for name in STATISTICS for side in ("for", "against")}))
            row.update(date=pd.Timestamp(match["date"]), team=match[team], opponent=match[opponent], venue=venue,
                       goals_for=goals[0], goals_against=goals[1])
            if half[0] is not None:
                row.update(half_for=half[0], half_against=half[1])
            rows.append(row)
    return sorted(rows, key=lambda row: row["date"])


def tell(code, rows, kickoffs):
    """One competition's matches, latest first. kickoffs: {(home, away, day): the exact time}."""
    averages, spreads = league_averages(rows)
    sides = {}
    for team, played in by_team(rows).items():
        for place, (row, story) in enumerate(zip(reversed(played), last_matches(played, averages, len(played)))):
            earlier = played[:len(played) - 1 - place]
            sides[team, row["opponent"], row["venue"], row["date"]] = {
                "team": team, "result": story["result"], "verdict": story["verdict"], "why": story["why"],
                "unusual": unusual(row, earlier, spreads)}
    matches = []
    for row in rows:
        if row["venue"] != "H":
            continue
        home, away, date = row["team"], row["opponent"], row["date"]
        matches.append({
            "id": past_id(code, row), "league": code, "date": f"{date:%Y-%m-%d}",
            "kickoff": kickoffs.get((home, away, f"{date:%Y-%m-%d}")), "home": home, "away": away,
            "score": [int(row["goals_for"]), int(row["goals_against"])],
            "half": [int(row["half_for"]), int(row["half_against"])] if has(row, "half_for", "half_against") else None,
            "numbers": {name: [row[f"{name}_for"], row[f"{name}_against"]] for name in NUMBERS
                        if name != "half" and has(row, f"{name}_for", f"{name}_against")},
            "sides": [sides[home, away, "H", date], sides[away, home, "A", date]]})
    return sorted(matches, key=lambda match: (match["date"], match["id"]), reverse=True)


def make_history(schedule, read):
    """{"matches": [...]}. read(code) gives a league's statistics. One failing competition does not cost the others."""
    matches = []
    for code in sorted({match["league"] for match in schedule} & set(NAMES)):  # the cups are only listed
        try:
            played = [match for match in schedule if match["league"] == code and match["score"]]
            kickoffs = {(match["home"], match["away"], match["date"]): match["kickoff"] for match in played}
            matches += tell(code, rows_of(played, read(code) if code in WITH_STATISTICS else []), kickoffs)
        except Exception as error:  # an extra: one odd match must not cost the reader the rest of the site
            print(f"warning: no past matches for {code}: {describe(error)}", file=sys.stderr)
    return {"matches": matches}


def write_history(schedule_path, out, read):
    """Writes history.json, or nothing without a schedule: the pages about teams then do without."""
    try:
        schedule = json.loads(schedule_path.read_text(encoding="utf-8"))["matches"]
    except (OSError, ValueError, KeyError) as error:
        print(f"warning: no past matches: {describe(error)}", file=sys.stderr)
        return
    text = json.dumps(make_history(schedule, read), ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    write_atomically(out, text + "\n")
