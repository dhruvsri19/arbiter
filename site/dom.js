import { brighten, enDash, inkOn, matchColours, roundPercents, UNKNOWN_CLUB } from "./format.js";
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

/** Makes an element a piece of glass, drawn behind it by glass.js. frost: how milky, 0 to 1; r: the corners. */
export function glassy(node, options = {}) {
  Object.assign(node.dataset, { glass: "", ...options });
  return node;
}

/** A sheet of frosted glass, to read on. */
export const sheet = (node) => glassy(node, { frost: 1, r: 44 });

/** The lighter drop of glass in a row of buttons that marks the chosen one. */
export function markDrop(nodes, chosen) {
  for (const node of nodes) {
    if (node === chosen) {
      glassy(node, { layer: 2, r: 26 });
    } else {
      ["glass", "layer", "r"].forEach((key) => { delete node.dataset[key]; });
    }
  }
}

/** The club's crest, or its first letter if there is no crest. address: for a club that we have none of. */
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

/** The three chances. They always add up to 100. */
export const percentsOf = ({ probs }) => roundPercents([probs.home, probs.draw, probs.away]);

/** The button that leads into a match (see .dive in base.css). also: what only a screen reader needs. */
export const diveLink = (also = null) => el("a", "main dive press", "Dive into the match", also ? spoken(also) : null);

/** The address of a team's page. page is { id }, or nothing if the team has none; from is the table to go back to. */
export const teamAddress = (page, from = null) => (page ? `team.html?t=${encodeURIComponent(page.id)}${from ? `&from=${from}` : ""}` : null);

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
  const again = el("button", null, "Try again");
  again.type = "button";
  again.addEventListener("click", () => location.reload());
  box.append(again);
  return box;
}
