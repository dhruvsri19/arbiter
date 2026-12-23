import ast
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from consistency import BANNED_QUESTION
from footy import headline
from footy.pack import with_full_names


def side(name, played, behind, win=0.4, attack="average", defence="average", goals="some", rows=None, ratings=None, **recent_extra):
    if rows is None:
        rows = [{"goals_for": 0, "goals_against": 1, "half_for": 0, "half_against": 1, "venue": "H", "opponent": "Other"}] * played
    defaults = {"played": played, "behind": behind, "blanks": behind, "shut_out": 0, "led": 0, "kept": 0,
                "slipped": 0, "open": 0, "unrewarded": 0, "after_for": 1, "before_for": 1}
    defaults.update(recent_extra)
    recent = SimpleNamespace(**defaults)
    return SimpleNamespace(
        name=name, league="E0", team={"rows": rows}, recent=recent, ratings=ratings or {key: {"rank": 10, "below": 10, "exact": 1.2} for key in ("goals_for", "goals_against")},
        attack=attack, defence=defence, attack_key="goals_for", defence_key="goals_against",
        goals=goals, approach="Take charge early", win=win, percent=f"{round(win * 100)}%",
        expected=1.2, is_=lambda key, level: False,
    )


def test_each_team_gets_its_own_number_of_matches(monkeypatch):
    monkeypatch.setattr(headline, "best_at", lambda *args: None)
    texts = {kind: text for kind, _, text in headline.pairs(side("Lille", 10, 5), side("Slovan", 6, 6))}
    assert texts["both slow"].endswith("in 5 of their last 10, and Slovan in 6 of their last 6")
    assert texts["both blank"].endswith("and Slovan in 6 of their last 6")
    assert texts["goals"].endswith("in their last 6")
    same = {kind: text for kind, _, text in headline.pairs(side("Lille", 10, 5), side("Roma", 10, 6))}
    assert same["both slow"].endswith("and Roma in 6")


def yielded_kinds():
    """Every kind string that troubles() or pairs() can yield."""
    tree = ast.parse(Path(headline.__file__).read_text(encoding="utf-8"))
    kinds = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name in ("troubles", "pairs"):
            for sub in ast.walk(node):
                if isinstance(sub, ast.Yield):
                    first = sub.value.elts[0] if isinstance(sub.value, ast.Tuple) else sub.value
                    if isinstance(first, ast.Constant) and isinstance(first.value, str):
                        kinds.add(first.value)
                    elif isinstance(first, ast.JoinedStr):
                        kinds.update({"worst defence", "worst attack"})
    return kinds


def test_every_kind_has_enough_valid_templates():
    kinds = yielded_kinds()
    assert kinds <= set(headline.QUESTIONS)
    frequent = {"goals", "blanks", "slow starts", "leads", "clean sheets", "strength meets strength",
                "open defence", "winless", "worst defence", "worst attack", "heavy defeat", "second halves",
                "long odds", "streak"}
    for kind in kinds:
        templates = headline.QUESTIONS[kind]
        minimum = 5 if kind in frequent else 3
        assert len(templates) >= minimum, f"{kind} has only {len(templates)} templates"
        for entry in templates:
            tmpl = entry[1] if isinstance(entry, tuple) else entry
            assert tmpl.endswith("?"), tmpl
            assert not BANNED_QUESTION.search(tmpl), tmpl
    for tmpl in headline.GENERAL_QUESTIONS:
        assert "{us}" in tmpl and "{them}" in tmpl and tmpl.endswith("?")
        assert not BANNED_QUESTION.search(tmpl), tmpl


def test_write_headline_returns_headline_and_question():
    used = Counter()
    home = side("Arsenal", 10, 0, win=0.6, shut_out=5,
                rows=[{"goals_for": 2, "goals_against": 0, "half_for": 1, "half_against": 0, "venue": "H", "opponent": "Other"}] * 10)
    away = side("Leeds", 10, 5, win=0.2, open=6, blanks=5)
    head, question = headline.write_headline(home, away, used)
    assert head.endswith(".") and question.endswith("?")
    assert len(with_full_names(question)) <= 60


def test_questions_never_repeat_and_fall_back_to_general():
    used = Counter()
    questions = []
    # Pre-mark all "clean sheets" templates as used for Leeds/Arsenal to force general fallback on the next one.
    home, away = side("Arsenal", 10, 0, shut_out=5), side("Leeds", 10, 0)
    for entry in headline.QUESTIONS["clean sheets"]:
        tmpl = entry[1] if isinstance(entry, tuple) else entry
        used[("question_text", tmpl.format(us=home.name, them=away.name))] = 1
    fallback = headline.pick_question("clean sheets", home, away, None, used)
    assert "Arsenal" in fallback and "Leeds" in fallback and fallback.endswith("?")

    # "Who blinks first?" has no team names, so across multiple matches it can appear at most once.
    used_clean = Counter()
    pairs = [("Arsenal", "Leeds"), ("Chelsea", "Fulham"), ("Everton", "Burnley"),
             ("Brighton", "Brentford"), ("Liverpool", "Sunderland"), ("Newcastle", "Wolves")]
    for one, two in pairs:
        questions.append(headline.pick_question("clean sheets", side(one, 10, 0, shut_out=5), side(two, 10, 0), None, used_clean))
    assert len(set(questions)) == len(questions)
    assert questions.count("Who blinks first?") <= 1


def test_heavy_defeat_uses_the_real_score_only():
    rows = [{"goals_for": 1, "goals_against": 0, "half_for": 0, "half_against": 0, "venue": "H", "opponent": "A"}] * 9
    rows.append({"goals_for": 0, "goals_against": 6, "half_for": 0, "half_against": 3, "venue": "A", "opponent": "Man City"})
    troubled = side("Leeds", 10, 0, win=0.2, rows=rows)
    opponent_rows = [{"goals_for": 2, "goals_against": 0, "half_for": 1, "half_against": 0, "venue": "H", "opponent": "B"}] * 10
    opponent = side("Arsenal", 10, 0, win=0.6, rows=opponent_rows)
    used = Counter()
    # Mark every other heavy defeat template so the score template must be selected.
    for entry in headline.QUESTIONS["heavy defeat"]:
        tmpl = entry[1] if isinstance(entry, tuple) else entry
        if "{score}" not in tmpl:
            used[("question_text", tmpl.format(us=opponent.name, them=troubled.name))] = 1
    head, question = headline.write_headline(opponent, troubled, used)
    assert "Man City" in head
    assert question == "What does a 0-6 do to a team?"


def test_favourite_and_outsider_conditions():
    fav = side("Arsenal", 10, 5, win=0.7)
    out = side("Leeds", 10, 0, win=0.1)
    assert any(text == "Are Arsenal there for the taking?"
               for _, text in headline._question_candidates(headline.QUESTIONS["slow starts"], out, fav, None))
    assert not any(text == "Are Leeds there for the taking?"
                   for _, text in headline._question_candidates(headline.QUESTIONS["slow starts"], fav, out, None))
    assert any(text == "Could Leeds spring a shock?"
               for _, text in headline._question_candidates(headline.QUESTIONS["worst attack"], fav, out, None))
    assert not any(text == "Could Arsenal spring a shock?"
                   for _, text in headline._question_candidates(headline.QUESTIONS["worst attack"], out, fav, None))


def test_longest_full_club_names_fit_within_sixty_characters():
    long_a = side("La Coruna", 10, 5, win=0.6, attack="strong", defence="strong")
    long_b = side("Ein Frankfurt", 10, 5, win=0.2, attack="weak", defence="weak")
    for kind in headline.QUESTIONS:
        used = Counter()
        for us, them in ((long_a, long_b), (long_b, long_a)):
            q = headline.pick_question(kind, us, them, "0-5" if kind == "heavy defeat" else None, used)
            assert len(with_full_names(q)) <= 60, f"{kind}: {with_full_names(q)}"
