import numpy as np
import pandas as pd

from footy import build, europe
from footy.model import outcome_probabilities, score_grid


def api_match(stage="LEAGUE_STAGE", status="FINISHED", score=None, home="Arsenal FC", away="Viking FK"):
    return {"homeTeam": {"name": home}, "awayTeam": {"name": away}, "status": status, "stage": stage,
            "utcDate": "2026-09-08T19:00:00Z", "season": {"startDate": "2026-09-08"},
            "score": score or {"fullTime": {"home": 2, "away": 0}}}


def test_shoot_out_goals_are_not_counted():
    penalties = {"fullTime": {"home": 5, "away": 2}, "regularTime": {"home": 1, "away": 0}}
    frame = europe.parse_champions_league([api_match(score=penalties)])
    assert tuple(frame.loc[0, ["home_goals", "away_goals"]]) == (1, 0)


def test_names_times_and_knockout_label():
    frame = europe.parse_champions_league([
        api_match(status="TIMED"), api_match(stage="LAST_16"), api_match(home=None)])
    assert len(frame) == 2  # a tie that is not drawn yet is left out
    assert (frame.loc[0, "home"], frame.loc[0, "away"], frame.loc[0, "time"]) == ("Arsenal", "Viking", "21:00")
    assert np.isnan(frame.loc[0, "home_goals"])
    assert list(frame["season"]) == ["2627", "2627-KO"]


def two_leagues():
    """Two identical leagues; the teams of S beat those of W in Europe."""
    rows = []
    for day in range(40):
        for league in "SW":
            for home, away in ((1, 2), (2, 1), (3, 4), (4, 3)):
                rows.append((day, f"{league}{home}", f"{league}{away}", 1, 1, league))
    for day in range(40, 60):
        rows.append((day, f"S{day % 4 + 1}", f"W{day % 4 + 1}", 3, 0, europe.CL))
        rows.append((day, f"W{day % 4 + 1}", f"S{day % 4 + 1}", 0, 2, europe.CL))
    frame = pd.DataFrame(rows, columns=["date", "home", "away", "home_goals", "away_goals", "competition"])
    frame["date"] = pd.Timestamp("2026-01-01") + pd.to_timedelta(frame["date"], unit="D")
    return frame, {f"{league}{n}": league for league in "SW" for n in range(1, 5)}


def test_european_matches_reveal_the_stronger_league():
    matches, league_of = two_leagues()
    model, strength = europe.fit(matches, league_of, pd.Timestamp("2026-04-01"))
    assert strength["S"] > strength["W"] + 0.2
    home, _, away = outcome_probabilities(score_grid(model, "S1", "W2"))
    assert home > 0.6 > away


def test_later_results_are_never_used():
    matches, league_of = two_leagues()
    _, strength = europe.fit(matches, league_of, pd.Timestamp("2026-02-10"))  # before any European match
    assert abs(strength["S"] - strength["W"]) < 1e-3


def fake_prepare(key, today):
    matches, league_of = two_leagues()
    matches = matches[matches["competition"] == europe.CL].assign(season="2627")
    matches["result"] = [europe.result_of(m) for m in matches.itertuples()]
    model, _ = europe.fit(matches, league_of, today)
    pairs = [("S1", "W1", "2627"), ("S1", "W1", "2627-KO"), ("S2", "W3", "2627")]  # the first is already played
    fixtures = pd.DataFrame(pairs, columns=["home", "away", "season"]).assign(
        date=today + pd.Timedelta(days=2), time="21:00")
    return matches, fixtures, {
        "name": "Champions League", "model": model, "form_matches": matches, "backtest": {},
        "extras": lambda fixture: {"no_domestic_results": ["W3"]} if fixture.away == "W3" else {}}


def test_knockout_rematch_is_predicted_and_recorded(monkeypatch):
    monkeypatch.setattr(build, "find_key", lambda name: "test")
    monkeypatch.setattr(europe, "prepare", fake_prepare)
    league, rows = build.build_champions_league(pd.Timestamp("2026-04-01"), 14, record=True)
    assert [(f["home"], f["away"]) for f in league["fixtures"]] == [("S1", "W1"), ("S2", "W3")]
    assert league["fixtures"][1]["no_domestic_results"] == ["W3"]
    assert [(r["league"], r["season"]) for r in rows] == [("CL", "2627-KO"), ("CL", "2627")]


def test_a_failing_source_leaves_the_leagues_alone(monkeypatch, capsys):
    def fail(key, today):
        raise OSError("offline")

    monkeypatch.setattr(build, "find_key", lambda name: "test")
    monkeypatch.setattr(europe, "prepare", fail)
    assert build.build_champions_league(pd.Timestamp("2026-04-01"), 14) is None
    assert "no Champions League predictions" in capsys.readouterr().err
