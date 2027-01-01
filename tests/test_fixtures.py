"""Tests for footy.fixtures."""
import http.client
import json

import pandas as pd
import pytest

from footy.fixtures import load_fixtures


def _write_feed(base_dir, season_dir, filename, matches):
    path = base_dir / season_dir / f"{filename}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"name": "Test League", "matches": matches}), encoding="utf-8")
    return path


def test_mapping_and_league_files(tmp_path, monkeypatch):
    _write_feed(
        tmp_path,
        "2026-27",
        "en.1",
        [
            {
                "date": "2026-12-26",
                "time": "12:30",
                "team1": "Aston Villa FC",
                "team2": "Leeds United FC",
            },
            {
                "date": "2026-12-26",
                "time": "15:00",
                "team1": "Nottingham Forest FC",
                "team2": "Manchester City FC",
            },
        ],
    )
    _write_feed(
        tmp_path,
        "2026-27",
        "es.1",
        [
            {
                "date": "2026-12-27",
                "time": "20:00",
                "team1": "Club Atlético de Madrid",
                "team2": "RC Deportivo La Coruña",
            },
        ],
    )
    monkeypatch.setenv("FOOTY_FIXTURES_URL", str(tmp_path / "{season}" / "{file}.json"))

    e0 = load_fixtures("E0", season="2627")
    assert list(e0.columns) == ["date", "time", "home", "away"]
    assert e0["home"].tolist() == ["Aston Villa", "Nott'm Forest"]
    assert e0["away"].tolist() == ["Leeds", "Man City"]
    assert all(isinstance(d, pd.Timestamp) and d == d.normalize() for d in e0["date"])

    sp1 = load_fixtures("SP1", season="2627")
    assert sp1["home"].tolist() == ["Ath Madrid"]
    assert sp1["away"].tolist() == ["La Coruna"]


def test_played_matches_left_out_both_score_forms(tmp_path, monkeypatch):
    _write_feed(
        tmp_path,
        "2026-27",
        "en.1",
        [
            {
                "date": "2026-12-20",
                "time": "14:00",
                "team1": "Arsenal FC",
                "team2": "Chelsea FC",
                "score": {"ft": [2, 1], "ht": [1, 0]},
            },
            {
                "date": "2026-12-21",
                "time": "19:45",
                "team1": "Everton FC",
                "team2": "Fulham FC",
                "score": [0, 0],
            },
            {
                "date": "2026-12-26",
                "time": "15:00",
                "team1": "Liverpool FC",
                "team2": "Brentford FC",
                "score": None,
            },
            {
                "date": "2026-12-27",
                "time": "16:30",
                "team1": "AFC Bournemouth",
                "team2": "Brighton & Hove Albion FC",
                "score": {},
            },
            {
                "date": "2026-12-28",
                "time": "20:00",
                "team1": "Tottenham Hotspur FC",
                "team2": "Ipswich Town FC",
                "score": [],
            },
        ],
    )
    monkeypatch.setenv("FOOTY_FIXTURES_URL", str(tmp_path / "{season}" / "{file}.json"))

    df = load_fixtures("E0")
    assert len(df) == 3
    assert df["home"].tolist() == ["Liverpool", "Bournemouth", "Tottenham"]


def test_missing_time_is_none_never_nan_and_sorting(tmp_path, monkeypatch):
    _write_feed(
        tmp_path,
        "2026-27",
        "en.1",
        [
            {
                "date": "2026-12-27",
                "time": "14:00",
                "team1": "Chelsea FC",
                "team2": "Arsenal FC",
            },
            {
                "date": "2026-12-26",
                "team1": "Leeds United FC",
                "team2": "Coventry City FC",
            },
            {
                "date": "2026-12-26",
                "time": "17:30",
                "team1": "Manchester United FC",
                "team2": "Newcastle United FC",
            },
            {
                "date": "2026-12-26",
                "time": "12:30",
                "team1": "Aston Villa FC",
                "team2": "Crystal Palace FC",
            },
        ],
    )
    monkeypatch.setenv("FOOTY_FIXTURES_URL", str(tmp_path / "{season}" / "{file}.json"))

    df = load_fixtures("E0")
    assert list(df.index) == [0, 1, 2, 3]
    assert df["date"].dt.strftime("%Y-%m-%d").tolist() == [
        "2026-12-26",
        "2026-12-26",
        "2026-12-26",
        "2026-12-27",
    ]
    assert df["time"].tolist() == ["12:30", "17:30", None, "14:00"]
    assert df["time"].iloc[2] is None


def test_unknown_team_raises_value_error(tmp_path, monkeypatch):
    _write_feed(
        tmp_path,
        "2026-27",
        "en.1",
        [
            {
                "date": "2026-12-26",
                "time": "15:00",
                "team1": "Mystery Rovers FC",
                "team2": "Arsenal FC",
            },
        ],
    )
    monkeypatch.setenv("FOOTY_FIXTURES_URL", str(tmp_path / "{season}" / "{file}.json"))

    with pytest.raises(ValueError) as exc_info:
        load_fixtures("E0")
    message = str(exc_info.value)
    assert "Mystery Rovers FC" in message
    assert "TEAM_NAMES" in message


def test_empty_matches_returns_empty_dataframe(tmp_path, monkeypatch):
    _write_feed(tmp_path, "2026-27", "es.1", [])
    monkeypatch.setenv("FOOTY_FIXTURES_URL", str(tmp_path / "{season}" / "{file}.json"))

    df = load_fixtures("SP1")
    assert df.empty
    assert list(df.columns) == ["date", "time", "home", "away"]


@pytest.mark.parametrize(
    "payload",
    [
        {"message": "error"},
        [],
        [{"date": "2026-12-26", "team1": "Arsenal FC", "team2": "Chelsea FC"}],
        {"matches": None},
        {"matches": {}},
    ],
)
def test_missing_or_invalid_matches_list_raises_value_error(tmp_path, monkeypatch, payload):
    path = tmp_path / "2026-27" / "en.1.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setenv("FOOTY_FIXTURES_URL", str(tmp_path / "{season}" / "{file}.json"))

    with pytest.raises(ValueError, match="no matches list"):
        load_fixtures("E0")


def test_local_path_with_spaces(tmp_path, monkeypatch):
    spaced_dir = tmp_path / "my fixtures folder" / "sub dir"
    _write_feed(
        spaced_dir,
        "2026-27",
        "en.1",
        [
            {
                "date": "2026-12-26",
                "time": "15:00",
                "team1": "Sunderland AFC",
                "team2": "Hull City AFC",
            },
        ],
    )
    monkeypatch.setenv("FOOTY_FIXTURES_URL", str(spaced_dir / "{season}" / "{file}.json"))

    df = load_fixtures("E0")
    assert len(df) == 1
    assert df["home"].iloc[0] == "Sunderland"
    assert df["away"].iloc[0] == "Hull"


def test_time_cleaning_and_sorting(tmp_path, monkeypatch):
    _write_feed(
        tmp_path,
        "2026-27",
        "en.1",
        [
            {
                "date": "2026-12-26",
                "time": "25:00",
                "team1": "Arsenal FC",
                "team2": "Chelsea FC",
            },
            {
                "date": "2026-12-26",
                "time": "15:00 UTC+1",
                "team1": "Liverpool FC",
                "team2": "Everton FC",
            },
            {
                "date": "2026-12-26",
                "time": "12:30",
                "team1": "Brentford FC",
                "team2": "Fulham FC",
            },
            {
                "date": "2026-12-26",
                "time": "TBC",
                "team1": "Aston Villa FC",
                "team2": "Leeds United FC",
            },
            {
                "date": "2026-12-26",
                "time": "9:30",
                "team1": "Newcastle United FC",
                "team2": "Sunderland AFC",
            },
        ],
    )
    monkeypatch.setenv("FOOTY_FIXTURES_URL", str(tmp_path / "{season}" / "{file}.json"))

    df = load_fixtures("E0")
    assert df["time"].tolist() == ["09:30", "12:30", "15:00", None, None]
    assert df["home"].tolist() == [
        "Newcastle",
        "Brentford",
        "Liverpool",
        "Arsenal",
        "Aston Villa",
    ]
    assert df["time"].iloc[3] is None
    assert df["time"].iloc[4] is None


def _api_match(status, when, home="FC Barcelona", away="Real Madrid CF"):
    return {"status": status, "utcDate": when, "homeTeam": {"name": home}, "awayTeam": {"name": away}}


def _use_api(monkeypatch, answer):
    import io
    import json

    from footy import fixtures, results

    def fake_urlopen(request, timeout):
        if isinstance(answer, Exception):
            raise answer
        return io.BytesIO(json.dumps({"matches": answer}).encode())

    monkeypatch.delenv("FOOTY_FIXTURES_URL", raising=False)
    monkeypatch.setattr(fixtures, "find_key", lambda name: "test")
    monkeypatch.setattr(results, "urlopen", fake_urlopen)
    if not isinstance(answer, Exception) and answer:  # these lists are not whole seasons
        monkeypatch.setattr(results, "org_season", lambda league, year, key: answer)
    monkeypatch.setattr(fixtures, "_rows_from_openfootball", lambda league, season: [
        {"date": pd.Timestamp("2027-01-03"), "time": None, "home": "Barcelona", "away": "Real Madrid"}])
    return fixtures


def test_api_times_are_local_and_only_unplayed_matches_count(monkeypatch):
    fixtures = _use_api(monkeypatch, [
        _api_match("TIMED", "2027-05-02T22:30:00Z"),  # already 3 May in Madrid
        _api_match("SCHEDULED", "2027-04-04T00:00:00Z"),
        _api_match("FINISHED", "2026-10-25T15:00:00Z"),
        _api_match("POSTPONED", "2027-01-05T20:00:00Z")])
    frame = fixtures.load_fixtures("SP1")
    assert list(frame["date"].dt.strftime("%Y-%m-%d")) == ["2027-04-04", "2027-05-03"]
    assert list(frame["time"]) == [None, "00:30"]


@pytest.mark.parametrize("problem", [
    OSError("offline"), http.client.IncompleteRead(b""), [_api_match("TIMED", None)]])
def test_openfootball_is_used_when_the_api_fails(monkeypatch, capsys, problem):
    fixtures = _use_api(monkeypatch, problem)
    assert list(fixtures.load_fixtures("SP1")["home"]) == ["Barcelona"]
    assert "using openfootball" in capsys.readouterr().err
