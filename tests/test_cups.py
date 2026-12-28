import json
from datetime import datetime, timedelta, timezone

import pytest

from footy import collect, cups
from footy.collect import QuotaReached

NOW = datetime(2026, 12, 28, 18, tzinfo=timezone.utc)
DAY, NEXT_DAY = "2026-12-28", "2026-12-29"


def match(number, date="2026-12-15T20:00:00.000Z", home="Manchester City", away="Small Town", state="Finished",
          score="2 - 1", penalties=None, round="Round of 16"):
    return {"id": number, "date": date, "round": round, "homeTeam": {"id": 1, "name": home}, "awayTeam": {"id": 2, "name": away},
            "state": {"description": state, "score": {"current": score, "penalties": penalties}}}


class FakeClient:
    """Highlightly with one list, newest first."""

    def __init__(self, matches, requests=100):
        self.matches, self.left, self.offsets = matches, requests, []

    def get(self, path, leagueId, season, limit, offset):
        if not self.left:
            raise QuotaReached("none left")
        self.left -= 1
        self.offsets.append(offset)
        return {"data": self.matches[offset:offset + limit], "pagination": {"totalCount": len(self.matches)}}


def season_of(number):
    """Newest first, all in the season."""
    return [match(n, f"{NOW - n * timedelta(hours=12):%Y-%m-%dT%H:%M}:00.000Z") for n in range(number)]


def test_older_pages_are_asked_for_once_and_the_newest_every_day(tmp_path):
    client = FakeClient(season_of(250))
    cups.refresh(client, tmp_path, "CDR", DAY)
    assert client.offsets == [0, 100, 200] and len(cups.load(tmp_path, "CDR")["matches"]) == 250
    cups.refresh(client, tmp_path, "CDR", DAY)
    assert len(client.offsets) == 3
    cups.refresh(client, tmp_path, "CDR", NEXT_DAY)
    assert client.offsets[3:] == [0] and len(cups.load(tmp_path, "CDR")["matches"]) == 250


def test_an_interrupted_list_goes_on_the_next_day_and_is_not_shown_before(tmp_path, capsys):
    with pytest.raises(QuotaReached):
        cups.refresh(FakeClient(season_of(250), 2), tmp_path, "CDR", DAY)
    assert cups.load(tmp_path, "CDR")["next"] == 200 and cups.season(tmp_path, NOW) == []
    assert "no Copa del Rey matches" in capsys.readouterr().err
    client = FakeClient(season_of(250))
    cups.refresh(client, tmp_path, "CDR", NEXT_DAY)
    assert client.offsets == [0, 200] and cups.load(tmp_path, "CDR")["next"] is None


def test_an_empty_page_never_completes_a_list(tmp_path):
    for client in (FakeClient([]), FakeClient(season_of(100))):
        client.get = lambda path, client=client, **params: {**FakeClient.get(client, path, **params), "pagination": {"totalCount": 224}}
        with pytest.raises(ValueError, match="empty page"):
            cups.refresh(client, tmp_path, "CDR", DAY)
        assert cups.load(tmp_path, "CDR")["next"] is not None and cups.season(tmp_path, NOW) == []


def test_the_fa_cup_stops_before_the_rounds_without_our_teams(tmp_path):
    client = FakeClient(season_of(250))
    cups.refresh(client, tmp_path, "FAC", DAY)
    assert client.offsets == [0] and cups.load(tmp_path, "FAC")["next"] is None


def test_a_match_that_left_the_list_goes_and_an_empty_answer_changes_nothing(tmp_path):
    cups.refresh(FakeClient([match(3, "2027-01-05T20:00:00.000Z"), match(2), match(1, "2026-10-01T20:00:00.000Z")]), tmp_path, "LC", DAY)
    cups.refresh(FakeClient([match(4, "2027-01-06T20:00:00.000Z"), match(2), match(1, "2026-10-01T20:00:00.000Z")]), tmp_path, "LC", NEXT_DAY)
    assert set(cups.load(tmp_path, "LC")["matches"]) == {"1", "2", "4"}
    with pytest.raises(ValueError, match="empty page"):
        cups.refresh(FakeClient([]), tmp_path, "LC", "2026-12-30")
    assert set(cups.load(tmp_path, "LC")["matches"]) == {"1", "2", "4"}


def test_one_failing_cup_leaves_the_others_and_the_requests_are_limited(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(collect, "CACHE", tmp_path)
    client = FakeClient(season_of(5))
    whole = client.get

    def get(path, **params):
        if params["leagueId"] == cups.CUPS["FAC"].number:
            raise OSError("down")
        return whole(path, **params)
    client.get = get
    monkeypatch.setattr(cups, "Client", lambda key, most: client)
    assert cups.download("secret", NOW) is False
    assert "no new FA Cup matches: OSError: down" in capsys.readouterr().err
    assert {file.stem for file in tmp_path.glob("highlightly/cups/*.json")} == set(cups.CUPS) - {"FAC"}


def test_a_match_is_read_in_our_words():
    assert cups.read_match("LC", match(1, "2026-12-15T23:30:00.000Z"), NOW) == {
        "league": "LC", "date": "2026-12-15", "kickoff": "2026-12-15T23:30:00Z", "status": "played",
        "home": "Man City", "away": "Small Town", "score": [2, 1], "half": None, "crests": [None, None]}
    assert cups.read_match("EL", match(1, "2026-12-15T23:30:00.000Z"), NOW)["date"] == "2026-12-16"
    assert cups.read_match("LC", match(1, home="Other Town"), NOW) is None


def test_only_crests_from_the_known_address_are_taken():
    found = match(1)
    found["homeTeam"]["logo"], found["awayTeam"]["logo"] = "https://highlightly.net/soccer/images/teams/1.png", "https://other.example/2.png"
    assert cups.read_match("LC", found, NOW)["crests"] == ["https://highlightly.net/soccer/images/teams/1.png", None]


def test_extra_time_penalties_and_neutral_grounds():
    late = cups.read_match("FAC", match(1, state="Finished after extra time", round="Semi-finals"), NOW)
    assert late["extra_time"] and late["neutral"] and "penalties" not in late
    shootout = cups.read_match("LC", match(1, state="Finished after penalties", score="1 - 1", penalties="6 - 5", round="Semi-finals"), NOW)
    assert (shootout["score"], shootout["penalties"]) == ([1, 1], [6, 5]) and not {"neutral", "extra_time"} & set(shootout)
    assert cups.read_match("SSC", match(1), NOW)["neutral"]


@pytest.mark.parametrize("state, date, status, kickoff", [
    ("Not started", "2027-01-12T19:45:00.000Z", "to come", True), ("Not started", "2026-12-28T17:00:00.000Z", "under way", True),
    ("Not started", "2026-12-27T17:00:00.000Z", "no result", True), ("Postponed", "2027-01-12T19:45:00.000Z", "moved", False),
    ("Cancelled", "2026-12-27T17:00:00.000Z", "off", False)])
def test_matches_without_a_result(state, date, status, kickoff):
    found = cups.read_match("LC", match(1, date, state=state, score=None), NOW)
    assert (found["status"], bool(found["kickoff"]), found["score"]) == (status, kickoff, None)


def test_damaged_files_cost_only_that_cup(tmp_path, capsys):
    for code, content in (("LC", "{"), ("CDR", json.dumps({"asked": DAY, "next": None, "matches": {"1": {"id": 1}}})),
                          ("FAC", json.dumps({"asked": DAY, "next": None, "matches": {"1": match(1)}}))):
        cups.file_of(tmp_path, code).parent.mkdir(parents=True, exist_ok=True)
        cups.file_of(tmp_path, code).write_text(content)
    assert [found["league"] for found in cups.season(tmp_path, NOW)] == ["FAC"]
    assert "unreadable list of the Carabao Cup" in capsys.readouterr().err
