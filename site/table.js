// The league tables, one competition at a time. The open one is in the address, as in "#SP1".
import { crest, el, loadData, markDrop, renderProblem, sheet, spoken, teamAddress } from "./dom.js";
import { savedTeams } from "./favourites.js";
import { formatGeneratedAt } from "./format.js";
import { flagsOf } from "./opening.js";
import { openScene, startScene } from "./scene.js";

const app = document.getElementById("app");

// The places after which something changes. Only what the rules make certain:
// further European places depend on cup winners and on other leagues' results.
const TOP_FOUR = { after: 4, text: "The top four qualify for the Champions League." };
const BOTTOM_THREE = { after: 17, text: "The bottom three are relegated." };
const LINES = {
  E0: [TOP_FOUR, BOTTOM_THREE],
  SP1: [TOP_FOUR, BOTTOM_THREE],
  CL: [
    { after: 8, text: "The top eight go straight to the round of 16." },
    { after: 24, text: "Places 9 to 24 meet in the play-offs, and the rest are out." },
  ],
};

const COMPETITIONS = [["E0", "Premier League"], ["SP1", "La Liga"], ["CL", "Champions League"]];

const signed = (number) => (number > 0 ? `+${number}` : number < 0 ? `−${-number}` : "0");

// [short heading, the same in full, value, only where there is room]
const COLUMNS = [
  ["P", "Played", (row) => row.played],
  ["W", "Won", (row) => row.won, true],
  ["D", "Drawn", (row) => row.drawn, true],
  ["L", "Lost", (row) => row.lost, true],
  ["GF", "Goals for", (row) => row.goals_for, true],
  ["GA", "Goals against", (row) => row.goals_against, true],
  ["GD", "Goal difference", (row) => signed(row.goals_for - row.goals_against)],
  ["Pts", "Points", (row) => row.points],
];

/** A heading: short to look at, in full for a screen reader. */
function renderHeading([short, full, , roomy]) {
  const shown = el("span", null, short);
  shown.setAttribute("aria-hidden", "true");
  const cell = el("th", roomy ? "roomy" : null, shown, spoken(full));
  cell.scope = "col";
  return cell;
}

/** The mark of a favourite, so that the lighter row is not the only sign. */
function star() {
  const mark = el("span", "table-star", "★");
  mark.setAttribute("aria-hidden", "true");
  return mark;
}

function renderRow(row, mine, line, code) {
  const club = el(row.page ? "a" : "span", "club", crest(row.team), el("span", null, row.team, mine ? spoken(", your team") : null), mine ? star() : null);
  if (row.page) {
    club.href = teamAddress(row.page, code);
  }
  const team = el("th", "table-team", club);
  team.scope = "row";
  const classes = [mine ? "table-mine" : null, line ? "table-line" : null].filter(Boolean).join(" ");
  return el("tr", classes, el("td", "table-place", String(row.position)), team,
    ...COLUMNS.map(([, , value, roomy]) => el("td", roomy ? "roomy" : null, String(value(row)))));
}

/** We know the points and the results, not the reason why they differ. */
const deduction = ({ team, deducted }) => `${team} have ${deducted} ${deducted === 1 ? "point" : "points"} fewer than their results alone would give.`;

function renderTable(league, updated) {
  const names = savedTeams() ?? [];
  const lines = LINES[league.code] ?? [];
  const place = el("th", null, spoken("Place"));
  const team = el("th", "table-team", "Team");
  [place, team].forEach((cell) => { cell.scope = "col"; });
  const table = el("table", "table",
    el("thead", null, el("tr", null, place, team, ...COLUMNS.map(renderHeading))),
    el("tbody", null, ...league.rows.map((row, i) =>
      renderRow(row, names.includes(row.team), lines.some(({ after }) => after === i + 1), league.code))));
  table.setAttribute("aria-labelledby", "title");
  const notes = [...lines.map(({ text }) => text), ...league.rows.filter(({ deducted }) => deducted).map(deduction)];
  return el("div", "page table-page", sheet(el("section", "part", table, el("p", "quiet", notes.join(" ")), el("p", "quiet", formatGeneratedAt(updated)))));
}

function markLeague(code) {
  const tabs = [...document.querySelectorAll("#competitions a")];
  tabs.forEach((tab) => (tab.dataset.code === code ? tab.setAttribute("aria-current", "page") : tab.removeAttribute("aria-current")));
  markDrop(tabs, tabs.find((tab) => tab.dataset.code === code));
}

function show(data) {
  const [code, name] = COMPETITIONS.find(([known]) => known === location.hash.slice(1)) ?? COMPETITIONS[0];
  const league = data?.leagues.find((entry) => entry.code === code);
  document.getElementById("title").textContent = `${name} table`;
  document.title = `${name} table · Arbiter`;
  document.getElementById("matches").href = `matches.html#${code}`;
  markLeague(code);
  const [first, second] = league?.rows ?? [];
  openScene(second ? { flags: flagsOf(first.team, second.team) } : {}); // the two at the top
  app.replaceChildren(league ? renderTable(league, data.generated_at)
    : el("div", "page", sheet(el("section", "part", el("p", null, `The ${name} table is missing today. It comes back with the next daily update.`)))));
}

async function start() {
  try {
    const data = await loadData("tables");
    const tabs = document.getElementById("competitions");
    tabs.hidden = false;
    tabs.append(...COMPETITIONS.map(([code, name]) => {
      const tab = el("a", null, name);
      tab.href = `#${code}`;
      tab.dataset.code = code;
      return tab;
    }));
    show(data);
    addEventListener("hashchange", () => {
      show(data);
      scrollTo(0, 0);
    });
  } catch (error) {
    console.error(error);
    app.replaceChildren(renderProblem("The tables could not be loaded. Check your connection and try again."));
  }
}

startScene();
start();
