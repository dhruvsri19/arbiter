// The starting page: liquid glass over two clubs' flags. It goes through the
// favourites' next match and the closest one of each competition, and leads to
// the matches, the tables and the choice of a team. opening.js decides what to
// show, glass.js draws the glass. GSAP, Motion and Lenis (see lib/) move things.
import { crest, el, loadData, matchAddress, renderProblem, spoken, teamAddress } from "./dom.js";
import { leagueToOpen, savedTeams, saveTeams } from "./favourites.js";
import { enDash } from "./format.js";
import { comingMatches, openingSteps } from "./opening.js";
import { OneStep } from "./onestep.js";
import { $, calm, clock, firstDrop, glass, goTo, keepPlace, lettersFor, lenis, look, moveOn, nameWords, narrow, onLost, onlyBar, poster, resized, setSlab, setSlim, setUpScroll, setUpTouch, splitOf } from "./scene.js";

const { gsap, ScrollTrigger, Motion } = window;
gsap.registerPlugin(ScrollTrigger);
const spring = { type: "spring", stiffness: 420, damping: 32 };
const LISTED = 10; // matches in the list; all of them are one tap away
const LEADERS = 4; // teams of each table
const SHORT = { "Premier League": "Premier", "Champions League": "Champions" }; // for a phone's narrow buttons

// Filled in once the data is here (see start)
let leagues = [], coming = [], empty = false;

// ---------------------------------------------------------------- Picture
onLost(() => { if (shown) redraw(); });
const stage = $(".stage"), slab = $(".slab"), pieces = [...document.querySelectorAll(".piece")];
/** The names' picture and the glass's place for a match, made once for each size of the window. */
const posters = new Map();
function posterOf(m) {
  if (!glass) return poster(m);
  if (!posters.has(m)) { const { canvas, ...place } = poster(m); glass.keep(m.id, canvas); posters.set(m, place); }
  return posters.get(m);
}
/** Makes the other steps' pictures while nothing moves, so that no scrolling has to wait for one. */
let waiting = 0;
function prepare() {
  clearTimeout(waiting);
  const next = steps.find(({ match }) => !posters.has(match));
  if (glass && next) waiting = setTimeout(() => { if (!run?.isActive() && performance.now() - moved > 200) posterOf(next.match); prepare(); }, 150);
}
let moved = 0;
addEventListener("scroll", () => { moved = performance.now(); }, { passive: true });

function setQuestion(m) {
  const question = $("#question");
  question.replaceChildren(...el("p", null, m.question ?? `Who will win, ${m.home} or ${m.away}?`).childNodes);
  $("#when").textContent = m.when;
}
/** Room for the longest question of all steps: the glass stands at the same height for each. */
function measure() {
  const ask = $(".ask"); ask.style.minHeight = "";
  const heights = steps.map(({ match }) => { setQuestion(match); return ask.offsetHeight; });
  ask.style.minHeight = `${Math.max(...heights)}px`;
  if (shown) setQuestion(shown);
}

function setWords(m) {
  $("#names").replaceChildren(...nameWords(m.home, m.away));
  [m.home, null, m.away].forEach((name, i) => {
    $(".in", pieces[i]).replaceChildren(...[name ? crest(name) : null, el("b"), el("span", "to", name ? spoken(`for ${name} `) : null, name ? "to win" : "to draw")].filter(Boolean));
  });
  setQuestion(m);
  const open = $("#open");
  open.replaceChildren("Dive into the match", spoken(`: ${m.home} v ${m.away}`));
  open.href = matchAddress(m.id);
}

let shown = null, run = null, dyed = null; // dyed: the match whose colours the flags have
function show(m, { still = calm.matches } = {}) {
  if (m === shown) return;
  const before = shown; shown = dyed = m;
  run?.progress(1).kill(); gsap.killTweensOf(look, "seam,lean");
  document.documentElement.style.setProperty("--h", m.flags[0]);
  document.documentElement.style.setProperty("--a", m.flags[1]);
  const place = () => { setWords(m); setSlim(pieces, m.percents); const p = posterOf(m); setSlab(p); if (glass) { if (before && !still) gsap.to(look, { seam: p.seam, lean: p.lean, duration: 0.6 }); else Object.assign(look, { seam: p.seam, lean: p.lean }); } return p; };
  const insides = pieces.map((p) => $(".in", p));
  const count = (i, v) => { $("b", pieces[i]).textContent = `${Math.round(v)}%`; };
  const from = before?.percents ?? [34, 32, 34];
  if (glass) {
    const c = glass.colours; [c.h0, c.a0] = before ? [c.h1, c.a1] : m.flags; [c.h1, c.a1] = m.flags;
    if (before) glass.show(0, before.id);
  }
  if (still) {
    const p = place(); glass?.show(1, m.id);
    Object.assign(look, { mix: 1, split: splitOf(m.percents), k: 0, textA: 2, textB: 0 });
    pieces.forEach((piece, i) => { piece.style.flexGrow = m.percents[i]; count(i, m.percents[i]); });
    gsap.set(insides, { opacity: 1 }); gsap.set([slab, ".ask"], { clearProps: "opacity,transform" });
    return;
  }
  const tl = run = gsap.timeline();
  if (!before) { // the first drop
    const p = place(); glass?.show(1, m.id);
    pieces.forEach((piece, i) => { piece.style.flexGrow = m.percents[i]; count(i, m.percents[i]); });
    Object.assign(look, { mix: 1, split: splitOf(m.percents) });
    firstDrop(tl, slab, insides);
    return;
  }
  // The glass runs together, takes its new shares, and parts again.
  look.textA = 0; look.textB = -1; look.mix = 0; look.k = Math.max(look.k, 0);
  const tally = { h: from[0], d: from[1], a: from[2] };
  tl.to([insides, ".ask"], { opacity: 0, duration: 0.18 }, 0)
    .to(slab, { gap: -4, duration: 0.34, ease: "power3.in" }, 0)
    .to(look, { k: 46, duration: 0.3, ease: "power2.out" }, 0)
    .to(slab, { scaleY: 0.8, scaleX: 0.985, duration: 0.34, ease: "power2.in" }, 0)
    .add(() => { const p = place(); glass?.show(1, m.id); }, 0.3)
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
let steps = [], trigger = null, step = -1, turning = false;
let below = false; // a finger is scrolling the page itself, below the first screen
let held = false; // a league was chosen: the first screen waits at its match, not at the last one
const pick = $("#pick"), drop = $("i", pick);
function moveDrop(at, still) {
  const buttons = pick.querySelectorAll("button"), button = buttons[at];
  buttons.forEach((b, i) => b.setAttribute("aria-pressed", String(i === at)));
  if (!button) return;
  const to = { x: button.offsetLeft, width: button.offsetWidth };
  if (still || calm.matches) { drop.style.transform = `translateX(${to.x}px)`; drop.style.width = `${to.width}px`; } else Motion.animate(drop, to, spring);
}
const travel = () => stage.parentElement.offsetHeight - innerHeight; // how far one scrolls through the first screen
const stepAt = (part) => Math.min(Math.floor(part * steps.length), steps.length - 1); // part of that way, 0 to 1
// Where the page stands at a step: in the middle of its stretch, but at the very end for the last one, so that the next scroll moves on at once.
const spotOf = (i) => (steps.length < 2 || !i ? 0 : i === steps.length - 1 ? travel() : (travel() * (i + 0.4)) / steps.length);
const zoomed = () => (window.visualViewport?.scale ?? 1) > 1.01;
/** Before the last step a finger must not move the page itself, or a hard swipe would run past a match. */
const holdPage = () => {
  const { style } = document.documentElement, action = step < steps.length - 1 && !zoomed() && scrollY <= travel() + 1 ? "pan-x pinch-zoom" : "";
  if (style.touchAction !== action) style.touchAction = action;
};
window.visualViewport?.addEventListener("resize", holdPage);
function atStep(i, options) {
  if (i === step && !options?.again) return;
  step = i; holdPage(); moveDrop(i, options?.still); show(steps[i].match, options);
}
/** The stage stands still while the page moves under it, so the page may jump: only the match changes, in its own time. */
function stepTo(i) { goTo(spotOf(i), true); atStep(i); }

/** However hard one scrolls or swipes, it goes one match on. Below the first screen the page scrolls as ever. */
function setUpSteps() {
  const scroll = new OneStep(), root = document.documentElement;
  const busy = () => leaving || steps.length < 2;
  const inside = () => scrollY <= travel() + 1;
  /** Whether a move that way leads out of the steps: up from the first or down from the last. */
  const out = (way) => (way > 0 ? step === steps.length - 1 : step === 0);
  const stop = (event) => { if (event.cancelable) event.preventDefault(); event.stopImmediatePropagation(); };
  const toEnd = () => { if (scrollY < travel()) goTo(travel(), true); };

  addEventListener("wheel", (event) => {
    if (busy() || zoomed() || event.ctrlKey || Math.abs(event.deltaX) > Math.abs(event.deltaY) || !event.deltaY) return;
    const delta = event.deltaY * [1, 33, innerHeight][event.deltaMode], way = scroll.wheel(delta, event.timeStamp);
    if (scroll.free) return;
    if (!inside() && !scroll.used) { // from below, the scroll ends at the last match
      if (delta > 0 || (lenis?.targetScroll ?? scrollY) + delta > travel()) return;
      stop(event); goTo(travel()); scroll.took(event.timeStamp);
      return;
    }
    if (way > 0 && out(way)) { scroll.free = true; toEnd(); return; }
    stop(event);
    if (!way) return;
    if (!out(way)) stepTo(step + way); else if (scrollY > 0) goTo(0, true);
    scroll.took(event.timeStamp);
  }, { capture: true, passive: false });

  addEventListener("keydown", (event) => {
    const down = ["ArrowDown", "PageDown", " "].includes(event.key), up = ["ArrowUp", "PageUp"].includes(event.key);
    if (!down && !up || busy() || event.ctrlKey || event.metaKey || event.altKey || event.defaultPrevented) return;
    if (event.target.closest?.("input, select, textarea, [contenteditable]") || event.key === " " && event.target.closest?.("a, button, summary")) return;
    const way = up || event.shiftKey ? -1 : 1;
    if (!inside()) {
      if (way < 0 && scrollY - (event.key === "ArrowUp" ? 40 : innerHeight * 0.9) < travel()) { stop(event); goTo(travel()); }
      return;
    }
    if (out(way)) { if (way > 0) toEnd(); return; }
    stop(event);
    if (!event.repeat) stepTo(step + way);
  }, { capture: true });

  // A finger: the first screen takes the swipe itself, the rest of the page scrolls natively.
  let from = null, ours = false, down = false, resting = 0;
  // A new match replaces the words under the finger. Their events then no longer reach the window, so the touched node is listened to as well.
  const lifted = ({ touches }) => { down = touches.length > 0; };
  addEventListener("touchstart", ({ touches, target }) => {
    target.addEventListener("touchmove", drag, { passive: false });
    for (const type of ["touchend", "touchcancel"]) target.addEventListener(type, lifted, { passive: true });
    from = touches.length === 1 && !zoomed() ? touches[0] : null; ours = below = false; down = true;
  }, { passive: true });
  let seen = null;
  function drag(event) {
    if (event === seen) return;
    seen = event;
    if (event.touches.length > 1 || zoomed()) { from = null; return; }
    if (!inside()) below = true;
    if (ours) stop(event);
    if (!from || busy()) return;
    const dx = event.touches[0].clientX - from.clientX, dy = event.touches[0].clientY - from.clientY, way = dy < 0 ? 1 : -1;
    const across = Math.abs(dx) > Math.abs(dy), last = out(1);
    if (!ours) {
      if (below || last && (across || way > 0 || !event.cancelable)) { below = true; from = null; if (way > 0 && !across) toEnd(); return; } // the page's own scrolling
      if (!last && Math.abs(dy) < 10) return; // a tap by a finger that shakes, or not yet clear
      ours = true; stop(event);
    }
    if (Math.abs(dy) >= 24 && Math.abs(dy) > Math.abs(dx) * 0.7) { from = null; if (!out(way)) stepTo(step + way); }
  }
  addEventListener("touchmove", drag, { capture: true, passive: false });
  for (const type of ["touchend", "touchcancel"]) addEventListener(type, lifted, { passive: true });
  addEventListener("click", () => { below = false; }, { capture: true });
  addEventListener("scroll", () => { // a swipe up from the list stops at the last match
    if (!below) return;
    clearTimeout(resting); resting = setTimeout(() => { if (!down) below = false; }, 200);
    if (busy() || scrollY >= travel()) return;
    if (!down) { root.style.overflow = "hidden"; requestAnimationFrame(() => requestAnimationFrame(() => { root.style.overflow = ""; })); } // ends its momentum
    scrollTo({ top: travel(), behavior: "instant" });
  }, { passive: true });
}
function buildSteps() {
  steps = openingSteps(coming, leagues, savedTeams() ?? []);
  const many = steps.length > 3;
  document.documentElement.style.setProperty("--steps", steps.length > 1 ? steps.length : 0);
  document.documentElement.classList.toggle("many", many);
  pick.replaceChildren(drop, ...steps.map(({ name, match, own }, i) => {
    const short = innerWidth < 760 && !own && (many || name === "Champions League") ? SHORT[name] ?? name : name;
    const button = el("button", null, crest(match.home), crest(match.away), el("span", "league", short));
    if (own) button.className = "own";
    button.type = "button"; button.setAttribute("aria-label", own ? name : `${name}, all matches`);
    button.onclick = () => (own ? stepTo(i) : showLeague(i));
    return button;
  }));
  measure(); posters.clear(); prepare();
  trigger?.kill(); holdPage();
  trigger = ScrollTrigger.create({ trigger: "#top", start: "top top", end: "bottom bottom",
    onUpdate: (self) => {
      if (below) return; // the swipe is about to be stopped at the first screen
      if (self.progress < 1) held = false;
      if (!leaving && !turning && !held) atStep(stepAt(self.progress));
    } });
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
// The list shows one league, chosen in its heading or with the glass buttons of the first screen.
const picker = $("#league"), menu = $("#leagues");
let listed = null, whole = false; // the league's code, and whether all its matches are shown
const matchesIn = (code) => coming.filter(({ league }) => league.code === code);
function fillList(code = listed, all = false) {
  const matches = matchesIn(code), { name } = matches[0].league;
  listed = code; whole = all || matches.length <= LISTED; hovered = null;
  Motion.animate(lens, { opacity: 0 }, { duration: 0 });
  list.replaceChildren(lens, ...matches.slice(0, whole ? matches.length : LISTED).map((m) => {
    const row = el("a", "row", crest(m.home), crest(m.away), el("b", null, `${m.home} v ${m.away}`), el("span", "at", m.when));
    row.href = matchAddress(m.id);
    row.addEventListener("pointerenter", () => under(row, m)); row.addEventListener("focus", () => under(row, m));
    row.addEventListener("click", (event) => leave(event, row, m));
    return row;
  }));
  $("#leading").textContent = name === "La Liga" ? "Coming up in" : "Coming up in the";
  picker.textContent = name;
  menu.querySelectorAll("button").forEach((b) => b.setAttribute("aria-checked", String(b.dataset.code === code)));
  $("#more").hidden = whole; $("#more").textContent = `Show all ${matches.length} matches`;
  $("#all").href = `matches.html#${code}`;
  ScrollTrigger.refresh();
}
function openMenu(open, focus = true) {
  menu.hidden = !open; picker.setAttribute("aria-expanded", String(open));
  if (open) {
    $("[aria-checked=true]", menu).focus({ preventScroll: true });
    const hidden = menu.getBoundingClientRect().bottom + 12 - innerHeight; if (hidden > 0) goTo(scrollY + hidden);
  } else if (focus) picker.focus({ preventScroll: true });
}
function fillMenu() {
  const inTurn = leagues.filter(({ code }) => matchesIn(code).length);
  menu.append(...inTurn.map(({ code, name }) => {
    const count = matchesIn(code).length, item = el("button", null, el("b", null, name), el("span", null, count === 1 ? "1 match" : `${count} matches`));
    item.type = "button"; item.tabIndex = -1; item.dataset.code = code; item.setAttribute("role", "menuitemradio");
    item.onclick = () => { fillList(code); dye(matchesIn(code)[0]); openMenu(false); };
    return item;
  }));
  picker.onclick = () => openMenu(menu.hidden);
  picker.addEventListener("keydown", (event) => { if (event.key === "ArrowDown" && menu.hidden) { event.preventDefault(); openMenu(true); } });
  menu.addEventListener("keydown", (event) => {
    const items = [...menu.children], at = items.indexOf(document.activeElement);
    const to = { ArrowDown: at + 1, ArrowUp: at - 1 + items.length, Home: 0, End: items.length - 1 }[event.key];
    if (event.key === "Escape") openMenu(false); else if (event.key === "Tab") openMenu(false, false); else if (to === undefined) return;
    if (event.key !== "Tab") event.preventDefault();
    if (to !== undefined) items[to % items.length].focus({ preventScroll: true });
  });
  addEventListener("pointerdown", (event) => { if (!menu.hidden && !event.target.closest(".choose")) openMenu(false, false); });
  $("#more").onclick = () => { const next = list.querySelectorAll(".row").length; fillList(listed, true); list.querySelectorAll(".row")[next].focus({ preventScroll: true }); };
}
/** A league's glass button: down to all its matches. The first screen stays at that league's match. */
function showLeague(i) {
  held = true; atStep(i); fillList(steps[i].match.league.code, true);
  goTo(travel(), true); goTo(partTop($("#matches")));
  picker.focus({ preventScroll: true });
}
list.addEventListener("pointerleave", () => { hovered = null; Motion.animate(lens, { opacity: 0 }, { duration: calm.matches ? 0 : 0.2 }); });

// ---------------------------------------------------------------- Tables and teams
function fillTables(tables) {
  $("#tables").append(...tables.filter(({ rows }) => rows?.length).map(({ code, name, rows }) => {
    const full = el("a", "full", spoken(`${name}: `), "Full table");
    full.href = `table.html#${code}`;
    const node = el("div", "table", el("h2", null, name), el("ol", null, ...rows.slice(0, LEADERS).map(({ team, points, page }) => {
      const row = el(page ? "a" : "div", "place", crest(team), el("b", null, team), el("span", null, points === 1 ? "1 pt" : `${points} pts`));
      if (page) row.href = teamAddress(page, code);
      return el("li", null, row);
    })), full);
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
      const { match } = steps[on ? i : steps.length - 1];
      if (match === shown) { shown = null; show(match, { still: true }); } // the row of buttons has a new height, so the glass has a new place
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
  if (event.target.closest("a[href]")) history.replaceState({ y: scrollY, listed, whole, step }, "");
}, true);

const partTop = (node) => node.getBoundingClientRect().top + scrollY + (parseFloat(getComputedStyle(node).paddingTop) - 110);
document.querySelectorAll('a[href^="#"]:not(.skip)').forEach((a) => a.addEventListener("click", (event) => {
  event.preventDefault(); const node = $(a.getAttribute("href"));
  goTo(partTop(node));
  node.tabIndex = -1; node.focus({ preventScroll: true });
}));

// ---------------------------------------------------------------- Clock
function scrolled() {
  const end = travel(), past = Math.max(0, scrollY - end);
  if (past <= 0 && dyed !== shown && !leaving) dye(shown); // back from the list, which has colours of its own
  moveOn(past, past > 0 || empty); holdPage();
}
clock(scrolled);
const backToPlace = keepPlace("#page h2, .row, .ways, .table, #crests button");
let drawnFor = [innerWidth, innerHeight];
addEventListener("resize", () => {
  const [width, height] = drawnFor;
  if (width === innerWidth && height === innerHeight) return;
  resized();
  if (!shown || onlyBar(drawnFor)) return;
  drawnFor = [innerWidth, innerHeight];
  const first = scrollY <= (steps.length > 1 ? steps.length * 0.75 * height : 0) + 1; // still on the first screen: stay at its match
  turning = true; // the page's new length must not pass for scrolling
  redraw();
  if (first) goTo(spotOf(step), true); else backToPlace();
  ScrollTrigger.refresh();
  turning = false;
});

// ---------------------------------------------------------------- Start
async function start() {
  const [data, tables] = await Promise.all([loadData("home"), loadData("tables").catch(() => null)]);
  if (!data) throw new Error("home.json is missing");
  leagues = data.leagues; coming = comingMatches(leagues); empty = !coming.length;
  await lettersFor(coming.flatMap((m) => [m.home, m.away]).join(" "));
  $("#status").hidden = !empty; $("#page").hidden = false;
  fillTables(tables?.leagues ?? []);
  if (empty) {
    $("#status").replaceChildren(el("h1", null, "No matches in the next two weeks"), el("p", null, "New ones appear here as soon as they are close."));
    ["#top", "#matches", "#team"].forEach((part) => { $(part).hidden = true; });
    $(".bar nav").hidden = true;
    return;
  }
  fillMenu();
  const back = performance.getEntriesByType("navigation")[0]?.type === "back_forward" && history.state?.y ? history.state : null;
  if (back && matchesIn(back.listed).length) fillList(back.listed, back.whole); else fillList(leagueToOpen(leagues.filter(({ code }) => matchesIn(code).length), savedTeams() ?? []).code);
  fillCrests(); setUpTouch(); setUpScroll()?.on("scroll", ScrollTrigger.update); setUpSteps(); buildSteps();
  if (back) { scrollTo({ top: back.y, behavior: "instant" }); ScrollTrigger.update(); }
  else if (/^#(matches|tables|team)$/.test(location.hash)) { // from another page's bar
    goTo(partTop($(location.hash)), true); ScrollTrigger.update();
    history.replaceState(null, "", location.pathname); // used up: a reload later on starts at the top
  }
  held = Boolean(back && steps[back.step] && scrollY >= travel());
  atStep(held ? back.step : stepAt(Math.min(scrollY / Math.max(travel(), 1), 1)), scrollY ? { still: true } : undefined);
  document.fonts.ready.then(() => moveDrop(step, true));
}

start().catch((error) => {
  console.error(error);
  document.documentElement.classList.add("nogl"); $("#gl").hidden = true;
  $("#app").replaceChildren(renderProblem("The forecasts could not be loaded. Check your connection and try again."));
}).finally(() => { document.documentElement.dataset.ready = ""; });
