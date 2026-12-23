from types import SimpleNamespace

from footy import headline


def side(name, played, behind):
    rows = [{"goals_for": 0, "goals_against": 1}] * played
    recent = SimpleNamespace(played=played, behind=behind, blanks=behind, shut_out=0, led=0, kept=0, slipped=0)
    return SimpleNamespace(name=name, league="CL", team={"rows": rows}, recent=recent, ratings={}, attack="average",
                           defence="average", goals="some", win=.4, percent="40%", is_=lambda key, level: False)


def test_each_team_gets_its_own_number_of_matches(monkeypatch):
    monkeypatch.setattr(headline, "best_at", lambda *args: None)
    texts = {kind: text for kind, _, text in headline.pairs(side("Lille", 10, 5), side("Slovan", 6, 6))}
    assert texts["both slow"].endswith("in 5 of their last 10, and Slovan in 6 of their last 6")
    assert texts["both blank"].endswith("and Slovan in 6 of their last 6")
    assert texts["goals"].endswith("in their last 6")
    same = {kind: text for kind, _, text in headline.pairs(side("Lille", 10, 5), side("Roma", 10, 6))}
    assert same["both slow"].endswith("and Roma in 6")
