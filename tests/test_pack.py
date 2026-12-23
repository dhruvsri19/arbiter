import json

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
    plan = {"id": "CL_Bodo/Glimt_Ath-Madrid", "headline": "H", "teaser": "T",
            "teams": [{"tactics": {"approach": {"name": "Sit in"}}}, {"tactics": None}]}
    (tmp_path / "gameplans.json").write_text(json.dumps({"plans": [plan]}))
    (tmp_path / "matches").mkdir()
    (tmp_path / "matches" / "E0_Old_Match.json").write_text("{}")
    assert pack.main(["--data", str(tmp_path)]) == 0  # lineups.json is missing, which is fine
    assert [f.name for f in (tmp_path / "matches").iterdir()] == ["CL_Bodo-Glimt_Ath-Madrid.json"]
    match = json.loads((tmp_path / "matches" / "CL_Bodo-Glimt_Ath-Madrid.json").read_text())
    assert match["plan"]["headline"] == "H" and match["fixture"]["away"] == "Atlético Madrid" and match["lineup"] is None and match["fixture"]["score_map"] == [[1]]
    page = (site / "CL_Bodo-Glimt_Ath-Madrid.html").read_text()
    assert not (site / "E0_Old_Match.html").exists()
    assert 'data-match="CL_Bodo-Glimt_Ath-Madrid"' in page and "<title>Bodø/Glimt 0–1 Atlético Madrid? " in page
    assert 'og:description" content="T"' in page
    entry = json.loads((tmp_path / "home.json").read_text())["leagues"][0]["fixtures"][0]
    assert entry["approaches"] == ["Sit in", None] and "score_map" not in entry


def test_without_predictions_nothing_is_touched(tmp_path):
    (tmp_path / "home.json").write_text("old")
    assert pack.main(["--data", str(tmp_path)]) == 1
    assert (tmp_path / "home.json").read_text() == "old"


def test_names_are_written_out_in_sentences_but_not_in_ids():
    text = pack.with_full_names({"id": "SP1_Espanol", "text": "Espanol's plan for Ath Madrid; Celta and Celtic."})
    assert text == {"id": "SP1_Espanol", "text": "Espanyol's plan for Atlético Madrid; Celta Vigo and Celtic."}
