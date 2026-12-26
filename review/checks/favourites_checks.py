"""Favourite teams on the home page, in a real browser, on frozen data and with the clock set by the check.
What must be shown is worked out here from home.json and the fixtures' own time zones, not with the project's code."""
import unicodedata
from site_checks import *

KEY = "arbiter.teams"; IST = ZoneInfo("Asia/Kolkata"); START = dt.datetime(2026, 12, 23, 12, 0, tzinfo=IST)
LEAGUES = HOME["leagues"]; CODES = [l["code"] for l in LEAGUES]
slug = lambda f: f["id"].replace("/", "-")
FIX = {l["code"]: sorted(({**f, "slug": slug(f), "day": ist(l["code"], f)[0], "hour": ist(l["code"], f)[1]} for f in l["fixtures"]), key=lambda f: (f["day"], f["hour"] or "~")) for l in LEAGUES}
TEAMS = {c: {t for f in FIX[c] for t in (f["home"], f["away"])} for c in CODES}; EVERY = set().union(*TEAMS.values())
kick = lambda f: dt.datetime.combine(f["day"], dt.time.fromisoformat(f["hour"] or "23:59"), IST)
ascii_ = lambda s: "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c)).replace("ø", "o").replace("Ø", "O")
def mine(code, names, now=START): return [f for f in FIX[code] if {f["home"], f["away"]} & set(names) and now < kick(f) + dt.timedelta(hours=3)]
def closest(code): return min(FIX[code][:10], key=lambda f: abs(f["probs"]["home"] - f["probs"]["away"]))["slug"]
def first_league(names, now=START): return next((c for c in CODES if mine(c, names, now)), CODES[0])

# Names people really use, and the team they mean.
OTHER_NAMES = {"Manchester United": "Man Utd", "Man United": "Man Utd", "Manchester City": "Man City", "Spurs": "Tottenham", "Tottenham Hotspur": "Tottenham", "Barca": "Barcelona", "FC Barcelona": "Barcelona", "Atletico Madrid": "Atlético Madrid",
               "Athletic Bilbao": "Athletic Club", "Bilbao": "Athletic Club", "Inter Milan": "Inter", "Paris Saint-Germain": "PSG", "Paris": "PSG", "Borussia Dortmund": "Dortmund", "BVB": "Dortmund", "Sporting Lisbon": "Sporting CP", "Bayern Munchen": "Bayern Munich",
               "Leeds United": "Leeds", "Newcastle United": "Newcastle", "Hull City": "Hull", "Coventry City": "Coventry", "Ipswich Town": "Ipswich", "Brighton & Hove Albion": "Brighton", "Brighton and Hove Albion": "Brighton", "Atletico de Madrid": "Atlético Madrid", "Paris SG": "PSG", "AS Roma": "Roma", "FC Porto": "Porto", "AEK Athens": "AEK", "Leeds Utd": "Leeds", "Nottm Forest": "Nottingham Forest", "Arsenal FC": "Arsenal", "madrid real": "Real Madrid", "Bodo Glimt": "Bodø/Glimt", "Forest": "Nottingham Forest", "Villa": "Aston Villa"}
SETS = {"one team": ["Arsenal"], "many teams": ["Arsenal", "Chelsea", "Liverpool", "Real Madrid", "Barcelona", "Inter", "Tottenham"], "La Liga only": ["Getafe"], "Champions League only": ["Bodø/Glimt", "Napoli"], "Premier League only": ["Hull", "Leeds"],
        "two that meet": [FIX["E0"][3]["home"], FIX["E0"][3]["away"]], "in two competitions": ["Real Madrid"], "an unknown name too": ["Atlantis Rovers", "Everton"], "only an unknown name": ["Atlantis Rovers"], "every team": sorted(EVERY), "none": []}

F = """window.F = (() => {
  const d = () => document.querySelector("dialog[open],[role=dialog]"), t = (s) => K.tidy(s ?? "");
  const btn = (rx, r = d()) => K.all("button", r).find((b) => K.seen(b) && rx.test(b.textContent.trim() + " " + (b.getAttribute("aria-label") ?? "")));
  const search = () => K.all("input:not([type=checkbox])", d())[0];
  const boxes = () => K.all("input[type=checkbox],[role=option],[role=checkbox]", d());
  const name = (b) => (b.closest("label") ?? b).innerText.trim();
  const shown = () => boxes().filter((b) => (b.closest("label") ?? b).checkVisibility()).map(name);
  const chips = () => K.all("button", d()).filter((b) => K.seen(b) && /^\\s*remove/i.test(words(b) + (b.getAttribute("aria-label") ?? ""))).map((b) => words(b).replace(/^\\s*remove\\s*/i, "").trim());
  const groups = () => K.all("h3,h4", d()).filter((h) => h.checkVisibility()).map((h) => [h.textContent.trim(), K.all("input[type=checkbox]", h.parentElement).filter((b) => b.closest("label").checkVisibility()).map(name)]);
  // The heading each match stands under. K.cards() leaves it out where a part holds a single card.
  const cards = () => { const H = K.all("h2,h3").filter((h) => h.checkVisibility() && /your teams|day \\d+ [A-Z]/.test(h.textContent) && !h.closest("a")); return K.cards().map((c) => { const a = K.all("a[href]", c.root).concat(c.root).find((n) => n.href && K.file(n)); return { ...c, root: 0, day: H.filter((h) => h.compareDocumentPosition(a) & 4).map((h) => h.textContent.trim()) }; }); };
  const words = (n) => { const c = n.cloneNode(true); K.all("[aria-hidden=true]", c).forEach((x) => x.remove()); return c.textContent.trim(); };
  const header = () => K.all("header button").find((b) => /your teams/i.test(b.textContent));
  const label = () => { const c = K.cards()[0]; return c ? t(c.text) : ""; };
  // What the dialog cuts off or hides. A list that scrolls may hold more than fits, the rest may not.
  const layout = () => { const D = d(), q = D.getBoundingClientRect(), out = { page: document.documentElement.scrollWidth - document.documentElement.clientWidth, box: [], cut: [], small: [] };
    if (q.left < -.5 || q.top < -.5 || q.right > innerWidth + .5 || q.bottom > innerHeight + .5) out.box.push([q.left, q.top, q.right, q.bottom, innerWidth, innerHeight].map(Math.round));
    const scrolls = (n) => { for (let p = n; p && p !== D; p = p.parentElement) { const c = getComputedStyle(p); if (/auto|scroll/.test(c.overflowY) && p.scrollHeight > p.clientHeight + 1 || /auto|scroll/.test(c.overflowX) && p.scrollWidth > p.clientWidth + 1) return p; } return null; };
    const across = (p) => /auto|scroll/.test(getComputedStyle(p).overflowX) && p.scrollWidth > p.clientWidth + 1;
    for (const x of K.texts(D)) for (const l of x.lines) { const s = scrolls(x.n);
      for (let p = x.n; p && p !== D.parentElement; p = p.parentElement) { const c = getComputedStyle(p), r = p.getBoundingClientRect(); if (c.overflowX === "visible" && p !== D) continue; const y0 = r.top + scrollY, y1 = r.bottom + scrollY; if (s && across(s) && s.contains(p) && p !== s) continue; if (s && across(s)) { const q = s.getBoundingClientRect(); if (q.left < D.getBoundingClientRect().left - 1 || q.right > D.getBoundingClientRect().right + 1) out.cut.push("a row wider than the dialog"); break; } if (l[0] < r.left - 1.5 || l[2] > r.right + 1.5 || (!s && (l[1] < y0 - 1.5 || l[3] > y1 + 1.5))) { out.cut.push(x.t.slice(0, 40)); break; } } }
    for (const n of K.all("button,input", D)) { const target = n.closest("label") ?? n; if (!target.checkVisibility() || (n !== target && n.type !== "checkbox")) continue; const b = target.getBoundingClientRect(); if (b.width < 43.5 || b.height < 43.5) out.small.push(`${target.textContent.trim().slice(0, 25)} ${Math.round(b.width)}x${Math.round(b.height)}`); if (!scrolls(target) && (b.bottom > Math.min(q.bottom, innerHeight) + 1 || b.top < Math.max(q.top, 0) - 1)) out.cut.push("control " + (target.textContent.trim() || target.placeholder)); }
    for (const n of K.all("ul,div", D)) if (scrolls(n) === n && n.clientHeight < 44) out.cut.push(`a list only ${n.clientHeight} px high`);
    for (const b of K.all("button", D).filter((b) => /^\\s*remove/i.test(words(b)))) { const s = scrolls(b); if (!s || (across(s) && b.offsetWidth > s.clientWidth)) continue; /* wider than the row: swiping shows either end */ const was = [s.scrollLeft, s.scrollTop]; b.scrollIntoView({ block: "nearest", inline: "nearest" }); const q = b.getBoundingClientRect(), z = s.getBoundingClientRect(); if (q.left < z.left - 1.5 || q.right > z.right + 1.5 || q.top < z.top - 1.5 || q.bottom > z.bottom + 1.5) out.cut.push(`${words(b)} cannot be scrolled into view`); [s.scrollLeft, s.scrollTop] = was; }
    const f = search(), g = getComputedStyle(f), pen = document.createElement("canvas").getContext("2d"); pen.font = `${g.fontWeight} ${g.fontSize} ${g.fontFamily}`; const has = f.clientWidth - parseFloat(g.paddingLeft) - parseFloat(g.paddingRight), needs = pen.measureText(f.placeholder).width; if (!f.value && needs > has + 1) out.cut.push(`"${f.placeholder}" in the search field, ${Math.round(needs)} px in ${Math.round(has)}`);
    return out; };
  return { d, btn, search, boxes, name, shown, chips, groups, header, label, layout, cards };
})();"""


async def main():
    server = serve(SERVED)
    root = f"http://127.0.0.1:{server.server_port}/"; base = root + "arbiter/"
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()

        async def context(width=1440, height=900, saved=None, now=START, script=None, **more):
            """A visitor. saved: None for a new one, a list of names, or a string to store as it is."""
            c = await browser.new_context(viewport={"width": width, "height": height}, **{"reduced_motion": "reduce", "timezone_id": "America/New_York", **more}); c.sent, c.log = [], []; await c.clock.set_fixed_time(now); await c.add_init_script(LIB); await c.add_init_script(F)
            if saved is not None: await c.add_init_script(f"if (!sessionStorage.getItem('planted')) {{ localStorage.setItem('{KEY}', {json.dumps(saved if isinstance(saved, str) else json.dumps(saved))}); sessionStorage.setItem('planted', 1); }}")
            if script: await c.add_init_script(script)
            async def route(r):
                q = r.request; u = q.url; c.sent.append((q.method, unquote(u), q.post_data or "", json.dumps(await q.all_headers()) if u.startswith(root) else json.dumps(q.headers)))
                if u.startswith(root): return await r.continue_()
                if u.startswith("https://crests.football-data.org/"): return await r.fulfill(status=200, content_type="image/png", body=PNG)
                expect("7 no request to any other site", False, u); return await r.abort()
            await c.route("**/*", route); return c

        async def opened(c, url="index.html"):
            p = await c.new_page(); p.on("console", lambda m: c.log.append(m.text) if m.type in ("error", "warning") else None); p.on("pageerror", lambda e: c.log.append(str(e)))
            await p.goto(base + url); await ready(p); return p
        async def ready(p): await p.wait_for_function("document.querySelector('h1,[role=alert]') && !/^loading/i.test(document.querySelector('main')?.innerText.trim() ?? '')", timeout=9000); await p.evaluate("document.fonts.ready"); await p.wait_for_timeout(60)
        async def saved(p): return await p.evaluate(f"JSON.parse(localStorage.getItem('{KEY}'))")
        async def asks(p): return await p.evaluate("!!F.d()")
        async def where(p): return await p.evaluate("[location.hash.slice(1), K.all('header [aria-current=page]').map((a) => a.textContent.trim())[0]]")
        name_of = {l["code"]: l["name"] for l in LEAGUES}
        async def press(p, rx): await p.evaluate("(s) => F.btn(new RegExp(s, 'i')).click()", rx); await p.wait_for_timeout(60)
        async def pick(p, name):
            """As a visitor would: type the name, tap the line."""
            await p.locator("dialog input:not([type=checkbox])").fill(name); await p.locator("dialog label", has_text=re.compile(rf"^\s*{re.escape(name)}\s*$")).locator("visible=true").first.click()

        async def judge(p, code, names, w, now=START):
            """Compares the page as it stands with home.json."""
            want = mine(code, names, now); r = await p.evaluate("K.cards()"); before = [x["id"] for x in r if x["seen"]]; heads = await p.evaluate("K.all('details:not([open]) > summary').map((s) => [s.textContent, K.all('a[href]', s.parentElement).filter(K.file).length])")
            expect("4 the buttons that open the rest say how many", all(str(n) in re.findall(r"\d+", s) for s, n in heads), f"{w}: {heads}")
            await p.evaluate("K.open()"); r = await p.evaluate("F.cards()"); ids = [x["id"] for x in r if x["seen"]]
            expect("4 no match twice, none missing", Counter(ids) == Counter(f["slug"] for f in FIX[code]), f"{w}: twice {[k for k, v in Counter(ids).items() if v > 1][:3]}, missing {sorted({f['slug'] for f in FIX[code]} - set(ids))[:3]}")
            if not r: return
            top = tidy(r[0]["text"]); in_yours = [x for x in r[1:] if [h for h in x["day"] if re.search(r"your teams|day \d+ [A-Z]", h)][-1:] == ["More from your teams"]]; rest = [x for x in r[1:] if x not in in_yours]; by = {f["slug"]: f for f in FIX[code]}
            if want:
                f = want[0]; fav = [t for t in (f["home"], f["away"]) if t in names]; label = "your teams meet" if len(fav) == 2 else f"next for {tidy(fav[0])}"
                expect("4 the league opens with the favourites' next match", (by[ids[0]]["day"], by[ids[0]]["hour"]) == (f["day"], f["hour"]) and ids[0] in [x["slug"] for x in want], f"{w}: {ids[0]} want {f['slug']}")
                g = by[ids[0]]; fav = [t for t in (g["home"], g["away"]) if t in names]; label = "your teams meet" if len(fav) == 2 else f"next for {tidy((fav or ['?'])[0])}"; expect("4 the label says whose match it is", label in top and "closest call" not in top, f"{w}: want {label!r} in {top[:120]!r}")
                expect("4 'More from your teams' has all their other matches", Counter(x["id"] for x in in_yours) == Counter(x["slug"] for x in want if x["slug"] != ids[0]), f"{w}: {[x['id'] for x in in_yours]} want {[x['slug'] for x in want[1:]]}")
                if in_yours: expect("4 it comes straight after the opening", [x["id"] for x in r[1:1 + len(in_yours)]] == [x["id"] for x in in_yours] and before[1] == in_yours[0]["id"], w)
                when = [(by[x["id"]]["day"], by[x["id"]]["hour"] or "~") for x in in_yours]; expect("4 it is in order of date", when == sorted(when), f"{w}: {when}")
                for x in in_yours + r[:1]:
                    g = by[x["id"]]; t = tidy(x["text"]); expect("4 each has its day and time in IST", re.search(rf"\b{g['day']:%a}\w*,? {g['day'].day} {g['day']:%b}".lower(), t) and (not g["hour"] or g["hour"] in t and "ist" in t), f"{w} {x['id']}: want {g['day']:%a} {g['day'].day} {g['day']:%b} {g['hour']} in {t[:140]}")
            else:
                expect("5 without a favourite's match: the closest call, as before", ids[0] == closest(code) and "the closest call coming up" in top and "next for" not in top and "your teams meet" not in top, f"{w}: {ids[0]} want {closest(code)}: {top[:90]}"); expect("5 and no part for favourites", not in_yours and "more from your teams" not in tidy(await p.evaluate("document.querySelector('main').textContent")), w)
            days = []
            for x in rest:
                g = by[x["id"]]; h = [h for h in x["day"] if re.search(r"your teams|day \d+ [A-Z]", h)][-1:]; days.append((g["day"], g["hour"] or "~")); expect("4 the remaining matches stand under their day", h and tidy(h[0]) == tidy(long_day(g["day"])), f"{w} {x['id']}: under {h}, want {long_day(g['day'])}")
            expect("4 the remaining matches are in order", days == sorted(days), w)
            for x in r:
                g = by[x["id"]]; t = tidy(x["text"]).replace(tidy(g["headline"]), " ").replace(tidy(g["question"]), " "); got = re.findall(r"(\d+)%", t)
                expect("9 no predicted score on the home page", not SCORE.search(t) and "likely score" not in t, f"{w} {x['id']}: {t[:120]}"); expect("9 the cards are still complete", got[:3] == [str(v) for v in pc(g)] and tidy(g["question"]) in tidy(x["text"]) and tidy(g["headline"]) in tidy(x["text"]) and x["crests"][:2] == [official(g["home"]), official(g["away"])], f"{w} {x['id']}: {got} {x['crests']}")
            t = tidy(await p.evaluate("document.body.innerText")); expect("9 no small print at the bottom", "updated" not in t and "how far to trust" not in t, w); common(w, t)
            expect("headings: one h1, no level skipped", (lambda h: h.count(1) == 1 and all(b - a <= 1 for a, b in zip(h, h[1:])))(await p.evaluate("K.all('h1,h2,h3,h4').filter((h) => h.checkVisibility()).map((h) => +h.tagName[1])")), w)

        async def visit(kind, names, size):
            """A returning visitor: every league, no address, an address, a reload."""
            c = await context(size, 900, saved=names); p = await opened(c); w = f"{kind}, {size} px"; home_ = first_league(names)
            expect("3 a returning visitor is not asked", not await asks(p), w); expect("6 without a league in the address: the first one a favourite plays in", (await where(p))[1] == name_of[home_], f"{w}: {await where(p)} want {home_}"); await judge(p, home_, names, f"{w}, {home_}, no address")
            for code in CODES:
                q = await opened(c, f"index.html#{code}"); expect("6 an address with a league is respected", (await where(q))[1] == name_of[code], f"{w}: {await where(q)} want {code}"); expect("3 a returning visitor is not asked", not await asks(q), w); await judge(q, code, names, f"{w}, {code}")
                await layout(q, f"{w}, {code}"); await contrast(q, f"{w}, {code}"); await q.close()
            for code in reversed(CODES):  # by the tabs
                await p.evaluate("(n) => K.all('header a').find((a) => a.textContent.trim() === n).click()", name_of[code]); await p.wait_for_timeout(80); await judge(p, code, names, f"{w}, {code} by its tab")
            await p.reload(); await ready(p); expect("3 a returning visitor is not asked", not await asks(p) and await saved(p) == names, w); expect("pages open without errors", not c.log, f"{w}: {c.log[:2]}"); await c.close()

        async def clock_moves():
            """The clock moved forward: matches that are over do not open a league any more."""
            for names in (["Arsenal"], ["Tottenham"], ["Real Madrid", "Everton"]):
                for code in ("E0", "SP1"):
                    ms = mine(code, names); times = [START] + [kick(m) + d for m in ms for d in (-dt.timedelta(minutes=1), dt.timedelta(minutes=45), dt.timedelta(hours=4))] + [dt.datetime(2027, 3, 1, tzinfo=IST)]
                    for now in times: c = await context(390, 844, saved=names, now=now); p = await opened(c, f"index.html#{code}"); await judge(p, code, names, f"{names}, {code}, on {now:%d %b %H:%M} IST", now); await p.close(); p = await opened(c); want = first_league(names, now); expect("6 the first league with a favourite's match still to come", (await where(p))[1] == name_of[want], f"{names} on {now:%d %b %H:%M}: {await where(p)} want {want}"); await c.close()

        async def new_visitor(size, touch):
            c = await context(size, 844, has_touch=touch); p = await opened(c); w = f"new at {size}"
            r = await p.evaluate("(() => { const D = F.d(); if (!D) return null; const id = D.getAttribute('aria-labelledby'); return [K.all('h1,h2,h3', D)[0]?.textContent.trim(), id && document.getElementById(id)?.textContent.trim(), D.matches(':modal'), D.contains(document.activeElement), document.activeElement === F.search()]; })()")
            expect("1 a new visitor is asked 'Choose your favourite teams'", r and r[0] == r[1] == "Choose your favourite teams", f"{w}: {r}"); expect("8 the dialog is modal, named, and has the focus, without opening a phone's keyboard", r and r[2] and r[3] and not r[4], f"{w}: {r}")
            if not r: await c.close(); return
            expect("1 it is a drop-down: closed at first", not await p.evaluate("F.shown()"), w); await p.locator("dialog").get_by_role("button", name=re.compile("show all", re.I)).click()
            groups = await p.evaluate("F.groups()"); flat = [t for _, g in groups for t in g]; seen, want = set(), []
            for l in LEAGUES: ts = TEAMS[l["code"]] - seen; seen |= ts; want.append((l["name"], ts))
            expect("1 every team in the data, once, grouped by competition", [(g, set(t)) for g, t in groups] == want and len(flat) == len(set(flat)) == len(EVERY) == 66, f"{w}: {len(flat)} teams in {[(g, len(t)) for g, t in groups]}"); expect("1 each group in alphabetical order", all([ascii_(t).lower() for t in g] == sorted(ascii_(t).lower() for t in g) for _, g in groups), w)
            box = p.locator("dialog input:not([type=checkbox])")
            async def found(typed): await box.fill(typed); return set(await p.evaluate("F.shown()"))
            if size == 390:
                for t in sorted(EVERY):
                    expect("1 found by its name without accents, in any case", t in await found(ascii_(t).lower()) and t in await found(ascii_(t).upper()), t); expect("1 found by its name as written", t in await found(t), t)
                    for word in re.findall(r"\w+", ascii_(t)): expect("1 found by any word of its name", t in await found(word.lower()), f"{word} for {t}")
                for typed, t in OTHER_NAMES.items(): got = await found(typed); expect("1 found by common other names", t in got and len(got) <= 4, f"{typed!r} gives {sorted(got) or 'nothing'}, want {t}")
                expect("1 a search narrows the list", await found("madrid") == {"Real Madrid", "Atlético Madrid"}, await found("madrid")); expect("1 spaces around do not matter, nothing typed gives every team", await found("  arsenal ") == {"Arsenal"} and await found("") == EVERY and await found("   ") == EVERY)
                for odd in ("zzzz", ".*", "(", "\\", "<b>x", "🙂"): got = await found(odd); expect("1 a search without a result says so", not got and await p.evaluate("/no team/i.test(F.d().innerText)"), f"{odd!r}: {sorted(got)[:3]}")
            await box.fill(""); chosen = ["Inter", "Arsenal", "Málaga"]
            for t in chosen: await pick(p, t)
            expect("2 several teams can be chosen", sorted(await p.evaluate("F.chips()")) == sorted(chosen), f"{w}: {await p.evaluate('F.chips()')}")
            await p.locator("dialog").get_by_role("button", name=re.compile("remove inter", re.I)).click(); expect("2 and removed again, by the chosen team", sorted(await p.evaluate("F.chips()")) == ["Arsenal", "Málaga"], f"{w}: {await p.evaluate('F.chips()')}"); expect("8 the focus stays in the dialog after that", await p.evaluate("F.d().contains(document.activeElement)"), w)
            await box.fill(""); on = await p.evaluate("F.boxes().filter((b) => b.checked).map(F.name)"); expect("2 the list shows what is chosen", sorted(on) == ["Arsenal", "Málaga"], f"{w}: {on}"); await pick(p, "Málaga"); expect("2 and removed again, in the list", await p.evaluate("F.chips()") == ["Arsenal"], w); await pick(p, "Málaga")
            expect("3 nothing is saved before the visitor is done", await saved(p) is None, w); n = len(c.sent); await press(p, "show my teams"); expect("2 done: the dialog is gone and the teams are saved", not await asks(p) and sorted(await saved(p)) == ["Arsenal", "Málaga"], f"{w}: {await saved(p)}")
            expect("8 afterwards the focus is on 'Your teams', and the page scrolls again", await p.evaluate("document.activeElement === F.header() && getComputedStyle(document.documentElement).overflowY !== 'hidden'"), w); await judge(p, "E0", ["Arsenal", "Málaga"], f"{w}, just chosen"); expect("7 choosing sends nothing", all(u.startswith("https://crests.football-data.org/") and m == "GET" and not b for m, u, b, _ in c.sent[n:]), f"{w}: {[x[:2] for x in c.sent[n:]][:3]}")
            await p.close(); p = await opened(c); expect("3 the next visit: not asked, the choice is used", not await asks(p) and "next for arsenal" in await p.evaluate("F.label()"), w); await c.close()

        async def ways_out():
            for way in ("Escape at once", "Escape while searching", "Escape on a team", "close button", "without teams", "Escape after ticking", "close button after ticking"):
                c = await context(390, 844); p = await opened(c); box = p.locator("dialog input:not([type=checkbox])")
                if way in ("Escape while searching", "Escape on a team"): await box.click(); await p.keyboard.type("ars")
                if way == "Escape on a team": await p.keyboard.press("ArrowDown")
                if way.endswith("after ticking"): await pick(p, "Arsenal")
                if way.startswith("Escape"): await p.keyboard.press("Escape")
                else: await press(p, "^close" if way.startswith("close button") else "continue without")
                kept = ["Arsenal"] if "after ticking" in way else []  # a new visitor's ticks are kept
                await p.wait_for_timeout(60); expect("2 closing, Escape and going on without teams work", not await asks(p) and await saved(p) == kept, f"{way}: open {await asks(p)}, saved {await saved(p)}"); await judge(p, "E0", kept, way); expect("8 afterwards the focus is on 'Your teams', and the page scrolls again", await p.evaluate("document.activeElement === F.header()"), way)
                await p.close(); p = await opened(c); expect("2 and the visitor is not asked again", not await asks(p), way); await p.reload(); await ready(p); expect("2 and the visitor is not asked again", not await asks(p), way); expect("pages open without errors", not c.log, f"{way}: {c.log[:2]}"); await c.close()

        async def change():
            """'Your teams' in the header."""
            names = ["Arsenal", "Real Madrid", "Atlantis Rovers"]; c = await context(390, 844, saved=names); p = await opened(c, "index.html#SP1"); button = p.locator("header").get_by_role("button", name=re.compile("your teams", re.I))
            await button.click(); chips = await p.evaluate("F.chips()"); expect("3 'Your teams' opens the dialog with the present teams, one that is gone included", sorted(chips) == sorted(names), chips)
            for way in ("Escape", "close"):
                if not await asks(p): await button.click()
                await pick(p, "Getafe"); await p.locator("dialog").get_by_role("button", name=re.compile("remove arsenal", re.I)).click(); await (p.keyboard.press("Escape") if way == "Escape" else press(p, "^close")); await p.wait_for_timeout(60); expect("3 closing it changes nothing", await saved(p) == names and not await asks(p) and (await where(p))[0] == "SP1", f"{way}: {await saved(p)}"); await judge(p, "SP1", names, f"after {way}")
            await button.click(); expect("3 and what was not saved is forgotten", sorted(await p.evaluate("F.chips()")) == sorted(names), await p.evaluate("F.chips()"))
            for rm in ("atlantis rovers", "arsenal", "real madrid"): await p.locator("dialog").get_by_role("button", name=re.compile("remove " + rm, re.I)).click()
            await pick(p, "Getafe"); await press(p, "show my teams"); expect("6 after choosing: stays in the league on the screen if a favourite plays there", await saved(p) == ["Getafe"] and (await where(p)) == ["SP1", "La Liga"], f"{await saved(p)} {await where(p)}"); await judge(p, "SP1", ["Getafe"], "changed to Getafe")
            await button.click(); await press(p, "remove getafe"); await pick(p, "Napoli"); await press(p, "show my teams"); expect("6 after choosing: goes to where a favourite plays, if not here", (await where(p)) == ["CL", "Champions League"], await where(p)); await judge(p, "CL", ["Napoli"], "changed to Napoli")
            await button.click(); await pick(p, "Real Madrid"); await press(p, "show my teams"); expect("6 after choosing: stays in the league on the screen if a favourite plays there", (await where(p))[0] == "CL", await where(p))
            await button.click(); await press(p, "remove napoli"); await press(p, "remove real madrid"); await press(p, "continue without"); expect("3 the choice can be emptied", await saved(p) == [] and (await where(p))[0] == "CL", f"{await saved(p)} {await where(p)}"); await judge(p, "CL", [], "emptied"); await p.reload(); await ready(p); expect("3 the choice can be emptied", not await asks(p), "asked again"); await c.close()

        async def storage():
            BLOCK = "Object.defineProperty(window, 'localStorage', { get() { throw new DOMException('no', 'SecurityError'); } });"; FULL = "Storage.prototype.setItem = function () { throw new DOMException('full', 'QuotaExceededError'); };"
            for kind, script in (("blocked", BLOCK), ("full", FULL)):
                c = await context(390, 844, script=script); p = await opened(c); expect("3 blocked storage: asked, and the choice holds for this visit", await asks(p), kind); await pick(p, "Napoli"); await press(p, "show my teams"); expect("3 blocked storage: asked, and the choice holds for this visit", not await asks(p) and (await where(p))[0] == "CL", f"{kind}: {await where(p)}"); await judge(p, "CL", ["Napoli"], f"{kind} storage")
                await p.evaluate("location.hash = 'E0'"); await p.wait_for_timeout(80); await judge(p, "E0", ["Napoli"], f"{kind} storage"); await p.evaluate("location.hash = 'CL'"); await p.wait_for_timeout(80); await judge(p, "CL", ["Napoli"], f"{kind} storage, back again"); await p.evaluate("F.header().click()"); expect("3 blocked storage: asked, and the choice holds for this visit", await p.evaluate("F.chips()") == ["Napoli"], kind); expect("pages open without errors", not c.log, f"{kind}: {c.log[:2]}"); await c.close()
                c = await context(390, 844, script=script); p = await opened(c); await p.keyboard.press("Escape"); await p.wait_for_timeout(60); await judge(p, "E0", [], f"{kind} storage, closed"); await c.close()
            c = await context(390, 844, saved=["Arsenal"], script="const old = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) { if (sessionStorage.getItem('planted') && k !== 'planted') throw new DOMException('full', 'QuotaExceededError'); return old.call(this, k, v); };"); p = await opened(c); await p.evaluate("F.header().click()"); await press(p, "remove arsenal"); await pick(p, "Hull"); await press(p, "show my teams"); t = await p.evaluate("F.label()"); expect("3 full storage with an older choice in it: the new one holds for this visit", "next for hull" in t, t[:80]); await c.close()
            for junk in ("{broken", "", '"Arsenal"', "7", '{"a":1}', "null", "[7,null]", '["<img src=x onerror=window.hacked=1>"]', "true"):
                c = await context(390, 844, saved=junk); p = await opened(c); expect("3 broken storage does not break the page", not c.log and await p.evaluate("K.cards().length") == len(FIX["E0"]) and not await p.evaluate("window.hacked"), f"{junk}: {c.log[:1]}")
                if await asks(p): await pick(p, "Hull"); await press(p, "show my teams"); await p.reload(); await ready(p); expect("3 broken storage: a new choice repairs it", await saved(p) == ["Hull"] and not await asks(p), junk); await judge(p, "E0", ["Hull"], f"after {junk}")
                else: await judge(p, "E0", [], f"stored {junk}"); await p.evaluate("F.header().click()"); expect("3 broken storage does not break the page", await asks(p) and not c.log, junk)
                await c.close()

        async def keyboard():
            c = await context(1440, 900); p = await opened(c); K = p.keyboard; now = lambda: p.evaluate("(() => { const e = document.activeElement, s = getComputedStyle(e), q = e.getBoundingClientRect(); return [(e.closest('label')?.innerText || e.getAttribute('aria-label') || e.textContent || e.placeholder).trim(), e.type ?? '', !!F.d()?.contains(e), s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) >= 2 || s.boxShadow !== 'none', q.top >= 0 && q.bottom <= innerHeight, e === document.body]; })()")
            async def to(rx, key="Tab", most=90):
                for _ in range(most):
                    await K.press(key); s = await now(); expect("8 keyboard: the focus never reaches the page behind", s[2] or s[5], s)
                    if not s[5]: expect("8 keyboard: every place shows the focus, on the screen", s[3] and s[4], s)
                    if re.search(rx, s[0], re.I) or re.search(rx, s[1]): return True
                return False
            expect("8 keyboard: the search can be reached", await to("^text$"), await now()); await K.type("ars"); await K.press("Enter"); expect("8 keyboard: Enter chooses the first team found", await p.evaluate("F.chips()") == ["Arsenal"] and await asks(p), await p.evaluate("F.chips()"))
            await K.press("Enter"); expect("8 keyboard: Enter with nothing typed chooses nothing", await p.evaluate("F.chips()") == ["Arsenal"], await p.evaluate("F.chips()")); await K.type("napo"); await K.press("ArrowDown"); await K.press("Space"); expect("8 keyboard: down to the list, space to choose", sorted(await p.evaluate("F.chips()")) == ["Arsenal", "Napoli"], await p.evaluate("F.chips()"))
            expect("8 keyboard: the button to finish can be reached", await to("show my teams"), await now()); await to("^text$", "Shift+Tab"); await K.press("Control+A"); await K.press("Delete"); expect("8 keyboard: through the whole list to the end", await to("show my teams"), await now()); await K.press("Enter"); await p.wait_for_timeout(60); expect("8 keyboard: done", sorted(await saved(p)) == ["Arsenal", "Napoli"] and not await asks(p), await saved(p)); await judge(p, "E0", ["Arsenal", "Napoli"], "by keyboard")
            await K.press("Enter"); await p.wait_for_timeout(60); expect("8 keyboard: 'Your teams' opens it again", await asks(p) and (await now())[2], await now()); expect("8 keyboard: a chosen team can be removed", await to("remove arsenal")); await K.press("Enter"); s = await now(); expect("8 keyboard: a chosen team can be removed", await p.evaluate("F.chips()") == ["Napoli"] and s[2], s); await K.press("Escape"); await p.wait_for_timeout(60); expect("8 keyboard: Escape", not await asks(p) and sorted(await saved(p)) == ["Arsenal", "Napoli"], await saved(p)); await c.close()

        async def reader():
            """What a screen reader is told, from the browser's own accessibility tree."""
            c = await context(390, 844); p = await opened(c); d = p.get_by_role("dialog", name="Choose your favourite teams"); expect("8 screen reader: a named dialog", await d.count() == 1); box = d.get_by_label("Search teams"); expect("8 screen reader: a named search field", await box.count() == 1); await box.click(); expect("8 screen reader: a tick box for every team, by its name", await d.get_by_role("checkbox").count() == 66 and await d.get_by_role("checkbox", name="Atlético Madrid", exact=True).count() == 1)
            await box.fill("madrid"); expect("8 screen reader: says how many were found", "2 teams" in " ".join(await d.get_by_role("status").all_inner_texts())); a = d.get_by_role("button", name=re.compile("show all", re.I)); expect("8 screen reader: says whether the drop-down is open", await a.get_attribute("aria-expanded") == "true"); await a.click(); expect("8 screen reader: says whether the drop-down is open", await a.get_attribute("aria-expanded") == "false"); expect("8 no buttons without a name", not await p.evaluate("K.all('button,input', F.d()).filter((b) => !(b.textContent.trim() || b.getAttribute('aria-label') || b.labels?.length)).length")); await c.close()

        async def sizes(size, height, **more):
            c = await context(size, height, **more); p = await opened(c); w = f"dialog, {size} x {height}"; box = p.locator("dialog input:not([type=checkbox])")
            async def look(state, seen=True):
                r = await p.evaluate("F.layout()"); n = f"{w}, {state}"; expect("8 the dialog fits on the screen, no sideways scrolling", r["page"] <= 0 and not r["box"], f"{n}: {r['page']} {r['box']}"); expect("8 the dialog: nothing cut off, every button on the screen", not r["cut"], f"{n}: {r['cut'][:4]}"); expect("8 the dialog: touch targets of 44 px", not r["small"], f"{n}: {r['small'][:3]}")
                over = await p.evaluate("(() => { const L = K.texts(F.d()).filter((t) => !t.n.closest('#picker-list, ul')).flatMap((t) => t.lines.map((l) => [l, t.t, t.n])); return L.flatMap((a, i) => L.slice(i + 1).filter((b) => a[2] !== b[2] && Math.min(a[0][2], b[0][2]) - Math.max(a[0][0], b[0][0]) > 2 && Math.min(a[0][3], b[0][3]) - Math.max(a[0][1], b[0][1]) > 2).map((b) => a[1] + ' / ' + b[1])); })()"); expect("8 the dialog: no text over other text", not over, f"{n}: {over[:3]}")
                # Contrast: only what is not scrolled out of the list or under a heading that stays in place.
                inks = await p.evaluate("(() => { const D = F.d(), top = (t) => { for (let q = t.n; q !== D; q = q.parentElement) if (getComputedStyle(q).overflowY !== 'visible') { const b = q.getBoundingClientRect(); if (t.lines.some((l) => l[1] - scrollY < b.top || l[3] - scrollY > b.bottom || l[0] < b.left || l[2] > b.right)) return false; } const l = t.lines[0], e = document.elementFromPoint((l[0] + l[2]) / 2, (l[1] + l[3]) / 2 - scrollY); return e && (e === t.n || t.n.contains(e) || e.contains(t.n) && e !== D && !e.matches('ul,div')); }; const keep = new Set(K.texts().filter((t) => D.contains(t.n) && top(t)).map((t) => t.t.slice(0, 40) + t.lines[0])); return K.inks().filter((k) => keep.has(k.t + k.lines[0])).map((k) => ({ ...k, lines: k.lines.map((l) => [l[0], l[1] - scrollY, l[2], l[3] - scrollY]) })); })()"); s = await p.add_style_tag(content=BARE); img = picture(await p.screenshot()); await s.evaluate("(n) => n.remove()"); bad = low_contrast(img, inks); expect("8 the dialog: contrast", inks and not bad, f"{n}: {len(inks)} texts, {bad[:4]}")
            await look("closed"); await box.click(); await look("open"); await box.fill("madrid"); await look("searching"); await box.fill("zzz"); await look("nothing found"); await box.fill("")
            for t in ("Nottingham Forest", "Deportivo La Coruña", "Slovan Bratislava", "Shakhtar Donetsk", "Racing Santander", "Arsenal", "Hull", "Leeds", "Real Madrid", "Barcelona", "Inter", "Napoli"): await pick(p, t)
            await box.fill(""); await look("twelve chosen, open"); await p.evaluate("F.btn(/show all/i).click()"); await p.wait_for_timeout(50); await look("twelve chosen, closed"); await press(p, "show my teams"); await p.wait_for_timeout(50); await layout(p, f"home with twelve teams at {size}"); await c.close()

        async def privacy():
            names = ["Slovan Bratislava", "Málaga"]; c = await context(1440, 900); p = await opened(c); [await pick(p, n) for n in names]; await press(p, "show my teams"); plain = len(c.sent); await p.evaluate("location.hash = 'SP1'"); await p.wait_for_timeout(100); await p.reload(); await ready(p); bad = [x for x in c.sent if x[0] != "GET" or x[2] or any(n.lower() in ascii_(x[1] + x[3]).lower() for n in ("bratislava", "malaga"))]
            expect("7 the names are in no request, cookie or address", not bad and not await c.cookies() and not re.search("bratislava|malaga", ascii_(unquote(p.url)), re.I), f"{bad[:2]} {await c.cookies()} {p.url}"); keys = await p.evaluate("[Object.keys(localStorage), Object.keys(sessionStorage).filter((k) => k !== 'planted'), sessionStorage.getItem('arbiter.home')]"); kept = json.loads(keys[2] or '{}'); expect("7 the names are kept in one place only", keys[0] == [KEY] and keys[1] == ['arbiter.home'] and set(kept) == {'version', 'data'} and kept['data'] == HOME, f"{keys[:2]} {list(kept)}"); await c.close()
            for url in (f"{quote(MATCHES[0][0])}.html", "404.html", "match.html?m=E0_Nobody_Here"):
                c = await context(390, 844); p = await c.new_page(); await p.goto(base + url); await p.wait_for_timeout(500); expect("7 match pages do not ask", not await asks(p) and await saved(p) is None and not await p.evaluate("K.buttons().some((b) => /your teams/i.test(b.textContent))"), url); await c.close()

        async def motion():
            for kind in ("reduce", "no-preference"): c = await context(390, 844, reduced_motion=kind); p = await opened(c); await p.evaluate("F.search().focus()"); r = await p.evaluate("[document.getAnimations().filter((a) => a.playState === 'running').length, K.all('*', F.d()).filter((n) => parseFloat(getComputedStyle(n).transitionDuration) > .01 || parseFloat(getComputedStyle(n).animationDuration) > .01).length]"); expect("8 less motion is respected", kind != "reduce" or r == [0, 0], f"{kind}: {r}"); await c.close()

        async def pool(jobs, k=6):
            gate = asyncio.Semaphore(k)
            async def one(j):
                async with gate:
                    if len(FAILS["check ran"]) > 8: j.close(); return
                    try: await j
                    except Exception as e: import traceback; expect("check ran", False, f"{type(e).__name__}: {str(e)[:220]} at {[x.strip()[:160] for x in traceback.format_exc().split(chr(10)) if '_checks.py' in x or x.strip().startswith('async def')][-2:]}")
            await asyncio.gather(*map(one, jobs))
        await pool([visit(k, n, s) for k, n in SETS.items() for s in ((390, 1440) if k in ("many teams", "two that meet", "one team") else (390,))] + [new_visitor(390, True), new_visitor(1440, False), ways_out(), change(), storage(), keyboard(), reader(), clock_moves(), privacy(), motion()]
                   + [sizes(s, h) for s, h in ((278, 653), (320, 568), (390, 844), (768, 1024), (1440, 900), (1920, 1080), (844, 390), (720, 450), (667, 375), (568, 320), (360, 640))])
        expect("the frozen data has what these checks need", len(EVERY) == 66 and len(mine("E0", ["Arsenal"])) > 1 and not mine("SP1", ["Arsenal"]))
        await browser.close()
    server.shutdown()


if __name__ == "__main__":
    start = time.time(); asyncio.run(asyncio.wait_for(main(), 400)); FAILS = {k: v for k, v in FAILS.items() if v}
    for n, bad in FAILS.items(): print(f"FAIL {n}  ({len(bad)}x)\n     " + "\n     ".join(b[:420] for b in dict.fromkeys(bad[:6])))
    print(f"favourites_checks: {len(PASSED - set(FAILS))} passed, {len(FAILS)} failed ({time.time() - start:.0f} s)"); sys.exit(bool(FAILS))
