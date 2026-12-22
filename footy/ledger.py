"""Append-only prediction ledger and live track-record scoring.

Forecasts are recorded 1 to 3 days before match day and never altered later.
Existing ledger bytes are preserved untouched so new rows only append at the end.
"""
import csv
import io
import math
import os
import re
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from footy.backtest import metrics

COLUMNS = [
    "recorded_at",
    "league",
    "season",
    "date",
    "home",
    "away",
    "p_home",
    "p_draw",
    "p_away",
    "xg_home",
    "xg_away",
    "score_home",
    "score_away",
]

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_ISO_UTC_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$"
)
_PROB_SUM_TOLERANCE = 0.001


class LedgerError(Exception):
    """The prediction ledger could not be read or failed validation."""


def ledger_key(row: dict) -> tuple[str, str, str, str]:
    """Identify one fixture uniquely across seasons and leagues."""
    return (str(row["league"]), str(row["season"]), str(row["home"]), str(row["away"]))


def _parse_date(value: str, label: str) -> str:
    if not _DATE_RE.fullmatch(value):
        raise ValueError(f"invalid {label} {value!r}")
    datetime.strptime(value, "%Y-%m-%d")
    return value


def _parse_recorded_at(value: str) -> str:
    """Validate an ISO-8601 timestamp with timezone and return its UTC YYYY-MM-DD date."""
    if not _ISO_UTC_RE.fullmatch(value):
        raise ValueError(f"invalid recorded_at {value!r}")
    normalized = f"{value[:-1]}+00:00" if value.endswith("Z") else value
    parsed = datetime.fromisoformat(normalized)
    return parsed.astimezone(timezone.utc).strftime("%Y-%m-%d")


def _parse_prob(value: str, name: str) -> float:
    prob = float(value)
    if not math.isfinite(prob) or not (0.0 <= prob <= 1.0):
        raise ValueError(f"{name} must be in [0, 1], got {value!r}")
    return prob


def _validate_row(raw_row: list[str], line_no: int, seen_keys: set[tuple[str, str, str, str]]) -> dict:
    if len(raw_row) != len(COLUMNS):
        raise LedgerError(
            f"ledger row {line_no}: expected {len(COLUMNS)} columns, got {len(raw_row)}"
        )
    row = dict(zip(COLUMNS, raw_row))
    try:
        _parse_recorded_at(row["recorded_at"])
        _parse_date(row["date"], "date")
        for field in ("league", "season", "home", "away"):
            if not row[field].strip():
                raise ValueError(f"empty {field}")
        p_home = _parse_prob(row["p_home"], "p_home")
        p_draw = _parse_prob(row["p_draw"], "p_draw")
        p_away = _parse_prob(row["p_away"], "p_away")
    except ValueError as error:
        raise LedgerError(f"ledger row {line_no}: {error}") from error

    if abs((p_home + p_draw + p_away) - 1.0) > _PROB_SUM_TOLERANCE:
        raise LedgerError(
            f"ledger row {line_no}: probabilities sum to {p_home + p_draw + p_away:.4f}, expected ~1"
        )

    key = ledger_key(row)
    if key in seen_keys:
        raise LedgerError(f"ledger row {line_no}: duplicate key {key}")
    seen_keys.add(key)

    row["p_home"] = p_home
    row["p_draw"] = p_draw
    row["p_away"] = p_away
    return row


def read_ledger(path: Path) -> list[dict]:
    """Read and validate the ledger CSV. A missing file means an empty ledger."""
    path = Path(path)
    if not path.exists():
        return []
    try:
        text = path.read_text(encoding="utf-8")
        rows = list(csv.reader(io.StringIO(text)))
    except (OSError, UnicodeDecodeError, csv.Error) as error:
        detail = " ".join(f"{type(error).__name__}: {error}".split())[:200]
        raise LedgerError(f"could not read ledger: {detail}") from error

    if not rows or rows[0] != COLUMNS:
        raise LedgerError("ledger has missing or wrong header")

    seen_keys: set[tuple[str, str, str, str]] = set()
    return [
        _validate_row(raw_row, line_no, seen_keys)
        for line_no, raw_row in enumerate(rows[1:], start=2)
    ]


def _serialize_rows(rows: list[dict], include_header: bool) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    if include_header:
        writer.writerow(COLUMNS)
    for row in rows:
        writer.writerow([row[col] for col in COLUMNS])
    return buffer.getvalue().encode("utf-8")


def _write_bytes_atomically(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        temporary.write_bytes(content)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def append_ledger(path: Path, new_rows: list[dict]) -> list[dict]:
    """Append unseen predictions to path, preserving existing bytes unchanged.

    Returns the rows actually added. If nothing is added, the file is not touched.
    """
    path = Path(path)
    existing = read_ledger(path)
    seen_keys = {ledger_key(row) for row in existing}

    to_add = []
    for row in new_rows:
        key = ledger_key(row)
        if key in seen_keys:
            continue  # first prediction wins
        seen_keys.add(key)
        to_add.append(row)

    if not to_add:
        return []

    if path.exists():
        existing_bytes = path.read_bytes()
        if existing_bytes and not existing_bytes.endswith(b"\n"):
            existing_bytes += b"\n"
        payload = existing_bytes + _serialize_rows(to_add, include_header=False)
    else:
        payload = _serialize_rows(to_add, include_header=True)

    _write_bytes_atomically(path, payload)
    return to_add


def _normalize_ledger(ledger) -> list[dict]:
    if isinstance(ledger, pd.DataFrame):
        return ledger.to_dict("records")
    return list(ledger)


def _match_lookup(matches: pd.DataFrame) -> dict[tuple[str, str, str], tuple[str, int, int, str]]:
    if matches.empty:
        return {}
    has_result = "result" in matches.columns
    lookup = {}
    for row in matches.itertuples():
        home_goals = int(row.home_goals)
        away_goals = int(row.away_goals)
        result = row.result if has_result else (
            "H" if home_goals > away_goals else ("D" if home_goals == away_goals else "A")
        )
        lookup[(str(row.season), row.home, row.away)] = (
            f"{pd.Timestamp(row.date):%Y-%m-%d}",
            home_goals,
            away_goals,
            str(result),
        )
    return lookup


def track_record(ledger, matches: pd.DataFrame, league: str) -> dict:
    """Score recorded predictions for one league against known match results."""
    rows = [row for row in _normalize_ledger(ledger) if row["league"] == league]
    if not rows:
        return {
            "recorded": 0,
            "scored": 0,
            "since": None,
            "model": None,
            "recent": [],
        }

    recorded_dates = [
        _parse_recorded_at(str(row["recorded_at"]))
        for row in rows
    ]
    results_by_match = _match_lookup(matches)

    scored_entries = []
    probs_list = []
    outcomes = []
    for idx, (row, rec_date) in enumerate(zip(rows, recorded_dates)):
        match = results_by_match.get((str(row["season"]), row["home"], row["away"]))
        if match is None:
            continue
        res_date, home_goals, away_goals, result = match
        # Score only if the match was actually played strictly after recording day.
        if res_date <= rec_date:
            continue

        p_home = float(row["p_home"])
        p_draw = float(row["p_draw"])
        p_away = float(row["p_away"])
        probs_list.append([p_home, p_draw, p_away])
        outcomes.append(result)
        scored_entries.append((
            (res_date, idx),
            {
                "date": res_date,
                "home": row["home"],
                "away": row["away"],
                "probs": {"home": p_home, "draw": p_draw, "away": p_away},
                "home_goals": home_goals,
                "away_goals": away_goals,
                "result": result,
            },
        ))

    if scored_entries:
        raw_metrics = metrics(np.array(probs_list, dtype=float), outcomes)
        model_scores = {name: round(value, 4) for name, value in raw_metrics.items()}
        scored_entries.sort(key=lambda item: item[0], reverse=True)
        recent = [entry for _, entry in scored_entries[:10]]
    else:
        model_scores = None
        recent = []

    return {
        "recorded": len(rows),
        "scored": len(scored_entries),
        "since": min(recorded_dates),
        "model": model_scores,
        "recent": recent,
    }
