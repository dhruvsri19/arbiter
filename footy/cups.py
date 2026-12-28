"""The cup matches of our teams, for the pages about teams (footy/schedule.py).

They come from Highlightly, with the key that also gets the lineups. A cup's list
has its newest matches first, 100 to a request, so one request a day keeps a cup
up to date once its older matches are saved. footy.collect_lineups downloads them
and leaves these requests over. Raw data stays in api_cache/, out of git.
"""
import html
import json
import sys
from typing import NamedTuple

import pandas as pd

from footy import collect, fixtures
from footy.build import write_atomically
from footy.collect import QuotaReached
from footy.collect_current import FAILURES, FOLDER, MATCH_LENGTH, PAGE, SEASON, Client
from footy.highlightly import team_name

MAX_REQUESTS = 10  # a day: what the lineups leave of the free plan's 100
CRESTS = "https://highlightly.net/"  # for opponents outside our leagues; site/teams.js has the others


class Cup(NamedTuple):
    number: int  # Highlightly's
    name: str
    league: str | None  # the league whose teams play in it, None for Europe
    zone: str
    neutral: tuple = ("Final",)  # rounds at a neutral ground; "" stands for all of them
    since: str = f"{SEASON}-07-01"  # older matches don't matter to our teams


# The most important first, in case the requests run out.
CUPS = {
    "LC": Cup(41632, "Carabao Cup", "E0", "Europe/London"),
    "FAC": Cup(39079, "FA Cup", "E0", "Europe/London", ("Semi-finals", "Final"), f"{SEASON + 1}-01-01"),
    "CDR": Cup(122477, "Copa del Rey", "SP1", "Europe/Madrid"),
    "EL": Cup(3337, "Europa League", None, "Europe/Paris"),
    "SSC": Cup(473940, "Spanish Super Cup", "SP1", "Europe/Madrid", ("",)),
    "CS": Cup(450112, "Community Shield", "E0", "Europe/London", ("",)),
    "ECL": Cup(722432, "Conference League", None, "Europe/Paris"),
}


# ---------------------------------------------------------------- Download

def file_of(cache, code):
    return cache / FOLDER / "cups" / f"{code}.json"


def load(cache, code):
    """What is saved of a cup. next: where its list of older matches goes on, None once all are here."""
    try:
        saved = json.loads(file_of(cache, code).read_text(encoding="utf-8"))
        return {"asked": saved["asked"], "next": saved["next"], "matches": dict(saved["matches"])}
    except FileNotFoundError:
        pass
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"warning: unreadable list of the {CUPS[code].name}: {type(error).__name__}", file=sys.stderr)
    return {"asked": None, "next": 0, "matches": {}}


def refresh(client, cache, code, today):
    """Asks for the newest page, unless that was done today, and then for older ones not saved yet."""
    saved = load(cache, code)

    def ask(offset):
        page = client.get("matches", leagueId=CUPS[code].number, season=SEASON, limit=PAGE, offset=offset)
        found = {str(match["id"]): match for match in page["data"]}
        if not found:  # it would look like the end of the list
            raise ValueError(f"an empty page at {offset}")
        oldest = min(match["date"] for match in found.values())
        if offset == 0:  # a match that is no longer on it was called off or replaced
            saved["matches"] = {number: match for number, match in saved["matches"].items() if match["date"] <= oldest}
        saved["matches"] |= found
        if offset == saved["next"]:
            done = offset + PAGE >= page["pagination"]["totalCount"] or oldest < CUPS[code].since
            saved["next"] = None if done else offset + PAGE
        saved["asked"] = today
        file_of(cache, code).parent.mkdir(parents=True, exist_ok=True)
        write_atomically(file_of(cache, code), json.dumps(saved, ensure_ascii=False))

    if saved["asked"] != today:
        ask(0)
    while saved["next"] is not None:
        ask(saved["next"])


def download(key, now, max_requests=MAX_REQUESTS):
    """Brings every cup up to date as far as the requests go. True unless something went wrong."""
    client, worked = Client(key, max_requests), True
    for code, cup in CUPS.items():
        try:
            refresh(client, collect.CACHE, code, f"{now:%Y-%m-%d}")
        except QuotaReached as stop:
            print(f"The {cup.name} goes on tomorrow: {stop}")
            break
        except (*FAILURES, KeyError, TypeError) as error:
            print(f"warning: no new {cup.name} matches: {type(error).__name__}: {error}", file=sys.stderr)
            worked = False
    print(f"Cups: requests used {max_requests - client.left}")
    return worked


# ---------------------------------------------------------------- Read

def status_of(description, kickoff, now):
    """Highlightly's words for the state of a match -> ours."""
    words = description.lower()
    if words.startswith("finished"):
        return "played"
    if any(word in words for word in ("postponed", "suspended", "abandoned")):  # usually played later
        return "moved"
    if "cancel" in words:
        return "off"
    if kickoff > now:
        return "to come"
    return "under way" if kickoff > now - MATCH_LENGTH else "no result"


def goals(text):
    """'2 - 1' -> [2, 1]"""
    home, away = text.split(" - ")
    return [int(home), int(away)]


def read_match(code, match, now):
    """One match in the words of footy/schedule.py, or None without a team of ours."""
    cup, ours = CUPS[code], set(fixtures.TEAM_NAMES.values())
    teams = [match["homeTeam"], match["awayTeam"]]
    names = [name if (name := team_name(team)) in ours else html.unescape(team["name"]) for team in teams]
    if not set(names) & ours:
        return None
    kickoff, state = pd.Timestamp(match["date"]), match["state"]
    status = status_of(state["description"], kickoff, now)
    found = {"league": code, "date": f"{kickoff.tz_convert(cup.zone):%Y-%m-%d}",
             "kickoff": None if status in ("moved", "off") else f"{kickoff:%Y-%m-%dT%H:%M:%SZ}",
             "status": status, "home": names[0], "away": names[1],
             "score": goals(state["score"]["current"]) if status == "played" else None, "half": None}
    logos = [str(team.get("logo") or "") for team in teams]
    found["crests"] = [logo if logo.startswith(CRESTS) else None for logo in logos]
    if status == "played" and "extra time" in state["description"]:
        found["extra_time"] = True
    if status == "played" and state["score"].get("penalties"):
        found["penalties"] = goals(state["score"]["penalties"])
    if "" in cup.neutral or match["round"] in cup.neutral:
        found["neutral"] = True
    return found


def season(cache, now):
    """Our teams' matches of every cup whose list is complete: half a list would look like all of it."""
    matches = []
    for code, cup in CUPS.items():
        saved = load(cache, code)
        try:
            if saved["next"] is not None:
                raise ValueError("its list is not complete yet")
            matches += [found for match in saved["matches"].values() if (found := read_match(code, match, now))]
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            print(f"warning: no {cup.name} matches: {type(error).__name__}: {error}", file=sys.stderr)
    return matches
