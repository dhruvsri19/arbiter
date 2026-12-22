"""Which players are listed as missing, and whether they are the ones we know.

API-Football publishes a list per match: who misses it and who is doubtful.
footy/collect_lineups.py downloads the lists into api_cache/injuries/:

    <match id>.json              asked after the match, so final
    <match id>_<day>.json        asked on that day, before the match
    day_<match day>_<day>.json   every match of a day in one answer

An empty list means "not published", never "everybody is fit".
"""
import json
import re
import sys
import unicodedata
from datetime import date, timedelta

FOLDER = "injuries"
FINAL = "9999-12-31"  # sorts after every real day
DAYS_AHEAD = 5
KEEP_DAYS = 21  # older news says nothing about the next match

# Letters that are not a plain letter plus an accent, so unicodedata keeps them.
SPECIAL_LETTERS = str.maketrans({"ø": "o", "đ": "d", "ð": "d", "ł": "l", "ı": "i", "ß": "ss", "æ": "ae", "œ": "oe"})
PARTICLES = {"al", "bin", "da", "de", "del", "den", "der", "di", "dos", "el", "la", "le", "ten", "van", "von"}
UNSURE = "unsure"


# ---------------------------------------------------------------- What to download

def day_jobs(schedule, now):
    """One request covers a whole day, but the free plan only answers for
    yesterday, today and tomorrow. Days without one of our matches are skipped."""
    today = f"{now:%Y-%m-%d}"
    days = [f"{now + timedelta(days=n):%Y-%m-%d}" for n in (-1, 0, 1)]
    return [(f"{FOLDER}/day_{day}_{today}", "injuries", {"date": day})
            for day in days if any(match["day"] == day for match in schedule)]


def match_jobs(schedule, lists, teams, now):
    """Lists of single matches: each team's latest one, then those coming up.

    Run after day_jobs, whose answers make some of these unnecessary.
    """
    today = f"{now:%Y-%m-%d}"
    latest = {}
    for match in schedule:  # oldest first, so the latest stays
        if match["played"]:
            latest |= {team: match for team in (match["home"], match["away"]) if team in teams}
    recent = f"{now - timedelta(days=KEEP_DAYS):%Y-%m-%d}"
    # A list asked for before the match day can still have changed.
    played = [m for m in latest.values() if m["day"] >= recent
              and lists.get(m["id"], {"asked": ""})["asked"] < m["day"]]
    first, last = (f"{now + timedelta(days=n):%Y-%m-%d}" for n in (2, DAYS_AHEAD))
    coming = [m for m in schedule if not m["played"] and first <= m["day"] <= last]
    jobs = [(f"{FOLDER}/{m['id']}", m["id"]) for m in sorted(played, key=lambda m: m["kickoff"], reverse=True)]
    jobs += [(f"{FOLDER}/{m['id']}_{today}", m["id"]) for m in coming]
    return [(name, "injuries", {"fixture": number}) for name, number in dict.fromkeys(jobs)]


def forget_old(cache, now):
    """Lists asked for weeks ago are no longer read, and the day lists are large."""
    oldest = f"{now - timedelta(days=KEEP_DAYS):%Y-%m-%d}"
    for file in (cache / FOLDER).glob("*_*.json"):
        if file.stem.rsplit("_", 1)[1] < oldest:
            file.unlink()


# ---------------------------------------------------------------- Reading the lists

def load_lists(cache):
    """{match id: {"asked": day, "rows": [...]}}, the newest published list of each match."""
    lists = {}
    for file in sorted((cache / FOLDER).glob("*.json")):
        asked = file.stem.rsplit("_", 1)[1] if "_" in file.stem else FINAL
        by_match = {}
        try:
            for row in json.loads(file.read_text(encoding="utf-8")):
                by_match.setdefault(row["fixture"]["id"], []).append(
                    {"id": row["player"]["id"], "name": row["player"]["name"], "team": row["team"]["name"],
                     "doubt": row["player"]["type"] == "Questionable", "reason": row["player"]["reason"] or ""})
        except (OSError, ValueError, KeyError, TypeError) as error:
            print(f"warning: unreadable injury list {file.name}: {type(error).__name__}", file=sys.stderr)
            continue
        for number, rows in by_match.items():
            if asked > lists.get(number, {"asked": ""})["asked"]:
                lists[number] = {"asked": asked, "rows": rows}
    return lists


def words(name):
    plain = unicodedata.normalize("NFKD", name.lower().translate(SPECIAL_LETTERS))
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    return re.findall(r"[a-z0-9]+", plain.replace("'", "").replace("’", ""))


def side_of(row_team, match):
    """Our name for the team of a row, or None if unclear. Only two teams are
    possible, so sharing more words with one of them is enough."""
    def shared(*names):
        return max(len(set(words(row_team)) & set(words(name))) for name in names)

    home, away = (shared(match[side], match[f"{side}_listed"]) for side in ("home", "away"))
    return None if home == away else match["home"] if home > away else match["away"]


def team_lists(schedule, lists):
    """{team: [{"day", "match", "rows"}]}, oldest match first.

    A team without a single row is left out: for all we know, its part of the
    list has not been published.
    """
    result = {}
    for match in schedule:
        by_team = {}
        for row in lists.get(match["id"], {"rows": ()})["rows"]:
            by_team.setdefault(side_of(row["team"], match), []).append(row)
        if None in by_team:
            print(f"warning: unclear team in the injury list of {match['home']} v {match['away']}", file=sys.stderr)
        for team in by_team.keys() - {None}:
            # Two rows for one player: keep the last.
            rows = list({row["id"] or row["name"]: row for row in by_team[team]}.values())
            result.setdefault(team, []).append({"day": match["day"], "match": match["id"], "rows": rows})
    return result


def lists_before(team_list, day):
    """The lists that still matter for a match on this day, oldest first."""
    oldest = f"{date.fromisoformat(day) - timedelta(days=KEEP_DAYS)}"
    return [entry for entry in team_list if oldest <= entry["day"] <= day]


def find_player(row, names, same_ids):
    """The player id in {id: name}, UNSURE, or None if nobody has a name like it.

    same_ids: both come from API-Football, so the number settles it. Otherwise a
    surname and the first initial must fit exactly one player of the team.
    """
    if same_ids:
        return row["id"] if row["id"] in names else None
    listed = words(row["name"])
    exact = [p for p, name in names.items() if words(name) == listed]
    if len(exact) == 1:
        return exact[0]
    fits, similar = [], False
    for player, name in names.items():
        ours = words(name)
        if not ours or not listed or not ({ours[-1]} & set(listed) | {listed[-1]} & set(ours)) - PARTICLES:
            continue
        similar = True
        # 'Thiago' and 'I. Thiago' fit, 'Gabriel' and 'Gabriel Jesus' may be two people.
        if min(len(ours), len(listed)) == 1:
            fits += [player] if ours[-1] == listed[-1] else []
        elif ours[0][0] == listed[0][0]:
            fits.append(player)
    return fits[0] if len(fits) == 1 else UNSURE if similar else None
