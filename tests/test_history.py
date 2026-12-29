import json

import pandas as pd

from footy import history
from footy.ratings import STATISTICS


def played(day, home, away, score, half=(0, 0), league="E0"):
    return {"league": league, "date": f"2026-10-{day:02}", "kickoff": f"2026-10-{day:02}T14:00:00Z", "status": "played",
            "home": home, "away": away, "score": list(score), "half": list(half) if half else None}


def statistics(match, xg, shots, date="2026-01-01"):
    """The two rows that the results files give for a match."""
    rows = []
    for venue, team, opponent, order in (("H", "home", "away", 1), ("A", "away", "home", -1)):
        row = {f"{name}_{side}": None for name in STATISTICS for side in ("for", "against")}
        for name, numbers in (("goals", match["score"]), ("half", match["half"]), ("xg", xg), ("shots", shots)):
            row[f"{name}_for"], row[f"{name}_against"] = numbers[::order]
        rows.append(row | {"date": pd.Timestamp(date), "team": match[team], "opponent": match[opponent], "venue": venue})
    return rows


SEASON = [played(day, "A", f"T{day}", (1, 1)) for day in range(1, 7)] + [played(20, "A", "B", (0, 2), (0, 1))]
ROWS = [row for match in SEASON[:-1] for row in statistics(match, (1.0 + .1 * (match["date"][-1] in "135"), 1.0), (10, 10))] \
    + statistics(SEASON[-1], (0.3, 2.9), (3, 22))


def last(matches):
    return next(match for match in matches if match["away"] == "B")


def test_both_sides_of_a_match_are_told():
    match = last(history.make_history(SEASON, lambda code: ROWS)["matches"])
    assert match["id"] == "E0_A_B_2026-10-20" and match["kickoff"] == "2026-10-20T14:00:00Z"
    assert match["score"] == [0, 2] and match["half"] == [0, 1]
    assert match["numbers"] == {"xg": [0.3, 2.9], "shots": [3, 22]}
    home, away = match["sides"]
    assert (home["team"], home["result"], home["verdict"]) == ("A", "L", "Clearly outplayed")
    assert (away["team"], away["result"], away["verdict"]) == ("B", "W", "Deserved win")


def test_usual_is_the_average_of_the_matches_before():
    home, away = last(history.make_history(SEASON, lambda code: ROWS)["matches"])["sides"]
    texts = [point["text"] for point in home["unusual"]]
    assert len(texts) == 2 and any(text.endswith("In the 6 earlier league matches we have this number for, the average was 10.0.") for text in texts)
    assert {"Poorer chances than usual", "More chances allowed than usual", "Fewer shots than usual", "More shots faced than usual"} \
        >= {point["title"] for point in home["unusual"]}
    assert away["unusual"] == []  # its first match: there is nothing to compare with


def test_later_matches_do_not_change_what_was_usual():
    later = played(25, "A", "C", (5, 0))
    rows = ROWS + statistics(later, (6.0, 0.1), (40, 1))
    text = last(history.make_history([*SEASON, later], lambda code: rows)["matches"])["sides"][0]["unusual"][0]["text"]
    assert "the 6 earlier league matches" in text


def test_more_and_fewer_than_usual_and_one_of_something():
    earlier = [{"shots_for": 10, "shots_against": 10, "corners_for": 6} for _ in range(5)]
    row = {f"{name}_{side}": None for name in STATISTICS for side in ("for", "against")}
    spreads = {**dict.fromkeys(STATISTICS), "shots": 3.0, "corners": 2.0}
    earlier = [{**row, **numbers} for numbers in earlier]
    found = history.unusual({**row, "shots_for": 20, "corners_for": 1}, earlier, spreads)
    assert [point["title"] for point in found] == ["More shots than usual", "Fewer corners than usual"]
    assert found[1]["text"].startswith("They won 1 corner. In the 5 earlier")
    assert history.unusual({**row, "shots_for": 20}, earlier[1:], spreads) == []  # too few to know what is usual


def test_a_red_card_without_xg_leaves_no_gap_in_the_sentence():
    for score in ((0, 2), (2, 0)):
        match = played(20, "A", "B", score)
        rows = statistics(match, (None, None), (None, None))
        rows[0].update(reds_for=1, reds_against=0)
        rows[1].update(reds_for=0, reds_against=1)
        home, away = history.make_history([match], lambda code: rows)["matches"][0]["sides"]
        assert home["verdict"] in ("A man down", "Won despite red card")
        assert f"{score[0]}-{score[1]}; there is no xG" in home["why"] and "?" not in home["why"] + away["why"]


def test_the_schedule_decides_the_day_and_the_score():
    wrong = played(20, "A", "B", (3, 2), (0, 1))  # corrected since: the statistics may belong to something else
    match = last(history.make_history([*SEASON[:-1], wrong], lambda code: ROWS)["matches"])
    assert match["date"] == "2026-10-20" and match["score"] == [3, 2] and match["numbers"] == {}
    assert "there is no xG" in match["sides"][0]["why"] or "half-time" in match["sides"][0]["why"]


def test_europe_has_goals_only_and_two_meetings_stay_apart():
    twice = [played(1, "A", "B", (1, 0), None, "CL"), played(9, "A", "B", (0, 3), None, "CL")]

    def read(code):
        raise AssertionError("no statistics to read")
    matches = history.make_history(twice, read)["matches"]
    assert [(m["id"], m["sides"][0]["result"], m["half"], m["numbers"]) for m in matches] == [
        ("CL_A_B_2026-10-09", "L", None, {}), ("CL_A_B_2026-10-01", "W", None, {})]


def test_cups_have_no_analysis():
    assert history.make_history([played(1, "A", "B", (1, 0), None, "LC")], None) == {"matches": []}


def test_without_a_schedule_nothing_is_written(tmp_path):
    history.write_history(tmp_path / "schedule.json", tmp_path / "history.json", None)
    assert not list(tmp_path.iterdir())
    (tmp_path / "schedule.json").write_text(json.dumps({"matches": SEASON}))
    history.write_history(tmp_path / "schedule.json", tmp_path / "history.json", lambda code: ROWS)
    assert len(json.loads((tmp_path / "history.json").read_text())["matches"]) == 7
