"""The website in a real browser, on frozen data. Finds things by role, text and measurement, never by the project's class names.
Offline: crests are answered with a stub, every other outside request is blocked and reported."""
import asyncio, base64, datetime as dt, gzip, http.server, io, threading, time
from collections import Counter, defaultdict
from functools import partial
from urllib.parse import quote, unquote
from zoneinfo import ZoneInfo
import numpy as np
from PIL import Image
from playwright.async_api import async_playwright
from kit import *
from site_tree import build
from server import serve

LIB = (HERE / "page_lib.js").read_text()
TMP = tempfile.TemporaryDirectory(); SERVED, HOME, FILES, NOTES = build(TMP.name)
MATCHES = [(f["id"].replace("/", "-"), l, FILES[f["id"].replace("/", "-")]["fixture"]) for l in HOME["leagues"] for f in l["fixtures"]]
ENTRY = {f["id"].replace("/", "-"): f for l in HOME["leagues"] for f in l["fixtures"]}
ZONES = {"E0": "Europe/London", "SP1": "Europe/Madrid", "CL": "Europe/Paris"}
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
SCORE = re.compile(r"(?<![\d-])\d ?- ?\d(?![\d-])")
FAILS, PASSED, OVER = defaultdict(list), set(), defaultdict(lambda: [0, 0, 0])
ONLY = os.environ.get("ONLY", "")  # e.g. ONLY=E0_Tottenham to look at a few matches


# These checks are about a visitor who chose no favourite teams. The choosing, and the page with favourites, are in favourites_checks.py.
NO_TEAMS = 'try { if (localStorage.getItem("arbiter.teams") === null) localStorage.setItem("arbiter.teams", "[]"); } catch {}'


def expect(name, ok, detail=""):
    PASSED.add(name)
    if not ok: FAILS[name].append(str(detail))


def tidy(s): return re.sub(r"\s+", " ", re.sub(r"\s+%", "%", re.sub(r"[\u2012-\u2015\u2212]", "-", str(s).replace("\u2060", "").replace("\u2011", "-").replace("\u2019", "'")))).strip().lower()
def ist(code, f):
    if not f["time"]: return dt.date.fromisoformat(f["date"]), None
    t = dt.datetime.fromisoformat(f"{f['date']}T{f['time']}").replace(tzinfo=ZoneInfo(ZONES[code])).astimezone(ZoneInfo("Asia/Kolkata")); return t.date(), f"{t:%H:%M}"
long_day = lambda d: f"{d:%A} {d.day} {d:%B}"
nth = lambda n: f"{n}{'th' if n % 100 in (11, 12, 13) else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"
last_name = lambda s: re.sub(r"^([^\W\d_]+\.\s*)+", "", s) or s
pc = lambda f: whole([f["probs"][k] for k in ("home", "draw", "away")])

OFFICIAL = {m[k]["name"]: m[k]["crest"] for file in (HERE / "data/fd").glob("*_2026.json") for m in json.loads(file.read_text())["matches"] for k in ("homeTeam", "awayTeam") if m[k].get("crest")}
def official(team):
    """The crest football-data.org itself lists for this team, found without the project's table."""
    from footy_names import TEAMS
    from full_names import FULL
    short = {v: k for k, v in FULL.items()}.get(team, team); return OFFICIAL.get(TEAMS.get(short, short))


def lum(a): a = np.asarray(a, float) / 255; a = np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4); return a @ np.array([.2126, .7152, .0722])
def picture(b): return np.asarray(Image.open(io.BytesIO(b)).convert("RGB")).astype(float)


def low_contrast(img, inks):
    bad = []
    for k in inks:
        worst = 99
        for x0, y0, x1, y1 in k["lines"]:
            p = img[max(int(y0), 0):int(y1) + 1, max(int(x0), 0):int(x1) + 1].reshape(-1, 3)
            if not len(p): continue
            fg = np.array(k["c"][:3]) * k["c"][3] + p * (1 - k["c"][3]); a, b = lum(fg), lum(p); r = (np.maximum(a, b) + .05) / (np.minimum(a, b) + .05); worst = min(worst, np.percentile(r, 40 if k["pitch"] else 5))
        if worst < (3 if k["big"] else 4.5) - .05: bad.append((k["t"], round(float(worst), 2)))
    return bad


BARE = "*,*::before,*::after{color:transparent!important;-webkit-text-fill-color:transparent!important;text-shadow:none!important;caret-color:transparent!important} img,svg{visibility:hidden!important}"
async def bare(p, clip=None):
    """The page without its texts and pictures: what lies behind them."""
    s = await p.add_style_tag(content=BARE); b = await p.screenshot(full_page=True, **({"clip": clip} if clip else {})); await s.evaluate("(n) => n.remove()"); return picture(b)


async def contrast(p, where):
    inks = await p.evaluate("K.inks()"); bad = low_contrast(await bare(p), inks); expect("text contrast on what is really behind it: 4.5, or 3 from 24 px bold", not bad, f"{where}: {bad[:4]}")


async def layout(p, where):
    r = await p.evaluate("K.layout()")
    expect("no sideways scrolling", r["wide"] <= 0, f"{where}: {r['wide']} px too wide"); expect("no text beyond the edge", not r["off"], f"{where}: {r['off'][:3]}"); expect("no clipped or shortened text", not r["cut"], f"{where}: {r['cut'][:3]}")
    expect("no text over other text or a crest", not r["over"], f"{where}: {r['over'][:3]}"); expect("touch targets of at least 44 px", not r["small"], f"{where}: {r['small'][:4]}")


def common(where, text):
    expect("no stray values in the text", not re.search(r"\bundefined\b|\bnan\b|\bnull\b|\[object|infinity|\?\?", text), f"{where}: {re.findall(r'.{0,30}(?:undefined|nan|null|object|infinity).{0,20}', text)[:2]}")
    expect("words the owner banned", not re.search(r"deep[ -]dive|how [^.?]{2,45} can (still )?win", text), f"{where}: {re.findall(r'deep.dive|how [^.?]{2,45} can (?:still )?win', text)[:2]}")


def paint(img, box):
    """Left and right club colour and where the darkest place lies (0-100), along the top edge of a card, above its contents."""
    x0, y0, x1, _ = box; row = img[int(y0) + 5:int(y0) + 9, int(x0):int(x1)].mean(0); n = len(row); cut = lambda a, b: row[int(n * a):max(int(n * b), int(n * a) + 1)].mean(0)
    l = lum(row[int(n * .08):int(n * .92)]); k = max(n // 60, 1); l = np.convolve(l, np.ones(k) / k, "same")[k:-k]; return cut(.08, .1), cut(.9, .92), 8 + 84 * (float(np.argmin(l)) + k) / (n * .84), float(l.min())


async def main():
    server = serve(SERVED)
    root = f"http://127.0.0.1:{server.server_port}/"; base = root + "arbiter/"
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(); asked = {}

        async def context(width=1440, height=900, data=None, crests=True, **more):
            c = await browser.new_context(viewport={"width": width, "height": height}, **{"reduced_motion": "reduce", "timezone_id": "America/New_York", **more}); await c.add_init_script(LIB); await c.add_init_script(NO_TEAMS)
            async def route(r):
                u = r.request.url
                if u.startswith(root):
                    k = re.search(r"data/(home|matches/[^?]+)\.json", u); k = k and unquote(k[1])
                    if data and k in data:
                        v = data[k]
                        if v is None or v == 500: return await r.fulfill(status=v or 404, body="broken")
                        return await r.fulfill(status=200, content_type="application/json", body=v if isinstance(v, str) else json.dumps(v))
                    return await r.continue_()
                if u.startswith("https://crests.football-data.org/") and crests: return await r.fulfill(status=200, content_type="image/png", body=PNG)
                if not u.startswith("https://crests.football-data.org/"): expect("no request to any other site", False, u)
                return await r.abort()
            await c.route("**/*", route); return c

        async def opened(c, url, log=None, wait="h1"):
            p = await c.new_page(); log = [] if log is None else log
            p.on("console", lambda m: log.append(m.text) if m.type in ("error", "warning") else None); p.on("pageerror", lambda e: log.append(str(e)))
            await p.goto(base + url); await p.wait_for_function("(s) => [...document.querySelectorAll(s + ',[role=alert]')].some((n) => n.textContent.trim()) && !/^loading/i.test(document.querySelector('main')?.innerText.trim() ?? '')", arg=wait, timeout=9000)
            await p.evaluate("document.fonts.ready"); await p.wait_for_timeout(60); return p

        async def text(p, sel=None): return tidy(await p.evaluate("(s) => (s ? document.querySelector(s) : document.body).innerText", sel))
        async def pool(jobs, k=7):
            gate = asyncio.Semaphore(k)
            async def one(j):
                async with gate:
                    if len(FAILS["check ran"]) > 8: j.close(); return  # nothing opens: say so quickly
                    try: await j
                    except Exception as e: import traceback; expect("check ran", False, f"{type(e).__name__}: {str(e)[:220]} at {[x.strip() for x in traceback.format_exc().split(chr(10)) if 'site_checks.py' in x][-1:]}")
            await asyncio.gather(*map(one, jobs))

        wide, phone, tablet = await context(), await context(390, 844), await context(900, 1000)

        # ---------------------------------------------------------------- Home

        async def home(c, l, size):
            log = []; code = l["code"]; w = f"home {code} at {size}"; p = await opened(c, f"index.html#{code}", log); mine = {i: f for i, x, f in MATCHES if x is l}
            days = sorted({ist(code, f)[0] for f in mine.values()}); first = [x for x in await p.evaluate("K.cards().map(({ id, seen }) => [id, seen])") if x[1]]
            shown = {i for i, _ in first}; near = {i for i, f in mine.items() if ist(code, f)[0] in days[:2]}
            expect("home: the next match days are open; later ones are folded when there are many", near <= shown and (len(days) <= 4 or len(shown) < len(mine)), f"{w}: {len(shown)} of {len(mine)} shown, missing {sorted(near - shown)[:3]}")
            if len(shown) < len(mine):
                fold = await p.evaluate("""() => { const b = K.all("summary,button[aria-expanded]").filter((n) => K.seen(n) && /later|more|all/i.test(n.textContent))[0]; if (!b) return null; b.focus(); return b.textContent; }"""); n = [int(x) for x in re.findall(r"\d+", fold or "")]
                expect("home: the fold is a real control with the right count", fold and (not n or len(mine) - len(shown) in n), f"{w}: {fold!r}, {len(mine) - len(shown)} hidden"); await p.keyboard.press("Enter"); await p.wait_for_timeout(80)
            r = await p.evaluate("K.cards()"); ids = [x["id"] for x in r if x["seen"]]
            expect("home: every match once, also after opening the fold; the large one is not repeated", Counter(ids) == Counter(mine.keys()), f"{w}: missing {sorted(mine.keys() - set(ids))[:3]}, twice {[k for k, v in Counter(ids).items() if v > 1][:3]}, extra {sorted(set(ids) - mine.keys())[:3]}")
            nxt = [ENTRY[i] for i in mine][:10]; close = min(nxt, key=lambda e: abs(e["probs"]["home"] - e["probs"]["away"]))["id"].replace("/", "-")
            expect("home: the large match is the closest of the next ten", ids and ids[0] == close, f"{w}: {ids[:1]} want {close}")
            order = []
            for x in r:
                i = x["id"]; f = mine.get(i)
                if not f: continue
                e = ENTRY[i]; t = tidy(re.sub(r"(?i)updated[^\n]*", "", x["text"])); day, hour = ist(code, f); hero = i == close; n = f"{w} {i}"
                expect("card: the question and the fact behind it", tidy(e["question"]) in t and tidy(e["headline"]) in t, f"{n}: {t[:260]}")
                body = t.replace(tidy(e["headline"]), " ").replace(tidy(e["question"]), " "); got = re.findall(r"(\d+)%", body); want = [str(v) for v in pc(f)]
                expect("card: win, draw, win percentages, in order, adding to 100", len(got) >= 3 and all(got[k] == want[k % 3] for k in range(len(got))) and len(got) % 3 == 0, f"{n}: {got} want {want}")
                expect("card: kick-off in IST", not hour or (hour in body and "ist" in body), f"{n}: want {hour} IST in {body[:160]}")
                dated = [h for h in x["day"] if re.search(r"day \d+ [A-Z]", h)][-1:]; said = f"{body} {tidy(' '.join(dated))}"; expect("card: its Indian date is on the card or in the heading above it", tidy(long_day(day)) in said or f"{day.day} {day:%b}".lower() in said, f"{n}: want {long_day(day)}; heading {dated}")
                expect("card: both official crests", None not in (official(f["home"]), official(f["away"])) and [c for c in x["crests"]][:2] == [official(f["home"]), official(f["away"])], f"{n}: {x['crests']}")
                expect("card: both clubs named", tidy(f["home"]) in t and tidy(f["away"]) in t, f"{n}: {body[:120]}")
                expect("home: no predicted score, on screen or for screen readers", not SCORE.search(body) and "likely score" not in body and not SCORE.search(tidy(x["aria"]).replace(tidy(e["headline"]), "").replace(tidy(e["question"]), "")), f"{n}: {SCORE.findall(body)} {body[:120]}")
                if not hero: order.append((day, hour or "~"))
            expect("home: matches in the order they are played", order == sorted(order), w)
            t = await text(p); common(w, t); left = t
            for e in ENTRY.values(): left = left.replace(tidy(e["headline"]), " ").replace(tidy(e["question"]), " ")
            expect("home: no predicted score, on screen or for screen readers", not SCORE.search(left), f"{w}: {[left[max(m.start() - 40, 0):m.end() + 20] for m in SCORE.finditer(left)][:2]}")
            expect("home: no small print, one link to the About page", not re.search(r"how far to trust|updated|unofficial|openfootball|bookmakers managed", t) and await p.locator("footer a[href='about.html']").count() == 1, w)
            nav = await p.evaluate("""(names) => names.map((n) => { const b = K.all("a,button,[role=tab]").find((x) => K.tidy(x.textContent) === n); return b ? [b.getAttribute("aria-current"), b.getAttribute("aria-selected"), b.getAttribute("aria-pressed")].some((v) => v && v !== "false") : null; })""", [tidy(x["name"]) for x in HOME["leagues"]])
            expect("home: the three competitions, the open one marked", nav == [x is l for x in HOME["leagues"]], f"{w}: {nav}")
            head = await p.evaluate("""() => [K.all("h1,h2,h3,h4").filter((h) => h.checkVisibility()).map((h) => +h.tagName[1]), K.all("a,button,summary").filter((b) => K.seen(b) && !(b.textContent.trim() || b.getAttribute("aria-label"))).length, K.all("img:not([alt])").length, K.all("main").length]""")
            expect("headings: one h1, no level skipped; controls and pictures named; one main", head[0].count(1) == 1 and all(b - a <= 1 for a, b in zip(head[0], head[0][1:])) and head[1:] == [0, 0, 1], f"{w}: {head}")
            await layout(p, w); await contrast(p, w)
            boxes = await p.evaluate("K.cards().filter((c) => c.seen).map((c) => [c.id, K.box(K.field(c.root)), [...new Set(K.all('*', c.root).filter((n) => /^\\d+\\s*%$/.test(n.textContent.trim()) && !n.children.length).map((n) => parseFloat(getComputedStyle(n).fontSize)))], K.all('img', c.root).slice(0, 1).map(K.box)[0]])"); img = await bare(p)
            colours = {}
            for i, q, sizes, disc in boxes:
                f = mine.get(i)
                if not f: continue
                a, b, dark, low = paint(img, q); h, d, _ = pc(f); m = h + d / 2; n = f"{w} {i}"; colours[f["home"]], colours[f["away"] + " (away)"] = a, b
                expect("card: a dark band whose place follows the draw", low < .02 and abs(dark - min(max(m, 8), 92)) <= 14, f"{n}: darkest at {dark:.0f}, draw is around {m:.0f}, brightness {low:.3f}")
                if max(h, 100 - h - d) < 65: expect("card: two club colours that can be told apart", np.linalg.norm(a - b) >= 45 and min(max(a), max(b)) > 35, f"{n}: {a.round()} {b.round()}")
                expect("card: large numerals", sizes and max(sizes) >= 36, f"{n}: {sizes}")
                if disc: y, x = int((disc[1] + disc[3]) / 2), int((disc[0] + disc[2]) / 2); expect("white disc behind the crest", img[min(y, len(img) - 1), x].min() > 240, f"{n}: {img[min(y, len(img) - 1), x]}")
            expect("cards differ from each other", len({tuple((v // 24).astype(int)) for k, v in colours.items() if "away" not in k}) >= min(6, len(mine) // 2), f"{w}: {len(colours)} clubs")
            expect("near-black page", lum(img[-3:, :20]).max() < .02, f"{w}: {img[-2, 5]}"); expect("pages open without errors", not log, f"{w}: {log[:2]}"); await p.close()
        leagues = HOME["leagues"]

        # ---------------------------------------------------------------- The match page

        def wanted(i):
            """[(what, text)] that must be readable on the match page."""
            m = FILES[i]; P, L, f = m["plan"], m["lineup"], m["fixture"]; out = [("question", P["question"]), ("headline", P["headline"])]
            for t in P["teams"]:
                out += [("problems", q[k]) for q in t["problems"] for k in ("title", "text", "evidence")] + ([("how opponents stopped them", t["beaten_by"][k]) for k in ("text", "evidence")] if t["beaten_by"] else [])
                out += [("reasons", q[k]) for q in t["plan"] for k in ("title", "text", "evidence")] + [("reasons, corners and first half", o[k]) for o in t["tactics"]["instructions"] if o["phase"] in ("Corners", "First half") for k in ("do", "because")]
            for t in (L or {"teams": []})["teams"]:
                if not t: continue
                out += [("formation", t["formation"])] + [("lineup advice", a[k]) for a in t["advice"] for k in ("title", "text", "evidence")] + [("close calls", last_name(c[k])) for c in t["contests"] for k in ("pick", "other")] + [("probably missing", last_name(a["name"])) for a in t["absent"]] + [("news", last_name(n["name"])) for n in t["news"]]
            e = f["form_effect"]; g = f["expected_goals"]; out += [("model", f"{g[s]:.1f}") for s in ("home", "away")] + [("form effect", f"{e['without'][s]:.2f}") for s in ("home", "away")] + [("last meetings", f"{m['home_goals']}-{m['away_goals']}") for m in f["head_to_head"] or []]
            return out

        SITS = [("Line-ups", None, None), ("{h} on the ball", "With the ball", "Without the ball"), ("{a} on the ball", "Without the ball", "With the ball"), ("After half-time",) * 3, ("{h} ahead", "If ahead", "If behind"), ("{a} ahead", "If behind", "If ahead")]

        async def board(p, i, size, words):
            m = FILES[i]; f, P = m["fixture"], m["plan"]; teams = [t for t in (m["lineup"] or {"teams": []})["teams"]]; people = [[last_name(q["name"]) for q in t["players"]] if t else [] for t in teams] or [[], []]; every = people[0] + people[1]; full_names = [q["name"] for t in teams if t for q in t["players"]]; before = None
            for k, (label, hp, ap) in enumerate(SITS):
                label = label.format(h=f["home"], a=f["away"]); w = f"{i}, {label}, at {size}"
                got = await p.evaluate("""([label, names, extra]) => { const b = K.button(label); if (!b) return null; b.click(); const P = K.board(names, extra); return [K.on(b), K.buttons().filter((x) => K.on(x) && !x.matches("[role=tab]") && x.parentElement === b.parentElement).length, P]; }""", [label, every, full_names])
                expect("board: a button for each moment", got, w)
                if not got: continue
                expect("board: the chosen moment is marked, alone", got[0] and got[1] <= 1, w); b = got[2]; expect("board: found, with both elevens", b, w)
                if not b: continue
                x0, y0, x1, y1 = b["box"]; D, N = b["dots"], b["labels"]; OVER[size][0] += 1
                expect("board: eleven dots for each side", len(D) == len(every), f"{w}: {len(D)} dots, want {len(every)}"); out = [(round(d["x"] - x0), round(d["y"] - y0)) for d in D if d["x"] - d["r"] < x0 - 1.5 or d["x"] + d["r"] > x1 + 1.5 or d["y"] - d["r"] < y0 - 1.5 or d["y"] + d["r"] > y1 + 1.5]; expect("board: every dot on the pitch", not out, f"{w}: {out[:3]}")
                near = [1 for a in range(len(D)) for c in range(a) if ((D[a]["x"] - D[c]["x"]) ** 2 + (D[a]["y"] - D[c]["y"]) ** 2) ** .5 < D[a]["r"] + D[c]["r"] - .7]; expect("board: no dots on top of each other", not near, f"{w}: {len(near)} pairs")
                hit = [(a["t"], c["t"]) for q, a in enumerate(N) for c in N[:q] if min(a["b"][2], c["b"][2]) - max(a["b"][0], c["b"][0]) > 1.5 and min(a["b"][3], c["b"][3]) - max(a["b"][1], c["b"][1]) > 1.5]; expect("board: no two names overlap, in any moment", not hit, f"{w}: {hit[:3]}")
                cut = [a["t"] for a in N if a["b"][0] < x0 - 1 or a["b"][2] > x1 + 1 or a["b"][1] < y0 - 1 or a["b"][3] > y1 + 1 or a["cut"]]; expect("board: names stay on the pitch, on one line", not cut, f"{w}: {cut[:3]}")
                OVER[size][1] += any(a["b"][0] + 2 < d["x"] + d["r"] and a["b"][2] - 2 > d["x"] - d["r"] and a["b"][1] + 2 < d["y"] + d["r"] and a["b"][3] - 2 > d["y"] - d["r"] for a in N for d in D)
                known = Counter(tidy(a["t"]) for a in N); whole_ = [[tidy(q["name"]) for q in t["players"]] if t else [] for t in teams] or [[], []]; sides = [sum(tidy(n) in known or z in known for n, z in zip(s, full_)) for s, full_ in zip(people, whole_)]; expect("board: at least one side's names are shown, both on a wide screen", max(sides) >= min(11, max(map(len, people))) - 0 and (size < 1024 or sides == [len(s) for s in people]), f"{w}: {sides}")
                spots = sorted((round(d["x"] - x0), round(d["y"] - y0)) for d in D); expect("board: every moment moves the players", spots != before or not D, w); before = spots
                if k == 0 and all(people): expect("board: the sides differ in colour", len({d["c"] for d in D if d["c"] != "rgba(0, 0, 0, 0)"}) >= 2, f"{w}: {Counter(d['c'] for d in D)}")
                for s, phase in enumerate((hp, ap)):
                    o = next((o for o in P["teams"][s]["tactics"]["instructions"] if o["phase"] == phase), None) if phase else {"do": P["teams"][s]["tactics"]["approach"]["name"], "because": P["teams"][s]["tactics"]["approach"]["text"], "evidence": ""}
                    if o: words.append((s, label, tidy(o["do"]), tidy(o["because"]), tidy(o["evidence"] or "")))
                doc = await p.evaluate("""() => { const T = K.texts(); return [document.body.textContent, T.map((t) => [(t.n.closest("p,li,h2,h3,h4,dd,strong,div") ?? t.n).textContent, t.lines[0]])]; }"""); page = tidy(doc[0]); find = lambda s: next((q for t, q in doc[1] if tidy(t) == s), None)
                for s, lab, do, why, proof in words[-2:] if (hp or k == 0) else []:
                    expect("board: each side's order, with reason and evidence", do in page and why in page and proof in page and find(do), f"{w}: {[x[:70] for x in (do, why, proof) if x not in page] or do}")
                both = [find(x[2]) for x in words[-2:] if x[1] == label]
                if len(both) == 2 and all(both) and words[-1][2] != words[-2][2]: expect("board: home's order first, or on the left", both[0][0] < both[1][0] - 50 or both[0][1] < both[1][1] - 5, f"{w}: {both}")

        async def ten(p, i):
            P = FILES[i]["plan"]; n = [len(t["last_matches"]) for t in P["teams"]]
            r = await p.evaluate("""(n) => { const b = K.ten(), out = [b.map((x) => K.tidy(x.textContent + " | " + (x.getAttribute("aria-label") ?? "")))]; if (b.length !== n[0] + n[1]) return out;
              [b.slice(0, n[0]), b.slice(n[0])].forEach((g, k, both) => { const other = both[1 - k][0]; let r = g[0]; while (r.parentElement && !r.parentElement.contains(other)) r = r.parentElement; out.push(g.map((x) => { x.click(); return [K.on(x), g.filter(K.on).length, r.innerText]; })); }); return out; }""", n)
            expect("last ten: a button for each match of both sides", len(r) == 3, f"{i}: {len(r[0])} buttons, want {n}")
            if len(r) != 3: return
            for k, t in enumerate(P["teams"]):
                ms = t["last_matches"]; want = [f"{m['goals_for']}-{m['goals_against']}" for m in ms]; labels = [re.sub(r" ?- ?", "-", tidy(x)) for x in (r[0][:n[0]] if k == 0 else r[0][n[0]:])]; fit = lambda ms: all(f"{m['goals_for']}-{m['goals_against']}" in x for m, x in zip(ms, labels)); run = ms if fit(ms) else ms[::-1]
                expect("last ten: the right scores, in order of play", fit(run), f"{i} {t['name']}: {labels} want {want}")
                for m, (on, many, story) in zip(run, r[1 + k]):
                    s = tidy(story); d = dt.date.fromisoformat(m["date"]); expect("last ten: a tap tells that match's story", on and many == 1 and tidy(m["verdict"]) in s and tidy(m["why"]) in s and tidy(m["opponent"]) in s and f"{d.day} {d:%b}".lower() in s, f"{i} {t['name']} {m['date']}: marked {on} ({many}); {[x for x in (m['verdict'], m['why'], m['opponent']) if tidy(x) not in s]}")

        def score_part(i, t, w):
            f = FILES[i]["fixture"]; k = f["likely_score"]; t = tidy(t)
            expect("likely score: the score itself", re.search(rf"(?<!\d){k['home']}\s*(-|–|to|:)?\s*{k['away']}(?!\d|%)", t), f"{w}: want {k['home']}-{k['away']} in {t[:200]}")
            expect("likely score: the likeliest scores with their chances", all(re.search(rf"(?<!\d){s['home']} ?- ?{s['away']}(?!\d)", t) and f"{int(100 * s['prob'] + .5)}%" in t for s in f["top_scores"]), f"{w}: {f['top_scores']}")
            M = f["score_map"]; need = Counter(f"{int(100 * M[a][b] + .5)}" for a in range(5) for b in range(5) if M[a][b] >= .015); have = Counter(re.findall(r"(\d+) ?%", t)); less = need - have; expect("likely score: the map shows the model's own chances", not less, f"{w}: missing {dict(less)}")
            top = f["top_scores"][0]; other = (top["home"], top["away"]) != (k["home"], k["away"]); lines = re.split(r"(?<=[.!?])\s+", t); has = lambda q, z: re.search(rf"(?<!\d){z['home']} ?- ?{z['away']}(?!\d)", q)
            result = "draw" if k["home"] == k["away"] else tidy(f["home"] if k["home"] > k["away"] else f["away"]) + " win"; same = int(100 * top["prob"] + .5) == int(100 * k["prob"] + .5)
            expect("likely score: why it was picked", any(result in q and has(q, k) for q in lines) and (not other or any(has(q, top) and re.search(r"as likely" if same else r"likelier|more likely", q) for q in lines)), f"{w}: want '{result}' with {k['home']}-{k['away']}{', and that ' + str(top['home']) + '-' + str(top['away']) + (' is as likely' if same else ' is likelier') if other else ''} in {t[:300]}")

        async def match(c, i, l, f, size):
            log = []; w = f"{i} at {size}"; p = await opened(c, f"{quote(i)}.html", log); P = FILES[i]["plan"]; day, hour = ist(l["code"], f); k = f["likely_score"]
            title = await p.title(); top = await p.evaluate("""() => { const b = K.tabs()[0] ?? K.button("Line-ups"); const y = b ? K.box(b)[1] : 900; return [K.flow(K.texts().filter((t) => t.lines[0][3] <= y)), K.all("img").filter((n) => K.seen(n) && K.box(n)[3] <= y).map((n) => n.src), K.all("h1").map((h) => h.innerText)]; }"""); t = tidy(top[0]); body = t.replace(tidy(P["headline"]), " ").replace(tidy(P["question"]), " ")
            expect("match, top: question, fact, clubs, percentages, time and date in IST", all(tidy(x) in t for x in (P["question"], P["headline"], f["home"], f["away"], l["name"])) and re.findall(r"(\d+) ?%", body)[:3] == [str(v) for v in pc(f)] and hour in body and "ist" in body and f"{day.day} {day:%b}".lower() in body, f"{w}: {t[:300]}")
            expect("match, top: official crests", top[1][:2] == [official(f["home"]), official(f["away"])], f"{w}: {top[1][:3]}"); expect("the likely score is not at the top, in the title or in the h1", not SCORE.search(body) and not SCORE.search(tidy(title).replace(tidy(P["question"]), "")) and f["home"] in title and f["away"] in title and len(top[2]) == 1, f"{w}: {title} | {SCORE.findall(body)} | h1 {top[2]}")
            tabs = await p.evaluate("K.tabs().map((t) => [t.textContent.trim(), t.getAttribute('aria-selected')])")
            await p.evaluate("K.open()"); words = []; whole_page = ""
            if size >= 900: expect("from 900 px: sections, no tabs", not tabs, f"{w}: {tabs}")
            else:
                expect("on a phone: four tabs, the plan first", [tidy(x[0]) for x in tabs] == ["plan", "likely score", "last ten", "team news"] and [x[1] for x in tabs] == ["true", "false", "false", "false"], f"{w}: {tabs}")
                left = await text(p, "main") if await p.query_selector("main") else await text(p)
                for s in sorted({tidy(x) for x in re.findall(r'"((?:[^"\\]|\\.)*)"', json.dumps(P, ensure_ascii=False)) if len(x) > 12}, key=len, reverse=True): left = left.replace(s, " ")
                if tabs: expect("on a phone: the plan does not show the predicted score", not re.search(rf"(?<!\d){k['home']} ?- ?{k['away']}(?!\d)", left), f"{w}: {SCORE.findall(left)}")
            await board(p, i, size, words)
            if size == 900: await p.close(); return
            if size >= 900:
                whole_page = tidy(await p.evaluate("(K.open(), document.body.innerText)")); common(w, whole_page)
                missing = [(a, b) for a, b in wanted(i) if tidy(b) not in whole_page and not (a == "last meetings" and tidy(b).replace("-", " - ") in whole_page)]
                for a in dict.fromkeys(a for a, _ in wanted(i)): expect(f"still there: {a}", not [b for x, b in missing if x == a], f"{w}: {[b[:90] for x, b in missing if x == a][:2]}")
                side = tidy(await p.evaluate("K.part(/side by side/i)?.innerText ?? ''")); got = re.findall(r"(\d+(?:\.\d)?%?) (\d+(?:st|nd|rd|th))\b", side)  # home's number, away's number, row by row
                for k, s in enumerate(("home", "away")):
                    have = list(got[k::2]); lost = []; V = lambda x: 100 * x[s]["value"] if x["key"] == "shot_share" else x[s]["value"]
                    fits = lambda x: [g for g in have if g[1] == nth(x[s]["rank"]) and g[0].endswith("%") == (x["key"] == "shot_share") and abs(float(g[0].strip("%")) - V(x)) <= (.51 if x["key"] == "shot_share" else .051)]
                    for x in sorted(P["duels"], key=lambda x: len(set(fits(x)))):  # a value on the edge of rounding may be shown either way, so the unambiguous ones choose first
                        near = fits(x); have.remove(near[0]) if near else lost.append(f"{x['label']}: {V(x):.2f} {nth(x[s]['rank'])}")
                    expect("still there: duels, each side's value with its league rank, in its own column", not lost and len(got) % 2 == 0, f"{w} {f[s]}: {lost[:3]} not among {got[k::2]}")
                r = await p.evaluate("""() => { const s = K.part(/likely score/i), P = document.querySelector("[data-found-pitch]"); return s && [s.innerText, K.box(s)[1], P ? K.box(P)[3] : 0]; }"""); expect("a 'Likely score' section below the board", r and r[1] > r[2] - 1, f"{w}: {r and r[1:]}")
                if r: score_part(i, r[0], w)
                await ten(p, i)
                for t in (FILES[i]["lineup"] or {"teams": []})["teams"]:
                    if t and t["confidence"] == "low": expect("a guess on little evidence says so", re.search(r"too little|weak|not enough|little to go on|only one match|few", whole_page), f"{w} {t['name']}")
                    if t and t["news_as_of"]: d = dt.date.fromisoformat(t["news_as_of"]); expect("news says how old it is, and who is out, in doubt or back", re.search(rf"{d.day} {d:%b}", whole_page, re.I) and all({"out": "out", "doubt": "doubt", "back": "back"}[n["status"]] in whole_page for n in t["news"]), f"{w} {t['name']} {d}")
            elif len(tabs) == 4:
                panel = await p.evaluate("(K.tabs()[1].click(), K.open(), document.getElementById(K.tabs()[1].getAttribute('aria-controls'))?.innerText ?? '')"); score_part(i, panel, w + ", its tab"); t = tidy(panel); e = f["expected_goals"]
                expect("likely score: the same tab explains what the model expects from each side", any("expect" in q and all(re.search(rf"(?<![\d.])(?:{e[s]:.1f}|{e[s] + 1e-9:.1f})(?!\d)", q) for s in ("home", "away")) for q in re.split(r"(?<=[.!?])\s+", t)), f"{w}: {t[-300:]}")
            expect("pages open without errors", not log, f"{w}: {log[:2]}"); await p.close()

        jobs = [x for x in MATCHES if ONLY in x[0]]
        await pool([home(c, l, s) for l in leagues for c, s in ((wide, 1440), (phone, 390))] if not ONLY else [], 4)
        await pool([match(c, *x, s) for c, s in ((wide, 1440), (phone, 390), (tablet, 900)) for x in jobs])
        expect("all 63 matches", len(MATCHES) == len(FILES) == 63)

        # ---------------------------------------------------------------- Hard cases at every width

        def edit(fn, i="E0_Aston-Villa_Leeds"): d = json.loads(json.dumps(FILES[i])); fn(d); return d
        def unknown(d):
            d["fixture"]["home"] = "Atlantis Rovers"
            for part in (d["plan"], d["lineup"]):
                if part: part["teams"][0]["name"] = "Atlantis Rovers"
        def nothing(*names):
            def f(d):
                for n in names: d[n] = None
            return f
        def no_time(d): d["fixture"]["time"] = None
        def one_side(d): d["lineup"]["teams"][1] = None
        def young(d): [d["fixture"].update({k: None}) for k in ("form_effect", "score_map", "top_scores", "head_to_head")]
        def quiet(d):
            for t in d["lineup"]["teams"]: t["news"], t["news_as_of"], t["absent"], t["advice"], t["contests"] = [], None, [], [], []
        def bare_rows(d):
            for t in d["plan"]["teams"]:
                for m in t["last_matches"][:2]: m.update({k: None for k in ("xg_for", "xg_against", "shots_for", "shots_against", "half_for", "half_against")})
                t["problems"], t["beaten_by"], t["last_matches"] = [], None, t["last_matches"][:3]
        V = "E0_Aston-Villa_Leeds"; CASES = {"no plan": nothing("plan"), "no lineup": nothing("lineup"), "neither": nothing("plan", "lineup"), "one lineup": one_side, "unknown club": unknown, "no kickoff": no_time, "no score map or form": young, "no news yet": quiet, "little history": bare_rows}
        long_ = sorted(MATCHES, key=lambda x: -max(len(x[2]["home"]), len(x[2]["away"]))); reds = [i for i, _, f in MATCHES if {f["home"], f["away"]} <= {"Man Utd", "Liverpool", "Sunderland", "Brentford", "Arsenal", "Bournemouth", "Nottingham Forest"}]; pale = [i for i, _, f in MATCHES if {f["home"], f["away"]} & {"Villarreal", "Dortmund", "AEK", "Real Madrid", "Fulham"}]
        SAMPLE = list(dict.fromkeys([long_[0][0], long_[1][0], *reds[:1], *pale[:2], max(MATCHES, key=lambda x: max(x[2]["probs"].values()))[0], next(i for i, l, f in MATCHES if ist(l["code"], f)[0].isoformat() != f["date"])]))
        WIDTHS = (320, 390, 768, 900, 1024, 1440, 1920)

        async def states(p, where, each):
            """Calls each(where) for the page as it opens and for every tab."""
            await p.evaluate("K.open()"); n = await p.evaluate("K.tabs().length")
            for k in range(max(n, 1)):
                if n: await p.evaluate("(k) => K.tabs()[k].click()", k); await p.evaluate("K.open()"); await p.wait_for_timeout(60)
                await each(f"{where}, tab {k + 1}" if n else where)

        ALL_NAMES = lambda i: [last_name(q["name"]) for t in (FILES[i]["lineup"] or {"teams": []})["teams"] if t for q in t["players"]]
        async def wide_enough(i, size, case=None):
            c = await context(size, 900, data={f"matches/{i}": edit(CASES[case], i)} if case else None); log = []; w = f"{i}{f', {case},' if case else ''} at {size}"; p = await opened(c, f"{quote(i)}.html", log)
            await p.evaluate("(n) => { K.pitch(n); }", ALL_NAMES(i)); tabs = await p.evaluate("K.tabs().length"); expect("tabs below 900 px, sections from 900 px", (tabs == 4) == (size < 900) or case and tabs > 0 and size < 900, f"{w}: {tabs} tabs")
            async def each(where):
                await layout(p, where)
                if size in (390, 1440): await contrast(p, where)
                t = await text(p); common(where, t); expect("no control that does nothing, no empty section", not await p.evaluate("""() => K.all("[role=tabpanel],section").filter((s) => K.seen(s) && !s.innerText.trim() && !K.all("img,svg", s).length).length"""), where)
            await states(p, w, each)
            if case:
                t = await p.evaluate("(K.open(), document.body.textContent)"); t = tidy(t); f = edit(CASES[case], i)["fixture"]
                expect(f"missing data: {case}", all(tidy(x) in t for x in (f["home"], f["away"])) and all(f"{v}%" in t for v in pc(f)) and not (case == "no kickoff" and re.search(r"\d\d:\d\d ist", t.split("updated")[0])) and not (case in ("no plan", "neither") and tidy(FILES[i]["plan"]["question"]) in t), f"{w}: {t[:200]}")
            expect("pages open without errors", not log, f"{w}: {log[:2]}"); await c.close()
        async def home_width(l, size):
            c = await context(size, 900); p = await opened(c, f"index.html#{l['code']}"); await p.evaluate("K.open()"); await layout(p, f"home {l['code']} at {size}"); await c.close()
        async def page_width(u, size):
            c = await context(size, 900); p = await opened(c, u); await layout(p, f"{u} at {size}"); await contrast(p, f"{u} at {size}"); await c.close()
        if not ONLY: await pool([wide_enough(i, s) for i in SAMPLE for s in WIDTHS] + [wide_enough(V, s, c) for c in CASES for s in (320, 390, 1440)] + [home_width(l, s) for l in leagues for s in WIDTHS if s not in (390, 1440)] + [page_width(u, s) for u in ("404.html", "match.html?m=E0_Nobody_Here") for s in (320, 1440)], 8)

        # ---------------------------------------------------------------- Home with odd data, failures, text as text

        def front(fn): d = json.loads(json.dumps(HOME)); fn(d); return {"home": d}
        async def home_case(name, data, url, test, size=390, crests=True):
            c = await context(size, 844, data=data, crests=crests); log = []; p = await opened(c, url, log); await p.wait_for_timeout(120); await p.evaluate("K.open()"); t = await text(p); ok, why = await test(p, t); common(name, t); await layout(p, name)
            errors = [x for x in log if "Failed to load resource" not in x and not await p.evaluate("K.all('[role=alert]').length")]; expect(name, ok and not errors, f"{why} {errors[:1]} {t[:220]!r}"); await c.close()
        def no_plans(d): [[f.pop(k) for k in ("headline", "question")] for l in d["leagues"] for f in l["fixtures"]]
        def one_without(d): [d["leagues"][0]["fixtures"][k].pop(x) for x in ("headline", "question") for k in (0, 5)]
        def empty(d): d["leagues"][1]["fixtures"] = []
        def all_empty(d): [l.update(fixtures=[]) for l in d["leagues"]]
        def single(d): d["leagues"][0]["fixtures"] = d["leagues"][0]["fixtures"][:1]
        def no_hours(d): [f.update(time=None) for f in d["leagues"][0]["fixtures"]]
        def strangers(d): [f.update(home="Atlantis Rovers", away="Really Quite Long Named Wanderers") for f in d["leagues"][0]["fixtures"][:3]]
        def young_site(d): [l.update(backtest=None, track_record=None) for l in d["leagues"]]
        E = len(leagues[0]["fixtures"]); alert = "K.all('[role=alert]').length"
        async def t_all(p, t):
            r = await p.evaluate("K.cards()"); mine = [x for x in r if x["id"].startswith("E0_")]; bad = [x["id"] for x in mine if len(re.findall(r"\d+\s*%", x["text"])) < 3 or "?" in x["text"]]; return len(mine) == E and not bad, f"{len(mine)} cards, {bad[:2]}"
        async def t_some(p, t):
            r = {x["id"]: tidy(x["text"]) for x in await p.evaluate("K.cards()")}; a = r.get(MATCHES[0][0], ""); return len(r) == E and "?" not in a and "%" in a and len(re.sub(r"[^a-z ]", "", a)) > 40, f"{len(r)} cards; {a[:200]}"
        async def t_none(p, t): return "la liga" in t and re.search(r"\bno\b|nothing|none", t) and not await p.evaluate("K.cards().length"), "should say there are no matches"
        async def t_nothing(p, t): return re.search(r"\bno\b|nothing|none", t) and not await p.evaluate("K.cards().length"), ""
        async def t_single(p, t): return await p.evaluate("K.cards().length") == 1, await p.evaluate("K.cards().length")
        async def t_hours(p, t): r = await p.evaluate("K.cards()"); return len(r) == E and not any(re.search(r"\d\d:\d\d", re.sub(r"(?i)updated[^\n]*", "", x["text"])) for x in r), [x["text"][:60] for x in r[:1]]
        async def t_strange(p, t): return t.count("atlantis rovers") >= 3 and await p.evaluate("K.cards().length") == E, t.count("atlantis rovers")
        async def t_alert(p, t): return await p.evaluate(alert) >= 1 and re.search(r"again|reload", t), "want a message and a way to try again"
        async def t_gone(p, t): return re.search(r"not on the list|no such|played|not found|nothing at", t) and await p.evaluate("K.all('a[href]').some((a) => /index\\.html|arbiter\\/$/.test(a.href.split('#')[0].split('?')[0]))"), "want a message and a way home"
        async def t_nocrest(p, t): return not await p.evaluate("K.all('img').filter((i) => K.seen(i) && !i.naturalWidth).length") and "leeds" in t, "a broken picture is shown"
        evil = '<img src=x onerror="window.hacked=1"><b>'
        def poison(o, k=None):
            if isinstance(o, dict): return {a: poison(b, a) for a, b in o.items()}
            if isinstance(o, list): return [poison(b, k) for b in o]
            return evil + o if isinstance(o, str) and k in ("headline", "question", "title", "text", "evidence", "do", "because", "verdict", "why", "reason", "name", "opponent", "label", "pick", "other", "formation", "last_matches_label", "home", "away") else o
        async def evil_page(name, data, url):
            c = await context(1440, 900, data=data); p = await opened(c, url); await p.wait_for_timeout(200); r = await p.evaluate("[!!window.hacked, K.all('main b, main img').filter((n) => n.tagName === 'B' || /\\/x$/.test(n.src)).length, document.body.innerText.includes('<img src=x')]"); expect("texts from the data only ever go in as text", r == [False, 0, True], f"{name}: {r}"); await c.close()
        F = f"matches/{V}"
        if not ONLY: await pool([home_case("home without any plan: every card, no question", front(no_plans), "index.html#E0", t_all), home_case("home with two plans missing: a neutral line instead", front(one_without), "index.html#E0", t_some), home_case("a league without matches", front(empty), "index.html#SP1", t_none), home_case("no matches at all", front(all_empty), "index.html", t_nothing), home_case("a single match", front(single), "index.html#E0", t_single),
              home_case("kick-off times not known yet", front(no_hours), "index.html#E0", t_hours), home_case("unknown clubs with long names", front(strangers), "index.html#E0", t_strange, 320), home_case("no backtest yet", front(young_site), "index.html#E0", lambda p, t: t_single_ok(p, E)),
              home_case("home.json missing", {"home": None}, "index.html", t_alert), home_case("home.json damaged", {"home": "{ half"}, "index.html", t_alert), home_case("server error", {"home": 500}, "index.html", t_alert), home_case("match file damaged", {F: "{ half"}, f"{V}.html", t_alert), home_case("server error on a match", {F: 500}, f"{V}.html", t_alert),
              home_case("a match that is over", {F: None}, f"{V}.html", t_gone), home_case("an unknown match", None, "match.html?m=E0_Nobody_Here", t_gone), home_case("a match address that points elsewhere", None, "match.html?m=../home", t_gone), home_case("an address with another site in it", None, "match.html?m=https%3A%2F%2Fevil.example%2Fx", t_gone), home_case("no match named", None, "match.html", t_gone),
              home_case("crests that do not load, match", None, f"{V}.html", t_nocrest, crests=False), home_case("crests that do not load, home", None, "index.html#E0", t_nocrest, crests=False),
              evil_page("match", {F: {**poison(FILES[V]), "fixture": {**poison(FILES[V]["fixture"]), "date": FILES[V]["fixture"]["date"]}}}, f"{V}.html"), evil_page("home", {"home": poison(HOME)}, "index.html")])

        # ---------------------------------------------------------------- Tabs, keyboard, sharing, motion, weight

        async def tabs_and_keys():
            p = await opened(phone, f"{V}.html"); st = "K.tabs().map((t) => { const q = document.getElementById(t.getAttribute('aria-controls')); return [t.getAttribute('aria-selected') === 'true', t.tabIndex, !!q && q.getAttribute('role') === 'tabpanel', !!q && q.checkVisibility(), document.activeElement === t]; })"
            s = await p.evaluate(st); name = "tabs: a named tab list, one selected and in the tab order, its panel the only one shown"
            good = lambda s, k: len(s) == 4 and all(x[0] == (j == k) and (x[1] == 0) == (j == k) and x[2] and x[3] == (j == k) for j, x in enumerate(s)); expect(name, good(s, 0) and await p.evaluate("K.all('[role=tablist]').every((l) => l.getAttribute('aria-label') || l.getAttribute('aria-labelledby'))"), s)
            if len(s) != 4: await p.close(); expect("tabs: arrow keys", False, "no tabs"); expect("tabs: the address opens the tab, and choosing a tab changes the address", False, "no tabs"); return
            await p.evaluate("K.tabs()[0].focus()")
            for key, k in (("ArrowRight", 1), ("ArrowRight", 2), ("ArrowRight", 3), ("ArrowRight", 0), ("ArrowLeft", 3), ("Home", 0), ("End", 3)): await p.keyboard.press(key); s = await p.evaluate(st); expect("tabs: arrow keys, Home and End", good(s, k) and s[k][4], f"{key}: {s}, want {k}")
            seen = set()
            for k in (1, 2, 3):
                await p.evaluate("(k) => K.tabs()[k].click()", k); u = await p.evaluate("location.href"); h = u.partition("#")[2]; seen.add(h); q = await opened(phone, f"{V}.html#{h}"); expect("tabs: the address opens the tab, and choosing a tab changes the address", h and good(await q.evaluate(st), k), f"tab {k + 1}: '#{h}'"); await q.close()
                z = await opened(wide, f"{V}.html#{h}"); await z.wait_for_timeout(100); r = await z.evaluate("(h) => { const n = document.getElementById(h); return n ? [n.getBoundingClientRect().top, innerHeight, scrollY] : null; }", h); y = await z.evaluate("scrollY"); expect("the same address on a wide screen goes to that section", y > 200, f"#{h}: scrolled {y} {r}"); await z.close()
            expect("tabs: the address opens the tab, and choosing a tab changes the address", len(seen) == 3, seen)
            await p.set_viewport_size({"width": 1200, "height": 800}); await p.wait_for_timeout(150); n = await p.evaluate("K.tabs().length"); t = await text(p); expect("turning a tablet: from tabs to sections and back", n == 0 and "likely score" in t and await p.evaluate("!!K.button('Line-ups')?.checkVisibility()"), n)
            await p.set_viewport_size({"width": 390, "height": 800}); await p.wait_for_timeout(150); s = await p.evaluate(st); expect("turning a tablet: from tabs to sections and back", len(s) == 4 and sum(x[3] for x in s) == 1, s)
            q = await opened(phone, f"{V}.html#nonsense"); expect("an unknown address part opens the first tab", good(await q.evaluate(st), 0), await q.evaluate(st)); await q.close(); await p.close()
        async def walk(c, url, size):
            p = await opened(c, url); await p.keyboard.press("Tab"); expect("keyboard: a skip link comes first", "skip" in tidy(await p.evaluate("document.activeElement.textContent")), await p.evaluate("document.activeElement.textContent.trim().slice(0, 60)")); await p.evaluate("document.activeElement.blur(); scrollTo(0, 0)")
            want = await p.evaluate("K.all('a[href],button,summary,[role=tab]').filter((n) => K.seen(n) && n.tabIndex >= 0).length"); got, dull, still = 0, [], 0
            for _ in range(want + 12):
                await p.keyboard.press("Tab"); a = await p.evaluate("(() => { const e = document.activeElement; if (e === document.body || e.dataset.been) return null; e.dataset.been = 1; const s = getComputedStyle(e), b = e.getBoundingClientRect(); return [e.textContent.trim().slice(0, 30), s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) >= 2 || s.boxShadow !== 'none', b.top < innerHeight && b.bottom > 0]; })()")
                if not a: still += 1; continue
                got += 1
                if not a[1]: dull.append(a[0])
            expect("keyboard: every control can be reached and shows where you are", got >= want and not dull, f"{url} at {size}: {got} of {want}, no ring on {dull[:3]}"); await p.close()
        async def share():
            for ways in ("share", "copy"):
                c = await context(390, 844); await c.add_init_script("window.sent = []; Object.defineProperty(navigator, 'share', { configurable: true, value: " + ("async (d) => { sent.push(d); }" if ways == "share" else "undefined") + " }); Object.defineProperty(navigator, 'clipboard', { value: { writeText: async (t) => { sent.push(t); } } });")
                p = await opened(c, f"{V}.html"); r = await p.evaluate("async () => { const b = K.buttons().find((x) => /share/i.test(x.textContent + (x.getAttribute('aria-label') ?? ''))); if (!b) return null; b.click(); await new Promise((r) => setTimeout(r, 200)); return [sent, b.textContent + document.body.innerText]; }"); t = tidy(json.dumps(r and r[0], ensure_ascii=False))
                expect("sharing: this match's address, no predicted score", r and len(r[0]) == 1 and "e0_aston-villa_leeds" in t and not SCORE.search(t), f"{ways}: {t}")
                if ways == "copy": expect("sharing: says that the link was copied", r and "copied" in tidy(r[1]), "")
                await c.close()
        async def motion():
            for kind in ("reduce", "no-preference"):
                c = await context(1440, 900, reduced_motion=kind); p = await opened(c, f"{V}.html"); await p.wait_for_timeout(1500 if kind != "reduce" else 0)
                r = await p.evaluate("""async (names) => { const f = () => K.board(names, [])?.dots.map((d) => [d.x, d.y]) ?? []; f(); const to = ["Aston Villa on the ball", "Leeds on the ball"].map(K.button).find((b) => b && !K.on(b)); to?.click(); await new Promise(requestAnimationFrame); await new Promise(requestAnimationFrame); const a = f(); await new Promise((r) => setTimeout(r, 1500)); const b = f(); const long = document.getAnimations().filter((x) => x.playState === "running").length; return [Math.max(0, ...a.map((q, i) => Math.hypot(q[0] - b[i][0], q[1] - b[i][1]))), long, getComputedStyle(document.documentElement).scrollBehavior]; }""", ALL_NAMES(V))
                expect("players glide to their places, but not for people who asked for less motion", (r[0] < 1 and r[1] == 0 and r[2] != "smooth") if kind == "reduce" else r[0] > 3, f"{kind}: {r}"); await c.close()
        async def weight():
            for url, limit in (("index.html", 200_000), (f"{quote(long_[0][0])}.html", 260_000)):
                c = await context(390, 844); p = await c.new_page(); own = {}; await c.add_init_script("window.asked = []; const f = window.fetch; window.fetch = (u, o) => { asked.push([String(u.url ?? u).split('/').pop(), u.cache && u.cache !== 'default' ? u.cache : o?.cache]); return f(u, o); };")
                async def note(r):
                    u = r.url.split("#")[0]
                    if u.startswith(root) and r.status == 200: own[u] = await r.body()
                tasks = []; p.on("response", lambda r: tasks.append(asyncio.ensure_future(note(r)))); await p.goto(base + url); await p.wait_for_load_state("networkidle"); await p.evaluate("document.fonts.ready"); await asyncio.gather(*tasks); fresh = await p.evaluate("asked")
                size = {u.split("/arbiter/")[-1]: len(b) if re.search(r"woff2|png", u) else len(gzip.compress(b)) for u, b in own.items()}; expect("own files, compressed, fonts included: under 200 KB for home", sum(size.values()) < limit and any("woff2" in u for u in size), f"{url}: {sum(size.values()) // 1000} KB, {sorted(size.items(), key=lambda x: -x[1])[:4]}")
                expect("data is always asked for afresh", fresh and all(x in ("no-cache", "reload", "no-store") for _, x in fresh), fresh); twice = Counter(u.split("?")[0] for u in own); expect("nothing downloaded twice under two addresses", max(twice.values()) == 1, [u for u, n in twice.items() if n > 1])
                kinds = await p.evaluate("""() => { const num = [...document.fonts].filter((f) => f.status === "loaded").map((f) => f.family.replace(/["']/g, "")); const b = K.texts().filter((t) => /^\\d+\\s*%?$/.test(t.t)).sort((a, b) => b.size - a.size)[0]; if (!b) return ["", "no numerals", "", 1, 1, 1]; const c = getComputedStyle(b.n); return [num, c.fontFamily.split(",")[0].replace(/["']/g, ""), getComputedStyle(document.body).fontFamily.split(",")[0], b.lines[0][2] - b.lines[0][0], b.size, b.t.length]; }""")
                expect("large numerals in their own narrow typeface, which really loads", kinds[1] in kinds[0] and kinds[1] != kinds[2].strip("\"'") and kinds[3] < kinds[4] * .5 * max(kinds[5], 1), f"{url}: {kinds}"); await c.close()
        def glyphs():
            from fontTools.ttLib import TTFont
            f = SERVED / "arbiter/fonts/numerals.woff2"
            if f.exists(): have = set(TTFont(f).getBestCmap()); lack = [c for c in "0123456789%\u2013" if ord(c) not in have]; expect("the numeral font has every character it is used for", not lack, lack)
            text_ = "".join(json.dumps(x, ensure_ascii=False) for x in FILES.values()); have = set().union(*[set(TTFont(q).getBestCmap()) for q in (SERVED / "arbiter/fonts").glob("inter*.woff2")] or [set()]); lack = sorted({c for c in text_ if ord(c) > 32 and ord(c) not in have}); expect("the text font has every letter in the names", not lack, lack[:20])
        glyphs()
        if not ONLY: await pool([tabs_and_keys(), walk(phone, f"{V}.html", 390), walk(wide, f"{V}.html", 1440), walk(phone, "index.html", 390), share(), motion(), weight()])
        await browser.close()
    server.shutdown()


async def t_single_ok(p, n): got = await p.evaluate("K.cards().length"); return got == n, got


if __name__ == "__main__":
    start = time.time(); asyncio.run(asyncio.wait_for(main(), 400)); FAILS = {k: v for k, v in FAILS.items() if v}
    for n, bad in FAILS.items(): print(f"FAIL {n}  ({len(bad)}x)\n     " + "\n     ".join(b[:420] for b in dict.fromkeys(bad[:3])))
    for size, (n, over, _) in sorted(OVER.items()): print(f"note: at {size} px, a name lies over another player's dot on {over} of {n} boards")
    if NOTES: print("note: this tree does not follow the interface yet: " + ", ".join(NOTES))
    print(f"site_checks: {len(PASSED - set(FAILS))} passed, {len(FAILS)} failed ({time.time() - start:.0f} s)"); sys.exit(bool(FAILS))
