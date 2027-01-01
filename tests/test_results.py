"""Results come from sources that allow a public website, in one table."""
import io
import json
from pathlib import Path
from urllib.error import HTTPError

import pandas as pd
import pytest

import data
from footy import collect_current, europe, results


@pytest.fixture
def web(monkeypatch):
    """Answers every address from a dictionary, and keeps the addresses asked for."""
    answers, asked = {}, []

    def fake_urlopen(request, timeout):
        url = request if isinstance(request, str) else request.full_url
        asked.append(url)
        answer = next(value for part, value in answers.items() if part in url)
        if isinstance(answer, list) and answer and isinstance(answer[0], Exception):
            raise answer.pop(0)
        return io.BytesIO(json.dumps({"matches": answer}).encode())

    monkeypatch.delenv("FOOTY_RESULTS_URL", raising=False)
    monkeypatch.setattr(results, "urlopen", fake_urlopen)
    monkeypatch.setattr(collect_current, "CACHE", collect_current.CACHE / "nothing-here")
    monkeypatch.setattr(results.time, "sleep", lambda seconds: None)
    return answers, asked


@pytest.fixture
def short_lists(monkeypatch):
    """These tests use a match or two, not whole seasons."""
    monkeypatch.setattr(results, "org_season", lambda league, year, key: results.org_matches(results.LEAGUES[league][1], year, key))


def played(home, away, full, half=(0, 0), day="2026-12-20T20:30:00Z", status="FINISHED", **score):
    pair = lambda goals: dict(zip(("home", "away"), goals))
    return {"status": status, "utcDate": day, "homeTeam": {"name": home}, "awayTeam": {"name": away},
            "score": {"fullTime": pair(full), "halfTime": pair(half), **score}}


def test_this_season_comes_from_football_data_org(web, short_lists, monkeypatch):
    monkeypatch.setenv("FOOTBALL_DATA_KEY", "test")
    answers, asked = web
    answers["/PL/"] = [played("Nottingham Forest FC", "Manchester United FC", (2, 1), (1, 1)),
                       played("Arsenal FC", "Chelsea FC", (None, None), status="TIMED")]
    row, = results.read("2627", "E0").to_dict("records")
    assert row == {"Date": "20/12/2026", "HomeTeam": "Nott'm Forest", "AwayTeam": "Man United",
                   "FTHG": 2, "FTAG": 1, "FTR": "H", "HTHG": 1, "HTAG": 1}
    results.read("2627", "E0")
    assert len(asked) == 1  # the free plan allows ten requests a minute


def test_the_date_is_the_one_at_the_ground(web, short_lists, monkeypatch):
    monkeypatch.setenv("FOOTBALL_DATA_KEY", "test")
    web[0]["/PD/"] = [played("Sevilla FC", "Getafe CF", (0, 0), day="2026-08-20T22:30:00Z")]
    assert results.read("2627", "SP1")["Date"].tolist() == ["21/08/2026"]


def test_past_seasons_come_from_openfootball(web):
    answers, asked = web
    answers["2025-26/en.1.json"] = [
        {"date": "2025-08-15", "team1": "Liverpool FC", "team2": "AFC Bournemouth", "score": {"ft": [4, 2], "ht": [1, 0]}},
        {"date": "2025-08-16", "team1": "Burnley FC", "team2": "Everton FC", "score": [0, 0]},
        {"date": "2025-08-17", "team1": "Chelsea FC", "team2": "Fulham FC"},
    ]
    table = results.read("2526", "E0")
    assert table["HomeTeam"].tolist() == ["Liverpool", "Burnley"] and table["FTR"].tolist() == ["H", "D"]
    assert table["HTHG"].tolist()[0] == 1 and pd.isna(table["HTHG"].tolist()[1])
    assert "football-data.co.uk" not in "".join(asked)


def test_an_unknown_club_is_reported(web, capsys):
    web[0]["en.1.json"] = [{"date": "2025-08-15", "team1": "New Club FC", "team2": "Fulham FC", "score": {"ft": [1, 0]}}]
    assert results.read("2526", "E0")["HomeTeam"].tolist() == ["New Club FC"]
    assert "unknown club 'New Club FC'" in capsys.readouterr().err


@pytest.mark.parametrize("code", [429, 500])
def test_a_busy_service_is_asked_once_more(web, short_lists, monkeypatch, code):
    monkeypatch.setenv("FOOTBALL_DATA_KEY", "test")
    web[0]["/SA/"] = [HTTPError("", code, "", None, None)]  # raised once, then the list is empty
    assert results.read("2627", "I1").empty
    results.org_matches.cache_clear()
    results._read.cache_clear()
    web[0]["/SA/"] = [HTTPError("", code, "", None, None), HTTPError("", code, "", None, None)]
    with pytest.raises(HTTPError):
        results.read("2627", "I1")


def test_a_lost_connection_is_tried_once_more(web, short_lists, monkeypatch):
    monkeypatch.setenv("FOOTBALL_DATA_KEY", "test")
    web[0]["/SA/"] = [TimeoutError("timed out")]
    assert results.read("2627", "I1").empty


def test_requests_are_spread_over_the_minute(web, monkeypatch):
    waits = []
    monkeypatch.setattr(results.time, "sleep", waits.append)
    web[0]["/"] = []
    for year in range(results.PER_MINUTE):
        results.org_matches("CL", year, "test")
    assert not waits
    results.org_matches("CL", 99, "test")
    assert len(waits) == 1 and 0 < waits[0] <= 60


def test_files_of_your_own_replace_every_source(web, monkeypatch, tmp_path):
    (tmp_path / "2526_E0.csv").write_text("Date,HomeTeam,AwayTeam,FTHG,FTAG,FTR,AvgCH\n15/08/2025,Liverpool,Everton,1,0,H,1.5\n")
    monkeypatch.setenv("FOOTY_RESULTS_URL", str(tmp_path / "{season}_{league}.csv"))
    match = data.load_matches("E0", ["2526"]).iloc[0]
    assert match["odds_h"] == 1.5 and not web[1]


def test_odds_are_blank_without_files_of_your_own(web):
    web[0]["en.1.json"] = [{"date": "2025-08-15", "team1": "Everton FC", "team2": "Fulham FC", "score": {"ft": [1, 0]}}]
    assert data.load_matches("E0", ["2526"])[["odds_h", "odds_d", "odds_a"]].isna().all(axis=None)


# ---------------------------------------------------------------- Highlightly's numbers

def side(number, xg, on, off, blocked, corners=5):
    values = {"Expected Goals": xg, "Shots on target": on, "Shots off target": off, "Blocked shots": blocked,
              "Corners": corners, "Fouls": 11, "Red cards": 0}
    return {"team": {"id": number}, "statistics": [{"displayName": k, "value": v} for k, v in values.items() if v is not None]}


def save_matches(cache, saved, matches=5):
    folder = cache / collect_current.FOLDER
    (folder / "statistics").mkdir(parents=True)
    names = ["Arsenal", "Chelsea", "Everton", "Fulham", "Leeds", "Hull City"]
    listed = [{"id": i, "date": f"2026-12-0{i + 1}T15:00:00.000Z", "league": {"season": 2026},
               "homeTeam": {"id": 1, "name": names[0]}, "awayTeam": {"id": i + 2, "name": names[i + 1]},
               "state": {"description": "Finished", "score": {"current": "1 - 0"}}} for i in range(matches)]
    (folder / "season_E0_2026-12-10_0.json").write_text(json.dumps({"data": listed, "pagination": {"totalCount": matches}}))
    for i in range(saved):  # the away side first: sides are matched by number, not by order
        (folder / "statistics" / f"{i}.json").write_text(json.dumps([side(i + 2, 0.4, 1, 2, 3), side(1, 1.7, 6, 2, 3)]))
    return results.as_table([("01/12/2026", "Arsenal FC", name, 1, 0, 0, 0)
                             for name in ("Chelsea FC", "Everton FC", "Fulham FC", "Leeds United FC", "Hull City AFC")])


def test_numbers_are_joined_to_the_right_side(tmp_path):
    table = results.add_statistics(save_matches(tmp_path, saved=4), "E0", tmp_path)
    first, last = table.iloc[0], table.iloc[-1]
    assert (first.HxG, first.AxG, first.HS, first.AS, first.HST, first.AST) == (1.7, 0.4, 11, 6, 6, 1)
    assert last.AwayTeam == "Hull" and pd.isna(last.HS) and last.FTHG == 1  # the result stays


def test_too_few_numbers_are_left_out(tmp_path, capsys):
    table = results.add_statistics(save_matches(tmp_path, saved=3), "E0", tmp_path)
    assert "HS" not in table and len(table) == 5
    assert "only 60%" in capsys.readouterr().err


def test_a_missing_part_leaves_the_shots_unknown():
    numbers = results.match_numbers([side(1, 1.0, 6, None, 3), side(2, None, 1, 1, 1)], 1, 2)
    assert numbers["HS"] is None and numbers["AS"] == 3 and numbers["AxG"] is None
    assert results.match_numbers(None, 1, 2) == {} and results.match_numbers([side(1, 1.0, 1, 1, 1)], 1, 2) == {}


def test_europe_uses_only_leagues_with_a_source():
    assert set(europe.MAIN_LEAGUES) == set(results.LEAGUES)


def test_a_list_cut_short_is_refused(web, monkeypatch):
    monkeypatch.setenv("FOOTBALL_DATA_KEY", "test")
    season = [played(home, away, (1, 0)) for home in "ABC" for away in "ABC" if home != away]
    web[0]["/BL1/"] = season
    assert results.org_season("D1", "2026", "test") == season
    results.org_matches.cache_clear()
    web[0]["/BL1/"] = season[:-1]
    with pytest.raises(ValueError, match="only 5 matches"):
        results.read("2627", "D1")


def test_an_odd_value_costs_one_number_only():
    odd = [side(1, "1.7", 6, "", 3), side(2, "n/a", "1", 2, 3)]
    numbers = results.match_numbers(odd, 1, 2)
    assert (numbers["HxG"], numbers["AxG"], numbers["HS"], numbers["AS"]) == (1.7, None, None, 6)


def test_nothing_is_recorded_from_old_results(monkeypatch, tmp_path):
    from footy import build
    monkeypatch.delenv("FOOTY_RESULTS_URL", raising=False)
    with pytest.raises(build.SourceError, match="FOOTBALL_DATA_KEY"):
        build._build_all(pd.Timestamp("2026-12-28"), 14, record=True, ledger_path=tmp_path / "ledger.csv")


def test_negative_or_endless_values_are_unknown():
    assert [results.as_number(value) for value in (-1, "nan", "inf", None, 0)] == [None, None, None, None, 0]


def test_this_seasons_table_has_the_saved_numbers(web, short_lists, monkeypatch, tmp_path):
    save_matches(tmp_path, saved=5)
    monkeypatch.setattr(collect_current, "CACHE", tmp_path)
    monkeypatch.setenv("FOOTBALL_DATA_KEY", "test")
    web[0]["/PL/"] = [played("Arsenal FC", "Chelsea FC", (1, 0))]
    row, = results.read("2627", "E0").to_dict("records")
    assert (row["HxG"], row["AS"]) == (1.7, 6)
    match, = data.load_matches("E0", ["2627"]).to_dict("records")  # what the forecasts learn from
    assert (match["home_on_target"], match["away_on_target"]) == (6, 1)


def test_the_daily_job_has_the_saved_shots_before_it_forecasts():
    job = (Path(__file__).parent.parent / ".github/workflows/daily.yml").read_text(encoding="utf-8")
    restored, built = job.index('tar -xzf "$RUNNER_TEMP/lineups.tgz"'), job.index("footy.build --record")
    assert restored < built < job.index("footy.collect_lineups")


def test_a_fixture_list_cut_short_is_refused(web, monkeypatch, capsys):
    from footy import fixtures
    monkeypatch.delenv("FOOTY_FIXTURES_URL", raising=False)
    monkeypatch.setenv("FOOTBALL_DATA_KEY", "test")
    monkeypatch.setattr(fixtures, "_rows_from_openfootball", lambda league, season: [])
    web[0]["/PL/"] = [played("Arsenal FC", "Chelsea FC", (None, None), status="TIMED")]
    assert fixtures.load_fixtures("E0").empty and "using openfootball" in capsys.readouterr().err
