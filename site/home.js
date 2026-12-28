import { crest, el, loadData, matchAddress, paintField, percentsOf, renderFace, renderHero, renderProblem, spoken, teamAddress } from "./dom.js";
import { hasStarted, leagueToOpen, matchesOf, openingLabel, savedTeams, saveTeams, teamsByLeague } from "./favourites.js";
import { formatDate, groupByDate, kickoffInIndia } from "./format.js";
import { askForTeams } from "./picker.js";
import { goTo, keepData, keptData, placeNow, rememberPlace, returnToPlace } from "./return.js";

const app = document.getElementById("app");
const DAYS_SHOWN = 3; // later match days are one tap away, so the page stays short
const YOURS_SHOWN = 6; // the same for the matches of favourite teams
const NEXT = 10; // the closest call is looked for among this many matches
const START_SHOWN = 3; // and for each list on the starting page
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
function renderCard(fixture, withDay = false, tag = "li") {
  const percents = percentsOf(fixture);
  const { date, time } = fixture.kickoff;
  const note = [time ? "IST" : null, withDay ? shortDay(date) : null].filter(Boolean).join(", ");
  const when = el("span", "when", el("span", time ? "when-time" : "when-time when-time--unknown", time ?? "Time to come"),
    note ? el("span", "when-date", note) : null);
  const card = el("a", "card", renderFace(fixture, percents, when), renderQuestion(fixture, "h3"), el("span", "card-go"));
  card.href = matchAddress(fixture.id);
  return el(tag, "card-place", paintField(card, fixture, percents));
}

/** The closest of the next ten matches, or null while none of them has a game plan. */
function closestCall(matches) {
  const gap = ({ probs }) => Math.abs(probs.home - probs.away);
  const next = matches.slice(0, NEXT);
  return next.some(({ headline }) => headline) ? next.reduce((best, other) => (gap(other) < gap(best) ? other : best)) : null;
}

/** What to write above the closest call: how many matches it was compared with. */
const closestLabel = (matches) => (matches.length > 1 ? `The closest of the next ${Math.min(matches.length, NEXT)}` : "The next match");

const toStart = (matches) => matches.filter(({ kickoff }) => !hasStarted(kickoff));

function renderFeature(fixture, label) {
  const go = el("a", "button", "Step inside the match");
  go.href = matchAddress(fixture.id);
  go.setAttribute("aria-label", `Step inside the match: ${fixture.home} v ${fixture.away}`);
  return renderHero(fixture, fixture.kickoff, label, [],
    renderQuestion(fixture, "h2"), go);
}

const byKickoff = (matches) => matches.sort((a, b) =>
  `${a.date} ${a.kickoff.time ?? "~"}`.localeCompare(`${b.date} ${b.kickoff.time ?? "~"}`));

/** The league's matches in order of kickoff, with date and time as they are in India. */
function inOrder(league) {
  return byKickoff(league.fixtures.map((fixture) => {
    const kickoff = kickoffInIndia(league.code, fixture.date, fixture.time);
    return { ...fixture, kickoff, date: kickoff.date };
  }));
}

/** What does not fit on a short page, behind a button. */
function renderFold(count, word, ...content) {
  return el("details", "later", el("summary", "button button--quiet", `Show ${count} ${word} ${count === 1 ? "match" : "matches"}`), ...content);
}

/** The other matches of the visitor's teams, below the first one. */
function renderYours(matches, shown = YOURS_SHOWN) {
  if (!matches.length) {
    return null;
  }
  const cards = (some) => el("ul", "cards", ...some.map((fixture) => renderCard(fixture, true)));
  const more = matches.slice(shown);
  return el("section", "day", el("h2", null, "More from your teams"), cards(matches.slice(0, shown)),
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

function quietLink(text, address) {
  const link = el("a", "button button--quiet table-link", text);
  link.href = address;
  return link;
}

const renderTableLink = ({ code, name }) => quietLink(`${name} table`, `table.html#${code}`);

// ---------------------------------------------------------------- The starting page

/** What the site is, for a visitor without a team of their own on the page. */
function renderWelcome(invite) {
  const button = el("button", "button", "Choose your teams");
  button.type = "button";
  button.addEventListener("click", () => document.getElementById("teams").click());
  return el("section", "welcome",
    el("h1", null, "Every match asks a question"),
    el("p", null, "Arbiter looks for the answer: who is likely to win, how each side can hurt the other, and who should play."),
    invite ? button : null);
}

/** The top of a table, each club leading to its own page. */
function renderLeaders({ code, name, leaders }) {
  const rows = leaders.map(({ position, team, points, page }) => {
    const club = el(page ? "a" : "span", "club", crest(team), el("span", null, team));
    if (page) {
      club.href = teamAddress(page, code);
    }
    return el("li", null, el("span", "leader-place", spoken("Place "), String(position)), club,
      el("span", "leader-points", String(points), el("span", "quiet", points === 1 ? " point" : " points")));
  });
  const list = el("ol", "leaders", ...rows);
  list.setAttribute("aria-label", `Top of the ${name} table`);
  return list;
}

/** One competition: its closest match, the top of its table, and the ways to the rest. */
function renderDoor(league, matches) {
  const closest = closestCall(matches);
  const pick = closest ?? matches[0]; // without any game plan, simply the next one
  const count = league.fixtures.length;
  const links = [
    count ? quietLink(count === 1 ? "The match" : `All ${count} matches`, `#${league.code}`) : null,
    league.table ? quietLink("Full table", `table.html#${league.code}`) : null].filter(Boolean);
  links.forEach((link) => link.prepend(spoken(`${league.name}: `)));
  return el("section", "door",
    el("div", "door-head", el("h2", null, league.name),
      el("p", "quiet", closest ? closestLabel(matches) : pick ? "The next match" : "Nothing coming up right now")),
    pick ? renderCard(pick, true, "div") : el("div"),
    league.leaders?.length ? renderLeaders(league) : el("div"),
    el("div", "door-links", ...links));
}

/** All competitions on one page: the visitor's teams first, then a door into each league, then what is on soon. */
function showStart(data, names) {
  const leagues = data.leagues.map((league) => ({ league, matches: toStart(inOrder(league)) }));
  const all = byKickoff(data.leagues.flatMap(inOrder));
  const yours = matchesOf(names, all);
  const shown = new Set([...yours, ...leagues.map(({ matches }) => closestCall(matches) ?? matches[0])].map((fixture) => fixture?.id));
  const soon = toStart(all).filter(({ id }) => !shown.has(id)).slice(0, START_SHOWN);
  app.replaceChildren(...[
    yours.length ? el("h1", "visually-hidden", "Your teams' matches") : renderWelcome(!names.length),
    yours.length ? renderFeature(yours[0], openingLabel(yours[0], names)) : null,
    el("div", "page", ...[
      renderYours(yours.slice(1), START_SHOWN),
      el("div", "doors", ...leagues.map(({ league, matches }) => renderDoor(league, matches))),
      soon.length ? el("section", "day", el("h2", null, "Also coming up"),
        el("ul", "cards", ...soon.map((fixture) => renderCard(fixture, true)))) : null].filter(Boolean)),
  ].filter(Boolean));
}

// ---------------------------------------------------------------- One league

function markOpenLeague() {
  document.querySelectorAll("#competitions a").forEach((tab) => {
    if (tab.dataset.code === app.dataset.league) {
      tab.setAttribute("aria-current", "page");
    } else {
      tab.removeAttribute("aria-current");
    }
  });
}

/** The league with this code, or the starting page if there is none. */
function show(data, code) {
  const names = savedTeams() ?? [];
  const league = data.leagues.find((entry) => entry.code === code);
  app.dataset.league = league?.code ?? "";
  markOpenLeague();
  if (!league) {
    showStart(data, names);
    return;
  }
  const matches = inOrder(league);
  const yours = matchesOf(names, matches);
  const first = yours[0] ?? closestCall(toStart(matches));
  const rest = matches.filter((fixture) => fixture !== first && !yours.includes(fixture));
  app.replaceChildren(
    el("h1", "visually-hidden", `Upcoming ${league.name} matches`),
    ...(first ? [renderFeature(first, yours.length ? openingLabel(first, names) : closestLabel(toStart(matches)))] : []),
    el("div", "page", ...[
      league.table ? renderTableLink(league) : null,
      renderYours(yours.slice(1)),
      ...(matches.length ? renderDays(rest)
        : [el("p", "status", `No ${league.name} matches in the next two weeks. New ones appear here as soon as they are close.`)])].filter(Boolean)));
}

/** Let the visitor choose teams, then show them. */
async function chooseTeams(latest) {
  const names = await askForTeams(teamsByLeague(latest().leagues), savedTeams());
  const data = latest(); // newer forecasts can have come in while the dialog was open
  if (names) {
    saveTeams(names);
    // Go where their teams play, if that is not the league on the screen.
    const here = data.leagues.find(({ code }) => code === app.dataset.league);
    const target = here ? leagueToOpen([here, ...data.leagues], names).code : "";
    show(data, target);
    history.replaceState(null, "", target ? `#${target}` : location.pathname);
    scrollTo(0, 0);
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
    document.getElementById("competitions").append(...data.leagues.map((league) => {
      const tab = el("a", null, league.name);
      tab.href = `#${league.code}`;
      tab.dataset.code = league.code;
      return tab;
    }));
    markOpenLeague();
    addEventListener("hashchange", () => {
      if (location.hash === "#app") {
        // The skip link: the page stays the same, and so does the league in its address.
        history.replaceState(history.state, "", app.dataset.league ? `#${app.dataset.league}` : location.pathname);
        return;
      }
      update();
      scrollTo(0, 0);
      returnToPlace(); // only when going back to a page left through a link on it
    });
    app.addEventListener("click", rememberPlace);
    const teams = document.getElementById("teams");
    teams.hidden = false;
    teams.addEventListener("click", () => chooseTeams(() => data));
    returnToPlace();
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
