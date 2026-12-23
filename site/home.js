import { el, loadData, matchAddress, renderFlag, renderFooter, renderProblem } from "./dom.js";
import { compareBrier, formatDate, formatGeneratedAt, groupByDate, kickoffInIndia } from "./format.js";

const app = document.getElementById("app");
const DAYS_SHOWN = 3; // later match days are one tap away, so the page stays short

/** The side less likely to win: the one whose plan is the more interesting read. */
const underdog = ({ home, away, probs }) => (probs.home <= probs.away ? home : away);

const invitation = (fixture) => `How ${underdog(fixture)} can win this`;

/** One match: when, the flag, the likely score, both approaches and a way in. */
function renderMatch(fixture) {
  const { home, away } = fixture.likely_score;
  const plans = [fixture.home, fixture.away].map((name, i) => (fixture.approaches?.[i]
    ? el("div", "card-plan", el("dt", null, name), el("dd", null, fixture.approaches[i])) : null)).filter(Boolean);
  const link = el("a", "card-go", fixture.approaches ? invitation(fixture) : "See the forecast");
  link.href = matchAddress(fixture.id);
  link.setAttribute("aria-label", `${link.textContent}: ${fixture.home} v ${fixture.away}`);
  return el("li", "card",
    el("div", "card-head", el("p", null, fixture.kickoff.time ? `${fixture.kickoff.time} IST` : "Time to come"),
      el("p", "card-score", el("span", "card-score-label", "Likely score"), el("strong", null, `${home}–${away}`))),
    renderFlag(fixture),
    el("div", "card-body",
      el("p", "card-teaser", fixture.teaser ?? fixture.headline ?? "Too few matches to build a game plan from yet, so this one has the forecast only."),
      plans.length ? el("dl", "card-plans", ...plans) : null,
      link));
}

function renderDays(league) {
  if (!league.fixtures.length) {
    return [el("p", "status", `No ${league.name} matches in the next two weeks. New ones appear here as soon as they are close.`)];
  }
  const matches = league.fixtures.map((fixture) => {
    const kickoff = kickoffInIndia(league.code, fixture.date, fixture.time);
    return { ...fixture, kickoff, date: kickoff.date };
  });
  matches.sort((a, b) => `${a.date} ${a.kickoff.time ?? "~"}`.localeCompare(`${b.date} ${b.kickoff.time ?? "~"}`));
  const days = groupByDate(matches).map(({ date, fixtures }) => el("section", "day",
    el("h2", "day-title", formatDate(date).replace(/ \d{4}$/, "")),
    el("ul", "cards", ...fixtures.map(renderMatch))));
  const later = days.splice(DAYS_SHOWN);
  if (later.length) {
    const count = later.reduce((sum, day) => sum + day.querySelectorAll(".card").length, 0);
    days.push(el("details", "later", el("summary", null, `Show ${count} later ${count === 1 ? "match" : "matches"}`), ...later));
  }
  return days;
}

/** The closest of the next ten matches, shown large. */
function renderFeature(league) {
  const gap = ({ probs }) => Math.abs(probs.home - probs.away);
  const next = league.fixtures.filter((fixture) => fixture.approaches).slice(0, 10);
  if (!next.length) {
    return null;
  }
  const fixture = next.reduce((best, other) => (gap(other) < gap(best) ? other : best));
  const { home, away } = fixture.likely_score;
  const kickoff = kickoffInIndia(league.code, fixture.date, fixture.time);
  const card = el("a", "feature",
    renderFlag(fixture, { large: true }),
    el("div", "feature-side",
      el("p", "feature-when", `The closest call coming up. ${formatDate(kickoff.date).replace(/ \d{4}$/, "")}${kickoff.time ? `, ${kickoff.time} IST` : ""}`),
      el("p", "score", el("span", "visually-hidden", "Likely score "), `${home}–${away}`),
      el("p", "feature-headline", fixture.teaser ?? fixture.headline),
      el("p", "feature-go", invitation(fixture))));
  card.href = matchAddress(fixture.id);
  return card;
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
  section.append(el("p", null,
    "An exact score is a long shot: even the likeliest one usually has about a one in ten chance. Read the score as the shape of the match, not a promise."));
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
  app.replaceChildren(
    el("div", "intro",
      el("h1", null, "A game plan for both sides of every match"),
      el("p", null, "What went wrong in the last ten, what to do about it against this opponent, and who should play. The taller a stripe, the likelier that result."),
      el("p", "updated", formatGeneratedAt(data.generated_at))),
    ...[renderFeature(league)].filter(Boolean),
    ...renderDays(league),
    renderAccuracy(league));
}

async function start() {
  renderFooter(document.getElementById("footer"));
  try {
    const data = await loadData("home");
    if (!data) {
      throw new Error("home.json is missing");
    }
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
