import { el, loadData, matchAddress, paintField, percentsOf, renderFace, renderFooter, renderHero, renderProblem } from "./dom.js";
import { leagueToOpen, matchesOf, openingLabel, savedTeams, saveTeams, teamsByLeague } from "./favourites.js";
import { compareBrier, formatDate, formatGeneratedAt, groupByDate, kickoffInIndia } from "./format.js";
import { askForTeams } from "./picker.js";

const app = document.getElementById("app");
const DAYS_SHOWN = 3; // later match days are one tap away, so the page stays short
const YOURS_SHOWN = 6; // the same for the matches of favourite teams
const NO_PLAN = "The forecast and both teams' recent matches. No game plan for this one yet.";

/** The question a match asks, and the fact behind it. Some matches have only the fact, or neither. */
function renderQuestion(fixture, heading) {
  return el("div", "ask",
    fixture.question ? el(heading, "question", fixture.question) : null,
    el("p", "headline", fixture.headline ?? NO_PLAN));
}

/** "Saturday 26 December 2026" -> "Sat 26 Dec". */
const shortDay = (date) => formatDate(date).split(" ").slice(0, 3).map((part) => part.slice(0, 3)).join(" ");

/** One match, as one link: when, the chances, and why to look inside. withDay is for cards without a day above them. */
function renderCard(fixture, withDay = false) {
  const percents = percentsOf(fixture);
  const { date, time } = fixture.kickoff;
  const note = [time ? "IST" : null, withDay ? shortDay(date) : null].filter(Boolean).join(", ");
  const when = el("span", "when", el("span", time ? "when-time" : "when-time when-time--unknown", time ?? "Time to come"),
    note ? el("span", "when-date", note) : null);
  const card = el("a", "card", renderFace(fixture, percents, when), renderQuestion(fixture, "h3"), el("span", "card-go"));
  card.href = matchAddress(fixture.id);
  return el("li", null, paintField(card, fixture, percents));
}

/** The closest of the next ten matches that have a game plan. */
function closestCall(matches) {
  const gap = ({ probs }) => Math.abs(probs.home - probs.away);
  const next = matches.filter((fixture) => fixture.headline).slice(0, 10);
  return next.length ? next.reduce((best, other) => (gap(other) < gap(best) ? other : best)) : null;
}

function renderFeature(fixture, label) {
  const go = el("a", "button", "Step inside the match");
  go.href = matchAddress(fixture.id);
  go.setAttribute("aria-label", `Step inside the match: ${fixture.home} v ${fixture.away}`);
  return renderHero(fixture, fixture.kickoff, label,
    renderQuestion(fixture, "h2"), go);
}

/** The league's matches in order of kickoff, with date and time as they are in India. */
function inOrder(league) {
  return league.fixtures.map((fixture) => {
    const kickoff = kickoffInIndia(league.code, fixture.date, fixture.time);
    return { ...fixture, kickoff, date: kickoff.date };
  }).sort((a, b) => `${a.date} ${a.kickoff.time ?? "~"}`.localeCompare(`${b.date} ${b.kickoff.time ?? "~"}`));
}

/** What does not fit on a short page, behind a button. */
function renderFold(count, word, ...content) {
  return el("details", "later", el("summary", "button button--quiet", `Show ${count} ${word} ${count === 1 ? "match" : "matches"}`), ...content);
}

/** The other matches of the visitor's teams, below the first one. */
function renderYours(matches) {
  if (!matches.length) {
    return null;
  }
  const cards = (some) => el("ul", "cards", ...some.map((fixture) => renderCard(fixture, true)));
  const more = matches.slice(YOURS_SHOWN);
  return el("section", "day", el("h2", null, "More from your teams"), cards(matches.slice(0, YOURS_SHOWN)),
    more.length ? renderFold(more.length, "more", cards(more)) : null);
}

function renderDays(matches) {
  const days = groupByDate(matches).map(({ date, fixtures }) => el("section", "day",
    el("h2", null, formatDate(date).replace(/ \d{4}$/, "")),
    el("ul", "cards", ...fixtures.map((fixture) => renderCard(fixture)))));
  const later = days.splice(DAYS_SHOWN);
  if (later.length) {
    days.push(renderFold(later.reduce((sum, day) => sum + day.querySelectorAll(".card").length, 0), "later", ...later));
  }
  return days;
}

/** How good the forecasts are, on past matches they had not seen. */
function renderAccuracy(league, generatedAt) {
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
    : "Every forecast is written down before kickoff and never edited. The first results will be counted here once they are played."),
  el("p", null, formatGeneratedAt(generatedAt)));
  return section;
}

function markOpenLeague() {
  document.querySelectorAll("#competitions a").forEach((tab) => {
    if (tab.dataset.code === app.dataset.league) {
      tab.setAttribute("aria-current", "page");
    } else {
      tab.removeAttribute("aria-current");
    }
  });
}

function show(data, code) {
  const names = savedTeams() ?? [];
  const league = data.leagues.find((entry) => entry.code === code) ?? leagueToOpen(data.leagues, names);
  app.dataset.league = league.code;
  markOpenLeague();
  const matches = inOrder(league);
  const yours = matchesOf(names, matches);
  const first = yours[0] ?? closestCall(matches);
  const rest = matches.filter((fixture) => fixture !== first && !yours.includes(fixture));
  app.replaceChildren(
    el("h1", "visually-hidden", `Upcoming ${league.name} matches`),
    ...(first ? [renderFeature(first, yours.length ? openingLabel(first, names) : "The closest call coming up")] : []),
    el("div", "page", ...[
      renderYours(yours.slice(1)),
      ...(matches.length ? renderDays(rest)
        : [el("p", "status", `No ${league.name} matches in the next two weeks. New ones appear here as soon as they are close.`)]),
      renderAccuracy(league, data.generated_at)].filter(Boolean)));
}

/** Let the visitor choose teams, then show them. A new visitor is only asked once, whatever the answer. */
async function chooseTeams(latest) {
  const names = await askForTeams(teamsByLeague(latest().leagues), savedTeams());
  const data = latest(); // newer forecasts can have come in while the dialog was open
  if (names) {
    saveTeams(names);
    // Go where their teams play, if that is not the league on the screen.
    const here = data.leagues.find(({ code }) => code === app.dataset.league);
    const target = leagueToOpen([here, ...data.leagues], names).code;
    show(data, target);
    history.replaceState(null, "", `#${target}`);
    scrollTo(0, 0);
  }
  document.getElementById("teams").focus({ preventScroll: true });
}

// ---------------------------------------------------------------- Coming back from a match

const KEPT = "arbiter.home";
const VERSION = import.meta.url; // a published copy of this file has its version in its address

/** The data from earlier in this visit, so that the page can be drawn at once. */
function keptData() {
  try {
    const kept = JSON.parse(sessionStorage.getItem(KEPT));
    return kept?.version === VERSION ? kept.data : null;
  } catch {
    return null;
  }
}

function keepData(data) {
  try {
    sessionStorage.setItem(KEPT, JSON.stringify({ version: VERSION, data }));
  } catch {
    // Without storage the page waits for the network, as on the first visit.
  }
}

const folds = () => [...app.querySelectorAll("details")];

const matchLinks = () => [...app.querySelectorAll("a.card")].filter((link) => !link.closest("details:not([open])"));
const topOf = (node) => node.getBoundingClientRect().top;

/** Where the reader is: how far down, which folds are open, and the first match in view. */
function placeNow() {
  const card = matchLinks().find((link) => topOf(link) >= 0);
  return { y: scrollY, open: folds().map((fold) => fold.open), match: card?.href, top: card && topOf(card) };
}

function goTo(place) {
  folds().forEach((fold, i) => { fold.open = place.open[i] === true; });
  scrollTo(0, place.y);
  // Newer data can have fewer matches above. Then the match itself is the better mark.
  const card = place.y > 0 && matchLinks().find((link) => link.href === place.match);
  if (card) {
    scrollBy(0, topOf(card) - place.top);
  }
}

/** On the way into a match, note the place on this page in its step of the history. */
function rememberPlace(event) {
  if (event.target.closest("a[href]")) {
    history.replaceState(placeNow(), "");
  }
}

function returnToPlace() {
  if (history.state?.open) {
    goTo(history.state);
    history.replaceState(null, ""); // used up: a reload later on is not a return
  }
}

// ---------------------------------------------------------------- Start

async function start() {
  renderFooter(document.getElementById("footer"));
  let data = null;
  const update = () => show(data, location.hash.slice(1));

  /** Draw the page, and bring the parts around it to life the first time. */
  function begin(loaded) {
    const again = data !== null;
    const place = placeNow();
    data = loaded;
    update();
    if (again) {
      goTo(place); // newer forecasts must not move the reader
      return;
    }
    document.getElementById("competitions").append(...data.leagues.map((league) => {
      const tab = el("a", null, league.name);
      tab.href = `#${league.code}`;
      tab.dataset.code = league.code;
      return tab;
    }));
    markOpenLeague();
    addEventListener("hashchange", () => {
      update();
      scrollTo(0, 0);
    });
    app.addEventListener("click", rememberPlace);
    const teams = document.getElementById("teams");
    teams.hidden = false;
    teams.addEventListener("click", () => chooseTeams(() => data));
    returnToPlace();
    if (!savedTeams()) {
      chooseTeams(() => data); // a new visitor
    }
  }

  try {
    const kept = keptData();
    if (kept) {
      begin(kept);
    }
    const fresh = await loadData("home").catch((error) => {
      if (!kept) {
        throw error;
      }
      return kept; // offline: what we have is still good
    });
    if (!fresh) {
      throw new Error("home.json is missing");
    }
    if (fresh.generated_at !== kept?.generated_at) {
      begin(fresh);
      keepData(fresh);
    }
  } catch (error) {
    console.error(error);
    app.replaceChildren(renderProblem("The forecasts could not be loaded. Check your connection and try again."));
  }
}

start();
