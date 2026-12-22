"""Downloads past lineups, events and match statistics from API-Football.

    python3 -m footy.collect [--max-requests 90]

The free plan allows 100 requests a day and 10 a minute, for seasons 2022/23 to
2024/25 only. One match needs 3 requests, so this saves every answer to
api_cache/ and carries on from there the next time it runs. The cache stays out
of git: the data belongs to API-Football, so we publish our analysis, not copies.
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from check_api_football import BASE, read_key

CACHE = Path(__file__).resolve().parent.parent / "api_cache"
SECONDS_BETWEEN_REQUESTS = 6.5  # keeps us just under 10 a minute
DETAILS = ["lineups", "events", "statistics"]
FINISHED = {"FT", "AET", "PEN"}

LA_LIGA = 140
SEASONS = [2024, 2023, 2022]
# The example report: Barcelona v Real Madrid on 11 May 2025.
REPORT_TEAMS = {529, 541}  # Barcelona, Real Madrid
REPORT_DATE = "2025-05-11"
RECENT_MATCHES = 10


class QuotaReached(Exception):
    """No requests left for now; run again later."""


class Client:
    def __init__(self, key, max_requests):
        self.key, self.left = key, max_requests

    def get(self, path, **params):
        if self.left <= 0:
            raise QuotaReached("reached --max-requests")
        self.left -= 1
        time.sleep(SECONDS_BETWEEN_REQUESTS)
        request = urllib.request.Request(
            f"{BASE}/{path}?{urllib.parse.urlencode(params)}", headers={"x-apisports-key": self.key})
        with urllib.request.urlopen(request, timeout=30) as response:
            body = json.load(response)
        # Problems, including running out of requests, arrive in a normal response.
        errors = body.get("errors")
        if errors:
            if isinstance(errors, dict) and {"requests", "rateLimit"} & set(errors):
                raise QuotaReached(str(errors))
            raise RuntimeError(f"API-Football refused {path}: {errors}")
        return body["response"]


def cached(client, name, path, **params):
    """Return the saved answer, or fetch it and save it."""
    file = CACHE / f"{name}.json"
    if file.exists():
        return json.loads(file.read_text(encoding="utf-8"))
    answer = client.get(path, **params)
    file.parent.mkdir(parents=True, exist_ok=True)
    temporary = file.with_suffix(".tmp")
    temporary.write_text(json.dumps(answer, ensure_ascii=False), encoding="utf-8")
    temporary.replace(file)  # a crash never leaves half a file behind
    return answer


def teams_of(match):
    return {match["teams"]["home"]["id"], match["teams"]["away"]["id"]}


def download_order(matches):
    """Most useful first: head-to-heads, each team's latest matches, the rest."""
    newest_first = sorted((m for m in matches if m["fixture"]["status"]["short"] in FINISHED),
                          key=lambda m: m["fixture"]["date"], reverse=True)
    before = [m for m in newest_first if m["fixture"]["date"][:10] < REPORT_DATE]
    order = [m for m in newest_first if m["fixture"]["date"][:10] == REPORT_DATE
             and teams_of(m) == REPORT_TEAMS]
    order += [m for m in before if teams_of(m) == REPORT_TEAMS][:5]
    for team in sorted(REPORT_TEAMS):
        order += [m for m in before if team in teams_of(m)][:RECENT_MATCHES]
    order += [m for m in newest_first if teams_of(m) & REPORT_TEAMS]
    order += newest_first
    return list({m["fixture"]["id"]: m for m in order}.values())  # drop repeats, keep order


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--max-requests", type=int, default=90)
    args = parser.parse_args()
    client = Client(read_key(), args.max_requests)
    complete, reason = 0, "everything is downloaded"
    try:
        matches = []
        for season in SEASONS:
            matches += cached(client, f"fixtures_{LA_LIGA}_{season}", "fixtures",
                              league=LA_LIGA, season=season)
        for match in download_order(matches):
            number = match["fixture"]["id"]
            for detail in DETAILS:
                cached(client, f"{detail}/{number}", f"fixtures/{detail}", fixture=number)
            complete += 1
    except QuotaReached as stop:
        reason = str(stop)
    except (urllib.error.URLError, RuntimeError, TimeoutError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    finally:
        print(f"{complete} matches complete, {args.max_requests - client.left} requests used")
    print(f"Stopped: {reason}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
