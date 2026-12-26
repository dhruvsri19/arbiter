"""Task A, against the base commit and our own arithmetic."""
import json, math, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from kit import *

tmp = tempfile.TemporaryDirectory()
BASE_TREE = Path(tmp.name)
subprocess.run(f'git -C "{ROOT}" archive {BASE} footy data.py check_api_football.py | tar -x -C "{BASE_TREE}"', shell=True, check=True)


def dump(job):
    tree, which = job
    r = subprocess.run([sys.executable, "-B", str(HERE / "base_vs_new.py"), str(tree), which], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, f"{which}: {r.stderr.strip().splitlines()[-1]}"
    return json.loads(r.stdout)


JOBS = [(t, w) for w in ("E0", "SP1", "CL", "hand") for t in (ROOT, BASE_TREE)]
with ThreadPoolExecutor(4) as ex: GOT = dict(zip([(t == ROOT, w) for t, w in JOBS], ex.map(dump, JOBS)))


def grid(lam, mu, rho):
    """Our own Dixon-Coles grid."""
    rho = min(max(rho, -0.99 / max(lam, mu, 1)), 0.99 / max(lam * mu, 1))
    po = lambda k, m: math.exp(-m + k * math.log(m) - math.lgamma(k + 1))
    t = {(0, 0): 1 - lam * mu * rho, (0, 1): 1 + lam * rho, (1, 0): 1 + mu * rho, (1, 1): 1 - rho}
    g = {(x, y): po(x, lam) * po(y, mu) * t.get((x, y), 1) for x in range(21) for y in range(21)}
    s = sum(g.values()); return {k: v / s for k, v in g.items()}


def averages(p, home, away, level=None, neutral=False):
    """Plain model averages. p: [attack, defence, base, home advantage, rho, unseen]."""
    att, dfn, base, adv, _, unseen = p
    if level: base, adv = level
    if neutral: base, adv = base + adv / 2, 0
    return math.exp(base + adv + att.get(home, unseen) - dfn.get(away, unseen)), math.exp(base + att.get(away, unseen) - dfn.get(home, unseen))


def with_form(p, matches, home, away, before, levels=None, neutral=False):
    """Task D's formula, written from the plan. Returns adjusted averages and the sums for each side."""
    sums = []
    for team in (home, away):
        ten = [m for m in matches if m[0] < before and team in (m[1], m[2])][-10:]
        s = [len(ten), 0, 0, 0, 0]
        for _, h, a, hg, ag, comp, neutral_match in ten:
            e = averages(p, h, a, levels[comp] if levels else None, neutral_match)
            i = 0 if h == team else 1
            s[1] += (hg, ag)[i]; s[2] += e[i]; s[3] += (hg, ag)[1 - i]; s[4] += e[1 - i]
        s.append(ten[0][0] if ten else None); sums.append(s)
    r = lambda g, e: (g + 15) / (e + 15)
    lam, mu = averages(p, home, away, None, neutral); (_, hf, ehf, ha, eha, _), (_, af, eaf, aa, eaa, _) = sums
    return lam * (r(hf, ehf) * r(aa, eaa)) ** .1, mu * (r(af, eaf) * r(ha, eha)) ** .1, sums, (lam, mu)


def cases():
    for w in ("E0", "SP1", "CL"):
        got = GOT[True, w]; levels = got.get("levels")
        for p in got["predictions"] + ([{**got["neutral"], "n": True}] if "neutral" in got else []):
            lam, mu, sums, plain = with_form(got["params"], got["matches"], p["home"], p["away"], TODAY, levels, p.get("n", False))
            yield {**p, "_form": (sums, plain)}, grid(lam, mu, got["params"][4])
    for p in GOT[True, "hand"]:
        ah, aa, dh, da, base, adv, rho = p["case"]
        yield p, grid(math.exp(base + adv + ah - da), math.exp(base + aa - dh), rho)


CASES = list(cases())
side = lambda x, y: "home" if x > y else "away" if x < y else "draw"
name = lambda p: f"{p['home']} v {p['away']} {p.get('case', '')}"


@check
def A1_likely_score():
    "likely_score is the likeliest exact score within the likeliest result, prob over the whole grid"
    bad = []
    for p, g in CASES:
        best = max(("home", "draw", "away"), key=lambda r: p["probs"][r])  # max keeps the first of a tie
        s = p["likely_score"]; top = max(v for k, v in g.items() if side(*k) == best)
        if side(s["home"], s["away"]) != best or abs(g[s["home"], s["away"]] - top) > 1e-9 or abs(s["prob"] - top) > 6e-5:
            bad.append(f"{name(p)}: {s}, want a {best} result at {top:.4f}")
    some(bad)


@check
def A2_top_scores():
    "top_scores: the 3 likeliest exact scores of all, highest first"
    bad = []
    for p, g in CASES:
        t = p.get("top_scores")
        if t is None: bad.append("no top_scores field"); break
        want = sorted(g.values(), reverse=True)[:3]
        ok = len(t) == 3 and all(set(s) == {"home", "away", "prob"} for s in t) and len({(s["home"], s["away"]) for s in t}) == 3 \
            and all(abs(s["prob"] - w) < 6e-5 and abs(g[s["home"], s["away"]] - w) < 1e-9 for s, w in zip(t, want))
        if not ok: bad.append(f"{name(p)}: {t} want {want}")
    some(bad)


@check
def A3_ties():
    "result implied by likely_score is the largest published chance; ties go home, draw, away"
    bad = [name(p) for p, _ in CASES if side(p["likely_score"]["home"], p["likely_score"]["away"]) != max(("home", "draw", "away"), key=lambda r: p["probs"][r])]
    some(bad)
    assert any(p["probs"]["home"] == p["probs"]["away"] > p["probs"]["draw"] for p, _ in CASES), "check has no home/away tie"


@check
def D1_chances_follow_the_formula():
    "published chances, expected goals and score_map equal our own grid with the last-ten adjustment (three competitions, neutral ground, no history)"
    bad = []
    for p, g in CASES:
        for r in ("home", "draw", "away"):
            v = sum(x for k, x in g.items() if side(*k) == r)
            if abs(v - p["probs"][r]) > 6e-5: bad.append(f"{name(p)} {r} {p['probs'][r]} want {v:.4f}")
        for i, r in enumerate(("home", "away")):
            v = sum(k[i] * x for k, x in g.items())
            if abs(v - p["expected_goals"][r]) > .0051: bad.append(f"{name(p)} xG {r} {p['expected_goals'][r]} want {v:.3f}")
        if any(abs(g[x, y] - p["score_map"][x][y]) > 6e-5 for x in range(6) for y in range(6)) or len(p["score_map"]) != 6: bad.append(f"{name(p)} score_map")
    some(bad)


@check
def D2_fit_is_unchanged():
    "the fitted strengths equal the base commit's (only the adjustment after the fit is new), and hand-made cases without matches keep the old chances"
    for w in ("E0", "SP1", "CL"): assert GOT[True, w]["params"] == GOT[False, w]["params"], f"{w} fitted strengths changed"
    some(name(n) for n, o in zip(GOT[True, "hand"], GOT[False, "hand"]) for k in ("probs", "expected_goals") if n[k] != o[k])


@check
def D3_no_look_ahead():
    "results on or after the day change neither a forecast nor the backtest up to that day"
    for w in ("E0", "SP1", "CL"):
        _, a, b = GOT[True, w]["early"]; assert a == b, f"{w}: forecasts changed"
        p, m = GOT[True, w]["early"][0], GOT[True, w]["matches"]
    for w in ("E0", "SP1"):
        n, before, after = GOT[True, w]["leak"]
        assert n > 100 and before == 0 and after > .01, f"{w}: {n} rows, change before {before}, after {after}"


@check
def D3_backtest_uses_the_adjustment():
    "our own replay of all matches since August 2024 gives the published accuracy, Brier score and log loss"
    for w in ("E0", "SP1"):
        got, loss, brier, right, n = GOT[True, w], 0, 0, 0, 0
        for date, p, today in got["days"]:
            for h, a, result, odds in today:
                if not odds: continue
                lam, mu, *_ = with_form(p, got["matches"], h, a, date); g = grid(lam, mu, p[4])
                c = {r: sum(x for k, x in g.items() if side(*k) == s) for r, s in (("H", "home"), ("D", "draw"), ("A", "away"))}
                loss -= math.log(c[result]); brier += sum((c[r] - (r == result)) ** 2 for r in c); right += max(c, key=c.get) == result; n += 1
        want = got["backtest"]["model"]
        assert n == got["backtest"]["matches"] and all(abs(x / n - want[k]) < 6e-5 for x, k in ((loss, "log_loss"), (brier, "brier"), (right, "accuracy"))), f"{w}: {n} {right / n:.4f} {brier / n:.4f} {loss / n:.4f}, published {want}"


@check
def D4_form_effect():
    "form_effect: matches, goals and expected goals of the last ten, and the averages without them"
    bad = []
    for p, _ in CASES:
        if "_form" not in p: continue
        sums, plain = p["_form"]; f = p["form_effect"]
        for s, r in zip(sums, ("home", "away")):
            if any(abs(f[r][k] - v) > .0051 for k, v in zip(("matches", "goals_for", "expected_for", "goals_against", "expected_against"), s)): bad.append(f"{name(p)} {r}: {f[r]} want {s}")
            if f[r]["since"] != s[5]: bad.append(f"{name(p)} {r}: since {f[r]['since']}, want {s[5]}")
        if any(abs(f["without"][r] - v) > .0051 for r, v in zip(("home", "away"), plain)): bad.append(f"{name(p)} without {f['without']} want {plain}")
    some(bad)


@check
def D_published_file():
    "rebuilding all three competitions from the frozen sources gives the published predictions, and no fixture list is short"
    import os
    with tempfile.TemporaryDirectory() as t:
        env = {**os.environ, "FOOTBALL_DATA_KEY": "made-up-for-offline-checks", "HOME": t}; env.pop("FOOTY_RESULTS_URL", None)
        r = subprocess.run([sys.executable, "-B", str(HERE / "offline.py"), str(ROOT), "footy.build", "--today", TODAY, "--out", f"{t}/p.json", "--ledger", f"{t}/l.csv"], capture_output=True, text=True, env=env, cwd=ROOT)
        assert r.returncode == 0, r.stderr[-300:]
        new, old = json.loads(Path(f"{t}/p.json").read_text()), json.loads(PREDICTIONS.read_text())
    assert new["leagues"] == old["leagues"], "differs from data/predictions.json"
    assert [(l["code"], len(l["fixtures"])) for l in new["leagues"]] == list(N.items()) and sum(N.values()) == 63
    import collections
    n = collections.Counter((f["likely_score"]["home"], f["likely_score"]["away"]) for l in new["leagues"] for f in l["fixtures"])
    assert n[1, 1] <= 6, f"1-1 is still the headline score {n[1, 1]} times of 63"


@check
def A5_docs():
    "docs/experiments.md section 6 has every measured number and the cost"
    text = (ROOT / "docs/experiments.md").read_text(encoding="utf-8")
    m = re.search(r"^## 6\..*?(?=^## 7|\Z)", text, re.S | re.M)
    assert m, "no section 6"
    s = m[0]
    some([n for n in "920 932 73 39 12.0 14.8 38.7 47.2 10.4 13.2 50.0 52.6 11.1 11.3 12.1 14.7".split() if not re.search(rf"(?<![\d.]){re.escape(n)}(?![\d.]*\d)", s)], "missing numbers")
    assert re.search(r"fewer|less often|lower|slightly worse|cost", s, re.I), "the cost (fewer exact hits) is not stated"


run_all()
