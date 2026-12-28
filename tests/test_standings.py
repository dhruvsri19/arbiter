import io
import json
from urllib.error import HTTPError, URLError

import pytest

from footy import standings


def row(position, name, won, drawn, lost, points=None, scored=10, conceded=8):
    return {"position": position, "team": {"name": name}, "playedGames": won + drawn + lost, "won": won, "draw": drawn, "lost": lost,
            "goalsFor": scored, "goalsAgainst": conceded, "points": 3 * won + drawn if points is None else points}


def answer(rows, stage="REGULAR_SEASON", start="2026-08-21"):
    half = [row(1, "Nobody", 1, 0, 0)] * len(rows)
    return {"season": {"startDate": start}, "standings": [
        {"stage": stage, "type": "HOME", "table": half}, {"stage": stage, "type": "TOTAL", "table": rows},
        {"stage": stage, "type": "AWAY", "table": half}]}


def league(size=20, first="Manchester City FC"):
    return [row(1, first, 9, 1, 0), *(row(i, f"Team {i}", 3, 3, 4) for i in range(2, size + 1))]


def test_the_whole_table_is_read_in_order_with_our_names():
    table = standings.read_table("E0", answer(league()[::-1]))
    assert [entry["position"] for entry in table] == list(range(1, 21))
    assert table[0] == {"team": "Man City", "position": 1, "played": 10, "won": 9, "drawn": 1, "lost": 0,
                        "goals_for": 10, "goals_against": 8, "points": 28, "deducted": 0}


def test_the_champions_league_uses_its_own_names_and_stage():
    rows = league(36, "Paris Saint-Germain FC")
    assert standings.read_table("CL", answer(rows, "LEAGUE_STAGE"))[0]["team"] == "Paris SG"
    with pytest.raises(ValueError):
        standings.read_table("CL", answer(rows, "PLAYOFFS"))


def test_deducted_points_are_counted():
    rows = league()
    rows[4] = row(5, "Everton FC", 3, 3, 4, points=6)
    assert standings.read_table("E0", answer(rows))[4]["deducted"] == 6


@pytest.mark.parametrize("rows, start", [
    (league(19), "2026-08-21"),
    (league(), "2025-08-15"),
    ([*league()[:-1], {**row(20, "X", 1, 1, 1), "playedGames": 4}], "2026-08-21"),
    ([*league()[:-1], row(20, "X", 1, 1, 1, points=5)], "2026-08-21"),
    ([*league()[:-1], {**row(20, "X", 1, 1, 1), "goalsFor": None}], "2026-08-21"),
    ([*league()[:-1], row(20, "Team 2", 1, 1, 1)], "2026-08-21"),
    ([*league()[:-1], row(20, None, 1, 1, 1)], "2026-08-21"),
], ids=["a team missing", "last season", "a match missing", "too many points", "a number missing", "a team twice", "a name missing"])
def test_a_table_that_cannot_be_right_is_refused(rows, start):
    with pytest.raises(ValueError):
        standings.read_table("E0", answer(rows, start=start))


def test_one_failing_league_leaves_the_others(tmp_path, monkeypatch, capsys):
    def fetch(code, key):
        if code == "PD":
            raise OSError("down")
        return answer(league(36), "LEAGUE_STAGE") if code == "CL" else answer(league())
    monkeypatch.setenv("FOOTBALL_DATA_KEY", "secret-key")
    monkeypatch.setattr(standings, "fetch", fetch)
    out = tmp_path / "standings.json"
    assert standings.main(["--out", str(out)]) == 0
    assert [entry["code"] for entry in json.loads(out.read_text())["leagues"]] == ["E0", "CL"]
    printed = capsys.readouterr()
    assert "no SP1 table" in printed.err and "secret-key" not in printed.out + printed.err


def test_without_a_key_nothing_is_written(tmp_path, capsys):
    assert standings.main(["--out", str(tmp_path / "standings.json")]) == 1
    assert not list(tmp_path.iterdir()) and "FOOTBALL_DATA_KEY is missing" in capsys.readouterr().err


@pytest.mark.parametrize("problem", [HTTPError("u", 429, "slow down", {}, None), HTTPError("u", 500, "oops", {}, None),
                                     TimeoutError("timed out"), URLError("no connection")])
def test_a_full_minute_or_a_hiccup_is_waited_out_once(monkeypatch, problem):
    waits, answers = [], [problem, io.BytesIO(b'{"ok": 1}')]

    def urlopen(request, timeout):
        assert request.headers["X-auth-token"] == "k" and request.full_url.endswith("/PL/standings?season=2026")
        found = answers.pop(0)
        if isinstance(found, Exception):
            raise found
        return found
    monkeypatch.setattr(standings, "urlopen", urlopen)
    monkeypatch.setattr(standings.time, "sleep", waits.append)
    assert standings.fetch("PL", "k") == {"ok": 1} and waits == [standings.MINUTE]


def test_a_refusal_is_not_tried_again(monkeypatch):
    def urlopen(request, timeout):
        raise HTTPError("u", 403, "not your plan", {}, None)
    monkeypatch.setattr(standings, "urlopen", urlopen)
    monkeypatch.setattr(standings.time, "sleep", lambda seconds: pytest.fail("waited"))
    with pytest.raises(HTTPError):
        standings.fetch("PL", "k")
