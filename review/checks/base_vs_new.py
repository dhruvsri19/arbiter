"""Runs inside one source tree (argv 1) and prints fitted models, predictions and backtests as JSON."""
import json, sys
from pathlib import Path
sys.path[:0] = [sys.argv[1], str(Path(__file__).resolve().parent)]
import offline  # noqa: F401  (no network, frozen files)
from types import SimpleNamespace
import numpy as np, pandas as pd
import data
from footy import backtest, build, europe, model as model_file
from footy.model import Model

which, NEW = sys.argv[2], hasattr(model_file, "adjust_for_form")
TODAY = pd.Timestamp("2026-12-23")


def predict(model, home, away, matches=None, as_of=TODAY, neutral=False):
    fixture = SimpleNamespace(date=as_of, time=None, home=home, away=away, neutral=neutral)
    if not NEW: return build.predict_fixture(model, fixture)
    return build.predict_fixture(model, fixture, model_file.form_history(matches) if matches is not None else {}, as_of)


def params(m): return [m.attack, m.defence, m.base, m.home_advantage, m.rho, m.unseen]
def rows(m): return [[f"{r.date:%Y-%m-%d}", r.home, r.away, r.home_goals, r.away_goals, getattr(r, "competition", which), bool(getattr(r, "neutral", False))] for r in m.itertuples()]


def spoiled(m, day):
    """The same matches with nonsense scores on and after a day."""
    late = m["date"] >= day
    m = m.copy(); m.loc[late, "home_goals"] = 9; m.loc[late, "away_goals"] = 0
    if "result" in m: m.loc[late, "result"] = "H"
    return m


if which in data.LEAGUES:
    m = build.read_results(which, TODAY)
    model = build.fit_model(m, TODAY, "2627")
    teams = sorted(set(m[m["season"] == "2627"]["home"]))
    out = {"params": params(model), "backtest": backtest.run_backtest(m)}
    if NEW:
        day = pd.Timestamp("2026-11-08")
        history, early = model_file.form_history(m), build.fit_model(m, day, "2627")
        out |= {"matches": rows(m), "predictions": [predict(model, h, a, m) for h in teams for a in teams if h != a],
                "early": [params(early), [predict(early, h, a, m, day) for h, a in zip(teams, teams[1:])], [predict(early, h, a, spoiled(m, day), day) for h, a in zip(teams, teams[1:])]]}
        r, p, _ = backtest.walk_forward(m); r2, p2, _ = backtest.walk_forward(spoiled(m, day))
        n = int((r["date"] <= day).sum()); out["leak"] = [n, float(np.abs(p[:n] - p2[:n]).max()), float(np.abs(p[n:] - p2[n:]).max())]
        # Our own replay of the backtest needs the model fitted for each day.
        out["days"] = [[f"{date:%Y-%m-%d}", params(build.fit_model(m, date, season)), [[x.home, x.away, x.result, bool(np.all(np.array([x.odds_h, x.odds_d, x.odds_a], float) > 1))] for x in d.itertuples()]]
                       for (season, date), d in m[m["season"] >= "2425"].groupby(["season", "date"])]
elif which == "CL":
    m, league_of = europe.combine(europe.load_domestic(), eu := europe.load_champions_league("offline"))
    m = m[m["date"] < TODAY]
    model, _ = europe.fit(m, league_of, TODAY)
    out = {"params": params(model)}
    if NEW:
        f = eu[eu["status"].isin(["TIMED", "SCHEDULED"])]
        day = pd.Timestamp("2026-11-24"); early, _ = europe.fit(m, league_of, day)
        out |= {"matches": rows(m), "levels": model.competitions,
                "predictions": [predict(model, x.home, x.away, m) for x in f.itertuples()], "neutral": predict(model, "Arsenal", "Barcelona", m, neutral=True),
                "early": [params(early), [predict(early, x.home, x.away, m, day) for x in f.itertuples()], [predict(early, x.home, x.away, spoiled(m, day), day) for x in f.itertuples()]],
                "backtest": europe.run_backtest(m, league_of)}
else:  # hand-made strengths and no recent matches, including exact ties and extreme mismatches
    rng, out = np.random.default_rng(7), []
    cases = [(0, 0, 0, 0, 0.2, 0, 0), (0, 0, 0, 0, 0.0, 0, -.1), (0, 0, 0, 0, -2, 0, 0), (0, 0, 0, 0, 1.2, 0, .1), (.3, .3, .1, .1, .1, 0, -.08),
             (1, -1, 1, -1, .2, .3, -.2), (-1, 1, -1, 1, .2, .3, .2)]
    cases += [tuple(r) for r in np.column_stack([rng.normal(0, .4, (400, 4)), rng.uniform(-.2, .5, (400, 1)), rng.uniform(0, .4, (400, 1)), rng.uniform(-.2, .1, (400, 1))])]
    for ah, aa, dh, da, base, adv, rho in cases:
        p = predict(Model(attack={"H": ah, "A": aa}, defence={"H": dh, "A": da}, base=base, home_advantage=adv, rho=rho), "H", "A")
        out.append({"case": [float(v) for v in (ah, aa, dh, da, base, adv, rho)], **p})
print(json.dumps(out))
