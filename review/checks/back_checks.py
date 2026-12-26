"""Going back from a match to the list, and pages whose scripts get lost on the way. Criteria 10 to 13, in a real browser on frozen data.
The browser's own page cache is off here (as Playwright starts it), so the page itself has to be quick."""
from site_checks import *

LEAGUES = HOME["leagues"]; NAMES = {l["code"]: l["name"] for l in LEAGUES}; ids = lambda c: [f["id"].replace("/", "-") for l in LEAGUES if l["code"] == c for f in l["fixtures"]]
SLOW = 4.0  # seconds the forecasts take on the way back: "at once" cannot mean waiting for them
B = """window.B = (() => { const link = (id) => K.all("main a[href]").find((a) => K.file(a) === id && a.checkVisibility()); return {
  link, now: (id) => ({ y: Math.round(scrollY), open: K.all("main details").map((d) => d.open), league: K.all("header [aria-current=page]").map((a) => a.textContent.trim())[0], top: link(id) ? Math.round(link(id).getBoundingClientRect().top) : null, asks: !!document.querySelector("dialog[open]"), alert: !!document.querySelector("[role=alert]"), length: history.length }) }; })();"""


async def main():
    server = serve(SERVED); root = f"http://127.0.0.1:{server.server_port}/"; base = root + "arbiter/"
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()

        async def context(width=390, height=844, teams="[]", script=None, **more):
            """c.home: None, or a function that answers for home.json. c.lose: says for a script file and the number of page loads so far whether it is lost."""
            c = await browser.new_context(viewport={"width": width, "height": height}, **{"reduced_motion": "reduce", "timezone_id": "America/New_York", **more}); c.home, c.lose, c.late, c.loads, c.log = None, None, 0, 0, []; await c.add_init_script(LIB + B)
            await c.clock.set_fixed_time(dt.datetime(2026, 12, 23, 12, 0, tzinfo=ZoneInfo("Asia/Kolkata"))); await c.add_init_script(f"try {{ if (localStorage.getItem('arbiter.teams') === null) localStorage.setItem('arbiter.teams', {json.dumps(teams)}); }} catch {{}}")
            if script: await c.add_init_script(script)
            async def route(r):
                u = r.request.url
                try:
                    if not u.startswith(root):
                        if u.startswith("https://crests.football-data.org/"): return await r.fulfill(status=200, content_type="image/png", body=PNG)
                        expect("no request to any other site", False, u); return await r.abort()
                    if r.request.resource_type == "document": c.loads += 1; await asyncio.sleep(c.late)
                    file = u.split("?")[0].split("/")[-1]
                    if c.lose and file.endswith(".js") and (how := c.lose(file, c.loads)): return await (r.fulfill(status=503, body="") if how == 503 else r.abort("connectionreset"))
                    if c.home and file == "home.json": return await c.home(r)
                    return await r.continue_()
                except Exception: pass  # the page left before the answer
            await c.route("**/*", route); c.on("page", lambda p: p.on("pageerror", lambda e: c.log.append(str(e)))); return c

        async def slow(r): await asyncio.sleep(SLOW); await r.continue_()
        async def dead(r): await r.abort("internetdisconnected")
        async def drawn(p, sel="h1", most=9000): await p.wait_for_function("(s) => document.querySelector(s) && !/^loading/i.test(document.querySelector('main').innerText.trim())", arg=sel, timeout=most)
        async def go(p, url): await p.goto(base + url); await drawn(p); await p.evaluate("document.fonts.ready"); await p.wait_for_timeout(80)
        async def arrived(p, page, most=9000): await p.wait_for_function("(page) => (page === 'list' ? document.body.classList.contains('home') || /(index\\.html|\\/)$/.test(location.pathname) : !/(index\\.html|\\/)$/.test(location.pathname)) && window.K && document.querySelector('h1') && !/^loading/i.test(document.querySelector('main').innerText.trim())", arg=page, timeout=most)
        arrow = lambda p: p.locator("header a[href*='index.html']").first
        async def enter(p, id_, folds=True):
            """Open the folds, scroll to a match and open it. Returns the place it was left at."""
            if folds: await p.evaluate("K.open()")
            await p.evaluate("(id) => B.link(id).scrollIntoView({ block: 'center' })", id_); await p.wait_for_timeout(60); was = await p.evaluate("(id) => B.now(id)", id_)
            href = await p.evaluate("(id) => { const r = B.link(id).getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }", id_); await p.mouse.click(*href); await arrived(p, "match"); await p.wait_for_timeout(60); return was
        async def tabs(p, n):
            for k in range(1, n + 1): await p.evaluate("(k) => K.tabs()[k % 4].click()", k); await p.wait_for_timeout(40)
        same = lambda a, b: b["top"] is not None and abs(a["y"] - b["y"]) <= 2 and abs(a["top"] - b["top"]) <= 2 and a["open"] == b["open"] and a["league"] == b["league"]

        async def back(way, n, size, code, teams="[]", folds=True, hashed=True, then=None):
            """List, match, n tabs, and back again."""
            w = f"{way}, {n} tabs, {code}, {size} px{', favourites' if teams != '[]' else ''}{', folds closed' if not folds else ''}{f', {then}' if then else ''}"; c = await context(size, 844, teams); p = await c.new_page(); await go(p, f"index.html#{code}" if hashed else "index.html"); shown = [i for i in ids(code) if folds or await p.evaluate("(i) => !!B.link(i)", i)]; was = await enter(p, shown[-1], folds); await tabs(p, n)
            if then == "after reloading the match": await p.reload(); await arrived(p, "match"); await p.wait_for_timeout(60)
            if then == "the forecasts cannot be reached": c.home = dead
            else: c.home = slow
            c.late = 2.5 if then == "the list page comes 2.5 s late" else 0
            c.loads, t = 0, time.time()
            if way == "arrow": await arrow(p).click()
            elif way == "arrow, by keyboard": await arrow(p).focus(); await p.keyboard.press("Enter")
            else:
                for _ in range(n + 1): await p.evaluate("history.back()"); await p.wait_for_timeout(60)
            await arrived(p, "list"); took = time.time() - t; r = await p.evaluate("(id) => B.now(id)", shown[-1]); expect("10 back at once, without waiting for the forecasts", took - c.late < SLOW - 1, f"{w}: {took:.1f} s"); expect("10 the same place, league and folds", same(was, r), f"{w}: {was} -> {r}"); expect("10 the visitor is not asked again, no error", not r["asks"] and not r["alert"], f"{w}: {r}")
            await p.wait_for_timeout(int(max(SLOW + .4 - took, .5) * 1000)); r = await p.evaluate("(id) => B.now(id)", shown[-1]); expect("10 and it stays there", same(was, r) and not r["alert"], f"{w}: {was} -> {r}"); expect("10 going back adds no step to the history", r["length"] == was["length"] + 1 + n, f"{w}: {was['length']} -> {r['length']}")
            await p.go_forward(); await arrived(p, "match"); expect("10 forward goes to the match again", shown[-1].split("_")[0] in unquote(p.url), p.url); expect("pages open without errors", not c.log, f"{w}: {c.log[:2]}"); await c.close()

        async def twice():
            """Another league, a second match, and a reload that is not a return."""
            c = await context(); p = await c.new_page(); await go(p, "index.html#E0"); await enter(p, ids("E0")[-1]); await arrow(p).click(); await arrived(p, "list"); await p.wait_for_timeout(100); await p.evaluate("(n) => K.all('header a').find((a) => a.textContent.trim() === n).click()", NAMES["CL"]); await p.wait_for_timeout(100)
            expect("10 another league starts at the top", await p.evaluate("scrollY") == 0, await p.evaluate("scrollY")); was = await enter(p, ids("CL")[7]); await tabs(p, 2); await arrow(p).click(); await arrived(p, "list"); await p.wait_for_timeout(150); r = await p.evaluate("(i) => B.now(i)", ids("CL")[7]); expect("10 the same place, league and folds", same(was, r), f"second match, other league: {was} -> {r}")
            await p.go_back(); await p.wait_for_timeout(150); r = await p.evaluate("B.now('')"); expect("10 one step further back is the league before", r["league"] == NAMES["E0"], r); await c.close()

        async def no_list(kind, n):
            """No list behind the match: the arrow opens the match's league."""
            code = "CL"; i = ids(code)[4]; w = f"{kind}, {n} tabs"; c = await context()
            if kind == "shared link": p = await c.new_page(); await go(p, f"{quote(i)}.html")
            elif kind == "shared link, in a tab used before": p = await c.new_page(); await go(p, "index.html#E0"); await p.goto("about:blank"); await go(p, f"{quote(i)}.html")
            elif kind == "from another match": p = await c.new_page(); await go(p, "index.html#E0"); await enter(p, ids("E0")[0]); await go(p, f"{quote(i)}.html")
            else:
                q = await c.new_page(); await go(q, f"index.html#{code}"); was = await q.evaluate("(K.open(), B.now(''))"); at = q.locator(f"main a[href*='{quote(i)}']").first
                async with c.expect_page() as new: await at.click(**({"button": "middle"} if kind == "middle click" else {"modifiers": ["ControlOrMeta"]}))
                p = await new.value; await arrived(p, "match"); await p.wait_for_timeout(80); expect("10 a new tab leaves the list as it is", "index.html" in q.url and (await q.evaluate("B.now('')"))["open"] == was["open"], q.url)
            await tabs(p, n); await arrow(p).click(); await p.wait_for_timeout(100)
            try: await arrived(p, "list", 5000)
            except Exception: pass
            r = await p.evaluate("window.B ? B.now('') : {}"); expect("10 without a list behind it, the arrow opens the match's league: never a dead button", p.url.endswith(f"index.html#{code}") and r.get("league") == NAMES[code], f"{w}: {p.url} {r}"); expect("pages open without errors", not c.log, f"{w}: {c.log[:2]}"); await c.close()

        async def modifier():
            """The arrow with the modifier key opens the list in a new tab, and this one stays."""
            c = await context(); p = await c.new_page(); await go(p, "index.html#SP1"); await enter(p, ids("SP1")[2])
            async with c.expect_page() as new: await arrow(p).click(modifiers=["ControlOrMeta"])
            q = await new.value; await arrived(q, "list"); await p.wait_for_timeout(900); expect("10 the arrow with the modifier key opens a new tab and leaves this one", "index.html" not in p.url and (await q.evaluate("B.now('')"))["league"] == NAMES["SP1"], f"{p.url} {q.url}"); await c.close()

        async def broken_match():
            """The match's own data cannot be reached: the arrow still works."""
            for first in (True, False):
                c = await context(); i = ids("E0")[3]; await c.route(f"**/data/matches/{'*'}", dead); p = await c.new_page()
                if first: await go(p, "index.html#E0"); await p.evaluate("(i) => B.link(i).click()", i); await p.wait_for_selector("[role=alert]")
                else: await p.goto(f"{base}{quote(i)}.html"); await p.wait_for_selector("[role=alert]")
                await arrow(p).click(); await arrived(p, "list"); expect("10 the arrow works on a match that could not be loaded", (await p.evaluate("B.now('')"))["league"] == NAMES["E0"], p.url); await c.close()

        GEN = "2026-12-27T09:30:00Z"
        def newer(gone=False):
            """The next forecasts: every match but the large one has other chances. gone: the matches of the first day are played and off the list."""
            d = json.loads(json.dumps(HOME)); d["generated_at"] = GEN
            for l in d["leagues"]:
                hero = min(l["fixtures"][:10], key=lambda f: abs(f["probs"]["home"] - f["probs"]["away"]))["id"]; first = l["fixtures"][0]["date"]
                for f in l["fixtures"]:
                    if f["id"] != hero: f["probs"] = {"home": .11, "draw": .22, "away": .67}
                if gone: l["fixtures"] = [f for f in l["fixtures"] if f["date"] != first]
            return d

        async def fresh_gone():
            """The same, with yesterday's matches off the list: the match being read must not slip away."""
            async def later(r): await asyncio.sleep(1); await r.fulfill(status=200, content_type="application/json", body=json.dumps(newer(True)))
            for size in (390, 1440):
                c = await context(size); p = await c.new_page(); await go(p, "index.html#E0"); i = ids("E0")[-1]; was = await enter(p, i); c.home = later; await arrow(p).click(); await arrived(p, "list"); await p.wait_for_function("(sessionStorage['arbiter.home'] ?? '').includes('2026-12-27T09:30:00Z')", timeout=5000); await p.wait_for_timeout(100); r = await p.evaluate("(i) => B.now(i)", i); expect("10 newer forecasts without yesterday's matches do not move the reader either", r["top"] is not None and abs(r["top"] - was["top"]) <= 2, f"{size}: the match read moved from {was['top']} to {r['top']} px, folds {r['open']}"); await c.close()

        async def fresh():
            """Newer forecasts arrive while the visitor is reading, or while the dialog is open."""
            async def later(r): await asyncio.sleep(1.2); await r.fulfill(status=200, content_type="application/json", body=json.dumps(newer()))
            for size in (390, 1440):
                c = await context(size); p = await c.new_page(); await go(p, "index.html#E0"); i = ids("E0")[-1]; was = await enter(p, i); await tabs(p, 1 if size == 390 else 0); c.home = later; await arrow(p).click(); await arrived(p, "list"); early = await p.evaluate("(i) => [B.link(i).innerText, B.now(i)]", i)
                await p.mouse.wheel(0, -300); await p.wait_for_timeout(100); moved = await p.evaluate("(i) => B.now(i)", i); await p.wait_for_function("(sessionStorage['arbiter.home'] ?? '').includes('2026-12-27T09:30:00Z')", timeout=5000); await p.wait_for_timeout(100); r = await p.evaluate("(i) => [B.link(i).innerText, B.now(i)]", i)
                expect("10 the kept forecasts first, then the newer ones", "67%" not in early[0] and "67%" in r[0], f"{size}: {early[0][:60]!r} {r[0][:60]!r}"); expect("10 newer forecasts do not move the reader", same(moved, r[1]) and same(was, early[1]), f"{size}: {moved} -> {r[1]}")
                c.home = dead; await p.reload(); await arrived(p, "list"); expect("10 the newer forecasts are the ones kept", GEN in (await p.evaluate("sessionStorage['arbiter.home']") or ""), size); await c.close()
            c = await context(); p = await c.new_page(); await go(p, "index.html#E0"); await enter(p, ids("E0")[0]); c.home = later; await arrow(p).click(); await arrived(p, "list"); await p.locator("header button").click(); await p.locator("dialog input:not([type=checkbox])").fill("Hull"); await p.keyboard.press("Enter"); await p.wait_for_function("(sessionStorage['arbiter.home'] ?? '').includes('2026-12-27T09:30:00Z') || performance.now() > 6000"); await p.locator("dialog").get_by_role("button", name="Show my teams").click(); await p.wait_for_timeout(100); t = await p.evaluate("document.querySelector('main').innerText")
            expect("10 newer forecasts that arrive while the dialog is open are used", "67%" in t and "Next for Hull" in t, repr(t[:120])); await c.close()

        async def storage():
            FULL = "Storage.prototype.setItem = function () { throw new DOMException('full', 'QuotaExceededError'); };"; BLOCK = "for (const k of ['localStorage', 'sessionStorage']) Object.defineProperty(window, k, { get() { throw new DOMException('no', 'SecurityError'); } });"
            for kind, script in (("full", FULL), ("blocked", BLOCK)):
                c = await context(script=script); p = await c.new_page(); await go(p, "index.html#E0")
                if await p.evaluate("!!document.querySelector('dialog[open]')"): await p.keyboard.press("Escape"); await p.wait_for_timeout(50)
                was = await enter(p, ids("E0")[-1]); await arrow(p).click(); await arrived(p, "list"); await p.wait_for_timeout(150); r = await p.evaluate("(i) => B.now(i)", ids("E0")[-1]); expect("10 without storage: still the same place", same(was, r) and not c.log, f"{kind}: {was} -> {r} {c.log[:1]}"); await c.close()
            for junk in ("{", "7", "null", '{"version":"old","data":{"leagues":[]}}'):
                c = await context(script=f"if (location.protocol === 'http:' && !sessionStorage.getItem('arbiter.home')) sessionStorage.setItem('arbiter.home', {json.dumps(junk)});"); p = await c.new_page(); await go(p, "index.html#E0"); expect("12 kept forecasts that are damaged or of another version are not used", await p.evaluate("K.cards().length") == len(ids("E0")) and not c.log, f"{junk}: {c.log[:1]}"); await c.close()
            c = await context(teams='["Slovan Bratislava"]'); p = await c.new_page(); await go(p, "index.html#CL"); state = []; await p.evaluate("addEventListener('pagehide', () => localStorage.setItem('seen', JSON.stringify(history.state)))"); await enter(p, ids("CL")[2]); state = await p.evaluate("[localStorage.getItem('seen'), Object.keys(sessionStorage), JSON.parse(sessionStorage.getItem('arbiter.home')), Object.keys(localStorage).filter((k) => k !== 'seen')]")
            expect("12 only the public forecasts are kept, with their version; the teams stay in their own place", state[1] == ["arbiter.home"] and state[2]["data"] == HOME and set(state[2]) == {"version", "data"} and re.search(r"\?v=\w+", state[2]["version"]) and state[3] == ["arbiter.teams"] and "Bratislava" not in state[0], f"{state[0]} {state[1]} {list(state[2])} {state[2].get('version')} {state[3]}"); await c.close()

        V = f"{quote(ids('E0')[0])}.html"; stem = lambda f: re.sub(r"[.-][0-9a-f]{8,}(?=\.js)", "", f)
        async def lost(url, files, how, forever):
            w = f"{url[:22]}: {files if isinstance(files, str) else 'all files' if 'rescue.js' in files else 'all but rescue.js'} lost {'for good' if forever else 'once'} ({how})"; hit = {files} if isinstance(files, str) else set(files); c = await context(); c.lose = lambda f, n: how if stem(f) in hit and (forever or n == 1) else None; p = await c.new_page(); await p.goto(base + url, wait_until="commit")
            try: await p.wait_for_function("document.querySelector('main') && !/^\\s*loading/i.test(document.querySelector('main').innerText) && document.querySelector('h1,[role=alert]')", timeout=6000)
            except Exception: pass
            await p.wait_for_timeout(300); r = await p.evaluate("(() => { const m = document.querySelector('main'); return [m.innerText.trim().slice(0, 90), !!document.querySelector('h1'), [...document.querySelectorAll('[role=alert] button')].some((b) => /try again/i.test(b.textContent) && b.getBoundingClientRect().height >= 43.5)]; })()")
            expect("11 a lost script never leaves the page on 'Loading'", not re.match(r"(?i)loading", r[0]), f"{w}: {r[0]!r}, {c.loads} loads")
            if not forever and not re.match(r"(?i)loading", r[0]): expect("11 a file lost once repairs itself with one reload", r[1] and c.loads <= 2, f"{w}: {r}, {c.loads} loads")
            if forever and hit != {"rescue.js"} and not re.match(r"(?i)loading", r[0]):
                expect("11 lost for good: says so, with 'Try again', after one reload", r[2] and not r[1] and c.loads == 2, f"{w}: {r}, {c.loads} loads"); c.lose = None
                if r[2]: await p.get_by_role("button", name="Try again").click(); await p.wait_for_selector("h1", state="attached", timeout=6000); expect("11 'Try again' works once the connection is back", await p.evaluate("!document.querySelector('[role=alert]')"), w)
            if forever and hit == {"rescue.js"}: expect("11 the page does not need the rescue script", r[1], f"{w}: {r}")
            await c.close()
        async def none_arrive(url, motion, size):
            """No script at all, not even the one that helps: a plain link, by CSS alone."""
            w = f"{url[:22]} at {size}, motion {motion}"; c = await context(size, reduced_motion=motion); c.lose = lambda f, n: "dropped"; p = await c.new_page(); await p.goto(base + url, wait_until="commit"); link = p.get_by_role("link", name=re.compile("load the page again", re.I)); await p.wait_for_timeout(2500); expect("13 the link is not there while the page may still load", not await link.count(), w)
            start_ = time.time()
            while time.time() - start_ < 7 and not await link.count(): await p.wait_for_timeout(100)
            expect("13 no script arrives: the link appears within 9 seconds", await link.count() == 1 and time.time() - start_ + 2.5 < 9.6, f"{w}: after {time.time() - start_ + 2.5:.1f} s"); await p.evaluate("document.fonts.ready"); await layout(p, f"no script, {w}"); await contrast(p, f"no script, {w}")
            c.lose = None; await link.click(); await p.wait_for_selector("h1", state="attached", timeout=6000); expect("13 pressing it loads the page once the files arrive", not await p.evaluate("!!document.querySelector('[role=alert]')") and "still nothing" not in tidy(await p.evaluate("document.body.innerText")), w); print("note: after 'Load the page again':", p.url.split("/")[-1], "was", url) if "#" in url and "#" not in p.url else None; await c.close()
        async def lost_look():
            """The message itself, and a lost file without storage: no endless reloading."""
            for size in (278, 390, 1440):
                for url in ("index.html", V):
                    c = await context(size); c.lose = lambda f, n: stem(f) == "dom.js"; p = await c.new_page(); await p.goto(base + url); await p.wait_for_selector("[role=alert]"); await p.evaluate("document.fonts.ready"); await layout(p, f"lost file, {url[:12]} at {size}"); await contrast(p, f"lost file, {url[:12]} at {size}")
                    if url == V: c.lose = None; await arrow(p).click(); await arrived(p, "list"); expect("11 the arrow works on a match whose script is lost", "index.html" in p.url, p.url)
                    await c.close()
            c = await context(script="for (const k of ['localStorage', 'sessionStorage']) Object.defineProperty(window, k, { get() { throw new DOMException('no', 'SecurityError'); } });"); c.lose = lambda f, n: stem(f) == "format.js"; p = await c.new_page(); await p.goto(base + "index.html"); await p.wait_for_timeout(1200); expect("11 without storage: a message, no endless reloading", await p.evaluate("!!document.querySelector('[role=alert]')") and c.loads <= 2, f"{c.loads} loads"); await c.close()

        async def pool(jobs, k=7):
            gate = asyncio.Semaphore(k)
            async def one(j):
                async with gate:
                    if len(FAILS["check ran"]) > 8: j.close(); return
                    try: await j
                    except Exception as e: import traceback; expect("check ran", False, f"{type(e).__name__}: {str(e)[:220]} at {[x.strip()[:200] for x in traceback.format_exc().split(chr(10)) if 'back_checks.py' in x][-3:]}")
            await asyncio.gather(*map(one, jobs))
        FAV = '["Arsenal", "Real Madrid", "Hull"]'
        def scripts(page):
            """Every script of a page, found by following the imports."""
            todo, seen = re.findall(r'<script[^>]*src="([^"?]+)', (SERVED / "arbiter" / page).read_text()), []
            while todo:
                f = todo.pop().replace("./", "")
                if f not in seen: seen.append(f); todo += re.findall(r'(?:from|import)\s*"(\./[^"?]+)', (SERVED / "arbiter" / f).read_text())
            return sorted(seen)
        own = {u: scripts(unquote(u)) for u in ("index.html", V)}; expect("the scripts were found", all(len(x) >= 6 and "rescue.js" in x for x in own.values()), own)
        await pool([back("arrow", 0, 390, "E0"), back("arrow", 3, 390, "E0"), back("arrow", 5, 390, "CL"), back("arrow", 0, 1440, "E0"), back("arrow", 1, 390, "SP1", FAV), back("arrow", 2, 390, "E0", FAV), back("arrow", 0, 390, "E0", folds=False), back("arrow", 0, 390, "E0", hashed=False), back("arrow, by keyboard", 0, 1440, "CL"),
                    back("browser", 0, 390, "E0"), back("browser", 2, 390, "CL"), back("browser", 0, 1440, "E0", FAV), back("browser", 0, 390, "E0", folds=False), back("arrow", 2, 390, "E0", then="after reloading the match"), back("arrow", 1, 390, "E0", then="the forecasts cannot be reached"), back("arrow", 0, 390, "E0", then="the list page comes 2.5 s late"), back("arrow", 3, 390, "CL", then="the list page comes 2.5 s late"), back("browser", 1, 390, "E0", then="the list page comes 2.5 s late"), back("browser", 0, 1440, "CL", then="the forecasts cannot be reached"),
                    twice(), modifier(), broken_match(), fresh(), fresh_gone(), storage(), lost_look()] + [no_list(k, n) for k in ("shared link", "shared link, in a tab used before", "from another match", "modifier click", "middle click") for n in (0, 2)]
                   + [lost(u, f, how, ever) for u, fs in own.items() for f in fs for how, ever in (("dropped", False), ("dropped", True))] + [lost(u, "dom.js", 503, e) for u in own for e in (False, True)] + [lost(u, [f for f in fs if f != "rescue.js"], "dropped", e) for u, fs in own.items() for e in (False, True)] + [none_arrive(u, m, z) for u, m, z in (("index.html", "reduce", 390), ("index.html#CL", "no-preference", 278), (V, "reduce", 1440), (V, "no-preference", 390))], 10)
        await browser.close()
    server.shutdown()


if __name__ == "__main__":
    start = time.time(); asyncio.run(asyncio.wait_for(main(), 400)); FAILS = {k: v for k, v in FAILS.items() if v}
    for n, bad in FAILS.items(): print(f"FAIL {n}  ({len(bad)}x)\n     " + "\n     ".join(b[:420] for b in dict.fromkeys(bad[:6])))
    print(f"back_checks: {len(PASSED - set(FAILS))} passed, {len(FAILS)} failed ({time.time() - start:.0f} s)"); sys.exit(bool(FAILS))
