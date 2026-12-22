import { roundPercents } from "./format.js";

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

function buildProbSegment(label, percent, modifier) {
  const seg = el("span", `prob-segment prob-segment--${modifier}`, `${label} ${percent}%`);
  seg.style.flexGrow = String(percent);
  seg.style.flexBasis = "0";
  return seg;
}

/**
 * Render the 3-outcome probability bar shared by upcoming fixtures and the report.
 */
export function renderProbBar(probs) {
  const [homePct, drawPct, awayPct] = roundPercents([
    probs.home,
    probs.draw,
    probs.away,
  ]);

  const bar = el("div", "prob-bar");
  bar.setAttribute("role", "group");
  bar.setAttribute(
    "aria-label",
    `Win probabilities: Home ${homePct}%, Draw ${drawPct}%, Away ${awayPct}%`
  );
  bar.append(
    buildProbSegment("Home", homePct, "home"),
    buildProbSegment("Draw", drawPct, "draw"),
    buildProbSegment("Away", awayPct, "away")
  );
  return bar;
}

/**
 * Render the likeliest exact score and expected goals summary line.
 */
export function renderPredictionStats(likelyScore, expectedGoals) {
  const stats = el("p", "fixture-stats");

  const scoreWrap = el("span");
  scoreWrap.append("Likeliest score: ");
  const scorePct = Math.round(likelyScore.prob * 100);
  scoreWrap.append(
    el(
      "strong",
      null,
      `${likelyScore.home}\u2013${likelyScore.away} (${scorePct}%)`
    )
  );

  const xgWrap = el("span");
  xgWrap.append("Expected goals: ");
  xgWrap.append(
    el(
      "strong",
      null,
      `${expectedGoals.home.toFixed(1)}\u2013${expectedGoals.away.toFixed(1)}`
    )
  );

  stats.append(scoreWrap, xgWrap);
  return stats;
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
