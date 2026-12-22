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
from dataclasses import dataclass
from datetime import date, timedelta

FOLDER = "injuries"
FINAL = "9999-12-31"  # sorts after every real day
DAYS_AHEAD = 5
KEEP_DAYS = 21  # older news says nothing about the next match

# Letters that are not a plain letter plus an accent, so unicodedata keeps them.
SPECIAL_LETTERS = str.maketrans({"ø": "o", "đ": "d", "ð": "d", "ł": "l", "ı": "i", "ß": "ss", "æ": "ae", "œ": "oe"})
PARTICLES = {"al", "bin", "da", "de", "del", "den", "der", "di", "dos", "el", "la", "le", "ten", "van", "von"}
UNSURE = "unsure"

REGULAR_SHARE, REGULAR_STARTS = 0.75, 3  # a clear regular starts this often when he is in the squad
SUSPENSIONS = ("red card", "yellow", "suspen")
ONE_MATCH_ONLY = ("yellow", "loan", "coach", "rest", "national")  # reasons that end with the match they were given for
NOT_FITNESS = (*SUSPENSIONS, *ONE_MATCH_ONLY, "personal", "inactive", "transfer")
LONG_TERM = ("acl", "cruciate", "achilles", "broken", "fracture")  # nobody is back from these in days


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
    """{team: [{"day", "competition", "rows"}]}, oldest match first.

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
            result.setdefault(team, []).append(
                {"day": match["day"], "competition": match["competition"], "rows": rows})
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


# ---------------------------------------------------------------- What it means for the next match

@dataclass(frozen=True)
class Item:
    """One piece of team news, before it is put into words."""
    player: object      # his id in our lineups, UNSURE, or None if he is in none of them
    name: str
    status: str         # "out", "doubt" or "back"
    reason: str         # as published, or "" if nobody said
    as_of: str          # the day of the match he was listed for, or missed
    still: bool = False  # also on the list before
    evidence: str = ""  # for "back": what makes us think so


@dataclass(frozen=True)
class Squad:
    """One past match of the team, from its lineup."""
    day: str
    starters: frozenset
    bench: frozenset

    def __contains__(self, player):
        return player in self.starters or player in self.bench


def mentions(reason, keys):
    return any(key in reason.lower() for key in keys)


def spoken(day):
    """'2026-12-21' -> '21 December'."""
    day = date.fromisoformat(day)
    return f"{day.day} {day:%B}"


def is_clear_regular(player, squads):
    """Judged only on the matches he was listed for, so an injury doesn't count against him."""
    listed, starts = sum(player in s for s in squads), sum(player in s.starters for s in squads)
    return starts >= REGULAR_STARTS and starts >= REGULAR_SHARE * listed


def listed_items(newest, before, squads, find, day, competition):
    """What the newest list says about each player on it."""
    items = []
    coming = newest["day"] == day
    for row in newest["rows"]:
        player, reason = find(row), row["reason"]
        if mentions(reason, SUSPENSIONS) and newest["competition"] != competition:
            continue  # a ban counts in its own competition
        status, evidence = "doubt" if row["doubt"] else "out", ""
        since = [s for s in squads if s.day >= newest["day"] and player in s]
        if since and since[-1].day == newest["day"]:
            continue  # he was listed, but he made it: the lineup is the better source
        if since:
            if player in since[-1].starters:
                continue  # already back in the team
            status, evidence = "back", f"was back on the bench on {spoken(since[-1].day)}"
        elif not coming and mentions(reason, ONE_MATCH_ONLY):
            status, evidence = "back", "that reason applied to that match only"
        elif not coming and mentions(reason, SUSPENSIONS):
            status = "doubt"  # a red card can cost one match or several
        still = any(other["id"] == row["id"] for entry in before for other in entry["rows"])
        items.append(Item(player, row["name"], status, reason, newest["day"], still, evidence))
    return items


def returned_items(entries, squads, find):
    """Players on an earlier list who are not on the newest one."""
    if not entries:
        return []
    newest, seen, items = entries[-1], {row["id"] for row in entries[-1]["rows"]}, []
    for entry in reversed(entries[:-1]):
        for row in entry["rows"]:
            if row["id"] in seen or mentions(row["reason"], (*ONE_MATCH_ONLY, *SUSPENSIONS)):
                continue
            seen.add(row["id"])
            player = find(row)
            if any(player in s.starters or (player in s and s.day == entry["day"])
                   for s in squads if s.day >= entry["day"]):
                continue  # already back in the team, or never missed that match
            items.append(Item(player, row["name"], "back", row["reason"], entry["day"], evidence=(
                f"is not on the list for the match on {spoken(newest['day'])}")))
    return items


def bench_items(entries, squads, names):
    """Players who missed two or more matches and have since been seen again."""
    items = []
    for player, name in names.items():
        where = [player in s for s in squads]
        starts = [player in s.starters for s in squads]
        if not any(starts) or starts[-1]:
            continue
        last_start = max(n for n, started in enumerate(starts) if started)
        missed = [n for n in range(last_start + 1, len(squads)) if not where[n]]
        if len(missed) < 2:
            continue
        if where[-1]:
            evidence = f"was back on the bench on {spoken(squads[-1].day)}"
        elif entries and entries[-1]["day"] > squads[-1].day:
            evidence = f"is not on the list for the match on {spoken(entries[-1]['day'])}"
        else:
            continue
        items.append(Item(player, name, "back", "", squads[missed[-1]].day, evidence=evidence))
    return items


def read_news(entries, squads, names, same_ids, day, competition):
    """[Item] for a match on this day. entries: the team's lists, from lists_before().

    Each player appears once: the newest list wins, then older lists, then the lineups.
    """
    def find(row):
        return find_player(row, names, same_ids)

    items = listed_items(entries[-1], entries[:-1], squads, find, day, competition) if entries else []
    items += returned_items(entries, squads, find)
    known = {item.player for item in items} | {find(row) for entry in entries[-1:] for row in entry["rows"]}
    return items + [item for item in bench_items(entries, squads, names) if item.player not in known]


# ---------------------------------------------------------------- Putting it into words

def injury_of(reason):
    """'Knee Injury - ACL' -> 'knee injury (ACL)', or '' if it is not an injury."""
    if "injury" not in reason.lower():
        return ""
    main, _, detail = reason.partition(" - ")
    return main.lower() + (f" ({detail})" if detail else "")


def because(reason):
    injury = injury_of(reason)
    if injury:
        return f" with {'an' if injury[0] in 'aeiou' else 'a'} {injury}"
    return f" ({reason.lower()})" if reason else ""


def tell(item, name, regular, coming, squads_seen, picked, rival):
    """The news as a fan would like to read it.

    coming: the list is for this very match. squads_seen: how many past squads we
    have. picked: he is in our eleven. rival: who loses his place, or keeps it.
    """
    day, injury = spoken(item.as_of), injury_of(item.reason)
    if item.status == "back":
        missed = (f"was listed as missing{because(item.reason)} for the match on {day}" if item.reason
                  else f"was not in the squad on {day}")
        text = f"{name} {missed}, but {item.evidence}."
        if picked:
            return text + f" As a regular he could come straight back in{f', for {rival}' if rival else ''}, and we pick him."
        if rival:
            return text + f" He could come back in for {rival}, but we wait until he has played again."
        return text + " He could be available again."
    if regular and injury:
        text = f"{name}, a regular before his {injury},"
    else:
        text = f"{name}"
    detail = "" if regular and injury else because(item.reason)
    if item.status == "out":
        verb = "is" if coming else "was"
        text += f" {verb} {'still ' if item.still else ''}out{detail} {'for this match' if coming else f'on {day}'}."
        if not coming and not mentions(item.reason, LONG_TERM):
            text += " He may have recovered since."
    else:
        text += f" {'is' if coming else 'was'} a doubt{detail} for {'this match' if coming else f'the match on {day}'}."
        text += (" We still pick him, because he is a clear first choice when fit." if picked
                 else " We leave him out until there is better news." if item.player not in (None, UNSURE) else "")
    if item.player is UNSURE:
        text += " His name fits more than one player or only partly fits one, so our eleven does not take this into account."
    elif item.player is None and squads_seen:
        text += f" He was in none of the last {squads_seen} squads we have."
    return text
