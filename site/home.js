import { el, loadData, matchAddress, paintField, percentsOf, renderFace, renderFooter, renderHero, renderProblem } from "./dom.js";
import { compareBrier, formatDate, formatGeneratedAt, groupByDate, kickoffInIndia } from "./format.js";

const app = document.getElementById("app");
const DAYS_SHOWN = 3; // later match days are one tap away, so the page stays short
const NO_PLAN = "The forecast and both teams' recent matches. No game plan for this one yet.";

/** The question a match asks, and the fact behind it. Some matches have only the fact, or neither. */
function renderQuestion(fixture, heading) {
  return el("div", "ask",
    fixture.question ? el(heading, "question", fixture.question) : null,
    el("p", "headline", fixture.headline ?? NO_PLAN));
}

/** One match, as one link: when, the chances, and why to look inside. */
function renderCard(fixture) {
  const percents = percentsOf(fixture);
  const { time } = fixture.kickoff;
  const when = el("span", "when", el("span", time ? "when-time" : "when-time when-time--unknown", time ?? "Time to come"),
    time ? el("span", "when-date", "IST") : null);
  const card = el("a", "card", renderFace(fixture, percents, when), renderQuestion(fixture, "h3"), el("span", "card-go"));
  card.href = matchAddress(fixture.id);
  return el("li", null, paintField(card, fixture, percents));
}

/** The closest of the next ten matches that have a game plan. */
function closestCall(league) {
  const gap = ({ probs }) => Math.abs(probs.home - probs.away);
  const next = league.fixtures.filter((fixture) => fixture.headline).slice(0, 10);
  return next.length ? next.reduce((best, other) => (gap(other) < gap(best) ? other : best)) : null;
}

function renderFeature(league, fixture) {
  const go = el("a", "button", "Step inside the match");
  go.href = matchAddress(fixture.id);
  go.setAttribute("aria-label", `Step inside the match: ${fixture.home} v ${fixture.away}`);
  return renderHero(fixture, kickoffInIndia(league.code, fixture.date, fixture.time), "The closest call coming up",
    renderQuestion(fixture, "h2"), go);
}

function renderDays(league, feature) {
  if (!league.fixtures.length) {
    return [el("p", "status", `No ${league.name} matches in the next two weeks. New ones appear here as soon as they are close.`)];
  }
  const matches = league.fixtures.filter((fixture) => fixture !== feature).map((fixture) => {
    const kickoff = kickoffInIndia(league.code, fixture.date, fixture.time);
    return { ...fixture, kickoff, date: kickoff.date };
  });
  matches.sort((a, b) => `${a.date} ${a.kickoff.time ?? "~"}`.localeCompare(`${b.date} ${b.kickoff.time ?? "~"}`));
  const days = groupByDate(matches).map(({ date, fixtures }) => el("section", "day",
    el("h2", null, formatDate(date).replace(/ \d{4}$/, "")),
    el("ul", "cards", ...fixtures.map(renderCard))));
  const later = days.splice(DAYS_SHOWN);
  if (later.length) {
    const count = later.reduce((sum, day) => sum + day.querySelectorAll(".card").length, 0);
    days.push(el("details", "later", el("summary", "button button--quiet", `Show ${count} later ${count === 1 ? "match" : "matches"}`), ...later));
  }
  return days;
}

/** How good the forecasts are, on past matches they had not seen. */
function renderAccuracy(league) {
  const test = league.backtest;
  const recorded = league.track_record;
  const section = el("section", "accuracy", el("h2", null, "How far to trust the forecasts"));
  if (test) {
    const share = (metrics) => `${(metrics.accuracy * 100).toFixed(1)}%`;
    section.append(el("p", null,
      `Replayed over ${test.matches} past ${league.name} matches, using only what was known before each one, the likeliest result came true in ${share(test.model)} of them. ` +
      (test.bookmaker
        ? `The bookmakers managed ${share(test.bookmaker)}, and their chances were ${compareBrier(test.bookmaker.brier, test.model.brier)} ours overall.`
        : `Always picking from how often each result happens gets ${share(test.baseline)}.`)));
  }
  section.append(el("p", null, recorded?.scored
    ? `Of ${recorded.scored} forecasts written down before kickoff and since played, ${Math.round(recorded.model.accuracy * 100)}% had the right result.`
    : "Every forecast is written down before kickoff and never edited. The first results will be counted here once they are played."));
  return section;
}

function show(data, code) {
  const league = data.leagues.find((entry) => entry.code === code) ?? data.leagues[0];
  document.querySelectorAll("#competitions a").forEach((tab) => {
    if (tab.dataset.code === league.code) {
      tab.setAttribute("aria-current", "page");
    } else {
      tab.removeAttribute("aria-current");
    }
  });
  const feature = closestCall(league);
  app.replaceChildren(
    el("h1", "visually-hidden", `Upcoming ${league.name} matches`),
    ...(feature ? [renderFeature(league, feature)] : []),
    el("div", "page", ...renderDays(league, feature), renderAccuracy(league)));
}

async function start() {
  renderFooter(document.getElementById("footer"));
  try {
    const data = await loadData("home");
    if (!data) {
      throw new Error("home.json is missing");
    }
    document.getElementById("updated").textContent = formatGeneratedAt(data.generated_at);
    document.getElementById("competitions").append(...data.leagues.map((league) => {
      const tab = el("a", null, league.name);
      tab.href = `#${league.code}`;
      tab.dataset.code = league.code;
      return tab;
    }));
    const update = () => show(data, location.hash.slice(1));
    addEventListener("hashchange", () => {
      update();
      scrollTo(0, 0);
    });
    update();
  } catch (error) {
    console.error(error);
    app.replaceChildren(renderProblem("The forecasts could not be loaded. Check your connection and try again."));
  }
}

start();
