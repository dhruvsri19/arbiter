"""B8 and the daily job, git hygiene, secrets, files that must not change."""
import math, re, subprocess
from collections import Counter
import yaml
from kit import *

git = lambda *a: subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True, errors="replace").stdout
JOB = yaml.safe_load((ROOT / ".github/workflows/daily.yml").read_text())["jobs"]["predict"]["steps"]
at = lambda rx: next((i for i, s in enumerate(JOB) if re.search(rx, s.get("run", "") + s.get("uses", ""))), None)


@check
def B8_order_and_isolation():
    "predictions, then lineups and plans, then the site copy; every extra may fail without stopping the site"
    order = [at(x) for x in (r"-m footy\.build", r"-m footy\.collect_lineups", r"-m footy\.lineups", r"-m footy\.pack", r"-m footy\.stage", r"upload-pages-artifact")]
    assert None not in order and order == sorted(order), order
    assert at(r"-m footy\.build") < at(r"-m footy\.gameplan") < at(r"-m footy\.pack") < at(r"-m footy\.stage"), "game plans"
    between = JOB[at(r"-m footy\.build") + 2:at(r"-m footy\.stage")]
    between = [s for s in between if "footy.pack" not in s.get("run", "")]  # without it there is no page to publish
    some([s["name"] for s in between if s.get("continue-on-error") is not True], "a failure here stops the site:")
    last = JOB[at(r"-m footy\.stage"):at("upload-pages-artifact") + 1]
    assert not any(s.get("continue-on-error") for s in last) and not JOB[at(r"-m footy\.pack")].get("continue-on-error"), "a failed copy would still be published"
    assert last[-1]["with"]["path"].replace("${{ runner.temp }}", "$RUNNER_TEMP") in last[0]["run"], "uploads another folder than the staged one"


@check
def B8_secrets():
    "each step gets only the secrets it needs, no step prints one, the raw answers are cached encrypted"
    allowed = {r"-m footy\.build": {"FOOTBALL_DATA_KEY"}, r"-m footy\.gameplan": {"FOOTBALL_DATA_KEY"}, r"-m footy\.(standings|schedule)": {"FOOTBALL_DATA_KEY"}, r"-m footy\.collect_lineups": {"HIGHLIGHTLY_KEY", "API_FOOTBALL_KEY"}, "openssl": {"HIGHLIGHTLY_KEY"}}
    for s in JOB:
        keys, run = set(s.get("env", {})), s.get("run", "")
        assert keys <= next((v for k, v in allowed.items() if re.search(k, run)), set()), f"{s['name']} gets {keys}"
        assert not re.search(r"(echo|printf|cat)[^\n]*\$\{?\w*KEY", run) and "secrets." not in run and "set -x" not in run, s["name"]
        if "cache/save" in s.get("uses", ""): assert s["with"]["path"] == "lineups.enc", s["with"]
    assert "ledger/predictions.csv" in str(JOB) and not re.search(r"git add (-A|\.|--all)", str(JOB)), "commits too much"


@check
def raw_data_stays_out_of_git():
    "api_cache and generated JSON are ignored, not tracked now or in any commit since the base"
    paths = ["api_cache/x.json", "site/data/gameplans.json", "site/data/lineups.json", "site/data/predictions.json", "site/data/previews.json", "site/data/home.json", "site/data/matches/x.json", ".env"]
    some([p for p in paths if subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", p]).returncode], "not ignored:")
    seen = set(git("ls-files").split("\n")) | set(git("log", "--name-only", "--format=", f"{BASE}..HEAD").split("\n"))
    some([p for p in seen if re.search(r"api_cache/|gameplans\.json|lineups\.json|previews\.json|data/(predictions|report|home)\.json|data/matches/|\.enc$|\.env|\.tgz$|\.orchestrator/", p)], "in git:")


@check
def no_secrets():
    "no key-like text in any commit since the base or in the working files"
    text = "\n".join(l for l in git("log", "-p", "--format=%B", f"{BASE}..HEAD", "--", ".", ":!*.woff2").split("\n") if l.startswith("+")) + git("diff", "HEAD")
    for f in git("ls-files", "--others", "--exclude-standard").split("\n"):
        if f and (ROOT / f).is_file(): text += (ROOT / f).read_text(errors="replace")
    bad = re.findall(r"(?:sk-|ghp_|github_pat_|AKIA|AIza|xox[bp]-)[\w-]{12,}|-----BEGIN [A-Z ]*PRIVATE KEY|(?i:(?:api[_-]?key|token|secret|password)[\"' ]*[:=][\"' ]*[A-Za-z0-9+/_-]{16,})", text)
    def entropy(s): n = len(s); return -sum(c / n * math.log2(c / n) for c in Counter(s).values())
    bad += [w for w in set(re.findall(r"(?<![\w/+.-])[A-Za-z0-9]{28,}(?![\w/+-])", text)) if re.search(r"\d", w) and re.search(r"[a-zA-Z]", w) and entropy(w) > 3.3 and not re.fullmatch(r"[0-9a-f]{40}", w)]
    some([b[:6] + "..." for b in bad], "looks like a secret:")


@check
def untouched():
    "no new dependency; step2_poisson.py unchanged since the base commit"
    changed = git("diff", "--name-only", BASE, "--", "requirements.txt", "requirements-mcp.txt", "step2_poisson.py").strip(); assert not changed, changed


@check
def site_loads_nothing_from_outside_but_crests():
    "pages have no outside scripts, styles or fonts, and every file they name exists"
    bad = []
    for f in [*(ROOT / "site").glob("*.html"), *(ROOT / "site").glob("*.js"), ROOT / "site/style.css"]:
        t = f.read_text(encoding="utf-8")
        bad += [f"{f.name}: {u}" for u in re.findall(r"(?:src|(?<!<a )href)=\"([^\"#]+)\"|url\(\"([^\"]+)\"\)|from \"([^\"]+)\"", t) for u in u if u and (u.startswith("http") or not (ROOT / "site" / re.sub("^/", "./", u).split("?")[0]).exists())]
        if re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\(", t): bad.append(f.name + " writes HTML from text")
    some(bad)


@check
def nothing_unused():
    "every font, script, exported name and style rule is used; docs name the fonts that exist"
    site = ROOT / "site"; js = {f.name: f.read_text(encoding="utf-8") for f in site.glob("*.js")}; css = (site / "style.css").read_text(encoding="utf-8"); html = "".join((site / n).read_text(encoding="utf-8") for n in ("index.html", "match.html", "404.html", "about.html")); bad = []
    bad += [f"font {f.name}" for f in (site / "fonts").glob("*.woff2") if f.name not in css]
    bad += [f"font {n} is missing" for n in re.findall(r"fonts/([\w.-]+\.woff2)", css + html) if not (site / "fonts" / n).exists()]
    bad += [f"script {n}" for n in js if not re.search(rf"[\"'/]{re.escape(n)}", html + "".join(v for k, v in js.items() if k != n))]
    for n, t in js.items():
        for name in re.findall(r"^export (?:async )?(?:function|const|class) (\w+)", t, re.M):
            if len(re.findall(rf"\b{name}\b", "".join(js.values()))) < 2: bad.append(f"{n}: {name}")
    code = html + "".join(js.values()); parts = set(re.findall(r"[\w-]+", code))
    rules = re.sub(r"/\*.*?\*/|url\([^)]*\)|\{[^{}]*\}", " ", css, flags=re.S)
    for c in sorted(set(re.findall(r"\.(-?[a-zA-Z_][\w-]*)", rules))):
        if c not in parts and not any(re.search(rf"{re.escape(c[:k])}\$\{{", code) for k in range(3, len(c))): bad.append(f"style .{c}")
    fams = set(re.findall(r"@font-face\s*\{[^}]*font-family:\s*[\"']?([^\"';]+)", css)); bad += [f"font family {f}" for f in fams if len(re.findall(re.escape(f), css + "".join(js.values()))) < 2]
    docs = "".join((ROOT / n).read_text(encoding="utf-8") for n in ("DESIGN.md", "README.md", "PRODUCT.md")); bad += [f"DESIGN.md still describes {w}" for w in ("Archivo", "three stripes") if w in docs and w not in css]
    some(bad, "unused or out of date:", 12)


@check
def words_the_owner_banned():
    "no 'deep dive' and no 'How X can win' in anything the site or its data code can say"
    bad = []
    for f in [*(ROOT / "site").glob("*.js"), *(ROOT / "site").glob("[!_]*.html"), *(ROOT / "footy").glob("*.py"), *(ROOT / n for n in ("README.md", "PRODUCT.md", "DESIGN.md"))]:
        if f.name.count("_") < 2: bad += [f"{f.name}: {m[0]}" for m in re.finditer(r"deep[ -]dives?|\bHow [^\n.]{1,40} can (?:still )?win\b", f.read_text(encoding="utf-8"), re.I)]
    some(bad)


run_all(1)
