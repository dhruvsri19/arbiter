// A visitor's favourite teams: remembering them, finding a team by typing, and
// picking which matches a league opens with. The names never leave the browser.
import { TEAM_ALIASES } from "./teams.js";

const KEY = "arbiter.teams";
const OVER = 3 * 60 * 60 * 1000; // three hours after kickoff a match is surely finished

let thisVisit = null; // used when the browser does not allow saving

/** The saved names, or null if this visitor has never been asked. */
export function savedTeams() {
  try {
    const names = JSON.parse(localStorage.getItem(KEY));
    return Array.isArray(names) ? names.filter((name) => typeof name === "string") : thisVisit;
  } catch {
    return thisVisit;
  }
}

export function saveTeams(names) {
  thisVisit = names;
  try {
    localStorage.setItem(KEY, JSON.stringify(names));
  } catch {
    // Saving is switched off or full: the choice still holds until the page is closed.
  }
}

/** "Atlético Madrid" -> "atletico madrid", so that nobody has to type an accent. */
const plain = (text) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase()
  .replaceAll("ø", "o").replace(/[^\p{L}\d]+/gu, " ").trim();

/** Does a word of the team's name, or of another name for it, start with what was typed? */
export function matchesSearch(name, typed) {
  const start = plain(typed);
  if (!start) {
    return !typed.trim(); // nothing typed fits every team, only signs fit none
  }
  return [name, ...(TEAM_ALIASES[name] ?? [])].some((other) => ` ${plain(other)}`.includes(` ${start}`));
}

/** Every team once, under the first competition it plays in: [{ title, teams }]. */
export function teamsByLeague(leagues) {
  const seen = new Set();
  return leagues.map((league) => {
    const names = new Set(league.fixtures.flatMap(({ home, away }) => [home, away]));
    const teams = [...names].filter((name) => !seen.has(name)).sort((a, b) => a.localeCompare(b, "en"));
    teams.forEach((name) => seen.add(name));
    return { title: league.name, teams };
  }).filter(({ teams }) => teams.length);
}

const playsFor = (names) => ({ home, away }) => names.includes(home) || names.includes(away);

/** The league to open with: the first in which a favourite plays, else simply the first. */
export function leagueToOpen(leagues, names) {
  return leagues.find((league) => league.fixtures.some(playsFor(names))) ?? leagues[0];
}

/** The favourites' matches still to come. matches are in order, with their kickoff in Indian time. */
export function matchesOf(names, matches, now = Date.now()) {
  return matches.filter(playsFor(names)).filter(({ kickoff }) =>
    now < Date.parse(`${kickoff.date}T${kickoff.time ?? "23:59"}:00+05:30`) + OVER);
}

/** What to write above the first match. */
export function openingLabel({ home, away }, names) {
  const mine = [home, away].filter((name) => names.includes(name));
  return mine.length === 2 ? "Your teams meet" : `Next for ${mine[0]}`;
}
