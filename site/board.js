// The tactics board: both elevens on one pitch, moving as the situation changes.
//
// Places come from the "board" numbers that footy/approach.py gives each
// instruction. They are our suggestion, not where players have really stood.
import { crest, el } from "./dom.js";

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

/**
 * Where to print each name so that no two overlap: below its dot if possible,
 * else above, else slid sideways. Works on [{x, y, width}] in pixels, x and y
 * being the dot's middle, and returns [{up, slide}] in the same order.
 */
export function placeLabels(labels, { below = 14, above = -28, height = 14, most = 30 } = {}) {
  const taken = [];
  const overlap = (label, shift, slide) => taken.reduce((sum, box) => {
    const wide = (box.width + label.width) / 2 - Math.abs(box.x - label.x - slide);
    const high = height - Math.abs(box.y - label.y - shift);
    return sum + (wide > 0 && high > 0 ? wide : 0);
  }, 0);
  const options = [0, 8, -8, 16, -16, 24, -24, most, -most].flatMap((slide) => [{ up: false, slide }, { up: true, slide }]);
  return labels.map((label) => {
    // The first option without overlap wins; if there is none, the one with least.
    const cost = ({ up, slide }) => overlap(label, up ? above : below, slide);
    const best = options.find((option) => cost(option) === 0) ?? options.reduce((a, b) => (cost(b) < cost(a) ? b : a));
    taken.push({ x: label.x + best.slide, y: label.y + (best.up ? above : below), width: label.width });
    return best;
  });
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
  const node = el("li", `player player--${side}`, el("span", "dot", isDoubt(player) ? "?" : null), el("span", "player-name", name),
    el("span", "visually-hidden", `, started ${player.starts} of ${player.of}${player.doubt ? ", an injury doubt" : ""}`));
  return node;
}

/**
 * teams: two lineups (or null). tactics: two sets of instructions (or null).
 * Returns the whole board: situation buttons, the pitch and what each side does.
 */
export function renderBoard(names, teams, tactics) {
  const situations = [{ label: "Line-ups", orders: [null, null] }, ...situationsFor(names, tactics)];
  const pitch = el("div", "pitch", el("span", "pitch-box pitch-box--home"), el("span", "pitch-box pitch-box--away"));
  const dots = [];
  const blocks = SIDES.map((side) => {
    const block = el("span", `block block--${side}`);
    pitch.append(block);
    return block;
  });
  teams.forEach((team, i) => {
    const list = el("ul", "eleven");
    list.setAttribute("aria-label", `${names[i]}, predicted eleven`);
    if (team) {
      const short = shortNames(team.players);
      linesOf(team.players).flat().forEach((player) => {
        const node = renderDot(player, SIDES[i], short.get(player));
        dots.push({ node, player, team: i, name: node.querySelector(".player-name") });
        list.append(node);
      });
    }
    pitch.append(list);
  });
  teams.forEach((team, i) => {
    if (!team) {
      pitch.append(el("p", `pitch-empty pitch-empty--${SIDES[i]}`, `No ${names[i]} line-up yet`));
    }
  });

  const orders = el("div", "board-orders");
  orders.setAttribute("aria-live", "polite");
  const buttons = situations.map((situation, index) => {
    const button = el("button", "chip", situation.label);
    button.type = "button";
    button.addEventListener("click", () => choose(index));
    return button;
  });

  let where = [];
  // Names need real sizes, so this runs again whenever the pitch changes size.
  function placeNames() {
    const { clientWidth: wide, clientHeight: high } = pitch;
    if (!wide) {
      return;
    }
    const upright = high > wide;
    const shown = dots.map((dot, i) => ({ dot, spot: where[i] })).filter(({ dot }) => dot.name.offsetWidth);
    const labels = shown.map(({ dot, spot }) => ({
      x: upright ? (1 - spot.y / WIDTH) * wide : (spot.x / LENGTH) * wide,
      y: upright ? (spot.x / LENGTH) * high : (spot.y / WIDTH) * high,
      width: dot.name.offsetWidth + 4,
    }));
    // A long name near the edge slides inwards instead of being cut off.
    const inside = labels.map((label) => ({ ...label, x: Math.min(Math.max(label.x, label.width / 2), wide - label.width / 2) }));
    placeLabels(inside).forEach(({ up, slide }, i) => {
      shown[i].dot.node.classList.toggle("player--up", up);
      shown[i].dot.name.style.setProperty("--nudge", `${Math.round(inside[i].x - labels[i].x + slide)}px`);
    });
  }
  new ResizeObserver(placeNames).observe(pitch);

  function choose(index) {
    const { orders: current } = situations[index];
    buttons.forEach((button, i) => button.setAttribute("aria-pressed", String(i === index)));
    const boards = current.map((order) => order?.board ?? null);
    const places = teams.map((team, i) => (team ? placesFor(team.players, boards[i]) : null));
    // Home attacks to the right, away to the left, so away's places are turned round.
    const spots = dots.map((dot) => {
      const { along, across } = places[dot.team].get(dot.player);
      return dot.team === 0 ? { x: (along / 100) * LENGTH, y: (across / 100) * WIDTH }
        : { x: ((100 - along) / 100) * LENGTH, y: ((100 - across) / 100) * WIDTH };
    });
    spreadOut(spots).forEach((spot, i) => {
      dots[i].node.style.setProperty("--x", spot.x / LENGTH);
      dots[i].node.style.setProperty("--y", spot.y / WIDTH);
    });
    // The side with the ball keeps its names on a small screen, where all 22 would collide.
    pitch.dataset.focus = current.some(Boolean) ? (current[1]?.phase === "With the ball" || current[1]?.phase === "If behind" ? "away" : "home") : "both";
    where = spots;
    placeNames();
    blocks.forEach((block, i) => {
      const board = boards[i];
      block.classList.toggle("block--on", Boolean(board && teams[i]));
      if (board) {
        const from = i === 0 ? board.line : 100 - board.line - board.length;
        block.style.setProperty("--from", from / 100);
        block.style.setProperty("--long", board.length / 100);
        block.style.setProperty("--wide", board.width / 100);
      }
    });
    orders.replaceChildren(...current.map((order, i) => el("div", `board-order board-order--${SIDES[i]}`,
      el("p", "board-team", crest(names[i]), names[i]),
      ...(order ? [el("p", "order", order.do), el("p", "because", order.because),
        order.evidence ? el("p", "evidence", order.evidence) : null]
        : [el("p", "order", tactics[i]?.approach.name ?? "No tactics for this team yet"),
          tactics[i] ? el("p", "because", tactics[i].approach.text) : null]))));
  }

  const chips = el("div", "chips", ...buttons);
  chips.setAttribute("role", "group");
  chips.setAttribute("aria-label", "Choose a moment in the match");
  choose(0);
  return el("div", "board", chips, pitch, orders);
}
