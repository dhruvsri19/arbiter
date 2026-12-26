"""The rules of docs/gameplan.md for results, wins, late goals and best measures, worked out again from the results files.
Imports nothing from the project. w is a World of balance_checks.py."""
import re, statistics as st
import stats

KEYS = {"xg_for": "xg_for", "xg_against": "xg_against", "shots_for": "shots_for", "shots_against": "shots_against", "target_for": "sot_for", "target_against": "sot_against", "corners_for": "corners_for", "corners_against": "corners_against"}
SAID = {"xg_for": r"created (more|less|[\d.]+) xG", "xg_against": r"allowed (more|less|[\d.]+) xG", "shots_for": r"took (more|fewer|no|\d+) shots", "shots_against": r"allowed (more|fewer|no|\d+) shots(?! on)",
        "target_for": r"had (more|fewer|no|\d+) shots on target", "target_against": r"allowed (more|fewer|no|\d+) shots on target", "corners_for": r"won (more|fewer|no|\d+) corners", "corners_against": r"conceded (more|fewer|no|\d+) corners"}


def rows(w, p, team, lg=None): return [m for m in w.BY[lg or w.rated_in(p, team)].get(team, []) if m["date"] < p["date"]]


def table(w, lg, day):
    """{team: (rank, of)} on xG (or goals) made minus allowed per match, only from matches before the day; 5 matches each, 10 teams."""
    k = (lg, day, "rank")
    if k not in w.memo:
        have = "xg" if any(m["xg_for"] is not None for ms in w.BY[lg].values() for m in ms) else "goals"
        v = {t: st.mean(x) for t, ms in w.BY[lg].items() if len(x := [m[have + "_for"] - m[have + "_against"] for m in ms if m["date"] < day and m[have + "_for"] is not None]) >= 5}
        w.memo[k] = {t: (1 + sum(y > x for y in v.values()), len(v)) for t, x in v.items()} if len(v) >= 10 else {}
    return w.memo[k]


def clearly(w, lg, day, us, them):
    T = table(w, lg, day); return us in T and them in T and 3 * (T[us][0] - T[them][0]) >= T[us][1]


def upsets(w, p, team):
    """(matches against a clearly stronger side, those not lost), oldest first."""
    lg = w.rated_in(p, team); met = [m for m in rows(w, p, team) if clearly(w, lg, m["date"], team, m["opponent"])]
    return met, [m for m in met if m["goals_for"] >= m["goals_against"]]


def better(w, p, team, matches, key):
    """(in how many of these matches the team did better than its average on this number, mean distance in SDs, average)."""
    k = KEYS[key]; x = [m[k] for m in rows(w, p, team) if m[k] is not None]
    if len(x) < 5 or not st.pstdev(x) or any(m[k] is None for m in matches): return None
    a, s, way = st.mean(x), st.pstdev(x), 1 if key.endswith("for") else -1
    return sum((round(m[k], 1) - round(a, 1)) * way > 0 for m in matches), st.mean((m[k] - a) / s * way for m in matches), a


def counts(ms):
    g = lambda m: m["goals_for"] - m["goals_against"]
    return dict(n=len(ms), won=sum(g(m) > 0 for m in ms), drawn=sum(g(m) == 0 for m in ms), before=int(sum(m["half_goals_for"] or 0 for m in ms)),
                after=int(sum(m["goals_for"] - (m["half_goals_for"] or 0) for m in ms)), nil=sum(m["goals_against"] == 0 for m in ms))


LIST = ["xg_for", "xg_against", "shots_for", "shots_against", "target_for", "target_against", "corners_for", "corners_against", "first_half_for", "second_half_for", "second_half_against"]
def best(w, p, team):
    """({key: quality} of all measures on the documented list, 1 is best)."""
    r = {k: x for k in LIST if (x := w.rating(p, team, k))}
    if "xg_for" not in r: r |= {k: x for k in ("goals_for", "goals_against") if (x := w.rating(p, team, k))}
    return {k: 1 - (x[1] - 1) / (x[2] - 1) for k, x in r.items()}
