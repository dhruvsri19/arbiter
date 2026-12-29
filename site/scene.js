// The picture behind every page: two clubs' flags, their names printed on them,
// and the glass that bends them (glass.js). The starting page moves it by itself
// (start.js); the other pages build their first screen with renderStage and hand
// it to openScene.
import { crest, el, glassy, spoken } from "./dom.js";
import { Glass } from "./glass.js";

const { gsap, Motion, Lenis } = window;
export const $ = (selector, from = document) => from.querySelector(selector);
export const calm = matchMedia("(prefers-reduced-motion: reduce)");
const phone = matchMedia("(pointer: coarse)");
const NEUTRAL = ["#30333b", "#3d414b"]; // cloth that belongs to no club

export let glass = null;
let lost = () => {};
function plain() { glass = null; document.documentElement.classList.add("nogl"); }
try { glass = new Glass($("#gl"), calm); } catch (error) { console.warn("Plain glass:", error.message); plain(); }
$("#gl").addEventListener("webglcontextlost", () => { plain(); lost(); });
/** What to do when the picture is lost and plain glass takes over. */
export const onLost = (redraw) => { lost = redraw; };
export const look = glass?.look ?? { split: 0.5 };
/** The pieces lie on top of each other, as in base.css. */
export const narrow = () => innerWidth < 760 && (innerHeight >= 540 || innerWidth < 480);

/** Where the draw's piece of glass has its middle: there the seam between the flags climbs. */
export const splitOf = ([h, d]) => (h + d / 2) / 100;
export const setSlim = (pieces, percents) => pieces.forEach((p, i) => p.classList.toggle("slim", !narrow() && ((innerWidth - 100) * percents[i]) / 100 < 235));

/** The names as words, for screen readers and for a browser without WebGL. */
export const nameWords = (home, away) => (away ? [home, " v ", away] : [home]).map((text, i) => {
  const part = el("span", i === 1 ? "visually-hidden" : null); part.textContent = text; return part;
});

/** Each name brings its own letters: the canvas cannot wait for a font by itself. */
export const lettersFor = (names) => Promise.race([
  Promise.all(["expanded", "condensed", ""].map((s) => document.fonts.load(`${s} 600 100px "Mona Sans"`, names))).catch(() => {}),
  new Promise((resolve) => { setTimeout(resolve, 2500); })]);

/** Places the glass between the two names, and prints the names to meet it. A club alone has its name above the glass. */
export function poster(m) {
  const stage = $(".stage"), slab = $(".slab", stage), under = $(".foot", stage);
  const W = innerWidth, H = glass?.H ?? innerHeight, S = stage.clientHeight, pad = parseFloat(getComputedStyle(slab).left);
  const footTop = S - under.offsetHeight - parseFloat(getComputedStyle(under).bottom);
  const top = 86, room = footTop - top - 12, small = narrow();
  const canvas = document.createElement("canvas"), scale = Math.min(glass?.scale ?? 1, 2, 4096 / Math.max(W, H));
  canvas.width = W * scale; canvas.height = H * scale;
  const ink = canvas.getContext("2d", { willReadFrequently: true }); // it goes straight on to the graphics card as a texture
  ink.scale(scale, scale); ink.fillStyle = "#fff";
  const stack = slab.children.length * ((parseFloat(getComputedStyle(slab.firstElementChild).minHeight) || 0) + 8) - 8; // the least that pieces on top of each other need
  const slabH = small ? Math.min(Math.max(room * 0.46, Math.min(Math.max(stack, 176), room)), 320) : Math.min(Math.max(room * 0.3, Math.min(140, room * 0.62)), 184);
  const each = Math.max((room - slabH) / (m.away ? 2 : 1), 0), dip = !glass ? -8 : small ? Math.min(9, slabH * 0.03) : slabH * 0.2; // how far the names reach behind the glass
  // Long names stand condensed and short ones expanded, so each fills the line.
  const fit = (name, tail) => {
    let best = null;
    for (const [stretch, percent] of [["expanded", 125], ["semi-expanded", 112], ["normal", 100], ["semi-condensed", 87], ["condensed", 75]]) {
      ink.font = `600 100px "Mona Sans", "Helvetica Neue", Arial, sans-serif`;
      if ("fontStretch" in ink) ink.fontStretch = stretch;
      if ("letterSpacing" in ink) ink.letterSpacing = "-4px";
      const wide = ink.measureText(name).width, size = Math.min(((W - pad * 2) / wide) * 100, Math.max(each + dip, 1) / tail);
      const fills = (size * wide) / 100;
      if (!best || fills > best.fills + 6 || size > best.size * 1.04 && fills > best.fills - 6) best = { size, stretch, fills, percent };
    }
    ink.font = `600 ${best.size}px "Mona Sans", "Helvetica Neue", Arial, sans-serif`;
    if ("fontStretch" in ink) ink.fontStretch = best.stretch;
    if ("letterSpacing" in ink) ink.letterSpacing = `${-0.04 * best.size}px`;
    return best;
  };
  if (each < 14) ink.globalAlpha = 0; // no room for names: only the crests say who plays
  const [first, , second] = $("#names").children;
  const asWords = (node, side, y, { size, percent }) => { // without WebGL: the same names as plain words
    if (!glass) Object.assign(node.style, { opacity: each < 14 ? 0 : 1, [side]: `${pad}px`, top: `${y}px`, fontSize: `${size}px`, fontStretch: `${percent}%` });
  };
  const below = /[gjpqyQ,\u0323-\u0328]/; // also the tail of a ç or ş
  const hang = below.test(m.home.normalize("NFD")) ? 0.2 : 0; // letters that hang below the line must not run behind the numbers
  const home = fit(m.home, 0.78 + hang), line = -hang * home.size + dip;
  const spare = m.away ? 0 : Math.max(each + dip - home.size * (0.78 + hang), 0); // a short name alone: name and glass move to the middle
  const slabTop = top + each - spare / 2;
  ink.textAlign = "left"; ink.fillText(m.home, pad - home.size * 0.05, slabTop + line);
  asWords(first, "left", slabTop + line, home);
  if (m.away) {
    const away = fit(m.away, below.test(m.away.normalize("NFD")) ? 0.95 : 0.78), foot = slabTop + slabH - dip + away.size * 0.735;
    ink.textAlign = "right"; ink.fillText(m.away, W - pad - away.size * 0.01, foot);
    asWords(second, "right", foot, away);
  }
  // The seam runs behind the glass: across a computer's, or through the draw on a phone.
  const middle = small && m.percents ? splitOf(m.percents) : 0.5;
  return { canvas, slabTop, slabH, seam: (slabTop + slabH * Math.min(Math.max(middle, 0.3), 0.7)) / H, lean: small ? 0.004 : (slabH * 0.4) / H };
}

export function setSlab({ slabTop, slabH }) {
  const { style } = $(".stage");
  style.setProperty("--slab-top", `${slabTop}px`); style.setProperty("--slab-h", `${slabH}px`);
}

/** The first drop: the glass falls in, spreads and parts into its pieces while the names rise. */
export function firstDrop(tl, slab, insides) {
  Object.assign(look, { textA: 2, textB: 0, k: 60 });
  return tl.from(look, { textB: -1, duration: 1.2, ease: "expo.out" }, 0)
    .fromTo(slab, { scaleX: 0.1, scaleY: 0.5, gap: 0 }, { scaleX: 1, scaleY: 1, duration: 1.15, ease: "elastic.out(1,.62)" }, 0.25)
    .to(slab, { gap: narrow() ? 8 : 10, duration: 0.6, ease: "back.out(2)" }, 0.85)
    .to(look, { k: 0, duration: 0.75, ease: "power2.in" }, 0.75)
    .fromTo(insides, { opacity: 0 }, { opacity: 1, duration: 0.4, stagger: 0.07 }, 0.8)
    .set(slab, { clearProps: "transform" });
}

const touched = new WeakSet();
/** Buttons give way under the finger; the white ones also lean after the pointer, and their light follows it. */
export function setUpTouch() {
  if (calm.matches) return;
  document.querySelectorAll(".press").forEach((node) => {
    if (touched.has(node)) return;
    touched.add(node);
    const gel = { type: "spring", stiffness: 520, damping: 14 };
    node.addEventListener("pointerdown", () => Motion.animate(node, { scale: 0.93 }, { type: "spring", stiffness: 700, damping: 30 }));
    node.addEventListener("pointerup", () => Motion.animate(node, { scale: 1 }, gel));
    for (const type of ["pointerleave", "pointercancel"]) node.addEventListener(type, () => Motion.animate(node, { scale: 1, x: 0, y: 0 }, gel));
    if (node.classList.contains("main") && matchMedia("(pointer: fine)").matches) node.addEventListener("pointermove", (e) => {
      const x = e.offsetX / node.offsetWidth, y = e.offsetY / node.offsetHeight;
      node.style.setProperty("--x", `${x * 100}%`); node.style.setProperty("--y", `${y * 100}%`);
      Motion.animate(node, { x: (x - 0.5) * 10, y: (y - 0.5) * 8 }, { type: "spring", stiffness: 300, damping: 22 });
    });
  });
}

/** With a mouse the page glides, and the light follows the pointer. Returns the gliding, or null. */
export let lenis = null;
export function setUpScroll() {
  if (calm.matches || !matchMedia("(pointer: fine)").matches) return null;
  lenis = new Lenis({ autoRaf: false, lerp: 0.14 });
  const lx = gsap.quickTo(look, "lx", { duration: 0.9 }), ly = gsap.quickTo(look, "ly", { duration: 0.9 });
  addEventListener("pointermove", (e) => { lx((e.clientX / innerWidth - 0.5) * 1.8); ly(-0.55 - (1 - e.clientY / innerHeight) * 0.5); }, { passive: true });
  return lenis;
}
/** Every jump goes through here: a page that is still gliding would undo a plain scrollTo. */
export function goTo(y, now = false) {
  if (!lenis) {
    scrollTo({ top: y, behavior: now || calm.matches ? "instant" : "smooth" });
    return;
  }
  lenis.resize(); // the page may have grown a moment ago
  lenis.scrollTo(y, { immediate: now, duration: 1.1 });
}

const bar = $(".bar");
/** past: how far the page has moved on from its first screen. covered: words already slide under the bar, and only the browser's own blur can soften those. */
export function moveOn(past, covered) {
  look.scroll = past / (glass?.H ?? innerHeight);
  look.dim = Math.min(past / innerHeight, 1) * 0.3;
  bar.classList.toggle("over", covered); bar.toggleAttribute("data-glass", !covered);
}

let drawn = "";
/** Draw again, whether or not something moved: a new size empties the picture. */
export function resized() { glass?.size(); drawn = ""; }
/** Runs `before` and draws, frame after frame. */
export function clock(before) {
  let last = 0, odd = false;
  gsap.ticker.lagSmoothing(500, 33);
  gsap.ticker.add((time) => {
    lenis?.raf(time * 1000);
    before();
    if (!glass || document.hidden) return;
    const shapes = glass.shapes();
    const state = [look.mix, look.split, look.dim, look.k, look.textA, look.textB, look.scroll, look.lx.toFixed(3), look.ly.toFixed(3)].join() + JSON.stringify(glass.colours) + shapes.join();
    const busy = state !== drawn; drawn = state;
    odd = !odd;
    if (!busy && (calm.matches || odd)) { last = 0; return; } // at rest the cloth needs only half the frames
    if (busy && last) glass.pace((time - last) * 1000); // before drawing, because a new size empties the picture
    glass.draw(time, shapes);
    last = busy ? time : 0;
  });
}

/** Whether a new window size is only a phone's address bar coming or going. */
export const onlyBar = ([width, height]) => width === innerWidth && phone.matches && narrow() && Math.abs(height - innerHeight) < 120;

/**
 * Remembers what the reader has in view, among the elements of a selector.
 * Returns a function that brings it back to the same height after the page got a new shape.
 */
export function keepPlace(selector) {
  let mark = null, resting = 0;
  addEventListener("scroll", () => {
    clearTimeout(resting);
    resting = setTimeout(() => {
      const node = [...document.querySelectorAll(selector)].find((n) => n.offsetHeight && n.getBoundingClientRect().top >= 90);
      mark = node && { node, top: node.getBoundingClientRect().top };
    }, 120);
  }, { passive: true });
  return () => {
    if (mark?.node.isConnected && mark.node.offsetHeight) goTo(scrollY + mark.node.getBoundingClientRect().top - Math.min(mark.top, innerHeight / 2), true);
  };
}

// ---------------------------------------------------------------- The pages other than the starting one

/** One piece of the slab. name: the club whose crest it carries. lead and about: what a screen reader says before and after the word. href: where it leads, if anywhere. */
export function piece(side, { name = null, value, word, share, href = null, lead = null, about = null }) {
  const inside = el(href ? "a" : "p", "in", name ? crest(name) : null, el("b", null, value),
    el("span", "to", lead ? spoken(lead) : null, word), about ? spoken(about) : null);
  if (href) inside.href = href;
  const node = glassy(el("div", `piece ${side}`, inside), { group: 1, r: 44 });
  node.style.flexGrow = share;
  node.dataset.share = share;
  return node;
}

/** The first screen of a match or a team: the names, the slab, and below it what `foot` holds. */
export function renderStage(home, away, pieces, ask, acts) {
  const title = el("h1"); title.id = "names"; title.append(...nameWords(home, away));
  const top = el("section", null, el("div", "stage", title, el("div", "slab", ...pieces),
    el("div", "foot", el("div", "ask", ...ask), el("div", "acts", ...acts))));
  top.id = "top";
  return top;
}

let scene = null, size = [0, 0];
function place() {
  const stage = $(".stage");
  if (!stage || !scene?.home) return null;
  const pieces = [...stage.querySelectorAll(".piece")];
  setSlim(pieces, pieces.map((node) => Number(node.dataset.share)));
  const found = poster(scene);
  setSlab(found); Object.assign(look, { seam: found.seam, lean: found.lean });
  return found.canvas;
}
function redraw() {
  const picture = place();
  if (picture) glass?.print(1, picture);
  drawn = "";
}

/**
 * Hangs a page's picture. m: { flags, home, away, percents }; without names the
 * flags hang alone, and without anything the cloth is nobody's. Call it again
 * for new colours.
 */
export async function openScene(m = {}) {
  const [h, a] = m.flags ?? NEUTRAL, opening = !scene?.home && m.home;
  scene = m; size = [innerWidth, innerHeight];
  document.documentElement.style.setProperty("--h", h); document.documentElement.style.setProperty("--a", a);
  if (glass) {
    const c = glass.colours;
    [c.h0, c.a0] = m.home ? [h, a] : [c.h1, c.a1]; [c.h1, c.a1] = [h, a];
    gsap.killTweensOf(look, "mix");
    if (m.home || calm.matches) look.mix = 1; else { look.mix = 0; gsap.to(look, { mix: 1, duration: 0.8, ease: "power2.out" }); }
  }
  Object.assign(look, { split: m.percents ? splitOf(m.percents) : 0.5, textA: 2, textB: 2 });
  if (!m.home) { Object.assign(look, { seam: 0.52, lean: 0.05 }); return; }
  place(); // the words stand where they belong while the letters load
  const slab = $(".slab"), insides = [...slab.querySelectorAll(".in")];
  if (!calm.matches && opening) gsap.set(slab, { opacity: 0 });
  await lettersFor(`${m.home} ${m.away ?? ""}`);
  look.textB = 0; redraw();
  if (calm.matches || !opening) return;
  gsap.set(slab, { clearProps: "opacity" });
  firstDrop(gsap.timeline(), slab, insides);
}

/** Starts the picture of a page: nobody's cloth until openScene is called. */
export function startScene() {
  openScene();
  setUpScroll();
  onLost(redraw);
  clock(() => {
    const top = $("#top"), y = Math.max(scrollY, 0);
    const past = top ? Math.max(0, y - Math.max(top.offsetHeight - innerHeight, 0)) : y;
    // On the first screen only the printed names pass under the bar, until the slab comes.
    moveOn(past, top ? past > $(".slab").offsetTop - 84 : y > 4);
  });
  const backToPlace = keepPlace(".page :is(h2, h3, h4, li, tr, .order, .result, summary)");
  addEventListener("resize", () => {
    if (size[0] === innerWidth && size[1] === innerHeight) return;
    resized();
    if (onlyBar(size)) return;
    const first = $("#top") && scrollY < size[1] / 2; // still on the first screen
    size = [innerWidth, innerHeight];
    redraw();
    if (!first && scrollY > 0) backToPlace();
  });
}
