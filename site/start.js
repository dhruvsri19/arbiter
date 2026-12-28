// The starting page: liquid glass over two clubs' flags. It goes through the
// favourites' next match and the closest one of each competition, and leads to
// the matches, the tables and the choice of a team. opening.js decides what to
// show, glass.js draws the glass. GSAP, Motion and Lenis (see lib/) move things.
import { crest, el, loadData, matchAddress, renderProblem, spoken } from "./dom.js";
import { savedTeams, saveTeams } from "./favourites.js";
import { enDash } from "./format.js";
import { Glass } from "./glass.js";
import { comingMatches, openingSteps } from "./opening.js";

const { gsap, ScrollTrigger, Motion, Lenis } = window;
gsap.registerPlugin(ScrollTrigger);
const $ = (selector, from = document) => from.querySelector(selector);
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const spring = { type: "spring", stiffness: 420, damping: 32 };
const LISTED = 10; // matches in the list; all of them are one tap away
const LEADERS = 4; // teams of each table
const SHORT = { "Premier League": "Premier", "Champions League": "Champions" }; // for a phone's narrow buttons

// Filled in once the data is here (see start)
let leagues = [], coming = [], empty = false;

// ---------------------------------------------------------------- Picture
let glass = null;
const plain = () => { glass = null; document.documentElement.classList.add("nogl"); };
try { glass = new Glass($("#gl"), calm); } catch (error) { console.warn("Plain glass:", error.message); plain(); }
$("#gl").addEventListener("webglcontextlost", () => { plain(); if (shown) redraw(); });
const look = glass?.look ?? { split: 0.5 };
const stage = $(".stage"), slab = $(".slab"), pieces = [...document.querySelectorAll(".piece")];
const narrow = () => innerWidth < 760 && (innerHeight >= 540 || innerWidth < 480); // the pieces on top of each other, as in start.css

/** Places the glass between the two names, and prints the names to meet it. */
function poster(m) {
  const W = innerWidth, H = glass?.H ?? innerHeight, S = stage.clientHeight, pad = parseFloat(getComputedStyle(slab).left);
  const footTop = S - $(".foot").offsetHeight - parseFloat(getComputedStyle($(".foot")).bottom);
  const top = 86, room = footTop - top - 12, small = narrow();
  const canvas = document.createElement("canvas"), scale = Math.min(glass?.scale ?? 1, 2, 4096 / Math.max(W, H));
  canvas.width = W * scale; canvas.height = H * scale;
  const ink = canvas.getContext("2d");
  ink.scale(scale, scale); ink.fillStyle = "#fff";
  const slabH = small ? Math.min(Math.max(room * 0.46, Math.min(176, room)), 320) : Math.min(Math.max(room * 0.3, Math.min(140, room * 0.62)), 184);
  const each = Math.max((room - slabH) / 2, 0), dip = !glass ? -8 : small ? Math.min(9, slabH * 0.03) : slabH * 0.2; // how far the names reach behind the glass
  // Long names stand condensed and short ones expanded, so each fills the line.
  const fit = (name, tail) => {
    let best = null;
    for (const [stretch, percent] of [["expanded", 125], ["semi-expanded", 112], ["normal", 100], ["semi-condensed", 87], ["condensed", 75]]) {
      ink.font = `600 100px "Mona Sans", "Helvetica Neue", Arial, sans-serif`;
      if ("fontStretch" in ink) ink.fontStretch = stretch;
      if ("letterSpacing" in ink) ink.letterSpacing = "-4px";
      const wide = ink.measureText(name).width, size = Math.min(((W - pad * 2) / wide) * 100, (each + dip) / tail);
      const fills = (size * wide) / 100;
      if (!best || fills > best.fills + 6 || size > best.size * 1.04 && fills > best.fills - 6) best = { size, stretch, fills, percent };
    }
    ink.font = `600 ${best.size}px "Mona Sans", "Helvetica Neue", Arial, sans-serif`;
    if ("fontStretch" in ink) ink.fontStretch = best.stretch;
    if ("letterSpacing" in ink) ink.letterSpacing = `${-0.04 * best.size}px`;
    return best;
  };
  const slabTop = top + each;
  if (each < 14) ink.globalAlpha = 0; // no room for names: only the crests say who plays
  const home = fit(m.home, 0.78);
  ink.textAlign = "left"; ink.fillText(m.home, pad - home.size * 0.05, slabTop + dip);
  const away = fit(m.away, /[gjpqyQ,]/.test(m.away) ? 0.95 : 0.78), foot = slabTop + slabH - dip + away.size * 0.735;
  ink.textAlign = "right"; ink.fillText(m.away, W - pad - away.size * 0.01, foot);
  if (!glass) { // the same names as plain words
    const [first, , second] = $("#names").children;
    first.style.opacity = second.style.opacity = each < 14 ? 0 : 1;
    Object.assign(first.style, { left: `${pad}px`, top: `${slabTop + dip}px`, fontSize: `${home.size}px`, fontStretch: `${home.percent}%` });
    Object.assign(second.style, { right: `${pad}px`, top: `${foot}px`, fontSize: `${away.size}px`, fontStretch: `${away.percent}%` });
  }
  // The seam runs behind the glass: across a computer's, or through the draw on a phone.
  const middle = small ? (m.percents[0] + m.percents[1] / 2) / 100 : 0.5;
  return { canvas, slabTop, slabH, seam: (slabTop + slabH * Math.min(Math.max(middle, 0.3), 0.7)) / H, lean: small ? 0.004 : (slabH * 0.4) / H };
}

/** Where the draw's piece of glass has its middle: there the seam between the flags climbs. */
const splitOf = ([h, d]) => (h + d / 2) / 100;

function setWords(m) {
  $("#names").replaceChildren(...[m.home, " v ", m.away].map((text, i) => { const part = el("span", i === 1 ? "visually-hidden" : null); part.textContent = text; return part; }));
  [m.home, null, m.away].forEach((name, i) => {
    $(".in", pieces[i]).replaceChildren(...[name ? crest(name) : null, el("b"), el("span", "to", name ? spoken(`for ${name} `) : null, name ? "to win" : "to draw")].filter(Boolean));
  });
  const question = $("#question");
  question.replaceChildren(...el("p", null, m.question ?? `Who will win, ${m.home} or ${m.away}?`).childNodes);
  $("#when").textContent = m.when;
  const open = $("#open");
  open.replaceChildren(m.headline ? "See both game plans" : "Open the match", spoken(`: ${m.home} v ${m.away}`));
  open.href = matchAddress(m.id);
}
const setSlim = (m) => pieces.forEach((p, i) => p.classList.toggle("slim", !narrow() && ((innerWidth - 100) * m.percents[i]) / 100 < 235));

let shown = null, run = null, dyed = null; // dyed: the match whose colours the flags have
function show(m, { still = calm.matches } = {}) {
  if (m === shown) return;
  const before = shown; shown = dyed = m;
  run?.progress(1).kill();
  document.documentElement.style.setProperty("--h", m.flags[0]);
  document.documentElement.style.setProperty("--a", m.flags[1]);
  const place = () => { setWords(m); setSlim(m); const p = poster(m); stage.style.setProperty("--slab-top", `${p.slabTop}px`); stage.style.setProperty("--slab-h", `${p.slabH}px`); if (glass) { if (before && !still) gsap.to(look, { seam: p.seam, lean: p.lean, duration: 0.6 }); else Object.assign(look, { seam: p.seam, lean: p.lean }); } return p; };
  const insides = pieces.map((p) => $(".in", p));
  const count = (i, v) => { $("b", pieces[i]).textContent = `${Math.round(v)}%`; };
  const from = before?.percents ?? [34, 32, 34];
  if (glass) {
    const c = glass.colours; [c.h0, c.a0] = before ? [c.h1, c.a1] : m.flags; [c.h1, c.a1] = m.flags;
    if (before) glass.print(0, poster(before).canvas);
  }
  if (still) {
    const p = place(); glass?.print(1, p.canvas);
    Object.assign(look, { mix: 1, split: splitOf(m.percents), k: 0, textA: 2, textB: 0 });
    pieces.forEach((piece, i) => { piece.style.flexGrow = m.percents[i]; count(i, m.percents[i]); });
    gsap.set(insides, { opacity: 1 }); gsap.set([slab, ".ask"], { clearProps: "opacity,transform" });
    return;
  }
  const tl = run = gsap.timeline();
  if (!before) { // the first drop
    const p = place(); glass?.print(1, p.canvas);
    pieces.forEach((piece, i) => { piece.style.flexGrow = m.percents[i]; count(i, m.percents[i]); });
    Object.assign(look, { mix: 1, split: splitOf(m.percents), textA: 2, textB: 0, k: 60 });
    tl.from(look, { textB: -1, duration: 1.2, ease: "expo.out" }, 0)
      .fromTo(slab, { scaleX: 0.1, scaleY: 0.5, gap: 0 }, { scaleX: 1, scaleY: 1, duration: 1.15, ease: "elastic.out(1,.62)" }, 0.25)
      .to(slab, { gap: narrow() ? 8 : 10, duration: 0.6, ease: "back.out(2)" }, 0.85)
      .to(look, { k: 0, duration: 0.75, ease: "power2.in" }, 0.75)
      .fromTo(insides, { opacity: 0 }, { opacity: 1, duration: 0.4, stagger: 0.07 }, 0.8)
      .set(slab, { clearProps: "transform" });
    return;
  }
  // The glass runs together, takes its new shares, and parts again.
  look.textA = 0; look.textB = -1; look.mix = 0; look.k = Math.max(look.k, 0);
  const tally = { h: from[0], d: from[1], a: from[2] };
  tl.to([insides, ".ask"], { opacity: 0, duration: 0.18 }, 0)
    .to(slab, { gap: -4, duration: 0.34, ease: "power3.in" }, 0)
    .to(look, { k: 46, duration: 0.3, ease: "power2.out" }, 0)
    .to(slab, { scaleY: 0.8, scaleX: 0.985, duration: 0.34, ease: "power2.in" }, 0)
    .add(() => { const p = place(); glass?.print(1, p.canvas); }, 0.3)
    .to(look, { textA: 1, duration: 0.7, ease: "power3.in" }, 0)
    .to(look, { textB: 0, duration: 0.95, ease: "expo.out" }, 0.55)
    .to(look, { mix: 1, duration: 1.05, ease: "power1.inOut" }, 0.1)
    .to(look, { split: splitOf(m.percents), duration: 0.95, ease: "power3.inOut" }, 0.25)
    .to(pieces, { flexGrow: (i) => m.percents[i], duration: 0.8, ease: "power3.inOut" }, 0.34)
    .to(slab, { scaleY: 1, scaleX: 1, duration: 1, ease: "elastic.out(1,.55)" }, 0.62)
    .to(slab, { gap: narrow() ? 8 : 10, duration: 0.55, ease: "back.out(2.4)" }, 0.88)
    .to(look, { k: 0, duration: 0.7, ease: "power2.in" }, 0.8)
    .to(tally, { h: m.percents[0], d: m.percents[1], a: m.percents[2], duration: 0.7, ease: "power2.out", onUpdate: () => [tally.h, tally.d, tally.a].forEach((v, i) => count(i, v)) }, 0.62)
    .to([insides, ".ask"], { opacity: 1, duration: 0.35 }, 0.72)
    .set(slab, { clearProps: "transform" });
}

// ---------------------------------------------------------------- The steps of the first screen
let steps = [], trigger = null, step = -1, lenis = null, turning = false;
const pick = $("#pick"), drop = $("i", pick);
function moveDrop(at, still) {
  const buttons = pick.querySelectorAll("button"), button = buttons[at];
  buttons.forEach((b, i) => b.setAttribute("aria-pressed", String(i === at)));
  if (!button) return;
  const to = { x: button.offsetLeft, width: button.offsetWidth };
  if (still || calm.matches) { drop.style.transform = `translateX(${to.x}px)`; drop.style.width = `${to.width}px`; } else Motion.animate(drop, to, spring);
}
const spotOf = (i) => (steps.length > 1 ? ((stage.parentElement.offsetHeight - innerHeight) * i) / (steps.length - 1) : 0);
const goTo = (y, now) => (lenis ? lenis.scrollTo(y, { immediate: now || calm.matches, duration: 1.1 }) : scrollTo({ top: y, behavior: now || calm.matches ? "instant" : "smooth" }));
function atStep(i, options) {
  if (i === step && !options?.again) return;
  step = i; moveDrop(i, options?.still); show(steps[i].match, options);
}
function buildSteps() {
  steps = openingSteps(coming, leagues, savedTeams() ?? []);
  const many = steps.length > 3;
  document.documentElement.style.setProperty("--steps", steps.length);
  document.documentElement.classList.toggle("many", many);
  pick.replaceChildren(drop, ...steps.map(({ name, match, own }, i) => {
    const short = innerWidth < 760 && !own && (many || name === "Champions League") ? SHORT[name] ?? name : name;
    const button = el("button", null, crest(match.home), crest(match.away), el("span", "league", short));
    if (own) button.className = "own";
    button.type = "button"; button.setAttribute("aria-label", name);
    button.onclick = () => { goTo(spotOf(i)); if (calm.matches) atStep(i); };
    return button;
  }));
  trigger?.kill();
  trigger = ScrollTrigger.create({ trigger: "#top", start: "top top", end: "bottom bottom",
    onUpdate: (self) => { if (!leaving && !turning) atStep(Math.round(self.progress * (steps.length - 1))); } });
}
/** The same match again, for a new size of the window or without the glass. */
function redraw() {
  const m = shown;
  buildSteps(); step = Math.max(steps.findIndex(({ match }) => match === m), 0);
  shown = null; show(steps[step].match, { still: true }); moveDrop(step, true);
}

// ---------------------------------------------------------------- The list, with one lens that follows
const list = $("#list"), lens = $(".lens");
let hovered = null;
function under(row, m) {
  if (hovered === row) return;
  const first = !hovered; hovered = row;
  const to = { y: row.offsetTop, height: row.offsetHeight, opacity: 1 };
  if (first || calm.matches) Motion.animate(lens, to, { duration: 0 }); else Motion.animate(lens, to, { type: "spring", stiffness: 300, damping: 24, mass: 0.9 });
  dye(m);
}
/** The flags behind the list take the colours of the match under the lens. */
function dye(m) {
  dyed = m;
  if (!glass) return;
  const c = glass.colours;
  gsap.killTweensOf(look, "mix,split");
  if (look.mix > 0.5) [c.h0, c.a0] = [c.h1, c.a1];
  [c.h1, c.a1] = m.flags; look.mix = 0;
  gsap.to(look, { mix: 1, split: splitOf(m.percents), duration: calm.matches ? 0 : 0.8, ease: "power2.out", overwrite: "auto" });
}
function fillList() {
  list.append(...coming.slice(0, LISTED).map((m) => {
    const row = el("a", "row", crest(m.home), crest(m.away), el("b", null, `${m.home} v ${m.away}`), el("span", "at", m.when));
    row.href = matchAddress(m.id);
    row.addEventListener("pointerenter", () => under(row, m)); row.addEventListener("focus", () => under(row, m));
    row.addEventListener("click", (event) => leave(event, row, m));
    return row;
  }));
  $("#all").textContent = coming.length > LISTED ? `See all ${coming.length} matches` : "See the matches by league";
}
list.addEventListener("pointerleave", () => { hovered = null; Motion.animate(lens, { opacity: 0 }, { duration: calm.matches ? 0 : 0.2 }); });

// ---------------------------------------------------------------- Tables and teams
function fillTables(tables) {
  $("#tables").append(...tables.filter(({ rows }) => rows?.length).map(({ code, name, rows }) => {
    const full = el("a", null, spoken(`${name}: `), "Full table");
    full.href = `table.html#${code}`;
    const node = el("div", "table", el("h2", null, name), el("ol", null, ...rows.slice(0, LEADERS).map(({ team, points }) =>
      el("li", null, crest(team), el("b", null, team), el("span", null, points === 1 ? "1 pt" : `${points} pts`)))), full);
    Object.assign(node.dataset, { glass: "", frost: ".62", r: "44" });
    return node;
  }));
  if (!$(".table")) { $("#tables").hidden = true; $('.bar a[href="#tables"]').hidden = true; }
}
function fillCrests() {
  const names = [...new Set(coming.flatMap((m) => [m.home, m.away]))].sort((a, b) => a.localeCompare(b, "en"));
  const pressed = () => { const mine = savedTeams() ?? []; $("#crests").childNodes.forEach((b) => b.setAttribute("aria-pressed", String(mine.includes(b.dataset.team)))); };
  $("#crests").append(...names.map((name) => {
    const button = el("button", "press", crest(name), el("span", null, name));
    const image = $("img", button); if (image) image.loading = "lazy";
    button.type = "button"; button.dataset.team = name;
    button.onclick = () => {
      const mine = savedTeams() ?? [], on = !mine.includes(name);
      saveTeams(on ? [...mine, name] : mine.filter((other) => other !== name));
      pressed(); buildSteps(); ScrollTrigger.refresh();
      const i = Math.max(on ? steps.findIndex(({ match }) => match.home === name || match.away === name) : 0, 0);
      step = -1;
      if (!on) { atStep(steps.length - 1); return; } // the first screen is out of sight, at its last step
      goTo(spotOf(i)); atStep(i);
      $("#open").focus({ preventScroll: true });
    };
    return button;
  }));
  pressed();
}

// ---------------------------------------------------------------- Opening a match: its glass grows over the page, and the match's own page follows
const sheet = $("#sheet");
let leaving = null;
const full = () => { const g = narrow() ? 8 : 20; return { left: g, top: g, width: innerWidth - g * 2, height: innerHeight - g * 2 }; };
const px = (r) => Object.fromEntries(Object.entries(r).map(([k, v]) => [k, `${v}px`]));
function leave(event, origin, m) {
  if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || calm.matches || leaving) return;
  event.preventDefault();
  dye(m);
  const { left, top, width, height } = origin.getBoundingClientRect();
  sheet.hidden = false; Object.assign(sheet.style, px({ left, top, width, height }));
  document.documentElement.classList.add("shut"); lenis?.stop();
  leaving = Motion.animate(sheet, px(full()), { type: "spring", stiffness: 260, damping: 27 });
  setTimeout(() => { location.href = matchAddress(m.id); }, 380);
}
$("#open").addEventListener("click", (event) => leave(event, slab, shown));
// A browser can keep this page as it was left, with the glass still grown.
addEventListener("pageshow", ({ persisted }) => {
  if (!persisted) return;
  leaving?.stop(); leaving = null; sheet.hidden = true; document.documentElement.classList.remove("shut"); lenis?.start();
});

// The page is drawn by this script, so the browser cannot find the old place by itself.
history.scrollRestoration = "manual";
document.addEventListener("click", (event) => {
  if (event.target.closest("a[href]")) history.replaceState({ y: scrollY }, "");
}, true);

document.querySelectorAll('a[href^="#"]:not(.skip)').forEach((a) => a.addEventListener("click", (event) => {
  event.preventDefault(); const node = $(a.getAttribute("href"));
  goTo(node.getBoundingClientRect().top + scrollY + (parseFloat(getComputedStyle(node).paddingTop) - 110));
  node.tabIndex = -1; node.focus({ preventScroll: true });
}));

function setUpTouch() {
  if (!calm.matches) document.querySelectorAll(".press").forEach((node) => {
    const main = node.classList.contains("main"), gel = { type: "spring", stiffness: 520, damping: 14 };
    node.addEventListener("pointerdown", () => Motion.animate(node, { scale: 0.93 }, { type: "spring", stiffness: 700, damping: 30 }));
    node.addEventListener("pointerup", () => Motion.animate(node, { scale: 1 }, gel));
    for (const type of ["pointerleave", "pointercancel"]) node.addEventListener(type, () => Motion.animate(node, { scale: 1, x: 0, y: 0 }, gel));
    // The solid buttons lean after the pointer, and their light follows it.
    if (main && matchMedia("(pointer: fine)").matches) node.addEventListener("pointermove", (e) => {
      const x = e.offsetX / node.offsetWidth, y = e.offsetY / node.offsetHeight;
      node.style.setProperty("--x", `${x * 100}%`); node.style.setProperty("--y", `${y * 100}%`);
      Motion.animate(node, { x: (x - 0.5) * 10, y: (y - 0.5) * 8 }, { type: "spring", stiffness: 300, damping: 22 });
    });
  });
}

// ---------------------------------------------------------------- Clock
function setUpScroll() {
  if (!calm.matches && matchMedia("(pointer: fine)").matches) {
    lenis = new Lenis({ autoRaf: false }); lenis.on("scroll", ScrollTrigger.update);
    const lx = gsap.quickTo(look, "lx", { duration: 0.9 }), ly = gsap.quickTo(look, "ly", { duration: 0.9 });
    addEventListener("pointermove", (e) => { lx((e.clientX / innerWidth - 0.5) * 1.8); ly(-0.55 - (1 - e.clientY / innerHeight) * 0.5); }, { passive: true });
  }
}
const bar = $(".bar");
function scrolled() {
  const end = stage.parentElement.offsetHeight - innerHeight, past = Math.max(0, scrollY - end);
  if (past <= 0 && dyed !== shown && !leaving) dye(shown); // back from the list, which has colours of its own
  look.scroll = past / (glass?.H ?? innerHeight);
  look.dim = Math.min(past / innerHeight, 1) * 0.3;
  // Past the first screen words slide under the bar, and only the browser's own blur can soften those.
  bar.classList.toggle("over", past > 0 || empty); bar.toggleAttribute("data-glass", past <= 0 && !empty);
}
let last = 0, odd = false, drawn = "";
gsap.ticker.lagSmoothing(500, 33);
gsap.ticker.add((time) => {
  lenis?.raf(time * 1000);
  scrolled();
  if (!glass || document.hidden) return;
  const state = [look.mix, look.split, look.dim, look.k, look.textA, look.textB, look.scroll, look.lx.toFixed(3), look.ly.toFixed(3)].join() + JSON.stringify(glass.colours) + glass.shapes().join();
  const busy = state !== drawn; drawn = state;
  odd = !odd;
  if (!busy && (calm.matches || odd)) { last = 0; return; } // at rest the cloth needs only half the frames
  if (busy && last) glass.pace((time - last) * 1000); // before drawing, because a new size empties the picture
  glass.draw(time);
  last = busy ? time : 0;
});
const phone = matchMedia("(pointer: coarse)");
// What the reader has in view below the first screen, to find it again when the phone is turned
let mark = null, resting = 0;
addEventListener("scroll", () => {
  clearTimeout(resting);
  resting = setTimeout(() => {
    const node = [...document.querySelectorAll("#page h2, .row, .all, .table, #crests button")].find((n) => n.getBoundingClientRect().top >= 90);
    mark = node && { node, top: node.getBoundingClientRect().top };
  }, 120);
}, { passive: true });
let drawnFor = [innerWidth, innerHeight];
addEventListener("resize", () => {
  const [width, height] = drawnFor;
  if (width === innerWidth && height === innerHeight) return;
  glass?.size(); drawn = ""; // a new size empties the picture
  if (!shown || (width === innerWidth && phone.matches && narrow() && Math.abs(height - innerHeight) < 120)) return; // a phone's address bar coming and going
  drawnFor = [innerWidth, innerHeight];
  const first = scrollY <= (steps.length - 1) * height + 1; // still on the first screen: stay at its match
  turning = true; // the page's new length must not pass for scrolling
  redraw(); lenis?.resize();
  if (first) goTo(spotOf(step), true); else if (mark) goTo(scrollY + mark.node.getBoundingClientRect().top - Math.min(mark.top, innerHeight / 2), true);
  ScrollTrigger.refresh();
  turning = false;
});

// ---------------------------------------------------------------- Start
async function start() {
  const [data, tables] = await Promise.all([loadData("home"), loadData("tables").catch(() => null)]);
  if (!data) throw new Error("home.json is missing");
  leagues = data.leagues; coming = comingMatches(leagues); empty = !coming.length;
  // Each name brings its own letters: the canvas cannot wait for a font by itself.
  const names = coming.flatMap((m) => [m.home, m.away]).join(" ");
  await Promise.race([Promise.all(["expanded", "condensed", ""].map((s) => document.fonts.load(`${s} 600 100px "Mona Sans"`, names))).catch(() => {}),
    new Promise((resolve) => { setTimeout(resolve, 2500); })]);
  $("#status").hidden = !empty; $("#page").hidden = false;
  fillTables(tables?.leagues ?? []);
  if (empty) {
    $("#status").replaceChildren(el("h1", null, "No matches in the next two weeks"), el("p", null, "New ones appear here as soon as they are close."));
    ["#top", "#matches", "#team"].forEach((part) => { $(part).hidden = true; });
    $(".bar nav").hidden = true;
    return;
  }
  fillList(); fillCrests(); setUpTouch(); setUpScroll(); buildSteps();
  if (history.state?.y && performance.getEntriesByType("navigation")[0]?.type === "back_forward") { scrollTo({ top: history.state.y, behavior: "instant" }); ScrollTrigger.update(); }
  const end = stage.parentElement.offsetHeight - innerHeight;
  atStep(Math.round(Math.min(scrollY / Math.max(end, 1), 1) * (steps.length - 1)), scrollY ? { still: true } : undefined);
  document.fonts.ready.then(() => moveDrop(step, true));
}

start().catch((error) => {
  console.error(error);
  document.documentElement.classList.add("nogl"); $("#gl").hidden = true;
  $("#app").replaceChildren(renderProblem("The forecasts could not be loaded. Check your connection and try again."));
}).finally(() => { document.documentElement.dataset.ready = ""; });
