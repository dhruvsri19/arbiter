// Every coming match, one competition at a time. The open one is in the address, as in "#SP1".
import { crest, el, loadData, markDrop, matchAddress, percentsOf, renderProblem, sheet, spoken } from "./dom.js";
import { leagueToOpen, matchesOf, openingLabel, savedTeams, saveTeams, teamsByLeague } from "./favourites.js";
import { formatDate, groupByDate, kickoffInIndia } from "./format.js";
import { flagsOf } from "./opening.js";
import { askForTeams } from "./picker.js";
import { goTo, keepData, keptData, placeNow, rememberPlace, returnToPlace } from "./return.js";
import { goTo as jumpTo, openScene, setUpTouch, startScene } from "./scene.js";

const app = document.getElementById("app");
const DAYS_SHOWN = 3; // later match days are one tap away, so the page stays short
const YOURS_SHOWN = 6; // the same for the matches of favourite teams
const NO_PLAN = "The forecast and both teams' recent matches. No game plan for this one yet.";

/** "Saturday 26 December 2026" -> "Sat 26 Dec". */
const shortDay = (date) => formatDate(date).split(" ").slice(0, 3).map((part) => part.slice(0, 3)).join(" ");

/** The three chances as one bar of glass in three pieces, each as wide as its chance. */
function renderOdds(fixture) {
  const words = [`${fixture.home} to win `, "Draw ", `${fixture.away} to win `];
  return el("span", "odds", ...percentsOf(fixture).map((percent, i) => {
    const part = el("span", null, spoken(words[i]), `${percent}%`);
    part.style.flexGrow = percent;
    return part;
  }));
}

/** One match, as one link: who plays, why to look inside, the chances and when. withDay is for rows without a day above them. */
function renderCard(fixture, withDay = false) {
  const { date, time } = fixture.kickoff;
  const card = el("a", "card", el("span", "card-crests", crest(fixture.home), crest(fixture.away)),
    el("div", "card-words", el("h3", null, `${fixture.home} v ${fixture.away}`), el("span", "card-question", fixture.question ?? fixture.headline ?? NO_PLAN)),
    renderOdds(fixture),
    el("span", "card-when", time ? `${time} IST` : "Time to come", withDay ? el("span", null, shortDay(date)) : null));
  card.href = matchAddress(fixture.id);
  return el("li", null, card);
}

/** The closest of the next ten matches that have a game plan. */
function closestCall(matches) {
  const gap = ({ probs }) => Math.abs(probs.home - probs.away);
  const next = matches.filter((fixture) => fixture.headline).slice(0, 10);
  return next.length ? next.reduce((best, other) => (gap(other) < gap(best) ? other : best)) : null;
}

/** The match that opens the page. */
function renderFeature(fixture, label) {
  const { date, time } = fixture.kickoff;
  const go = el("a", "main press", fixture.headline ? "See both game plans" : "Open the match", spoken(`: ${fixture.home} v ${fixture.away}`));
  go.href = matchAddress(fixture.id);
  return sheet(el("section", "part feature", el("p", "feature-label", label),
    el("h2", null, crest(fixture.home), crest(fixture.away), el("span", null, `${fixture.home} v ${fixture.away}`)),
    renderOdds(fixture),
    el("div", "feature-foot", el("div", null, fixture.question ? el("p", "question", fixture.question) : null,
      el("p", "headline", fixture.headline ?? NO_PLAN),
      el("p", null, `${formatDate(date).replace(/ \d{4}$/, "")}, ${time ? `${time} IST` : "time to come"}`)), go)));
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
  return el("details", "later", el("summary", null, `Show ${count} ${word} ${count === 1 ? "match" : "matches"}`), ...content);
}

/** The other matches of the visitor's teams, below the first one. */
function renderYours(matches) {
  if (!matches.length) {
    return null;
  }
  const cards = (some) => el("ul", "cards", ...some.map((fixture) => renderCard(fixture, true)));
  const more = matches.slice(YOURS_SHOWN);
  return sheet(el("section", "part day", el("h2", null, "More from your teams"), cards(matches.slice(0, YOURS_SHOWN)),
    more.length ? renderFold(more.length, "more", cards(more)) : null));
}

function renderDays(matches) {
  const days = groupByDate(matches).map(({ date, fixtures }) => sheet(el("section", "part day",
    el("h2", null, formatDate(date).replace(/ \d{4}$/, "")),
    el("ul", "cards", ...fixtures.map((fixture) => renderCard(fixture))))));
  const later = days.splice(DAYS_SHOWN);
  if (later.length) {
    days.push(renderFold(later.reduce((sum, day) => sum + day.querySelectorAll(".card").length, 0), "later", ...later));
  }
  return days;
}

function renderTableLink({ code, name }) {
  const link = el("a", "table-link", `${name} table`);
  link.href = `table.html#${code}`;
  return link;
}

function markOpenLeague() {
  const tabs = [...document.querySelectorAll("#competitions a")];
  tabs.forEach((tab) => (tab.dataset.code === app.dataset.league ? tab.setAttribute("aria-current", "page") : tab.removeAttribute("aria-current")));
  markDrop(tabs, tabs.find((tab) => tab.dataset.code === app.dataset.league));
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
  document.getElementById("title").textContent = `${league.name} matches`;
  const face = first ?? matches[0];
  openScene(face ? { flags: flagsOf(face.home, face.away), percents: percentsOf(face) } : {});
  app.replaceChildren(
    el("div", "page", ...[
      first ? renderFeature(first, yours.length ? openingLabel(first, names) : "The closest call coming up") : null,
      renderYours(yours.slice(1)),
      ...(matches.length ? renderDays(rest)
        : [sheet(el("section", "part", el("p", null, `No ${league.name} matches in the next two weeks. New ones appear here as soon as they are close.`)))]),
      league.table ? renderTableLink(league) : null].filter(Boolean)));
  setUpTouch();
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
    jumpTo(0, true);
  }
  document.getElementById("teams").focus({ preventScroll: true });
}

// ---------------------------------------------------------------- Start

async function start() {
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
    const tabs = document.getElementById("competitions");
    tabs.hidden = false;
    tabs.append(...data.leagues.map((league) => {
      const tab = el("a", null, league.name);
      tab.href = `#${league.code}`;
      tab.dataset.code = league.code;
      return tab;
    }));
    markOpenLeague();
    addEventListener("hashchange", () => {
      update();
      jumpTo(0, true);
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

startScene();
start();
