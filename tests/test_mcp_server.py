import json
import sys
from pathlib import Path

import pytest

from footy import mcp_server

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "site" / "data"


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    (tmp_path / "predictions.json").write_text(
        (SAMPLE_DIR / "sample.json").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    (tmp_path / "report.json").write_text(
        (SAMPLE_DIR / "sample_report.json").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    monkeypatch.setenv("MATCHDAY_DATA_DIR", str(tmp_path))
    return tmp_path


def test_get_match_preview_found(data_dir):
    preview = mcp_server.get_match_preview("Aston Villa", "Leeds")
    assert "error" not in preview
    assert preview["home"] == "Aston Villa"
    assert preview["away"] == "Leeds"
    assert preview["league"] == "Premier League"
    assert preview["probs"]["home"] == pytest.approx(0.5312)
    assert len(preview["head_to_head"]) == 1


def test_get_match_preview_accents_and_case(data_dir):
    predictions = json.loads((data_dir / "predictions.json").read_text(encoding="utf-8"))
    predictions["leagues"][1]["fixtures"].append(
        {
            "date": "2026-12-28",
            "time": "20:00",
            "home": "Atlético Madrid",
            "away": "Alavés",
            "probs": {"home": 0.65, "draw": 0.2, "away": 0.15},
            "expected_goals": {"home": 2.0, "away": 0.7},
            "likely_score": {"home": 2, "away": 0, "prob": 0.15},
            "top_scores": [
                {"home": 2, "away": 0, "prob": 0.15},
                {"home": 1, "away": 0, "prob": 0.14},
                {"home": 2, "away": 1, "prob": 0.10},
            ],
            "form": {"home": [], "away": []},
            "head_to_head": [],
        }
    )
    (data_dir / "predictions.json").write_text(
        json.dumps(predictions),
        encoding="utf-8",
    )

    preview = mcp_server.get_match_preview("atletico madrid", "ALAVES")
    assert "error" not in preview
    assert preview["home"] == "Atlético Madrid"
    assert preview["away"] == "Alavés"
    assert [s["home"] for s in preview["top_scores"]] == [2, 1, 2]


def test_get_match_preview_unknown_team(data_dir):
    res = mcp_server.get_match_preview("Unknown FC", "Leeds")
    assert "error" in res
    assert "Aston Villa" in res["available"]
    assert "Leeds" in res["available"]


def test_get_team_form_found_and_accents(data_dir):
    home_form = mcp_server.get_team_form("aston villa")
    assert "error" not in home_form
    assert home_form["team"] == "Aston Villa"
    assert home_form["upcoming_fixture"]["side"] == "home"
    assert len(home_form["form"]) == 1
    assert home_form["form"][0]["opponent"] == "Everton"

    away_form = mcp_server.get_team_form("LEEDS")
    assert "error" not in away_form
    assert away_form["upcoming_fixture"]["side"] == "away"
    assert away_form["form"][0]["opponent"] == "Hull"

    predictions = json.loads((data_dir / "predictions.json").read_text(encoding="utf-8"))
    predictions["leagues"][1]["fixtures"].append(
        {
            "date": "2026-12-28",
            "time": "20:00",
            "home": "Leganés",
            "away": "Sevilla",
            "probs": {"home": 0.3, "draw": 0.3, "away": 0.4},
            "expected_goals": {"home": 1.1, "away": 1.3},
            "likely_score": {"home": 1, "away": 1, "prob": 0.12},
            "form": {
                "home": [
                    {
                        "date": "2026-12-21",
                        "opponent": "Getafe",
                        "venue": "H",
                        "goals_for": 1,
                        "goals_against": 0,
                        "result": "W",
                    }
                ],
                "away": [],
            },
            "head_to_head": [],
        }
    )
    (data_dir / "predictions.json").write_text(json.dumps(predictions), encoding="utf-8")

    accent_form = mcp_server.get_team_form("leganes")
    assert "error" not in accent_form
    assert accent_form["team"] == "Leganés"
    assert accent_form["form"][0]["result"] == "W"


def test_get_team_form_unknown_team(data_dir):
    res = mcp_server.get_team_form("No Such Team")
    assert "error" in res
    assert "Aston Villa" in res["available"]


def test_get_accuracy_found_and_unknown(data_dir):
    by_name = mcp_server.get_accuracy("premier league")
    assert "error" not in by_name
    assert by_name["league_code"] == "E0"
    assert by_name["backtest"]["matches"] == 920
    assert by_name["track_record"]["scored"] == 10

    by_code = mcp_server.get_accuracy("sp1")
    assert "error" not in by_code
    assert by_code["league"] == "La Liga"

    unknown = mcp_server.get_accuracy("Bundesliga")
    assert "error" in unknown
    assert "Premier League" in unknown["available"]


def test_get_example_report_full_and_sections(data_dir):
    full = mcp_server.get_example_report()
    assert "error" not in full
    assert full["match"]["home"] == "Barcelona"
    assert "prediction" in full
    assert "teams" in full

    pred_only = mcp_server.get_example_report("prediction")
    assert list(pred_only.keys()) == ["prediction"]
    assert pred_only["prediction"]["probs"]["home"] == pytest.approx(0.5)

    notes_only = mcp_server.get_example_report("notes")
    assert list(notes_only.keys()) == ["notes"]
    assert notes_only["notes"] == ["Made-up sample data."]

    unknown_sec = mcp_server.get_example_report("nonexistent")
    assert "error" in unknown_sec
    assert "prediction" in unknown_sec["available"]


def test_missing_files_return_error_with_command(tmp_path, monkeypatch):
    monkeypatch.setenv("MATCHDAY_DATA_DIR", str(tmp_path))

    preview = mcp_server.get_match_preview("Aston Villa", "Leeds")
    assert "error" in preview
    assert "python3 -m footy.build" in preview["error"]

    form = mcp_server.get_team_form("Aston Villa")
    assert "error" in form
    assert "python3 -m footy.build" in form["error"]

    accuracy = mcp_server.get_accuracy("Premier League")
    assert "error" in accuracy
    assert "python3 -m footy.build" in accuracy["error"]

    report = mcp_server.get_example_report()
    assert "error" in report
    assert "python3 -m footy.report" in report["error"]


def test_main_without_mcp_prints_install_hint_and_exits(monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "mcp", None)
    monkeypatch.setitem(sys.modules, "mcp.server", None)
    monkeypatch.setitem(sys.modules, "mcp.server.fastmcp", None)

    with pytest.raises(SystemExit) as exc:
        mcp_server.main()

    assert exc.value.code == 1
    captured = capsys.readouterr()
    assert "python3 -m pip install -r requirements-mcp.txt" in captured.err
    assert captured.err.count("\n") == 1
