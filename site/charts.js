// The three charts on a match page: the last ten, the map of scores, and the two teams side by side.
import { el, spoken } from "./dom.js";
import { formatShortDate, ordinal } from "./format.js";

const RESULTS = { W: "Won", D: "Drew", L: "Lost" };
const known = (value) => value !== null && value !== undefined;
const oneDecimal = (value) => Number(value).toFixed(1);
const shortDay = (date) => formatShortDate(date).replace(/ \d+$/, "");

/** The match that says most about what went wrong: the latest one not won. */
export function firstToShow(matches) {
  const index = matches.findIndex((match) => match.result !== "W");
  return index === -1 ? 0 : index;
}

const scoreOf = (match) => `${match.goals_for}–${match.goals_against}`;
const against = (match) => `${match.venue === "H" ? "at home to" : "away to"} ${match.opponent}, ${shortDay(match.date)}`;
/** Whether the sentence about a match already gives both xG numbers. */
const tellsXg = ({ why, xg_for, xg_against }) => Boolean(why?.includes(oneDecimal(xg_for)) && why.includes(oneDecimal(xg_against)));
const hasXg = (match) => known(match.xg_for) && known(match.xg_against);

function renderStory(match) {
  return [
    el("p", "story-title", match.verdict ?? RESULTS[match.result]),
    el("p", "quiet", `${scoreOf(match)} ${against(match)}`),
    match.why ? el("p", null, match.why) : null,
    hasXg(match) && !tellsXg(match) ? el("p", "quiet", `Chances worth ${oneDecimal(match.xg_for)} xG for, ${oneDecimal(match.xg_against)} against`) : null,
  ].filter(Boolean);
}

/** The last ten as tiles, latest first: white for a win, grey for a draw, dark for a defeat. Choosing one tells its story. */
export function renderLastTen(name, matches) {
  const story = el("div", "story");
  story.setAttribute("aria-live", "polite");
  const buttons = matches.map((match, index) => {
    const button = el("button", `result result--${match.result}`,
      el("span", "num", scoreOf(match)), el("span", "result-letter", match.result));
    button.type = "button";
    button.setAttribute("aria-label", `${RESULTS[match.result]} ${scoreOf(match)} ${against(match)}`);
    button.addEventListener("click", () => choose(index));
    return button;
  });
  function choose(index) {
    buttons.forEach((button, i) => button.setAttribute("aria-pressed", String(i === index)));
    story.replaceChildren(...renderStory(matches[index]));
  }
  choose(firstToShow(matches));
  const tiles = el("div", "results", ...buttons);
  tiles.setAttribute("role", "group");
  tiles.setAttribute("aria-label", `${name}, last ${matches.length} matches, latest first`);
  return [tiles, story];
}

const WORTH_PRINTING = 0.015; // smaller chances stay blank, so that the shape can be seen

/** Every score up to 4–4, or 5–5 if five goals are likely enough to print. Brighter is likelier. */
export function renderScoreMap(fixture) {
  const { score_map: map, likely_score: likely } = fixture;
  if (!map) {
    return null;
  }
  const last = map.length - 1;
  const needsAll = likely.home === last || likely.away === last
    || map.some((row, home) => row.some((chance, away) => (home === last || away === last) && chance >= WORTH_PRINTING));
  const goals = map.map((_, count) => count).slice(0, needsAll ? map.length : last);
  const top = Math.max(...map.flat());
  const heading = (text, scope) => {
    const node = el("th", null, text);
    node.scope = scope;
    return node;
  };
  const cell = (home, away) => {
    const chance = map[home][away];
    const winner = home > away ? "home" : home < away ? "away" : "draw";
    const box = el("span", `score-cell score-cell--${winner}`, chance >= WORTH_PRINTING ? `${Math.round(chance * 100)}%` : spoken("under 2%"));
    if (home === likely.home && away === likely.away) {
      box.classList.add("score-cell--pick");
    }
    box.style.setProperty("--heat", `${Math.round(14 + (78 * chance) / top)}%`);
    return el("td", null, box);
  };
  const table = el("table", "score-map",
    el("thead", null, el("tr", null, el("td"), ...goals.map((count) => heading(count, "col")))),
    el("tbody", null, ...goals.map((home) => el("tr", null, heading(home, "row"), ...goals.map((away) => cell(home, away))))));
  table.setAttribute("aria-label", `Chance of each score. ${fixture.home}'s goals run down, ${fixture.away}'s run across.`);
  return el("div", "score-chart",
    el("p", "score-axes", el("span", "swatch swatch--home", `${fixture.home} goals, down`), el("span", "swatch swatch--away", `${fixture.away} goals, across`)),
    table, el("p", "quiet", "Brighter means likelier. Draws have a bright outline instead of a colour, and the outer ring marks our pick."));
}

// What a pair of duels measures: its name in the data, then how to say it for the attack and for the defence.
const PAIRS = [
  ["xg", ["Chances created", "xG a match"], ["Chances allowed", "xG a match, fewer is better"]],
  ["target", ["Shots on target", "a match"], ["Shots on target allowed", "a match, fewer is better"]],
  ["corners", ["Corners won", "a match"], ["Corners allowed", "a match, fewer is better"]],
  ["goals", ["Goals scored", "a match"], ["Goals let in", "a match, fewer is better"]],
  ["second_half", ["Goals after half-time", "a match"], ["Let in after half-time", "a match, fewer is better"]],
];

/**
 * Turns the duels (one side's attack against the other's defence) into rows that
 * set the same number of both teams next to each other: [{ name, unit, home, away, fewer }].
 */
export function sideBySide(duels) {
  const byKey = Object.fromEntries(duels.map((duel) => [duel.key, duel]));
  const rows = [];
  for (const [measure, attack, defence] of PAIRS) {
    const [home, away] = [byKey[`home_${measure}`], byKey[`away_${measure}`]];
    if (home && away) {
      rows.push({ name: attack[0], unit: attack[1], home: home.home, away: away.away, fewer: false },
        { name: defence[0], unit: defence[1], home: away.home, away: home.away, fewer: true });
    }
  }
  if (byKey.shot_share) {
    const { home, away } = byKey.shot_share;
    rows.push({ name: "Share of all shots", unit: "in their matches", home, away, fewer: false, share: true });
  }
  return rows;
}

/** One row: both numbers with their league rank, and a bar split in the same proportion. The better number is brighter. */
function renderRow(row) {
  const print = ({ value }) => (!known(value) ? "–" : row.share ? `${Math.round(value * 100)}%` : row.whole ? String(value) : oneDecimal(value));
  const [home, away] = [print(row.home), print(row.away)];
  const both = known(row.home.value) && known(row.away.value);
  const homeBetter = both && (row.home.value > row.away.value) !== row.fewer;
  const dimmed = (better) => (both && !row.even && home !== away && !better ? " num--dim" : "");
  const side = (text, { rank, of }, better) => el("div", "versus-side", el("span", `num${dimmed(better)}`, text),
    known(rank) ? el("span", "quiet", ordinal(rank), spoken(` of ${of} in their league`)) : null);
  const total = both ? row.home.value + row.away.value : 0;
  const bar = el("div", "versus-bar", el("span"), el("span"));
  bar.setAttribute("aria-hidden", "true");
  bar.style.setProperty("--home-part", `${total ? (row.home.value / total) * 100 : 50}%`);
  return el("li", "versus",
    side(home, row.home, homeBetter),
    el("p", "versus-name", el("strong", null, row.name), row.unit ? el("span", "quiet", row.unit) : null),
    side(away, row.away, !homeBetter), bar);
}

// The numbers of one match: name in the data, what to call it, a note, whether it is a count.
const MATCH_NUMBERS = [["xg", "Expected goals", "what the chances were worth", false], ["shots", "Shots", "", true],
  ["target", "Shots on target", "", true], ["corners", "Corners", "", true], ["fouls", "Fouls", "", true], ["reds", "Red cards", "", true]];

/** Whose numbers stand on which side, with the colour of their bars. */
const legend = ([home, away]) => el("p", "versus-legend", el("span", "swatch swatch--home", home), el("span", "swatch swatch--away", away));

/** The numbers of a match that is over, both sides next to each other. Unknown ones are left out. */
export function renderMatchNumbers(numbers, names) {
  const rows = MATCH_NUMBERS.filter(([key]) => numbers[key] && (key !== "reds" || numbers.reds.some((count) => count > 0)));
  return el("div", "versus-all", legend(names), el("ul", "side-by-side", ...rows.map(([key, name, unit, whole]) => renderRow({ name, unit, whole, fewer: false, even: ["fouls", "reds"].includes(key),
    home: { value: numbers[key][0] }, away: { value: numbers[key][1] } }))));
}

export const renderSideBySide = (duels, names) => el("div", "versus-all", legend(names), el("ul", "side-by-side", ...sideBySide(duels).map(renderRow)));
