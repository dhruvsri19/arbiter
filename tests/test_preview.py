"""Highlightly's answers must end up as the same facts API-Football would give."""
import json

import pytest

from footy import highlightly, preview, tactics
from footy.collect_current import download_order, wanted

HOME, AWAY = 1, 2


def side(team, name):
    def player(n, position):
        return {"id": team * 100 + n, "name": f"P{team * 100 + n}", "number": n, "position": position}
    rows = [[player(1, "Goalkeeper")], [player(n, "Defender") for n in range(2, 6)],
            [player(n, "Midfielder") for n in range(6, 10)], [player(n, "Forward") for n in range(10, 12)]]
    return {"id": team, "name": name, "formation": "4-4-2", "initialLineup": rows,
            "substitutes": [player(12, "Midfielder"), player(13, "Defender")]}


def listed(number, date, score="2 - 1", state="Finished", home=(HOME, "Hull City"), away=(AWAY, "Arsenal")):
    return {"id": number, "date": f"{date}T15:00:00.000Z", "league": {"season": 2026},
            "homeTeam": {"id": home[0], "name": home[1]}, "awayTeam": {"id": away[0], "name": away[1]},
            "state": {"description": state, "score": {"current": score}}}


def event(kind, team, time, player=None, on=None):
    return {"type": kind, "team": {"id": team}, "time": time, "playerId": player, "assistingPlayerId": on}


EVENTS = [event("Own Goal", HOME, "10", 205), event("VAR Goal Cancelled", AWAY, "20", 210),
          event("Penalty", AWAY, "45+2", 210), event("Missed Penalty", HOME, "50", 110),
          event("Substitution", HOME, "60", 106, 112), event("Goal", HOME, "90+4", 110),
          event("Red Card", AWAY, "80", 203)]


@pytest.fixture
def cache(tmp_path, monkeypatch):
    monkeypatch.setattr(preview, "read_xg", lambda code: None)  # no internet in tests
    folder = tmp_path / "highlightly"
    for kind in ("lineups", "events"):
        (folder / kind).mkdir(parents=True)
    dates = ["2026-12-01", "2026-12-08", "2026-12-15"]
    matches = [listed(n, date) for n, date in enumerate(dates, 1)]
    (folder / "season_E0_2026-12-21_0.json").write_text(json.dumps({"data": [], "pagination": {"totalCount": 0}}))
    (folder / "season_E0_2026-12-22_0.json").write_text(json.dumps({"data": matches, "pagination": {"totalCount": 3}}))
    for match in matches:
        (folder / "lineups" / f"{match['id']}.json").write_text(
            json.dumps({"homeTeam": side(HOME, "Hull City"), "awayTeam": side(AWAY, "Arsenal")}))
        (folder / "events" / f"{match['id']}.json").write_text(json.dumps(EVENTS))
    return tmp_path


def predictions(date="2026-12-26"):
    fixture = {"date": date, "time": "15:00", "home": "Hull", "away": "Arsenal",
               "probs": {"home": .3, "draw": .3, "away": .4}, "expected_goals": {"home": 1, "away": 1.5},
               "likely_score": {"home": 0, "away": 1, "prob": .1},
               "top_scores": [{"home": 1, "away": 1, "prob": .12},
                              {"home": 0, "away": 1, "prob": .1},
                              {"home": 1, "away": 2, "prob": .08}],
               "head_to_head": []}
    return {"leagues": [{"code": "E0", "name": "Premier League", "fixtures": [fixture]}]}


def test_events_keep_their_meaning(cache):
    _, (match, *_), left_out = highlightly.load_history(cache, "E0")
    assert left_out == []
    assert match.score(HOME) == (2, 1)  # own goal counted, cancelled and missed ones not
    assert [goal.minute for goal in match.goals] == [10, 45, 90]
    assert [(c.off, c.on, c.minute) for c in match.changes] == [(106, 112, 60)]
    assert match.sent_off == {203}


def test_match_is_left_out_if_goals_do_not_add_up(cache):
    (cache / "highlightly/events/2.json").write_text(json.dumps(EVENTS[:1]))
    _, history, left_out = highlightly.load_history(cache, "E0")
    assert [m.id for m in history] == [1, 3]
    assert "do not add up" in left_out[0][1]


def test_preview_uses_only_earlier_matches(cache):
    assert preview.build(predictions("2026-12-15"), cache)["previews"] == []  # only 2 before it
    (report,) = preview.build(predictions(), cache)["previews"]
    assert report["id"] == "E0_Hull_Arsenal"
    assert report["actual"] is None and report["data_through"] == "2026-12-15"
    assert [team["matches_used"] for team in report["teams"]] == [3, 3]
    assert report["prediction"]["top_scores"] == predictions()["leagues"][0]["fixtures"][0]["top_scores"]


def test_red_card_rules_out_only_the_next_match(cache):
    data = predictions()
    data["leagues"][0]["fixtures"].append({**data["leagues"][0]["fixtures"][0], "date": "2027-01-02"})
    first, second = preview.build(data, cache)["previews"]
    lineups = [{p["name"] for p in r["teams"][1]["predicted_lineup"]["players"]} for r in (first, second)]
    assert "P203" not in lineups[0] and "P203" in lineups[1]


def test_missing_latest_match_is_mentioned(cache):
    (cache / "highlightly/lineups/3.json").unlink()
    fixtures, history, left_out = highlightly.load_history(cache, "E0")
    notes = preview.write_notes(("Hull", "Arsenal"), [HOME, AWAY],
                                {t: tactics.recent(history, t) for t in (HOME, AWAY)}, fixtures, left_out)
    assert any("2026-12-15, is not included yet" in note for note in notes)


def test_a_list_cut_short_is_ignored(cache):
    (cache / "highlightly/season_E0_2026-12-23_0.json").write_text(
        json.dumps({"data": [listed(9, "2026-12-20")], "pagination": {"totalCount": 330}}))
    assert [m["id"] for m in highlightly.load_season(cache, "E0")] == [1, 2, 3]


def test_names_are_cleaned():
    assert highlightly.clean(" L.  O&apos;Nien") == "L. O'Nien"


def test_newest_matches_are_wanted_first_and_unplayed_ones_never():
    season = [listed(n, f"2026-11-{n:02d}") for n in range(1, 16)] + [listed(99, "2026-12-30", None, "Not started")]
    assert [m["id"] for m in wanted(season)] == list(range(15, 5, -1))


def test_every_team_gets_a_minimum_before_statistics():
    season = [listed(n, f"2026-11-{n:02d}") for n in range(1, 9)]
    first, rest = download_order(season)
    assert first[:2] == [(8, "lineups"), (8, "events")]
    assert [job for job in first if job[1] == "statistics"] == first[8:] and len(first) == 12
    assert len(rest) == 24


def test_unreadable_season_data_costs_only_what_is_unreadable(cache, capsys):
    folder = cache / "highlightly"
    page = folder / "season_E0_2026-12-22_0.json"
    content = json.loads(page.read_text())
    content["data"].append(listed(4, "2026-12-16", score=None))
    content["pagination"]["totalCount"] = 4
    page.write_text(json.dumps(content))
    (folder / "season_E0_2026-12-23_0.json").write_text("{")  # damaged, so the day before is used
    fixtures, history, _ = highlightly.load_history(cache, "E0")
    assert (len(fixtures), len(history)) == (3, 3)
    assert "skipped unreadable E0 match 4" in capsys.readouterr().err


def test_unreadable_statistics_do_not_cost_the_match(cache):
    folder = cache / "highlightly" / "statistics"
    folder.mkdir()
    (folder / "1.json").write_text('{"message": "x"}')
    assert len(highlightly.load_history(cache, "E0")[1]) == 3
