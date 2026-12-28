"""Splits the site's data so that each page downloads only what it shows.

    python3 -m footy.pack [--data site/data]

Run it last. From predictions.json, gameplans.json, lineups.json and
standings.json it writes

    home.json              one short entry per match, for the front page
    tables.json            the league tables
    matches/<file>.json    everything about one match, for its own page
    ../<file>.html         that page: match.html with the match's own title, so
                           that a shared link says which match it is

Game plans, lineups and tables are extras: without them the pages say what is missing.
"""
import argparse
import html
import json
import re
import sys
from pathlib import Path

from footy.build import DEFAULT_OUT, ROOT, write_atomically
from footy.preview import match_id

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
# Longest first, and only whole words, so "Celta" never matches inside another name.
SHORT_NAME = re.compile(r"(?<!\w)(" + "|".join(sorted(map(re.escape, FULL_NAMES), key=len, reverse=True)) + r")(?!\w)")

SITE = ROOT / "site"
HOME_FIELDS = ("date", "time", "home", "away", "probs")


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


def read_tables(folder):
    """standings.json, or no tables if it is unusable."""
    try:
        content = json.loads((folder / "standings.json").read_text(encoding="utf-8"))
        return {"generated_at": content["generated_at"], "leagues": content["leagues"]}
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"warning: no league tables: {type(error).__name__}", file=sys.stderr)
        return {"generated_at": None, "leagues": []}


def home_entry(identifier, fixture, plan):
    entry = {"id": identifier, **{field: fixture[field] for field in HOME_FIELDS}}
    if plan:
        entry["question"] = plan["question"]
        entry["headline"] = plan["headline"]
    return entry


def pack(predictions, plans, lineups, tables):
    """(home.json, {file name: one match}) as plain data."""
    leagues, matches = [], {}
    with_table = {league["code"] for league in tables["leagues"]}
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
                        "table": league["code"] in with_table, "fixtures": entries})
    return {"generated_at": predictions["generated_at"], "leagues": leagues}, matches


def write(folder, home, matches, tables):
    (folder / "matches").mkdir(exist_ok=True)
    template = (SITE / "match.html").read_text(encoding="utf-8")
    pages = {f"{Path(name).stem}.html" for name in matches}
    for name, content in matches.items():
        content = with_full_names(content)
        write_atomically(folder / "matches" / name, to_json(content))
        write_atomically(folder.parent / f"{Path(name).stem}.html", match_page(template, content, Path(name).stem))
    write_atomically(folder / "tables.json", to_json(with_full_names(tables)))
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
        return SHORT_NAME.sub(lambda match: FULL_NAMES[match[0]], content)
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


def to_json(content):
    return json.dumps(content, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, default=DEFAULT_OUT.parent)
    folder = parser.parse_args(argv).data
    try:
        predictions = json.loads((folder / "predictions.json").read_text(encoding="utf-8"))
        tables = read_tables(folder)
        home, matches = pack(predictions, read_extra(folder, "gameplans"), read_extra(folder, "lineups"), tables)
        write(folder, home, matches, tables)
    except (OSError, ValueError, KeyError) as error:
        print(f"error: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    print(f"Wrote home.json and {len(matches)} match files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
