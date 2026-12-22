import pandas as pd

from footy.form import head_to_head, recent_form


def _make_matches(rows):
    df = pd.DataFrame(rows, columns=["date", "season", "home", "away", "home_goals", "away_goals"])
    df["date"] = pd.to_datetime(df["date"])
    return df


def test_recent_form_orders_newest_first_across_seasons_and_limits():
    # Intentionally unsorted across three seasons.
    rows = [
        ("2024-08-10", "2425", "Arsenal", "Chelsea", 2, 0),
        ("2026-09-01", "2627", "Arsenal", "Everton", 1, 1),
        ("2025-11-02", "2526", "Liverpool", "Arsenal", 3, 1),
        ("2026-08-15", "2627", "Chelsea", "Arsenal", 0, 2),
        ("2025-05-01", "2425", "Liverpool", "Chelsea", 4, 0),  # unrelated match
    ] + [
        (f"2025-01-{day:02d}", "2425", "Arsenal", f"Team{day}", 1, 0)
        for day in range(1, 10)
    ]
    matches = _make_matches(rows)

    form = recent_form(matches, "Arsenal")
    assert len(form) == 10
    assert [m["date"] for m in form[:3]] == ["2026-09-01", "2026-08-15", "2025-11-02"]
    assert form[0] == {
        "date": "2026-09-01",
        "opponent": "Everton",
        "venue": "H",
        "goals_for": 1,
        "goals_against": 1,
        "result": "D",
    }
    assert form[1] == {
        "date": "2026-08-15",
        "opponent": "Chelsea",
        "venue": "A",
        "goals_for": 2,
        "goals_against": 0,
        "result": "W",
    }
    assert form[2] == {
        "date": "2025-11-02",
        "opponent": "Liverpool",
        "venue": "A",
        "goals_for": 1,
        "goals_against": 3,
        "result": "L",
    }
    assert all(type(m["goals_for"]) is int and type(m["goals_against"]) is int for m in form)
    assert len(recent_form(matches, "Arsenal", limit=3)) == 3
    assert recent_form(matches, "Arsenal", limit=0) == []


def test_head_to_head_both_grounds_ordering_and_limit():
    rows = [
        ("2022-09-01", "2223", "Arsenal", "Chelsea", 1, 0),
        ("2023-03-01", "2223", "Chelsea", "Arsenal", 2, 2),
        ("2023-10-01", "2324", "Arsenal", "Chelsea", 3, 1),
        ("2024-04-01", "2324", "Chelsea", "Arsenal", 0, 1),
        ("2024-11-01", "2425", "Arsenal", "Chelsea", 1, 1),
        ("2025-04-01", "2425", "Chelsea", "Arsenal", 2, 1),
        ("2025-12-01", "2526", "Arsenal", "Liverpool", 2, 0),
        ("2026-02-01", "2526", "Arsenal", "Chelsea", 4, 0),
    ]
    matches = _make_matches(rows)

    h2h = head_to_head(matches, "Chelsea", "Arsenal")
    assert len(h2h) == 5
    assert [m["date"] for m in h2h] == [
        "2026-02-01",
        "2025-04-01",
        "2024-11-01",
        "2024-04-01",
        "2023-10-01",
    ]
    assert h2h[0] == {
        "date": "2026-02-01",
        "home": "Arsenal",
        "away": "Chelsea",
        "home_goals": 4,
        "away_goals": 0,
    }
    assert all(type(m["home_goals"]) is int and type(m["away_goals"]) is int for m in h2h)
    assert len(head_to_head(matches, "Arsenal", "Chelsea", limit=2)) == 2


def test_unknown_team_returns_empty_lists():
    matches = _make_matches([("2026-08-15", "2627", "Arsenal", "Chelsea", 2, 1)])
    assert recent_form(matches, "Atlantis") == []
    assert head_to_head(matches, "Arsenal", "Atlantis") == []
    assert head_to_head(matches, "Atlantis", "Chelsea") == []

    empty = _make_matches([])
    assert recent_form(empty, "Arsenal") == []
    assert head_to_head(empty, "Arsenal", "Chelsea") == []
