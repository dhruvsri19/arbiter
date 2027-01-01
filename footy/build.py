"""Builds the website's data file: predictions and backtest for each league.

    python3 -m footy.build [--out FILE] [--today YYYY-MM-DD] [--days 14]
                           [--record] [--ledger FILE]
"""
import argparse
import json
import os
import sys
import warnings
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

import data
from check_api_football import find_key
from footy import europe
from footy.backtest import run_backtest
from footy.form import head_to_head, recent_form
from footy.ledger import LedgerError, append_ledger, ledger_key, read_ledger, track_record
from footy.model import (adjust_for_form, at_neutral_ground, expected_goals, fit_model,
                         form_history, likeliest_score, outcome_probabilities, score_grid, top_scores)

ROOT = Path(__file__).resolve().parent.parent
SCORE_MAP_SIZE = 6
NEXT_MATCHES = 2  # every team has at least this many full match pages, however far away they are
DEFAULT_OUT = ROOT / "site" / "data" / "predictions.json"
DEFAULT_LEDGER = ROOT / "ledger" / "predictions.csv"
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


def read_fixtures(code, today):
    """Load the fixtures from today to the end of the season, or raise SourceError."""
    from footy.fixtures import load_fixtures
    try:
        fixtures = load_fixtures(code, CURRENT_SEASON)
        return fixtures[fixtures["date"].dt.normalize() >= today].sort_values(["date", "time"])
    except Exception as error:
        raise SourceError(f"could not read {code} fixtures: {describe(error)}") from error


def to_show(fixtures, today, days):
    """Which fixtures (in order) get a forecast: those of the next days, and at least the next two of every team."""
    soon = fixtures["date"].dt.normalize() < today + pd.Timedelta(days=days)
    listed, next_ones = Counter(), []
    for fixture in fixtures.itertuples():
        next_ones.append(min(listed[fixture.home], listed[fixture.away]) < NEXT_MATCHES)
        listed.update([fixture.home, fixture.away])
    return fixtures[soon | pd.Series(next_ones, index=fixtures.index, dtype=bool)]


def describe(error):
    """An error message squeezed onto one line of reasonable length."""
    return " ".join(f"{type(error).__name__}: {error}".split())[:200]


def predict_fixture(model, fixture, history, as_of):
    if getattr(fixture, "neutral", False):
        model = at_neutral_ground(model)
    averages, form_effect = adjust_for_form(model, history, fixture.home, fixture.away, as_of)
    grid = score_grid(model, fixture.home, fixture.away, averages)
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
        "top_scores": [{"home": x, "away": y, "prob": round(prob, 4)} for x, y, prob in top_scores(grid)],
        # The chance of every score up to 5-5: score_map[home goals][away goals].
        "score_map": [[round(float(p), 4) for p in row[:SCORE_MAP_SIZE]] for row in grid[:SCORE_MAP_SIZE]],
        "uses_shots": bool(model.shots),  # recent shots on target were part of this forecast
        "form_effect": {side: {name: round(value, 2) if isinstance(value, float) else value for name, value in numbers.items()}
                        for side, numbers in form_effect.items()},
    }


def _ledger_row(code, recorded_at, prediction, season):
    return {
        "recorded_at": recorded_at,
        "league": code,
        "season": season,
        "date": prediction["date"],
        "home": prediction["home"],
        "away": prediction["away"],
        "p_home": prediction["probs"]["home"],
        "p_draw": prediction["probs"]["draw"],
        "p_away": prediction["probs"]["away"],
        "xg_home": prediction["expected_goals"]["home"],
        "xg_away": prediction["expected_goals"]["away"],
        "score_home": prediction["likely_score"]["home"],
        "score_away": prediction["likely_score"]["away"],
    }


def build_league(code, matches, fixtures, today, days=14, existing_ledger=(), record=False, recorded_at=None,
                 european=None):
    """One competition's part of the data file, and any new rows for the ledger.

    european is None for a league. For the Champions League it holds what differs:
    model, backtest, name, form_matches (all competitions) and extras(fixture).
    """
    # Each pairing is played once a season at each ground, so this identifies a
    # match. If we already have its result, the fixture list is out of date.
    # (europe.py gives knockout rounds a season label of their own.)
    played = set(zip(matches["season"], matches["home"], matches["away"]))
    fixtures = fixtures if "season" in fixtures else fixtures.assign(season=CURRENT_SEASON)
    model = european["model"] if european else fit_model(matches, today, CURRENT_SEASON)
    form_matches = european["form_matches"] if european else matches
    history = form_history(form_matches)

    dates = fixtures["date"].dt.normalize()
    unplayed = pd.Series([(f.season, f.home, f.away) not in played for f in fixtures.itertuples()],
                         index=fixtures.index, dtype=bool)  # also right when nothing is left to play
    display_fixtures = to_show(fixtures[unplayed], today, days)

    predictions_by_match = {}
    fixture_entries = []
    for fixture in display_fixtures.itertuples():
        prediction = predict_fixture(model, fixture, history, today)
        predictions_by_match[(prediction["date"], fixture.home, fixture.away)] = prediction
        fixture_entries.append({
            **prediction,
            **(european["extras"](fixture) if european else {}),
            "form": {
                "home": recent_form(form_matches, fixture.home),
                "away": recent_form(form_matches, fixture.away),
            },
            "head_to_head": head_to_head(form_matches, fixture.home, fixture.away),
        })

    new_rows = []
    if record:
        # Record only before match day (1 to 3 days ahead), regardless of --days.
        record_start = today + pd.Timedelta(days=1)
        record_end = today + pd.Timedelta(days=3)
        record_fixtures = fixtures[(dates >= record_start) & (dates <= record_end)]
        seen_keys = {ledger_key(row) for row in existing_ledger}
        stamp = recorded_at or f"{today:%Y-%m-%d}T00:00:00Z"
        for fixture in record_fixtures.itertuples():
            if (fixture.season, fixture.home, fixture.away) in played:
                continue
            key = (code, fixture.season, fixture.home, fixture.away)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            date_str = f"{fixture.date:%Y-%m-%d}"
            prediction = predictions_by_match.get((date_str, fixture.home, fixture.away))
            if prediction is None:
                prediction = predict_fixture(model, fixture, history, today)
            new_rows.append(_ledger_row(code, stamp, prediction, fixture.season))

    scored_ledger = [*existing_ledger, *new_rows] if new_rows else existing_ledger
    league_data = {
        "code": code,
        "name": european["name"] if european else data.LEAGUES[code],
        "trained_through": f"{form_matches['date'].max():%Y-%m-%d}",
        "fixtures": fixture_entries,
        "backtest": european["backtest"] if european else run_backtest(matches),
        "track_record": track_record(scored_ledger, matches, code),
    }
    return league_data, new_rows


def build_champions_league(today, days, **options):
    """The Champions League part, or None. It is an extra: if a source fails, the
    leagues are still published."""
    key = find_key("FOOTBALL_DATA_KEY")
    if not key or os.environ.get("FOOTY_RESULTS_URL"):  # no key, or working offline
        return None
    try:
        matches, fixtures, details = europe.prepare(key, today)
        # Match weeks are far apart, so look further ahead than in the leagues.
        return build_league(europe.CL, matches, fixtures, today, days=max(days, europe.DAYS_AHEAD),
                            european=details, **options)
    except Exception as error:  # networks and parsers fail in many ways
        print(f"warning: no Champions League predictions: {describe(error)}", file=sys.stderr)
        return None


def _build_all(today, days, record=False, ledger_path=DEFAULT_LEDGER, recorded_at=None):
    # Read every source and the ledger before the slow part, so bad inputs fail at once.
    if record and not find_key("FOOTBALL_DATA_KEY") and not os.environ.get("FOOTY_RESULTS_URL"):
        # A recorded forecast can never be changed, so it must not rest on old results.
        raise SourceError("recording needs FOOTBALL_DATA_KEY: without it this season's results can be months old")
    existing_ledger = read_ledger(ledger_path)
    sources = {
        code: (read_results(code, today), read_fixtures(code, today))
        for code in data.LEAGUES
    }
    leagues = []
    all_new_rows = []
    for code, (matches, fixtures) in sources.items():
        league_data, new_rows = build_league(
            code,
            matches,
            fixtures,
            today,
            days=days,
            existing_ledger=existing_ledger,
            record=record,
            recorded_at=recorded_at,
        )
        leagues.append(league_data)
        all_new_rows.extend(new_rows)
    champions_league = build_champions_league(
        today, days, existing_ledger=existing_ledger, record=record, recorded_at=recorded_at)
    if champions_league:
        leagues.append(champions_league[0])
        all_new_rows.extend(champions_league[1])
    payload = {
        "generated_at": f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}",
        "leagues": leagues,
    }
    return payload, all_new_rows


def build(today, days, record=False, ledger_path=DEFAULT_LEDGER, recorded_at=None):
    payload, _ = _build_all(today, days, record=record, ledger_path=ledger_path, recorded_at=recorded_at)
    return payload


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
    parser.add_argument("--today", type=parse_date, metavar="YYYY-MM-DD", default=None,
                        help="use only results before this date (default: today, UTC)")
    parser.add_argument("--days", type=parse_days, default=14, help="how many days of fixtures to list")
    parser.add_argument("--record", action="store_true",
                        help="append upcoming (1-3 days ahead) predictions to the ledger")
    parser.add_argument("--ledger", type=Path, default=DEFAULT_LEDGER, metavar="PATH",
                        help="path to the prediction ledger CSV")
    args = parser.parse_args(argv)

    if args.today is None:
        now = datetime.now(timezone.utc)
        today = pd.Timestamp(now.date())
        recorded_at = f"{now:%Y-%m-%dT%H:%M:%SZ}"
    else:
        today = args.today
        recorded_at = f"{today:%Y-%m-%d}T00:00:00Z"

    try:
        with warnings.catch_warnings():
            # pandas warns about odd input files; we check the contents ourselves.
            warnings.simplefilter("ignore")
            result, new_rows = _build_all(
                today,
                args.days,
                record=args.record,
                ledger_path=args.ledger,
                recorded_at=recorded_at,
            )
        # allow_nan=False: NaN is not valid JSON and would break the website.
        json_text = json.dumps(result, indent=2, allow_nan=False) + "\n"
        if args.record and new_rows:
            append_ledger(args.ledger, new_rows)
        write_atomically(args.out, json_text)
    except (SourceError, LedgerError, OSError) as error:
        message = describe(error) if isinstance(error, OSError) else " ".join(str(error).split())
        print(f"error: {message}", file=sys.stderr)
        return 1
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
