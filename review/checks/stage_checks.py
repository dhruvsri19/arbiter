"""python3 -m footy.stage: the published copy. Every own script, style and font address carries one version, which changes with any of them."""
import hashlib
from urllib.parse import urljoin, urlsplit, parse_qs
from kit import *

GENERATED = re.compile(r"_.*_.*\.html$")


def site(folder):
    """A small site from this tree: its real files, two match pages, all kinds of data files."""
    s = Path(folder) / "site"; shutil.copytree(ROOT / "site", s, ignore=lambda d, names: [n for n in names if GENERATED.search(n) or n == "data"])
    (s / "data/matches").mkdir(parents=True); page = (s / "match.html").read_text(encoding="utf-8")
    for n in ("E0_Arsenal_Ipswich", "CL_Lille_ŠK-Slovan-Bratislava"): (s / f"{n}.html").write_text(page.replace('<html lang="en">', f'<html lang="en" data-match="{n}">'), encoding="utf-8"); (s / f"data/matches/{n}.json").write_text('{"a":"style.css board.js"}')
    for n in ("home", "gameplans", "lineups", "predictions", "previews", "report", "sample", "sample_report"): (s / f"data/{n}.json").write_text('{"x":1}')
    return s


def stage(s, out, *more):
    r = subprocess.run([sys.executable, "-B", str(HERE / "offline.py"), str(ROOT), "footy.stage", str(out), "--site", str(s), *more], capture_output=True, text=True, cwd=ROOT, timeout=60); return r.returncode, r.stderr


def addresses(out):
    """[(file, address)] of everything the browser would load: tags, imports (also in-line and dynamic) and url()."""
    found = []
    for f in sorted(out.rglob("*")):
        if f.suffix not in (".html", ".js", ".css"): continue
        t = f.read_text(encoding="utf-8"); t = re.sub(r"/\*.*?\*/", "", t, flags=re.S) if f.suffix != ".html" else re.sub(r"<!--.*?-->", "", t, flags=re.S)
        rx = [r"<(?:script|link|img)\b[^>]*?\b(?:src|href)=[\"']([^\"']+)"] if f.suffix == ".html" else []
        rx += [r"\burl\(\s*[\"']?([^\"')]+)", r"@import\s+[\"']([^\"']+)"] if f.suffix != ".js" else []
        rx += [r"(?:^|[\s;}])(?:import|export)\b[^;\"'`]*?[\"'](\.[^\"']+)[\"']", r"\bimport\(\s*[\"'](\.[^\"']+)"] if f.suffix != ".css" else []
        found += [(f, u) for r in rx for u in re.findall(r, t) if not u.startswith(("http", "data:", "#"))]
    return found


def versions(out):
    """{path in the copy: version} and every problem on the way."""
    got, bad = {}, []
    for f, u in addresses(out):
        base = "/arbiter/" + str(f.relative_to(out)); path = urlsplit(urljoin(base, u)); inside = path.path.removeprefix("/arbiter/")
        if not (out / inside).is_file(): bad.append(f"{f.name} points to {u}, which is not there"); continue
        if not re.search(r"\.(js|css|woff2)$", inside): continue
        v = parse_qs(path.query).get("v")
        if not v or len(v) != 1 or len(v[0]) < 6: bad.append(f"{f.name}: no version on {u}"); continue
        got.setdefault(inside, set()).add(v[0])
    return got, bad


def tree(folder): return {str(f.relative_to(folder)): hashlib.sha1(f.read_bytes()).hexdigest() for f in folder.rglob("*") if f.is_file()}


class Staged:
    def __enter__(self):
        self.t = tempfile.TemporaryDirectory(); self.site = site(self.t.name); self.out = Path(self.t.name) / "out"; return self
    def __exit__(self, *a): self.t.cleanup()
    def run(self): code, err = stage(self.site, self.out); assert code == 0, f"exit {code}: {err.strip()[-200:]}"; got, bad = versions(self.out); some(bad); return got


@check
def S1_every_address():
    "every own js, css and font address has the version, in html, css, preloads and imports; 404.html too; files are otherwise the same"
    with Staged() as s:
        before = tree(s.site); got = s.run(); assert tree(s.site) == before, "it changed the site folder"
        want = {n for n in before if n.endswith((".js", ".css", ".woff2"))}; assert got.keys() == want, f"never addressed: {sorted(want - got.keys())}"
        assert len({v for vs in got.values() for v in vs}) == 1, f"more than one version: {got}"; v = next(iter(got["style.css"]))
        for n in before:
            f = s.out / n
            if not f.exists(): continue
            raw = f.read_bytes(); raw = raw.replace(f"?v={v}".encode(), b"") if f.suffix in (".html", ".js", ".css") else raw
            assert raw == (s.site / n).read_bytes(), f"{n} differs beyond the versions"
        for page in ("index.html", "match.html", "404.html", "E0_Arsenal_Ipswich.html"): assert f"?v={v}" in (s.out / page).read_text(encoding="utf-8"), page


@check
def S2_left_out():
    "no samples, no already-split data; everything a page needs is there"
    with Staged() as s:
        s.run(); have = set(tree(s.out)); assert not have & {f"data/{n}.json" for n in ("sample", "sample_report", "gameplans", "lineups", "predictions")}, sorted(have)
        assert {"data/home.json", "data/matches/E0_Arsenal_Ipswich.json", "404.html", "share.png", "icon.svg", "match.html"} <= have, sorted(have)


@check
def S3_changes_reach_everything():
    "a change in any one module, the style sheet or any font changes every address, also those of files that import it only indirectly; nothing else does"
    with Staged() as s:
        first = s.run(); assert s.run() == first, "the version changes without a change"
        (s.site / "data/home.json").write_text('{"x":2}'); assert s.run() == first, "new data alone changes the versions, so nothing is ever cached"
        for f in sorted([*s.site.glob("*.js"), s.site / "style.css", *(s.site / "fonts").glob("*.woff2")]):
            old = f.read_bytes(); f.write_bytes(old + (b"\n/* x */\n" if f.suffix != ".woff2" else b"\0")); now = s.run(); f.write_bytes(old)
            same = [n for n in first if now[n] == first[n]]; assert not same, f"after a change in {f.name}, unchanged addresses: {same}"


@check
def S4_replaces_the_old_copy():
    "a second run leaves nothing of the first behind"
    with Staged() as s:
        s.run(); (s.out / "E0_Old_Match.html").write_text("played"); (s.site / "E0_Arsenal_Ipswich.html").unlink(); s.run(); assert not list(s.out.glob("E0_*")), [f.name for f in s.out.glob("E0_*")]


@check
def S5_missing_files():
    "a missing script, style, font, imported module or whole site: exit 1 and a message, not a traceback"
    for n in ("home.js", "format.js", "style.css", "font"):
        with Staged() as s:
            f = sorted((s.site / "fonts").glob("*.woff2"))[0] if n == "font" else s.site / n; f.unlink(); code, err = stage(s.site, s.out); assert code == 1 and "Traceback" not in err and err.strip(), f"without {f.name}: exit {code}, {err.strip()[-150:]!r}"
    with tempfile.TemporaryDirectory() as t: code, err = stage(Path(t) / "nowhere", Path(t) / "out"); assert code == 1 and "Traceback" not in err, f"no site: exit {code} {err[-150:]}"


@check
def S6_does_not_eat_the_site():
    "OUT equal to, inside or around the site folder is refused, or at least loses nothing"
    for where in (lambda s: s, lambda s: s / "copy", lambda s: s.parent):
        with Staged() as s:
            before = tree(s.site); stage(s.site, where(s.site)); after = tree(s.site); lost = [n for n in before if after.get(n) != before[n]]; assert not lost, f"OUT={where(Path('site'))}: {len(lost)} files lost or changed"


run_all(4)
