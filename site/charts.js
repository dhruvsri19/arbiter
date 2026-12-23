// The two charts on a match page: the last ten matches, and the map of scores.
import { el } from "./dom.js";
import { formatShortDate } from "./format.js";

const RESULTS = { W: "Won", D: "Drew", L: "Lost" };
const known = (value) => value !== null && value !== undefined;
const oneDecimal = (value) => Number(value).toFixed(1);
const shortDay = (date) => formatShortDate(date).replace(/ \d+$/, "");

/** The match that says most about what went wrong: the latest one not won. */
export function firstToShow(matches) {
  const index = matches.findIndex((match) => match.result !== "W");
  return index === -1 ? 0 : index;
}

function renderStory(match) {
  return [
    el("p", "story-title", el("strong", null, match.verdict ?? RESULTS[match.result])),
    el("p", "story-match", `${RESULTS[match.result]} ${match.goals_for}–${match.goals_against} ${match.venue === "H" ? "at home to" : "away to"} ${match.opponent}, ${shortDay(match.date)}`),
    match.why ? el("p", null, match.why) : null,
  ].filter(Boolean);
}

/**
 * Ten columns, oldest on the left. Up: what the team's chances were worth (xG),
 * down: the opponent's. Without xG the bars show goals. Choosing one tells its story.
 */
export function renderLastTen(name, matches) {
  const hasXg = matches.every((match) => known(match.xg_for) && known(match.xg_against));
  const size = (match, side) => (hasXg ? match[`xg_${side}`] : match[`goals_${side}`]);
  const scale = Math.max(3, ...matches.flatMap((match) => [size(match, "for"), size(match, "against")]));
  const story = el("div", "story");
  story.setAttribute("aria-live", "polite");
  const buttons = matches.map((match, index) => {
    const bar = (side) => {
      const node = el("span", `bar bar--${side}`);
      node.style.setProperty("--size", size(match, side) / scale);
      return node;
    };
    const button = el("button", `ten-match ten-match--${match.result}`, bar("for"),
      el("span", "ten-score", `${match.goals_for}–${match.goals_against}`), bar("against"));
    button.type = "button";
    button.setAttribute("aria-label", `${RESULTS[match.result]} ${match.goals_for}–${match.goals_against} ${match.venue === "H" ? "v" : "at"} ${match.opponent}, ${shortDay(match.date)}` +
      (hasXg ? `. Chances worth ${oneDecimal(match.xg_for)} to ${oneDecimal(match.xg_against)}` : ""));
    button.addEventListener("click", () => choose(index));
    return button;
  });
  function choose(index) {
    buttons.forEach((button, i) => button.setAttribute("aria-pressed", String(i === index)));
    story.replaceChildren(...renderStory(matches[index]));
  }
  choose(firstToShow(matches));
  const columns = el("div", "ten", ...[...buttons].reverse());
  columns.setAttribute("role", "group");
  columns.setAttribute("aria-label", `${name}, last ${matches.length} matches, oldest first`);
  return [columns, el("p", "ten-key", hasXg ? "Up: what their chances were worth in expected goals. Down: the opponent's." : "Up: goals scored. Down: goals let in."), story];
}

/** Every score up to 5–5, darker where it is likelier, in the winner's colour. */
export function renderScoreMap(fixture) {
  const { score_map: map, likely_score: likely } = fixture;
  if (!map) {
    return null;
  }
  const top = Math.max(...map.flat());
  const heading = (text, scope) => {
    const node = el("th", null, text);
    node.scope = scope;
    return node;
  };
  const table = el("table", "scores",
    el("caption", null, `Chance of each score. ${fixture.home}'s goals run down, ${fixture.away}'s run across.`),
    el("thead", null, el("tr", null, el("td"), ...map[0].map((_, goals) => heading(goals, "col")))),
    el("tbody", null, ...map.map((row, home) => el("tr", null, heading(home, "row"), ...row.map((chance, away) => {
      const winner = home > away ? "home" : home < away ? "away" : "draw";
      const percent = chance * 100;
      const cell = el("td", `score-cell score-cell--${winner}`, el("span", null, percent < 0.5 ? "·" : `${Math.round(percent)}%`));
      cell.style.setProperty("--heat", chance / top);
      if (home === likely.home && away === likely.away) {
        cell.classList.add("score-cell--pick");
      }
      return cell;
    })))));
  return table;
}
