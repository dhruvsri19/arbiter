"""The plans must be true, specific to the opponent, and never use the future."""
import json
import re

import pandas as pd
import pytest

from footy import gameplan, postmortem, ratings
from footy.gameplan_words import LINKS, MEETINGS, RULES

TEAMS = [f"Team {letter}" for letter in "ABCDEFGHIJKL"]
LEAGUE = {"xg": 1.5, "shots": 14.0, "target": 4.5, "corners": 5.0, "fouls": 12.0, "goals": 1.5, "half": 0.7, "reds": 0.1}


def season():
    """Twelve teams, each playing the others once. Team A is best at everything, Team L worst."""
    matches = []
    for i in range(12):
        for j in range(i + 1, 12):
            home, away = (i, j) if (i + j) % 2 else (j, i)
            row = {"Date": f"{1 + (i * 7 + j) % 28:02}/{9 + (i + j) % 3:02}/2026", "HomeTeam": TEAMS[home], "AwayTeam": TEAMS[away]}
            for (us, them), columns in (((home, away), "FTHG HTHG HxG HS HST HC HF HR"), ((away, home), "FTAG HTAG AxG AS AST AC AF AR")):
                edge = them - us  # positive if this side is the better one
                goals = max(0, 1 + edge // 3)
                values = [goals, goals // 2, max(0.1, 1.5 + edge / 8), 14 + edge, max(0, 5 + edge // 3), max(0, 5 + edge // 2), 12, 0]
                row.update(zip(columns.split(), values))
            matches.append(row)
    return pd.DataFrame(matches)


def fixture(home="Team A", away="Team L", date="2026-12-26"):
    """The forecast follows the alphabet: Team A is the strongest."""
    edge = (ord(away[-1]) - ord(home[-1])) / 12 if home in TEAMS and away in TEAMS else 0
    return {"date": date, "home": home, "away": away, "expected_goals": {"home": 1.5 + edge, "away": 1.5 - edge},
            "likely_score": {"home": 1 + (edge > 0), "away": 1 + (edge < 0), "prob": 0.1},
            "probs": {"home": 0.37 + 0.35 * edge, "draw": 0.26, "away": 0.37 - 0.35 * edge}}


def predictions(*fixtures, code="E0"):
    return {"leagues": [{"code": code, "name": "Premier League", "fixtures": list(fixtures)}]}


@pytest.fixture
def results(monkeypatch):
    """Serve this table instead of the internet. Returns {code: table or an error}."""
    tables = {"E0": season()}

    def load(code, _):
        table = tables.get(code, OSError("no such file"))
        if isinstance(table, Exception):
            raise table
        return ratings.team_rows(table)

    monkeypatch.setattr(gameplan, "load_rows", load)
    return tables


def match(**changes):
    row = {"date": pd.Timestamp("2026-12-13"), "team": "Us", "opponent": "Them", "venue": "H"}
    for name, value in {"goals": (1, 1), "half": (0, 0), "xg": (1.5, 1.5), "shots": (14, 14), "target": (4, 4),
                        "corners": (5, 5), "fouls": (12, 12), "reds": (0, 0), **changes}.items():
        row[f"{name}_for"], row[f"{name}_against"] = value
    return row


# ---------------------------------------------------------------- Verdicts

@pytest.mark.parametrize("changes, verdict", [
    ({"goals": (0, 1), "reds": (1, 0)}, "red card"),
    ({"goals": (1, 2), "half": (1, 0)}, "lead lost"),
    ({"goals": (0, 1), "xg": (0.5, 1.4)}, "too blunt"),
    ({"goals": (0, 1), "xg": (2.4, 0.8)}, "wasteful defeat"),
    ({"goals": (1, 3), "xg": (1.4, 2.8)}, "too open"),
    ({"goals": (0, 3), "xg": (0.6, 2.8)}, "outplayed"),
    ({"goals": (1, 3), "xg": (1.3, 0.8)}, "punished"),
    ({"goals": (1, 2), "xg": (1.4, 1.6)}, "narrow defeat"),
    ({"goals": (1, 2), "xg": (1.5, 2.0), "shots": (9, 15)}, "too open"),
    ({"goals": (1, 0), "xg": (0.6, 1.9)}, "lucky win"),
    ({"goals": (3, 0), "xg": (2.6, 0.4)}, "comfortable win"),
    ({"goals": (3, 0), "xg": (4.9, 0.4)}, "comfortable win"),  # never wasteful
    ({"goals": (3, 0), "xg": (0.9, 1.8)}, "clinical win"),
    ({"goals": (2, 1), "half": (0, 1)}, "turned round"),
    ({"goals": (0, 0), "xg": (2.5, 0.4)}, "wasteful draw"),
    ({"goals": (0, 0), "xg": (0.4, 1.9)}, "lucky point"),
    ({"goals": (3, 3), "half": (0, 2)}, "comeback draw"),
    ({"goals": (1, 0), "xg": (None, None)}, "win"),
])
def test_verdicts_are_told_apart(changes, verdict):
    assert postmortem.judge(match(**changes), LEAGUE) == verdict


def test_every_verdict_can_be_explained():
    for verdict, (_, ways) in postmortem.VERDICTS.items():
        for turn in range(len(ways)):
            for row in (match(), match(goals=(2, 1), reds=(0, 1)), match(xg=(None, None), shots=(None, None), half=(None, None))):
                text = postmortem.explain(row, verdict, turn)
                assert text.endswith(".") and "{" not in text and "None" not in text


def test_shots_are_not_quoted_against_the_verdict():
    row = match(goals=(3, 0), xg=(3.3, 0.8), shots=(14, 14))
    assert "14" not in postmortem.explain(row, "comfortable win", 0)


# ---------------------------------------------------------------- Problems and beaten_by

def test_a_problem_must_be_more_common_than_in_the_league():
    bad = match(goals=(0, 2), half=(0, 1), xg=(0.5, 2.0))
    fine = match(goals=(1, 0), half=(1, 0), xg=(1.6, 1.0))
    found = postmortem.problems([bad] * 6 + [fine] * 4, [bad] + [fine] * 9, LEAGUE)
    assert found and all(problem["count"] == 6 and problem["of"] == 10 for problem in found)
    assert postmortem.problems([bad] * 6 + [fine] * 4, [bad] * 10, LEAGUE) == []


def test_the_same_matches_are_not_reported_as_two_problems():
    bad = match(goals=(0, 2), half=(0, 1), xg=(0.5, 2.0))
    fine = match(goals=(1, 0), xg=(1.6, 1.0))
    assert len(postmortem.problems([bad] * 6 + [fine] * 4, [bad] + [fine] * 9, LEAGUE)) == 1


def test_beaten_by_compares_wins_with_the_rest():
    won, lost = match(goals=(1, 0), corners=(5, 2)), match(goals=(0, 1), corners=(5, 9))
    spreads = {name: 2.0 for name in LEAGUE}
    found = postmortem.beaten_by([won] * 3 + [lost] * 6, spreads, "Rivals", {})
    assert "corners" in found["text"] and "9.0" in found["evidence"] and "2.0" in found["evidence"]
    assert found["sample"] == 3 and "weak evidence" in found["text"]
    assert postmortem.beaten_by([won] * 9 + [lost], spreads, "Rivals", {}) is None


# ---------------------------------------------------------------- Ratings

def test_rank_one_is_best_whichever_way_the_number_runs():
    table = ratings.rate_league(ratings.team_rows(season()))
    assert table["Team A"]["xg_for"]["rank"] == table["Team A"]["xg_against"]["rank"] == 1
    assert table["Team L"]["xg_for"]["rank"] == table["Team L"]["xg_against"]["rank"] == 12
    assert table["Team A"]["xg_against"]["value"] < table["Team L"]["xg_against"]["value"]


def test_only_repeatable_measures_can_drive_a_plan():
    assert all(ratings.can_drive(key) for meeting in MEETINGS.values() for key in (meeting.attack, meeting.defence))
    for key in ("finishing", "accuracy", "conversion", "first_half_against", "red_cards"):
        assert not ratings.can_drive(key)


def test_repeatability_is_measured_within_each_league():
    """Two leagues at different levels, with no pattern inside either: no repeatability."""
    def league(level):
        return [{"team": team, "x": level + (1 if (team % 2) == (half == 0) else 0)}
                for team in range(12) for half in (0, 1)]
    mean = lambda rows: rows[0]["x"]
    correlation, teams = ratings.compare_halves([league(0), league(100)], mean, mean)
    assert correlation == pytest.approx(-1) and teams == 24


# ---------------------------------------------------------------- Whole plans

def test_plans_name_the_opponent_and_rest_on_its_numbers(results):
    plan, = gameplan.build(predictions(fixture()))["plans"]
    assert plan["id"] == "E0_Team-A_Team-L"
    for team, opponent in zip(plan["teams"], ("Team L", "Team A")):
        assert 2 <= len(team["plan"]) <= 4
        assert all(opponent in point["text"] and opponent in point["evidence"] for point in team["plan"])
        assert all(set(point["measures"]) <= set(ratings.MEASURES) for point in team["plan"])
        assert team["matches_used"] == 11 and len(team["last_matches"]) == 10
        dates = [row["date"] for row in team["last_matches"]]
        assert dates == sorted(dates, reverse=True)


def test_plans_change_with_the_opponent(results):
    first, second = gameplan.build(predictions(fixture("Team F", "Team A"), fixture("Team F", "Team L")))["plans"]
    assert {p["title"] for p in first["teams"][0]["plan"]} != {p["title"] for p in second["teams"][0]["plan"]}


def test_evidence_can_be_recomputed(results):
    plan, = gameplan.build(predictions(fixture()))["plans"]
    rows = [row for row in ratings.team_rows(season()) if row["team"] == "Team A"]
    duel = next(duel for duel in plan["duels"] if duel["key"] == "home_xg")
    assert duel["home"]["value"] == pytest.approx(sum(row["xg_for"] for row in rows) / len(rows), abs=0.005)
    assert duel["home"]["rank"] == 1


def test_later_matches_change_nothing(results):
    before = gameplan.build(predictions(fixture(date="2026-11-20")))["plans"]
    later = {**season().iloc[0].to_dict(), "Date": "20/11/2026", "HomeTeam": "Team A", "AwayTeam": "Team L", "FTHG": 0, "FTAG": 9, "AxG": 8.0}
    results["E0"] = pd.concat([season(), pd.DataFrame([later])])
    assert gameplan.build(predictions(fixture(date="2026-11-20")))["plans"] == before


def test_the_duel_edge_never_favours_the_worse_rank(results):
    every = [fixture(home, away) for home in TEAMS for away in TEAMS if home != away]
    plans = gameplan.build(predictions(*every))["plans"]
    assert len(plans) == len(every)
    for duel in (duel for plan in plans for duel in plan["duels"]):
        if duel["edge"] != "even":
            other = "away" if duel["edge"] == "home" else "home"
            assert duel[duel["edge"]]["rank"] < duel[other]["rank"]


def test_text_has_no_gaps_and_no_claims_the_data_cannot_make(results):
    every = [fixture(home, away) for home in TEAMS for away in TEAMS if home != away]
    text = json.dumps(gameplan.build(predictions(*every)))
    assert not re.search(r"[{]\w*[}]|\bnan\b|NaN|None", text)
    words = json.dumps([[str(rule) for rule in table.values()] for table in RULES.values()] + [str(LINKS), str(postmortem.VERDICTS)])
    assert not re.search(r"\b(wing|wide|cross\w*|counter\w*|press(ing)?|through the middle|long balls?|because of)\b", words)


def test_missing_statistics_are_left_out_and_the_rest_is_written(results):
    results["E0"] = season().drop(columns=["HxG", "AxG", "HC", "AC"])
    plan, = gameplan.build(predictions(fixture()))["plans"]
    assert not re.search("xG|corner", json.dumps([team["plan"] for team in plan["teams"]]))
    assert plan["teams"][0]["last_matches"][0]["xg_for"] is None


@pytest.mark.parametrize("lost", ["HTHG HTAG", "HxG AxG", "HS AS", "HST AST", "HC AC", "HF AF", "HR AR", "AC", "HxG", "HTAG",
                                  "HxG AxG HS AS HST AST", "HTHG HTAG HxG AxG HS AS HST AST HC AC HF AF HR AR"])
def test_any_statistic_may_be_missing_from_one_league(results, monkeypatch, lost):
    """Also when a Champions League opponent's league still has it."""
    abroad = season()
    for column in ("HomeTeam", "AwayTeam"):
        abroad[column] = abroad[column].str.replace("Team", "Squadra")
    results["I1"] = abroad.drop(columns=lost.split())
    fixtures = [fixture(home, away.replace("Team", "Squadra")) for home in TEAMS[::3] for away in TEAMS]
    result = gameplan.build(predictions(*fixtures, code="CL"))
    assert not [item for item in result["left_out"] if "could not" in item["reason"] and "worked out" in item["reason"]]
    assert len(result["plans"]) == len(fixtures)
    results["E0"] = season().drop(columns=lost.split())
    result = gameplan.build(predictions(*(fixture(home, away) for home in TEAMS for away in TEAMS if home != away)))
    assert not result["left_out"]


def test_one_broken_fixture_is_left_out_alone(results, tmp_path):
    broken = {key: value for key, value in fixture("Team B", "Team C").items() if key != "probs"}
    result = gameplan.build(predictions(fixture(), broken))
    assert len(result["plans"]) == 1 and "could not be worked out" in result["left_out"][0]["reason"]
    (tmp_path / "gameplans.json").write_text("old")
    code, out = run(tmp_path, predictions(broken))
    assert code == 1 and out.read_text() == "old"


def test_shown_numbers_are_rounded_once():
    rating = {"value": 1.35, "exact": 1.3462, "rank": 3, "of": 20, "below": 17, "average": 1.4349}
    text = ratings.show({"name": "Us", "competition": "La Liga"}, "create {} xG", rating, False)
    assert "1.35 xG" in text and "average 1.43" in text
    table = ratings.rate_league(ratings.team_rows(season()))
    assert all(round(row["exact"], 2) == row["value"] for team in table.values() for key, row in team.items() if key == "xg_for")


def test_only_this_season_is_used(results):
    plan, = gameplan.build(predictions(fixture()))["plans"]
    for team in plan["teams"]:
        assert all(match["date"] >= "2026-07-01" for match in team["last_matches"])
        assert team["last_matches_label"].startswith(f"Last {len(team['last_matches'])} ")


def test_teasers_are_the_right_length_and_varied(results):
    every = [fixture(home, away) for home in TEAMS for away in TEAMS if home != away]
    teasers = [plan["teaser"] for plan in gameplan.build(predictions(*every[::2]))["plans"]]
    assert all(220 <= len(text) <= 340 and "{" not in text for text in teasers)
    assert len(set(teasers)) == len(teasers)
    assert 0 < sum("?" in text for text in teasers) < len(teasers)


def test_blank_cells_and_new_teams(results):
    table = season()
    table.loc[3, ["HxG", "HTHG", "HS"]] = None
    results["E0"] = table
    result = gameplan.build(predictions(fixture(), fixture("Team A", "Newcomers"), fixture(date="2026-09-03")))
    assert len(result["plans"]) == 1
    assert "Newcomers" in result["left_out"][0]["reason"] and len(result["left_out"]) == 2
    json.dumps(result, allow_nan=False)


def test_champions_league_teams_are_found_in_their_own_league(results):
    abroad = season()
    for column in ("HomeTeam", "AwayTeam"):
        abroad[column] = abroad[column].str.replace("Team", "Squadra")
    results["I1"] = abroad
    result = gameplan.build(predictions(fixture("Team A", "Squadra L"), fixture("Team A", "Unknown"), code="CL"))
    plan, = result["plans"]
    assert [team["competition"] for team in plan["teams"]] == ["Premier League", "Serie A"]
    assert "different leagues" in plan["teams"][0]["plan"][0]["text"]
    assert "Unknown" in result["left_out"][0]["reason"]


def european_results():
    """The football-data.org answer, for twelve teams with goals only."""
    return [{"status": "FINISHED", "utcDate": f"2026-{row.Date[3:5]}-{row.Date[:2]}T20:00:00Z",
             "homeTeam": {"name": row.HomeTeam.replace("Team L", "Outsiders")}, "awayTeam": {"name": row.AwayTeam.replace("Team L", "Outsiders")},
             "score": {"fullTime": {"home": row.FTHG, "away": row.FTAG}, "halfTime": {"home": row.HTHG, "away": row.HTAG}}}
            for row in season().itertuples()]


def test_a_team_without_league_statistics_is_compared_in_europe(results, monkeypatch):
    monkeypatch.setattr(gameplan, "load_champions_league", lambda: ratings.champions_league_rows(european_results()))
    plan, = gameplan.build(predictions(fixture("Team A", "Outsiders"), code="CL"))["plans"]
    known, unknown = plan["teams"]
    assert known["competition"] == unknown["competition"] == "Champions League"
    assert known["last_matches_label"] == "Last 10 Premier League matches"  # its own league says more about what went wrong
    assert unknown["last_matches_label"] == "Last 10 Champions League matches"
    assert all(match["xg_for"] is None for match in unknown["last_matches"])
    assert "small sample" in known["plan"][0]["text"] and "xG" not in json.dumps([team["plan"] for team in plan["teams"]])


def test_a_half_time_score_may_be_missing():
    matches = european_results()
    matches[0]["score"]["halfTime"] = {"home": None, "away": None}
    matches[1]["status"] = "TIMED"
    rows = ratings.champions_league_rows(matches)
    assert len(rows) == 2 * (len(matches) - 1)
    assert sum(row["half_for"] is None for row in rows) == 2


# ---------------------------------------------------------------- The command

def run(tmp_path, content):
    source, out = tmp_path / "predictions.json", tmp_path / "gameplans.json"
    source.write_text(json.dumps(content))
    return gameplan.main(["--predictions", str(source), "--out", str(out)]), out


def test_one_league_failing_does_not_stop_the_other(results, tmp_path):
    content = {"leagues": predictions(fixture())["leagues"] + predictions(fixture("Betis", "Celta"), code="SP1")["leagues"]}
    code, out = run(tmp_path, content)
    written = json.loads(out.read_text())
    assert code == 0 and len(written["plans"]) == 1
    assert "could not read La Liga" in written["left_out"][0]["reason"]


def test_total_failure_keeps_the_old_file(results, tmp_path):
    results.clear()
    (tmp_path / "gameplans.json").write_text("old")
    code, out = run(tmp_path, predictions(fixture()))
    assert code == 1 and out.read_text() == "old"


def test_no_fixtures_is_not_an_error(results, tmp_path):
    code, out = run(tmp_path, predictions())
    assert code == 0 and json.loads(out.read_text())["plans"] == []


def test_verdicts_are_short_and_headlines_are_one_sentence(results):
    assert all(2 <= len(words.split()) <= 4 for words, _ in postmortem.VERDICTS.values())
    every = [fixture(home, away) for home in TEAMS for away in TEAMS if home != away]
    for plan in gameplan.build(predictions(*every))["plans"]:
        assert len(re.findall(r"[.?](?= |$)", plan["headline"])) == 1


def test_european_opponents_are_rated_on_shared_measures_only():
    ours, theirs = ({"name": name, "ratings": dict.fromkeys(keys, "rating")}
                    for name, keys in (("A", ("goals_for", "xg_for")), ("B", ("goals_for", "half_for"))))
    teams = gameplan.Sources().on_equal_terms([ours, theirs])
    assert [set(team["ratings"]) for team in teams] == [{"goals_for"}, {"goals_for"}]
    assert "xg_for" in ours["ratings"]  # the league's own ratings stay whole for its other matches


def test_a_european_plan_never_uses_a_number_only_one_side_has(monkeypatch):
    def load(code, _):
        rows = ratings.team_rows(season())
        if code == "I1":  # goals only
            rows = [{**row, "team": row["team"].replace("Team", "Club"), **{key: None for key in row if key[:2] in ("xg", "sh", "ta", "co")}}
                    for row in rows]
        return rows if code in ("E0", "I1") else []

    monkeypatch.setattr(gameplan, "load_rows", load)
    teams, _ = gameplan.Sources().find_teams(("Team A", "Club B"), "CL", "2026-12-26")
    assert "goals_for" in teams[0]["ratings"] and "xg_for" not in teams[0]["ratings"]
    assert "xg_for" in gameplan.Sources().find_teams(("Team A", "Team B"), "E0", "2026-12-26")[0][0]["ratings"]
