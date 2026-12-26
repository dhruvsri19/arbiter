"""Task C, recomputed from the raw saved answers (data/api_cache, read-only copy). No request is ever made."""
import html, json, re, statistics, subprocess, sys, tempfile, unicodedata
from collections import Counter, defaultdict
from kit import *

CACHE = HERE / "data" / "api_cache"; H = CACHE / "highlightly"
NAMES = {"Hull City": "Hull", "Manchester City": "Man City", "Manchester United": "Man United", "Newcastle United": "Newcastle", "Nottingham Forest": "Nott'm Forest", "Athletic Club": "Ath Bilbao", "Athletic Bilbao": "Ath Bilbao",
         "Atletico Madrid": "Ath Madrid", "Celta de Vigo": "Celta", "Celta Vigo": "Celta", "Sevilla FC": "Sevilla", "Deportivo Alaves": "Alaves", "Deportivo La Coruna": "La Coruna", "Espanyol": "Espanol", "Racing Santander": "Santander", "Rayo Vallecano": "Vallecano",
         "Real Betis": "Betis", "Real Sociedad": "Sociedad"}
# TheSportsDB's names -> ours, typed here rather than imported
SPORTSDB = {"Bodø/Glimt": "Bodo/Glimt", "AEK Athens": "AEK", "Atlético Madrid": "Ath Madrid", "Borussia Dortmund": "Dortmund", "Fenerbahçe": "Fenerbahce", "Inter Milan": "Inter", "Manchester City": "Man City", "Manchester United": "Man United",
            "Paris Saint-Germain": "Paris SG", "Real Betis": "Betis", "Sabah Baku": "Sabah FK", "Shakhtar Donetsk": "FK Shakhtar Donetsk", "Slavia Prague": "SK Slavia Praha", "Slovan Bratislava": "ŠK Slovan Bratislava", "Sporting CP": "Sp Lisbon",
            "Brighton and Hove Albion": "Brighton", "Coventry City": "Coventry", "Hull City": "Hull", "Ipswich Town": "Ipswich", "Leeds United": "Leeds", "Newcastle United": "Newcastle", "Nottingham Forest": "Nott'm Forest", "Tottenham Hotspur": "Tottenham",
            "Athletic Bilbao": "Ath Bilbao", "Celta Vigo": "Celta", "Deportivo Alavés": "Alaves", "Deportivo de A Coruña": "La Coruna", "Espanyol": "Espanol", "Málaga": "Malaga", "Racing de Santander": "Santander", "Rayo Vallecano": "Vallecano", "Real Sociedad": "Sociedad"}
plain = lambda t: "".join(c for c in unicodedata.normalize("NFKD", t.translate(str.maketrans("øđðłı", "oddli"))) if not unicodedata.combining(c))
tokens = lambda n: re.findall(r"[a-z0-9]+", plain(n.lower().translate(str.maketrans("øđðłı", "oddli")).replace("ß", "ss").replace("æ", "ae").replace("œ", "oe")).replace("'", "").replace("’", ""))
PRED = json.loads(PREDICTIONS.read_text()); FIX = {fixture_id(l["code"], f): (l["code"], f) for l in PRED["leagues"] for f in l["fixtures"]}
clean = lambda s: " ".join(html.unescape(s).split())


def short_form(a, b):
    a, b = tokens(a), tokens(b)
    return a == b or (len(a) > 1 and len(b) > 1 and a[-1] == b[-1] and a[0][0] == b[0][0] and 1 in (len(a[0]), len(b[0])))


def read_games(matches, folder, side_of, events_of):
    """{team: [game, oldest first]}. matches: [(id, day, home, away, home goals, away goals)], finished ones, oldest first."""
    out, raw = defaultdict(list), {}
    for number, *_ in matches:
        f = folder / "lineups" / f"{number}.json"; a = json.loads(f.read_text()) if f.exists() else None
        if a: raw[number] = [side_of(a, 0), side_of(a, 1)]
    names, squads = defaultdict(dict), defaultdict(list)  # one player under two numbers, or under none
    for number, _, home, away, *_ in matches:
        for team, side in zip((home, away), raw.get(number, [])):
            for r in [r for l in side["lines"] for r in l] + side["bench"]:
                r[0] = r[0] or f"none {r[1]}"; names[team][r[0]] = r[1]
            squads[team].append({r[0] for l in side["lines"] for r in l} | {r[0] for r in side["bench"]})
    same = {}
    for team, known in names.items():
        for a in known:
            twins = [b for b in known if b != a and short_form(known[a], known[b])]
            if len(twins) == 1 and not any({a, twins[0]} <= q for q in squads[team]): same[a] = max(a, twins[0], key=str); same[twins[0]] = same[a]
    fix = lambda x: same.get(x, x)
    for number, day, home, away, hg, ag in matches:
        ev = events_of(folder / "events" / f"{number}.json")
        for k, (me, them, us, th) in enumerate(((home, away, hg, ag), (away, home, ag, hg))):
            g = {"date": day, "opponent": them, "id": number, "lines": None}
            if number in raw:
                side = raw[number][k]; mine = [{**e, "who": fix(e["who"]), "on": fix(e["on"])} for e in ev or [] if e["team"] == side["team"]]
                g |= {"shape": side["shape"] if "shape" in side else "-".join(str(len(l)) for l in side["lines"][1:]), "lines": [[fix(r[0]) for r in l] for l in side["lines"]], "names": {fix(r[0]): r[1] for l in side["lines"] + [side["bench"]] for r in l}, "points": 3 if us > th else int(us == th), "events": ev is not None,
                      "red": {e["who"] for e in mine if e["kind"] == "red"}, "on": {e["on"] for e in mine if e["kind"] == "sub"}, "ev": mine}
            out[me].append(g)
    return out


def highlightly_side(a, k):
    side = a[("homeTeam", "awayTeam")[k]]; return {"team": side["id"], "lines": [[[p["id"], clean(p["name"])] for p in l] for l in side["initialLineup"]], "bench": [[p["id"], clean(p["name"])] for p in side["substitutes"]]}


def highlightly_events(f):
    kind = {"Red Card": "red", "Substitution": "sub", "Goal": "goal", "Penalty": "goal"}
    return [{"team": e["team"]["id"], "kind": kind.get(e["type"], ""), "who": e["playerId"], "on": e["assistingPlayerId"]} for e in json.loads(f.read_text())] or None if f.exists() else None


def api_side(a, k):
    side, lines = a[k], defaultdict(list)
    if any(not r["player"]["grid"] for r in side["startXI"]):  # no places given: the published formation is all there is
        return {"team": side["team"]["id"], "shape": side["formation"], "lines": [[[r["player"]["id"], r["player"]["name"]] for r in side["startXI"]]], "bench": [[r["player"]["id"], r["player"]["name"]] for r in side["substitutes"]]}
    for r in side["startXI"]: line, slot = map(int, r["player"]["grid"].split(":")); lines[line].append((slot, [r["player"]["id"], r["player"]["name"]]))
    return {"team": side["team"]["id"], "lines": [[p for _, p in sorted(lines[n], key=lambda x: x[0])] for n in sorted(lines)], "bench": [[r["player"]["id"], r["player"]["name"]] for r in side["substitutes"]]}


def api_events(f):
    def kind(e): return "sub" if e["type"] == "subst" else "red" if e["type"] == "Card" and e["detail"] in ("Red Card", "Second Yellow card") else "goal" if e["type"] == "Goal" and e["detail"] not in ("Own Goal", "Missed Penalty") else ""
    return [{"team": e["team"]["id"], "kind": kind(e), "who": e["player"]["id"], "on": e["assist"]["id"]} for e in json.loads(f.read_text())] or None if f.exists() else None


def schedule():
    """Every match of the three competitions, from the saved rounds, oldest first."""
    out = []
    for comp, folder in (("E0", CACHE / "schedule/E0"), ("SP1", CACHE / "schedule/SP1"), ("CL", CACHE / "champions_league")):
        for f in folder.glob("round_*.json"):
            for e in json.loads(f.read_text())["events"] or []:
                if comp == "CL" and e["dateEvent"] < "2026-09-01" or not e["idAPIfootball"]: continue
                out.append({"id": int(e["idAPIfootball"]), "comp": comp, "day": e["strTimestamp"][:10], "at": e["strTimestamp"], "done": e["strStatus"] in ("FT", "AET", "PEN"), "home": SPORTSDB.get(e["strHomeTeam"], e["strHomeTeam"]), "away": SPORTSDB.get(e["strAwayTeam"], e["strAwayTeam"]),
                            "goals": (e["intHomeScore"], e["intAwayScore"])})
    return sorted(out, key=lambda m: m["at"])


def all_games():
    games, name = {}, lambda t: NAMES.get(plain(t["name"]), plain(t["name"]))
    cl = [(m["id"], m["day"], m["home"], m["away"], int(m["goals"][0]), int(m["goals"][1])) for m in schedule() if m["comp"] == "CL" and m["done"]]
    games.update({k: (v, "Champions League") for k, v in read_games(cl, CACHE / "champions_league", api_side, api_events).items()})
    for lg, title in (("E0", "Premier League"), ("SP1", "La Liga")):
        ms = {m["id"]: m for f in H.glob(f"season_{lg}_*.json") for m in json.loads(f.read_text())["data"] if m["state"]["description"] == "Finished"}
        rows = [(m["id"], m["date"][:10], name(m["homeTeam"]), name(m["awayTeam"]), *map(int, m["state"]["score"]["current"].split(" - "))) for m in sorted(ms.values(), key=lambda m: m["date"])]
        games.update({k: (v, title) for k, v in read_games(rows, H, highlightly_side, highlightly_events).items()})
    return games


SOURCE = all_games(); GAMES = {k: v[0] for k, v in SOURCE.items()}; HOME_COMP = {k: v[1] for k, v in SOURCE.items()}


try:
    code, DOC, err = plan_run(module="footy.lineups", extra=("--cache", str(CACHE))); assert code == 0, err[-300:]
except AssertionError as e: DOC, err = None, str(e)


def entries(d=None):
    assert (d or DOC) is not None, err
    return [(l, t) for l in (d or DOC)["lineups"] for t in l["teams"] if t]


def past(t, day): return [g for g in GAMES[t["name"]] if g["date"] < day and g["lines"]][-10:]
starters = lambda g: {p for l in g["lines"] for p in l}
def ids_of(gs): return {n: p for g in gs for p, n in g["names"].items()}


@check
def C1_shape():
    "every field of the output format is there; the file is in site order [home, away]; missing teams are in left_out with a reason"
    bad = []; seen = set()
    for l in DOC["lineups"]:
        c, f = FIX[l["id"]]; assert l["league"] == c and len(l["teams"]) == 2
        for side, t in zip(("home", "away"), l["teams"]):
            if t is None: continue
            seen.add((l["id"], t["name"]))
            if (t["name"], t["side"]) != (f[side], side): bad.append(f"{l['id']}: {t['name']} is {t['side']}")
            gone = set("name side formation players matches contests absent advice news news_as_of confidence confidence_reason source".split()) - set(t)
            if gone or t["confidence"] not in ("good", "fair", "low") or len(t["advice"]) > 3 or len(t["contests"]) > 3: bad.append(f"{l['id']} {t['name']}: {gone}, {t['confidence']}")
    left = {(x["id"], x["team"]) for x in DOC["left_out"] if x["reason"]}
    want = {(i, f[s]) for i, (_, f) in FIX.items() for s in ("home", "away")}
    some(bad); some(want - seen - left, "neither shown nor left out"); some(seen & left, "both")


@check
def C2_elevens():
    "exactly 11 different players, one goalkeeper, formation equals the outfield lines, places in order, nobody who was never in a squad"
    bad = []
    for l, t in entries():
        w = f"{l['id']} {t['name']}"; ps = t["players"]; lines = Counter(p["line"] for p in ps)
        if len(ps) != 11 or len({p["name"] for p in ps}) != 11: bad.append(w + " not 11 different names")
        if [p["position"] for p in ps].count("G") != 1 or [p for p in ps if p["line"] == 1][0]["position"] != "G" or lines[1] != 1: bad.append(w + " goalkeeper")
        if "-".join(str(lines[k]) for k in sorted(lines) if k > 1) != t["formation"]: bad.append(f"{w} {t['formation']} {dict(lines)}")
        if any(sorted(p["slot"] for p in ps if p["line"] == k) != list(range(1, n + 1)) for k, n in lines.items()): bad.append(w + " slots")
        last = max(lines)
        if any(p["position"] != ("G" if p["line"] == 1 else "D" if p["line"] == 2 else "F" if p["line"] == last else "M") for p in ps): bad.append(w + " positions")
        known = ids_of(past(t, FIX[l["id"]][1]["date"])); ghosts = {p["name"] for p in ps} - set(known)
        if ghosts: bad.append(f"{w} never listed: {ghosts}")
        if len(past(t, FIX[l["id"]][1]["date"])) < 3 and t["confidence"] != "low": bad.append(w + " should be low confidence")
    some(bad)


@check
def C_counts():
    "starts, matches used, dates, opponents, drawn formation and changes from the match before equal the raw lineups"
    bad = []
    for l, t in entries():
        day = FIX[l["id"]][1]["date"]; gs = past(t, day); w = f"{l['id']} {t['name']}"; ids = ids_of(gs)
        count = Counter(p for g in gs for p in starters(g)); everything = GAMES[t["name"]]
        for p in t["players"]:
            if p["of"] != len(gs) or p["starts"] not in {count[k] for g in gs for k, v in g["names"].items() if v == g["names"].get(ids[p["name"]], p["name"]) or k == ids[p["name"]]}: bad.append(f"{w} {p['name']} {p['starts']} of {p['of']}, want {count[ids[p['name']]]} of {len(gs)}")
        want = []
        for g in gs[::-1]:
            i = everything.index(g); prev = everything[i - 1] if i else None
            want.append((g["date"], g["opponent"], g["shape"], 11 - len(starters(g) & starters(prev)) if prev and prev["lines"] else None))
        got = [(m["date"], m["opponent"], m["formation"], m["changes"]) for m in t["matches"]]
        if {m["competition"] for m in t["matches"]} != {HOME_COMP[t["name"]]} or t["source"] != ("API-Football" if HOME_COMP[t["name"]] == "Champions League" else "Highlightly"): bad.append(f"{w}: {t['source']}")
        if got != want: bad.append(f"{w}: {got[:2]} want {want[:2]}")
        for c in t["contests"]:
            pick = {p["name"]: p for p in t["players"]}
            if c["pick"] not in pick or c["other"] in pick or (c["pick_starts"], c["other_starts"]) != (count[ids[c["pick"]]], count[ids[c["other"]]]) or pick[c["pick"]]["position"] != c["position"]: bad.append(f"{w} contest {c}")
    some(bad)


say = lambda d: (lambda x: f"{x.day} {x:%B}")(__import__("datetime").date.fromisoformat(d))
CODE = {"Premier League": "E0", "La Liga": "SP1", "Champions League": "CL"}


@check
def C_absent():
    "absences: sent off in the last match, listed as injured, or in neither of the last two squads; nobody absent is picked; a red card in the last match rules the player out of the next one there"
    bad, first = [], set()
    for l, t in sorted(entries(), key=lambda x: FIX[x[0]["id"]][1]["date"]):
        code, f = FIX[l["id"]]; gs = past(t, f["date"]); w = f"{l['id']} {t['name']}"; ids = ids_of(gs); squads = [set(g["names"]) for g in gs]; own = CODE[HOME_COMP[t["name"]]] == code
        names, picked = {x["name"] for x in t["absent"]}, {p["name"] for p in t["players"]}
        if names & picked: bad.append(w + " picks an absent player")
        for a in t["absent"]:
            p = ids[a["name"]]
            if "sent off" in a["reason"]:
                if p not in gs[-1]["red"] or gs[-1]["opponent"] not in a["reason"] or say(gs[-1]["date"]) not in a["reason"] or not own or t["name"] in first: bad.append(f"{w}: {a}")
            elif "listed as" in a["reason"]:
                if not any(q["day"] <= f["date"] and say(q["day"]) in a["reason"] and same_player(r["name"], a["name"]) for q in team_lists(t["name"]) for r in q["rows"]): bad.append(f"{w}: {a}")
            elif p in squads[-1] | (squads[-2] if len(squads) > 1 else set()) or say(max(g["date"] for g in gs if p in g["names"])) not in a["reason"]: bad.append(f"{w}: {a}")
        if own and t["name"] not in first and gs[-1] is [g for g in GAMES[t["name"]] if g["date"] < f["date"]][-1]:
            gone = {gs[-1]["names"][p] for p in gs[-1]["red"] if p in gs[-1]["names"]}
            if gone & picked: bad.append(f"{w}: picks {gone & picked}, sent off last time")
        if own: first.add(t["name"])
    some(bad)


@check
def C6_advice():
    "advice numbers recompute; under 5 matches says weak evidence; nothing below the stated minimum"
    bad = []
    for l, t in entries():
        day = FIX[l["id"]][1]["date"]; gs = past(t, day); ids = ids_of(gs); w = f"{l['id']} {t['name']}"; shape = lambda g: g["shape"]
        for a in t["advice"]:
            e = a["evidence"]; ok = True
            if a["sample"] < 5 and "weak evidence" not in e: ok = False
            if m := re.match(r"Give (.+) a longer look", a["title"]):
                p = ids[m[1]]; came = sum(p in g["on"] for g in gs)
                inv = [sum(x["kind"] == "goal" and p in (x["who"], x["on"]) for x in g["ev"]) if p in g["on"] else 0 for g in gs]
                ok &= e.startswith(f"{sum(inv)} goals and assists in {came} appearance") and sum(x > 0 for x in inv) >= 2 and m[1] not in {q["name"] for q in t["players"]}
            elif "points a match in" in e and "against" in e:
                pts = defaultdict(list); [pts[shape(g)].append(g["points"]) for g in gs]; best = a["title"].split()[-1]
                m = re.match(r"([\d.]+) points a match in (\d+) matches against ([\d.]+) in (\d+)", e)
                ok &= shows(float(m[1]), 1, statistics.mean(pts[best])) and int(m[2]) == len(pts[best]) and int(m[2]) >= 3 and int(m[4]) >= 3 and float(m[1]) - float(m[3]) >= .9
            elif a["title"].startswith("Cover for "):
                m = re.match(r"Starts in the last (\d+) match(?:es)?: (.+?)\.(?: Only .+)?$", e); listed = re.findall(r"(.+?) (\d+)(?:, |$)", m[2]); missing = {x["name"] for x in t["absent"]}; mine = {q["name"] for q in t["players"]}
                ok &= int(m[1]) == len(gs) and all(int(k) == sum(ids[n] in starters(g) for g in gs) for n, k in listed) and all((n in missing and n in a["title"]) or n in mine for n, _ in listed) and any(n in mine for n, _ in listed) and all(n in a["text"] for n, _ in listed)
            elif a["title"] in ("Keep the side together", "Settle on an eleven"):
                m = re.match(r"([\d.]+) changes on average .* and ([\d.]+) points a match over (\d+)", e); ch = [x["changes"] for x in t["matches"] if x["changes"] is not None]
                ok &= shows(float(m[1]), 1, statistics.mean(ch)) and shows(float(m[2]), 1, statistics.mean(g["points"] for g in gs)) and int(m[3]) == len(gs)
            else: ok = False
            if not ok: bad.append(f"{w}: {a}")
    some(bad)


# ---------------------------------------------------------------- Task F: the injury lists, read from the raw answers

SCHEDULE = schedule()
LONG = ("acl", "cruciate", "achilles", "broken", "fracture", "surgery"); BAN = ("red card", "yellow", "suspen")
gap = lambda a, b: (__import__("datetime").date.fromisoformat(b) - __import__("datetime").date.fromisoformat(a)).days


def raw_lists():
    """{match id: (day asked, rows)}, the newest non-empty answer."""
    out = {}
    for f in (CACHE / "injuries").glob("*.json"):
        asked = f.stem.split("_")[-1] if "_" in f.stem else "9999-12-31"; rows = defaultdict(list)
        for r in json.loads(f.read_text()): rows[r["fixture"]["id"]].append({"name": r["player"]["name"], "id": r["player"]["id"], "type": r["player"]["type"], "reason": r["player"]["reason"], "club": r["team"]["name"]})
        for k, v in rows.items():
            if asked > out.get(k, ("",))[0]: out[k] = (asked, v)
    return out


RAW = raw_lists(); LISTS = {}


def team_lists(team):
    """[{day, comp, complete, rows}] for a team, oldest first; only lists with a row for this team."""
    if team not in LISTS:
        found = []; club = lambda n: NAMES.get(plain(n), plain(n))
        for m in SCHEDULE:
            if m["id"] in RAW and team in (m["home"], m["away"]):
                rows = [r for r in RAW[m["id"]][1] if club(r["club"]) == team]
                if rows: found.append({"day": m["day"], "comp": m["comp"], "complete": gap(RAW[m["id"]][0], m["day"]) <= 1 or RAW[m["id"]][0] > "9", "rows": rows})
        LISTS[team] = found
    return LISTS[team]


def same_player(a, b):
    """Surely the same: equal, or same last name and first initial, or a single name equal to the other's last."""
    a, b = tokens(a), tokens(b); return a == b or a[-1] == b[-1] and (1 in (len(a), len(b)) or a[0][0] == b[0][0])


def in_reason(n, r):
    """The published reason, or the exact earlier diagnosis of a long-term injury."""
    return n["reason"] == (r["reason"] or "no reason published")


@check
def F2_news_is_what_the_lists_say():
    "every news item is a row of that team's raw list for that match (name, kind, reason, date), newest list first; news_as_of is the newest complete list"
    bad, seen = [], 0
    for l, t in entries():
        day = FIX[l["id"]][1]["date"]; code = FIX[l["id"]][0]; w = f"{l['id']} {t['name']}"; ls = [q for q in team_lists(t["name"]) if q["day"] <= day and gap(q["day"], day) <= 35]
        want = max((q["day"] for q in ls if q["complete"]), default=None)
        if t["news_as_of"] != want: bad.append(f"{w}: news_as_of {t['news_as_of']}, want {want}")
        gs = past(t, day); ids = ids_of(gs); start = Counter(p for g in gs for p in starters(g)); picked = {p["name"]: p for p in t["players"]}
        if len(t["news"]) > 6: bad.append(w + " too much news")
        for n in t["news"]:
            seen += 1; x = f"{w}: {n['name']} {n['status']} {n['reason']} {n['as_of']} / {n['text']}"
            if n["as_of"] > day: bad.append("from the future " + x)
            if n["starts"] is not None and n["name"] in ids and (n["starts"], n["of"]) != (start[ids[n["name"]]], len(gs)): bad.append(f"starts, want {start[ids[n['name']]]} of {len(gs)}: " + x)
            if n["reason"] == "no reason published" and n["status"] == "back" and "not in the squad" in n["text"]:
                p = ids[n["name"]]; missed = [g["date"] for g in gs if p not in g["names"]]
                if n["as_of"] not in missed or len(missed) < 2: bad.append("was in the squad: " + x)
                continue
            rows = [r for q in ls if q["day"] == n["as_of"] for r in q["rows"] if same_player(r["name"], n["name"])]
            if not rows: bad.append("not on that list: " + x); continue
            r = rows[-1]
            if not in_reason(n, r) and not any(in_reason(n, e) and any(k in e["reason"].lower() for k in LONG) for q in ls if q["day"] < n["as_of"] for e in q["rows"] if same_player(e["name"], n["name"])): bad.append(f"reason, list says {r['reason']}: " + x)
            if n["status"] == "out" and r["type"] != "Missing Fixture" or n["status"] == "doubt" and r["type"] != "Questionable" and not any(k in r["reason"].lower() for k in BAN) and not (gap(n["as_of"], day) > 10 and n["name"] in picked): bad.append(f"list says {r['type']}: " + x)
            if [q for q in ls if q["day"] > n["as_of"] and any(same_player(e["name"], n["name"]) for e in q["rows"])]: bad.append("a newer list has him: " + x)
            if any(k in r["reason"].lower() for k in BAN) and next(q["comp"] for q in ls if q["day"] == n["as_of"]) != code: bad.append("a ban from another competition: " + x)
            # the sentence
            s = n["text"]; date = say(n["as_of"])
            if n["as_of"] != day and date not in s or n["as_of"] == day and "this match" not in s: bad.append("date missing: " + x)
            if (m := re.search(r"none of the last (\d+) squads", s)) and (int(m[1]) != len(gs) or any(same_player(v, n["name"]) for g in gs for v in g["names"].values())): bad.append("was in a squad: " + x)
            if (m := re.search(r"(?:That was|This match is) (\d+) days (?:before|later)", s)) and int(m[1]) != gap(n["as_of"], day): bad.append("days: " + x)
            if (m := re.search(r"he started (\d+) of the last (\d+) matches", s)) and (int(m[1]), int(m[2])) != (start[ids[n["name"]]], len(gs)): bad.append("starts in text: " + x)
            if n["status"] == "out" and n["name"] in picked: bad.append("tagged Out but picked: " + x)
            if n["as_of"] >= TODAY and re.search(r"\b(?:was|missed|had been)\b(?! in none of| back on the bench)", s) or n["as_of"] < TODAY and re.search(r"(?<!but he )\bis (?:still |listed as )?(?:out|suspended|a doubt|missing)\b", s): bad.append("wrong tense: " + x)
            if (m := re.search(r"back on the bench on (\d+ \w+)", s)) and not any(say(g["date"]) == m[1] and ids[n["name"]] in g["names"] and ids[n["name"]] not in starters(g) for g in gs): bad.append("bench: " + x)
            if "a regular" in s and not re.search(r"not a regular", s):
                p = ids[n["name"]]
                if start[p] < 3 or start[p] < .75 * sum(p in g["names"] for g in gs): bad.append("no regular: " + x)
            if re.search(r"we (?:still )?pick him|put him straight|We pick him|we pick him", s) != None and n["name"] not in picked: bad.append("says picked, is not: " + x)
            if re.search(r"leave him out|not in our eleven|we wait until", s) and n["name"] in picked: bad.append("says left out, is picked: " + x)
            if (n["status"] == "doubt" and n["name"] in picked) != bool(picked.get(n["name"], {}).get("doubt")): bad.append("doubt mark: " + x)
        marked = {p["name"] for p in t["players"] if p.get("doubt")} - {n["name"] for n in t["news"] if n["status"] == "doubt"}
        if marked and len(t["news"]) < 6: bad.append(f"{w}: marked as doubts without news {marked}")
    assert seen > 300, f"only {seen} news items"; some(sorted(set(bad)))


@check
def F3_no_injured_player_in_an_eleven():
    "nobody listed as missing by the newest complete list, or by an early list for this very match, is picked, unless that list is over 10 days old or he has played since; long-term injuries never"
    bad = []
    for l, t in entries():
        code, f = FIX[l["id"]]; day = f["date"]; gs = past(t, day); ls = [q for q in team_lists(t["name"]) if q["day"] <= day and gap(q["day"], day) <= 35]
        newest = max((q["day"] for q in ls if q["complete"]), default=None)
        for q in ls:
            if q["day"] != newest and not (newest is None or q["day"] > newest): continue
            for r in q["rows"]:
                long = any(k in r["reason"].lower() for k in LONG) and "nose" not in r["reason"].lower()
                if r["type"] != "Missing Fixture" or gap(q["day"], day) > 10 and not long: continue
                if any(k in r["reason"].lower() for k in (*BAN, "loan", "rest", "coach", "national")) and (q["day"] != day or q["comp"] != code): continue
                for p in t["players"]:
                    if same_player(r["name"], p["name"]) and sum(same_player(r["name"], v) for v in ids_of(gs)) == 1:
                        if not any(g["date"] >= q["day"] and any(same_player(p["name"], g["names"][x]) for x in (starters(g) if g["date"] > q["day"] else g["names"])) for g in gs): bad.append(f"{l['id']} {t['name']}: {p['name']}, {r['reason']} on the list for {q['day']}")
    some(bad)


@check
def F_regulars_are_mentioned():
    "a player with 2 or more starts on the newest list is in the news, or six more important ones are"
    bad = []
    for l, t in entries():
        code, f = FIX[l["id"]]; day = f["date"]; gs = past(t, day); ids = ids_of(gs); start = Counter(p for g in gs for p in starters(g)); ls = [q for q in team_lists(t["name"]) if q["day"] <= day and gap(q["day"], day) <= 10]
        for r in (ls[-1]["rows"] if ls else []):
            who = [n for n in ids if same_player(r["name"], n)]
            if len(who) != 1 or start[ids[who[0]]] < 2 or any(k in r["reason"].lower() for k in BAN) and ls[-1]["comp"] != code: continue
            if any(g["date"] >= ls[-1]["day"] and ids[who[0]] in g["names"] for g in gs): continue
            if who[0] not in {n["name"] for n in t["news"]} and len(t["news"]) < 6: bad.append(f"{l['id']} {t['name']}: {who[0]} ({r['reason']})")
    some(bad)


@check
def F_old_news_needs_more_starts():
    "a player we pick in spite of old injury news has at least 2 more starts than someone who would come in for him (found by marking him as long-term injured and running the command again)"
    jobs = defaultdict(list)
    for l, t in entries():
        for n in t["news"]:
            if n["status"] == "doubt" and n["name"] in {p["name"] for p in t["players"]} and "but he is a doubt" in n["text"]: jobs[t["name"]].append(n["name"])
    jobs = {k: sorted(set(v)) for k, v in jobs.items()}; assert jobs, "no such player in the data (check problem)"; bad = []
    for turn in range(max(map(len, jobs.values()))):
        gone = {k: v[turn] for k, v in jobs.items() if len(v) > turn}
        with tempfile.TemporaryDirectory() as tmp:
            c = Path(tmp) / "cache"; shutil.copytree(CACHE, c)
            for f in (c / "injuries").glob("*.json"):
                rows = json.loads(f.read_text())
                for r in rows:
                    if any(NAMES.get(plain(r["team"]["name"]), plain(r["team"]["name"])) == k and same_player(r["player"]["name"], v) for k, v in gone.items()): r["player"]["reason"] = "Knee Injury - ACL"
                f.write_text(json.dumps(rows))
            code, d, err = plan_run(module="footy.lineups", extra=("--cache", str(c))); assert code == 0, err[-300:]
        after = {(l["id"], t["name"]): t for l, t in entries(d)}
        for l, t in entries():
            who = gone.get(t["name"]); ps = {p["name"]: p["starts"] for p in t["players"]}
            if who not in ps or not any(n["name"] == who and "but he is a doubt" in n["text"] for n in t["news"]): continue
            new = {p["name"]: p["starts"] for p in after[l["id"], t["name"]]["players"]}; come = {k: v for k, v in new.items() if k not in ps}
            assert who not in new and come, f"{who} still picked (check problem)"
            if ps[who] - min(come.values()) < 2: bad.append(f"{l['id']} {t['name']}: {who} ({ps[who]} starts) kept ahead of {come}")
    some(bad)


def made_up(lists, day="2026-12-26", second=None):
    """lineups for Aston Villa v Leeds (and more) with made-up lists: {file name: [(player, type, reason)]} for Aston Villa."""
    with tempfile.TemporaryDirectory() as t:
        c = Path(t) / "cache"; shutil.copytree(CACHE, c); shutil.rmtree(c / "injuries"); (c / "injuries").mkdir()
        for name, rows in lists.items():
            number = int(name.split("_")[0]) if name[0].isdigit() else 0
            (c / "injuries" / f"{name}.json").write_text(rows if isinstance(rows, str) else json.dumps([{"player": {"id": 5000 + __import__("zlib").crc32(n.encode()) % 10**6, "name": n, "type": k, "reason": r}, "team": {"id": 66, "name": "Aston Villa"}, "fixture": {"id": number}} for i, (n, k, r) in enumerate(rows)]))
        code, d, err = plan_run(predictions=with_fixtures(second or {"E0": [(day, "Aston Villa", "Leeds")]}), module="footy.lineups", extra=("--cache", str(c))); assert code == 0, err[-300:]
        return {(l["league"], x["name"]): x for l, x in entries(d)}


VILLA_LAST = next((m["id"] for m in SCHEDULE[::-1] if m["done"] and m["comp"] == "E0" and "Aston Villa" in (m["home"], m["away"])), 0); VILLA_NEXT = next(m["id"] for m in SCHEDULE if not m["done"] and m["comp"] == "E0" and "Aston Villa" in (m["home"], m["away"]))
OUT = "Missing Fixture"
news = lambda t: {n["name"]: n["status"] for n in t["news"]}
eleven = lambda t: {p["name"] for p in t["players"]}


@check
def F4_who_is_back():
    "nobody is back because an early list is silent; a complete list brings a regular back, not a long-term case, and not half a team at once"
    base = made_up({})[("E0", "Aston Villa")]; assert not base["news"] or all(n["reason"] == "no reason published" for n in base["news"]), base["news"]
    gs = past(base, "2026-12-26"); last = gs[-1]; ids = ids_of(gs)
    away = [n for n, p in ids.items() if p not in last["names"] and sum(p in starters(g) for g in gs) >= 1]
    full = [n for n, p in ids.items() if p not in last["names"]]
    who = (away or full)[0]; rows = [(who, OUT, "Knee Injury")]; other = [("Somebody Else", OUT, "Knee Injury")]
    early = made_up({f"{VILLA_LAST}": rows, f"{VILLA_NEXT}_2026-12-23": other})[("E0", "Aston Villa")]
    assert news(early).get(who) == "out" and who not in eleven(early), f"early list: {who} {news(early)}"
    late = made_up({f"{VILLA_LAST}": rows, f"{VILLA_NEXT}_2026-12-25": other})[("E0", "Aston Villa")]
    assert news(late).get(who, "back") == "back", f"complete list: {news(late)}"
    if sum(ids[who] in starters(g) for g in gs): assert news(late).get(who) == "back", f"complete list: {who} missing from {news(late)}"
    for reason in ("Knee Injury - ACL", "Achilles Tendon Injury", "Broken Leg"):
        d = made_up({f"{VILLA_LAST}": [(who, OUT, reason)], f"{VILLA_NEXT}_2026-12-26": other})[("E0", "Aston Villa")]; assert news(d).get(who) != "back" and who not in eleven(d), f"{reason}: {news(d)}"
    many = [(n, OUT, "Knee Injury") for n in full[:3]] + [(f"Youth Player{c}", OUT, "Knee Injury") for c in "abcd"]
    d = made_up({f"{VILLA_LAST}": many, f"{VILLA_NEXT}_2026-12-26": other})[("E0", "Aston Villa")]; assert "back" not in news(d).values(), f"seven back at once: {news(d)}"
    d = made_up({f"{VILLA_LAST}": rows, f"{VILLA_NEXT}_2026-12-26": []})[("E0", "Aston Villa")]; assert news(d).get(who) == "out", f"an empty list cleared {who}"


@check
def F3_made_up_lists():
    "for the coming match: out is not picked; a doubtful regular is, and marked; a ban counts only in its own competition; old lists stop deciding; a damaged list is skipped; an unclear name changes nothing"
    base = made_up({})[("E0", "Aston Villa")]; star = max((p for p in base["players"] if p["position"] != "G" and p["starts"] == p["of"]), key=lambda p: len(p["name"]))["name"]; key = ("E0", "Aston Villa")
    d = made_up({f"{VILLA_NEXT}_2026-12-23": [(star, OUT, "Muscle Injury")]})[key]; assert star not in eleven(d) and news(d)[star] == "out" and len(d["players"]) == 11, "out for this match, still picked"
    d = made_up({f"{VILLA_NEXT}_2026-12-25": [(star, "Questionable", "Muscle Injury")]})[key]; assert star in eleven(d) and next(p for p in d["players"] if p["name"] == star).get("doubt") is True, "doubtful regular"
    both = {"E0": [("2026-12-26", "Aston Villa", "Leeds")], "CL": [("2026-12-27", "Aston Villa", "Dortmund")]}
    d = made_up({f"{VILLA_NEXT}_2026-12-26": [(star, OUT, "Red Card")]}, second=both); assert star not in eleven(d[key]) and star in eleven(d[("CL", "Aston Villa")]) and star not in news(d[("CL", "Aston Villa")]), "a league ban in Europe"
    d = made_up({f"{VILLA_NEXT}_2026-12-26": [(star, OUT, "Muscle Injury")]}, second=both); assert star not in eleven(d[("CL", "Aston Villa")]), "an injury counts everywhere"
    d = made_up({f"{VILLA_NEXT}_2026-12-26": [(star, OUT, "Muscle Injury")]}, second={"E0": [("2027-01-08", "Aston Villa", "Leeds")]})[key]; assert star in eleven(d) and "may be fit" in d["news"][0]["text"] and d["news"][0]["status"] == "doubt" and "was" not in d["news"][0]["text"].split(".")[0], "13 days old"
    d = made_up({f"{VILLA_NEXT}_2026-12-26": '{"half', f"{VILLA_LAST}": "[1, 2]"})[key]; assert eleven(d) == eleven(base), "damaged lists"
    odd = "X. " + star.split()[-1]; d = made_up({f"{VILLA_NEXT}_2026-12-26": [(odd, OUT, "Muscle Injury")]})[key]; assert eleven(d) == eleven(base) and ("could not match" in str(d["news"]) or star.split()[-1] == star), f"{odd}: {d['news']}"


@check
def C3_only_earlier_matches():
    "a fixture dated 14 December sees nothing from that day on"
    d = with_fixtures({"E0": [("2026-12-13", "Arsenal", "Chelsea"), ("2026-12-13", "Aston Villa", "Fulham")]})
    code, doc, err = plan_run(predictions=d, module="footy.lineups", extra=("--cache", str(CACHE))); assert code == 0, err
    got = entries(doc); assert got, "no lineups at all"
    some([(t["name"], t["matches"][0]["date"]) for _, t in got if t["matches"][0]["date"] >= "2026-12-13"])


@check
def C3_works_without_events_or_cache():
    "no events: still elevens and no invented red cards; no cache at all, or damaged answers: exit 0, everything left out with a reason"
    with tempfile.TemporaryDirectory() as t:
        c = Path(t) / "cache"; [shutil.copytree(CACHE / x, c / x) for x in ("highlightly", "champions_league", "schedule")]; shutil.rmtree(c / "highlightly/events"); shutil.rmtree(c / "champions_league/events")
        code, d, err = plan_run(module="footy.lineups", extra=("--cache", str(c))); assert code == 0, err
        assert len(entries(d)) == len(entries()), "elevens lost"; some([a for _, x in entries(d) for a in x["absent"] if "sent off" in a["reason"]])
        for f in [*(c / "highlightly/lineups").glob("*.json"), *(c / "champions_league/lineups").glob("*.json")]: f.write_text('{"homeTeam": null')
        for where in (c, Path(t) / "nowhere"):
            code, d, err = plan_run(module="footy.lineups", extra=("--cache", str(where)))
            assert code == 0 and not d["lineups"] and len(d["left_out"]) == 2 * sum(N.values()), (code, err[-200:])


def fake_europe(folder):
    """Three finished rounds of made-up matches in TheSportsDB's and API-Football's shapes. Player ids clash with Highlightly's on purpose."""
    F = folder / "champions_league"; (F / "lineups").mkdir(parents=True); (F / "events").mkdir()
    clash = next(iter(GAMES["Arsenal"][-1]["names"] if GAMES["Arsenal"][-1]["lines"] else [1]))
    n = 900
    for r in (4, 5, 6):
        ev = []
        for h, a in (("LASK", "Arsenal"), ("Bodø/Glimt", "Atlético Madrid"), ("Napoli", "Sabah Baku")):
            n += 1; ev.append({"idAPIfootball": str(n), "dateEvent": f"2026-1{r - 4}-20", "strTimestamp": f"2026-1{r - 4}-20T20:00:00", "strStatus": "FT", "strEvent": f"{h} vs {a}", "intRound": str(r), "strHomeTeam": h, "strAwayTeam": a, "intHomeScore": "0", "intAwayScore": "0"})
            side = lambda k, nm: {"team": {"id": k, "name": nm}, "formation": "4-4-2", "startXI": [{"player": {"id": clash + 1000 * k + i, "name": f"{nm} {i}", "pos": "GDDDDMMMMFF"[i], "grid": f"{1 + (i > 0) + (i > 4) + (i > 8)}:{i if 0 < i < 5 else i - 4 if 4 < i < 9 else i - 8 if i > 8 else 1}"}} for i in range(11)], "substitutes": []}
            (F / "lineups" / f"{n}.json").write_text(json.dumps([side(0 if h == "LASK" else 7, h), side(8, a)])); (F / "events" / f"{n}.json").write_text("[]")
        (F / f"round_{r}.json").write_text(json.dumps({"events": ev}))


@check
def C4_sources():
    "in the Champions League, English teams keep Highlightly and others use API-Football; players of the two are never mixed"
    with tempfile.TemporaryDirectory() as t:
        c = Path(t) / "cache"; shutil.copytree(CACHE / "highlightly", c / "highlightly"); fake_europe(c)
        code, d, err = plan_run(module="footy.lineups", extra=("--cache", str(c))); assert code == 0, err
        got = {x["name"]: x for l, x in entries(d) if l["league"] == "CL"}
        for team, source, who in (("LASK", "API-Football", "LASK"), ("Bodo/Glimt", "API-Football", "Bodø/Glimt"), ("Napoli", "API-Football", "Napoli"), ("Sabah FK", "API-Football", "Sabah Baku")):
            assert team in got and got[team]["source"] == source and all(p["name"].startswith(who) for p in got[team]["players"]), (team, got.get(team, {}).get("players"))
        assert got["Arsenal"]["source"] == "Highlightly" and not any(p["name"].startswith("Arsenal ") for p in got["Arsenal"]["players"]) and got["Arsenal"]["matches"][0]["competition"] == "Premier League"
        assert got["Ath Madrid"]["source"] == "Highlightly" and not any(p["name"].startswith("Atl") for p in got["Ath Madrid"]["players"]), "a La Liga team took Champions League lineups"
        assert got["LASK"]["matches"][0]["competition"] == "Champions League"


COLLECT = r'''
import sys, json, os, re; from pathlib import Path
sys.path[:0] = [sys.argv[1], sys.argv[2]]
import offline, urllib.request, time; time.sleep = lambda s: None
asked = []; limit = int(sys.argv[4])
from footy import collect, collect_current, collect_lineups
for m in (collect, collect_current, collect_lineups): m.CACHE = Path(sys.argv[3])
rounds = {r: (Path(sys.argv[3]) / "champions_league" / f"round_{r}.json").read_text() for r in (4, 5, 6)}
class R(offline.Response): pass
def opened(req, *a, **k):
    u = req if isinstance(req, str) else req.full_url
    if "thesportsdb" in u: r = int(re.search(r"r=(\d+)", u)[1]); return R(rounds.get(r, '{"events": null}').encode())
    asked.append(u.split("/")[-1] if "sports.io" in u else u)
    if len(asked) > limit: return R(b'{"errors": {"requests": "You have reached the request limit for the day"}, "response": []}')
    return R(b'{"errors": [], "response": [{"made": "up"}]}')
urllib.request.urlopen = opened
code = collect_lineups.main(["--predictions", sys.argv[5]])
print("ASKED " + json.dumps([code, asked]))
'''


@check
def C5_collection():
    "with a full folder of fixtures: lineups first; a second run asks only for the rest; the daily limit ends it cleanly; without keys it exits 0 with a message"
    with tempfile.TemporaryDirectory() as t:
        c = Path(t) / "cache"; fake_europe(c); shutil.rmtree(c / "champions_league/lineups"); shutil.rmtree(c / "champions_league/events"); (Path(t) / "c.py").write_text(COLLECT)
        def run(limit, key=True):
            env = {**os.environ, "HOME": t, "PYTHONDONTWRITEBYTECODE": "1"}; [env.pop(k, None) for k in ("HIGHLIGHTLY_KEY", "API_FOOTBALL_KEY", "FOOTBALL_DATA_KEY")]
            if key: env["API_FOOTBALL_KEY"] = "made-up-for-offline-checks"
            r = subprocess.run([sys.executable, str(Path(t) / "c.py"), str(ROOT), str(HERE), str(c), str(limit), str(PREDICTIONS)], capture_output=True, text=True, env=env, cwd=ROOT)
            assert "ASKED" in r.stdout, r.stderr[-400:]
            return (*json.loads(r.stdout.split("ASKED ")[1]), r.stdout)
        code, asked, out = run(5); assert code == 0 and "HIGHLIGHTLY_KEY" in out, (code, out[-300:])
        assert len(asked) == 6 and all(a.startswith("lineups") for a in asked[:5]), asked
        assert len(list((c / "champions_league/lineups").glob("*.json"))) == 5, "answers not saved"
        code, again, _ = run(500); assert not set(again) & set(asked[:5]), "asked twice"; kinds = [a.split("?")[0] for a in again]
        assert kinds.count("lineups") == 4 and "statistics" not in kinds and kinds == sorted(kinds, key=["lineups", "injuries", "events"].index), f"order {[(k, kinds.count(k)) for k in dict.fromkeys(kinds)]}: F6 wants lineups, then injury lists, then events, and no statistics"
        code, none, out = run(5, key=False); assert code == 0 and not none and "API_FOOTBALL_KEY" in out, (code, none)


@check
def C_published_file():
    "site/data/lineups.json is what the command writes from the same saved answers"
    f = ROOT / "site/data/lineups.json"
    if not f.exists(): return
    d = strict_json(f.read_text(encoding="utf-8")); assert d["lineups"] == DOC["lineups"] and d["left_out"] == DOC["left_out"], "differs (or new lineups were downloaded since data/api_cache was copied)"


run_all()
