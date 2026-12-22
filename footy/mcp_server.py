"""Read-only MCP server exposing Matchday Model JSON data to AI assistants.

Connect this server to Claude Code from the project folder:
    claude mcp add matchday -- python3 -m footy.mcp_server

Set MATCHDAY_DATA_DIR to override the default data directory (site/data).
"""

from __future__ import annotations

import json
import os
import sys
import unicodedata
from pathlib import Path
from typing import Any

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "site" / "data"


def _data_dir() -> Path:
    override = os.environ.get("MATCHDAY_DATA_DIR")
    return Path(override) if override else DEFAULT_DATA_DIR


def _normalize(text: str) -> str:
    """Fold case, accents, and extra whitespace for forgiving team/league matching."""
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(stripped.casefold().split())


def _read_json(filename: str, build_command: str) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    path = _data_dir() / filename
    if not path.is_file():
        return None, {
            "error": f"Data file not found: {path}. Run `{build_command}` to generate it."
        }
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, {
            "error": f"Could not read {path}: {exc}. Run `{build_command}` to rebuild it."
        }
    if not isinstance(payload, dict):
        return None, {
            "error": f"Unexpected JSON format in {path}. Run `{build_command}` to rebuild it."
        }
    return payload, None


def _upcoming_teams(leagues: list[dict[str, Any]]) -> list[str]:
    names: set[str] = set()
    for league in leagues:
        for fixture in league.get("fixtures") or []:
            if fixture.get("home"):
                names.add(fixture["home"])
            if fixture.get("away"):
                names.add(fixture["away"])
    return sorted(names)


def get_match_preview(home: str, away: str) -> dict[str, Any]:
    """Return the forecast, recent form, and head-to-head for an upcoming fixture.

    Team names match without regard to case or accents.
    """
    data, error = _read_json("predictions.json", "python3 -m footy.build")
    if error is not None:
        return error

    home_key = _normalize(home)
    away_key = _normalize(away)
    leagues = data.get("leagues") or []

    for league in leagues:
        for fixture in league.get("fixtures") or []:
            if (
                _normalize(fixture.get("home", "")) == home_key
                and _normalize(fixture.get("away", "")) == away_key
            ):
                return {
                    "league": league.get("name"),
                    "league_code": league.get("code"),
                    "trained_through": league.get("trained_through"),
                    "generated_at": data.get("generated_at"),
                    **fixture,
                }

    available_teams = _upcoming_teams(leagues)
    team_keys = {_normalize(name) for name in available_teams}
    if home_key in team_keys and away_key in team_keys:
        available_fixtures = [
            f"{f['home']} vs {f['away']}"
            for league in leagues
            for f in (league.get("fixtures") or [])
        ]
        return {
            "error": f"No upcoming fixture found for '{home}' vs '{away}'.",
            "available": available_fixtures,
        }

    return {
        "error": f"Could not find upcoming fixture '{home}' vs '{away}'.",
        "available": available_teams,
    }


def get_team_form(team: str) -> dict[str, Any]:
    """Return recent form matches for a team from any upcoming fixture.

    Team names match without regard to case or accents.
    """
    data, error = _read_json("predictions.json", "python3 -m footy.build")
    if error is not None:
        return error

    target = _normalize(team)
    leagues = data.get("leagues") or []

    for league in leagues:
        for fixture in league.get("fixtures") or []:
            if _normalize(fixture.get("home", "")) == target:
                side = "home"
                matched = fixture["home"]
            elif _normalize(fixture.get("away", "")) == target:
                side = "away"
                matched = fixture["away"]
            else:
                continue

            form_data = fixture.get("form")
            team_form = form_data.get(side, []) if isinstance(form_data, dict) else []
            return {
                "team": matched,
                "league": league.get("name"),
                "league_code": league.get("code"),
                "upcoming_fixture": {
                    "date": fixture.get("date"),
                    "time": fixture.get("time"),
                    "home": fixture.get("home"),
                    "away": fixture.get("away"),
                    "side": side,
                },
                "form": team_form,
            }

    return {
        "error": f"No upcoming fixture found for team '{team}'.",
        "available": _upcoming_teams(leagues),
    }


def get_accuracy(league: str) -> dict[str, Any]:
    """Return backtest and live track record accuracy metrics for a league.

    Matches league name or code (e.g. 'Premier League' or 'E0') without case or accents.
    """
    data, error = _read_json("predictions.json", "python3 -m footy.build")
    if error is not None:
        return error

    target = _normalize(league)
    leagues = data.get("leagues") or []

    for item in leagues:
        if (
            _normalize(item.get("code", "")) == target
            or _normalize(item.get("name", "")) == target
        ):
            return {
                "league": item.get("name"),
                "league_code": item.get("code"),
                "trained_through": item.get("trained_through"),
                "backtest": item.get("backtest"),
                "track_record": item.get("track_record"),
            }

    return {
        "error": f"Unknown league '{league}'.",
        "available": [item["name"] for item in leagues if item.get("name")],
    }


def get_example_report(section: str | None = None) -> dict[str, Any]:
    """Return the historical example match report, or a single top-level section."""
    data, error = _read_json("report.json", "python3 -m footy.report")
    if error is not None:
        return error

    if section is None:
        return data

    if section in data:
        return {section: data[section]}

    target = _normalize(section)
    for key in data:
        if _normalize(key) == target:
            return {key: data[key]}

    return {
        "error": f"Unknown report section '{section}'.",
        "available": list(data.keys()),
    }


def main() -> None:
    """Start the Matchday Model MCP server over stdio."""
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError:
        print("Missing mcp package. Run: python3 -m pip install -r requirements-mcp.txt",
              file=sys.stderr)
        sys.exit(1)

    server = FastMCP("matchday")
    server.tool()(get_match_preview)
    server.tool()(get_team_form)
    server.tool()(get_accuracy)
    server.tool()(get_example_report)
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
