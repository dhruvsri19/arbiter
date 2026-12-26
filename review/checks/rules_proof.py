"""Plants wrong facts in the real plans; E2_because_is_true and the C3 rule checks must catch each. Not part of run.sh."""
import copy, re, sys
sys.argv = ["rules_proof"]
import kit; kit.run_all = lambda *a: None
import plan_checks as pc, balance_checks as b
GOOD = pc.DOC; bad = 0
def hit(f, *a):
    try: f(*a); return None
    except AssertionError as e: return str(e)
def e2(name, rx, to):
    global bad
    d = copy.deepcopy(GOOD); n = 0
    for p in d["plans"]:
        for t in p["teams"]:
            for i in t["tactics"]["instructions"]:
                if n: break
                new = re.sub(rx, to, i["because"], count=1)
                if new != i["because"]: i["because"] = new; n = 1
    pc.DOC = d; e = hit(pc.E2_because_is_true); pc.DOC = GOOD; ok = n and e; bad += not ok; print("caught" if ok else "MISSED", "E2", name)
assert not hit(pc.E2_because_is_true)
e2("'meet' value", r"meet the (\d)\.(\d)", r"meet the 9.\2"); e2("'usually' rank", r"usually (create|score) ([\d.]+), [\w ]+ (best|worst)", r"usually \1 \2, the best xx")
e2("'For' rank", r"^(For .*? are )(the best|the worst|\w+ best|\w+ worst|mid-table)", r"\g<1>sixth worst"); e2("average match", r"^(An average match brings .*?)\d\.\d", r"\g<1>9.9")
e2("ahead times", r"were ahead at the break \d+ times", "were ahead at the break 9 times"); e2("held on", r"held on in \d+", "held on in 9"); e2("trailed", r"took something from \d+", "took something from 9")
e2("went in losing", r"went in losing in \d+", "went in losing in 9"); e2("forecast total", r"has [\d.]+ goals in this match", "has 9.9 goals in this match"); e2("way back", r"way back is likely enough", "way back is possible")
e2("best measure on another number", r"(concede|allow) ([\d.]+ [\w -]+? a match), mid-table", r"\1 \2, an average 9th of 20 but their best measure"); e2("teams swapped", r"^(.+?) create ([\d.]+ xG a match), (.+?), and (.+?) allow", r"\4 create \2, \3, and \1 allow"); e2("unknown fact", r"\.$", ", and the crowd helps.")
e2("'average' value", r"(average )\d\.\d( goals before half-time)", r"\g<1>9.9\2"); e2("'average' second rank", r"^(.+ average .+\), .+? \d\.\d \().*\)\.$", r"\1the best)."); e2("doubted goals", r"gives them only \d\.\d", "gives them only 0.1")
L, P = b.frozen_lineups(), b.FROZEN(); W = lambda d: b.World(d, L, P)
def rule(name, f, rx, to, field="text", only=None):
    global bad
    d = copy.deepcopy(GOOD); n = 0
    for p in d["plans"]:
        for t in p["teams"]:
            for q in t["plan"]:
                if n or only and only not in q["text"]: continue
                new = re.sub(rx, to, q[field], count=1)
                if new != q[field]: q[field] = new; n = 1
    e = hit(f, W(d)); ok = n and e; bad += not ok; print("caught" if ok else "MISSED", f.__name__, name)
R, S = b.C3_results_follow_the_documented_rule, b.C3_what_stood_out_was_better_than_normal
for f in (R, S, b.C3_told_to_those_the_rule_names, b.C2_own_points_name_the_right_measure): assert not hit(f, W(GOOD)), (f.__name__, hit(f, W(GOOD))[:200])
rule("one more match met", R, r"(\d+) of (\d+) matches", r"\1 of 9 matches", only="rated clearly above"); rule("score", R, r"^\d-\d", "4-4", "evidence", "rated clearly above"); rule("rank today", R, r"Now: (.+?) \d+", r"Now: \1 19", "evidence")
rule("weak evidence left out", R, r" \(one match, so weak evidence\)", "", only="rated clearly above"); rule("usual number", S, r"usual \([\d.]+\)", "usual (0.3)"); rule("K of N wins", S, r"in all (\d) wins", "in 2 of the 9 wins"); rule("more for less", S, r"allowed less xG", "allowed more xG")
rule("another number", S, r"took more shots", "won more corners"); rule("outplayed", S, r"outplayed that day, [\d.]+", "outplayed that day, 9.9")
rule("silent", b.C3_told_to_those_the_rule_names, r"rated clearly above", "rated x"); rule("average called a strength", b.C2_own_points_name_the_right_measure, r"^our best measure$", "our strength", "basis"); rule("rank of the best measure", b.C2_own_points_name_the_right_measure, r"\(\d+\w\w of", "(2nd of", "evidence", "nothing of theirs ranks higher")
def use(name, change):
    global bad
    d = copy.deepcopy(GOOD); n = 0
    for p in d["plans"]:
        for t in p["teams"]:
            q = t["plan"][0]
            if n or q["basis"] != "our strength": continue
            for i in t["tactics"]["instructions"]:
                if q["measures"][0] in i["measures"]: change(i, q["measures"][0]); n = 1
    e = hit(b.C2_the_instructions_use_the_strength, W(d)); ok = n and e; bad += not ok; print("caught" if ok else "MISSED", "C2_the_instructions_use_the_strength", name)
use("measure dropped", lambda i, k: i["measures"].remove(k)); use("number not told", lambda i, k: i.update(because="The forecast gives nobody an edge."))
# a rule that peeks: ranks of today for all past matches
d = copy.deepcopy(GOOD); w = W(d); real = b.rules.table; b.rules.table = lambda w, lg, day: real(w, lg, "2026-12-23"); e = hit(R, w); b.rules.table = real; bad += not e; print("caught" if e else "MISSED", R.__name__, "ranks of today used for past matches")
print("PROVED" if not bad else f"{bad} MISSED"); sys.exit(bool(bad))
