import json
import re
from pathlib import Path

import pandas as pd
import pytest

import data
from footy import report
from tests.test_tactics import change, event, fixture, goal, player, save, side

ROOT = Path(__file__).resolve().parent.parent
BARCA, REAL, OTHER = 529, 541, 7
TARGET = 1000


def results_table(*args):
    rows = [(date, home, away, x, y) for date in pd.date_range("2025-01-01", periods=12, freq="7D")
            for home, away, x, y in [("Barcelona", "Getafe", 3, 0), ("Real Madrid", "Betis", 2, 1)]]
    rows += [(pd.Timestamp("2025-05-11"), "Barcelona", "Real Madrid", 9, 0)]  # must never be used
    table = pd.DataFrame(rows, columns=["date", "home", "away", "home_goals", "away_goals"])
    return table.assign(season="2425")


@pytest.fixture
def cache(tmp_path, monkeypatch):
    """Twelve matches for each team, one earlier meeting, the target and one later match."""
    monkeypatch.setattr(data, "load_matches", results_table)
    folder = tmp_path / "cache"
    fixtures = []

    def add(number, date, home, away, goals, events):
        fixtures.append(fixture(number, date, goals, home=home, away=away))
        save(folder, number, [side(home), side(away)], events)

    add(1, "2024-10-26", REAL, BARCA, (0, 1), [goal(80, BARCA)])
    for week in range(12):
        date = f"{pd.Timestamp('2025-01-01') + pd.Timedelta(days=7 * week):%Y-%m-%d}"
        # Barcelona fall behind, make a change and win; Real Madrid draw.
        add(100 + week, date, BARCA, OTHER, (2, 1),
            [goal(20, OTHER), change(55, BARCA), goal(70, BARCA), goal(85, BARCA)])
        add(200 + week, date, REAL, OTHER, (1, 1), [goal(20, REAL), change(60, REAL), goal(75, OTHER)])
    add(TARGET, "2025-05-11", BARCA, REAL, (4, 3),
        [goal(m, BARCA) for m in (1, 2, 3, 4)] + [goal(m, REAL) for m in (5, 6, 7)])
    add(1001, "2025-05-18", BARCA, OTHER, (0, 5), [goal(m, OTHER) for m in range(1, 6)])
    write_fixtures(folder, fixtures)
    return folder


def write_fixtures(folder, fixtures):
    for season in (2022, 2023, 2024):
        (folder / f"fixtures_140_{season}.json").write_text(json.dumps(fixtures if season == 2024 else []))


def run(cache, name="report.json"):
    out = cache.parent / name
    code = report.main(["--cache", str(cache), "--out", str(out)])
    content = json.loads(out.read_text()) if out.exists() else None
    if content:
        content.pop("generated_at")
    return code, content


def without_comparison(content):
    content = json.loads(json.dumps(content))
    content.pop("actual")
    for team in content["teams"]:
        for key in ("actual", "correct", "same_as_last_correct"):
            team["predicted_lineup"].pop(key)
    return content


def shape(value):
    """Keys all the way down, using the first item of each list."""
    if isinstance(value, dict):
        return {key: shape(item) for key, item in value.items()}
    return [shape(value[0])] if isinstance(value, list) and value else type(value).__name__


def test_output_follows_the_contract(cache):
    code, content = run(cache)
    sample = json.loads((ROOT / "site/data/sample_report.json").read_text())
    sample.pop("generated_at")
    assert code == 0
    assert content.keys() == sample.keys()
    assert content["head_to_head"][0].keys() == sample["head_to_head"][0].keys()
    for ours, theirs in zip(content["teams"], sample["teams"]):
        assert ours.keys() == theirs.keys()
        for key in ("record", "predicted_lineup", "substitutions", "rotation"):
            assert ours[key].keys() == theirs[key].keys()
        assert shape(ours["predicted_lineup"]) == shape(theirs["predicted_lineup"])
        assert all(i.keys() == theirs["insights"][0].keys() for i in ours["insights"])
    barca, real = content["teams"]
    assert (barca["matches_used"], barca["record"]["won"], real["record"]["drawn"]) == (10, 10, 10)
    assert barca["predicted_lineup"]["correct"] == 11
    assert content["actual"] == {"home_goals": 4, "away_goals": 3}
    assert content["data_through"] < "2025-05-11"
    top = content["prediction"]["top_scores"]
    assert len(top) == 3 and [s["prob"] for s in top] == sorted((s["prob"] for s in top), reverse=True)
    score = content["prediction"]["likely_score"]
    implied = "home" if score["home"] > score["away"] else "draw" if score["home"] == score["away"] else "away"
    assert implied == max(("home", "draw", "away"), key=lambda k: content["prediction"]["probs"][k])


def test_the_target_and_later_matches_do_not_leak(cache):
    _, before = run(cache)
    strangers = [player(900 + i, p) for i, p in enumerate("GDDDDMMMFFF")]
    red = event(9, BARCA, "Card", "Red Card", off=52901)
    for number in (TARGET, 1001):
        save(cache, number, [side(BARCA, "3-4-3", strangers), side(REAL)], [red])
    file = cache / "fixtures_140_2024.json"
    fixtures = json.loads(file.read_text())
    for match in fixtures:
        if match["fixture"]["id"] in (TARGET, 1001):
            match["goals"] = {"home": 0, "away": 8}
    write_fixtures(cache, fixtures)
    _, altered = run(cache)
    assert altered["teams"][0]["predicted_lineup"]["correct"] == 0
    assert altered["actual"] == {"home_goals": 0, "away_goals": 8}
    assert without_comparison(altered) == without_comparison(before)


def test_missing_target_details_only_empty_the_comparison(cache):
    _, before = run(cache)
    for kind in ("lineups", "events"):
        (cache / kind / f"{TARGET}.json").unlink()
    code, after = run(cache)
    assert code == 0
    for team in after["teams"]:
        lineup = team["predicted_lineup"]
        assert lineup["actual"] is lineup["correct"] is lineup["same_as_last_correct"] is None
    assert after["actual"] == before["actual"]
    assert without_comparison(after) == without_comparison(before)


def test_a_match_that_does_not_add_up_is_named_in_the_notes(cache):
    save(cache, 111, [side(BARCA), side(OTHER)], [goal(5, BARCA)])
    _, content = run(cache)
    assert any("T529 v T7" in note and "do not add up" in note for note in content["notes"])
    assert content["teams"][0]["matches_used"] == 10


@pytest.mark.parametrize("damage", ["no cache", "no lineups", "broken fixtures", "wrong format", "no results"])
def test_errors_are_one_line_and_keep_the_old_report(cache, damage, capsys, monkeypatch):
    out = cache.parent / "report.json"
    out.write_text('{"old": true}')
    if damage == "no lineups":
        for file in (cache / "lineups").iterdir():
            file.unlink()
    elif damage == "broken fixtures":
        (cache / "fixtures_140_2023.json").write_text("<html>")
    elif damage == "wrong format":
        (cache / "fixtures_140_2023.json").write_text('[{"fixture": {}}]')
    elif damage == "no results":
        monkeypatch.setattr(data, "load_matches", lambda *a: results_table().iloc[:0])
    folder = cache.parent / "nowhere" if damage == "no cache" else cache
    assert report.main(["--cache", str(folder), "--out", str(out)]) != 0
    error = capsys.readouterr().err
    assert error.startswith("error: ") and error.count("\n") == 1
    assert out.read_text() == '{"old": true}'


def test_insights_have_evidence_and_admit_small_samples(cache):
    _, content = run(cache)
    insights = [i for team in content["teams"] for i in team["insights"]]
    assert {"strength", "weakness", "tactic", "tweak"} <= {i["kind"] for i in insights}
    for item in insights:
        assert re.search(r"\d", item["evidence"])
        assert (item["condition"] is not None) == (item["kind"] == "tweak")
        assert ("weak evidence" in item["text"]) == (item["sample"] < 5)
        assert not re.search(r"would have|pressing", item["text"])


def test_late_deciders(cache):
    from footy import tactics
    save(cache, 50, [side(BARCA), side(REAL)], [goal(30, BARCA), goal(60, REAL), goal(90, REAL, extra=1)])
    late = tactics.load_match(cache, fixture(50, "2024-01-01", (1, 2), home=BARCA, away=REAL))
    save(cache, 51, [side(BARCA), side(REAL)], [goal(75, BARCA)])
    settled = tactics.load_match(cache, fixture(51, "2024-01-02", (1, 0), home=BARCA, away=REAL))
    assert report.decided_late(late) and not report.decided_late(settled)
