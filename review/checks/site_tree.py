"""Builds the site that site_checks.py opens: this tree's pages, with plans written by this tree's code from the frozen data.

Where this tree's data code does not follow the agreed interface yet, the data is written here instead, so the pages can be judged on their own (pack_checks and stage_checks judge the code)."""
from kit import *
from full_names import FULL

NAMES = re.compile(r"(?<!\w)(" + "|".join(map(re.escape, sorted(FULL, key=len, reverse=True))) + r")(?!\w)")


def full(x):
    if isinstance(x, dict): return {k: v if k == "id" else full(v) for k, v in x.items()}
    if isinstance(x, list): return [full(v) for v in x]
    return NAMES.sub(lambda m: FULL[m[1]], x) if isinstance(x, str) else x


def build(folder):
    """Returns (folder to serve, home.json, {match: file}, notes)."""
    folder, notes = Path(folder), []; site = folder / "site"; data = site / "data"; run = lambda *a: subprocess.run([sys.executable, "-B", str(HERE / "offline.py"), str(ROOT), *map(str, a)], capture_output=True, text=True, cwd=ROOT)
    shutil.copytree(ROOT / "site", site, ignore=lambda d, names: [n for n in names if n.endswith(".html") and n.count("_") >= 2 or n == "data"]); data.mkdir()
    shutil.copy(PREDICTIONS, data); shutil.copy(HERE / "data/lineups.json", data); doc = good_run()
    if not all(p.get("question") for p in doc["plans"]):
        notes.append("made-up questions"); [p.setdefault("question", f"Can {p['home']} hold on?") for p in doc["plans"]]
        for p in doc["plans"]: p["teaser"] = re.sub(r" ?Our likely score is [^.]*\.", "", p["teaser"])
    (data / "gameplans.json").write_text(json.dumps(doc, ensure_ascii=False)); pred = json.loads(PREDICTIONS.read_text()); plans = {p["id"]: p for p in doc["plans"]}; lineups = {l["id"]: l for l in json.loads((data / "lineups.json").read_text())["lineups"]}
    files, home = {}, {"generated_at": pred["generated_at"], "leagues": []}
    for l in pred["leagues"]:
        entries = []
        for f in l["fixtures"]:
            i = fixture_id(l["code"], f); p = plans[i]; entries.append({"id": i, **full({k: f[k] for k in ("date", "time", "home", "away", "probs")}), "headline": full(p["headline"]), "question": full(p["question"])})
            files[i.replace("/", "-")] = {"generated_at": pred["generated_at"], "league": {"code": l["code"], "name": l["name"]}, "fixture": full(f), "plan": full(p), "lineup": full(lineups.get(i))}
        home["leagues"].append({**{k: l.get(k) for k in ("code", "name", "backtest", "track_record")}, "fixtures": entries})
    r = run("footy.pack", "--data", data); ours = False
    if r.returncode or json.loads((data / "home.json").read_text()) != home or any(json.loads((data / f"matches/{k}.json").read_text()) != v for k, v in files.items()):
        ours = True; notes.append("data split by the checks, not by footy.pack"); (data / "matches").mkdir(exist_ok=True); (data / "home.json").write_text(json.dumps(home, ensure_ascii=False)); page = (site / "match.html").read_text(encoding="utf-8")
        for k, v in files.items():
            (data / f"matches/{k}.json").write_text(json.dumps(v, ensure_ascii=False)); t = f"{v['fixture']['home']} v {v['fixture']['away']}"
            (site / f"{k}.html").write_text(re.sub(r"<title>.*?</title>", f"<title>{t} · Arbiter</title>", page).replace('<html lang="en">', f'<html lang="en" data-match="{k}">'), encoding="utf-8")
    out = folder / "served/arbiter"; out.parent.mkdir(); r = run("footy.stage", out, "--site", site)
    if r.returncode or not (out / "index.html").exists(): notes.append("unstaged"); shutil.rmtree(out, ignore_errors=True); shutil.copytree(site, out)
    return out.parent, home, files, notes
