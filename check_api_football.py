"""Shows what your free API-Football plan includes. Uses at most 8 requests.

The key is read from ~/.config/matchday/env (a line API_FOOTBALL_KEY=...), which
is outside this project so it can never be committed. It is never printed.
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://v3.football.api-sports.io"
KEY_FILE = Path.home() / ".config" / "matchday" / "env"


def find_key(name):
    """The key from the environment or the key file, or None."""
    if os.environ.get(name):
        return os.environ[name].strip()
    if KEY_FILE.exists():
        for line in KEY_FILE.read_text().splitlines():
            label, _, value = line.partition("=")
            if label.strip() == name and value.strip():
                return value.strip()
    return None


def read_key(name="API_FOOTBALL_KEY"):
    return find_key(name) or sys.exit(f"No {name} found. Save it in {KEY_FILE} first.")


def get(key, path, **params):
    url = f"{BASE}/{path}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(url, headers={"x-apisports-key": key})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            body = json.load(response)
    except urllib.error.URLError as error:
        return [], f"request failed: {error}"
    # This API reports problems inside a normal 200 response.
    return body.get("response") or [], body.get("errors") or None


def main():
    key = read_key()
    status, error = get(key, "status")
    if error or not status:
        sys.exit(f"The key was not accepted: {error}")
    print("Plan:", status["subscription"]["plan"], "| requests today:",
          status["requests"]["current"], "of", status["requests"]["limit_day"])

    windows = {2026: ("2026-12-12", "2026-12-21"), 2024: ("2024-12-14", "2024-12-22")}
    for season, (start, end) in windows.items():
        fixtures, error = get(key, "fixtures", league=39, season=season, **{"from": start, "to": end})
        print(f"\nPremier League {season}/{season + 1 - 2000}: {len(fixtures)} fixtures", error or "")
        if not fixtures:
            continue
        match = fixtures[0]["fixture"]["id"]
        for name in ["lineups", "events"]:
            rows, error = get(key, f"fixtures/{name}", fixture=match)
            print(f"  {name}: {len(rows)} rows", error or "")
            if name == "lineups" and rows:
                print("  formation:", rows[0].get("formation"), "| starters:", len(rows[0]["startXI"]))


if __name__ == "__main__":
    main()
