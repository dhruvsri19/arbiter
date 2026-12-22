"""Downloads this season's lineups, events and match statistics from Highlightly.

    python3 -m footy.collect_current [--max-requests 90]

The free plan allows 100 requests a day. One match needs 3 (lineups, events, statistics),
so every answer is saved to api_cache/highlightly/ and the next run carries on.
Newest matches come first: they say most about how a team plays now. Raw data
stays out of git, because Highlightly's terms don't allow passing it on.
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import data
from check_api_football import read_key
from footy.collect import CACHE, QuotaReached, cached

BASE = "https://soccer.highlightly.net"
FOLDER = "highlightly"
SEASON = 2026
# Each league's id is read from a known match day, by country and league name.
LEAGUES = {"E0": ("GB-ENG", "Premier League"), "SP1": ("ES", "La Liga")}
KNOWN_MATCH_DAY = "2026-12-21"
PAGE = 100
MATCHES_PER_TEAM = 10
FIRST_PASS = 4  # matches per team to get for everyone before going further back
DETAILS = ["lineups", "events", "statistics"]


class Client:
    def __init__(self, key, max_requests):
        self.key, self.left = key, max_requests

    def get(self, path, **params):
        if self.left <= 0:
            raise QuotaReached("reached --max-requests")
        self.left -= 1
        time.sleep(0.5)
        request = urllib.request.Request(
            f"{BASE}/{path}?{urllib.parse.urlencode(params)}",
            headers={"x-rapidapi-key": self.key, "User-Agent": "matchday-model"})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code == 429:
                raise QuotaReached("no requests left today") from error
            raise


def league_id(client, code):
    country, name = LEAGUES[code]
    day = cached(client, f"{FOLDER}/day_{code}", "matches", date=KNOWN_MATCH_DAY,
                 countryCode=country, limit=PAGE)
    return next(m["league"]["id"] for m in day["data"] if m["league"]["name"] == name)


def season_matches(client, code, today):
    """Every match of the season. The list changes, so it is refetched daily."""
    number, matches, offset = league_id(client, code), [], 0
    while True:
        page = cached(client, f"{FOLDER}/season_{code}_{today}_{offset}", "matches",
                      leagueId=number, season=SEASON, limit=PAGE, offset=offset)
        matches += page["data"]
        offset += PAGE
        if offset >= page["pagination"]["totalCount"]:
            for file in (CACHE / FOLDER).glob(f"season_{code}_*.json"):
                if f"_{today}_" not in file.name:
                    file.unlink()  # an older copy of this list
            return matches


def is_finished(match):
    return match["state"]["description"] == "Finished"


def wanted(matches, per_team=MATCHES_PER_TEAM):
    """Finished matches, newest first, until each team has enough of them."""
    count, chosen = {}, []
    for match in sorted(filter(is_finished, matches), key=lambda m: m["date"], reverse=True):
        teams = [match["homeTeam"]["id"], match["awayTeam"]["id"]]
        if min(count.get(team, 0) for team in teams) < per_team:
            chosen.append(match)
            for team in teams:
                count[team] = count.get(team, 0) + 1
    return chosen


def download_order(matches):
    """(first, rest), lists of (match id, detail): a minimum for every team first.

    Lineups and events of the latest few matches come before any statistics,
    because a preview needs them. After that, match by match.
    """
    recent = wanted(matches, FIRST_PASS)
    first = [(m["id"], detail) for m in recent for detail in ("lineups", "events")]
    first += [(m["id"], "statistics") for m in recent]
    return first, [(m["id"], detail) for m in wanted(matches) for detail in DETAILS]


def download(client, jobs):
    for number, detail in jobs:
        cached(client, f"{FOLDER}/{detail}/{number}", f"{detail}/{number}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--max-requests", type=int, default=90)
    args = parser.parse_args()
    client = Client(read_key("HIGHLIGHTLY_KEY"), args.max_requests)
    today = time.strftime("%Y-%m-%d", time.gmtime())
    reason = "everything needed is downloaded"
    later = []
    try:
        for code in data.LEAGUES:
            first, rest = download_order(season_matches(client, code, today))
            later += rest
            download(client, first)
        download(client, later)
    except QuotaReached as stop:
        reason = str(stop)
    except (urllib.error.URLError, KeyError, StopIteration, TimeoutError) as error:
        print(f"error: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    finally:
        saved = {detail: len(list((CACHE / FOLDER / detail).glob("*.json"))) for detail in DETAILS}
        print(f"Saved so far: {saved}. Requests used: {args.max_requests - client.left}")
    print(f"Stopped: {reason}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
