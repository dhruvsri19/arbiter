"""Task B on the frozen real data: shape, arithmetic, no look-ahead, wording, variety."""
import json, re, statistics
from collections import Counter, defaultdict
from kit import *
import stats

try: DOC = good_run()
except AssertionError as e: DOC, WHY = None, str(e)
PRED = json.loads(PREDICTIONS.read_text())
FIX = [(l["code"], f) for l in PRED["leagues"] for f in l["fixtures"]]
FILES = [f.name[5:-4] for f in sorted(CSV.glob("2627_*.csv"))]
BY = {lg: stats.by_team(stats.read(CSV / f"2627_{lg}.csv")) for lg in FILES}
LEAGUE = {t: lg for lg, ts in BY.items() for t in ts}
BY["CL"] = stats.by_team(stats.champions_league())
DEFS, WINS = stats.definitions(), stats.windows()
short = lambda p, t=None: p["id"] + (f" [{t['name']}]" if t else "")


def doc():
    assert DOC is not None, WHY
    return DOC


def teams(): return [(p, t, p["teams"][1 - i]) for p in doc()["plans"] for i, t in enumerate(p["teams"])]
def played(team, before, league=None): return [m for m in BY[league or LEAGUE.get(team, "CL")].get(team, []) if m["date"] < before]


def rated_in(p, team):
    """Where a team's numbers come from (plan, E5): its league, or the Champions League for both if either has no league file."""
    return "CL" if p["home"] not in LEAGUE or p["away"] not in LEAGUE else LEAGUE[team]


@check
def output_shape():
    "every key in the plan's output format is there with the right type"
    d, bad = doc(), []
    def keys(o, want, where):
        gone = set(want.split()) - set(o)
        if gone: bad.append(f"{where} lacks {sorted(gone)}")
        return not gone
    keys(d, "generated_at plans left_out", "top")
    for p in d["plans"]:
        if not keys(p, "id league date home away headline question duels teams", short(p)): continue
        if not (len(p["teams"]) == 2 and [t["name"] for t in p["teams"]] == [p["home"], p["away"]] and [t["side"] for t in p["teams"]] == ["home", "away"]): bad.append(short(p) + " teams not [home, away]")
        for x in p["duels"]:
            if keys(x, "key label home away edge", short(p) + " duel"):
                for s in ("home", "away"): keys(x[s], "value rank of", short(p) + " duel")
                if x["edge"] not in ("home", "away", "even"): bad.append(f"edge {x['edge']}")
        for t in p["teams"]:
            w = short(p, t)
            if not keys(t, "name side competition matches_used data_through last_matches problems beaten_by plan tactics last_matches_label", w): continue
            for m in t["last_matches"]: keys(m, "date opponent venue goals_for goals_against half_for half_against xg_for xg_against shots_for shots_against result verdict why", w)
            for q in t["problems"]: keys(q, "title text evidence count of dates", w + " problem")
            if t["beaten_by"] is not None: keys(t["beaten_by"], "text evidence sample", w + " beaten_by")
            for q in t["plan"]:
                keys(q, "title text evidence basis sample", w + " plan")
                if q.get("basis") not in ("their weakness", "our strength", "our problem", "our best measure", "our results"): bad.append(f"{w} basis {q.get('basis')}")
            if len(t["problems"]) > 3 or len(t["last_matches"]) > 10: bad.append(w + " too many problems or matches")
    some(bad)


@check
def B1_every_fixture_has_a_plan():
    "every current fixture has a plan (E5)"
    want = {fixture_id(c, f) for c, f in FIX}; assert len(want) == sum(N.values()) == 63
    got, out = [p["id"] for p in doc()["plans"]], [x["id"] for x in doc()["left_out"]]
    assert len(got) == len(set(got)), "duplicate ids"
    some(want - set(got), "missing plans"); some(set(got) - want, "unexpected plans")
    some({fixture_id(c, f) for c, f in FIX} - set(got) - set(out), "neither planned nor left out")
    some([x for x in doc()["left_out"] if not str(x.get("reason") or "").strip()], "no reason")
    where = {fixture_id(c, f): (c, f["date"], f["home"], f["away"]) for c, f in FIX}
    some([p["id"] for p in doc()["plans"] if (p["league"], p["date"], p["home"], p["away"]) != where[p["id"]]], "fixture details wrong")


OWN = {"xg_for", "shots_for", "target_for", "corners_for", "second_half_for", "goals_for"}


@check
def B1_points_are_about_this_opponent():
    "2 to 4 points per team; one names the opponent and rests on that opponent's number (shown in its evidence)"
    bad = []
    for p, t, o in teams():
        if not 2 <= len(t["plan"]) <= 4: bad.append(f"{short(p, t)}: {len(t['plan'])} points")
        if not any(o["name"] in q["title"] + q["text"] and re.search(rf"(^|; |\. ){re.escape(o['name'])} \w+ [\d.]+[^;(]*per match \(", q["evidence"]) and len(q["measures"]) in ((2,) if q["basis"] != "our results" else (0,)) for q in t["plan"]): bad.append(f"{short(p, t)}: no point on {o['name']}")
    some(bad)


@check
def B2_last_matches():
    "every number, date, opponent, side and result label in last_matches equals the source file"
    bad = []
    for p, t, _ in teams():
        want = played(t["name"], p["date"])[::-1][:10]
        if len(want) != len(t["last_matches"]): bad.append(f"{short(p, t)}: {len(t['last_matches'])} matches, want {len(want)}"); continue
        for g, w in zip(t["last_matches"], want):
            gf, ga = w["goals_for"], w["goals_against"]
            exp = {"date": w["date"], "opponent": w["opponent"], "venue": w["venue"], "result": "W" if gf > ga else "L" if gf < ga else "D"}
            for a, b in (("goals", "goals"), ("half", "half_goals"), ("xg", "xg"), ("shots", "shots")):
                for s in ("for", "against"): exp[f"{a}_{s}"] = w[f"{b}_{s}"]
            diff = {k: (g[k], v) for k, v in exp.items() if g[k] != v and not (k.startswith("xg") and g[k] is not None and v is not None and abs(g[k] - v) < 0.0051)}
            if diff: bad.append(f"{short(p, t)} {w['date']} (got, want) {diff}")
    some(bad)


@check
def B2_matches_used_and_dates():
    "matches_used, data_through, competition and the last-ten label fit the source, before the fixture's day"
    bad, names = [], {"E0": "Premier League", "SP1": "La Liga", "I1": "Serie A", "D1": "Bundesliga", "F1": "Ligue 1", "N1": "Eredivisie", "P1": "Primeira Liga",
                      "B1": "Belgian Pro League", "T1": "Super Lig", "G1": "Greek Super League", "SC0": "Scottish Premiership", "CL": "Champions League"}
    for p, t, _ in teams():
        lg, own = rated_in(p, t["name"]), LEAGUE.get(t["name"], "CL")
        ms, shown = played(t["name"], p["date"], lg), played(t["name"], p["date"])
        if t["matches_used"] != len(ms): bad.append(f"{short(p, t)}: used {t['matches_used']} of {len(ms)}")
        if t["data_through"] != shown[-1]["date"]: bad.append(f"{short(p, t)}: through {t['data_through']}, want {shown[-1]['date']}")
        if t["competition"] != names[lg]: bad.append(f"{short(p, t)}: competition {t['competition']}, want {names[lg]}")
        if t["last_matches_label"] != f"Last {min(10, len(shown))} {names[own]} matches": bad.append(f"{short(p, t)}: {t['last_matches_label']}")
    some(bad)


def explain(samples):
    """The one definition and window that gives every (team, before, value), or the closest one."""
    decimals = max(len(str(v).partition(".")[2].rstrip("0")) for _, _, v, _ in samples)
    best = (-1, None, None)
    for w, cut in WINS.items():
        for d, f in DEFS.items():
            hits = sum(v is not None and (x := f(cut(played(t, b, lg)))) is not None and abs(x - v) <= 0.5 * 10 ** -decimals + 1e-6 for t, b, v, lg in samples)
            if hits > best[0]: best = (hits, d, w)
    return best


def check_ranked(groups):
    """groups: key -> [(team, before, value, rank, of, league average or None, where)]"""
    bad = []
    for key, rows in groups.items():
        rows = [r for r in rows if r[2] is not None]
        if not rows: continue
        hits, d, w = explain([(*r[:3], r[7]) for r in rows])
        if hits < len(rows): bad.append(f"{key}: no single definition gives all {len(rows)} values; closest is {d} over {w} with {hits}"); continue
        direction = Counter()
        for team, before, value, rank, of, average, where, lg in rows:
            table = {t: DEFS[d](WINS[w](played(t, before, lg))) for t in BY[lg]}
            table = {t: v for t, v in table.items() if v is not None}; mine = table[team]
            if of != len(table): bad.append(f"{key} {where}: of {of}, want {len(table)}")
            dec = 3 if max(table.values()) < 1.01 and "share" in d else 2
            shown = {t: round(v, dec) for t, v in table.items()}
            for sign in (1, -1):
                best = {sum(sign * (o + e) > sign * shown[team] + 1e-9 for o in shown.values()) + 1 for e in (0,)}
                direction[sign] += rank in best
            if average is not None:
                pooled = [m for t in BY[lg] for m in WINS[w](played(t, before, lg))]
                dec = len(str(average).partition(".")[2])
                if not any(shows(abs(average), dec, x) for x in (stats.mean(table.values()), DEFS[d](pooled))): bad.append(f"{key} {where}: league average {average}, want {stats.mean(table.values()):.3f}")
        if max(direction.values()) < len(rows): bad.append(f"{key} ({d}, {w}): ranks fit the order for only {max(direction.values())} of {len(rows)}")
    some(bad)


@check
def B2_duels():
    "duel values and ranks recompute, each team on its own side; the edge never goes to the worse rank"
    g, bad = defaultdict(list), []
    for p in doc()["plans"]:
        if not p["duels"]: bad.append(short(p) + " no duels")
        for x in p["duels"]:
            for s in ("home", "away"): g[f"{x['key']} ({s})"].append((p[s], p["date"], x[s]["value"], x[s]["rank"], x[s]["of"], None, short(p), rated_in(p, p[s])))
            h, a = (x[s]["rank"] / x[s]["of"] if x[s]["rank"] else None for s in ("home", "away"))
            if None not in (h, a) and (x["edge"] == "home" and h > a or x["edge"] == "away" and a > h): bad.append(f"{short(p)} {x['key']}: edge {x['edge']}, ranks {x['home']['rank']} v {x['away']['rank']}")
    some(bad); check_ranked(g)


@check
def B2_problems():
    "problem counts match their dates, which are this team's own matches; sample sizes are possible"
    bad = []
    for p, t, o in teams():
        mine = {m["date"] for m in played(t["name"], p["date"])}
        for q in t["problems"]:
            if not (len(q["dates"]) == len(set(q["dates"])) == q["count"] <= q["of"] <= len(mine) and set(q["dates"]) <= mine and q["count"] >= 2): bad.append(f"{short(p, t)} {q['title']}: {q['count']} of {q['of']}, dates {q['dates']}")
        n = max(len(mine), len(played(o["name"], p["date"])))
        for q in t["plan"] + ([t["beaten_by"]] if t["beaten_by"] else []):
            if not (isinstance(q["sample"], int) and 0 < q["sample"] <= n + len(mine)): bad.append(f"{short(p, t)} sample {q['sample']}")
            elif q["sample"] < 5 and "weak evidence" not in (q["text"] + q["evidence"]).lower(): bad.append(f"{short(p, t)}: sample {q['sample']} without 'weak evidence'")
    some(bad)


MONTHS = "January February March April May June July August September October November December".split()
WORDS = {"shots on target": "sot", "on target": "sot", "shot": "shots", "expected goal": "xg", "xg": "xg", "corner": "corners", "foul": "fouls", "red card": "reds",
         "sent off": "reds", "yellow": "yellows", "half": "half_goals", "goal": "goals", "conced": "goals", "scor": "goals", "chance": "xg"}


def match_numbers(m, league):
    """Every number a sentence about one match may use."""
    v = [m[k] for k in m if k.endswith(("_for", "_against"))] + [45, 90, 10, 11]
    for s in stats.COLS:
        a, b = m[s + "_for"], m[s + "_against"]
        if a is not None and b is not None: v += [a + b, a - b] + [100 * x / (a + b) for x in (a, b) if a + b]
    for w in ("for", "against"):
        h, g, x = m["half_goals_" + w], m["goals_" + w], m["xg_" + w]
        v += [g - h] if h is not None else []
        v += [g - x] if x is not None else []
        if m["sot_" + w] is not None: v += [m["sot_" + w] - g]
        if m["shots_" + w]: v += [m["shots_" + w] - (m["sot_" + w] or 0)] + ([x / m["shots_" + w]] if x is not None else [])
    return [x for x in v + league if x is not None]


AVERAGES = {lg: [v for s in stats.COLS if (v := DEFS[f"{s}_for"]([m for ms in ts.values() for m in ms])) is not None] for lg, ts in BY.items()}


PROBLEMS = {  # title -> (which matches could show it, which did), given the league's average xG and shots per team and match
    "The attack goes missing": (["xg_for"], lambda m, x, s: m["xg_for"] <= round(.8 * x, 1)),
    "Opponents get too many chances": (["xg_against"], lambda m, x, s: m["xg_against"] >= round(1.2 * x, 1)),
    "Good chances go begging": (["xg_for"], lambda m, x, s: m["xg_for"] >= x and m["xg_for"] - m["goals_for"] >= .75),
    "Better side, no win": (["xg_for", "xg_against"], lambda m, x, s: m["xg_for"] - m["xg_against"] >= .5 and m["goals_for"] <= m["goals_against"]),
    "Goals dry up": (["shots_for"], lambda m, x, s: m["goals_for"] == 0),
    "Few chances, but costly ones": (["xg_against"], lambda m, x, s: m["goals_against"] - m["xg_against"] >= .75),
    "Behind at half-time": (["half_goals_for", "half_goals_against"], lambda m, x, s: m["half_goals_for"] < m["half_goals_against"]),
    "Second halves get away from them": (["half_goals_against"], lambda m, x, s: m["goals_against"] - m["half_goals_against"] >= 2),
    "Plenty of shots, little danger": (["shots_for", "xg_for"], lambda m, x, s: m["shots_for"] >= s and m["xg_for"] < x),
    "Red cards": (["reds_for"], lambda m, x, s: m["reds_for"] > 0),
    "Half-time leads slip": (None, lambda m, x, s: m["goals_for"] <= m["goals_against"])}


@check
def B2_problems_recomputed():
    "each recurring problem: our own count, matches, dates, points and league average agree with the text"
    bad = []
    for p, t, _ in teams():
        lg = LEAGUE.get(t["name"], "CL"); everyone = [m for ms in (played(x, p["date"], lg) for x in BY[lg]) for m in ms]
        x, s = (stats.mean([m[k] for m in everyone]) for k in ("xg_for", "shots_for"))
        for q in t["problems"]:
            need, rule = PROBLEMS[q["title"]]
            could = (lambda m: (m["half_goals_for"] or 0) > (m["half_goals_against"] or 0)) if need is None else lambda m: all(m[k] is not None for k in need)
            mine = [m for m in played(t["name"], p["date"])[-10:] if could(m)]; hit = [m for m in mine if rule(m, x, s)]; all_ = [m for m in everyone if could(m)]
            usual = sum(rule(m, x, s) for m in all_) / len(all_); pts = sum(3 * (m["goals_for"] > m["goals_against"]) + (m["goals_for"] == m["goals_against"]) for m in hit)
            got = (q["count"], q["of"], sorted(q["dates"]))
            if got != (len(hit), len(mine), sorted(m["date"] for m in hit)): bad.append(f"{short(p, t)} {q['title']}: {got}, want {len(hit)} of {len(mine)}")
            if f"League average: {usual:.0%} of matches" not in q["evidence"] or not q["evidence"].startswith(f"{pts} point"): bad.append(f"{short(p, t)} {q['title']}: {q['evidence']}; want {pts} points, {usual:.1%}")
            if str(q["count"]) not in q["text"] or str(q["of"]) not in q["text"]: bad.append(f"{q['title']}: {q['text']}")
    some(bad)


@check
def B2_match_sentences():
    "each 'why' uses numbers, all of them from that match"
    bad = []
    for p, t, _ in teams():
        have = {m["date"]: m for m in played(t["name"], p["date"])}
        for m in t["last_matches"]:
            allowed = match_numbers(have[m["date"]], AVERAGES[LEAGUE.get(t["name"], "CL")])
            found = numbers(m["why"])
            if not found: bad.append(f"{short(p, t)} {m['date']} has no numbers: {m['why']}")
            wrong = [n for n, d in found if not any(shows(n, d, a) for a in allowed)]
            if wrong: bad.append(f"{short(p, t)} {m['date']} {wrong}: {m['why']}")
    some(sorted(set(bad)))


@check
def B2_other_sentences():
    "numbers in evidence, problems, beaten_by, plans and headline recompute from the two teams' own matches"
    group = {**WINS, "won": lambda ms: [m for m in ms if m["goals_for"] > m["goals_against"]], "not won": lambda ms: [m for m in ms if m["goals_for"] <= m["goals_against"]],
             "lost": lambda ms: [m for m in ms if m["goals_for"] < m["goals_against"]],
             "level at half time": lambda ms: [m for m in ms if m["half_goals_for"] == m["half_goals_against"]], "ahead": lambda ms: [m for m in ms if (m["half_goals_for"] or 0) > (m["half_goals_against"] or 0)]}
    cache, bad = {}, []
    def values(team, before, lg):
        if (team, before, lg) not in cache:
            ms, out = played(team, before, lg), defaultdict(list)
            sets = [f(x) for x in (ms, ms[-10:]) for f in group.values()]
            for d, f in DEFS.items():
                for s in sets:
                    if s and (v := f(s)) is not None: out[d].append(v)
            everyone = [m for t in BY[lg] for m in played(t, before, lg)]
            for d, f in DEFS.items():
                if (v := f(everyone)) is not None: out[d].append(v)
            cache[team, before, lg] = out
        return cache[team, before, lg]
    for p in doc()["plans"]:
        srcs = [values(p[s], p["date"], lg) for s in ("home", "away") for lg in {rated_in(p, p[s]), LEAGUE.get(p[s], "CL")}]; most = max(len(played(p[s], p["date"])) for s in ("home", "away"))
        lines = [p["headline"]] + [x for t in p["teams"] for q in t["problems"] + t["plan"] + ([t["beaten_by"]] if t["beaten_by"] else []) for x in (q["text"], q["evidence"])]
        for line in lines:
            low = line.lower(); named = {s for w, s in WORDS.items() if w in low}
            if "on target" in low and not re.search(r"shots?(?! on target)", low): named.discard("shots")
            pool = [v for src in srcs for d, vs in src.items() if not named or any(s in d for s in named) or d.startswith(("points", "share", "count")) for v in vs]
            line = re.sub(r"\(\d+\w\w of \d+[^)]*\)|\b\d+\w\w (?:of \d+|best)", "", line)  # exact in E2_rated_numbers
            line = re.sub(r"\w+ (?:made|allowed) in the wins, latest first: [^)]*\)(?:, [^)]*\))*", "", line)  # match by match in balance_checks C3
            line = re.sub(r"but the forecast (?:gives them|has them conceding) [\d.]+", "", line)  # recomputed in E2_because_is_true
            line = re.sub(r"League average: \d+% of matches", "", line)  # recomputed in B2_problems_recomputed
            for d, month in re.findall(r"(\d{1,2}) (January|February|March|April|May|June|July|August|September|October|November|December)", line):
                pool += [x for s in ("home", "away") for m in played(p[s], p["date"]) if m["date"][5:] == f"{MONTHS.index(month) + 1:02d}-{int(d):02d}" for x in match_numbers(m, [])]
            for n, dec in numbers(line):
                if dec == 0 and n <= max(24, most): continue  # counts and ranks: checked where they are fields
                if not any(shows(n, dec, v) for v in pool): bad.append(f"{p['id']}: {n:g} in: {line}")
    some(sorted(set(bad)))


@check
def B2_no_look_ahead():
    "nonsense results on and after the fixture's day change nothing"
    day = "2026-12-05"
    pred = with_fixtures({"E0": [(day, "Aston Villa", "Leeds"), (day, "Arsenal", "Chelsea")], "SP1": [(day, "Barcelona", "Getafe")]})
    def spoil(rows):
        for r in rows:
            if stats.day(r["Date"]) >= day:
                r.update(FTHG="9", FTAG="0", FTR="H", HTHG="9", HTAG="0", HxG="9.9", AxG="0.01", HS="60", AS="1", HST="40", AST="0", HC="30", AC="0", HF="0", AF="40", HR="0", AR="3")
    with Csvs() as c:
        for lg in ("E0", "SP1"): c.edit(f"2627_{lg}.csv", spoil)
        a, b = good_run(CSV, pred), good_run(c.path, pred)
    assert len(a["plans"]) == 3, f"{len(a['plans'])} plans of 3: {a['left_out']}"
    some([x["id"] for x, y in zip(a["plans"], b["plans"]) if x != y] + (["different plans"] if len(a["plans"]) != len(b["plans"]) else []), "later results changed")
    some([t["name"] for p in a["plans"] for t in p["teams"] if t["data_through"] >= day], "data_through not before the match")


@check
def B3_real_verdicts():
    "verdicts are 2-4 words and never contradict the match"
    bad = []
    for p, t, _ in teams():
        src = {m["date"]: m for m in played(t["name"], p["date"])}
        for m in t["last_matches"]:
            v, both, s = m["verdict"].lower(), (m["verdict"] + " " + m["why"]).lower(), src[m["date"]]
            w = f"{t['name']} {m['goals_for']}-{m['goals_against']} {m['opponent']}, xG {m['xg_for']}-{m['xg_against']}: {m['verdict']} / {m['why']}"
            margin = m["goals_for"] - m["goals_against"]
            if not 2 <= len(m["verdict"].split()) <= 4: bad.append("length: " + w)
            if margin >= 3 and re.search(r"wast|unluck|profligate|sloppy|missed|few chances", v): bad.append("big win: " + w)
            if re.search(r"(?<!un)lucky|fortunate", v) and m["xg_for"] is not None and (margin < 0 or m["xg_for"] > m["xg_against"]): bad.append("not lucky: " + w)
            if re.search(r"red card|sent off|ten men|10 men", both) and not (s["reds_for"] or s["reds_against"]): bad.append("no red: " + w)
            if re.search(r"(lost|threw|gave|dropped|let|blew|surrendered).{0,20}lead", v) and s["half_goals_for"] <= s["half_goals_against"]: bad.append("no half-time lead: " + w)
            if margin > 0 and re.search(r"\blost\b|defeat|beaten", v) or margin < 0 and re.search(r"\bwon\b|\bwin\b", v): bad.append("wrong result: " + w)
    some(sorted(set(bad)))


def facts(t):
    out = [x for q in t["problems"] + ([t["beaten_by"]] if t["beaten_by"] else []) for x in (q.get("title", ""), q["text"], q["evidence"])]
    out += [m[k] for m in t["last_matches"] for k in ("verdict", "why")] + [q["evidence"] for q in t["plan"]] + [i[k] for i in t["tactics"]["instructions"] for k in ("because", "evidence")]
    return out + [t["tactics"]["approach"]["evidence"]]


def advice(t): return [q[k] for q in t["plan"] for k in ("title", "text")] + [i["do"] for i in t["tactics"]["instructions"]] + [t["tactics"]["approach"]["text"]]


SENTENCES = lambda t: facts(t) + advice(t)
UNKNOWN = r"\bpress(?:ing|ed|es)?\b|\bwing|\bflank|\bcross(?:es|ing)?\b|counter-?attack|on the break\b|set[- ]pieces?|long balls?|\bheader|\baerial|midfield|left side|right side|down the (?:left|right)|penalty area|\bthe box\b|six-yard|high line|low block|possession|\btempo\b|passing|through balls?|\bdefenders?\b|\bstrikers?\b|goalkeeper'?s? (?:error|mistake)|formation|in behind(?! at half-time)|between the lines|tired|motivat|confiden"


@check
def B4_nothing_the_data_cannot_show():
    "facts never say where, how or by whom; advice never says a team already does such a thing; no causes, no broken text"
    bad = []
    for p, t, o in teams():
        both = "|".join(re.escape(x["name"]) for x in (t, o))
        habit = rf"(?:{both})(?:'s?)? (?:like to|tend to|usually|often|always|love to|prefer|press|play (?:long|wide|through)|cross|sit deep|defend deep|build|rely|are (?:good|strong|dangerous|weak) (?:in the air|on the (?:break|wing|flank|counter))|have (?:quick|fast|tall))"
        for s in facts(t) + [p["headline"]]:
            if m := re.search(UNKNOWN, s, re.I): bad.append(f"unknown to the data ({m[0]}): {s}")
        for s in advice(t):
            if m := re.search(habit, s, re.I): bad.append(f"a habit no file shows ({m[0]}): {s}")
        for s in facts(t) + advice(t) + [p["headline"]]:
            for label, rx in (("a cause", "$^" if s in advice(t) else r"\bbecause\b(?!.*(?:forecast|even though))|\bcaused\b|\bdue to\b|as a result of|\bled to\b"), ("broken text", r"\bnan\b|\bNone\b|\{|\}|\bnull\b|\?\?|  |\.\.|, and The |, but The | \.")):
                if m := re.search(rx, s): bad.append(f"{label} ({m[0]}): {s}")
    some(sorted(set(bad)), limit=9)




@check
def B5_docs():
    "docs/gameplan.md: every Repeats and Matters figure matches ours, with n; xG's gap is stated; a command reruns them"
    f = ROOT / "docs/gameplan.md"; assert f.exists(), "docs/gameplan.md is missing"
    text, bad, found = f.read_text(encoding="utf-8"), [], 0
    labels = {"Share of all shots": "shot_share", "Shots on target": "target_for", "Shots": "shots_for", "Shots allowed": "shots_against", "Goals scored": "goals_for", "Fouls committed": "fouls_for", "Corners won": "corners_for",
              "Expected goals created": "xg_for", "Shots on target allowed": "target_against", "Goals after half-time": "second_half_for", "Goals before half-time": "first_half_for", "Corners conceded": "corners_against", "Goals conceded": "goals_against",
              "Fouls won": "fouls_against", "Expected goals allowed": "xg_against", "Goals conceded after half-time": "second_half_against", "Goals per shot": "conversion", "Goals conceded before half-time": "first_half_against",
              "Expected goals per shot": "chance_size", "Goals above expected (finishing)": "finishing", "Shots that hit the target": "accuracy", "Red cards": "red_cards"}
    for label, star, repeats, matters, says in re.findall(r"^\| ([^|*]+?)( \*)? \| ([-\d.]+) \| ([-\d.]+) \| ([^|]+) \|$", text, re.M):
        key = labels.pop(label); found += 1
        r, n = stats.half_seasons(key, stats.NOW if star else stats.PAST); m, _ = stats.half_seasons(key, stats.NOW, "goals_diff")
        if abs(r - float(repeats)) > .0101 or abs(abs(m) - float(matters)) > .0101: bad.append(f"{label}: {repeats}, {matters}; ours {r:.3f} (n={n}), {m:.3f}")
        if n != (194 if star else 160): bad.append(f"{label}: n is {n}")
        if says.startswith("no") == (r >= .3 and key != "conversion"): bad.append(f"{label}: says '{says}' at {r:.2f}")
        ALLOWED[key] = says.startswith("yes")
    some(bad, "not reproduced"); assert not labels, f"missing rows {list(labels)}"
    assert "n = 160" in text and "n = 194" in text and "2026/27" in text and "python3 -m footy.ratings" in text, "n, season or command missing"


ALLOWED = {}


# Below 0.3 in our own calculation (correlation in brackets), so none may drive a plan.
WEAK = {"red cards (0.14 within a league season)": r"red card|sent off|ten men", "accuracy (0.15 for, 0.13 against)": r"(?:share|%|per ?cent|proportion) of (?:their |its |the )?shots (?:are |were |on )?(?:on )?target|accura",
        "goals per shot allowed (0.16, 0.20)": r"conced\w* (?:from )?(?:every|one in|1 in|\d+% of)|save(?:s|d)? (?:only |just )?\d", "being behind at half time (0.28), first-half goals conceded (0.27)": r"concede\w*[^.]*(?:before (?:the break|half)|first half)|behind at (?:the break|half)",
        "share of goals by half (-0.01, -0.15)": r"(?:share|%|per ?cent|most|half) of (?:their|its|the) goals[^.]*(?:half|break)", "finishing against xG (0.16, 0.11 this season)": r"(?:more|fewer) goals than (?:their|its|the) (?:chances|expected)"}


@check
def B5_plans_rest_on_repeatable_measures():
    "every plan point and measured instruction names measures that repeat at 0.3 or more in our own calculation, and no wording leans on a weak one"
    bad, good = [], {k: stats.half_seasons(k, stats.NOW if stats.MEASURES[k][0].startswith("xg") or "xg" in stats.MEASURES[k][0] else stats.PAST)[0] >= .3 for k in stats.MEASURES}
    for p, t, q in points(doc()):
        if not q["measures"] and q["basis"] != "our results": bad.append(short(p, t) + " point without measures")  # results are history, checked in balance_checks C3
        bad += [f"{m} drives a point in {short(p, t)}" for m in q["measures"] if not good.get(m)]
        bad += [f"{k}: {q['title']}. {q['evidence']}" for k, rx in WEAK.items() if re.search(rx, f"{q['title']}. {q['evidence'].split(';')[0] if q['basis'] in ('our strength', 'our best measure') else '' if q['basis'] == 'our results' else q['evidence']}", re.I)]  # what the opponent lets happen is context there
    for p, t, _ in teams(): bad += [f"{m} in {i['phase']} of {short(p, t)}" for i in t["tactics"]["instructions"] for m in i["measures"] if not good.get(m)]
    some(sorted(set(bad)))


def masked(q, names):
    s = q["title"]
    for n in names: s = s.replace(n, "TEAM")
    return re.sub(r"\d+(\.\d+)?", "#", s).lower()


@check
def B6_title_variety():
    "no plan title (names and numbers masked) is more than a third of all points"
    c = Counter(masked(q, (p["home"], p["away"])) for p, _, q in points(doc())); n = sum(c.values())
    assert n, "no plan points"
    title, most = c.most_common(1)[0]
    assert most <= n / 3, f"'{title}' is {most} of {n} points"


@check
def B6_plan_changes_with_the_opponent():
    "one team against all 19 others gets different plans, not one plan with the names swapped"
    others = [t for t in sorted(BY["E0"]) if t != "Aston Villa"]
    d = good_run(CSV, with_fixtures({"E0": [("2026-12-26", "Aston Villa", o) for o in others]}))
    assert len(d["plans"]) == 19, f"{len(d['plans'])} plans of 19"
    titles = Counter(tuple(masked(q, ("Aston Villa", p["away"])) for q in p["teams"][0]["plan"]) for p in d["plans"])
    assert len(titles) >= 4 and max(titles.values()) <= 9, f"only {len(titles)} different sets of titles; the commonest serves {max(titles.values())} of 19 opponents"




# ---------------------------------------------------------------- Task E

ORDER = ["Without the ball", "With the ball", "Corners", "First half", "After half-time", "If ahead", "If behind"]
FORECAST = {fixture_id(c, f): f for c, f in FIX}
PHRASE = {"create xG": "xg_for", "allow xG": "xg_against", "score goals": "goals_for", "concede goals": "goals_against", "take shots": "shots_for", "allow shots": "shots_against", "win corners": "corners_for",
          "concede corners": "corners_against", "score goals before half-time": "first_half_for", "score goals after half-time": "second_half_for", "concede goals after half-time": "second_half_against",
          "take shots on target": "target_for", "have shots on target": "target_for", "allow shots on target": "target_against", "hit target": "target_for"}
RATED = {}


def rating(p, team, key):
    """(value, rank, of, league average, how many are strictly worse), as documented."""
    lg = rated_in(p, team)
    if (lg, p["date"], key) not in RATED:
        d, sign, dec = stats.MEASURES[key]; raw = {x: DEFS[d](played(x, p["date"], lg)) for x in BY[lg] if len(played(x, p["date"], lg)) >= 5}
        RATED[lg, p["date"], key] = raw, {x: round(v, dec) for x, v in raw.items() if v is not None}, sign
    raw, shown, sign = RATED[lg, p["date"], key]; v = shown[team]
    return v, 1 + sum(sign * o > sign * v for o in shown.values()), len(shown), stats.mean(raw.values()), sum(sign * o < sign * v for o in shown.values())


def place_is_right(words, r):
    """'second best', 'the worst', '17th of 20', '7th best', 'mid-table' against a rating."""
    _, rank, of, _, worse = r; n = {"the": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6}; first = words.split()[0]
    if m := re.match(r"(\d+)(?:st|nd|rd|th) (of (\d+)|best)", words): return int(m[1]) == rank and (m[3] is None or int(m[3]) == of)
    if words.endswith("best"): return n[first] == rank
    if words.endswith("worst"): return n[first] == worse + 1
    return words == "mid-table" and of / 3 < rank <= 2 * of / 3


PLACE = r"(the best|the worst|\w+ best|\w+ worst|\d+\w\w of \d+|\d+\w\w best|mid-table)"


def rated_facts(p, text):
    """[(problem)] for every 'X create 1.5 xG a match, second best in ...' in a sentence."""
    bad = []; names = "|".join(re.escape(p[s]) for s in ("home", "away"))
    for team, verb, value, what, words in re.findall(rf"({names}) (create|allow|score|concede|take|win) ([\d.]+) (xG|goals after half-time|goals before half-time|goals|shots on target|shots|corners) a match, {PLACE}", text):
        r = rating(p, team, PHRASE[f"{verb} {what}"])
        if not shows(float(value), 1, r[0]) or not place_is_right(words, r): bad.append(f"{p['id']}: '{team} {verb} {value} {what}, {words}', want {r[0]}, {r[1]} of {r[2]}")
    for team, value, rank, of, avg, verb, what in [(a, c, e, f, g, b, d) for a, b, c, d, e, f, g in re.findall(rf"({names}) (create|allow|score|concede|take|win|have|hit) ([\d.]+) (xG|goals after half-time|goals before half-time|goals|shots on target|shots|corners) per match \((\d+)\w\w of (\d+)(?: in [^,]+)?, (?:league )?average ([\d.]+)\)", text)]:
        r = rating(p, team, PHRASE[f"{verb} {what}"]); dec = len(value.partition(".")[2])
        if not shows(float(value), dec, r[0]) or (int(rank), int(of)) != r[1:3] or not shows(float(avg), dec, r[3]): bad.append(f"{p['id']}: '{team} {verb} {value} {what} ({rank} of {of}, {avg})', want {r}")
    return bad


@check
def E2_rated_numbers():
    "every 'value, rank, league average' in plans, tactics, duel text and headlines equals our own rating"
    bad, n = [], 0
    for p, t, _ in teams():
        for s in SENTENCES(t) + [p["headline"]]:
            n += len(re.findall(r"a match, |per match \(", s)); bad += rated_facts(p, s)
    assert n > 1500, f"only {n} rated facts found (check problem)"
    some(sorted(set(bad)))


def counts(p, team):
    """The last-ten counts that 'because' sentences use."""
    ms, lg = played(team, p["date"])[-10:], LEAGUE.get(team, "CL"); every = [m for x in BY[lg] for m in played(x, p["date"], lg)]
    x, s = (stats.mean([m[k] for m in every]) for k in ("xg_for", "shots_for")); g = lambda m: m["goals_for"] - m["goals_against"]
    led = [m for m in ms if m["half_goals_for"] > m["half_goals_against"]]; behind = [m for m in ms if m["half_goals_for"] < m["half_goals_against"]]
    return dict(n=len(ms), led=len(led), kept=sum(g(m) > 0 for m in led), slipped=sum(g(m) <= 0 for m in led), behind=len(behind), rescued=sum(g(m) >= 0 for m in behind), beaten=sum(g(m) < 0 for m in behind),
                blanks=sum(m["goals_for"] == 0 for m in ms), before_for=sum(m["half_goals_for"] for m in ms), after_for=sum(m["goals_for"] - m["half_goals_for"] for m in ms), after_against=sum(m["goals_against"] - m["half_goals_against"] for m in ms),
                wasted=sum(m["xg_for"] is not None and m["xg_for"] >= x and m["xg_for"] - m["goals_for"] >= .75 for m in ms),
                harmless=sum(m["xg_for"] is not None and m["shots_for"] >= s and m["xg_for"] < x for m in ms))


SAY = {"xg_for": ("create", "xG", "chances created"), "xg_against": ("allow", "xG", "chances allowed"), "goals_for": ("score", "goals", "goals scored"), "goals_against": ("concede", "goals", "goals conceded"),
       "shots_for": ("take", "shots", "shots taken"), "shots_against": ("allow", "shots", "shots allowed"), "target_for": ("have", "shots on target", "shots on target"), "target_against": ("allow", "shots on target", "shots on target allowed"),
       "corners_for": ("win", "corners", "corners won"), "corners_against": ("concede", "corners", "corners conceded"), "first_half_for": ("score", "goals before half-time", "goals before half-time"),
       "second_half_for": ("score", "goals after half-time", "goals after half-time"), "second_half_against": ("concede", "goals after half-time", "goals conceded after half-time")}
BY_VERB = {(v, u): k for k, (v, u, _) in SAY.items()}; BY_NAME = {n: k for k, (_, _, n) in SAY.items()}; UNIT = "|".join(sorted({u for _, u, _ in SAY.values()}, key=len, reverse=True))
MEET = {"xg_for": "xg_against", "goals_for": "goals_against", "shots_for": "shots_against", "target_for": "target_against", "corners_for": "corners_against", "first_half_for": None, "second_half_for": "second_half_against"}
VERBS = "create|allow|score|concede|take|have|win"; LG = r"(?: in (?:the )?(?:Premier League|La Liga|Serie A|Bundesliga|Ligue 1|Eredivisie|Primeira Liga|Belgian Pro League|Super Lig|Greek Super League|Scottish Premiership|Champions League))?"
RANKED = rf"(?:(?P<av>an average |only )?(?P<place>{PLACE[1:-1]}){LG}(?P<best> but (?:still )?their best measure)?)"


def ranked(tag): return re.sub(r"\(\?P<(\w+)>", lambda m: f"(?P<{m[1]}{tag}>", RANKED)


def best_measure(p, team):
    """All measures with this team's highest place in its league, from the list in docs/gameplan.md."""
    keys = [k for k in SAY if not k.startswith("goals_")]; r = {}
    for k in keys:
        try: r[k] = rating(p, team, k)
        except (KeyError, ZeroDivisionError): pass
    if "xg_for" not in r:
        for k in ("goals_for", "goals_against"): r[k] = rating(p, team, k)
    q = {k: 1 - (x[1] - 1) / (x[2] - 1) for k, x in r.items()}
    return [k for k in q if q[k] == max(q.values())]


@check
def E2_because_is_true():
    "every 'because' is one of the known kinds of fact and its numbers are right, for the right team"
    bad, kinds = [], Counter(); times = lambda x: {"once": 1, "twice": 2, "none": 0, "both": 2, "it": 1}.get(x) if not x.isdigit() else int(x)
    for p, t, o in teams():
        N2 = "|".join(re.escape(x) for x in sorted((p["home"], p["away"]), key=len, reverse=True)); C = {p[s]: counts(p, p[s]) for s in ("home", "away")}; f = FORECAST[p["id"]]["expected_goals"]
        goals = {p["home"]: f["home"], p["away"]: f["away"]}; other = {p["home"]: p["away"], p["away"]: p["home"]}; X = rf"(?P<%s>{N2})"
        def value(team, key, v, place, average, best):
            """One rated number: amount, place, and the words around a best measure."""
            r = rating(p, team, key); third = 1 if r[1] <= r[2] / 3 else 3 if r[1] > 2 * r[2] / 3 else 2
            return shows(float(v), 1, r[0]) and place_is_right(place, r) and (not best or key in best_measure(p, team) and third == (2 if average and average.startswith("an") else 3)) and bool(best) == bool(average)
        for i in t["tactics"]["instructions"]:
            s = i["because"]; left = [s.rstrip(".")]; ok = True
            def use(kind, rx, right):
                """Takes a fact of this kind out of what is left; right(match) says whether it is true."""
                nonlocal ok
                for m in re.finditer(rx, left[0]):
                    kinds[kind] += 1
                    if not right(m): ok = False; bad.append(f"{short(p, t)} {i['phase']}, {kind}: {s}")
                left[0] = re.sub(rx, "#", left[0])
            G = lambda m, *k: [m.groupdict().get(x) for x in k]
            pair = lambda m, ka, kd: MEET.get(ka) == kd or ka == kd in ("first_half_for", "corners_for")
            v = r"(?P<%s>\d+\.\d)"
            # two teams in one sentence
            use("meet", rf"{X % 'a'}(?:'s|') {v % 'v1'} (?P<u>{UNIT}) a match, {ranked('1')}, meet the {v % 'v2'} that {X % 'd'} (?P<verb>{VERBS}), {ranked('2')}", lambda m: (lambda ka, kd: ka and kd and m["a"] != m["d"] and pair(m, ka, kd) and value(m["a"], ka, m["v1"], *G(m, "place1", "av1", "best1")) and value(m["d"], kd, m["v2"], *G(m, "place2", "av2", "best2")))(next((BY_VERB[x, m["u"]] for x in ("create", "take", "have", "win", "score") if (x, m["u"]) in BY_VERB), None), BY_VERB.get((m["verb"], m["u"]))))
            use("usually", rf"{X % 'd'} usually (?P<v0>{VERBS}) {v % 'v2'} (?P<u>{UNIT}), {ranked('2')}; {X % 'a'} usually (?P<verb>{VERBS}) {v % 'v1'}, {ranked('1')}", lambda m: (lambda ka, kd: m["a"] != m["d"] and pair(m, ka, kd) and value(m["a"], ka, m["v1"], *G(m, "place1", "av1", "best1")) and value(m["d"], kd, m["v2"], *G(m, "place2", "av2", "best2")))(BY_VERB.get((m["verb"], m["u"])), BY_VERB.get((m["v0"], m["u"]))))
            W = "|".join(sorted(BY_NAME, key=len, reverse=True))
            use("for", rf"For (?P<w1>{W}), {X % 'a'} are {ranked('1')} \({v % 'v1'} a match\); for (?P<w2>{W}), {X % 'd'} are {ranked('2')} \({v % 'v2'}\)", lambda m: m["a"] != m["d"] and pair(m, BY_NAME[m["w1"]], BY_NAME[m["w2"]]) and value(m["a"], BY_NAME[m["w1"]], m["v1"], *G(m, "place1", "av1", "best1")) and value(m["d"], BY_NAME[m["w2"]], m["v2"], *G(m, "place2", "av2", "best2")))
            use("average match", rf"An average match brings {X % 'a'} {v % 'v1'} (?P<u>{UNIT}) \({ranked('1')}\), and {X % 'd'} (?P<verb>{VERBS}) {v % 'v2'} \({ranked('2')}\)", lambda m: (lambda ka, kd: m["a"] != m["d"] and pair(m, ka, kd) and value(m["a"], ka, m["v1"], *G(m, "place1", "av1", "best1")) and value(m["d"], kd, m["v2"], *G(m, "place2", "av2", "best2")))(next(BY_VERB[x, m["u"]] for x in ("create", "take", "have", "win", "score") if (x, m["u"]) in BY_VERB), BY_VERB.get((m["verb"], m["u"]))))
            use("average", rf"{X % 'a'} average {v % 'v1'} (?P<u>corners|goals before half-time) \({ranked('1')}\), {X % 'd'} {v % 'v2'} \({ranked('2')}\)", lambda m: (lambda k: m["a"] != m["d"] and value(m["a"], k, m["v1"], *G(m, "place1", "av1", "best1")) and value(m["d"], k, m["v2"], *G(m, "place2", "av2", "best2")))("corners_for" if m["u"] == "corners" else "first_half_for"))
            def doubted(m):
                """'X take 15 shots a match, fifth best, but the forecast gives them only 1.3 goals': the number is X's, and the end of the pitch is the same."""
                nonlocal ok
                kinds["doubted"] += 1; k = BY_VERB.get((m["verb"], m["u"])); made = bool(m["only"])
                if not (near(m["v2"], m["a"] if made else other[m["a"]]) and k and k.endswith("_for") == made and m["a"] == t["name"]): bad.append(f"{short(p, t)} {i['phase']}, doubted: {s}")
                return m["fact"]
            near = lambda x, team: shows(float(x), 1, goals[team])
            left[0] = re.sub(rf"(?P<fact>{X % 'a'} (?P<verb>{VERBS}) \d+\.\d (?P<u>{UNIT}) a match, {ranked('')}), but the forecast (?:(?P<only>gives them only) |has them conceding ){v % 'v2'} goals", doubted, left[0])
            # one team; a second number without a unit takes the unit of the first
            use("no better", rf"{X % 'a'} have no better measure than (?P<w>{W}), (?P<g>average|low) as it is \({v % 'v'} a match, (?P<place>\d+\w\w of \d+){LG}\)", lambda m: value(m["a"], BY_NAME[m["w"]], m["v"], m["place"], "an" if m["g"] == "average" else "only", True))
            unit = re.search(rf"\d ({UNIT}) a match|[Mm]easure than ({W}),", s); u0 = (unit[1] or SAY[BY_NAME[unit[2]]][1]) if unit else ""
            worth = rf"(?:, though those are worth only {v % 'xg'} xG|, but only {v % 'xg2'} xG comes from them)?"
            use("rated", rf"{X % 'a'} (?P<verb>{VERBS}) {v % 'v'}(?: (?P<u>{UNIT}) a match)?, {ranked('')}{worth}", lambda m: (k := BY_VERB.get((m["verb"], m["u"] or u0))) is not None and value(m["a"], k, m["v"], *G(m, "place", "av", "best")) and (not (m["xg"] or m["xg2"]) or shows(float(m["xg"] or m["xg2"]), 1, rating(p, m["a"], "xg_for" if k.endswith("for") else "xg_against")[0])))
            # the forecast
            near = lambda x, team: shows(float(x), 1, goals[team]); way = lambda x, w: w == ("likely enough" if float(x) >= 1.6 else "possible but not likely" if float(x) < 1.1 else "possible"); hope = "(?P<w>likely enough|possible but not likely|possible)"
            use("forecast", rf"[Tt]he forecast gives {X % 'a'} {v % 'v'} goals", lambda m: near(m["v"], m["a"])); use("forecast", rf"[Tt]he forecast has {X % 'a'} conceding {v % 'v'} goals", lambda m: near(m["v"], other[m["a"]]))
            use("forecast two", rf"The forecast expects {v % 'v'} goals from {X % 'a'} and {v % 'x'} from {X % 'b'}", lambda m: near(m["v"], m["a"]) and near(m["x"], m["b"]) and m["a"] != m["b"])
            use("forecast two", rf"{X % 'a'} {v % 'v'}, {X % 'b'} {v % 'x'}: those are the goals the forecast expects", lambda m: near(m["v"], m["a"]) and near(m["x"], m["b"]) and m["a"] != m["b"])
            use("forecast two", rf"On the forecast, {X % 'a'} are worth {v % 'v'} goals here and {X % 'b'} {v % 'x'}", lambda m: near(m["v"], m["a"]) and near(m["x"], m["b"]) and m["a"] != m["b"])
            use("forecast two", rf"{X % 'a'} are expected to score {v % 'v'} over the ninety minutes, {X % 'b'} {v % 'x'}", lambda m: near(m["v"], m["a"]) and near(m["x"], m["b"]) and m["a"] != m["b"])
            use("forecast two", rf"The forecast has {v % 'v'} goals in this match, {v % 'x'} of them for {X % 'b'}", lambda m: (shows(float(m["v"]), 1, sum(goals.values())) or shows(float(m["v"]), 1, sum(round(x, 1) for x in goals.values()))) and near(m["x"], m["b"]))
            for rx in (rf"The forecast expects {v % 'v'} goals from {X % 'a'}, so a way back is {hope}", rf"With {v % 'v'} goals expected from {X % 'a'}, a way back is {hope}", rf"The forecast has {v % 'v'} goals for {X % 'a'} against (?:{N2}): a way back is {hope}", rf"A way back is {hope}: {X % 'a'} are expected to score {v % 'v'} against (?:{N2})"):
                use("way back", rx, lambda m: near(m["v"], m["a"]) and m["a"] == t["name"] and way(m["v"], m["w"]))
            # counts from the last matches
            span = r"(?:the|their) last (?P<n>\d+) (?P<comp>[A-Z][\w ]+?) matches"; T = r"(?P<%s>once|twice|\d+(?= times)|\d+)(?: times)?"; grp = r"(?P<g>it|both|all (?P<g2>\d+)|(?P<g3>\d+) of (?:them|those matches)|none(?: of (?:them|those matches))?)"
            amount = lambda m, total: total if (m["g"] in ("it", "both") or m["g"].startswith("all")) and (not m["g2"] or int(m["g2"]) == total) and (m["g"] != "both" or total == 2) else 0 if m["g"].startswith("none") else int(m["g3"]) if m["g3"] else None
            K = lambda m, key, k: (int(m["n"]), k) == (C[m["a"]]["n"], C[m["a"]][key])
            use("led", rf"{X % 'a'} led at half-time in (?P<k>\d+) of {span} and (?P<e>failed to win|won) {grp}", lambda m: K(m, "led", int(m["k"])) and amount(m, C[m["a"]]["led"]) == C[m["a"]]["slipped" if m["e"][0] == "f" else "kept"])
            use("led", rf"In {span}, {X % 'a'} were ahead at the break {T % 'k'} and (?P<h>held on in (?P<h2>\d+|none)|held on|didn't hold on)", lambda m: K(m, "led", times(m["k"])) and C[m["a"]]["kept"] == (times(m["h2"]) if m["h2"] else 1 if m["h"] == "held on" else 0))
            use("led", rf"{X % 'a'} took (?P<k>a lead|\d+ leads) into half-time over {span} and won {grp}", lambda m: K(m, "led", 1 if m["k"] == "a lead" else int(m["k"].split()[0])) and amount(m, C[m["a"]]["led"]) == C[m["a"]]["kept"])
            use("behind", rf"{X % 'a'} were behind at half-time in (?P<k>\d+) of {span} and (?P<e>avoided defeat in|lost) {grp}", lambda m: K(m, "behind", int(m["k"])) and amount(m, C[m["a"]]["behind"]) == C[m["a"]]["rescued" if m["e"][0] == "a" else "beaten"])
            use("behind", rf"{X % 'a'} trailed at the break {T % 'k'} in {span}, and took something from (?P<h>\d+|none)(?: of those matches)?", lambda m: K(m, "behind", times(m["k"])) and times(m["h"]) == C[m["a"]]["rescued"])
            use("behind", rf"{X % 'a'} went in losing in (?P<k>\d+) of {span} and lost {grp} in the end", lambda m: K(m, "behind", int(m["k"])) and amount(m, C[m["a"]]["behind"]) == C[m["a"]]["beaten"])
            first = None
            use("both halves", rf"{X % 'a'} (?P<e>led at the break|were behind at half-time) in (?P<k>\d+|none) of {span}, and {X % 'b'} (?P<e2>led at the break|were behind at half-time) in (?P<k2>\d+|none) of (?:their last (?P<n2>\d+) [A-Z][\w ]+? matches|theirs)", lambda m: m["a"] != m["b"] and (int(m["n"]), times(m["k"])) == (C[m["a"]]["n"], C[m["a"]]["led" if m["e"][0] == "l" else "behind"]) and times(m["k2"]) == C[m["b"]]["led" if m["e2"][0] == "l" else "behind"] and (int(m["n2"]) if m["n2"] else int(m["n"])) == C[m["b"]]["n"])
            use("wasted", rf"{X % 'a'} had good chances and wasted them in (?P<k>\d+) of {span}", lambda m: K(m, "wasted", int(m["k"])))
            use("harmless", rf"[Ii]n (?P<k>\d+) of {span} {X % 'a'} (?:had at least an average number of shots but below-average chances|shot as often as an average side or more but had below-average chances)", lambda m: K(m, "harmless", int(m["k"])))
            use("blanks", rf"{X % 'a'} failed to score in (?P<k>\d+) of {span}", lambda m: K(m, "blanks", int(m["k"])))
            use("late goals", rf"(?:(?P<all>[Aa]ll) (?P<k>\d+)|(?P<k1>\d+)) of {X % 'a'}(?:'s|') (?:(?P<tot>\d+) )?goals in {span} came after half-time", lambda m: (lambda c, k: k == c["after_for"] and (k if m["all"] else int(m["tot"])) == c["after_for"] + c["before_for"] and int(m["n"]) == c["n"])(C[m["a"]], int(m["k"] or m["k1"])))
            use("second halves", rf"{X % 'a'} are (?P<w>even|ahead|behind) on second-half goals in {span}: (?P<x>\d+) scored, (?P<y>\d+) conceded", lambda m: (int(m["n"]), int(m["x"]), int(m["y"])) == (C[m["a"]]["n"], C[m["a"]]["after_for"], C[m["a"]]["after_against"]) and m["w"] == ("even" if m["x"] == m["y"] else "ahead" if int(m["x"]) > int(m["y"]) else "behind"))
            rest = re.sub(r"\band\b|\bbut\b|\balthough\b|[\s.,;#]", "", left[0])
            if rest: bad.append(f"unknown kind of fact in {short(p, t)}: {s} -> {left[0]}")
    assert sum(kinds.values()) > 600, f"only {sum(kinds.values())} facts read (check problem)"
    some(sorted(set(bad)), limit=int(os.environ.get('LIMIT', '6')))


@check
def E2_a_doubt_is_one():
    "'but the forecast ...' follows a number only where the forecast pulls the other way: 1.3 goals or fewer made, more than 1.1 conceded"
    some(sorted({f"{short(p, t)} {i['phase']}: {i['because']}" for p, t, _ in teams() for i in t["tactics"]["instructions"] for m in re.finditer(r"but the forecast (gives them only|has them conceding) ([\d.]+)", i["because"]) if (float(m[2]) > 1.3 if m[1][0] == "g" else float(m[2]) <= 1.1)}))


@check
def E1_phases():
    "4 to 6 instructions in the fixed order, no repeats, the always-present ones there; kind and measures fit"
    bad = []
    for p, t, _ in teams():
        c = t["tactics"]; names = [i["phase"] for i in c["instructions"]]
        if names != [x for x in ORDER if x in names] or not {"Without the ball", "With the ball", "After half-time"} <= set(names) or not 4 <= len(names) <= 6: bad.append(f"{short(p, t)}: {names}")
        for i in c["instructions"]:
            if i["kind"] not in ("measured", "judgement") or (i["kind"] == "measured") != bool(i["measures"]) or not i["do"] or not i["because"] or not i["evidence"]: bad.append(f"{short(p, t)} {i['phase']}: {i['kind']}, {i['measures']}")
        if not all(c["approach"].get(k) for k in ("name", "text", "evidence")): bad.append(short(p, t) + " approach")
    some(bad)


@check
def E1_boards():
    "board numbers are possible on a pitch, one team's and both together: no forward beyond the other's back line, room between the lines, names of width and depth in range"
    bad = []; pairs = [("With the ball", "Without the ball"), ("Without the ball", "With the ball"), ("After half-time",) * 2, ("If ahead", "If behind"), ("If behind", "If ahead")]
    for p in doc()["plans"]:
        B = [{i["phase"]: i["board"] for i in t["tactics"]["instructions"]} for t in p["teams"]]
        for t, bs in zip(p["teams"], B):
            for phase, b in bs.items():
                if set(b) != {"line", "length", "width", "forward"} or not (5 <= b["line"] <= 60 and 18 <= b["length"] <= 60 and 35 <= b["width"] <= 85 and 0 <= b["forward"] <= 10 and b["line"] + b["length"] <= 100): bad.append(f"{short(p, t)} {phase}: {b}")
        for x, y in pairs:
            h, a = B[0].get(x), B[1].get(y)
            if not h or not a: continue
            if h["line"] + a["line"] > 80: bad.append(f"{p['id']} {x}: back lines {h['line']} + {a['line']} leave no room")
            for u, v, w in ((h, a, "home"), (a, h, "away")):
                if u["line"] + u["length"] > 100 - v["line"] + 5: bad.append(f"{p['id']} {x}/{y}: {w} forwards at {u['line'] + u['length']}, other back line at {100 - v['line']}")
    some(bad)


@check
def E3_approaches_fit():
    "clear underdogs are not told to dominate, clear favourites not to sit back; two waiting plans are commented on; plans change with the opponent"
    attack = {"Pin them back", "Take charge early", "Wear them down", "Patient pressure", "Attack with cover behind"}; wait = {"Protect the box first", "Stay compact and break", "Stand firm and pick your moments", "Keep it close and use the corners", "Stay in it, then go late"}
    bad = []
    for p, t, o in teams():
        pr = FORECAST[p["id"]]["probs"]; me, them = pr[t["side"]], pr[o["side"]]; name = t["tactics"]["approach"]["name"]
        if me < them - .1 and name in attack or me > them + .1 and name in wait: bad.append(f"{short(p, t)}: {me:.0%} v {them:.0%} gets '{name}'")
        if name in wait and o["tactics"]["approach"]["name"] in wait and not re.search(r"wait|careful|slow start", t["tactics"]["approach"]["text"]): bad.append(f"{short(p, t)}: both sit back without comment")
        w = [int(x) for x in re.findall(r"(\d+)%", t["tactics"]["approach"]["evidence"])]
        flag = whole([pr["home"], pr["draw"], pr["away"]]); flag = flag if t["side"] == "home" else flag[::-1]
        if w[:3] != flag: bad.append(f"{short(p, t)}: forecast {w}, want {me:.3f} {pr['draw']:.3f} {them:.3f}")
    c = Counter(t["tactics"]["approach"]["name"] for _, t, _ in teams())
    if c.most_common(1)[0][1] > len(teams()) / 3: bad.append(f"one approach for {c.most_common(1)}")
    some(bad)
    for p in doc()["plans"]:
        a, b = ({i["do"] for i in t["tactics"]["instructions"]} for t in p["teams"])
        if a & b: bad.append(f"{p['id']}: both teams told '{(a & b).pop()}'")
    some(bad)


@check
def E5_champions_league_numbers():
    "teams without league files: both sides rated on this season's Champions League, ranks of 36, and the small sample is stated"
    some([p["id"] for p in doc()["plans"] if rated_in(p, p["home"]) == "CL" and not all("small sample" in " ".join(q["text"] for q in t["plan"]) and "small sample" in t["tactics"]["approach"]["evidence"] and "of 36" in t["plan"][0]["evidence"] for t in p["teams"])])
    assert sum(rated_in(p, p["home"]) == "CL" for p in doc()["plans"]) == 7


@check
def E_weak_evidence():
    "facts resting on fewer than 5 matches say so"
    bad = []
    for p, t, _ in teams():
        for i in t["tactics"]["instructions"]:
            for k in re.findall(r"(?:led|were behind) at half-time in (\d+) of [^,]*? and (?:won|lost|failed|avoided)", i["because"]):
                if int(k) < 5 and "weak evidence" not in i["because"] + i["evidence"]: bad.append(f"{short(p, t)}: {i['because']} / {i['evidence']}")
    some(bad)


@check
def T_teasers():
    "every number and result in a front-page teaser is true, and nothing with a number is left unexplained"
    bad, masks = [], Counter(); word = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
    for p in doc()["plans"]:
        text = left = p["teaser"] or ""; f = FORECAST[p["id"]]; w = {p[s]: f["probs"][s] for s in ("home", "away")}; W = whole([f["probs"][k] for k in ("home", "draw", "away")]); W = {p["home"]: W[0], p["away"]: W[2]}; names = "|".join(re.escape(n) for n in w)
        if not text: bad.append(p["id"] + ": no teaser"); continue
        M = {n: played(n, p["date"])[-10:] for n in w}; C = {n: counts(p, n) for n in w}; pc = lambda v: str(next(W[n] for n in w if w[n] == v))
        x = {n: stats.mean([m["xg_for"] for t in BY[LEAGUE.get(n, "CL")] for m in played(t, p["date"], LEAGUE.get(n, "CL"))]) for n in w}
        g = lambda m: m["goals_for"] - m["goals_against"]
        def use(rx, right):
            nonlocal left
            for m in re.finditer(rx, left):
                if not right(*m.groups()): bad.append(f"{p['id']}: '{m[0]}'")
            left = re.sub(rx, " ", left)
        def game(n, venue, opp, d, month): return next((m for m in M[n] if m["opponent"] == opp and m["date"][5:] == f"{MONTHS.index(month) + 1:02d}-{int(d):02d}" and m["venue"] == ("H" if venue == "at home to" else "A")), None)
        place = r"(at home to|away to) (.+?) on (\d+) ([A-Z]\w+)"; span = r"their last (\d+) [\w ]+? matches"; group = lambda q, total: total if q in ("it", "both") or q.startswith("all") else int(q.split()[0])
        use(rf"({names}) were (\d+)-(\d+) up at half-time {place} and (drew|lost) (\d+)-(\d+)\.", lambda n, a, b, v, o, d, mo, e, c, k: (m := game(n, v, o, d, mo)) and (m["half_goals_for"], m["half_goals_against"], m["goals_for"], m["goals_against"]) == (int(a), int(b), int(c), int(k)) and (g(m) == 0) == (e == "drew"))
        use(rf"({names}) led at half-time in (\d+) of {span} and failed to win (it|both|all \d+|\d+ of them)\.", lambda n, k, t, q: (int(k), int(t)) == (C[n]["led"], C[n]["n"]) and group(q, C[n]["led"]) == C[n]["slipped"])
        use(rf"({names}) have conceded at least twice after half-time in (\d+) of {span}\.", lambda n, k, t: int(k) == sum(m["goals_against"] - m["half_goals_against"] >= 2 for m in M[n]) and int(t) == len(M[n]))
        use(rf"({names}) have gone in behind at half-time in (\d+) of {span}\.", lambda n, k, t: (int(k), int(t)) == (C[n]["behind"], C[n]["n"]))
        use(rf"({names}) lost (\d+)-(\d+) {place}\.", lambda n, a, b, v, o, d, mo: (m := game(n, v, o, d, mo)) and (m["goals_for"], m["goals_against"]) == (int(a), int(b)))
        use(rf"({names}) have given up far more chances than an average side in (\d+) of {span}\.", lambda n, k, t: int(k) == sum(m["xg_against"] is not None and m["xg_against"] >= 1.2 * x[n] for m in M[n]))
        use(rf"({names}) have failed to score in (\d+) of {span}\.", lambda n, k, t: (int(k), int(t)) == (C[n]["blanks"], C[n]["n"]))
        use(rf"({names}) had chances worth ([\d.]+) goals {place} but (?:scored only (\w+), and didn't win|(didn't score))\.", lambda n, v, ve, o, d, mo, k, zero: (m := game(n, ve, o, d, mo)) and shows(float(v), 1, m["xg_for"]) and g(m) <= 0 and m["goals_for"] == (0 if zero else word.index(k)))
        use(rf"({names}) have been clearly the better side in (\d+) of {span} without winning any of the (\d+)\.", lambda n, k, t, k2: k == k2 and int(k) == sum(m["xg_for"] is not None and m["xg_for"] - m["xg_against"] >= .5 and g(m) <= 0 for m in M[n]))
        run = {n: next((i for i, m in enumerate(M[n][::-1]) if g(m) > 0), len(M[n])) for n in w}
        use(rf"({names}) have not won in (\d+) [\w ]+? matches\.", lambda n, k: int(k) == run[n]); use(rf"({names}) have not won any of {span}\.", lambda n, k: run[n] == len(M[n]) == int(k))
        use(rf"({names}) last lost a [\w ]+? match {place}, going down (\d+)-(\d+)\.", lambda n, v, o, d, mo, a, b: (m := game(n, v, o, d, mo)) and m is [q for q in M[n] if g(q) < 0][-1] and (m["goals_for"], m["goals_against"]) == (int(a), int(b)))
        use(rf"Not much has gone wrong for ({names}), who are unbeaten in {span}\.", lambda n, k: all(g(m) >= 0 for m in M[n]) and int(k) == len(M[n]))
        use(rf"({names}) (?:create|allow|score|concede|take|win) [\d.]+ [\w\- ]+? a match, {PLACE}", lambda *a: True)  # numbers: E2_rated_numbers
        order = sorted(w.values(), reverse=True)
        use(r"hardly separate them, (\d+)% to (\d+)%", lambda a, b: [a, b] == [pc(v) for v in order] and int(a) - int(b) <= 4)
        use(rf"The forecast leans slightly to ({names}), (\d+)% to (\d+)%, so one good idea", lambda n, a, b: w[n] == order[0] and [a, b] == [pc(v) for v in order] and 4 < int(a) - int(b) <= 10)
        use(rf"({names}) ahead, (\d+)% to (\d+)%", lambda n, a, b: w[n] == order[0] and [a, b] == [pc(v) for v in order])
        use(rf"({names}) are (?:still )?favourites at (\d+)%", lambda n, a: w[n] == order[0] and a == pc(w[n]))
        use(rf"({names}) are still the likelier winners at (\d+)%, but that leaves (\d+)% for something else", lambda n, a, b: a == pc(w[n]) and int(a) + int(b) == 100 and w[n] == order[0])
        use(rf"[Tt]he forecast gives ({names}) (\d+)%", lambda n, a: a == pc(w[n])); use(rf"[Tt]he forecast gives ({names}) ([\d.]+) goals", lambda n, v: shows(float(v), 1, f["expected_goals"]["home" if n == p["home"] else "away"]))
        if re.search(r"likely score|predicted score", text, re.I): bad.append(f"{p['id']}: gives away the likely score: {text}")
        if re.search(r"likeliest", left): bad.append(f"{p['id']}: calls something likeliest: {left}")
        if re.search(r"\d", left.replace("Ligue 1", "")): bad.append(f"{p['id']} unexplained: {left}")
        for q in re.split(r"(?<=[.?]) ", text): masks[re.sub(names, "T", q)] += 1
    some(sorted(set(bad)), limit=8)
    assert masks.most_common(1)[0][1] <= 12, f"the same sentence {masks.most_common(1)} of 63"


@check
def H_headlines():
    "every claim in a headline is true: lost leads, defeats, runs, ranks, who is favourite; no headline twice"
    bad, seen = [], Counter()
    for p in doc()["plans"]:
        text = left = p["headline"]; f = FORECAST[p["id"]]; w = {p[s]: f["probs"][s] for s in ("home", "away")}; names = "|".join(re.escape(n) for n in sorted(w, key=len, reverse=True)); other = {p["home"]: p["away"], p["away"]: p["home"]}
        M = {n: played(n, p["date"])[-10:] for n in w}; ALL_ = {n: played(n, p["date"]) for n in w}; C = {n: counts(p, n) for n in w}; g = lambda m: m["goals_for"] - m["goals_against"]; seen[text] += 1
        x = {n: stats.mean([m["xg_for"] for t in BY[LEAGUE.get(n, "CL")] for m in played(t, p["date"], LEAGUE.get(n, "CL"))]) for n in w}; goals = f["expected_goals"]["home"] + f["expected_goals"]["away"]
        def use(rx, right):
            nonlocal left
            for m in re.finditer(rx, left, re.I):
                if not right(*m.groups()): bad.append(f"{p['id']}: '{m[0]}' in: {text}")
            left = re.sub(rx, " ", left, flags=re.I)
        level_ = lambda n, k: (lambda r: "strong" if r[1] <= r[2] / 3 else "weak" if r[1] > 2 * r[2] / 3 else "middling")(rating(p, n, k))
        cl = rated_in(p, p["home"]) == "CL"; A, D = ("goals_for", "goals_against") if cl else ("xg_for", "xg_against")
        use(rf"({names}) let a (\d+)-(\d+) half-time lead slip (at home to|at) (.+?)(?=, (?:so|and|but|yet))", lambda n, a, b, v, o: any((m["half_goals_for"], m["half_goals_against"], m["opponent"], m["venue"]) == (int(a), int(b), o, "H" if "home" in v else "A") and g(m) <= 0 for m in M[n]))
        use(rf"({names}) let in (\d+) against (.+?)(?=, (?:so|and|but|yet))", lambda n, a, o: any(m["goals_against"] == int(a) and m["opponent"] == o and g(m) <= -4 for m in M[n][-6:]))
        use(rf"({names}) have led at half-time (twice|\d+ times) lately and won (?:only )?(none|\d+)", lambda n, k, z: (2 if k == "twice" else int(k.split()[0])) == C[n]["led"] and (0 if z == "none" else int(z)) == C[n]["kept"])
        use(rf"({names}) have let in two or more after the break in (\d+) of their last (\d+)", lambda n, k, t: int(k) == sum(m["goals_against"] - m["half_goals_against"] >= 2 for m in M[n]) and int(t) == len(M[n]))
        use(rf"({names}) have trailed at half-time in (\d+) of their last (\d+)", lambda n, k, t: (int(k), int(t)) == (C[n]["behind"], C[n]["n"]))
        use(rf"({names}) have given up a lot of chances in (\d+) of their last (\d+)", lambda n, k, t: int(k) == sum(m["xg_against"] is not None and m["xg_against"] >= 1.2 * x[n] for m in M[n]) and int(t) == len(M[n]))
        use(rf"({names}) have failed to score in (\d+) of their last (\d+)", lambda n, k, t: (int(k), int(t)) == (C[n]["blanks"], C[n]["n"]))
        use(rf"({names}) have been the better side (\d+) times lately without winning", lambda n, k: int(k) == sum(m["xg_for"] is not None and m["xg_for"] - m["xg_against"] >= .5 and g(m) <= 0 for m in M[n]))
        use(rf"({names}) have no win in five", lambda n: len(M[n]) >= 5 and all(g(m) <= 0 for m in M[n][-5:]))
        use(rf"({names}) have won (\d+) in a row", lambda n, k: int(k) == next((i for i, m in enumerate(ALL_[n][::-1]) if g(m) <= 0), len(ALL_[n])))
        use(rf"(nobody|only one side|only two sides)(?: in (?:the )?[A-Z][\w ]*?)? (creates?|scores?|allows?|concedes?) (more|less) than ({names})", lambda q, v, d, n: (lambda r: (r[1] if (v[0] in "cs" and not v.startswith("conc")) == (d == "more") else r[4] + 1) == ["nobody", "only one side", "only two sides"].index(q.lower()) + 1)(rating(p, n, {"creat": "xg_for", "score": "goals_for", "allow": "xg_against", "conce": "goals_against"}[v[:5]])))
        gap = lambda n: w[n] - w[other[n]]
        use(rf"(?:are still favourites to beat|a little too much for) ({names})", lambda n: gap(n) <= -.0999); use(rf"a surprise if ({names}) won", lambda n: gap(n) <= -.29)
        use(rf"({names}) (?:come into this as favourites|will expect to win this|should have the edge)", lambda n: gap(n) >= .0999); use(rf"the forecast is firmly with ({names})", lambda n: gap(n) >= .29)
        use(rf"({names}) are about as likely to win as they are|can hardly separate them from ({names})", lambda *n: wide <= 4); use(rf"({names}) and ({names}) are so close", lambda a, b: abs(gap(a)) < .1001)
        use(rf"({names}) need their best night of the season, and ({names}) need to avoid a bad one", lambda a, b: gap(b) >= .5)
        use(rf"({names}) and ({names}) both keep going in behind at half-time", lambda a, b: min(C[a]["behind"], C[b]["behind"]) >= 4); use(rf"Goals have been hard to find for ({names}) and ({names}) alike", lambda a, b: min(C[a]["blanks"], C[b]["blanks"]) >= 4)
        use(rf"Neither ({names}) nor ({names}) have been good at holding a half-time lead", lambda a, b: min(C[a]["slipped"], C[b]["slipped"]) >= 2)
        use(rf"The second half could suit ({names}): they score plenty in it, and ({names}) let plenty in", lambda a, b: level_(a, "second_half_for") == "strong" and level_(b, "second_half_against") == "weak")
        use(rf"Corners may matter here: ({names}) win a lot of them, and ({names}) give a lot away", lambda a, b: level_(a, "corners_for") == "strong" and level_(b, "corners_against") == "weak")
        use(rf"({names}) do much of their damage after half-time", lambda n: level_(n, "second_half_for") == "strong" and C[n]["after_for"] * 2 > sum(m["goals_for"] for m in M[n])); use(rf"({names}) are strong after the break", lambda n: level_(n, "second_half_for") == "strong")
        use(rf"({names}) are among the better sides before the break", lambda n: level_(n, "first_half_for") == "strong")
        use(rf"({names}) have found goals hard to come by", lambda n: level_(n, A) == "weak"); use(rf"({names}) have struggled for chances, and now they meet one of the harder defences to open up", lambda n: level_(n, A) == "weak" and level_(other[n], D) == "strong")
        use(rf"one goal might be enough for ({names})", lambda n: goals < 2.9)
        W = whole([f["probs"][k] for k in ("home", "draw", "away")]); W = {p["home"]: W[0], p["away"]: W[2]}; wide = abs(W[p["home"]] - W[p["away"]])
        tot = lambda n, k: sum(m[k] for m in M[n]); value = lambda n, k, v, digits=1: shows(float(v), digits, DEFS[stats.MEASURES[k][0]](played(n, p["date"], rated_in(p, n))))
        two = lambda a, b: a != b  # the two halves are about different teams
        use(rf"({names}) have held (\d+) of (\d+) half-time leads lately, and ({names}) only (\d+) of (\d+)", lambda a, k, n, b, k2, n2: two(a, b) and (int(k), int(n)) == (C[a]["kept"], C[a]["led"]) and (int(k2), int(n2)) == (C[b]["kept"], C[b]["led"]) and int(k2) < int(n2))
        use(rf"({names}) failed to score in (\d+) of their last (\d+), and ({names}) in (\d+)(?: of their last (\d+))?", lambda a, k, n, b, k2, n2: two(a, b) and (int(k), int(n)) == (C[a]["blanks"], C[a]["n"]) and int(k2) == C[b]["blanks"] and C[b]["n"] == int(n2 or n))
        use(rf"({names}) have been behind at half-time in (\d+) of their last (\d+), and ({names}) in (\d+)(?: of their last (\d+))?", lambda a, k, n, b, k2, n2: two(a, b) and (int(k), int(n)) == (C[a]["behind"], C[a]["n"]) and int(k2) == C[b]["behind"] and C[b]["n"] == int(n2 or n))
        use(rf"({names}) score (\d+\.\d) a match after the break, and ({names}) let in (\d+\.\d)", lambda a, v, b, v2: two(a, b) and value(a, "second_half_for", v) and value(b, "second_half_against", v2) and level_(a, "second_half_for") == "strong" and level_(b, "second_half_against") == "weak")
        use(rf"({names}) win (\d+\.\d) corners a match and ({names}) concede (\d+\.\d), so corners could decide it", lambda a, v, b, v2: two(a, b) and value(a, "corners_for", v) and value(b, "corners_against", v2) and level_(a, "corners_for") == "strong" and level_(b, "corners_against") == "weak")
        use(rf"({names}) create (\d+\.\d) xG a match, and ({names}) allow only (\d+\.\d)", lambda a, v, b, v2: two(a, b) and value(a, "xg_for", v) and value(b, "xg_against", v2) and level_(b, "xg_against") == "strong")
        use(rf"({names}) have (an?) (\d+)% chance on paper, and ({names}) have won (\d+) of their last (\d+)", lambda a, art, v, b, k, n: two(a, b) and int(v) == W[a] and (art == "an") == (v[0] == "8" or v in ("11", "18")) and (int(k), int(n)) == (sum(g(m) > 0 for m in M[b]), len(M[b])))
        use(rf"({names}) have kept (\d+) clean sheets in their last (\d+), so ({names}) may have to wait", lambda a, k, n, b: two(a, b) and (int(k), int(n)) == (sum(m["goals_against"] == 0 for m in M[a]), len(M[a])))
        use(rf"({names}) have scored (\d+) in their last (\d+), (?:but|and) ({names}) have let in (only )?(\d+)(?: in their last (\d+))?", lambda a, k, n, b, only, k2, n2: two(a, b) and (int(k), int(n)) == (tot(a, "goals_for"), len(M[a])) and int(k2) == tot(b, "goals_against") and len(M[b]) == int(n2 or n) and bool(only) == (int(k2) <= len(M[b])))
        use(rf"({names}) are slight favourites", lambda n: 4 < W[n] - W[other[n]] <= 10); use(rf"they are still slight favourites against ({names})", lambda n: 4 < W[other[n]] - W[n] <= 10)
        if re.search(r"\d", left.replace("Ligue 1", "")): bad.append(f"{p['id']} unexplained number: {left}")
        # whatever is left must be linking words only: a claim nobody has checked fails
        rest = re.sub(rf"{names}|\b(?:and|but|so|yet|they|the|have|has|a|to|should|never|feel|out of it|reason|stay close|every|start fast|first goal|could be a big one for|are|in|need that|last one more match|be the ones|stop them|is|it would still be|hard side|put that right against|still)\b|Ligue 1|[\s.,]", "", left)
        if rest: bad.append(f"{p['id']} unchecked words '{rest}' in: {text}")
        if len(text) > 125: bad.append(f"{p['id']} long: {text}")
    some(sorted(set(bad)), limit=9); some([t for t, k in seen.items() if k > 1], "twice")


@check
def E2_twists_are_true():
    "counts in the approach texts (blanks, clean sheets, lost leads, late goals, forecast totals) are right"
    bad = []
    for p, t, o in teams():
        text = left = t["tactics"]["approach"]["text"]; names = "|".join(re.escape(p[s]) for s in ("home", "away")); f = FORECAST[p["id"]]["expected_goals"]; whose = rf"({names})'s?"
        M = {p[s]: played(p[s], p["date"])[-10:] for s in ("home", "away")}; C = {n: counts(p, n) for n in M}; g = lambda m: m["goals_for"] - m["goals_against"]
        x = {n: stats.mean([m["xg_for"] for k in BY[LEAGUE.get(n, "CL")] for m in played(k, p["date"], LEAGUE.get(n, "CL"))]) for n in M}; span = r"(?:the|their) last (\d+) [\w ]+? matches"; group = lambda q, total: total if q in ("it", "both") or q.startswith("all") else int(q.split()[0])
        def use(rx, right):
            nonlocal left
            for m in re.finditer(rx, left):
                if not right(*m.groups()): bad.append(f"{short(p, t)}: {m[0]}")
            left = re.sub(rx, " ", left)
        above = lambda n: sum(m["xg_for"] is not None and m["xg_for"] - m["xg_against"] >= .5 and g(m) <= 0 for m in M[n]); opened = lambda n: sum(m["xg_against"] is not None and m["xg_against"] >= 1.2 * x[n] for m in M[n])
        use(rf"({names}) have led at half-time (\d+) times lately and not won (it|both|all \d+|\d+ of them)", lambda n, k, q: int(k) == C[n]["led"] and group(q, C[n]["led"]) == C[n]["slipped"])
        use(rf"({names}) failed to score in (\d+) of {span}", lambda n, k, z: (int(k), int(z)) == (C[n]["blanks"], C[n]["n"]))
        use(rf"({names}) gave up plenty (?:of chances )?in (\d+) of {span}", lambda n, k, z: int(k) == opened(n))
        use(rf"({names}) have kept (\d+) clean sheets in {span}", lambda n, k, z: int(k) == sum(m["goals_against"] == 0 for m in M[n]))
        use(rf"by {whose} results: they were the better side without winning in (\d+) of {span}", lambda n, k, z: int(k) == above(n)); use(rf"({names}) were clearly on top without winning in (\d+) of {span}", lambda n, k, z: int(k) == above(n))
        use(rf"(\d+) of {whose} (\d+) goals in {span} came after half-time", lambda a, n, b, z: (int(a), int(b)) == (C[n]["after_for"], sum(m["goals_for"] for m in M[n])))
        use(rf"(\d+) of the (\d+) goals ({names}) let in over {span} came after half-time", lambda a, b, n, z: (int(a), int(b)) == (C[n]["after_against"], sum(m["goals_against"] for m in M[n])))
        use(r"The forecast adds up to (?:only )?([\d.]+) goals", lambda v: abs(float(v) - f["home"] - f["away"]) <= .11)
        left = left.replace("0-0", "")
        if re.search(r"\d", left): bad.append(f"{short(p, t)} unexplained: {left}")
    some(sorted(set(bad)))


@check
def E2_percentages_equal_the_flag():
    "any percentage anywhere in a plan is one of the three on the flag, for the right team"
    bad = []
    for p, t, _ in teams():
        flag = whole([FORECAST[p["id"]]["probs"][k] for k in ("home", "draw", "away")]); by = {p["home"]: flag[0], p["away"]: flag[2]}; names = "|".join(re.escape(n) for n in by)
        for s in advice(t) + [i["because"] for i in t["tactics"]["instructions"]] + [t["tactics"]["approach"]["evidence"], p["headline"], p["teaser"]]:
            for v in re.findall(r"(\d+)%", s):
                if int(v) not in flag + [100 - max(flag)]: bad.append(f"{p['id']}: {v}% in '{s[:160]}', flag {flag}")
            for n, v in re.findall(rf"({names}) (?:win|(?:are )?(?:still )?(?:favourites|the likelier winners) at|ahead,) (\d+)%", s):
                if by[n] != int(v): bad.append(f"{p['id']}: {n} {v}%, flag {by[n]}")
    some(sorted(set(bad)))


# Our own list of claims about one team or the match that can't both be true, across everything both sides are told.
TEAM_SAYS = {
    "scores": (r"{x} (?:are not expected to score|offer little|can be crowded|are less likely than most to punish)|(?:With|hold) {xs} attack this quiet|{x} failed to score in [^.]*clean sheet is a fair target|{xs} attack has not been one to fear|This attack needs help",
               r"{x} (?:should still get chances|will punish|will get a chance or two|get at you|can still score|need watching)|two chances is all {x}|slow {x} down|{x} are expected to score (?:1\.[3-9]|[2-9])"),
    "defends": (r"it has not taken much to get chances against this defence|make {x} defend one attack after another|{xs} defence is the place|{x} (?:should|will) give (?:you )?chances|Chances should come at some point: {x}",
                r"{x} don't open up easily|near this defence|Slow attacks will suit the defence|there may not be many"),
    "favourite": (r"{x} are (?:still )?(?:the )?(?:favourites|likelier winners)|{x} should have the edge|{x} will expect to win|firmly with {x}", r"{x} are (?:less likely to win|second favourites)|surprise if {x} won|{x} need their best night"),
    "leads": (r"{x} have (?:not let a half-time lead go|closed these matches out)", r"{x} (?:have led at half-time \d+ times lately and not won|let a \d-\d half-time lead slip|led at half-time in \d+ of .{{0,60}} failed to win)|A one-goal lead has not been comfortable for {x}")}
MATCH_SAYS = [(r"decided by one goal|Chances should be few|one goal could be worth a lot|one goal (?:might|could) be enough|expect a slow start|adds up to only|first one matters even more|may not be many", r"unlikely to be the end of it|could open up|This one could be open|one goal may not be enough\b.{0,3}$")]
WAIT = {"Protect the box first", "Stay compact and break", "Stand firm and pick your moments", "Win the patient game", "Stay in it, then go late", "Stay level, then push", "Keep it close and use the corners"}
OWN_CARD = [(lambda a: a in WAIT, r"high tempo|\bStart fast|from kick-off|early goal\. Put|Go early and go often|more risks than|hold a high line|Step up and squeeze|Leave only two or three back|strongest front line out from the start"),
            (lambda a: a not in WAIT, r"eight players behind the ball|two tight lines near your own box|long clearances if needed|Nothing clever|camp on|Drop ten metres deeper")]


@check
def E3_no_opposite_claims():
    "nothing said to one side contradicts what the other side, the headline or the teaser says; no card tells its team two opposite things"
    bad = []
    for p in doc()["plans"]:
        said = [(t["name"], s) for t in p["teams"] for s in advice(t) + [i["because"] for i in t["tactics"]["instructions"]]] + [("headline", p["headline"]), ("teaser", p["teaser"])]
        def first(rx): return next(((who, m[0]) for who, s in said if (m := re.search(rx, s, re.I))), None)
        for t in p["teams"]:
            for topic, pair in TEAM_SAYS.items():
                a, b = (first(rx.format(x=re.escape(t["name"]), xs=re.escape(t["name"]) + "(?:'s|')")) for rx in pair)
                if a and b and ("{x}" in pair[0] or True):
                    if topic == "defends" and (a[0] != b[0] or a[0] not in (x["name"] for x in p["teams"]) or a[0] == t["name"]): continue  # 'this defence' means the reader's opponent
                    bad.append(f"{p['id']} {t['name']} {topic}: {a} / {b}")
            name, card = t["tactics"]["approach"]["name"], " ".join(advice(t))
            for when, rx in OWN_CARD:
                if when(name) and (m := re.search(rx, card, re.I)): bad.append(f"{short(p, t)}: '{name}' but told '{m[0]}'")
        for x, y in MATCH_SAYS:
            a, b = first(x), first(y)
            if a and b: bad.append(f"{p['id']}: {a} / {b}")
    some(sorted(set(bad)), limit=9)


@check
def E2_words_fit_the_formation():
    "back four, wing-backs, second striker and the like only where the predicted formation has them (behind the opponent's: the opponent's)"
    shapes = {(l["id"], t["side"]): t["formation"] for l in json.loads((HERE / "data/lineups.json").read_text())["lineups"] for t in l["teams"] if t}; bad = []; n = 0
    for p, t, o in teams():
        mine, theirs = ([int(v) for v in shapes[p["id"], x["side"]].split("-")] for x in (t, o)); text = " ".join(i["do"] for i in t["tactics"]["instructions"]) + " " + t["tactics"]["approach"]["text"]
        their = re.findall(r"behind the ((?:full|wing)-back)s", text); text = re.sub(r"behind the (?:full|wing)-backs", "", text)
        for word, fits in (("full-back", mine[0] == 4), ("wing-back", mine[0] in (3, 5)), ("banks of four", mine[0] == 4), ("Five across the back", mine[0] == 5), ("make a five", mine[0] == 3), ("second striker", mine[-1] == 1), ("two strikers|two up front|front two", mine[-1] >= 2 or "Keep two up front" in text), ("the striker\\b", mine[-1] == 1), ("wide defender", False)):
            hit = re.search(word, text, re.I); n += bool(hit)
            if hit and not fits: bad.append(f"{short(p, t)} plays {shapes[p['id'], t['side']]}: '{text[max(0, hit.start() - 40):hit.end() + 30]}'")
        for w in their:
            if (w == "full-back") != (theirs[0] == 4): bad.append(f"{short(p, t)}: {w}s of {o['name']}, who play {shapes[p['id'], o['side']]}")
    assert n > 10, "no shape words found (check problem)"; some(sorted(set(bad)))


# ---------------------------------------------------------------- Questions

def finding(kind):
    """What the headline must say for this kind of finding, X being the team it is about. The headline's own truth: H_headlines."""
    return {"big lead lost": "{x} let a .* half-time lead slip", "heavy defeat": "{x} let in \\d+ against", "leads": "{x} have led at half-time .* won", "second halves": "{x} have let in two or more after the break",
            "slow starts": "{x} have trailed at half-time", "open defence": "{x} have given up a lot of chances", "blanks": "{x} have failed to score", "better side": "{x} have been the better side", "winless": "{x} have no win in five",
            "worst defence": "(?:nobody|only one side).*(?:allows|concedes) more than {x}", "worst attack": "(?:nobody|only one side).*(?:creates|scores) less than {x}", "strength meets strength": "(?:creates?|scores?) more than .*, but .*(?:allows?|concedes?) less than",
            "neither holds": "have held \\d of \\d half-time leads .*, and", "both blank": "failed to score in \\d+ of their last \\d+, and .* in \\d", "both slow": "have been behind at half-time in .*, and .* in \\d", "second half": "a match after the break, and .* let in",
            "corners": "corners a match and", "wall": "create .* xG a match, and .* allow only", "streak": "{x} have won \\d+ in a row", "long odds": "chance on paper, and", "clean sheets": "{x} have kept \\d+ clean sheets", "goals": "have scored \\d+ in their last"}.get(kind)


def table():
    r = subprocess.run([sys.executable, "-B", "-c", "import json; from footy.headline import QUESTIONS; print(json.dumps({k: [[x, False] if isinstance(x, str) else [x[-1], True] for x in v] for k, v in QUESTIONS.items()}))"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, "footy.headline.QUESTIONS (kind -> list of templates) is missing: " + r.stderr.strip()[-120:]
    T = json.loads(r.stdout); CONDITIONAL.update((k, t) for k, v in T.items() for t, c in v if c); return {k: [t for t, _ in v] for k, v in T.items()}


CONDITIONAL = set()  # templates only used where a condition holds, which these checks do not know
HOLE = re.compile(r"\{(\w*)\}")
def filled(template, home, away):
    """[(text, {placeholder: team})]: every way to put the two teams, or their possessives, in a template."""
    if "{score}" in template: return [x for a in range(6) for b in range(a + 4, 11) for x in filled(template.replace("{score}", f"{a}-{b}"), home, away)]
    holes = sorted(set(HOLE.findall(template))); out = []; whose = lambda n: n + ("'" if n.endswith("s") else "'s")
    for pick in __import__("itertools").product(*[[(n, v) for n in (home, away) for v in (n, whose(n))] for _ in holes]):
        out.append((HOLE.sub(lambda m: dict(zip(holes, pick))[m[1]][1], template), {h: n for h, (n, _) in zip(holes, pick)}))
    return out


def written_out(text):
    from full_names import FULL
    return re.sub(r"(?<!\w)(" + "|".join(map(re.escape, sorted(FULL, key=len, reverse=True))) + r")(?!\w)", lambda m: FULL[m[1]], text)


@check
def Q_same_finding():
    "each question comes from QUESTIONS, under a finding its headline states, about a team in this match"
    T, bad = table(), []; unknown = [k for k in T if not finding(k)]; assert not unknown, f"kinds these checks cannot judge: {unknown}"
    for p in doc()["plans"]:
        q, h = p["question"], p["headline"]; hits = [(k, t, w) for k, ts in T.items() for t in ts for s, w in filled(t, p["home"], p["away"]) if s == q]
        if not hits: bad.append(f"{p['id']}: not in the table: {q}"); continue
        good = [1 for k, _, _ in hits for x in (p["home"], p["away"]) if re.search(finding(k).replace("{x}", re.escape(x)), h, re.I)]
        if not good: bad.append(f"{p['id']}: '{q}' is for {sorted({k for k, _, _ in hits})}, but the headline is '{h}'")
    some(bad)


@check
def Q_roles():
    "a placeholder always means the same side: the team with the trouble, or the one meeting it, never swapped"
    T, bad = table(), []
    for p in doc()["plans"]:
        for k, ts in T.items():
            f = finding(k) or ""
            if "{x}" not in f: continue
            who = [x for x in (p["home"], p["away"]) if re.search(f.replace("{x}", re.escape(x)), p["headline"], re.I)]
            if len(who) != 1: continue
            for t in ts:
                fits = [w for s, w in filled(t, p["home"], p["away"]) if s == p["question"] and w]
                for w in fits:
                    for hole, team in w.items(): ROLES[k, t, hole].add("subject" if team == who[0] else "other")
    some([f"{k}: '{t}' {{{h}}} is sometimes one side, sometimes the other" for (k, t, h), v in ROLES.items() if len(v) > 1]); some(bad)


ROLES = defaultdict(set)


@check
def Q_form():
    "with full club names: ends in one '?', at most 60 characters, no two alike; over 45 only if no free template of that kind fits"
    T, bad = table(), []; full = {p["id"]: written_out(p["question"]) for p in doc()["plans"]}; seen = Counter(q.lower() for q in full.values())
    some([q for q, n in seen.items() if n > 1], "asked twice:")
    for p in doc()["plans"]:
        q = full[p["id"]]
        if not re.fullmatch(r"[^\W\d_].*[^\s?]\?", q) or q.count("?") != 1 or "  " in q or re.search(r"[{}]|\bNone\b", q) or not q[0].isupper(): bad.append(f"{p['id']}: form: {q}")
        if len(q) > 60: bad.append(f"{p['id']}: {len(q)} characters: {q}")
        if len(q) > 45:
            for k, ts in T.items():
                for mine in ts:
                    for s, w in filled(mine, p["home"], p["away"]):
                        if s != p["question"]: continue
                        free = [z for t in ts if (k, t) not in CONDITIONAL and "{score}" not in t for z0, w2 in filled(t, p["home"], p["away"]) for z in [written_out(z0)] if len(z) <= 45 and z.lower() not in seen and set(w2) <= set(w) and all(w[h] == w2[h] for h in w2) and grammatical(z0, t, w)]
                        if free: bad.append(f"{p['id']}: {len(q)} characters though '{free[0]}' was free: {q}")
    some(sorted(set(bad)))


def grammatical(text, template, who):
    """Only fillings the project itself would make: a placeholder called whose... takes the possessive, others the name."""
    return text == HOLE.sub(lambda m: who[m[1]] + (("'" if who[m[1]].endswith("s") else "'s") if "whose" in m[1] else ""), template)


@check
def Q_words():
    "no betting, injury, 'can win this' or 'deep dive'; a score only if that team really had it lately; every template in the table too"
    T, bad = table(), []; rx = r"\bbets?\b|\bbetting|\bodds\b|\bstakes?\b|\bwager|\bpunt|bookmaker|\btips?\b|\binjur|\bfit\b|\bfitness|\bsuspen|\bruled out|\bsidelined|how .*\bcan\b.*\bwin\b|deep dive|likely score|predicted|unleash|clash of the titans"
    for s in [p["question"] for p in doc()["plans"]] + [t for ts in T.values() for t in ts]:
        if m := re.search(rx, s, re.I): bad.append(f"'{m[0]}' in: {s}")
    for p in doc()["plans"]:
        for a, b in re.findall(r"(\d+)\s*[-\u2013]\s*(\d+)", p["question"]):
            if not any({(m["goals_for"], m["goals_against"]), (m["half_goals_for"], m["half_goals_against"])} & {(int(a), int(b)), (int(b), int(a))} for n in (p["home"], p["away"]) for m in played(n, p["date"])[-10:]): bad.append(f"{p['id']}: no such score lately: {p['question']}")
            if "let in" in p["headline"] and not re.search(rf"let in {max(int(a), int(b))} against", p["headline"]): bad.append(f"{p['id']}: another score than the headline's: {p['question']}")
        rest = re.sub(r"\d+\s*[-\u2013]\s*\d+|Ligue 1", "", p["question"])
        if re.search(r"\d", rest): bad.append(f"{p['id']}: a number to check by hand: {p['question']}")
    some(bad)


@check
def Q_favourites():
    "a question about a shock, an upset or a favourite fits the forecast"
    bad = []
    for p in doc()["plans"]:
        f = FORECAST[p["id"]]["probs"]; w = {p["home"]: f["home"], p["away"]: f["away"]}; q = p["question"]
        for n in w:
            o = next(x for x in w if x != n); e = re.escape(n)
            if re.search(rf"{e}\b.*\b(spring|shock|upset|surprise)", q) and not re.search(rf"(shock|upset|surprise) {e}", q) and w[n] >= w[o]: bad.append(f"{p['id']}: {q} {f}")
            if re.search(rf"(shock|upset|surprise|stop|topple) {e}|(favourites?) {e}|{e}.*\bfavourites?\b", q) and "stop the" not in q and w[n] < w[o] - .02: bad.append(f"{p['id']}: {q} {f}")
    some(bad)


@check
def E_published_file():
    "site/data/gameplans.json is what the command writes from the same sources"
    f = ROOT / "site/data/gameplans.json"
    if not f.exists(): return  # git-ignored, so only the project folder has it
    d = strict_json(f.read_text(encoding="utf-8")); mine = {(p["id"], t["name"]): t["data_through"] for p, t, _ in teams()}
    if any(mine.get((p["id"], t["name"])) != t["data_through"] for p in d["plans"] for t in p["teams"]):  # newer results than ours: only leagues without news can be compared, and wording may move in Champions League plans
        known = {lg: max(m["date"] for ms in ts.values() for m in ms) for lg, ts in BY.items()}; print("note: site/data/gameplans.json rests on newer results than the frozen ones; Champions League plans not compared")
        return some([a["id"] for a, b in zip(d["plans"], doc()["plans"]) if a != b and a["league"] != "CL"])
    some([a["id"] for a, b in zip(d["plans"], doc()["plans"]) if a != b] + (["length"] if len(d["plans"]) != len(doc()["plans"]) else []))


run_all()
