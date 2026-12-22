import { roundPercents } from "./format.js";
import { CREST_BASE, TEAM_COLOURS, TEAM_CRESTS } from "./teams.js";

/**
 * Create a DOM element with optional class name and textContent (never HTML).
 */
export function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) {
    node.className = className;
  }
  if (text !== undefined && text !== null) {
    node.textContent = String(text);
  }
  return node;
}

const RESULT_WORDS = { W: "Won", D: "Drew", L: "Lost" };

/** A small disc in the club's colours, for when there is no crest. */
function teamDisc(name, large) {
  const disc = el("span", large ? "disc disc--large" : "disc");
  const colours = Object.hasOwn(TEAM_COLOURS, name) ? TEAM_COLOURS[name] : null;
  if (colours) {
    disc.style.setProperty("--c1", colours[0]);
    disc.style.setProperty("--c2", colours[1]);
  }
  return disc;
}

/** The club's crest, or its colour disc when there is none or it fails to load. */
export function teamBadge(name, { large = false } = {}) {
  if (!Object.hasOwn(TEAM_CRESTS, name)) {
    return teamDisc(name, large);
  }
  const crest = el("img", large ? "crest crest--large" : "crest");
  crest.classList.toggle("crest--navy", name === "Tottenham"); // too dark for the dark theme
  crest.alt = ""; // the name is always written beside it
  crest.referrerPolicy = "no-referrer";
  crest.decoding = "async";
  crest.addEventListener("error", () => crest.replaceWith(teamDisc(name, large)), { once: true });
  crest.src = CREST_BASE + TEAM_CRESTS[name];
  return crest;
}

/** Badge and name on one line. */
export function teamLabel(name, nameTag = "span", nameClass = "team-name") {
  const label = el("span", "team");
  label.append(teamBadge(name), el(nameTag, nameClass, name));
  return label;
}

/** Whole percentages in home, draw, away order, and the index of the likeliest. */
export function outcomePercents(probs) {
  // Pick from the exact chances: rounding can make two of them look equal.
  const chances = [probs.home, probs.draw, probs.away];
  return { percents: roundPercents(chances), top: chances.indexOf(Math.max(...chances)) };
}

/** Both teams with a score between them and a caption under the score. */
export function renderVersus(home, away, score, caption) {
  const side = (name) => {
    const block = el("div", "versus-team");
    block.append(teamBadge(name, { large: true }), el("span", null, name));
    return block;
  };
  const middle = el("div");
  middle.append(
    el("p", "versus-score", `${score.home}\u2013${score.away}`),
    el("p", "versus-caption", caption)
  );
  const versus = el("div", "versus");
  versus.append(side(home), middle, side(away));
  return versus;
}

/** The chance of each result: a bar, then the three numbers. */
export function renderOutcomes(home, away, probs) {
  const { percents, top } = outcomePercents(probs);
  const bar = el("div", "split");
  bar.setAttribute("aria-hidden", "true"); // the numbers below say the same
  const numbers = el("div", "outcomes");
  [home, "Draw", away].forEach((label, index) => {
    const part = el("span", index === top ? "is-top" : null);
    part.style.flex = String(percents[index]);
    bar.append(part);
    const outcome = el("p", index === top ? "outcome is-top" : "outcome");
    outcome.append(
      el("span", "outcome-value", `${percents[index]}%`),
      el("span", "outcome-label", label)
    );
    numbers.append(outcome);
  });
  const block = document.createDocumentFragment();
  block.append(bar, numbers);
  return block;
}

/** One W, D or L square; screen readers hear the word. */
export function renderPill(result) {
  const pill = el("span", `pill pill--${String(result).toLowerCase()}`);
  const letter = el("span", null, result);
  letter.setAttribute("aria-hidden", "true");
  pill.append(letter, el("span", "visually-hidden", RESULT_WORDS[result] ?? result));
  return pill;
}

/**
 * Wrap a wide table in a keyboard-focusable scrollable region with an accessible label.
 */
export function renderTableWrap(table, ariaLabel) {
  const wrap = el("div", "table-wrap");
  wrap.tabIndex = 0;
  wrap.setAttribute("role", "region");
  wrap.setAttribute("aria-label", ariaLabel);
  wrap.append(table);
  return wrap;
}

/**
 * Build a status message box containing an inline CLI command.
 */
export function renderCommandMessage(prefix, command, suffix) {
  const box = el("p", "status");
  box.append(prefix);
  box.append(el("code", null, command));
  box.append(suffix);
  return box;
}
