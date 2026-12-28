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

/** The club's crest on a white disc, or its first letter if there is no crest. address: for a club that we have none of. */
export function crest(name, address) {
  const disc = el("span", "crest");
  disc.setAttribute("aria-hidden", "true"); // the name is always written beside it
  const letter = () => disc.replaceChildren(el("span", "crest-letter", [...name][0]));
  const source = Object.hasOwn(TEAM_CRESTS, name) ? CREST_BASE + TEAM_CRESTS[name] : address;
  if (!source) {
    letter();
    return disc;
  }
  const image = el("img");
  image.alt = "";
  image.referrerPolicy = "no-referrer";
  image.decoding = "async";
  image.addEventListener("error", letter, { once: true });
  image.src = source;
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

/** The address of a team's page. page is { id }, or nothing if the team has none; from is the table to go back to. */
export const teamAddress = (page, from = null) => (page ? `team.html?t=${encodeURIComponent(page.id)}${from ? `&from=${from}` : ""}` : null);

/** A club's crest and name, leading to the club's page if there is one. */
function renderTeam(side, name, page) {
  const node = el(page ? "a" : "span", `team team--${side}`, crest(name), el("span", "team-name", name));
  if (page) {
    node.href = teamAddress(page);
  }
  return node;
}

/** Both clubs, the kickoff between them and the three chances. Used by the cards and the large opening. */
export function renderFace(fixture, percents, middle, label = null, pages = []) {
  const team = (side) => renderTeam(side, fixture[side], pages[side === "home" ? 0 : 1]);
  return el("div", "face", label, team("home"), middle, team("away"),
    chance("home", percents[0], "Win", fixture.home), chance("draw", percents[1], "Draw"), chance("away", percents[2], "Win", fixture.away));
}

/** The large opening of a match that is over: the score takes the place of the chances, and neither colour gets more room. */
export function renderResult(match, label, ...content) {
  const [home, away] = match.score;
  const score = el("p", "result-score num", spoken(`${home} to ${away}`), el("span", null, `${home}–${away}`));
  score.lastChild.setAttribute("aria-hidden", "true");
  const face = el("div", "face face--result", el("p", "face-label", label),
    renderTeam("home", match.home, match.team_pages?.[0]), score, renderTeam("away", match.away, match.team_pages?.[1]));
  return paintField(el("section", "hero", el("div", "hero-inner", face, ...content)), match, [40, 20, 40]);
}

/** The large opening of a page. kickoff is in Indian time; its time can be unknown. pages: those of the two teams. */
export function renderHero(fixture, kickoff, label, pages, ...content) {
  const percents = percentsOf(fixture);
  const long = formatDate(kickoff.date).replace(/ \d{4}$/, "");
  const [weekday, day, month] = long.split(" ");
  const zone = kickoff.time ? "IST, " : "";
  const middle = el("div", "when",
    el("span", kickoff.time ? "when-time" : "when-time when-time--unknown", kickoff.time ?? "Time to come"),
    // A phone has room for the short date only. The hidden one is hidden from screen readers too.
    el("span", "when-date when-date--long", zone + long),
    el("span", "when-date when-date--short", `${zone}${weekday.slice(0, 3)} ${day} ${month.slice(0, 3)}`));
  return paintField(el("section", "hero", el("div", "hero-inner", renderFace(fixture, percents, middle, el("p", "face-label", label), pages), ...content)), fixture, percents);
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
