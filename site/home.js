import { el, loadData, matchAddress, renderFlag, renderFooter, renderProblem } from "./dom.js";
import { compareBrier, formatDate, formatGeneratedAt, groupByDate, kickoffInIndia, matchId } from "./format.js";

const app = document.getElementById("app");

/** One match: the flag, the likely score, and what the match should turn on. */
function renderMatch(league, fixture, plans) {
  const { home, away } = fixture.likely_score;
  const plan = plans.get(matchId(league.code, fixture.home, fixture.away));
  const score = el("p", "card-score", el("span", "visually-hidden", "Likely score "), `${home}–${away}`);
  const text = el("div", "card-text",
    el("p", "card-headline", plan?.headline ?? "No game plan for this one yet: too few matches to go on."),
    el("p", "card-more", plan ? "Plans, lineups and last ten matches" : "Chances and last ten matches"));
  const card = el("a", "card", el("div", "card-top", renderFlag(fixture),
    el("div", "card-side", el("p", "card-time", fixture.kickoff.time ? `${fixture.kickoff.time} IST` : "Time to come"), score)), text);
  card.href = matchAddress(league.code, fixture);
  card.setAttribute("aria-label", `${fixture.home} v ${fixture.away}. Likely score ${home}–${away}. ${plan?.headline ?? ""}`);
  return el("li", null, card);
}

function renderDays(league, plans) {
  if (!league.fixtures.length) {
    return [el("p", "status", `No ${league.name} matches in the next two weeks. New ones appear here as soon as they are close.`)];
  }
  const matches = league.fixtures.map((fixture) => {
    const kickoff = kickoffInIndia(league.code, fixture.date, fixture.time);
    return { ...fixture, kickoff, date: kickoff.date };
  });
  matches.sort((a, b) => `${a.date} ${a.kickoff.time ?? "~"}`.localeCompare(`${b.date} ${b.kickoff.time ?? "~"}`));
  return groupByDate(matches).map(({ date, fixtures }) => el("section", "day",
    el("h2", "day-title", formatDate(date).replace(/ \d{4}$/, "")),
    el("ul", "cards", ...fixtures.map((fixture) => renderMatch(league, fixture, plans)))));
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

function show(data, plans, code) {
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
      el("h1", null, `${league.name}: what to expect, and what each side should do about it`),
      el("p", null, "Stripe height is the chance of each result. The score is the likeliest one for the likeliest result."),
      el("p", "updated", formatGeneratedAt(data.generated_at))),
    ...renderDays(league, plans),
    renderAccuracy(league));
}

async function start() {
  renderFooter(document.getElementById("footer"));
  try {
    const [data, gameplans] = await Promise.all([loadData("predictions"), loadData("gameplans", { optional: true })]);
    const plans = new Map((gameplans?.plans ?? []).map((plan) => [plan.id, plan]));
    document.getElementById("competitions").append(...data.leagues.map((league) => {
      const tab = el("a", null, league.name);
      tab.href = `#${league.code}`;
      tab.dataset.code = league.code;
      return tab;
    }));
    const update = () => show(data, plans, location.hash.slice(1));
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
