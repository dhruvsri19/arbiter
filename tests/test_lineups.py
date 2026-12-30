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
    assert entry["absent"] == [{"name": "P106", "reason": "sent off against Them on 3 December, "
                                                         "which normally brings a ban"}]
    assert entry["advice"][0]["title"] == "Cover for P106" and "P114 comes into" in entry["advice"][0]["text"]
    assert "P106" in eleven(suggest(source(*games, events=events), ban=False)).values()


def test_a_regular_missing_from_two_squads_is_left_out_without_a_made_up_injury():
    entry = suggest(source(side(1), side(1), side(1), side(1, swaps={2: 13}, bench=[]), side(1, swaps={2: 13}, bench=[])))
    assert "P102" not in eleven(entry).values()
    assert "the data does not say why" in entry["absent"][0]["reason"]


def injury_list(day, *rows, competition="E0", complete=True):
    """rows: (name, reason) or (name, reason, True) for a doubt. The list's own ids are not ours."""
    return {"day": day, "competition": competition, "complete": complete, "rows": [
        {"id": f"api {name}", "name": name, "team": "Us", "doubt": bool(doubt), "reason": reason}
        for name, reason, *doubt in rows]}


def with_news(src, *lists, day="2026-12-14", competition="E0", today="2026-12-13"):
    return lineups.suggest(src, "Us", "home", day, True, lists, competition, today)


def test_a_player_listed_out_is_not_picked_and_the_news_says_which_match():
    src = source(side(1), side(1), side(1), side(1, swaps={2: 13}, bench=[]))
    entry = with_news(src, injury_list("2026-12-04", ("P102", "Knee Injury")))
    assert "P102" not in eleven(entry).values() and entry["news_as_of"] == "2026-12-04"
    assert entry["news"] == [{
        "name": "P102", "status": "out", "reason": "Knee Injury", "as_of": "2026-12-04", "starts": 3, "of": 4,
        "text": "P102, a regular before his knee injury, was out on 4 December. He may have recovered since."}]
    assert entry["absent"] == [{"name": "P102", "reason": "knee injury, listed as out for the match on 4 December"}]
    coming = with_news(src, injury_list("2026-12-14", ("P102", "Knee Injury")))
    assert coming["news"][0]["text"] == "P102, a regular before his knee injury, is out for this match."


def test_a_doubt_is_picked_and_marked_only_if_he_is_a_clear_first_choice():
    src = source(side(1), side(1), side(1), side(1, swaps={9: 15}))
    doubts = injury_list("2026-12-14", ("P102", "Ankle Injury", True), ("P115", "Knock", True))
    entry = with_news(src, doubts)
    marked = [p["name"] for p in entry["players"] if p.get("doubt")]
    assert marked == ["P102"] and "P115" not in eleven(entry).values()
    assert "We still pick him" in entry["news"][0]["text"] and "We leave him out" in entry["news"][1]["text"]


def missing(number, instead):
    return side(1, swaps={number: instead}, bench=[(12, "G")])


OTHERS_ONLY = injury_list("2026-12-14", ("Other", "Illness"))  # a complete list that no longer names the player


def test_a_regular_who_missed_one_match_comes_straight_back_in():
    src = source(side(1), side(1), side(1), side(1), missing(2, 13))
    entry = with_news(src, injury_list("2026-12-05", ("P102", "Knee Injury")), OTHERS_ONLY)
    assert "P102" in eleven(entry).values() and entry["absent"] == []
    news = entry["news"][0]
    assert news["status"] == "back" and "is not on the list for the match on 14 December" in news["text"]
    assert "He is a regular, so we put him straight back in for P113." in news["text"]


def test_a_regular_back_from_a_longer_injury_has_to_start_a_match_first():
    absent = missing(2, 13)
    lists = injury_list("2026-12-05", ("P102", "Knee Injury")), OTHERS_ONLY
    on_the_bench = side(1, swaps={2: 13}, bench=[(12, "G"), (2, "D")])
    for games in ([absent, absent], [absent, absent, on_the_bench]):
        entry = with_news(source(*[side(1)] * 4, *games), *lists)
        assert "P102" not in eleven(entry).values() and "P113" in eleven(entry).values()
        assert [(c["pick"], c["other"]) for c in entry["contests"]] == [("P113", "P102")] and entry["absent"] == []
        assert entry["news"][0]["status"] == "back"
        assert "missed 2 matches or more often begins on the bench, so we wait until he has started again." in entry["news"][0]["text"]
    entry = with_news(source(*[side(1)] * 4, absent, absent, side(1)), *lists)
    assert "P102" in eleven(entry).values() and "P102" not in {n["name"] for n in entry["news"]}


def test_a_rest_or_a_ban_is_not_a_long_injury():
    absent = missing(2, 13)
    entry = with_news(source(*[side(1)] * 4, absent, absent), injury_list("2026-12-06", ("P102", "Yellow Cards")))
    assert "P102" in eleven(entry).values() and entry["news"][0]["status"] == "back"


@pytest.mark.parametrize("reason", ["Red Card", "National selection"])
def test_a_longer_ban_that_has_ended_is_not_a_long_injury(reason):
    lists = [injury_list(day, ("P102", reason)) for day in ("2026-12-05", "2026-12-06")]
    entry = with_news(source(*[side(1)] * 4, missing(2, 13), missing(2, 13)), *lists, OTHERS_ONLY)
    assert "P102" in eleven(entry).values()


@pytest.mark.parametrize("doubt", [True, False])
def test_being_listed_and_then_on_the_bench_is_not_a_start(doubt):
    bench = side(1, swaps={2: 13}, bench=[(12, "G"), (2, "D")])
    src = source(*[side(1)] * 4, missing(2, 13), missing(2, 13), bench)
    for lists in ([], [OTHERS_ONLY]):
        entry = with_news(src, injury_list("2026-12-07", ("P102", "Knee Injury", doubt)), *lists)
        assert "P102" not in eleven(entry).values() and entry["contests"][0]["other"] == "P102"
        assert "but was back on the bench on 7 December" in next(n["text"] for n in entry["news"] if n["name"] == "P102")


def test_the_only_goalkeeper_is_not_said_to_be_left_out():
    entry = with_news(source(*[side(1, bench=[(13, "D")])] * 4), injury_list("2026-12-05", ("P101", "Knee Injury")), day="2027-01-02")
    assert "P101" in eleven(entry).values() and "nobody else for his place" in entry["news"][0]["text"]


@pytest.mark.parametrize("listed, day", [("2026-12-14", "2026-12-14"), ("2026-12-04", "2026-12-14"), ("2026-12-04", "2026-12-20")])
def test_a_doubtful_regular_who_already_missed_a_match_is_left_out(listed, day):
    src = source(side(1), side(1), side(1), missing(2, 13))  # not in the squad on 4 December
    entry = with_news(src, injury_list(listed, ("P102", "Knock", True)), day=day)
    assert "P102" not in eleven(entry).values() and not any(p.get("doubt") for p in entry["players"])
    assert [(c["pick"], c["other"]) for c in entry["contests"]] == [("P113", "P102")]
    assert entry["news"][0]["status"] == "doubt" and " a doubt " in entry["news"][0]["text"]


def test_an_old_doubt_about_a_player_who_missed_nothing_is_forgotten():
    entry = with_news(source(*[side(1)] * 4), injury_list("2026-12-06", ("P102", "Knock", True), ("Stranger", "Knock", True)), day="2026-12-20")
    assert "P102" in eleven(entry).values() and entry["news"] == []


def test_a_returning_squad_player_is_a_close_call():
    absent = side(1, bench=[(12, "G")])
    src = source(side(1, swaps={2: 13}), side(1), absent, absent, side(1))  # P113: one start, two absences, on the bench again
    entry = with_news(src)
    assert "P113" not in eleven(entry).values() and entry["news_as_of"] is None
    assert entry["contests"][0]["other"] == "P113" and entry["contests"][0]["pick"] == "P102"
    assert entry["news"][0]["text"] == ("P113 was not in the squad on 4 December, but was back on the bench on 5 December. "
                                        "He could come back in for P102, but we wait until he has played again.")


def test_an_empty_or_missing_list_is_never_good_news():
    absent = side(1, swaps={2: 13}, bench=[])
    entry = with_news(source(side(1), side(1), side(1), absent, absent))
    assert entry["news"] == [] and entry["news_as_of"] is None and "P102" not in eleven(entry).values()


def test_an_uncertain_name_is_shown_but_changes_nothing():
    entry = with_news(source(*[side(1)] * 3), injury_list("2026-12-14", ("P102 Smith", "Knee Injury"), ("Newman", "Knee Injury")))
    assert "P102" in eleven(entry).values()
    unsure, unknown = sorted(entry["news"], key=lambda n: n["name"], reverse=True)
    assert unsure["starts"] is None and "our eleven ignores this" in unsure["text"]
    assert unknown["starts"] == 0 and "none of the last 3 squads" in unknown["text"]


def test_a_list_asked_for_too_early_clears_nobody():
    # What really happened: the full list named seven, the early list for the next match named one.
    missing = side(1, swaps={2: 13, 9: 14}, bench=[(12, "G")])
    src = source(side(1), side(1), side(1), missing, missing)
    full = injury_list("2026-12-05", ("P102", "Calf Injury"), ("P109", "Achilles Tendon Injury"), ("Long", "Knee Injury - ACL"))
    early = injury_list("2026-12-14", ("Long", "Jumpers Knee"), complete=False)
    entry = with_news(src, full, early)
    assert not {"P102", "P109"} & set(eleven(entry).values())
    assert {n["name"]: n["status"] for n in entry["news"]} == {"P102": "out", "P109": "out", "Long": "out"}
    assert entry["news_as_of"] == "2026-12-05"
    texts = {n["name"]: n["text"] for n in entry["news"]}
    assert texts["P102"] == "P102, a regular before his calf injury, was out on 5 December. He may have recovered since."
    assert texts["Long"].startswith("Long is still out for this match with a knee injury (ACL).")
    assert "may have recovered" not in texts["P109"]
    assert with_news(src, early)["news_as_of"] is None  # nothing complete, so no claim about the others


def test_after_an_old_list_a_player_is_a_close_call_until_he_is_seen_again():
    out = injury_list("2026-12-04", ("P102", "Knee Injury"), ("P103", "Broken Leg"))
    src = source(side(1), side(1), side(1), side(1, swaps={2: 13, 3: 16}, bench=[(12, "G")]))
    entry = with_news(src, out, day="2027-01-02", competition="CL")  # an injury counts in every competition
    assert not {"P102", "P103"} & set(eleven(entry).values())
    text = {n["name"]: n["text"] for n in entry["news"]}
    assert text["P102"] == ("P102, a regular before his knee injury, was out on 4 December. That was 29 days before "
                            "this match, so he may be fit again. He is not in our eleven for now.")
    assert {n["name"]: n["status"] for n in entry["news"]} == {"P102": "out", "P103": "out"}
    assert "P102" in {c["other"] for c in entry["contests"]} and "P103" not in {c["other"] for c in entry["contests"]}
    assert "may be fit" not in text["P103"]


def test_a_match_without_its_lineup_yet_counts_as_missed():
    # Hurt after the last lineup we have, then listed out for a match we have no lineup of, then off the list.
    entry = with_news(source(*[side(1)] * 3, missing(2, 13)), injury_list("2026-12-08", ("P102", "Knee Injury")), OTHERS_ONLY)
    assert "P102" not in eleven(entry).values() and entry["news"][0]["status"] == "back"


def test_a_match_that_is_still_to_come_is_not_told_in_the_past_tense():
    src = source(*[side(1, swaps={8: 14})] * 2, side(1), side(1, swaps={2: 13}, bench=[(12, "G")]))
    early = injury_list("2026-12-26", ("P102", "Knee Injury"), ("Onana", "Calf Injury"), ("P108", "Knock", True),
                        ("P106", "Yellow Cards"), ("P107", "Red Card"), complete=False)

    def texts(day):
        return {n["name"]: n["text"] for n in with_news(src, early, day=day, today="2026-12-23")["news"]}
    next_one = texts("2026-12-30")
    assert next_one["P102"] == "P102, a regular before his knee injury, is listed as out for the 26 December match."
    assert next_one["Onana"].startswith("Onana is listed as out for the 26 December match with a calf injury.")
    assert next_one["P108"].startswith("P108 is a doubt for the 26 December match with a knock.")
    assert next_one["P106"].startswith("P106 is listed as missing for the 26 December match (yellow cards), "
                                       "but that is for one match only.")
    assert next_one["P107"].startswith("P107 is suspended for the 26 December match (red card).")
    assert "This match is 24 days later, so he may be fit by then." in texts("2027-01-19")["P102"]
    for text in [*next_one.values(), *texts("2027-01-19").values()]:
        assert "recovered since" not in text and " on 26 December" not in text


def test_news_is_short_and_leaves_out_returning_strangers():
    rows = [(f"Name{n}", "Knee Injury") for n in range(9)]
    entry = with_news(source(*[side(1)] * 3), injury_list("2026-12-13", *rows))
    assert len(entry["news"]) == lineups.MAX_NEWS
    entry = with_news(source(*[side(1)] * 3), injury_list("2026-12-12", *rows[:2]),
                      injury_list("2026-12-13", ("Other", "Illness")))
    assert [n["name"] for n in entry["news"]] == ["Other"]


def test_a_player_without_a_number_keeps_one_identity():
    def unnumbered(number):
        lineup = side(1, swaps={2: 77})
        lineup["startXI"][1]["player"].update(id=number, name="Youth")
        return lineup
    entry = suggest(source(unnumbered(None), unnumbered(None), unnumbered(None)))
    assert [(p["starts"], p["of"]) for p in entry["players"] if p["name"] == "Youth"] == [(3, 3)]
    src = source(unnumbered(None), unnumbered(177))  # a real number later on wins
    assert all(177 in lineups.tactics.starter_ids(g.match, "Us") for g in src.games)


def test_one_man_with_two_numbers_is_one_player():
    def listed(number, name, *also):
        lineup = side(1, swaps={2: 77})
        lineup["startXI"][1]["player"].update(id=number, name=name)
        for extra_number, extra_name in also:
            lineup["substitutes"].append({"player": {"id": extra_number, "name": extra_name, "pos": "D", "grid": None}})
        return lineup
    entry = suggest(source(listed(500, "Marcos Llorente"), listed(600, "M. Llorente"), listed(500, "Marcos Llorente")))
    assert [p["starts"] for p in entry["players"] if "Llorente" in p["name"]] == [3]
    # Both in one squad: two brothers, so they stay apart.
    both = source(listed(500, "Marcos Llorente", (600, "M. Llorente")), listed(600, "M. Llorente"))
    assert {500, 600} <= {p for g in both.games for p in lineups.tactics.starter_ids(g.match, "Us")}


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
    return {"generated_at": "2026-12-23T06:00:00Z", "leagues": [league("E0", "Premier League", ("2026-12-26", "Us", "Them"), ("2026-12-29", "Them", "Typo")),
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
