"""Shared bits: the check registry, running the real command offline, and changing frozen CSVs."""
import concurrent.futures as cf, csv, io, json, os, re, shutil, subprocess, sys, tempfile, traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("PROJECT_ROOT") or HERE.parents[1])
BASE = (HERE.parent / "base").read_text().strip()
CSV = HERE / "data" / "csv"
PREDICTIONS = HERE / "data" / "predictions.json"
CHECKS = []
TODAY = "2026-12-23"  # the day data/ was frozen
N = {l["code"]: len(l["fixtures"]) for l in json.loads(PREDICTIONS.read_text())["leagues"]}  # fixtures per competition


def check(f): CHECKS.append(f); return f


def run_all(workers=3):
    def one(f):
        try: f(); return None
        except AssertionError as e: return str(e) or traceback.format_exc().splitlines()[-2].strip()
        except Exception as e: return f"check crashed, {type(e).__name__}: {e} at {traceback.format_exc().splitlines()[-3].strip()}"
    with cf.ThreadPoolExecutor(workers) as ex: results = list(ex.map(one, CHECKS))
    for f, err in zip(CHECKS, results):
        if err: print(f"FAIL {f.__name__}: {f.__doc__}\n     {err[:900]}")
    print(f"{Path(sys.argv[0]).stem}: {sum(e is None for e in results)} passed, {sum(e is not None for e in results)} failed")
    sys.exit(any(results))


def some(problems, what="", limit=6):
    """Fail with the first few problems and how many there are."""
    problems = list(problems)
    assert not problems, f"{what} {len(problems)}x, e.g. " + " | ".join(map(str, problems[:limit]))


def strict_json(text):
    def no(x): raise AssertionError(f"{x} is not valid JSON")
    return json.loads(text, parse_constant=no)


def plan_run(folder=CSV, predictions=None, out=None, module="footy.gameplan", europe=True, extra=()):
    """Runs the real command. predictions: dict or None. Returns (exit code, parsed output or None, stderr)."""
    with tempfile.TemporaryDirectory() as t:
        p = Path(t) / "predictions.json"
        p.write_text(json.dumps(predictions) if isinstance(predictions, dict) else predictions if predictions is not None else PREDICTIONS.read_text())
        o = Path(out or Path(t) / "gameplans.json")
        env = {**os.environ, "FROZEN_CSV": str(folder), "PYTHONDONTWRITEBYTECODE": "1", "HOME": t}
        for k in ("FOOTY_RESULTS_URL", "FOOTBALL_DATA_KEY", "HIGHLIGHTLY_KEY", "API_FOOTBALL_KEY"): env.pop(k, None)
        if europe: env["FOOTBALL_DATA_KEY"] = "made-up-for-offline-checks"  # answered from data/fd, never sent anywhere
        r = subprocess.run([sys.executable, str(HERE / "offline.py"), str(ROOT), module, "--predictions", str(p), "--out", str(o), *(["--lineups", str(HERE / "data/lineups.json")] if module == "footy.gameplan" else []), *extra],
                           capture_output=True, text=True, env=env, cwd=ROOT, timeout=120)
        doc = strict_json(o.read_text(encoding="utf-8")) if o.exists() and out is None else None
        return r.returncode, doc, r.stderr


def good_run(folder=CSV, predictions=None):
    code, doc, err = plan_run(folder, predictions)
    last = (err.strip().splitlines() or ["no message"])[-1]
    assert code == 0 and doc is not None, f"footy.gameplan exit {code}: {last}"
    return doc


class Csvs:
    """A changed copy of the frozen folder: with Csvs() as c: c.edit('2627_E0.csv', fn)."""
    def __enter__(self):
        self.t = tempfile.TemporaryDirectory(); self.path = Path(self.t.name) / "csv"
        shutil.copytree(CSV, self.path); return self
    def __exit__(self, *a): self.t.cleanup()
    def edit(self, name, change):
        """change(rows) edits or returns the list of row dicts. Columns come from the first row."""
        f = self.path / name
        rows = list(csv.DictReader(io.StringIO(f.read_bytes().decode("utf-8-sig"))))
        rows = change(rows) or rows
        s = io.StringIO(); w = csv.DictWriter(s, list(rows[0]), extrasaction="ignore", restval="", lineterminator="\r\n"); w.writeheader(); w.writerows(rows)
        f.write_bytes(b"\xef\xbb\xbf" + s.getvalue().encode())


def fixture_id(code, f): return f"{code}_{f['home']}_{f['away']}".replace(" ", "-").replace("'", "")


def with_fixtures(code_to_fixtures):
    """The frozen predictions with other (date, home, away) fixtures."""
    d = json.loads(PREDICTIONS.read_text())
    for l in d["leagues"]:
        l["fixtures"] = [{**l["fixtures"][0], "date": a, "home": h, "away": b} for a, h, b in code_to_fixtures.get(l["code"], [])]
    return d


def points(doc): return [(p, t, q) for p in doc["plans"] for t in p["teams"] for q in t["plan"]]


NUMBER = re.compile(r"(?<![\w.])\d+(?:\.\d+)?")


def whole(ps):
    """Whole percentages that add to 100, largest remainders first: what the flag shows."""
    x = [100 * p / sum(ps) for p in ps]; out = [int(v + 1e-9) for v in x]
    for i in sorted(range(len(x)), key=lambda i: -(round(x[i] - out[i], 9)))[:100 - sum(out)]: out[i] += 1
    return out


def numbers(text):
    """[(value, decimals)] in a sentence, without dates."""
    text = re.sub(r"\d{4}-\d\d-\d\d|\d{4}/\d\d|\b\d{1,2} (?:January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\b(?: \d{4})?", " ", text)
    text = re.sub(r"Schalke 04|Mainz 05|1\. FC|\b10 men\b", " ", text)
    return [(float(n), len(n.partition(".")[2])) for n in NUMBER.findall(text)]


def shows(shown, decimals, value): return value is not None and abs(abs(value) - shown) <= 0.5 * 10 ** -decimals + 1e-6
