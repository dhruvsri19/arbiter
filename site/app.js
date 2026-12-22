import {
  el,
  renderCommandMessage,
  renderPredictionStats,
  renderProbBar,
  renderTableWrap,
} from "./dom.js";
import {
  actualResultChance,
  compareBrier,
  formatDate,
  formatFormResult,
  formatGeneratedAt,
  formatShortDate,
  formatVenue,
  groupByDate,
} from "./format.js";

const appEl = document.getElementById("app");
const updatedAtEl = document.getElementById("updated-at");

let state = {
  data: null,
  selectedCode: null,
  previewIds: new Map(),
};

function pickLeagueFromHash(leagues) {
  const hashCode = window.location.hash.replace(/^#/, "");
  const match = leagues.find((league) => league.code === hashCode);
  return match ? match.code : leagues[0]?.code ?? null;
}

function renderError() {
  appEl.replaceChildren(
    renderCommandMessage(
      "Predictions could not be loaded. Run ",
      "python3 -m footy.build",
      " to generate them."
    )
  );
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

function resultBadgeModifier(result) {
  if (result === "W") {
    return "win";
  }
  if (result === "D") {
    return "draw";
  }
  if (result === "L") {
    return "loss";
  }
  return "draw";
}

function renderTeamFormList(teamName, matches) {
  const block = el("div", "form-block");
  block.append(el("h4", "details-heading", `${teamName} recent form`));

  if (!Array.isArray(matches) || matches.length === 0) {
    block.append(el("p", "details-empty", "No earlier matches in our data"));
    return block;
  }

  const list = el("ul", "form-list");
  for (const match of matches) {
    const item = el("li", "form-item");

    const badge = el(
      "span",
      `badge badge--${resultBadgeModifier(match.result)}`,
      formatFormResult(match.result)
    );
    const score = el(
      "strong",
      "form-score",
      `${match.goals_for}\u2013${match.goals_against}`
    );
    const details = el(
      "span",
      "form-match",
      `${formatVenue(match.venue)} vs ${match.opponent}`
    );
    const date = el("span", "form-date", formatShortDate(match.date));

    item.append(badge, score, details, date);
    list.append(item);
  }
  block.append(list);
  return block;
}

function renderHeadToHeadList(meetings) {
  const block = el("div", "form-block");
  block.append(el("h4", "details-heading", "Head-to-head"));

  if (!Array.isArray(meetings) || meetings.length === 0) {
    block.append(el("p", "details-empty", "No earlier matches in our data"));
    return block;
  }

  const list = el("ul", "form-list");
  for (const meeting of meetings) {
    const item = el("li", "form-item");
    const scoreline = el(
      "span",
      "form-match",
      `${meeting.home} ${meeting.home_goals}\u2013${meeting.away_goals} ${meeting.away}`
    );
    const date = el("span", "form-date", formatShortDate(meeting.date));
    item.append(scoreline, date);
    list.append(item);
  }
  block.append(list);
  return block;
}

function renderFixtureDetails(fixture) {
  const hasForm = fixture.form !== undefined && fixture.form !== null;
  const hasH2H = fixture.head_to_head !== undefined && fixture.head_to_head !== null;
  if (!hasForm && !hasH2H) {
    return null;
  }

  const details = el("details", "fixture-details");
  details.append(el("summary", null, "Recent form and head-to-head"));

  const body = el("div", "fixture-details-body");
  if (hasForm) {
    body.append(
      renderTeamFormList(fixture.home, fixture.form.home),
      renderTeamFormList(fixture.away, fixture.form.away)
    );
  }
  if (hasH2H) {
    body.append(renderHeadToHeadList(fixture.head_to_head));
  }

  details.append(body);
  return details;
}

function renderFixtureItem(fixture) {
  const item = el("li", "fixture-item");

  const head = el("div", "fixture-head");
  const teams = el("p", "fixture-teams", `${fixture.home} vs ${fixture.away}`);
  const timeText = fixture.time ? fixture.time : "Time to be confirmed";
  const timeEl = el("span", "fixture-time", timeText);
  head.append(teams, timeEl);

  const bar = renderProbBar(fixture.probs);
  const stats = renderPredictionStats(fixture.likely_score, fixture.expected_goals);

  item.append(head, bar, stats);

  if (Array.isArray(fixture.no_domestic_results) && fixture.no_domestic_results.length > 0) {
    item.append(
      el("p", "meta", `Less certain: we have no domestic results for ${fixture.no_domestic_results.join(" or ")}.`)
    );
  }

  const previewId = state.previewIds.get(
    [fixture.date, fixture.home, fixture.away].join("|")
  );
  if (previewId) {
    const line = el("p", "preview-link");
    const link = el("a", null, "Lineups and tactics");
    link.href = `report.html?match=${encodeURIComponent(previewId)}`;
    link.setAttribute("aria-label", `Lineups and tactics for ${fixture.home} vs ${fixture.away}`);
    line.append(link);
    item.append(line);
  }

  const details = renderFixtureDetails(fixture);
  if (details) {
    item.append(details);
  }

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
    `${league.code === "CL" ? "Kickoff times are Central European Time." : "Kickoff times are local to the venue."} Dates without a kickoff time are provisional and may change. The likeliest exact score can differ from the likeliest match result.`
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

function renderTrackRecordSection(league) {
  const tr = league.track_record;
  if (!tr) {
    return null;
  }

  const section = el("section");
  section.setAttribute("aria-labelledby", "track-record-heading");

  const heading = el("h2", null, "Track record");
  heading.id = "track-record-heading";
  section.append(heading);

  section.append(
    el(
      "p",
      "section-note",
      "Predictions saved before match day and scored afterwards. They are never edited."
    )
  );

  const recorded = tr.recorded ?? 0;
  const scored = tr.scored ?? 0;
  const sinceText = tr.since ? ` since ${formatDate(tr.since)}` : "";

  if (scored === 0) {
    const countText =
      recorded > 0
        ? `${recorded} ${recorded === 1 ? "prediction" : "predictions"} saved${sinceText}, 0 scored.`
        : "0 predictions saved, 0 scored.";
    section.append(el("p", "meta", countText));
    section.append(el("p", "empty-message", "Nothing has been scored yet."));
    return section;
  }

  section.append(
    el(
      "p",
      "meta",
      `${recorded} ${recorded === 1 ? "prediction" : "predictions"} saved, ${scored} scored${sinceText}.`
    )
  );

  if (scored < 50) {
    section.append(
      el(
        "p",
        "section-note",
        `Fewer than 50 matches scored (${scored}) \u2014 too few to judge performance yet.`
      )
    );
  }

  if (tr.model) {
    const metricsTable = el("table", "accuracy-table");
    const thead = el("thead");
    const headRow = el("tr");
    for (const label of ["Accuracy", "Brier score", "Log loss"]) {
      const th = el("th", null, label);
      th.scope = "col";
      headRow.append(th);
    }
    thead.append(headRow);

    const tbody = el("tbody");
    const row = el("tr");
    row.append(
      el("td", null, `${(tr.model.accuracy * 100).toFixed(1)}%`),
      el("td", null, tr.model.brier.toFixed(3)),
      el("td", null, tr.model.log_loss.toFixed(3))
    );
    tbody.append(row);
    metricsTable.append(thead, tbody);
    section.append(renderTableWrap(metricsTable, "Track record model accuracy"));
  }

  if (Array.isArray(tr.recent) && tr.recent.length > 0) {
    section.append(el("h3", null, "Recent scored matches"));

    const table = el("table", "accuracy-table data-table");
    const thead = el("thead");
    const headRow = el("tr");
    for (const label of ["Date", "Match", "Chance given to result", "Final score"]) {
      const th = el("th", null, label);
      th.scope = "col";
      headRow.append(th);
    }
    thead.append(headRow);

    const tbody = el("tbody");
    for (const match of tr.recent) {
      const row = el("tr");
      const chance = actualResultChance(match);
      const chanceText = chance !== null ? `${Math.round(chance * 100)}%` : "\u2014";
      row.append(
        el("td", null, formatShortDate(match.date)),
        el("td", null, `${match.home} vs ${match.away}`),
        el("td", null, chanceText),
        el("td", null, `${match.home_goals}\u2013${match.away_goals}`)
      );
      tbody.append(row);
    }
    table.append(thead, tbody);
    section.append(renderTableWrap(table, "Recent scored matches"));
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
    ...(bt.bookmaker ? [renderAccuracyRow("Bookmakers", bt.bookmaker)] : []),
    renderAccuracyRow("Simple baseline", bt.baseline)
  );

  table.append(thead, tbody);
  section.append(renderTableWrap(table, "Backtest accuracy comparison"));

  const vsBaseline = compareBrier(bt.model.brier, bt.baseline.brier);
  const summary = el(
    "p",
    "brier-summary",
    `On Brier score, the model (${bt.model.brier.toFixed(3)}) is ` +
      (bt.bookmaker
        ? `${compareBrier(bt.model.brier, bt.bookmaker.brier)} the bookmakers (${bt.bookmaker.brier.toFixed(3)}) and `
        : "") +
      `${vsBaseline} the simple baseline (${bt.baseline.brier.toFixed(3)}).` +
      (bt.bookmaker ? "" : " We have no free bookmaker odds to compare with here.")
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
  fragment.append(nav, renderFixturesSection(activeLeague));

  const trackRecordSection = renderTrackRecordSection(activeLeague);
  if (trackRecordSection) {
    fragment.append(trackRecordSection);
  }

  fragment.append(renderBacktestSection(activeLeague));
  appEl.replaceChildren(fragment);

  if (focusSelected) {
    const selectedButton = nav.querySelector('button[aria-pressed="true"]');
    selectedButton?.focus({ preventScroll: true });
  }
}

// The example report is only on computers that have its lineup data.
async function showExampleLink() {
  try {
    const response = await fetch("data/report.json", { method: "HEAD" });
    document.getElementById("example-link").hidden = !response.ok;
  } catch {
    // Leave the link hidden.
  }
}

// Previews are an extra: without them the predictions still work.
async function loadPreviewIds() {
  try {
    const response = await fetch("data/previews.json", { cache: "no-store" });
    const { previews } = await response.json();
    return new Map(
      previews.map((p) => [[p.match.date, p.match.home, p.match.away].join("|"), p.id])
    );
  } catch {
    return new Map();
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

    state.previewIds = await loadPreviewIds();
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
showExampleLink();
