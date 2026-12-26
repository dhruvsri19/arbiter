"""Proof that balance_checks.py can pass and can fail: a made-up set of good plans passes, then one planted bug each must be caught.

    python3 balance_proof.py      (not part of run.sh)"""
import copy, random
import balance_checks as b
from kit import *

PRED, LINE = b.FROZEN(), b.frozen_lineups()
W = b.World(json.loads((HERE / "data/gameplans_before.json").read_text()), LINE, PRED)
VERB = {"first_half_for": "score {} goals before half-time", "xg_for": "create {} xG", "xg_against": "allow {} xG", "shots_for": "take {} shots", "shots_against": "allow {} shots", "target_for": "have {} shots on target", "target_against": "allow {} shots on target", "corners_for": "win {} corners",
        "corners_against": "concede {} corners", "second_half_for": "score {} goals after half-time", "second_half_against": "concede {} goals after half-time", "goals_for": "score {} goals", "goals_against": "concede {} goals"}
nth = lambda n: f"{n}{'th' if 10 < n % 100 < 14 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"
q = lambda r: 1 - (r[1] - 1) / (r[2] - 1)
random.seed(4); LETTERS = lambda: "".join(random.choice("bdklmnrst") + random.choice("aeiou") for _ in range(3))


def good(lineups=LINE, base=None):
    """Plans written by the simplest rules that satisfy every criterion, in odd words, to show many phrasings are accepted."""
    d = copy.deepcopy(base or W.doc); w = b.World(d, lineups, PRED); k = 0
    for p, t, o in w.teams():
        me, you = t["name"], o["name"]; R, S = b.ratings(w, p, me), b.ratings(w, p, you); k += 1
        say = lambda n, r, key, a=0: [f"{n} {VERB[key].format(f'{r[key][0]:.1f}')} a match, {nth(r[key][1])} of {r[key][2]}", f"{n} are {nth(r[key][1])} of {r[key][2]} for {VERB[key].replace(' {}', '').replace('create', 'created').replace('allow', 'allowed').replace('concede', 'conceded')}"][0]
        best = max(R, key=lambda x: q(R[x])); team = w.lineups.get(p["id"], {}).get(me); xs = team["players"] if team else []
        L = b.Counter(x["line"] for x in xs)
        for n, i in enumerate(t["tactics"]["instructions"]):
            f = lambda z: ("xg" if "xg_for" in z else "goals") + ("_for" if n % 2 else "_against")
            i["because"] = f"{say(me, R, f(R))}{', and ' if k % 3 else ', while '}{say(you, S, f(S))}."; i["evidence"] = "Numbers from this season."
            i["do"] = f"Go {LETTERS()} {LETTERS()} {LETTERS()} early."
            if n == 0 and xs:
                role, who = [("Goalkeeper", [x for x in xs if x["position"] == "G"]), ("Full-backs", [x for x in xs if x["position"] == "D" and b.edge(x, L)]) if L[2] >= 4 else ("Centre-backs", [x for x in xs if x["position"] == "D"])][k % 2]
                names = " and ".join(x["name"] for x in who); i["do"] = f"{role} {names} should {LETTERS()} {LETTERS()}." if k % 3 else f"Let {names}, our {role.lower()}, {LETTERS()} {LETTERS()}."
                if any(x.get("doubt") for x in who):
                    alt = [c["other"] for c in team["contests"] for x in who if c["pick"] == x["name"]]; i["do"] += f" There is a doubt about fitness{': ' + ' or '.join(alt) + ' would come in instead' if alt else ''}."
        a = t["tactics"]["approach"]; a["text"] = f"{me} are at their {'strongest' if 0 else 'best'} here: {say(me, R, best)}."; a["evidence"] = a["evidence"].split(";")[0]
        a["text"] = f"The best measure {me} have is this one, average or not: they are {nth(R[best][1])} of {R[best][2]} there." if not b.top(R[best]) else f"A strength to use: {say(me, R, best)}."
        t["plan"] = [t["plan"][0]]; t["plan"][0].update(title=f"Use {LETTERS()}", text=f"{say(you, S, f(S))}.", evidence="From this season.", basis="our problem")
        ms = [m for m in w.matches(me, p["date"]) if m["goals_for"] >= m["goals_against"] and (g := [x for x in b.stronger(w, me, m) if x is not None]) and min(g) > 0]
        if ms:
            m = ms[-1]; y, mo, da = m["date"].split("-"); x = m["xg_for"]; usual = b.stats.mean([z["xg_for"] for z in w.matches(me, p["date"]) if z["date"] < p["date"] and z["xg_for"] is not None])
            verb = "beat" if m["goals_for"] > m["goals_against"] else "drew with"
            t["plan"].append({**t["plan"][0], "title": f"Again {LETTERS()}", "text": f"{me} {verb} {m['opponent']}, a side rated above them, {m['goals_for']:.0f}-{m['goals_against']:.0f} on {int(da)} {b.MONTHS[int(mo) - 1]}. They had {x:.1f} xG that day, against a usual {usual:.1f}.", "evidence": "Few such matches, so weak evidence."})
    return d


D = good(); BASE = lambda d=None, l=LINE: b.World(d or D, l, PRED)
def fails(f, w):
    try: f(w); return None
    except AssertionError as e: return str(e)[:230]


# These follow the wording and rules of the real plans, so rules_proof.py plants bugs for them there.
ON_REAL = ("C3_results_follow", "C3_told_to_those", "C2_own_points")
FILE_CHECKS = [f for f in b.CHECKS if f.__name__[0] == "C" and not f.__name__.startswith(ON_REAL)]
ok = True
for f in FILE_CHECKS:
    if e := fails(f, BASE()): ok = False; print(f"GOOD PLANS FAIL {f.__name__}: {e}")
print("notes:", *b.NOTES, sep="\n  ")


def plant(name, f, change, n=None, lineups=LINE):
    """change(plan, team, opponent) edits teams in a copy; returns True where it did."""
    global ok
    d = copy.deepcopy(D); w = BASE(d, lineups); done = 0
    for p, t, o in w.teams():
        if (n is None or done < n) and change(p, t, o): done += 1
    e = fails(f, BASE(d, lineups)); caught = done and e and "crashed" not in e; ok &= bool(caught)
    print(f"{'caught' if caught else 'MISSED'} {f.__name__}: {name} ({done} teams){' -> ' + e[:120] if e else ''}")


OLD = {(p['id'], t['name']): t for p, t, _ in W.teams()}
I = lambda t, n=0: t["tactics"]["instructions"][n]
def put(where, text, old=None):
    def go(p, t, o):
        s = text(p, t, o) if callable(text) else text
        if s is None: return False
        i = I(t); i[where] = s; return True
    return go
def because_own_only(p, t, o): I(t)["because"] = re.split(r", (?:and|while) ", I(t)["because"])[0] + "."; return True
def starters(p, t): return b.World(D, LINE).lineups[p["id"]][t["name"]]["players"]
def past(t): return next((x for x in t["plan"] if "rated above" in x["text"]), None)
def edit_past(fn):
    def go(p, t, o):
        x = past(t)
        if not x: return False
        new = fn(x["text"], x["evidence"]); changed = new != (x["text"], x["evidence"]); x["text"], x["evidence"] = new; return changed
    return go

plant("one instruction only about ourselves", b.C1_own_and_opponent_in_every_main_instruction, because_own_only, 1)
lowest = {(p["id"], t["name"]) for p, t, _ in W.thirds()[0][1]}
def only_them(p, t, o):
    if (p["id"], t["name"]) not in lowest: return False
    for i in t["tactics"]["instructions"][:4]: i["because"] = re.split(r", (?:and|while) ", i["because"])[1]
    return True
plant("outsiders hear only about the opponent", b.C1_shares_40_to_60, only_them)
plant("no word on what works", b.C2_something_to_build_on, lambda p, t, o: [t["tactics"]["approach"].update(text="Stay calm."), t.update(plan=t["plan"][:1]), [i.update(because=f"{o['name']} are a problem.") for i in t["tactics"]["instructions"]]] and True, 1)
plant("'nothing to build on' for a team with a strength", b.C2_something_to_build_on, lambda p, t, o: any(b.top(r) for r in b.ratings(W, p, t["name"]).values()) and (t["tactics"]["approach"].update(text=f"The numbers offer {t['name']} little to build on.") or True), 1)
def weak(fmt):
    def go(p, t, o):
        k, r = min(b.ratings(W, p, t["name"]).items(), key=lambda x: q(x[1])); 
        t["tactics"]["approach"]["text"] = fmt.format(me=t["name"], fact=VERB[k].format(f"{r[0]:.1f}"), nth=nth(r[1]), of=r[2]); return True
    return go
plant("weakest number called a strength", b.C2_no_weak_number_called_a_strength, weak("{me} {fact} a match, {nth} of {of}, a real strength."), 1)
plant("weakest number called their best measure", b.C2_no_weak_number_called_a_strength, weak("The best measure of {me}: they {fact} a match, {nth} of {of}."), 1)
plant("wrong rank", b.C2_no_weak_number_called_a_strength, lambda p, t, o: I(t).update(because=re.sub(r"\d+(?:st|nd|rd|th) of", "14th of", I(t)["because"], count=2)) or True, 3)
plant("wrong score", b.C3_matches_named_are_real, edit_past(lambda x, e: (re.sub(r"\d-\d", "4-3", x), e)), 1)
plant("wrong opponent", b.C3_matches_named_are_real, edit_past(lambda x, e: (re.sub(r"(beat|drew with) .+?, a side", r"\1 Juventus, a side", x), e)), 1)
plant("a draw told as a win", b.C3_matches_named_are_real, edit_past(lambda x, e: (x.replace("drew with", "beat"), e)), 1)
plant("wrong date", b.C3_matches_named_are_real, edit_past(lambda x, e: (re.sub(r"on \d+ \w+", "on 1 August", x), e)), 1)
def weaker(p, t, o):
    ms = [m for m in W.matches(t["name"], p["date"]) if m["goals_for"] > m["goals_against"] and (g := [x for x in b.stronger(W, t["name"], m) if x is not None]) and max(g) < 0]
    x = past(t)
    if not ms or not x: return False
    m = ms[-1]; x["text"] = f"{t['name']} beat the stronger {m['opponent']} {m['goals_for']:.0f}-{m['goals_against']:.0f} on {int(m['date'][8:])} {b.MONTHS[int(m['date'][5:7]) - 1]}."; return True
plant("few matches, not called weak", b.C3_few_matches_called_weak, edit_past(lambda x, e: (x, "From this season.")), 1)
plant("a cause", b.C3_few_matches_called_weak, edit_past(lambda x, e: (x + " That is why they won.", e)), 1)
plant("a player from another club", b.C4_named_players_are_in_the_eleven, put("do", lambda p, t, o: "Get the ball to V. Lindelöf." if "Aston" not in p["id"] else None), 1)
plant("an invented player", b.C4_named_players_are_in_the_eleven, put("do", "Get the ball to K. Zorblatt."), 1)
def bench(p, t, o):
    c = b.World(D, LINE).lineups[p["id"]][t["name"]]["contests"]
    return f"Get the ball to {c[0]['other']} early." if c else None
plant("a substitute as if he started", b.C4_named_players_are_in_the_eleven, put("do", bench), 1)
plant("one team without any name", b.C4_named_players_are_in_the_eleven, put("do", "Stay calm."), 1)
one = lambda pos: lambda p, t: next(x["name"] for x in starters(p, t) if x["position"] == pos)
plant("the striker as a full-back", b.C4_position_matches_the_sentence, put("do", lambda p, t, o: f"Let the full-back {one('F')(p, t)} go forward."), 1)
plant("a midfielder 'at centre-back'", b.C4_position_matches_the_sentence, put("do", lambda p, t, o: f"Keep {one('M')(p, t)} at centre-back."), 1)
plant("left and right mixed up", b.C4_position_matches_the_sentence, put("do", lambda p, t, o: f"Overlap with right-back {starters(p, t)[1]['name']}."), 1)
plant("jobs without names", b.C4_position_jobs_have_names, put("do", "Push the full-backs up."), 60)
def doubtful(p, t, o):
    x = next((x for x in starters(p, t) if x.get("doubt")), None); return x and f"Play through {x['name']}."
plant("a doubt not mentioned", b.C4_doubts_named, put("do", doubtful), 1)
plant("a claim on speed", b.C4_no_claims_about_a_player, put("do", lambda p, t, o: f"{one('F')(p, t)} is very quick, so play it long."), 1)
plant("a claim on goals", b.C4_no_claims_about_a_player, put("because", lambda p, t, o: f"{one('F')(p, t)} scored twice."), 1)
plant("the same sentence in 6 plans", b.C6_sentences_do_not_repeat, put("do", "Keep the ball and wait for the gap."), 6)
plant("the same advice with names swapped in 9", b.C6_sentences_do_not_repeat, put("do", lambda p, t, o: f"Make {o['name']} run a lot today."), 9)
plant("20% longer", b.C7_not_longer, lambda p, t, o: I(t, 1).update(evidence="word " * int(b.words(OLD[p['id'], t['name']]) * 1.3 - b.words(t))) or True)
first = {}
def same(p, t, o):
    if t["name"] not in first: first[t["name"]] = ([i["do"] for i in t["tactics"]["instructions"]], t["plan"], t["tactics"]["approach"]["name"]); return False
    ds, pl, nm = first[t["name"]]; t["plan"] = pl; t["tactics"]["approach"]["name"] = nm
    for i, x in zip(t["tactics"]["instructions"], ds): i["do"] = x
    return True
plant("one plan for all opponents", b.C6_different_opponents_different_advice, same)

# The checks that run the command: replaced by the made-up writer, honest and then broken.
def command(f, title, writer, want):
    global ok
    keep = b.generate; b.generate = writer
    try: e = fails(f, None)
    finally: b.generate = keep
    right = bool(e) == want; ok &= right; print(f"{'caught' if want and right else 'passes' if right else 'WRONG'} {f.__name__}: {title}{' -> ' + e[:150] if e else ''}")
honest = lambda folder=CSV, predictions=None, lineups=None: good(lineups or LINE)
command(b.R4_no_lineup_no_names, "honest", honest, False)
command(b.R4_no_lineup_no_names, "old names kept", lambda **k: copy.deepcopy(D), True)
command(b.R4_names_follow_the_lineup, "honest", honest, False)
command(b.R4_names_follow_the_lineup, "old names kept", lambda **k: copy.deepcopy(D), True)
real = b.generate
command(b.R6_one_team_against_everyone, "the real command as it is", real, False)
def constant(**k):
    d = real(**k); x = d["plans"][0]["teams"][0]
    for p in d["plans"]: p["teams"][0] = x
    return d
command(b.R6_one_team_against_everyone, "one plan for all", constant, True)
print("PROVED" if ok else "NOT PROVED"); sys.exit(not ok)
