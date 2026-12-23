import { brighten, enDash, fieldGradient, formatDate, inkOn, matchColours, roundPercents, UNKNOWN_CLUB } from "./format.js";
import { CREST_BASE, TEAM_COLOURS, TEAM_CRESTS, TEAM_FIELDS } from "./teams.js";

const HYPHENATED = /([\p{L}\d]+(?:[-–][\p{L}\d]+)+)/u;

/** A sentence in pieces, so that no line can end in the middle of "2–1" or "one-sided". */
function unbroken(part) {
  if (typeof part !== "string") {
    return [part];
  }
  const text = enDash(part);
  if (!text.includes(" ")) {
    return [text];
  }
  return text.split(HYPHENATED).map((piece) => (HYPHENATED.test(piece) ? el("span", "unbroken", piece) : piece));
}

/** A new element. Text goes in as text, never as HTML. */
export function el(tag, className, ...content) {
  const node = document.createElement(tag);
  if (className) {
    node.className = className;
  }
  node.append(...content.filter((part) => part !== null && part !== undefined).flatMap(unbroken));
  return node;
}

/** Words only a screen reader needs, because the picture already says them. */
export const spoken = (text) => el("span", "visually-hidden", text);

/** The club's crest on a white disc, or its first letter if there is no crest. */
export function crest(name) {
  const disc = el("span", "crest");
  disc.setAttribute("aria-hidden", "true"); // the name is always written beside it
  const letter = () => disc.replaceChildren(el("span", "crest-letter", [...name][0]));
  if (!Object.hasOwn(TEAM_CRESTS, name)) {
    letter();
    return disc;
  }
  const image = el("img");
  image.alt = "";
  image.referrerPolicy = "no-referrer";
  image.decoding = "async";
  image.addEventListener("error", letter, { once: true });
  image.src = CREST_BASE + TEAM_CRESTS[name];
  disc.append(image);
  return disc;
}

const club = (name) => (Object.hasOwn(TEAM_FIELDS, name)
  ? { kits: TEAM_COLOURS[name], fields: TEAM_FIELDS[name] } : UNKNOWN_CLUB);

/** Give an element both teams' colours, for the CSS of the board and the charts. */
export function dressIn(node, home, away) {
  const { kits, fields } = matchColours(club(home), club(away));
  ["home", "away"].forEach((side, i) => {
    const ink = inkOn(kits[i]);
    node.style.setProperty(`--${side}-kit`, kits[i]);
    node.style.setProperty(`--${side}-ink`, ink);
    node.style.setProperty(`--${side}-ring`, ink === "#000000" ? fields[i] : "#ffffff"); // a light shirt gets a dark edge
    node.style.setProperty(`--${side}-bright`, brighten(fields[i]));
  });
  return node;
}

/** Put the two club colours behind a match (see fieldGradient). */
export function paintField(node, { home, away }, percents) {
  const { fields } = matchColours(club(home), club(away));
  node.style.backgroundImage = fieldGradient(fields, percents);
  // Mixed in oklab the middle stays clean. A browser that does not know it keeps the line above.
  node.style.backgroundImage = fieldGradient(fields, percents, " in oklab");
  return node;
}

/** The three chances. They always add up to 100. */
export const percentsOf = ({ probs }) => roundPercents([probs.home, probs.draw, probs.away]);

function chance(side, percent, word, team) {
  return el("span", `chance chance--${side}`, el("span", "num", `${percent}%`),
    el("span", "chance-word", team ? spoken(`${team} `) : null, word));
}

/** Both clubs, the kickoff between them and the three chances. Used by the cards and the large opening. */
export function renderFace(fixture, percents, middle, label = null) {
  const team = (side) => el("span", `team team--${side}`, crest(fixture[side]), el("span", "team-name", fixture[side]));
  return el("div", "face", label, team("home"), middle, team("away"),
    chance("home", percents[0], "Win", fixture.home), chance("draw", percents[1], "Draw"), chance("away", percents[2], "Win", fixture.away));
}

/** The large opening of a page. kickoff is in Indian time; its time can be unknown. */
export function renderHero(fixture, kickoff, label, ...content) {
  const percents = percentsOf(fixture);
  const long = formatDate(kickoff.date).replace(/ \d{4}$/, "");
  const [weekday, day, month] = long.split(" ");
  const zone = kickoff.time ? "IST, " : "";
  const middle = el("div", "when",
    el("span", kickoff.time ? "when-time" : "when-time when-time--unknown", kickoff.time ?? "Time to come"),
    // A phone has room for the short date only. The hidden one is hidden from screen readers too.
    el("span", "when-date when-date--long", zone + long),
    el("span", "when-date when-date--short", `${zone}${weekday.slice(0, 3)} ${day} ${month.slice(0, 3)}`));
  return paintField(el("section", "hero", el("div", "hero-inner", renderFace(fixture, percents, middle, el("p", "face-label", label)), ...content)), fixture, percents);
}

/** A match's address. Its id is also its file name (see footy/pack.py). */
export function matchAddress(id) {
  return `${encodeURIComponent(id.replaceAll("/", "-"))}.html`;
}

/** Read one data file, or null if there is no such file. */
export async function loadData(name) {
  const response = await fetch(`data/${name}.json`, { cache: "no-cache" });
  if (response.status === 404) {
    return null;
  }
  if (!response.ok) {
    throw new Error(`Could not load ${name}: ${response.status}`);
  }
  return response.json();
}

export function renderProblem(text) {
  const box = el("div", "status", el("p", null, text));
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
  // The links stand apart from the sentences so that each is large enough to tap.
  footer.replaceChildren(
    el("p", null, "Unofficial. Not betting advice. Not affiliated with any club or league. Crests belong to their clubs and load from football-data.org."),
    el("p", null, "Results, shots, expected goals and odds from football-data.co.uk, fixtures from openfootball, lineups from Highlightly and API-Football, " +
      "match list from TheSportsDB. Football data provided by the Football-Data.org API."),
    el("p", "footer-links",
      link("How it works, and the code", "https://github.com/dhruvsri19/arbiter"),
      link("football-data.co.uk", "https://www.football-data.co.uk/"),
      link("openfootball", "https://github.com/openfootball/football.json"),
      link("Highlightly", "https://highlightly.net/"),
      link("API-Football", "https://www.api-football.com/"),
      link("TheSportsDB", "https://www.thesportsdb.com/"),
      link("Football-Data.org", "https://www.football-data.org/"))
  );
}
