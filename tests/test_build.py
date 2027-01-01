import json
import subprocess
import sys
import types
from pathlib import Path

import pandas as pd
import pytest

import data
from footy import build
from footy.ledger import read_ledger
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
    monkeypatch.setenv("FOOTY_RESULTS_URL", str(tmp_path / "{season}_{league}.csv"))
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
    assert league["track_record"].keys() == sample_league["track_record"].keys()
    for fixture, sample_fixture in zip(league["fixtures"], sample_league["fixtures"], strict=True):
        assert fixture.keys() == sample_fixture.keys() | {"top_scores", "form_effect", "score_map", "uses_shots"}
        assert sum(fixture["probs"].values()) == pytest.approx(1, abs=2e-4)
        assert all(round(p, 4) == p for p in fixture["probs"].values())
        assert len(fixture["top_scores"]) == 3
        assert [s.keys() for s in fixture["top_scores"]] == [{"home", "away", "prob"}] * 3
        assert [s["prob"] for s in fixture["top_scores"]] == sorted(
            (s["prob"] for s in fixture["top_scores"]), reverse=True
        )
        outcome = max(("home", "draw", "away"), key=lambda k: fixture["probs"][k])
        score = fixture["likely_score"]
        implied = "home" if score["home"] > score["away"] else "draw" if score["home"] == score["away"] else "away"
        assert implied == outcome
        effect = fixture["form_effect"]
        assert effect.keys() == {"home", "away", "without"}
        for side in ("home", "away"):
            assert effect[side].keys() == {"since", 
                "matches", "goals_for", "expected_for", "goals_against", "expected_against"
            }
            assert type(effect[side]["matches"]) is int
            assert type(effect[side]["goals_for"]) is int
            assert type(effect[side]["goals_against"]) is int
        assert effect["without"].keys() == {"home", "away"}
    assert league["fixtures"][0]["form_effect"]["home"]["matches"] == 10
    assert league["fixtures"][0]["form_effect"]["away"] == {
        "since": None, "matches": 0, "goals_for": 0, "expected_for": 0.0, "goals_against": 0, "expected_against": 0.0
    }
    assert league["fixtures"][1]["time"] is None
    assert league["fixtures"][0]["form"]["home"]
    assert league["fixtures"][0]["form"]["away"] == []
    assert league["fixtures"][0]["head_to_head"] == []


def test_fixture_window_order_and_played_pairings(results, fixtures):
    played = data.load_matches("E0", ["2627"]).iloc[0]
    assert played.date < pd.Timestamp(TODAY)
    fixtures.rows = [
        ("2026-09-14", "20:00", "New", "last day"),
        ("2026-09-15", "15:00", "New", "last day"),
        ("2026-09-20", "15:00", "New", "last day"),
        ("2026-10-20", "15:00", "Far", "away"),
        ("2026-09-01", "20:00", "New", "today late"),
        ("2026-09-01", "12:30", "New", "today early"),
        ("2026-08-31", "15:00", "New", "yesterday"),
        ("2026-09-02", "15:00", played.home, played.away),
        ("2026-09-03", "15:00", played.away + "x", played.home),
    ]
    _, output = run(results)
    assert [f["away"] for f in output["leagues"][0]["fixtures"]] == [
        "today early", "today late", played.home, "last day",
        "last day",  # after the window, but only the second match of "last day"
        "away"]      # weeks after it, but the first one of both teams


def test_a_competition_with_nothing_left_to_play_is_still_built(results, fixtures):
    fixtures.rows = []
    code, output = run(results, "--record")
    assert code == 0 and [league["fixtures"] for league in output["leagues"]] == [[], []]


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


def test_no_record_never_writes_ledger(results, fixtures):
    ledger_path = results / "ledger" / "predictions.csv"
    code, output = run(results, "--ledger", str(ledger_path))
    assert code == 0
    assert not ledger_path.exists()
    assert output["leagues"][0]["track_record"]["recorded"] == 0


def test_record_window_edges_even_with_smaller_days_and_idempotency(results, fixtures):
    ledger_path = results / "ledger" / "predictions.csv"
    # Use newcomer away teams so none of these pairings were already played in 2627.
    fixtures.rows = [
        ("2026-09-01", "12:00", "A", "N0"),  # today: excluded from ledger
        ("2026-09-01", "15:00", "A", "N0"),
        ("2026-09-02", "15:00", "A", "N1"),  # +1 day: recorded
        ("2026-09-03", "15:00", "B", "N2"),  # +2 days: recorded
        ("2026-09-04", "15:00", "C", "N3"),  # +3 days: recorded
        ("2026-09-05", "15:00", "D", "N4"),  # +4 days: excluded from ledger
    ]
    code, output = run(results, "--days", "1", "--record", "--ledger", str(ledger_path))
    assert code == 0
    # The ledger records +1..+3 whatever is shown.
    assert [f["away"] for f in output["leagues"][0]["fixtures"]] == ["N0", "N0", "N1", "N2", "N3", "N4"]
    assert output["leagues"][0]["track_record"]["recorded"] == 3
    assert output["leagues"][0]["track_record"]["since"] == TODAY

    rows = read_ledger(ledger_path)
    # 3 fixtures recorded per league (E0 and SP1 use the same fake fixtures)
    assert len(rows) == 6
    e0_aways = [r["away"] for r in rows if r["league"] == "E0"]
    assert e0_aways == ["N1", "N2", "N3"]
    assert all(r["recorded_at"] == f"{TODAY}T00:00:00Z" for r in rows)

    first_bytes = ledger_path.read_bytes()
    code_again, _ = run(results, "--days", "1", "--record", "--ledger", str(ledger_path))
    assert code_again == 0
    assert ledger_path.read_bytes() == first_bytes


@pytest.mark.parametrize("record_flag", [False, True])
def test_damaged_ledger_fails_cleanly_and_leaves_both_files_untouched(
    results, fixtures, capfd, record_flag
):
    out = results / "predictions.json"
    out.write_text("old-json")
    ledger_path = results / "predictions.csv"
    ledger_path.write_text("corrupt,csv\n1,2\n")

    argv = ["--out", str(out), "--today", TODAY, "--ledger", str(ledger_path)]
    if record_flag:
        argv.append("--record")
    assert build.main(argv) != 0

    stderr = capfd.readouterr().err
    assert len(stderr.splitlines()) == 1 and "Traceback" not in stderr
    assert out.read_text() == "old-json"
    assert ledger_path.read_text() == "corrupt,csv\n1,2\n"
    assert not list(results.glob("*.tmp"))


def test_predict_fixture_and_ledger_use_result_consistent_likely_score():
    from footy.model import Model

    balanced = Model({}, {}, base=0.1, home_advantage=0.2, rho=-0.1, unseen=0.0)
    fixture = types.SimpleNamespace(date=pd.Timestamp("2026-09-05"), time="15:00", home="A", away="B")
    prediction = build.predict_fixture(balanced, fixture, {}, pd.Timestamp(TODAY))

    assert prediction["probs"]["home"] > prediction["probs"]["draw"]
    assert prediction["probs"]["home"] > prediction["probs"]["away"]
    assert prediction["likely_score"]["home"] > prediction["likely_score"]["away"]
    assert prediction["top_scores"][0]["home"] == prediction["top_scores"][0]["away"] == 1
    assert prediction["top_scores"][0]["prob"] > prediction["likely_score"]["prob"]
    assert [s["prob"] for s in prediction["top_scores"]] == sorted(
        (s["prob"] for s in prediction["top_scores"]), reverse=True
    )

    row = build._ledger_row("E0", f"{TODAY}T00:00:00Z", prediction, "2627")
    assert (row["score_home"], row["score_away"]) == (
        prediction["likely_score"]["home"],
        prediction["likely_score"]["away"],
    )


def test_a_forecast_says_whether_it_learned_from_shots(results, fixtures):
    assert not run(results)[1]["leagues"][0]["fixtures"][0]["uses_shots"]  # these files have none
    for path in results.glob("*.csv"):
        pd.read_csv(path).assign(HST=5, AST=4).to_csv(path, index=False)
    assert run(results)[1]["leagues"][0]["fixtures"][0]["uses_shots"]


def test_shots_are_read_for_the_right_side(results):
    for path in results.glob("*.csv"):
        pd.read_csv(path).assign(HST=5, AST=4).to_csv(path, index=False)
    matches = data.load_matches("E0")
    assert set(matches["home_on_target"]) == {5} and set(matches["away_on_target"]) == {4}


def test_newcomers_keep_unadjusted_expected_goals_in_form_effect(results, fixtures):
    fixtures.rows = [("2026-09-05", "15:00", "NewHome", "NewAway")]
    code, output = run(results)
    assert code == 0
    fixture = output["leagues"][0]["fixtures"][0]
    effect = fixture["form_effect"]
    assert effect["home"]["matches"] == 0 and effect["away"]["matches"] == 0
    assert fixture["expected_goals"] == effect["without"]
