// The tactics board: both elevens on one pitch, moving as the situation changes.
//
// Places come from the "board" numbers that footy/approach.py gives each
// instruction. They are our suggestion, not where players have really stood.
import { crest, el, spoken } from "./dom.js";

const SIDES = ["home", "away"];
// The pitch is 100 long and 100 wide in these units, but 105 by 68 metres.
const LENGTH = 105;
const WIDTH = 68;
const ALL_OUT = 5; // players beyond halfway from which only the centre-backs stay
const APART = 7.4; // metres to keep between two dots, so none hides another

/** Players by line, goalkeeper first, each line from the team's left to its right. */
export function linesOf(players) {
  const lines = new Map();
  for (const player of players) {
    lines.set(player.line, [...(lines.get(player.line) ?? []), player]);
  }
  return [...lines.keys()].sort((a, b) => a - b).map((line) => lines.get(line).sort((a, b) => a.slot - b.slot));
}

/** Surname, with an initial only when two players in the eleven share it. */
export function shortNames(players) {
  const last = (name) => name.replace(/^(\p{L}+\.\s*)+/u, "") || name;
  const uses = new Map();
  players.forEach((p) => uses.set(last(p.name), (uses.get(last(p.name)) ?? 0) + 1));
  return new Map(players.map((p) => [p, uses.get(last(p.name)) > 1 ? p.name : last(p.name)]));
}

/**
 * Where eleven players stand, as {along, across}, from 0 to 100, seen from
 * their own goal. Without a board they line up inside their own half.
 */
export function placesFor(players, board) {
  const [keeper, ...outfield] = linesOf(players);
  const back = board ? board.line : 18;
  const depth = board ? board.length : 27;
  const width = board ? board.width : 78;
  const places = new Map(keeper.map((p) => [p, { along: board ? Math.max(4, back * 0.25) : 5, across: 50 }]));
  outfield.forEach((line, i) => {
    const gap = depth / Math.max(outfield.length - 1, 1);
    // Committing this many players forward takes the full-backs with them.
    const pushOn = i === 0 && line.length >= 4 && board?.forward >= ALL_OUT ? gap * 0.8 : 0;
    line.forEach((player, j) => {
      // A line of two or three stays nearer the middle than a line of four or five.
      const spread = width * Math.min(1, 0.36 + line.length * 0.16);
      const across = line.length === 1 ? 50 : 50 - spread / 2 + (spread * j) / (line.length - 1);
      const wide = j === 0 || j === line.length - 1;
      places.set(player, { along: back + gap * i + (wide ? pushOn : 0), across });
    });
  });
  return places;
}

/** Nudge dots apart until no two overlap. Works on [{x, y}] in metres. */
export function spreadOut(dots) {
  for (let round = 0; round < 60; round += 1) {
    let moved = false;
    for (let i = 0; i < dots.length; i += 1) {
      for (let j = i + 1; j < dots.length; j += 1) {
        const [a, b] = [dots[i], dots[j]];
        const gap = Math.hypot(b.x - a.x, b.y - a.y);
        if (gap >= APART - 0.01) {
          continue;
        }
        // Two dots on the same spot part across the pitch.
        const [dx, dy] = gap > 0.01 ? [(b.x - a.x) / gap, (b.y - a.y) / gap] : [0, 1];
        const push = (APART - gap) / 2;
        a.x -= dx * push; a.y -= dy * push;
        b.x += dx * push; b.y += dy * push;
        moved = true;
      }
    }
    for (const dot of dots) {
      dot.x = Math.min(Math.max(dot.x, 3), LENGTH - 3);
      dot.y = Math.min(Math.max(dot.y, 4), WIDTH - 5);
    }
    if (!moved) {
      break;
    }
  }
  return dots;
}

const SLIDES = [0, ...[8, 16, 24, 32, 40, 48, 56, 64].flatMap((slide) => [slide, -slide])];
const DOT = 11; // half a dot, in pixels
const TRIES = 30;

/**
 * Where to print each name so that no two overlap: below its dot if possible,
 * else above, slid sideways, or beside it. Works on [{x, y, width}] in pixels, x and y
 * being the dot's middle, and returns [{up, beside, slide, stuck}] in the same order,
 * stuck being true for a name that found no free room.
 * others are dots without a name; wide and high are the size of the pitch.
 */
export function placeLabels(labels, { below = 13, above = -28, height = 15, others = [], wide = Infinity, high = Infinity } = {}) {
  const across = (a, b) => Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left));
  const down = (a, b) => Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
  const overlap = (a, b) => across(a, b) * down(a, b);
  const boxFor = ({ x, y, width }, { up, beside, slide }) => {
    const top = y + (beside ? -height / 2 : up ? above : below);
    return { left: x + slide - width / 2, right: x + slide + width / 2, top, bottom: top + height };
  };
  const dots = [...labels, ...others].map(({ x, y }) => ({ left: x - DOT, right: x + DOT, top: y - DOT, bottom: y + DOT }));
  const outside = (box) => box.left < 0 || box.right > wide || box.top < 0 || box.bottom > high;
  const options = SLIDES.flatMap((slide) => [{ up: false, slide }, { up: true, slide }]);
  const besides = ({ width }) => [1, -1].map((way) => ({ beside: true, slide: way * (DOT + 2 + width / 2) }));

  /** Place the names one after another. Returns their places, those that touch another name, and those that lie on a dot. */
  function attempt(order) {
    const taken = [];
    const places = [];
    const stuck = [];
    const onDot = [];
    for (const i of order) {
      let best = null;
      for (const option of [...options, ...besides(labels[i])]) {
        const box = boxFor(labels[i], option);
        const clash = taken.reduce((sum, other) => sum + overlap(box, other), 0) + (outside(box) ? 1000 : 0);
        // Two names must not touch. Covering part of a dot is only a pity.
        const cost = clash * 100 + dots.reduce((sum, dot, j) => sum + (j === i ? 0 : overlap(box, dot)), 0);
        if (!best || cost < best.cost) {
          best = { option, box, cost, clash };
        }
      }
      taken.push(best.box);
      places[i] = best.option;
      if (best.clash) {
        stuck.push(i);
      } else if (best.cost) {
        onDot.push(i);
      }
    }
    return { places, stuck, onDot };
  }

  // Where the first names go limits the rest. So whoever found no good room goes first in the next round.
  let order = labels.map((_, i) => i);
  let best = null;
  for (let round = 0; round < TRIES; round += 1) {
    const result = attempt(order);
    const badness = result.stuck.length * 100 + result.onDot.length;
    if (!best || badness < best.badness) {
      best = { ...result, badness };
    }
    if (!badness) {
      break;
    }
    const first = [...result.stuck, ...result.onDot];
    order = [...first, ...order.filter((i) => !first.includes(i))];
  }
  return best.places.map((place, i) => ({ ...place, stuck: best.stuck.includes(i) }));
}

/** The moments a match can be in, and which instruction each side then follows. */
export function situationsFor(names, tactics) {
  const [home, away] = names;
  const find = (i, phase) => tactics[i]?.instructions.find((order) => order.phase === phase) ?? null;
  const pair = (label, homePhase, awayPhase) => ({ label, orders: [find(0, homePhase), find(1, awayPhase)] });
  return [
    pair(`${home} on the ball`, "With the ball", "Without the ball"),
    pair(`${away} on the ball`, "Without the ball", "With the ball"),
    pair("After half-time", "After half-time", "After half-time"),
    pair(`${home} ahead`, "If ahead", "If behind"),
    pair(`${away} ahead`, "If behind", "If ahead"),
  ].filter(({ orders }) => orders.some(Boolean));
}

/** Carrying an injury, or not usually a starter. */
const isDoubt = (player) => player.doubt || player.starts * 2 < player.of;

function renderDot(player, side, name) {
  const label = el("span", "player-name");
  label.textContent = name;
  return el("li", `player player--${side}`, el("span", "dot", isDoubt(player) ? "?" : null), label,
    spoken(`, started ${player.starts} of ${player.of}${player.doubt ? ", an injury doubt" : ""}`));
}

/** Whose names a phone shows: the side with the ball, or the one that must chase. All 22 fit only in the line-ups. */
function focusOf(orders) {
  if (!orders.some(Boolean)) {
    return "both";
  }
  return ["With the ball", "If behind"].includes(orders[1]?.phase) ? "away" : "home";
}

/** What one side does in this moment, or how it means to play overall. */
function renderOrder(name, order, tactics) {
  const { title, text, proof } = order ? { title: order.do, text: order.because, proof: order.evidence }
    : { title: tactics?.approach.name ?? "No tactics for this team yet", text: tactics?.approach.text, proof: tactics?.approach.evidence };
  return [el("p", "club", crest(name), name), el("p", "order-do", title),
    text ? el("p", "order-why", text) : null,
    proof ? el("details", "proof", el("summary", null, "The numbers"), el("p", null, proof)) : null].filter(Boolean);
}

/**
 * teams: two lineups (or null). tactics: two sets of instructions (or null).
 * Returns the whole board: the moments, the pitch and what each side does.
 */
export function renderBoard(names, teams, tactics) {
  const situations = [{ label: "Line-ups", orders: [null, null] }, ...situationsFor(names, tactics)];
  const pitch = el("div", "pitch", el("span", "pitch-box pitch-box--home"), el("span", "pitch-box pitch-box--away"));
  const dots = [];
  teams.forEach((team, i) => {
    if (!team) {
      return; // said under the pitch, where no player can run into it
    }
    const list = el("ul", "eleven");
    list.setAttribute("aria-label", `${names[i]}, predicted eleven`);
    const short = shortNames(team.players);
    linesOf(team.players).flat().forEach((player) => {
      const node = renderDot(player, SIDES[i], short.get(player));
      dots.push({ node, player, team: i, name: node.querySelector(".player-name") });
      list.append(node);
    });
    pitch.append(list);
  });
  const missing = names.filter((_, i) => !teams[i]);
  const note = missing.length ? el("p", "pitch-note", `No ${missing.join(" or ")} line-up yet`) : null;
  const orders = SIDES.map((side) => {
    const box = el("div", `order order--${side}`);
    box.setAttribute("aria-live", "polite");
    return box;
  });
  const buttons = situations.map((situation, index) => {
    const button = el("button", "chip", situation.label);
    button.type = "button";
    button.addEventListener("click", () => choose(index));
    return button;
  });

  let spots = [];
  // Names need real sizes, so this runs again whenever the pitch changes size.
  function placeNames() {
    const { clientWidth: wide, clientHeight: high } = pitch;
    if (!wide) {
      return; // in a tab that is not open
    }
    const upright = high > wide;
    const { focus } = pitch.dataset;
    const points = dots.map((dot, i) => ({
      dot,
      named: !upright || focus === "both" || focus === SIDES[dot.team],
      x: upright ? (1 - spots[i].y / WIDTH) * wide : (spots[i].x / LENGTH) * wide,
      y: upright ? (spots[i].x / LENGTH) * high : (spots[i].y / WIDTH) * high,
    }));
    points.forEach(({ dot, named }) => dot.node.classList.toggle("player--small", !named));
    const others = points.filter(({ named }) => !named);
    let labels = [];
    let places = [];
    for (const tight of [false, true]) { // smaller print only where the names do not fit otherwise
      pitch.classList.toggle("pitch--tight", tight);
      labels = points.filter(({ named }) => named).map((point) => ({ ...point, width: point.dot.name.offsetWidth + 4 }));
      places = placeLabels(labels, { others, wide, high });
      if (!places.some(({ stuck }) => stuck)) {
        break;
      }
    }
    places.forEach(({ up, beside, slide }, i) => {
      labels[i].dot.node.classList.toggle("player--up", Boolean(up));
      labels[i].dot.node.classList.toggle("player--beside", Boolean(beside));
      labels[i].dot.name.style.setProperty("--slide", `${slide}px`);
    });
  }
  new ResizeObserver(placeNames).observe(pitch);
  document.fonts?.ready.then(placeNames); // names are wider or narrower in the final font

  function choose(index) {
    const { orders: current } = situations[index];
    buttons.forEach((button, i) => button.setAttribute("aria-pressed", String(i === index)));
    const places = teams.map((team, i) => (team ? placesFor(team.players, current[i]?.board ?? null) : null));
    // Home attacks to the right, away to the left, so away's places are turned round.
    spots = spreadOut(dots.map((dot) => {
      const { along, across } = places[dot.team].get(dot.player);
      return dot.team === 0 ? { x: (along / 100) * LENGTH, y: (across / 100) * WIDTH }
        : { x: ((100 - along) / 100) * LENGTH, y: ((100 - across) / 100) * WIDTH };
    }));
    spots.forEach((spot, i) => {
      dots[i].node.style.setProperty("--x", spot.x / LENGTH);
      dots[i].node.style.setProperty("--y", spot.y / WIDTH);
    });
    pitch.dataset.focus = missing.length ? "both" : focusOf(current); // one side alone has room for its names
    placeNames();
    orders.forEach((box, i) => box.replaceChildren(...renderOrder(names[i], current[i], tactics[i])));
  }

  const chips = el("div", "chips", ...buttons);
  chips.setAttribute("role", "group");
  chips.setAttribute("aria-label", "Choose a moment in the match");
  choose(Math.min(1, situations.length - 1)); // the first moment of play says more than the line-ups
  return el("div", "board", chips, pitch, note, ...orders);
}
