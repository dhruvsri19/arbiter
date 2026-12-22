import {
  el,
  outcomePercents,
  renderCommandMessage,
  renderOutcomes,
  renderPill,
  renderTableWrap,
  renderVersus,
  teamLabel,
} from "./dom.js";
import {
  actualResultChance,
  compareBrier,
  formatDate,
  formatShortDate,
  groupByDate,
} from "./format.js";

const DETAIL_ID = "match-detail";
const NO_MATCHES = "No earlier matches in our data";

const appEl = document.getElementById("app");
const tabsEl = document.getElementById("tabs");
// Wide screens show the chosen match beside the list, narrow ones under its row.
const wideScreen = window.matchMedia("(min-width: 960px)");

const state = {
  leagues: [],
  generatedAt: "",
  previewIds: new Map(),
  league: null,
  chosen: null, // the fixture the visitor picked, if any
  rows: new Map(), // fixture -> its button
  sideCard: null,
};

// --- Text helpers: missing data becomes a dash or a plain phrase -------------

const isNumber = Number.isFinite;
const isDate = (value) => /^\d{4}-\d{2}-\d{2}$/.test(value ?? "");
const percent = (share, digits = 0) => `${(share * 100).toFixed(digits)}%`;
const shortDate = (date) => (isDate(date) ? formatShortDate(date) : "Date unknown");
const matchKey = (match) => [match.date, match.home, match.away].join("|");

function scoreText(home, away) {
  return isNumber(home) && isNumber(away) ? `${home}\u2013${away}` : "Score unknown";
}

/** "Saturday 26 December", with the year only when it is not the current one. */
function dayTitle(date) {
  if (!isDate(date)) {
    return "Date to be confirmed";
  }
  const isThisYear = date.slice(0, 4) === String(state.generatedAt).slice(0, 4);
  return isThisYear ? formatDate(date).replace(/ \d+$/, "") : formatDate(date);
}

/** "Updated 22 Dec, 18:03 UTC" */
function updatedText(timestamp) {
  const time = new Date(timestamp || NaN);
  if (Number.isNaN(time.getTime())) {
    return "";
  }
  const iso = time.toISOString();
  const dayAndMonth = formatShortDate(iso.slice(0, 10)).replace(/ \d+$/, "");
  return `Updated ${dayAndMonth}, ${iso.slice(11, 16)} UTC`;
}

function hasChances(fixture) {
  const { home, draw, away } = fixture.probs ?? {};
  return [home, draw, away].every(isNumber);
}

/** A padded card with a little space above it. */
function renderCard(...content) {
  const card = el("div", "card card-pad");
  card.append(...content);
  const block = el("div", "results");
  block.append(card);
  return block;
}

// --- Address: #CODE or #CODE/<home>/<away> -----------------------------------

function readAddress() {
  let parts = [];
  try {
    parts = window.location.hash.slice(1).split("/").map(decodeURIComponent);
  } catch {
    // A malformed address opens the first competition.
  }
  const [code, home, away] = parts;
  const league = state.leagues.find((item) => item.code === code) ?? state.leagues[0];
  const chosen = league.fixtures.find((f) => f.home === home && f.away === away) ?? null;
  return { league, chosen };
}

function addressOf(league, fixture) {
  const parts = fixture ? [league.code, fixture.home, fixture.away] : [league.code];
  return `#${parts.map(encodeURIComponent).join("/")}`;
}

// --- One match in detail -----------------------------------------------------

function renderFact(label, value) {
  const fact = el("div", "fact");
  fact.append(el("dt", null, label), value);
  return fact;
}

function renderFormFact(team, matches) {
  const results = matches.slice(0, 5).map((m) => m.result).filter((r) => ["W", "D", "L"].includes(r));
  if (results.length === 0) {
    return renderFact(`${team} form`, el("dd", null, NO_MATCHES));
  }
  const pills = el("dd", "pills");
  pills.append(...results.map(renderPill));
  return renderFact(`${team} form, latest first`, pills);
}

function renderFacts(fixture, form) {
  const facts = el("dl", "facts");
  const { likely_score: likely, expected_goals: goals } = fixture;
  if (isNumber(likely?.prob)) {
    facts.append(renderFact(`Chance of ${scoreText(likely.home, likely.away)}`, el("dd", null, percent(likely.prob))));
  }
  facts.append(renderFormFact(fixture.home, form.home), renderFormFact(fixture.away, form.away));
  if (isNumber(goals?.home) && isNumber(goals?.away)) {
    facts.append(renderFact("Expected goals", el("dd", null, `${goals.home.toFixed(1)}\u2013${goals.away.toFixed(1)}`)));
  }
  return facts;
}

function renderFormResult(match) {
  const row = el("li", "result");
  const venue = { H: " (home)", A: " (away)" }[match.venue] ?? "";
  row.append(
    renderPill(match.result ?? "?"),
    el("span", null, `${match.opponent ?? "Unknown team"}${venue}`),
    el("span", "nowrap", scoreText(match.goals_for, match.goals_against)),
    el("span", "result-date nowrap", shortDate(match.date))
  );
  return row;
}

function renderMeeting(match) {
  const row = el("li", "result result--plain");
  row.append(
    el("span", null, `${match.home} ${scoreText(match.home_goals, match.away_goals)} ${match.away}`),
    el("span", "result-date nowrap", shortDate(match.date))
  );
  return row;
}

function renderResults(title, matches, renderRow) {
  const block = document.createDocumentFragment();
  block.append(el("h4", "results-title", title));
  if (matches.length === 0) {
    block.append(el("p", "muted", NO_MATCHES));
    return block;
  }
  const list = el("ul", "results");
  list.append(...matches.map(renderRow));
  block.append(list);
  return block;
}

function renderHistory(fixture, form) {
  const history = el("details", "more");
  history.append(
    el("summary", null, "Recent matches and head-to-head"),
    renderResults(`${fixture.home}: recent matches`, form.home.slice(0, 10), renderFormResult),
    renderResults(`${fixture.away}: recent matches`, form.away.slice(0, 10), renderFormResult),
    renderResults("Head-to-head", fixture.head_to_head ?? [], renderMeeting)
  );
  return history;
}

function renderDetail(fixture) {
  const { home, away, likely_score: likely } = fixture;
  const form = { home: fixture.form?.home ?? [], away: fixture.form?.away ?? [] };
  const hasScore = isNumber(likely?.home) && isNumber(likely?.away);

  const detail = el("div", "detail card-pad");
  detail.id = DETAIL_ID;
  detail.append(
    el("h3", "visually-hidden", `${home} v ${away}`),
    renderVersus(home, away, hasScore ? likely : { home: "", away: "" }, hasScore ? "Likeliest score" : "No score yet"),
    hasChances(fixture)
      ? renderOutcomes(home, away, fixture.probs)
      : el("p", "warning", "We have no chances for this match yet.")
  );

  const unknown = fixture.no_domestic_results ?? [];
  if (unknown.length > 0) {
    detail.append(el("p", "warning", `Less certain: we have no domestic results for ${unknown.join(" or ")}.`));
  }
  detail.append(renderFacts(fixture, form), renderHistory(fixture, form));

  const previewId = state.previewIds.get(matchKey(fixture));
  if (previewId) {
    const link = el("a", "button", "Lineups and tactics");
    link.href = `report.html?match=${encodeURIComponent(previewId)}`;
    detail.append(link);
  }
  return detail;
}

/** Show the chosen match in the one place that suits the screen. */
function updateDetail() {
  document.getElementById(DETAIL_ID)?.remove();
  const firstOnWide = wideScreen.matches ? state.league.fixtures[0] : null;
  const shown = state.chosen ?? firstOnWide;
  for (const [fixture, row] of state.rows) {
    row.setAttribute("aria-expanded", String(fixture === shown));
    row.removeAttribute("aria-controls");
  }
  if (!shown) {
    return;
  }
  const row = state.rows.get(shown);
  row.setAttribute("aria-controls", DETAIL_ID);
  if (wideScreen.matches) {
    state.sideCard.append(renderDetail(shown));
  } else {
    row.after(renderDetail(shown));
  }
}

function chooseMatch(fixture) {
  const closing = !wideScreen.matches && state.chosen === fixture;
  state.chosen = closing ? null : fixture;
  window.history.replaceState(null, "", addressOf(state.league, state.chosen));

  // Closing a detail higher up must not move the row the visitor just pressed.
  const row = state.rows.get(fixture);
  const before = row.getBoundingClientRect().top;
  updateDetail();
  const moved = row.getBoundingClientRect().top - before;
  window.scrollBy({ top: moved, behavior: "instant" });
}

// --- Match list --------------------------------------------------------------

function rowName(fixture) {
  const { home, away, time } = fixture;
  const start = `${home} v ${away}, ${time || "time to be confirmed"}`;
  if (!hasChances(fixture)) {
    return `${start}. No chances yet`;
  }
  const { percents } = outcomePercents(fixture.probs);
  return `${start}. ${home} win ${percents[0]}%, draw ${percents[1]}%, ${away} win ${percents[2]}%`;
}

function renderOdds(fixture) {
  const { percents, top } = hasChances(fixture) ? outcomePercents(fixture.probs) : { percents: [null, null, null] };
  const odds = el("span", "odds");
  odds.append(
    ...percents.map((value, index) =>
      el("span", index === top ? "odd is-top" : "odd", value === null ? "\u2013" : `${value}%`)
    )
  );
  return odds;
}

function renderMatch(fixture) {
  const row = el("button", "match-row");
  row.type = "button";
  row.setAttribute("aria-label", rowName(fixture));
  const teams = el("span", "match-teams");
  teams.append(teamLabel(fixture.home), teamLabel(fixture.away));
  row.append(el("span", "match-time", fixture.time || "TBC"), teams, renderOdds(fixture));
  row.addEventListener("click", () => chooseMatch(fixture));
  state.rows.set(fixture, row);

  const item = el("li", "match");
  item.append(row);
  return item;
}

function renderDay({ date, fixtures }) {
  const labels = el("p", "day-labels");
  labels.setAttribute("aria-hidden", "true"); // each row says these in words
  labels.append(...["Home", "Draw", "Away"].map((label) => el("span", null, label)));
  const header = el("div", "day");
  header.append(el("h2", "day-title", dayTitle(date)), labels);

  const list = el("ul");
  list.append(...fixtures.map(renderMatch));
  const card = el("section", "card");
  card.append(header, list);
  return card;
}

function renderMatches(league) {
  if (league.fixtures.length === 0) {
    return renderCard(el("p", "status", "No upcoming fixtures in the next few days."));
  }
  const days = el("div");
  days.append(
    ...groupByDate(league.fixtures).map(renderDay),
    el(
      "p",
      "note",
      "Dates without a kick-off time (TBC) are provisional and may change. " +
        "The likeliest exact score can differ from the likeliest result."
    )
  );
  state.sideCard = el("div", "card");
  const side = el("aside", "side");
  side.setAttribute("aria-label", "Chosen match");
  side.append(state.sideCard);

  const layout = el("div", "layout");
  layout.append(days, side);
  return layout;
}

// --- Accuracy and track record -----------------------------------------------

function renderSection(title, note) {
  const section = el("section", "section");
  section.append(el("h2", "section-title", title), el("p", "section-note", note));
  return section;
}

/** Metrics are usable only when all three numbers are there. */
function isComplete(metrics) {
  return [metrics?.accuracy, metrics?.brier, metrics?.log_loss].every(isNumber);
}

const metricCells = (metrics) => [
  percent(metrics.accuracy, 1),
  metrics.brier.toFixed(3),
  metrics.log_loss.toFixed(3),
];

function renderStats(stats) {
  const block = el("div", "stats");
  for (const [value, label] of stats) {
    const stat = el("p");
    stat.append(el("span", "stat-value", value), el("span", "stat-label", label));
    block.append(stat);
  }
  return block;
}

/** The first cell of each row is its header. */
function renderTable(label, headings, rows) {
  const table = el("table", "table");
  const head = el("tr");
  for (const heading of headings) {
    const cell = el("th", null, heading);
    cell.scope = "col";
    head.append(cell);
  }
  const thead = el("thead");
  thead.append(head);

  const tbody = el("tbody");
  for (const [first, ...rest] of rows) {
    const row = el("tr");
    const header = el("th", null, first);
    header.scope = "row";
    row.append(header, ...rest.map((text) => el("td", null, text)));
    tbody.append(row);
  }
  table.append(thead, tbody);
  return renderTableWrap(table, label);
}

/** Compares the whole percentages on screen, so the words always match them. */
function compareAccuracy(model, other) {
  const difference = Math.round(model.accuracy * 100) - Math.round(other.accuracy * 100);
  if (difference === 0) {
    return "about as often as";
  }
  return difference > 0 ? "more often than" : "less often than";
}

/** "<start> <comparison> the bookmakers and <comparison> the simple baseline." */
function comparisonSentence(start, model, others, compare) {
  const parts = others.map(({ name, metrics }) => `${compare(model, metrics)} the ${name.toLowerCase()}`);
  return `${start} ${parts.join(" and ")}.`;
}

function renderMetricTerms() {
  const terms = el("dl", "terms");
  for (const [term, meaning] of [
    ["Accuracy", "How often the likeliest result happened. Higher is better."],
    [
      "Brier score",
      "How far the chances were from what actually happened. Lower is better: 0 is perfect, and giving every result an equal chance scores about 0.667.",
    ],
    [
      "Log loss",
      "Similar, but punishes confident wrong predictions much more. Lower is better: giving every result an equal chance scores about 1.099.",
    ],
  ]) {
    const entry = el("div");
    entry.append(el("dt", null, term), el("dd", null, meaning));
    terms.append(entry);
  }
  return terms;
}

function renderAccuracyDetails(model, others) {
  const details = el("details", "more");
  details.append(
    el("summary", null, "All scores and what they mean"),
    renderTable(
      "Accuracy on past matches",
      ["Source", "Accuracy", "Brier score", "Log loss"],
      [["Our model", ...metricCells(model)], ...others.map(({ name, metrics }) => [name, ...metricCells(metrics)])]
    )
  );
  const notes = el("div", "results");
  if (others.length > 0) {
    const compare = (a, b) => compareBrier(a.brier, b.brier);
    notes.append(el("p", "prose", comparisonSentence("On Brier score, our model is", model, others, compare)));
  }
  notes.append(
    el(
      "p",
      "prose",
      "Each match was predicted using only results played before it. " +
        "The simple baseline ignores who is playing: it always uses the usual home, draw and away frequencies."
    )
  );
  details.append(notes, renderMetricTerms());
  return details;
}

function renderAccuracy(backtest) {
  const title = "How often is it right?";
  if (!isComplete(backtest?.model)) {
    return renderSection(title, "Accuracy results are not available yet.");
  }
  const { model, bookmaker, baseline } = backtest;
  const others = [
    { name: "Bookmakers", metrics: bookmaker },
    { name: "Simple baseline", metrics: baseline },
  ].filter(({ metrics }) => isComplete(metrics));

  const count = isNumber(backtest.matches) ? `${backtest.matches} past matches` : "past matches";
  const dates = isDate(backtest.from) && isDate(backtest.to)
    ? ` from ${formatShortDate(backtest.from)} to ${formatShortDate(backtest.to)}`
    : "";
  const section = renderSection(title, `How often the likeliest result happened, over ${count}${dates}.`);

  const sentences = [];
  if (others.length > 0) {
    sentences.push(comparisonSentence("Our model was right", model, others, compareAccuracy));
  }
  if (!isComplete(bookmaker)) {
    sentences.push("We have no free bookmaker odds to compare with here.");
  }
  section.append(
    renderCard(
      renderStats([
        [percent(model.accuracy), "Our model"],
        ...others.map(({ name, metrics }) => [percent(metrics.accuracy), name]),
      ]),
      el("p", "prose", sentences.join(" ")),
      renderAccuracyDetails(model, others)
    )
  );
  return section;
}

function renderRecentScored(matches) {
  const rows = matches.map((match) => {
    const chance = actualResultChance(match);
    return [
      `${match.home} v ${match.away}`,
      shortDate(match.date),
      scoreText(match.home_goals, match.away_goals),
      isNumber(chance) ? percent(chance) : "\u2013",
    ];
  });
  return renderTable("Recent scored matches", ["Match", "Date", "Final score", "Chance given to result"], rows);
}

function renderTrackRecord(record) {
  const section = renderSection(
    "Track record",
    "Predictions saved before match day and scored afterwards. They are never edited."
  );
  if (!record) {
    section.append(renderCard(el("p", "prose", "The track record is not available yet.")));
    return section;
  }

  const recorded = record.recorded ?? 0;
  const scored = record.scored ?? 0;
  const since = isDate(record.since) ? ` since ${formatDate(record.since)}` : "";
  const saved = `${recorded} ${recorded === 1 ? "prediction" : "predictions"} saved${since}, ${scored} scored.`;
  if (scored === 0) {
    section.append(renderCard(el("p", "prose", `${saved} Nothing has been scored yet.`)));
    return section;
  }

  const content = [];
  if (isComplete(record.model)) {
    const [accuracy, brier, logLoss] = metricCells(record.model);
    content.push(renderStats([[accuracy, "Accuracy"], [brier, "Brier score"], [logLoss, "Log loss"]]));
  }
  const caution = scored < 50 ? " Fewer than 50 matches scored: too few to judge performance yet." : "";
  content.push(el("p", "prose", saved + caution));
  if (record.recent?.length > 0) {
    content.push(el("h3", "results-title", "Recent scored matches"), renderRecentScored(record.recent));
  }
  section.append(renderCard(...content));
  return section;
}

// --- Page --------------------------------------------------------------------

function renderError() {
  appEl.replaceChildren(
    renderCommandMessage("Predictions could not be loaded. Run ", "python3 -m footy.build", " to generate them.")
  );
}

function renderTabs() {
  for (const league of state.leagues) {
    const tab = el("button", "tab", league.name);
    tab.type = "button";
    tab.addEventListener("click", () => {
      if (state.league !== league) {
        window.history.pushState(null, "", addressOf(league));
        openLeague(league);
        tab.focus({ preventScroll: true }); // Safari does not focus a clicked button
        window.scrollTo({ top: 0, behavior: "instant" });
      }
    });
    tabsEl.append(tab);
  }
  tabsEl.hidden = false;
}

function openLeague(league, chosen = null) {
  state.league = league;
  state.chosen = chosen;
  state.rows.clear();

  document.title = `${league.name} predictions \u2013 Matchday Model`;
  state.leagues.forEach((item, index) => {
    tabsEl.children[index].setAttribute("aria-pressed", String(item === league));
  });
  tabsEl.children[state.leagues.indexOf(league)].scrollIntoView({ block: "nearest", inline: "nearest" });

  const timeZone = league.code === "CL" ? "Central European Time" : "local to the venue";
  appEl.replaceChildren(
    el("h1", "page-title", `${league.name} predictions`),
    el("p", "page-intro", `The chance of each result, worked out from past matches. Kick-off times are ${timeZone}.`),
    renderMatches(league),
    renderAccuracy(league.backtest),
    renderTrackRecord(league.track_record)
  );
  updateDetail();
}

function openAddress() {
  const { league, chosen } = readAddress();
  if (league !== state.league) {
    openLeague(league, chosen);
  } else {
    state.chosen = chosen;
    updateDetail();
  }
  state.rows.get(chosen)?.scrollIntoView({ block: "center", behavior: "instant" });
}

/** Keep only what can be shown: competitions with a code, matches with two teams. */
function cleanLeagues(leagues) {
  return leagues
    .filter((league) => league?.code)
    .map((league) => ({
      ...league,
      name: league.name || league.code,
      fixtures: (league.fixtures ?? []).filter((fixture) => fixture?.home && fixture.away),
    }));
}

async function loadJson(url) {
  const response = await fetch(url, { cache: "no-store" });
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  return response.json();
}

// Previews are an extra: without them the predictions still work.
async function loadPreviewIds() {
  try {
    const { previews } = await loadJson("data/previews.json");
    return new Map(previews.map((preview) => [matchKey(preview.match), preview.id]));
  } catch {
    return new Map();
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

async function init() {
  try {
    const [data, previewIds] = await Promise.all([loadJson("data/predictions.json"), loadPreviewIds()]);
    state.leagues = cleanLeagues(data.leagues);
    if (state.leagues.length === 0) {
      throw new Error("No competitions");
    }
    state.generatedAt = data.generated_at ?? "";
    state.previewIds = previewIds;
  } catch {
    renderError();
    return;
  }
  document.getElementById("updated-at").textContent = updatedText(state.generatedAt);
  renderTabs();
  openAddress();
  window.addEventListener("hashchange", openAddress);
  wideScreen.addEventListener("change", updateDetail);
}

init();
showExampleLink();
