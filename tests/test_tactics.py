import json

import pytest

from footy import tactics

US, THEM = 1, 2
POSITIONS = "GDDDDMMMFFF"


def player(number, position="M", name=None):
    return {"player": {"id": number, "name": name or f"P{number}", "pos": position}}


def side(team, formation="4-3-3", starters=None, bench=()):
    """Team 1 fields players 101-111 and team 2 fields 201-211, unless told otherwise."""
    starters = starters or [player(team * 100 + i, p) for i, p in enumerate(POSITIONS, 1)]
    return {"team": {"id": team}, "formation": formation, "startXI": starters,
            "substitutes": [player(*b) for b in bench]}


def event(minute, team, kind, detail="", off=None, on=None, extra=None):
    return {"time": {"elapsed": minute, "extra": extra}, "team": {"id": team}, "type": kind,
            "detail": detail, "player": {"id": off, "name": None}, "assist": {"id": on, "name": None}}


def goal(minute, team, detail="Normal Goal", extra=None):
    return event(minute, team, "Goal", detail, extra=extra)


def change(minute, team, off=109, on=120, extra=None):
    return event(minute, team, "subst", "Substitution 1", off, on, extra)


def fixture(number, date, goals, status="FT", home=US, away=THEM, season=2024):
    return {"fixture": {"id": number, "date": f"{date}T19:00:00+00:00", "status": {"short": status}},
            "league": {"season": season},
            "teams": {"home": {"id": home, "name": f"T{home}"}, "away": {"id": away, "name": f"T{away}"}},
            "goals": {"home": goals[0], "away": goals[1]}}


def save(cache, number, lineups=None, events=()):
    # The API sends an empty list when it has no events, so a real match has one.
    events = events or [event(30, THEM, "Card", "Yellow Card", off=205)]
    for kind, content in [("lineups", lineups or [side(US), side(THEM)]), ("events", list(events))]:
        (cache / kind).mkdir(parents=True, exist_ok=True)
        (cache / kind / f"{number}.json").write_text(json.dumps(content))


def load(cache, goals, events, lineups=None, number=1):
    save(cache, number, lineups, events)
    return tactics.load_match(cache, fixture(number, f"2025-01-{number:02}", goals))


def test_substitution_states_counted_by_hand(tmp_path):
    first = load(tmp_path, (2, 1), [
        goal(10, THEM),
        change(50, US), change(50, US, 108, 121),  # losing 0-1, twice
        goal(60, US),
        change(70, US, 107, 122),                  # drawing 1-1
        goal(80, US),
        change(90, US, 106, 123, extra=2),         # winning 2-1, no minutes left
    ])
    second = load(tmp_path, (0, 1), [change(60, US), goal(75, THEM), change(75, THEM, 209, 220)], number=2)
    result = tactics.substitutions([first, second], US, {109: "Off", 120: "On"})
    rows = {row.pop("state"): row for row in result["by_state"]}
    assert result["first_change_minute"] == 55  # mean of 50 and 60
    assert rows["losing"] == {"matches": 1, "substitutions": 2, "first_change_minute": 50,
                              "goals_for_after": 2, "goals_against_after": 0, "minutes_after": 40}
    assert rows["drawing"] == {"matches": 2, "substitutions": 2, "first_change_minute": 65,
                               "goals_for_after": 1, "goals_against_after": 1, "minutes_after": 50}
    assert rows["winning"] == {"matches": 1, "substitutions": 1, "first_change_minute": 90,
                               "goals_for_after": 0, "goals_against_after": 0, "minutes_after": 0}
    assert result["common"] == [{"off": "Off", "on": "On", "times": 2}]


def test_events_in_the_same_minute_keep_their_order(tmp_path):
    match = load(tmp_path, (1, 0), [change(60, US), goal(60, US), change(60, US, 108, 121)])
    states = {row["state"]: row["goals_for_after"]
              for row in tactics.substitutions([match], US, {})["by_state"]}
    assert states == {"drawing": 1, "winning": 0}


def test_no_substitutions(tmp_path):
    result = tactics.substitutions([load(tmp_path, (0, 0), [])], US, {})
    assert result == {"first_change_minute": None, "by_state": [], "common": []}


def test_own_goals_missed_penalties_and_var(tmp_path):
    match = load(tmp_path, (1, 0), [
        goal(20, US, "Own Goal"),  # already listed under the side that benefits
        goal(30, US, "Missed Penalty"), event(40, THEM, "Var", "Goal cancelled")])
    assert match.score(US) == (1, 0) and match.score(THEM) == (0, 1)


def test_stoppage_time_periods_and_order(tmp_path):
    match = load(tmp_path, (3, 1), [
        event(-5, THEM, "Card", "Yellow Card"), goal(15, US), goal(46, THEM),
        goal(45, US, extra=3), goal(90, US, extra=6)])
    periods = {p["period"]: (p["goals_for"], p["goals_against"]) for p in tactics.goals_by_period([match], US)}
    assert periods == {"0-15": (1, 0), "16-30": (0, 0), "31-45": (1, 0),
                       "46-60": (0, 1), "61-75": (0, 0), "76-90": (1, 0)}
    assert [g.team for g in match.goals] == [US, US, THEM, US]


def test_matches_that_cannot_be_trusted_are_left_out_with_a_reason(tmp_path):
    save(tmp_path, 1, events=[goal(5, US)])                                   # score says 2-0
    save(tmp_path, 2, lineups=[side(US, starters=[player(101, "G")]), side(THEM)])  # one starter
    save(tmp_path, 3)
    save(tmp_path, 5)
    (tmp_path / "events" / "5.json").write_text("{broken")
    fixtures = [fixture(1, "2025-01-01", (2, 0)), fixture(2, "2025-01-02", (0, 0)),
                fixture(3, "2025-01-03", (0, 0)), fixture(4, "2025-01-04", (None, None), "ABD"),
                fixture(5, "2025-01-05", (0, 0)), fixture(6, "2025-01-06", (0, 0))]
    matches, left_out = tactics.load_history(tmp_path, fixtures)
    assert [m.id for m in matches] == [3]
    assert [(f["fixture"]["id"], reason) for f, reason in left_out] == [
        (1, "goals in the events do not add up to the final score"), (2, "incomplete lineups")]


def test_players_are_matched_by_id_not_name(tmp_path):
    renamed = [player(100 + i, p, "Kylian Mbappé" if i == 11 else None) for i, p in enumerate(POSITIONS, 1)]
    matches = [load(tmp_path, (0, 0), []),
               load(tmp_path, (0, 0), [], [side(US, starters=renamed), side(THEM)], number=2)]
    result = tactics.rotation(matches, US, {(US, 2): 1}, tactics.names_of(matches))
    assert result["average_changes"] == 0
    assert {"player": "Kylian Mbappé", "starts": 2} in result["most_used"]


def test_rotation_ignores_gaps_in_the_cache(tmp_path):
    matches = [load(tmp_path, (0, 0), []), load(tmp_path, (0, 0), [], number=3)]
    assert tactics.rotation(matches, US, {(US, 3): 2}, tactics.names_of(matches))["average_changes"] is None


def eleven(matches, **options):
    formation, chosen = tactics.predict_lineup(matches, US, **options)
    assert len({number for number, _ in chosen}) == 11
    assert [position for _, position in chosen].count("G") == 1
    return formation, {number for number, _ in chosen}


def test_red_card_leaves_a_player_out(tmp_path):
    bench = [(120, "F"), (121, "G")]
    match = load(tmp_path, (0, 0), [event(80, US, "Card", "Red Card", off=111)],
                 [side(US, bench=bench), side(THEM)])
    assert match.sent_off == {111}
    _, chosen = eleven([match])
    assert 111 not in chosen and 120 in chosen
    # If a later match is missing from the cache, the ban may already be served.
    assert 111 in eleven([match], last_match_is_known=False)[1]


def test_missing_from_recent_squads_and_short_benches(tmp_path):
    without = [player(100 + i, p) for i, p in enumerate(POSITIONS[:-1], 1)] + [player(120, "F")]
    old = [load(tmp_path, (0, 0), [], number=n) for n in range(1, 6)]
    new = [load(tmp_path, (0, 0), [], [side(US, starters=without), side(THEM)], number=n) for n in (6, 7)]
    _, chosen = eleven(old + new)
    assert 111 not in chosen and 120 in chosen
    # Everyone else is unavailable and the bench is empty: still name eleven.
    eleven([load(tmp_path, (0, 0), [event(9, US, "Card", "Red Card", off=101)], number=8)])


def test_formation_follows_recent_use_and_may_be_missing(tmp_path):
    def played(number, formation):
        return load(tmp_path, (0, 0), [], [side(US, formation), side(THEM)], number=number)

    old = [played(n, "4-4-2") for n in range(1, 4)]
    assert tactics.choose_formation(old + [played(n, "4-3-3") for n in range(4, 7)], US) == "4-3-3"
    assert tactics.choose_formation(old + [played(7, None)], US) == "4-4-2"
    unknown = [played(8, None)]
    assert eleven(unknown)[0] is None
    assert tactics.formations(unknown, US)[0]["formation"] == "unknown"


@pytest.mark.parametrize("text", [None, "", "4-3", "4-4-4", "x-y-z"])
def test_unusable_formations(text):
    assert tactics.parse_formation(text) is None


def test_lineup_test_needs_history_and_the_real_previous_match(tmp_path):
    matches = [load(tmp_path, (0, 0), [], number=n) for n in range(1, 8)]
    previous = {(team, n): n - 1 for team in (US, THEM) for n in range(2, 8)}
    assert tactics.lineup_test(matches[:5], previous) is None
    # Matches 6 and 7, for both teams. Nobody rotates, so both methods are perfect.
    assert tactics.lineup_test(matches, previous) == {
        "team_matches": 4, "model_correct": 11, "same_as_last_correct": 11}
    previous[US, 7] = 99  # a match in between is not cached
    assert tactics.lineup_test(matches, previous)["team_matches"] == 3
