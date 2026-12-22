"""Builds the website's data file: predictions and backtest for each league.

    python3 -m footy.build [--out FILE] [--today YYYY-MM-DD] [--days 14]
"""
import argparse
import json
import os
import sys
import warnings
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

import data
from footy.backtest import run_backtest
from footy.model import expected_goals, fit_model, likeliest_score, outcome_probabilities, score_grid

DEFAULT_OUT = Path(__file__).resolve().parent.parent / "site" / "data" / "predictions.json"
CURRENT_SEASON = data.SEASONS[-1]


class SourceError(Exception):
    """A results or fixtures source could not be read."""


def read_results(code, today):
    """Load results and keep those from before today, or raise SourceError."""
    try:
        matches = data.load_matches(code, data.SEASONS)
        # A web page or broken file can sometimes parse as a table, so check it.
        for season in data.SEASONS:
            if not (matches["season"] == season).any():
                raise ValueError(f"no results for season {season}")
        if not matches["result"].isin(["H", "D", "A"]).all():
            raise ValueError("a result is not H, D or A")
        for column in ["home_goals", "away_goals"]:
            matches[column] = pd.to_numeric(matches[column])
        matches = matches[matches["date"] < today]
        if matches.empty:
            raise ValueError(f"no results before {today:%Y-%m-%d}")
    except Exception as error:  # networks and parsers fail in many ways
        raise SourceError(f"could not read {code} results: {describe(error)}") from error
    return matches


def read_fixtures(code, today, days):
    """Load fixtures with today <= date < today + days, or raise SourceError."""
    from footy.fixtures import load_fixtures
    try:
        fixtures = load_fixtures(code, CURRENT_SEASON)
        dates = fixtures["date"].dt.normalize()
        in_window = (dates >= today) & (dates < today + pd.Timedelta(days=days))
        return fixtures[in_window].sort_values(["date", "time"])
    except Exception as error:
        raise SourceError(f"could not read {code} fixtures: {describe(error)}") from error


def describe(error):
    """An error message squeezed onto one line of reasonable length."""
    return " ".join(f"{type(error).__name__}: {error}".split())[:200]


def predict_fixture(model, fixture):
    grid = score_grid(model, fixture.home, fixture.away)
    home, draw, away = (round(float(p), 4) for p in outcome_probabilities(grid))
    home_goals, away_goals = expected_goals(grid)
    x, y, prob = likeliest_score(grid)
    return {
        "date": f"{fixture.date:%Y-%m-%d}",
        "time": None if pd.isna(fixture.time) else fixture.time,
        "home": fixture.home,
        "away": fixture.away,
        "probs": {"home": home, "draw": draw, "away": away},
        "expected_goals": {"home": round(home_goals, 2), "away": round(away_goals, 2)},
        "likely_score": {"home": x, "away": y, "prob": round(prob, 4)},
    }


def build_league(code, matches, fixtures, today):
    this_season = matches[matches["season"] == CURRENT_SEASON]
    # Each pairing is played once at each ground, so (home, away) identifies a
    # match. If we already have its result, the fixture list is out of date.
    played = set(zip(this_season["home"], this_season["away"]))
    model = fit_model(matches, today, CURRENT_SEASON)
    return {
        "code": code,
        "name": data.LEAGUES[code],
        "trained_through": f"{matches['date'].max():%Y-%m-%d}",
        "fixtures": [predict_fixture(model, f) for f in fixtures.itertuples()
                     if (f.home, f.away) not in played],
        "backtest": run_backtest(matches),
    }


def build(today, days):
    # Read every source before the slow part, so a bad one fails straight away.
    sources = {code: (read_results(code, today), read_fixtures(code, today, days))
               for code in data.LEAGUES}
    return {
        "generated_at": f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}",
        "leagues": [build_league(code, matches, fixtures, today)
                    for code, (matches, fixtures) in sources.items()],
    }


def write_atomically(path, content):
    """Write next to the target, then swap it in as a single step.

    The website therefore sees the whole old file or the whole new one, never
    half of one, even if we crash in the middle.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        temporary.write_text(content, encoding="utf-8")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def parse_date(text):
    return pd.Timestamp(datetime.strptime(text, "%Y-%m-%d"))


def parse_days(text):
    days = int(text)
    if days < 0:
        raise argparse.ArgumentTypeError("must be 0 or more")
    return days


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build the football predictions file.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--today", type=parse_date, metavar="YYYY-MM-DD",
                        default=pd.Timestamp(datetime.now(timezone.utc).date()),
                        help="use only results before this date (default: today, UTC)")
    parser.add_argument("--days", type=parse_days, default=14, help="how many days of fixtures to list")
    args = parser.parse_args(argv)

    try:
        with warnings.catch_warnings():
            # pandas warns about odd input files; we check the contents ourselves.
            warnings.simplefilter("ignore")
            result = build(args.today, args.days)
        # allow_nan=False: NaN is not valid JSON and would break the website.
        write_atomically(args.out, json.dumps(result, indent=2, allow_nan=False) + "\n")
    except (SourceError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
