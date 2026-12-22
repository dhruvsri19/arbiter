import { inkOn, kitColours, matchId, roundPercents } from "./format.js";
import { CREST_BASE, TEAM_COLOURS, TEAM_CRESTS } from "./teams.js";

/** A new element. Text goes in as text, never as HTML. */
export function el(tag, className, ...content) {
  const node = document.createElement(tag);
  if (className) {
    node.className = className;
  }
  node.append(...content.filter((part) => part !== null && part !== undefined));
  return node;
}

/** The club's crest, or nothing if we have none or it does not load. */
export function crest(name) {
  if (!Object.hasOwn(TEAM_CRESTS, name)) {
    return null;
  }
  const image = el("img", "crest");
  image.alt = ""; // the name is always written beside it
  image.referrerPolicy = "no-referrer";
  image.decoding = "async";
  image.addEventListener("error", () => image.remove(), { once: true });
  image.src = CREST_BASE + TEAM_CRESTS[name];
  return image;
}

/** Give an element both teams' colours, for the CSS to use inside it. */
export function dressIn(node, home, away) {
  const colours = (name) => (Object.hasOwn(TEAM_COLOURS, name) ? TEAM_COLOURS[name] : ["#6b7280", "#d1d5db"]);
  const [homeColour, awayColour] = kitColours(colours(home), colours(away));
  node.style.setProperty("--home", homeColour);
  node.style.setProperty("--home-ink", inkOn(homeColour));
  node.style.setProperty("--away", awayColour);
  node.style.setProperty("--away-ink", inkOn(awayColour));
  return node;
}

/**
 * The match as a flag: a stripe each for home win, draw and away win. The
 * height of a stripe is the chance of that result, so the picture is the forecast.
 */
export function renderFlag(fixture, { large = false } = {}) {
  const { home, draw, away } = fixture.probs;
  const percents = roundPercents([home, draw, away]);
  const flag = dressIn(el("div", large ? "flag flag--large" : "flag"), fixture.home, fixture.away);
  const stripe = (side, chance, percent, name) => {
    const row = el("div", `stripe stripe--${side}`,
      side === "draw" ? null : crest(name), el("span", "stripe-name", name), el("span", "stripe-chance", `${percent}%`));
    row.style.setProperty("--chance", chance);
    return row;
  };
  flag.append(
    stripe("home", home, percents[0], fixture.home),
    stripe("draw", draw, percents[1], "Draw"),
    stripe("away", away, percents[2], fixture.away)
  );
  return flag;
}

export function matchAddress(code, fixture) {
  return `match.html?m=${encodeURIComponent(matchId(code, fixture.home, fixture.away))}`;
}

/** Read one data file. Extras may be missing; then the page says what it lacks. */
export async function loadData(name, { optional = false } = {}) {
  try {
    const response = await fetch(`data/${name}.json`, { cache: "no-cache" });
    if (!response.ok) {
      throw new Error(`${response.status}`);
    }
    return await response.json();
  } catch (error) {
    if (optional) {
      return null;
    }
    throw new Error(`Could not load ${name}: ${error.message}`);
  }
}

export function renderProblem(text) {
  const box = el("div", "status page", el("p", null, text));
  box.setAttribute("role", "alert");
  const again = el("button", "button", "Try again");
  again.type = "button";
  again.addEventListener("click", () => location.reload());
  box.append(again);
  return box;
}

export function renderFooter(footer) {
  const link = (text, href) => {
    const a = el("a", null, text);
    a.href = href;
    return a;
  };
  footer.replaceChildren(
    el("p", null, "Unofficial, and not betting advice. Not affiliated with any club or league. Crests belong to their clubs and load from football-data.org."),
    el("p", null, "Data: ", link("football-data.co.uk", "https://www.football-data.co.uk/"), " (results, shots, expected goals, odds), ",
      link("openfootball", "https://github.com/openfootball/football.json"), " (fixtures), ",
      link("Highlightly", "https://highlightly.net/"), " and ", link("API-Football", "https://www.api-football.com/"), " (lineups), ",
      link("TheSportsDB", "https://www.thesportsdb.com/"), " (match list). Football data provided by the ",
      link("Football-Data.org", "https://www.football-data.org/"), " API."),
    el("p", null, link("How it works, and the code", "https://github.com/dhruvsri19/arbiter"))
  );
}
