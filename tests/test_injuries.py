import json

import pytest

from footy import injuries
from footy.injuries import UNSURE, Squad


@pytest.mark.parametrize("listed, squad, expected", [
    ("V. Lindelof", ["V. Lindelöf"], 0),
    ("J. Gittens", ["J. Bynoe-Gittens"], 0),
    ("M. Odegaard", ["D. Rice", "M. Ødegaard"], 1),
    ("D. O'Shea", ["D. O’Shea"], 0),
    ("I. Thiago", ["Thiago"], 0),
    ("Gabriel Jesus", ["Gabriel"], UNSURE),           # may be two people
    ("Gabriel", ["Gabriel Magalhães"], UNSURE),
    ("J. Murphy", ["Jacob Murphy", "Josh Murphy"], UNSURE),
    ("A. Silva", ["B. Silva"], UNSURE),
    ("Joao Pedro", ["João Gomes"], None),
    ("M. van der Berg", ["M. van de Ven"], None),
    ("R. James", ["C. Palmer"], None)])
def test_names_match_only_when_they_are_sure_to(listed, squad, expected):
    assert injuries.find_player({"id": 9, "name": listed}, dict(enumerate(squad)), False) == expected


def test_ids_settle_it_when_the_source_is_the_same():
    assert injuries.find_player({"id": 7, "name": "Any"}, {7: "Other"}, True) == 7
    assert injuries.find_player({"id": 7, "name": "Same"}, {8: "Same"}, True) is None


def row(name, team, number, match, kind="Missing Fixture", reason="Knee Injury"):
    return {"player": {"id": number, "name": name, "type": kind, "reason": reason},
            "team": {"name": team}, "fixture": {"id": match}}


MATCH = {"id": 1, "day": "2026-12-21", "competition": "E0", "home": "Man City", "away": "Man United",
         "home_listed": "Manchester City", "away_listed": "Manchester United"}


def test_the_newest_published_list_counts(tmp_path):
    folder = tmp_path / "injuries"
    folder.mkdir()

    def save(name, *rows):
        (folder / f"{name}.json").write_text(json.dumps(rows))
    save("1_2026-12-19", row("A", "Manchester City", 1, 1))
    save("day_2026-12-21_2026-12-20", row("B", "Manchester United", 2, 1), row("C", "Lille", 3, 77))
    save("1_2026-12-21")  # empty, so not published: the list before it stands
    lists = injuries.load_lists(tmp_path)
    assert lists[1]["asked"] == "2026-12-20" and 77 in lists
    # City have no row on this list, which does not mean that everybody is fit.
    assert list(injuries.team_lists([MATCH], lists)) == ["Man United"]
    save("1", row("D", "Manchester City", 4, 1, kind="Questionable"))
    lists = injuries.team_lists([MATCH], injuries.load_lists(tmp_path))
    assert lists["Man City"][0]["rows"][0]["doubt"] and lists["Man City"][0]["day"] == "2026-12-21"


def test_a_damaged_list_is_skipped_with_a_warning(tmp_path, capsys):
    (tmp_path / "injuries").mkdir()
    (tmp_path / "injuries/1.json").write_text('[{"x": 1}]')
    assert injuries.load_lists(tmp_path) == {} and "unreadable injury list" in capsys.readouterr().err


def news(rows, squads=(), day="2026-12-26", listed_day="2026-12-21", competition="E0"):
    entry = {"day": listed_day, "competition": "E0", "complete": True, "rows": [
        {"id": n, "name": f"P{n}", "doubt": False, "reason": reason} for n, reason in rows]}
    return {item.player: item.status for item in injuries.read_news(
        [entry], list(squads), {1: "P1", 2: "P2"}, True, day, competition, day)}


def test_some_reasons_end_with_the_match_they_were_given_for():
    rows = [(1, "Yellow Cards"), (2, "Loan Agreement")]
    assert news(rows) == {1: "back", 2: "back"}
    assert news(rows, day="2026-12-21") == {1: "out", 2: "out"}
    assert news([(1, "Red Card")]) == {1: "doubt"}             # one match or three?
    assert news([(1, "Red Card")], competition="CL") == {}     # bans stay in their competition


def test_the_lineup_overrules_the_list():
    def squad(day, starters=(), bench=()):
        return Squad(day, frozenset(starters), frozenset(bench))
    assert news([(1, "Knee Injury")], [squad("2026-12-21", bench=[1])]) == {}
    assert news([(1, "Knee Injury")], [squad("2026-12-21"), squad("2026-12-23", bench=[1])]) == {1: "back"}
    assert news([(1, "Knee Injury")], [squad("2026-12-21"), squad("2026-12-23", starters=[1])]) == {}


def after(rows, later, complete=True):
    """{name: status} once a later list is out. rows, later: {name: reason}."""
    entries = [{"day": day, "competition": "E0", "complete": done, "rows": [
        {"id": name, "name": name, "doubt": False, "reason": reason} for name, reason in names.items()]}
        for day, names, done in (("2026-12-19", rows, True), ("2026-12-26", later, complete))]
    return {item.name: item.status for item in injuries.read_news(entries, [], {}, True, "2026-12-26", "E0", "2026-12-25")}


def test_only_a_complete_and_believable_list_clears_players():
    injured = {name: "Calf Injury" for name in "ABC"}
    assert after(injured, {"X": "Illness"}) == {"X": "out", "A": "back", "B": "back", "C": "back"}
    assert after(injured, {"X": "Illness"}, complete=False) == {"X": "out", "A": "out", "B": "out", "C": "out"}
    # Four at once is no miracle, but an unfinished list.
    assert set(after(injured | {"D": "Knock"}, {"X": "Illness"}).values()) == {"out"}
    assert after({"A": "Achilles Tendon Injury"}, {"X": "Illness"}) == {"X": "out", "A": "out"}
    assert after({"A": "Broken Nose"}, {"X": "Illness"}) == {"X": "out", "A": "back"}
    assert after({"A": "Red Card"}, {"X": "Illness"}) == {"X": "out"}


@pytest.mark.parametrize("asked, complete", [("2026-12-23", False), ("2026-12-25", True), ("2026-12-26", True),
                                             (injuries.FINAL, True)])
def test_a_list_is_complete_from_the_day_before(asked, complete):
    assert injuries.is_complete(asked, "2026-12-26") is complete


def test_reasons_read_well():
    assert injuries.because("Knee Injury - ACL") == " with a knee injury (ACL)"
    assert injuries.because("Ankle Injury") == " with an ankle injury"
    assert injuries.because("Achilles Tendon Injury") == " with an Achilles tendon injury"
    assert injuries.because("Thigh Problems") == " with thigh problems"
    assert injuries.because("Surgery") == " after surgery"
    assert injuries.because("Red Card") == " (red card)" and injuries.because("") == ""
