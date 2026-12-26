"""Task B on made-up inputs: B3's match situations and B7's broken sources."""
import re
from collections import defaultdict
from kit import *
import stats

DAY = "2026-12-26"
# name: goals, half-time goals, xG, shots, on target, reds, each (for, against)
S = {
    "red card": ((0, 2), (0, 0), (0.9, 1.4), (9, 13), (3, 5), (1, 0)),
    "lost lead": ((1, 2), (1, 0), (1.3, 1.4), (12, 13), (4, 5), (0, 0)),
    "few chances": ((0, 1), (0, 0), (0.2, 0.9), (3, 9), (1, 3), (0, 0)),
    "wasted chances": ((0, 1), (0, 0), (2.9, 0.6), (22, 6), (9, 2), (0, 0)),
    "too many allowed": ((1, 4), (0, 2), (1.2, 3.8), (11, 24), (4, 11), (0, 0)),
    "punished finishing": ((0, 3), (0, 1), (1.1, 0.7), (11, 6), (3, 4), (0, 0)),
    "narrow loss": ((1, 2), (0, 1), (1.3, 1.7), (12, 14), (4, 5), (0, 0)),
    "big win": ((3, 0), (1, 0), (2.6, 0.5), (18, 6), (8, 2), (0, 0)),
    "big win, many chances": ((3, 0), (1, 0), (4.9, 0.4), (30, 5), (13, 1), (0, 0)),
    "lucky win": ((1, 0), (0, 0), (0.3, 2.6), (4, 21), (1, 8), (0, 0)),
    "deserved win": ((2, 1), (1, 0), (2.0, 1.0), (15, 9), (6, 3), (0, 0)),
    "wasteful draw": ((0, 0), (0, 0), (2.8, 0.4), (21, 4), (8, 1), (0, 0)),
    "win against ten": ((2, 0), (0, 0), (1.4, 0.9), (13, 9), (5, 3), (0, 1)),
    "loss against ten": ((0, 2), (0, 0), (0.9, 1.4), (9, 13), (3, 5), (0, 1)),
}


def situations():
    """Rewrites every E0 match as one situation, seen by the home team, then the away team, in turn."""
    names, placed = list(S), {}
    def change(rows):
        for i, r in enumerate(rows):
            name, home = names[(i // 2) % len(names)], i % 2 == 0
            placed[stats.day(r["Date"]), r["HomeTeam"] if home else r["AwayTeam"]] = name
            for (h, a), pair in zip((("FTHG", "FTAG"), ("HTHG", "HTAG"), ("HxG", "AxG"), ("HS", "AS"), ("HST", "AST"), ("HR", "AR")), S[name]):
                r[h], r[a] = pair if home else pair[::-1]
            r["FTR"] = "H" if r["FTHG"] > r["FTAG"] else "A" if r["FTHG"] < r["FTAG"] else "D"
    with Csvs() as c:
        c.edit("2627_E0.csv", change)
        doc = good_run(c.path)
    seen = defaultdict(list)  # situation -> [(venue, verdict, why)]
    for p in doc["plans"]:
        for t in p["teams"]:
            for m in t["last_matches"]:
                if (m["date"], t["name"]) in placed and t["name"] in E0: seen[placed[m["date"], t["name"]]].append((m["venue"], m["verdict"], m["why"]))
    return seen


E0 = stats.by_team(stats.read(CSV / "2627_E0.csv"))
try: SEEN, WHY = situations(), ""
except AssertionError as e: SEEN, WHY = None, str(e)


def verdicts(name):
    assert SEEN is not None, WHY
    assert SEEN[name], f"situation '{name}' never shown (check problem)"
    return {v.lower() for _, v, _ in SEEN[name]}


def texts(name): verdicts(name); return {f"{v}: {w}" for _, v, w in SEEN[name]}


@check
def B3_told_apart():
    "each kind of defeat and win has its own verdict"
    losses = ["red card", "lost lead", "few chances", "wasted chances", "too many allowed", "punished finishing", "narrow loss"]
    pairs = [(a, b) for i, a in enumerate(losses) for b in losses[i + 1:]] + [("lucky win", x) for x in ["big win", "deserved win", *losses]] + [("wasteful draw", "lucky win"), ("red card", "loss against ten")]
    some(f"{a} = {b}: {verdicts(a) & verdicts(b)}" for a, b in pairs if verdicts(a) & verdicts(b))


@check
def B3_same_at_home_and_away():
    "a situation gets the same verdict at home and away"
    for s in S: verdicts(s)
    some(f"{s}: {sorted(verdicts(s))}" for s in S if {v for h, v, _ in SEEN[s] if h == "H"} != {v for h, v, _ in SEEN[s] if h == "A"})


@check
def B3_big_wins():
    "a 3-0 win is never called wasteful, unlucky or lucky, however many chances it had"
    some(x for s in ("big win", "big win, many chances") for x in texts(s) if re.search(r"wast|luck|missed|should have scored|few chances|poor finish|profligate", x, re.I))


@check
def B3_verdicts_say_it():
    "the words fit the situation"
    want = {"red card": r"red|sent off|ten men|10 men|man down", "loss against ten": r"red|sent off|ten men|10 men|man down", "win against ten": r"red|sent off|ten men|10 men|man down",
            "lost lead": r"lead|ahead|half.?time", "few chances": r"few|little|barely|quiet|hardly|only|created", "wasted chances": r"wast|miss|finish|not taken|unluck|should", "lucky win": r"luck|fortun|got away|against the|despite|outplayed|second best|rode"}
    some(f"{s}: {x}" for s, rx in want.items() for x in texts(s) if not re.search(rx, x, re.I))


def ids(doc, code): return {p["id"] for p in doc["plans"] if p["league"] == code}


@check
def B7_missing_columns():
    "without xG, corners, cards or half-time columns the league still gets plans, blanks as null"
    for gone in (("HxG", "AxG"), ("HTHG", "HTAG", "HC", "AC", "HR", "AR", "HF", "AF"), ("HST", "AST", "HS", "AS")):
        with Csvs() as c:
            c.edit("2627_E0.csv", lambda rows: [{k: v for k, v in r.items() if k not in gone} for r in rows])
            d = good_run(c.path)
        assert len(ids(d, "E0")) == N["E0"], f"without {gone}: {len(ids(d, 'E0'))} of all plans; {d['left_out'][:2]}"
        for col, key in (("HxG", "xg_for"), ("HTHG", "half_for"), ("HS", "shots_for")):
            if col in gone: some([m for p in d["plans"] if p["league"] == "E0" for t in p["teams"] for m in t["last_matches"] if m[key] is not None], key + " not null")
        some([q["evidence"] for p, _, q in points(d) if p["league"] == "E0" and "HxG" in gone and re.search(r"xG|expected goals", q["evidence"])], "xG claimed without xG")


@check
def B7_blank_cells():
    "blank cells and trailing empty rows: exit 0, nulls not zeros, all plans kept"
    stat_columns = [c for pair in list(stats.COLS.values())[1:] for c in pair]
    def blank(rows):
        for i, r in enumerate(rows):
            for j, c in enumerate(stat_columns):
                if (i * 7 + j * 3) % 11 == 0: r[c] = ""
        rows += [{k: "" for k in rows[0]}] * 3
    with Csvs() as c:
        c.edit("2627_E0.csv", blank); d = good_run(c.path); src = stats.by_team(stats.read(c.path / "2627_E0.csv"))
    assert len(ids(d, "E0")) == N["E0"], f"{len(ids(d, 'E0'))} of all plans; {d['left_out'][:2]}"
    bad = []
    for p in d["plans"]:
        for t in p["teams"]:
            for m in t["last_matches"] if t["name"] in src else []:
                s = next(x for x in src[t["name"]] if x["date"] == m["date"])
                bad += [f"{t['name']} {m['date']} {k}: {m[k]} want {s[v]}" for k, v in (("xg_for", "xg_for"), ("half_against", "half_goals_against"), ("shots_for", "shots_for")) if (m[k] is None) != (s[v] is None)]
    some(bad)


@check
def B7_new_teams():
    "a team with 4 matches or none is left out with a reason; one with 5 gets a plan"
    count = lambda n: lambda rows: [r for r in rows if "Leeds" not in (r["HomeTeam"], r["AwayTeam"]) or stats.day(r["Date"]) in {m["date"] for m in E0["Leeds"][:n]}]
    pred = with_fixtures({"E0": [(DAY, "Leeds", "Arsenal"), (DAY, "Newtown", "Chelsea"), (DAY, "Fulham", "Everton")]})
    for n in (4, 5):
        with Csvs() as c:
            c.edit("2627_E0.csv", count(n)); d = good_run(c.path, pred)
        want = {"E0_Fulham_Everton"} | ({"E0_Leeds_Arsenal"} if n == 5 else set())
        assert ids(d, "E0") == want, f"with {n} matches: plans {ids(d, 'E0')}, want {want}"
        assert {x["id"] for x in d["left_out"] if x["reason"]} >= {"E0_Newtown_Chelsea"} | {"E0_Leeds_Arsenal"} - want, f"left_out {d['left_out']}"


@check
def B7_one_league_fails():
    "La Liga's file missing or replaced by a web page: its fixtures are left out, the rest written, exit 0"
    for broken in (None, b"<html><body>Sorry, <b>down</b>, back soon</body></html>\n"):
        with Csvs() as c:
            f = c.path / "2627_SP1.csv"; f.unlink()
            if broken: f.write_bytes(broken)
            d = good_run(c.path)
        out = {x["id"] for x in d["left_out"] if x["reason"]}
        assert len(ids(d, "E0")) == N["E0"] and not ids(d, "SP1"), f"E0 {len(ids(d, 'E0'))}, SP1 {len(ids(d, 'SP1'))}"
        assert sum(i.startswith("SP1_") for i in out) == N["SP1"], f"{len(out)} left out"


@check
def B7_old_seasons_and_no_fixtures():
    "past seasons unavailable, or no fixtures this fortnight: exit 0"
    with Csvs() as c:
        for f in c.path.glob("2[2-5]*.csv"): f.unlink()
        assert len(ids(good_run(c.path), "E0")) == N["E0"], "plans need past seasons"
    d = good_run(CSV, with_fixtures({})); assert d["plans"] == [], d["plans"][:1]


@check
def B7_total_failure_keeps_the_old_file():
    "no source at all, or unreadable predictions: exit 1, one-line error, old file and folder untouched"
    for what in ("sources", "json", "missing key"):
        with Csvs() as c, tempfile.TemporaryDirectory() as t:
            old = Path(t) / "gameplans.json"; old.write_text("old")
            if what == "sources":
                for f in c.path.glob("*.csv"): f.unlink()
            code, _, err = plan_run(c.path, europe=what != "sources", predictions={"sources": None, "json": "{ broken", "missing key": "{}"}[what], out=old)
            assert "No module named" not in err, err.strip().splitlines()[-1]
            assert code == 1, f"{what}: exit {code}"
            assert old.read_text() == "old" and [f.name for f in Path(t).iterdir()] == ["gameplans.json"], f"{what}: old file changed, or leftovers"
            assert "Traceback" not in err and err.strip(), f"{what}: no clean message"


@check
def E5_without_the_football_data_key():
    "no key or no answer from football-data.org: only the 7 matches that need it are left out, with a reason"
    code, d, err = plan_run(europe=False)
    assert code == 0 and len(d["plans"]) == sum(N.values()) - 7 and len(d["left_out"]) == 7 and all("Champions League" in x["reason"] or "statistics" in x["reason"] for x in d["left_out"]), (code, len(d["plans"]), d["left_out"][:2])


run_all()
