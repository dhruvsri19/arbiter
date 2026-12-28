import json

import pytest

from footy import pack


def predictions():
    fixture = {"date": "2027-01-19", "time": "18:45", "home": "Bodo/Glimt", "away": "Ath Madrid",
               "probs": {"home": .3, "draw": .3, "away": .4}, "likely_score": {"home": 0, "away": 1, "prob": .1}, "score_map": [[1]]}
    return {"generated_at": "2026-12-23T00:00:00Z",
            "leagues": [{"code": "CL", "name": "Champions League", "backtest": {}, "track_record": {}, "fixtures": [fixture]}]}


def test_each_match_gets_its_own_file_and_old_ones_go(tmp_path):
    site, tmp_path = tmp_path, tmp_path / "data"
    tmp_path.mkdir()
    (site / "E0_Old_Match.html").write_text("played")
    (tmp_path / "predictions.json").write_text(json.dumps(predictions()))
    plan = {"id": "CL_Bodo/Glimt_Ath-Madrid", "question": "Can Bodo/Glimt hold Ath Madrid?", "headline": "H", "teaser": "T",
            "teams": [{"tactics": {"approach": {"name": "Sit in"}}}, {"tactics": None}]}
    (tmp_path / "gameplans.json").write_text(json.dumps({"plans": [plan]}))
    (tmp_path / "matches").mkdir()
    (tmp_path / "matches" / "E0_Old_Match.json").write_text("{}")
    assert pack.main(["--data", str(tmp_path)]) == 0  # lineups.json is missing, which is fine
    assert [f.name for f in (tmp_path / "matches").iterdir()] == ["CL_Bodo-Glimt_Ath-Madrid.json"]
    match = json.loads((tmp_path / "matches" / "CL_Bodo-Glimt_Ath-Madrid.json").read_text())
    assert match["plan"]["headline"] == "H" and match["plan"]["teaser"] == "T"
    assert match["fixture"]["away"] == "Atlético Madrid" and match["lineup"] is None
    assert match["fixture"]["score_map"] == [[1]] and match["fixture"]["likely_score"] == {"home": 0, "away": 1, "prob": .1}
    page = (site / "CL_Bodo-Glimt_Ath-Madrid.html").read_text()
    assert not (site / "E0_Old_Match.html").exists()
    assert 'data-match="CL_Bodo-Glimt_Ath-Madrid"' in page
    assert "<title>Bodø/Glimt v Atlético Madrid: Can Bodø/Glimt hold Atlético Madrid? · Arbiter</title>" in page
    assert 'og:title" content="Bodø/Glimt v Atlético Madrid: Can Bodø/Glimt hold Atlético Madrid?"' in page
    assert 'og:description" content="T"' in page
    entry = json.loads((tmp_path / "home.json").read_text())["leagues"][0]["fixtures"][0]
    assert entry["question"] == "Can Bodø/Glimt hold Atlético Madrid?" and entry["headline"] == "H"
    assert not {"likely_score", "approaches", "teaser", "score_map"} & set(entry)


def test_match_page_without_plan_uses_fallback_title_and_description(tmp_path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "predictions.json").write_text(json.dumps(predictions()))
    assert pack.main(["--data", str(data_dir)]) == 0
    page = (tmp_path / "CL_Bodo-Glimt_Ath-Madrid.html").read_text()
    assert "<title>Bodø/Glimt v Atlético Madrid: chances, form and lineups · Arbiter</title>" in page
    assert 'og:title" content="Bodø/Glimt v Atlético Madrid: chances, form and lineups"' in page
    assert 'name="description" content="The chances, both line-ups and the last ten matches."' in page
    assert 'og:description" content="The chances, both line-ups and the last ten matches."' in page


def test_without_predictions_nothing_is_touched(tmp_path):
    (tmp_path / "home.json").write_text("old")
    assert pack.main(["--data", str(tmp_path)]) == 1
    assert (tmp_path / "home.json").read_text() == "old"


def test_names_are_written_out_in_sentences_but_not_in_ids():
    text = pack.with_full_names({"id": "SP1_Espanol", "text": "Espanol's plan for Ath Madrid; Celta and Celtic."})
    assert text == {"id": "SP1_Espanol", "text": "Espanyol's plan for Atlético Madrid; Celta Vigo and Celtic."}


def test_tables_are_packed_with_full_names_and_the_front_page_knows_which_exist(tmp_path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    both = predictions()
    both["leagues"].append({"code": "E0", "name": "Premier League", "fixtures": []})
    (data_dir / "predictions.json").write_text(json.dumps(both))
    (data_dir / "standings.json").write_text(json.dumps({"generated_at": "2026-12-28T13:40:00Z", "leagues": [
        {"code": "CL", "name": "Champions League", "rows": [{"position": 1, "team": "Ath Madrid", "points": 18}]}]}))
    assert pack.main(["--data", str(data_dir)]) == 0
    tables = json.loads((data_dir / "tables.json").read_text())
    assert tables["generated_at"] == "2026-12-28T13:40:00Z"
    assert tables["leagues"][0]["rows"] == [{"position": 1, "team": "Atlético Madrid", "points": 18, "page": None}]
    assert [league["table"] for league in json.loads((data_dir / "home.json").read_text())["leagues"]] == [True, False]
    assert [len(league["leaders"]) for league in json.loads((data_dir / "home.json").read_text())["leagues"]] == [1, 0]


def test_without_standings_there_are_no_tables(tmp_path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "predictions.json").write_text(json.dumps(predictions()))
    assert pack.main(["--data", str(data_dir)]) == 0
    assert json.loads((data_dir / "tables.json").read_text()) == {"generated_at": None, "leagues": []}
    assert json.loads((data_dir / "home.json").read_text())["leagues"][0]["table"] is False


def test_team_pages_lead_to_past_and_coming_matches(tmp_path):
    data_dir = tmp_path / "data"
    (data_dir / "past").mkdir(parents=True)
    (data_dir / "past" / "old.json").write_text("{}")
    (data_dir / "predictions.json").write_text(json.dumps(predictions()))
    base = {"league": "CL", "kickoff": None, "half": None, "score": None, "status": "to come"}
    schedule = [{**base, "date": "2026-10-20", "status": "played", "score": [3, 1], "home": "Ath Madrid", "away": "Bodo/Glimt"},
                {**base, "date": "2027-01-19", "home": "Bodo/Glimt", "away": "Ath Madrid"},
                {**base, "date": "2027-02-19", "home": "Bodo/Glimt", "away": "Roma"}]
    side = {"unusual": [], "why": "Why."}
    history = [{"id": "CL_Ath-Madrid_Bodo/Glimt_2026-10-20", "league": "CL", "date": "2026-10-20", "home": "Ath Madrid", "away": "Bodo/Glimt",
                "sides": [{**side, "team": "Ath Madrid", "verdict": "A win"}, {**side, "team": "Bodo/Glimt", "verdict": "A defeat"}]}]
    row = {"team": "Bodo/Glimt", "position": 28, "played": 6, "points": 7}
    for name, content in (("schedule", {"matches": schedule}), ("history", {"matches": history}),
                          ("standings", {"generated_at": "x", "leagues": [{"code": "CL", "name": "Champions League", "rows": [row]}]})):
        (data_dir / f"{name}.json").write_text(json.dumps(content))
    assert pack.main(["--data", str(data_dir)]) == 0
    team = json.loads((data_dir / "teams" / "Bodo-Glimt.json").read_text())
    assert team["name"] == "Bodø/Glimt" and team["places"][0]["position"] == 28
    lost, soon, later = team["matches"]
    assert (lost["score"], lost["venue"], lost["opponent"], lost["verdict"]) == ([1, 3], "A", "Atlético Madrid", "A defeat")
    assert lost["past"] == {"id": "CL_Ath-Madrid_Bodo-Glimt_2026-10-20"} and "forecast" not in lost
    assert soon["forecast"] == {"id": "CL_Bodo-Glimt_Ath-Madrid"} and not {"forecast", "past"} & set(later)
    assert [f.name for f in (data_dir / "past").iterdir()] == ["CL_Ath-Madrid_Bodo-Glimt_2026-10-20.json"]
    match = json.loads((data_dir / "matches" / "CL_Bodo-Glimt_Ath-Madrid.json").read_text())
    assert match["team_pages"] == [{"id": "Bodo-Glimt"}, {"id": "Ath-Madrid"}]
    assert json.loads((data_dir / "tables.json").read_text())["leagues"][0]["rows"][0]["page"] == {"id": "Bodo-Glimt"}
    assert team["missing"] == ["Premier League", "La Liga"]  # not one match of theirs, so they could not be downloaded


@pytest.mark.parametrize("name, content", [
    ("schedule", {"matches": [None]}), ("schedule", {"matches": [{"league": "E0"}]}), ("history", {"matches": [{}]}),
    ("standings", {"leagues": [{"code": "E0"}]}), ("standings", {"leagues": ["E0"]})])
def test_an_odd_extra_file_never_stops_the_matches(tmp_path, capsys, name, content):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "predictions.json").write_text(json.dumps(predictions()))
    played = {"league": "E0", "date": "2026-10-20", "kickoff": None, "status": "played", "score": [1, 0], "home": "A", "away": "B"}
    (data_dir / "schedule.json").write_text(json.dumps({"matches": [played]}))
    (data_dir / f"{name}.json").write_text(json.dumps(content))
    assert pack.main(["--data", str(data_dir)]) == 0
    assert "no tables and team pages" in capsys.readouterr().err
    assert list((data_dir / "matches").iterdir()) and not list((data_dir / "teams").iterdir())


def test_a_team_whose_league_failed_has_a_page_that_says_so():
    schedule = [{"league": "E0", "date": "2026-10-20", "kickoff": None, "status": "played", "score": [1, 0], "home": "A", "away": "B"}]
    tables = [{"code": "SP1", "name": "La Liga", "rows": [{"team": "Celta", "position": 9, "played": 18, "points": 24}]}]
    celta = pack.pack_teams(schedule, [], tables, set())["Celta"]
    assert celta["matches"] == [] and celta["places"][0]["position"] == 9 and "La Liga" in celta["missing"]
    assert "Copa del Rey" in celta["missing"] and "FA Cup" not in celta["missing"]
    arsenal = pack.pack_teams(schedule, [], tables, set())["A"]
    assert "FA Cup" in arsenal["missing"] and not {"La Liga", "Copa del Rey"} & set(arsenal["missing"])
    assert pack.pack_teams([], [], tables, set()) == {}  # no schedule at all: no pages


def test_cup_matches_are_told_from_each_side():
    base = {"date": "2026-10-20", "kickoff": None, "status": "played", "home": "A", "away": "B"}
    schedule = [{**base, "league": "E0", "score": [1, 0]},
                {**base, "league": "LC", "score": [1, 1], "penalties": [6, 5], "crests": ["a.png", None]},
                {**base, "league": "FAC", "score": [0, 2], "neutral": True, "extra_time": True}]
    _, shootout, final = pack.pack_teams(schedule, [], [], set())["B"]["matches"]
    assert (shootout["competition"], shootout["venue"], shootout["penalties"]) == ("Carabao Cup", "A", [5, 6])
    assert shootout["crest"] == "a.png" and "crest" not in final  # the opponent's
    assert (final["venue"], final["score"], final["extra_time"]) == ("N", [2, 0], True)


def test_a_name_that_is_already_written_out_stays():
    assert pack.with_full_names("AC Milan, Milan, Betis and Real Betis") == "AC Milan, AC Milan, Real Betis and Real Betis"
