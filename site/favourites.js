// A visitor's favourite teams: remembering them, finding a team by typing, and
// picking which matches a league opens with. The names never leave the browser.
import { kickoffInIndia } from "./format.js";
import { TEAM_ALIASES } from "./teams.js";

const KEY = "arbiter.teams";
const OVER = 3 * 60 * 60 * 1000; // three hours after kickoff a match is surely finished

let notSaved = null; // the choice, when the browser refused to keep it: it holds until the page is closed

/** The saved names, or null if this visitor has never been asked. */
export function savedTeams() {
  if (notSaved) {
    return notSaved;
  }
  try {
    const names = JSON.parse(localStorage.getItem(KEY));
    return Array.isArray(names) ? names.filter((name) => typeof name === "string") : null;
  } catch {
    return null;
  }
}

export function saveTeams(names) {
  try {
    localStorage.setItem(KEY, JSON.stringify(names));
    notSaved = null;
  } catch {
    notSaved = names;
  }
}

/** "Atlético Madrid" -> ["atletico", "madrid"], so that nobody has to type an accent. */
const words = (text) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase()
  .replaceAll("ø", "o").replaceAll("'", "").replace(/\butd\b/g, "united").match(/[\p{L}\d]+/gu) ?? [];

// Parts of official names that say nothing about which club is meant.
const FILLERS = new Set(["fc", "cf", "afc", "ac", "as", "sc", "ssc", "rc", "rcd", "ud", "cd", "sd", "vfb", "de", "and"]);

/** Does every typed word start a word of the team's name, or of another name for it? */
export function matchesSearch(name, typed) {
  const all = words(typed);
  if (!all.length) {
    return !typed.trim(); // nothing typed fits every team, only signs fit none
  }
  const telling = all.filter((word) => !FILLERS.has(word));
  const wanted = telling.length ? telling : all; // "as" alone is the start of Aston Villa
  return [name, ...(TEAM_ALIASES[name] ?? [])].some((other) => {
    const own = words(other);
    return wanted.every((word) => own.some((part) => part.startsWith(word)));
  });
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

/** Can a match with this kickoff, in Indian time, still be watched? */
const toCome = (kickoff, now) => !hasStarted(kickoff, now - OVER);

/** Has a match with this kickoff, in Indian time, begun? Without a time, not before its day is over. */
export const hasStarted = ({ date, time }, now = Date.now()) => now >= Date.parse(`${date}T${time ?? "23:59"}:00+05:30`);

/** The league to open with: the first in which a favourite has a match to come, else simply the first. */
export function leagueToOpen(leagues, names, now = Date.now()) {
  return leagues.find(({ code, fixtures }) => fixtures.filter(playsFor(names))
    .some(({ date, time }) => toCome(kickoffInIndia(code, date, time), now))) ?? leagues[0];
}

/** The favourites' matches still to come. matches are in order, with their kickoff in Indian time. */
export const matchesOf = (names, matches, now = Date.now()) =>
  matches.filter(playsFor(names)).filter(({ kickoff }) => toCome(kickoff, now));

/** What to write above the first match. */
export function openingLabel({ home, away, kickoff }, names, now = Date.now()) {
  const mine = [home, away].filter((name) => names.includes(name));
  if (hasStarted(kickoff, now)) {
    return `${mine.length === 2 ? "Your teams" : mine[0]} have kicked off`;
  }
  return mine.length === 2 ? "Your teams meet" : `Next for ${mine[0]}`;
}
