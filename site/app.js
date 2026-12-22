import { compareBrier, formatDate, groupByDate, roundPercents } from "./format.js";

const appEl = document.getElementById("app");
const updatedAtEl = document.getElementById("updated-at");

let state = {
  data: null,
  selectedCode: null,
};

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) {
    node.className = className;
  }
  if (text !== undefined) {
    node.textContent = text;
  }
  return node;
}

function formatGeneratedAt(isoTimestamp) {
  if (!isoTimestamp) {
    return "";
  }
  const parsed = new Date(isoTimestamp);
  if (Number.isNaN(parsed.getTime())) {
    return `Updated ${isoTimestamp}`;
  }
  const isoDate = parsed.toISOString().slice(0, 10);
  const hh = String(parsed.getUTCHours()).padStart(2, "0");
  const mm = String(parsed.getUTCMinutes()).padStart(2, "0");
  return `Updated ${formatDate(isoDate)} at ${hh}:${mm} UTC`;
}

function pickLeagueFromHash(leagues) {
  const hashCode = window.location.hash.replace(/^#/, "");
  const match = leagues.find((league) => league.code === hashCode);
  return match ? match.code : leagues[0]?.code ?? null;
}

function renderError() {
  const box = el("p", "status");
  box.append("Predictions could not be loaded. Run ");
  box.append(el("code", null, "python3 -m footy.build"));
  box.append(" to generate them.");
  appEl.replaceChildren(box);
}

function renderLeagueSwitch(leagues, selectedCode) {
  const nav = el("nav", "league-switch");
  nav.setAttribute("aria-label", "Leagues");

  for (const league of leagues) {
    const button = el("button", "league-button", league.name);
    button.type = "button";
    button.setAttribute("aria-pressed", String(league.code === selectedCode));
    button.addEventListener("click", () => {
      if (state.selectedCode === league.code) {
        return;
      }
      state.selectedCode = league.code;
      if (window.location.hash !== `#${league.code}`) {
        window.location.hash = `#${league.code}`;
      }
      render({ focusSelected: true });
    });
    nav.append(button);
  }
  return nav;
}

function buildProbSegment(label, percent, modifier) {
  const seg = el("span", `prob-segment prob-segment--${modifier}`, `${label} ${percent}%`);
  seg.style.flexGrow = String(percent);
  seg.style.flexBasis = "0";
  return seg;
}

function renderFixtureItem(fixture) {
  const item = el("li", "fixture-item");

  const head = el("div", "fixture-head");
  const teams = el("p", "fixture-teams", `${fixture.home} vs ${fixture.away}`);
  const timeText = fixture.time ? fixture.time : "Time to be confirmed";
  const timeEl = el("span", "fixture-time", timeText);
  head.append(teams, timeEl);

  const [homePct, drawPct, awayPct] = roundPercents([
    fixture.probs.home,
    fixture.probs.draw,
    fixture.probs.away,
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

  const stats = el("p", "fixture-stats");

  const scoreWrap = el("span");
  scoreWrap.append("Likeliest score: ");
  const scorePct = Math.round(fixture.likely_score.prob * 100);
  scoreWrap.append(
    el(
      "strong",
      null,
      `${fixture.likely_score.home}\u2013${fixture.likely_score.away} (${scorePct}%)`
    )
  );

  const xgWrap = el("span");
  xgWrap.append("Expected goals: ");
  xgWrap.append(
    el(
      "strong",
      null,
      `${fixture.expected_goals.home.toFixed(1)}\u2013${fixture.expected_goals.away.toFixed(1)}`
    )
  );

  stats.append(scoreWrap, xgWrap);
  item.append(head, bar, stats);
  return item;
}

function renderFixturesSection(league) {
  const section = el("section");
  section.setAttribute("aria-labelledby", "fixtures-heading");

  const heading = el("h2", null, "Upcoming fixtures");
  heading.id = "fixtures-heading";
  section.append(heading);

  if (!league.fixtures || league.fixtures.length === 0) {
    section.append(el("p", "empty-message", "No fixtures in the next few days"));
    return section;
  }

  const note = el(
    "p",
    "section-note",
    "Kickoff times are local to the venue. Dates without a kickoff time are provisional and may change. The likeliest exact score can differ from the likeliest match result."
  );
  section.append(note);

  for (const group of groupByDate(league.fixtures)) {
    section.append(el("h3", null, formatDate(group.date)));
    const list = el("ul", "fixture-list");
    for (const fixture of group.fixtures) {
      list.append(renderFixtureItem(fixture));
    }
    section.append(list);
  }

  return section;
}

function renderAccuracyRow(label, metrics) {
  const row = el("tr");
  const th = el("th", null, label);
  th.scope = "row";

  const accuracy = el("td", null, `${(metrics.accuracy * 100).toFixed(1)}%`);
  const brier = el("td", null, metrics.brier.toFixed(3));
  const logLoss = el("td", null, metrics.log_loss.toFixed(3));

  row.append(th, accuracy, brier, logLoss);
  return row;
}

function renderBacktestSection(league) {
  const section = el("section");
  section.setAttribute("aria-labelledby", "accuracy-heading");

  const heading = el("h2", null, "How accurate is it?");
  heading.id = "accuracy-heading";
  section.append(heading);

  const bt = league.backtest;
  if (!bt) {
    section.append(el("p", "empty-message", "Accuracy results are not available yet"));
    return section;
  }

  const scope = el(
    "p",
    "meta",
    `${bt.matches} past matches from ${formatDate(bt.from)} to ${formatDate(bt.to)}.`
  );
  section.append(scope);

  const tableWrap = el("div", "table-wrap");
  const table = el("table", "accuracy-table");

  const thead = el("thead");
  const headerRow = el("tr");
  const headers = ["Source", "Accuracy", "Brier score", "Log loss"];
  for (const title of headers) {
    const th = el("th", null, title);
    th.scope = "col";
    headerRow.append(th);
  }
  thead.append(headerRow);

  const tbody = el("tbody");
  tbody.append(
    renderAccuracyRow("Model", bt.model),
    renderAccuracyRow("Bookmakers", bt.bookmaker),
    renderAccuracyRow("Simple baseline", bt.baseline)
  );

  table.append(thead, tbody);
  tableWrap.append(table);
  section.append(tableWrap);

  const vsBookmaker = compareBrier(bt.model.brier, bt.bookmaker.brier);
  const vsBaseline = compareBrier(bt.model.brier, bt.baseline.brier);
  const summary = el(
    "p",
    "brier-summary",
    `On Brier score, the model (${bt.model.brier.toFixed(3)}) is ${vsBookmaker} the bookmakers (${bt.bookmaker.brier.toFixed(3)}) and ${vsBaseline} the simple baseline (${bt.baseline.brier.toFixed(3)}).`
  );

  const explanation = el(
    "p",
    "accuracy-notes",
    "Accuracy is better higher; Brier score and log loss are better lower. " +
      "Each match above was predicted using only results played before it, and the simple baseline always uses the usual home, draw, and away frequencies."
  );

  const metricNotes = [
    ["Accuracy", "How often the likeliest result happened."],
    [
      "Brier score",
      "How far the chances were from what actually happened. 0 is perfect; giving every result an equal chance scores about 0.667.",
    ],
    [
      "Log loss",
      "Similar, but punishes confident wrong predictions much more. Giving every result an equal chance scores about 1.099.",
    ],
  ];
  const glossary = el("dl", "accuracy-glossary");
  for (const [term, description] of metricNotes) {
    glossary.append(el("dt", null, term), el("dd", null, description));
  }

  section.append(summary, explanation, glossary);
  return section;
}

function render({ focusSelected = false } = {}) {
  const { data, selectedCode } = state;
  if (!data || !Array.isArray(data.leagues) || data.leagues.length === 0) {
    renderError();
    return;
  }

  updatedAtEl.textContent = formatGeneratedAt(data.generated_at);

  const activeLeague =
    data.leagues.find((league) => league.code === selectedCode) ?? data.leagues[0];

  const nav = renderLeagueSwitch(data.leagues, activeLeague.code);
  const fragment = document.createDocumentFragment();
  fragment.append(
    nav,
    renderFixturesSection(activeLeague),
    renderBacktestSection(activeLeague)
  );
  appEl.replaceChildren(fragment);

  if (focusSelected) {
    const selectedButton = nav.querySelector('button[aria-pressed="true"]');
    selectedButton?.focus({ preventScroll: true });
  }
}

async function init() {
  try {
    const response = await fetch("data/predictions.json", { cache: "no-store" });
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }
    const data = await response.json();
    if (!data || !Array.isArray(data.leagues) || data.leagues.length === 0) {
      throw new Error("Invalid predictions payload");
    }

    state.data = data;
    state.selectedCode = pickLeagueFromHash(data.leagues);
    render();
  } catch {
    renderError();
  }
}

window.addEventListener("hashchange", () => {
  if (!state.data) {
    return;
  }
  const nextCode = pickLeagueFromHash(state.data.leagues);
  if (nextCode && nextCode !== state.selectedCode) {
    state.selectedCode = nextCode;
    render();
  }
});

init();
