"""Splits the site's data so that each page downloads only what it shows.

    python3 -m footy.pack [--data site/data]

Run it last. From predictions.json, gameplans.json, lineups.json, standings.json,
schedule.json and history.json it writes

    home.json              one short entry per match and the top of each table, for the front page
    tables.json            the league tables
    teams/<team>.json      one team's matches of the whole season, for team.html
    past/<match>.json      how both teams played in a finished match, for past.html
    matches/<file>.json    everything about one match, for its own page
    ../<file>.html         that page: match.html with the match's own title, so
                           that a shared link says which match it is

Only predictions.json has to exist: without the others the pages say what is missing.
"""
import argparse
import html
import json
import re
import sys
from pathlib import Path

from data import LEAGUES
from footy.cups import CUPS
from footy.build import DEFAULT_OUT, ROOT, write_atomically
from footy.preview import match_id
from footy.standings import NAMES as LEAGUE_NAMES

# The results files shorten club names. The site shows the ones fans use.
FULL_NAMES = {
    "Alaves": "Alavés", "Ath Bilbao": "Athletic Club", "Ath Madrid": "Atlético Madrid", "Betis": "Real Betis",
    "Celta": "Celta Vigo", "Espanol": "Espanyol", "La Coruna": "Deportivo La Coruña", "Malaga": "Málaga",
    "Santander": "Racing Santander", "Sociedad": "Real Sociedad", "Vallecano": "Rayo Vallecano",
    "Nott'm Forest": "Nottingham Forest", "Man United": "Man Utd", "Bodo/Glimt": "Bodø/Glimt",
    "FK Shakhtar Donetsk": "Shakhtar Donetsk", "Fenerbahce": "Fenerbahçe", "Paris SG": "PSG", "Sabah FK": "Sabah",
    "SK Slavia Praha": "Slavia Prague", "Sp Lisbon": "Sporting CP", "ŠK Slovan Bratislava": "Slovan Bratislava",
    "Ein Frankfurt": "Eintracht Frankfurt", "M'gladbach": "Mönchengladbach", "Sp Braga": "Braga", "Milan": "AC Milan",
}
# Longest first, and only whole words, so "Celta" never matches inside another name. The full
# names are in it too, so that "AC Milan", which another source writes out, stays as it is.
SHORT_NAME = re.compile(r"(?<!\w)(" + "|".join(sorted(map(re.escape, {*FULL_NAMES, *FULL_NAMES.values()}), key=len, reverse=True)) + r")(?!\w)")
COMPETITIONS = {**LEAGUE_NAMES, **{code: cup.name for code, cup in CUPS.items()}}

SITE = ROOT / "site"
HOME_FIELDS = ("date", "time", "home", "away", "probs")
LEADERS = 4  # how much of each table the starting page shows


def file_name(match):
    """'CL_Bodo/Glimt_Ath-Madrid' -> 'CL_Bodo-Glimt_Ath-Madrid.json'. site/dom.js does the same."""
    return match.replace("/", "-") + ".json"


def read_extra(folder, name):
    """{match id: entry} from gameplans.json or lineups.json; empty if it is unusable."""
    try:
        content = json.loads((folder / f"{name}.json").read_text(encoding="utf-8"))
        return {entry["id"]: entry for entry in content["plans" if name == "gameplans" else name]}
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"warning: no {name}: {type(error).__name__}", file=sys.stderr)
        return {}


def read_list(folder, name, key):
    """(when it was made, the list under key) from an extra file; (None, []) if it is unusable."""
    try:
        content = json.loads((folder / f"{name}.json").read_text(encoding="utf-8"))
        if not isinstance(content[key], list):
            raise TypeError
        return content.get("generated_at"), content[key]
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"warning: no {name}: {type(error).__name__}", file=sys.stderr)
        return None, []


def team_id(name):
    """'Bodo/Glimt' -> 'Bodo-Glimt', the name of the team's file and part of its address."""
    return name.replace(" ", "-").replace("'", "").replace("/", "-")


def concerns(code, league):
    """Could a team of this league (None: neither of ours, or not known today) play in the competition?"""
    if code in CUPS:
        return league is not None and CUPS[code].league in (None, league)
    return code not in LEAGUES or league in (None, code)


def pack_teams(schedule, history, tables, forecasts):
    """{team id: everything its page shows}. forecasts: the ids of the matches that have a page of their own."""
    told = {(match["league"], match["date"], match["home"]): match for match in history}
    if not schedule:
        return {}
    ours = {match[side] for match in schedule if match["league"] in LEAGUE_NAMES for side in ("home", "away")}
    ours |= {row["team"] for league in tables for row in league["rows"]}
    # A season always has matches, so a competition without any could not be downloaded today.
    missing = [code for code in COMPETITIONS if all(match["league"] != code for match in schedule)]
    home = {row["team"]: league["code"] for league in tables if league["code"] in LEAGUES for row in league["rows"]}
    home |= {match[side]: match["league"] for match in schedule if match["league"] in LEAGUES for side in ("home", "away")}
    teams = {name: {"id": team_id(name), "name": name, "places": [], "matches": [], "ours": name in home,
                    "missing": [COMPETITIONS[code] for code in missing if concerns(code, home.get(name))]} for name in sorted(ours)}
    for league in tables:
        for row in league["rows"]:
            teams[row["team"]]["places"].append({"code": league["code"], "league": league["name"],
                                                 **{key: row[key] for key in ("position", "played", "points")}})
    for match in schedule:
        past = told.get((match["league"], match["date"], match["home"])) if match["score"] else None
        ahead = file_name(match_id(match["league"], match))[:-len(".json")]
        for index, (side, other) in enumerate((("home", "away"), ("away", "home"))):
            if match[side] not in teams:
                continue
            entry = {**{key: match[key] for key in ("league", "date", "kickoff", "status")},
                     "competition": COMPETITIONS.get(match["league"]) or match["league"],
                     "venue": "N" if match.get("neutral") else "HA"[index], "opponent": match[other],
                     "score": match["score"][::1 - 2 * index] if match["score"] else None}
            if (crest := (match.get("crests") or [None, None])[1 - index]):
                entry["crest"] = crest
            if match.get("extra_time"):
                entry["extra_time"] = True
            if match.get("penalties"):
                entry["penalties"] = match["penalties"][::1 - 2 * index]
            if past:
                entry |= {"verdict": past["sides"][index]["verdict"], "past": {"id": file_name(past["id"])[:-len(".json")]}}
            elif match["status"] == "to come" and ahead in forecasts:
                entry["forecast"] = {"id": ahead}
            teams[match[side]]["matches"].append(entry)
    return {team["id"]: team for team in teams.values()}


def pages_of(match, teams):
    """The ids of the pages of both teams, or None for a team without one."""
    return [{"id": team_id(match[side])} if team_id(match[side]) in teams else None for side in ("home", "away")]


def home_entry(identifier, fixture, plan):
    entry = {"id": identifier, **{field: fixture[field] for field in HOME_FIELDS}}
    if plan:
        entry["question"] = plan["question"]
        entry["headline"] = plan["headline"]
    return entry


def pack(predictions, plans, lineups, tables):
    """(home.json, {file name: one match}) as plain data. tables: a list with one entry per league."""
    leagues, matches = [], {}
    rows = {league["code"]: league["rows"] for league in tables}
    for league in predictions["leagues"]:
        entries = []
        for fixture in league["fixtures"]:
            identifier = match_id(league["code"], fixture)
            plan = plans.get(identifier)
            entries.append(home_entry(identifier, fixture, plan))
            matches[file_name(identifier)] = {
                "generated_at": predictions["generated_at"],
                "league": {"code": league["code"], "name": league["name"]},
                "fixture": fixture, "plan": plan, "lineup": lineups.get(identifier)}
        leagues.append({**{key: league.get(key) for key in ("code", "name", "backtest", "track_record")},
                        "table": league["code"] in rows,
                        "leaders": [{key: row.get(key) for key in ("position", "team", "points", "page")}
                                    for row in rows.get(league["code"], [])[:LEADERS]],
                        "fixtures": entries})
    return {"generated_at": predictions["generated_at"], "leagues": leagues}, matches


def write_folder(folder, files):
    """Writes {file name: content}, and removes what an earlier run left there."""
    folder.mkdir(exist_ok=True)
    for name, content in files.items():
        write_atomically(folder / name, to_json(with_full_names(content)))
    for old in folder.glob("*.json"):
        if old.name not in files:
            old.unlink()


def write(folder, home, matches):
    (folder / "matches").mkdir(exist_ok=True)
    template = (SITE / "match.html").read_text(encoding="utf-8")
    pages = {f"{Path(name).stem}.html" for name in matches}
    for name, content in matches.items():
        content = with_full_names(content)
        write_atomically(folder / "matches" / name, to_json(content))
        write_atomically(folder.parent / f"{Path(name).stem}.html", match_page(template, content, Path(name).stem))
    write_atomically(folder / "home.json", to_json(with_full_names(home)))  # after the pages it links to
    for old in (folder / "matches").glob("*.json"):
        if old.name not in matches:
            old.unlink()  # a match that has been played
    for old in folder.parent.glob("*_*_*.html"):
        if old.name not in pages:
            old.unlink()


def with_full_names(content):
    """The same data with every club name written out, inside sentences too. Ids stay as they are."""
    if isinstance(content, dict):
        return {key: value if key == "id" else with_full_names(value) for key, value in content.items()}
    if isinstance(content, list):
        return [with_full_names(value) for value in content]
    if isinstance(content, str):
        return SHORT_NAME.sub(lambda match: FULL_NAMES.get(match[0], match[0]), content)
    return content


def match_page(template, match, identifier):
    """match.html with this match's title and description for search and shared links."""
    fixture = match["fixture"]
    plan = match["plan"] or {}
    tail = plan.get("question") or "chances, form and lineups"
    title = f"{fixture['home']} v {fixture['away']}: {tail}"
    teaser = plan.get("teaser") or "The chances, both line-ups and the last ten matches."
    page = template.replace('<html lang="en">', f'<html lang="en" data-match="{html.escape(identifier)}">')
    page = re.sub(r"<title>.*?</title>", lambda _: f"<title>{html.escape(title)} · Arbiter</title>", page)
    for name, value in (("name=\"description\"", teaser), ("property=\"og:title\"", title), ("property=\"og:description\"", teaser)):
        page = re.sub(rf'(<meta {name} content=)"[^"]*"', lambda found: f'{found[1]}"{html.escape(value)}"', page)
    return page


def season_pages(folder, forecasts):
    """(tables.json, {team id: page}, {file name: past match}). An odd file costs these pages, never the matches."""
    try:
        tables_made, tables = read_list(folder, "standings", "leagues")
        (schedule_made, schedule), (_, history) = read_list(folder, "schedule", "matches"), read_list(folder, "history", "matches")
        teams = {name: {"generated_at": schedule_made, **team}
                 for name, team in pack_teams(schedule, history, tables, forecasts).items()}
        for row in (row for league in tables for row in league["rows"]):
            row["page"] = {"id": team_id(row["team"])} if team_id(row["team"]) in teams else None
        past = {file_name(match["id"]): {**match, "competition": LEAGUE_NAMES[match["league"]], "team_pages": pages_of(match, teams)}
                for match in history if match["league"] in LEAGUE_NAMES}
        return {"generated_at": tables_made, "leagues": tables}, teams, past
    except (AttributeError, IndexError, KeyError, TypeError, ValueError) as error:
        print(f"warning: no tables and team pages: {type(error).__name__}: {error}", file=sys.stderr)
        return {"generated_at": None, "leagues": []}, {}, {}


def to_json(content):
    return json.dumps(content, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, default=DEFAULT_OUT.parent)
    folder = parser.parse_args(argv).data
    try:
        predictions = json.loads((folder / "predictions.json").read_text(encoding="utf-8"))
        forecasts = {Path(file_name(match_id(league["code"], fixture))).stem
                     for league in predictions["leagues"] for fixture in league["fixtures"]}
        tables, teams, past = season_pages(folder, forecasts)
        home, matches = pack(predictions, read_extra(folder, "gameplans"), read_extra(folder, "lineups"), tables["leagues"])
        for content in matches.values():
            content["team_pages"] = pages_of(content["fixture"], teams)
        write_folder(folder / "teams", {f"{name}.json": team for name, team in teams.items()})
        write_folder(folder / "past", past)
        write_atomically(folder / "tables.json", to_json(with_full_names(tables)))
        write(folder, home, matches)
    except (OSError, ValueError, KeyError) as error:
        print(f"error: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    print(f"Wrote home.json, {len(matches)} match files and {len(teams)} team files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
