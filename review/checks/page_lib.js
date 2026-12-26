// Finds things on a page by role, text and size. No class names of the project.
window.K = (() => {
  const all = (s, r = document) => [...r.querySelectorAll(s)];
  const box = (n) => { const b = n.getBoundingClientRect(); return [b.left, b.top + scrollY, b.right, b.bottom + scrollY]; };
  const sr = (n) => { for (let p = n; p && p !== document.body; p = p.parentElement) { const s = getComputedStyle(p), b = p.getBoundingClientRect(); if (/inset\(50%|inset\(100%/.test(s.clipPath) || (s.position === "absolute" && s.clip !== "auto") || (b.width <= 1.5 && b.height <= 1.5 && s.overflow !== "visible")) return true; } return false; };
  const away = (n) => { const b = n.getBoundingClientRect(); return b.bottom + scrollY <= 1 || b.right + scrollX <= 1; }; // such as a skip link that waits above the page
  const seen = (n) => !away(n) && n.checkVisibility({ visibilityProperty: true, opacityProperty: true }) && !sr(n);
  const texts = (root = document.body) => { // every visible piece of text with the lines it takes up
    const out = [], w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let t; (t = w.nextNode());) {
      const n = t.parentElement; if (!t.textContent.trim() || n.closest("script,style,noscript,template,title") || !seen(n)) continue;
      const g = document.createRange(); g.selectNodeContents(t); const size = parseFloat(getComputedStyle(n).fontSize);
      const lines = [...g.getClientRects()].filter((r) => r.width > 1).map((r) => { const m = (r.top + r.bottom) / 2 + scrollY, h = Math.min(r.height, size * 0.72) / 2; return [r.left, m - h, r.right, m + h]; });
      if (lines.length) out.push({ n, t: t.textContent.trim(), raw: t.textContent, x: t, lines, size });
    } return out; };
  // The same as sentences: pieces of one paragraph are joined as written, however many elements they are split over.
  const flow = (pieces) => { const block = (n) => { let p = n; while (/^(inline|contents)$/.test(getComputedStyle(p).display)) p = p.parentElement; return p; }; let last = null, old = null, s = ""; const gap = (a, z) => { const g = document.createRange(); g.setStart(a, a.length); g.setEnd(z, 0); return /\s/.test(g.toString()); }; for (const t of pieces) { const b = block(t.n); s += (b !== last ? " \n " : gap(old, t.x) ? " " : "") + t.raw; last = b; old = t.x; } return s; };
  const scroller = (n) => { for (let p = n; p && p !== document.body; p = p.parentElement) if (/auto|scroll/.test(getComputedStyle(p).overflowX) && p.scrollWidth > p.clientWidth + 1) return p; return null; };
  const file = (a) => { try { const u = new URL(a.href); return u.origin === location.origin && /_.*_.*\.html$/.test(u.pathname) ? decodeURIComponent(u.pathname.split("/").pop()).replace(/\.html$/, "").normalize("NFC") : null; } catch { return null; } };
  const open = () => all("details").forEach((d) => { d.open = true; });
  const cards = () => { // one entry per separate place that links to a match
    const links = all("a[href]").filter(file), roots = new Map();
    for (const a of links) { let r = a; while (r.parentElement && r.parentElement !== document.documentElement && r.parentElement.querySelectorAll && all("a[href]", r.parentElement).every((b) => !file(b) || file(b) === file(a)) && r.parentElement !== document.body) r = r.parentElement; if (!roots.has(r)) roots.set(r, file(a)); }
    const heads = all("h1,h2,h3,h4").filter(seen);
    return [...roots].map(([r, id]) => { const before = heads.filter((h) => h.compareDocumentPosition(r) & 4 && !r.contains(h)); return { root: r, id, seen: seen(r) && links.some((a) => r.contains(a) && seen(a)), text: r.innerText, day: before.map((h) => h.innerText), crests: all("img", r).filter(seen).map((i) => i.src), aria: all("[aria-label],[title],[alt]", r).concat(r).map((n) => ["aria-label", "title", "alt"].map((k) => n.getAttribute(k) ?? "").join(" ")).join(" ") }; }); };
  const field = (root) => { // the element that paints the two clubs' colours
    const has = (n) => ["", "::before", "::after"].some((p) => /gradient/.test(getComputedStyle(n, p || null).backgroundImage)); const area = (n) => { const b = n.getBoundingClientRect(); return b.width * b.height; };
    const c = [root, ...all("*", root)].filter((n) => has(n) && area(n) > 20000 && seen(n)).sort((a, b) => area(b) - area(a)); if (c.length) return c[0];
    for (let p = root; p; p = p.parentElement) if (has(p)) return p; return root; };
  const buttons = (r = document) => all("button,[role=tab],[role=button],[role=radio],summary", r);
  const on = (b) => ["aria-pressed", "aria-selected", "aria-checked"].some((k) => b.getAttribute(k) === "true");
  const tidy = (s) => s.replace(/\u2060/g, "").replace(/\s+/g, " ").trim().toLowerCase();
  const button = (label) => buttons().find((b) => seen(b) && tidy(b.textContent) === tidy(label)) ?? buttons().find((b) => tidy(b.textContent) === tidy(label));
  const tabs = () => all("[role=tab]").filter(seen);
  const pitch = (names) => { // the smallest box after the moment buttons that holds nearly all the players' names
    const old = document.querySelector("[data-found-pitch]"); if (old) return old;
    const start = button("Line-ups") ?? button("Lineups") ?? button("Line ups"); if (!start) return null; const low = names.map(tidy);
    const ok = (n) => { const b = n.getBoundingClientRect(); if (b.width < 200 || b.height < 200 || !(start.compareDocumentPosition(n) & 4)) return false; const t = tidy(n.textContent); return low.length ? low.filter((x) => t.includes(x)).length >= low.length * 0.9 : b.width / b.height > 1.4 && b.width / b.height < 1.7 || b.height / b.width > 1.3 && b.height / b.width < 1.7; };
    const c = all("*").filter(ok), least = c.filter((n) => !c.some((m) => m !== n && n.contains(m))); if (least[0]) least[0].dataset.foundPitch = ""; return least[0] ?? null; };
  const board = (names, more = []) => {
    const P = pitch(names); if (!P) return null; const b = box(P), W = b[2] - b[0], H = b[3] - b[1], low = new Set([...names, ...more].map(tidy));
    const round = all("*", P).filter((n) => { if (n.tagName === "circle") return seen(n) && n.getBoundingClientRect().width <= 42; const r = n.getBoundingClientRect(), s = getComputedStyle(n); return r.width >= 7 && r.width <= 42 && Math.abs(r.width - r.height) < 1.5 && (s.borderRadius.includes("%") ? parseFloat(s.borderRadius) >= 50 : parseFloat(s.borderRadius) >= r.width / 2 - 1) && (s.backgroundColor !== "rgba(0, 0, 0, 0)" || parseFloat(s.borderTopWidth) > 0 || s.backgroundImage !== "none") && seen(n); });
    const dots = round.filter((n) => !round.some((m) => m !== n && m.contains(n))).map((n) => { const q = box(n), s = getComputedStyle(n); return { x: (q[0] + q[2]) / 2, y: (q[1] + q[3]) / 2, r: (q[2] - q[0]) / 2, c: n.tagName === "circle" ? s.fill : s.backgroundColor, text: n.textContent.trim() }; });
    const found = new Map(); // a name may be split over elements: take the smallest one that holds all of it
    for (const t of texts(P)) for (let p = t.n; p && p !== P; p = p.parentElement) if (low.has(tidy(p.textContent))) { found.set(p, [...(found.get(p) ?? []), ...t.lines]); break; }
    const labels = [...found].map(([n, l]) => { const v = (k, f) => f(...l.map((q) => q[k])); return { t: n.textContent.trim(), b: [v(0, Math.min), v(1, Math.min), v(2, Math.max), v(3, Math.max)], cut: v(1, Math.max) - v(1, Math.min) > 4 }; });
    return { up: H > W, box: b, dots, labels, all: P.innerText }; };
  const layout = (inPitch = false) => { // what cannot be read or tapped
    const W = document.documentElement.clientWidth, out = { wide: document.documentElement.scrollWidth - W, off: [], cut: [], over: [], small: [] }, P = document.querySelector("[data-found-pitch]"), boxes = [];
    for (const t of texts()) { if (P && P.contains(t.n) && !inPitch) continue; const s = scroller(t.n);
      for (const l of t.lines) { if (s) continue; if (l[2] > W + 1 || l[0] < -1) out.off.push(t.t.slice(0, 40)); boxes.push([l, t.t.slice(0, 30), t.n]);
        for (let p = t.n; p && p !== document.body; p = p.parentElement) { const c = getComputedStyle(p); if (c.overflowX === "visible" && c.overflowY === "visible") continue; const q = box(p); if (l[0] < q[0] - 1.5 || l[2] > q[2] + 1.5 || l[1] < q[1] - 1.5 || l[3] > q[3] + 1.5) { out.cut.push(t.t.slice(0, 40)); break; } if (c.textOverflow === "ellipsis" && p.scrollWidth > p.clientWidth + 1) { out.cut.push("... " + t.t.slice(0, 40)); break; } } } }
    all("img").filter(seen).forEach((i) => { if (!(P && P.contains(i)) && !scroller(i)) boxes.push([box(i), "a crest", i]); });
    boxes.sort((a, b) => a[0][1] - b[0][1]);
    for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length && boxes[j][0][1] < boxes[i][0][3]; j++) { const [a, s, n] = boxes[i], [b, t, m] = boxes[j]; if (n !== m && Math.min(a[2], b[2]) - Math.max(a[0], b[0]) > 2.5 && Math.min(a[3], b[3]) - Math.max(a[1], b[1]) > 2.5) out.over.push(s + " / " + t); }
    const was = [scrollX, scrollY];
    for (const n of all("a[href],button,summary,[role=tab],[role=button],[role=radio],input,select").filter(seen)) { const b = n.getBoundingClientRect(); if (b.width >= 43.5 && b.height >= 43.5) continue; const s = getComputedStyle(n), own = n.textContent.trim(); if (n.tagName === "A" && s.display === "inline" && n.parentElement.textContent.trim().length > own.length + 3) continue;
      n.scrollIntoView({ block: "center", inline: "center", behavior: "instant" }); const q = n.getBoundingClientRect(), x = (q.left + q.right) / 2, y = (q.top + q.bottom) / 2; const hit = (dx, dy) => { const e = document.elementFromPoint(Math.min(Math.max(x + dx, 1), innerWidth - 2), y + dy); return e && (n.contains(e) || e.contains(n) && e.tagName === "A"); };
      if (!(hit(0, 20.5) && hit(0, -20.5) && hit(20.5, 0) && hit(-20.5, 0))) out.small.push(`${own.slice(0, 24) || n.getAttribute("aria-label")} ${Math.round(b.width)}x${Math.round(b.height)}`); }
    scrollTo(...was); return out; };
  const c2d = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  const rgba = (s) => { c2d.clearRect(0, 0, 1, 1); c2d.fillStyle = "#000"; c2d.fillStyle = s; c2d.fillRect(0, 0, 1, 1); const d = c2d.getImageData(0, 0, 1, 1).data; return [d[0], d[1], d[2], d[3] / 255]; };
  const inks = () => { const P = document.querySelector("[data-found-pitch]"); return texts().map((t) => { const s = getComputedStyle(t.n), c = rgba(s.color); let o = c[3]; for (let p = t.n; p; p = p.parentElement) o *= +getComputedStyle(p).opacity; return { t: t.t.slice(0, 40), lines: t.lines.filter((l) => l[0] >= 0 && l[2] <= innerWidth), c: [c[0], c[1], c[2], o], big: t.size >= 24 && +s.fontWeight >= 700, pitch: !!P && P.contains(t.n) }; }).filter((t) => t.lines.length); };
  // The largest part of the page around a heading that does not reach the next heading of the same kind.
  const part = (rx) => { const h = all("h1,h2,h3,[role=heading]").find((n) => rx.test(n.textContent) && seen(n)); if (!h) return null; let r = h; const stop = (n) => all(h.tagName, n).length > 1 || n === document.body || n.tagName === "MAIN"; while (r.parentElement && !stop(r.parentElement)) r = r.parentElement; return r; };
  const ten = () => buttons().filter((b) => /^\d+\s*[\u2013-]\s*\d+/.test(tidy(b.textContent).replace(/^(won|drew|lost|w|d|l)\s*/, "")) && !b.matches("summary,[role=tab]"));
  return { all, box, seen, texts, flow, cards, field, buttons, button, on, tabs, pitch, board, layout, inks, part, ten, open, tidy, file };
})();
