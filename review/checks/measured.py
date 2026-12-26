"""One-off (not in run.sh, 10 s): recomputes the numbers in A5. python3 measured.py"""
import sys
from pathlib import Path
import offline
sys.path[:0] = [str(Path(__file__).resolve().parents[2])]
import numpy as np, pandas as pd
import data
from footy import build
from footy.model import fit_model, score_grid
for lg in ("E0", "SP1"):
    m = build.read_results(lg, pd.Timestamp("2026-12-22")); R = []
    for (season, date), day in m[m.season >= "2425"].groupby(["season", "date"]):
        model = fit_model(m, date, season)
        for r in day.itertuples():
            g = score_grid(model, r.home, r.away); n = len(g); i, j = np.indices(g.shape); sgn = np.sign(i - j)
            old = np.unravel_index(g.argmax(), g.shape); best = max((1, 0, -1), key=lambda s: g[sgn == s].sum())
            new = np.unravel_index(np.where(sgn == best, g, -1).argmax(), g.shape); act = (int(r.home_goals), int(r.away_goals)); s = np.sign(act[0] - act[1])
            R.append((tuple(old) == (1, 1), tuple(old) == act, np.sign(old[0] - old[1]) == s, tuple(new) == act, np.sign(int(new[0]) - int(new[1])) == s, g[1, 1], act == (1, 1)))
    print(lg, len(R), "old 1-1, old exact, old result, new exact, new result, P(1-1), real 1-1:", (100 * np.array(R, float).mean(0)).round(1))
