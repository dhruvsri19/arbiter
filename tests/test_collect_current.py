"""Requests are scarce: what matters is what we ask for, in what order, and only once."""
import json
import os
from datetime import datetime, timezone
from urllib.error import HTTPError

import pytest

from footy import collect, collect_current, collect_lineups, injuries
from footy.collect import QuotaReached

NOW = datetime(2026, 12, 24, 1, tzinfo=timezone.utc)


@pytest.fixture
def cache(tmp_path, monkeypatch):
    monkeypatch.setattr(collect, "CACHE", tmp_path)
    monkeypatch.setattr(collect_current, "CACHE", tmp_path)
    return tmp_path


class FakeClient:
    """Answers every request, or fails for the paths it is told to."""

    def __init__(self, requests=1000, broken=()):
        self.left, self.broken, self.asked = requests, broken, []

    def get(self, path, **params):
        if self.left <= 0:
            raise QuotaReached("none left")
        self.left -= 1
        self.asked.append(path)
        if path in self.broken:
            raise HTTPError("url", self.broken[path], "no", {}, None)
        return ["answer"]


def listed(number, date, home, away, state="Finished"):
    return {"id": number, "date": f"{date}T15:00:00.000Z", "homeTeam": {"id": home}, "awayTeam": {"id": away},
            "state": {"description": state}}


# Teams 1 and 2 play on 30 December, teams 3 and 4 already on the 26th.
SEASON = [listed(10, "2026-12-01", 1, 2), listed(11, "2026-12-01", 3, 4), listed(12, "2026-12-08", 1, 2),
          listed(13, "2026-12-08", 3, 4), listed(14, "2026-12-30", 1, 2, "Not started"),
          listed(15, "2026-12-26", 3, 4, "Not started")]


def test_every_team_gets_lineups_before_events_and_statistics():
    order = collect_current.download_order(SEASON, NOW)
    assert order == [(13, "lineups"), (12, "lineups"), (11, "lineups"), (10, "lineups"),
                     (13, "events"), (12, "events"), (11, "events"), (10, "events"),
                     (13, "statistics"), (12, "statistics"), (11, "statistics"), (10, "statistics")]


def test_the_list_is_fetched_again_only_when_a_result_is_missing():
    assert collect_current.out_of_date([], NOW)
    assert not collect_current.out_of_date(SEASON, NOW)
    assert collect_current.out_of_date(SEASON, datetime(2026, 12, 26, 18, 1, tzinfo=timezone.utc))
    assert not collect_current.out_of_date(SEASON, datetime(2026, 12, 26, 17, tzinfo=timezone.utc))


def test_an_interrupted_run_carries_on_without_asking_twice(cache):
    jobs = [(f"x/{n}", f"p/{n}", {}) for n in range(4)]
    with pytest.raises(QuotaReached):
        collect_current.download(FakeClient(2), jobs)
    second = FakeClient()
    collect_current.download(second, jobs)
    assert second.asked == ["p/2", "p/3"]


def test_one_bad_match_is_skipped_but_a_broken_service_is_not_hammered(cache, capsys):
    jobs = [(f"x/{n}", f"p/{n}", {}) for n in range(20)]
    client = FakeClient(broken={"p/3": 404})
    collect_current.download(client, jobs)
    assert len(client.asked) == 20 and "skipped x/3" in capsys.readouterr().err
    client = FakeClient(broken={f"q/{n}": 500 for n in range(20)})
    with pytest.raises(HTTPError):
        collect_current.download(client, [(f"y/{n}", f"q/{n}", {}) for n in range(20)])
    assert len(client.asked) == collect_current.MAX_FAILURES
    with pytest.raises(QuotaReached):
        collect_current.download(FakeClient(broken={"p/0": 429}), [("z/0", "p/0", {})])


# ---------------------------------------------------------------- Champions League

def event(number, day, home, away, round_number, status="FT", score=("2", "1")):
    return {"idAPIfootball": str(number), "strEvent": f"{home} vs {away}", "strTimestamp": f"{day}T20:00:00",
            "dateEvent": day, "strHomeTeam": home, "strAwayTeam": away, "intRound": str(round_number),
            "strStatus": status, "intHomeScore": score[0], "intAwayScore": score[1]}


def save_round(cache, number, *events):
    folder = cache / "champions_league"
    folder.mkdir(exist_ok=True)
    (folder / f"round_{number}.json").write_text(json.dumps({"events": events}))


def predictions(*cl, league=()):
    def fixtures(rows):
        return [{"date": day, "home": home, "away": away} for day, home, away in rows]
    return {"leagues": [{"code": "E0", "name": "Premier League", "fixtures": fixtures(league)},
                        {"code": "CL", "name": "Champions League", "fixtures": fixtures(cl)}]}


def test_all_36_champions_league_names_match_the_predictions():
    assert set(collect_lineups.TEAM_NAMES.values()) >= {
        "AEK", "Arsenal", "Aston Villa", "Ath Madrid", "Barcelona", "Bayern Munich", "Betis", "Bodo/Glimt",
        "Club Brugge", "Como", "Dortmund", "FK Shakhtar Donetsk", "Fenerbahce", "Feyenoord", "Galatasaray", "Inter",
        "LASK", "Lens", "Lille", "Liverpool", "Man City", "Man United", "Napoli", "PSV Eindhoven", "Paris SG",
        "Porto", "RB Leipzig", "Real Madrid", "Roma", "SK Slavia Praha", "Sabah FK", "Sp Lisbon", "Stuttgart",
        "Viking", "Villarreal", "ŠK Slovan Bratislava"}
    assert len(collect_lineups.TEAM_NAMES) == len(set(collect_lineups.TEAM_NAMES.values())) == 66
    assert collect_lineups.TEAM_NAMES["Bodø/Glimt"] == "Bodo/Glimt"
    assert collect_lineups.TEAM_NAMES["Sabah Baku"] == "Sabah FK"
    assert collect_lineups.TEAM_NAMES["Slavia Prague"] == "SK Slavia Praha"
    assert collect_lineups.TEAM_NAMES["Slovan Bratislava"] == "ŠK Slovan Bratislava"
    assert collect_lineups.TEAM_NAMES["Shakhtar Donetsk"] == "FK Shakhtar Donetsk"


def test_unknown_names_warn_and_qualifiers_do_not_count(cache, capsys):
    save_round(cache, 1, event(1, "2026-07-08", "Larne", "Drita", 1), event(2, "2026-09-16", "Inter Milan", "New FC", 1))
    fixtures = collect_lineups.load_fixtures(cache)
    assert [f["fixture"]["id"] for f in fixtures] == [2]
    assert fixtures[0]["teams"] == {"home": {"name": "Inter"}, "away": {"name": "New FC"}}
    collect_lineups.load_schedule(cache)
    error = capsys.readouterr().err
    assert "New FC" in error and "Larne" not in error


def test_champions_league_order(cache):
    for number in range(1, 6):
        save_round(cache, number, event(number * 10, f"2026-1{number // 3}-0{number}", "Lille", "Roma", number),
                   event(number * 10 + 1, f"2026-1{number // 3}-0{number}", "LASK", "Arsenal", number),
                   event(number * 10 + 2, f"2026-1{number // 3}-0{number}", "Arsenal", "Liverpool", number))
    coming = predictions(("2027-01-19", "LASK", "Arsenal"), ("2027-01-20", "Lille", "Roma"),
                         league=[("2026-12-26", "Arsenal", "Liverpool")])
    first, rest = collect_lineups.download_order(collect_lineups.load_fixtures(cache), coming)
    assert first == [(n, "lineups") for n in (51, 50, 41, 40, 31, 30)]  # LASK plays sooner than Lille
    assert rest[:4] == [(51, "events"), (50, "events"), (21, "lineups"), (20, "lineups")]
    jobs = first + rest
    assert len(jobs) == len(set(jobs)) == 20  # Arsenal v Liverpool is Highlightly's job
    assert {detail for _, detail in jobs} == {"lineups", "events"}  # nothing reads the statistics


def test_a_round_is_fetched_again_after_a_match_and_daily_before_one(cache, monkeypatch):
    save_round(cache, 6, event(1, "2026-12-08", "Lille", "Roma", 6))
    save_round(cache, 7, event(2, "2027-01-19", "Lille", "Roma", 7, "NS", (None, None)))
    asked = []

    def fetch(competition, number):
        asked.append(number)
        return {"events": None}

    def refresh(day, hour=1):
        asked.clear()
        assert collect_lineups.refresh_rounds(cache, datetime(2027, 1, day, hour, tzinfo=timezone.utc))
        return asked
    monkeypatch.setattr(collect_lineups, "fetch_round", fetch)
    monkeypatch.setattr(collect_lineups, "ROUNDS", {"CL": (1, [6, 7], "champions_league")})
    saved = datetime(2027, 1, 15, 1, tzinfo=timezone.utc).timestamp()
    os.utime(cache / "champions_league/round_7.json", (saved, saved))
    assert refresh(10) == []       # saved later than that, and nothing has been played
    assert refresh(15, 9) == []    # saved today
    assert refresh(16) == [7]      # the kickoff may have moved since
    assert refresh(20) == [7]      # played, but no result yet
    assert len(collect_lineups.read_round(cache, "CL", 7)) == 1  # an empty answer does not replace the list


def test_an_empty_answer_is_asked_again_only_while_the_match_is_recent(cache):
    fixtures = [{"fixture": {"id": 1, "date": "2026-12-23T20:00:00"}}, {"fixture": {"id": 2, "date": "2026-12-08T20:00:00"}}]
    folder = cache / "champions_league" / "lineups"
    folder.mkdir(parents=True)
    for number in (1, 2):
        (folder / f"{number}.json").write_text("[]")
    collect_lineups.forget_empty(cache, fixtures, NOW)
    assert [file.name for file in folder.iterdir()] == ["2.json"]


def test_a_missing_key_skips_that_source_with_a_message(cache, capsys):
    assert collect_lineups.main([]) == 0
    output = capsys.readouterr().out
    assert "No HIGHLIGHTLY_KEY" in output and "No API_FOOTBALL_KEY" in output


# ---------------------------------------------------------------- Injury lists

def match(number, day, home, away, played=False):
    return {"id": number, "competition": "E0", "kickoff": f"{day}T15:00:00", "day": day, "played": played,
            "home": home, "away": away, "home_listed": home, "away_listed": away}


SCHEDULE = [match(1, "2026-12-13", "Leeds", "Hull", True), match(2, "2026-12-20", "Leeds", "Elche", True),
            match(3, "2026-12-23", "Hull", "Chelsea", True), match(4, "2026-12-26", "Leeds", "Hull"),
            match(5, "2026-12-30", "Leeds", "Chelsea")]


def test_injury_lists_wanted_by_day_then_latest_then_coming():
    assert [params["date"] for _, _, params in injuries.day_jobs(SCHEDULE, NOW)] == ["2026-12-23"]
    teams = {"Leeds", "Hull", "Chelsea", "Elche"}
    assert [name for name, _, _ in injuries.match_jobs(SCHEDULE, {}, teams, NOW)] == [
        "injuries/3", "injuries/2", "injuries/4_2026-12-24"]
    known = {3: {"asked": "2026-12-24", "rows": []}, 2: {"asked": "2026-12-18", "rows": []}}
    assert [name for name, _, _ in injuries.match_jobs(SCHEDULE, known, teams, NOW)] == [
        "injuries/2", "injuries/4_2026-12-24"]  # match 2 was only asked for before it was played


def test_the_daily_run_asks_for_days_first_and_lineups_before_single_lists(cache, monkeypatch):
    client = FakeClient()
    client.get = lambda path, **params: client.asked.append((path, *params.values())) or []
    monkeypatch.setattr(collect, "Client", lambda key, most: client)
    monkeypatch.setattr(collect_lineups, "refresh_rounds", lambda cache, now: True)
    monkeypatch.setattr(collect_lineups, "load_schedule", lambda cache: SCHEDULE)
    save_round(cache, 6, event(9, "2026-12-08", "Lille", "Roma", 6))
    coming = predictions(("2027-01-19", "Lille", "Roma"), league=[("2026-12-26", "Leeds", "Hull")])
    assert collect_lineups.run_api_football("key", 95, coming, NOW)
    assert client.asked == [("injuries", "2026-12-23"), ("fixtures/lineups", 9), ("injuries", 3), ("injuries", 2),
                            ("injuries", 4), ("fixtures/events", 9)]


def test_statistics_are_wanted_for_the_whole_season():
    season = [listed(n, f"2026-{9 + n // 28:02}-{n % 28 + 1:02}", 1, 2) for n in range(15)]
    order = collect_current.download_order(season, NOW)
    assert sum(detail == "lineups" for _, detail in order) == collect_current.MATCHES_PER_TEAM
    assert sum(detail == "statistics" for _, detail in order) == 15
