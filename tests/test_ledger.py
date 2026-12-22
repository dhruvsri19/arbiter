import math

import pandas as pd
import pytest

from footy.ledger import COLUMNS, LedgerError, append_ledger, read_ledger, track_record

HEADER = ",".join(COLUMNS)


def _row(
    recorded_at="2026-12-24T06:00:00Z",
    league="E0",
    season="2627",
    date="2026-12-26",
    home="Arsenal",
    away="Chelsea",
    p_home=0.5,
    p_draw=0.3,
    p_away=0.2,
    xg_home=1.6,
    xg_away=1.0,
    score_home=1,
    score_away=1,
):
    return {
        "recorded_at": recorded_at,
        "league": league,
        "season": season,
        "date": date,
        "home": home,
        "away": away,
        "p_home": p_home,
        "p_draw": p_draw,
        "p_away": p_away,
        "xg_home": xg_home,
        "xg_away": xg_away,
        "score_home": score_home,
        "score_away": score_away,
    }


def _matches(rows):
    df = pd.DataFrame(
        rows,
        columns=["date", "season", "home", "away", "home_goals", "away_goals", "result"],
    )
    df["date"] = pd.to_datetime(df["date"])
    return df


def test_missing_ledger_is_empty_and_no_rows_does_not_create_file(tmp_path):
    path = tmp_path / "ledger" / "predictions.csv"
    assert read_ledger(path) == []
    assert append_ledger(path, []) == []
    assert not path.exists()


def test_first_prediction_wins_and_existing_bytes_are_preserved(tmp_path):
    path = tmp_path / "predictions.csv"
    # Hand-crafted existing content with CRLF and unpadded decimals to test byte preservation.
    initial = (
        f"{HEADER}\r\n"
        "2026-12-24T06:00:00Z,E0,2627,2026-12-26,Arsenal,Chelsea,0.5,0.3,0.2,1.60,1.00,1,1\r\n"
    ).encode("utf-8")
    path.write_bytes(initial)

    duplicate = _row(home="Arsenal", away="Chelsea", p_home=0.7, p_draw=0.2, p_away=0.1)
    fresh = _row(home="Liverpool", away="Everton", p_home=0.6, p_draw=0.25, p_away=0.15)
    added = append_ledger(path, [duplicate, fresh])

    assert [ (r["home"], r["away"]) for r in added ] == [("Liverpool", "Everton")]
    after = path.read_bytes()
    assert after.startswith(initial)

    loaded = read_ledger(path)
    assert len(loaded) == 2
    assert loaded[0]["p_home"] == 0.5  # original prediction kept
    assert loaded[1]["home"] == "Liverpool"

    # Running again with the same predictions changes nothing at all.
    assert append_ledger(path, [duplicate, fresh]) == []
    assert path.read_bytes() == after


def test_append_to_file_without_trailing_newline(tmp_path):
    path = tmp_path / "predictions.csv"
    path.write_text(
        f"{HEADER}\n2026-12-24T06:00:00Z,E0,2627,2026-12-26,Arsenal,Chelsea,0.5,0.3,0.2,1.6,1.0,1,1",
        encoding="utf-8",
    )
    added = append_ledger(path, [_row(home="Leeds", away="Hull")])
    assert len(added) == 1
    assert len(read_ledger(path)) == 2


@pytest.mark.parametrize(
    "content",
    [
        "",
        "wrong,header\n",
        ",".join(reversed(COLUMNS)) + "\n",
        f"{HEADER}\n2026-12-24T06:00:00Z,E0,2627\n",
        f"{HEADER}\n2026-12-24T06:00:00Z,E0,2627,2026-12-26,Arsenal,Chelsea,bad,0.3,0.2,1.6,1.0,1,1\n",
        f"{HEADER}\n2026-12-24T06:00:00Z,E0,2627,2026-12-26,Arsenal,Chelsea,-0.1,0.6,0.5,1.6,1.0,1,1\n",
        f"{HEADER}\n2026-12-24T06:00:00Z,E0,2627,2026-12-26,Arsenal,Chelsea,1.1,0.0,0.0,1.6,1.0,1,1\n",
        f"{HEADER}\n2026-12-24T06:00:00Z,E0,2627,2026-12-26,Arsenal,Chelsea,nan,0.5,0.5,1.6,1.0,1,1\n",
        f"{HEADER}\n2026-12-24T06:00:00Z,E0,2627,2026-12-26,Arsenal,Chelsea,0.5,0.2,0.2,1.6,1.0,1,1\n",
        f"{HEADER}\n2026-12-24T06:00:00Z,E0,2627,2026-02-30,Arsenal,Chelsea,0.5,0.3,0.2,1.6,1.0,1,1\n",
        f"{HEADER}\n2026-12-24,E0,2627,2026-12-26,Arsenal,Chelsea,0.5,0.3,0.2,1.6,1.0,1,1\n",
        (
            f"{HEADER}\n"
            "2026-12-24T06:00:00Z,E0,2627,2026-12-26,Arsenal,Chelsea,0.5,0.3,0.2,1.6,1.0,1,1\n"
            "2026-12-25T06:00:00Z,E0,2627,2026-12-26,Arsenal,Chelsea,0.4,0.3,0.3,1.5,1.1,1,1\n"
        ),
    ],
)
def test_damaged_ledger_raises_ledger_error(tmp_path, content):
    path = tmp_path / "predictions.csv"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(LedgerError):
        read_ledger(path)


def test_track_record_hand_worked_metrics_moved_match_and_same_day_exclusion():
    ledger = [
        # Match 1: played strictly after recording day, wins (H)
        _row(
            recorded_at="2026-12-24T06:00:00Z",
            date="2026-12-26",
            home="Arsenal",
            away="Chelsea",
            p_home=0.5,
            p_draw=0.3,
            p_away=0.2,
        ),
        # Match 2: moved from 2026-12-26 to 2026-12-30, ends Draw (D)
        _row(
            recorded_at="2026-12-25T06:00:00Z",
            date="2026-12-26",
            home="Liverpool",
            away="Everton",
            p_home=0.2,
            p_draw=0.2,
            p_away=0.6,
        ),
        # Match 3: played ON the recording day -> must NOT be scored
        _row(
            recorded_at="2026-12-27T06:00:00Z",
            date="2026-12-27",
            home="Leeds",
            away="Hull",
            p_home=0.4,
            p_draw=0.3,
            p_away=0.3,
        ),
        # Match 4: other league -> ignored for E0
        _row(
            recorded_at="2026-12-20T06:00:00Z",
            league="SP1",
            date="2026-12-22",
            home="Barcelona",
            away="Getafe",
        ),
    ]
    matches = _matches([
        ("2026-12-26", "2627", "Arsenal", "Chelsea", 2, 1, "H"),
        ("2026-12-30", "2627", "Liverpool", "Everton", 1, 1, "D"),
        ("2026-12-27", "2627", "Leeds", "Hull", 3, 0, "H"),
    ])

    record = track_record(ledger, matches, "E0")
    assert record["recorded"] == 3
    assert record["scored"] == 2
    assert record["since"] == "2026-12-24"
    # Match 1: (.25 + .09 + .04) = .38, Match 2: (.04 + .64 + .36) = 1.04
    assert record["model"] == {
        "accuracy": 0.5,
        "brier": round((0.38 + 1.04) / 2, 4),
        "log_loss": round(-(math.log(0.5) + math.log(0.2)) / 2, 4),
    }
    assert [r["date"] for r in record["recent"]] == ["2026-12-30", "2026-12-26"]
    assert record["recent"][0] == {
        "date": "2026-12-30",
        "home": "Liverpool",
        "away": "Everton",
        "probs": {"home": 0.2, "draw": 0.2, "away": 0.6},
        "home_goals": 1,
        "away_goals": 1,
        "result": "D",
    }
    assert type(record["recent"][0]["home_goals"]) is int


def test_track_record_recent_capped_at_ten_newest_first():
    ledger = [
        _row(
            recorded_at="2026-10-01T00:00:00Z",
            date=f"2026-10-{day:02d}",
            home=f"Home{day}",
            away=f"Away{day}",
        )
        for day in range(2, 14)  # 12 matches
    ]
    matches = _matches([
        (f"2026-10-{day:02d}", "2627", f"Home{day}", f"Away{day}", 1, 0, "H")
        for day in range(2, 14)
    ])

    record = track_record(ledger, matches, "E0")
    assert record["recorded"] == 12
    assert record["scored"] == 12
    assert len(record["recent"]) == 10
    assert record["recent"][0]["date"] == "2026-10-13"
    assert record["recent"][-1]["date"] == "2026-10-04"
