import pandas as pd
import pytest

from footy import style
from footy.tactics import Match


def results(n=6, xg=(1.0, 2.0)):
    return pd.DataFrame({"date": pd.date_range("2026-09-01", periods=n, freq="7D"), "home": "A", "away": "B",
                         "home_goals": 2, "away_goals": 1, "home_xg": xg[0], "away_xg": xg[1]})


def stats(possession=.5, long=50, crosses=20, won=10, clearances=20):
    return {"Possession": possession, "Long Passes": long, "Total passes": 500, "Passes Opposition Half": 250,
            "Crosses": crosses, "Successful Aerial Duels": won, "Aerial Duels": 20, "Clearances": clearances,
            "Tackles": 15, "Interceptions": 5, "Fouls": 10}


def match(number, home, away, home_stats, away_stats):
    return Match(number, f"2026-10-{number:02d}", 2026, home, away, {}, (), (), frozenset(),
                 {home: home_stats, away: away_stats})


@pytest.fixture
def league():
    """14 teams, 3 matches each. Team 1 crosses a lot; team 2 loses its headers."""
    own = {team: stats(crosses=20 + team % 3, won=10 + team % 2) for team in range(1, 15)}
    own[1], own[2] = stats(crosses=45), stats(won=3)
    return [match(day, home, home + 7, own[home], own[home + 7]) for day in range(1, 4) for home in range(1, 8)]


def test_chances_are_seen_from_each_side_and_never_from_the_future():
    data = results()
    home = style.chance_quality(data, "A", pd.Timestamp("2026-09-20"))
    away = style.chance_quality(data, "B", pd.Timestamp("2026-12-01"))
    assert (home["matches"], home["goals_for"], home["xg_for"], home["one_goal_wins"]) == (3, 2, 1, 3)
    assert (away["matches"], away["goals_for"], away["xg_for"], away["wins"]) == (6, 1, 2, 0)
    assert style.chance_quality(data, "A", pd.Timestamp("2026-09-01")) is None


def test_no_xg_gives_nothing():
    assert style.chance_quality(results(xg=(None, None)), "A", pd.Timestamp("2026-12-01")) is None


def test_luck_needs_enough_matches():
    data = results()
    lucky = style.chance_quality(data, "A", pd.Timestamp("2026-12-01"))
    assert [i["kind"] for i in style.luck_insights(lucky)] == ["weakness", "weakness"]
    assert style.luck_insights({**lucky, "matches": 4}) == []


def test_style_is_compared_with_the_league(league):
    styles = style.league_styles(league)
    crosser, weak = style.describe_style(styles, 1), style.describe_style(styles, 2)
    assert crosser["measures"]["crosses"]["score"] > 2 and weak["measures"]["aerial"]["score"] < -2
    texts = [i["text"] for i in style.matchup_insights(crosser, weak, "Hull", "Leeds")]
    assert len(texts) == 1 and texts[0].startswith("Keep crossing.")
    assert style.matchup_insights(weak, crosser, "Leeds", "Hull") == []


def test_too_little_data_gives_no_style(league):
    assert style.describe_style(style.league_styles(league[:14]), 1) is None  # 2 matches each
    few_teams = [m for m in league if m.home <= 5]
    assert style.describe_style(style.league_styles(few_teams), 1) is None


def test_incomplete_statistics_are_skipped():
    broken = {k: v for k, v in stats().items() if k != "Crosses"}
    assert style.match_style(match(1, 1, 2, broken, stats()), 1) is None
    assert style.match_style(match(1, 1, 2, {}, stats()), 1) is None
