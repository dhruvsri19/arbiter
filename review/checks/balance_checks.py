"""Balanced tactics: own and opponent facts, something to build on, results against stronger sides, players, repetition, length.

Reads site/data/gameplans.json and lineups.json of PROJECT_ROOT (or runs the command on the frozen data if they are not there)
and recalculates from data/csv and data/fd with stats.py. balance_proof.py plants a bug for every check here.
Reference for length: data/gameplans_before.json, the plans of 23 December before this work."""
import itertools, statistics
from collections import Counter, defaultdict
from functools import lru_cache
from kit import *
import stats, rules

FILES = [f.name[5:-4] for f in sorted(CSV.glob("2627_*.csv"))]
MAIN = ("Without the ball", "With the ball", "After half-time", "Corners")
MONTHS = "January February March April May June July August September October November December".split()
NUM = {w: i for i, w in enumerate("no one two three four five six seven eight nine ten".split())} | {"once": 1, "twice": 2}
NOTES = []


class World:
    """One set of plans, with the results and lineups they should agree with."""
    def __init__(self, doc, lineups, predictions=None, folder=CSV):
        self.doc, self.lineups = doc, {l["id"]: {t["name"]: t for t in l["teams"]} for l in lineups["lineups"]}
        self.BY = {lg: stats.by_team(stats.read(Path(folder) / f"2627_{lg}.csv")) for lg in FILES}
        self.LEAGUE = {t: lg for lg, ts in self.BY.items() for t in ts}; self.BY["CL"] = stats.by_team(stats.champions_league())
        self.names = sorted({t for ts in self.BY.values() for t in ts}, key=len, reverse=True)
        self.chance = {fixture_id(l["code"], f): f["probs"] for l in (predictions or {"leagues": []})["leagues"] for f in l["fixtures"]}
        self.newer, self.memo = set(), {}
        for p, t, _ in self.teams():  # results newer than the frozen ones: take the rows printed in the plans
            lg = self.LEAGUE.get(t["name"], "CL"); mine = self.BY[lg].setdefault(t["name"], []); have = {m["date"] for m in mine}
            for r in t["last_matches"]:
                if r["date"] in have: continue
                self.newer.add(lg); have.add(r["date"]); m = dict.fromkeys((f"{s}_{w}" for s in stats.COLS for w in ("for", "against")))
                m.update({"date": r["date"], "opponent": r["opponent"], "venue": r["venue"]})
                for a, b in (("goals", "goals"), ("half", "half_goals"), ("xg", "xg"), ("shots", "shots")):
                    for w in ("for", "against"): m[f"{b}_{w}"] = r[f"{a}_{w}"]
                mine.append(m)
            mine.sort(key=lambda m: m["date"])

    def teams(self): return [(p, t, p["teams"][1 - i]) for p in self.doc["plans"] for i, t in enumerate(p["teams"])]
    def matches_of(self, team, p): return [m for m in self.BY[self.LEAGUE.get(team, "CL")].get(team, []) if m["date"] < p["date"]]
    def rated_in(self, p, team): return "CL" if any(p[s] not in self.LEAGUE for s in ("home", "away")) else self.LEAGUE[team]
    def matches(self, team, before):
        """League and Champions League matches before a day."""
        return sorted((m for lg in {self.LEAGUE.get(team, "CL"), "CL"} for m in self.BY[lg].get(team, []) if m["date"] < before), key=lambda m: m["date"])

    def rating(self, p, team, key):
        """(value, rank, of, how many are worse), or None where the frozen results are too old to tell."""
        lg = self.rated_in(p, team)
        if lg in self.newer: return None
        if (lg, p["date"], key) not in self.memo:
            d, sign, dec = stats.MEASURES[key]; T = {t: [m for m in ms if m["date"] < p["date"]] for t, ms in self.BY[lg].items()}
            v = {t: stats_definitions()[d](ms) for t, ms in T.items() if len(ms) >= 5}
            self.memo[lg, p["date"], key] = {t: round(x, dec) for t, x in v.items() if x is not None}, sign
        table, sign = self.memo[lg, p["date"], key]
        if team not in table: return None
        v = table[team]; return v, 1 + sum(sign * o > sign * v for o in table.values()), len(table), sum(sign * o < sign * v for o in table.values())

    def thirds(self):
        """[(label, [(plan, team, opponent)])], by the forecast's win chance."""
        rows = sorted((x for x in self.teams() if x[0]["id"] in self.chance), key=lambda x: self.chance[x[0]["id"]][x[1]["side"]]); n = len(rows)
        return [(l, rows[n * i // 3:n * (i + 1) // 3]) for i, l in enumerate(("outsiders", "middle", "favourites"))]


@lru_cache(None)
def stats_definitions(): return stats.definitions()


# ---------------------------------------------------------------- reading sentences

short = lambda p, t: f"{p['id']} [{t['name']}]"
word = lambda names: "(?<!\\w)(?:" + "|".join(map(re.escape, names)) + ")(?!\\w)" if names else "(?!)"
def sentences(text): return [s for s in re.split(r"(?<!\b[A-Z]\.)(?<=[.!?])\s+|;\s*", text or "") if s.strip()]
FACT = re.compile(r"\d|\b(?:best|worst|average|mid-table|most|fewest|least|once|twice|no|never|every|none|one|two|three|four|five|six|seven|eight|nine|ten|half|more|less|fewer|better|worse|strongest|weakest|above|below)\b", re.I)
AWAY = re.compile(r"\b(?:against|v|vs|versus|facing|with|to|over|beat|beating|held|holding|than)\s+$", re.I)


def subjects(s, names, last=()):
    """Which of the names a sentence is about. 'Getafe drew with Real Madrid' is about Getafe only."""
    if re.match(r"(?:And |But |So )?(?:They|Their|they|their)\b", s): return set(last)  # nobody, if it is unclear who
    hits = [(m[0], bool(AWAY.search(s[:m.start()]))) for m in re.finditer(word(names), s)]
    main = {n for n, away in hits if not away} or {n for n, _ in hits}
    if re.search(r"\b[Bb]oth\b|[Nn]either side|the two (?:teams|sides)", s) and not main: return set(names)
    return main or (set(last) if re.search(r"\b(?:they|their|them|theirs|its?|that)\b", s, re.I) else set())


def about(text, own, other):
    """Counter of facts per side: every sentence with a fact in it counts once for each team it is about."""
    out, last = Counter(), ()
    for s in sentences(text):
        who = last = subjects(s, [own, other], last)
        if FACT.search(re.sub(word([own, other]), "", s)): out.update("own" if n == own else "opponent" for n in who)
    return out


def units(t):
    """[(where, whole text)]: each point a visitor reads as one piece."""
    a = t["tactics"]["approach"]
    return [("approach", f"{a['text']} {a['evidence']}")] + [(i["phase"], f"{i['do']} {i['because']} {i['evidence']}") for i in t["tactics"]["instructions"]] + [("plan: " + q["title"], f"{q['title']}. {q['text']} {q['evidence']}") for q in t["plan"]]


NOUN = r"(?:xG|expected goals|(?:goal )?chances|shots on target|hit(?:ting)? the target|shots|corners|second-half goals|first-half goals|goals)"
AGAINST = r"\b(?:conced\w*|allow\w*|let(?:ting)? in|giv\w+ (?:up|away)|fac(?:e|ed|ing)|against)\b"
RANK = re.compile(r"\b(?:(?:the|second|third|fourth|fifth|sixth|seventh|\d+(?:st|nd|rd|th))[- ](?:best|worst)\b(?! (?:way|chance|thing|of (?:it|them)|measure|number|figure))|\d+(?:st|nd|rd|th) of \d+)")


def measures(clause):
    """[(position, rating key)] of the measures named in a clause."""
    out = []
    for m in re.finditer(NOUN, clause, re.I):
        n = m[0].lower(); near, after = clause[max(0, m.start() - 28):m.end()], clause[m.end():m.end() + 30]
        against = bool(re.search(r"keeping (?:goals|shots|chances)|goals out\b", clause, re.I) and "forced" not in clause or re.search(AGAINST, near, re.I) or re.match(r"[\w -]{0,24}?\b(?:conceded|allowed|against|faced|given away|let in)\b", after))
        half = "second_half" if n.startswith("goals") and re.search(r"(?:after half-time|the break)\b", clause) and "before" not in clause else "second_half" if "second-half" in n or re.match(r".{0,12}(?:after (?:half-time|the break)|in the second half)", after) else "first_half" if "first-half" in n or re.match(r".{0,12}before (?:half-time|the break)", after) else ""
        base = "target" if "target" in n else "shots" if "shots" in n else "corners" if "corners" in n else "goals" if "goals" in n and "expected" not in n else "xg"
        out.append((m.start(), f"{half if half and base == 'goals' else base}_{'against' if against else 'for'}"))
    return out


def rated_claims(w, p, text):
    """[(team, key, words, clause, rating)]: every rank given in words or numbers, tied to its nearest measure."""
    names, out, last = [p["home"], p["away"]], [], ()
    text = re.sub(rf"({word(names)}), who (?=\w)", r"\1. \1 ", text); text = re.sub(r"\b(?:a|the) (?:side|team) (?:that|who|which)\b[^.;]*", "one side", text)
    for s in sentences(text):
        for c in re.split(rf",? (?:and|but|while|whereas|yet|though|with) (?={word(names)})|, (?={word(names)})", s):
            who = last = subjects(c, names, last)
            if len(who) != 1 or re.search(r"\b\d{1,2} (?:" + "|".join(MONTHS) + r")\b|\blately\b", c): continue
            ms = measures(c); team = next(iter(who))
            for r in RANK.finditer(c):
                if ms: key = min(ms, key=lambda m: abs(m[0] - r.start()))[1]; out.append((team, key, r[0], c, w.rating(p, team, key)))
    return out


def place_right(words, r):
    _, rank, of, worse = r; n = {x: i + 1 for i, x in enumerate("the second third fourth fifth sixth seventh".split())}
    a = re.split(r"[ -]", words); k = n.get(a[0]) or int(re.match(r"\d+", a[0])[0])
    if "of" in a: return (k, int(a[-1])) == (rank, of)
    return k == (rank if a[-1] == "best" else worse + 1)


top = lambda r: 1 - (r[1] - 1) / (r[2] - 1) >= 2 / 3 - .02
CORE = ["first_half_for", "xg_for", "xg_against", "shots_for", "shots_against", "target_for", "target_against", "corners_for", "corners_against", "second_half_for", "second_half_against"]
CL_CORE = ["goals_for", "goals_against", "first_half_for", "second_half_for", "second_half_against"]
def ratings(w, p, team): return {k: r for k in (CL_CORE if w.rated_in(p, team) == "CL" else CORE) if (r := w.rating(p, team, k))}


# ---------------------------------------------------------------- 1 balance

@check
def C1_own_and_opponent_in_every_main_instruction(w):
    "1: the 'because' of every main instruction has a fact about the team itself and one about the opponent"
    bad = []; total = 0
    for p, t, o in w.teams():
        for i in t["tactics"]["instructions"]:
            if i["phase"] not in MAIN: continue
            total += 1; got = about(i["because"], t["name"], o["name"])
            if not (got["own"] and got["opponent"]): bad.append(f"{short(p, t)} {i['phase']}, nothing on {'the team itself' if not got['own'] else 'the opponent'}: {i['because']}")
    assert total >= 3 * len(w.teams()), "main instructions missing"
    some(bad, f"of {total}", 4)


@check
def C1_shares_40_to_60(w):
    "1: over all instructions, facts about the own team are 40% to 60%, for outsiders, middle and favourites"
    bad, says = [], []; groups = w.thirds() + [("all", w.teams())]
    assert len(groups[0][1]) >= 10, "no forecasts to sort the teams by"
    for label, rows in groups:
        c = Counter()
        for p, t, o in rows:
            for i in t["tactics"]["instructions"]: c += about(i["because"], t["name"], o["name"])
        share = c["own"] / max(1, sum(c.values())); says.append(f"{label} {share:.0%}")
        if not .4 <= share <= .6 or sum(c.values()) < 3 * len(rows): bad.append(f"{label}: {c['own']} own, {c['opponent']} opponent")
    NOTES.append("own share of the reasons: " + ", ".join(says)); some(bad)


# ---------------------------------------------------------------- 2 something to build on

RELATIVE = r"\bbest (?:\w+ )?(?:measure|number|figure|rank(?:ing)?|rating|stat\w*|thing|side|asset|area|part|quality|card|feature|work)\b|\b(?:do|does) (?:\w+ )?best\b|\bare best (?:at|for|when|in)\b|\bat (?:their|its) best\b|\bstrongest (?:\w+ )?(?:measure|number|figure|point|suit|area|part|rank\w*|side|card)\b|\b(?:ranks?|rated?) (?:highest|best)\b|\bhighest (?:rank\w*|place)|\bcomes? closest to a strength|\bnearest (?:thing )?to a strength|\bbest of (?:their|its|the)\b"
NOTHING = r"\b(?:little|nothing|not much|no (?:clear |real |obvious |particular )?(?:strengths?|strong (?:point|suit)|measure|number|part))\b[^.]*\b(?:build|lean|rely|stands? out|above|strength|numbers?|offer|average|go on|good|better)|\b(?:no|without an?) (?:clear |real |obvious )?strengths?\b|\bnumbers? (?:offer|show|give)s? (?:little|nothing|no)\b|\bnone of (?:their|its) (?:numbers|measures|ratings)"
GOT = r"\b(?:beat|won|win|wins|drew|draw|held|took|points?|unbeaten|avoided defeat|victor\w+|clean sheets?|kept)\b"


def said_top(k):
    """The same from the words alone, for results newer than ours."""
    n = re.findall(r"\d+", k); return int(n[0]) <= int(n[1]) / 3 if len(n) == 2 else k.endswith("best") and (not n or int(n[0]) <= 7)


def builds_on(w, p, t):
    """Which kinds of 'what works for us' a team's advice holds."""
    kinds = {"strength"} if any(q["basis"] == "our strength" for q in t["plan"]) else set()  # that it is one: C2_own_points_name_the_right_measure
    for where, text in units(t):
        if any(team == t["name"] and (top(r) if r else said_top(k)) for team, _, k, _, r in rated_claims(w, p, text)): kinds.add("strength")
        last = ()
        for s in sentences(text):
            who = last = subjects(s, [p["home"], p["away"]], last)
            if t["name"] not in who: continue
            if re.search(RELATIVE + r"|nothing of theirs ranks higher", s, re.I): kinds.add("relative")
            if re.search(r"\b(?:wins|have won|clean sheets)\b", s) and re.search(r"\d", s): kinds.add("results")
            if re.search(NOTHING, s, re.I): kinds.add("nothing")
            if any(team == t["name"] and m and m["goals_for"] >= m["goals_against"] for team, m, _ in cited(w, p, s, t["name"])) and re.search(GOT + r"|\d-\d", s, re.I): kinds.add("results")
    return kinds


@check
def C2_something_to_build_on(w):
    "2: every team is told what works for it (a top-third number, its own best measure, or results it got), or plainly that there is little"
    bad = []; c = Counter(); lowest = {(p["id"], t["name"]) for p, t, _ in w.thirds()[0][1]}
    for p, t, _ in w.teams():
        k = builds_on(w, p, t); c.update(k or {"none"}); r = ratings(w, p, t["name"])
        if not k: bad.append(f"{short(p, t)}{' (outsider)' if (p['id'], t['name']) in lowest else ''}: nothing to build on and nothing said about that")
        elif "nothing" in k and any(top(x) for x in r.values()): bad.append(f"{short(p, t)}: 'nothing to build on', but {[f'{a} {x[1]} of {x[2]}' for a, x in r.items() if top(x)]}")
        elif r and not any(top(x) for x in r.values()) and not k & {"relative", "nothing", "results"}: bad.append(f"{short(p, t)}: no top-third number, and neither own best, results nor an admission")
        # a team with a top-third number should be told about one of them
        elif any(top(x) for x in r.values()) and "strength" not in k and not any(q["basis"] == "our strength" for q in t["plan"]): bad.append(f"{short(p, t)}: has {[f'{a} {x[1]} of {x[2]}' for a, x in r.items() if top(x)]}, none mentioned")
    NOTES.append("to build on: " + ", ".join(f"{k} {n}" for k, n in c.most_common())); some(bad)


STRONG = r"\bstrengths?\b|\bstrong\b(?! (?:side|team|opponent|evidence))|\bstrongest\b(?! (?:measure|number|figure|front|eleven|side|team))|\bgood at\b|\bexcel\w*|\bvery good\b|\bexcellent\b|\bimpressive\b|\boutstanding\b|\bsolid\b|\breliabl\w+"
NOT = r"\b(?:no|not|never|hardly|lack\w*|without|little|few|than|rather|nearest|closest|only average|nor|neither|less|isn't|aren't|don't|doesn't|but only|call)\b"


@check
def C2_no_weak_number_called_a_strength(w):
    "2: 'strength', 'strong', 'good at' only for top-third ranks; every rank is right; 'best measure' comes with its rank and is (nearly) the best"
    bad, n = [], 0
    for p, t, o in w.teams():
        for where, text in units(t):
            claims = rated_claims(w, p, text)
            for team, key, words, c, r in claims:
                if not r: continue
                n += 1
                near = {b for _, k in measures(c) for b in [re.sub(r"_(?:for|against)$", "", k)]} | {re.sub(r"_(?:for|against)$", "", k) for s2 in sentences(text) if c.strip() in s2 or s2 in c for _, k in measures(s2)} | ({'first_half', 'second_half'} if re.search('half-time|the break', text) else set())
                fits = [x for x in (p["home"], p["away"]) for b in near for d in ("for", "against") if f"{b}_{d}" in stats.MEASURES and (x2 := w.rating(p, x, f"{b}_{d}")) and place_right(words, x2)]
                if not place_right(words, r) and not fits: bad.append(f"{short(p, t)} {where}: '{words}' for {key} of {team}, ours {r[1]} of {r[2]}: {c}")
                if not top(r) and place_right(words, r) and re.search(STRONG, c, re.I) and not re.search(NOT, c, re.I) and not re.search(RELATIVE, c, re.I): bad.append(f"{short(p, t)} {where}: {team} {key} is {r[1]} of {r[2]}, called strong: {c}")
            last = ()
            for s in sentences(text):
                who = last = subjects(s, [p["home"], p["away"]], last)
                if not re.search(RELATIVE, s, re.I) or len(who) != 1: continue
                team = next(iter(who)); mine = [(k, r) for x, k, _, _, r in claims if x == team and r]; near = [k for _, k in measures(s)]
                if not re.search(r"\d+(?:st|nd|rd|th)|\baverage\b|mid-table|" + RANK.pattern, text): bad.append(f"{short(p, t)} {where}: a best measure without its rank: {s}"); continue
                q = lambda r: 1 - (r[1] - 1) / (r[2] - 1); table = ratings(w, p, team); keys = [k for k in near if k in table] or [k for k, _ in mine if k in table]
                if keys and table:
                    best = max(q(table[k]) for k in keys); better = [k for k, r in table.items() if q(r) > best + .1]
                    if len(better) > 2: bad.append(f"{short(p, t)} {where}: called their best, but {better} rank clearly higher: {s}")
        for q in t["plan"]:  # the site's own label
            own = [r for x, k, _, _, r in rated_claims(w, p, q["evidence"]) if x == t["name"] and r]
            if q["basis"] == "our strength" and own and not any(top(r) for r in own) and not re.search(RELATIVE + r"|\baverage\b|mid-table", q["text"], re.I): bad.append(f"{short(p, t)}: basis 'our strength' at {own[0][1]} of {own[0][2]}: {q['text']}")
    assert n > 300 or w.newer, f"only {n} ranks found (check problem)"
    some(sorted(set(bad)))


PHASE_OF = {"second_half_for": {"After half-time"}, "second_half_against": {"After half-time"}, "first_half_for": {"First half"}, "corners_for": {"Corners"}, "corners_against": {"Corners"}}
@check
def C2_the_instructions_use_the_strength(w):
    "2: the strength or best measure a plan builds on comes back, with its number, in the instruction of its phase"
    bad, n = [], Counter()
    for p, t, o in w.teams():
        for k, q in enumerate(t["plan"]):
            if q["basis"] not in ("our strength", "our best measure") or not q["measures"]: continue
            key = q["measures"][0]; where = PHASE_OF.get(key) or {"With the ball" if key.endswith("_for") else "Without the ball"}; n["first point" if k == 0 else "later point"] += 1
            r = w.rating(p, t["name"], key); num = r and f"{r[0]:.2f}"
            hit = [i for i in t["tactics"]["instructions"] if i["phase"] in where and key in i["measures"]]
            told = [i for i in hit if re.search(rf"{word([t['name']])}", i["because"]) and (not r or any(shows(float(x), 1, r[0]) for x in re.findall(r"\d+\.\d", i["because"])))]
            if not told: bad.append(f"{short(p, t)}, point {k + 1} ({q['basis']}): {key} {'is in the instruction, but its number is not told' if hit else 'is in no instruction of its phase'}: {[(i['phase'], i['measures'], i['because']) for i in t['tactics']['instructions'] if i['phase'] in where]}")
    NOTES.append(f"strengths looked for in the instructions: {dict(n)}"); some(bad)


# ---------------------------------------------------------------- 3 results against stronger sides

STRONGER = r"(?<!finish the )(?<!finish )\bstronger\b(?! (?:evidence|case|half|finish|start|in the|after|before))|\b(?:rated|ranked) (?:\w+ )?(?:above|higher)\b|\b(?:higher|better)[- ](?:rated|ranked)\b|\b(?:bigger|superior|tougher|better) (?:teams|opponents?|sides)\b|\btop (?:side|team|opponent)s\b"
DATE = re.compile(r"\b(\d{1,2}) (" + "|".join(MONTHS) + r")\b(?: (\d{4}))?")
SCORE = re.compile(r"(?<![\d.\-–])(\d{1,2})[-–](\d{1,2})(?![\d\-–]|\.\d)")
UNSURE = r"weak evidence|small sample|thin evidence|little evidence|not much evidence|too few|very few|not (?:much|a lot) to go on|a handful"


@lru_cache(None)
def elo_history():
    """{(team, date): rating before that match}: goals-based Elo over four earlier seasons and this one, inside each league."""
    now, before = defaultdict(lambda: 1500.0), {}
    for lg in FILES:
        for season in ("2223", "2324", "2425", "2526", "2627"):
            f = CSV / f"{season}_{lg}.csv"
            if not f.exists(): continue
            rows = stats.read(f); clubs = {r["HomeTeam"] for r in rows}; old = [now[c] for c in clubs if c in now]
            for c in clubs:
                if c not in now: now[c] = min(old) if old else 1500.0  # promoted sides start with the weakest
            for r in sorted(rows, key=lambda r: stats.day(r["Date"])):
                h, a, d = r["HomeTeam"], r["AwayTeam"], stats.day(r["Date"]); before[h, d], before[a, d] = now[h], now[a]
                g = stats.num(r["FTHG"]) - stats.num(r["FTAG"]); want = 1 / (1 + 10 ** ((now[a] - now[h] - 60) / 400))
                k = 24 * max(1, abs(g)) ** .5 * ((g > 0) + .5 * (g == 0) - want); now[h] += k; now[a] -= k
    return before


@lru_cache(None)
def last_season():
    return {t: stats_definitions()["points"](ms) for lg in FILES if (CSV / f"2526_{lg}.csv").exists() for t, ms in stats.by_team(stats.read(CSV / f"2526_{lg}.csv")).items()}


def stronger(w, team, m):
    """Four views of 'the opponent was better', from what was known before the match: [gap or None]. Positive: the opponent."""
    o, d, E, L = m["opponent"], m["date"], elo_history(), last_season(); out = [None] * 4
    lg = w.LEAGUE.get(team)
    if not lg or lg != w.LEAGUE.get(o) or lg in w.newer: return out
    if (team, d) in E and (o, d) in E: out[0] = (E[o, d] - E[team, d]) / 400
    a, b = ([x for x in w.BY[lg][t] if x["date"] < d] for t in (team, o))
    if min(len(a), len(b)) >= 4:
        P, X = stats_definitions()["points"], stats_definitions()["xg_diff"]; out[1] = P(b) - P(a)
        if X(a) is not None and X(b) is not None: out[2] = X(b) - X(a)
    if o in L or team in L: out[3] = L.get(o, .8) - L.get(team, .8)
    return out


def cited(w, p, s, own=None):
    """[(team, match, score or None)] for each date in a sentence; match is None if neither team played that day."""
    out = []
    for m in DATE.finditer(s):
        md = f"{MONTHS.index(m[2]) + 1:02d}-{int(m[1]):02d}"; scores = sorted(SCORE.finditer(s), key=lambda x: (x.start() > m.start(), abs(x.start() - m.start())))  # "3-1 at X on 11 October"
        found = [(t, x) for t in (p["home"], p["away"]) for x in w.matches(t, p["date"]) if x["date"][5:] == md]
        named = [(t, x) for t, x in found if re.search(word([x["opponent"]]), s)]
        who = subjects(s, [p["home"], p["away"]]) or {own}; best = [z for z in named if z[0] == own] or [z for z in named if z[0] in who] or named or [z for z in found if z[0] in who] or found
        out.append((*(best[0] if best else (None, None)), scores[0] if scores else None))
    return out


@check
def C3_matches_named_are_real(w):
    "3: each dated match in the advice was played by one of the two teams, against the opponent named, with that score and result"
    bad, n = [], 0
    for p, t, _ in w.teams():
        for where, text in units(t):
            for s in sentences(text):
                people = any(re.search(word([x["name"]]), s) for team in w.lineups.get(p["id"], {}).values() for x in team["players"] + team.get("news", []))
                for team, m, score in cited(w, p, s, t["name"]):
                    n += 1
                    if not m:
                        if not people: bad.append(f"{short(p, t)} {where}: no match that day: {s}")
                        continue
                    if score:
                        a, b = int(score[1]), int(score[2]); full = (int(m["goals_for"]), int(m["goals_against"])); half = tuple(int(m[f"half_goals_{x}"] or 0) for x in ("for", "against"))
                        if not {(a, b), (b, a)} & ({full, half} if re.search(r"half|break", s) else {full}): bad.append(f"{short(p, t)} {where}: {team} v {m['opponent']} on {m['date']} was {full[0]}-{full[1]}: {s}"); continue
                    others = [x for x in re.findall(word(w.names), s) if x not in (p["home"], p["away"])]
                    if others and m["opponent"] not in s: bad.append(f"{short(p, t)} {where}: the opponent on {m['date']} was {m['opponent']}: {s}")
                    if len(DATE.findall(s)) == 1 and team in subjects(s, [p["home"], p["away"]]) and not re.search(r"\b(?:not|failed|without|wins?)\b", s):
                        g = m["goals_for"] - m["goals_against"]
                        for rx, ok in ((r"\b(?:beat|won)\b", g > 0), (r"\b(?:drew|held)\b", g == 0), (r"\blost\b", g < 0)):
                            if re.search(rf"{word([team])} (?:\w+ )?{rx}", s) and not ok: bad.append(f"{short(p, t)} {where}: result is wrong ({full if score else g}): {s}")
    assert n >= 30, f"only {n} dated matches found (check problem)"
    some(sorted(set(bad)))


def stronger_refs(w):
    """[(plan, team, where, text, side, match)] for dated matches in units that speak of stronger opponents."""
    return [(p, t, where, text, team, m) for p, t, _ in w.teams() for where, text in units(t) if re.search(STRONGER, text, re.I) for s in sentences(text) for team, m, _ in cited(w, p, s, t["name"]) if m]



WORDN = lambda x: {"no": 0, "none": 0, "both": 2, "their only": 1}.get(x) if not x.isdigit() else int(x)
def result_points(w): return [(p, t, o, q) for p, t, o in w.teams() if w.rated_in(p, t["name"]) not in w.newer for q in t["plan"] if "rated clearly above" in q["text"] and "lost all" not in q["text"] and "lost both" not in q["text"]]
def underdog(w, p, t, o): c = w.chance[p["id"]]; return c[t["side"]] <= c[o["side"]] - .1 + 1e-9


@check
def C3_results_follow_the_documented_rule(w):
    "3: matches against 'clearly above' sides, their number, scores, order, today's ranks and what stood out are those of the rule in docs/gameplan.md, with ranks from before each match only"
    bad, views = [], Counter()
    for p, t, o, q in result_points(w):
        me, lg, x = t["name"], w.rated_in(p, t["name"]), f"{q['text']} {q['evidence']}"; met, took = rules.upsets(w, p, me); c = rules.counts(took); say = lambda why: bad.append(f"{short(p, t)}: {why}: {x[:330]}")
        said = re.search(r"(?:(\d+) of (\d+) matches|(their only) match|(both) matches|all (\d+) matches)", q["text"])
        k, n = (int(said[1]), int(said[2])) if said and said[1] else (v := WORDN(next(y for y in said.groups()[2:] if y)), v) if said else (None, None)
        if (k, n) != (len(took), len(met)): say(f"{k} of {n}, by the rule {len(took)} of {len(met)}")
        line = [f"{m['goals_for']:.0f}-{m['goals_against']:.0f} {'at home to' if m['venue'] == 'H' else 'at'} {m['opponent']} on {int(m['date'][8:])} {MONTHS[int(m['date'][5:7]) - 1]}" for m in reversed(took)]
        if [re.sub(r" \([^)]*\)", "", z).rstrip(".") for z in q["evidence"].split(". ")[0].split("; ")] != line: say(f"matches should be {line}")
        if f"Won {c['won']}, drawn {c['drawn']}, lost {len(met) - len(took)}" not in x: say("won, drawn, lost")
        T = rules.table(w, lg, p["date"]); now = rules.clearly(w, lg, p["date"], me, o["name"])
        if T and me in T and o["name"] in T and f"Now: {o['name']} {ORD(T[o['name']][0])}, {me} {ORD(T[me][0])} of {T[me][1]}" not in x: say(f"ranks today {T[o['name']]}, {T[me]}")
        if ("are now" in q["text"]) != now: say(f"'as they are now' is {not now}")
        if (len(took) < 5) != ("weak evidence" in q["text"]): say("weak evidence")
        for m in took:
            if (sent := (m["reds_against"] or 0) > (m["reds_for"] or 0)) != (f"({m['opponent']} had a man sent off)" in x and sent) and sent: say(f"{m['opponent']} had a man sent off")
            g = [y for y in stronger(w, me, m) if y is not None]; views["above on most of our own four views" if g and 2 * sum(y > 0 for y in g) >= len(g) else "not above on most of them" if g else "not comparable"] += 1
    NOTES.append("sanity check of 'clearly above' (Elo, points, xG, last season): " + ", ".join(f"{n} {k}" for k, n in views.most_common()))
    assert result_points(w), "no results against stronger sides"
    some(bad)


ORD = lambda n: f"{n}{'th' if 10 < n % 100 < 14 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


@check
def C3_told_to_those_the_rule_names(w):
    "3: every outsider, and every side whose opponent is clearly stronger now, is told of points it took off clearly stronger sides; those who took none and are told so really took none"
    bad, want = [], 0; have = {(p["id"], t["name"]) for p, t, _, _ in result_points(w)}
    for p, t, o in w.teams():
        lg = w.rated_in(p, t["name"])
        if lg in w.newer: continue
        met, took = rules.upsets(w, p, t["name"]); due = bool(took) and (underdog(w, p, t, o) or rules.clearly(w, lg, p["date"], t["name"], o["name"])); want += due
        if due != ((p["id"], t["name"]) in have): bad.append(f"{short(p, t)}: {'not told of' if due else 'told of'} {len(took)} of {len(met)}: {[m['opponent'] + ' ' + m['date'] for m in took]}")
        for q in t["plan"]:
            if m := re.search(r"lost (both|all (\d+)) matches against sides rated clearly above", q["text"]):
                if took or len(met) != int(m[2] or 2): bad.append(f"{short(p, t)}: {m[0]}, ours {len(met)} met, {len(took)} not lost")
    assert want > 20, f"only {want} due (check problem)"
    some(bad, f"of {want}")


def stood(w, p, t, matches, s):
    """Problems in a sentence that says what was better in these matches."""
    out, hits = [], 0
    for key, rx in rules.SAID.items():
        for m in re.finditer(rx, s):
            r = rules.better(w, p, t["name"], matches, key); hits += 1
            if not r: out.append(f"{key} cannot be compared"); continue
            if m[1] == "more" and key.endswith("against") or m[1] in ("less", "fewer") and key.endswith("for"): out.append(f"{key}: '{m[0]}' is not better"); continue
            times, size, usual = r; u = re.search(r"(?:usual \(|average of |average match \(|against )(\d+\.\d)", s); n = len(matches)
            told = re.search(r"\b[Ii]n (both|all(?: (\d+))?|(\d+) of the (\d+))\b", s); k = (2 if told[1] == "both" else int(told[3]) if told[3] else int(told[2] or n)) if told else 1
            if (told[4] and int(told[4]) != n if told else n != 1): out.append(f"{told and told[0]} of {n}")
            if k != times: out.append(f"{key}: better in {times} of {n}, said {k}")
            if not u or not shows(float(u[1]), 1, usual): out.append(f"{key}: usual is {usual:.2f}")
            if n > 1 and (4 * times < 3 * n or size < .5 - 1e-9) or n == 1 and size < 1 - 1e-9: out.append(f"{key}: not really better than normal ({times} of {n}, {size:.2f} SD)")
            if n == 1 and m[1] not in ("no",) and not shows(float(m[1]), len(m[1].partition(".")[2]), matches[0][rules.KEYS[key]]): out.append(f"{key} was {matches[0][rules.KEYS[key]]}")
    return out, hits


@check
def C3_what_stood_out_was_better_than_normal(w):
    "3: what stood out, in matches against stronger sides and in the wins, was better than the team's own average, as often and by as much as the rule asks; few matches are weak evidence"
    bad, n, thin = [], Counter(), []
    for p, t, o in w.teams():
        if w.rated_in(p, t["name"]) in w.newer: continue
        mine = rules.rows(w, p, t["name"]); wins = [m for m in mine if m["goals_for"] > m["goals_against"]]; took = rules.upsets(w, p, t["name"])[1]
        for q in t["plan"]:
            for s in sentences(q["text"]):
                if q["basis"] != "our results": continue
                won = re.search(r"\bwins\b|have won", s); e, h = stood(w, p, t, wins if won else took, s); n["wins" if won else "results"] += h
                bad += [f"{short(p, t)}: {y}: {s}" for y in e]
                if won and h:
                    if (len(wins) < 5) != ("weak evidence" in s): bad.append(f"{short(p, t)}: {len(wins)} wins, weak evidence: {s}")
                    a = [x for x in re.findall(r"(no|\d+(?:\.\d+)?) \(([^)]+)\)", q["evidence"].split(": ", 1)[1].split(". ")[0])]
                    if [y for _, y in a] != [m["opponent"] for m in reversed(wins)]: bad.append(f"{short(p, t)}: wins {[m['opponent'] for m in wins]}: {q['evidence']}")
                    key = next(k for k, rx in rules.SAID.items() if re.search(rx, s))
                    if any(not shows(0 if v == "no" else float(v), len(v.partition(".")[2]), m[rules.KEYS[key]]) and v != "no" for (v, _), m in zip(a, reversed(wins))): bad.append(f"{short(p, t)}: numbers of the wins: {q['evidence']}")
                if m := re.search(r"outplayed that day, ([\d.]+) xG to ([\d.]+), and still (won|took a point)", s):
                    x = took[0]; n["outplayed"] += 1
                    if len(took) != 1 or not (shows(float(m[1]), 1, x["xg_against"]) and shows(float(m[2]), 1, x["xg_for"])) or float(m[1]) - float(m[2]) < .499 or (m[3] == "won") != (x["goals_for"] > x["goals_against"]): bad.append(f"{short(p, t)}: {s}")
    NOTES.append(f"what stood out, recalculated: {dict(n)}"); some(bad)


LATE = r"(All )?(\d+) of (?:the )?(.+?)(?:'s|') (\d+ )?goals in (?:the|their) last (\d+) (.+?) matches came after half-time"
@check
def C3_late_goals_are_counted_right_and_called_thin(w):
    "3, 8: 'N of M goals came after half-time' is right; a small number of goals is called weak evidence where advice rests on it (goals by half do not repeat: the share is below 0.3)"
    bad, thin, n = [], defaultdict(list), 0
    for p, t, o in w.teams():
        for where, text in units(t):
            for m in re.finditer(LATE, text):
                n += 1; team, total, late = m[3], int(m[4] or m[2]), int(m[2]); c = rules.counts(w.matches_of(team, p)[-10:]) if w.LEAGUE.get(team, "CL") not in w.newer else None
                if c and (c["before"] + c["after"], c["after"], c["n"]) != (total, late, int(m[5])): bad.append(f"{short(p, t)} {where}: ours {c['after']} of {c['before'] + c['after']} in {c['n']}: {m[0]}")
                if team == t["name"] and total < 15 and not re.search(UNSURE + r"|only \d+ goals", text, re.I): thin[total].append(f"{short(p, t)} {where}: {m[0]}")
    NOTES.append(f"late goals: {n} statements"); some(bad)
    some([x for k in sorted(thin) for x in thin[k]], "advice on few goals, not called weak:", 5)


@check
def C2_own_points_name_the_right_measure(w):
    "2: 'our strength' is a top-third rank, 'best measure' is the best of the documented list, called average or low; value and rank right"
    DO = {"creating chances": "xg_for", "keeping chances down": "xg_against", "getting shots away": "shots_for", "keeping shots down": "shots_against", "getting shots on target": "target_for", "keeping shots off target": "target_against", "winning corners": "corners_for",
          "not giving corners away": "corners_against", "scoring before half-time": "first_half_for", "scoring after half-time": "second_half_for", "keeping goals out after half-time": "second_half_against", "scoring goals": "goals_for", "keeping goals out": "goals_against"}
    bad, n = [], Counter()
    for p, t, o in w.teams():
        if w.rated_in(p, t["name"]) in w.newer: continue
        B = rules.best(w, p, t["name"]); own = [q for q in t["plan"] if q["basis"] in ("our strength", "our best measure", "our results")]
        if not own: bad.append(short(p, t) + ": no point about itself")
        for q in own:
            key = next((k for d, k in sorted(DO.items(), key=lambda x: -len(x[0])) if q["title"].endswith(d)), None) or (q["measures"] or [None])[0]; n[q["basis"]] += 1
            if q["basis"] == "our results" or not key: continue
            r = w.rating(p, t["name"], key); third = 1 if r[1] <= r[2] / 3 else 3 if r[1] > 2 * r[2] / 3 else 2; e = f"({ORD(r[1])} of {r[2]}"
            if q["basis"] == "our strength" and third != 1: bad.append(f"{short(p, t)}: strength {key} is {r[1]} of {r[2]}")
            if q["basis"] == "our best measure" and (third == 1 or B[key] < max(B.values()) - 1e-9 or ("average" if third == 2 else r"low") not in q["text"]): bad.append(f"{short(p, t)}: best measure {key} {r[1]} of {r[2]}, list {({k: round(v, 2) for k, v in B.items()})}: {q['text']}")
            if e not in q["evidence"].split(";")[0]: bad.append(f"{short(p, t)}: {key} is {e}: {q['evidence']}")
        if any(q["basis"] == "our best measure" for q in own) and (s := [k for k in B if (x := w.rating(p, t["name"], k))[1] <= x[2] / 3]): bad.append(f"{short(p, t)}: has a strength {s}, told only a best measure")
        if B and all((x := w.rating(p, t["name"], k))[1] > 2 * x[2] / 3 for k in B) and not re.search(r"little to build on", " ".join(q["text"] for q in own)): bad.append(f"{short(p, t)}: nothing even average, not said")
    NOTES.append(f"points about the team itself: {dict(n)}"); some(bad)


@check
def C3_few_matches_called_weak(w):
    "3: points on results against stronger sides that rest on fewer than 5 matches say 'weak evidence' (or as plainly), and give no cause"
    bad = []
    for p, t, _ in w.teams():
        for where, text in units(t):
            if not re.search(STRONGER, text, re.I): continue
            said = [NUM.get(k.lower(), None) if not k.isdigit() else int(k) for k in re.findall(r"\b(\d+|one|two|three|four|once|twice) (?:such |of those |of these |league |\w+ )?(?:match(?:es)?|times?|games?|results?)\b", text, re.I)]
            if not any(k is not None and k >= 5 for k in said) and not re.search(UNSURE, text, re.I): bad.append(f"{short(p, t)} {where}: no number of 5 or more matches, not called weak: {text}")
            if m := re.search(r"thanks to|that is why|that's why|the reason (?:was|is|they)|\bdue to\b|as a result of|\bcaused\b|\bwhich (?:won|earned)\b|\bled to\b|\bthe (?:recipe|secret)\b", text, re.I): bad.append(f"{short(p, t)} {where}: a cause the data cannot show ({m[0]}): {text}")
    some(bad)


def stronger_refs_of(w, p, t, where, text): return [(p, t, where, text, team, m) for s in sentences(text) for team, m, _ in cited(w, p, s, t["name"]) if m]


@check
def C3_numbers_in_those_points(w):
    "3: decimals and percentages beside a match against a stronger side come from that match, the team's averages or the group's"
    bad, D, lost = [], stats_definitions(), 0
    for p, t, _ in w.teams():
        for where, text in units(t):
            if not re.search(STRONGER, text, re.I): continue
            refs = stronger_refs_of(w, p, t, where, text); pool = [v for *_, m in refs for k, v in m.items() if k.endswith(("_for", "_against")) and v is not None]
            pool += [m["goals_" + x] - m["half_goals_" + x] for *_, m in refs for x in ("for", "against") if m["half_goals_" + x] is not None]
            sets = []
            for team in (p["home"], p["away"]):
                for lg in {w.LEAGUE.get(team, "CL"), w.rated_in(p, team)}:
                    ms = [m for m in w.BY[lg].get(team, []) if m["date"] < p["date"]]; sets += [ms, ms[-10:], [m for *_, m in refs if m in ms]]
                    sets += [[x for x in ms if x not in [m for *_, m in refs]]]; sets += [[x for x in ms if x["goals_for"] >= x["goals_against"] and sum((g or 0) > 0 for g in stronger(w, team, x)) >= n] for n in (1, 2, 3, 4)]
                    sets.append([m for ts in w.BY[lg].values() for m in ts if m["date"] < p["date"]])
            pool += [v for ms in sets if ms for f in D.values() if (v := f(ms)) is not None] + [100 * x for x in w.chance.get(p["id"], {}).values()]
            for n, dec in numbers(DATE.sub("", SCORE.sub("", text))):
                if dec == 0: continue
                if any(shows(n, dec, v) for v in pool): continue
                near = re.search(rf"[^.;]*(?<![\d.]){re.escape(f'{n:.{dec}f}')}[^;]*", text)
                if near and DATE.search(near[0]) and len(DATE.findall(text)) == 1: bad.append(f"{short(p, t)} {where}: {n} fits neither the match nor the averages: {text}")
                else: lost += 1
    if lost: NOTES.append(f"{lost} averages over 'matches against stronger sides' could not be recalculated: check by hand")
    some(bad)


# ---------------------------------------------------------------- 4 players

ROLES = [(r"goal ?keepers?", lambda x, L: x["position"] == "G"),
         (r"wing-?backs?", lambda x, L: x["line"] <= 3 and x["position"] in "DM" and edge(x, L) and L[2] in (3, 5)),
         (r"(?:left|right)?[- ]?full-?backs?|left-?backs?|right-?backs?", lambda x, L: x["position"] == "D" and edge(x, L) and L[2] >= 4),
         (r"cent(?:re|er|ral)[- ]?(?:backs?|defenders?|halves|half)", lambda x, L: x["position"] == "D" and (not edge(x, L) or L[2] == 3)),
         (r"(?:holding|defensive|deep(?:est|er|-lying)?|sitting) midfielders?|holding (?:pair|two|player)", lambda x, L: x["position"] == "M" and x["line"] == min(l for l, n in L.items() if l > 2)),
         (r"attacking midfielders?|playmakers?|(?:number|no\.?) (?:10|ten)s?", lambda x, L: x["position"] == "M" and x["line"] > min(l for l, n in L.items() if l > 2)),
         (r"wide (?:midfielders?|forwards?|players?|men|attackers?)|wingers?", lambda x, L: x["position"] in "MF" and edge(x, L) and L[x["line"]] >= 3 or x["position"] == "D" and edge(x, L) and L[2] >= 4),
         (r"(?:central )?midfielders?|midfield(?: \w+)?", lambda x, L: x["position"] == "M"),
         (r"defenders?|back (?:line|three|four|five)", lambda x, L: x["position"] == "D"),
         (r"strikers?|cent(?:re|er)[- ]forwards?|lone forward", lambda x, L: x["position"] == "F" and x["line"] == max(L)),
         (r"forwards?|front (?:two|three|line|man|pair)|attackers?", lambda x, L: x["position"] == "F" or x["line"] >= max(L) - 1 and x["position"] == "M")]
def edge(x, L): return x["slot"] in (1, L[x["line"]])
ROLE = re.compile(r"\b(?:" + "|".join(f"(?P<r{i}>{rx})" for i, (rx, _) in enumerate(ROLES)) + r")\b(?! (?:formation|shape))(?!\s+(?:into|up|and win|to the ball)\b)", re.I)
DOUBT = r"\bdoubt\w*|\bif (?:he|they)(?:'s| is| are)? (?:not )?(?:fit|out|available|ready|passed|make)|\bif [^.]{0,40}\b(?:fit|out|available|miss\w*|make it)\b|\bmay (?:not|miss)\b|\bmight (?:not|miss)\b|\buncertain|\bnot certain|\bfitness|\binjury\b"
INSTEAD = r"\binstead\b|\botherwise\b|\bif\b|\balternative\w*|\bor\b|\bin his place\b|\breplac\w+|\bcover\b|\bnext in line|\bstand(?:s|ing)? in|\bcomes? in|\bwithout\b|\bmissing\b|\bout\b|\bfailing that|\bdoubt\w*|\bback-?up"


def texts(p, t):
    """Everything about one team in the plans in which a player could be named."""
    return units(t) + [(k, p[k]) for k in ("headline", "question", "teaser")]


def people(w, p):
    """{name: (team, 'eleven' or 'other', player)}, and surnames that mean one player of the two teams."""
    out = {}
    for name, team in w.lineups.get(p["id"], {}).items():
        for x in team["players"]: out[x["name"]] = (name, "eleven", x)
        for x in [c["other"] for c in team.get("contests", [])] + [n["name"] for k in ("absent", "news") for n in team.get(k, [])]: out.setdefault(x, (name, "other", {"name": x}))
    bare = lambda n: re.sub(r"^(?:[^\W\d_]+\.\s*)+", "", n)
    for n, x in list(out.items()): out.setdefault(bare(n), x)
    last = Counter(n.split()[-1] for n in out)
    for n in list(out):
        s = n.split()[-1]
        if last[s] == 1 and len(s) > 3 and s not in out and not any(s in x.split() for x in w.names): out[s] = out[n]
    return out


def spots(who, text):
    """[(start, end, name)] without a name inside a longer one."""
    found, end = [], 0
    for m in re.finditer(word(sorted(who, key=len, reverse=True)), text):
        found.append((m.start(), m.end(), m[0]))
    return found


@check
def C4_named_players_are_in_the_eleven(w):
    "4: a named player is in the predicted eleven of one of the two teams; anyone else only as the alternative; nobody from elsewhere"
    bad, n, teams_with = [], 0, set(); everyone = {x["name"] for l in w.lineups.values() for t in l.values() for x in t["players"]}
    everyone |= {x["name"] for l in w.lineups.values() for t in l.values() for x in t.get("news", []) + t.get("absent", [])}
    vocabulary = {y for x in w.names for y in re.findall(r"[^\W\d_]+", x)} | set(MONTHS) | set("Premier League La Liga Serie Bundesliga Ligue Eredivisie Primeira Super Lig Greek Scottish Premiership Belgian Pro Champions I G A Forecast".split())
    for p, t, o in w.teams():
        who = people(w, p); strangers = [x for x in everyone - set(who) if (" " in x or len(x) > 5) and x not in w.names]; rx = re.compile(word(sorted(strangers, key=len, reverse=True)))
        for where, text in texts(p, t):
            found = spots(who, text); masked = list(text)
            for a, b, name in found:
                n += 1; masked[a:b] = "_" * (b - a); team, kind, _ = who[name]
                if where not in ("headline", "question", "teaser"): teams_with.add((p["id"], t["name"]))
                s = next((s for s in sentences(text) if name in s), text)
                if kind == "other" and not re.search(INSTEAD, s): bad.append(f"{short(p, t)} {where}: {name} is not in our eleven for {team}: {s}")
            rest = "".join(masked)
            if m := re.search(r"(?<![\w.])[A-Z]\. ?[A-Z]\w+|(?<=[a-z,] )[A-ZÀ-Þ][^\W\d_]+", re.sub(word(w.names), "_", rest)):
                if m[0] not in vocabulary and m[0] not in ("G",): bad.append(f"{short(p, t)} {where}: who is '{m[0]}'? {text}")
            elif m := rx.search(re.sub(word(w.names), "_", rest)): bad.append(f"{short(p, t)} {where}: {m[0]} plays for neither: {text}")
    some(sorted(set(bad)))
    have = [(p["id"], t["name"]) for p, t, _ in w.teams() if w.lineups.get(p["id"], {}).get(t["name"], {}).get("players")]
    some([f"{a} [{b}]" for a, b in have if (a, b) not in teams_with], f"no player named in the advice, of {len(have)} teams with a lineup:")


@check
def C4_position_matches_the_sentence(w):
    "4: a player named beside a position ('centre-backs A and B', 'A at left-back') holds it in the predicted eleven, in the team meant"
    bad, n = [], 0
    for p, t, o in w.teams():
        who = people(w, p)
        for where, text in units(t):
            for s in sentences(text):
                found = [x for x in spots(who, s) if who[x[2]][1] == "eleven"]; groups = []
                for a, b, name in found:
                    if groups and re.fullmatch(r"(?:,| and| or|, and|/| &)? ?", s[groups[-1][-1][1]:a]): groups[-1].append((a, b, name))
                    else: groups.append([(a, b, name)])
                for g in groups:
                    roles = []
                    for r in ROLE.finditer(s):
                        gap = g[0][0] - r.end() if r.end() <= g[0][0] else r.start() - g[-1][1]
                        between = s[r.end():g[0][0]] if r.end() <= g[0][0] else s[g[-1][1]:r.start()]
                        if not 0 <= gap <= 32 or re.search(r"[.;:]\s|\d", between) or any(x != g and (r.end() <= x[0][0] < g[0][0] or g[-1][1] < x[0][0] < r.start()) for x in groups): continue
                        if r.start() > g[0][0] and (not between.strip(" (") or re.fullmatch(r"\W*(?:and|or|,)\W*", between)): continue  # "A and B forward", "A, forwards"
                        if r.start() > g[0][0] and not re.match(r"[ ,(]*(?:(?:is|are|as|at|in|the|our|your|their|his|a|both|of|from|two|three|four|other|left|right|lone|only|starts?|plays?|playing)[ ,]*)*$", between): continue
                        if r.end() <= g[0][0] and not re.match(r"[ ,(]*(?:(?:is|are|like|such|as|here|namely|probably|likely|in|our|eleven|predicted|the|both|either|will|be|should)[ ,]*)*$", between): continue
                        i = next(i for i in range(len(ROLES)) if r[f"r{i}"]); roles.append((r[0], ROLES[i][1]))
                    for _, _, name in g:
                        team, _, x = who[name]; L = Counter(y["line"] for y in w.lineups[p["id"]][team]["players"])
                        if roles:
                            n += 1
                            if not any(f(x, L) for _, f in roles): bad.append(f"{short(p, t)} {where}: {name} ({x['position']}, line {x['line']}, slot {x['slot']} of {L[x['line']]}) as '{roles[0][0]}': {s}")
                        for side, slot in (("left", 1), ("right", L[x["line"]])):
                            if any(re.match(rf"{side}[- ]?(?:back|full|wing)", r, re.I) for r, _ in roles) and x["slot"] != slot: bad.append(f"{short(p, t)} {where}: {name} is not on the {side}: {s}")
    NOTES.append(f"{n} players named beside a position"); some(sorted(set(bad)))
    assert n, "no player is named beside the position he holds"


JOB = re.compile(r"(?<!extra )(?<!fresh )(?<!another )(?<!fifth )(?<!attacking )\b(?:full-?backs?|wing-?backs?|cent(?:re|er)-?backs?|midfielders?|strikers?|cent(?:re|er)-?forwards?|wingers?|goalkeeper|forwards|defenders?)\b", re.I)


@check
def C4_position_jobs_have_names(w):
    "4: at least 70% of instructions that give a job to a position name who holds it"
    miss, n = [], 0
    for p, t, o in w.teams():
        if not w.lineups.get(p["id"], {}).get(t["name"], {}).get("players"): continue
        who = people(w, p)
        for i in t["tactics"]["instructions"]:
            m = JOB.search(i["do"])
            if not m or re.search(rf"(?:{re.escape(o['name'])}'?s?|their|opposing|two fresh|an extra|a third|second) (?:\w+ )?$", i["do"][:m.start()]): continue
            n += 1
            if not spots(who, f"{i['do']} {i['because']}"): miss.append(f"{short(p, t)} {i['phase']}: {i['do']}")
    if n >= 20 and len(miss) > .3 * n: some(miss, f"no name, of {n} such jobs:")


@check
def C4_doubts_named(w):
    "4: a doubtful player is named as doubtful in the same point, with the alternative where the lineup data has one"
    bad = []
    for p, t, _ in w.teams():
        who = people(w, p)
        for where, text in texts(p, t):
            for *_, name in spots(who, text):
                team, kind, x = who[name]
                if not x.get("doubt"): continue
                if not re.search(DOUBT, text, re.I): bad.append(f"{short(p, t)} {where}: {name} is a doubt, not said: {text}")
                other = [c["other"] for c in w.lineups[p["id"]][team].get("contests", []) if c["pick"] == x["name"]]
                if other and where not in ("headline", "teaser", "question") and not any(k in text or k.split()[-1] in text for k in other): bad.append(f"{short(p, t)} {where}: {name} is a doubt, {other[0]} not named: {text}")
    some(sorted(set(bad)))


SKILL = r"(?:'s?)? (?:(?:has|have|is|are|was|looks?|remains?|can)\b[^.;)]{0,40}\b(?:fast|quick\w*|pace|pacy|skil\w+|creative|clinical|sharp|dangerous|talent\w*|strong(?:est)?|best|good|great|excellent|top scorer|in form|form|scored|goals?|assists?|tall\w*|threat|key|star\b|tired|experienced)|(?:pace|speed|skill|form|goals|finishing|passing|creativity|quality|vision|experience|strength|heading|height)\b|(?:scored|scores|assisted|creates|created|dribbles)\b)"


@check
def C4_no_claims_about_a_player(w):
    "4: nothing about a named player's skill, form, goals or speed"
    bad = []
    for p, t, _ in w.teams():
        who = people(w, p)
        for where, text in units(t):
            for a, b, name in spots(who, text):
                if m := re.match(SKILL, text[b:], re.I): bad.append(f"{short(p, t)} {where}: '{name}{m[0]}'")
                if m := re.search(r"\b(?:quick|fast|pacy|skilful|clinical|creative|dangerous|in-form|star|prolific|talented|top scorer|best (?:player|passer|finisher|header)),? $", text[:a], re.I): bad.append(f"{short(p, t)} {where}: '{m[0]}{name}'")
    some(sorted(set(bad)))


# ---------------------------------------------------------------- 6 repetition and difference, 7 length

STANDARD = r"weak evidence|small sample|different leagues|can't be compared|^Forecast:|^Half-time leads:|^Behind at half-time|^(?:Won|Lost|Drawn or won|Not won): \d+"


@check
def C6_sentences_do_not_repeat(w):
    "6: no sentence stands in more than 5 of the 126 plans word for word, and no advice in more than 8 with the names taken out (caveats excepted)"
    raw, masked = defaultdict(set), defaultdict(set)
    for p, t, _ in w.teams():
        who = people(w, p); parts = [(x, False) for q in t["plan"] for x in (q["text"],)] + [(t["tactics"]["approach"]["text"], True)]
        parts += [x for i in t["tactics"]["instructions"] for x in ((i["do"], True), (i["because"], False))]
        for text, advice in parts:
            for s in sentences(text):
                if re.search(STANDARD, s, re.I) or len(s.split()) < 4 or not advice and re.search(r"\d", s) and re.search(word([p["home"], p["away"]]), s): continue  # a rated fact comes back in each match of that team
                raw[s].add((p["id"], t["name"])); plain = re.sub(r"(?:PLAYER(?:, | and | or )?)+", "PLAYER ", re.sub(word(list(who)), "PLAYER", re.sub(word([p["home"], p["away"]]), "TEAM", s)))
                if advice and not re.search(r"\d", s): masked[plain].add((p["id"], t["name"]))
    for s in [s for s in raw if re.search(r"\d", s)]: raw[s] = {t for _, t in raw[s]}  # a fact about one match comes back in each plan of that team
    scale = max(1, len(w.teams()) / 126); most = lambda d, k: sorted(((len(v), s) for s, v in d.items() if len(v) > k * scale), reverse=True)
    some([f"{n} plans: {s}" for n, s in most(raw, 5)], "word for word,"); some([f"{n} plans: {s}" for n, s in most(masked, 8)], "same advice,")


def words(t, visible=False):
    c = t["tactics"]; parts = [c["approach"]["text"]] + [x for i in c["instructions"] for x in (i["do"], i["because"])] + [x for q in t["plan"] for x in (q["title"], q["text"])]
    if not visible: parts += [c["approach"]["evidence"]] + [i["evidence"] for i in c["instructions"]] + [q["evidence"] for q in t["plan"]]
    return sum(len(x.split()) for x in parts)


@check
def C7_not_longer(w):
    "7: tactics and plan text at most 15% longer than on 23 December, on average, for outsiders and favourites, and by no more than 30% for any match"
    old = {p["id"]: p for p in json.loads((HERE / "data/gameplans_before.json").read_text())["plans"]}; bad, says = [], []
    before = {p["id"] + t["name"]: t for p in old.values() for t in p["teams"]}; usual = {v: statistics.mean(words(t, v) for t in before.values()) for v in (True, False)}
    for v, label in ((True, "without evidence"), (False, "all text")):
        for g, rows in [("all", w.teams())] + w.thirds():
            a = sum(words(t, v) for _, t, _ in rows); b = sum(words(before[k], v) if (k := p["id"] + t["name"]) in before else usual[v] for p, t, _ in rows)
            if not b: continue
            if g == "all": says.append(f"{label} {a / b - 1:+.0%}")
            if a > 1.15 * b: bad.append(f"{g}, {label}: {a / b - 1:+.0%}")
    for p in w.doc["plans"]:
        if p["id"] in old and (r := sum(map(words, p["teams"])) / sum(map(words, old[p["id"]]["teams"]))) > 1.3: bad.append(f"{p['id']}: {r - 1:+.0%}")
    NOTES.append("length: " + ", ".join(says)); some(bad)


def advice_set(p, t, who=()):
    """The advice of one team, without names and numbers, as a set of sentences."""
    text = " ".join([t["tactics"]["approach"]["name"] + "."] + [i["do"] for i in t["tactics"]["instructions"]] + [q["title"] + "." for q in t["plan"]])
    return {re.sub(r"\d+(?:\.\d+)?", "#", re.sub(word(list(who)), "PLAYER", re.sub(word([p["home"], p["away"]]), "TEAM", s))) for s in sentences(text)}


def overlap(sets): return statistics.mean(len(a & b) / len(a | b) for a, b in itertools.combinations(sets, 2))


@check
def C6_different_opponents_different_advice(w):
    "6: one team's advice against two opponents shares at most half of its sentences on average, and never 80%, names and numbers taken out"
    mine = defaultdict(list); bad, shares = [], []
    for p, t, o in w.teams(): mine[t["name"]].append((o["name"], advice_set(p, t, people(w, p))))
    for team, xs in mine.items():
        if len(xs) < 2: continue
        k = overlap([s for _, s in xs]); shares.append(k)
        if k > .5: bad.append(f"{team}: {k:.0%} the same against {[o for o, _ in xs]}")
        bad += [f"{team}: {len(a & b) / len(a | b):.0%} the same against {x} and {y}" for (x, a), (y, b) in itertools.combinations(xs, 2) if len(a & b) >= .8 * len(a | b)]
    assert shares, "no team with two matches"
    NOTES.append(f"advice shared between two opponents: {statistics.mean(shares):.0%} on average, at most {max(shares):.0%}"); some(bad)


# ---------------------------------------------------------------- runs of the real command on changed data

def generate(folder=CSV, predictions=None, lineups=None):
    """footy.gameplan on frozen data; lineups: a dict to use instead of the frozen file."""
    with tempfile.TemporaryDirectory() as t:
        f = Path(t) / "lineups.json"; f.write_text(json.dumps(lineups if lineups is not None else json.loads((HERE / "data/lineups.json").read_text())))
        code, doc, err = plan_run(folder, predictions, extra=("--lineups", str(f)))
    assert code == 0 and doc, f"footy.gameplan exit {code}: {(err.strip().splitlines() or ['no message'])[-1]}"
    return doc


FROZEN = lambda: json.loads(PREDICTIONS.read_text())
def frozen_lineups(): return json.loads((HERE / "data/lineups.json").read_text())


@check
def R4_no_lineup_no_names(_):
    "4: without lineups, or without one team's, there are 63 whole plans and none of the missing players"
    none = generate(lineups={"generated_at": "2026-12-23T01:00:31Z", "lineups": [], "left_out": []}); half = frozen_lineups()
    for l in half["lineups"]: l["teams"] = l["teams"][:1]
    part = generate(lineups=half); full = World(none, frozen_lineups()); bad = []
    for d, sides in ((none, (0, 1)), (part, (1,))):
        if len(d["plans"]) != sum(N.values()): bad.append(f"{len(d['plans'])} plans")
        for p in d["plans"]:
            gone = {x["name"] for i in sides for x in full.lineups[p["id"]][p["teams"][i]["name"]]["players"]} - {x["name"] for i in {0, 1} - set(sides) for x in full.lineups[p["id"]][p["teams"][i]["name"]]["players"]}
            for t in p["teams"]:
                if len(t["tactics"]["instructions"]) < 4: bad.append(short(p, t) + ": instructions missing")
                for where, text in texts(p, t):
                    if hit := re.search(word(sorted(gone, key=len, reverse=True)), text): bad.append(f"{short(p, t)} {where}: {hit[0]} without a lineup")
                    if re.search(r"\bNone\b|\{|\}|  |\(\)|, ,| ,|\bnan\b", text): bad.append(f"{short(p, t)} {where}: broken text: {text}")
    some(bad)


@check
def R4_names_follow_the_lineup(_):
    "4: with renamed players and every one a doubt, the plans name only the new ones, in their positions, as doubts"
    L = frozen_lineups(); n = itertools.count()
    letters = lambda i: "Q" + "".join("aeiou"[i // 5 ** k % 5] + "bdkmt"[i // 5 ** k % 5] for k in range(5))
    for l in L["lineups"]:
        for t in l["teams"]:
            new = {}
            for x in t["players"]: new[x["name"]] = x["name"] = f"Z. {letters(next(n))}"; x["doubt"] = True
            for c in t.get("contests", []): c["pick"] = new.get(c["pick"], c["pick"])
            for k in ("absent", "news"):
                t[k] = [x for x in t.get(k, []) if x["name"] not in new]
    w = World(generate(lineups=L), L, FROZEN())
    for f in (C4_named_players_are_in_the_eleven, C4_position_matches_the_sentence, C4_doubts_named): f(w)


@check
def R3_later_results_do_not_make_a_side_strong(_):
    "3: with every result after 1 November turned round, the matches cited are still the ones the rule gives from what was known before each"
    def turn(rows):
        for r in rows:
            if stats.day(r["Date"]) > "2026-11-01":
                for a, b in stats.COLS.values():
                    if a in r and b in r: r[a], r[b] = r[b], r[a]
                if r.get("FTR") in ("H", "A"): r["FTR"] = "HA"[r["FTR"] == "H"]
    with Csvs() as c:
        for lg in FILES: c.edit(f"2627_{lg}.csv", turn)
        w = World(generate(c.path), frozen_lineups(), FROZEN(), c.path)
    assert any(m["date"] <= "2026-11-01" for p, t, _, _ in result_points(w) for m in rules.upsets(w, p, t["name"])[1]), "no match before November against a stronger side is mentioned"
    C3_results_follow_the_documented_rule(w)


@check
def R6_one_team_against_everyone(_):
    "6: a strong, a middling and a weak team against all 19 others share at most half of their advice from one opponent to the next"
    w0 = World({"plans": []}, {"lineups": []}); P = {t: stats_definitions()["points"](ms) for t, ms in w0.BY["E0"].items()}; order = sorted(P, key=lambda t: -P[t]); bad = []
    for me in (order[1], order[9], order[17]):
        others = [t for t in order if t != me]; d = with_fixtures({"E0": [("2026-12-26", me, o) for o in others]})
        for l in d["leagues"]:
            for f in l["fixtures"]:
                g = P[f["home"]] - P[f["away"]] + .3; h = min(.85, max(.08, .37 + .25 * g)); f["probs"] = {"home": round(h, 4), "draw": round((1 - h) * .4, 4), "away": round(1 - round(h, 4) - round((1 - h) * .4, 4), 4)}
                f["expected_goals"] = {"home": round(max(.5, 1.4 + .5 * g), 2), "away": round(max(.4, 1.3 - .4 * g), 2)}
        got = [advice_set(p, p["teams"][0]) for p in generate(predictions=d, lineups={"lineups": [], "left_out": []})["plans"]]
        if len(got) != 19: bad.append(f"{me}: {len(got)} plans"); continue
        k = overlap(got); same = max(Counter(map(frozenset, got)).values())
        if k > .5 or same > 2: bad.append(f"{me}: {k:.0%} shared, {same} opponents get exactly the same")
    some(bad)


@check
def D3_the_rule_is_written_down(_):
    "3, 8: docs/gameplan.md states when an opponent counts as stronger, with a number, from ratings before the match"
    text = (ROOT / "docs/gameplan.md").read_text(encoding="utf-8"); parts = re.split(r"\n\s*\n|\n(?=#)|\n(?=- )", text)
    near = [" ".join(parts[max(0, i - 1):i + 3]) for i, s in enumerate(parts) if re.search(r"\bstronger\b|\bclearly above\b|rated (?:clearly )?(?:above|higher)", s, re.I)]
    assert any(re.search(r"\d", s) and re.search(r"\bbefore\b|at the time|known|that day|up to", s, re.I) for s in near), "no rule with a number and 'before the match' beside 'stronger'"


def world():
    f, l, q = (ROOT / "site/data" / n for n in ("gameplans.json", "lineups.json", "predictions.json"))
    if not f.exists(): NOTES.append("no site/data/gameplans.json: the command was run on the frozen data"); return World(good_run(), frozen_lineups(), FROZEN())
    old = json.loads(f.read_text(encoding="utf-8")); pred = json.loads(q.read_text()) if q.exists() else FROZEN()
    return World(strict_json(f.read_text(encoding="utf-8")), json.loads(l.read_text(encoding="utf-8")) if l.exists() else frozen_lineups(), pred)


if __name__ == "__main__":
    W = world()
    if W.newer: NOTES.append(f"results newer than the frozen ones in {sorted(W.newer)}: ranks and 'stronger' there not recalculated")
    import functools
    CHECKS[:] = [functools.wraps(f)(functools.partial(f, W)) for f in CHECKS]
    import atexit; atexit.register(lambda: print(*("note: " + n for n in NOTES), sep="\n"))
    run_all()
