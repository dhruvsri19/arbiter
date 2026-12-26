"""Independent reader and arithmetic. Deliberately imports nothing from the project."""
import csv, datetime as dt, io
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
CSV = HERE / "data" / "csv"
# stat -> (home column, away column)
COLS = {"goals": ("FTHG", "FTAG"), "half_goals": ("HTHG", "HTAG"), "xg": ("HxG", "AxG"), "shots": ("HS", "AS"),
        "sot": ("HST", "AST"), "corners": ("HC", "AC"), "fouls": ("HF", "AF"), "reds": ("HR", "AR"), "yellows": ("HY", "AY")}


def read(path):
    """List of row dicts, played matches only."""
    raw = Path(path).read_bytes()
    try: text = raw.decode("utf-8-sig")
    except UnicodeDecodeError: text = raw.decode("latin-1")
    rows = []
    for r in csv.DictReader(io.StringIO(text)):
        if r.get("Date") and r.get("HomeTeam") and num(r.get("FTHG")) is not None and num(r.get("FTAG")) is not None:
            rows.append(r)
    return rows


def day(text):
    for f in ("%d/%m/%Y", "%d/%m/%y"):
        try: return dt.datetime.strptime(text, f).date().isoformat()
        except ValueError: pass
    raise ValueError(text)


def num(x):
    try: v = float(x)
    except (TypeError, ValueError): return None
    return v if v == v else None


def champions_league(path=HERE / "data" / "fd" / "CL_2026.json"):
    """Finished matches as CSV-like rows: goals and half-time goals only. Names as in names.json (ours)."""
    import json
    from zoneinfo import ZoneInfo
    names, rows = json.loads((HERE / "data" / "names.json").read_text()), []
    for m in json.loads(Path(path).read_text())["matches"]:
        full = m["score"].get("regularTime") or m["score"]["fullTime"]
        if m["status"] != "FINISHED" or full["home"] is None: continue
        when = dt.datetime.fromisoformat(m["utcDate"].replace("Z", "+00:00")).astimezone(ZoneInfo("Europe/Paris"))
        h, a = (names.get(m[k]["name"], m[k]["name"]) for k in ("homeTeam", "awayTeam"))
        rows.append({"Date": f"{when:%d/%m/%Y}", "HomeTeam": h, "AwayTeam": a, "FTHG": full["home"], "FTAG": full["away"],
                     "HTHG": m["score"]["halfTime"]["home"], "HTAG": m["score"]["halfTime"]["away"]})
    return rows


def by_team(rows, before="9999"):
    """{team: [match, oldest first]}; match has date, opponent, venue and X_for / X_against."""
    out = defaultdict(list)
    for r in rows:
        if day(r["Date"]) >= before: continue
        for venue, team, opp, me, them in (("H", "HomeTeam", "AwayTeam", 0, 1), ("A", "AwayTeam", "HomeTeam", 1, 0)):
            m = {"date": day(r["Date"]), "opponent": r[opp], "venue": venue}
            for s, c in COLS.items():
                m[s + "_for"], m[s + "_against"] = num(r.get(c[me])), num(r.get(c[them]))
            out[r[team]].append(m)
    for v in out.values(): v.sort(key=lambda m: m["date"])
    return dict(out)


def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def ratio(a, b, scale=1):
    pairs = [(x, y) for x, y in zip(a, b) if x is not None and y is not None]
    d = sum(y for _, y in pairs)
    return scale * sum(x for x, _ in pairs) / d if d else None


def definitions(have_xg=True):
    """name -> function(matches) giving one number. Every sensible reading of a rating."""
    D = {}
    col = lambda ms, k: [m[k] for m in ms]
    stats = [s for s in COLS if have_xg or s != "xg"]
    for s in stats:
        for w in ("for", "against"):
            k = f"{s}_{w}"
            D[k] = lambda ms, k=k: mean(col(ms, k))
            D["total " + k] = lambda ms, k=k: sum(x for x in col(ms, k) if x is not None)
        D[s + "_diff"] = lambda ms, s=s: mean([None if m[s + "_for"] is None or m[s + "_against"] is None else m[s + "_for"] - m[s + "_against"] for m in ms])
        for scale in (1, 100):
            D[f"{s}_share x{scale}"] = lambda ms, s=s, c=scale: ratio(col(ms, s + "_for"), [None if m[s + "_for"] is None or m[s + "_against"] is None else m[s + "_for"] + m[s + "_against"] for m in ms], c)
    for a, b in (("sot", "shots"), ("goals", "shots"), ("goals", "sot"), ("xg", "shots"), ("goals", "xg")):
        if not have_xg and "xg" in (a, b): continue
        for w in ("for", "against"):
            for scale in (1, 100):
                D[f"{a}/{b}_{w} x{scale}"] = lambda ms, a=a, b=b, w=w, c=scale: ratio(col(ms, f"{a}_{w}"), col(ms, f"{b}_{w}"), c)
    for w in ("for", "against"):
        o = "against" if w == "for" else "for"
        D["second_half_goals_" + w] = lambda ms, w=w: mean([None if m["half_goals_" + w] is None else m["goals_" + w] - m["half_goals_" + w] for m in ms])
        for scale in (1, 100):
            D[f"saved_{w} x{scale}"] = lambda ms, w=w, c=scale: (lambda r: None if r is None else c - r)(ratio(col(ms, "goals_" + w), col(ms, "sot_" + w), c))
            D[f"half share of goals_{w} x{scale}"] = lambda ms, w=w, c=scale: ratio(col(ms, "half_goals_" + w), col(ms, "goals_" + w), c)
            D[f"second half share of goals_{w} x{scale}"] = lambda ms, w=w, c=scale: (lambda r: None if r is None else c - r)(ratio(col(ms, "half_goals_" + w), col(ms, "goals_" + w), c))
        if have_xg:
            D[f"goals-xg_{w}"] = lambda ms, w=w: mean([None if m["xg_" + w] is None else m["goals_" + w] - m["xg_" + w] for m in ms])
            D[f"xg-goals_{w}"] = lambda ms, w=w: mean([None if m["xg_" + w] is None else m["xg_" + w] - m["goals_" + w] for m in ms])
    D["points"] = lambda ms: mean([3 * (m["goals_for"] > m["goals_against"]) + (m["goals_for"] == m["goals_against"]) for m in ms])
    for r in ("win", "loss", "lead", "behind", "clean", "blank"):
        t = {"win": lambda m: m["goals_for"] > m["goals_against"], "loss": lambda m: m["goals_for"] < m["goals_against"],
             "lead": lambda m: (m["half_goals_for"] or 0) > (m["half_goals_against"] or 0), "behind": lambda m: (m["half_goals_for"] or 0) < (m["half_goals_against"] or 0),
             "clean": lambda m: m["goals_against"] == 0, "blank": lambda m: m["goals_for"] == 0}[r]
        D["count " + r] = lambda ms, t=t: sum(map(bool, map(t, ms)))
        for scale in (1, 100):
            D[f"share {r} x{scale}"] = lambda ms, t=t, c=scale: c * sum(map(bool, map(t, ms))) / len(ms) if ms else None
    return D


def windows():
    """name -> function(all matches this season, oldest first)."""
    return {"season": lambda ms: ms, "last 10": lambda ms: ms[-10:], "last 5": lambda ms: ms[-5:], "last 6": lambda ms: ms[-6:],
            "home": lambda ms: [m for m in ms if m["venue"] == "H"], "away": lambda ms: [m for m in ms if m["venue"] == "A"]}


def correlation(xs, ys):
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    return sxy / (sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys)) ** .5


def repeatability(centred=False):
    """{definition: (correlation, n)}: each team's first 19 matches against its last 19, 2022/23 to 2025/26."""
    D, pairs = definitions(False), defaultdict(list)
    for season in ("2223", "2324", "2425", "2526"):
        for lg in ("E0", "SP1"):
            teams = by_team(read(CSV / f"{season}_{lg}.csv"))
            for name, f in D.items():
                got = []
                for ms in teams.values():
                    h = len(ms) // 2
                    a, b = f(ms[:h]), f(ms[h:])
                    if a is not None and b is not None: got.append((a, b))
                if centred:
                    ma, mb = mean([a for a, _ in got]), mean([b for _, b in got])
                    got = [(a - ma, b - mb) for a, b in got]
                pairs[name] += got
    out = {}
    for k, v in pairs.items():
        try: out[k] = (correlation(*zip(*v)), len(v))
        except ZeroDivisionError: pass
    return out


MEASURES = {  # rating key -> (definition above, 1 if high is good else -1, decimals)
    "xg_for": ("xg_for", 1, 2), "xg_against": ("xg_against", -1, 2), "shots_for": ("shots_for", 1, 2), "shots_against": ("shots_against", -1, 2),
    "target_for": ("sot_for", 1, 2), "target_against": ("sot_against", -1, 2), "shot_share": ("shots_share x1", 1, 3), "corners_for": ("corners_for", 1, 2),
    "corners_against": ("corners_against", -1, 2), "first_half_for": ("half_goals_for", 1, 2), "second_half_for": ("second_half_goals_for", 1, 2),
    "second_half_against": ("second_half_goals_against", -1, 2), "goals_for": ("goals_for", 1, 2), "goals_against": ("goals_against", -1, 2),
    "fouls_for": ("fouls_for", -1, 2), "fouls_against": ("fouls_against", 1, 2), "first_half_against": ("half_goals_against", -1, 2),
    "finishing": ("goals-xg_for", 1, 2), "chance_size": ("xg/shots_for x1", 1, 3), "conversion": ("goals/shots_for x1", 1, 3),
    "accuracy": ("sot/shots_for x1", 1, 3), "red_cards": ("reds_for", -1, 2)}


def half_seasons(key, leagues, target=None):
    """Correlation of a measure in the first half with itself, or with target, in the second; standardised within league and season."""
    D = definitions(); f, g = D[MEASURES[key][0]], D[target or MEASURES[key][0]]; xs, ys = [], []
    for name in leagues:
        pairs = [(f(ms[:len(ms) // 2]), g(ms[-(len(ms) // 2):])) for ms in by_team(read(CSV / name)).values()]
        pairs = [q for q in pairs if None not in q]
        if len(pairs) < 10: continue
        for side, out in ((0, xs), (1, ys)):
            v = [q[side] for q in pairs]; m = sum(v) / len(v); sd = (sum((x - m) ** 2 for x in v) / len(v)) ** .5
            out += [(x - m) / sd if sd else 0 for x in v]
    return correlation(xs, ys), len(xs)


PAST = [f"{s}_{l}.csv" for s in ("2223", "2324", "2425", "2526") for l in ("E0", "SP1")]
NOW = [f"2627_{l}.csv" for l in ("E0", "SP1", "I1", "D1", "F1", "N1", "P1", "B1", "T1", "G1", "SC0")]


if __name__ == "__main__":
    raw, cen = repeatability(), repeatability(True)
    for k in sorted(raw, key=lambda k: -raw[k][0]):
        if "x100" not in k and "total" not in k: print(f"{raw[k][0]:+.2f}  centred {cen[k][0]:+.2f}  n={raw[k][1]}  {k}")
