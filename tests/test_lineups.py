import json

import pytest

from footy import lineups

FOUR_THREE_THREE = [("G", "1:1")] + [("D", f"2:{n}") for n in range(1, 5)] + \
                   [("M", f"3:{n}") for n in range(1, 4)] + [("F", f"4:{n}") for n in range(1, 4)]
SHAPES = {"4-3-3": FOUR_THREE_THREE,
          "3-5-2": [("G", "1:1")] + [("D", f"2:{n}") for n in range(1, 4)] + [("M", f"3:{n}") for n in range(1, 6)]
          + [("F", f"4:{n}") for n in range(1, 3)]}
BENCH = [(12, "G"), (13, "D"), (14, "M"), (15, "F")]


def row(number, position, grid=None):
    return {"player": {"id": number, "name": f"P{number}", "pos": position, "grid": grid}}


def side(team, shape="4-3-3", swaps=None, bench=BENCH, grid=True):
    """Team 1's usual eleven is 101 to 111, in the order of the grid. swaps: {who is out: who is in}."""
    base, swaps = team * 100, swaps or {}
    starters = [row(base + swaps.get(n, n), p, place if grid else None) for n, (p, place) in enumerate(SHAPES[shape], 1)]
    return {"team": {"id": team}, "formation": shape, "startXI": starters,
            "substitutes": [row(base + n, p) for n, p in bench]}


def event(kind, team, minute, player=None, assist=None, detail=""):
    return {"type": kind, "detail": detail, "team": {"id": team}, "time": {"elapsed": minute, "extra": None},
            "player": {"id": player}, "assist": {"id": assist}}


def fixture(number, day, score=(1, 0), home="Us", away="Them"):
    return {"fixture": {"id": number, "date": f"{day}T19:00:00", "status": {"short": "FT"}},
            "league": {"season": 2026}, "teams": {"home": {"name": home}, "away": {"name": away}},
            "goals": {"home": score[0], "away": score[1]}}


def source(*ours, events=None, scores=None, competition="Premier League"):
    """One match a week for each of our lineups. events: {match number: its events}."""
    fixtures = [fixture(n, f"2026-12-{n:02d}", (scores or {}).get(n, (1, 0))) for n in range(1, len(ours) + 1)]
    return lineups.load_source("Test", competition, fixtures,
                               lambda n: (ours[n - 1] and [ours[n - 1], side(2)], (events or {}).get(n)))


def eleven(entry):
    return {(p["line"], p["slot"]): p["name"] for p in entry["players"]}


def suggest(src, day="2026-12-20", ban=True):
    return lineups.suggest(src, "Us", "home", day, ban)


def test_a_settled_side_is_repeated_in_the_same_places():
    entry = suggest(source(*[side(1)] * 5))
    assert eleven(entry) == {tuple(map(int, place.split(":"))): f"P{100 + n}"
                             for n, (_, place) in enumerate(FOUR_THREE_THREE, 1)}
    assert [p["position"] for p in entry["players"]] == list("GDDDDMMMFFF")
    assert {(p["starts"], p["of"]) for p in entry["players"]} == {(5, 5)}
    assert [m["changes"] for m in entry["matches"]] == [0, 0, 0, 0, None]
    assert entry["matches"][0]["date"] == "2026-12-05" and entry["contests"] == []


def test_a_new_formation_still_gives_eleven_unique_places():
    entry = suggest(source(side(1), side(1, "3-5-2"), side(1, "3-5-2", {4: 13, 9: 14})))
    sizes = [sum(p["line"] == line for p in entry["players"]) for line in range(1, 5)]
    assert entry["formation"] == "3-5-2" and sizes == [1, 3, 5, 2]
    assert len(set(eleven(entry))) == 11 and len({p["name"] for p in entry["players"]}) == 11


def test_a_midfielder_does_not_become_a_defender():
    # Four midfielders share three places, and the usual centre-back (116) is sent
    # off. 113 has never started, but he is a defender and the spare midfielder is not.
    games = [side(1, swaps={3: 16, 6: 14}), side(1, swaps={3: 16, 7: 14}), side(1, swaps={3: 16, 8: 14}),
             side(1, swaps={3: 16})]
    events = {4: [event("Goal", 1, 10, 109), event("Card", 1, 80, 116, detail="Red Card")]}
    entry = suggest(source(*games, events=events))
    assert {p["name"] for p in entry["players"] if p["position"] == "D"} == {"P102", "P113", "P104", "P105"}


def test_lineups_alone_are_enough_and_goals_need_not_be_known():
    entry = suggest(source(side(1), side(1), side(1), scores={2: (4, 3)}))
    assert len(entry["players"]) == 11 and entry["confidence"] == "fair"
    assert "Red cards in the latest match are not known" in entry["confidence_reason"]


@pytest.mark.parametrize("count, confidence", [(1, "low"), (2, "low"), (3, "fair"), (5, "good")])
def test_confidence_follows_the_evidence(count, confidence):
    goal = {n: [event("Goal", 1, 10, 109)] for n in range(1, count + 1)}
    src = source(*[side(1)] * count, events=goal)
    assert suggest(src, day=f"2026-12-{count + 3:02d}")["confidence"] == confidence
    assert suggest(src, day="2027-01-30")["confidence"] != "good"


def test_only_earlier_matches_count():
    src = source(side(1), side(1, swaps={9: 15}), side(1, swaps={9: 15}))
    assert "P109" in eleven(suggest(src, day="2026-12-02")).values()
    assert suggest(src, day="2026-12-01") == "no lineups downloaded yet"


def test_a_red_card_rules_a_player_out_of_the_next_match_only():
    events = {3: [event("Goal", 1, 10, 109), event("Card", 1, 80, 106, detail="Red Card")]}
    games = [side(1, swaps={7: 14}), side(1), side(1)]
    entry = suggest(source(*games, events=events))
    assert "P106" not in eleven(entry).values() and "P114" in eleven(entry).values()
    assert entry["absent"] == [{"name": "P106", "reason": "sent off against Them on 2026-12-03, "
                                                         "which normally brings a ban"}]
    assert entry["advice"][0]["title"] == "Cover for P106" and "P114 comes into" in entry["advice"][0]["text"]
    assert "P106" in eleven(suggest(source(*games, events=events), ban=False)).values()


def test_a_regular_missing_from_two_squads_is_left_out_without_a_made_up_injury():
    entry = suggest(source(side(1), side(1), side(1), side(1, swaps={2: 13}, bench=[]), side(1, swaps={2: 13}, bench=[])))
    assert "P102" not in eleven(entry).values()
    assert "the data does not say why" in entry["absent"][0]["reason"]


def test_close_calls_name_who_nearly_got_in():
    entry = suggest(source(side(1), side(1, swaps={11: 15}), side(1), side(1, swaps={11: 15})))
    assert entry["contests"] == [{"position": "F", "pick": "P115", "pick_starts": 2, "other": "P111", "other_starts": 2}]


def test_a_substitute_with_two_goal_involvements_is_mentioned():
    def scored(assist=None):
        return [event("subst", 1, 60, 109, 115), event("Goal", 1, 70, 115, assist)]
    advice = suggest(source(*[side(1)] * 4, events={1: scored(), 3: scored()}))["advice"]
    assert [a["title"] for a in advice if "longer look" in a["title"]] == ["Give P115 a longer look"]
    advice = suggest(source(*[side(1)] * 4, events={1: scored()}))["advice"]  # once is not a pattern
    assert not [a for a in advice if "longer look" in a["title"]]


def test_formation_advice_needs_three_matches_of_each_and_a_clear_gap():
    games = [side(1), side(1, "3-5-2")] * 3
    lost = {n: (0, 1) for n in (2, 4, 6)}
    advice = {a["title"]: a for a in suggest(source(*games, scores=lost))["advice"]}
    assert advice["Think again about the 4-3-3"]["evidence"].startswith("3.0 points a match in 3 matches against 0.0 in 3.")
    assert not any("the 4-3-3" in a["title"] for a in suggest(source(*games[:5], scores=lost))["advice"])
    assert not any("the 4-3-3" in a["title"] for a in suggest(source(*games))["advice"])


def test_changes_are_unknown_when_the_match_between_is_missing():
    entry = suggest(source(side(1), None, side(1, swaps={2: 13}), side(1)))
    assert [m["changes"] for m in entry["matches"]] == [1, None, None]


def test_without_places_it_still_names_eleven():
    entry = suggest(source(*[side(1, grid=False)] * 3))
    assert sorted(p["name"] for p in entry["players"]) == sorted(f"P{n}" for n in range(101, 112))
    assert entry["players"][0]["name"] == "P101"


def test_a_match_with_its_teams_the_wrong_way_round_is_left_out(capsys):
    fixtures = [fixture(n, f"2026-12-0{n}") for n in (1, 2, 3)]
    src = lineups.load_source("Test", "X", fixtures,
                              lambda n: ([side(2), side(1)] if n == 3 else [side(1), side(2)], None))
    assert [g.match.id for g in src.games] == [1, 2]
    assert "unclear teams" in capsys.readouterr().err


def predictions():
    def league(code, name, *fixtures):
        return {"code": code, "name": name, "fixtures": [{"date": d, "home": h, "away": a} for d, h, a in fixtures]}
    return {"leagues": [league("E0", "Premier League", ("2026-12-26", "Us", "Them"), ("2026-12-29", "Them", "Typo")),
                        league("CL", "Champions League", ("2027-01-19", "Us", "Abroad"))]}


def test_the_whole_file(capsys):
    empty = lineups.Source("Test", "Champions League", [], [])
    abroad = lineups.load_source("API-Football", "Champions League", [fixture(9, "2026-12-08", home="Abroad", away="Other")],
                                 lambda n: ([side(1), side(2)], None))
    sources = {"E0": source(*[side(1)] * 3), "SP1": empty, "CL": abroad}
    result = lineups.build(predictions(), sources)
    first, second, third = result["lineups"]
    assert first["id"] == "E0_Us_Them" and [t["name"] for t in first["teams"]] == ["Us", "Them"]
    assert second["teams"][1] is None and result["left_out"] == [
        {"id": "E0_Them_Typo", "team": "Typo", "reason": "no lineups downloaded yet"}]
    assert "'Typo'" in capsys.readouterr().err  # a name we cannot match is never silent
    # An English team keeps its own league's lineups in Europe; the others use the European ones.
    assert [t["source"] for t in third["teams"]] == ["Test", "API-Football"]
    assert third["teams"][1]["confidence"] == "low"


def test_nothing_downloaded_is_not_an_error(tmp_path):
    (tmp_path / "p.json").write_text(json.dumps(predictions()))
    out = tmp_path / "out.json"
    assert lineups.main(["--predictions", str(tmp_path / "p.json"), "--out", str(out), "--cache", str(tmp_path)]) == 0
    written = json.loads(out.read_text())
    assert written["lineups"] == [] and len(written["left_out"]) == 6


def test_the_check_only_uses_the_past():
    settled = lineups.check(source(*[side(1)] * 5), 1)
    assert settled == {"lineups": 8, "right_of_11": 11, "same_as_last_right": 11, "formation_right": 1}
    changed = lineups.check(source(side(1), side(1, swaps={2: 13, 3: 16})), 1)
    assert changed["right_of_11"] == 10  # nobody could have known, so 9 of 11 for us and 11 for them
