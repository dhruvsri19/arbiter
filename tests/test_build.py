import json
import subprocess
import sys
import types
from pathlib import Path

import pandas as pd
import pytest

import data
from footy import build
from tests.test_backtest import make_league

ROOT = Path(__file__).resolve().parent.parent
TODAY = "2026-09-01"
COLUMN = {ours: theirs for theirs, ours in data.COLUMNS.items()}


@pytest.fixture
def results(tmp_path, monkeypatch):
    """Small results files on disk, in football-data.co.uk's format."""
    for code in data.LEAGUES:
        for season, matches in make_league(data.SEASONS).groupby("season"):
            matches = matches.drop(columns="season").rename(columns=COLUMN)
            matches["Date"] = matches["Date"].dt.strftime("%d/%m/%Y")
            matches.to_csv(tmp_path / f"{season}_{code}.csv", index=False)
    monkeypatch.setattr(data, "URL", str(tmp_path / "{season}_{league}.csv"))
    return tmp_path


@pytest.fixture
def fixtures(monkeypatch):
    """Replace footy.fixtures with a fake. Tests edit fake.rows."""
    fake = types.ModuleType("footy.fixtures")
    fake.rows = [("2026-09-05", "15:00", "A", "Newcomer")]

    def load_fixtures(league, season="2627"):
        df = pd.DataFrame(fake.rows, columns=["date", "time", "home", "away"])
        df["date"] = pd.to_datetime(df["date"])
        return df

    fake.load_fixtures = load_fixtures
    monkeypatch.setitem(sys.modules, "footy.fixtures", fake)
    return fake


def run(tmp_path, *extra):
    out = tmp_path / "out" / "predictions.json"
    code = build.main(["--out", str(out), "--today", TODAY, *extra])
    return code, json.loads(out.read_text()) if out.exists() else None


def test_output_follows_the_contract(results, fixtures):
    fixtures.rows.append(("2026-09-06", None, "B", "Newcomer"))
    code, output = run(results)
    sample = json.loads((ROOT / "site/data/sample.json").read_text())
    assert code == 0
    assert output.keys() == sample.keys()
    assert [league["code"] for league in output["leagues"]] == ["E0", "SP1"]

    league, sample_league = output["leagues"][0], sample["leagues"][0]
    assert league.keys() == sample_league.keys()
    assert league["trained_through"] < TODAY
    assert league["backtest"].keys() == sample_league["backtest"].keys()
    assert league["backtest"]["to"] == league["trained_through"]
    for fixture, sample_fixture in zip(league["fixtures"], sample_league["fixtures"], strict=True):
        assert fixture.keys() == sample_fixture.keys()
        assert sum(fixture["probs"].values()) == pytest.approx(1, abs=2e-4)
        assert all(round(p, 4) == p for p in fixture["probs"].values())
    assert league["fixtures"][1]["time"] is None


def test_fixture_window_order_and_played_pairings(results, fixtures):
    played = data.load_matches("E0", ["2627"]).iloc[0]
    assert played.date < pd.Timestamp(TODAY)
    fixtures.rows = [
        ("2026-09-14", "20:00", "New", "last day"),
        ("2026-09-15", "15:00", "New", "too late"),
        ("2026-09-01", "20:00", "New", "today late"),
        ("2026-09-01", "12:30", "New", "today early"),
        ("2026-08-31", "15:00", "New", "yesterday"),
        ("2026-09-02", "15:00", played.home, played.away),
        ("2026-09-03", "15:00", played.away + "x", played.home),
    ]
    _, output = run(results)
    assert [f["away"] for f in output["leagues"][0]["fixtures"]] == [
        "today early", "today late", played.home, "last day"]


def test_results_from_today_on_are_never_used(results, fixtures):
    _, before = run(results)
    path = results / "2627_E0.csv"
    df = pd.read_csv(path)
    future = pd.to_datetime(df["Date"], dayfirst=True) >= TODAY
    assert future.any()
    df.loc[future, ["FTHG", "FTAG", "FTR"]] = [9, 0, "H"]
    df.to_csv(path, index=False)
    _, after = run(results)
    assert after["leagues"] == before["leagues"]


def missing(path):
    path.unlink()


def empty(path):
    path.write_text("")


def header_only(path):
    path.write_text(path.read_text().splitlines()[0] + "\n")


def html(path):
    path.write_text("<!DOCTYPE html>\n<html><body>\n<p>Not, found</p>\n</body></html>\n")


def wrong_columns(path):
    path.write_text("a,b\n1,2\n")


@pytest.mark.parametrize("damage", [missing, empty, header_only, html, wrong_columns])
def test_bad_results_fail_cleanly_and_keep_the_old_file(results, fixtures, capfd, damage):
    damage(results / "2526_SP1.csv")
    check_clean_failure(results, capfd)


@pytest.mark.parametrize("message", ["unknown team: Atlantis", "two\nlines"])
def test_bad_fixtures_fail_cleanly_and_keep_the_old_file(results, fixtures, capfd, message):
    def fail(league, season):
        raise ValueError(message)
    fixtures.load_fixtures = fail
    check_clean_failure(results, capfd)


def check_clean_failure(folder, capfd):
    out = folder / "predictions.json"
    out.write_text("old")
    assert build.main(["--out", str(out), "--today", TODAY]) != 0
    stderr = capfd.readouterr().err
    assert len(stderr.splitlines()) == 1 and "Traceback" not in stderr
    assert out.read_text() == "old"
    assert not list(folder.glob("*.tmp"))


def test_command_line_help_runs():
    done = subprocess.run([sys.executable, "-m", "footy.build", "--help"], cwd=ROOT, capture_output=True)
    assert done.returncode == 0


def test_negative_days_is_rejected(capsys):
    with pytest.raises(SystemExit) as error:
        build.main(["--days", "-1"])
    assert error.value.code != 0
    assert "must be 0 or more" in capsys.readouterr().err
