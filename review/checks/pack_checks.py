"""footy/pack.py, and the daily job's own shell steps run in order with one source failing at a time."""
import re, stat
import yaml
from kit import *
from full_names import FULL

SRC = ROOT / "site/data"
SCORE = re.compile(r"(?<!\d)\d\s*[-\u2013\u2014:]\s*\d(?!\d)")
OWN = (SRC / "home.json").exists()  # git-ignored, so only the project folder has the published data
PLANS = tempfile.TemporaryDirectory()
def sources():
    """predictions, gameplans and lineups for this tree: the frozen forecasts and lineups, and the plans this tree's code writes from them."""
    d = Path(PLANS.name); shutil.copy(PREDICTIONS, d); shutil.copy(HERE / "data/lineups.json", d); (d / "gameplans.json").write_text(json.dumps(good_run(), ensure_ascii=False)); return d
SOURCES = sources()
load = lambda f: strict_json(Path(f).read_text(encoding="utf-8"))


def full(x, key=None):
    """Our own renaming: only whole club names, never ids, never people."""
    if isinstance(x, dict): return {k: v if k == "id" else full(v, k) for k, v in x.items()}
    if isinstance(x, list): return [full(v, key) for v in x]
    if not isinstance(x, str): return x
    out, i = "", 0
    while i < len(x):
        hit = next((n for n in sorted(FULL, key=len, reverse=True) if x.startswith(n, i) and (i == 0 or not re.match(r"\w", x[i - 1])) and (i + len(n) == len(x) or not re.match(r"\w", x[i + len(n)]))), None)
        out, i = (out + FULL[hit], i + len(hit)) if hit else (out + x[i], i + 1)
    return out


def pack(folder):
    r = subprocess.run([sys.executable, "-B", str(HERE / "offline.py"), str(ROOT), "footy.pack", "--data", str(folder)], capture_output=True, text=True, cwd=ROOT); return r.returncode, r.stderr


class Data:
    """A throwaway copy of the three source files."""
    def __enter__(self):
        self.t = tempfile.TemporaryDirectory(); d = Path(self.t.name) / "site/data"; d.mkdir(parents=True)  # pages are written to the folder above
        for n in ("predictions", "gameplans", "lineups"): shutil.copy(SOURCES / f"{n}.json", d)
        return d
    def __exit__(self, *a): self.t.cleanup()


@check
def P1_every_match_has_its_file():
    "home.json lists every fixture, each links to an existing file, no stale files; every value equals the three sources with full club names"
    with Data() as d:
        (d / "matches").mkdir(); (d / "matches/E0_Old_Match.json").write_text("{}"); code, err = pack(d); assert code == 0, err
        pred, plans, line = load(d / "predictions.json"), {p["id"]: p for p in load(d / "gameplans.json")["plans"]}, {l["id"]: l for l in load(d / "lineups.json")["lineups"]}
        home = load(d / "home.json"); files = {f.name for f in (d / "matches").iterdir()}; want, bad = set(), []
        for l, h in zip(pred["leagues"], home["leagues"]):
            assert (h["code"], h["name"], h["backtest"], h["track_record"]) == (l["code"], l["name"], l["backtest"], full(l["track_record"])) and len(h["fixtures"]) == len(l["fixtures"]), l["code"]
            for f, e in zip(l["fixtures"], h["fixtures"]):
                i = fixture_id(l["code"], f); name = i.replace("/", "-") + ".json"; want.add(name); m = load(d / "matches" / name); p = plans.get(i)
                if m != {"generated_at": pred["generated_at"], "league": {"code": l["code"], "name": l["name"]}, "fixture": full(f), "plan": full(p), "lineup": full(line.get(i))}: bad.append(name + " differs from its sources")
                if e != full({"id": i, **{k: f[k] for k in ("date", "time", "home", "away", "probs")}, "headline": p["headline"], "question": p.get("question")}): bad.append(f"home entry {i}")
        some(bad); assert files == want and len(want) == sum(len(l["fixtures"]) for l in pred["leagues"]), files ^ want


class Head(__import__("html.parser").parser.HTMLParser):
    """What a browser or a link preview reads from a page's head."""
    def __init__(self, text): super().__init__(); self.got, self.tags, self.inside = {}, [], ""; self.feed(text)
    def handle_starttag(self, tag, attrs):
        a = dict(attrs); self.tags.append(tag); self.inside = tag
        if tag == "html": self.got["match"] = a.get("data-match")
        if tag == "meta" and (a.get("name") or a.get("property")): self.got[a.get("name") or a["property"]] = a.get("content")
    def handle_data(self, data): self.got["title"] = self.got.get("title", "") + data if self.inside == "title" else self.got.get("title", "")
    def handle_endtag(self, tag): self.inside = ""


def head_problems(site, matches):
    bad = []; plain = Head((ROOT / "site/match.html").read_text(encoding="utf-8"))
    for name, m in matches.items():
        f = site / f"{name}.html"
        if not f.exists(): bad.append(name + " has no page"); continue
        h = Head(f.read_text(encoding="utf-8")); x = m["fixture"]; text = m["plan"]["teaser"] if m["plan"] else None; title = h.got.get("og:title") if m["plan"] else f"{x['home']} v {x['away']}: chances, form and lineups"
        want = {"match": name, "title": title + " · Arbiter", "og:title": title, **({"description": text, "og:description": text} if text else {})}
        bad += [f"{name} {key}: {h.got.get(key)!r}, want {v!r}" for key, v in want.items() if h.got.get(key) != v]
        if not title or x["home"] not in title or x["away"] not in title or SCORE.search(title.replace((m["plan"] or {}).get("question") or "\0", "").replace(x["home"], "").replace(x["away"], "")): bad.append(f"{name} title names both clubs and no score: {title!r}")
        for key in ("description", "og:description"):
            t = h.got.get(key) or ""; past = {re.sub(r"\W", "", q) for q in SCORE.findall((m["plan"] or {}).get("teaser") or "")}
            if len(t) < 40 or [q for q in SCORE.findall(t) if re.sub(r"\W", "", q) not in past] or re.search(r"how .* can win|deep dive", t, re.I): bad.append(f"{name} {key}: {t!r}")
        if h.tags != plain.tags or {k: v for k, v in h.got.items() if k not in want and "description" not in k} != {k: v for k, v in plain.got.items() if k not in want and "description" not in k}: bad.append(name + " differs from match.html beyond its head texts")
    return bad


@check
def P6_match_pages():
    "every match has a page with its own title, description and data-match; pages of played matches go; odd characters in names or texts stay text"
    with Data() as d:
        site = d.parent; (site / "E0_Old_Match.html").write_text("x"); (site / "match.html").write_text("mine"); assert pack(d)[0] == 0
        ms = {f.stem: load(f) for f in (d / "matches").iterdir()}; some(head_problems(site, ms)); assert {f.stem for f in site.glob("*.html")} == set(ms) | {"match"}, "stale or missing pages"; assert (site / "match.html").read_text() == "mine"
    with Data() as d:
        evil = 'A"><script>x()</script> & \\1 \\g<0> \'b\' <b>'; g = load(d / "gameplans.json"); [p.update(teaser=evil + p["teaser"]) for p in g["plans"]]; (d / "gameplans.json").write_text(json.dumps(g))
        q = load(d / "predictions.json"); f = q["leagues"][0]["fixtures"][0]; f["home"] = 'Q"R <i>&amp; Town'; (d / "predictions.json").write_text(json.dumps(q)); code, err = pack(d); assert code == 0, err[-300:]
        some(head_problems(d.parent, {f.stem: load(f) for f in (d / "matches").iterdir()}))
    with Data() as d:
        (d / "gameplans.json").unlink(); code, err = pack(d); assert code == 0, err[-300:]
        some(head_problems(d.parent, {f.stem: load(f) for f in (d / "matches").iterdir()}), "without plans")
    if not OWN: return
    ms = {f.stem: load(f) for f in (SRC / "matches").iterdir()}; some(head_problems(SRC.parent, ms), "published pages"); assert {f.stem for f in (ROOT / "site").glob("*_*_*.html")} == set(ms)


@check
def P7_no_forecast_score_outside():
    "home.json has no likely score under any name, nor in its texts; entries without a plan have no question, headline or teaser"
    with Data() as d:
        g = load(d / "gameplans.json"); gone = g["plans"].pop(0)["id"]; (d / "gameplans.json").write_text(json.dumps(g)); code, err = pack(d); assert code == 0, err[-300:]
        home = load(d / "home.json"); bad = []
        for l in home["leagues"]:
            for e in l["fixtures"]:
                want = {"id", "date", "time", "home", "away", "probs"} | (set() if e["id"] == gone else {"headline", "question"})
                if set(e) != want: bad.append(f"{e['id']}: {sorted(set(e) ^ want)}")
        some(bad, "keys that differ:"); assert not re.search(r"likely_score|top_scores|approach|can win", json.dumps(home)), "home.json"


@check
def P2_people_keep_their_names():
    "renaming clubs never changes a player's name, and no short club name is left on the pages"
    names, left, bad = set(), [], []; D = Data(); d = D.__enter__(); assert pack(d)[0] == 0; srcs = load(d / "lineups.json")["lineups"]
    for f in (d / "matches").glob("*.json"):
        m = load(f); src = next(l for l in srcs if l["id"].replace("/", "-") == f.stem) if m["lineup"] else {"teams": []}
        for a, b in zip((m["lineup"] or {"teams": []})["teams"], src["teams"]):
            if not a or not b: continue
            for k, field in (("players", "name"), ("news", "name"), ("absent", "name"), ("contests", "pick"), ("contests", "other")):
                bad += [f"{y[field]} became {x[field]}" for x, y in zip(a[k], b[k]) if x[field] != y[field]]
        text = json.dumps({k: v for k, v in m.items()}, ensure_ascii=False)
        for n in FULL:
            for hit in re.finditer(rf"(?<!\w){re.escape(n)}(?!\w)", text):
                if not any(text[max(0, hit.start() - 14):hit.end() + 14].find(v) >= 0 for v in [FULL[n]]) and '"id":' not in text[max(0, hit.start() - 60):hit.start()]: left.append(f"{f.stem}: {text[hit.start() - 25:hit.end() + 15]}")
        if re.search(r"Real Real|Racing Racing|Rayo Rayo|AC AC|Celta Vigo Vigo|Deportivo Deportivo|Sabah FK", text): bad.append(f.stem + " doubled name")
    some(sorted(set(bad))); some(left, "short names")


@check
def P3_failure_modes():
    "missing or damaged plans or lineups: exit 0, forecasts still there; missing or damaged predictions: exit 1 and the old files stay"
    for name in ("gameplans", "lineups"):
        for content in (None, "{ half", "[]", '{"other": 1}', '{"plans": 5, "lineups": 5}'):
            with Data() as d:
                (d / f"{name}.json").unlink(); content is not None and (d / f"{name}.json").write_text(content)
                code, err = pack(d); assert code == 0 and "warning" in err, f"{name} {content}: exit {code} {err[-200:]}"
                m = load(d / "matches/E0_Aston-Villa_Leeds.json"); assert m["plan" if name == "gameplans" else "lineup"] is None and m["fixture"]["probs"] and m["lineup" if name == "gameplans" else "plan"], (name, content)
    for content in (None, "{ half", "{}", '{"leagues": [{}], "generated_at": "x"}', "[]"):
        with Data() as d:
            code, err = pack(d); before = {f.name: f.read_bytes() for f in [*(d / "matches").iterdir(), d / "home.json"]}
            (d / "predictions.json").unlink(); content is not None and (d / "predictions.json").write_text(content)
            code, err = pack(d); after = {f.name: f.read_bytes() for f in [*(d / "matches").iterdir(), d / "home.json"]}
            assert code == 1 and before == after, f"predictions {content}: exit {code}, files changed {before != after}"
            assert "Traceback" not in err or content == "[]", f"predictions {content}: {err.strip().splitlines()[-1]}"


@check
def P4_published_files():
    "site/data/home.json and matches/ are what pack writes from the files beside them (project folder only)"
    if not OWN: return
    with Data() as d:
        [shutil.copy(SRC / f"{n}.json", d) for n in ("predictions", "gameplans", "lineups")]; assert pack(d)[0] == 0; assert (d / "home.json").read_bytes() == (SRC / "home.json").read_bytes(), "home.json"
        a, b = ({f.name: f.read_bytes() for f in (x / "matches").iterdir()} for x in (d, SRC)); assert a == b, [k for k in a.keys() | b.keys() if a.get(k) != b.get(k)][:4]


@check
def P5_page_weight():
    "the front page's data is under 60 KB and a match under 60 KB"
    with Data() as d: assert pack(d)[0] == 0; assert (d / "home.json").stat().st_size < 60_000; some([f"{f.name} {f.stat().st_size}" for f in (d / "matches").iterdir() if f.stat().st_size > 60_000])


# ---------------------------------------------------------------- The daily job

STEPS = yaml.safe_load((ROOT / ".github/workflows/daily.yml").read_text())["jobs"]["predict"]["steps"]


def job(change=lambda tree, env: None, cache=True):
    """Runs the job's real commands from 'Build predictions' to 'Stage site' offline. Returns (did it reach the end, staged files, log)."""
    with tempfile.TemporaryDirectory() as t:
        tree, tmp = Path(t) / "repo", Path(t) / "runner"; tree.mkdir(); tmp.mkdir()
        subprocess.run(f'git -C "{ROOT}" archive HEAD | tar -x -C "{tree}"', shell=True, check=True); shutil.copy(ROOT / ".github/workflows/daily.yml", tree / ".github/workflows/daily.yml")
        for f in (ROOT / "footy").glob("*.py"): shutil.copy(f, tree / "footy" / f.name)
        for f in (ROOT / "site").iterdir():
            if f.is_file() and f.name.count("_") < 2: shutil.copy(f, tree / "site" / f.name)
        shutil.rmtree(tree / "site/fonts"); shutil.copytree(ROOT / "site/fonts", tree / "site/fonts")
        if cache: shutil.copytree(HERE / "data/api_cache", tree / "api_cache", copy_function=shutil.copy2)
        shutil.copytree(HERE / "data/csv", Path(t) / "csv"); shutil.copytree(HERE / "data/fd", Path(t) / "fd")
        shim = Path(t) / "bin/python"; shim.parent.mkdir()
        shim.write_text(f'#!/bin/bash\n# "python -m module args", offline and on the frozen day\nshift; m=$1; shift; [ "$m" = footy.build ] && set -- "$@" --today {TODAY}\nexec "{sys.executable}" -B "{HERE / "offline.py"}" "$PWD" "$m" "$@"\n'); shim.chmod(0o755)
        env = {**os.environ, "PATH": f"{shim.parent}:{os.environ['PATH']}", "RUNNER_TEMP": str(tmp), "HOME": t, "FROZEN_CSV": str(Path(t) / "csv"), "FROZEN_FD": str(Path(t) / "fd"), "NO_SLEEP": "1", "PYTHONDONTWRITEBYTECODE": "1"}
        for k in ("FOOTY_RESULTS_URL", "FOOTBALL_DATA_KEY", "HIGHLIGHTLY_KEY", "API_FOOTBALL_KEY"): env.pop(k, None)
        change(tree, env); log = []
        first = next(i for i, s in enumerate(STEPS) if "footy.build" in s.get("run", "")); last = next(i for i, s in enumerate(STEPS) if "footy.stage" in s.get("run", ""))
        for s in STEPS[first:last + 1]:
            run = s.get("run", "")
            if not run or "openssl" in run or "git add" in run: continue
            keys = {k: "made-up-for-offline-checks" for k in s.get("env", {}) if k not in env.get("LOST_KEYS", "")}
            r = subprocess.run(["bash", "-e", "-c", run], cwd=tree, env={**env, **keys}, capture_output=True, text=True, timeout=200); log.append((s["name"], r.returncode, r.stderr[-300:]))
            if r.returncode and s.get("continue-on-error") is not True: return False, {}, log
        site = tmp / "site"; return True, {str(f.relative_to(site)): f.read_bytes() for f in site.rglob("*") if f.is_file()}, log


def published(files, plans, lineups):
    home = json.loads(files["data/home.json"]); m = [json.loads(v) for k, v in files.items() if k.startswith("data/matches/")]
    got = (sum(len(l["fixtures"]) for l in home["leagues"]), len(m), sum(bool(x["plan"]) for x in m), sum(bool(x["lineup"]) for x in m))
    assert got[0] == got[1] == sum(N.values()) and plans(got[2]) and lineups(got[3]), f"fixtures, files, plans, lineups: {got}"
    assert not {"data/gameplans.json", "data/lineups.json", "data/sample.json", "data/sample_report.json", "data/predictions.json"} & set(files) and not any("api_cache" in k for k in files) and "404.html" in files and "share.png" in files and sum(k.count("_") >= 2 and k.endswith(".html") for k in files) == got[0], sorted(files)[:9]


ALL = sum(N.values())


@check
def W1_a_normal_day():
    "every step runs and the staged site has all matches with plans and lineups"
    ok, files, log = job(); assert ok, log; published(files, lambda n: n == ALL, lambda n: n == ALL)


@check
def W2_no_lineup_sources():
    "no lineup keys, an empty cache: the site has every match and plan"
    ok, files, log = job(lambda tree, env: env.update(LOST_KEYS="HIGHLIGHTLY_KEY API_FOOTBALL_KEY"), cache=False); assert ok, log; published(files, lambda n: n == ALL, lambda n: n == 0)


@check
def W3_damaged_cache():
    "every saved answer damaged: same"
    def spoil(tree, env): [f.write_text('{"x": [') for f in (tree / "api_cache").rglob("*.json")]
    ok, files, log = job(spoil); assert ok, log; published(files, lambda n: n == ALL, lambda n: n == 0)


@check
def W4_a_crashing_extra():
    "gameplan and lineups crash outright: the forecasts are still published"
    def spoil(tree, env): [(tree / "footy" / f).write_text((tree / "footy" / f).read_text().replace("def main(argv=None):", "def main(argv=None):\n    raise SystemExit(3)")) for f in ("gameplan.py", "lineups.py", "collect_lineups.py")]
    ok, files, log = job(spoil); assert ok, log; published(files, lambda n: n == 0, lambda n: n == 0)


@check
def W5_no_forecast_no_new_site():
    "the results files are down: the job stops, so the old site stays"
    def spoil(tree, env): (Path(env["FROZEN_CSV"]) / "2627_SP1.csv").unlink()
    ok, files, log = job(spoil); assert not ok and log[-1][0].startswith("Build predictions") and "Traceback" not in log[-1][2], log


run_all(4)
