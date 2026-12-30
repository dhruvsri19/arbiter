"""Which players are listed as missing, and whether they are the ones we know.

API-Football publishes a list per match: who misses it and who is doubtful.
footy/collect_lineups.py downloads the lists into api_cache/injuries/:

    <match id>.json              asked after the match, so final
    <match id>_<day>.json        asked on that day, before the match
    day_<match day>_<day>.json   every match of a day in one answer

An empty list means "not published", never "everybody is fit". A list asked for
days before a match is early: it holds the long-term cases and little else, so
a name that is missing from it says nothing either.
"""
import json
import re
import sys
import unicodedata
from dataclasses import dataclass, replace
from datetime import date, timedelta

FOLDER = "injuries"
FINAL = "9999-12-31"  # sorts after every real day
DAYS_AHEAD = 5
KEEP_DAYS = 35  # older lists are not read
OLD_DAYS = 10  # after this many days we say that an injured player may be fit again
LONG_ABSENCE = 2  # a regular who missed this many matches has to start one before we pick him again
MAX_RETURNS = 3  # if one list clears more players of a team than this, it is not finished

# Letters that are not a plain letter plus an accent, so unicodedata keeps them.
SPECIAL_LETTERS = str.maketrans({"ø": "o", "đ": "d", "ð": "d", "ł": "l", "ı": "i", "ß": "ss", "æ": "ae", "œ": "oe"})
PARTICLES = {"al", "bin", "da", "de", "del", "den", "der", "di", "dos", "el", "la", "le", "ten", "van", "von"}
UNSURE = "unsure"

REGULAR_SHARE, REGULAR_STARTS = 0.75, 3  # a clear regular starts this often when he is in the squad
SUSPENSIONS = ("red card", "yellow", "suspen")
ONE_MATCH_ONLY = ("yellow", "loan", "coach", "rest", "national")  # reasons that end with the match they were given for
NOT_FITNESS = (*SUSPENSIONS, *ONE_MATCH_ONLY, "personal", "inactive", "transfer")
LONG_TERM = ("acl", "cruciate", "achilles", "broken", "fracture", "surgery")  # nobody is back from these in days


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


def is_complete(asked, match_day):
    """Clubs report until the day before the match, so an earlier list is only a start."""
    return asked >= f"{date.fromisoformat(match_day) - timedelta(days=1)}"


def team_lists(schedule, lists):
    """{team: [{"day", "competition", "complete", "rows"}]}, oldest match first.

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
                {"day": match["day"], "competition": match["competition"], "rows": rows,
                 "complete": is_complete(lists[match["id"]]["asked"], match["day"])})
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
    old: bool = False   # the list is old enough that he may have recovered
    missed: int = 0     # matches without him in the squad since his last start
    upcoming: bool = False  # the match he is listed for has not been played yet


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


def is_long_term(reason):
    return mentions(reason, LONG_TERM) and "nose" not in reason.lower()  # a mask is enough for that


def spoken(day):
    """'2026-12-21' -> '21 December'."""
    day = date.fromisoformat(day)
    return f"{day.day} {day:%B}"


def is_clear_regular(player, squads):
    """Judged only on the matches he was listed for, so an injury doesn't count against him."""
    listed, starts = sum(player in s for s in squads), sum(player in s.starters for s in squads)
    return starts >= REGULAR_STARTS and starts >= REGULAR_SHARE * listed


def played_since(player, squads, day):
    """True once he was in the squad for that match after all, or started a later one."""
    return any(player in s.starters or (s.day == day and player in s) for s in squads if s.day >= day)


def matches_missed(player, squads):
    """Squads without him since he last started. He may have been on the bench in between."""
    if player in (None, UNSURE):
        return 0
    last_start = max((n for n, squad in enumerate(squads) if player in squad.starters), default=-1)
    return sum(player not in squad for squad in squads[last_start + 1:])


def must_wait(item):
    """Is this regular too likely to begin on the bench, or miss out again, to be picked?

    Measured on past seasons in docs/lineups.md: whoever has missed matches is
    then less likely to start than the man who comes in for him.
    """
    if mentions(item.reason, NOT_FITNESS):
        return False  # a rested or banned player is fit
    return item.missed >= (LONG_ABSENCE if item.status == "back" else 1)


def merge_lists(entries, squads, find):
    """(who is still listed, who was taken off), each a list of rows with "day" and "still".

    Every list adds names. Only a complete one takes names off: an early list
    leaves out most players, and so did one that seems to clear half a team.
    """
    current, cleared = {}, {}
    for entry in entries:
        rows = {row["id"] or row["name"]: row for row in entry["rows"]}
        gone = {key: row for key, row in current.items() if key not in rows
                and not played_since(find(row), squads, row["day"])}
        # Bans run out, and long-term injuries only end when he is seen in a squad.
        healed = {key: row for key, row in gone.items()
                  if not mentions(row["reason"], NOT_FITNESS) and not is_long_term(row["reason"])}
        if entry["complete"] and len(healed) <= MAX_RETURNS:
            cleared |= {key: {**row, "cleared": entry["day"]} for key, row in healed.items()}
            current = {key: row for key, row in current.items()
                       if key not in gone or is_long_term(row["reason"])}
        for key, row in rows.items():
            before = current.get(key)
            # The first diagnosis is often the exact one: an ACL injury later becomes "Jumpers Knee".
            keep = before and is_long_term(before["reason"])
            current[key] = {**row, "reason": before["reason"] if keep else row["reason"],
                            "day": entry["day"], "competition": entry["competition"], "still": before is not None}
            cleared.pop(key, None)
    return list(current.values()), list(cleared.values())


def listed_item(row, player, squads, day, competition):
    """What a player's place on a list means for a match on this day, or None if nothing."""
    reason, is_ban = row["reason"], mentions(row["reason"], SUSPENSIONS)
    if is_ban and row["competition"] != competition:
        return None  # a ban counts in its own competition
    if played_since(player, squads, row["day"]):
        return None  # the lineup is the better source
    coming = row["day"] == day
    old = (date.fromisoformat(day) - date.fromisoformat(row["day"])).days > OLD_DAYS
    status, evidence = "doubt" if row["doubt"] else "out", ""
    since = [s for s in squads if s.day > row["day"] and player in s]
    if since:
        status, evidence = "back", f"was back on the bench on {spoken(since[-1].day)}"
    elif not coming and mentions(reason, ONE_MATCH_ONLY):
        status, evidence = "back", "that is for one match only"
    elif not coming and is_ban:
        status = "doubt"  # a red card can cost one match or several
    if old and (mentions(reason, NOT_FITNESS) or status == "doubt" and not matches_missed(player, squads)):
        return None  # bans do not last this long, nor do doubts about someone who has missed nothing
    return Item(player, row["name"], status, reason, row["day"], row["still"], evidence,
                old and not is_long_term(reason))


def bench_items(entries, squads, names, find):
    """Players who missed two or more matches and have since been seen again."""
    items, off_the_list = [], []
    # A ban or a rest is worth knowing: whoever comes back from one is fit.
    fit = {(find(row), entry["day"]): row["reason"] for entry in entries for row in entry["rows"]
           if mentions(row["reason"], NOT_FITNESS)}
    for player, name in names.items():
        where = [player in s for s in squads]
        starts = [player in s.starters for s in squads]
        if not any(starts) or starts[-1]:
            continue
        last_start = max(n for n, started in enumerate(starts) if started)
        missed = [n for n in range(last_start + 1, len(squads)) if not where[n]]
        if len(missed) < 2:
            continue
        day = squads[missed[-1]].day
        item = Item(player, name, "back", fit.get((player, day), ""), day)
        if where[-1]:
            items.append(replace(item, evidence=f"was back on the bench on {spoken(squads[-1].day)}"))
        elif entries and entries[-1]["complete"] and entries[-1]["day"] > squads[-1].day:
            off_the_list.append(replace(
                item, evidence=f"is not on the list for the match on {spoken(entries[-1]['day'])}"))
    return items + (off_the_list if len(off_the_list) <= MAX_RETURNS else [])


def read_news(entries, squads, names, same_ids, day, competition, today):
    """[Item] for a match on this day. entries: the team's lists, from lists_before().

    Each player appears once: the lists come first, then what the squads show.
    """
    def find(row):
        return find_player(row, names, same_ids)

    current, cleared = merge_lists(entries, squads, find)
    items = [listed_item(row, find(row), squads, day, competition) for row in current]
    for row in cleared:
        if not played_since(find(row), squads, row["day"]):
            items.append(Item(find(row), row["name"], "back", row["reason"], row["day"], evidence=(
                f"is not on the list for the match on {spoken(row['cleared'])}")))
    # Someone listed as injured who sat on the bench after all is still on his way back.
    on_a_list = {find(row) for row in current + cleared
                 if mentions(row["reason"], NOT_FITNESS) or not played_since(find(row), squads, row["day"])}
    items = ([item for item in items if item]
             + [item for item in bench_items(entries, squads, names, find) if item.player not in on_a_list])
    last_squad = squads[-1].day if squads else ""

    def missed(item):
        # He also missed the match he was listed out for, if we don't have its lineup yet.
        unseen = item.status != "doubt" and last_squad < item.as_of < today
        return matches_missed(item.player, squads) + unseen

    return [replace(item, upcoming=item.as_of >= today, missed=missed(item)) for item in items]


# ---------------------------------------------------------------- Putting it into words

def injury_of(reason):
    """'Knee Injury - ACL' -> 'knee injury (ACL)', or '' if the reason is not about fitness."""
    if not reason or mentions(reason, NOT_FITNESS):
        return ""
    if reason.lower() == "jumpers knee":
        return "knee problem"  # the source also uses this label for torn ligaments
    main, _, detail = reason.partition(" - ")
    return main.lower().replace("achilles", "Achilles") + (f" ({detail})" if detail else "")


def because(reason):
    injury = injury_of(reason)
    if injury == "surgery":
        return " after surgery"
    if injury == "illness" or injury.endswith("problems"):
        return f" with {injury}"
    if injury:
        return f" with {'an' if injury[0] in 'aeiouA' else 'a'} {injury}"
    return f" ({reason.lower()})" if reason else ""


def tell(item, name, regular, day, squads_seen, picked, rival):
    """The news as a fan would like to read it.

    day: when the match is. squads_seen: how many past squads we have. picked: he
    is in our eleven. rival: who loses his place, or keeps it.
    """
    listed, injury = spoken(item.as_of), injury_of(item.reason)
    known, is_ban = item.player not in (None, UNSURE), mentions(item.reason, SUSPENSIONS)
    this_match = item.as_of == day
    ahead = this_match or item.upcoming  # not played yet, so no past tense
    match = "this match" if this_match else f"the {listed} match" if ahead else f"the match on {listed}"
    if item.status == "back":
        missed = (f"is listed as missing for {match}{because(item.reason)}" if ahead
                  else f"missed {match}{because(item.reason)}" if item.reason else f"was not in the squad on {listed}")
        text = f"{name} {missed}, but {item.evidence}."
        if picked:
            return text + (f" He is a regular, so we put him straight back in for {rival}." if rival
                           else " He is a regular, so we pick him.")
        if rival and regular and must_wait(item):
            return text + (f" He could come back in for {rival}, but a regular who has missed {LONG_ABSENCE} matches or more "
                           "often begins on the bench, so we wait until he has started again.")
        if rival:
            return text + f" He could come back in for {rival}, but we wait until he has played again."
        return text + " He could be available again."

    regular_note = regular and injury and not is_ban
    subject = f"{name}, a regular before his {injury}," if regular_note else name
    detail = "" if regular_note else because(item.reason)
    if is_ban:
        text = f"{name} is suspended for {match}{detail}." if ahead else f"{name} was suspended on {listed}{detail}."
        if not this_match:
            text += " The length of the ban is not known."
    elif item.status == "doubt":
        text = f"{subject} {'is' if ahead else 'was'} a doubt for {match}{detail}."
    elif ahead:
        state = "still out" if item.still else "out" if this_match else "listed as out"
        text = f"{subject} is {state} for {match}{detail}."
    else:
        text = f"{subject} was {'still ' if item.still else ''}out on {listed}{detail}."
    if item.player is UNSURE:
        return text + " We could not match his name to a player in our lineups, so our eleven ignores this."
    if item.old:
        gap = (date.fromisoformat(day) - date.fromisoformat(item.as_of)).days
        text += (f" This match is {gap} days later, so he may be fit by then." if ahead
                 else f" That was {gap} days before this match, so he may be fit again.")
        if picked:
            text += " We have nobody else for his place, so he stays in our eleven."
        elif known:
            text += " He is not in our eleven for now."
        return text
    if item.status == "doubt":
        if picked:
            text += " We still pick him, because he is a clear first choice when " + ("free." if is_ban else "fit.")
        elif known and regular and must_wait(item):
            text += " He has already missed a match, so we leave him out until he is back."
        elif known:
            text += " We leave him out until there is better news."
    elif not ahead and not is_ban and not is_long_term(item.reason):
        text += " He may have recovered since."
    if not known and squads_seen > 1:
        text += f" He was in none of the last {squads_seen} squads we have."
    return text
